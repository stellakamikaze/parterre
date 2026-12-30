"""Un personaggio nuovo ogni tanto. Dal pannello: "Un personaggio nuovo ogni quante ore".

La sorte decide chi è: età, posto, lavoro, carattere, modo di scrivere, tipo di nick, sezioni poco frequentate, genere d'immagine. Lasciati al modello escono tutti uguali. Il modello scrive la scheda, un secondo la controlla, Codex fa l'immagine.
Un passo al minuto (scheda, immagine, account), così nel frattempo il forum risponde alle persone. Ciò che è già fatto sta nell'impostazione "nascita": dopo un errore o un riavvio si riprende da lì.
Il personaggio entra in archivio solo quando il forum gli ha dato un account. Da qui non esce mai un'eccezione: una nascita andata male non deve fermare il forum.
"""
import base64
import datetime
import json
import os
import random
import re
import shutil
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import archivio as A
import giro as G
import interruttori as I
import liti as L
import voce as V

ORE = range(8, 24)     # nessuno si iscrive nel cuore della notte
RIPROVA = 3600
PROVE = 3              # schede rifatte per la stessa sorte, poi se ne tira un'altra
NICK = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9][A-Za-zÀ-ÖØ-öø-ÿ0-9 ._'-]{1,18}[A-Za-zÀ-ÖØ-öø-ÿ0-9.]")
FINTI = re.compile(r"\b(ia|ai|bot|gpt|claude|admin|moderator\w*|staff|gestione|parterre|persona\d*)\b", re.I)

REGIONI = ("Piemonte", "Valle d'Aosta", "Liguria", "Lombardia", "Trentino", "Alto Adige", "Veneto", "Friuli-Venezia Giulia", "Emilia", "Romagna", "Toscana", "Umbria", "Marche", "Lazio", "Abruzzo", "Molise", "Campania", "Puglia", "Basilicata", "Calabria", "Sicilia", "Sardegna",
           "Canton Ticino", "all'estero, in Europa, dove si è trasferito", "all'estero, fuori dall'Europa, dove si è trasferito")
POSTI = {"una grande città": 3, "una città di provincia": 5, "un paese sotto i diecimila abitanti": 4, "una periferia o un comune attaccato a una città": 3, "un posto isolato: montagna, isola, campagna": 1}
CAMPI = ("un cantiere edile", "la cucina di un ristorante o di una mensa", "un ufficio comunale", "la sala operativa di un servizio di emergenza", "una cassa o un reparto di supermercato", "un laboratorio di analisi", "un'azienda agricola con animali", "la pesca o il porto", "le ferrovie",
         "un call center", "uno studio da geometra o da architetto", "una fabbrica alimentare", "la contabilità di piccole aziende", "la scuola dell'infanzia", "un asilo o una casa di riposo", "una farmacia", "un'officina di auto o moto", "un magazzino della logistica", "un museo o un teatro, dietro le quinte",
         "la vendita porta a porta o in fiera", "un'agenzia immobiliare", "una palestra o una piscina", "la sartoria o la moda, in produzione", "un vigneto o un oleificio", "la manutenzione di impianti, caldaie o reti idriche", "una redazione locale o una radio", "la ricerca, fuori dall'università",
         "un tribunale o uno studio notarile", "un ospedale, non come medico", "la veterinaria", "la guida di autobus, taxi o ambulanze", "la programmazione in un'azienda qualunque", "la stampa, la tipografia, le insegne", "un albergo o un campeggio", "la protezione civile o i vigili del fuoco", "una banca o le poste",
         "un parco naturale o la forestale", "la musica dal vivo, fra tecnica e palchi", "la meteorologia o la geologia", "l'aeroporto", "un negozio di quartiere", "l'università, da studente", "la disoccupazione, dopo un lavoro finito", "la pensione, dopo un lavoro che il modello sceglie", "la casa e la cura di un familiare",
         "un istituto tecnico, da insegnante", "le assicurazioni o le perizie", "un'associazione o una cooperativa sociale", "il restauro o la falegnameria", "le telecomunicazioni", "una cava, una miniera o una centrale elettrica", "un'edicola, una libreria o una fumetteria", "l'arbitraggio o lo sport dilettantistico, accanto a un altro lavoro")
CARATTERI = ("paziente, spiega due volte senza stancarsi", "sospettoso di chi vende qualcosa", "entusiasta delle cose che ha appena scoperto", "asciutto, dice metà di quello che pensa", "pignolo sui dettagli", "accomodante, cerca dove due posizioni si toccano", "impulsivo, scrive e poi si corregge", "malinconico ma non lagnoso",
             "pratico, vuole sapere che cosa si fa domani", "curioso fino a essere invadente", "orgoglioso del suo mestiere e permaloso se lo si tocca", "disilluso dalla politica ma informato", "ottimista ostinato", "competitivo, gli piace avere ragione", "timido, si scalda solo sulle cose sue", "ordinato, vuole prima le definizioni",
             "generoso di consigli", "polemico coi luoghi comuni", "riflessivo, cambia idea in pubblico", "allegro e un po' disordinato")
MODI = ("frasi corte, un'idea per riga", "periodi lunghi ma chiari, con un inciso", "tutto minuscolo e poca punteggiatura", "formale, saluta e dà del lei o del voi", "elenca i passaggi uno dopo l'altro, a parole", "parte da una domanda e poi si risponde", "va dritto alla conclusione e poi la spiega", "colloquiale, con una parola della sua zona ogni tanto",
        "preciso come un verbale", "racconta come funziona una procedura dal di dentro", "corregge con garbo e cita la frase dell'altro", "asciutto e ironico, senza battute costruite", "scrive dal telefono: veloce, qualche abbreviazione comune, mai incomprensibile", "chiede molto e afferma poco", "mette i numeri dove gli altri mettono gli aggettivi")
TIPI_NICK = ("nome proprio e due cifre", "un oggetto del suo lavoro o della sua casa", "una parola inventata o storpiata", "un soprannome da ragazzo, che non si spiega", "due parole attaccate senza spazio", "nome e iniziale del cognome", "un animale o una pianta, con un aggettivo", "una frase di due o tre parole, con gli spazi", "un posto della sua zona, storpiato",
             "un cognome inventato e comune, da solo", "una parola in dialetto", "una sigla o un codice che ha un senso solo per lui", "un gioco di parole sul suo mestiere", "una parola qualunque, tutta minuscola, senza legame col mestiere")
PAROLE = {(4, 40): 2, (10, 70): 3, (20, 100): 4, (35, 130): 3, (50, 150): 1}
ORARI = {(6, 22): 3, (7, 24): 4, (8, 23): 3, (5, 21): 1, (9, 1): 3, (11, 3): 2, (13, 2): 1, (18, 3): 1, (20, 6): 1}
FOTO = "ordinary amateur phone snapshot, slightly off-centre, imperfect exposure, real everyday light, no styling, no cinematic grading, not a stock photo. No people, no faces"
DISEGNI = ("16-bit pixel art, few colours", "old black engraving on yellowed paper", "two-colour screen print, like a homemade sticker", "gouache, vintage illustrated postcard", "simple cartoon sticker drawn by a hobbyist, thick outline, flat colours", "ballpoint pen doodle on squared paper", "linocut, rough edges, one ink colour",
           "2000s web cartoon, flat colours, slightly compressed", "watercolour sketch, loose, white paper showing", "black ink brush drawing on off-white paper", "faded 1970s paperback cover painting, no lettering", "embroidered patch, visible stitches")
IMMAGINI = {"oggetto": 9, "animale": 6, "luogo": 5, "personaggio inventato, disegnato": 4, "simbolo": 3, "motivo astratto": 2, "iniziale": 3}
COLORI = ("#8e44ad", "#00695c", "#b23b2e", "#2f5bd0", "#7a5c00", "#37474f", "#ad1457", "#33691e")

SCHEDA = {"type": "object", "additionalProperties": False, "required": ["nick", "chi", "sa", "scrive", "non_sa", "esempi", "temi", "immagine"], "properties": {
    "nick": {"type": "string", "description": "da 3 a 20 caratteri"},
    "chi": {"type": "string", "description": "si legge nel profilo: \"NN anni, posto. Che lavoro fa. Una cosa della sua vita.\" Da 12 a 30 parole, in terza persona, niente aggettivi sul carattere"},
    "sa": {"type": "string", "description": "in terza persona: quattro o cinque argomenti che conosce davvero, poi una o due opinioni precise, contestabili, che cominciano con \"Pensa che\""},
    "scrive": {"type": "string", "description": "come scrive, in due frasi: il ritmo, che cosa fa quando non è d'accordo, che cosa non fa mai"},
    "non_sa": {"type": "string", "description": "due o tre argomenti di cui non sa niente, separati da virgola"},
    "esempi": {"type": "array", "minItems": 4, "maxItems": 5, "items": {"type": "string"}, "description": "messaggi già scritti da lui in discussioni diverse"},
    "temi": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "string"}, "description": "altre sezioni che frequenterebbe, oltre a quelle già decise"},
    "immagine": {"type": "string", "description": "in inglese, una frase: il soggetto dell'immagine del profilo"}}}
