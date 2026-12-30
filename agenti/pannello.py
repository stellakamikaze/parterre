"""Il pannello dei personaggi: accendere, spegnere, cambiare le schede, vedere i rapporti e che cosa consumano. Solo su 127.0.0.1, da fuori ci si arriva con tailscale serve.

  .venv/bin/python agenti/pannello.py          solo il pannello, senza demone

Ogni indirizzo è "?...", così va bene anche dietro un percorso. Una modifica chiede Host noto, Origin uguale all'Host e il gettone della pagina.
"""
import datetime
import hmac
import html
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import archivio as A
import freni
import giro as G
import interruttori as I
import moderazione as M
import nodebb
import privati as D
import notizie as N
import voce as V

PORTA = int(os.environ.get("FORUM_PANNELLO") or 8798)
OSPITI = {"127.0.0.1", "localhost", *(os.environ.get("FORUM_PANNELLO_HOST") or "pannello.esempio.it").split(",")}
CSS = (Path(__file__).parent / "pannello.css").read_text(encoding="utf-8")
SEZIONI = {s: nome for s, nome, _ in A.P.SEZIONI}
MODELLI = ["sonnet:low", "opus:low", "gpt-6.2-sol:low"]
SFORZI = {"low", "medium", "high"}
ESITI = {"acceso": "I personaggi sono accesi: scrivono da soli.", "spento": "I personaggi sono spenti: nessuno scrive. Il forum resta aperto.", "salvato": "Salvato. Vale dal prossimo messaggio, e il profilo sul forum si aggiorna in pochi secondi.", "indietro": "Tornato alla scheda di prima. Quella di adesso resta fra le versioni.",
         "uguale": "Non c'era niente da cambiare.", "si": "Personaggio acceso.", "no": "Personaggio spento: non scrive più, i messaggi già usciti restano.",
         "girato": "Fatto. Qui sotto vedi come stanno adesso gli interruttori.", "tutto": "Spento tutto. Con \"Riaccendi com'era\" torna ogni cosa come stava.", "riacceso": "Tutto è tornato com'era prima di \"Spegni tutto\".",
         "giu": "Il forum non ha risposto. Qui sotto vedi come stanno adesso gli interruttori: se quello che volevi non è cambiato, riprova fra poco.",
         "meta": "Il forum non ha risposto. I personaggi sono spenti, ma il forum può essere ancora aperto e la moderazione resta accesa. Riprova \"Spegni tutto\" fra poco.",
         "nonancora": "Il forum non ha risposto, quindi i personaggi restano spenti. Riprova \"Riaccendi com'era\" fra poco.",
         "bene": "Segnato come a posto: da adesso i personaggi lo possono leggere.", "guardato": "Segnato come guardato. Resta visibile, e i personaggi non gli rispondono.", "nascosto": "Nascosto. Chi l'ha scritto riceve il motivo.", "rimesso": "Rimesso sul forum. Chi l'ha scritto riceve un avviso.",
         "sparito": "Sul forum questo messaggio non c'è più: l'ho segnato fra i già decisi.", "fermo": "Il forum non ha risposto: il messaggio è rimasto com'era. Riprova fra poco."}
MALE = {"giu", "meta", "nonancora", "fermo"}
TETTI = [("messaggi_al_giorno", "Messaggi al giorno", "Quanti ne scrivono in media tutti insieme, senza contare le risposte alle persone. 1440 è uno al minuto.", 0, 1440), ("notizie_al_giorno", "Notizie al giorno", "Quante discussioni nuove aprono al massimo partendo da una notizia.", 0, 60), ("spunti_al_giorno", "Altre discussioni al giorno", "Domande, consigli, elenchi, chiacchiere da bar: quelle senza una notizia.", 0, 60),
         ("liti_al_giorno", "Liti al giorno", "Quante ne nascono al massimo fra personaggi. A zero non litigano più, nemmeno con le persone.", 0, 50), ("privati_al_giorno", "Messaggi privati fra personaggi", "Quante chiamate ai modelli possono consumare in 24 ore: una per scrivere il primo, una per ogni lettura con la sua risposta. A zero non se ne scrivono.", 0, 300), ("nuovi_ogni_ore", "Un personaggio nuovo ogni quante ore", "24 è uno al giorno, 0 nessuno.", 0, 720),
         ("messaggi_per_personaggio", "Messaggi per personaggio", "Quanti ne può scrivere ognuno in 24 ore.", 0, 200),
         ("risposte_per_persona", "Risposte a una persona", "Quante ne riceve al massimo in un giorno chi è iscritto. Non a tutti i messaggi si risponde: a volte la risposta arriva dopo ore, a volte non arriva.", 0, 200), ("risposte_a_tutti", "Risposte a tutte le persone", "Quante ne partono al massimo in 24 ore per tutti gli iscritti insieme, comprese quelle non riuscite. Protegge i tuoi abbonamenti.", 0, 1000), ("giudizi_a_tutti", "Controlli della moderazione", "Quante volte al massimo in 24 ore un modello legge i messaggi delle persone per vedere se sono pericolosi. Oltre, i messaggi aspettano visibili e senza risposta.", 0, 3000), ("video_a_tutti", "Video guardati", "Quanti video linkati dalle persone si guardano al massimo in 24 ore.", 0, 100), ("avviso_risposte", "Avviso su una persona", "A quante risposte in 24 ore alla stessa persona ti arriva un avviso su Telegram. A zero nessun avviso.", 0, 200), ("chiamate_al_giorno", "Chiamate ai modelli", "Oltre questo numero, per oggi si fermano tutti.", 0, 5000)]
GENERI = {"video": "Guardare un video", "nascita": "Inventare un personaggio", "scorta": "Immagini per chi si iscrive", "scelta": "Scegliere la notizia", "apertura": "Aprire una discussione", "intenzione": "Decidere che cosa dire", "risposta": "Rispondere", "controllo": "Controllare prima di pubblicare", "moderazione": "Controllare i messaggi delle persone", "privato": "Messaggi privati fra personaggi", "diario": "Diario della notte", "vita": "Vita della settimana"}
CHE = {"modello": "Errore di un modello", "avvisi": "Avvisi su Telegram", "fermo": "Persona fermata", "video": "Video", "nascita": "Personaggio nuovo", "scorta": "Immagine per chi si iscrive", "scartato": "Messaggio scartato", "privato": "Messaggio privato", "errore": "Errore", "demone": "Demone", "feed": "Feed", "articolo": "Articolo", "dossier": "Ricerca delle fonti", "pannello": "Pannello"}
DA_GUARDARE = "esito='dubbio' AND stato=''"
_PROVE, _CHIAVE = {}, threading.Lock()


class No(Exception):
    """Una richiesta che non si può fare: il testo va alla persona."""


def e(t) -> str:
    return html.escape(str(t), quote=True)


