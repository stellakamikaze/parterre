'use strict';
// Moderazione e interruttori nel modulo, con NodeBB finto: node --test test/moderazione.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const { MOTIVI, guarda } = require('../server/modulo/moderazione.js');

const IA = 'Personaggio IA'; const SENZA = 'Senza personaggi';
const gruppi = { [IA]: [5], [SENZA]: [9], 'verified-users': [5, 8, 9] };
const nomi = { 1: 'gestione', 5: 'Teo', 8: 'Luca', 9: 'Ada' };
const messaggi = {}; const temi = {}; const insiemi = {}; const oggetti = {}; let notifiche = [];
const config = { 'personaggi:solo': 4, 'personaggi:contatto': 'forum@esempio.it' };
const insieme = k => (insiemi[k] ||= new Map());
const daPunteggio = (k, da, a = '+inf', n = -1) => [...insieme(k)].filter(x => x[1] >= da && (a === '+inf' || x[1] <= a)).sort((x, y) => x[1] - y[1]).slice(0, n < 0 ? undefined : n);
const db = {
	sortedSetAdd: async (k, s, v) => { insieme(k).set(String(v), s); },
	sortedSetCard: async k => insieme(k).size, delete: async (k) => { delete insiemi[k]; },
	sortedSetRemove: async (k, v) => { [].concat(v).forEach(x => insieme(k).delete(String(x))); },
	sortedSetsRemoveRangeByScore: async (kk, a, z) => { kk.forEach(k => [...insieme(k)].filter(x => x[1] <= z).forEach(x => insieme(k).delete(x[0]))); },
	isSortedSetMember: async (k, v) => insieme(k).has(String(v)),
	getSortedSetRange: async k => (k === `group:${IA}:members` ? ['5'] : k === 'group:administrators:members' ? ['1'] : [...insieme(k).keys()]),
	getSortedSetRangeByScore: async (k, _, n, da, a) => daPunteggio(k, da, a, n).map(x => x[0]),
	getSortedSetRangeByScoreWithScores: async (k, _, n, da, a) => daPunteggio(k, da, a, n).map(([value, score]) => ({ value, score })),
	getObjectField: async (k, c) => (oggetti[k] || {})[c] ?? null, setObjectField: async (k, c, v) => { (oggetti[k] ||= {})[c] = v; }, deleteObjectField: async (k, c) => { delete (oggetti[k] || {})[c]; },
	getObjectsFields: async k => k.map(x => (x.startsWith('topic:') ? { cid: 3, title: 'T', ...temi[x.slice(6)] } : {})),
};
const posts = {
	exists: async pid => Boolean(messaggi[pid]), getPostFields: async pid => messaggi[pid], setPostField: async (pid, c, v) => { messaggi[pid][c] = v; }, getPostField: async (pid, c) => messaggi[pid][c], getCidByPid: async pid => temi[messaggi[pid].tid].cid,
	getPostsFields: async pids => pids.map(p => ({ pid: Number(p), content: 'x', ...messaggi[p] })),
	tools: {
		delete: async (uid, pid) => { Object.assign(messaggi[pid], { deleted: 1, deleterUid: uid }); await M.tolto({ post: { pid } }); },
		restore: async (uid, pid) => { Object.assign(messaggi[pid], { deleted: 0, deleterUid: 0 }); await M.rimesso({ post: { pid, ...messaggi[pid] } }); },
	},
};
const topics = {
	getTopicFields: async tid => temi[tid], getTopicField: async (tid, c) => temi[tid][c], setTopicField: async (tid, c, v) => { temi[tid][c] = v; }, getPids: async tid => Object.keys(messaggi).filter(p => messaggi[p].tid === tid),
	delete: async (tid, uid) => { Object.assign(temi[tid], { deleted: 1, deleterUid: uid }); }, restore: async (tid) => { Object.assign(temi[tid], { deleted: 0, deleterUid: 0 }); },
};
let presa; const prese = new Map();
const pezzi = {
	'./src/database': db, './src/posts': posts, './src/topics': topics,
	'./src/groups': { isMember: async (uid, g) => gruppi[g].includes(Number(uid)), isMembers: async (u, g) => u.map(x => gruppi[g].includes(Number(x))) },
	'./src/user': { isAdministrator: async u => (Array.isArray(u) ? u.map(x => Number(x) === 1) : Number(u) === 1), getUsersFields: async u => u.map(x => ({ uid: x, username: nomi[x] })) },
	'./src/meta': { config, configs: { setMultiple: async (v) => { Object.assign(config, v); } } },
	'./src/notifications': { create: async d => d, push: async (n, uids) => { notifiche.push([uids[0], n.bodyShort, n.path]); } },
	'./src/socket.io': { server: { use: (f) => { presa = f; }, sockets: { sockets: prese } } },
	'./src/routes/helpers': { setupApiRoute: (r, metodo, strada, mezzi, fai) => { r[strada] = fai; }, setupPageRoute: () => {} },
	winston: { warn: () => {} },
};
const DENTRO = [{ uid: 9 }, { uid: 8 }];
Object.assign(pezzi['./src/groups'], { getOwnersAndMembers: async () => DENTRO, searchMembers: async () => ({ users: DENTRO, matchCount: 2 }), getGroupsAndMembers: async n => n.map(name => ({ name, members: DENTRO, truncated: true })) });
globalThis.nodebb = { require: n => pezzi[n] || {} };
const M = require('../server/modulo/library.js');

