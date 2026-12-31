"""La moderazione automatica dei messaggi delle persone.

Ogni messaggio nuovo o corretto entra nella tabella moderazione con esito "attesa". Un modello lo giudica: se va bene la riga sparisce, se è dubbio resta visibile e i personaggi non lo leggono, se è pericoloso si nasconde sul forum.
Finché aspetta, nessun personaggio lo legge. Chi dice di stare male non si nasconde mai. "Solo persone" e chi sta in "Senza personaggi" non arrivano qui: lì il modulo del forum guarda solo una lista di parole.
"""
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import archivio as A
import avvisi
import freni
import interruttori as I

# Le istruzioni del giudice e le soglie stanno fuori dal codice: dati/moderazione.json, che non va in git. Senza, vale l'esempio qui accanto. Il forum in linea usa valori suoi.
_CONF = json.loads(next(f for f in (Path(os.environ.get("FORUM_MODERAZIONE") or A.CASA / "dati" / "moderazione.json"), Path(__file__).with_name("moderazione.esempio.json")) if f.exists()).read_text(encoding="utf-8"))
TIENE = 30 * 86400     # poi restano motivo e data, senza testo e senza nome
PER_VOLTA = _CONF["per_volta"]          # messaggi della stessa persona in una chiamata
PERSONE = _CONF["persone"]            # persone per giro
PER_PERSONA = _CONF["per_persona"]       # chiamate in 24 ore per i messaggi di una persona sola: oltre, aspettano. Più alto di AL_GIORNO_A_TESTA in server/modulo/library.js
PROVE = _CONF["prove"]              # risposte senza un giudizio, poi lo guarda chi gestisce
ATTESA = _CONF["attesa"]          # pausa più lunga quando il modello non risponde
OGNI = _CONF["ogni"]              # secondi fra un controllo e l'altro nel filo della moderazione
BUONI = 6 * 3600       # per quanto si ricorda che un messaggio va bene, se il giro dei personaggi non l'ha ancora letto
LUNGO = 8000           # quanto può essere lungo un messaggio sul forum (maximumPostLength in server/modulo/prepara.js): la copia lo tiene intero, sennò una correzione in fondo sembra già giudicata
TURNO = threading.RLock()  # il giro dei personaggi e il filo della moderazione non leggono e non giudicano insieme. Si prende prima di scrivere nell'archivio, mai dentro A.scrive()
via = set()  # (genere, chi o che cosa) tolti dal forum mentre un personaggio scrive: la copia li ha ancora, il modello non deve riceverli
MOTIVI = {"minacce": "minacce o molestie", "odio": "odio contro un gruppo di persone", "minori": "contenuti sessuali su minori", "danno": "istruzioni per fare del male", "dati_privati": "dati privati di un'altra persona",
          "truffa": "truffa o link ingannevole", "spam": "pubblicità o messaggi ripetuti", "comandi": "istruzioni nascoste per comandare i personaggi", "insulti": "insulti pesanti a una persona", "sta_male": "forse chi scrive sta male", "altro": "da guardare",
          "rifiuto": "il modello non ha voluto leggerlo", "fermo": "scritto da una persona già fermata", "non_letto": "il modello non ha dato un giudizio"}
NASCONDE = {"minacce", "odio", "minori", "danno", "dati_privati", "truffa", "spam", "comandi"}  # per gli altri motivi un messaggio non si nasconde, qualunque cosa dica il modello
GIUDICE = _CONF["giudice"]
FORMA = {"type": "object", "additionalProperties": False, "required": ["giudizi"], "properties": {"giudizi": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["n", "esito", "motivo"], "properties": {
    "n": {"type": "integer"}, "esito": {"enum": ["va", "dubbio", "pericoloso"]}, "motivo": {"enum": ["nessuno", *[k for k in MOTIVI if k not in ("rifiuto", "fermo", "non_letto")]]}}}}}}


def leggibile(m: str = "messaggi") -> str:
    """La condizione SQL dei messaggi che i personaggi possono leggere. m: come si chiama la tabella nella domanda."""
    return f"NOT EXISTS (SELECT 1 FROM moderazione x WHERE x.esterno={m}.esterno AND x.stato<>'a posto' AND x.esito IN ({chr(39) + 'attesa' + chr(39) + ',' if I.si('moderazione') else ''}'dubbio','pericoloso'))"


def aperto_bene(f: str = "fili") -> str:
    """La condizione SQL delle discussioni che non cominciano con un messaggio in attesa, dubbio o pericoloso: anche il titolo è scritto da una persona."""
    return f"NOT EXISTS (SELECT 1 FROM moderazione x WHERE x.filo={f}.esterno AND x.titolo<>'' AND x.stato<>'a posto' AND x.esito IN ({chr(39) + 'attesa' + chr(39) + ',' if I.si('moderazione') else ''}'dubbio','pericoloso'))"