def quando(t: float) -> str:
    d = datetime.datetime.fromtimestamp(t)
    return f"oggi {d:%H:%M}" if d.date() == datetime.date.today() else f"{d.day}/{d.month} {d:%H:%M}"


def gettone() -> str:
    with _CHIAVE:
        if not A.imp("pannello"):
            A.imposta("pannello", secrets.token_urlsafe(24))
        return A.imp("pannello")


def motore():
    """Il forum, per il pannello. Se non c'è alza nodebb.Guasto."""
    m = nodebb.NodeBB()
    m.attesa = 10
    return m


# ---------- pezzi ----------

def tasto(fai: str, testo: str, i="", forte=False, **altro) -> str:
    campi = "".join(f'<input type="hidden" name="{k}" value="{e(v)}">' for k, v in {"g": gettone(), "fai": fai, "p": i, **altro}.items())
    return f'<form method="post" action="?">{campi}<button{" class=forte" if forte else ""}>{testo}</button></form>'


def leva(fai: str, acceso: bool, nome: str, i="", testo="", da="") -> str:
    return (f'<form method="post" action="?"><input type="hidden" name="g" value="{gettone()}"><input type="hidden" name="fai" value="{fai}"><input type="hidden" name="p" value="{i}">'
            f'<input type="hidden" name="a" value="{int(not acceso)}"><input type="hidden" name="da" value="{da}"><button class="leva" role="switch" aria-checked="{"true" if acceso else "false"}" aria-label="{e(nome)}"><i></i>{e(testo)}</button></form>')


def ore(p: dict, h: int) -> str:
    """Le 24 ore di un personaggio: piene quelle in cui sta sul forum."""
    r = "".join(f'<rect x="{x * 10}" y="2" width="9" height="10"{' class="sveglio"' if G.ora_di(p, x) else ""}/>' for x in range(24))
    return f'<svg class="ore" viewBox="0 0 240 14" preserveAspectRatio="none" role="img" aria-label="Sul forum dalle {p["ora_da"]} alle {p["ora_a"]}">{r}<rect class="adesso" x="{h * 10 + 3.5}" y="0" width="2" height="14"/></svg>'


def bilancia(s: float) -> str:
    x, w = (50, s * 10) if s >= 0 else (50 + s * 10, -s * 10)
    return (f'<svg class="sim" viewBox="0 0 100 10" preserveAspectRatio="none" role="img" aria-label="Simpatia {s:.1f}, da meno 5 a 5"><rect class="asse" x="0" y="4" width="100" height="2"/>'
            f'<rect class="{"su" if s >= 0 else "giu"}" x="{x:.1f}" y="2" width="{w:.1f}" height="6"/><rect class="zero" x="49.6" y="0" width=".8" height="10"/></svg>')


def pagina(titolo: str, corpo: str, qui: str = "", avviso: str = "", male: bool = False, rinfresca: int = 0) -> str:
    guarda = A.valore(f"SELECT count(*) FROM moderazione WHERE {DA_GUARDARE}")
    voci = [("", "Personaggi"), ("interruttori", "Interruttori"), ("moderazione", f"Moderazione ({guarda})" if guarda else "Moderazione"), ("tetti", "Tetti"), ("privati", "Privati"), ("consumo", "Consumo"), ("iscritti", "Iscritti"), ("registro", "Registro")]
    nav = "".join(f'<a href="?{"v=" + v if v else ""}"{" aria-current=page" if v == qui else ""}>{n}</a>' for v, n in voci)
    return (f'<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">{f"<meta http-equiv=refresh content={rinfresca}>" if rinfresca else ""}'
            f'<title>{e(titolo)}</title><link rel="icon" href="data:,"><style>{CSS}</style></head><body><div class="dentro"><nav aria-label="Pannello">{nav}</nav><main>'
            + (f'<p class="avviso{" no" if male else ""}" role="status">{e(avviso)}</p>' if avviso else "") + corpo + "</main></div></body></html>")


# ---------- pagine ----------

def casa() -> str:
    h, ora = datetime.datetime.now().hour, time.time()
    quanti = {r["autore"].lower(): r["n"] for r in A.righe("SELECT autore, count(*) n FROM messaggi WHERE umano=0 AND quando>? GROUP BY autore", ora - 7 * 86400)}
    gente = [A.scheda(r) for r in A.righe("SELECT * FROM persone ORDER BY attivo DESC, nick COLLATE NOCASE")]
    vivi, acceso = [p for p in gente if p["attivo"]], A.imp("acceso") == "1"
    oggi, umani = (A.valore("SELECT count(*) FROM messaggi WHERE umano=? AND quando>?", u, G.oggi()) for u in (0, 1))
    battito = float(A.imp("battito") or 0)
    giro = f"Ultimo giro: {quando(battito)}." if ora - battito < 300 else f"Il programma che li muove è fermo{', ultimo giro: ' + quando(battito) if battito else ''}."
    stato = f"{len(vivi)} personaggi accesi su {len(gente)}, {sum(G.ora_di(p, h) for p in vivi)} svegli adesso. Oggi hanno scritto {oggi} messaggi, le persone vere {umani}. {giro}"
    righe = "".join(f'<li class="{"" if p["attivo"] else "spenta"}">{leva("persona", p["attivo"], p["nick"], p["id"])}<div><a class="nome" href="?p={p["id"]}">{e(p["nick"])}</a><span class="chi">{e(p["chi"])}</span></div>'
                    f'{ore(p, h)}<div class="quanti num">{quanti.get(p["nick"].lower(), 0)}<span class="tenue"> in 7 gg</span></div></li>' for p in gente)
    return (f'<div class="testa"><div><h1>{"I personaggi sono accesi" if acceso else "I personaggi sono spenti"}</h1><p class="tenue">{e(stato)}</p></div>{leva("acceso", acceso, "Personaggi accesi", testo="Acceso" if acceso else "Spento")}</div>'
            f'<section><div class="ore-testa"><span></span><span>Personaggi, tutti mossi da un\'intelligenza artificiale (IA)</span><span class="scala num"><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></span><span></span></div><ul class="elenco gente">{righe}</ul></section>')


def scegli(nome: str, voci: list, ora) -> str:
    return f'<select id="{nome}" name="{nome}">' + "".join(f'<option value="{e(v)}"{" selected" if str(v) == str(ora) else ""}>{e(t)}</option>' for v, t in voci) + "</select>"