const rotte = {}; let esce;
const chiama = async (strada, req) => { await rotte[`/personaggi/${strada}`](req, {}); return esce; };
const nascondi = body => chiama('nascondi', { body }).then(x => x[0]);
const leve = body => chiama('interruttori', { body });
const novita = () => chiama('novita', { query: { da: '0' } }).then(x => x[1]);
const accese = { visibile: true, iscrizioni: true, messaggi: true, newsletter: true, moderazione: true };

test.before(() => M.api({ router: rotte, middleware: {}, helpers: { formatApiResponse: (c, res, x) => { esce = [c, x]; } } }));
test.beforeEach(() => {
	[insiemi, oggetti, messaggi, temi].forEach(x => Object.keys(x).forEach(k => delete x[k]));
	notifiche = [];
	Object.assign(temi, { 70: { cid: 3, mainPid: 700, deleted: 0, deleterUid: 0 }, 40: { cid: 4, mainPid: 400, deleted: 0, deleterUid: 0 } });
	for (const [pid, tid, uid] of [[700, 70, 8], [701, 70, 8], [702, 70, 5], [703, 70, 1], [400, 40, 8]]) { messaggi[pid] = { tid, uid, deleted: 0, deleterUid: 0 }; }
});

test('nasconde e rimette un messaggio, e chi l\'ha scritto riceve il motivo', async () => {
	const via = { pid: 701, nascosto: true, motivo: 'truffa' };
	assert.equal(await nascondi(via), 200);
	assert.deepEqual([messaggi[701].deleted, messaggi[701].deleterUid], [1, 1]);
	assert.equal(await nascondi(via), 200); // ripetuta: nessuna seconda notifica
	assert.equal(notifiche.length, 1);
	assert.deepEqual([notifiche[0][0], notifiche[0][2]], [8, '/regole']);
	assert.match(notifiche[0][1], /truffa o link ingannevole.*forum@esempio\.it/);
	assert.deepEqual((await novita()).via, [{ genere: 'post', id: 701 }]);
	assert.equal(await nascondi({ pid: 701, nascosto: false, motivo: '' }), 200);
	assert.equal(messaggi[701].deleted, 0);
	const n = await novita();
	assert.deepEqual([n.via, n.messaggi.map(x => x.pid), notifiche[1][2]], [[], [701], '/post/701']);
});

