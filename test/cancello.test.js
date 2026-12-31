'use strict';
// Il cancello contro un forum finto: node --test test/cancello.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const net = require('node:net');
const { cancello, gestione, rete } = require('../server/cancello/cancello.js');
const DATI = require('../server/cancello/landing/dati.json');

let adesso = Date.now();
let muto = false;
const viste = [];
const fatto = (a, b, che = 'su', altro = {}) => ({ a, b, t: 1798000000, v: 0.6, che, perche: 'ha ragione sui semi', ...altro });
const VETRINA = () => ({ rete: { fermi: [['Dalia', 'Teo', 0.2]], fatti: [fatto('Dalia', 'Teo')] }, iscrizioni: true });
const PUBBLICHE = {
	'/api/personaggi': { persone: [{ username: 'Dalia', picture: '/assets/uploads/profile/dalia.webp?1' }, { username: 'Teo', picture: 'https://male.it/x.jpg' }, { username: 'Appena Nata', picture: '/assets/uploads/profile/nata.webp?1' }] },
	'/api/vetrina': VETRINA(),
};
const forum = http.createServer((q, r) => {
	let corpo = '';
	q.on('data', (x) => { corpo += x; });
	q.on('end', () => {
		viste.push({ url: q.url, headers: q.headers });
		if (muto) { r.writeHead(500); r.end('rotto'); return; }
		if (PUBBLICHE[q.url]) { r.writeHead(200, { 'content-type': 'application/json' }); r.end(JSON.stringify(PUBBLICHE[q.url])); return; }
		const pagina = !/^\/(api|assets)\//.test(q.url);
		r.writeHead(q.url.includes('manca') ? 404 : 200, { 'content-type': pagina ? 'text/html; charset=utf-8' : 'text/plain', 'cache-control': 'public, max-age=5184000', 'set-cookie': ['a=1', 'b=2'], 'x-corpo': String(corpo.length), 'content-security-policy': 'frame-ancestors \'self\'', ...(q.url.includes('riservata') ? { 'x-robots-tag': 'noindex' } : {}) });
		r.end('PAGINA DEL FORUM');
	});
});
forum.on('upgrade', (q, s) => { viste.push({ url: q.url, headers: q.headers }); s.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n'); s.pipe(s); });
let g; let porta;
test.before(async () => {
	await new Promise((r) => { forum.listen(0, '127.0.0.1', r); });
	g = cancello({ verso: { host: '127.0.0.1', port: forum.address().port }, ora: () => adesso });
	await new Promise((r) => { g.listen(0, '127.0.0.1', r); });
	porta = g.address().port;
});
test.after(() => { g.close(); g.closeAllConnections(); forum.close(); forum.closeAllConnections(); });

const chiama = (strada, { method = 'GET', headers = {}, corpo } = {}) => new Promise((si, no) => {
	const q = http.request({ host: '127.0.0.1', port: porta, path: strada, method, headers, agent: false }, (r) => {
		let t = '';
		r.on('data', (x) => { t += x; });
		r.on('end', () => si({ stato: r.statusCode, testo: t, h: r.headers }));
	});
	q.on('error', no);
	q.end(corpo);
});
const HTML = { accept: 'text/html,*/*' };
const VISTO = { ...HTML, cookie: '__Host-visto=1' };
const landing = r => r.stato === 200 && r.testo.includes('Questo è Parterre');
const delForum = r => r.testo === 'PAGINA DEL FORUM';
const biscotti = r => r.h['set-cookie'] || [];
const segna = r => biscotti(r).some(c => c.startsWith('__Host-visto=1; Path=/; ') && /Secure; HttpOnly; SameSite=Lax/.test(c));
const dati = r => JSON.parse(/id="dati">(.*?)<\/script>/s.exec(r.testo)[1]);
const viva = async () => JSON.parse((await chiama('/_cancello/rete')).testo);
const passaTempo = (ms = 21000) => { adesso += ms; };
const sale = (strada, headers = '') => new Promise((si) => {
	const s = net.connect(porta, '127.0.0.1', () => s.write(`GET ${strada} HTTP/1.1\r\nHost: x\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n${headers}\r\n`));
	let t = '';
	s.on('data', (x) => { t += x; if (t.includes('101 ') && !t.includes('ECO')) { s.write('ECO'); } else if (t.includes('ECO')) { s.destroy(); } });
	s.on('close', () => si(t));
});

test('la prima volta "/" è la landing, poi è il forum', async () => {
	assert.ok(landing(await chiama('/', { headers: HTML })));
	assert.ok(!segna(await chiama('/', { headers: HTML })), 'chi ha solo aperto la landing la rivede');
	for (const s of ['/?fbclid=PAZXh0bgNh', '/?utm_source=ig&utm_medium=social&utm_content=link_in_bio&fbclid=PA', '/?igsh=abc', '/?']) {
		assert.ok(landing(await chiama(s, { headers: HTML })), `chi arriva da ${s}`);
		assert.ok(delForum(await chiama(s, { headers: VISTO })), `chi torna da ${s}`);
	}
	for (const s of ['/?register=ciao', '/?fbclid=PA&register=ciao', '/?loggedin=true', '/recent?fbclid=PA']) { assert.ok(delForum(await chiama(s, { headers: HTML })), `NodeBB che parla: ${s}`); }
	assert.ok(delForum(await chiama('/', { headers: VISTO })));
	assert.ok(delForum(await chiama('/', { headers: { ...HTML, cookie: 'altro=2; __Host-cancello=123.abc' } })), 'chi era entrato con la password');
	assert.ok(delForum(await chiama('/', { headers: { accept: 'application/json' } })), 'chi non chiede una pagina');
	assert.ok(delForum(await chiama('/?_=1', { headers: HTML })), 'NodeBB che parla alla sua pagina');
	assert.ok(delForum(await chiama('/', { method: 'POST', headers: HTML })));
	assert.ok(landing(await chiama('/_cancello', { headers: VISTO })), 'la landing si può sempre rivedere');
});

test('il cookie arriva con la prima pagina del forum o con "Voglio solo guardare", una volta sola', async () => {
	const entra = await chiama('/_cancello/guarda');
	assert.deepEqual([entra.stato, entra.h.location, segna(entra)], [303, '/', true]);
	const pagina = await chiama('/topic/3', { headers: HTML });
	assert.ok(delForum(pagina) && segna(pagina));
	assert.deepEqual(biscotti(pagina).slice(0, 2), ['a=1', 'b=2']);
	assert.ok(!segna(await chiama('/topic/3', { headers: VISTO })));
	assert.ok(!segna(await chiama('/api/recent', { headers: HTML })), 'non è una pagina');
	assert.ok(!segna(await chiama('/manca', { headers: HTML })), 'non è una pagina riuscita');
	assert.equal((await chiama('/_cancello', { method: 'POST', corpo: 'parola=x' })).h.location, '/');
});

test('NodeBB riceve la richiesta com\'è, senza i cookie del cancello', async () => {
	const p = await chiama('/api/x', { method: 'POST', headers: { cookie: 'express.sid=1; __Host-visto=1; __Host-cancello=2.x', 'content-length': 4 }, corpo: 'ciao' });
	assert.deepEqual([p.stato, p.h['x-corpo'], p.h['x-robots-tag']], [200, '4', 'noindex, nofollow']);
	assert.equal(viste.at(-1).headers.cookie, 'express.sid=1');
	await chiama('/topic/1', { headers: VISTO });
	assert.equal(viste.at(-1).headers.cookie, undefined);
});

test('se lo script della landing non parte, la password non finisce nell\'indirizzo', () => {
	const leggi = f => require('node:fs').readFileSync(require('node:path').join(__dirname, '../server/cancello/landing', f), 'utf8');
	const [modulo] = /<form[\s\S]*?<\/form>/.exec(leggi('modello.html'));
	assert.match(modulo, /^<form method="post" action="\/register" novalidate>/);
	const bottoni = modulo.match(/<button(?![^>]*type="button")[^>]*>/g);
	assert.deepEqual(bottoni, ['<button disabled>']); // spento anche per il tasto Invio
	const js = leggi('landing.js');
	assert.ok(js.indexOf('manda.disabled = false') > js.indexOf('modulo.onsubmit = '), 'il bottone si accende solo quando c\'è chi raccoglie l\'invio');
});

test('la gestione da internet resta chiusa', async () => {
	const prima = viste.length;
	for (const s of ['/admin', '/ADMIN/settings', '/api/admin/x', '/api/v3/admin/tokens', '//admin', '/%61dmin', '/%2561dmin', '/x/../admin', '/api//v3/admin', '/admin?x', '/admin;x', '/admin.html', '/\\admin']) {
		for (const method of ['GET', 'HEAD', 'POST', 'PUT', 'DELETE']) { assert.equal((await chiama(s, { method, headers: VISTO })).stato, 403, `${method} ${s}`); }
	}
	assert.equal(viste.length, prima);
	for (const x of ['/admin/settings/..%2f..%2fx', '/api/admin/x/..%2f..%2f..%2fy', '/admin/%2e%2e/x', '/x/..%2fadmin']) { assert.equal(gestione(x), true, x); } // NodeBB non risolve i punti codificati
	assert.equal(gestione('/topic/12/admin'), false);
	assert.equal(gestione('/administratively'), false);
});

test('Cloudflare tiene copie solo dei file fissi, e senza cookie dentro', async () => {
	const copia = async (s, o) => { const r = await chiama(s, o); return { si: r.h['cloudflare-cdn-cache-control'] !== 'no-store' && !/private/.test(r.h['cache-control']), cookie: biscotti(r).length }; };
	for (const s of ['/assets/client.css?v=1', '/assets/plugins/nodebb-plugin-personaggi/font/archivo.woff2']) { assert.deepEqual(await copia(s), { si: true, cookie: 0 }, s); }
	for (const s of ['/', '/topic/1', '/api/recent', '/assets/uploads/files/x.jpg', '/assets/../api/recent', '/assets/x/../uploads/y.jpg', '/assets/%75ploads/x.jpg', '/assets//uploads/x.jpg', '/assets/manca.css']) { assert.equal((await copia(s, { headers: VISTO })).si, false, s); }
	assert.equal((await copia('/assets/client.css', { method: 'POST' })).si, false);
});

test('i file della landing: in copia con la versione giusta, e nient\'altro della cartella', async () => {
	const r = await chiama('/_cancello');
	assert.doesNotMatch(r.testo, /\{\{/);
	assert.equal(r.h['cache-control'], 'no-store');
	const css = await chiama([...r.testo.matchAll(/href="(\/_cancello\/landing\.css[^"]+)"/g)][0][1]);
	const file = [...`${r.testo} ${css.testo}`.matchAll(/["(](\/_cancello\/[^")?]+\?v=[0-9a-f]+)/g)].map(m => m[1]);
	assert.ok(file.length > 40, `${file.length} file`);
	for (const f of new Set(file)) {
		const x = await chiama(f);
		assert.deepEqual([x.stato, x.h['cloudflare-cdn-cache-control']], [200, 'max-age=31536000'], f);
	}
	assert.equal((await chiama('/_cancello/landing.css')).h['cloudflare-cdn-cache-control'], 'no-store');
	assert.equal((await chiama('/_cancello/landing.css?v=vecchia')).h['cloudflare-cdn-cache-control'], 'no-store');
	for (const f of ['modello.html', 'dati.json', 'caratteri.sh', '../cancello.js', '..%2fcancello.js', 'landing.css/', 'volti/', 'x']) { assert.equal((await chiama(`/_cancello/${f}`)).stato, 404, f); }
	assert.equal((await chiama('/_cancello/landing.css', { method: 'POST' })).stato, 404);
});

test('il grafo è quello del forum, solo fra personaggi, riletto al massimo ogni venti secondi', async () => {
	passaTempo();
	assert.deepEqual(await viva(), { rete: { fermi: [['Dalia', 'Teo', 0.2]], fatti: [fatto('Dalia', 'Teo')] }, volti: { Dalia: '/assets/uploads/profile/dalia.webp?1', Teo: '', 'Appena Nata': '/assets/uploads/profile/nata.webp?1' } });
	const r = dati(await chiama('/_cancello'));
	assert.deepEqual(r.rete.fatti, [fatto('Dalia', 'Teo')]);
	assert.ok(DATI.tutti.every(n => r.piccole[n].startsWith('/_cancello/volti/')), 'chi c\'era alla scelta ha la sua immagine');
	const prima = viste.length;
	await viva(); await chiama('/_cancello');
	assert.equal(viste.length, prima);
	PUBBLICHE['/api/vetrina'] = { rete: { fermi: [], fatti: [fatto('Dalia', 'Appena Nata')] } };
	passaTempo();
	assert.equal(dati(await chiama('/_cancello')).piccole['Appena Nata'], '/assets/uploads/profile/nata.webp?1', 'chi è nato dopo ha quella del forum');
	PUBBLICHE['/api/vetrina'] = VETRINA();
});

test('una persona, o una forma sbagliata, non entra nel grafo', () => {
	const loro = new Set(['Dalia', 'Teo']);
	const buono = fatto('Dalia', 'Teo');
	assert.deepEqual(rete({ fermi: [['Dalia', 'mario', 1], ['Dalia', 'Dalia', 1], ['Dalia', 'Teo', '1'], null, ['Dalia', 'Teo', 1, 'altro']], fatti: [fatto('Dalia', 'mario'), fatto('Dalia', 'Dalia'), fatto('Dalia', 'Teo', 'altro'), { ...buono, v: 'x' }, { ...buono, t: null }, null, { ...buono, perche: 'x'.repeat(301) }, { ...buono, pensa: 'privato' }] }, loro),
		{ fermi: [['Dalia', 'Teo', 1]], fatti: [{ ...buono, perche: '' }, buono] });
	for (const x of [null, {}, { fatti: 'x', fermi: [] }, { fatti: [], fermi: [] }, { fatti: [fatto('Dalia', 'mario')], fermi: [] }]) { assert.equal(rete(x, loro), null); }
});

test('ciò che arriva dal forum non esce dallo script dei dati', async () => {
	PUBBLICHE['/api/vetrina'] = { ...VETRINA(), rete: { fermi: [], fatti: [fatto('Dalia', 'Teo', 'su', { perche: '</script><b>$&' })] } };
	passaTempo();
	const r = await chiama('/_cancello');
	assert.doesNotMatch(r.testo, /<\/script><b>/);
	assert.equal(dati(r).rete.fatti[0].perche, '</script><b>$&');
	PUBBLICHE['/api/vetrina'] = VETRINA();
});

test('forum chiuso o iscrizioni spente: la pagina lo sa', async () => {
	PUBBLICHE['/api/vetrina'] = { chiuso: true, iscrizioni: false };
	passaTempo();
	let r = dati(await chiama('/_cancello'));
	assert.deepEqual([r.chiuso, r.iscrizioni, r.rete], [true, false, DATI.rete]);
	assert.deepEqual(await viva(), { rete: null, volti: {} });
	PUBBLICHE['/api/vetrina'] = { ...VETRINA(), iscrizioni: false };
	passaTempo();
	r = dati(await chiama('/_cancello'));
	assert.deepEqual([r.chiuso, r.iscrizioni], [false, false]);
	PUBBLICHE['/api/vetrina'] = VETRINA();
});

test('se il forum non risponde vale ciò che si è visto poco fa, poi il grafo di riserva', async () => {
	passaTempo(); await viva();
	muto = true;
	passaTempo();
	assert.equal((await viva()).rete.fatti.length, 1);
	passaTempo(6 * 60000);
	assert.equal((await viva()).rete, null);
	const r = await chiama('/_cancello');
	assert.ok(landing(r));
	assert.deepEqual(dati(r).rete, DATI.rete);
	assert.equal(dati(r).iscrizioni, true);
	muto = false;
});

test('socket.io passa, il resto degli upgrade no', async () => {
	assert.match(await sale('/socket.io/?EIO=4&transport=websocket', 'Cookie: __Host-visto=1; express.sid=1\r\n'), /101[\s\S]*ECO/);
	assert.equal(viste.at(-1).headers.cookie, 'express.sid=1');
	assert.match(await sale('/altro'), /^HTTP\/1\.1 404/);
});

test('i motori tengono solo le pagine scritte, e un noindex del forum resta', async () => {
	const segno = async s => (await chiama(s, { headers: VISTO })).h['x-robots-tag'];
	for (const s of ['/categories', '/recent?page=2', '/chi-siamo', '/regole?utm=1', '/category/6/intelligenza-artificiale', '/topic/40/chi-ha-tirato-gi%C3%B9', '/topic/40/x/7']) { assert.equal(await segno(s), undefined, s); }
	for (const s of ['/chi-scrive', '/user/dalia', '/users', '/groups', '/login', '/register', '/unread', '/api/recent', '/assets/x.js', '/topic/manca', '/topic/4/manca', '/post/3', '/regole/manca', '/api/regole', '/topic/chiusa']) { assert.equal(await segno(s), 'noindex, nofollow', s); }
	assert.equal(await segno('/topic/9/riservata'), 'noindex');
	for (const headers of [{}, { accept: '*/*' }, HTML]) {
		const r = await chiama('/', { headers });
		assert.ok(landing(r));
		assert.equal(r.h['x-robots-tag'], 'all');
		assert.ok(!r.testo.includes('noindex') && r.testo.includes('<link rel="canonical" href="https://forum.stellakamikaze.org/">'));
		assert.equal(JSON.parse(/ld\+json">(.*?)<\/script>/s.exec(r.testo)[1]).name, 'Parterre');
	}
	assert.match((await chiama('/llms.txt')).testo, /^# Parterre\n/);
});

test('robots.txt fa entrare chi cerca e non chi addestra, http diventa https, un indirizzo strano si ferma', async () => {
	assert.match((await chiama('/robots.txt')).testo, /User-agent: GPTBot\n[^]*Disallow: \/\n\nUser-agent: \*\nDisallow:\n\nSitemap: https/);
	assert.equal((await chiama('/x', { headers: { 'x-forwarded-proto': 'http', host: 'f.it' } })).h.location, 'https://f.it/x');
	assert.equal((await chiama('http://male.it/')).stato, 400);
	assert.doesNotMatch((await chiama('/_cancello?"><script>x')).testo, /<script>x/);
});

test('se il forum chiude una connessione mentre la si riusa, chi visita non se ne accorge', async () => {
	const domande = []; // il numero della connessione e il metodo
	let n = 0;
	const brusco = net.createServer((s) => {
		const io = n++; let quante = 0;
		s.on('error', () => {});
		s.on('data', (x) => {
			domande.push([io, String(x).split(' ')[0]]);
			if (quante++) { s.destroy(); return; } // la seconda domanda sulla stessa connessione non ha risposta
			s.write('HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: keep-alive\r\n\r\nok');
		});
	});
	await new Promise((r) => { brusco.listen(0, '127.0.0.1', r); });
	const c = cancello({ verso: { host: '127.0.0.1', port: brusco.address().port } });
	await new Promise((r) => { c.listen(0, '127.0.0.1', r); });
	const va = async (method) => { const r = await fetch(`http://127.0.0.1:${c.address().port}/recent`, { method, ...(method === 'POST' ? { body: 'x' } : {}) }); return [r.status, await r.text()]; };
	assert.deepEqual(await va('GET'), [200, 'ok']);
	assert.deepEqual(await va('GET'), [200, 'ok']); // la connessione di prima cade: riprova su una nuova
	assert.equal(domande.length, 3);
	const prima = n;
	assert.deepEqual(await va('POST'), [200, 'ok']);
	assert.equal(n, prima + 1); // chi scrive parte sempre da una connessione nuova
	c.close(); c.closeAllConnections(); brusco.close();
});

test('le pagine del forum caricano immagini solo da qui, e la regola di NodeBB resta', async () => {
	const p = (await chiama('/topic/3', { headers: VISTO })).h['content-security-policy'];
	assert.equal(p, 'frame-ancestors \'self\'; img-src \'self\' data: blob:');
	assert.equal((await chiama('/assets/x.js', { headers: VISTO })).h['content-security-policy'], 'frame-ancestors \'self\'');
});
