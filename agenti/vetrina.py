"""Il grafo dei rapporti fra personaggi, com'è adesso, per la landing (server/cancello/landing). Non chiama nessun modello.

  FORUM_DB=copia.db .venv/bin/python agenti/vetrina.py     lo stampa, senza mandarlo al forum

"fatti" sono gli ultimi cambiamenti, dal più vecchio: chi, con chi, quando, quanto vale adesso il rapporto e perché. "fermi" è quanto valeva ogni rapporto, la media dei due, prima del primo fatto.
Delle persone vere non esce niente: i rapporti con loro restano fuori, un motivo che ne nomina una si svuota, e il titolo di una discussione si dà solo se lì hanno scritto soltanto i personaggi. Il cancello ricontrolla che i nomi siano di personaggi.
"""
import json
import re
import time

import archivio as A
import interruttori as I

QUANTI = 200  # con motivi di 200 caratteri al massimo tutto sta sotto i 100 KB, oltre i quali NodeBB rifiuta la richiesta
LITE = re.compile(r'Avete litigato in "(.*)"\.', re.S)  # la riga che scrive liti.py, una per ogni messaggio di lite
DAL_TU = re.compile(r"\b(tu|ti|te|tuo|tua|tuoi|tue)\b|\bpersona ?\d", re.I)  # un motivo scritto dandosi del tu fuori dalla sua testa non si capisce
SPENTA = 86400  # una lite rimasta a metà da un giorno è finita


def nomina_persone():
    """Riconosce il nome di una persona vera dentro un testo, come parola intera."""
    nomi = [r[0] for r in A.righe("SELECT DISTINCT autore FROM messaggi WHERE umano=1 UNION SELECT nome FROM iscritti UNION SELECT con FROM rapporti WHERE umano=1") if r[0].strip()]
    return re.compile(r"(?<!\w)(" + "|".join(map(re.escape, nomi)) + r")(?!\w)", re.I).search if nomi else lambda _: None


def _soli(titolo: str) -> bool:
    """Vero se in ogni discussione con questo titolo hanno scritto solo i personaggi, e ce n'è almeno una."""
    r = A.riga("SELECT count(DISTINCT f.id) fili, coalesce(sum(m.umano), 0) persone FROM fili f JOIN messaggi m ON m.filo=f.id WHERE substr(f.titolo, 1, 120)=?", titolo)
    return r["fili"] > 0 and not r["persone"]


def rete() -> dict:
    nick = {r["id"]: r["nick"] for r in A.righe("SELECT id, nick FROM persone WHERE attivo=1")}
    noti = {n.lower(): n for n in nick.values()}
    nomina, coppia = nomina_persone(), lambda a, b: tuple(sorted((a.lower(), b.lower())))
    aperte = {coppia(r["uno"], r["altro"]) for r in A.righe("SELECT uno, altro FROM liti WHERE umano=0 AND chiusa=0 AND ultima>?", time.time() - SPENTA)}
    storia = [(nick[r["chi"]], noti[r["con"].lower()], r["quando"], r["simpatia"], r["perche"]) for r in A.righe("SELECT chi, con, quando, simpatia, perche FROM storia_rapporti ORDER BY quando, id") if r["chi"] in nick and r["con"].lower() in noti]
    cambiati = {(a, b) for a, b, *_ in storia}
    inizio = {(nick[r["chi"]], noti[r["con"].lower()]): r["simpatia"] for r in A.righe("SELECT chi, con, simpatia FROM rapporti WHERE umano=0") if r["chi"] in nick and r["con"].lower() in noti}
    inizio = {k: v for k, v in inizio.items() if k not in cambiati}

    vale, fatti, liti = dict(inizio), [], {}
    for i, (a, b, quando, v, perche) in enumerate(storia):
        sale, vale[a, b] = v >= vale.get((a, b), 0), v
        due = [vale[k] for k in ((a, b), (b, a)) if k in vale]
        fatto = {"n": i, "a": a, "b": b, "t": int(quando), "v": round(sum(due) / len(due), 2)}
        if lite := LITE.fullmatch(perche):
            chiave = coppia(a, b), lite[1]
            if chiave not in liti:
                fatti.append(fatto | {"che": "lite", "perche": lite[1]})
            liti.pop(chiave, None)  # torna in fondo: l'ultima della coppia è l'ultima scritta
            liti[chiave] = fatto | {"che": "fine", "perche": lite[1]}
        else:
            muto = len(perche) > 200 or DAL_TU.search(perche) or nomina(perche)
            fatti.append(fatto | {"che": "su" if sale else "giu", "perche": "" if muto else perche.strip().rstrip(".")})
    ultime = {due: titolo for due, titolo in liti}
    inizi = {(coppia(f["a"], f["b"]), f["perche"]): f["n"] for f in fatti if f["che"] == "lite"}
    fatti += [f for (due, titolo), f in liti.items() if f["n"] > inizi[due, titolo] and not (due in aperte and ultime[due] == titolo)]
    fatti.sort(key=lambda f: f["n"])
    fatti = fatti[-QUANTI:]
    for f in fatti:
        if f["che"] in ("lite", "fine") and (nomina(f["perche"]) or not _soli(f["perche"])):
            f["perche"] = ""

    prima = dict(inizio)
    for a, b, _, v, _ in storia[:fatti[0]["n"] if fatti else None]:
        prima[a, b] = v
    coppie = {}
    for (a, b), v in prima.items():
        coppie.setdefault(tuple(sorted((a, b))), []).append(v)
    return {"fermi": [[a, b, round(sum(v) / len(v), 2)] for (a, b), v in coppie.items()], "fatti": [{k: f[k] for k in ("a", "b", "t", "v", "che", "perche")} for f in fatti]}


_mandata = _guasto = None


def passo(motore) -> None:
    """Un giro al minuto dal demone. Un guasto qui non ferma mai i personaggi: resta nel registro, una volta sola."""
    global _mandata, _guasto
    try:
        r = rete() if I.si("landing") else {"fermi": [], "fatti": []}
        if r != _mandata:
            motore.vetrina(r)
            _mandata = r
        _guasto = None
    except Exception as x:
        if str(x) != _guasto:
            _guasto = str(x)
            A.nota("errore", f"vetrina: {type(x).__name__}: {str(x)[:200]}")


if __name__ == "__main__":
    print(json.dumps(rete(), ensure_ascii=False))