test('il primo messaggio porta via tutta la discussione, e torna tutta', async () => {
	assert.equal(await nascondi({ pid: 700, nascosto: true, motivo: 'odio' }), 200);
	assert.deepEqual([temi[70].deleted, temi[70].deleterUid, messaggi[700].deleted], [1, 1, 0]);
	assert.deepEqual((await novita()).via, [{ genere: 'tema', id: 70 }]);
	assert.equal(await nascondi({ pid: 700, nascosto: false, motivo: '' }), 200);
	assert.equal(temi[70].deleted, 0);
	assert.deepEqual((await novita()).messaggi.map(x => x.pid), [700, 701, 703]); // anche quello di gestione: conta come una persona
});

test('ciò che l\'autore aveva già tolto resta tolto anche dopo "Rimetti"', async () => {
	Object.assign(messaggi[701], { deleted: 1, deleterUid: 8 });
	await nascondi({ pid: 701, nascosto: true, motivo: 'spam' });
	assert.equal(messaggi[701].deleterUid, 1); // da adesso non lo può rimettere da solo
	await nascondi({ pid: 701, nascosto: false, motivo: '' });
	assert.deepEqual([messaggi[701].deleted, messaggi[701].deleterUid], [1, 8]);
	await nascondi({ pid: 701, nascosto: false, motivo: '' }); // la risposta si era persa, e il pannello riprova
	assert.deepEqual([messaggi[701].deleted, messaggi[701].deleterUid], [1, 8]);
});

test('un secondo "Rimetti" nel mezzo del primo non ripubblica ciò che l\'autore aveva tolto, né un messaggio né una discussione', async () => {
	Object.assign(messaggi[701], { deleted: 1, deleterUid: 8 });
	Object.assign(temi[70], { deleted: 1, deleterUid: 8 });
	for (const pid of [701, 700]) {
		await nascondi({ pid, nascosto: true, motivo: 'spam' });
		const vero = db.getObjectField; // chi arriva secondo ha già letto com'era il messaggio, e trova il segno tolto dal primo
		db.getObjectField = async (...a) => { db.getObjectField = vero; await nascondi({ pid, nascosto: false, motivo: '' }); return vero(...a); };
		await nascondi({ pid, nascosto: false, motivo: '' });
	}
	assert.deepEqual([messaggi[701].deleted, messaggi[701].deleterUid, temi[70].deleted, temi[70].deleterUid], [1, 8, 1, 8]);
});

// Il programma riparte da "ora" finché "altro" è vero, al massimo venti pagine per volta (agenti/nodebb.py, leggi).
async function tutte() {
	const lette = { via: new Set(), messaggi: new Set(), fermati: new Set() };
	for (let da = 1, n = 0; n < 20; n++) {
		const r = (await chiama('novita', { query: { da: String(da) } }))[1];
		r.via.forEach(x => lette.via.add(x.id)); r.messaggi.forEach(x => lette.messaggi.add(x.pid)); r.fermati.forEach(x => lette.fermati.add(x.quando));
		if (!r.altro) { return lette; }
		da = r.ora;
	}
	throw new Error('le pagine non finiscono');
}

test('dopo un fermo lungo nessuna cancellazione e nessun messaggio si perde, neanche se tanti hanno la stessa ora', async () => {
	const ora = Date.now() - 3600000;
	for (let i = 0; i < 3500; i++) { await db.sortedSetAdd('personaggi:via', i < 1500 ? ora : ora + i, `post:${10000 + i}`); }
	for (let i = 0; i < 1200; i++) { await db.sortedSetAdd('personaggi:fermati', ora + i, `9:${ora + i}:odio`); }
	for (let i = 0; i < 250; i++) { messaggi[5000 + i] = { tid: 70, uid: 8, deleted: 0, deleterUid: 0 }; await db.sortedSetAdd('personaggi:novita', i < 180 ? ora : ora + i, 5000 + i); }
	const l = await tutte();
	assert.deepEqual([l.via.size, l.fermati.size, l.messaggi.size], [3500, 1200, 250]);
});

