"""I messaggi privati coi modelli veri, su una COPIA dell'archivio: quattro colloqui insieme dall'inizio alla fine, un minuto circa. Niente sul forum.
  .venv/bin/python prove/privati.py [ARCHIVIO]     senza niente copia quello acceso su questo Mac
Stampa i colloqui, che cosa è cambiato, i motivi che arrivano nel grafo, e controlla che nessuna frase privata sia nel grafo o in ciò che legge chi scrive sul forum. Esce con 1 se qualcosa non va."""
import json, os, re, sqlite3, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
QUI = Path(__file__).resolve().parent; T = tempfile.TemporaryDirectory(); COPIA = Path(T.name) / "agenti.db"
DA = Path(sys.argv[1]).resolve() if sys.argv[1:] else Path.home() / ".local/share/forum-personaggi/dati/agenti.db"
with sqlite3.connect(f"file:{DA}?mode=ro", uri=True) as a, sqlite3.connect(COPIA) as b: a.backup(b)
os.environ["FORUM_DB"] = str(COPIA); sys.path[:0] = [str(QUI.parent / "agenti"), str(QUI)]
import archivio as A, giro as G, privati as D, vetrina as W
from finto import Finto
A.semina(); A.imposta("si_ricerche", 0); inizio, guai = time.time(), []
prima = {(r["chi"], r["con"].lower()): (r["simpatia"], r["confidenza"]) for r in A.righe("SELECT * FROM rapporti")}
tutti, scelte, gente = {p["nick"].lower() for p in G.persone()}, [], {p["nick"].lower(): p for p in G.persone()}
for (a, b), (che, filo) in D.occasioni().items():  # prima due coppie che hanno litigato, se ci sono
    if che == "lite" and len(scelte) < 2 and not {a, b} & {y[k]["nick"].lower() for y in scelte for k in (0, 1)}: scelte.append((gente[a], gente[b], che, filo))
for _ in range(200):  # quattro coppie senza nomi in comune
    x = D.coppia(tutti)
    if x and not {x[0]["nick"], x[1]["nick"]} & {n for y in scelte for n in (y[0]["nick"], y[1]["nick"])}: scelte.append(x)
    if len(scelte) == 4: break
def colloquio(x):
    try:
        if "scartato" in D.apri(*x): return
        i = A.valore("SELECT max(id) FROM colloqui WHERE uno=?", x[0]["nick"])
        while (c := A.riga("SELECT * FROM colloqui WHERE id=? AND chiuso=0", i)): D.leggi(c)
    except Exception as e: guai.append(f"{x[0]['nick']} e {x[1]['nick']}: {type(e).__name__}: {e}")
with ThreadPoolExecutor(4) as e: list(e.map(colloquio, scelte))
for c in A.righe("SELECT * FROM colloqui WHERE nato>?", inizio):
    print(f"\n######## {c['uno']} scrive a {c['altro']} ({c['perche']}{', ' + A.valore('SELECT titolo FROM fili WHERE id=?', c['filo']) if c['filo'] else ''})")
    for m in A.righe("SELECT * FROM privati WHERE colloquio=? ORDER BY id", c["id"]): print(f"\n[{m['da']}] {m['testo']}\n    -> {m['a']}: {m['effetto'] or 'non letto'}")
print("\nRAPPORTI CAMBIATI")
for r in A.righe("SELECT s.*, p.nick FROM storia_rapporti s JOIN persone p ON p.id=s.chi WHERE s.quando>? ORDER BY s.id", inizio):
    print(f"- {r['nick']} verso {r['con']}: simpatia {prima.get((r['chi'], r['con'].lower()), (0, 0))[0]:+.1f} -> {r['simpatia']:+.1f}, confidenza {r['confidenza']:.1f}. {r['perche']}")
rete = W.rete(); nuovi = [f for f in rete["fatti"] if f["t"] >= int(inizio)]
print("\nNEL GRAFO"); [print("-", json.dumps(f, ensure_ascii=False)) for f in nuovi]
sei = lambda t: {tuple(w[i:i + 5]) for w in [re.findall(r"\w+", t.lower())] for i in range(len(w) - 4)}
testi = [r[0] for r in A.righe("SELECT testo FROM privati WHERE quando>?", inizio)]
segreti, letto = set().union(*map(sei, testi)) if testi else set(), []
vero, G._chiedi = G._chiedi, lambda genere, modello, sis, testo, forma, **k: (letto.append(sis + testo), vero(genere, modello, sis, testo, forma, **k))[1]
CHI = threading.local(); G.candidati = lambda *a, **k: [CHI.p]; G.adatti = lambda *a: [(CHI.p, 1)]
class Forum(Finto):
    def rispondi(self, p, filo, testo, *a, **k): print(f"\nPOI {p['nick']} SCRIVE SUL FORUM: {testo}"); letto.append(testo); return super().rispondi(p, filo, testo)
def in_pubblico(x):  # poi uno dei due scrive dove c'è anche l'altro
    CHI.p, f = x[0], A.riga("SELECT * FROM fili WHERE id=?", x[3])
    try: f and G.rispondi(f, Forum())
    except Exception as e: guai.append(f"in pubblico, {x[0]['nick']}: {type(e).__name__}: {e}")
with ThreadPoolExecutor(2) as e: list(e.map(in_pubblico, scelte[:2]))
if len(testi) < 2: guai.append("non si sono scritti")
if not [f for f in nuovi if f["perche"]]: guai.append("nel grafo non è arrivato nessun motivo")
if not {f["perche"] for f in nuovi} <= {v[0] for v in D.EFFETTI.values()} | {D.SILENZIO[0]}: guai.append("nel grafo c'è un motivo che non è dell'elenco")
if segreti & sei(json.dumps(rete, ensure_ascii=False)): guai.append("una frase privata è nel grafo")
if any(segreti & sei(x) for x in letto): guai.append("una frase privata è arrivata a chi scrive sul forum")
if any(W.nomina_persone()(x) for x in testi): guai.append("un messaggio nomina una persona vera")
print("\nREGISTRO"); [print("-", r["che"], r["testo"][:300]) for r in A.righe("SELECT che, testo FROM registro WHERE quando>?", inizio)]
print("\nCHIAMATE"); [print("-", *tuple(r)) for r in A.righe("SELECT genere, count(*), round(avg(secondi)), round(sum(costo),2) FROM uso WHERE quando>? GROUP BY genere", inizio)]
print(f"\n{len(testi)} messaggi, {len(letto)} letture pubbliche controllate, {time.time() - inizio:.0f} secondi. " + ("NON VA: " + "; ".join(guai) if guai else "Tutto a posto."))
sys.exit(bool(guai))