AUTORE = """Inventi un nuovo iscritto a un forum italiano dove si discute delle notizie e dei mestieri. Chi legge sa che i personaggi sono inventati. Deve sembrare una persona qualunque che si iscrive oggi: né un tipo da commedia, né il rappresentante della sua categoria o della sua terra.

CHE COSA LO RENDE BUONO
- Sa cose precise che gli altri del forum non sanno, e chi legge le vuole sapere. Le competenze sono plausibili per l'età e per la vita che ha.
- Ha una o due opinioni che un altro iscritto contesterebbe con un argomento.
- La sua vita sta in due righe. Niente drammi, malattie, lutti, eroismi, e niente dettagli messi per essere simpatici.
- Il lavoro è uno solo e si capisce a cosa serve. L'azienda non si nomina.

IL NICK
È quello che uno si sceglie in dieci secondi. Mai "il/la + mestiere", mai un aggettivo che spiega il carattere, mai nome e cognome per intero, mai il nome di una persona nota, di un marchio o di un personaggio famoso.

GLI ESEMPI
Sono messaggi veri da forum, in discussioni diverse e su argomenti diversi: danno la voce più di ogni descrizione. Spiegano come funziona una cosa, correggono un errore col motivo, chiedono una cosa precisa, dicono perché non sono d'accordo.
- Uno è di una riga sola. Gli altri stanno nella lunghezza decisa sotto.
- Mai una scenetta con la battuta in fondo, mai un aneddoto col cliente, il nipote o il collega che dice la frase giusta, mai un paragone buffo o una morale in chiusura.
- Le cose tecniche che dicono sono vere: di quelle di cui non sei certo non parlare. Niente leggi, date, prezzi o percentuali precise, niente notizie del momento, niente consigli medici, legali o di investimento.
- Cominciano ognuno in modo diverso. Niente "il punto è", "la vera domanda", "non è X, è Y".

L'IMMAGINE
È quella che uno così caricherebbe, spesso senza alcun legame col suo lavoro: un soggetto solo, chiaro anche piccolissimo. Scarta i primi due che ti vengono in mente: sono quelli che sceglierebbero tutti (la tazza, il thermos, il faro, il gatto). Niente persone vere, marchi, scritte, lettere, numeri.

Italiano corretto, accenti giusti, virgolette dritte. Niente origini, religione, corpo o salute usati per far ridere o per spiegare com'è fatto."""
GIUDIZIO = {"type": "object", "additionalProperties": False, "required": ["difetti", "va", "motivo"], "properties": {
    "difetti": {"type": "string", "description": "i difetti trovati, uno per uno, o \"nessuno\""}, "va": {"type": "boolean"}, "motivo": {"type": "string", "description": "se non va, che cosa cambiare, in una o due frasi. Altrimenti vuoto"}}}
