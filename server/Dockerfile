# NodeBB chiuso: l'immagine ufficiale lancia npm a ogni avvio e senza rete non parte. Qui i pacchetti sono già dentro e l'avvio non scarica niente.
FROM ghcr.io/nodebb/nodebb:4.17.4 AS origine
FROM node:lts-slim
ENV NODE_ENV=production
RUN apt-get update && apt-get install -y --no-install-recommends tini && rm -rf /var/lib/apt/lists/* && groupadd -g 1001 nodebb && useradd -u 1001 -g 1001 -d /usr/src/app -s /bin/bash nodebb
COPY --from=origine --chown=1001:1001 /usr/src/app /usr/src/app
WORKDIR /usr/src/app
COPY --chown=1001:1001 modulo node_modules/nodebb-plugin-personaggi
COPY --chmod=755 avvio.sh /avvio.sh
COPY ritocchi.sh /ritocchi.sh
RUN bash /ritocchi.sh
RUN mkdir -p logs build public/uploads /opt/config && chown 1001:1001 logs build public/uploads /opt/config && (cat package.json /ritocchi.sh; find node_modules/nodebb-plugin-personaggi -type f | sort | xargs sha256sum) | sha256sum > versione
USER nodebb
EXPOSE 4567
ENTRYPOINT ["tini", "--", "/avvio.sh"]
