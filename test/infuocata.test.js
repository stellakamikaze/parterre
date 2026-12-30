'use strict';
// La discussione più infuocata, con NodeBB finto: node --test test/infuocata.test.js
const test = require('node:test');
const assert = require('node:assert/strict');

const ORA = 1e12; const MIN = 60000; const ORE = 60 * MIN;
let messaggi = [];
const pezzi = {
	'./src/database': { getSortedSetRevRangeByScore: async (k, a, n, su, da) => messaggi.filter(m => m.timestamp >= da).map(m => m.pid) },
	'./src/posts': { getPostsFields: async pids => pids.map(p => messaggi.find(m => m.pid === Number(p)) || { pid: 0 }), getPostField: async pid => messaggi.find(m => m.pid === pid).content },
	'./src/topics': { getTopicFields: async tid => ({ tid, title: `Tema ${tid}`, slug: `${tid}/tema`, cid: tid === 9 ? 14 : 2 }) },
	'./src/categories': { getCategoryFields: async () => ({ name: 'Bar', slug: '2/bar' }) },
	'./src/privileges': { topics: { filterTids: async (p, tids) => tids.filter(t => t !== 8) } },
	'./src/user': { getUsersFields: async uids => uids.map(uid => ({ uid, username: `n${uid}` })) },
};
globalThis.nodebb = { require: n => pezzi[n] || {} };
const { frase } = require('../server/modulo/infuocata.js');
const nuova = () => { delete require.cache[require.resolve('../server/modulo/infuocata.js')]; return require('../server/modulo/infuocata.js').infuocata(14, new Set(loro), ORA); };
let loro = [1, 2, 3, 4, 5, 6];
const m = (pid, tid, uid, toPid, fa, altro) => ({ pid, tid, uid, toPid, timestamp: ORA - fa, content: `testo ${pid}`, ...altro });

test('due che si rispondono battono una fila di pareri, e la frase è l\'ultima del duello', async () => {
	messaggi = [1, 2, 3, 4, 5, 6].map(i => m(i, 1, i, 0, 5 * ORE)).concat([m(11, 2, 1, 0, 9 * ORE), m(12, 2, 2, 11, 8 * ORE), m(13, 2, 1, 12, 7 * ORE), m(14, 2, 3, 0, ORE)]);
	const x = await nuova();
	assert.deepEqual([x.slug, x.messaggi, x.autori, x.volte, x.pid, x.chi.username, x.due.map(u => u.uid), x.periodo], ['2/tema', 4, 3, 2, 13, 'n1', [1, 2], 'delle ultime 24 ore']);
});

test('la frase in evidenza è solo di un personaggio, anche se il duello è con una persona', async () => {
	messaggi = [m(1, 2, 1, 0, 9 * ORE), m(2, 2, 7, 1, 8 * ORE), m(3, 2, 1, 2, 7 * ORE), m(4, 2, 7, 3, 6 * ORE), m(5, 2, 3, 0, 5 * ORE)];
	let x = await nuova();
	assert.deepEqual([x.pid, x.chi.uid, x.due.map(u => u.uid)], [3, 1, [1, 7]], 'del duello, la frase del personaggio');
	loro = [3]; x = await nuova();
	assert.deepEqual([x.pid, x.chi.uid], [5, 3], 'due persone che litigano: la frase di un personaggio lì accanto');
	loro = []; x = await nuova();
	assert.deepEqual([x.slug, x.pid, x.frase, x.chi], ['2/tema', 0, '', null], 'nessun personaggio: la discussione resta, senza frase');
	loro = [1, 2, 3, 4, 5, 6];
});

test('restano fuori "Solo persone", le sezioni chiuse, i messaggi tolti e chi parla da solo', async () => {
	const duello = tid => [m(tid * 10, tid, 1, 0, ORE), m(tid * 10 + 1, tid, 2, tid * 10, ORE), m(tid * 10 + 2, tid, 1, tid * 10 + 1, ORE)];
	messaggi = [...duello(9), ...duello(8), ...duello(7).map(x => ({ ...x, deleted: 1 })), m(61, 6, 5, 0, ORE), m(62, 6, 5, 61, ORE), m(51, 5, 1, 0, ORE), m(52, 5, 2, 51, ORE)];
	assert.equal((await nuova()).slug, '5/tema');
});

test('un messaggio appena scritto conta ma non si cita, e senza niente oggi vale la settimana', async () => {
	messaggi = [m(1, 3, 1, 0, 30 * MIN), m(2, 3, 2, 1, 2 * MIN)];
	assert.deepEqual([(await nuova()).pid, (await nuova()).messaggi], [1, 2]);
	messaggi = [m(1, 3, 1, 0, 50 * ORE), m(2, 3, 2, 1, 49 * ORE)];
	assert.equal((await nuova()).periodo, 'degli ultimi sette giorni');
	messaggi = [];
	assert.equal(await nuova(), null);
});

test('la frase perde citazioni, segni e indirizzi, e si taglia a parola intera', () => {
	assert.equal(frase('> citato\n**No**, leggi [qui](https://x.it/a) e https://y.it/b, nome_utente'), 'No, leggi qui e nome_utente');
	assert.equal(frase('uno due tre quattro', 9), 'uno due…');
	assert.equal(frase('chi non osava dire di no\n\nIo con te ho chiuso.\nBasta\n'), 'chi non osava dire di no. Io con te ho chiuso. Basta');
	assert.equal(frase('Ha detto "basta."\nE poi?'), 'Ha detto "basta." E poi?');
});
