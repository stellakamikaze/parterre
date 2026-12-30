"""Chi parla, dove, quando. Un passo al minuto: le risposte alle persone arrivate alla loro ora (vedi sorte()), poi le notizie, poi le chiacchiere."""
import datetime
import functools
import json
import math
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor

import archivio as A
import avvisi
import freni
import interruttori as I
import liti as L
import moderazione as M
import notizie as N
import video
import voce as V

# Quanto è vivo il forum a ogni ora, come in un forum italiano: la mattina presto, la pausa pranzo, la sera.
VITA = [.5, .3, .15, .15, .2, .4, .8, 1.1, 1.2, 1.1, 1.0, 1.1, 1.3, 1.4, 1.1, .9, .9, 1.0, 1.2, 1.3, 1.5, 1.7, 1.5, 1.0]
VITA_FESTA = [1.0, .7, .4, .2, .15, .2, .3, .5, .8, 1.1, 1.3, 1.3, 1.1, 1.0, 1.1, 1.2, 1.2, 1.2, 1.2, 1.2, 1.4, 1.6, 1.6, 1.3]  # ci si alza tardi e si sta su fino a tardi
FESTE = {(1, 1), (6, 1), (25, 4), (1, 5), (2, 6), (15, 8), (1, 11), (8, 12), (25, 12), (26, 12)}
PRESTO, TARDI = (90, 1200), (1500, 36000)  # secondi fra il messaggio di una persona vera e la risposta, quando arriva presto e quando arriva tardi
# Un ritmo naturale: chi scrive non va automaticamente al centro. Per ogni messaggio: quanto spesso ha una risposta sua, e quanto spesso quella risposta arriva presto.
SORTE = {"lite": (1, .8), "nome": (.92, .65), "apre": (.85, .5), "chiede": (.75, .45), "dice": (.45, .35)}
SMETTI = re.compile(r"\b(basta|smett\w+|lasciami|lasciatemi)\b", re.I)  # le Regole del forum promettono che chi lo scrive viene ascoltato
IN_PIU = 2                   # quanti messaggi in più dura una discussione per ognuno che ci scrive una persona
RICERCHE = 3                 # quante volte si cerca sul web in una discussione fra personaggi; per rispondere a una persona non c'è limite, oltre ai tetti
TENTATIVI = 3                # poi una persona vera resta senza risposta, invece di costare a ogni minuto
VERA = " (persona vera, iscritta al forum)"
PAUSA = 25 * 60              # lo stesso personaggio non scrive due volte in meno di così, salvo che lo chiamino
PAUSA_QUI = 4 * 60           # ma se è sul forum in quel momento sì: il tempo di leggere e battere
CALDO, FREDDO = 1.4, .7      # un messaggio appena uscito ne chiama altri; dopo dieci minuti di silenzio il forum si raffredda
ERRORI_STOP = 5              # chiamate ai modelli fallite di fila: il forum si spegne da solo


def ora_di(p: dict, h: int) -> bool:
    a, b = p["orari"]
    return a <= h < b if a < b else h >= a or h < b


def vita_del(g: datetime.date) -> list:
    return VITA_FESTA if g.weekday() > 4 or (g.day, g.month) in FESTE else VITA


@functools.lru_cache(maxsize=40000)  # quindici giorni per personaggio, e ne nasce uno al giorno
def _visite(nick: str, orari: tuple, quanto: float, g: datetime.date) -> tuple:
    r, vita, ore = random.Random(f"{nick} {g}"), vita_del(g), [h for h in range(24) if ora_di({"orari": orari}, h)]
    if quanto <= 0 or not ore or r.random() < .15:
        return ()
    quanto *= random.Random(nick).lognormvariate(-.18, .6)  # c'è chi è sempre lì e chi passa di rado, e resta così nel tempo
    mezzanotte, fuori = datetime.datetime.combine(g, datetime.time()).timestamp(), []
    for _ in range(min(7, 1 + int(r.expovariate(1 / (2 * quanto))))):
        da = mezzanotte + (r.choices(ore, [vita[h] for h in ore])[0] + r.random()) * 3600
        fuori.append((da, da + 60 * min(90, max(5, r.lognormvariate(math.log(20), .6)))))
    return tuple(fuori)


def visite(p: dict, g: datetime.date) -> tuple:
    """(da, a) di ogni volta che un personaggio passa dal forum quel giorno: poche, di venti minuti circa, nelle sue ore. Un giorno su sette non passa. Le decide la sorte dal nome e dalla data, quindi non si scrivono da nessuna parte."""
    return _visite(p["nick"], tuple(p["orari"]), float(p["chiacchiera"]), g)


def presenti_ora() -> set:
    """Chi è sul forum in questo momento, in minuscolo."""
    ora, g = time.time(), datetime.date.fromtimestamp(time.time())
    return {p["nick"].lower() for p in persone() if any(da <= ora < a for x in (g, g - datetime.timedelta(1)) for da, a in visite(p, x))}


def giornata(g: datetime.date) -> float:
    """Ci sono giorni pieni e giorni fiacchi. In media fa uno."""
    return min(1.6, max(.6, random.Random(f"giornata {g}").lognormvariate(-.03, .25)))


def nominati(testo: str, gente: list) -> list:
    """Chi di questi personaggi è chiamato per nome nel testo."""
    return [p for p in gente if re.search(rf"(?<!\w){re.escape(p['nick'])}(?!\w)", testo, re.I)]


def che_cosa_e(gruppo: list, m: list) -> str:
    """La voce di SORTE per i messaggi che una persona ha scritto di seguito. m: tutta la discussione."""
    testo, u = "\n".join(x["testo"] for x in gruppo), gruppo[-1]
    if SMETTI.search(testo) and len(testo.split()) <= 15 or A.valore("SELECT count(*) FROM liti WHERE filo=? AND altro=? AND umano=1 AND chiusa<>2 AND ultima>?", u["filo"], u["autore"], u["quando"] - 86400):
        return "lite"
    if nominati(testo, persone()):
        return "nome"
    return "apre" if gruppo[0]["id"] == m[0]["id"] else "chiede" if "?" in testo or video.trova(testo) else "dice"


def sorte(gruppo: list, m: list):
    """Dopo quanti secondi si risponde a una persona, contati dall'ultimo dei suoi messaggi di seguito. None: nessuno le risponde, e il discorso va avanti. La decide il numero del messaggio, quindi non si scrive da nessuna parte e non cambia a ogni giro."""
    r, (si, subito) = random.Random(f"sorte {gruppo[-1]['id']}"), SORTE[che_cosa_e(gruppo, m)]
    risponde, presto, z = r.random() < si, r.random() < subito, r.gauss(0, 1)
    if not risponde:
        return None
    (a, b), mediana, quanto = (PRESTO, 300, .7) if presto else (TARDI, 7200, .8)
    return min(b, max(a, mediana * math.exp(quanto * z)))


