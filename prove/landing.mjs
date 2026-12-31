// La landing com'è in linea: il cancello vero davanti a un forum finto, percorsa come chi visita a 1440x900 e 390x844 (altre misure: LARGO=1440x788 STRETTO=390x664).
//   ANTEPRIMA=127.0.0.1:8843 command node prove/landing.mjs CARTELLA    la lascia accesa a quell'indirizzo, per guardarla da un altro computer o dal telefono sulla rete privata. Il modulo è finto
//   LENTO=1 command node prove/landing.mjs CARTELLA    solo le misure su un telefono lento: peso, tempo prima di vedere la pagina, fluidità scena per scena
//   command node prove/landing.mjs CARTELLA        un minuto e mezzo. Una cattura per passo e, in testi.txt, solo ciò che si vede. PACCHETTI=cartella/ dice dove sta playwright
// Clic, il gioco della seconda scena, "Ehi" quattro volte, il grafo con un cambiamento che arriva mentre lo si guarda, poi il modulo: vuoto, nome già preso, password debole, controllo di Cloudflare fallito, riuscito. Poi iscrizioni spente, forum chiuso, chi è già iscritto, senza JavaScript. A 1440 trova un silenzio al secondo tentativo, a 390 sbaglia quattro volte.
// I cartelli delle prime tre scene: uno scatto quando escono davvero (NOME-cartello-…), e tutti in fila a 360x640, 390x844 e 1440x900 (cartelli-MISURA.png), con quante righe hanno e quanto schermo prendono. SOLO=cartelli fa solo questi, dieci secondi.
// SOLO=aperture, mezzo minuto: dieci ricariche di fila con dieci frasi d'apertura, le otto conversazioni nella prima scena e l'istruzione che nasce in mezzo e sale in cima, a sette misure. Nelle altre prove l'apertura è sempre la prima.
// SOLO=uscite, venti secondi: la pagina finale a sette misure (uscite-MISURA.png), con le tre strade tutte sullo schermo da computer, i clic che portano dove dicono e ciò che si conta. Con stati(), che la guarda da iscritto, a forum chiuso, a iscrizioni chiuse e senza JavaScript.
// LARGO=no o STRETTO=no saltano quel lato.
// Turnstile qui è finto.
import { createRequire } from 'node:module';
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { createServer, request as httpRequest } from 'node:http';
import { homedir, loadavg } from 'node:os';
import { join } from 'node:path';

const pacchetti = process.env.PACCHETTI || `${process.cwd()}/`;
const { chromium } = createRequire(pacchetti)('playwright');
const cartella = process.argv[2]; mkdirSync(cartella, { recursive: true });
const casa = `${homedir()}/Library/Caches/ms-playwright`;
const ultimo = readdirSync(casa).filter(x => x.startsWith('chromium_headless_shell')).sort().at(-1);
const browser = await chromium.launch({ executablePath: `${casa}/${ultimo}/chrome-headless-shell-mac-arm64/chrome-headless-shell` });
// Le misure di fluidità chiedono la scheda grafica: Chrome vero, senza finestra. Su un computer senza schermo anche una pagina vuota si ferma a 17 fotogrammi al secondo: il limite si toglie, e il numero dice quanti ne reggerebbe. Sopra 60 va bene.
const conScheda = process.env.LENTO ? await chromium.launch({ channel: 'chrome', args: ['--enable-gpu', '--use-angle=metal', '--ignore-gpu-blocklist', '--disable-gpu-vsync', '--disable-frame-rate-limit'] }) : browser;
const radice = new URL('..', import.meta.url).pathname;
const { cancello } = createRequire(import.meta.url)('../server/cancello/cancello.js');
const DATI = JSON.parse(readFileSync(`${radice}server/cancello/landing/dati.json`, 'utf8'));

// ---------- il forum finto ----------
const NUOVO = { a: 'Dalia', b: 'Appena Nata', t: Math.floor(Date.now() / 1000), v: 1, che: 'su', perche: 'ha scritto la prima cosa sensata della giornata' };
// Quello che NodeBB risponde alla landing, uno per ogni percorso. "stato" cambia durante la prova, "iscritti" tiene chi è entrato: il biscotto dice chi è. "avanti" sposta l'orologio del cancello.
async function finto() {
	const stato = { iscrizioni: true, chiuso: false, fatti: DATI.rete.fatti }; const iscritti = new Map(); const arrivate = [];
	const forum = createServer((q, r) => {
		let corpo = ''; q.on('data', (x) => { corpo += x; });
		q.on('end', () => {
			const json = (x, codice = 200, altre = {}) => { r.writeHead(codice, { 'content-type': 'application/json', ...altre }); r.end(q.method === 'HEAD' ? '' : JSON.stringify(x)); };
			const chi = /sid=(\w+)/.exec(q.headers.cookie || '')?.[1]; const io = iscritti.get(chi) || {}; const m = new URLSearchParams(corpo); const [strada] = q.url.split('?');
			if (q.method === 'POST') { arrivate.push([strada, Object.fromEntries(m), q.headers['x-csrf-token']]); }
			if (strada === '/api/personaggi') { return json({ persone: [...DATI.tutti, 'Appena Nata'].map(username => ({ username, picture: '/assets/uploads/profile/nata.jpg' })) }); }
			if (strada === '/api/vetrina') { return json({ ...(stato.chiuso ? { chiuso: true } : { rete: { fermi: DATI.rete.fermi, fatti: stato.fatti } }), iscrizioni: stato.iscrizioni }); }
			if (strada === '/api/config') { return json({ csrf_token: 'gettone', loggedIn: Boolean(io.dentro), 'spam-be-gone': { cfturnstile: { key: 'finta' } } }); }
			if (strada === '/api/v3/users/bySlug/gia-preso') { return json({}); }
			if (strada.startsWith('/api/v3/')) { return json({}, 404); }
			if (strada === '/register' && q.method === 'POST') {
				if (m.get('cf-turnstile-response') !== 'timbro buono') { r.writeHead(400); return r.end('[[spam-be-gone:captcha-not-verified]]'); }
				if (m.get('password') === 'passwordpassword') { r.writeHead(400); return r.end('[[user:weak-password]]'); }
				const nuovo = `s${iscritti.size}`; iscritti.set(nuovo, { nome: m.get('username') }); return json({ next: '/register/complete' }, 200, { 'set-cookie': `sid=${nuovo}; Path=/` });
			}
			if (strada === '/register/complete') {
				if (m.get('email')?.endsWith('@vietata.it')) { io.errori = ['[[error:invalid-email]]']; } else if (m.get('patto-eta') === 'on' && m.get('patto-ia') === 'on') { io.dentro = true; io.errori = []; }
				r.writeHead(302, { location: io.dentro ? '/' : '/register/complete' }); return r.end();
			}
			if (strada === '/api/register/complete') { return json({ errors: io.errori }); }
			if (strada === '/js/sk.js') { r.writeHead(200, { 'content-type': 'text/javascript' }); return r.end('window.contata = true;'); }
			if (strada.endsWith('.jpg') || strada.endsWith('.png')) { r.writeHead(200, { 'content-type': 'image/jpeg' }); return r.end(readFileSync(`${radice}server/cancello/landing/volti/dalia.jpg`)); }
			if (strada.endsWith('.woff2')) { const f = strada.split('/').at(-1); try { const b = readFileSync(`${radice}server/modulo/static/font/${f}`); r.writeHead(200, { 'content-type': 'font/woff2' }); return r.end(b); } catch { r.writeHead(404); return r.end(); } }
			r.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); r.end(`<title>forum</title><h1>Il forum</h1>${io.dentro ? io.nome : 'nessuno'}`);
		});
	});
	await new Promise((ok) => { forum.listen(0, '127.0.0.1', ok); });
	const f = { stato, iscritti, arrivate, avanti: 0 }; const porta = cancello({ verso: { host: '127.0.0.1', port: forum.address().port }, ora: () => Date.now() + f.avanti });
	await new Promise((ok) => { porta.listen(0, '127.0.0.1', ok); });
	f.casa = `http://localhost:${porta.address().port}`; // localhost, perché il cookie della landing vuole un indirizzo sicuro
	f.chiudi = () => { for (const s of [porta, forum]) { s.close(); s.closeAllConnections(); } };
	return f;
}
// Turnstile finto: dà il codice che si vuole. Da nessun'altra parte la pagina deve prendere qualcosa.
async function apre(casa, { apertura = 0, ...opzioni }) {
	const c = await conScheda.newContext({ deviceScaleFactor: 1, locale: 'it-IT', ...opzioni }); const chieste = [];
	if (apertura !== null) { await c.addInitScript((k) => { try { if (sessionStorage.getItem('apertura') === null) { sessionStorage.setItem('apertura', k); } } catch { /* la pagina vuota non ha memoria */ } }, apertura); }
	await c.route(u => !u.href.startsWith(casa), (via) => {
		chieste.push(via.request().url());
		return via.request().url().startsWith('https://challenges.cloudflare.com/turnstile/') ? via.fulfill({ contentType: 'text/javascript', body: `window.turnstile = { render: (dove, o) => { document.querySelector(dove).dataset.azione = o.action; return 1; }, getResponse: () => 'timbro buono', reset: () => {} };` }) : via.abort();
	});
	const p = await c.newPage(); p.chieste = chieste; p.errori = [];
	p.on('pageerror', e => p.errori.push(e.message)); p.on('console', m => m.type() === 'error' && !/status of (400|404)/.test(m.text()) && p.errori.push(m.text())); p.on('response', r => r.status() === 404 && !r.url().includes('/api/v3/') && p.errori.push(`404 ${r.url()}`));
	return p;
}

