"""Le notizie del momento: legge i feed di fonti.json, unisce chi parla della stessa cosa, apre l'articolo solo dove il sito lo permette.

leggi=false in fonti.json: la testata non vuole che un modello usi i suoi testi, quindi la notizia serve solo a contare quanto se ne parla.
"""
import calendar
import datetime
import html
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import feedparser
import trafilatura

import archivio as A
import rete

FONTI = json.loads((Path(__file__).parent / "fonti.json").read_text(encoding="utf-8"))
AGENTE = "LettoreFeed/1.0"
FRESCHE = 40 * 3600
COMUNI = set("della dello delle degli dalla dalle nella nelle sulla sulle come dove quando anche sono stato stata essere hanno questo questa quello quella with from that this what have will into your about after over more than their been dopo prima ecco perché cosa nuovo nuova".split())
_ROBOT = {}


def pulito(t: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def fuori_casa(url: str) -> None:
    """Solo siti su internet. Gli indirizzi li propone anche un modello che ha letto le parole di una persona: la rete di casa non si tocca."""
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("indirizzo non valido")
    rete.indirizzi(u.hostname, u.port or 443)


class _Rinvii(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        fuori_casa(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Proxy(urllib.request.BaseHandler):
    """Ogni collegamento, anche dopo un rinvio, lo fa rete.py sull'indirizzo che ha controllato: qui il nome si risolverebbe due volte. Non è ProxyHandler, che su macOS salta il proxy per i siti esclusi nelle impostazioni o in NO_PROXY."""
    handler_order = 100

    def http_open(self, req):
        req.set_proxy(rete.proxy().removeprefix("http://"), "http")

    https_open = http_open


APRI = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Proxy, _Rinvii)


def scarica(url: str, massimo: int = 3_000_000) -> bytes:
    if not re.match(r"https?://", url):
        raise ValueError("indirizzo non valido")
    fuori_casa(url)
    with APRI.open(urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "*/*"}), timeout=15) as r:
        return r.read(massimo)


def permesso(url: str) -> bool:
    """robots.txt del sito, riletto ogni giorno. Conta anche il segnale ai-input=no."""
    casa = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(url))
    v = _ROBOT.get(casa)
    if not v or time.time() - v[0] > 86400:
        rp = urllib.robotparser.RobotFileParser()
        try:
            testo = scarica(casa + "/robots.txt", 200_000).decode("utf-8", "replace")
            rp.parse(testo.splitlines())
            no = bool(re.search(r"(?im)^\s*content-signal:.*ai-input\s*=\s*no", testo))
        except urllib.error.HTTPError as x:
            rp.parse([])
            no = x.code in (401, 403) or x.code >= 500
        except Exception:
            no = True
        v = _ROBOT[casa] = (time.time(), rp, no)
    return not v[2] and v[1].can_fetch(AGENTE, url)


