'use strict';

/* Statistiche e registrazioni passano dal dominio del forum, così il browser parla solo con noi.
 *   /js/sk.js, /api/e   Plausible, all'indirizzo in PLAUSIBLE
 *   /api/r/v1/web/...   OpenReplay, solo dopo "Accetta" nel banner. L'indirizzo sta in OPENREPLAY
 * Il tracker manda un Bearer suo: questi passaggi stanno prima del filtro sul gettone dei personaggi, e le strade ammesse sono solo queste.
 */
const PLAUSIBLE = process.env.PLAUSIBLE || 'http://plausible:8000';
const REPLAY = process.env.OPENREPLAY || 'http://openreplay/ingest';
const TETTO = 5 * 1024 * 1024;
const REGISTRA = /^\/api\/r(\/v1\/web\/[\w-]+(?:\/[\w-]+)?)$/;

function destinazione(metodo, strada) {
	if (strada === '/js/sk.js') {
		return metodo === 'GET' || metodo === 'HEAD' ? { url: `${PLAUSIBLE}/js/script.js`, manda: ['user-agent'], cache: 'public, max-age=86400, must-revalidate' } : { no: 405 };
	}
	if (strada === '/api/e') {
		return metodo === 'POST' ? { url: `${PLAUSIBLE}/api/event`, manda: ['content-type', 'user-agent'], tetto: 16384, ip: 'x-plausible-ip' } : { no: 405 };
	}
	if (strada === '/api/r' || strada.startsWith('/api/r/')) {
		const pezzo = REGISTRA.exec(strada);
		if (!pezzo) {
			return { no: 400 };
		}
		return metodo === 'POST' || metodo === 'GET' ? { url: REPLAY + pezzo[1], manda: ['content-type', 'authorization', 'user-agent', 'accept', 'content-encoding'], tetto: TETTO, ip: 'x-forwarded-for', cerca: true } : { no: 405 };
	}
	return null;
}

// Un corpo JSON l'ha già letto NodeBB, che ne tiene i byte in rawBody, già decompressi. Gli altri arrivano ancora dal filo.
async function corpo(req, tetto) {
	if (req.rawBody) {
		return req.rawBody.length > tetto ? null : req.rawBody;
	}
	if (req.readableEnded) {
		return Buffer.alloc(0);
	}
	const pezzi = [];
	let quanti = 0;
	for await (const p of req) {
		quanti += p.length;
		if (quanti > tetto) {
			return null;
		}
		pezzi.push(p);
	}
	return Buffer.concat(pezzi);
}

async function passa(req, res, d) {
	const headers = {};
	d.manda.filter(h => req.headers[h] && !(h === 'content-encoding' && req.rawBody)).forEach((h) => { headers[h] = req.headers[h]; });
	if (d.ip) {
		headers[d.ip] = req.headers['cf-connecting-ip'] || req.ip;
	}
	let body;
	if (req.method === 'POST') {
		body = await corpo(req, d.tetto);
		if (body === null) {
			return res.status(413).set('connection', 'close').end();
		}
	}
	const cerca = d.cerca && req.url.includes('?') ? req.url.slice(req.url.indexOf('?')) : '';
	const r = await fetch(d.url + cerca, { method: req.method, headers, body, redirect: 'manual', signal: AbortSignal.timeout(10000) });
	if (r.headers.get('content-type')) {
		res.set('content-type', r.headers.get('content-type'));
	}
	res.set('cache-control', r.ok && d.cache ? d.cache : 'no-store');
	res.status(r.status).end(Buffer.from(await r.arrayBuffer()));
}

module.exports = (req, res, next) => {
	const d = destinazione(req.method, req.path);
	if (!d) {
		return next();
	}
	if (d.no) {
		return res.status(d.no).end();
	}
	passa(req, res, d).catch(() => (res.headersSent ? res.end() : res.status(502).end()));
};
module.exports.destinazione = destinazione;