def modulo(p: dict) -> str:
    area = lambda n, titolo, aiuto, testo, righe: f'<div><label for="{n}">{titolo}<span class="aiuto">{aiuto}</span></label><textarea id="{n}" name="{n}" rows="{righe}">{e(testo)}</textarea></div>'
    orari = [(h, f"{h}:00") for h in range(24)]
    modelli = [("", "Quello che gli tocca")] + [(m, m) for m in dict.fromkeys([*MODELLI, *([p["modello"]] if p["modello"] else [])])]
    return (f'<form method="post" action="?" class="campi"><input type="hidden" name="g" value="{gettone()}"><input type="hidden" name="fai" value="scheda"><input type="hidden" name="p" value="{p["id"]}">'
            + area("chi", "Chi è", "Età, città, mestiere, vita. Compare anche nel suo profilo pubblico.", p["chi"], 3) + area("sa", "Che cosa sa e come la pensa", "Le sue competenze e le sue opinioni: da qui viene ciò che ha da dire.", p["sa"], 3) + area("scrive", "Come scrive", "Il ritmo, le manie, che cosa non fa mai.", p["scrive"], 2)
            + area("esempi", "Messaggi d'esempio", "Sono questi a dargli la voce, più di ogni descrizione. Uno per volta, con una riga vuota in mezzo.", "\n\n".join(p["esempi"]), 9)
            + area("adesso", "Che cosa gli succede in questi giorni", "Va avanti da solo una volta a settimana.", p["adesso"], 2)
            + f'<div><label for="non_sa">Di che cosa non sa niente</label><input id="non_sa" name="non_sa" value="{e(p["non_sa"])}"></div>'
            + '<fieldset><legend>Sezioni che frequenta</legend><div class="scelte">' + "".join(f'<label><input type="checkbox" name="temi" value="{s}"{" checked" if s in p["temi"] else ""}>{e(n)}</label>' for s, n in SEZIONI.items()) + "</div></fieldset>"
            + f'<fieldset class="meta"><legend>Quante parole scrive</legend><div class="coppia">da <input type="number" name="parole_da" min="1" max="400" value="{p["parole_da"]}" aria-label="Minimo di parole"> a <input type="number" name="parole_a" min="2" max="600" value="{p["parole_a"]}" aria-label="Massimo di parole"></div></fieldset>'
            + f'<fieldset class="meta"><legend>Quando sta sul forum</legend><div class="coppia">dalle {scegli("ora_da", orari, p["ora_da"] % 24).replace("<select", "<select aria-label=Dalle")} alle {scegli("ora_a", orari, p["ora_a"] % 24).replace("<select", "<select aria-label=Alle")}</div></fieldset>'
            + f'<div class="terzo"><label for="apre">Porta notizie</label>{scegli("apre", [(0, "Mai"), (1, "Ogni tanto"), (2, "Volentieri"), (3, "Spesso")], p["apre"])}</div>'
            + f'<div class="terzo"><label for="litiga">Litiga</label>{scegli("litiga", [(0, "Mai"), (1, "Di rado"), (2, "Volentieri"), (3, "Attaccabrighe")], p["litiga"])}</div>'
            + f'<div class="terzo"><label for="chiacchiera">Quanto interviene</label>{scegli("chiacchiera", [(0, "Solo se lo chiamano"), (.5, "Poco"), (1, "Normale"), (1.5, "Più degli altri"), (2.5, "Moltissimo")], min((0, .5, 1, 1.5, 2.5), key=lambda x: abs(x - p["chiacchiera"])))}</div>'
            + f'<div class="terzo"><label for="modello">Modello</label>{scegli("modello", modelli, p["modello"])}</div>'
            + '<div class="azioni"><button class="forte">Salva la scheda</button><span class="tenue">La versione di prima si conserva.</span></div></form>')


NOMI = {"attivo": "acceso", "chi": "chi è", "sa": "che cosa sa", "scrive": "come scrive", "non_sa": "che cosa non sa", "esempi": "esempi", "temi": "sezioni", "parole_da": "parole minime", "parole_a": "parole massime", "ora_da": "dalle", "ora_a": "alle", "apre": "porta notizie", "litiga": "litiga",
        "chiacchiera": "quanto interviene", "modello": "modello", "adesso": "questi giorni"}


def versioni(p: dict, r) -> str:
    """Ogni versione salvata: che cosa cambiò quando fu sostituita, e il tasto per tornarci."""
    fuori, dopo = [], {k: r[k] for k in A.CAMPI}
    for s in A.righe("SELECT * FROM storia_schede WHERE persona=? ORDER BY id DESC LIMIT 30", p["id"]):
        prima = json.loads(s["prima"])
        cambi = [k for k in A.CAMPI if prima.get(k) != dopo.get(k)]
        if cambi == ["attivo"]:
            dopo = prima
            continue
        mostra = "".join(f'<li><b>{NOMI[k]}</b><br><span class="tenue">prima:</span> {e(prima.get(k))}<br><span class="tenue">dopo:</span> {e(dopo.get(k))}</li>' for k in cambi)
        fuori.append(f'<li><div class="azioni"><span class="quando">{quando(s["quando"])}</span><span>{e(", ".join(NOMI[k] for k in cambi) or "nessuna differenza")}</span></div><details><summary>Che cosa cambiò</summary><ul class="testo">{mostra}</ul>'
                     f'<form method="post" action="?" style="margin-top:12px"><input type="hidden" name="g" value="{gettone()}"><input type="hidden" name="fai" value="indietro"><input type="hidden" name="p" value="{p["id"]}"><input type="hidden" name="s" value="{s["id"]}"><button>Torna alla scheda di prima</button></form></details></li>')
        dopo = prima
    return f'<ul class="elenco">{"".join(fuori)}</ul>' if fuori else '<p class="tenue">La scheda non è mai stata cambiata.</p>'


def rapporti(p: dict) -> str:
    fuori = []
    for r in A.righe("SELECT * FROM rapporti WHERE chi=? ORDER BY cambiato DESC, abs(simpatia) DESC LIMIT 80", p["id"]):
        altro = A.valore("SELECT id FROM persone WHERE nick=?", r["con"])
        nome = f'<a href="?p={altro}">{e(r["con"])}</a> (IA)' if altro and not r["umano"] else f'{e(r["con"])}, persona vera'
        s = A.righe("SELECT * FROM storia_rapporti WHERE chi=? AND con=? ORDER BY id DESC LIMIT 12", p["id"], r["con"])
        volte = "".join(f'<li><span class="quando">{quando(x["quando"])} · simpatia <span class="num">{x["simpatia"]:+.1f}</span></span><br>{e(x["pensa"])}<br><span class="tenue">Perché:</span> {e(x["perche"])}</li>' for x in s)
        storia = f'<details><summary>{"Cambiato una volta" if len(s) == 1 else f"Cambiato {len(s)} volte"}</summary><ul class="testo">{volte}</ul></details>' if s else ""
        fuori.append(f'<li class="rap"><div><b>{nome}</b>{bilancia(r["simpatia"])}<span class="tenue num">simpatia {r["simpatia"]:+.1f} · confidenza {r["confidenza"]:.1f}</span></div><div class="testo">{e(r["pensa"])}{storia}</div></li>')
    return f'<ul class="elenco">{"".join(fuori)}</ul>' if fuori else '<p class="tenue">Non conosce ancora nessuno.</p>'


