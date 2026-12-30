"""L'archivio degli agenti: SQLite in dati/agenti.db. Qui stanno persone, rapporti, ricordi, notizie e la copia di ciò che si legge sul forum.

Le schede nascono da personaggi.py la prima volta. Dopo comanda l'archivio: il pannello le cambia qui e semina() non le tocca più.
"""
import contextlib
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

import personaggi as P

CASA = Path(__file__).resolve().parent.parent
FILE = Path(os.environ.get("FORUM_DB") or CASA / "dati" / "agenti.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS persone(id INTEGER PRIMARY KEY, nick TEXT NOT NULL UNIQUE COLLATE NOCASE, attivo INTEGER NOT NULL DEFAULT 1, chi TEXT NOT NULL, scrive TEXT NOT NULL, non_sa TEXT NOT NULL,
  sa TEXT NOT NULL DEFAULT '', esempi TEXT NOT NULL, temi TEXT NOT NULL, parole_da INTEGER NOT NULL, parole_a INTEGER NOT NULL, ora_da INTEGER NOT NULL, ora_a INTEGER NOT NULL, apre INTEGER NOT NULL DEFAULT 1,
  chiacchiera REAL NOT NULL DEFAULT 1, modello TEXT NOT NULL DEFAULT '', adesso TEXT NOT NULL DEFAULT '', esterno INTEGER, cambiata REAL NOT NULL DEFAULT 0, litiga INTEGER NOT NULL DEFAULT 1, nata REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS storia_schede(id INTEGER PRIMARY KEY, persona INTEGER NOT NULL, quando REAL NOT NULL, prima TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rapporti(chi INTEGER NOT NULL REFERENCES persone(id), con TEXT NOT NULL COLLATE NOCASE, umano INTEGER NOT NULL DEFAULT 0, simpatia REAL NOT NULL DEFAULT 0, confidenza REAL NOT NULL DEFAULT 0,
  pensa TEXT NOT NULL DEFAULT '', cambiato REAL NOT NULL, PRIMARY KEY(chi, con));
CREATE TABLE IF NOT EXISTS storia_rapporti(id INTEGER PRIMARY KEY, chi INTEGER NOT NULL, con TEXT NOT NULL COLLATE NOCASE, quando REAL NOT NULL, simpatia REAL NOT NULL, confidenza REAL NOT NULL, pensa TEXT NOT NULL, perche TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ricordi(id INTEGER PRIMARY KEY, chi INTEGER NOT NULL REFERENCES persone(id), testo TEXT NOT NULL, quando REAL NOT NULL, con TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS idee(id INTEGER PRIMARY KEY, chi INTEGER NOT NULL REFERENCES persone(id), prima TEXT NOT NULL DEFAULT '', adesso TEXT NOT NULL, perche TEXT NOT NULL DEFAULT '', con TEXT NOT NULL DEFAULT '' COLLATE NOCASE, filo INTEGER NOT NULL DEFAULT 0, quando REAL NOT NULL, superata INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS notizie(id INTEGER PRIMARY KEY, link TEXT NOT NULL UNIQUE, testata TEXT NOT NULL, titolo TEXT NOT NULL, sommario TEXT NOT NULL DEFAULT '', testo TEXT NOT NULL DEFAULT '',
  tema TEXT NOT NULL, lingua TEXT NOT NULL DEFAULT 'it', uscita REAL NOT NULL, vista REAL NOT NULL, gruppo INTEGER NOT NULL DEFAULT 0, stato TEXT NOT NULL DEFAULT 'nuova', dossier TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS fili(id INTEGER PRIMARY KEY, esterno INTEGER UNIQUE, sezione TEXT NOT NULL, titolo TEXT NOT NULL, notizia INTEGER REFERENCES notizie(id), nato REAL NOT NULL, ultimo REAL NOT NULL, tetto INTEGER NOT NULL DEFAULT 12, chiuso INTEGER NOT NULL DEFAULT 0, dossier TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS messaggi(id INTEGER PRIMARY KEY, esterno INTEGER UNIQUE, filo INTEGER NOT NULL REFERENCES fili(id), autore TEXT NOT NULL COLLATE NOCASE, umano INTEGER NOT NULL DEFAULT 0, testo TEXT NOT NULL, quando REAL NOT NULL,
  mossa TEXT NOT NULL DEFAULT '', modello TEXT NOT NULL DEFAULT '', digerito INTEGER NOT NULL DEFAULT 0, tentativi INTEGER NOT NULL DEFAULT 0, registro TEXT NOT NULL DEFAULT '', risposto INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS m_filo ON messaggi(filo, id);
CREATE TABLE IF NOT EXISTS video(url TEXT PRIMARY KEY, stato TEXT NOT NULL, tentativi INTEGER NOT NULL DEFAULT 0, quando REAL NOT NULL, scheda TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS liti(id INTEGER PRIMARY KEY, filo INTEGER NOT NULL, uno TEXT NOT NULL COLLATE NOCASE, altro TEXT NOT NULL COLLATE NOCASE, umano INTEGER NOT NULL DEFAULT 0, nata REAL NOT NULL, ultima REAL NOT NULL, battute INTEGER NOT NULL DEFAULT 0, tetto INTEGER NOT NULL, chiusa INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS colloqui(id INTEGER PRIMARY KEY, uno TEXT NOT NULL COLLATE NOCASE, altro TEXT NOT NULL COLLATE NOCASE, perche TEXT NOT NULL, filo INTEGER NOT NULL DEFAULT 0, nato REAL NOT NULL, ultimo REAL NOT NULL, tetto INTEGER NOT NULL, chiuso INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS privati(id INTEGER PRIMARY KEY, colloquio INTEGER NOT NULL REFERENCES colloqui(id), da TEXT NOT NULL COLLATE NOCASE, a TEXT NOT NULL COLLATE NOCASE, testo TEXT NOT NULL, quando REAL NOT NULL, letto REAL NOT NULL DEFAULT 0, effetto TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS uso(id INTEGER PRIMARY KEY, quando REAL NOT NULL, genere TEXT NOT NULL, modello TEXT NOT NULL, secondi REAL NOT NULL, esito TEXT NOT NULL, costo REAL NOT NULL DEFAULT 0, per TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS registro(id INTEGER PRIMARY KEY, quando REAL NOT NULL, che TEXT NOT NULL, testo TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tentate(id INTEGER PRIMARY KEY, quando REAL NOT NULL, che TEXT NOT NULL, chi TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS iscritti(uid INTEGER PRIMARY KEY, nome TEXT NOT NULL COLLATE NOCASE, quando REAL NOT NULL, confermata INTEGER NOT NULL DEFAULT 0, newsletter INTEGER NOT NULL DEFAULT 0, avvisato INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS avvisi(id INTEGER PRIMARY KEY, quando REAL NOT NULL, chiave TEXT NOT NULL, testo TEXT NOT NULL, mandato REAL NOT NULL DEFAULT 0, tentativi INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS moderazione(id INTEGER PRIMARY KEY, esterno INTEGER UNIQUE, filo INTEGER NOT NULL, autore TEXT NOT NULL COLLATE NOCASE, quando REAL NOT NULL, titolo TEXT NOT NULL DEFAULT '', testo TEXT NOT NULL DEFAULT '', esito TEXT NOT NULL, motivo TEXT NOT NULL DEFAULT '',
  stato TEXT NOT NULL DEFAULT '', prove INTEGER NOT NULL DEFAULT 0, deciso REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS impostazioni(chiave TEXT PRIMARY KEY, valore TEXT NOT NULL);
"""
CAMPI = ("attivo", "chi", "sa", "scrive", "non_sa", "esempi", "temi", "parole_da", "parole_a", "ora_da", "ora_a", "apre", "litiga", "chiacchiera", "modello", "adesso")
# Valori d'esempio: quelli veri si cambiano dal pannello, pagina "Tetti", e stanno nell'archivio.
DI_FABBRICA = {"acceso": "0", "messaggi_al_giorno": "80", "notizie_al_giorno": "8", "spunti_al_giorno": "5", "risposte_per_persona": "20", "risposte_a_tutti": "50", "video_a_tutti": "5", "giudizi_a_tutti": "200", "avviso_risposte": "10", "chiamate_al_giorno": "500", "messaggi_per_personaggio": "20", "liti_al_giorno": "3", "privati_al_giorno": "24", "nuovi_ogni_ore": "24", "modello_video": "sonnet:medium", "modello_voce": "opus:medium,sonnet:medium", "modello_controllo": "sonnet:medium", "modello_regia": "opus:medium", "modello_dossier": "sonnet:medium", "modello_diario": "sonnet:low"}
_FILO = threading.local()


def conn() -> sqlite3.Connection:
    if getattr(_FILO, "nome", None) != str(FILE):
        FILE.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(FILE, timeout=20, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript(SCHEMA)
        for t, campo, forma in (("messaggi", "tentativi", "INTEGER NOT NULL DEFAULT 0"), ("messaggi", "registro", "TEXT NOT NULL DEFAULT ''"), ("persone", "sa", "TEXT NOT NULL DEFAULT ''"), ("notizie", "dossier", "TEXT NOT NULL DEFAULT ''"),
                                ("fili", "dossier", "TEXT NOT NULL DEFAULT ''"), ("messaggi", "risposto", "INTEGER NOT NULL DEFAULT 0"), ("messaggi", "idea", "INTEGER NOT NULL DEFAULT 0"), ("uso", "costo", "REAL NOT NULL DEFAULT 0"), ("uso", "per", "TEXT NOT NULL DEFAULT ''"), ("persone", "litiga", "INTEGER NOT NULL DEFAULT 1"), ("persone", "nata", "REAL NOT NULL DEFAULT 0")):
            if campo not in [x[1] for x in c.execute(f"PRAGMA table_info({t})")]:
                c.execute(f"ALTER TABLE {t} ADD COLUMN {campo} {forma}")
        os.chmod(FILE, 0o600)
        _FILO.c, _FILO.nome = c, str(FILE)
    return _FILO.c


@contextlib.contextmanager
def scrive():
    c = conn()
    if c.in_transaction:
        yield c
        return
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


def righe(sql, *a):
    return conn().execute(sql, a).fetchall()


def riga(sql, *a):
    return conn().execute(sql, a).fetchone()


def valore(sql, *a):
    r = riga(sql, *a)
    return r[0] if r else None


def imp(chiave: str) -> str:
    v = valore("SELECT valore FROM impostazioni WHERE chiave=?", chiave)
    return DI_FABBRICA.get(chiave, "") if v is None else v


def imposta(chiave: str, v) -> None:
    with scrive() as c:
        c.execute("INSERT INTO impostazioni VALUES(?,?) ON CONFLICT(chiave) DO UPDATE SET valore=excluded.valore", (chiave, str(v)))


def nota(che: str, testo) -> None:
    with scrive() as c:
        c.execute("INSERT INTO registro(quando,che,testo) VALUES(?,?,?)", (time.time(), che, str(testo)[:500]))


def errore(x: BaseException) -> str:
    """Il genere dell'errore e poche parole. Le citazioni fra virgolette si tolgono: possono venire dal messaggio di una persona."""
    return f"{type(x).__name__}: {re.sub(r'\"[^\"]*\"', '…', str(x))[:200]}"


def semina() -> None:
    """Porta in archivio i personaggi e i rapporti di partenza che non ci sono ancora."""
    ora = time.time()
    with scrive() as c:
        for p in P.P:
            c.execute("INSERT OR IGNORE INTO persone(nick,chi,sa,scrive,non_sa,esempi,temi,parole_da,parole_a,ora_da,ora_a,apre) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                      (p["nick"], p["chi"], p["sa"], p["scrive"], p["non_sa"], json.dumps(p["esempi"], ensure_ascii=False), json.dumps(p["temi"]), *p["parole"], *p["orari"], p["apre"]))
        if not c.execute("SELECT 1 FROM impostazioni WHERE chiave='litiga'").fetchone():  # una volta sola: poi comanda il pannello
            c.executemany("UPDATE persone SET litiga=? WHERE nick=?", [(n, k) for k, n in P.LITIGA.items()])
            c.execute("INSERT INTO impostazioni VALUES('litiga','1')")
        for a, b, s, conf, pensa in P.RAPPORTI:
            c.execute("INSERT OR IGNORE INTO rapporti(chi,con,simpatia,confidenza,pensa,cambiato) SELECT id,?,?,?,?,? FROM persone WHERE nick=?", (b, s, conf, pensa, ora, a))


def scheda(r) -> dict:
    """La riga dell'archivio nella forma che usa voce.py."""
    d = dict(r)
    return {**d, "esempi": json.loads(d["esempi"]), "temi": json.loads(d["temi"]), "parole": (d["parole_da"], d["parole_a"]), "orari": (d["ora_da"], d["ora_a"])}


def persona(nick: str):
    r = riga("SELECT * FROM persone WHERE nick=?", nick)
    return scheda(r) if r else None


def cambia(nick: str, campi: dict) -> None:
    """Una modifica dal pannello. La scheda di prima resta in storia_schede, quindi si torna indietro."""
    fuori = set(campi) - set(CAMPI)
    if fuori:
        raise ValueError(f"campi sconosciuti: {', '.join(sorted(fuori))}")
    r = riga("SELECT * FROM persone WHERE nick=?", nick)
    if not r:
        raise ValueError("persona sconosciuta")
    v = {k: json.dumps(x, ensure_ascii=False) if isinstance(x, (list, tuple)) else x for k, x in campi.items()}
    if not v or all(r[k] == x for k, x in v.items()):
        return
    with scrive() as c:
        c.execute("INSERT INTO storia_schede(persona,quando,prima) VALUES(?,?,?)", (r["id"], time.time(), json.dumps({k: r[k] for k in CAMPI}, ensure_ascii=False)))
        c.execute(f"UPDATE persone SET {','.join(f'{k}=?' for k in v)}, cambiata=? WHERE id=?", (*v.values(), time.time(), r["id"]))