// I cartelli usciti finora, in ordine, e l'attesa che non ce ne sia uno su e che l'istruzione sia andata in cima.
const usciti = p => p.evaluate(() => window.usciti);
const libero = p => p.waitForFunction(() => document.querySelector('.scena').dataset.passo && !document.querySelector('.cartello.su, .annuncio'), null, { timeout: 16000, polling: 50 }).then(() => p.waitForTimeout(150));
const segna = p => p.addInitScript(() => { window.usciti = []; document.addEventListener('readystatechange', () => { const c = document.querySelector('.cartello'); if (c && !window.guardo) { window.guardo = new MutationObserver(() => { if (c.innerText.trim()) { window.usciti.push([...c.querySelectorAll('b')].map(b => b.textContent).join(' ')); } }); window.guardo.observe(c, { childList: true }); } }); });

// Dentro la pagina: i testi visibili e quelli che escono dal loro spazio o finiscono sotto il pavimento.
const guarda = () => {
	const vede = (e) => { let o = 1; for (let x = e; x && x.nodeType === 1; x = x.parentElement) { o *= Number(getComputedStyle(x).opacity); } return o; };
	const largoTesto = (e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().width; }; // l'onda del pulsante esce apposta
	const scena = document.querySelector('.scena'); const inScena = scena.getBoundingClientRect().bottom > innerHeight * .5;
	if (inScena && document.querySelector('.cartello.su')) { return { passo: Number(scena.dataset.passo), testi: [document.querySelector('.cartello').innerText], guai: [], rotte: 0, largo: document.documentElement.scrollWidth > innerWidth }; }
	const terra = document.querySelector('.terra').getBoundingClientRect(); const testi = []; const guai = [];
	const vista = document.querySelector('.vista').getBoundingClientRect();
	for (const e of document.querySelectorAll(inScena ? '.scena :is(p, h1, h2, small, button, .quando span)' : ':is(.uscite, .entra, .fondo) :is(h2, h3, b, span, a, label, p, button, input)')) {
		const t = (e.textContent || e.placeholder || '').trim(); const r = e.getBoundingClientRect(); const o = vede(e);
		if (!t || !r.width || e.matches('.letto') || o < .3 || r.bottom < 0 || r.top > innerHeight) { continue; }
		const post = e.closest('.post');
		if (post && !post.classList.contains('ora')) { continue; } // i messaggi già passati, attenuati
		testi.push(t);
		if (r.left < -1 || r.right > innerWidth + 1 || (e.matches('.tu') ? largoTesto(e) > e.clientWidth : e.scrollWidth > e.clientWidth + 2 && !e.matches('.dove, .nodo h2, .testa h2'))) { guai.push(`fuori di lato: ${t.slice(0, 40)}`); }
		if (inScena && !e.closest('.tu') && terra.top < innerHeight - 5 && r.bottom > terra.top + 1) { guai.push(`sotto il pavimento: ${t.slice(0, 40)}`); }
		if (inScena && r.top < -1) { guai.push(`sopra il bordo: ${t.slice(0, 40)}`); }
		if (post && r.top < vista.top - 1) { guai.push(`coperto dal titolo: ${t.slice(0, 40)}`); }
		if (e.closest('.cella') && (r.bottom > e.closest('.cella').getBoundingClientRect().bottom || r.top < e.closest('.cella').getBoundingClientRect().top)) { guai.push(`esce dalla scheda: ${t.slice(0, 40)}`); }
	}
	const sopra = [...document.querySelectorAll('.faccia, .muro img')].filter(i => vede(i) > .5).map(i => i.getBoundingClientRect());
	for (const e of document.querySelectorAll(scena.dataset.passo < 2 ? '.regola' : '.regola.si:not(:empty), .voce.si, .sotto.si h1, .tu')) { const r = e.getBoundingClientRect(); if (inScena && sopra.some(i => i.left < r.right && i.right > r.left && i.top < r.bottom - 2 && i.bottom > r.top + 2)) { guai.push(`un avatar tocca: ${e.textContent.slice(0, 40)}`); } }
	if (scena.dataset.passo < 2 && !document.querySelector('.zitti')) { const f = [...document.querySelectorAll('.faccia')].filter(i => vede(i) > .5).map(i => i.getBoundingClientRect()); for (const e of [...document.querySelectorAll('.nodo.vivo :is(.nome, .detta)')].filter(e => vede(e) > .5)) { const r = e.getBoundingClientRect(); if (f.some(i => i.left < r.right && i.right > r.left && i.top < r.bottom - 3 && i.bottom > r.top + 3)) { guai.push(`una faccia copre: ${e.textContent.slice(0, 40)}`); } if (r.bottom > innerHeight) { guai.push('una conversazione esce in basso'); } } }
	if (scena.dataset.passo === '0' && document.querySelector('.nodo.capo').getBoundingClientRect().bottom > document.querySelector('.tu').getBoundingClientRect().top) { guai.push('la conversazione tocca il pulsante'); }
	if (document.querySelector('#sola.si') && document.querySelector('#sola').getBoundingClientRect().bottom > document.querySelector('.cella').getBoundingClientRect().top - 6) { guai.push('il titolo tocca le altre conversazioni'); }
	if (scena.matches('.rete:not(.domanda)')) {
		const h = document.querySelector('.grafo h2').getBoundingClientRect(); const q = document.querySelector('.fatto').getBoundingClientRect(); const l = document.querySelector('.legenda').getBoundingClientRect(); const g = [...document.querySelectorAll('.pianta img')].map(i => i.getBoundingClientRect());
		if (g.some(i => [h, q, l].some(r => i.left < r.right && i.right > r.left && i.top < r.bottom - 2 && i.bottom > r.top + 2))) { guai.push('un agente del grafo tocca i testi'); }
		if (g.some(i => i.left < 0 || i.right > innerWidth || i.bottom > terra.top)) { guai.push('un agente del grafo esce'); }
		if (q.bottom > terra.top) { guai.push('la scheda del rapporto esce'); }
	}
	// Dalla platea in poi c'è sempre scritto che si scorre, intero e staccato dal pulsante, anche quando il pulsante si allarga per dirlo lui.
	if (inScena && scena.dataset.passo > 2) { const e = document.querySelector('.scorri'); const r = e.getBoundingClientRect(); const t = document.querySelector('.tu').getBoundingClientRect(); if (scena.matches('.consiglia') ? !document.querySelector('.tu').textContent.includes('Scorri') : vede(e) < .9 || largoTesto(e) > innerWidth || r.bottom > innerHeight || r.top < t.bottom) { guai.push('non si legge che bisogna scorrere'); } }
	const f = document.querySelector('.scambio > div'); if (scena.dataset.passo === '2' && [...f.querySelectorAll('.riga')].some(r => r.offsetTop + r.offsetHeight > f.offsetTop + f.offsetHeight + 1)) { guai.push('l\'ultimo messaggio è tagliato'); } if (scena.dataset.passo === '2' && [f, document.querySelector('.muro')].some((e, i, [a, b]) => { const r = e.getBoundingClientRect(); const t = (i ? document.querySelector('.tu') : b).getBoundingClientRect(); return r.left < t.right && r.right > t.left && r.top < t.bottom && r.bottom > t.top; })) { guai.push('messaggi, muro e pulsante si toccano'); }
	return { passo: Number(scena.dataset.passo), testi, guai, rotte: [...document.images].filter(i => !i.complete || !i.naturalWidth).length, largo: document.documentElement.scrollWidth > innerWidth };
};