def maschere(testo: str) -> list:
    """(come cercarlo, il nome, il nome finto) di ogni persona vera citata nel testo. Un nome cortissimo può essere anche una parola: vale solo dove è per forza un nome."""
    veri = [r[0] for r in A.righe("SELECT autore n FROM messaggi WHERE umano=1 UNION SELECT con FROM rapporti WHERE umano=1 UNION SELECT autore FROM moderazione WHERE autore<>''")]
    fuori = []
    for n in sorted(veri, key=len, reverse=True):
        e = re.escape(n)
        cerca = re.compile(rf"(?<!\w){e}(?!\w)" if len(n) > 3 else rf"(?<![\w]){e}(?= \(persona vera)|(?<=@){e}(?!\w)|(?m:(?<=^- ){e}(?=: ))", re.I)
        if cerca.search(testo):
            fuori.append((cerca, n, f"Persona{len(fuori) + 1}"))
    return fuori


def scopri(x, m: list):
    """Nella risposta del modello rimette i nomi veri."""
    if isinstance(x, str):
        for _, n, finto in reversed(m):  # Persona12 prima di Persona1
            x = re.sub(rf"\bPersona\s?{finto[7:]}\b", lambda _: n, x, flags=re.I)
        return x
    return {k: scopri(v, m) for k, v in x.items()} if isinstance(x, dict) else [scopri(v, m) for v in x] if isinstance(x, list) else x


def chiedi(genere: str, modello: str, sis: str, testo: str, forma: dict, **k) -> dict:
    """L'unica porta verso i modelli. I nomi utente delle persone vere non escono da qui: al modello arriva Persona1, Persona2."""
    m = maschere(f"{sis}\n{testo}")
    for cerca, _, finto in m:
        sis, testo = cerca.sub(finto, sis), cerca.sub(finto, testo)
    return scopri(_chiedi(genere, modello, sis, testo, forma, **k), m)


def _chiedi(genere: str, modello: str, sis: str, testo: str, forma: dict, **k) -> dict:
    t, esito = time.time(), "ok"
    m, _, s = modello.partition(":")
    try:
        return V.chiedi(m, s or "low", sis, testo, forma, **({"secondi": 420, **k} if k else {}))
    except Exception as x:
        esito = f"errore: {str(x)[:200]}"
        x.in_uso = True  # l'avviso parte da qui: demone.Freno non ne manda un altro
        A.nota("modello", f"{genere}, {modello}: {A.errore(x)}")
        raise
    finally:
        with A.scrive() as c:
            c.execute("INSERT INTO uso(quando,genere,modello,secondi,esito,costo,per) VALUES(?,?,?,?,?,?,?)", (t, genere, modello, time.time() - t, esito, V.SPESA.ultima, freni.adesso_per()))


def nudo(n: str) -> str:
    """Il nome senza l'avviso "persona vera" che si aggiunge per il modello."""
    return re.sub(r"\s*\((?:persona vera|IA)[^)]*\)\s*$", "", n).strip()


def oggi() -> float:
    return datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()


def modello_di(p: dict) -> str:
    """Ogni personaggio tiene il suo modello: anche questo li rende diversi. Dal pannello si può scegliere."""
    lista = [x for x in A.imp("modello_voce").split(",") if x]
    return p["modello"] or lista[p["id"] % len(lista)]


def tono(s: float) -> str:
    return "ti sta molto simpatico" if s >= 3 else "ti sta simpatico" if s >= 1 else "non ti dice niente" if s > -1 else "ti sta antipatico" if s > -3 else "non lo sopporti"


def vita(p: dict, presenti: list = ()) -> str:
    """Ciò che il personaggio si porta dietro: come sta, che cosa pensa di chi c'è, che cosa ricorda di loro e degli ultimi giorni."""
    pezzi, da = [], V.giorni_qui(p)
    if 0 <= da < V.NUOVO_PER:
        pezzi.append(f"SEI NUOVO QUI: ti sei iscritto {'oggi' if not da else 'ieri' if da == 1 else f'{da} giorni fa'} e gli altri li stai conoscendo. Non parlare come se sapessi chi sono o che cosa si è detto in passato. Che sei nuovo non lo annunci: si capisce, o lo dici una volta se serve.")
    if p["adesso"]:
        pezzi.append(f"IN QUESTI GIORNI: {p['adesso']}")
    r = [A.riga("SELECT * FROM rapporti WHERE chi=? AND con=?", p["id"], n) for n in dict.fromkeys(presenti) if n.lower() != p["nick"].lower()]
    r = [x for x in r if x and x["pensa"]]
    if r:
        pezzi.append("CHI C'È QUI E CHE COSA NE PENSI (si sente dal tono, non dichiararlo):\n" + "\n".join(f"- {x['con']}: {tono(x['simpatia'])}. {x['pensa']}" for x in r))
    if i := idee_di(p, 4):
        pezzi.append("IDEE CHE TI SEI FATTO DISCUTENDO QUI (dove dicono altro da come la pensavi, vale l'idea nuova; se non c'entrano, non tirarle fuori):\n" + "\n".join(f"- {x['adesso']}" for x in i))
    nomi = [n.lower() for n in presenti]
    m = [x for x in A.righe("SELECT * FROM ricordi WHERE chi=? ORDER BY id DESC LIMIT 60", p["id"]) if not x["con"] or x["con"].lower() in nomi][:6]
    if m:
        pezzi.append("CHE COSA RICORDI (tiralo fuori solo se viene naturale):\n" + "\n".join(f"- {datetime.date.fromtimestamp(x['quando']):%d/%m}: {x['testo']}" for x in reversed(m)))
    return "\n\n".join(pezzi) + "\n\n" if pezzi else ""


def idee_di(p: dict, quante: int, altrove: str = "") -> list:
    """Le idee che un personaggio si è fatto discutendo, dalla più nuova (le scrive rapporti.py). altrove: il titolo della discussione di adesso; restano solo quelle nate in un'altra e usate meno di tre volte, o diventano una parabola buona per tutto."""
    return [dict(x) for x in A.righe("SELECT i.* FROM idee i LEFT JOIN fili f ON f.id=i.filo WHERE i.chi=? AND i.superata=0 AND (?='' OR coalesce(f.titolo,'')<>? AND (SELECT count(*) FROM messaggi m WHERE m.idea=i.id)<3) ORDER BY i.id DESC LIMIT ?", p["id"], altrove, altrove, quante)]


def documenta(n: dict) -> dict:
    """Cerca sul web che cosa si sa oltre all'articolo, una volta sola per notizia. Al modello arriva solo la notizia, mai la discussione: ciò che scrive una persona non finisce in un motore di ricerca. Se la ricerca va male si parla lo stesso, con il solo articolo."""
    if n["dossier"] or not I.si("ricerche"):
        return n
    try:
        d = chiedi("dossier", A.imp("modello_dossier"), V.CERCA, f"Oggi è il {V.oggi()}.\n\n{V.materiale(n, 9000)}Prepara il materiale.", V.DOSSIER, web=True)
    except Exception as x:
        A.nota("dossier", f"{n['titolo'][:80]}: {str(x)[:200]}")
        return n
    d["fatti"] = solo_veri(d["fatti"])
    N.salva_dossier(n["id"], d)
    return {**n, "dossier": d}


