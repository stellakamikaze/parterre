#!/bin/bash
# Riceve su stdin il testo di un avviso e lo manda. Questo lo scrive solo a schermo: copialo, mandalo dove vuoi (Telegram, email, ntfy) e metti il percorso in FORUM_AVVISI.
set -euo pipefail
printf 'AVVISO %s\n%s\n' "$(date '+%F %T')" "$(cat)" >&2