// Tutti i cartelli in fila, a una misura: si leggono con uno sguardo, cioè al massimo quattro righe e metà schermo, e non ne escono. Si guardano fermi, a movimento finito.
async function manifesti(viewport) {
	const f = await finto(); const p = await apre(f.casa, { viewport }); await p.emulateMedia({ reducedMotion: 'reduce' }); await p.goto(`${f.casa}/_cancello`); await p.evaluate(() => document.fonts.ready); const nome = `${viewport.width}x${viewport.height}`; let male = 0; const foto = []; const detti = [];
	const nomi = [...new Set(DATI.campo.flatMap(x => x[1].map(y => y[0])))].sort((a, b) => b.length - a.length); const lungo = nomi[0];
	const inizi = await p.evaluate(campo => campo.flatMap(x => [0, 1, 2, 3].flatMap(k => comincia(x, k))).map(([t]) => t), DATI.campo);
	const lista = [...[...new Set(inizi)].map(t => [t]), ['Non ti hanno sentito.'], ['Infilati in un silenzio.', 'tu'], [`${lungo} stava parlando.`], [`${lungo} non ti ha sentito.`], [`${nomi.at(-1)} ha continuato a parlare.`], ['Stanno ancora parlando.'], ['Silenzio.'], [`Poi ${lungo} ha risposto.`], ['Non a te.', 'tu'], ['Non si sono fermati.'], ['Fatti sentire.', 'tu'], ['Nessuno ti ha risposto.'], [`${lungo} continua a scrivere.`], ['Parlano ancora fra loro.'], ['Non ti ascolta nessuno.']];
	for (const [testo, di] of lista) {
		const [righe, alto, fuori] = await p.evaluate(([testo, di]) => { cartelli([[testo, di, 9e6]]); const b = document.querySelector('.cartello b'); const r = b.getBoundingClientRect(); const s = document.createRange(); s.selectNodeContents(b); const t = [...s.getClientRects()]; return [new Set(t.map(x => Math.round(x.top))).size, r.height / innerHeight, t.some(x => x.left < 0 || x.right > innerWidth || x.top < 0 || x.bottom > innerHeight)]; }, [testo, di]);
		detti.push(`${testo} ${righe} righe, ${Math.round(alto * 100)}%`); if (fuori || righe > 4 || alto > .5) { male++; console.log(`${nome} cartello "${testo}": ${righe} righe, alto ${alto.toFixed(2)}${fuori ? ', esce' : ''}`); }
		foto.push((await p.screenshot({ type: 'jpeg', quality: 70 })).toString('base64'));
	}
	const w = viewport.width > 800 ? 360 : 180; const q = await browser.newPage({ viewport: { width: 1500, height: 400 } }); await q.setContent(`<body style="margin:8px;background:#777;display:flex;flex-wrap:wrap;gap:8px">${foto.map(x => `<img width=${w} src="data:image/jpeg;base64,${x}">`).join('')}`); await q.screenshot({ path: join(cartella, `cartelli-${nome}.png`), fullPage: true }); await q.close();
	console.log(`${nome}: ${lista.length} cartelli, ${male} guai · ${detti.join(' · ')}`); await p.context().close(); f.chiudi(); guaiInTutto += male;
}

// L'istruzione di ognuna delle prime tre scene: in mezzo allo schermo col gioco fermo, poi in cima. Chi preme il pulsante mentre è in mezzo sta già giocando.
async function annunci(viewport) {
	const f = await finto(); const nome = `${viewport.width}x${viewport.height}`; let male = 0; const deve = (che, si) => { if (!si) { male++; console.log(`${nome} istruzione: ${che}`); } };
	const una = async (n) => {
		const p = await apre(f.casa, { viewport }); await p.goto(`${f.casa}/_cancello`); await p.evaluate(() => document.fonts.ready); if (n) { await p.evaluate(k => scrollTo(0, Math.ceil(k * alto())), n); }
		const arriva = async () => { await p.waitForFunction(n => document.querySelector('.scena').dataset.passo === String(n), n); while (!await p.$('.annuncio')) { await p.evaluate(() => oltre()); await p.waitForTimeout(60); } };
		const dove = () => p.evaluate(() => { const e = document.querySelector('.regola'); const r = e.getBoundingClientRect(); const s = document.createRange(); s.selectNodeContents(e); const t = s.getBoundingClientRect(); return { su: r.top, giu: r.bottom, mezzo: (r.top + r.bottom) / 2, dentro: t.left >= 0 && t.right <= innerWidth && t.top >= r.top - 1 && t.bottom <= r.bottom + 1, fermo: buio, copre: [document.querySelector('.tu')].some(x => getComputedStyle(x).opacity > 0 && x.getBoundingClientRect().top < r.bottom), onda: getComputedStyle(document.querySelector('.tu'), '::after').animationPlayState }; });
		await arriva(); const da = Date.now(); await p.waitForTimeout(600); const a = await dove(); await p.screenshot({ path: join(cartella, `annuncio-${nome}-${n}a.png`) });
		deve(`scena ${n}: non sta in mezzo (${Math.round(a.mezzo)} su ${viewport.height})`, Math.abs(a.mezzo - viewport.height / 2) < 3); deve(`scena ${n}: il testo esce`, a.dentro); deve(`scena ${n}: il gioco non è fermo`, a.fermo); deve(`scena ${n}: il pulsante non chiama`, n === 1 || a.onda === 'running'); deve(`scena ${n}: copre il pulsante`, !a.copre);
		await p.waitForFunction(() => !document.querySelector('.annuncio'), null, { timeout: 6000, polling: 30 }); const durata = Date.now() - da; await p.waitForTimeout(120); const b = await dove(); await p.screenshot({ path: join(cartella, `annuncio-${nome}-${n}b.png`) }); deve(`scena ${n}: salta in cima invece di salire (${Math.round(b.su)})`, b.su > 2 && b.mezzo < a.mezzo);
		await p.waitForTimeout(1100); const c = await dove(); await p.screenshot({ path: join(cartella, `annuncio-${nome}-${n}c.png`) }); deve(`scena ${n}: non arriva in cima (${c.su})`, Math.abs(c.su) < 1 && c.dentro && !c.fermo); deve(`scena ${n}: resta in mezzo ${durata} ms`, durata > 1500 && durata < 4000);
		if (n !== 1) { // si torna qui e si preme mentre l'istruzione è in mezzo
			await p.evaluate(() => scrollTo(0, Math.ceil(5 * alto()))); await p.waitForTimeout(300); await p.evaluate(k => scrollTo(0, Math.ceil(k * alto())), n); await arriva(); const r = await p.locator('.tu').boundingBox(); await p.mouse.click(r.x + r.width / 2, r.y + r.height * .8);
			const ok = await p.waitForFunction(n => (n ? document.querySelector('.tu').textContent === 'Ehi!' : document.querySelector('.nodo.capo.vivo.mio')), n, { timeout: 2500, polling: 30 }).catch(() => false); deve(`scena ${n}: il clic durante l'istruzione va perso`, ok); await p.screenshot({ path: join(cartella, `annuncio-${nome}-${n}d.png`) });
		}
		p.errori.forEach(e => deve(e)); await p.context().close();
	};
	await Promise.all([una(0), una(1), una(2)]); console.log(`${nome}: istruzione in mezzo e poi in cima, ${male} guai`); f.chiudi(); guaiInTutto += male;
}