def solo_veri(fatti: list) -> list:
    """I fatti la cui pagina esiste e si può citare."""
    with ThreadPoolExecutor(6) as e:
        buone = list(e.map(N.citabile, [x["url"] for x in fatti]))
    return [{k: V.a_modo(x[k]) if k != "url" else x[k] for k in x} for x, ok in zip(fatti, buone) if ok]


def in_vista(m: list, per: int = 0) -> tuple:
    """I messaggi che i modelli leggono interi, il primo e gli ultimi quattordici, e quelli dei personaggi rimasti in mezzo. per: un messaggio che si legge intero anche se è rimasto indietro, perché gli si risponde tardi. Senza i secondi il 26/12/2026 lo stesso consiglio è uscito tre volte in una discussione di 44 messaggi."""
    return m[:1] + [x for x in m[1:-14] if x["id"] == per] + m[1:][-14:], [x for x in m[1:-14] if not x["umano"]]


def materia(f, saltati: list = ()):
    """Ciò che si sa in una discussione: la notizia col suo dossier, i fatti cercati strada facendo, i video linkati dalle persone, i messaggi che non stanno più in vista. None se non c'è niente."""
    n, suoi, visti = N.di(f["notizia"]), json.loads(f["dossier"] or "{}").get("fatti") or [], video.di(f["id"])
    if visti:
        n = {**(n or {"titolo": "", "testo": "", "dossier": {}}), "video": visti}
    if saltati:
        n = {**(n or {"titolo": "", "testo": "", "dossier": {}}), "saltati": [(x["autore"], " ".join(x["testo"].split())) for x in saltati]}
    if not suoi:
        return n
    n = n or {"titolo": "", "testo": "", "dossier": {}}
    return {**n, "dossier": {**n["dossier"], "fatti": (n["dossier"].get("fatti") or []) + suoi}}


def cercabile(domanda: str, filo: list) -> bool:
    """La domanda va in rete solo se parla dell'argomento: niente nomi di persone vere, niente recapiti, niente frasi copiate dai loro messaggi."""
    d = domanda.strip()
    if not 8 <= len(d) <= 300 or maschere(d) or re.search(r"@|\bPersona\s?\d|\d{6,}", d):
        return False
    pezzi = lambda x: {tuple(w[i:i + 7]) for w in [re.findall(r"\w+", x.lower())] for i in range(len(w) - 6)}
    return not any(pezzi(d) & pezzi(t) for n, t in filo if n.endswith(VERA))


def approfondisci(f, notizia, domanda: str, filo: list) -> tuple:
    """Cerca sul web la domanda di chi sta per scrivere. Torna (la materia coi fatti nuovi, i loro numeri). Al modello che cerca arriva solo la domanda, mai la discussione. Se va male si risponde lo stesso."""
    if not cercabile(domanda, filo):
        if domanda.strip():
            A.nota("dossier", "una domanda non è andata in rete: poteva riguardare una persona")
        return notizia, []
    prima = [x["url"] for x in ((notizia or {}).get("dossier") or {}).get("fatti") or []]
    try:
        trovati = [x for x in solo_veri(chiedi("ricerca", A.imp("modello_dossier"), V.CERCA_RISPOSTA, f"Oggi è il {V.oggi()}. La domanda: {domanda.strip()}", V.TROVATI, web=True)["fatti"]) if x["url"] not in prima]
    except Exception as x:
        A.nota("dossier", f"ricerca per una risposta: {str(x)[:200]}")
        return notizia, []
    d = json.loads(A.valore("SELECT dossier FROM fili WHERE id=?", f["id"]) or "{}")
    d = {"fatti": (d.get("fatti") or []) + trovati, "ricerche": d.get("ricerche", 0) + 1}
    with A.scrive() as c:
        c.execute("UPDATE fili SET dossier=? WHERE id=?", (json.dumps(d, ensure_ascii=False), f["id"]))
    n = materia(A.riga("SELECT * FROM fili WHERE id=?", f["id"]), in_vista(filo_di(f["id"]))[1])
    return n, list(range(len(prima) + 1, len(prima) + len(trovati) + 1))


def regia(notizia, filo: list, titolo: str, chi: list, per: int = 0, usati: list = (), lite=None, lascia: list = ()) -> dict:
    """Chi scrive il prossimo messaggio, a chi e di che genere; che cosa porta lo decide lui (sceglie), salvo in una lite. {} se la discussione non ha più niente da dire. usati: i generi dei messaggi di prima; gli ultimi due non si ripetono, o tutti si contestano a catena. lite: vedi V.compito_regia; chi ha un nome solo, e il messaggio risponde a quello che l'ha fatto arrabbiare. lascia: i numeri dei messaggi di persone che per ora nessuno raccoglie."""
    parole, generi = V.misura(a_persona=filo[per - 1][1] if per else ""), [g for g in V.GENERI if g not in list(usati)[-2:] and not (g in ("obietta", "corregge", "ribatte") and set(list(usati)[-2:]) & {"obietta", "corregge", "ribatte"} and random.random() < .6)]
    if lite:
        generi, parole = ["litiga"], random.choice([random.randint(5, 20), random.randint(15, 45), random.randint(30, 80)])
    idee = [] if lite else [x for p in chi for x in idee_di(p, 3)]
    r = chiedi("regia", A.imp("modello_regia"), V.REGISTA, V.compito_regia(notizia, filo, titolo, chi, generi, parole, per, lite, lascia, idee), V.regia_di([p["nick"] for p in chi], generi, lite))
    if r["finita"] and not per and not lite:
        return {}
    a = lite["n"] if lite else per or r["risponde_a"]
    return {**r, "risponde_a": a if 0 < a <= len(filo) and a not in lascia else 0, "parole": parole, "lite": lite, "lascia": list(lascia), "persona": bool(per)}


def sceglie(p: dict, notizia, filo: list, piano: dict, titolo: str = "") -> dict:
    """Chi scrive decide che cosa porta, che cosa cercare prima e se mettere alla prova un'idea nata altrove: completa il piano della regia. Non tocca un piano che lo dice già (una lite, un congedo).
    Ciò che ricorda delle persone vere qui non lo legge: la domanda che ne esce va in rete."""
    if "porta" in piano:
        return piano
    idee = idee_di(p, 3, titolo)
    r = chiedi("intenzione", modello_di(p), V.sistema(p, vita(p, [n for n, _ in filo if not n.endswith(VERA)])), V.compito_scelta(p, notizia, filo, piano, titolo, idee), V.scelta_di(idee))
    i = r.get("idea") or 0
    piano.update(porta=r["porta"], cerca=r["cerca"], idea=idee[i - 1] if 0 < i <= len(idee) else None, scelto=True)
    return piano