def raccogli() -> int:
    """Tutti i feed in parallelo. Torna quante notizie nuove."""
    def uno(f):
        try:
            return f, feedparser.parse(scarica(f["feed"])).entries[:60]
        except Exception as x:
            return f, x
    ora, nuove, giu = time.time(), 0, []
    with ThreadPoolExecutor(12) as e:
        presi = list(e.map(uno, FONTI))
    with A.scrive() as c:
        for f, voci in presi:
            if isinstance(voci, Exception):
                giu.append(f"{f['testata']} ({str(voci)[:60] or type(voci).__name__})")
                continue
            for v in voci:
                d = v.get("published_parsed") or v.get("updated_parsed")
                uscita, link, titolo = calendar.timegm(d) if d else 0, v.get("link", ""), pulito(v.get("title"))
                if not ora - FRESCHE < uscita < ora + 3600 or not link.startswith("http") or len(titolo) < 15:
                    continue
                corpo = pulito((v.get("content") or [{}])[0].get("value", ""))
                nuove += c.execute("INSERT OR IGNORE INTO notizie(link,testata,titolo,sommario,testo,tema,lingua,uscita,vista,stato) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                   (link, f["testata"], titolo[:250], pulito(v.get("summary"))[:600], corpo[:9000] if len(corpo) > 1200 and f["leggi"] else "", f["tema"], f["lingua"], uscita, ora, "nuova" if f["leggi"] else "conta")).rowcount
        c.execute("DELETE FROM notizie WHERE vista<? AND id NOT IN (SELECT notizia FROM fili WHERE notizia IS NOT NULL)", (ora - 14 * 86400,))
    if giu:
        A.nota("feed", "non rispondono: " + ", ".join(giu))
    raggruppa()
    return nuove


def parole(t: str) -> set:
    return {w[:7] for w in re.findall(r"\w{4,}", t.lower()) if w not in COMUNI}


def raggruppa() -> None:
    """La stessa notizia su testate diverse ha lo stesso gruppo: almeno tre parole in comune, e un terzo del titolo più corto."""
    n, gruppi = A.righe("SELECT id, titolo FROM notizie WHERE uscita>? ORDER BY uscita", time.time() - 2 * FRESCHE), []
    with A.scrive() as c:
        for x in n:
            w = parole(x["titolo"])
            g = next((g for g in gruppi if len(w & g[1]) >= 3 and len(w & g[1]) / max(1, min(len(w), len(g[1]))) > .45), None)
            if not g:
                g = (x["id"], w)
                gruppi.append(g)
            c.execute("UPDATE notizie SET gruppo=? WHERE id=?", (g[0], x["id"]))


def vetrina(temi: list, quante: int, vuote: list = ()) -> list:
    """Le notizie da mostrare a un personaggio: fresche, più volte del suo tema, quelle di cui parlano in tanti più in alto. vuote: le sezioni dove non si apre niente da giorni, che salgono un po'. Mai un gruppo già usato."""
    r = A.righe("SELECT n.*, (SELECT count(DISTINCT testata) FROM notizie WHERE gruppo=n.gruppo) quante FROM notizie n WHERE stato='nuova' AND uscita>? "
                "AND NOT EXISTS (SELECT 1 FROM notizie x WHERE x.gruppo=n.gruppo AND x.stato='usata')", time.time() - FRESCHE)
    punti = lambda x: (2 if x["tema"] in temi else 0) + (1.2 if x["tema"] in vuote else 0) + (.8 if x["lingua"] == "it" else 0) + min(3, x["quante"] - 1) * 1.2 - (time.time() - x["uscita"]) / 86400
    fuori, testate, gruppi = [], {}, set()
    for x in sorted(r, key=punti, reverse=True):
        if x["gruppo"] in gruppi or testate.get(x["testata"], 0) >= 2:
            continue
        gruppi.add(x["gruppo"])
        testate[x["testata"]] = testate.get(x["testata"], 0) + 1
        fuori.append(x)
        if len(fuori) == quante:
            break
    return fuori


def segna(i: int, stato: str) -> None:
    with A.scrive() as c:
        c.execute("UPDATE notizie SET stato=? WHERE id=?", (stato, i))


def di(i):
    """Una notizia nella forma che usa voce.py."""
    r = A.riga("SELECT * FROM notizie WHERE id=?", i) if i else None
    return {**dict(r), "data": f"{datetime.date.fromtimestamp(r['uscita']):%d/%m/%Y}", "dossier": json.loads(r["dossier"] or "{}")} if r else None


# Il testo grezzo di un libro caricato da chissà chi: pagine lunghissime, spesso coperte da diritti. La scheda (/details/) invece si può citare.
GREZZE = re.compile(r"^https?://(?:[\w-]+\.)*archive\.org/(?:stream|download)/", re.I)


def citabile(url: str) -> bool:
    """La pagina di un fatto del dossier: esiste, e il sito non esclude i programmi. Le testate con leggi=false restano fuori anche da qui."""
    if GREZZE.match(url):
        return False
    try:
        casa = urllib.parse.urlsplit(url).netloc.lower().removeprefix("www.")
        if any(not f["leggi"] and urllib.parse.urlsplit(f["feed"]).netloc.lower().removeprefix("www.") == casa for f in FONTI) or not permesso(url):
            return False
        return bool(scarica(url, 2000))
    except Exception:
        return False


def salva_dossier(i: int, d: dict) -> None:
    with A.scrive() as c:
        c.execute("UPDATE notizie SET dossier=? WHERE id=?", (json.dumps(d, ensure_ascii=False), i))


def prepara(r):
    """Il testo intero, dal feed o dalla pagina. Senza testo sufficiente la notizia non si usa: non si spiega ciò che non si è letto."""
    t = r["testo"]
    if len(t) < 700:
        try:
            t = trafilatura.extract(scarica(r["link"]).decode("utf-8", "replace"), include_comments=False, include_tables=False) or "" if permesso(r["link"]) else ""
        except Exception as x:
            A.nota("articolo", f"{r['link']}: {x}")
            t = ""
    if len(t) < 700:
        segna(r["id"], "scartata")
        return None
    with A.scrive() as c:
        c.execute("UPDATE notizie SET testo=? WHERE id=?", (t[:9000], r["id"]))
    return di(r["id"])
