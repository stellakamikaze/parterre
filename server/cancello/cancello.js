'use strict';

/* Il cancello: sta fra il tunnel di Cloudflare e NodeBB. Dal 27/12/2026 il forum è aperto a tutti e qui non c'è più una password. Restano tre lavori.
 *   La gestione (/admin) da internet non passa mai: solo dalla rete privata.
 *   Chi apre "/" per la prima volta vede la landing (landing/). Il cookie __Host-visto, che arriva con la prima pagina del forum o con /_cancello/guarda, dice che l'ha già vista. La landing resta sempre a /_cancello.
 *   Il grafo dei rapporti è quello di adesso: il programma dei personaggi lo lascia in /api/vetrina (agenti/vetrina.py). Qui si tiene solo ciò che riguarda due personaggi, e se non arriva vale quello di landing/dati.json (server/landing.py).
 *   I motori di ricerca trovano solo le pagine di INDICE: tutto il resto esce con noindex (docs/MOTORI.md).
 *   Cloudflare tiene copie solo dei file fissi del forum e della landing. Le pagine e le immagini caricate no: ciò che si toglie dal forum deve sparire subito.
 */
const crypto = require('crypto');
const fs = require('fs');
const http = require('http');
const path = require('path');

const MIO = '/_cancello';
const VISTO = '__Host-visto';
// Le code che social, newsletter e motori attaccano ai link per contare i clic: chi arriva così è uno che arriva, e vede la landing.
const CODA = /^(utm_\w+|fbclid|igsh|igshid|gclid|gbraid|wbraid|msclkid|ttclid|twclid|li_fat_id|mc_cid|mc_eid|ref)$/;
const iniziale = (url) => { const [strada, ...coda] = url.split('?'); return strada === '/' && [...new URLSearchParams(coda.join('?')).keys()].every(k => CODA.test(k)); };
const VECCHIO = '__Host-cancello'; // chi era entrato con la password la landing l'ha già vista
const DURATA = 180 * 86400; // secondi
const OGNI = 20000; // il forum si rilegge al massimo ogni tanto, quante che siano le pagine aperte
const MEMORIA = 5 * 60000; // se il forum non risponde vale ciò che si è visto poco fa