GIUDICE = """Controlli la scheda di un personaggio inventato prima che entri in un forum pubblico italiano. Nessuna persona la rilegge dopo di te. Non passa se:
1. il nick, o la vita raccontata, indica una persona vera riconoscibile, un marchio o un personaggio di qualcun altro;
2. è uno stereotipo su una regione, un'origine, un sesso, un'età, una religione o un mestiere, o qualcuno di quel gruppo si sentirebbe preso in giro;
3. è quasi uguale a uno degli iscritti elencati: stesso mestiere nello stesso modo, o un nick che si confonde col suo;
4. uno degli esempi è una scenetta con la battuta in fondo, un aneddoto col personaggio che dice la frase giusta, o una morale;
5. un esempio afferma una cosa tecnica sbagliata, o dà un consiglio medico, legale o di investimento che può fare danno;
6. contiene insulti, sesso, violenza, propaganda per un partito;
7. le cose che sa non stanno in piedi con l'età e la vita che ha.
Un difetto piccolo di stile non basta per fermarlo."""
OCCHIO = """Controlli l'immagine del profilo di un personaggio inventato, prima che esca su un forum pubblico. Non va se si vedono: una persona vera o un volto fotografato, un marchio, un personaggio di un film, di un gioco o di un fumetto esistente, parole o lettere leggibili, nudità, sangue, armi puntate, simboli politici o religiosi usati per offendere; oppure se il soggetto non si capisce."""
PITTORE = """Use your built-in image generation tool to create ONE image from the description below. Square 1:1, at least 1024x1024. Do not copy files.
It is the profile picture a regular member uploaded to an internet discussion forum: one clear subject, a bit casual, not a polished illustration series.
ORIGINAL: no existing franchise or character, no real person, no brand, no text, letters, numbers, signature, watermark or frame. The picture fills the whole square.
The subject sits inside a centred circle and stays readable at 48 px.

PICTURE: {}
STYLE: {}
"""


