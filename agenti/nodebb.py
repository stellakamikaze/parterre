"""Il forum vero: NodeBB, attraverso il modulo server/modulo. Stessa interfaccia di prove/finto.py: leggi, apri, rispondi.

dati/forum.json lo scrive server/avvia.sh: {"url", "pubblico", "uid": {nick: uid}, "cid": {sezione: cid}}. Il gettone sta in dati/gettone, leggibile solo da chi lo usa.
Ciò che scrivono le persone finisce soltanto in archivio.messaggi: mai nel registro, mai in un errore.
"""
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import archivio as A
import avvisi
import freni
import moderazione
import rapporti as R
import video
import voce as V

LINGUE = {"en": "in inglese", "fr": "in francese", "de": "in tedesco", "es": "in spagnolo"}
NOVITA = "/api/v3/plugins/personaggi/novita"
SCHEDA = "/api/v3/plugins/personaggi/scheda"
NUOVO = "/api/v3/plugins/personaggi/nuovo"
VETRINA = "/api/v3/plugins/personaggi/vetrina"
SCORTA = "/api/v3/plugins/personaggi/scorta"
NASCONDI = "/api/v3/plugins/personaggi/nascondi"
INTERRUTTORI = "/api/v3/plugins/personaggi/interruttori"


class Guasto(Exception):
    """Il forum non risponde, o dice di no."""


def markdown(t: str) -> str:
    """Testo semplice che NodeBB mostra com'è: nessun segno diventa grassetto, elenco, titolo, link o HTML."""
    t = re.sub(r"([\\*\[\]<>~`|])", r"\\\1", t.strip())
    t = re.sub(r"(?<!\w)_|_(?!\w)", r"\\_", t)
    t = re.sub(r"(?m)^(\s*)([#+=-])", r"\1\\\2", t)
    return re.sub(r"(?m)^(\s*\d+)([.)])(?=\s)", r"\1\\\2", t)


def indirizzo(url: str) -> str:
    """Un indirizzo da mettere in un link. Le parentesi si codificano: lo chiuderebbero."""
    return urllib.parse.quote(url, safe=":/?#@!$&'*+,;=%~-._")


def con_link(t: str, indirizzi=None) -> str:
    """Come markdown(), ma [parole](numero) diventa un link vero all'indirizzo con quel numero."""
    fuori, da, posti = [], 0, []
    for m in V.LINK.finditer(t):  # le parole intorno si proteggono tutte insieme: a pezzi, un segno a inizio pezzo sembrerebbe a inizio riga
        posti.append(m)
    segno = lambda i: f"\ue000{i}\ue001"
    for i, m in enumerate(posti):
        fuori += [t[da:m.start()], segno(i)]
        da = m.end()
    t = markdown("".join(fuori) + t[da:])
    for i, m in enumerate(posti):
        url = (indirizzi or {}).get(int(m[2]))
        t = t.replace(segno(i), f"[{markdown(m[1])}]({indirizzo(url)})" if url else markdown(m[1]))
    return t


def fonte(n: dict) -> str:
    """La riga in fondo a un'apertura: da dove viene la notizia."""
    link = indirizzo(n["link"])
    lingua = LINGUE.get(n["lingua"], "")
    return f"\n\nLa notizia: [{markdown(n['titolo'])}]({link}), {markdown(n['testata'])}{f' ({lingua})' if lingua else ''}"


def anche(f) -> str:
    """Il link a un fatto preso altrove, in coda al messaggio che lo usa senza averlo messo nel testo."""
    if not f:
        return ""
    return f"\n\nFonte: [{markdown(f['testata'])}]({indirizzo(f['url'])})"