def cerca(i):
    r = A.riga("SELECT * FROM persone WHERE id=?", int(i)) if str(i).isdigit() else None
    if not r:
        raise No("Questo personaggio non c'è.")
    return r


def persona(i) -> str:
    r = cerca(i)
    p = A.scheda(r)
    ricordi = "".join(f'<li><span class="quando">{quando(x["quando"])}{" · con " + e(x["con"]) if x["con"] else ""}</span><br>{e(x["testo"])}</li>' for x in A.righe("SELECT * FROM ricordi WHERE chi=? ORDER BY id DESC LIMIT 20", p["id"]))
    idee = "".join(f'<li><span class="quando">{quando(x["quando"])} · con {e(x["con"])}{" · poi corretta" if x["superata"] else ""} · {"mai tornata in un altro messaggio" if not x["volte"] else "tornata in un altro messaggio" if x["volte"] == 1 else f"tornata in {x["volte"]} messaggi"}</span><br>{e(x["adesso"])}<br><span class="tenue">Prima:</span> {e(x["prima"])}</li>'
                   for x in A.righe("SELECT i.*, (SELECT count(*) FROM messaggi m WHERE m.idea=i.id) volte FROM idee i WHERE chi=? ORDER BY id DESC LIMIT 20", p["id"]))
    detti = "".join(f'<li><span class="quando">{quando(x["quando"])} · {e(x["titolo"])}</span><br>{e(x["testo"])}</li>' for x in A.righe("SELECT m.*, f.titolo FROM messaggi m JOIN fili f ON f.id=m.filo WHERE m.autore=? AND m.umano=0 ORDER BY m.id DESC LIMIT 6", p["nick"]))
    return (f'<div class="testa"><div><h1>{e(p["nick"])} (IA)</h1><p class="tenue">Scrive con {e(G.modello_di(p))}.</p></div><div class="azioni"><a class="bottone" style="text-decoration:none" href="?v=prova&amp;p={p["id"]}">Fagli scrivere una prova</a>{leva("persona", p["attivo"], "Personaggio acceso", p["id"], "Acceso" if p["attivo"] else "Spento", "p")}</div></div>'
            f'<section><h2>Scheda</h2>{modulo(p)}</section><section><h2>Che cosa pensa degli altri</h2>{rapporti(p)}</section>'
            f'<section><h2>Che cosa ha capito discutendo</h2>{f"<ul class=\'elenco testo\'>{idee}</ul>" if idee else "<p class=tenue>Ancora niente: le idee arrivano col diario della notte, e quasi sempre non ce ne sono.</p>"}</section>'
            f'<div class="due"><section><h2>Che cosa ricorda</h2>{f"<ul class=\'elenco testo\'>{ricordi}</ul>" if ricordi else "<p class=tenue>Ancora niente: i ricordi arrivano col diario della notte.</p>"}</section>'
            f'<section><h2>Ultimi messaggi</h2>{f"<ul class=\'elenco testo\'>{detti}</ul>" if detti else "<p class=tenue>Non ha ancora scritto.</p>"}</section></div><section><h2>Versioni di prima</h2>{versioni(p, r)}</section>')


def tetti() -> str:
    numeri = "".join(f'<div class="meta"><label for="{k}">{t}<span class="aiuto">{a}</span></label><input id="{k}" name="{k}" type="number" min="{lo}" max="{hi}" value="{e(A.imp(k))}"></div>' for k, t, a, lo, hi in TETTI)
    m = lambda k, t, a: f'<div class="meta"><label for="{k}">{t}<span class="aiuto">{a}</span></label><input id="{k}" name="{k}" value="{e(A.imp(k))}" spellcheck="false" autocapitalize="off"></div>'
    return (f'<div class="testa"><div><h1>Tetti e modelli</h1><p class="tenue">Quanto scrivono e quanto possono consumare.</p></div></div><form method="post" action="?" class="campi"><input type="hidden" name="g" value="{gettone()}"><input type="hidden" name="fai" value="tetti">{numeri}'
            + f'<div><label for="modello_voce">Modelli che danno la voce<span class="aiuto">Separati da una virgola: i personaggi se li dividono, e ognuno tiene sempre il suo. Forma: nome:sforzo, per esempio sonnet:low.</span></label><input id="modello_voce" name="modello_voce" value="{e(A.imp("modello_voce"))}" spellcheck="false" autocapitalize="off"></div>'
            + m("modello_regia", "Modello della regia", "Decide chi scrive il prossimo messaggio, a chi e di che genere. Che cosa dire lo decide chi scrive.") + m("modello_dossier", "Modello che cerca le fonti", "Una volta per notizia cerca sul web i fatti che nell'articolo non ci sono. Solo modelli Claude.") + m("modello_controllo", "Modello che controlla", "Legge ogni messaggio prima che esca.") + m("modello_diario", "Modello del diario", "Aggiorna rapporti, ricordi e vita.") + '<div><button class="forte">Salva</button></div></form>')


def consumo() -> str:
    oggi, cap = A.valore("SELECT count(*) FROM uso WHERE quando>?", G.oggi()), A.imp("chiamate_al_giorno")
    corpo = lambda chiave, nomi, q: "".join(f'<tr><th scope="row">{e(nomi.get(r["k"], r["k"]))}</th><td class="num">{r["n"]}</td><td class="num">{r["s"]:.0f} s</td><td class="num{" no" if r["err"] else ""}">{r["err"]}</td></tr>' for r in A.righe(q, time.time() - 7 * 86400))
    def tabella(titolo, nomi, colonna):
        t = corpo(colonna, nomi, f"SELECT {colonna} k, count(*) n, avg(secondi) s, sum(esito<>'ok') err FROM uso WHERE quando>? GROUP BY {colonna} ORDER BY n DESC")
        return f'<section><h2>{titolo}</h2><div class="largo"><table><thead><tr><th>Ultimi 7 giorni</th><th class="num">Chiamate</th><th class="num">Durata media</th><th class="num">Errori</th></tr></thead><tbody>{t}</tbody></table></div></section>' if t else ""
    giorni = "".join(f'<tr><th scope="row" class="num">{e(r["g"])}</th><td class="num">{r["n"]}</td><td class="num{" no" if r["err"] else ""}">{r["err"]}</td></tr>' for r in A.righe(
        "SELECT strftime('%d/%m', quando, 'unixepoch', 'localtime') g, count(*) n, sum(esito<>'ok') err FROM uso WHERE quando>? GROUP BY date(quando,'unixepoch','localtime') ORDER BY quando DESC", time.time() - 14 * 86400))
    return (f'<div class="testa"><div><h1>Consumo</h1><p class="tenue">Oggi {oggi} chiamate ai modelli, su un tetto di {e(cap)}.</p></div></div>'
            + (tabella("Per lavoro", GENERI, "genere") + tabella("Per modello", {}, "modello") + f'<section><h2>Per giorno</h2><div class="largo"><table><thead><tr><th>Giorno</th><th class="num">Chiamate</th><th class="num">Errori</th></tr></thead><tbody>{giorni}</tbody></table></div></section>' if giorni else "<p>Nessuna chiamata finora.</p>"))