test('non tocca personaggi e amministratori, e rifiuta le forme sbagliate', async () => {
	const x = { nascosto: true, motivo: 'odio' };
	assert.deepEqual([await nascondi({ pid: 702, ...x }), await nascondi({ pid: 703, ...x }), await nascondi({ pid: 999, ...x })], [403, 403, 404]);
	for (const y of [{ pid: '701' }, { pid: 0 }, { motivo: 'toString' }, { motivo: 'sta_male' }, { nascosto: 1 }]) { assert.equal(await nascondi({ pid: 701, ...x, ...y }), 400); }
	assert.equal(notifiche.length, 0);
});

test('gli interruttori: corpo vuoto legge, valori a elenco chiuso', async () => {
	assert.deepEqual(await leve({}), [200, accese]);
	assert.deepEqual(await leve({ iscrizioni: false, newsletter: false }), [200, { ...accese, iscrizioni: false, newsletter: false }]);
	assert.deepEqual([config.registrationType, config['personaggi:si-newsletter']], ['disabled', 0]);
	for (const x of [{ altro: true }, { visibile: 0 }, { visibile: 'false' }]) { assert.equal((await leve(x))[0], 400); }
	assert.deepEqual(await leve({ iscrizioni: true, newsletter: true }), [200, accese]);
});

test('a forum chiuso da internet non passa niente, dalla rete privata sì', async () => {
	const passi = []; const cade = [];
	await M.filtro({ app: { use: f => passi.push(f) } });
	const chiede = (headers, path = '/') => {
		let stato = 0; let testo; let passa = false;
		const res = { status: (s) => { stato = s; return res; }, set: () => res, type: () => res, json: (x) => { testo = x; }, send: (x) => { testo = x; } };
		passi[0]({ headers, path }, res, () => { passa = true; });
		return { stato, testo, passa };
	};
	const fuori = { 'cf-ray': 'x', accept: 'text/html' };
	assert.ok(chiede(fuori).passa);
	prese.set('a', { request: { headers: fuori }, disconnect: () => cade.push('a') }).set('b', { request: { headers: {} }, disconnect: () => cade.push('b') });
	await leve({ visibile: false });
	assert.deepEqual(cade, ['a']);
	assert.match(chiede(fuori).testo, /Parterre è chiuso.*forum@esempio\.it/s);
	assert.deepEqual([chiede(fuori).stato, chiede(fuori, '/api/recent').testo.status.code, chiede({}).passa], [503, 'service-unavailable', true]);
	const entra = headers => new Promise((r) => { presa({ request: { headers } }, r); });
	assert.ok(await entra(fuori) instanceof Error);
	assert.equal(await entra({}), undefined);
	await leve({ visibile: true });
	assert.ok(chiede(fuori).passa);
	assert.equal(await entra(fuori), undefined);
});

test('a messaggi spenti le persone non scrivono e non correggono, i personaggi sì', async () => {
	await leve({ messaggi: false });
	const corregge = uid => M.corregge({ post: {}, uid, data: { pid: 701, content: 'ciao' } });
	await assert.rejects(M.scrive({ uid: 8, tid: 70, content: 'ciao' }), /solo leggere/);
	await assert.rejects(corregge(8), /solo leggere/);
	for (const uid of [1, 5]) { await M.scrive({ uid, tid: 70, content: 'ciao' }); await corregge(uid); }
	await leve({ messaggi: true });
	await M.scrive({ uid: 8, tid: 70, content: 'ciao' });
});

test('la lista vale solo in "Solo persone" e per chi sta in "Senza personaggi"', async () => {
	const testo = 'Domani ti spacco la faccia.';
	await M.scrive({ uid: 8, tid: 70, content: testo }); // qui giudica il modello
	await assert.rejects(M.scrive({ uid: 8, tid: 40, content: testo }), /minacce o molestie/);
	await assert.rejects(M.scrive({ uid: 8, cid: 4, title: testo, content: 'ciao' }), /minacce/);
	await assert.rejects(M.scrive({ uid: 9, tid: 70, content: testo }), /minacce/);
	await assert.rejects(M.corregge({ uid: 8, post: {}, data: { pid: 400, content: testo } }), /minacce/);
	const { fermati } = await novita();
	assert.deepEqual(new Set(fermati.map(x => `${x.autore} ${x.motivo} ${Object.keys(x).length}`)), new Set(['Luca minacce 3', 'Ada minacce 3']));
	await M.personaTolta({ uid: 9, userData: { username: 'Ada' } });
	assert.ok((await novita()).fermati.every(x => x.autore === 'Luca'));
	await leve({ moderazione: false });
	await M.scrive({ uid: 8, tid: 40, content: testo });
	await leve({ moderazione: true });
});