// Dieci ricariche di fila, dalla prima visita: la frase e la conversazione cambiano ogni volta, e quella che si vede è quella annunciata.
async function ricariche() {
	const f = await finto(); const p = await apre(f.casa, { viewport: { width: 1440, height: 900 }, apertura: null }); let male = 0; const viste = [];
	for (let k = 0; k < 10; k++) {
		await (k ? p.reload() : p.goto(f.casa)); await p.waitForSelector('.cartello.su b'); const inizio = await p.evaluate(() => comincia(D.campo[0], forma).map(([t]) => t)); const primo = await p.textContent('.cartello b'); viste.push(inizio.join(' '));
		while (!await p.evaluate(() => !buio)) { await p.evaluate(() => oltre()); await p.waitForTimeout(60); } await p.waitForSelector('.nodo.capo.vivo'); const [titolo, atteso] = await p.evaluate(() => [document.querySelector('.nodo.capo h2').textContent, D.campo[0][0]]);
		if (primo !== inizio[0] || titolo !== atteso) { male++; console.log(`ricarica ${k + 1}: si legge "${primo}", si vede "${titolo}"`); } if (k && viste[k] === viste[k - 1]) { male++; console.log(`ricarica ${k + 1}: la frase è la stessa`); }
	}
	if (new Set(viste).size !== viste.length) { male++; console.log('una frase torna entro dieci ricariche'); } male += p.errori.length; console.log(`ricariche, ${male} guai:\n  ${viste.join('\n  ')}`); await p.context().close(); f.chiudi(); guaiInTutto += male;
}

// Le otto conversazioni nella prima scena, dove la scheda è più grande: ogni battuta intera, senza toccare pulsante, istruzione e facce. A movimento ridotto le battute compaiono intere.
async function conversazioni(viewport) {
	const f = await finto(); const nome = `${viewport.width}x${viewport.height}`; let male = 0; let battute = 0; let stretta = 1e4;
	await Promise.all(DATI.campo.map(async ([titolo, dette], k) => {
		const p = await apre(f.casa, { viewport, apertura: k, reducedMotion: 'reduce' }); await p.goto(`${f.casa}/_cancello`); await p.waitForSelector('.cartello.su b'); await p.evaluate(() => document.fonts.ready); while (await p.evaluate(() => buio)) { await p.evaluate(() => oltre()); await p.waitForTimeout(60); }
		for (const [i, [, testo]] of dette.entries()) {
			const c = await p.waitForFunction(t => document.querySelector('.nodo.capo.vivo .detta')?.textContent === t, testo, { timeout: 12000, polling: 40 }).catch(() => null); if (!c) { male++; console.log(`${nome} "${titolo}": non arriva la battuta ${i + 1}`); break; }
			await p.waitForTimeout(500); const { guai } = await p.evaluate(guarda); battute++; stretta = Math.min(stretta, await p.evaluate(() => document.querySelector('.tu').getBoundingClientRect().top - document.querySelector('.nodo.capo').getBoundingClientRect().bottom));
			guai.forEach((g) => { male++; console.log(`${nome} "${titolo}", battuta ${i + 1}: ${g}`); }); await p.screenshot({ path: join(cartella, `campo-${nome}-${k}${i}.png`) });
		}
		male += p.errori.length; await p.context().close();
	}));
	const attese = DATI.campo.reduce((n, x) => n + x[1].length, 0); if (battute !== attese) { male++; } console.log(`${nome}: ${battute} battute su ${attese} nella prima scena, almeno ${Math.round(stretta)}px dal pulsante, ${male} guai`); f.chiudi(); guaiInTutto += male;
}

// La prima scena: due cartelli, poi un clic sul pulsante. Le parole arrivano dentro la conversazione, vengono spinte via, un cartello lo dice, e si passa alla seconda. Lì un varco giallo si apre da solo.
async function primo(p, nome) {
	let male = 0; const deve = (che, si) => { if (!si) { male++; console.log(`${nome} primo clic: ${che}`); } };
	await libero(p); await p.click('.tu'); await p.waitForTimeout(900); await p.screenshot({ path: join(cartella, `${nome}-00-clic.png`) });
	deve('le parole non arrivano nella conversazione', await p.evaluate(() => document.querySelector('.nodo.capo.mio .varco p')?.textContent) === 'Posso dire una cosa?');
	await p.waitForFunction(() => document.querySelector('.cartello.su'), null, { timeout: 4000 }); await p.waitForTimeout(700); await p.screenshot({ path: join(cartella, `${nome}-00-cartello.png`) });
	await p.waitForFunction(() => document.querySelector('.scena').dataset.passo === '1', null, { timeout: 5000 }); await p.waitForTimeout(150); deve('fra la prima e la seconda scena si vede il gioco', await p.$('.cartello.su')); await p.waitForTimeout(500); await p.screenshot({ path: join(cartella, `${nome}-01-cartello.png`) });
	const v = await usciti(p); deve(`cartelli: ${v}`, v.length === 4 && v[2] === 'Non ti hanno sentito.' && v[3] === 'Infilati in un silenzio.'); await libero(p); deve('le parole restano lì', !await p.$('.nodo.mio'));
	const da = Date.now(); await p.waitForSelector('.nodo.silenzio', { timeout: 6000 }).catch(() => deve('non si apre nessun varco')); console.log(`${nome}: il primo varco ${Date.now() - da} ms dopo il cartello`); await p.waitForTimeout(700); await p.screenshot({ path: join(cartella, `${nome}-01-varco.png`) });
	return male;
}

