"""Lo stesso filo scritto da modelli diversi, con le stesse persone, mosse e lunghezze. Uso: banco.py NOTIZIA.json CARTELLA modello:sforzo ..."""
import json, random, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "agenti"))
import personaggi as P, voce as V
notizia, dove = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
dove.mkdir(parents=True, exist_ok=True)
GIRO = notizia.get("giro") or [["laZanzara", "apre"], ["katia di notte", "racconta"], ["bastian.contrario", "contraddice"], ["nonna_pixel", "chiede"], ["mezzosoldo", "spiega"], ["battutaccia", "scherza"], ["prof.riva", "reagisce"], ["Teo", "concorda"]]
caso = random.Random(7)
MISURE = [V.lunghezza(P.PER_NICK[n], caso) for n, _ in GIRO]
def filo(quale):
    m, s = quale.split(":")
    f, titolo, tempi = [], "", []
    for (n, mossa), parole in zip(GIRO, MISURE):
        p = P.PER_NICK[n]; t = time.time()
        for giro in (1, 2):
            try:
                r = V.chiedi(m, s, V.sistema(p), V.compito_apertura(p, notizia) if mossa == "apre" else V.compito_risposta(p, notizia, f, mossa, parole), V.APERTURA if mossa == "apre" else V.MESSAGGIO)
                break
            except Exception as x:
                errore = x
        else:
            f.append((n, f"[ERRORE {str(errore)[:120]}]")); continue
        tempi.append(time.time() - t); titolo = r.get("titolo") or titolo; f.append((n, V.a_modo(r["testo"])))
    (dove / f"{m}-{s}.json").write_text(json.dumps({"modello": quale, "titolo": titolo, "filo": f, "secondi": round(sum(tempi) / max(1, len(tempi)), 1)}, ensure_ascii=False, indent=1))
    return quale, round(sum(tempi) / max(1, len(tempi)), 1)
with ThreadPoolExecutor(6) as e:
    for x in e.map(filo, sys.argv[3:]): print(*x, flush=True)
