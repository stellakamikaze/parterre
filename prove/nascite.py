"""Personaggi nuovi inventati davvero, su una COPIA dell'archivio: modelli veri, niente sul forum. Le immagini restano nella CARTELLA.
  .venv/bin/python prove/nascite.py CARTELLA [QUANTI] [senza]     "senza" salta le immagini. Le schede si fanno insieme, quindi fra loro possono somigliarsi: il programma vero ne fa una al giorno"""
import base64, os, sqlite3, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
QUI = Path(__file__).resolve().parent; DOVE = Path(sys.argv[1]); DOVE.mkdir(parents=True, exist_ok=True); COPIA = DOVE / "agenti.db"; COPIA.unlink(missing_ok=True)
with sqlite3.connect(f"file:{Path.home() / '.local/share/forum-personaggi/dati/agenti.db'}?mode=ro", uri=True) as a, sqlite3.connect(COPIA) as b: a.backup(b)
os.environ["FORUM_DB"] = str(COPIA); sys.path[:0] = [str(QUI.parent / "agenti")]
import archivio as A, nascite as N
A.semina(); inizio = time.time(); quanti = int(next((x for x in sys.argv[2:] if x.isdigit()), 1))
def una(i):
    s, no = N.sorte(), []
    for _ in range(N.PROVE):
        r, perche = N.inventa(s, no)
        if r: break
        no.append(perche)
    fuori = [f"\n######## {i} · {({k: v for k, v in s.items() if k not in ('stile', 'colore')})}"] + [f"  SCARTATA: {x}" for x in no]
    if not r: return "\n".join(fuori)
    fuori += [f"{r['nick']}\n{r['chi']}\nSA: {r['sa']}\nSCRIVE: {r['scrive']}\nNON SA: {r['non_sa']}\nSEZIONI: {r['temi']}\nIMMAGINE: {r['immagine']}\n" + "\n".join(f"  > {x}" for x in r["esempi"])]
    if "senza" not in sys.argv:
        (DOVE / f"{i}.webp").write_bytes(base64.b64decode(N.volto(r, s))); fuori.append(str(DOVE / f"{i}.webp"))
    return "\n".join(fuori)
with ThreadPoolExecutor(6) as e:
    for x in e.map(una, range(1, quanti + 1)): print(x, flush=True)
print("\nREGISTRO"); [print("-", r["testo"]) for r in A.righe("SELECT testo FROM registro WHERE quando>?", inizio)]
print("\nCHIAMATE"); [print("-", *tuple(r)) for r in A.righe("SELECT genere, modello, count(*), round(avg(secondi)), round(sum(costo),2) FROM uso WHERE quando>? GROUP BY 1,2", inizio)]