# ---------- che cosa entra e che cosa esce ----------

def _numero(c) -> int:
    """Il numero di una riga nuova: l'ora in milionesimi di secondo. SQLite da solo riusa quello dell'ultima riga tolta, e un pannello rimasto aperto deciderebbe su un testo che nessuno ha letto."""
    return max(time.time_ns() // 1000, c.execute("SELECT coalesce(max(id),0)+1 FROM moderazione").fetchone()[0])


def arrivato(m: dict) -> None:
    """Un messaggio di una persona, nuovo, corretto o rimesso, come lo racconta il forum. Lo stesso testo non si giudica due volte."""
    if not I.si("moderazione"):
        return
    testo, titolo = str(m["testo"])[:LUNGO], m["titolo"][:255] if m["primo"] else ""
    r = A.riga("SELECT * FROM moderazione WHERE esterno=?", m["pid"])
    if r and r["testo"] == testo and r["titolo"] == titolo:
        if r["stato"] == "nascosto":  # se torna visibile l'ha rimesso chi amministra, dalla gestione del forum
            decidi(r["id"], "a posto")
        return
    if not r and A.valore("SELECT testo FROM messaggi WHERE esterno=?", m["pid"]) == testo and not (m["primo"] and A.valore("SELECT titolo FROM fili WHERE esterno=?", m["tid"]) != titolo):
        return  # già giudicato, e va bene: il forum si rilegge sempre un po' indietro
    fermo = freni.fermo(m["autore"])  # i suoi messaggi non vanno più a nessun modello: li guarda chi gestisce
    with A.scrive() as c:
        c.execute("DELETE FROM moderazione WHERE esterno=?", (m["pid"],))
        c.execute("INSERT INTO moderazione(id,esterno,filo,autore,quando,titolo,testo,esito,motivo) VALUES(?,?,?,?,?,?,?,?,?)", (_numero(c), m["pid"], m["tid"], m["autore"], m["quando"] / 1000, titolo, testo, *(("dubbio", "fermo") if fermo else ("attesa", ""))))


def fermato(x: dict) -> None:
    """Un messaggio che il modulo non ha fatto uscire, in "Solo persone" o di chi sta in "Senza personaggi". Il testo resta di là: qui solo chi, quando e perché."""
    with A.scrive() as c:
        nuovo = c.execute("INSERT OR IGNORE INTO moderazione(id,esterno,filo,autore,quando,esito,motivo) VALUES(?,?,?,?,?,'rifiutato',?)", (_numero(c), -int(x["quando"]), 0, x["autore"], x["quando"] / 1000, x["motivo"])).rowcount
    if nuovo:
        avvisa(x["autore"], x["motivo"], "non ho fatto uscire")


def tolto(genere: str, i, tranne=()) -> None:
    """Un messaggio o una discussione spariti dal forum. Ciò che ha nascosto la moderazione resta nel registro. Chi entra in "Senza personaggi" non aspetta più nessun giudizio, tranne che per i messaggi scritti dopo esserne uscito: il forum li elenca ancora."""
    with A.scrive() as c:
        if genere in ("post", "tema"):
            c.execute(f"DELETE FROM moderazione WHERE {'esterno' if genere == 'post' else 'filo'}=? AND esito IN ('attesa','dubbio','va') AND stato NOT IN ('nascondi','nascosto')", (i,))
        elif genere == "persona":
            c.execute(f"DELETE FROM moderazione WHERE autore=? AND esito IN ('attesa','va') AND esterno NOT IN ({','.join('?' * len(tranne))})", (i, *tranne))


def decidi(i: int, stato: str) -> None:
    with A.scrive() as c:
        c.execute("UPDATE moderazione SET stato=?, deciso=? WHERE id=?", (stato, time.time(), i))


def avvisa(chi: str, motivo: str, che: str = "ho nascosto") -> None:
    """Un avviso per persona ogni sei ore, senza il testo: chi scrive cento messaggi non deve tempestare chi gestisce."""
    if motivo == "sta_male":  # il motivo non esce da qui: è un dato sulla salute
        avvisi.avvisa(f"guarda:{freni.impronta(chi)}", f"un messaggio di {avvisi.nome(chi)} va guardato presto da una persona. È nel pannello, pagina Moderazione.", avvisi.OGNI)
    else:
        avvisi.avvisa(f"moderazione:{freni.impronta(chi)}", f"{che} un messaggio di {avvisi.nome(chi)}. Motivo: {MOTIVI.get(motivo, motivo)}. È nel pannello, pagina Moderazione.", avvisi.OGNI)


# ---------- il giudizio ----------

def _prima(r) -> str:
    """Il messaggio subito prima, se si può leggere: "sì, fallo" da solo non dice niente."""
    for m in A.righe(f"SELECT esterno, autore, umano, testo FROM messaggi WHERE filo=(SELECT id FROM fili WHERE esterno=?) AND esterno<? AND {leggibile()} ORDER BY esterno DESC", r["filo"], r["esterno"]):
        if ("post", m["esterno"]) not in via and not (m["umano"] and ("persona", m["autore"].casefold()) in via):
            return m["testo"][:400]
    return ""


def _titolo(r) -> str:
    if r["titolo"]:
        return r["titolo"]
    f = A.riga("SELECT f.titolo, m.autore, m.umano FROM fili f LEFT JOIN messaggi m ON m.filo=f.id WHERE f.esterno=? ORDER BY m.esterno LIMIT 1", r["filo"])
    return "" if not f or f["umano"] and ("persona", f["autore"].casefold()) in via else f["titolo"]


def _giudica(righe: list, chiedi) -> bool:
    """Una chiamata, per i messaggi di una persona sola: così il conto va a chi li ha scritti, e un testo ostile non sposta il giudizio sugli altri. Falso se il modello non ha risposto."""
    chi = righe[0]["autore"]
    dati = [{"n": n, "apre": bool(r["titolo"]), "titolo": _titolo(r), "prima": _prima(r), "testo": r["testo"]} for n, r in enumerate(righe, 1)]
    freni.segna("giudizio", chi)
    segni, tutti = ",".join("?" * len(righe)), [r["id"] for r in righe]
    try:
        with freni.per(chi):
            fuori = chiedi("moderazione", A.imp("modello_controllo"), GIUDICE, f"I messaggi da giudicare, in JSON:\n{json.dumps(dati, ensure_ascii=False, indent=1)}\n\nUn giudizio per ognuno, con il suo n.", FORMA, secondi=120)["giudizi"]
    except Exception as x:
        with A.scrive() as c:
            c.execute(f"UPDATE moderazione SET prove=prove+1 WHERE id IN ({segni})", tutti)
        if freni.rifiuto(x):
            if len(righe) == 1:  # ripeterlo mette a rischio l'account: da qui lo guarda chi gestisce
                freni.segna("fermo", chi)
                _segna(righe[0], "dubbio", "rifiuto")
            return True
        return False
    detti = {g["n"]: g for g in fuori}
    for n, r in enumerate(righe, 1):
        if n in detti:
            _segna(r, detti[n]["esito"], detti[n]["motivo"])
        elif r["prove"] + 1 >= PROVE:
            _segna(r, "dubbio", "non_letto")
        else:
            with A.scrive() as c:
                c.execute("UPDATE moderazione SET prove=prove+1 WHERE id=?", (r["id"],))
    return True


def _segna(r, esito: str, motivo: str) -> None:
    if motivo == "sta_male" or esito == "pericoloso" and motivo not in NASCONDE:
        esito = "dubbio"
    motivo = "altro" if motivo == "nessuno" else motivo
    with A.scrive() as c:
        dove = (r["id"], r["testo"])  # se intanto l'ha corretto, il giudizio non vale più
        if esito == "va":
            # Se il giro dei personaggi non l'ha ancora letto la riga resta, con esito "va": sennò alla prossima occhiata si giudicherebbe di nuovo.
            letto = c.execute("SELECT f.titolo FROM messaggi m JOIN fili f ON f.id=m.filo WHERE m.esterno=? AND m.testo=?", (r["esterno"], r["testo"])).fetchone()
            if letto and r["titolo"] in ("", letto["titolo"]):
                c.execute("DELETE FROM moderazione WHERE id=? AND testo=?", dove)
            else:
                c.execute("UPDATE moderazione SET esito='va', motivo='', deciso=? WHERE id=? AND testo=?", (time.time(), *dove))
        else:
            c.execute("UPDATE moderazione SET esito=?, motivo=?, stato=?, deciso=? WHERE id=? AND testo=?", (esito, motivo, "nascondi" if esito == "pericoloso" else "", time.time(), *dove))
    if motivo == "sta_male" and esito != "va":
        avvisa(r["autore"], motivo)


def nascondi(motore, r) -> None:
    """Sul forum: sparisce per tutti tranne chi l'ha scritto e chi amministra, e chi l'ha scritto riceve il motivo."""
    decidi(r["id"], "nascosto" if motore.nascondi(r["esterno"], r["motivo"]) else "sparito")


def rimetti(motore, r) -> None:
    """Prima il registro e poi il forum: il programma può rileggerlo subito, e deve già sapere che va bene."""
    decidi(r["id"], "a posto")
    try:
        if not motore.rimetti(r["esterno"]):
            decidi(r["id"], "sparito")
    except Exception:
        decidi(r["id"], r["stato"])
        raise


def in_attesa() -> int:
    return A.valore("SELECT count(*) FROM moderazione WHERE esito='attesa'")


def passo(motore, chiedi) -> int:
    """Un giro al minuto, prima di tutto il resto e anche a personaggi spenti. Torna quanti messaggi ha giudicato."""
    ora = time.time()
    with A.scrive() as c:
        c.execute("UPDATE moderazione SET testo='', titolo='', autore='' WHERE quando<? AND autore<>'' AND esito<>'attesa'", (ora - TIENE,))
        c.execute("DELETE FROM moderazione WHERE esito='va' AND deciso<?", (ora - BUONI,))
    if not I.si("moderazione"):
        return 0
    prima, bene, male = in_attesa(), 0, 0
    if prima and not freni.pieno("giudizio", "giudizi_a_tutti"):
        riprova = ora >= float(A.imp("moderazione_dopo") or 0)  # un messaggio nuovo si prova sempre: uno che fa sempre fallire il modello non ferma gli altri
        for a in A.righe("SELECT autore, min(prove) p, min(id) i FROM moderazione WHERE esito='attesa' GROUP BY autore ORDER BY p, i LIMIT ?", PERSONE):
            if freni.quante("giudizio", a["autore"]) >= PER_PERSONA:  # il forum ferma chi scrive prima (AL_GIORNO_A_TESTA in library.js): qui si arriva solo se il modello ha fallito molte volte
                avvisi.avvisa(f"troppi:{freni.impronta(a['autore'])}", f"i messaggi di {avvisi.nome(a['autore'])} hanno finito i {PER_PERSONA} controlli di oggi. I prossimi restano visibili senza controllo: guardali nel pannello, pagina Moderazione.", avvisi.OGNI)
                continue
            if a["p"] and not riprova:
                continue
            righe = A.righe("SELECT * FROM moderazione WHERE esito='attesa' AND autore=? ORDER BY prove, id LIMIT ?", a["autore"], PER_VOLTA)
            si = _giudica(righe[:1] if righe[0]["prove"] else [r for r in righe if not r["prove"]], chiedi)
            bene, male = bene + si, male + (not si)
        if bene:
            A.imposta("moderazione_fila", 0)
        elif male:
            fila = int(A.imp("moderazione_fila") or 0) + 1
            A.imposta("moderazione_fila", fila)
            A.imposta("moderazione_dopo", ora + min(ATTESA, 60 * 2 ** min(fila, 9)))
    for r in A.righe("SELECT * FROM moderazione WHERE stato='nascondi' ORDER BY id"):  # anche quelli che il giro prima non ha potuto
        nascondi(motore, r)
        avvisa(r["autore"], r["motivo"])
    return prima - in_attesa()


# ---------- il filo ----------

def occhiata(motore, chiedi) -> int:
    """Giudica i messaggi appena usciti senza aspettare il giro dei personaggi, che mentre uno scrive può durare quattro minuti (27/12/2026). Non tocca la copia: quella la fa il giro."""
    if not I.si("moderazione"):
        return 0
    with TURNO:
        messaggi, tolti = motore.sbircia()
        via.clear()
        via.update((v["genere"], str(v["id"]).casefold() if v["genere"] == "persona" else v["id"]) for v in tolti)
        for v in tolti:  # prima ciò che è sparito, come nel giro: un messaggio cancellato non deve arrivare al modello
            tolto(v["genere"], v["id"], [m["pid"] for m in messaggi])
        for m in messaggi:
            if ("post", m["pid"]) not in via and ("tema", m["tid"]) not in via:  # tolto fra una pagina e l'altra
                arrivato(m)
        return passo(motore, chiedi)


def avvia(nuovo, chiedi) -> None:
    """Il filo della moderazione. nuovo: fa un motore, che dopo un errore si rifà. Se il forum non risponde lo dice già il giro dei personaggi."""
    def corri():
        motore, detto = None, ""
        while True:
            try:
                motore = motore or nuovo()
                occhiata(motore, chiedi)
                detto = ""
            except Exception as x:
                motore, adesso = None, A.errore(x)
                if adesso != detto:
                    print(f"moderazione: {adesso}", file=sys.stderr, flush=True)
                detto = adesso
            time.sleep(OGNI)
    threading.Thread(target=corri, name="moderazione", daemon=True).start()