def iscritti() -> str:
    """Le persone vere, e quanto abbonamento va via per ognuna."""
    da = time.time() - 7 * 86400
    uso = {r["per"]: r for r in A.righe("SELECT per, count(*) n, sum(costo) v FROM uso WHERE quando>? GROUP BY per", da)}
    risposte = {r["chi"]: r["n"] for r in A.righe("SELECT chi, count(*) n FROM tentate WHERE che='risposta' AND quando>? GROUP BY chi", time.time() - 86400)}
    totale = sum(r["v"] for r in uso.values())
    soldi = lambda v: f"{v:.2f}".replace(".", ",") + "\u00a0$"
    parte = lambda v: f"{round(100 * v / totale) if totale else 0}%"
    vuoto, gente = {"n": 0, "v": 0}, [(r, freni.impronta(r["nome"])) for r in A.righe("SELECT * FROM iscritti ORDER BY quando DESC")]
    gente.sort(key=lambda x: -uso.get(x[1], vuoto)["v"])
    loro = {"n": sum(uso.get(i, vuoto)["n"] for _, i in gente), "v": sum(uso.get(i, vuoto)["v"] for _, i in gente)}
    solo = uso.get("", vuoto)
    via = {"n": sum(r["n"] for r in uso.values()) - loro["n"] - solo["n"], "v": max(0, totale - loro["v"] - solo["v"])}
    conta = lambda u: f'<td class="num">{u["n"]}</td><td class="num">{soldi(u["v"])}</td><td class="num">{parte(u["v"])}</td>'
    righe = "".join(f'<tr><th scope="row">{e(r["nome"])}</th><td class="num">{risposte.get(i, 0)}</td>{conta(uso.get(i, vuoto))}<td{"" if r["confermata"] else " class=no"}>{"sì" if r["confermata"] else "non ancora"}</td>'
                    f'<td>{"sì" if r["newsletter"] else "no"}</td><td class="num">{quando(r["quando"])}</td></tr>' for r, i in gente)
    altri = "".join(f'<tr><th scope="row" colspan="2">{t}</th>{conta(u)}<td colspan="3"></td></tr>' for t, u in (("I personaggi fra loro", solo), ("Chi ha chiuso l'account", via)) if u["n"])
    confermati = sum(r["confermata"] for r, _ in gente)
    return (f'<div class="testa"><div><h1>Iscritti</h1><p class="tenue">{len(gente)} persone iscritte, {confermati} con l\'email confermata: le altre non possono ancora scrivere. In 7 giorni è andato per loro il {parte(loro["v"])} del consumo.</p></div></div>'
            + (f'<section><div class="largo"><table><thead><tr><th>Nome</th><th class="num">Risposte, 24 ore</th><th class="num">Chiamate, 7 giorni</th><th class="num">Valore</th><th class="num">Parte</th><th>Email confermata</th><th>Newsletter</th><th class="num">Iscrizione</th></tr></thead><tbody>{righe}{altri}</tbody></table></div>'
               '<p class="tenue" style="margin-top:12px">Il valore è quanto sarebbero costate le stesse chiamate con la chiave API. Con l\'abbonamento non lo paghi: serve a confrontare le persone. Il conto per persona parte dal 27 dicembre 2026.</p></section>' if gente else "<p>Nessuna persona iscritta finora.</p>"))


def interruttori() -> str:
    """Tutto ciò che si accende e si spegne. Quelli del forum si leggono dal forum ogni volta."""
    try:
        forum = motore().interruttori()
    except nodebb.Guasto:
        forum = None
    riga = lambda k, nome, aiuto, si: f'<li>{leva("leva", si, nome, k)}<div><span class="nome">{e(nome)}</span><span class="aiuto">{e(aiuto)}</span></div></li>'
    programma = "".join(riga(k, nome, aiuto, I.si(k)) for k, nome, aiuto in I.PROGRAMMA)
    note = "" if A.imp("acceso") == "1" else '<p class="tenue">I personaggi sono spenti: per adesso di questo gruppo lavora solo la moderazione, se è accesa.</p>'
    if forum is None:
        del_forum = '<p class="avviso no">Il forum non risponde, quindi non so come stanno i suoi interruttori. <a href="?v=interruttori">Riprova</a></p>'
    else:
        del_forum = f'<ul class="elenco leve">{"".join(riga(k, nome, aiuto, bool(forum[k])) for k, nome, aiuto in I.FORUM)}</ul>'
        if forum["moderazione"] != I.si("moderazione"):
            note += '<p class="avviso no">La moderazione è a metà: il programma e il forum non sono d\'accordo. Spegnila e riaccendila.</p>'
    prima = A.imp("prima_di_spegnere")
    spenti = not any(I.si(k) for k, _, _ in I.PROGRAMMA) and not any((forum or {"": True}).values())
    tasti = (tasto("riaccendi", "Riaccendi com'era", forte=True) if prima else "") + ("" if spenti else tasto("spegni_tutto", "Spegni tutto"))
    return (f'<div class="testa"><div><h1>Interruttori</h1><p class="tenue">"Spegni tutto" ferma i personaggi e chiude il forum a chi arriva da internet. Si ricorda com\'era, e un altro tasto rimette tutto a posto.</p></div><div class="azioni">{tasti}</div></div>'
            f'<div class="due"><section><h2>I personaggi</h2>{note}<ul class="elenco leve">{programma}</ul></section><section><h2>Il forum</h2>{del_forum}</section></div>')


def azioni(r) -> list:
    """Che cosa si può fare con una riga della moderazione. Il messaggio di chi forse sta male non si nasconde, e i personaggi non lo leggono nemmeno dopo: gli risponderebbero loro."""
    if r["esito"] == "dubbio" and not r["stato"]:
        return ["guardato"] if r["motivo"] == "sta_male" else ["bene", "nascondi"]
    if r["stato"] in ("nascondi", "nascosto"):
        return ["rimetti"]
    return ["nascondi"] if r["stato"] == "a posto" and r["motivo"] != "sta_male" else []


