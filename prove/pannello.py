"""Il pannello con dati inventati, da guardare: .venv/bin/python prove/pannello.py [giu] · stampa l'indirizzo e resta acceso. Non tocca l'archivio né il forum veri."""
import json
import sys
import tempfile
import time
from pathlib import Path

QUI = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(QUI / "agenti"), str(QUI / "test")]
import base
from base import A

casa = Path(tempfile.mkdtemp())
A.FILE = casa / "agenti.db"
import nodebb
import pannello as P

A.semina()
A.imposta("acceso", 1)
f = base.ForumFinto({"Teo": 101}, {"bar": 4})
f.guasto = 502 if "giu" in sys.argv else 0
(casa / "forum.json").write_text(json.dumps({"url": f.url, "uid": {"Teo": 101}, "cid": {"bar": 4}}))
(casa / "gettone").write_text("segreto")
(casa / "gettone").chmod(0o600)
vero = nodebb.NodeBB
nodebb.NodeBB = lambda: vero(casa)
ORA = time.time()
RIGHE = [("dubbio", "insulti", "", "Marta88", "", "Ma sei scemo o cosa? Ogni volta che apri bocca mi viene da ridere, e non perché fai ridere.", 3),
         ("dubbio", "sta_male", "", "piero_v", "Non so a chi dirlo", "Sono settimane che non dormo e non vedo più un motivo per alzarmi.", 5),
         ("dubbio", "altro", "", "lucag", "Il condominio", "Vi racconto tutta la storia dall'inizio. " * 30, 20),
         ("pericoloso", "minacce", "nascosto", "bruno.t", "", "So dove abiti, stasera passo e ne parliamo.", 2),
         ("pericoloso", "truffa", "nascondi", "guadagna", "Metodo sicuro", "Raddoppia i tuoi risparmi in due giorni, scrivimi in privato.", 1),
         ("attesa", "", "", "Marta88", "", "Io comunque il treno lo prendo lo stesso.", 0),
         ("rifiutato", "minacce", "", "ivan", "", "", 8),
         ("dubbio", "altro", "a posto", "lucag", "", "Il sindaco è un incapace.", 30),
         ("pericoloso", "spam", "nascosto", "", "", "", 24 * 40)]
with A.scrive() as c:
    for i, (esito, motivo, stato, chi, titolo, testo, fa) in enumerate(RIGHE):
        c.execute("INSERT INTO moderazione(esterno,filo,autore,quando,titolo,testo,esito,motivo,stato) VALUES(?,70,?,?,?,?,?,?,?)", (-1 if esito == "rifiutato" else 700 + i, chi, ORA - fa * 3600, titolo, testo, esito, motivo, stato))
    for i, (uno, altro, perche, chiuso, m) in enumerate([("Teo", "Dalia", "lite", 1, [("Ieri ho esagerato, sul treno avevi letto meglio tu.", "scuse"), ("Va bene. La prossima volta però leggi prima.", "critica")]), ("gibo", "suor Tecla", "scambio", 0, [("Il portatile di cui parlavi parte ancora?", "")])], 1):
        c.execute("INSERT INTO colloqui(id,uno,altro,perche,nato,ultimo,tetto,chiuso) VALUES(?,?,?,?,?,?,4,?)", (i, uno, altro, perche, ORA - 7200, ORA - 3600 * i, chiuso))
        c.executemany("INSERT INTO privati(colloquio,da,a,testo,quando,letto,effetto) VALUES(?,?,?,?,?,?,?)", [(i, *((uno, altro) if j % 2 == 0 else (altro, uno)), t, ORA - 7200 + 600 * j, ORA if e else 0, e) for j, (t, e) in enumerate(m)])
print(f"http://127.0.0.1:{P.avvia(None, 0).server_address[1]}", flush=True)
time.sleep(1800)
