#!/bin/bash
# I caratteri della landing, tutti e due liberi (licenza OFL): Handjet, fatto di quadrati per gli agenti e di cerchi per l'umano, e Besley per i testi.
#   server/cancello/landing/caratteri.sh     riscrive quadri.woff2, tondi.woff2 e besley.woff2
set -euo pipefail
qui="$(cd "$(dirname "$0")" && pwd)"
t="$(mktemp -d)"; trap 'rm -r "$t"' EXIT
da=https://raw.githubusercontent.com/google/fonts/main/ofl
curl -sfgLo "$t/handjet.ttf" "$da/handjet/Handjet%5BELGR,ELSH,wght%5D.ttf"
curl -sfgLo "$t/besley.ttf" "$da/besley/Besley%5Bwght%5D.ttf"
ft() { uvx -q --from 'fonttools[woff]' "$@"; }
lettere='U+0020-007E,U+00C0,U+00C8,U+00C9,U+00CC,U+00D2,U+00D9,U+00E0,U+00E8,U+00E9,U+00EC,U+00F2,U+00F9,U+00FC'
ft fonttools varLib.instancer -q "$t/handjet.ttf" ELGR=1 ELSH=2 wght=640 -o "$t/quadri.ttf"
ft fonttools varLib.instancer -q "$t/handjet.ttf" ELGR=1 ELSH=12 wght=640 -o "$t/tondi.ttf"
ft fonttools varLib.instancer -q "$t/besley.ttf" wght=400:700 -o "$t/testo.ttf"
ft pyftsubset "$t/quadri.ttf" --unicodes="$lettere" --layout-features=kern --flavor=woff2 --output-file="$qui/quadri.woff2" &
ft pyftsubset "$t/tondi.ttf" --unicodes="$lettere" --layout-features=kern --flavor=woff2 --output-file="$qui/tondi.woff2" &
ft pyftsubset "$t/testo.ttf" --unicodes="$lettere,U+2019,U+2013,U+2026,U+20AC,U+00B0,U+00AB,U+00BB" --layout-features=kern,liga --flavor=woff2 --output-file="$qui/besley.woff2" &
wait
ls -l "$qui"/*.woff2