// La seconda scena: un clic sulla conversazione che parla, oppure su quella che tace. Torna con i cartelli usciti.
async function gioca(p, nome, silenzio) {
	const gia = (await usciti(p)).length; let k = 0;
	const premi = async (s) => {
		await libero(p); const quanti = (await usciti(p)).length; const r = await p.waitForFunction(x => { if (occupato) { return null; } const e = document.querySelector(x); if (!e) { return null; } const b = e.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }, s, { timeout: 20000, polling: 50 }).then(x => x.jsonValue()); await p.mouse.move(...r); await p.mouse.click(...r); await p.waitForTimeout(550); k++;
		await p.screenshot({ path: join(cartella, `${nome}-01-prova${k}.png`) }); await p.waitForFunction(n => window.usciti.length > n, quanti, { timeout: 5000, polling: 50 }); await p.waitForTimeout(600); await p.screenshot({ path: join(cartella, `${nome}-01-prova${k}-cartello.png`) });
	};
	await premi('.nodo.vivo:not(.silenzio)'); if (silenzio) { await premi('.nodo.silenzio'); await libero(p); await p.waitForTimeout(1200); await p.screenshot({ path: join(cartella, `${nome}-01-risposta.png`) }); } else { for (let i = 0; i < 3; i++) { await premi('.nodo.vivo:not(.silenzio)'); } }
	await p.waitForFunction(() => document.querySelector('.scena').dataset.passo === '2', null, { timeout: 9000, polling: 50 });
	const dette = (await usciti(p)).slice(gia).filter(x => !/fermati|Fatti/.test(x)); console.log(`${nome}: ${dette.join(' / ')}`); return dette;
}

// La terza scena: si grida quattro volte, il pulsante cresce, nessuno risponde e si scende nel parterre. La seconda volta il cartello si salta con un tocco.
async function urla(p, nome) {
	const dette = []; const stato = () => p.evaluate(() => [document.querySelector('.tu').textContent, document.querySelector('.tu').offsetWidth, document.querySelector('.regola').textContent]); let male = 0;
	await libero(p); const prima = await stato(); const gia = (await usciti(p)).length;
	for (let k = 1; k <= 4; k++) {
		const r = await p.locator('.tu').boundingBox(); await p.mouse.click(r.x + r.width / 2, r.y + r.height / 2); await p.waitForTimeout(330); await p.screenshot({ path: join(cartella, `${nome}-02-ehi${k}.png`) }); await p.waitForTimeout(300); dette.push(await stato()); const v = await p.evaluate(guarda); v.guai.forEach(g => console.log(`${nome} grido ${k}: ${g}`)); male += v.guai.length;
		await p.waitForFunction(n => window.usciti.length >= n, gia + k, { timeout: 4000, polling: 50 }); if (k === 2) { await p.mouse.click(40, 200); await p.waitForTimeout(250); if (await p.$('.cartello.su')) { male++; console.log(`${nome}: un tocco non salta il cartello`); } }
		if (k < 4) { await libero(p); }
	}
	await p.waitForFunction(() => document.querySelector('.scena').dataset.passo === '3', null, { timeout: 6000 }); const v = (await usciti(p)).slice(gia);
	console.log(`${nome}: ${[prima, ...dette].map(d => `${d[0]} (${d[1]}px) ${d[2]}`).join(' / ')} · cartelli: ${v.join(' / ')}`);
	return male + (v.length === 4 && dette[3][0] === 'Ehi!!!' && dette[3][1] > prima[1] ? 0 : 1);
}

// Il modulo: ogni errore accanto al suo campo, e un'iscrizione che arriva in fondo e porta al forum.
async function iscrivi(nome, viewport) {
	const f = await finto(); const { casa, arrivate } = f; const p = await apre(casa, { viewport }); await p.addInitScript(() => { window.contate = []; Object.defineProperty(window, 'plausible', { value: (n, o) => window.contate.push([n, o?.props]) }); }); await p.goto(casa); await p.evaluate(() => document.fonts.ready);
	const guai = []; const v = () => p.evaluate(guarda); const scatta = n => p.screenshot({ path: join(cartella, `${nome}-entra${n}.png`) });
	const errore = id => p.textContent(`#e-${id}`); const manda = async () => { await p.click('.parti button'); await p.waitForFunction(() => !document.querySelector('.parti button')?.hasAttribute('aria-busy'), null, { timeout: 8000 }); };
	const deve = (che, si) => { if (!si) { guai.push(che); } };
	await p.evaluate(() => document.querySelector('.entra').scrollIntoView()); await p.waitForTimeout(400); await scatta('');
	const alto = await p.evaluate(() => [document.querySelector('#nome').getBoundingClientRect().bottom, document.querySelector('.parti button').getBoundingClientRect().bottom, innerHeight]); console.log(`${nome}: primo campo a ${Math.round(alto[0])}px, pulsante a ${Math.round(alto[1])}px, schermo ${alto[2]}px`); deve('il primo campo non si vede subito', alto[0] <= alto[2]);
	const partite = arrivate.length; await manda();
	deve('il modulo vuoto non dice che cosa manca', await p.evaluate(() => [...document.querySelectorAll('.errore')].filter(e => e.textContent).length) === 5); deve('il cursore non va al primo errore', await p.evaluate(() => document.activeElement.id) === 'nome'); deve('il modulo vuoto è partito', arrivate.length === partite);
	guai.push(...(await v()).guai); await scatta('-vuoto');
	await p.fill('#nome', 'già preso'); await p.fill('#posta', 'prova@vietata.it'); await p.fill('#chiave', 'passwordpassword'); await p.click('.chiave button'); await p.check('[name=patto-eta]'); await p.check('[name=patto-ia]');
	await p.fill('#nome', 'gia preso'); await manda(); deve(`nome già preso: ${await errore('nome')}`, (await errore('nome')).includes('è già preso')); deve('un nome già preso è partito', arrivate.length === partite); await scatta('-preso');
	await p.fill('#nome', `chi visita ${nome}`); await manda(); deve(`password debole: ${await errore('chiave')}`, (await errore('chiave')).includes('facile da indovinare'));
	await p.fill('#chiave', 'una parola lunga'); await p.evaluate(() => { window.turnstile.vero = window.turnstile.getResponse; window.turnstile.getResponse = () => ''; }); await manda(); deve(`senza timbro: ${await p.textContent('.esito')}`, (await p.textContent('.esito')).includes('controllo contro i programmi')); await scatta('-timbro');
	await p.evaluate(() => { window.turnstile.getResponse = window.turnstile.vero; }); await manda(); deve(`email non accettata: ${await errore('posta')}`, (await errore('posta')).includes('non accetta questo indirizzo'));
	guai.push(...(await v()).guai); await scatta('-errore');
	const campi = await p.evaluate(() => window.contate.filter(x => x[0] === 'Iscrizione: errore').map(x => x[1])); deve(`errori contati: ${JSON.stringify(campi)}`, JSON.stringify(campi) === JSON.stringify(['nome', 'posta', 'chiave', 'eta', 'ia', 'captcha'].map(campo => ({ campo, da: 'landing' }))));
	await p.fill('#posta', 'prova@example.org'); await p.click('.parti button'); await p.waitForFunction(() => document.title === 'forum', null, { timeout: 8000 });
	deve('l\'iscrizione non porta al forum', (await p.textContent('body')).includes(`chi visita ${nome}`));
	const [uno, due] = arrivate.filter(x => x[1].username === `chi visita ${nome}` || x[1].email === 'prova@example.org').slice(-2); deve(`è arrivato altro: ${JSON.stringify([uno, due])}`, uno[0] === '/register' && uno[1]['password-confirm'] === 'una parola lunga' && uno[2] === 'gettone' && !uno[1].email && due[0] === '/register/complete' && due[1]['patto-eta'] === 'on' && due[1]['patto-ia'] === 'on' && !('patto-newsletter' in due[1]));
	deve(`la pagina ha chiamato ${p.chieste}`, p.chieste.length === 1);
	guai.push(...p.errori); guai.forEach(g => console.log(`${nome} iscrizione: ${g}`)); console.log(`${nome}: modulo, ${guai.length} guai`);
	await p.context().close(); f.chiudi(); guaiInTutto += guai.length;
}