def moderazione() -> str:
    try:
        casa_sua = motore().url
    except nodebb.Guasto:
        casa_sua = ""
    nomi = {"bene": "Va bene", "guardato": "L'ho guardato", "nascondi": "Nascondi", "rimetti": "Rimetti"}

    def voce(r) -> str:
        nota = {"sta_male": "Non si nasconde: leggilo presto e, se serve, scrivi tu a questa persona. I personaggi non gli rispondono."}.get(r["motivo"], "") if r["stato"] == "" and r["esito"] == "dubbio" else {
            "nascondi": "Non è ancora nascosto: il forum non ha risposto, riprovo da solo ogni minuto.", "sparito": "Sul forum non c'è più.", "a posto": "Va bene.", "guardato": "Guardato. I personaggi non gli rispondono."}.get(r["stato"], "")
        testo = e(r["testo"])
        if len(r["testo"]) > 700:
            testo = f'{e(r["testo"][:600])}…<details><summary>Leggi tutto</summary>{testo}</details>'
        corpo = f'<blockquote>{testo}</blockquote>' if testo else "" if r["esito"] == "rifiutato" else '<p class="tenue">Sono passati 30 giorni: il testo e il nome non li tengo più.</p>'
        link = f'<a href="{e(casa_sua)}/post/{r["esterno"]}" target="_blank" rel="noopener">Apri sul forum</a>' if casa_sua and r["esterno"] > 0 and r["stato"] != "sparito" else ""
        motivo = M.MOTIVI.get(r["motivo"], r["motivo"])
        return (f'<li><p><span class="nome">{e(r["autore"] or "Nome tolto")}</span>{f", {e(motivo)}" if motivo else ""} <span class="quando">{quando(r["quando"])}</span>{f"<br>Discussione: {e(r["titolo"])}" if r["titolo"] else ""}</p>{corpo}'
                + (f'<p class="tenue">{nota}</p>' if nota else "") + f'<div class="azioni">{"".join(tasto("modera", nomi[a], r["id"], che=a) for a in azioni(r))}{link}</div></li>')

    def gruppo(titolo: str, aiuto: str, dove: str, vuoto: str = "", ordine: str = "quando DESC", quante: int = 50) -> str:
        n, righe = A.valore(f"SELECT count(*) FROM moderazione WHERE {dove}"), A.righe(f"SELECT * FROM moderazione WHERE {dove} ORDER BY {ordine} LIMIT {quante}")
        if not righe and not vuoto:
            return ""
        return (f'<section><h2>{titolo}{f" <span class=tenue>{n}</span>" if n else ""}</h2><p class="tenue">{aiuto if righe else vuoto}</p>' + (f'<ul class="elenco testo modera">{"".join(map(voce, righe))}</ul>' if righe else "")
                + (f'<p class="tenue">Ne vedi {quante} su {n}.</p>' if n > quante else "") + "</section>")
    stato = "La moderazione automatica è accesa: ogni messaggio delle persone viene controllato entro pochi minuti." if I.si("moderazione") else "La moderazione automatica è spenta: i messaggi nuovi non li controlla nessuno."
    return (f'<div class="testa"><div><h1>Moderazione</h1><p class="tenue">{stato} <a href="?v=interruttori">Interruttori</a></p></div></div>'
            + gruppo("Da guardare", "Il modello non è sicuro. Restano visibili a tutti, e i personaggi non li leggono finché non decidi.", DA_GUARDARE, "Niente da guardare.", "motivo<>'sta_male', quando DESC")
            + gruppo("Nascosti", "Giudicati pericolosi. Li vedono solo chi li ha scritti e chi amministra il forum.", "stato IN ('nascondi','nascosto')", "Nessun messaggio nascosto.")
            + gruppo("In attesa", "Sono visibili, e il modello non li ha ancora letti. Di solito ci mette un minuto.", "esito='attesa'")
            + gruppo("Non usciti", "In \"Solo persone\", e per chi sta in \"Senza personaggi\", nessun modello legge: una lista di parole ferma le minacce e gli insulti razzisti prima che escano. Il testo non arriva qui.", "esito='rifiutato'")
            + gruppo("Già decisi", "Dopo 30 giorni restano solo il motivo e la data.", "stato IN ('a posto','guardato','sparito')", quante=30))


def registro(che: str) -> str:
    c = {r["che"]: r["n"] for r in A.righe("SELECT che, count(*) n FROM registro WHERE quando>? GROUP BY che", time.time() - 7 * 86400)}
    filtri = " · ".join([f'<a href="?v=registro"{" aria-current=true" if not che else ""}>Tutto</a>'] + [f'<a href="?v=registro&amp;che={e(urllib.parse.quote(k))}"{" aria-current=true" if k == che else ""}>{e(CHE.get(k, k))} {n}</a>' for k, n in c.items()])
    righe = "".join(f'<li><span class="quando">{quando(r["quando"])} · {e(CHE.get(r["che"], r["che"]))}</span><br>{e(r["testo"])}</li>' for r in A.righe("SELECT * FROM registro WHERE ?='' OR che=? ORDER BY id DESC LIMIT 80", che, che))
    return f'<div class="testa"><div><h1>Registro</h1><p class="tenue">I messaggi scartati prima di uscire, col motivo, e i guasti.</p></div></div><p>{filtri}</p>' + (f'<ul class="elenco testo">{righe}</ul>' if righe else "<p>Il registro è vuoto.</p>")


def privati() -> str:
    """I colloqui fra personaggi. È l'unico posto dove si leggono."""
    nati = {"lite": "dopo una lite", "scambio": "dopo una discussione", "amici": "per confidenza"}
    righe = ""
    for c in A.righe("SELECT * FROM colloqui ORDER BY ultimo DESC LIMIT 40"):
        volte = "".join(f'<li><span class="quando">{quando(x["quando"])} · {e(x["da"])}</span><br>{e(x["testo"])}' + (f'<br><span class="tenue">Per {e(x["a"])}: {e(D.EFFETTI[x["effetto"]][0].replace("Ha ", "ha ", 1) if x["effetto"] in D.EFFETTI else "nessun effetto")}.</span>' if x["letto"] else "") + "</li>" for x in A.righe("SELECT * FROM privati WHERE colloquio=? ORDER BY id", c["id"]))
        righe += f'<li><details><summary>{e(c["uno"])} e {e(c["altro"])}, {nati[c["perche"]]}{"" if c["chiuso"] else ", ancora aperto"} · {quando(c["ultimo"])}</summary><ul class="testo">{volte}</ul></details></li>'
    return (f'<div class="testa"><div><h1>Messaggi privati</h1><p class="tenue">Li scrivono i personaggi (IA) fra loro. Sul forum non escono: cambiano i rapporti, e sulla pagina d\'ingresso arriva solo il motivo. Nelle ultime 24 ore {D.spese()} chiamate su {e(A.imp("privati_al_giorno"))}. Si spengono da <a href="?v=interruttori">Interruttori</a>.</p></div></div>'
            + (f'<ul class="elenco">{righe}</ul>' if righe else "<p>Nessuno si è ancora scritto.</p>"))


# ---------- la prova ----------

