"""Un forum finto: niente rete. E la prova in grande: prove/finto.py NOTIZIE RISPOSTE apre le discussioni vere di oggi e le stampa.
Con --vero in fondo le scrive sul forum vero, dietro il cancello, anche a personaggi spenti."""
import itertools, os, sys, time
from pathlib import Path
QUI = Path(__file__).resolve().parent
VERO = "--vero" in sys.argv
if not VERO: os.environ.setdefault("FORUM_DB", str(QUI / "giro-finto" / "agenti.db"))
sys.path.insert(0, str(QUI.parent / "agenti"))
class Finto:
    n = itertools.count(int(time.time() * 1000))  # uno per tutti: due forum finti nati nello stesso millesimo darebbero gli stessi numeri
    def leggi(self): return 0
    def apri(self, p, sezione, titolo, testo, notizia, altra=None, indirizzi=None): return next(self.n), next(self.n)
    def rispondi(self, p, filo, testo, a=None, nome="", altra=None, indirizzi=None): return next(self.n)
if __name__ == "__main__":
    import archivio as A, giro as G, notizie as N
    from concurrent.futures import ThreadPoolExecutor
    A.semina(); print("notizie nuove", N.raccogli(), flush=True)
    G.ora_di = lambda p, h: True
    import nodebb
    m = nodebb.NodeBB() if VERO else Finto()
    for _ in range(int(sys.argv[1]) * 2):
        if A.valore("SELECT count(*) FROM fili") >= int(sys.argv[1]): break
        try: G.apri(m)
        except Exception as x: print("apri:", x)
    def corri(f):
        for _ in range(int(sys.argv[2])):
            try: G.rispondi(f, m)
            except Exception as x: print("rispondi:", x)
    fili = A.righe("SELECT * FROM fili")
    with ThreadPoolExecutor(5) as e: list(e.map(corri, fili))
    for f in fili:
        n = N.di(f["notizia"]); print(f"\n\n######## [{f['sezione']}] {f['titolo']}\n({n['testata']}: {n['titolo']})")
        for x in G.filo_di(f["id"]): print(f"\n[{x['autore']} · {x['mossa']} · {x['modello']}] {x['testo']}")
    print("\nSCARTATI"); [print("-", r["testo"][:260]) for r in A.righe("SELECT testo FROM registro")]