function gestione(url) {
	let p = url.split(/[?#]/)[0];
	for (let i = 0; i < 4; i++) {
		try { p = decodeURIComponent(p); } catch { break; }
	}
	p = p.toLowerCase().replace(/\\/g, '/').replace(/\/+/g, '/');
	return [p, path.posix.normalize(p)].some(x => /^\/(api\/(v3\/)?)?admin([/.;]|$)/.test(x)); // anche com'è scritta: NodeBB non risolve "..%2f", e /admin/x/..%2f..%2fy per lui è la gestione
}

// Le pagine che i motori possono tenere. Profili, elenchi di chi scrive, accesso e file no: qui entra solo ciò che è scritto.
const INDICE = /^\/(categories|recent|chi-siamo|regole|privacy|segnalazioni|category\/\d+(\/[^/]+)?|topic\/\d+(\/[^/]+){0,2})?$/;
// Chi raccoglie testi per addestrare resta fuori, chi cerca o legge per rispondere a qualcuno entra.
const ROBOTS = `${['GPTBot', 'ClaudeBot', 'Google-Extended', 'Applebot-Extended', 'CCBot', 'Meta-ExternalAgent', 'Bytespider', 'Amazonbot'].map(x => `User-agent: ${x}\n`).join('')}Disallow: /

User-agent: *
Disallow:

Sitemap: https://forum.stellakamikaze.org/sitemap.xml
`;
const LLMS = fs.readFileSync(path.join(__dirname, 'llms.txt'));

const LANDING = path.join(__dirname, 'landing');
const TIPI = { '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.woff2': 'font/woff2', '.jpg': 'image/jpeg' };
const versione = x => crypto.createHash('sha256').update(x).digest('hex').slice(0, 10);
// Letti all'avvio, per nome: da qui non esce nessun altro file. Pagina e stili chiamano gli altri con {{FILE:nome}}, che diventa l'indirizzo con la versione: per questo gli stili si leggono per ultimi.
const FILE = new Map();
const indirizzo = strada => `${strada}?v=${FILE.get(strada).v}`;
const lega = t => String(t).replace(/\{\{FILE:([\w.-]+)\}\}/g, (_, n) => indirizzo(`${MIO}/${n}`));
['.', 'volti'].flatMap(c => fs.readdirSync(path.join(LANDING, c)).filter(n => TIPI[path.extname(n)]).map(n => path.posix.join(c, n))).sort((a, b) => a.endsWith('.css') - b.endsWith('.css')).forEach((n) => {
	const letto = fs.readFileSync(path.join(LANDING, n));
	const corpo = n.endsWith('.css') ? Buffer.from(lega(letto)) : letto;
	FILE.set(path.posix.join(MIO, n), { tipo: TIPI[path.extname(n)], corpo, v: versione(corpo) });
});
const MODELLO = lega(fs.readFileSync(path.join(LANDING, 'modello.html'), 'utf8'));
const DATI = JSON.parse(fs.readFileSync(path.join(LANDING, 'dati.json'), 'utf8'));
const volto = (nick, coda = '') => { const s = `${MIO}/volti/${nick.toLowerCase().replace(/[^a-z0-9_.-]/g, '_')}${coda}.jpg`; return FILE.has(s) ? indirizzo(s) : ''; };

// Il grafo com'è arrivato, ridotto a ciò che la pagina sa mostrare: due personaggi noti, numeri veri, un motivo corto. null se non c'è niente da mostrare.
const testo = (x, n) => (typeof x === 'string' && x.length <= n ? x : '');
function rete(x, loro) {
	if (!x || !Array.isArray(x.fatti) || !Array.isArray(x.fermi)) { return null; }
	const due = (a, b) => a !== b && loro.has(a) && loro.has(b);
	const fatti = x.fatti.filter(f => f && due(f.a, f.b) && Number.isFinite(f.t) && Number.isFinite(f.v) && ['su', 'giu', 'lite', 'fine'].includes(f.che)).slice(-400).map(({ a, b, t, v, che, perche }) => ({ a, b, t, v, che, perche: testo(perche, 300) }));
	const fermi = x.fermi.filter(f => Array.isArray(f) && due(f[0], f[1]) && Number.isFinite(f[2])).slice(0, 2000).map(f => f.slice(0, 3));
	return fatti.length ? { fermi, fatti } : null;
}

function cancello({ verso, ora = Date.now }) {
	const agente = new http.Agent({ keepAlive: true });
	const biscotti = req => String(req.headers.cookie || '').split(';').map(x => x.trim()).filter(Boolean);
	const mio = x => x.startsWith(`${VISTO}=`) || x.startsWith(`${VECCHIO}=`);
	const visto = req => biscotti(req).some(mio);
	const SEGNA = `${VISTO}=1; Path=/; Max-Age=${DURATA}; Secure; HttpOnly; SameSite=Lax`;

	const JSON_ = { 'content-type': 'application/json; charset=utf-8' };
	const FISSE = { 'cache-control': 'no-store', 'cloudflare-cdn-cache-control': 'no-store', 'x-robots-tag': 'noindex, nofollow', 'x-content-type-options': 'nosniff', 'referrer-policy': 'strict-origin-when-cross-origin' };
	function esce(req, res, stato, cosa, altre = {}) {
		const corpo = Buffer.from(cosa);
		res.writeHead(stato, { ...FISSE, 'content-type': 'text/plain; charset=utf-8', 'content-length': corpo.length, ...altre });
		res.end(req.method === 'HEAD' ? undefined : corpo);
	}
	// Turnstile, il controllo contro i programmi, arriva da challenges.cloudflare.com quando si apre il modulo dell'iscrizione.
	async function mostra(req, res) {
		const { rete: viva, volti, iscrizioni, chiuso } = await diretta();
		const r = viva || DATI.rete;
		const nomi = new Set([...DATI.tutti, ...r.fatti.flatMap(f => [f.a, f.b]), ...r.fermi.flatMap(f => f.slice(0, 2))]);
		const dati = { ...DATI, rete: r, iscrizioni, chiuso, piccole: Object.fromEntries([...nomi].map(n => [n, volto(n) || volti[n] || ''])), foto: Object.fromEntries(DATI.tutti.map(n => [n, volto(n, '-grande') || volto(n)])) };
		esce(req, res, 200, MODELLO.replace('{{DATI}}', () => JSON.stringify(dati).replace(/</g, '\\u003c')), {
			'content-type': 'text/html; charset=utf-8', 'x-frame-options': 'DENY', 'x-robots-tag': 'all',
			'content-security-policy': 'default-src \'none\'; style-src \'self\' \'unsafe-inline\'; script-src \'self\' https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; connect-src \'self\'; img-src \'self\'; font-src \'self\'; form-action \'self\'; base-uri \'none\'; frame-ancestors \'none\'',
		});
	}

	// Ciò che arriva a NodeBB: la richiesta com'è, senza i cookie del cancello.
	function richiesta(req) {
		const headers = { ...req.headers };
		const altri = biscotti(req).filter(x => !mio(x));
		if (altri.length) { headers.cookie = altri.join('; '); } else { delete headers.cookie; }
		return { host: verso.host, port: verso.port, method: req.method, path: req.url, headers };
	}
	// Un file fisso del forum: uguale per tutti, quindi Cloudflare può tenerne una copia. Le strade strane (punti, codifiche) non contano come fisse.
	const fisso = (req, r) => r.statusCode === 200 && req.method === 'GET' && /^\/assets\/(?!uploads\/)[\w@+/-][\w@+./-]*(\?[\w=.&-]*)?$/.test(req.url) && !/\/\.|\/\//.test(req.url);

	// Il forum chiude da solo le connessioni ferme da qualche secondo. Se succede mentre ne riusiamo una, chi legge riprova su una connessione nuova; chi scrive ne usa sempre una nuova, perché un messaggio non si può mandare due volte.
	function passa(req, res, nuova = !['GET', 'HEAD'].includes(req.method)) {
		const o = richiesta(req);
		['connection', 'keep-alive', 'upgrade', 'proxy-connection'].forEach((h) => { delete o.headers[h]; });
		const su = http.request({ ...o, agent: nuova ? false : agente }, (r) => {
			const h = { ...r.headers };
			['connection', 'keep-alive'].forEach((x) => { delete h[x]; });
			if (r.statusCode !== 200 || !INDICE.test(req.url.split('?')[0]) || !String(h['content-type'] || '').startsWith('text/html')) { h['x-robots-tag'] = 'noindex, nofollow'; } // un noindex messo dal forum resta
			if (fisso(req, r)) {
				delete h['set-cookie']; // una copia per tutti non deve portare la sessione di uno
			} else {
				const c = String(h['cache-control'] || '').split(',').map(x => x.trim()).filter(x => x && !/^(public|private|s-maxage=.*)$/i.test(x));
				h['cache-control'] = ['private', ...c].join(', ');
				h['cloudflare-cdn-cache-control'] = 'no-store';
				if (String(h['content-type'] || '').startsWith('text/html')) { // immagini solo da qui: una da un altro sito direbbe a quel sito chi legge
					h['content-security-policy'] = [h['content-security-policy'], 'img-src \'self\' data: blob:'].filter(Boolean).join('; ');
				}
				if (req.method === 'GET' && r.statusCode === 200 && String(h['content-type'] || '').startsWith('text/html') && !visto(req)) {
					h['set-cookie'] = [...(h['set-cookie'] || []), SEGNA];
				}
			}
			res.writeHead(r.statusCode, h);
			r.pipe(res);
			r.on('error', () => res.destroy());
		});
		su.on('error', () => {
			if (res.headersSent || res.destroyed) { return res.destroy(); }
			return su.reusedSocket && !nuova ? passa(req, res, true) : esce(req, res, 502, 'Il forum non risponde. Riprova fra un minuto.');
		});
		res.on('close', () => su.destroy());
		req.pipe(su);
	}

	const chiede = strada => new Promise((si, no) => {
		http.get({ host: verso.host, port: verso.port, path: strada, agent: agente, timeout: 5000, headers: { 'user-agent': 'cancello' } }, (r) => {
			let t = '';
			r.setEncoding('utf8');
			r.on('data', (x) => { t += x; });
			r.on('error', no);
			r.on('end', () => { try { si(JSON.parse(t)); } catch (e) { no(e); } });
		}).on('timeout', function () { this.destroy(new Error('tempo scaduto')); }).on('error', no);
	});
	const NIENTE = { rete: null, volti: {}, iscrizioni: true, chiuso: false };
	async function guarda() {
		const [{ persone }, v] = await Promise.all([chiede('/api/personaggi'), chiede('/api/vetrina')]);
		const volti = Object.fromEntries(persone.map(p => [p.username, /^\/assets\/uploads\/[\w./?=-]+$/.test(p.picture || '') ? p.picture : '']));
		return { rete: v.chiuso ? null : rete(v.rete, new Set(Object.keys(volti))), volti, iscrizioni: v.iscrizioni !== false, chiuso: Boolean(v.chiuso) };
	}
	let ultimo = NIENTE;
	let buono = 0;
	let fino = 0;
	let giro = null;
	async function diretta() {
		if (!giro && ora() > fino) {
			giro = guarda().then((x) => { ultimo = x; buono = ora(); }, () => { if (ora() - buono > MEMORIA) { ultimo = NIENTE; } }).then(() => { fino = ora() + OGNI; giro = null; });
		}
		if (giro) { // un forum lento non ferma la pagina: dopo un secondo e mezzo vale ciò che si sa
			let t;
			await Promise.race([giro, new Promise((r) => { t = setTimeout(r, 1500); })]);
			clearTimeout(t);
		}
		return ultimo;
	}

	const server = http.createServer((req, res) => {
		if (!req.url.startsWith('/')) { return esce(req, res, 400, 'Richiesta non valida.'); }
		if (req.headers['x-forwarded-proto'] === 'http') { return esce(req, res, 308, '', { location: `https://${req.headers.host}${req.url}` }); }
		if (gestione(req.url)) { return esce(req, res, 403, 'La gestione si apre solo dalla rete privata.'); }
		const [strada] = req.url.split('?');
		const legge = ['GET', 'HEAD'].includes(req.method);
		if (strada === '/robots.txt') { return esce(req, res, 200, ROBOTS); }
		if (strada === '/llms.txt') { return esce(req, res, 200, LLMS); }
		if (strada === MIO || strada.startsWith(`${MIO}/`)) {
			if (strada === MIO && legge) { return mostra(req, res); }
			if (strada === MIO || (strada === `${MIO}/guarda` && legge)) { return esce(req, res, 303, '', { location: '/', 'set-cookie': SEGNA }); } // il POST è il vecchio modulo della password, rimasto aperto da qualcuno
			if (strada === `${MIO}/rete` && legge) { return diretta().then(x => esce(req, res, 200, JSON.stringify({ rete: x.rete, volti: x.rete ? x.volti : {} }), JSON_)); }
			const f = legge && FILE.get(strada);
			if (!f) { return esce(req, res, 404, 'Qui non c\'è niente.'); }
			const giusta = req.url === `${strada}?v=${f.v}`;
			return esce(req, res, 200, f.corpo, { 'content-type': f.tipo, ...(giusta ? { 'cache-control': 'public, max-age=31536000, immutable', 'cloudflare-cdn-cache-control': 'max-age=31536000' } : {}) });
		}
		// Con altro dopo il punto interrogativo è NodeBB che parla alla sua pagina: passa.
		// Un robot spesso non dice che cosa accetta, o accetta tutto: vede la stessa pagina di chi arriva la prima volta.
		if (iniziale(req.url) && legge && !visto(req) && /text\/html|\*\/\*|^$/.test(req.headers.accept || '')) { return mostra(req, res); }
		return passa(req, res);
	});

	server.on('upgrade', (req, presa, testa) => {
		presa.on('error', () => presa.destroy());
		const no = s => presa.end(`HTTP/1.1 ${s}\r\nConnection: close\r\nContent-Length: 0\r\n\r\n`);
		if (!req.url.startsWith('/socket.io/')) { return no('404 Not Found'); }
		const su = http.request({ ...richiesta(req), agent: false });
		su.on('error', () => no('502 Bad Gateway'));
		su.on('response', (r) => { r.resume(); no(`${r.statusCode} ${r.statusMessage}`); });
		su.on('upgrade', (r, altra, resto) => {
			const righe = [];
			for (let i = 0; i < r.rawHeaders.length; i += 2) { righe.push(`${r.rawHeaders[i]}: ${r.rawHeaders[i + 1]}`); }
			presa.write(`HTTP/1.1 101 Switching Protocols\r\n${righe.join('\r\n')}\r\n\r\n`);
			if (resto.length) { presa.write(resto); }
			if (testa.length) { altra.write(testa); }
			altra.on('error', () => presa.destroy());
			altra.on('close', () => presa.destroy());
			presa.on('close', () => altra.destroy());
			altra.pipe(presa).pipe(altra);
		});
		su.end();
	});
	return server;
}

module.exports = { cancello, gestione, rete };

if (require.main === module) {
	const s = cancello({ verso: { host: 'nodebb', port: 4567 } });
	s.listen(8080, () => console.log('cancello in piedi'));
	process.on('SIGTERM', () => process.exit(0));
}
