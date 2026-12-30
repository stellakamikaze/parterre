#!/bin/bash
# Piccole correzioni ai pacchetti di NodeBB, dentro l'immagine. Se un pacchetto nuovo cambia una di queste righe la costruzione si ferma: si riguarda qui.
set -euo pipefail
cd /usr/src/app/node_modules
cambia() { grep -qF -- "$2" "$1" || { echo "ritocchi.sh: in $1 non trovo: $2" >&2; exit 1; }; DA="$2" A="$3" perl -pi -e 's/\Q$ENV{DA}\E/$ENV{A}/g' "$1"; }

# Accedi non ha il riquadro di Turnstile, ma il pacchetto lo cercava lo stesso: avviso "Error loading turnstile" e una chiamata a Cloudflare che la pagina della privacy esclude.
cambia nodebb-plugin-spam-be-gone/public/js/turnstile.js 'if (turnstileOK) {' "if (turnstileOK && document.getElementById('turnstile-container')) {"

# "1 messaggio", non "1 messaggi".
T=nodebb-theme-harmony/templates
cambia $T/partials/topics_list.tpl '{{tx("global:votes")}}' '{{tx("forum:parola-voti", ./votes)}}'
cambia $T/partials/topics_list.tpl '{{tx("global:posts")}}' '{{tx("forum:parola-messaggi", ./postcount)}}'
cambia $T/partials/topics_list.tpl '{{tx("global:views")}}' '{{tx("forum:parola-visite", ./viewcount)}}'
cambia $T/category.tpl '{{tx("global:topics")}}' '{{tx("forum:parola-discussioni", totalTopicCount)}}'
cambia $T/category.tpl '{{tx("global:posts")}}' '{{tx("forum:parola-messaggi", totalPostCount)}}'

# Un titolo principale anche in Ultimi messaggi, Popolari, Da leggere e nel profilo: chi usa un lettore di schermo parte da lì.
cambia $T/partials/topic-list-bar.tpl '<div class="{{{ if config.theme.stickyToolbar }}}sticky-tools' '{{{ if !template.category }}}{{{ if !template.world }}}<h1 class="titolo-elenco">{{tx(title)}}</h1>{{{ end }}}{{{ end }}}<div class="{{{ if config.theme.stickyToolbar }}}sticky-tools'
cambia $T/partials/account/header.tpl '<h2 class="fullname fw-semibold fs-2 tracking-tight mb-0">' '<h1 class="fullname fw-semibold tracking-tight mb-0">'
cambia $T/partials/account/header.tpl '{username}{{{ end }}}</h2>' '{username}{{{ end }}}</h1>'
cambia $T/partials/topic/quickreply.tpl 'class="form-control mousetrap" placeholder=' 'class="form-control mousetrap" aria-label="Il tuo messaggio" placeholder='
cambia $T/partials/topics_list.tpl '<h3 component="topic/header"' '<h2 component="topic/header"'
cambia $T/partials/topics_list.tpl '</h3>' '</h2>'