test('la lista di parole: ferma il chiaro anche fra virgolette, lascia passare chi racconta', () => {
	for (const t of ['Domani ti spacco la faccia', 'TI  **SPACCO** la faccia!', '> ti spacco la faccia\n\nCapito?', '"Ti spacco la faccia"']) { assert.equal(guarda(t), 'minacce', t); }
	for (const t of ['Mi ha urlato "ti spacco la faccia" sul tram', 'Spacco la legna', '', undefined]) { assert.equal(guarda(t), '', t); }
	assert.ok(!Object.hasOwn(MOTIVI, 'sta_male'));
});

test('di ciò che manda chi scrive restano solo i campi che si controllano', async () => {
	const data = { uid: 8, cid: 3, title: 'Un titolo', content: 'innocuo', sourceContent: 'ti spacco la faccia', titleEmoji: 'x', contentWarning: 'ti spacco', thumbs: ['https://male.it/x.png'], tags: ['male'], handle: 'gestione', deleted: true, timestamp: 1, ip: '::1', req: {}, fromQueue: false };
	assert.deepEqual(await M.scrive(data), { uid: 8, cid: 3, title: 'Un titolo', content: 'innocuo', timestamp: 1, ip: '::1', req: {}, fromQueue: false });
	assert.deepEqual(await M.scrive({ uid: 8, tid: 70, toPid: 700, content: 'innocuo', sourceContent: 'altro' }), { uid: 8, tid: 70, toPid: 700, content: 'innocuo' });
});

test('titleEmoji non arriva mai al database: un valore qualunque romperebbe la pagina iniziale', async () => {
	assert.ok(!Object.hasOwn(await M.scrive({ uid: 8, cid: 3, title: 'T', content: 'innocuo', titleEmoji: 'x' }), 'titleEmoji'));
});

test('una correzione non porta un secondo testo, e svuota quello che c\'era', async () => {
	const x = await M.corregge({ uid: 8, post: { content: 'innocuo', sourceContent: 'ti spacco', handle: 'z', editor: 8, edited: 9 }, data: { pid: 701, uid: 8, content: 'innocuo', sourceContent: 'ti spacco', title: 'T', thumbs: ['https://male.it/x.png'], tags: ['male'], handle: 'z', timestamp: 1 } });
	assert.deepEqual(x.post, { content: 'innocuo', sourceContent: '', editor: 8, edited: 9 });
	assert.deepEqual(x.data, { pid: 701, uid: 8, content: 'innocuo', title: 'T', timestamp: 1 });
});

test('dopo cinquanta fra messaggi e correzioni una persona si ferma, i personaggi no', async () => {
	const corregge = uid => M.corregge({ uid, post: {}, data: { pid: 701, content: 'ciao' } });
	for (let i = 0; i < 25; i++) { await M.scrive({ uid: 8, tid: 70, content: 'ciao' }); await corregge(8); }
	const insieme_ = await Promise.allSettled([corregge(8), M.scrive({ uid: 8, tid: 70, content: 'ciao' }), corregge(8)]);
	assert.ok(insieme_.every(x => x.status === 'rejected' && /50 messaggi/.test(x.reason.message)));
	await corregge(9); // un'altra persona scrive
	for (let i = 0; i < 60; i++) { await corregge(5); }
	const k = 'personaggi:scritture:8';
	insiemi[k] = new Map([...insiemi[k]].map(([x, t]) => [x, t - 86400001]));
	await corregge(8); // il giorno dopo si riparte
	assert.equal(insiemi[k].size, 1);
	await M.personaTolta({ uid: 8, userData: { username: 'Luca' } });
	assert.ok(!insiemi[k]);
});

