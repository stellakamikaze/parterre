'use strict';
// Ciò che leggono i motori di ricerca, con NodeBB finto: node --test test/motori.test.js
const test = require('node:test');
const assert = require('node:assert/strict');

const SOLO = 18;
const pezzi = {
	'./src/meta': { config: { 'personaggi:solo': SOLO } }, './src/posts': { getCidByPid: async pid => (Number(pid) === 5 ? SOLO : 6) }, nconf: { get: () => 'https://forum.esempio' },
	'./src/topics': { getTopicField: async tid => (Number(tid) === 9 ? SOLO : 6), getTopicsFields: async tids => tids.map(t => ({ cid: Number(t) === 9 ? SOLO : 6 })) },
};
globalThis.nodebb = { require: n => pezzi[n] || {} };
const M = require('../server/modulo/motori.js');

const rende = async (path, templateData = {}, metaTags = undefined) => {
	const res = { locals: { metaTags }, h: {}, set(k, v) { this.h[k] = v; } };
	await M.render({ req: { path }, res, templateData });
	return { t: templateData, h: res.h, descrizione: (res.locals.metaTags || []).filter(x => x.name === 'description').map(x => x.content) };
};

test('ogni pagina ha una descrizione sua, una sola', async () => {
	const viste = new Set();
	for (const s of ['/categories', '/recent', '/chi-siamo', '/regole', '/privacy', '/segnalazioni']) {
		const { descrizione } = await rende(s, {}, [{ name: 'description', content: 'quella di tutti' }]);
		assert.equal(descrizione.length, 1);
		assert.ok(descrizione[0].length > 60 && descrizione[0].length < 200, `${s} ${descrizione[0].length}`);
		viste.add(descrizione[0]);
	}
	assert.equal(viste.size, 6);
	const c = await rende('/category/12/ambiente', { name: 'Ambiente', description: 'Acqua, energia.', cid: 12 }, [{ name: 'description', content: 'Acqua, energia.' }]);
	assert.match(c.descrizione.join('|'), /^Acqua, energia\. Le discussioni su Parterre[^|]*$/);
	assert.deepEqual((await rende('/login')).descrizione, []);
});

test('una discussione tiene la descrizione di NodeBB, e la seconda pagina ne riceve una', async () => {
	const prima = await rende('/topic/40/x', { cid: 6, posts: [{ index: 0 }] }, [{ name: 'description', content: 'il primo messaggio' }]);
	assert.deepEqual([prima.descrizione, prima.t.apreQui, prima.t.sito], [['il primo messaggio'], true, 'https://forum.esempio']);
	const poi = await rende('/topic/40/x', { cid: 6, posts: [{ index: 25 }] }, []);
	assert.deepEqual([poi.descrizione.length, poi.t.apreQui], [1, false]);
});

test('"Solo persone" resta fuori: noindex, niente mappa, niente robot delle IA', async () => {
	assert.match((await rende('/topic/9/x', { cid: SOLO, posts: [] })).h['x-robots-tag'], /noindex/);
	assert.equal((await rende('/topic/40/x', { cid: 6, posts: [] })).h['x-robots-tag'], undefined);
	assert.deepEqual((await M.sezioni({ categories: [{ slug: '-1/world' }, { slug: '6/ia' }, { slug: `${SOLO}/solo-persone` }] })).categories, [{ slug: '6/ia' }]);
	assert.deepEqual((await M.discussioni({ topics: [{ tid: 9 }, { tid: 40 }] })).topics, [{ tid: 40 }]);
	const passa = (path, ua) => new Promise((si) => { M.porta({ path, headers: { 'user-agent': ua } }, { status: s => ({ type: () => ({ send: () => si(s) }) }) }, x => si(x || 'passa')); });
	for (const s of [`/category/${SOLO}/solo-persone`, `/category/${SOLO}.rss`, '/topic/9/x', '/topic/9.rss', '/api/topic/9', '/api/v3/topics/9', '/post/5', '/api/v3/posts/5', '/TOPIC/9/x', '/Category/18']) {
		assert.equal(await passa(s, 'Mozilla/5.0 (compatible; Claude-SearchBot/1.0)'), 403, s);
		assert.equal(await passa(s, 'Mozilla/5.0 Firefox/140'), 'passa', s);
	}
	assert.equal(await passa('/topic/40/x', 'GPTBot'), 'passa');
	assert.equal(await passa('/topic/9/x', 'Mozilla/5.0 (compatible; Googlebot/2.1)'), 'passa');
	const vede = (path, ua, data) => new Promise((si) => { M.porta({ path, headers: { 'user-agent': ua } }, {}, async () => { await null; si((await M.legge(data)).allowed); }); });
	for (const ua of ['GPTBot/1.2', 'Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)', 'Mozilla/5.0 (compatible; bingbot/2.0)', 'Google-InspectionTool/1.0', 'Feedfetcher-Google']) {
		assert.deepEqual(await vede('/recent', ua, { cid: [6, SOLO, String(SOLO)], allowed: [true, true, true] }), [true, false, false], ua);
		assert.deepEqual(await vede('/recent', ua, { cid: SOLO, privilege: ['read', 'find'], allowed: [true, true] }), [false, false], ua);
	}
	assert.deepEqual(await vede('/recent', 'Mozilla/5.0 Firefox/140', { cid: [6, SOLO], allowed: [true, true] }), [true, true]);
	const mappa = (await M.pagine({ urls: [] })).urls.map(x => x.url);
	for (const s of ['/chi-siamo', '/regole']) { assert.ok(mappa.includes(s), s); }
	assert.ok(!(await M.pagine({ urls: [] })).urls.some(x => /users|groups|chi-scrive/.test(x.url)));
});
