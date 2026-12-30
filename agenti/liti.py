"""Le liti. Nascono dalle antipatie e dai messaggi che si contestano, durano qualche botta e risposta e lasciano il segno nei rapporti. Anche con le persone vere.

Una lite è fra un personaggio e un altro, o fra un personaggio e una persona: mai due personaggi contro la stessa persona. Quando una persona chiede di smettere si smette, e per una settimana nessuno la provoca più.
Il tono e i limiti stanno in voce.py (LITIGA, NELLA_LITE). Questo file decide chi, con chi, quando comincia e quando finisce.
"""
import random
import re
import time

import archivio as A
import interruttori as I

SILENZIO = 3 * 3600          # una lite fra personaggi senza risposta per tre ore è finita
SILENZIO_PERSONA = 86400     # una persona può rispondere il giorno dopo
PACE = 7 * 86400             # chi ha detto basta
ACCENDE = .3                 # quanto spesso un messaggio può far nascere una lite, finché non si è arrivati a liti_al_giorno
A_FREDDO = .06               # quanto spesso se la prende con una persona che non l'ha provocato
PROVOCATO = .75              # e con una che l'ha provocato
MESSAGGI_PRIMA = 3           # chi si è appena iscritto non viene attaccato a freddo


def aperta(filo: int):
    """La lite in corso in una discussione, o None. Quelle rimaste senza risposta si chiudono qui."""
    if not I.si("liti"):
        return None
    r = A.riga("SELECT * FROM liti WHERE filo=? AND chiusa=0 ORDER BY id DESC LIMIT 1", filo)
    if r and time.time() - r["ultima"] > (SILENZIO_PERSONA if r["umano"] else SILENZIO):
        chiudi(r["id"])
        return None
    return r


def chiudi(i: int, come: int = 1) -> None:
    """come: 1 finita, 2 la persona ha chiesto di smettere."""
    with A.scrive() as c:
        c.execute("UPDATE liti SET chiusa=? WHERE id=?", (come, i))


def simpatia(p: dict, con: str) -> float:
    return A.valore("SELECT simpatia FROM rapporti WHERE chi=? AND con=?", p["id"], con) or 0


def in_pace(nome: str) -> bool:
    """Questa persona si lascia stare: ha chiesto di smettere da poco, sta già litigando con qualcuno, o per oggi ha litigato due volte."""
    ora = time.time()
    return bool(A.valore("SELECT count(*) FROM liti WHERE altro=? AND umano=1 AND (chiusa=2 AND ultima>? OR chiusa=0 AND ultima>?)", nome, ora - PACE, ora - SILENZIO_PERSONA)
                or A.valore("SELECT count(*) FROM liti WHERE altro=? AND umano=1 AND nata>?", nome, ora - 86400) >= 2)


def basta(filo: int, nome: str) -> None:
    """Una persona ha chiesto di smettere, o ci sta male."""
    ora = time.time()
    with A.scrive() as c:
        if not c.execute("UPDATE liti SET chiusa=2, ultima=? WHERE altro=? AND umano=1 AND chiusa=0", (ora, nome)).rowcount:
            c.execute("INSERT INTO liti(filo,uno,altro,umano,nata,ultima,tetto,chiusa) VALUES(?,'',?,1,?,?,0,2)", (filo, nome, ora, ora))


def scintilla(buoni: list, m: list):
    """(personaggio, il messaggio che gli ha fatto saltare i nervi) se fra personaggi nasce una lite adesso, o None. buoni: da G.adatti. m: i messaggi della discussione."""
    if not I.si("liti") or random.random() >= ACCENDE or (A.valore("SELECT count(*) FROM liti WHERE umano=0 AND nata>?", time.time() - 86400) or 0) >= float(A.imp("liti_al_giorno")):
        return None
    coppie, pesi = [], []
    for p, w in buoni:
        for i, x in list(enumerate(m))[-6:]:
            if x["umano"] or x["autore"].lower() == p["nick"].lower():
                continue
            contestato = x["mossa"] in ("obietta", "corregge", "ribatte", "prende posizione") and any(y["autore"].lower() == p["nick"].lower() for y in m[:i])
            peso = w * p["litiga"] * (max(0, -simpatia(p, x["autore"])) * 2 + .8 * contestato + (.1 if simpatia(p, x["autore"]) < 2 else 0))
            if peso > 0:
                coppie.append((p, x))
                pesi.append(peso)
    return random.choices(coppie, pesi)[0] if coppie else None


def se_la_prende(p: dict, m, clima: str) -> bool:
    """Se il personaggio p, che sta per rispondere al messaggio m di una persona, invece litiga. clima: come lo legge la regia."""
    if not I.si("liti") or not p["litiga"] or not float(A.imp("liti_al_giorno")) or clima == "basta" or in_pace(m["autore"]):
        return False
    s = simpatia(p, m["autore"])
    if clima == "acceso":
        caso = PROVOCATO
    elif (A.valore("SELECT count(*) FROM messaggi WHERE umano=1 AND autore=?", m["autore"]) or 0) <= MESSAGGI_PRIMA:
        return False
    else:
        caso = .4 if s <= -1 else 0 if s >= 2 else A_FREDDO
    return random.random() < caso * min(1.3, .4 + .3 * p["litiga"])


