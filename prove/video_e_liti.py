"""Un video guardato davvero, la risposta che ne esce, una lite fra personaggi e una con una persona finta. Su una COPIA dell'archivio, modelli veri, niente sul forum.
  .venv/bin/python prove/video_e_liti.py [video|liti|persona ...]   senza niente li fa tutti, insieme"""
import os, sqlite3, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
QUI = Path(__file__).resolve().parent; T = tempfile.TemporaryDirectory(); COPIA = Path(T.name) / "agenti.db"
with sqlite3.connect(f"file:{Path.home() / '.local/share/forum-personaggi/dati/agenti.db'}?mode=ro", uri=True) as a, sqlite3.connect(COPIA) as b: a.backup(b)
os.environ["FORUM_DB"] = str(COPIA); sys.path[:0] = [str(QUI.parent / "agenti"), str(QUI)]
import archivio as A, giro as G, liti as L, nodebb as B, video, voce as V
from finto import Finto
A.semina(); G.ora_di = lambda p, h: True; G.pieni = lambda: set(); inizio = time.time()
def motore(esce):
    m = Finto(); m.rispondi = lambda p, filo, testo, a=None, nome="", altra=None, indirizzi=None: esce.append(f"--- {p['nick']}{' a ' + nome if nome else ''}\n{B.con_link(testo, indirizzi)}{B.anche(altra)}") or time.time_ns()
    return m
def scrive(f, chi, testo, i):
    with A.scrive() as c: return c.execute("INSERT INTO messaggi(esterno,filo,autore,umano,testo,quando) VALUES(?,?,?,1,?,?)", (time.time_ns() + i, f, chi, testo, time.time() - 900)).lastrowid
def prova_video():
    f, esce, t = A.riga("SELECT * FROM fili WHERE esterno=40"), [], time.time()
    fatto = video.passo(G.chiedi); esce.append(f"{fatto} in {time.time() - t:.0f} s\n" + V.video(video.di(f["id"])))
    G.rispondi(f, motore(esce), next(x for x in G.filo_di(f["id"]) if x["umano"])); return esce
def prova_liti():
    f, esce = A.riga("SELECT f.* FROM fili f WHERE notizia IS NOT NULL AND chiuso=0 AND (SELECT count(*) FROM messaggi WHERE filo=f.id)>5 ORDER BY id DESC LIMIT 1"), []
    esce.append(f["titolo"]); m = G.filo_di(f["id"]); x = m[-1]; p = A.persona("laZanzara" if x["autore"].lower() != "lazanzara" else "ciclofficina")
    prima, L.scintilla = L.scintilla, lambda buoni, m: (p, m[-1])
    G.candidati = (lambda vero: lambda buoni, *a, **k: [p] + vero(buoni, *a, **k))(G.candidati); G.rispondi(f, motore(esce)); L.scintilla = prima
    for _ in range(4): G.rispondi(f, motore(esce))
    return esce + [str([tuple(r) for r in A.righe("SELECT uno,altro,battute,tetto,chiusa FROM liti")])]
def prova_persona():
    with A.scrive() as c: f = c.execute("INSERT INTO fili(esterno,sezione,titolo,nato,ultimo,tetto) VALUES(990001,'citta','Le piste ciclabili a Milano sono una pagliacciata',?,?,5)", (time.time(), time.time())).lastrowid
    esce = []
    for i, t in enumerate(["Tolgono parcheggi a chi lavora per far contenti quattro fighetti in bici. E voi qui sempre a difenderli, sveglia.", "Ma che ne sai tu, si vede che non hai mai guidato un furgone in vita tua. Parli per sentito dire.", "Va bene dai basta, ho avuto una giornata pessima e non ho voglia di litigare."]):
        i = scrive(f, "furgonato", t, i); esce.append(f"### furgonato\n{t}"); G.rispondi(A.riga("SELECT * FROM fili WHERE id=?", f), motore(esce), A.riga("SELECT * FROM messaggi WHERE id=?", i))
    return esce + [str([tuple(r) for r in A.righe("SELECT uno,altro,battute,tetto,chiusa FROM liti WHERE umano=1")]), str([tuple(r) for r in A.righe("SELECT simpatia,pensa FROM rapporti WHERE con='furgonato'")])]
PROVE = {"video": prova_video, "liti": prova_liti, "persona": prova_persona}
def una(k):
    try: return "\n\n".join(PROVE[k]())
    except Exception as x: import traceback; return traceback.format_exc()
with ThreadPoolExecutor(3) as e:
    scelte = sys.argv[1:] or list(PROVE)
    for k, x in zip(scelte, e.map(una, scelte)): print(f"\n################ {k}\n{x}", flush=True)
print("\nREGISTRO"); [print("-", r["che"], r["testo"][:300]) for r in A.righe("SELECT che, testo FROM registro WHERE quando>?", inizio)]
print("\nCHIAMATE"); [print("-", *tuple(r)) for r in A.righe("SELECT genere, count(*), round(avg(secondi)), round(sum(costo),2) FROM uso WHERE quando>? GROUP BY genere", inizio)]
