'use strict';
// Che cosa conta il forum oltre alle visite, con una pagina finta: node --test test/conta.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { runInNewContext } = require('node:vm');

const CODICE = readFileSync(join(__dirname, '../server/modulo/static/js/conta.js'), 'utf8');

async function apre({ pathname = '/', referrer = '', type = 'navigate', io = {} } = {}) {
	const contati = []; const ascolta = {}; const chiesti = [];
	const window = { plausible: (che, { props }) => contati.push([che, { ...props }]) };
	runInNewContext(CODICE, {
		window, Date, location: { origin: 'https://f', pathname }, performance: { getEntriesByType: () => [{ type }] },
		document: { referrer, addEventListener: (e, f) => { ascolta[e] = f; } },
		fetch: async (s) => { chiesti.push(s); return { ok: true, json: async () => io }; },
	});
	await new Promise(setImmediate);
	return { contati, ascolta, chiesti };
}

test('l\'iscrizione riuscita si conta una volta, solo per un account nato adesso', async () => {
	const da = 'https://f/register/complete'; const nato = { uid: 9, joindate: Date.now() - 5000 };
	assert.deepEqual((await apre({ referrer: da, io: nato })).contati, [['Iscrizione: riuscita', { da: 'forum' }]]);
	for (const x of [{ referrer: da, io: { uid: 9, joindate: Date.now() - 86400000 } }, { referrer: da, io: { uid: 0 } }, { referrer: da, io: nato, type: 'reload' }, { referrer: 'https://f/', io: nato }, { referrer: 'https://altro/register/complete', io: nato }]) {
		assert.deepEqual((await apre(x)).contati, []);
	}
	assert.deepEqual((await apre()).chiesti, [], 'chi passa non chiede niente in più');
});

test('si contano l\'inizio dell\'iscrizione e i link del Computer Club, e niente di ciò che si scrive', async () => {
	const { contati, ascolta } = await apre({ pathname: '/register' });
	ascolta.input({ target: { value: 'segreto' } }); ascolta.input({ target: { value: 'segreto' } });
	ascolta.click({ target: { closest: () => null } });
	ascolta.click({ target: { closest: () => ({ dataset: { club: 'Computer Club' } }) } });
	assert.deepEqual(contati, [['Iscrizione: inizio', { da: 'forum' }], ['Computer Club: apri', { progetto: 'Computer Club', da: 'forum' }]]);
	const altrove = await apre({ pathname: '/search' }); altrove.ascolta.input({});
	assert.deepEqual(altrove.contati, []);
});

test('ogni evento ha il suo obiettivo in Plausible, con lo stesso nome', () => {
	const sql = readFileSync(join(__dirname, '../server/obiettivi.sql'), 'utf8');
	const landing = readFileSync(join(__dirname, '../server/cancello/landing/landing.js'), 'utf8');
	const nomi = new Set([...(CODICE + landing).matchAll(/\bconta\('([^']+)'/g)].map(x => x[1]));
	assert.equal(nomi.size, 5);
	for (const n of nomi) { assert.ok(sql.includes(`'${n}'`), n); }
});
