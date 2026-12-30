"""Quanto le persone possono far lavorare gli abbonamenti di chi gestisce il forum.

Il conto sta in una tabella sua, "tentate", e non nei messaggi: chi cancella un messaggio dopo la risposta, o i cui messaggi non ricevono mai risposta, consuma lo stesso.
Al posto del nome c'è la sua impronta, e dopo otto giorni la riga sparisce.
"""
import contextlib
import contextvars
import hashlib
import re
import time

import archivio as A

GIORNO = 86400
FERMO = 7 * GIORNO  # chi ha scritto una cosa che il modello rifiuta per le sue regole d'uso resta senza risposte per una settimana
TIENE = 31 * GIORNO  # poi una chiamata non dice più per chi è partita
CHIUSO = "chiuso"  # al posto dell'impronta di chi ha chiuso l'account, o di una chiamata vecchia
_PER = contextvars.ContextVar("per", default="")
RIFIUTO = re.compile(r"usage polic|violat\w* (?:our|the) .{0,40}polic", re.I)


def impronta(nick: str) -> str:
    return hashlib.sha256(nick.strip().casefold().encode()).hexdigest()[:16]


@contextlib.contextmanager
def per(nick: str):
    """Le chiamate ai modelli fatte qui dentro sono per questa persona: giro._chiedi scrive la sua impronta in uso.per."""
    prima = _PER.set(impronta(nick) if nick else "")
    try:
        yield
    finally:
        _PER.reset(prima)


def adesso_per() -> str:
    return _PER.get()


def segna(che: str, nick: str) -> None:
    ora = time.time()
    with A.scrive() as c:
        c.execute("DELETE FROM tentate WHERE quando<?", (ora - FERMO - GIORNO,))
        c.execute("INSERT INTO tentate(quando,che,chi) VALUES(?,?,?)", (ora, che, impronta(nick)))


def scorda() -> None:
    """Dopo un mese una chiamata non dice più per chi era: resta nel totale."""
    with A.scrive() as c:
        c.execute("UPDATE uso SET per=? WHERE per NOT IN ('',?) AND quando<?", (CHIUSO, CHIUSO, time.time() - TIENE))


def quante(che: str, nick: str = "", dentro: float = GIORNO) -> int:
    """Nelle ultime 24 ore, di una persona o di tutte."""
    return A.valore("SELECT count(*) FROM tentate WHERE che=? AND quando>? AND (?='' OR chi=?)", che, time.time() - dentro, nick, impronta(nick))


def pieno(che: str, tetto: str) -> bool:
    """Tutte insieme, le persone hanno già avuto quanto possono avere in un giorno."""
    return quante(che) >= float(A.imp(tetto))


def fermo(nick: str) -> bool:
    return quante("fermo", nick, FERMO) > 0


def rifiuto(x: BaseException) -> bool:
    """Il fornitore del modello ha rifiutato la richiesta per le sue regole d'uso: ripeterla mette a rischio l'account."""
    return bool(RIFIUTO.search(str(x)))


def allontana(f, m=None) -> None:
    """La discussione si chiude ai personaggi e il messaggio sparisce dalla copia, così non arriva più a nessun modello. m: il messaggio, o l'ultimo scritto da una persona."""
    m = m or A.riga("SELECT * FROM messaggi WHERE filo=? AND umano=1 ORDER BY id DESC LIMIT 1", f["id"])
    with A.scrive() as c:
        c.execute("UPDATE fili SET chiuso=1 WHERE id=?", (f["id"],))
        if m:
            c.execute("DELETE FROM messaggi WHERE id=?", (m["id"],))
    if m:
        segna("fermo", m["autore"])
    A.nota("fermo", f"il modello ha rifiutato la discussione {f['esterno']} per le sue regole d'uso: chiusa ai personaggi" + (f". Chi ha scritto il messaggio {m['esterno']} resta senza risposte per una settimana" if m else ""))