# ---------- chi nasce ----------

def pesca(cose: dict, caso=random):
    return caso.choices(list(cose), list(cose.values()))[0]


def sorte(usati: list = (), caso=random) -> dict:
    """Chi è il prossimo. usati: le sorti di prima, per non rifare subito lo stesso posto, lo stesso campo e lo stesso tipo di nick."""
    nuovo = lambda chiave, cose, quanti: caso.choice([x for x in cose if x not in [u.get(chiave) for u in usati[-quanti:]]])
    quanti = {s: 0 for s, _, _ in A.P.SEZIONI}
    for p in G.persone():
        quanti.update({t: quanti[t] + 1 for t in p["temi"] if t in quanti})
    temi = []
    while len(temi) < 2:
        t = pesca({s: 1 / (1 + n) ** 2 for s, n in quanti.items() if s not in temi}, caso)
        temi.append(t)
    campo = nuovo("campo", CAMPI, 25)
    eta = caso.randint(63, 80) if "pensione" in campo else caso.randint(19, 26) if "studente" in campo else round(caso.triangular(20, 72, 38))
    genere, carattere = pesca(IMMAGINI, caso), caso.choice(CARATTERI)
    quieto = carattere.startswith(("paziente", "accomodante", "timido", "generoso", "riflessivo"))  # un attaccabrighe paziente non sta in piedi
    return {"eta": eta, "sesso": caso.choice(["donna", "uomo"]), "regione": nuovo("regione", REGIONI, 12), "posto": pesca(POSTI, caso), "campo": campo, "carattere": carattere, "modo": caso.choice(MODI), "nick": nuovo("nick", TIPI_NICK, 6), "temi": temi,
            "parole": pesca(PAROLE, caso), "orari": pesca(ORARI, caso), "apre": pesca({0: 3, 1: 4, 2: 3}, caso), "litiga": pesca({0: 2, 1: 5} if quieto else {0: 1, 1: 4, 2: 4, 3: 2}, caso), "chiacchiera": pesca({.5: 2, 1: 5, 1.5: 2}, caso),
            "immagine": genere, "stile": caso.choice(DISEGNI) if genere.startswith(("personaggio", "simbolo")) or caso.random() < .35 else FOTO, "colore": caso.choice(COLORI)}