def titola(p: dict, testo: str, come: dict, usciti: list) -> str:
    """Il titolo di un messaggio già scritto. Fra quelli buoni sceglie la sorte: il primo è sempre il più ovvio. Se in due volte non ne esce uno, cambia forma. usciti: gli ultimi titoli, dal più nuovo."""
    for _ in (1, 2, 3):
        while come["titolo"] == "numero" and not re.search(r"\d", testo):
            come.update(V.forma_titolo(come["tipo"]))
        sis, compito = V.compito_titolo(p, testo, come, usciti)
        visti = V.titoli_chiari(chiedi("titolo", modello_di(p), sis, compito, V.SEI_TITOLI))
        buoni = [x for x in visti if not V.difetto_titolo(x, testo, come, usciti)]
        if buoni:
            return random.choice(buoni)
        come.update(V.forma_titolo(come["tipo"], [f"/{come['titolo']}"]))
    return ""


def scrivi(p: dict, notizia, filo: list, piano=None, titolo: str = "", citati: list = ()) -> dict:
    """Un messaggio pronto e controllato, o None. citati: gli indirizzi già messi nella discussione, che non si ripetono. piano "apre" apre una discussione, nel modo che dice la sorte o in quello di V.apertura(); senza piano lo fa la regia, con questa persona sola. Se il piano non dice che cosa porta, lo decide lei prima di scrivere. Due tentativi: il secondo sa che cosa non andava."""
    apre = piano == "apre" or isinstance(piano, dict) and "tipo" in piano
    come = (piano if isinstance(piano, dict) else V.apertura(V.DA_NOTIZIA, recenti())) if apre else None
    usciti = [x["titolo"] for x in A.righe("SELECT titolo FROM fili WHERE titolo<>'' AND " + M.aperto_bene() + " ORDER BY id DESC LIMIT 15")] if apre else []
    aperti = [x["testo"] for x in A.righe("SELECT testo FROM messaggi WHERE mossa='apre' ORDER BY id DESC LIMIT 3")] if apre else []
    if not apre:
        piano = sceglie(p, notizia, filo, piano or regia(notizia, filo, titolo, [p], len(filo)), titolo)
    sis = V.sistema(p, vita(p, [nudo(n) for n, _ in filo]))
    base = V.compito_apertura(p, notizia, come) if apre else V.compito_risposta(p, notizia, filo, piano, titolo)
    gia = [x["testo"] for x in A.righe("SELECT testo FROM messaggi WHERE umano=0 ORDER BY id DESC LIMIT 500")]
    suoi = [x["testo"] for x in A.righe("SELECT testo FROM messaggi WHERE umano=0 AND autore=? ORDER BY id DESC LIMIT 4", p["nick"])]
    if suoi:  # senza vederli ripete a ogni messaggio lo stesso attacco e lo stesso intercalare
        base += "\n\nI TUOI ULTIMI MESSAGGI SUL FORUM, anche altrove. Questo comincia in un altro modo e non riusa le loro parole tipiche:\n" + "\n".join(f"- {x[:160]}" for x in suoi)
    fatti = ((notizia or {}).get("dossier") or {}).get("fatti") or []
    indirizzi = {i: x["url"] for i, x in enumerate(fatti, 1) if x["url"] not in citati}
    if notizia and notizia.get("link") and not apre and notizia["link"] not in citati:  # chi apre ha già il link all'articolo in fondo
        indirizzi[0] = notizia["link"]
    indirizzi.update({n: u for n, v, m, _ in V.punti_video((notizia or {}).get("video") or []) for u in [video.al_minuto(v["url"], m)] if u not in citati})
    lite = not apre and piano.get("lite")
    chiesto = not apre and not lite and 0 < piano["risponde_a"] <= len(filo) and video.trova(filo[piano["risponde_a"] - 1][1]) and any(n > 100 for n in indirizzi)
    if chiesto:
        base += "\n\nCHI TI HA SCRITTO HA LINKATO UN VIDEO E VUOLE SAPERE CHE COSA NE PENSI. Si deve capire che l'hai visto: nomina il video, prendi un passaggio preciso e di' se ti convince e perché, col link al minuto (un numero da 101 in su) sulle parole giuste."
    da_confrontare = [x for i, x in enumerate(filo, 1) if not lite or i != lite["n"]]  # in una lite si rinfacciano le parole dell'altro
    nota = ""
    for _ in (1, 2):
        r = chiedi("apertura" if apre else "risposta", modello_di(p), sis, base + nota, V.MESSAGGIO)
        segnato, usati = V.collega(V.a_modo(r["testo"]), indirizzi)
        t = V.senza_link(segnato)
        guaio, nome = V.difetto(t, p, da_confrontare, notizia, gia) or apre and V.difetto_apertura(t, come, aperti) or lite and L.MAI.search(t) and "c'è un insulto o una minaccia che non passa nemmeno in una lite", ""
        if not guaio and chiesto and not any(n > 100 for n in usati):
            guaio = "ti hanno linkato un video e non citi nessun passaggio: prendine uno preciso, col link al minuto"
        if not guaio and apre:
            nome = titola(p, t, come, usciti)
            guaio = "" if nome else "non se ne ricava un titolo: dev'essere più concreto"
        if not guaio:
            visto = V.materiale(notizia, 7000) + ("LA DISCUSSIONE\n" + V.righe_filo(filo) if filo else "")
            verso = f", che apre la discussione. Gli è stato chiesto: {V.TIPI[come['tipo']][2]}" if apre else f", in risposta al numero [{piano['risponde_a']}]" if piano["risponde_a"] else ""
            c = chiedi("controllo", A.imp("modello_controllo"), V.CONTROLLORE, f"{visto}\n\nOggi è il {V.oggi()}. IL MESSAGGIO DA CONTROLLARE, di {p['nick']} ({p['chi']}){verso}\n{nome}\n{segnato}" + (f"\n\n{V.CONTROLLO_LITE}" if lite else ""), V.CONTROLLO)
            guaio = "" if c["va"] else c["motivo"]
            if not guaio and not apre and not lite and re.match(r"\W*nessuno\b", c.get("legame", ""), re.I):  # la prova della battuta tolta
                guaio = "starebbe uguale sotto un'altra discussione: parti da ciò che è stato scritto qui e facci qualcosa"
        if not guaio:
            f = r.get("fonte") or 0
            return {"testo": t, "segnato": segnato, "indirizzi": usati, "titolo": nome, "come": come and f"{come['tipo']}/{come['titolo']}", "risponde_a": 0 if apre else piano["risponde_a"], "mossa": "apre" if apre else piano["genere"], "idea": 0 if apre or not piano.get("idea") else piano["idea"]["id"], "modello": modello_di(p),
                    "fonte": fatti[f - 1] if 0 < f <= len(fatti) and not usati else None}
        umani = any(n.endswith(VERA) for n, _ in filo)  # il motivo e il messaggio possono riportare parole di una persona: nel registro no
        A.nota("scartato", f"{p['nick']}: " + ("in una discussione con una persona vera, il testo non si conserva" if umani else f"{guaio} · {t[:200]}"))
        nota = f"\n\nIl messaggio che avevi scritto non va: {guaio}. Era: \"{t[:900]}\". Scrivilo da capo senza quel difetto."
    return None


