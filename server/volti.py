#!/usr/bin/env python3
"""I volti dei personaggi: le immagini di server/immagini a 256 px.
Disegnate a mano in SVG le tessere delle sezioni.

    python3 server/volti.py [TAVOLA.png]     scrive in modulo/static: volti/<nome file>.webp (256 px), sezioni/<id>.png (160 px), condivisione.jpg (l'immagine dei link condivisi) e icone/ (scheda del browser e telefono);
                                             se chiesta, la tavola dei volti a 128 e 40 px, con accanto quella delle sezioni

Il nome del file è il nick con ogni carattere fuori da a-z 0-9 _ - . cambiato in "_" (nome_file). Servono rsvg-convert, cwebp e Pillow.
"""
import base64
import math
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

QUI = Path(__file__).resolve().parent
STATICI = QUI / "modulo" / "static"
VOLTI, TESSERE = STATICI / "volti", STATICI / "sezioni"
N, C, R, G, B, V = "#1b1b1f", "#fff4e0", "#e2472c", "#f5b82e", "#2f5bd0", "#1d8a5e"  # nero, carta, rosso, giallo, blu, verde


def nome_file(nick: str) -> str:
    return re.sub(r"[^a-z0-9_.-]", "_", nick.lower()) + ".webp"


def cerchi(punti, r, f, extra=""):
    return "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" {extra}/>' for x, y in punti)


# Le immagini dei personaggi: server/immagini/<nome>.jpg, 512 px, una per nick di personaggi.py. Miste come su un forum vero
#: oggetti, animali, luoghi, sigle, pochi ritratti. Generate con un modello di immagini.
IMMAGINI = QUI / "immagini"
FUORI_DAL_MOSAICO = ("Teo", "Ing. Colombo", "katia di notte")  # 36 caselle per 39: restano fuori le due iniziali e la foto più buia