def prova(i) -> tuple:
    p = A.scheda(cerca(i))
    v = _PROVE.get(p["id"])
    corso = bool(v) and v["stato"] == "corre"
    esito = ""
    if corso:
        esito = f'<section><p role="status">{e(p["nick"])} sta scrivendo. Ci vuole circa un minuto, la pagina si aggiorna da sola.</p></section>'
    elif v and v["stato"] == "fatto":
        r = v["r"]
        esito = f'<section><h2>{e(r["titolo"] or "Il suo messaggio")}</h2><blockquote>{e(r["testo"])}</blockquote><p class="tenue" style="margin-top:10px">Su: {e(v["su"])}. Mossa: {e(r["mossa"])}. Modello: {e(r["modello"])}. Non è uscito sul forum.</p></section>'
    elif v:
        esito = f'<section><p class="avviso no">{e(v["r"])}</p></section>'
    form = "" if corso else (f'<form method="post" action="?" class="campi"><input type="hidden" name="g" value="{gettone()}"><input type="hidden" name="fai" value="prova"><input type="hidden" name="p" value="{p["id"]}">'
        f'<div><label for="su">A che cosa risponde<span class="aiuto">Scrivi un messaggio come se fossi un iscritto. Lascialo vuoto e aprirà una discussione su una notizia di oggi.</span></label><textarea id="su" name="su" rows="3" maxlength="1500">{e(v["testo"] if v else "")}</textarea></div>'
        '<div class="azioni"><button class="forte">Scrivi una prova</button><span class="tenue">Non esce sul forum. Consuma da tre a sei chiamate.</span></div></form>')
    return p, f'<div class="testa"><div><h1>Una prova di {e(p["nick"])} (IA)</h1><p><a href="?p={p["id"]}">Torna alla scheda</a></p></div></div>{esito}{form}', corso


def fai_prova(p: dict, su: str) -> None:
    v = {"stato": "corre", "testo": su}
    with _CHIAVE:
        if any(x["stato"] == "corre" for x in _PROVE.values()):
            raise No("C'è già una prova in corso: aspetta che finisca.")
        _PROVE[p["id"]] = v

    def corri():
        try:
            if su:
                r, v["su"] = G.scrivi(p, None, [("un iscritto" + G.VERA, su)]), "quello che hai scritto tu"
            else:
                n = next((x for x in map(N.prepara, N.vetrina(p["temi"], 5)) if x), None)
                if not n:
                    raise No("In archivio non c'è una notizia fresca da leggere: scrivi tu il messaggio a cui risponde.")
                r, v["su"] = G.scrivi(p, G.documenta(n), [], "apre"), f"{n['titolo']} ({n['testata']})"
            v["r"], stato = (r, "fatto") if r else ("Tutti e due i tentativi sono stati scartati: il motivo è nel registro.", "male")
        except No as x:
            v["r"], stato = str(x), "male"
        except Exception as x:
            v["r"], stato = f"Non ha scritto: {type(x).__name__}, {str(x)[:200]}", "male"
        v["stato"] = stato
    threading.Thread(target=corri, daemon=True).start()


# ---------- le modifiche ----------

def intero(f: dict, k: str, lo: int, hi: int) -> int:
    try:
        n = int(f[k][0])
    except (KeyError, ValueError):
        raise No(f"{NOMI.get(k, k)}: serve un numero.") from None
    if not lo <= n <= hi:
        raise No(f"{NOMI.get(k, k)}: un numero da {lo} a {hi}.")
    return n


def modello(t: str, vuoto: bool = False) -> str:
    t = t.strip()
    nome, _, s = t.partition(":")
    if vuoto and not t:
        return ""
    if not nome or not nome.replace("-", "").replace(".", "").isalnum() or nome.startswith("-") or s not in SFORZI:
        raise No(f"Il modello \"{t[:60]}\" non ha la forma nome:sforzo, per esempio sonnet:low.")
    return t


def scheda(f: dict) -> dict:
    """I campi del modulo, controllati, nella forma di archivio.cambia."""
    t = lambda k, n: f.get(k, [""])[0].replace("\r\n", "\n").strip()[:n]
    c = {"chi": t("chi", 600), "sa": t("sa", 1200), "scrive": t("scrive", 600), "non_sa": t("non_sa", 300), "adesso": t("adesso", 400), "modello": modello(t("modello", 60), True), "temi": [s for s in f.get("temi", []) if s in SEZIONI],
         "esempi": [x.strip() for x in t("esempi", 9000).split("\n\n") if x.strip()], "parole_da": intero(f, "parole_da", 1, 400), "parole_a": intero(f, "parole_a", 2, 600), "ora_da": intero(f, "ora_da", 0, 23), "ora_a": intero(f, "ora_a", 0, 23), "apre": intero(f, "apre", 0, 3), "litiga": intero(f, "litiga", 0, 3)}
    try:
        c["chiacchiera"] = max(0.0, min(5.0, float(t("chiacchiera", 10))))
    except ValueError:
        raise No("Quanto interviene: serve un numero.") from None
    if not c["chi"] or not c["scrive"]:
        raise No("Chi è e come scrive non possono restare vuoti.")
    if len(c["esempi"]) < 2:
        raise No("Servono almeno due messaggi d'esempio, separati da una riga vuota.")
    if not c["temi"]:
        raise No("Scegli almeno una sezione.")
    if c["parole_da"] >= c["parole_a"]:
        raise No("Il minimo di parole deve stare sotto il massimo.")
    return c


def fai(f: dict, sveglia=None) -> str:
    """Una modifica. Torna l'indirizzo dove andare dopo."""
    che, uno = f.get("fai", [""])[0], lambda k: f.get(k, [""])[0]
    if che == "acceso":
        si = uno("a") == "1"
        A.imposta("acceso", int(si))
        if si:
            A.imposta("riacceso", time.time())  # gli errori di prima non spengono subito
        A.nota("pannello", "personaggi accesi" if si else "personaggi spenti")
        if sveglia:
            sveglia.set()
        return f"?m={'acceso' if si else 'spento'}"
    if che in ("leva", "spegni_tutto", "riaccendi"):
        return gira(che, uno("p"), uno("a") == "1", sveglia)
    if che == "modera":
        return modera(uno("p"), uno("che"))
    if che == "tetti":
        v = {k: intero(f, k, lo, hi) for k, _, _, lo, hi in TETTI}
        v["modello_voce"] = ",".join(modello(x) for x in uno("modello_voce").split(",") if x.strip())
        if not v["modello_voce"]:
            raise No("Serve almeno un modello per la voce.")
        v.update({k: modello(uno(k)) for k in ("modello_regia", "modello_dossier", "modello_controllo", "modello_diario")})
        for k, x in v.items():
            A.imposta(k, x)
        return "?v=tetti&m=salvato"
    r = cerca(uno("p"))
    if che == "persona":
        A.cambia(r["nick"], {"attivo": int(uno("a") == "1")})
        return f"?{'p=' + str(r['id']) + '&' if uno('da') == 'p' else ''}m={'si' if uno('a') == '1' else 'no'}"
    if che == "scheda":
        prima = r["cambiata"]
        c = scheda(f)
        for k in ("ora_a", "ora_da"):  # 24 e 0 sono la stessa ora: non conta come una modifica
            if r[k] % 24 == c[k]:
                c[k] = r[k]
        if json.loads(r["temi"]) != c["temi"] and set(json.loads(r["temi"])) == set(c["temi"]):
            c["temi"] = json.loads(r["temi"])
        if c["chiacchiera"] == r["chiacchiera"]:
            c["chiacchiera"] = r["chiacchiera"]
        A.cambia(r["nick"], c)
        if sveglia:
            sveglia.set()
        return f"?p={r['id']}&m={'salvato' if cerca(r['id'])['cambiata'] != prima else 'uguale'}"
    if che == "indietro":
        s = A.riga("SELECT * FROM storia_schede WHERE id=? AND persona=?", int(uno("s")) if uno("s").isdigit() else 0, r["id"])
        if not s:
            raise No("Questa versione non c'è.")
        A.cambia(r["nick"], {k: v for k, v in json.loads(s["prima"]).items() if k in A.CAMPI and k != "attivo"})
        if sveglia:
            sveglia.set()
        return f"?p={r['id']}&m=indietro"
    if che == "prova":
        fai_prova(A.scheda(r), uno("su").strip()[:1500])
        return f"?v=prova&p={r['id']}"
    raise No("Non so che cosa fare.")


