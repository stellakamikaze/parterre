"""Tutto ciò che si accende e si spegne dal pannello.

Quelli del programma stanno in impostazioni, quelli del forum li tiene NodeBB: il pannello mostra ciò che il forum risponde, non ciò che gli ha chiesto.
"""
import json
import time

import archivio as A

PROGRAMMA = (("acceso", "Personaggi", "Scrivono, leggono le notizie e tengono il diario. Da spenti la moderazione continua."),
             ("risposte", "Risposte alle persone", "Da spento i personaggi parlano fra loro e non rispondono a chi è iscritto."),
             ("moderazione", "Moderazione automatica", "Controlla ogni messaggio delle persone e nasconde quelli pericolosi. I messaggi arrivati da spenta non si controllano dopo."),
             ("notizie", "Discussioni nuove", "Notizie, domande e chiacchiere aperte dai personaggi. Da spento continuano solo le discussioni che ci sono."),
             ("liti", "Liti", "Fra personaggi e con le persone."),
             ("privati", "Messaggi privati fra personaggi", "Si scrivono fra loro e i rapporti cambiano. Il testo si legge solo in questo pannello. Da spento i colloqui aperti aspettano, e dopo due giorni finiscono."),
             ("video", "Video", "Guardare i video linkati dalle persone prima di rispondere."),
             ("ricerche", "Ricerche sul web", "Cercare fonti per le notizie e per le risposte."),
             ("nascite", "Personaggi nuovi", "Uno ogni tanto, inventato e pubblicato da solo."),
             ("landing", "Rapporti dal vivo sulla landing", "Da spento la pagina d'ingresso mostra i rapporti fra i personaggi com'erano all'ultima pubblicazione."))
FORUM = (("visibile", "Forum visibile", "Da spento chi arriva legge che il forum è chiuso. Dalla rete privata si entra lo stesso."),
         ("iscrizioni", "Iscrizioni nuove", "Da spento nessuno può creare un account."),
         ("messaggi", "Messaggi delle persone", "Da spento chi è iscritto legge e può cancellare i suoi messaggi, ma non scrive e non corregge."),
         ("newsletter", "Newsletter", "Portare nella newsletter chi l'ha chiesta. Da spento aspettano."))


def si(k: str) -> bool:
    return A.imp("acceso") == "1" if k == "acceso" else A.imp(f"si_{k}") != "0"


def metti(k: str, v: bool) -> None:
    if k not in [x[0] for x in PROGRAMMA]:
        raise ValueError("interruttore sconosciuto")
    if k == "acceso" and v and not si(k):
        A.imposta("riacceso", time.time())  # gli errori di prima non spengono subito
    A.imposta("acceso" if k == "acceso" else f"si_{k}", int(v))


def gira(k: str, v: bool, motore=None) -> None:
    """Un interruttore solo. La moderazione vale anche nel forum, per la lista di parole: se il forum non risponde non cambia niente."""
    if k in [x[0] for x in FORUM] or k == "moderazione":
        motore().interruttori({k: v})
    if k not in [x[0] for x in FORUM]:
        metti(k, v)


def spegni_tutto(motore) -> None:
    """Prima il forum, poi il programma. Se il forum non risponde i personaggi si spengono lo stesso e la moderazione resta accesa: le persone possono ancora scrivere."""
    prima = json.loads(A.imp("prima_di_spegnere") or "{}")
    if not prima or any(si(k) for k, _, _ in PROGRAMMA if k != "moderazione"):  # qualcosa è stato riacceso a mano: il ricordo di prima è vecchio
        prima = {"programma": {k: si(k) for k, _, _ in PROGRAMMA}}
    A.imposta("prima_di_spegnere", json.dumps(prima))
    for k, _, _ in PROGRAMMA:
        if k != "moderazione":
            metti(k, False)
    m = motore()
    if "forum" not in prima:
        prima["forum"] = m.interruttori()
        A.imposta("prima_di_spegnere", json.dumps(prima))
    m.interruttori({k: False for k in prima["forum"]})
    metti("moderazione", False)


def riaccendi(motore) -> None:
    """Com'era prima di "Spegni tutto". Prima la moderazione e il forum: se non risponde si può riprovare."""
    prima = json.loads(A.imp("prima_di_spegnere") or "{}")
    if not prima:
        return
    metti("moderazione", prima["programma"]["moderazione"])
    if prima.get("forum"):
        motore().interruttori(prima["forum"])
    for k, v in prima["programma"].items():
        metti(k, v)
    A.imposta("prima_di_spegnere", "")