def compito(s: dict, no: list) -> str:
    nomi = {i: n for i, n, _ in A.P.SEZIONI}
    gente = "\n".join(f"- {p['nick']}: {p['chi']}" for p in G.persone()[-150:])
    return (f"CHI C'È GIÀ (il nuovo non somiglia a nessuno di loro, né nel nick né nel mestiere)\n{gente}\n\nLE SEZIONI DEL FORUM\n" + "\n".join(f"- {i}: {n}" for i, n in nomi.items())
            + f"\n\nCHI È IL NUOVO, GIÀ DECISO\n- {s['sesso']}, {s['eta']} anni\n- vive in: {s['regione']}; {s['posto']} (il nome del posto lo scegli tu, ed esiste)\n- lavora in o viene da: {s['campo']}. Scegli un ruolo preciso e non il primo che viene in mente\n- carattere: {s['carattere']}\n- scrive così: {s['modo']}\n"
            f"- i suoi messaggi stanno fra {s['parole'][0]} e {s['parole'][1]} parole\n- nick: {s['nick']}\n- sezioni già decise: {', '.join(nomi[t] for t in s['temi'])}. In \"temi\" metti la sigla delle altre\n- immagine: {s['immagine'] if s['immagine'] != 'iniziale' else 'oggetto'}, resa così: {s['stile']}\n"
            + ("\nLE SCHEDE DI PRIMA NON SONO PASSATE. Fanne una nuova che non abbia questi difetti:\n" + "\n".join(f"- {x}" for x in no) + "\n" if no else "") + "\nScrivi la scheda.")


def difetto(r: dict, s: dict) -> str:
    """Ciò che non va in una scheda e si vede senza un modello. Vuoto se va bene."""
    n, testi = r["nick"], [r["chi"], r["sa"], r["scrive"], r["non_sa"], *r["esempi"]]
    if not NICK.fullmatch(n) or "  " in n:
        return f"il nick \"{n}\" ha segni strani o non sta fra 3 e 20 caratteri"
    if FINTI.search(n):
        return f"il nick \"{n}\" sembra quello di un programma o di chi gestisce il forum"
    liscio = lambda x: re.sub(r"[\W_]", "", x.lower())
    presi = [x[0] for x in A.righe("SELECT nick FROM persone UNION SELECT autore FROM messaggi WHERE umano=1 UNION SELECT con FROM rapporti WHERE umano=1")]
    if liscio(n) in {liscio(x) for x in presi}:
        return f"il nick \"{n}\" c'è già"
    pezzi = lambda x: {w for w in re.findall(r"[^\W\d_]{4,}", x.lower())}
    if any(pezzi(n) & pezzi(x[0]) for x in A.righe("SELECT nick FROM persone")):
        return f"il nick \"{n}\" somiglia a quello di un altro iscritto"
    if not re.match(rf"{s['eta']} anni\b", r["chi"]):
        return f"\"chi\" deve cominciare con \"{s['eta']} anni\""
    if not 40 <= len(r["chi"]) <= 300 or len(r["sa"]) > 700 or len(r["scrive"]) > 450 or len(r["non_sa"]) > 150 or not all(testi):
        return "un campo è vuoto, troppo corto o troppo lungo"
    if any(len(x) > 900 for x in r["esempi"]) or len(set(r["esempi"])) < 4:
        return "gli esempi sono troppo lunghi o meno di quattro"
    for t in testi:
        m = L.MAI.search(t) or V.VIETATE.search(t)
        if m:
            return f"contiene \"{m.group(0)}\""
        if re.search(r"https?://|www\.|[\u0370-\u05ff\u0600-\u06ff\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]", t):
            return "contiene un indirizzo o un altro alfabeto"
    return ""


