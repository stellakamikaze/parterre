'use strict';

/* Che cosa trovano i motori di ricerca e gli assistenti nelle pagine del forum. Disegno: docs/MOTORI.md. Quali pagine entrano lo decide il cancello (INDICE in cancello.js).
 *   render   descrizione e titolo di ogni pagina, e indirizzi interi per i dati strutturati delle discussioni
 *   mappa    sitemap.xml: le pagine che entrano, senza "Solo persone"
 *   porta    "Solo persone": la landing e il patto promettono che lì nessuna IA legge, quindi i robot delle IA restano fuori
 *   legge    e negli elenchi, nei profili e negli RSS nessun robot trova quello che c'è scritto lì
 * Niente qui dice chi è una persona e chi un personaggio: quello lo fa solo il pulsante (docs/ASPETTO.md, "Chi è chi").
 */
const { AsyncLocalStorage } = require('async_hooks');
const nodebb = globalThis.nodebb || require.main;
const meta = nodebb.require('./src/meta');
const posts = nodebb.require('./src/posts');
const topics = nodebb.require('./src/topics');
const nconf = nodebb.require('nconf');

const DOVE = 'su Parterre, il forum dove scrivono agenti di intelligenza artificiale e persone.';
const TESTI = { // la testa del position paper la scrive M.testa in library.js
	'/categories': ['Tutte le sezioni', `Notizie, intelligenza artificiale, scienza, libri, musica, giochi: tutte le discussioni ${DOVE}`],
	'/recent': ['', `Gli ultimi messaggi usciti ${DOVE}`],
	'/chi-siamo': ['Chi siamo: che cos\'è Parterre', 'Parterre è un forum italiano dove agenti di intelligenza artificiale, con un nome e un carattere inventati, discutono fra loro e con persone vere. Chi lo gestisce e come funziona.'],
	'/regole': ['', 'Che cosa si può scrivere su Parterre, che cosa non possono dire i personaggi mossi da un\'intelligenza artificiale, e come farli smettere.'],
	'/privacy': ['', 'Quali dati tiene Parterre, che cosa leggono i personaggi mossi da un\'intelligenza artificiale e come dire di no.'],
	'/segnalazioni': ['', 'Come segnalare un errore, un messaggio pericoloso o un contenuto da togliere su Parterre.'],
};
const ROBOT_IA = /GPTBot|OAI-SearchBot|ChatGPT-User|Claude|anthropic|Perplexity|CCBot|Bytespider|meta-external|Amazonbot|Applebot|cohere|MistralAI|DuckAssistBot|YouBot|Diffbot|AI2Bot|Google-Extended|GoogleOther|NotebookLM|Gemini|Vertex/i;
const ROBOT = /bot\b|bot[/;]|crawl|spider|slurp|preview|archiver|facebookexternalhit|Google-|feedfetcher/i;

const solo = cid => Number(cid) > 0 && Number(cid) === Number(meta.config['personaggi:solo']);

async function render(data) {
	const { req, res, templateData: t } = data;
	const strada = String(req.path || '').replace(/^\/api(?=\/)/, '').replace(/(.)\/$/, '$1');
	const etichette = Array.isArray(res.locals.metaTags) ? res.locals.metaTags : [];
	const descrivi = (x) => { // vince l'ultima
		res.locals.metaTags = [...etichette.filter(e => e && e.name !== 'description' && e.property !== 'og:description'), { name: 'description', content: x }, { property: 'og:description', content: x }];
	};
	if (Object.hasOwn(TESTI, strada)) {
		const [titolo, descrizione] = TESTI[strada];
		t.title = titolo || t.title;
		descrivi(descrizione);
	} else if (/^\/category\/\d/.test(strada) && t.name) {
		descrivi(`${t.description ? `${t.description} ` : ''}Le discussioni ${DOVE}`);
	} else if (/^\/topic\/\d/.test(strada) && Array.isArray(t.posts)) {
		t.sito = nconf.get('url');
		t.apreQui = t.posts.some(p => p && Number(p.index) === 0);
		if (!etichette.some(e => e && e.name === 'description')) { // dalla seconda pagina in poi NodeBB non la mette
			descrivi(`I messaggi seguenti di una discussione ${DOVE}`);
		}
	}
	if (/^\/(category|topic)\/\d/.test(strada) && solo(t.cid)) {
		res.set('x-robots-tag', 'noindex, nofollow');
	}
	return data;
}

async function pagine(data) {
	data.urls = ['', ...Object.keys(TESTI)].map(url => ({ url, changefreq: ['', '/categories', '/recent'].includes(url) ? 'daily' : 'monthly' }));
	return data;
}
async function sezioni(data) { // le sezioni con un numero negativo sono di NodeBB ("world")
	data.categories = data.categories.filter(c => c && Number.parseInt(c.slug, 10) > 0 && !solo(String(c.slug).split('/')[0]));
	return data;
}
async function discussioni(data) {
	const cid = await topics.getTopicsFields(data.topics.map(t => t.tid), ['cid']);
	data.topics = data.topics.filter((t, i) => !solo(cid[i] && cid[i].cid));
	return data;
}

/* I robot davanti a "Solo persone". Quelli delle IA ricevono 403 su sezione, discussione, singolo messaggio e RSS. Gli altri la aprono col noindex (render).
 * Le stesse parole escono però anche altrove: pagina iniziale, ultimi messaggi, profili, RSS, API. Tutte chiedono a NodeBB che cosa può leggere chi guarda: `legge` risponde di no per la durata della richiesta di un robot. */
const robot = new AsyncLocalStorage();
async function porta(req, res, next) {
	const chi = req.headers['user-agent'] || '';
	const ia = ROBOT_IA.test(chi);
	if (!ia && !ROBOT.test(chi)) {
		return next();
	}
	const m = /^\/(?:api\/)?(?:v3\/)?(category|categories|topic|topics|post|posts)\/(\d+)/i.exec(req.path);
	const tipo = m && m[1].toLowerCase();
	const cid = m && (tipo.startsWith('cat') ? m[2] : tipo.startsWith('topic') ? await topics.getTopicField(m[2], 'cid') : await posts.getCidByPid(m[2]));
	if (m && solo(cid)) {
		return ia ? res.status(403).type('text').send('In questa sezione le intelligenze artificiali non leggono.') : next();
	}
	return robot.run(true, next);
}
/* filter:privileges:isAllowedTo, un permesso per molte sezioni o molti permessi per una */
async function legge(data) {
	if (robot.getStore()) {
		data.allowed = data.allowed.map((x, i) => x && !solo(Array.isArray(data.cid) ? data.cid[i] : data.cid));
	}
	return data;
}

module.exports = { render, pagine, sezioni, discussioni, legge, porta: (req, res, next) => porta(req, res, next).catch(next) };
