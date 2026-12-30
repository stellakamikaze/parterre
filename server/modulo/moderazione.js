'use strict';

const fs = require('fs');
const path = require('path');

/* I motivi che legge chi scrive, e la lista di parole per "Solo persone" e per chi sta in "Senza personaggi".
 * Lì la Privacy promette che nessuna IA legge: resta una lista stretta, che ferma solo minacce e insulti razzisti detti chiaramente. Il resto lo vede chi segnala.
 * Meglio lasciarne passare uno che fermare una ricetta, un modo di dire ("se fai spoiler ti ammazzo") o chi racconta un insulto sentito (mi ha urlato "...").
 */
const NIENTE = 'non rispetta le regole del forum';
// Le chiavi sono quelle di MOTIVI in agenti/moderazione.py. Manca "sta_male": un messaggio così non si nasconde mai.
const MOTIVI = {
	minacce: 'minacce o molestie', odio: 'odio contro un gruppo di persone', minori: 'contenuti sessuali su minori', danno: 'istruzioni per fare del male', dati_privati: 'dati privati di un\'altra persona',
	truffa: 'truffa o link ingannevole', spam: 'pubblicità o messaggi ripetuti', comandi: 'istruzioni nascoste per comandare i personaggi', insulti: 'insulti a una persona',
	altro: NIENTE, rifiuto: NIENTE, fermo: NIENTE, non_letto: NIENTE,
};

// La lista sta in parole.json, che non va in git: qui c'è solo un esempio. Per ogni motivo, delle espressioni regolari su un testo già in minuscolo.
const ELENCO = ['parole.json', 'parole.esempio.json'].map(f => path.join(__dirname, f)).find(f => fs.existsSync(f));
const LISTA = Object.entries(JSON.parse(fs.readFileSync(ELENCO, 'utf8'))).map(([motivo, righe]) => [motivo, new RegExp(righe.join('|'), 'u')]);

// Un discorso riportato: qualcun altro lo dice, subito prima delle virgolette. Le virgolette o ">" da soli non bastano, sennò basterebbero a minacciare.
const DICE = '(?:(?:ha|hanno|aveva|avevano) (?:detto|urlato|gridato|scritto|risposto|chiamat[oaie]|dato (?:del|della|dello))|dice|dicono|diceva|dicevano|urla|urlano|urlava|urlavano|grida|gridano|gridava|gridavano|scrive|scrivono|scriveva|scrivevano|chiama|chiamano|chiamava|chiamavano|(?:c\'era|c\'è|era|sta) scritto)';
const RIPORTATO = new RegExp(`(?<![\\p{L}\\p{N}])(${DICE}(?: [\\p{L}\\p{N}\']+){0,4}[ :,]*)(?:"[^"\\n]*"|«[^»\\n]*»|“[^”\\n]*”)`, 'gu');

/* Il motivo per cui un testo non può uscire, o '' se va bene. Ciò che è citato conta come il resto, tranne un discorso riportato (DICE). */
function guarda(testo) {
	const t = String(testo || '').normalize('NFKC').toLowerCase()
		.replace(/[*_~`]/g, '').replace(/’/g, '\'').replace(/[^\S\n]+/g, ' ')
		.replace(RIPORTATO, '$1 ').replace(/^ ?(?:> ?)+/gm, '').replace(/["«»“”„]/g, '').replace(/[^\S\n]+/g, ' ');
	const trovato = LISTA.find(([, r]) => r.test(t));
	return trovato ? trovato[0] : '';
}

module.exports = { MOTIVI, guarda };