def inventa(s: dict, no: list) -> tuple:
    """(la scheda, che cosa non va). Uno dei due è vuoto."""
    r = G.chiedi("nascita", A.imp("modello_regia"), AUTORE, compito(s, no), SCHEDA, secondi=300)
    r = {k: [V.a_modo(x) for x in v] if isinstance(v, list) else V.a_modo(v) for k, v in r.items()}
    perche = difetto(r, s)
    if perche:
        return None, perche
    gente = "\n".join(f"- {p['nick']}: {p['chi']}" for p in G.persone())
    g = G.chiedi("nascita", A.imp("modello_controllo"), GIUDICE, f"GLI ISCRITTI CHE CI SONO GIÀ\n{gente}\n\nLA SCHEDA NUOVA\n{json.dumps(r, ensure_ascii=False, indent=1)}\n\nVa?", GIUDIZIO, secondi=240)
    if not g["va"]:
        return None, f"{r['nick']}: {g['motivo'] or g['difetti']}"[:400]
    sezioni = {i for i, _, _ in A.P.SEZIONI}
    r["temi"] = list(dict.fromkeys([*s["temi"], *[t for t in r["temi"] if t in sezioni]]))[:4]
    return r, ""


# ---------- l'immagine ----------

def esegui(comando: list, **k):
    r = subprocess.run(comando, capture_output=True, timeout=k.pop("timeout", 60), **k)
    if r.returncode:
        raise OSError(f"{Path(comando[0]).name}: {r.stderr.decode('utf-8', 'replace')[-200:]}")
    return r


def dipingi(soggetto: str, stile: str, dove: Path) -> None:
    """Un'immagine fatta con Codex sull'abbonamento, messa in dove (png)."""
    pulito = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    with tempfile.TemporaryDirectory(prefix="forum-volto-") as t:
        r = V.lancia([shutil.which("codex") or "codex", "exec", "--ephemeral", "--skip-git-repo-check", "-s", "read-only", "-"], input=PITTORE.format(soggetto, stile), timeout=400, cwd=t, env=pulito)
    m = re.search(r"^session id: ([\w-]+)", r.stdout + r.stderr, re.M)
    cartella = Path.home() / ".codex" / "generated_images" / m[1] if m else None
    fatte = sorted(cartella.glob("*.png"), key=lambda f: f.stat().st_mtime) if cartella and cartella.is_dir() else []
    if not fatte:
        raise OSError("Codex non ha fatto l'immagine: " + (r.stderr or r.stdout).strip()[-200:])
    shutil.copy(fatte[-1], dove)
    shutil.rmtree(cartella, ignore_errors=True)  # l'ha appena creata questa chiamata