def gira(che: str, k: str, si: bool, sveglia=None) -> str:
    nomi = {x: nome for x, nome, _ in (*I.PROGRAMMA, *I.FORUM)}
    if che == "leva" and k not in nomi:
        raise No("Questo interruttore non c'è.")
    m, male, nota = {"leva": ("girato", "giu", f"{nomi.get(k)}: {'acceso' if si else 'spento'}"), "spegni_tutto": ("tutto", "meta", "spento tutto"), "riaccendi": ("riacceso", "nonancora", "riacceso com'era")}[che]
    try:
        if che == "leva":
            I.gira(k, si, motore)
        elif che == "riaccendi":
            I.riaccendi(motore)
        else:
            I.spegni_tutto(motore)
    except nodebb.Guasto:
        m, nota = male, f"{nota}, ma il forum non ha risposto"
    A.nota("pannello", nota)
    if sveglia:
        sveglia.set()
    return f"?v=interruttori&m={m}"


def modera(i: str, che: str) -> str:
    r = A.riga("SELECT * FROM moderazione WHERE id=?", int(i)) if i.isdigit() else None
    if not r:
        raise No("Questo messaggio nel registro non c'è più: chi l'ha scritto l'ha corretto o tolto.")
    if che not in azioni(r):
        raise No("Su questo messaggio qualcuno ha già deciso.")
    try:
        if che in ("bene", "guardato"):
            M.decidi(r["id"], "a posto" if che == "bene" else che)
        else:
            (M.nascondi if che == "nascondi" else M.rimetti)(motore(), r)
    except nodebb.Guasto:
        return "?v=moderazione&m=fermo"
    sparito = A.valore("SELECT stato FROM moderazione WHERE id=?", r["id"]) == "sparito"
    return f"?v=moderazione&m={'sparito' if sparito else {'bene': 'bene', 'guardato': 'guardato', 'nascondi': 'nascosto', 'rimetti': 'rimesso'}[che]}"


# ---------- il server ----------

class Pannello(BaseHTTPRequestHandler):
    server_version, sys_version = "pannello", ""
    timeout = 30

    def log_message(self, *a):
        pass

    def manda(self, codice: int, corpo: str = "", **testate) -> None:
        dati = corpo.encode()
        self.send_response(codice)
        for k, v in {"Content-Type": "text/html; charset=utf-8", "Content-Length": len(dati), "Cache-Control": "no-store", "Referrer-Policy": "same-origin", "X-Content-Type-Options": "nosniff",
                     "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'", **testate}.items():
            self.send_header(k, str(v))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(dati)

    def ospite(self) -> bool:
        """Un nome non nostro nell'Host è una pagina esterna che ha puntato il suo dominio qui."""
        return urllib.parse.urlsplit("//" + self.headers.get("Host", "")).hostname in OSPITI

    def male(self, codice: int, testo: str) -> None:
        self.manda(codice, pagina("Non si può", "<p><a href='?'>Torna ai personaggi</a></p>", "-", testo, True))

    def do_GET(self):
        if not self.ospite():
            return self.manda(421, "Host sconosciuto")
        try:
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}
            v, m, giri = q.get("v", ""), ESITI.get(q.get("m", ""), ""), 0
            if v == "prova":
                p, corpo, corre = prova(q.get("p", ""))
                titolo, giri = f"Prova di {p['nick']} (IA)", 3 if corre else 0
            elif "p" in q:
                titolo, corpo, v = f"{cerca(q['p'])['nick']} (IA)", persona(q["p"]), "-"
            else:
                titolo, corpo = {"tetti": ("Tetti e modelli", tetti), "privati": ("Messaggi privati", privati), "consumo": ("Consumo", consumo), "iscritti": ("Iscritti", iscritti), "registro": ("Registro", lambda: registro(q.get("che", ""))), "interruttori": ("Interruttori", interruttori), "moderazione": ("Moderazione", moderazione)}.get(v, ("Personaggi del forum", casa))
                corpo = corpo()
            self.manda(200, pagina(titolo, corpo, v, m, q.get("m") in MALE, rinfresca=giri))
        except No as x:
            self.male(404, str(x))
        except Exception as x:
            self.male(500, f"Errore del pannello: {type(x).__name__}")
            raise

    do_HEAD = do_GET

    def do_POST(self):
        if not self.ospite():
            return self.manda(421, "Host sconosciuto")
        o = urllib.parse.urlsplit(self.headers.get("Origin") or "")
        if not o.hostname or o.netloc != self.headers.get("Host"):
            return self.male(403, "La richiesta viene da un'altra pagina: non ho cambiato niente.")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n < 200_000:
                return self.male(413, "Il testo è troppo lungo.")
            f = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"), keep_blank_values=True)
            if not hmac.compare_digest(f.get("g", [""])[0].encode(), gettone().encode()):
                return self.male(403, "La pagina è vecchia: ricaricala e riprova. Non ho cambiato niente.")
            self.manda(303, "", Location=fai(f, self.server.sveglia))
        except (No, ValueError) as x:
            self.male(400, f"{x} Non ho cambiato niente: torna indietro col browser per ritrovare ciò che avevi scritto.")


def avvia(sveglia=None, porta: int = PORTA) -> ThreadingHTTPServer:
    s = ThreadingHTTPServer(("127.0.0.1", porta), Pannello)
    s.sveglia, s.daemon_threads = sveglia, True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


if __name__ == "__main__":
    A.semina()
    print(f"http://127.0.0.1:{avvia().server_address[1]}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        sys.exit()