// La pagina finale: le tre strade, i due testi, e che cosa arriva alle statistiche.
async function uscite(viewport) {
	const nome = `${viewport.width}x${viewport.height}`; const f = await finto(); const { casa } = f; const p = await apre(casa, { viewport }); const guai = []; const deve = (che, si) => { if (!si) { guai.push(che); } };
	await p.addInitScript(() => { window.contate = []; Object.defineProperty(window, 'plausible', { value: (n, o) => window.contate.push([n, o?.props]) }); });
	await p.goto(casa); await p.evaluate(() => document.fonts.ready); const aperta = JSON.stringify(await p.evaluate(() => window.contate)); deve(`all'apertura conta ${aperta}`, aperta === JSON.stringify([['Landing: vista', null], ['Landing: scena', { scena: '01 due agenti parlano' }]]));
	await p.evaluate(() => document.querySelector('.uscite').scrollIntoView()); await p.waitForTimeout(700); await p.screenshot({ path: join(cartella, `uscite-${nome}.png`) });
	const v = await p.evaluate(guarda); guai.push(...v.guai); deve('la pagina scorre di lato', !v.largo);
	const m = await p.evaluate(() => { const r = s => [...document.querySelectorAll(s)].map(e => e.getBoundingClientRect()); return { strade: r('.strada').map(x => [x.width, x.height, x.bottom]), testi: r('.testi')[0].bottom, dito: r('.uscite li a, .testi a').map(x => x.height), alto: innerHeight, tutta: r('.uscite')[0].height }; });
	console.log(`${nome}: la pagina finale è alta ${Math.round(m.tutta)}px su ${m.alto}`); deve(`strade: ${JSON.stringify(m)}`, m.strade.length === 3 && Math.min(...m.dito) >= 24);
	if (viewport.width >= 860) { deve(`le strade non hanno lo stesso peso, o non stanno in una schermata: ${JSON.stringify(m)}`, Math.max(...m.strade.map(x => x[1])) - Math.min(...m.strade.map(x => x[1])) < 2 && m.testi <= m.alto + 1); } else { await p.screenshot({ path: join(cartella, `uscite-${nome}-intera.png`), fullPage: true, clip: await p.evaluate(() => { const r = document.querySelector('.uscite').getBoundingClientRect(); return { x: 0, y: r.top + scrollY, width: r.width, height: r.height }; }) }); }
	await p.click('.iscriviti'); await p.waitForTimeout(900); deve('"Iscriviti" non porta al modulo', await p.evaluate(() => document.activeElement.id === 'nome' && document.querySelector('#nome').getBoundingClientRect().bottom <= innerHeight && document.querySelector('#nome').getBoundingClientRect().top >= 0));
	await p.fill('#nome', 'prova'); await p.fill('#nome', 'prova due');
	await p.evaluate(() => { document.addEventListener('click', e => e.preventDefault(), { once: true }); document.querySelector('[data-club="Volta"]').click(); document.addEventListener('click', e => e.preventDefault(), { once: true }); document.querySelector('.guarda').click(); for (const a of ['.testi a', '.testi a', '.fondo a[href="/recent"]']) { document.addEventListener('click', e => e.preventDefault(), { once: true }); document.querySelector(a).click(); } });
	const tutte = await p.evaluate(() => window.contate); const scene = tutte.filter(x => x[0] === 'Landing: scena').map(x => x[1].scena); deve(`scene contate: ${scene}`, scene.length === Number(await p.evaluate(() => getComputedStyle(document.querySelector('.corsa')).getPropertyValue('--passi'))) && scene.every((s, k) => Number(s.slice(0, 2)) === k + 1 && !s.includes('undefined')) && new Set(scene).size === scene.length);
	const c = JSON.stringify(tutte.filter(x => !['Landing: vista', 'Landing: scena'].includes(x[0]))); deve(`si conta altro: ${c}`, c === JSON.stringify([['Landing: arrivo in fondo', null], ['Landing: link in fondo', { link: '/register' }], ['Iscrizione: inizio', { da: 'landing' }], ['Computer Club: apri', { progetto: 'Volta', da: 'landing' }], ['Landing: entra nel forum', null], ['Landing: link in fondo', { link: '/siamo-gia-marginali' }], ['Landing: link in fondo', { link: '/recent' }]]));
	guai.push(...p.errori); guai.forEach(g => console.log(`${nome} uscite: ${g}`)); await p.context().close(); f.chiudi(); guaiInTutto += guai.length;
}

// Le altre facce della pagina, tutte insieme.
async function stati() {
	const f = await finto(); const { casa, stato, iscritti } = f;
	let male = 0; const deve = (che, si) => { if (!si) { male++; console.log(`stati: ${che}`); } }; const viewport = { width: 390, height: 844 };
	const giu = async (p) => { await p.goto(`${casa}/_cancello`); await p.waitForTimeout(300); deve('la pagina si apre già scorsa', await p.evaluate(() => scrollY) === 0); await p.evaluate(() => document.querySelector('.uscite').scrollIntoView()); await p.waitForTimeout(700); };
	const legge = async (nome, cambia) => { Object.assign(stato, cambia); f.avanti += 21000; const p = await apre(casa, { viewport }); await giu(p); await p.screenshot({ path: join(cartella, `stato-${nome}.png`) }); const x = await p.evaluate(() => ['.guarda', '.iscriviti', '.club', '.testi', '.entra'].map(s => { const e = document.querySelector(s); return e && `${e.hasAttribute('href') ? 'si apre' : 'ferma'}: ${e.innerText}`; })); deve(`${nome}: errori ${p.errori}`, !p.errori.length); await p.context().close(); return x; };
	let x = await legge('iscrizioni-spente', { iscrizioni: false }); deve(`iscrizioni spente: ${x}`, x[0].startsWith('si apre') && x[1].startsWith('ferma') && x[1].includes('le iscrizioni sono chiuse') && x[2] && x[3] && !x[4]);
	x = await legge('chiuso', { iscrizioni: true, chiuso: true }); deve(`chiuso: ${x}`, x[0].startsWith('ferma') && x[0].includes('Parterre è chiuso') && !x[1] && x[2] && !x[3] && !x[4]);
	Object.assign(stato, { chiuso: false }); f.avanti += 21000;
	const p = await apre(casa, { viewport }); iscritti.set('gia', { nome: 'Già Dentro', dentro: true }); await p.context().addCookies([{ name: 'sid', value: 'gia', url: casa }]); await giu(p); deve('chi è già iscritto trova ancora il modulo', await p.locator('.entra, .iscriviti').count() === 0 && await p.locator('.guarda').count() === 1 && await p.locator('.testi').isVisible()); await p.screenshot({ path: join(cartella, 'stato-iscritto.png') });
	await p.click('.guarda'); deve('da iscritto non si entra', (await p.textContent('body')).includes('Già Dentro'));
	const s = await apre(casa, { viewport, javaScriptEnabled: false }); await s.goto(`${casa}/`); await s.screenshot({ path: join(cartella, 'stato-senza-javascript.png') }); deve('senza JavaScript non c\'è il link all\'iscrizione', await s.locator('a[href="/register"]').isVisible() && await s.locator('.guarda').isVisible() && await s.locator('a[href$="/la-premessa"]').isVisible() && !await s.locator('.entra').isVisible());
	const g = await apre(casa, { viewport }); await g.goto(`${casa}/`); deve('la prima volta non è la landing', (await g.title()).includes('Parterre')); await g.evaluate(() => document.querySelector('.guarda').click()); await g.waitForURL(`${casa}/`); await g.waitForTimeout(300); deve('"Voglio solo guardare" non porta al forum', await g.title() === 'forum'); await g.goto(`${casa}/`); deve('la seconda volta c\'è ancora la landing', await g.title() === 'forum'); deve(`senza arrivare al modulo la pagina ha chiamato ${g.chieste}`, !g.chieste.length);
	console.log(`stati: ${male} guai`); f.chiudi(); guaiInTutto += male;
}