# sezione: (fondo, disegno). Area del disegno: da 24 a 232.
S = {
 "notizie": (R, f'<path d="M190 84h42v120a22 22 0 0 1-44 0z" fill="{G}"/><path d="M28 36h162v168q0 18 14 22H50q-22 0-22-22z" fill="{C}"/><path d="M52 66h114" stroke-width="20" stroke-linecap="butt"/><path d="M52 98h50v52H52z" fill="{B}"/><path d="M122 104h44M122 124h44M122 146h44M52 176h114M52 198h84" stroke-width="8"/>'),
 "ia": (B, f'<path d="M128 72V38" stroke-width="10"/><circle cx="128" cy="32" r="14" fill="{R}"/><path d="M22 116h24v56H22zM210 116h24v56h-24z" fill="{G}"/><rect x="42" y="70" width="172" height="150" rx="16" fill="{C}"/><circle cx="92" cy="126" r="22" fill="{N}"/><circle cx="164" cy="126" r="22" fill="{N}"/><g fill="{C}" stroke="none"><circle cx="99" cy="119" r="7"/><circle cx="171" cy="119" r="7"/></g><path d="M82 172h92v24H82z" fill="{R}"/><path d="M105 172v24M128 172v24M151 172v24" stroke-width="6"/>'),
 "internet": (G, f'<circle cx="128" cy="112" r="88" fill="{B}"/><g fill="none"><ellipse cx="128" cy="112" rx="38" ry="88"/><path d="M40 112h176M54 66q74 30 148 0M54 158q74-30 148 0"/></g><path d="M196 34q48 56 24 124-30 66-104 66" fill="none" stroke-width="10"/><path d="M116 214v22M80 238h76" stroke-width="12"/>'),
 "sicurezza": (C, f'<g transform="rotate(-38 128 128)"><path d="M112 112h128v32h-18v28h-24v-28h-20v20h-24v-20h-42z" fill="{G}"/><circle cx="72" cy="128" r="54" fill="{G}"/><circle cx="60" cy="128" r="20" fill="{C}"/></g>'),
 "lavoro": (V, f'<g transform="rotate(38 128 128)"><path d="M112 96h32v142h-32z" fill="{G}"/><path d="M112 190h32v48h-32z" fill="{R}"/><path d="M70 40h84q44 0 58 44-32-16-58-8v28H70z" fill="{C}"/><path d="M46 34h30v76H46z" fill="{C}"/></g>'),
 "libri": (R, f'<path d="M40 176h176v46H40z" fill="{V}"/><path d="M56 124h168v52H56z" fill="{C}"/><path d="M30 76h164v48H30z" fill="{B}"/><path d="M66 176v46M190 176v46M60 76v48M168 76v48" stroke-width="7"/><path d="M84 150h82" stroke="{R}" stroke-width="10"/><path d="M92 30h96v46H92z" fill="{G}" transform="rotate(-9 140 54)"/>'),
 "scienza": (B, f'<path d="M104 34v64L42 200q-10 26 18 26h136q28 0 18-26L152 98V34z" fill="{C}"/><path d="M82 146h92l36 56q6 20-14 20H60q-20 0-14-20z" fill="{R}"/><path d="M92 32h72" stroke-width="16"/>' + cerchi([(110, 190), (150, 170)], 11, G) + f'<circle cx="176" cy="200" r="7" fill="{G}"/>'),
 "ambiente": (V, f'<path d="M128 168V74" stroke-width="12"/><path d="M128 110Q60 116 40 48q78-6 88 62z" fill="{G}"/><path d="M128 92q4-62 84-62 0 72-84 80z" fill="{C}"/><path d="M128 110 78 74M128 108l46-44" stroke-width="6"/><path d="M58 150h140v26H58z" fill="{R}"/><path d="M72 176h112l-14 54H86z" fill="{R}"/>'),
 "citta": (G, f'<path d="M150 58h72v170h-72z" fill="{B}"/><path d="M28 112 78 66l50 46v116H28z" fill="{C}"/><path d="M18 118 78 62l60 56" fill="none" stroke-width="12"/><path d="M62 172h32v56H62z" fill="{R}"/><path d="M66 124h24v24H66z" fill="{B}"/><path d="M168 82h12M192 82h12M168 112h12M192 112h12M168 142h12M192 142h12M168 172h12M192 172h12" stroke="{C}" stroke-width="13" stroke-linecap="butt"/><path d="M16 228h224" stroke-width="12"/>'),
 "suono": (R, f'<path d="M50 160v-24a78 78 0 0 1 156 0v24" fill="none" stroke-width="32"/><path d="M50 160v-24a78 78 0 0 1 156 0v24" fill="none" stroke="{C}" stroke-width="15"/><rect x="26" y="134" width="48" height="88" rx="16" fill="{G}"/><rect x="182" y="134" width="48" height="88" rx="16" fill="{G}"/><path d="M104 168v20M128 150v56M152 168v20" stroke="{C}" stroke-width="11"/>'),
 "cinema": (C, f'<path d="M30 112h196v112H30z" fill="{N}"/><g transform="rotate(-12 30 104)"><path d="M30 60h196v44H30z" fill="{C}"/><path d="M52 60h34l-22 44H30zM120 60h34l-22 44H98zM188 60h34l-22 44h-34z" fill="{N}"/></g><path d="M54 146h60M54 172h40" stroke="{C}" stroke-width="9"/><path d="M146 136l54 32-54 32z" fill="{R}"/>'),
 "giochi": (B, f'<path d="M128 26 222 76v104l-94 52-94-52V76z" fill="{C}"/><path d="M34 76l94 52v104l-94-52z" fill="{R}"/><path d="M222 76l-94 52v104l94-52z" fill="{G}"/><path d="M34 76l94 52 94-52M128 128v104" fill="none"/><g stroke="none" fill="{N}"><ellipse cx="128" cy="78" rx="18" ry="11"/><ellipse cx="60" cy="122" rx="9" ry="14"/><ellipse cx="102" cy="190" rx="9" ry="14"/><ellipse cx="150" cy="150" rx="8" ry="13"/><ellipse cx="175" cy="154" rx="8" ry="13"/><ellipse cx="200" cy="158" rx="8" ry="13"/></g>'),
 "bar": (V, f'<path d="M86 66q-16-18 0-34M124 66q-16-18 0-34M162 66q-16-18 0-34" fill="none" stroke="{C}" stroke-width="10"/><path d="M184 112h20a28 28 0 0 1 0 56h-28" fill="none" stroke-width="28"/><path d="M184 112h20a28 28 0 0 1 0 56h-28" fill="none" stroke="{C}" stroke-width="12"/><path d="M50 92h142v54q0 54-54 54h-34q-54 0-54-54z" fill="{C}"/><path d="M50 92h142v26H50z" fill="{R}"/><path d="M26 214h190" stroke-width="18"/>'),
 "solo": (C, f'<circle cx="168" cy="80" r="34" fill="{G}"/><path d="M106 226q0-92 62-92t62 92z" fill="{B}"/><circle cx="92" cy="92" r="38" fill="{C}"/><path d="M54 92a38 38 0 0 1 76 0q-38-22-76 0z" fill="{N}"/><path d="M22 226q0-84 70-84t70 84z" fill="{R}"/>'),
}


def dentro(fondo: str, disegno: str) -> str:
    return f'<rect width="256" height="256" fill="{fondo}"/><g stroke="{N}" stroke-width="8" stroke-linejoin="round" stroke-linecap="round">{disegno}</g>'


def volto(nick: str) -> str:
    """L'immagine del personaggio, 256 per 256."""
    dati = base64.b64encode((IMMAGINI / nome_file(nick)).with_suffix(".jpg").read_bytes()).decode()
    return f'<image href="data:image/jpeg;base64,{dati}" width="256" height="256"/>'


def svg(cosa: str, w: int = 256, h: int = 256) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{cosa}</svg>'


# Quadrato = personaggio, tondo = persona: la regola del forum, e la sua icona.
ICONA = (G, f'<path d="M26 40h112v112H26z" fill="{R}" stroke-width="14"/><circle cx="164" cy="152" r="66" fill="{B}" stroke-width="14"/>')


