"""Ciò che serve a tutte le prove: un archivio nuovo per ognuna, i modelli finti, un forum finto via HTTP che rispetta il contratto del modulo."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

QUI = Path(__file__).resolve().parent
_T = tempfile.TemporaryDirectory(prefix="forum-test-")
os.environ["FORUM_DB"] = str(Path(_T.name) / "prima.db")
sys.path[:0] = [str(QUI.parent / "agenti"), str(QUI.parent / "prove")]
import archivio as A  # noqa: E402
import giro as G  # noqa: E402
import notizie as N  # noqa: E402
import rapporti as R  # noqa: E402
import voce as V  # noqa: E402
from finto import Finto  # noqa: E402,F401

_VERO = {"ora_di": G.ora_di, "sorte": G.sorte, "chiedi": V.chiedi, "citabile": N.citabile}


def niente_rete(*a, **k):
    raise AssertionError("una prova ha cercato la rete o un modello vero")


class Caso(unittest.TestCase):
    n = 0

    def setUp(self):
        Caso.n += 1
        A.FILE = Path(_T.name) / f"{Caso.n}.db"
        A.semina()
        G._visite.cache_clear()
        self.giudizi = {}
        self.detti, self.chiamate, self.finita, self.fonte, self.cerca, self.titoli, self.clima, self.idea_scelta = [], [], False, 0, "", [], "normale", 0
        A.imposta("liti_al_giorno", 0)  # le liti nascono a sorte: le accende chi le prova
        N.citabile = lambda url: not url.endswith("manca")
        V.chiedi, N.scarica, G.ora_di = self.modello, niente_rete, lambda p, h: True
        G.sorte = lambda gruppo, m: 300  # a tutti dopo cinque minuti: quella vera la chiede chi la prova

    def tearDown(self):
        V.chiedi, G.ora_di, N.citabile, G.sorte = _VERO["chiedi"], _VERO["ora_di"], _VERO["citabile"], _VERO["sorte"]

    def modello(self, m, s, sis, testo, forma, **k):
        """Risponde nella forma chiesta. self.detti: i testi da dire, in ordine; poi ne inventa di sempre diversi."""
        self.chiamate.append((m, sis, testo))
        c = set(forma["properties"])
        if "giudizi" in c:  # self.giudizi: pezzo di testo -> (esito, motivo), oppure un errore; il resto va bene
            fuori = []
            for x in json.loads(testo[testo.index("["):testo.rindex("]") + 1]):
                g = next((v for k, v in self.giudizi.items() if k in x["testo"]), ("va", "nessuno"))
                if isinstance(g, Exception):
                    raise g
                fuori.append({"n": x["n"], "esito": g[0], "motivo": g[1]})
            return {"giudizi": fuori}
        if "va" in c:
            return {"va": True, "motivo": ""}
        porta = {"porta": "un argomento nuovo", "cerca": self.cerca} if "porta" in c else {}  # chi scrive, o la regia in una lite
        if "clima" in c:
            return {"clima": self.clima, "finita": self.finita, "chi": forma["properties"]["chi"]["enum"][0], "risponde_a": 0, "genere": forma["properties"]["genere"]["enum"][0], **porta}
        if porta:
            return {**porta, **({"idea": self.idea_scelta} if "idea" in c else {})}
        if "dispute" in c:
            self.assertTrue(k.get("web"))
            return {"fatti": [{"fatto": "La linea costa due milioni.", "testata": "Il Comune", "url": "https://esempio.it/bilancio"}, {"fatto": "Inventato.", "testata": "Nessuno", "url": "https://esempio.it/manca"}], "dispute": [], "domande": []}
        if c == {"fatti"}:
            self.assertTrue(k.get("web"))
            return {"fatti": [{"fatto": "Il treno porta 400 persone.", "testata": "Le Ferrovie", "url": "https://esempio.it/treno"}]}
        if "idee" in c:
            return {"idee": [{"idea": f"un'idea {x}", "cerca": self.cerca} for x in "abc"]}
        if "titoli" in c:
            n = "".join("abcdefghij"[int(x)] for x in str(len(self.chiamate)))
            visti = self.titoli.pop(0) if self.titoli else [x.format(n) for x in ("tit{0}", "tit{0} breve breve?", "tit{0} una due tre quattro?", "[tit{0}] una due", "tit{0} una due (tre quattro)", "tit{0} una due tre...", "tit{0} " + "parola " * 15, "tit{0} una due tre quattro cinque sei sette")]
            return {"titoli": [{"titolo": x, "chiaro": "oscuro" not in x} for x in visti]}
        if "numero" in c:
            return {"numero": 1, "sezione": "ia"}
        if "adesso" in c:
            return {"adesso": "Hai cambiato la gomma della bicicletta."}
        t = self.detti.pop(0) if self.detti else " ".join(f"parola{len(self.chiamate)}{x}" for x in "abcdefgh")
        return {"testo": t, "fonte": self.fonte}

    def notizia(self, titolo="Il comune cambia gli orari dei bus", testo="Testo dell'articolo. " * 60, link="https://esempio.it/a", testata="La Testata"):
        with A.scrive() as c:
            return c.execute("INSERT INTO notizie(link,testata,titolo,testo,tema,uscita,vista) VALUES(?,?,?,?,?,?,?)", (link, testata, titolo, testo, "ia", time.time() - 60, time.time())).lastrowid

    def filo(self, notizia=None, esterno=500, autore="Teo", umano=0, testo="Oggi ho provato il treno nuovo.", quando=None, tetto=12):
        q = quando or time.time() - 3000
        with A.scrive() as c:
            f = c.execute("INSERT INTO fili(esterno,sezione,titolo,notizia,nato,ultimo,tetto) VALUES(?,?,?,?,?,?,?)", (esterno, "ia", "Il treno nuovo", notizia, q, q, tetto)).lastrowid
        self.messaggio(f, autore, testo, umano, esterno * 10, q)
        return f

    def riga(self, f):
        return A.riga("SELECT * FROM fili WHERE id=?", f)

    def messaggio(self, filo, autore, testo, umano=0, esterno=None, quando=None):
        with A.scrive() as c:
            return c.execute("INSERT INTO messaggi(filo,autore,testo,umano,esterno,quando) VALUES(?,?,?,?,?,?)", (filo, autore, testo, umano, esterno, quando or time.time() - 2000)).lastrowid


class ForumFinto(ThreadingHTTPServer):
    """Il modulo NodeBB visto da fuori: gettone, _uid solo nell'indirizzo, solo i personaggi, solo le strade permesse."""
    daemon_threads = True

    def __init__(self, uid, cid):
        super().__init__(("127.0.0.1", 0), _Forum)
        self.personaggi, self.sezioni, self.guasto, self.pagine, self.viste, self.pid, self.pubblicati, self.presi, self.nascosti, self.leve = set(uid.values()), set(cid.values()), 0, [], [], 9000, [], set(), {}, dict.fromkeys(("visibile", "iscrizioni", "messaggi", "newsletter", "moderazione"), True)
        self.libere = 40
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server_address[1]}"


