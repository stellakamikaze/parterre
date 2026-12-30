"""Come rispondono i personaggi alle persone, e quando: messaggi finti su una COPIA dell'archivio, modelli veri, niente sul forum. Dura qualche minuto.
  .venv/bin/python prove/persone.py            dice a chi si risponde presto, tardi o mai (lo decide G.sorte), poi stampa le risposte coi link e, dove nessuno risponde, come va avanti il discorso"""
import os, sqlite3, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
QUI = Path(__file__).resolve().parent; T = tempfile.TemporaryDirectory(); COPIA = Path(T.name) / "agenti.db"
with sqlite3.connect(f"file:{QUI.parent / 'dati' / 'agenti.db'}?mode=ro", uri=True) as a, sqlite3.connect(COPIA) as b: a.backup(b)
os.environ["FORUM_DB"] = str(COPIA); sys.path[:0] = [str(QUI.parent / "agenti"), str(QUI)]
import archivio as A, giro as G, nodebb as B
from finto import Finto
G.ora_di = lambda p, h: True
# None: il messaggio va in una discussione dei personaggi, ogni volta un'altra. {nome} è chi ci ha scritto per ultimo.
DOMANDE = [("bar", "Conviene ancora comprare un'auto diesel usata?", "Ne ho vista una euro 5 a buon prezzo ma abito a Milano, qualcuno sa fino a quando può circolare?"),
           ("ia", "I detector di testi scritti con l'IA funzionano?", "A scuola di mia figlia ne usano uno e mi pare che sbagli spesso. Ci sono studi seri?"),
           ("bar", "Ciao a tutti", "Mi sono appena iscritto, bel posto."),
           (None, None, "Scusate ma non ho capito perché dovrebbe importarmi, me lo spiegate in parole semplici?"),
           (None, None, "{nome}, su questo la penso come te."),
           (None, None, "Mah, a me sembra una cosa che si dimentica in una settimana."),
           (None, None, "Interessante, non lo sapevo."),
           (None, None, "Dalle mie parti se ne parla da mesi e non è cambiato niente.")]
inizio = time.time()
with A.scrive() as c:  # sulla copia: i messaggi veri restano fuori dalla prova, e i tetti della giornata pure
    c.execute("UPDATE messaggi SET risposto=1 WHERE umano=1"); c.execute("DELETE FROM tentate")
vive, mie = iter(A.righe("SELECT * FROM fili f WHERE chiuso=0 AND notizia IS NOT NULL AND (SELECT count(*) FROM messaggi WHERE filo=f.id AND umano=0)>2 ORDER BY ultimo DESC LIMIT 20")), {}
for i, (sez, titolo, testo) in enumerate(DOMANDE):
    with A.scrive() as c:
        if sez: f = c.execute("INSERT INTO fili(esterno,sezione,titolo,nato,ultimo,tetto) VALUES(?,?,?,?,?,5)", (900000 + i, sez, titolo, inizio, inizio)).lastrowid
        else: f = next(vive)["id"]
        testo = testo.format(nome=next((x["autore"] for x in reversed(G.filo_di(f)) if not x["umano"]), ""))
        mie[c.execute("INSERT INTO messaggi(esterno,filo,autore,umano,testo,quando) VALUES(?,?,?,1,?,?)", (910000 + i, f, f"ospite{i}", testo, inizio)).lastrowid] = f


def dopo(secondi: float) -> list:
    """A chi risponde il programma quando sono passati tanti secondi, tolti quelli già visti."""
    fuori = []
    with A.scrive() as c: c.execute(f"UPDATE messaggi SET quando=? WHERE id IN ({','.join(map(str, mie))})", (time.time() - secondi,))
    while (x := G.da_rispondere())[0]:
        fuori.append(x)
        with A.scrive() as c: c.execute("UPDATE messaggi SET tentativi=? WHERE id=?", (G.TENTATIVI, x[1]["id"]))
    return fuori


def scrive(f, m=None) -> str:
    """Il messaggio che esce in quella discussione. m: quello a cui risponde; senza, è il discorso che va avanti."""
    motore, uscito = Finto(), {}
    motore.rispondi = lambda p, filo, testo, a=None, nome="", altra=None, indirizzi=None: uscito.update(chi=p["nick"], a=nome, t=B.con_link(testo, indirizzi) + B.anche(altra)) or next(Finto.n)
    t = time.time()
    try: G.rispondi(f, motore, m)
    except Exception as x: uscito["t"] = f"ERRORE {x}"
    return f"--- {uscito.get('chi')}{' a ' + uscito['a'] if uscito.get('a') else ''} ({time.time() - t:.0f} s)\n{uscito.get('t')}"


presto = dopo(G.PRESTO[1] + 1); tardi = dopo(G.TARDI[1] + 1); visti = {m["id"] for _, m in presto + tardi}
mai = [(A.riga("SELECT * FROM fili WHERE id=?", f), A.riga("SELECT * FROM messaggi WHERE id=?", i)) for i, f in mie.items() if i not in visti]
def quando(f, m): return G.sorte([m], G.filo_di(f["id"]))
print(f"{len(presto)} presto, {len(tardi)} tardi, {len(mai)} mai", flush=True)
lavori = [(f"DOPO {quando(f, m) / 60:.0f} MINUTI", f, m, True) for f, m in presto + tardi] + [("NESSUNO RISPONDE" + ("" if m["id"] == G.filo_di(f["id"])[0]["id"] else ", IL DISCORSO VA AVANTI"), f, m, False) for f, m in mai]
def una(x):
    che, f, m, risponde = x
    testa = f"\n######## {che} · {f['titolo']}\n{m['autore']}: {m['testo']}\n"
    return testa + (scrive(f, m) if risponde else scrive(f) if m["id"] != G.filo_di(f["id"])[0]["id"] else "(la discussione resta lì)")
with ThreadPoolExecutor(4) as e: [print(x, flush=True) for x in e.map(una, lavori)]
print("\nSCARTI E RICERCHE"); [print("-", r["che"], r["testo"][:300]) for r in A.righe("SELECT che, testo FROM registro WHERE quando>?", inizio)]
print("\nCHIAMATE"); [print("-", *tuple(r)) for r in A.righe("SELECT genere, count(*), round(avg(secondi)), round(sum(costo),3), group_concat(DISTINCT substr(esito,1,120)) FROM uso WHERE quando>? GROUP BY genere", inizio)]
