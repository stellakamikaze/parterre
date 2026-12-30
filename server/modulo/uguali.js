'use strict';

/* Persone e personaggi uguali alla vista, finché non si preme il pulsante. Disegno: docs/ASPETTO.md, "Chi è chi".
 *   scorta   chi si iscrive non può caricare immagini: con la sola iniziale si riconoscerebbe subito. Riceve un'immagine dello stesso genere di quelle dei personaggi, una sola per persona, e può cambiarla con un'altra della scorta
 *   pagine   gli elenchi che contengono solo persone o solo personaggi: qui si svuotano
 */
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const nodebb = globalThis.nodebb || require.main;
const db = nodebb.require('./src/database');
const user = nodebb.require('./src/user');
const nconf = nodebb.require('nconf');

const LIBERE = 'personaggi:scorta'; // file -> quando è arrivato
const DATE = 'personaggi:scorta:di'; // uid -> file
const VISTE = 'personaggi:scorta:viste'; // tutti i file mai entrati: uno già dato non rientra a ogni pubblicazione
const CARTELLA = '/assets/uploads/profile/personaggi/';
const SENZA = 'senza-personaggi';
const SCELTA = 8;

let fila = Promise.resolve(); // uno alla volta: due iscritti nello stesso momento non prendono la stessa immagine
const inFila = fai => (fila = fila.then(fai, fai));

const eWebp = foto => foto.length >= 500 && foto.length <= 200000 && foto.toString('latin1', 0, 4) === 'RIFF' && foto.toString('latin1', 8, 12) === 'WEBP';
const quante = () => db.sortedSetCard(LIBERE);

/* Il nome del file si legge nel codice della pagina: lo stesso genere per persone e personaggi, senza nick né numeri. */
const nomeDi = foto => `s-${crypto.createHash('sha256').update(foto).digest('hex').slice(0, 16)}.webp`;
async function salva(foto) {
	const nome = nomeDi(foto);
	await fs.promises.writeFile(path.join(nconf.get('upload_path'), 'profile', 'personaggi', nome), foto);
	return CARTELLA + nome;
}

async function aggiungi(foto) {
	const nome = nomeDi(foto);
	if (!eWebp(foto) || await db.isSetMember(VISTE, nome)) {
		return false;
	}
	await salva(foto);
	await db.setAdd(VISTE, nome);
	await db.sortedSetAdd(LIBERE, Date.now(), nome);
	return true;
}

/* Dà a una persona l'immagine chiesta, o la più vecchia della scorta. Quella di prima torna libera. A scorta finita resta l'iniziale. */
const dai = (uid, voluta) => inFila(async () => {
	const libere = await db.getSortedSetRange(LIBERE, 0, -1);
	const nome = voluta ? libere.find(x => x === voluta) : libere[0];
	if (!nome) {
		return '';
	}
	const prima = await db.getObjectField(DATE, uid);
	await db.sortedSetRemove(LIBERE, nome);
	await db.setObjectField(DATE, uid, nome);
	if (prima) {
		await db.sortedSetAdd(LIBERE, Date.now(), prima);
	}
	await user.setUserFields(uid, { picture: CARTELLA + nome, uploadedpicture: CARTELLA + nome });
	return CARTELLA + nome;
});

const lascia = uid => inFila(async () => {
	const nome = await db.getObjectField(DATE, uid);
	if (nome) {
		await db.deleteObjectField(DATE, uid);
		await db.sortedSetAdd(LIBERE, Date.now(), nome);
	}
});

/* Chi non ha un'immagine ne riceve una: alla conferma dell'email, e quando la scorta si riempie. */
async function vesti(uid) {
	return Number(uid) > 0 && !await user.getUserField(uid, 'picture') ? dai(uid) : '';
}

// La finestra "Cambia immagine" del profilo.
async function elenco(data) {
	const libere = await db.getSortedSetRange(LIBERE, 0, SCELTA - 1);
	libere.forEach(nome => data.pictures.push({ type: `scorta:${nome}`, url: CARTELLA + nome, text: 'Usa questa' }));
	return data;
}
async function scelta(data) {
	const [genere, nome] = String(data.type || '').split(':');
	if (genere === 'scorta') {
		data.picture = await dai(data.uid, nome) || await user.getUserField(data.uid, 'picture');
	}
	return data;
}

// Nel gruppo "Senza personaggi" ci sono solo persone: chi ci sta dentro lo vede solo lui, e chi amministra.
async function gruppo(data) {
	const { req, templateData: t } = data;
	if (await user.isAdministrator(req.uid)) {
		return data;
	}
	if (t.group && t.group.slug === SENZA) {
		t.group.members = (t.group.members || []).filter(u => Number(u.uid) === Number(req.uid));
		t.posts = [];
	}
	if (t.users && String(req.params && req.params.slug) === SENZA) {
		t.users = t.users.filter(u => Number(u.uid) === Number(req.uid));
	}
	(Array.isArray(t.groups) ? t.groups : []).forEach((g) => { g.members = []; g.truncated = false; });
	return data;
}
async function gruppiDi(data) {
	const { req, templateData: t } = data;
	if (Number(t.uid) !== Number(req.uid) && !await user.isAdministrator(req.uid)) {
		t.groups = (t.groups || []).filter(g => g && g.slug !== SENZA);
		if (t.counts) {
			t.counts.groups = t.groups.length;
		}
	}
	return data;
}

/* Le strade che dividono i due. /api/personaggi resta: la leggono il pulsante e il cancello della landing. */
function strade(router, setupPageRoute, buildBreadcrumbs, personaggi) {
	const breve = async uids => (await user.getUsersFields(uids, ['uid', 'username', 'userslug', 'picture', 'aboutme', 'postcount', 'lastposttime'])).filter(u => u && u.username && u.userslug);
	router.get('/api/personaggi', async (req, res) => {
		res.json({ persone: (await breve([...await personaggi()])).map(({ uid, username, userslug, picture }) => ({ uid, username, userslug, picture })) }); // il cancello usa anche l'immagine, per i volti del grafo
	});
	router.get('/personaggi', (req, res) => res.redirect('/chi-scrive'));
	// L'elenco di NodeBB mostra anche chi non ha confermato l'email, e ha solo l'iniziale. Resta a chi amministra. Con una ricerca lo usano le menzioni e i filtri.
	router.get(['/users', '/api/users'], async (req, res, next) => {
		if (req.query.query || await user.isAdministrator(req.uid)) {
			return next();
		}
		return req.path.startsWith('/api/') ? res.set('X-Redirect', encodeURIComponent('/chi-scrive')).status(200).json('/chi-scrive') : res.redirect('/chi-scrive');
	});
	setupPageRoute(router, '/chi-scrive', [], async (req, res) => {
		const persone = (await breve(await db.getSortedSetRevRange('users:postcount', 0, 499))).filter(u => Number(u.postcount) > 0)
			.sort((a, b) => Number(b.lastposttime) - Number(a.lastposttime)).map(u => ({ ...u, chi: u.aboutme || '', messaggi: Number(u.postcount) }));
		res.render('chi-scrive', { title: 'Chi scrive', persone, quanti: persone.length, breadcrumbs: buildBreadcrumbs([{ text: 'Chi scrive' }]) });
	});
}

module.exports = { aggiungi, salva, dai, lascia, vesti, quante, elenco, scelta, gruppo, gruppiDi, strade, eWebp, CARTELLA };