class _Forum(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def esce(self, codice, risposta=None, perche="ok"):
        d = json.dumps({"status": {"code": "ok" if codice == 200 else "errore", "message": perche}, "response": risposta or {}}).encode()
        self.send_response(codice)
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        self.wfile.write(d)

    def tutto(self):
        s, u = self.server, urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        n = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(n)) if n else {}
        if s.guasto:
            return self.esce(s.guasto, perche="guasto di prova")
        if self.headers.get("Authorization") != "Bearer segreto" or int(q.get("_uid", 0)) not in s.personaggi or "_uid" in corpo:
            return self.esce(403, perche="gettone o _uid non validi")
        p = u.path.removeprefix("/api/v3/")
        if self.command == "GET" and p == "plugins/personaggi/novita":
            s.viste.append((int(q["dal"]), int(q["da"])))
            return self.esce(200, s.pagine.pop(0) if s.pagine else {"ora": 1, "altro": False, "messaggi": [], "via": []})
        if self.command == "PUT" and p == "plugins/personaggi/nascondi" and isinstance(corpo.get("pid"), int):
            if corpo["pid"] == 404:
                return self.esce(404, perche="non c'è")
            s.nascosti[corpo["pid"]] = corpo["motivo"] if corpo["nascosto"] else None
            return self.esce(200)
        if self.command == "PUT" and p == "plugins/personaggi/interruttori" and set(corpo) <= set(s.leve):
            s.leve.update(corpo)
            return self.esce(200, s.leve)
        if self.command == "PUT" and p == "plugins/personaggi/scheda" and corpo.get("chi"):
            s.pubblicati.append(("scheda", int(q["_uid"]), corpo))
            return self.esce(200)
        if self.command == "PUT" and p == "plugins/personaggi/vetrina" and set(corpo.get("rete", ())) == {"fermi", "fatti"}:
            s.pubblicati.append(("vetrina", int(q["_uid"]), corpo["rete"]))
            return self.esce(200)
        if self.command == "PUT" and p == "plugins/personaggi/scorta":
            if corpo.get("foto"):
                s.pubblicati.append(("scorta", int(q["_uid"]), corpo["foto"]))
                s.libere += 1
            return self.esce(200, {"libere": s.libere})
        if self.command == "POST" and p == "plugins/personaggi/nuovo" and corpo.get("nick") and corpo.get("chi") and corpo.get("volto"):
            if corpo["nick"] in s.presi:
                return self.esce(409, perche="è già il nome di qualcuno")
            s.pubblicati.append(("nuovo", int(q["_uid"]), corpo))
            s.personaggi.add(7000)
            return self.esce(200, {"uid": 7000})
        if self.command == "POST" and p == "topics" and corpo.get("cid") in s.sezioni and corpo.get("title") and corpo.get("content"):
            s.pid += 1
            s.pubblicati.append(("tema", int(q["_uid"]), corpo))
            return self.esce(200, {"tid": s.pid + 1000, "mainPid": s.pid})
        if self.command == "POST" and p.startswith("topics/") and corpo.get("content"):
            s.pid += 1
            s.pubblicati.append((int(p.split("/")[1]), int(q["_uid"]), corpo))
            return self.esce(200, {"pid": s.pid})
        self.esce(400, perche="strada non permessa")

    do_GET = do_POST = do_PUT = tutto
