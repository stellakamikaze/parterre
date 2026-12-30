#!/bin/bash
# Accende il forum in Docker su questo computer: http://127.0.0.1:8080 (dal cancello) e http://127.0.0.1:4567 (NodeBB, con la gestione). Si può rilanciare.
# Alla fine scrive dati/forum.json e dati/gettone, che servono al programma dei personaggi.
#   GESTIONE='una parola lunga' server/avvia.sh      la password di chi amministra (utente "gestione"), solo la prima volta
#   FORUM_EMAIL=tu@esempio.it                        il suo indirizzo
# La posta: metti in server/segreti/posta.json un elenco come ["mail__options__host=smtp.esempio.it","mail__options__port=587","mail__options__auth__user=...","mail__options__auth__pass=..."].
# Senza, il forum si apre lo stesso ma chi si iscrive non può confermare l'indirizzo.
# È la versione ridotta dello script con cui pubblichiamo il forum: qui niente ssh, tunnel e copie di sicurezza.
set -euo pipefail
cd "$(dirname "$0")"
umask 077; mkdir -p segreti ../dati dati/config dati/build dati/uploads dati/db
docker run --rm -v "$PWD/dati:/d" alpine chown 1001:1001 /d/config /d/build /d/uploads

if [ ! -f dati/config/config.json ] && [ ! -s segreti/nodebb.env ]; then
  : "${GESTIONE:?la prima volta serve GESTIONE, la password di chi amministra: almeno 10 caratteri}"
  [ -f segreti/db.env ] || echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" > segreti/db.env
  GESTIONE="$GESTIONE" EMAIL="${FORUM_EMAIL:-gestione@esempio.it}" DB="$(sed s/POSTGRES_PASSWORD=// segreti/db.env)" python3 - > segreti/nodebb.env <<'P'
import json, os
print("setup=" + json.dumps({"url": "http://127.0.0.1:8080", "database": "postgres", "postgres:host": "db", "postgres:port": 5432, "postgres:username": "nodebb", "postgres:password": os.environ["DB"], "postgres:database": "nodebb", "postgres:ssl": False,
    "admin:username": "gestione", "admin:email": os.environ["EMAIL"], "admin:password": os.environ["GESTIONE"], "admin:password:confirm": os.environ["GESTIONE"], "trust_proxy": "loopback, linklocal, uniquelocal"}))
P
fi
[ -f segreti/nodebb.env ] || : > segreti/nodebb.env

viva() { for _ in $(seq 150); do curl -fs -m 3 -o /dev/null http://127.0.0.1:4567/ping && return 0; sleep 2; done; docker logs --tail 40 forum-nodebb; exit 1; }
docker compose build nodebb
docker compose up -d db nodebb
viva
# L'installazione è finita: la password non resta nell'ambiente del contenitore.
if [ -s segreti/nodebb.env ]; then : > segreti/nodebb.env; docker compose up -d nodebb; viva; fi

# prepara.js legge tre righe: che cosa mettere nel forum, la posta, Turnstile (o null)
esito=$({ python3 dati.py; python3 -c 'import json,pathlib; f=pathlib.Path("segreti/posta.json"); print(json.dumps(json.loads(f.read_text())) if f.exists() else json.dumps(["mail__options__host=localhost", "mail__options__port=25", "mail__options__auth__user=", "mail__options__auth__pass="]))'
  python3 -c 'import json,pathlib; f=pathlib.Path("segreti/turnstile.json"); print(json.dumps(json.loads(f.read_text())) if f.exists() else "null")'; } | docker exec -i forum-nodebb node node_modules/nodebb-plugin-personaggi/prepara.js tutto)
ESITO="$esito" python3 -c 'import json,os; d=json.loads(os.environ["ESITO"].splitlines()[-1]); json.dump({"url": "http://127.0.0.1:4567", "pubblico": "http://127.0.0.1:8080", **d}, open("../dati/forum.json", "w"), ensure_ascii=False); print(len(d["uid"]), "personaggi,", len(d["cid"]), "sezioni")'
docker exec forum-nodebb cat /opt/config/gettone > ../dati/gettone
docker restart forum-nodebb >/dev/null
viva
docker compose up -d cancello
echo "forum in piedi: http://127.0.0.1:8080"