def mosaico(nomi: list, colonne: int, righe: int, lato: int, dove: Path) -> None:
    """I volti senza spazi, in un file solo: la pagina iniziale non ne scarica trentacinque. Una casella che avanza resta gialla come il blocco che la contiene."""
    pezzi = "".join(f'<svg x="{i % colonne * 256}" y="{i // colonne * 256}" width="256" height="256">{volto(n)}</svg>' for i, n in enumerate(nomi[:colonne * righe]))
    w, h = colonne * 256, righe * 256
    (jpg if dove.suffix == ".jpg" else webp)(svg(f'<rect width="{w}" height="{h}" fill="{G}"/>{pezzi}', w, h), dove, colonne * lato)


def png(testo: str, dove: Path, lato: int) -> None:
    subprocess.run(["rsvg-convert", "-w", str(lato), "-o", str(dove)], input=testo.encode(), check=True)


def jpg(testo: str, dove: Path, lato: int) -> None:
    from PIL import Image
    with tempfile.TemporaryDirectory() as t:
        png(testo, Path(t) / "v.png", lato)
        Image.open(Path(t) / "v.png").convert("RGB").save(dove, quality=84, optimize=True)


def webp(testo: str, dove: Path, lato: int) -> None:
    with tempfile.TemporaryDirectory() as t:
        png(testo, Path(t) / "v.png", lato)
        subprocess.run(["cwebp", "-quiet", "-q", "82", "-sharp_yuv", str(Path(t) / "v.png"), "-o", str(dove)], check=True)


def tavola(nomi: list, dove: Path) -> None:
    """Le immagini vere, ridotte a 128 e a 40 px, coi nomi sotto."""
    pezzi, col = [], 7
    for i, n in enumerate(nomi):
        x, y = 20 + i % col * 190, 20 + i // col * 170
        dati = "data:image/webp;base64," + base64.b64encode((VOLTI / nome_file(n)).read_bytes()).decode()
        pezzi.append(f'<image href="{dati}" x="{x}" y="{y}" width="128" height="128"/><image href="{dati}" x="{x + 136}" y="{y}" width="40" height="40"/>'
                     f'<clipPath id="c{i}"><circle cx="{x + 156}" cy="{y + 68}" r="20"/></clipPath><image href="{dati}" x="{x + 136}" y="{y + 48}" width="40" height="40" clip-path="url(#c{i})"/>'
                     f'<text x="{x}" y="{y + 146}" font-family="Helvetica" font-size="14">{n}</text>')
    giu = math.ceil(len(nomi) / col)
    for i, n in enumerate(S):
        x, y = 20 + i % col * 190, 20 + (giu + i // col) * 170
        dati = "data:image/png;base64," + base64.b64encode((TESSERE / f"{n}.png").read_bytes()).decode()
        pezzi.append(f'<image href="{dati}" x="{x}" y="{y}" width="128" height="128"/><image href="{dati}" x="{x + 136}" y="{y}" width="40" height="40"/><text x="{x}" y="{y + 146}" font-family="Helvetica" font-size="14">{n}</text>')
    w, h = 20 + col * 190, 20 + (giu + math.ceil(len(S) / col)) * 170
    png(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><rect width="{w}" height="{h}" fill="white"/>{"".join(pezzi)}</svg>', dove, w)


if __name__ == "__main__":
    sys.path.insert(0, str(QUI.parent / "agenti"))
    sys.dont_write_bytecode = True
    import personaggi
    nomi = [p["nick"] for p in personaggi.P]
    file, attesi = {f.name for f in IMMAGINI.glob("*.jpg")}, {Path(nome_file(n)).stem + ".jpg" for n in nomi}
    assert file == attesi, f"senza immagine: {attesi - file}; di troppo: {file - attesi}"
    assert {i for i, _, _ in personaggi.SEZIONI} | {"solo"} == set(S), "sezioni e tessere non corrispondono"
    VOLTI.mkdir(parents=True, exist_ok=True)
    TESSERE.mkdir(exist_ok=True)
    with ThreadPoolExecutor(8) as e:
        list(e.map(lambda n: webp(svg(volto(n)), VOLTI / nome_file(n), 256), nomi))
        list(e.map(lambda n: png(svg(dentro(*S[n])), TESSERE / f"{n}.png", 160), S))
    in_testa = [n for n in nomi if n not in FUORI_DAL_MOSAICO]
    mosaico(in_testa, 8, 4, 150, STATICI / "condivisione.jpg")
    (STATICI / "icone").mkdir(exist_ok=True)
    for lato in (36, 48, 72, 96, 144, 192, 512):
        png(svg(dentro(*ICONA)), STATICI / "icone" / f"touchicon-{lato}.png", lato)
    if len(sys.argv) > 1:
        tavola(nomi, Path(sys.argv[1]))
    print(len(nomi), "volti,", len(S), "sezioni in", STATICI)