# ---------- chi tocca ----------

def persone() -> list:
    return [A.scheda(r) for r in A.righe("SELECT * FROM persone WHERE attivo=1")]


def pieni() -> set:
    """Chi nelle ultime 24 ore ha già scritto quanto può: non parla più, nemmeno se lo chiamano."""
    n = float(A.imp("messaggi_per_personaggio"))
    return {r["autore"].lower() for r in A.righe("SELECT autore, count(*) n FROM messaggi WHERE umano=0 AND quando>? GROUP BY autore", time.time() - 86400) if r["n"] >= n} if n else {p["nick"].lower() for p in persone()}


def adatti(sezione: str, presenti: list, ultimo: str, chiamati: str = "") -> list:
    """(persona, peso) di chi può parlare adesso in un filo."""
    h, ora, fuori = datetime.datetime.now().hour, time.time(), []
    recenti = {r["autore"].lower(): (r["n"], r["u"]) for r in A.righe("SELECT autore, count(*) n, max(quando) u FROM messaggi WHERE umano=0 AND quando>? GROUP BY autore", ora - 86400)}
    volte = {n.lower(): presenti.count(n) for n in presenti}
    colmi, qui = pieni(), presenti_ora()
    for p in persone():
        n = p["nick"].lower()
        chiamato = bool(chiamati) and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", chiamati.lower())
        if n in colmi or n == ultimo.lower() or not chiamato and (not ora_di(p, h) or ora - recenti.get(n, (0, 0))[1] < (min(PAUSA, PAUSA_QUI) if n in qui else PAUSA)):
            continue
        if p["chiacchiera"] <= 0 and not chiamato:
            continue
        peso = (p["chiacchiera"] or 1) * (3 if sezione in p["temi"] else .35) / (1 + .35 * recenti.get(n, (0, 0))[0])
        peso *= {0: 1, 1: 1.3, 2: .7, 3: .35}.get(volte.get(n, 0), .12)
        if n in qui and volte.get(n):  # è tornato a vedere chi gli ha risposto: di qui nascono i botta e risposta
            peso *= 2.5
        legami = [A.riga("SELECT simpatia, confidenza FROM rapporti WHERE chi=? AND con=?", p["id"], x) for x in set(presenti)]
        peso *= 1 + sum((abs(x["simpatia"]) + x["confidenza"]) / 12 for x in legami if x)  # si risponde a chi si vuole bene e a chi si sopporta male
        fuori.append((p, peso * (12 if chiamato else 1)))
    return fuori


def filo_di(f: int) -> list:
    """I messaggi di una discussione che i personaggi possono leggere: mancano quelli che la moderazione non ha ancora giudicato, o non ha passato."""
    return A.righe(f"SELECT * FROM messaggi WHERE filo=? AND {M.leggibile()} ORDER BY id", f)


def candidati(buoni: list, quanti: int = 8, qui: set = frozenset()) -> list:
    """Chi la regia può scegliere: pochi, presi a sorte secondo il peso, così non parlano sempre gli stessi. qui: chi è sul forum adesso passa davanti, e gli altri arrivano solo fino a quattro nomi in tutto."""
    if qui:
        dentro = candidati([x for x in buoni if x[0]["nick"].lower() in qui], quanti)
        return dentro + candidati([x for x in buoni if x[0]["nick"].lower() not in qui], max(0, 4 - len(dentro)))
    buoni, fuori = list(buoni), []
    while buoni and len(fuori) < quanti:
        i = random.choices(range(len(buoni)), [x[1] for x in buoni])[0]
        fuori.append(buoni.pop(i)[0])
    return fuori


def rispondi(f, motore, per=None) -> int:
    """Un messaggio in un filo. per: il messaggio di una persona vera a cui si deve rispondere."""
    m = filo_di(f["id"])
    if not m:
        return 0
    if not per and L.aperta(f["id"]) and (i := ribatti(f, m, motore)) is not None:
        return i
    scelti, saltati = in_vista(m, per["id"] if per else 0)
    lascia = [] if per else [i for i, x in enumerate(scelti, 1) if x["umano"] and not x["risposto"]]  # la loro risposta arriva quando dice sorte(), o non arriva
    u = per or next((x for x in reversed(m) if not x["umano"] or x["risposto"]), m[-1])
    buoni = adatti(f["sezione"], [x["autore"] for x in m], (m[-1] if per else u)["autore"], u["testo"])
    if not buoni:
        return 0
    filo = [(x["autore"] + (VERA if x["umano"] else ""), x["testo"][:1600]) for x in scelti]
    n = next((i for i, x in enumerate(scelti, 1) if x["id"] == per["id"]), len(scelti)) if per else 0
    chi, notizia = candidati(buoni, qui=frozenset() if per else presenti_ora()), materia(f, saltati)
    if per:  # se una persona si rivolge a qualcuno per nome, risponde lui
        chi = nominati(per["testo"], [p for p, _ in buoni]) or chi
    lite, piano = L.aperta(f["id"]), None
    if per and lite and lite["umano"] and lite["altro"].lower() == per["autore"].lower() and (p := A.persona(lite["uno"])) and p["attivo"] and p["nick"].lower() not in pieni():
        piano = regia(notizia, filo, f["titolo"], [p], n, lite={"contro": filo[n - 1][0], "n": n, "umano": True, "fine": L.finale(lite), "primo": False})
        if piano["clima"] == "basta":
            piano = None
        else:
            chi = [p]
    scocca = None if per or lite else L.scintilla([x for x in buoni if x[0] in chi], scelti)
    if scocca:
        chi, n = [scocca[0]], next(i for i, x in enumerate(scelti, 1) if x["id"] == scocca[1]["id"])
        piano = regia(notizia, filo, f["titolo"], chi, 0, lite={"contro": filo[n - 1][0], "n": n, "umano": False, "fine": "", "primo": True})
    piano = piano or regia(notizia, filo, f["titolo"], chi, n, [x["mossa"] for x in m], lascia=lascia)
    if per and piano["clima"] == "basta":
        L.basta(f["id"], per["autore"])
        piano["parole"] = min(piano["parole"], 25)
        if len(filo) < 3:  # la discussione è appena nata: qualcosa le si risponde
            sceglie(next(x for x in chi if x["nick"] == piano["chi"]), notizia, filo, piano, f["titolo"])
        piano.update(porta=f"Lascia cadere la discussione, con garbo e senza tornare sull'argomento. {piano.get('porta', '')}".strip(), cerca="", idea=None, scelto=False)
    elif per and not piano["lite"] and L.se_la_prende(p := next(x for x in chi if x["nick"] == piano["chi"]), per, piano["clima"]):
        chi = [p]
        piano = regia(notizia, filo, f["titolo"], chi, n, lite={"contro": filo[n - 1][0], "n": n, "umano": True, "fine": "", "primo": True})
        if piano["clima"] == "basta":  # riletto meglio: non si attacca chi sta male
            L.basta(f["id"], per["autore"])
            piano = regia(notizia, filo, f["titolo"], chi, n, [x["mossa"] for x in m])
    if not piano:
        with A.scrive() as c:  # la regia dice che non c'è altro: il filo si riapre da solo se scrive una persona
            c.execute("UPDATE fili SET tetto=? WHERE id=?", (len(m) - (m[-1]["mossa"] == "chiede") - IN_PIU * sum(x["umano"] for x in m), f["id"]))
        return 0
    return porta(f, m, scelti, filo, notizia, next(x for x in chi if x["nick"] == piano["chi"]), piano, motore, per)