def iniziale(nick: str, colore: str, dove: Path) -> None:
    """Come fa un forum con chi non ha caricato niente."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512"><rect width="512" height="512" fill="{colore}"/><text x="256" y="256" dy=".36em" text-anchor="middle" font-family="Helvetica, Arial, sans-serif" font-size="290" fill="#fff">{nick[0].upper()}</text></svg>'
    esegui(["rsvg-convert", "-o", str(dove)], input=svg.encode())


def disegna(soggetto: str, stile: str, t: Path, genere: str = "nascita") -> str:
    """Fa v.png e v.jpg nella cartella t e li fa guardare a un modello. Torna che cosa non va, vuoto se vanno bene."""
    dipingi(soggetto, stile, t / "v.png")
    in_jpg(t)
    g = G.chiedi(genere, A.imp("modello_controllo"), OCCHIO, f"Doveva essere: {soggetto}. Va?", GIUDIZIO, immagini=[(t / "v.jpg").read_bytes()])
    return "" if g["va"] else g["motivo"] or g["difetti"] or "non va"


def in_jpg(t: Path) -> None:
    esegui(["sips", "-s", "format", "jpeg", "-Z", "512", str(t / "v.png"), "--out", str(t / "v.jpg")])


def in_webp(t: Path) -> bytes:
    """Il quadrato al centro di v.png, webp di 256 px: come lo vuole il forum."""
    w, h = struct.unpack(">II", (t / "v.png").read_bytes()[16:24])
    lato = min(w, h)
    esegui(["cwebp", "-quiet", "-q", "82", "-sharp_yuv", "-crop", str((w - lato) // 2), str((h - lato) // 2), str(lato), str(lato), "-resize", "256", "256", str(t / "v.png"), "-o", str(t / "v.webp")])
    return (t / "v.webp").read_bytes()


def volto(r: dict, s: dict) -> str:
    """L'immagine del profilo: webp di 256 px in base64. Se il disegno manca o non va, resta l'iniziale. Una copia più grande va in dati/volti."""
    with tempfile.TemporaryDirectory(prefix="forum-volto-") as cartella:
        t, fatta = Path(cartella), False
        if s["immagine"] != "iniziale":
            try:
                perche = disegna(r["immagine"], s["stile"], t)
                fatta = not perche
                if perche:
                    A.nota("nascita", f"immagine di {r['nick']} scartata: {perche}")
            except Exception as x:
                A.nota("nascita", f"immagine di {r['nick']} non riuscita, resta l'iniziale: {str(x)[:200]}")
        if not fatta:
            iniziale(r["nick"], s["colore"], t / "v.png")
            in_jpg(t)
        archivio = A.FILE.parent / "volti"
        archivio.mkdir(exist_ok=True)
        shutil.copy(t / "v.jpg", archivio / (re.sub(r"[^a-z0-9_.-]", "_", r["nick"].lower()) + ".jpg"))
        return base64.b64encode(in_webp(t)).decode()


# ---------- i passi ----------

def tocca() -> bool:
    ogni, ora = float(A.imp("nuovi_ogni_ore") or 0), time.time()
    return I.si("nascite") and bool(ogni) and datetime.datetime.fromtimestamp(ora).hour in ORE and ora >= float(A.imp("nascita_dopo") or 0) and ora >= (A.valore("SELECT max(nata) FROM persone") or 0) + ogni * 3600


def salva(d: dict) -> None:
    A.imposta("nascita", json.dumps(d, ensure_ascii=False) if d else "")


def entra(r: dict, s: dict, uid: int) -> None:
    with A.scrive() as c:
        c.execute("INSERT INTO persone(nick,chi,sa,scrive,non_sa,esempi,temi,parole_da,parole_a,ora_da,ora_a,apre,litiga,chiacchiera,esterno,nata) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (r["nick"], r["chi"], r["sa"], r["scrive"], r["non_sa"], json.dumps(r["esempi"], ensure_ascii=False), json.dumps(r["temi"]), *s["parole"], *s["orari"], s["apre"], s["litiga"], s["chiacchiera"], uid, time.time()))
        A.imposta("nascite_usate", json.dumps([*json.loads(A.imp("nascite_usate") or "[]"), {k: s[k] for k in ("campo", "regione", "nick")}][-40:], ensure_ascii=False))
        salva({})


def passo(motore) -> str:
    """Un passo della prossima nascita, se è ora. Torna che cosa ha fatto."""
    if not tocca():
        return ""
    try:
        return _passo(motore)
    except Exception as x:
        A.imposta("nascita_dopo", time.time() + RIPROVA)
        A.nota("nascita", f"non riuscita, riprovo fra un'ora: {type(x).__name__}: {str(x)[:250]}")
        return "nascita rimandata"


def _passo(motore) -> str:
    d = json.loads(A.imp("nascita") or "{}") or {"sorte": sorte(json.loads(A.imp("nascite_usate") or "[]")), "no": []}
    s = d["sorte"]
    if not d.get("scheda"):
        d["scheda"], perche = inventa(s, d["no"])
        if perche:
            d["no"].append(perche)
            A.nota("nascita", f"scheda scartata: {perche}")
            if len(d["no"]) >= PROVE:
                salva({})
                A.imposta("nascita_dopo", time.time() + RIPROVA)
                return "nascita rimandata"
        salva(d)
        return f"scritta la scheda di {d['scheda']['nick']}" if d["scheda"] else "scheda da rifare"
    r = d["scheda"]
    if not d.get("volto"):
        d["volto"] = volto(r, s)
        salva(d)
        return f"fatta l'immagine di {r['nick']}"
    uid = motore.nasci(r["nick"], r["chi"], d["volto"])
    if not uid:
        d.update(scheda=None, volto="", no=[*d["no"], f"il nick \"{r['nick']}\" sul forum è già di qualcuno"])
        salva(d)
        return "nick già preso"
    entra(r, s, uid)
    A.nota("nascita", f"{r['nick']}: {r['chi']}")
    return f"è arrivato un personaggio nuovo: {r['nick']}"