class NodeBB:
    attesa = 30  # secondi. Il pannello aspetta meno: ha una persona davanti

    def __init__(self, casa=None):
        casa = casa or A.CASA / "dati"
        try:
            d = json.loads((casa / "forum.json").read_text(encoding="utf-8"))
            f = casa / "gettone"
            if f.stat().st_mode & 0o077:
                raise Guasto(f"{f} si legge anche da altri: chmod 600")
            self.gettone = f.read_text(encoding="utf-8").strip()
        except FileNotFoundError as x:
            raise Guasto(f"manca {x.filename}: lo scrive server/avvia.sh") from None
        self.url, self.pubblico, self.uid, self.cid = d["url"].rstrip("/"), d.get("pubblico", "").rstrip("/"), d["uid"], d["cid"]
        self.sezioni = {int(c): s for s, c in self.cid.items()}
        with A.scrive() as c:
            for nick, uid in self.uid.items():
                c.execute("UPDATE persone SET esterno=? WHERE nick=? AND esterno IS NOT ?", (uid, nick, uid))

    def chiama(self, metodo: str, strada: str, uid: int, corpo=None, **q) -> dict:
        ind = f"{self.url}{strada}?{urllib.parse.urlencode({'_uid': uid, **q})}"
        dati = None if corpo is None else json.dumps(corpo).encode()
        r = urllib.request.Request(ind, dati, {"Authorization": f"Bearer {self.gettone}", "User-Agent": "forum/1.0", "Accept": "application/json", "Content-Type": "application/json"}, method=metodo)
        try:
            with urllib.request.urlopen(r, timeout=self.attesa) as x:
                return json.loads(x.read()).get("response") or {}
        except urllib.error.HTTPError as x:
            try:
                perche = json.loads(x.read()).get("status", {}).get("message", "")
            except Exception:
                perche = ""
            raise Guasto(f"{metodo} {strada}: {x.code} {str(perche)[:160]}".strip()) from None
        except (OSError, ValueError) as x:
            raise Guasto(f"{metodo} {strada}: {getattr(x, 'reason', x)}"[:200]) from None

    def _uid(self, p: dict) -> int:
        uid = self.uid.get(p["nick"]) or p["esterno"]
        if not uid:
            raise Guasto(f"{p['nick']} non ha un account sul forum: rilanciare server/avvia.sh")
        return uid

    # ---------- scrivere ----------

    def apri(self, p, sezione, titolo, testo, notizia, altra=None, indirizzi=None):
        r = self.chiama("POST", "/api/v3/topics", self._uid(p), {"cid": self.cid[sezione], "title": titolo, "content": con_link(testo, indirizzi) + anche(altra) + (fonte(notizia) if notizia else "")})
        return r["tid"], r["mainPid"]

    def rispondi(self, p, filo, testo, a=None, nome="", altra=None, indirizzi=None):
        return self.chiama("POST", f"/api/v3/topics/{int(filo)}", self._uid(p), {"content": con_link(testo, indirizzi) + anche(altra), **({"toPid": a} if a else {})})["pid"]

    def schede(self) -> int:
        """Porta sul forum le presentazioni cambiate dal pannello. Torna quante."""
        n = 0
        for p in A.righe("SELECT * FROM persone WHERE esterno IS NOT NULL"):
            segno, chiave = hashlib.sha256(p["chi"].encode()).hexdigest()[:16], f"scheda:{p['id']}"
            if A.imp(chiave) != segno:
                self.chiama("PUT", SCHEDA, p["esterno"], {"chi": p["chi"]})
                A.imposta(chiave, segno)
                n += 1
        return n

    def nasci(self, nick: str, chi: str, volto: str) -> int:
        """L'account di un personaggio nuovo, con la sua immagine (webp in base64). Torna l'uid, o 0 se sul forum quel nome è già di qualcuno. Ripetuta, torna lo stesso account."""
        try:
            return int(self.chiama("POST", NUOVO, min(self.uid.values()), {"nick": nick, "chi": chi, "volto": volto})["uid"])
        except Guasto as x:
            if f"{NUOVO}: 409" in str(x):
                return 0
            raise

    def vetrina(self, rete: dict) -> None:
        """Il grafo dei rapporti per la landing: il forum lo tiene da parte, il cancello lo legge da lì."""
        self.chiama("PUT", VETRINA, min(self.uid.values()), {"rete": rete})

    def scorta(self, foto: str = "") -> int:
        """Quante immagini restano per chi si iscrive. Con foto (webp in base64) prima ne aggiunge una."""
        return int(self.chiama("PUT", SCORTA, min(self.uid.values()), {"foto": foto} if foto else {})["libere"])

    # ---------- la moderazione e gli interruttori ----------

    def nascondi(self, pid: int, motivo: str = "", via: bool = True) -> bool:
        """Nasconde il messaggio di una persona, o lo rimette. Se apriva una discussione, vale per tutta la discussione. Falso se sul forum non c'è più."""
        try:
            self.chiama("PUT", NASCONDI, min(self.uid.values()), {"pid": pid, "nascosto": via, "motivo": motivo})
            return True
        except Guasto as x:
            if f"{NASCONDI}: 404" in str(x):
                return False
            raise

    def rimetti(self, pid: int) -> bool:
        return self.nascondi(pid, via=False)

    def interruttori(self, v=None) -> dict:
        """Come stanno gli interruttori del forum, dopo aver cambiato quelli in v."""
        return self.chiama("PUT", INTERRUTTORI, min(self.uid.values()), v or {})

    # ---------- leggere ----------

    def leggi(self) -> int:
        """Che cosa hanno scritto, corretto o tolto le persone vere dall'ultima volta. Torna quanti messaggi nuovi."""
        uid, nuovi = min(self.uid.values()), 0
        for _ in range(20):
            dal, da = int(A.imp("novita_dal") or 0), int(A.imp("novita_da") or 0)
            r = self.chiama("GET", NOVITA, uid, dal=dal, da=da, isc=int(A.imp("iscritti_da") or 0))
            with A.scrive():
                moderazione.via.clear()  # da qui in poi la copia lo sa da sola
                for v in r.get("via", []):  # prima ciò che è sparito: i messaggi dell'elenco sono quelli che valgono adesso, anche di chi è uscito e rientrato
                    self._togli(v["genere"], v["id"])
                for m in r.get("messaggi", []):
                    nuovi += self._prendi(m)
                    dal = max(dal, int(m["pid"]))
                for x in r.get("fermati", []):
                    moderazione.fermato(x)
                for x in r.get("iscritti", []):
                    avvisi.iscritto(x)
                A.imposta("novita_dal", dal)
                A.imposta("novita_da", int(r["ora"]))  # con altre pagine da leggere è la data dell'ultimo messaggio di questa: ferma, tornerebbe sempre la stessa pagina
                if "oraIscritti" in r:  # un segno a parte: il primo giro legge anche chi c'era già
                    A.imposta("iscritti_da", int(r["oraIscritti"]))
            if not r.get("altro"):
                break
        return nuovi

    def sbircia(self) -> tuple:
        """(i messaggi delle persone, ciò che è stato tolto) che leggi() deve ancora prendere, senza spostare i segni e senza toccare la copia. Per la moderazione, mentre un personaggio scrive."""
        dal, da, fuori, via = int(A.imp("novita_dal") or 0), int(A.imp("novita_da") or 0), [], []
        for _ in range(20):
            r = self.chiama("GET", NOVITA, min(self.uid.values()), dal=dal, da=da, isc=int(A.imp("iscritti_da") or 0))
            fuori += r.get("messaggi", [])
            via += r.get("via", [])
            if not r.get("altro"):
                break
            dal, da = max([dal, *(int(m["pid"]) for m in r.get("messaggi", []))]), int(r["ora"])
        return fuori, via

    def _prendi(self, m: dict) -> int:
        testo, quando = str(m["testo"])[:moderazione.LUNGO], m["quando"] / 1000
        moderazione.arrivato(m)  # prima della copia: confronta con ciò che c'era
        with A.scrive() as c:
            if c.execute("UPDATE messaggi SET testo=? WHERE esterno=?", (testo, m["pid"])).rowcount:
                if m["primo"]:
                    c.execute("UPDATE fili SET titolo=? WHERE esterno=?", (m["titolo"][:255], m["tid"]))
                return 0
            if freni.fermo(m["autore"]):
                return 0
            f = c.execute("SELECT id FROM fili WHERE esterno=?", (m["tid"],)).fetchone()
            if not f and not m["primo"]:
                return 0  # l'ha aperta qualcuno che non vuole essere letto: i personaggi ne restano fuori
            f = f[0] if f else c.execute("INSERT INTO fili(esterno,sezione,titolo,nato,ultimo,tetto) VALUES(?,?,?,?,?,?)",
                                         (m["tid"], self.sezioni.get(int(m["cid"]), "bar"), m["titolo"][:255], quando, quando, 5)).lastrowid
            c.execute("INSERT INTO messaggi(esterno,filo,autore,umano,testo,quando) VALUES(?,?,?,1,?,?)", (m["pid"], f, m["autore"], testo, quando))
            c.execute("UPDATE fili SET ultimo=max(ultimo,?) WHERE id=?", (min(quando, time.time()), f))
        return 1

    def _togli(self, genere: str, i) -> None:
        moderazione.tolto(genere, i)
        with A.scrive() as c:
            if genere == "persona":
                R.dimentica(str(i))
            elif genere == "iscritto":
                avvisi.uscito(int(i))
            elif genere == "post":
                c.execute("DELETE FROM messaggi WHERE esterno=?", (i,))
            elif genere == "tema":
                f = c.execute("SELECT id, notizia FROM fili WHERE esterno=?", (i,)).fetchone()
                if f:
                    c.execute("DELETE FROM messaggi WHERE filo=?", (f["id"],))
                    c.execute("UPDATE fili SET chiuso=1 WHERE id=?" if f["notizia"] else "DELETE FROM fili WHERE id=?", (f["id"],))
                    c.execute("DELETE FROM liti WHERE filo=?", (f["id"],))
            video.spazza(c)
