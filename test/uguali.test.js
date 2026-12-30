'use strict';
// La scorta delle immagini e gli elenchi che dividerebbero persone e personaggi, con NodeBB finto: node --test test/uguali.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs'); const os = require('os'); const path = require('path');

const su = fs.mkdtempSync(path.join(os.tmpdir(), 'uguali-')); fs.mkdirSync(path.join(su, 'profile', 'personaggi'), { recursive: true });
test.after(() => fs.rmSync(su, { recursive: true }));
const libere = new Map(); const viste = new Set(); const date = {}; const utenti = { 5: {}, 6: {}, 7: { picture: '/mia.png' } };
const db = {
	sortedSetCard: async () => libere.size, sortedSetAdd: async (k, q, v) => { libere.set(v, q); }, sortedSetRemove: async (k, v) => { libere.delete(v); },
	getSortedSetRange: async (k, a, z) => [...libere.keys()].slice(a, z === -1 ? undefined : z + 1), isSetMember: async (k, v) => viste.has(v), setAdd: async (k, v) => { viste.add(v); },
	getObjectField: async (k, c) => date[c] ?? null, setObjectField: async (k, c, v) => { date[c] = v; }, deleteObjectField: async (k, c) => { delete date[c]; },
};
const pezzi = { './src/database': db, nconf: { get: () => su }, './src/user': { getUserField: async (u, c) => utenti[u][c], setUserFields: async (u, v) => { Object.assign(utenti[u], v); }, isAdministrator: async u => Number(u) === 1 } };
globalThis.nodebb = { require: n => pezzi[n] || {} };
const U = require('../server/modulo/uguali.js');
const foto = n => Buffer.concat([Buffer.from('RIFF0000WEBP'), Buffer.alloc(600, n)]);

test('due iscritti insieme ricevono due immagini diverse, e finita la scorta resta l\'iniziale', async () => {
	assert.deepEqual([await U.aggiungi(foto(1)), await U.aggiungi(foto(2)), await U.aggiungi(foto(1)), await U.aggiungi(Buffer.from('no'))], [true, true, false, false]);
	const [a, b] = await Promise.all([U.vesti(5), U.vesti(6)]);
	assert.ok(a && b && a !== b); assert.equal(utenti[5].picture, a); assert.ok(fs.existsSync(path.join(su, 'profile', 'personaggi', path.basename(a))));
	assert.deepEqual([await U.quante(), await U.vesti(7), utenti[7].picture], [0, '', '/mia.png']);
	delete utenti[5].picture; assert.equal(await U.vesti(5), '');
	await U.lascia(6); assert.equal(await U.quante(), 1);
	assert.equal(await U.aggiungi(foto(1)), false, 'una già data non rientra');
});

test('il nome del file di un personaggio è dello stesso genere di quello di una persona', async () => {
	const suo = await U.salva(foto(8));
	assert.match(suo, /\/s-[0-9a-f]{16}\.webp$/); assert.ok(fs.existsSync(path.join(su, 'profile', 'personaggi', path.basename(suo))));
	assert.ok(!viste.has(path.basename(suo)), 'non entra nella scorta');
});

test('chi cambia immagine ne prende una libera, e la sua torna a disposizione', async () => {
	await U.aggiungi(foto(3)); const prima = date[5]; const l = await U.elenco({ uid: 5, pictures: [] });
	assert.equal(l.pictures.length, 2); assert.ok(l.pictures[0].type.startsWith('scorta:'));
	const r = await U.scelta({ uid: 5, type: l.pictures[0].type });
	assert.equal(r.picture, l.pictures[0].url); assert.ok(libere.has(prima)); assert.ok(!libere.has(date[5]));
	const tenuta = utenti[5].picture; assert.equal((await U.scelta({ uid: 5, type: 'scorta:../../x' })).picture, tenuta);
});

test('"Senza personaggi" non mostra chi c\'è dentro, né sul gruppo né sul profilo', async () => {
	const g = async uid => (await U.gruppo({ req: { uid }, templateData: { group: { slug: 'senza-personaggi', members: [{ uid: 5 }, { uid: 6 }] }, posts: [1] } })).templateData;
	assert.deepEqual([(await g(0)).group.members, (await g(5)).group.members, (await g(5)).posts, (await g(1)).group.members.length], [[], [{ uid: 5 }], [], 2]);
	const p = async uid => (await U.gruppiDi({ req: { uid }, templateData: { uid: 5, groups: [{ slug: 'senza-personaggi' }, { slug: 'altro' }], counts: { groups: 2 } } })).templateData;
	assert.deepEqual([(await p(6)).groups.length, (await p(6)).counts.groups, (await p(5)).groups.length], [1, 1, 2]);
});

test('/api/personaggi dà al pulsante e al cancello della landing numero, nome e immagine, e solo i personaggi', async () => {
	const rotte = {}; let esce;
	pezzi['./src/user'].getUsersFields = async uids => uids.map(uid => ({ uid, username: `n${uid}`, userslug: `n${uid}`, picture: `/v/${uid}.webp`, aboutme: 'x' }));
	U.strade({ get: (s, f) => { rotte[s] = f; } }, () => {}, () => {}, async () => new Set([5]));
	await rotte['/api/personaggi']({}, { json: (x) => { esce = x; } });
	assert.deepEqual(esce, { persone: [{ uid: 5, username: 'n5', userslug: 'n5', picture: '/v/5.webp' }] });
});