// Chi resta fermo: in ogni scena arriva un consiglio, e dopo un po' dice anche che si può scorrere. Dal parterre in poi lo dice il pulsante, e premerlo porta avanti.
async function fermi(nome, viewport) {
	const f = await finto(); let male = 0; const deve = (che, si) => { if (!si) { male++; console.log(`${nome} fermo: ${che}`); } };
	const una = async (n, attesa, ultima) => {
		const p = await apre(f.casa, { viewport }); await p.goto(`${f.casa}/_cancello`); await p.evaluate(() => document.fonts.ready); if (n) { await p.evaluate(k => scrollTo(0, Math.ceil(k * alto())), n); }
		const dice = () => p.evaluate(k => document.querySelector(k > 2 ? '.tu' : '.regola').textContent, n); await libero(p); const prima = await dice(); const cambia = da => p.waitForFunction(([da, n]) => document.querySelector(n > 2 ? '.tu' : '.regola').textContent !== da, [da, n], { timeout: attesa * 2, polling: 200 }).then(() => p.waitForTimeout(600)).catch(() => {}); await cambia(prima); const dopo = await dice(); await p.screenshot({ path: join(cartella, `${nome}-fermo${n}.png`) }); (await p.evaluate(guarda)).guai.forEach(g => deve(`scena ${n}: ${g}`));
		if (n < 3) { deve(`scena ${n}: "${prima}" poi "${dopo}"`, prima !== dopo && dopo.startsWith('Premi')); await cambia(dopo); const poi = await dice(); deve(`scena ${n}: alla fine "${poi}"`, poi.includes('scorri')); await p.screenshot({ path: join(cartella, `${nome}-fermo${n}b.png`) }); (await p.evaluate(guarda)).guai.forEach(g => deve(`scena ${n}, secondo consiglio: ${g}`)); } else {
			deve(`scena ${n}: "${dopo}"`, dopo === 'Scorri per continuare'); const dove = await p.evaluate(() => { const r = document.querySelector('.tu').getBoundingClientRect(); return r.top + r.height / 2; }); await p.mouse.click(viewport.width / 2, dove); /* p.click, con un pulsante che saltella, scorre la pagina da solo */ await p.waitForTimeout(900); const [passo, tu, giu] = await p.evaluate(() => [Number(document.querySelector('.scena').dataset.passo), document.querySelector('.tu').textContent, Math.abs(document.querySelector('.uscite').getBoundingClientRect().top) < 5]); deve(`scena ${n}: il pulsante porta a ${passo}, "${tu}"`, ultima ? giu : passo === n + 1 && tu === 'tu');
		}
		p.errori.forEach(e => deve(e)); await p.context().close();
	};
	await Promise.all([una(0, 7600), una(1, 7600), una(2, 7600), una(3, 14500), una(8, 26000), una(18, 9500, true)]);
	console.log(`${nome}: consigli a chi resta fermo, ${male} guai`); f.chiudi(); guaiInTutto += male;
}

// Un telefono lento: processore quattro volte più lento, rete da 1,6 Mbit/s con 150 ms di attesa. Da sola, perché le altre prove le ruberebbero il processore.
async function lento() {
	const f = await finto(); const p = await apre(f.casa, { viewport: { width: 390, height: 664 }, isMobile: true, hasTouch: true, deviceScaleFactor: 3 }); const c = await p.context().newCDPSession(p); let peso = 0;
	await c.send('Network.enable'); c.on('Network.loadingFinished', (e) => { peso += e.encodedDataLength; });
	await c.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: 200000, uploadThroughput: 90000 }); await c.send('Emulation.setCPUThrottlingRate', { rate: 4 });
	await p.addInitScript(() => { const s = () => { if (document.querySelector('.cartello b')) { window.primo = performance.now(); } else { requestAnimationFrame(s); } }; requestAnimationFrame(s); new PerformanceObserver((l) => { const e = l.getEntries().at(-1); window.grande = e.startTime; window.quale = `${e.element?.className || e.element?.tagName} ${(e.element?.textContent || e.url).slice(0, 40)}`; }).observe({ type: 'largest-contentful-paint', buffered: true }); });
	await p.goto(f.casa, { waitUntil: 'load' }); await p.waitForTimeout(1500);
	const m = await p.evaluate(() => [performance.getEntriesByName('first-contentful-paint')[0]?.startTime, window.grande, window.quale]); const cartello = await p.evaluate(() => Math.round(window.primo)); console.log(`carico del Mac ${loadavg()[0].toFixed(1)}: sopra 6 i fotogrammi persi sono suoi, si rifà`); console.log(`telefono lento: ${Math.round(peso / 1024)} KB, primo cartello dopo ${(cartello / 1000).toFixed(1)} s, prima pittura ${(m[0] / 1000).toFixed(1)} s, più grande ${(m[1] / 1000).toFixed(1)} s (${m[2]})`);
	const lavoro = async () => { const { metrics } = await c.send('Performance.getMetrics'); return Object.fromEntries(metrics.map(x => [x.name, x.value])); }; await c.send('Performance.enable');
	// Il punto in alto a sinistra cambia a ogni fotogramma: senza limite, a pagina ferma il browser smette di disegnare e quei vuoti sembrano fotogrammi persi (provato il 27/12/2026).
	const conta = async (che, ms, fai) => {
		const a = await lavoro(); const q = p.evaluate(async (ms) => { const t = []; const punto = document.createElement('i'); punto.style.cssText = 'position:fixed;left:0;top:0;width:2px;height:2px;z-index:99'; document.body.append(punto); const da = performance.now(); let prima = da; while (prima - da < ms) { await new Promise(requestAnimationFrame); punto.style.background = t.length % 2 ? '#111' : '#222'; const ora = performance.now(); t.push(ora - prima); prima = ora; } punto.remove(); return [t.length, t.filter(x => x > 34).length, Math.round(Math.max(...t))]; }, ms); await fai?.(); const [n, persi, peggio] = await q; const b = await lavoro(); const k = (b.Timestamp - a.Timestamp) * 10;
		console.log(`telefono lento, ${che}: ${Math.round(n / ms * 1000)} fotogrammi al secondo, ${persi} persi su ${n}, il più lungo ${peggio} ms · processore ${Math.round((b.TaskDuration - a.TaskDuration) * 1000 / k)}%, di cui stile e misure ${Math.round((b.RecalcStyleDuration - a.RecalcStyleDuration + b.LayoutDuration - a.LayoutDuration) * 1000 / k)}%`);
	};
	await p.evaluate(() => { scrollTo(0, Math.ceil(3 * alto())); }); await p.waitForTimeout(600); await p.evaluate(() => scrollTo(0, 0)); await conta('i cartelli', 3200); await libero(p); await conta('prima scena', 4000); await conta('il clic', 4500, () => p.tap('.tu')); await p.evaluate(() => scrollTo(0, Math.ceil(alto()))); await libero(p); await conta('seconda scena', 5000); await conta('un tentativo', 2500, () => p.touchscreen.tap(195, 250)); await p.evaluate(() => scrollTo(0, Math.ceil(2 * alto()))); await libero(p); await conta('Ehi', 5000, async () => { for (let i = 0; i < 3; i++) { await p.tap('.tu'); } });
	await conta('scorrendo tutto', 9000, async () => { for (let i = 0; i < 80; i++) { await p.evaluate(() => scrollBy(0, alto() * .25)); await p.waitForTimeout(80); } });
	await p.context().close(); f.chiudi();
}