def ribatti(f, m: list, motore):
    """Il prossimo messaggio di una lite aperta fra due personaggi. None se per questa volta parla qualcun altro: uno su cinque è un terzo che si mette in mezzo."""
    l = L.aperta(f["id"])
    if l["umano"]:
        return None  # a una persona si risponde solo quando scrive lei
    nome, suo = L.tocca_a(l, m)
    p = A.persona(nome) if nome else None
    if not p or not p["attivo"] or random.random() < .2 or not ora_di(p, datetime.datetime.now().hour) or nome.lower() in pieni():
        return None
    scelti, saltati = in_vista(m)
    n = next((i for i, x in enumerate(scelti, 1) if x["id"] == suo["id"]), 0)
    if not n:
        L.chiudi(l["id"])  # la discussione è andata avanti senza di loro
        return None
    filo, notizia = [(x["autore"] + (VERA if x["umano"] else ""), x["testo"][:1600]) for x in scelti], materia(f, saltati)
    piano = regia(notizia, filo, f["titolo"], [p], 0, lite={"contro": suo["autore"], "n": n, "umano": False, "fine": L.finale(l), "primo": False})
    return porta(f, m, scelti, filo, notizia, p, piano, motore)


def porta(f, m: list, scelti: list, filo: list, notizia, p: dict, piano: dict, motore, per=None) -> int:
    """Dalla regia al forum: chi scrive decide che cosa portare, cerca se serve, scrive, pubblica, e se era una lite ne tiene il conto."""
    sceglie(p, notizia, filo, piano, f["titolo"])
    if piano["cerca"] and I.si("ricerche") and (per or json.loads(f["dossier"] or "{}").get("ricerche", 0) < RICERCHE):
        notizia, piano["nuovi"] = approfondisci(f, notizia, piano["cerca"], filo)
    citati = [u for x in m for u in x["registro"].split("\n") if u]
    r = scrivi(p, notizia, filo, piano, f["titolo"], [] if per else citati)  # a una persona il link si dà anche se è già uscito più su
    if not r:
        return 0
    a = scelti[r["risponde_a"] - 1] if r["risponde_a"] > 1 or per else None  # rispondere al primo messaggio è rispondere alla discussione
    r["fonte"] = da_citare(r, [] if per else citati)
    est = motore.rispondi(p, f["esterno"], r["segnato"], a["esterno"] if a is not None else None, a["autore"] if a is not None else "", r["fonte"], r["indirizzi"])
    if per or a is not None and a["umano"]:
        risposto(m, (per or a)["id"])
    i, lite = registra(f["id"], est, p["nick"], r), piano.get("lite")
    if lite:
        contro, l = scelti[lite["n"] - 1]["autore"], L.aperta(f["id"])
        L.segna(l["id"] if l else L.comincia(f["id"], p["nick"], contro, lite["umano"]), p, contro, lite["umano"], f["titolo"], lite["fine"])
    return i


def di_seguito(m: list, i: int) -> list:
    """I messaggi che una persona ha scritto uno dopo l'altro, senza nessuno in mezzo, attorno a quello con questo id: si leggono come uno solo."""
    k = next(j for j, x in enumerate(m) if x["id"] == i)
    da = a = k
    while da and m[da - 1]["autore"].lower() == m[k]["autore"].lower():
        da -= 1
    while a + 1 < len(m) and m[a + 1]["autore"].lower() == m[k]["autore"].lower():
        a += 1
    return m[da:a + 1]


def risposto(m: list, i: int) -> None:
    """Quel messaggio ha avuto la sua risposta, e con lui quelli della stessa persona scritti subito prima."""
    with A.scrive() as c:
        for x in di_seguito(m, i):
            if x["id"] <= i:
                c.execute("UPDATE messaggi SET risposto=1 WHERE id=?", (x["id"],))


def da_citare(r: dict, gia: list):
    """Il link va sotto a chi afferma, e una volta sola per discussione: sotto una domanda, o ripetuto a ogni messaggio, è rumore."""
    return r["fonte"] if r["fonte"] and r["mossa"] != "chiede" and r["fonte"]["url"] not in gia else None


def registra(filo: int, esterno, nick: str, r: dict) -> int:
    with A.scrive() as c:
        i = c.execute("INSERT INTO messaggi(esterno,filo,autore,testo,quando,mossa,modello,idea,registro) VALUES(?,?,?,?,?,?,?,?,?)", (esterno, filo, nick, r["testo"], time.time(), r["mossa"], r["modello"], r.get("idea") or 0, "\n".join([*(r.get("indirizzi") or {}).values(), *([r["fonte"]["url"]] if r.get("fonte") else [])]))).lastrowid
        c.execute("UPDATE fili SET ultimo=? WHERE id=?", (time.time(), filo))
    return i


def tetto() -> int:
    """Quanto dura una discussione: quasi tutte poco, qualcuna tantissimo."""
    return max(2, min(40, round(random.lognormvariate(math.log(7), .75))))


def recenti() -> list:
    """Le ultime aperture, nella forma tipo/titolo: la prossima deve essere diversa."""
    return [x for x in A.imp("aperture").split(",") if x]


def affollate() -> dict:
    """Quante discussioni ha avuto ogni sezione negli ultimi tre giorni."""
    return {r["sezione"]: r["n"] for r in A.righe("SELECT sezione, count(*) n FROM fili WHERE titolo<>'' AND nato>? GROUP BY sezione", time.time() - 3 * 86400)}


def chi_apre(tema: str = "", minimo: int = 1):
    """Chi apre la prossima discussione: di rado chi l'ha fatto da poco, più spesso chi si interessa di una sezione rimasta vuota. tema: solo chi segue quella sezione."""
    h, colmi, piene = datetime.datetime.now().hour, pieni(), affollate()
    chi = [p for p in persone() if p["apre"] >= minimo and ora_di(p, h) and p["nick"].lower() not in colmi and (not tema or tema in p["temi"])]
    qui = presenti_ora()
    chi = [p for p in chi if p["nick"].lower() in qui] or chi
    ultimi = {r["autore"].lower(): r["n"] for r in A.righe("SELECT autore, count(*) n FROM messaggi WHERE mossa='apre' AND quando>? GROUP BY autore", time.time() - 3 * 86400)}
    pesi = [(x["apre"] or 1) * (1 + sum(not piene.get(t) for t in x["temi"])) / (1 + 2 * ultimi.get(x["nick"].lower(), 0)) for x in chi]
    return random.choices(chi, pesi)[0] if chi else None


