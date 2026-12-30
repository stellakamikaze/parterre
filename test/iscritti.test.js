'use strict';
// Gli iscritti nel modulo, con NodeBB finto: node --test test/iscritti.test.js
const test = require('node:test');
const assert = require('node:assert/strict');

const IA = 'Personaggio IA';
const persone = {
	1: { username: 'gestione', joindate: 1, 'email:confirmed': 1 },
	5: { username: 'Teo', joindate: 2 },
	8: { username: 'Luca', joindate: 3, 'email:confirmed': 1, newsletter: 99, email: 'luca@esempio.it' },
	9: { username: 'Ada', joindate: 4, email: 'ada@esempio.it' },
};
const gruppi = { [IA]: [5], 'verified-users': [1, 5, 8], 'Senza personaggi': [] };
const insiemi = {};
const config = {};
const db = {
	sortedSetAdd: async (k, quando, v) => { (insiemi[k] ||= new Map()).set(String(v), quando); },
	sortedSetRemove: async (k, v) => { (insiemi[k] ||= new Map()).delete(String(v)); },
	isSortedSetMember: async (k, v) => (insiemi[k] || new Map()).has(String(v)),
	getSortedSetRangeByScore: async (k, a, n, da) => [...(insiemi[k] || new Map())].filter(x => x[1] >= da).map(x => x[0]),
	getSortedSetRangeByScoreWithScores: async (k, a, n, da) => (k === 'personaggi:iscritti' ? [...(insiemi[k] || new Map())].filter(x => x[1] >= da).sort((x, y) => x[1] - y[1]).slice(a, n).map(([value, score]) => ({ value, score })) : []),
	getSortedSetRange: async k => (k === `group:${IA}:members` ? gruppi[IA].map(String) : []),
	getObjectsFields: async (k, campi) => k.map(x => Object.fromEntries(campi.map(c => [c, (persone[x.split(':')[1]] || {})[c] ?? null]))),
	sortedSetsRemoveRangeByScore: async () => {},
	getObjectField: async () => null,
	sortedSetCard: async k => (insiemi[k] || new Map()).size, delete: async (k) => { delete insiemi[k]; },
};
const capo = uid => Number(uid) === 1;
const pezzi = {
	'./src/database': db,
	'./src/groups': { isMember: async (uid, g) => gruppi[g].includes(Number(uid)), isMembers: async u => u.map(() => false) },
	'./src/user': { isAdministrator: async u => (Array.isArray(u) ? u.map(capo) : capo(u)), getUsersFields: async () => [], getUserField: async () => null },
	'./src/posts': { getPostsFields: async () => [] },
	'./src/meta': { config },
	'./src/routes/helpers': { setupApiRoute: (r, metodo, strada, mezzi, fai) => { r[strada] = fai; }, setupPageRoute: () => {} },
};
globalThis.nodebb = { require: n => pezzi[n] || {} };
const M = require('../server/modulo/library.js');

const novita = async (query = { da: '0' }) => {
	const rotte = {}; let esce;
	await M.api({ router: rotte, middleware: {}, helpers: { formatApiResponse: (c, res, x) => { esce = x; } } });
	await rotte['/personaggi/novita']({ query }, {});
	return esce;
};

test('nelle novità ci sono gli iscritti, senza email, e mancano personaggi e amministratori', async () => {
	for (const uid of [1, 5, 8, 9]) { await M.arrivato({ user: { uid } }); }
	const x = await novita();
	assert.deepEqual(x.iscritti, [{ uid: 8, nome: 'Luca', quando: 3, confermata: true, newsletter: true }, { uid: 9, nome: 'Ada', quando: 4, confermata: false, newsletter: false }]);
	assert.ok(!JSON.stringify(x).includes('@'));
	await M.personaTolta({ uid: 8, userData: { username: 'Luca' } });
	const dopo = await novita();
	assert.deepEqual(dopo.iscritti.map(i => i.uid), [9]);
	assert.deepEqual(dopo.via, [{ genere: 'persona', id: 'Luca' }, { genere: 'iscritto', id: 8 }]);
});

test('chi chiude l\'account sparisce anche dal registro di gestione di NodeBB', async () => {
	const eventi = { 1: { uid: 1, targetUid: 9 }, 2: { uid: 8 }, 3: { uid: 1, targetUid: '8' }, 4: { uid: 8, targetUid: '8' }, 5: { uid: 1 } };
	const [prima, campi, utenti] = [db.getSortedSetRange, db.getObjectsFields, pezzi['./src/user']];
	let tolte = []; const ci = new Set([1, 5, 9]);
	db.getSortedSetRange = async k => (k === 'events:time' ? Object.keys(eventi) : prima(k));
	db.getObjectsFields = async (k, c) => (k[0].startsWith('event:') ? k.map(x => eventi[x.slice(6)]) : campi(k, c));
	utenti.exists = async u => ci.has(u);
	pezzi['./src/events'] = { deleteEvents: async (x) => { tolte = x; } };
	try {
		await M.chiusura({ data: { type: 'post-delete', uid: 8, targetUid: 8 } });
		await M.chiusura({ data: { type: 'user-deleteAccount', targetUid: 9 } }); // c'è ancora: non si tocca
		await M.chiusura({ data: { type: 'user-delete', uid: 1 } });
		assert.deepEqual(tolte, []);
		await M.chiusura({ data: { type: 'user-deleteAccount', uid: 8, targetUid: '8' } });
		assert.deepEqual(tolte, ['2', '3', '4']);
	} finally { db.getSortedSetRange = prima; db.getObjectsFields = campi; }
});

test('gli iscritti hanno un segno loro: il programma li legge tutti senza rileggere i messaggi', async () => {
	const adesso = String(Date.now() + 60000);
	assert.deepEqual((await novita({ da: adesso })).iscritti, []);
	const x = await novita({ da: adesso, isc: '0' });
	assert.deepEqual(x.iscritti.map(i => i.uid), [9]);
	assert.deepEqual((await novita({ da: '0', isc: String(x.oraIscritti + 60000) })).iscritti, []);
});

test('finché non conferma l\'email una persona non scrive', async () => {
	await assert.rejects(M.scrive({ uid: 9 }), /confermare il tuo indirizzo email/);
	for (const uid of [1, 5, 8]) { assert.equal((await M.scrive({ uid })).uid, uid); }
});

test('la newsletter è facoltativa, e diventa obbligatoria con una sola impostazione', async () => {
	const entra = async (modulo) => {
		const d = { userData: {}, interstitials: [] };
		await M.patto(d);
		const [i] = d.interstitials; const persona = {};
		await i.callback(persona, modulo);
		return { html: i.data.html, persona, utente: (await M.nuovaPersona({ data: persona, user: {} })).user };
	};
	const due = { 'patto-eta': 'on', 'patto-ia': 'on' };
	const senza = await entra(due);
	assert.equal(senza.utente.newsletter, 0);
	assert.match(senza.html, /name="patto-newsletter">/);
	assert.ok(!senza.html.includes('{{'));
	assert.ok((await entra({ ...due, 'patto-newsletter': 'on' })).utente.newsletter > 0);
	await assert.rejects(entra({ 'patto-eta': 'on', 'patto-newsletter': 'on' }), /tutte e due le caselle/);
	config['personaggi:newsletter-obbligo'] = 1;
	await assert.rejects(entra(due), /casella della newsletter/);
	assert.match((await entra({ ...due, 'patto-newsletter': 'on' })).html, /name="patto-newsletter" required>/);
	delete config['personaggi:newsletter-obbligo'];
});