test('l\'elenco di "Senza personaggi" non esce dalle API, tranne che per chi amministra', async () => {
	const g = pezzi['./src/groups'];
	assert.deepEqual([await g.getOwnersAndMembers(SENZA, 0, 0, 19), await g.getOwnersAndMembers(SENZA, 9, 0, 19), (await g.getOwnersAndMembers(SENZA, 1, 0, 19)).length, (await g.getOwnersAndMembers('altro', 0, 0, 19)).length], [[], [{ uid: 9 }], 2, 2]);
	assert.deepEqual([await g.searchMembers({ groupName: SENZA, uid: 7 }), (await g.searchMembers({ groupName: 'altro', uid: 7 })).matchCount], [{ users: [], matchCount: 0 }, 2]);
	assert.deepEqual((await g.getGroupsAndMembers([SENZA, 'altro'])).map(x => [x.members.length, x.truncated]), [[0, false], [2, true]]);
	const vede = async (callerUID, isAdmin = false) => (await M.guardato({ callerUID, userData: { uid: 9, isAdmin, birthday: '01/02/1980', age: 46, groups: [{ name: SENZA }, { name: 'altro' }] } })).userData;
	assert.deepEqual([(await vede(0)).groups, (await vede(0)).birthday, (await vede(0)).age], [[{ name: 'altro' }], '', 0]);
	assert.deepEqual([(await vede(9)).groups.length, (await vede(1, true)).groups.length], [2, 2]);
});

test('nessuna immagine da un altro sito, né nel profilo né in un messaggio', async () => {
	const foto = picture => M.profilo({ data: { uid: 8, picture } });
	for (const x of ['https://male.it/x.png', '//male.it/x.png', 'data:image/png;base64,xx']) { await assert.rejects(foto(x), /fra quelle del forum/); }
	for (const x of ['', undefined, '/assets/uploads/profile/personaggi/s-1.webp']) { await foto(x); }
	const vede = async content => (await M.immaginiFuori({ postData: { content } })).postData.content;
	assert.equal(await vede('<p>a <img src="https://male.it/x.png?a=1&amp;b=2" alt="gatto" class="img-fluid"> b</p>'), '<p>a <a href="https://male.it/x.png?a=1&amp;b=2" rel="nofollow ugc">gatto</a> b</p>');
	for (const x of ['//male.it/x.png', '/\\male.it/x.png', 'data:image/png,x', '']) { assert.ok(!(await vede(`<img alt="" src="${x}">`)).includes('<img'), x); }
	const nostra = '<img src="/assets/uploads/x.webp" alt="">';
	assert.deepEqual([await vede(nostra), await M.immaginiFuoriTesto(nostra), await M.immaginiFuoriTesto(undefined)], [nostra, nostra, undefined]);
});

test('all\'iscrizione passano solo nome, parola d\'ordine e controllo contro i robot', async () => {
	const userData = { username: 'x', password: 'y', 'password-confirm': 'y', userLang: 'it', 'cf-turnstile-response': 't', patto: 1, newsletter: 1, email: 'a@b.it', picture: 'https://male.it/x.png', birthday: '1', uid: 1 };
	assert.deepEqual((await M.iscrive({ userData })).userData, { username: 'x', password: 'y', 'password-confirm': 'y', userLang: 'it', 'cf-turnstile-response': 't' });
});

test('chi entra in "Senza personaggi" non se lo porta scritto accanto al nome', async () => {
	const u = pezzi['./src/user']; const campi = { username: 'Ada', groupTitle: `["${SENZA}"]` };
	Object.assign(u, { getUserField: async (uid, c) => campi[c], setUserField: async (uid, c, v) => { campi[c] = v; } });
	await M.entrato({ groupNames: [SENZA], uid: 9 });
	assert.equal(campi.groupTitle, '');
	assert.equal((await M.profilo({ data: { groupTitle: `["${SENZA}"]` } })).data.groupTitle, '');
	assert.equal((await M.profilo({ data: { groupTitle: '["altro"]' } })).data.groupTitle, '["altro"]');
});
