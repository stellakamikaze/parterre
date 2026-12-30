"""Che cosa sa chi gestisce senza guardare il pannello: chi si iscrive, che cosa si è rotto, chi consuma troppo. Noi lo mandiamo su Telegram.

avvisa() mette in coda, invia() manda tutto ciò che aspetta in un messaggio solo. Tutti e due girano in un filo loro, acceso da demone.py: dopo un errore il demone può dormire un'ora, e l'avviso non lo aspetta.
Le prove e le copie mettono in coda e basta. Negli avvisi non entra mai ciò che ha scritto una persona: solo il suo nome utente.
"""
import re
import os
import subprocess
import threading
import time
import traceback
from pathlib import Path

import archivio as A
import freni

GIORNO = 86400
OGNI = 6 * 3600        # lo stesso guasto non si ripete prima
GIRO = 20              # secondi fra un controllo e l'altro
AL_GIORNO = 20         # iscritti annunciati uno per uno in 24 ore: iscriversi è un gesto pubblico, e non deve diventare un modo per tempestare chi gestisce
FERMO = 2 * 3600       # da quanto il demone non finisce un giro
MASSIMA = 6 * 3600     # attesa più lunga fra due invii non riusciti
TIENE = 30 * GIORNO
MANDA = Path(os.environ.get("FORUM_AVVISI") or Path(__file__).with_name("avvisa.esempio.sh"))  # uno script che riceve il testo su stdin e lo manda dove vuoi
PANNELLO = os.environ.get("FORUM_PANNELLO_INDIRIZZO") or "http://127.0.0.1:8798"
TIPI = (("limite", "è finita la quota dell'abbonamento", re.compile(r"\blimit\b|quota|rate.?limit|\b429\b", re.I)),
        ("accesso", "l'accesso al modello è scaduto o viene rifiutato", re.compile(r"oauth|expired|log ?in\b|authenticat|api key|\b40[13]\b", re.I)),
        ("tempo", "il modello non ha risposto in tempo", re.compile(r"nessuna risposta in|timed? ?out", re.I)))


def dal() -> float:
    """Da quando si avvisa: il primo giro. Ciò che c'era prima non fa partire niente."""
    if not A.imp("avvisi_dal"):
        A.imposta("avvisi_dal", time.time())
    return float(A.imp("avvisi_dal"))


def avvisa(chiave: str, testo: str, ogni: float = 0) -> bool:
    """Mette in coda un avviso. ogni: se la stessa chiave è già uscita da meno di tanti secondi, niente."""
    with A.scrive() as c:
        if ogni and c.execute("SELECT 1 FROM avvisi WHERE chiave=? AND quando>?", (chiave, time.time() - ogni)).fetchone():
            return False
        c.execute("INSERT INTO avvisi(quando,chiave,testo) VALUES(?,?,?)", (time.time(), chiave, testo))
    return True


def nome(n: str) -> str:
    """Un nome utente scelto da una persona. Il segno invisibile dopo il punto evita che Telegram ne faccia un link."""
    return re.sub(r"\s+", " ", str(n))[:40].replace(".", ".\u2060")


def dove(x: BaseException) -> str:
    """Il punto del programma dove è nato un errore."""
    t = traceback.extract_tb(x.__traceback__)
    return f"{Path(t[-1].filename).name}, riga {t[-1].lineno}" if t else "un punto sconosciuto"


# ---------- gli iscritti ----------

def iscritto(x: dict) -> None:
    """Una persona nuova o cambiata, come la racconta il forum: {uid, nome, quando (ms), confermata, newsletter}. L'indirizzo email non arriva mai qui."""
    quando = x["quando"] / 1000
    with A.scrive() as c:
        prima = c.execute("SELECT nome FROM iscritti WHERE uid=?", (x["uid"],)).fetchone()
        if prima and prima["nome"].casefold() != x["nome"].casefold():  # il conto e i tetti seguono la persona
            for t, campo in (("uso", "per"), ("tentate", "chi")):
                c.execute(f"UPDATE {t} SET {campo}=? WHERE {campo}=?", (freni.impronta(x["nome"]), freni.impronta(prima["nome"])))
            c.execute("UPDATE moderazione SET autore=? WHERE autore=?", (x["nome"], prima["nome"]))
        c.execute("INSERT INTO iscritti(uid,nome,quando,confermata,newsletter,avvisato) VALUES(?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET nome=excluded.nome, confermata=excluded.confermata, newsletter=excluded.newsletter",
                  (x["uid"], x["nome"], quando, bool(x["confermata"]), bool(x["newsletter"]), quando < dal() - 3600))  # un'ora di margine: fra il modulo nuovo e il programma nuovo passano minuti


