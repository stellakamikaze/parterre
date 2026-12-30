"""Il ritmo del forum senza modelli e senza rete: fa girare il programma vero su un orologio finto e un archivio a parte, e misura le raffiche e i silenzi. Ogni giorno scrivono anche delle persone: dice a quante si risponde presto, tardi o mai.
  .venv/bin/python prove/ritmo.py [GIORNI] [CARTELLA_AGENTI]        la seconda serve a confrontare il codice di prima"""
import collections, datetime as D, itertools, os, random, statistics as S, sys, tempfile, time, types
from pathlib import Path
GIORNI = int(sys.argv[1]) if len(sys.argv) > 1 else 7
_T = tempfile.TemporaryDirectory(prefix="forum-ritmo-"); os.environ["FORUM_DB"] = _T.name + "/agenti.db"
sys.path.insert(0, sys.argv[2] if len(sys.argv) > 2 else str(Path(__file__).resolve().parent.parent / "agenti"))
import archivio as A, giro as G
A.semina(); A.imposta("acceso", 1); A.conn().execute("PRAGMA synchronous=OFF")
PERSONE, arrivati, avute = 25, {}, {}  # messaggi di persone al giorno; quando ognuno è stato risposto
ora = [D.datetime(2027, 1, 11).timestamp()]; numeri = itertools.count(1); random.seed(3)
time.time = lambda: ora[0]
class Adesso(D.datetime):
    @classmethod
    def now(cls, tz=None): return cls.fromtimestamp(ora[0])
G.datetime = types.SimpleNamespace(datetime=Adesso, date=D.date, timedelta=D.timedelta, time=D.time)
class Muto:
    def leggi(self):
        """Una persona ogni tanto: apre, chiede, commenta o chiama qualcuno per nome."""
        g = D.datetime.fromtimestamp(ora[0])
        if random.random() >= PERSONE * G.vita_del(g.date())[g.hour] / 1440: return 0
        che, vivi = random.choices(["apre", "chiede", "dice", "nome"], [1, 3, 5, 1])[0], A.righe("SELECT id FROM fili WHERE ultimo>?", ora[0] - 43200)
        with A.scrive() as c:
            if che == "apre" or not vivi: che, f = "apre", c.execute("INSERT INTO fili(esterno,sezione,titolo,nato,ultimo,tetto) VALUES(?,'bar','t',?,?,5)", (next(numeri), ora[0], ora[0])).lastrowid
            else: f = random.choice(vivi)["id"]
            testo = {"apre": "Ciao.", "chiede": "Quanto costa?", "dice": "Anche da me.", "nome": f"{random.choice(G.persone())['nick']}, che dici?"}[che]
            i = c.execute("INSERT INTO messaggi(esterno,filo,autore,umano,testo,quando) VALUES(?,?,?,1,?,?)", (next(numeri), f, f"ospite{next(numeri)}", testo, ora[0])).lastrowid
            c.execute("UPDATE fili SET ultimo=? WHERE id=?", (ora[0], f)); arrivati[i] = che
        return 1
    def rispondi(self, *a): return next(numeri)
    def apri(self, *a): return next(numeri), next(numeri)
def scrivi(p, notizia, filo, piano=None, *a, **k):
    ora[0] += 21  # quanto ci mettono i modelli veri, misurato il 26/12
    return {"testo": "x " * 40, "segnato": "x", "indirizzi": {}, "titolo": "t", "come": "x/x", "risponde_a": 0, "mossa": "informa" if filo else "apre", "modello": "", "fonte": None}
G.scrivi = scrivi
G.regia = lambda notizia, filo, titolo, chi, per=0, *a, **k: {"clima": "normale", "lite": None, "chi": chi[0]["nick"], "risponde_a": 0, "genere": "informa", "porta": "", "cerca": ""} if per or random.random() > .05 else {}
G.materia = lambda f, saltati=(): None
def apre(minimo, con_notizia):
    def f(motore):
        p, n = G.chi_apre("", minimo), None
        if con_notizia:
            with A.scrive() as c: n = {"id": c.execute("INSERT INTO notizie(link,testata,titolo,tema,uscita,vista) VALUES(?,'','','ia',0,0)", (f"l{next(numeri)}",)).lastrowid}
        return G.pubblica_apertura(motore, p, random.choice(p["temi"]), scrivi(p, None, []), n) if p else 0
    return f
G.apri, G.spunto = apre(1, True), apre(0, False)
if not hasattr(G, "presenti_ora"): print("(codice di prima)")
_risposto = G.risposto
def risposto(m, i):
    _risposto(m, i); avute.setdefault(i, ora[0])
G.risposto = risposto
fine = ora[0] + GIORNI * 86400
while ora[0] < fine:
    G.passo(Muto()); ora[0] += 60
m = A.righe("SELECT m.*, f.id f FROM messaggi m JOIN fili f ON f.id=m.filo WHERE m.umano=0 ORDER BY m.id")
t = [x["quando"] for x in m]; pause = [(b - a) / 60 for a, b in zip(t, t[1:])]
giorno = lambda x: D.datetime.fromtimestamp(x)
print("messaggi al giorno", list(collections.Counter(giorno(x).date() for x in t).values()), "media", round(len(m) / GIORNI))
print("aperture al giorno", list(collections.Counter(giorno(x["quando"]).date() for x in m if x["mossa"] == "apre").values()))
print("pause in minuti: mediana %.0f, un decimo oltre %.0f, la più lunga %.0f, irregolarità %.2f (1 = a caso, di più = a raffiche)" % (S.median(pause), sorted(pause)[int(.9 * len(pause))], max(pause), S.pstdev(pause) / S.mean(pause)))
per = collections.defaultdict(list); [per[x["autore"]].append(x["quando"]) for x in m]
visita = [b - a < 1800 for v in per.values() for a, b in zip(v, v[1:])]
print("scrive di nuovo entro mezz'ora: %d%%" % (100 * sum(visita) / max(1, len(visita))), "· a testa, dal più al meno loquace:", sorted((len(v) for v in per.values()), reverse=True))
fili = collections.defaultdict(list); [fili[x["filo"]].append(x["autore"]) for x in m]
print("botta e risposta (A, B, A): %d%%" % (100 * sum(a == c for v in fili.values() for a, c in zip(v, v[2:])) / max(1, sum(max(0, len(v) - 2) for v in fili.values()))), "· messaggi per discussione:", sorted((len(v) for v in fili.values()), reverse=True))
ore = collections.Counter(giorno(x).hour for x in t); print("per ora", " ".join(f"{h}:{ore[h] / GIORNI:.1f}" for h in range(24)))
print("un giorno:", " ".join(giorno(x).strftime("%H:%M") for x in t if giorno(x).date() == D.date(2027, 1, 13)))
print("persone (messaggi: presto, cioè entro venti minuti / più tardi / mai):")
quando = {r["id"]: r["quando"] for r in A.righe("SELECT id, quando FROM messaggi WHERE umano=1")}; chiusi = {i for i in arrivati if quando[i] < fine - 86400}
for che in ("nome", "apre", "chiede", "dice"):
    x = [avute[i] - quando[i] if i in avute else None for i in chiusi if arrivati[i] == che]; d = [y for y in x if y is not None]
    print(f"  {che}: {len(x)}: {sum(y <= 1260 for y in d)} / {sum(y > 1260 for y in d)} / {len(x) - len(d)}", "· minuti:", " ".join(f"{y / 60:.0f}" for y in sorted(d))[:180])