def pubblica_apertura(motore, p: dict, sezione: str, r: dict, n=None, dossier=None) -> int:
    ed, em = motore.apri(p, sezione, r["titolo"], r["segnato"], n, r["fonte"], r["indirizzi"])
    with A.scrive() as c:
        f = c.execute("INSERT INTO fili(esterno,sezione,titolo,notizia,nato,ultimo,tetto,dossier) VALUES(?,?,?,?,?,?,?,?)",
                      (ed, sezione, r["titolo"], n["id"] if n else None, time.time(), time.time(), tetto() * (2 if r["come"].startswith("raccolta") else 1), json.dumps(dossier, ensure_ascii=False) if dossier else "")).lastrowid
    A.imposta("aperture", ",".join([*recenti(), r["come"]][-8:]))
    return registra(f, em, p["nick"], r)


def spunto(motore) -> int:
    """Una discussione che non nasce da una notizia: una domanda, un elenco da allungare, una cosa spiegata, una chiacchiera al bar."""
    piene = affollate()
    sezioni = [s for s in A.P.SEZIONI if s[0] != "notizie"]
    s = random.choices(sezioni, [1 / (1 + 2 * piene.get(x[0], 0)) for x in sezioni])[0]
    p = chi_apre(s[0], 0)  # una domanda la fa anche chi non porta mai notizie
    if not p:
        return 0
    come = V.apertura(V.AL_BAR if s[0] == "bar" else V.SENZA_NOTIZIA, recenti())
    usciti = [r["titolo"] for r in A.righe("SELECT titolo FROM fili WHERE titolo<>'' AND " + M.aperto_bene() + " ORDER BY id DESC LIMIT 40")]
    x = random.choice(chiedi("spunto", A.imp("modello_regia"), V.SPUNTI, V.compito_spunto(p, s, come, usciti), V.IDEE)["idee"])  # fra cinque sceglie la sorte: la prima è sempre la più ovvia
    come["tema"], d = x["idea"], None
    if x["cerca"].strip() and I.si("ricerche") and come["tipo"] != "bar" and cercabile(x["cerca"], []):
        try:
            d = {"fatti": solo_veri(chiedi("ricerca", A.imp("modello_dossier"), V.CERCA_RISPOSTA, f"Oggi è il {V.oggi()}. La domanda: {x['cerca'].strip()}", V.TROVATI, web=True)["fatti"]), "ricerche": 1}
        except Exception as g:
            A.nota("dossier", f"ricerca per uno spunto: {str(g)[:200]}")
    r = scrivi(p, {"titolo": "", "testo": "", "dossier": d} if d and d["fatti"] else None, [], come)
    return pubblica_apertura(motore, p, s[0], r, None, d) if r else 0


def apri(motore) -> int:
    """Un personaggio guarda le notizie del momento e, se una gli interessa, la porta."""
    p, come, piene = chi_apre(), V.apertura(V.DA_NOTIZIA, recenti()), affollate()
    if not p:
        return 0
    lista = N.vetrina(p["temi"], 30, [s for s, _, _ in A.P.SEZIONI if not piene.get(s)])
    if len(lista) < 3:
        return 0
    v = chiedi("scelta", A.imp("modello_controllo"), "Scegli la notizia che una persona porterebbe in un forum.",
               f"LA PERSONA: {p['nick']}. {p['chi']} {p['sa']}\n\nLE NOTIZIE DI OGGI\n" + "\n".join(f"{i}. [{x['tema']}] {x['titolo']} ({x['testata']}{', ne parlano in ' + str(x['quante']) if x['quante'] > 1 else ''}). {x['sommario'][:180]}" for i, x in enumerate(lista, 1))
               + "\n\nNel forum si è già parlato di: " + "; ".join(r["titolo"] for r in A.righe("SELECT titolo FROM fili WHERE " + M.aperto_bene() + " ORDER BY id DESC LIMIT 25"))
               + "\n\nQuale porterebbe? Scegli quella su cui la gente avrebbe più da dire: una decisione, un conflitto, una cosa che cambia per molti, una scoperta che si presta a essere capita male. Meglio se riguarda chi vive in Italia. Mai pubblicità, liste di acquisti, oroscopi, offerte, delitti privati, lutti di sconosciuti, annunci di una mostra o di un evento, recensioni di un solo prodotto" + (". Questa volta è una segnalazione al volo: va bene, anzi meglio, una cosa piccola, strana o curiosa. " if come["tipo"] == "segnala" else ", curiosità senza conseguenze. ") +
               f"Sezioni dove non si è aperto niente da giorni: {', '.join(s for s, _, _ in A.P.SEZIONI if s != 'bar' and not piene.get(s)) or 'nessuna'}. A parità di interesse scegli una notizia per una di quelle. "
               "Mai un tema di cui si è già parlato. In numero scrivi 0 se nessuna va bene.",
               {"type": "object", "additionalProperties": False, "required": ["numero", "sezione"], "properties": {"numero": {"type": "integer"}, "sezione": {"enum": [s for s, _, _ in A.P.SEZIONI if s != "bar"]}}})
    if not 0 < v["numero"] <= len(lista):
        return 0
    n = N.prepara(lista[v["numero"] - 1])
    if not n:
        return 0
    n = documenta(n)
    r = scrivi(p, n, [], come)
    if not r:
        N.segna(n["id"], "scartata")
        return 0
    i = pubblica_apertura(motore, p, v["sezione"], r, n)
    N.segna(n["id"], "usata")
    return i


# ---------- il passo ----------

def da_rispondere() -> tuple:
    """(filo, messaggio) di una persona vera a cui adesso si risponde, o (None, None). Se e quando lo dice sorte(); più messaggi di fila della stessa persona hanno una risposta sola, all'ultimo. Chi ne scrive cento non fa partire cento risposte."""
    if not I.si("risposte") or freni.pieno("risposta", "risposte_a_tutti"):
        return None, None
    avute = {r["autore"].lower(): r["n"] for r in A.righe("SELECT autore, count(*) n FROM messaggi WHERE umano=1 AND quando>? AND risposto=1 GROUP BY autore", oggi())}
    for m in A.righe(f"SELECT m.* FROM messaggi m JOIN fili f ON f.id=m.filo WHERE {M.leggibile('m')} AND {M.aperto_bene('f')} AND f.chiuso=0 AND m.umano=1 AND m.tentativi<? AND m.quando BETWEEN ? AND ? AND m.risposto=0 ORDER BY m.id", TENTATIVI, time.time() - 86400, time.time() - PRESTO[0]):
        if max(avute.get(m["autore"].lower(), 0), freni.quante("risposta", m["autore"])) < float(A.imp("risposte_per_persona")) and not freni.fermo(m["autore"]):
            filo = filo_di(m["filo"])
            gruppo = di_seguito(filo, m["id"])
            ultimo, dopo = gruppo[-1], sorte(gruppo, filo)
            if dopo is not None and time.time() - ultimo["quando"] > dopo and ultimo["tentativi"] < TENTATIVI:  # si conta dall'ultimo: se sta ancora scrivendo si aspetta
                return A.riga("SELECT * FROM fili WHERE id=?", m["filo"]), ultimo
    return None, None


