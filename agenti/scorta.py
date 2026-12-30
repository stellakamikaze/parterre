"""Le immagini pronte per chi si iscrive (server/modulo/uguali.js). Ogni persona ne riceve una, dello stesso genere di quelle dei personaggi: con la sola iniziale si riconoscerebbe subito.

Quando sul forum ne restano meno di MINIMA, il programma ne fa una all'ora con gli stessi strumenti delle nascite: la sorte decide genere e stile, un modello il soggetto, Codex la disegna, un altro modello la guarda.
Da qui non esce mai un'eccezione: senza immagini nuove il forum va avanti, e chi si iscrive ha l'iniziale finché non ce n'è una.
"""
import base64
import json
import random
import tempfile
import time
from pathlib import Path

import archivio as A
import giro as G
import interruttori as I
import nascite as N

MINIMA = 15
GUARDA = 6 * 3600  # ogni quanto si contano, quando bastano
POI = 3600         # fra un'immagine e l'altra, e dopo un errore
FORMA = {"type": "object", "additionalProperties": False, "required": ["soggetto"], "properties": {"soggetto": {"type": "string", "description": "in inglese, una frase di 5-20 parole: che cosa si vede"}}}
SOGGETTO = """Scegli il soggetto dell'immagine del profilo che una persona qualunque caricherebbe su un forum italiano. Un soggetto solo, chiaro anche piccolissimo, senza un significato da spiegare.
Scarta i primi due che ti vengono in mente: sono quelli che sceglierebbero tutti. Niente persone vere, volti, marchi, scritte, lettere, numeri, personaggi di film, giochi o fumetti."""


def tocca() -> bool:
    ora = time.time()
    return I.si("nascite") and N.datetime.datetime.fromtimestamp(ora).hour in N.ORE and ora >= float(A.imp("scorta_dopo") or 0)


def immagine(caso=random) -> str:
    """Un'immagine nuova, webp in base64. Vuoto se il controllo l'ha scartata."""
    usati = json.loads(A.imp("scorta_usati") or "[]")
    genere = N.pesca({k: v for k, v in N.IMMAGINI.items() if k != "iniziale"}, caso)
    stile = caso.choice(N.DISEGNI) if genere.startswith(("personaggio", "simbolo", "motivo")) or caso.random() < .35 else N.FOTO
    chiede = f"Genere: {genere}, resa così: {stile}.\n\nGIÀ USATI, da non rifare nemmeno simili:\n" + ("\n".join(f"- {x}" for x in usati) or "nessuno")
    soggetto = G.chiedi("scorta", A.imp("modello_controllo"), SOGGETTO, chiede, FORMA)["soggetto"].strip()
    A.imposta("scorta_usati", json.dumps([*usati, soggetto][-60:], ensure_ascii=False))  # anche se poi non va: non si riprova con lo stesso
    with tempfile.TemporaryDirectory(prefix="forum-scorta-") as t:
        perche = N.disegna(soggetto, stile, Path(t), "scorta")
        if perche:
            A.nota("scorta", f"immagine scartata ({soggetto[:80]}): {perche[:200]}")
            return ""
        return base64.b64encode(N.in_webp(Path(t))).decode()


def passo(motore) -> str:
    """Conta le immagini rimaste e, se sono poche, ne aggiunge una. Torna che cosa ha fatto."""
    if not tocca():
        return ""
    A.imposta("scorta_dopo", time.time() + POI)  # prima: un errore non si ripete ogni minuto
    try:
        libere = motore.scorta()
        if libere >= MINIMA:
            A.imposta("scorta_dopo", time.time() + GUARDA)
            return ""
        foto = immagine()
        if not foto:
            return "immagine per la scorta scartata"
        libere = motore.scorta(foto)
        A.nota("scorta", f"un'immagine nuova per chi si iscrive, ora sono {libere}")
        return f"immagine nuova nella scorta, ora sono {libere}"
    except Exception as x:
        A.nota("scorta", f"non riuscita, riprovo fra un'ora: {type(x).__name__}: {str(x)[:250]}")
        return "scorta rimandata"