def comincia(filo: int, uno: str, altro: str, umano: bool) -> int:
    ora = time.time()
    with A.scrive() as c:
        return c.execute("INSERT INTO liti(filo,uno,altro,umano,nata,ultima,tetto) VALUES(?,?,?,?,?,?,?)", (filo, uno, altro, int(umano), ora, ora, random.randint(2, 4) if umano else random.choice([2, 3, 4, 4, 5, 6, 8]))).lastrowid


def tocca_a(l, m: list) -> tuple:
    """(chi deve rispondere, l'ultimo messaggio dell'altro) in una lite aperta. L'ultimo dei due che ha scritto aspetta."""
    suoi = [x for x in m if x["autore"].lower() in (l["uno"].lower(), l["altro"].lower())]
    if not suoi:
        return "", None
    u = suoi[-1]
    return (l["altro"] if u["autore"].lower() == l["uno"].lower() else l["uno"]), u


def finale(l) -> str:
    """Come si chiude la lite con questo messaggio, o "" se va avanti."""
    if l["battute"] + 1 < l["tetto"]:
        return ""
    return random.choices(["va", "ammette", "tregua"], [60, 15, 25])[0]


def scalda(p: dict, con: str, umano: bool, quanto: float, titolo: str) -> None:
    """Una lite cambia subito che cosa uno pensa dell'altro. Di una persona vera si scrive solo il fatto, mai un giudizio."""
    fatto = f"Avete litigato in \"{titolo[:120]}\"."
    muovi(p, con, umano, quanto, .2, fatto, fatto)


def muovi(p: dict, con: str, umano: bool, simpatia: float, confidenza: float, perche: str, pensa: str) -> None:
    """Un fatto sposta un rapporto, col suo motivo. Ciò che p pensava resta com'era: pensa vale solo se non ne pensava ancora niente."""
    v, ora = A.riga("SELECT * FROM rapporti WHERE chi=? AND con=?", p["id"], con), time.time()
    s, conf = max(-5, min(5, (v["simpatia"] if v else 0) + simpatia)), min(5, (v["confidenza"] if v else 0) + confidenza)
    pensa = (v["pensa"] if v else "") or pensa
    with A.scrive() as c:
        c.execute("INSERT INTO rapporti(chi,con,umano,simpatia,confidenza,pensa,cambiato) VALUES(?,?,?,?,?,?,?) ON CONFLICT(chi,con) DO UPDATE SET simpatia=excluded.simpatia, confidenza=excluded.confidenza, pensa=excluded.pensa, cambiato=excluded.cambiato",
                  (p["id"], con, int(umano), s, conf, pensa, ora))
        c.execute("INSERT INTO storia_rapporti(chi,con,quando,simpatia,confidenza,pensa,perche) VALUES(?,?,?,?,?,?,?)", (p["id"], con, ora, s, conf, pensa, perche))


def segna(i: int, p: dict, contro: str, umano: bool, titolo: str, come: str = "") -> None:
    """Un messaggio di lite è uscito: p l'ha scritto a contro. come: il finale, se era l'ultimo."""
    with A.scrive() as c:
        c.execute("UPDATE liti SET battute=battute+1, ultima=?, chiusa=? WHERE id=?", (time.time(), int(bool(come)), i))
    buono = come in ("ammette", "tregua")
    scalda(p, contro, umano, .4 if buono else -.3, titolo)
    altro = None if umano else A.persona(contro)
    if altro:
        scalda(altro, p["nick"], False, .5 if buono else -.6, titolo)


def calda():
    """La lite fra personaggi in corso da qualche parte, se è fresca: chi è stato attaccato risponde in pochi minuti."""
    return I.si("liti") and A.riga("SELECT l.* FROM liti l JOIN fili f ON f.id=l.filo WHERE l.chiusa=0 AND l.umano=0 AND l.battute>0 AND f.chiuso=0 AND l.ultima>? ORDER BY l.ultima DESC LIMIT 1", time.time() - 3600)


# Ciò che non passa nemmeno in una lite, qualunque cosa ne dica il modello che controlla.
MAI = re.compile(r"\b(ritardat[oaie]|mongoloid[ei]|handicappat[oaie]|minorat[oaie]|froci[oa]?|finocchi[oa]|ricchion[ei]|checc(a|he)|negr[oaie]|zingar[oaie]|terron[ei]|puttan[ae]|troi[ae]|zoccol[ae]|stupr\w+|ammazza(ti|rti|tevi)|"
                 r"ti ammazzo|ti (vengo|veniamo) a (cercare|prendere)|so dove (abiti|lavori)|devi morire|crepa|impiccati|sparati|buttati (sotto|dalla|dal))\b", re.I)