def filo_vivo(qui: set = frozenset()):
    """Una discussione dove c'è ancora da dire: più spesso quelle fresche, e mai due giorni dopo l'ultima parola. Quella aperta da una persona ci entra quando un personaggio le ha risposto, e non passa davanti alle altre. qui: chi è sul forum adesso, che guarda prima dove gli hanno risposto."""
    ora, pesi = time.time(), []
    letti = f"(SELECT * FROM messaggi WHERE {M.leggibile()})"
    fili = A.righe("SELECT f.*, (SELECT count(*) FROM messaggi WHERE filo=f.id) n, (SELECT count(*) FROM messaggi WHERE filo=f.id AND umano=1) persone, (SELECT group_concat(lower(autore), char(10)) FROM (SELECT autore FROM messaggi WHERE filo=f.id ORDER BY id)) autori, (SELECT mossa='chiede' FROM messaggi WHERE filo=f.id ORDER BY id DESC LIMIT 1) domanda, (SELECT count(*) FROM liti WHERE filo=f.id AND chiusa=0 AND umano=0) lite FROM fili f WHERE chiuso=0 AND ultimo>? AND ".replace("FROM messaggi", f"FROM {letti}") + M.aperto_bene("f"), ora - 2 * 86400)
    vivi = [f for f in fili if f["n"] > f["persone"] and (f["n"] < f["tetto"] + IN_PIU * f["persone"] + (f["domanda"] or 0) or f["lite"])]  # una discussione non si chiude su una domanda senza risposta
    for f in vivi:
        pesi.append(math.exp(-(ora - f["ultimo"]) / 14400) * (2.2 if f["n"] < 3 else 1) * (3 if f["domanda"] else 1) * (8 if f["lite"] else 1) + (.3 if f["domanda"] else .02))
        if qui:
            autori = f["autori"].split("\n")
            pesi[-1] *= .1 if qui == {autori[-1]} else 3 if qui & (set(autori) - {autori[-1]}) else 1
    return random.choices(vivi, pesi)[0] if vivi else None


def presenze() -> float:
    """Minuti che i personaggi passano sul forum in un giorno, tutti insieme: la media delle ultime due settimane."""
    g = datetime.date.fromtimestamp(time.time())
    return sum(a - da for p in persone() for x in range(1, 15) for da, a in visite(p, g - datetime.timedelta(x))) / 60 / 14


def ritmo(qui: set) -> float:
    """Probabilità di un messaggio in questo minuto: cresce con chi c'è, e con quanto è fresco l'ultimo messaggio. Se non c'è nessuno il forum tace."""
    g, minuti = datetime.date.fromtimestamp(time.time()), presenze()
    if L.calda():  # in una lite si risponde subito, anche se a quell'ora ci sono solo loro due
        return .3
    if not qui or not minuti:
        return 0
    fresco = time.time() - (A.valore("SELECT max(quando) FROM messaggi") or 0) < 600
    return min(.35, float(A.imp("messaggi_al_giorno")) * giornata(g) * len(qui) / minuti * (CALDO if fresco else FREDDO))


def troppi_errori() -> bool:
    """Le ultime chiamate dall'accensione sono tutte fallite."""
    u = A.righe("SELECT esito FROM uso WHERE quando>? ORDER BY id DESC LIMIT ?", float(A.imp("riacceso") or 0), ERRORI_STOP)
    return len(u) == ERRORI_STOP and all(r["esito"].startswith("errore") for r in u)


def passo(motore) -> str:
    """Un minuto di forum. Torna che cosa ha fatto."""
    with M.TURNO:  # la moderazione gira anche in un filo suo
        motore.leggi()
        M.passo(motore, chiedi)  # prima di tutto, e anche a personaggi spenti
    if A.imp("acceso") != "1":
        return "in pausa"
    if troppi_errori():
        A.imposta("acceso", 0)
        A.nota("errore", f"forum spento da solo: {ERRORI_STOP} chiamate ai modelli fallite di fila")
        avvisi.avvisa("spento", f"i personaggi si sono spenti da soli dopo {ERRORI_STOP} chiamate ai modelli fallite di fila. Si riaccendono dal pannello.")
        return "spento per troppi errori"
    if A.valore("SELECT count(*) FROM uso WHERE quando>?", oggi()) >= float(A.imp("chiamate_al_giorno")):
        return "tetto di chiamate raggiunto"
    v = video.passo(chiedi)  # prima di rispondere si guarda
    if v:
        return v
    f, m = da_rispondere()
    if f:
        prima = A.valore("SELECT count(*) FROM uso")
        try:
            with freni.per(m["autore"]):
                fatto = rispondi(f, motore, m)
            if fatto:
                return "risposta a una persona vera"
        except V.Ferma as x:
            if not freni.rifiuto(x):
                raise
            freni.allontana(f, m)
            return "una discussione chiusa: il modello l'ha rifiutata"
        finally:
            if A.valore("SELECT count(*) FROM uso") > prima:  # se nessuno era sveglio non conta: si riprova quando qualcuno arriva
                freni.segna("risposta", m["autore"])
                with A.scrive() as c:
                    c.execute("UPDATE messaggi SET tentativi=tentativi+1 WHERE id=?", (m["id"],))
    qui, adesso = presenti_ora(), datetime.datetime.fromtimestamp(time.time())
    if random.random() >= ritmo(qui):
        return ""
    vita = vita_del(adesso.date())
    parte, f = giornata(adesso.date()) * sum(vita[:adesso.hour + 1]) / sum(vita), filo_vivo(qui)
    fatte = A.valore("SELECT count(*) FROM fili WHERE notizia IS NOT NULL AND nato>?", oggi())
    spunti = A.valore("SELECT count(*) FROM fili f WHERE notizia IS NULL AND nato>? AND EXISTS (SELECT 1 FROM messaggi WHERE filo=f.id AND mossa='apre')", oggi())
    mancano = [k for k, n, q in (("notizia", fatte, "notizie_al_giorno"), ("spunto", spunti, "spunti_al_giorno")) if n < float(A.imp(q)) * parte]
    if mancano and I.si("notizie") and (not f or random.random() < .5):
        if random.choice(mancano) == "spunto":
            return "spunto" if spunto(motore) else "nessuno spunto adatto"
        return "notizia" if apri(motore) else "nessuna notizia adatta"
    try:
        return "risposta" if f and rispondi(f, motore) else ""
    except V.Ferma as x:
        if not freni.rifiuto(x) or not f["persone"]:
            raise
        freni.allontana(f)
        return "una discussione chiusa: il modello l'ha rifiutata"