def uscito(uid: int) -> None:
    """Ha chiuso l'account: restano le chiamate, senza più dire per chi."""
    with A.scrive() as c:
        r = c.execute("SELECT nome FROM iscritti WHERE uid=?", (uid,)).fetchone()
        if r:
            i = freni.impronta(r["nome"])
            c.execute("UPDATE uso SET per=? WHERE per=?", (freni.CHIUSO, i))
            c.execute("DELETE FROM iscritti WHERE uid=?", (uid,))
            c.execute("DELETE FROM moderazione WHERE autore=?", (r["nome"],))
            c.execute("DELETE FROM avvisi WHERE chiave IN (?,?,?,?)", (f"iscritto:{uid}", f"molto:{i}", f"moderazione:{i}", f"guarda:{i}"))


def _nuovi() -> None:
    for r in A.righe("SELECT * FROM iscritti WHERE confermata=1 AND avvisato=0 ORDER BY quando"):
        if A.valore("SELECT count(*) FROM avvisi WHERE chiave LIKE 'iscritto:%' AND quando>?", time.time() - GIORNO) < AL_GIORNO:
            avvisa(f"iscritto:{r['uid']}", f"si è iscritto qualcuno di nuovo, {nome(r['nome'])}.")
        else:
            avvisa("iscritti", f"più di {AL_GIORNO} iscritti nuovi in un giorno: gli altri sono nel pannello.", GIORNO)
        with A.scrive() as c:
            c.execute("UPDATE iscritti SET avvisato=1 WHERE uid=?", (r["uid"],))


# ---------- i guasti e i consumi ----------

def _modelli() -> None:
    """Le chiamate fallite, per tipo. La finestra è più corta di OGNI: un errore già detto non torna."""
    visti = {}
    for r in A.righe("SELECT * FROM uso WHERE esito LIKE 'errore%' AND quando>? ORDER BY id", max(dal(), time.time() - OGNI + 600)):
        if freni.RIFIUTO.search(r["esito"]):
            if r["per"]:
                continue  # lo dice _fermati
            che = ("rifiuto", "ha rifiutato un testo per le sue regole d'uso")
        else:
            che = next(((k, t) for k, t, cerca in TIPI if cerca.search(r["esito"])), ("altro", "la chiamata è fallita"))
        visti.setdefault(che, []).append(r)
    for (k, t), righe in visti.items():
        n = len(righe)
        avvisa(f"modello:{k}", f"errore dei modelli, {t}. {'Una chiamata fallita' if n == 1 else f'{n} chiamate fallite'}, l'ultima alle {time.strftime('%H:%M', time.localtime(righe[-1]['quando']))} con {righe[-1]['modello'].split(':')[0]}. Il testo è nel registro del pannello.", OGNI)


def _consumi() -> None:
    chi = {freni.impronta(r["nome"]): r["nome"] for r in A.righe("SELECT nome FROM iscritti")}
    da, soglia = max(dal(), time.time() - GIORNO), int(float(A.imp("avviso_risposte")))
    for r in A.righe("SELECT chi, count(*) n FROM tentate WHERE che='risposta' AND quando>? GROUP BY chi HAVING n>=?", da, soglia) if soglia else ():
        avvisa(f"molto:{r['chi']}", f"{nome(chi.get(r['chi'], 'una persona'))} ha avuto {r['n']} risposte in 24 ore. Il massimo per una persona è {A.imp('risposte_per_persona')}.", GIORNO)
    for che, tetto, t in (("risposta", "risposte_a_tutti", "le risposte alle persone"), ("video", "video_a_tutti", "i video guardati"), ("giudizio", "giudizi_a_tutti", "i controlli della moderazione")):
        if float(A.imp(tetto)) and freni.pieno(che, tetto):
            avvisa(f"pieno:{che}", f"{t} hanno raggiunto il tetto di {A.imp(tetto)} in 24 ore. Le prossime aspettano.", GIORNO)
    if A.valore("SELECT count(*) FROM uso WHERE date(quando,'unixepoch','localtime')=date('now','localtime')") >= float(A.imp("chiamate_al_giorno")) > 0:
        avvisa("chiamate", f"raggiunto il tetto di {A.imp('chiamate_al_giorno')} chiamate ai modelli: per oggi i personaggi si fermano.", GIORNO * .75)
    for r in A.righe("SELECT * FROM tentate WHERE che='fermo' AND quando>?", da):
        avvisa(f"fermo:{r['id']}", f"il modello ha rifiutato per le sue regole d'uso un messaggio di {nome(chi.get(r['chi'], 'una persona'))}. La discussione è chiusa ai personaggi, e questa persona resta senza risposte per una settimana.", 2 * GIORNO)


