'use strict';
// La strada della vetrina nel modulo, con NodeBB finto: node --test test/modulo.test.js
const test = require('node:test');
const assert = require('node:assert/strict');

test('il programma lascia il grafo dei rapporti, il cancello lo legge, e una forma sbagliata non entra', async () => {
	const archivio = {}; const rotte = {}; const dette = [];
	const helpers = { formatApiResponse: (c, res) => { dette.push(c); } };
	const pezzi = {
		'./src/database': { setObjectField: async (k, f, v) => { archivio[k + f] = v; }, getObjectField: async (k, f) => archivio[k + f] ?? null },
		'./src/groups': { isMember: async uid => uid === 7 }, './src/posts': {}, './src/meta': { config: {} },
		'./src/routes/helpers': { setupApiRoute: (r, metodo, strada, mezzi, fai) => { rotte[`${metodo} ${strada}`] = { mezzi, fai }; }, setupPageRoute: () => {} },
		'./src/controllers/helpers': {},
	};
	globalThis.nodebb = { require: n => pezzi[n] || {} };
	const M = require('../server/modulo/library.js');
	await M.api({ router: {}, middleware: { ensureLoggedIn: null }, helpers });
	await M.pagine({ router: { get: (strada, fai) => { rotte[`get ${strada}`] = { fai }; } } });
	const chiede = async () => { let x; await rotte['get /api/vetrina'].fai({}, { json: (v) => { x = v; } }); return x; };
	const { mezzi, fai } = rotte['put /personaggi/vetrina'];
	assert.deepEqual(await chiede(), { rete: null, iscrizioni: true });
	let passa = 0;
	await mezzi[1]({ uid: 8 }, {}, () => { passa++; }); await mezzi[1]({ uid: 7 }, {}, () => { passa++; });
	assert.deepEqual([passa, dette], [1, [403]]);
	const rete = { fermi: [['Teo', 'Dalia', 1]], fatti: [] };
	await fai({ body: { rete: { ...rete, altro: 'x' } } }, {});
	for (const x of [undefined, 'x', { fermi: [] }, { fermi: [], fatti: 'x' }, { fermi: [], fatti: ['x'.repeat(200001)] }]) { await fai({ body: { rete: x } }, {}); }
	assert.deepEqual(dette, [403, 200, 400, 400, 400, 400, 400]);
	assert.deepEqual(await chiede(), { rete, iscrizioni: true });
	Object.assign(pezzi['./src/meta'].config, { 'personaggi:si-visibile': 0, registrationType: 'disabled' });
	assert.deepEqual(await chiede(), { chiuso: true, iscrizioni: false });
});

test(`una pagina che è un articolo ha una testa sua, con una sola immagine; le altre pagine tengono quella del forum`, async () => {
	const M = require('../server/modulo/library.js');
	const nome = 'un-articolo';
	const articolo = { headline: 'Un articolo', alternativeHeadline: 'Di prova', description: 'Che cosa dice', url: `https://forum.stellakamikaze.org/${nome}`, image: 'https://forum.stellakamikaze.org/x.jpg', author: { name: 'Ada', url: 'https://esempio.it/' }, datePublished: '2026-12-01', dateModified: '2026-12-02' };
	const forum = () => ({ metaTags: [{ name: 'viewport', content: 'x' }, { property: 'og:image', content: 'forum.jpg' }, { property: 'og:image:url', content: 'forum.jpg' }, { name: 'description', content: 'forum' }], linkTags: [{ rel: 'icon', href: 'x' }] });
	const t = (await M.testa({ res: { locals: { articolo } }, templateData: forum() })).templateData;
	const di = n => t.metaTags.filter(x => (x.name || x.property) === n).map(x => x.content);
	assert.deepEqual([di('viewport'), di('og:image'), di('og:image:url'), di('description'), di('og:type')], [['x'], [articolo.image], [], [articolo.description], ['article']]);
	assert.deepEqual(t.linkTags.map(x => x.rel + ' ' + x.href), ['icon x', `canonical https://forum.stellakamikaze.org/${nome}`]);
	assert.ok(t.metaTags.every(x => typeof x.content === 'string'));
	assert.deepEqual((await M.testa({ res: { locals: {} }, templateData: forum() })).templateData, forum());
});
