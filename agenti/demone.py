"""Il forum che va avanti da solo: un passo al minuto, i feed ogni mezz'ora, il diario di notte, la vita una volta a settimana, un personaggio nuovo al giorno, i messaggi privati quando non c'è altro. Nello stesso processo c'è il pannello.

  .venv/bin/python agenti/demone.py            demone e pannello (http://127.0.0.1:8798)
  .venv/bin/python agenti/demone.py --passo    un minuto solo, e dice che cosa ha fatto

Interruttore: impostazione "acceso", dal pannello. Da spento legge ancora chi ha tolto un messaggio o chiuso l'account, porta sul forum le presentazioni cambiate, e i soli modelli che chiama sono quelli della moderazione, se il suo interruttore è acceso (interruttori.py).
"""
import datetime
import fcntl
import sys
import threading
import time

import archivio as A
import avvisi
import giro as G
import interruttori as I
import moderazione
import nascite
import nodebb
import notizie as N
import privati
import rapporti as R
import scorta
import vetrina
from archivio import errore

FEED = 30 * 60
NOTTE = range(3, 7)
MASSIMA = 3600
FILA_AVVISO = 4  # circa sette minuti: un aggiornamento del forum lo spegne per quattro, e non deve avvisare
FILA_STOP = 10  # errori di fila del demone (forum che non risponde): si spegne


def notte() -> str:
    """Un personaggio per volta: prima i diari di chi ha scritto, in ordine a sorte (la prima idea su una discussione è di chi rilegge per primo), poi la vita di chi ha oggi il suo giorno."""
    adesso = datetime.datetime.now()
    if adesso.hour not in NOTTE:
        return ""
    giorno = adesso.date().isoformat()
    for che, fai, chi in (("diario", R.digerisci, "SELECT p.* FROM persone p WHERE attivo=1 AND EXISTS (SELECT 1 FROM messaggi m WHERE m.autore=p.nick AND m.umano=0 AND m.digerito=0) ORDER BY random()"),
                          ("vita", R.vita_nuova, f"SELECT * FROM persone WHERE attivo=1 AND id%7={adesso.weekday()} ORDER BY id")):
        for r in A.righe(chi):
            if A.imp(f"{che}:{r['id']}") == giorno:
                continue
            A.imposta(f"{che}:{r['id']}", giorno)  # prima, così un errore non si ripete tutta la notte sulla stessa persona
            fai(A.scheda(r))
            return f"{che} di {r['nick']}"
    return ""


def minuto(motore) -> str:
    if A.imp("acceso") == "1":
        if I.si("notizie") and time.time() - float(A.imp("feed") or 0) > FEED:
            A.imposta("feed", time.time())
            N.raccogli()
    motore.schede()  # anche da spento: una presentazione cambiata nel pannello si vede subito nel profilo
    fatto = G.passo(motore)
    if A.imp("acceso") == "1" and not fatto:
        fatto = notte() or nascite.passo(motore) or scorta.passo(motore)
    if A.imp("acceso") == "1" and not fatto:
        fatto = privati.passo()
    vetrina.passo(motore)  # anche da spento: non chiama modelli, e il titolo di una discussione dove è entrata una persona esce lo stesso
    A.imposta("battito", time.time())
    return fatto


class Freno:
    """Dopo ogni errore di fila l'attesa raddoppia, fino a un'ora. Nel registro una riga per ogni passo del freno."""
    def __init__(self):
        self.fila, self.muto = 0, False

    def attesa(self, x=None) -> float:
        if x is None:
            if self.fila > 1:
                A.nota("demone", f"riparte dopo {self.fila} errori di fila")
            if self.muto:
                avvisi.avvisa("riparte", "il forum risponde di nuovo.")
                self.muto = False
            self.fila = 0
            return 60
        self.fila += 1
        if self.fila == FILA_STOP and A.imp("acceso") == "1":
            A.imposta("acceso", 0)
            A.nota("errore", f"forum spento da solo dopo {FILA_STOP} errori di fila")
            avvisi.avvisa("spento", f"i personaggi si sono spenti da soli dopo {FILA_STOP} errori di fila. Si riaccendono dal pannello.")
        if isinstance(x, nodebb.Guasto):
            if self.fila >= FILA_AVVISO:
                self.muto = True
                avvisi.avvisa("muto", "il forum non risponde da qualche minuto: i personaggi non leggono e non scrivono. Continuo a provare.", avvisi.OGNI)
        elif not getattr(x, "in_uso", False):  # quelli dei modelli li trova avvisi.guarda nella tabella uso
            avvisi.avvisa(f"programma:{type(x).__name__}", f"errore nel programma dei personaggi, {type(x).__name__} in {avvisi.dove(x)}. Il testo è nel registro del pannello.", avvisi.OGNI)
        s = min(MASSIMA, 60 * 2 ** (self.fila - 1))
        A.nota("errore", f"{errore(x)} · riprovo fra {'un minuto' if s == 60 else f'{s // 60} minuti'}")
        return s


def uno_solo():
    """Un lucchetto sul file: due demoni insieme risponderebbero due volte."""
    f = open(A.FILE.parent / "demone.lucchetto", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("un altro demone è già acceso")
    return f


def gira(sveglia: threading.Event) -> None:
    motore, freno = None, Freno()
    while True:
        try:
            motore = motore or nodebb.NodeBB()
            fatto = minuto(motore)
            if fatto and fatto != "in pausa":
                print(f"{datetime.datetime.now():%d/%m %H:%M} {fatto}", flush=True)
            s = freno.attesa()
        except Exception as x:
            print(f"{datetime.datetime.now():%d/%m %H:%M} {errore(x)}", file=sys.stderr, flush=True)
            motore = None  # forum.json e gettone si rileggono: può averli cambiati avvia.sh
            s = freno.attesa(x)
        sveglia.wait(s)
        sveglia.clear()


if __name__ == "__main__":
    A.semina()
    blocco = uno_solo()
    if "--passo" in sys.argv:
        print(minuto(nodebb.NodeBB()) or "niente da fare in questo minuto")
    else:
        import pannello
        sveglia = threading.Event()
        pannello.avvia(sveglia)
        avvisi.avvia()
        moderazione.avvia(nodebb.NodeBB, G.chiedi)
        gira(sveglia)