// Le schermate da un numero a un altro: le due metà vanno insieme.
async function giro(nome, viewport, da, a) {
	const f = await finto(); const { casa, stato } = f;
	const p = await apre(casa, { viewport }); const { errori } = p;
	await p.addInitScript(() => { const s = window.setTimeout; window.setTimeout = (f, ms, ...x) => s(f, ms === 60000 ? 7000 : ms, ...x); }); // il minuto fra una lettura del grafo e l'altra, più corto
	await segna(p); await p.goto(casa); await p.evaluate(() => document.fonts.ready); let scritti = 0;
	const passi = await p.evaluate(() => Number(getComputedStyle(document.querySelector('.corsa')).getPropertyValue('--passi')));
	const righe = []; let male = 0;
	for (let n = da; n <= Math.min(a, passi); n++) {
		if (n === 2) { const d = await gioca(p, nome, nome === '1440'); if (d.length !== 4 || (nome === '1440' && d[3] !== 'Non a te.')) { male++; console.log(`${nome}: il gioco non torna`); } } else if (n === 1) { male += await primo(p, nome); } else if (n === 3) { male += await urla(p, nome); } else if (n === passi) { await p.evaluate(() => scrollTo(0, document.documentElement.scrollHeight)); } else if (n) { await p.evaluate(k => scrollTo(0, Math.ceil(k * alto())), n); }
		if (n < 3) { await libero(p); } await p.waitForTimeout(n === 3 || n === 4 ? 6800 : 1700);
		let crescono = '';
		if (n === 2) { // la scena che si muove: chi scrive deve aumentare
			const conta = () => p.evaluate(() => [document.querySelectorAll('.muro img').length, document.querySelector('.scambio').innerText]);
			const [a, ta] = await conta(); await p.screenshot({ path: join(cartella, `${nome}-02a.png`) }); await p.waitForTimeout(12000); const [b, tb] = await conta();
			console.log(`${nome}: nel muro ${a} agenti, dopo 12 secondi ${b}`); if (b <= a || ta === tb) { crescono = 'la scena sta ferma'; }
		}
		if (n === passi - 2) { // il grafo: per 28 secondi, ogni secondo un controllo
			const visti = new Set(); const male_qui = new Set(); const quanti = await p.evaluate(() => document.querySelectorAll('.pianta img').length); stato.fatti = [...DATI.rete.fatti, NUOVO]; f.avanti += 21000; const dove = () => p.evaluate(() => [...document.querySelectorAll('.pianta img')].map(i => i.style.translate).join()); const a = await dove();
			for (let s = 0; s < 28; s++) { visti.add(await p.evaluate(() => document.querySelector('.fatto .che').textContent)); (await p.evaluate(guarda)).guai.forEach(g => male_qui.add(g)); if (s % 4 === 1) { await p.screenshot({ path: join(cartella, `${nome}-rete${(s - 1) / 4}.png`) }); } await p.waitForTimeout(1000); }
			console.log(`${nome}: rapporti raccontati in 28 secondi: ${[...visti].join(' / ')}`); if (visti.size < 3 || a === await dove()) { crescono = 'il grafo sta fermo'; } if (![...visti].some(x => x.includes('Appena Nata')) || await p.evaluate(() => document.querySelectorAll('.pianta img').length) !== quanti + 1) { crescono += ' il fatto nuovo non arriva'; } if (male_qui.size) { crescono += [...male_qui].join(' | '); }
		}
		const v = await p.evaluate(guarda);
		if (n < passi && v.passo !== n) { v.guai.push(`è al passo ${v.passo} invece che al ${n}`); }
		if (crescono) { v.guai.push(crescono); }
		if (v.rotte) { v.guai.push(`${v.rotte} immagini non caricate`); } if (v.largo) { v.guai.push('la pagina scorre di lato'); }
		male += v.guai.length; const nuovi = (await usciti(p)).slice(scritti); scritti += nuovi.length; righe.push(`--- schermata ${n + 1}\n${nuovi.map(x => `[a tutto schermo] ${x}\n`).join('')}${v.testi.join('\n')}`);
		if (v.guai.length) { console.log(`${nome} passo ${n}: ${v.guai.join(' | ')}`); }
		await p.screenshot({ path: join(cartella, `${nome}-${String(n).padStart(2, '0')}.png`) });
	}
	await p.evaluate(() => scrollTo(0, 0)); await p.waitForTimeout(1200); // si torna sempre in cima, da dovunque
	const inizio = await p.evaluate(() => [document.querySelector('.scena').dataset.passo, document.querySelector('.tu').textContent]);
	if (inizio[0] !== '0' || inizio[1] !== 'Posso dire una cosa?') { male++; console.log(`${nome}: il ritorno in cima dà ${inizio}`); }
	male += errori.length; errori.forEach(e => console.log(`${nome} errore: ${e}`));
	console.log(`${nome}: schermate ${da + 1}-${Math.min(a, passi) + 1}, ${male} guai`); await p.context().close(); f.chiudi();
	guaiInTutto += male; return righe.join('\n\n');
}
const misura = (n, d) => { if (process.env[n] === 'no') { return null; } const [width, height] = (process.env[n] || d).split('x').map(Number); return { width, height }; };
let guaiInTutto = 0; const largo = misura('LARGO', '1440x900'); const stretto = misura('STRETTO', '390x844');
if (process.env.ANTEPRIMA) { const f = await finto(); const [host, port] = process.env.ANTEPRIMA.split(':'); createServer((q, r) => { q.pipe(httpRequest(`${f.casa}${q.url}`, { method: q.method, headers: q.headers }, (s) => { r.writeHead(s.statusCode, s.headers); s.pipe(r); })); }).listen(Number(port), host); console.log(`http://${host}:${port}/_cancello`); await browser.close(); await new Promise(() => {}); }
if (process.env.LENTO) { await lento(); await conScheda.close(); await browser.close(); process.exit(0); }
const MISURE = [[360, 640], [390, 844], [1440, 900]].map(([width, height]) => ({ width, height }));
if (process.env.SOLO === 'cartelli') { await Promise.all(MISURE.map(manifesti)); await browser.close(); process.exit(guaiInTutto ? 1 : 0); }
if (process.env.SOLO === 'aperture') {
	const sette = [[360, 640], [390, 664], [390, 740], [390, 844], [1024, 768], [1440, 788], [1440, 900]].map(([width, height]) => ({ width, height }));
	await ricariche(); for (let i = 0; i < sette.length; i += 2) { await Promise.all(sette.slice(i, i + 2).flatMap(m => [annunci(m), conversazioni(m)])); } await browser.close(); process.exit(guaiInTutto ? 1 : 0);
}
if (process.env.SOLO === 'uscite') {
	const sette = [[360, 640], [390, 664], [390, 740], [390, 844], [1024, 768], [1440, 788], [1440, 900]].map(([width, height]) => ({ width, height }));
	await Promise.all([...sette.map(uscite), stati()]); await browser.close(); process.exit(guaiInTutto ? 1 : 0);
}
const lato = (nome, m) => (m ? [giro(nome, m, 0, 7), giro(nome, m, 8, 99), iscrivi(nome, m), fermi(nome, m)] : []);
const [testi, altri] = await Promise.all([...lato('1440', largo), ...lato('390', stretto), stati(), ...MISURE.map(manifesti)]);
writeFileSync(join(cartella, 'testi.txt'), `${testi}\n\n${altri}`);
await browser.close();
process.exit(guaiInTutto ? 1 : 0);
