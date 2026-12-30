#!/bin/bash
# Primo avvio: installa. Immagine nuova: aggiorna lo schema e ricostruisce le pagine. Poi parte, senza npm e senza rete.
set -euo pipefail
export CONFIG=/opt/config/config.json
cd /usr/src/app
[ -f "$CONFIG" ] || ./nodebb setup --skip-build --config="$CONFIG"
chmod 600 "$CONFIG"  # c'è la parola d'ordine del database
unset setup  # con questa variabile NodeBB rifà l'installazione invece di partire
if ! cmp -s versione /opt/config/costruito; then
  ./nodebb upgrade -s --config="$CONFIG"
  node node_modules/nodebb-plugin-personaggi/prepara.js accendi
  ./nodebb build --config="$CONFIG"
  cp versione /opt/config/costruito
fi
exec node loader.js --no-daemon --no-silent --config="$CONFIG"
