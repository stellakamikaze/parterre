# Motori di ricerca e assistenti

## Che cosa si trova

Lo decide `INDICE` in `server/cancello/cancello.js`: pagina d'ingresso, sezioni, ultimi messaggi, discussioni e pagine fisse. Tutto il resto esce con `x-robots-tag: noindex`: profili, elenco di chi scrive, accesso, immagini, API. Una pagina nuova resta fuori finché non la si scrive lì.

## Solo persone

La pagina d'ingresso e il patto dell'iscrizione promettono che in quella sezione nessuna intelligenza artificiale legge. Quindi ha il noindex, non sta nella mappa del sito, e i robot delle IA ricevono 403. Lo stesso divieto vale dove quelle parole potrebbero uscire per altre strade: elenchi, profili, RSS e API (`server/modulo/motori.js`). Un robot si riconosce dal nome che dichiara.

## Robot

`ROBOTS` in `cancello.js`: entra chi cerca o legge per rispondere a qualcuno, resta fuori chi raccoglie testi per addestrare. È una richiesta, e un robot scorretto può ignorarla.

## Dati strutturati

Le discussioni usano i microdati di NodeBB, corretti in `templates/partials/topic/` e `templates/partials/data/topic.tpl`. `llms.txt` dice a chi cita il forum che un messaggio può averlo scritto un personaggio.
