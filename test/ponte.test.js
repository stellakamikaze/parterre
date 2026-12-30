'use strict';
// Il ponte verso la newsletter, con NodeBB e Ghost finti: node --test test/ponte.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const P = require('../server/modulo/ponte.js');

const NL = [{ id: 'a', slug: 'default-newsletter', status: 'active' }, { id: 'b', slug: 'arturo', status: 'active' }, { id: 'c', slug: 'altra', status: 'active' }];
const mondo = (membri = [], stato = 0) => {
	const persone = {
		2: { email: 'si@esempio.it', 'email:confirmed': 1, newsletter: 9 },
		3: { email: 'no@esempio.it', 'email:confirmed': 1, newsletter: 0 },
		4: { email: 'attesa@esempio.it', 'email:confirmed': 0, newsletter: 9 },
		5: { email: 'gia@esempio.it', 'email:confirmed': 1, newsletter: 9, 'newsletter:portata': 7 },
	};
	const config = {};
	const db = {
		getObjectField: async (k, c) => config[c] ?? null,
		getSortedSetRange: async () => Object.keys(persone),
		getObjectsFields: async (k, campi) => k.map(x => Object.fromEntries(campi.map(c => [c, persone[x.split(':')[1]][c] ?? null]))),
		setObjectField: async (k, c, v) => { persone[k.split(':')[1]][c] = v; },
	};
	const scritte = []; const righe = [];
	const prendi = async (url, { method, body }) => {
		const u = new URL(url);
		if (method !== 'GET') {
			if (stato) { return { ok: false, status: stato }; }
			scritte.push([method, u.pathname, JSON.parse(body).members[0]]);
			return { ok: true, json: async () => ({}) };
		}
		return { ok: true, json: async () => (u.pathname.includes('newsletters') ? { newsletters: NL } : { members: membri.filter(m => u.searchParams.get('filter') === `email:'${m.email}'`) }) };
	};
	return { db, persone, config, scritte, righe, giro: () => P.giro(db, P.ghost({ id: 'x', segreto: 'ab', base: 'https://esempio.it', prendi }), r => righe.push(r)) };
};

test('va in Ghost solo chi ha detto sì e ha confermato, una volta sola', async () => {
	const m = mondo();
	assert.equal(await m.giro(), 1);
	assert.deepEqual(m.scritte, [['POST', '/ghost/api/admin/members/', { email: 'si@esempio.it', newsletters: [{ id: 'a' }, { id: 'b' }], labels: [{ name: 'parterre' }] }]]);
	assert.equal(await m.giro(), 0);
	assert.equal(m.scritte.length, 1);
	assert.ok(!m.righe.join().includes('@'));
});

test('spenta dal pannello non porta nessuno, e chi l\'ha chiesta aspetta', async () => {
	const m = mondo();
	m.config['personaggi:si-newsletter'] = 0;
	assert.equal(await m.giro(), 0);
	assert.equal(m.scritte.length, 0);
	m.config['personaggi:si-newsletter'] = 1;
	assert.equal(await m.giro(), 1);
});

test('chi è già in Ghost tiene le sue newsletter e le sue etichette', async () => {
	const m = mondo([{ id: 'm1', email: 'si@esempio.it', newsletters: [{ id: 'c' }], labels: [{ name: 'vecchia' }] }]);
	await m.giro();
	assert.deepEqual(m.scritte, [['PUT', '/ghost/api/admin/members/m1/', { newsletters: [{ id: 'c' }, { id: 'a' }, { id: 'b' }], labels: [{ name: 'vecchia' }, { name: 'parterre' }] }]]);
});

test('se Ghost non risponde si riprova, se rifiuta l\'indirizzo no', async () => {
	const giu = mondo([], 503);
	await assert.rejects(giu.giro(), /503/);
	assert.ok(!giu.persone[2]['newsletter:portata']);
	const rifiuta = mondo([], 422);
	assert.equal(await rifiuta.giro(), 0);
	assert.ok(rifiuta.persone[2]['newsletter:portata'] < 0);
});

test('il gettone è firmato con il segreto in esadecimale', () => {
	const [testa, corpo, firma] = P.gettone('chiave', '00ff', 1000).split('.');
	assert.deepEqual(JSON.parse(Buffer.from(corpo, 'base64url')), { iat: 1000, exp: 1300, aud: '/admin/' });
	assert.equal(firma, crypto.createHmac('sha256', Buffer.from('00ff', 'hex')).update(`${testa}.${corpo}`).digest('base64url'));
});