def guarda(nato: float = 0) -> None:
    """Cerca nell'archivio ciò che merita un avviso. nato: quando è partito il programma, che appena acceso ha un battito vecchio."""
    dal()
    freni.scorda()
    _nuovi()
    _modelli()
    _consumi()
    battito = max(nato, float(A.imp("battito") or 0))
    if battito and time.time() - battito > FERMO and not A.riga("SELECT 1 FROM avvisi WHERE chiave='muto' AND quando>?", battito):
        avvisa("demone", "il programma dei personaggi non finisce un giro da due ore.", OGNI)
    with A.scrive() as c:
        c.execute("DELETE FROM avvisi WHERE mandato>0 AND quando<?", (time.time() - TIENE,))


# ---------- mandare ----------

def telegram(testo: str) -> None:
    r = subprocess.run(["/bin/bash", str(MANDA)], input=testo, capture_output=True, text=True, timeout=90)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-150:] or f"uscita {r.returncode}")


def invia(manda=telegram) -> int:
    """Manda ciò che aspetta, in un messaggio solo. Torna quanti. Se non parte resta in coda, e l'errore arriva a chi chiama."""
    q = A.righe("SELECT * FROM avvisi WHERE mandato=0 ORDER BY id")
    if not q:
        return 0
    testi = [r["testo"] for r in q]
    corpo = f"Parterre: {testi[0]}" if len(testi) == 1 else "Parterre\n" + "\n".join(f"- {t[0].upper()}{t[1:]}" for t in testi[:30]) + (f"\n- E altri {len(testi) - 30}, nel pannello." if len(testi) > 30 else "")
    segni, tutti = ",".join("?" * len(q)), [r["id"] for r in q]
    try:
        manda(f"{corpo}\n\n{PANNELLO}")
    except Exception:
        with A.scrive() as c:
            c.execute(f"UPDATE avvisi SET tentativi=tentativi+1 WHERE id IN ({segni})", tutti)
        raise
    with A.scrive() as c:
        c.execute(f"UPDATE avvisi SET mandato=? WHERE id IN ({segni})", (time.time(), *tutti))
    return len(q)


class Filo:
    """Un giro di controllo e invio. Dopo un errore si riprova sempre più di rado, e nel registro resta una riga sola finché l'errore è lo stesso."""
    def __init__(self, manda=telegram):
        self.nato, self.manda, self.attesa, self.dopo, self.detto = time.time(), manda, 0, 0, ""

    def giro(self) -> None:
        guasto = ""
        try:
            guarda(self.nato)
        except Exception as x:
            guasto = f"controllo non riuscito: {A.errore(x)}"
        if time.time() >= self.dopo:
            try:
                invia(self.manda)
                self.attesa = 0
            except Exception as x:
                self.attesa = min(MASSIMA, max(60, self.attesa * 2))
                self.dopo = time.time() + self.attesa
                guasto = f"avviso non mandato, riprovo: {A.errore(x)}"
        elif self.attesa:
            guasto = self.detto  # sta aspettando: l'errore è ancora quello
        if guasto and guasto != self.detto:
            A.nota("avvisi", guasto)
        self.detto = guasto


def avvia() -> None:
    f = Filo()

    def corri():
        while True:
            try:
                f.giro()
            except Exception:
                traceback.print_exc()  # nemmeno il registro si scrive: resta il file di launchd
            time.sleep(GIRO)
    threading.Thread(target=corri, name="avvisi", daemon=True).start()
