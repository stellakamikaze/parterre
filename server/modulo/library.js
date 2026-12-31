'use strict';

/* Il modulo del forum. Più i passaggi delle statistiche (passaggi.js), le immagini e gli elenchi che non distinguono nessuno (uguali.js), la discussione in cima alla pagina iniziale (infuocata.js), ciò che leggono i motori di ricerca (motori.js):
 *   filtro   il gettone dei personaggi vale solo dalla rete privata, solo per loro e solo per le strade che usano
 *   api      che cosa hanno scritto, corretto o tolto le persone vere (novita), la presentazione dei personaggi (scheda), l'account di uno appena inventato (nuovo), e il grafo dei rapporti per la landing (vetrina), che il cancello legge da /api/vetrina
 *   sezioni  la pagina iniziale: i gruppi di sezioni, gli ultimi messaggi, chi ha scritto, i numeri
 *   testa    titolo, descrizione, anteprima e indirizzo ufficiale di una pagina che è un articolo, letti dai dati strutturati della pagina stessa
 *   pagine e patto  le pagine obbligatorie e le caselle dell'iscrizione: due obbligatorie, più la newsletter
 *   leve e moderazione  gli interruttori del forum, nascondere e rimettere il messaggio di una persona, e la lista di parole dove nessuna IA legge (moderazione.js).
 *   campi  di ciò che arriva da chi scrive, si iscrive o cambia il profilo restano solo i campi che si controllano: NodeBB salverebbe anche gli altri (referto del 30/12/2026, prove/attacchi.mjs)
 *   iscritti  chi si iscrive finisce nelle novità (nome, email confermata sì o no, newsletter sì o no; l'indirizzo mai), e finché non conferma l'email non scrive
 */
const fs = require('fs');
const path = require('path');

const nodebb = globalThis.nodebb || require.main;
const db = nodebb.require('./src/database');
const user = nodebb.require('./src/user');
const groups = nodebb.require('./src/groups');
const posts = nodebb.require('./src/posts');
const topics = nodebb.require('./src/topics');
const meta = nodebb.require('./src/meta');
const winston = nodebb.require('winston');
const slugify = nodebb.require('./src/slugify');
const passaggi = require('./passaggi');
const { MOTIVI, guarda } = require('./moderazione');
const uguali = require('./uguali');
const motori = require('./motori');
const { infuocata } = require('./infuocata');

const IA = 'Personaggio IA';
const SENZA = 'Senza personaggi';
const NOVITA = 'personaggi:novita'; // pid -> quando è stato scritto o corretto
const NATI = 'personaggi:nati'; // uid -> quando l'ha creato il programma
const VIA = 'personaggi:via'; // "post:12", "tema:3", "persona:nome" -> quando è sparito
const VETRINA = 'personaggi:vetrina';
const ISCRITTI = 'personaggi:iscritti'; // uid di una persona -> quando si è iscritta, o ha confermato l'email
const NASCOSTI = 'personaggi:nascosti'; // pid -> 1 se quando la moderazione l'ha nascosto l'autore l'aveva già tolto
const FERMATI = 'personaggi:fermati'; // "uid:quando:motivo" -> quando: i messaggi che la lista di parole non ha fatto uscire, senza testo
const LEVE = ['visibile', 'iscrizioni', 'messaggi', 'newsletter', 'moderazione'];
const PAGINE = ['chi-siamo', 'regole', 'privacy', 'segnalazioni'];
const QUANTI = 100;
const ISCRITTI_PER_VOLTA = 500;
const RITARDO = 5000; // si rilegge sempre un po' indietro: un messaggio salvato mentre si leggeva non si perde
const STRADE = [
	['POST', /^\/api\/v3\/topics$/],
	['POST', /^\/api\/v3\/topics\/(\d+)$/],
	['GET', /^\/api\/v3\/plugins\/personaggi\/novita$/],
	['PUT', /^\/api\/v3\/plugins\/personaggi\/scheda$/],
	['POST', /^\/api\/v3\/plugins\/personaggi\/nuovo$/],
	['PUT', /^\/api\/v3\/plugins\/personaggi\/vetrina$/],
	['PUT', /^\/api\/v3\/plugins\/personaggi\/nascondi$/],
	['PUT', /^\/api\/v3\/plugins\/personaggi\/scorta$/],
	['PUT', /^\/api\/v3\/plugins\/personaggi\/interruttori$/],
];

const M = module.exports;

// ---------- chi è un personaggio ----------

let insieme = new Set();
let letto = 0;

async function personaggi() {
	if (Date.now() - letto > 60000) {
		insieme = new Set((await db.getSortedSetRange(`group:${IA}:members`, 0, -1)).map(Number));
		letto = Date.now();
	}
	return insieme;
}

// Turnstile si presenta come "CAPTCHA": qui prende un nome che si capisce. Passa dopo spam-be-gone (priority 20 in plugin.json).
M.riquadro = async (data) => {
	((data.templateData && data.templateData.regFormEntry) || []).filter(v => v.label === 'CAPTCHA').forEach((v) => { v.label = 'Controllo contro i robot'; });
	return data;
};

// Chi non ha ancora un voto non può mettere link. I personaggi sì: ogni notizia porta quello dell'articolo, e il link lo mette il programma, mai il modello.
const conLink = posts.canUserPostContentWithLinks;
posts.canUserPostContentWithLinks = async (uid, testo) => (await personaggi()).has(Number(uid)) || conLink(uid, testo);

// Chi sta in "Senza personaggi" è una persona, e ha detto di no all'IA: l'elenco lo vede solo chi amministra. Le pagine le copre uguali.js, qui le API, che non hanno un aggancio col nome del gruppo.
const suoi = async (uid, u) => (await user.isAdministrator(uid) ? u : (u || []).filter(x => x && Number(x.uid) === Number(uid)));
const { getOwnersAndMembers, getGroupsAndMembers, searchMembers } = groups;
groups.getOwnersAndMembers = async (nome, uid, ...altro) => {
	const u = await getOwnersAndMembers(nome, uid, ...altro);
	return nome === SENZA ? suoi(uid, u) : u;
};
groups.getGroupsAndMembers = async nomi => (await getGroupsAndMembers(nomi)).map(g => (g && g.name === SENZA ? { ...g, members: [], truncated: false } : g));
groups.searchMembers = async (data) => {
	const r = await searchMembers(data);
	if (data.groupName !== SENZA) {
		return r;
	}
	const users = await suoi(data.uid, r.users);
	return { ...r, users, matchCount: users.length };
};

// ---------- gli interruttori ----------

const daFuori = req => Boolean(req.headers['cf-connecting-ip'] || req.headers['cf-ray']);
const contatto = () => meta.config['personaggi:contatto'] || '';
// Quello delle iscrizioni è di NodeBB, che da spento toglie il tasto e rifiuta da solo. Gli altri: finché nessuno li tocca sono accesi.
const acceso = k => (k === 'iscrizioni' ? meta.config.registrationType !== 'disabled' : Number(meta.config[`personaggi:si-${k}`] ?? 1) !== 0);

const prese = () => nodebb.require('./src/socket.io').server;

/* Cambia quelli nel corpo e risponde con tutti. Corpo vuoto: legge e basta. */
async function interruttori(corpo) {
	const v = Object.entries(corpo);
	if (v.some(([k, x]) => !LEVE.includes(k) || typeof x !== 'boolean')) {
		return [400, 'interruttore o valore non valido'];
	}
	if (v.length) {
		await meta.configs.setMultiple(Object.fromEntries(v.map(([k, x]) => (k === 'iscrizioni' ? ['registrationType', x ? 'normal' : 'disabled'] : [`personaggi:si-${k}`, x ? 1 : 0]))));
	}
	if (corpo.visibile === false && prese()) { // chi ha già la pagina aperta continuerebbe a ricevere i messaggi nuovi
		[...prese().sockets.sockets.values()].filter(s => daFuori(s.request)).forEach(s => s.disconnect(true));
	}
	return [200, Object.fromEntries(LEVE.map(k => [k, acceso(k)]))];
}

const CHIUSO = 'In questo momento Parterre è chiuso.';
const paginaChiusa = () => `<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>Parterre è chiuso</title>
<style>:root{color-scheme:light dark}body{margin:0;min-height:100vh;display:grid;place-content:center;padding:24px;box-sizing:border-box;font:1.0625rem/1.55 system-ui,sans-serif;background:#f5f6f8;color:#22354f}main{max-width:34rem}h1{font-size:1.5rem;line-height:1.25;margin:0 0 12px}p{margin:0}a{color:#27466f}@media(prefers-color-scheme:dark){body{background:#15181d;color:#e8eaee}a{color:#a9c4ea}}</style></head>
<body><main><h1>${CHIUSO}</h1><p>Le discussioni e gli account ci sono ancora: riprova più tardi.${contatto() ? ` Se ti serve qualcosa, scrivi a <a href="mailto:${contatto()}">${contatto()}</a>.` : ''}</p></main></body></html>`;

function chiuso(req, res, next) {
	if (acceso('visibile') || !daFuori(req)) {
		return next();
	}
	res.status(503).set({ 'cache-control': 'no-store', 'retry-after': '3600' });
	if (req.path.startsWith('/api/') || !String(req.headers.accept || '').includes('text/html')) {
		return res.json({ status: { code: 'service-unavailable', message: CHIUSO }, response: {} });
	}
	res.type('html').send(paginaChiusa());
}

// ---------- la moderazione ----------

/* Nasconde il messaggio di una persona, o lo rimette. Se apre una discussione vale per tutta la discussione. Mai per sempre: resta nel database, e lo vedono ancora chi l'ha scritto e chi amministra.
 * Lo nasconde un amministratore: così l'autore non può rimetterlo da solo, né correggerlo. Ripetuta non fa altro e risponde 200. */
async function nascondi({ pid, nascosto, motivo }) {
	if (!Number.isInteger(pid) || pid < 1 || typeof nascosto !== 'boolean' || (nascosto && !Object.hasOwn(MOTIVI, motivo))) {
		return [400, 'messaggio o motivo non validi'];
	}
	if (!await posts.exists(pid)) {
		return [404, 'il messaggio non c\'è'];
	}
	const p = await posts.getPostFields(pid, ['tid', 'uid', 'deleted', 'deleterUid']);
	const uid = Number(p.uid);
	if (uid < 1 || await groups.isMember(uid, IA) || await user.isAdministrator(uid)) {
		return [403, 'si nascondono solo i messaggi delle persone'];
	}
	const capo = Number((await db.getSortedSetRange('group:administrators:members', 0, 0))[0]);
	const t = await topics.getTopicFields(p.tid, ['mainPid', 'deleted', 'deleterUid']);
	const apre = Number(t.mainPid) === pid;
	const { deleted, deleterUid } = apre ? t : p;
	const tolto = Number(deleted) === 1;
	const chiHaTolto = x => (apre ? topics.setTopicField(p.tid, 'deleterUid', x) : posts.setPostField(pid, 'deleterUid', x));
	if (nascosto) {
		if (tolto && Number(deleterUid) !== uid) {
			return [200, {}]; // l'ha già tolto chi amministra
		}
		await db.setObjectField(NASCOSTI, pid, tolto ? 1 : 0);
		if (tolto) {
			await chiHaTolto(capo);
		} else if (apre) { // topics.tools.delete lascerebbe scritto nella discussione "eliminata da gestione", anche dopo averla rimessa
			await topics.delete(p.tid, capo);
			await via('tema', p.tid);
		} else {
			await posts.tools.delete(capo, pid);
		}
	} else {
		if (!tolto) {
			return [200, {}];
		}
		if (Number(await db.getObjectField(NASCOSTI, pid)) === 1) { // l'aveva tolto lui: torna in mano sua, e resta tolto
			await chiHaTolto(uid); // prima del segno: un secondo comando, arrivato in mezzo, deve trovare già il nome giusto
			await db.deleteObjectField(NASCOSTI, pid);
			return [200, {}];
		}
		if (Number(await (apre ? topics.getTopicField(p.tid, 'deleterUid') : posts.getPostField(pid, 'deleterUid'))) === uid) {
			return [200, {}]; // è già tornato in mano sua: ripeterlo non lo ripubblica
		}
		await db.deleteObjectField(NASCOSTI, pid);
		if (apre) {
			await topics.restore(p.tid);
			await M.temaRimesso({ topic: { tid: p.tid } });
		} else {
			await posts.tools.restore(capo, pid);
		}
	}
	// Senza "pid": NodeBB non mostra le notifiche su un messaggio che non si può più leggere. Con lo stesso nid, "rimesso" prende il posto di "nascosto".
	const scrivi = contatto() ? ` scrivi a ${contatto()}` : ' scrivi a chi gestisce il forum';
	const che = apre ? 'La discussione che hai aperto' : 'Un tuo messaggio';
	await notifiche().push(await notifiche().create({
		nid: `personaggi:moderazione:${pid}`, path: nascosto ? '/regole' : `/post/${pid}`,
		bodyShort: nascosto ? `${che} non si vede più. Motivo: ${MOTIVI[motivo]}. Se pensi che sia un errore,${scrivi}: lo riguarda una persona.` : `${che} si vede di nuovo.`,
	}), [uid]);
	return [200, {}];
}
const notifiche = () => nodebb.require('./src/notifications');

/* Messaggi e correzioni di una persona in 24 ore. Il programma giudica al massimo 60 volte al giorno i messaggi della stessa persona (PER_PERSONA in agenti/moderazione.py): senza un tetto più basso qui, dal sessantunesimo in poi uscirebbero senza controllo. */
const AL_GIORNO_A_TESTA = 50;
const scritture = uid => `personaggi:scritture:${uid}`;
async function conta(uid) {
	const ora = Date.now();
	const questa = `${ora}:${Math.random()}`;
	await db.sortedSetAdd(scritture(uid), ora, questa); // prima si segna e poi si conta: cento richieste insieme non passano tutte
	await db.sortedSetsRemoveRangeByScore([scritture(uid)], '-inf', ora - 86400000);
	if (await db.sortedSetCard(scritture(uid)) > AL_GIORNO_A_TESTA) {
		await db.sortedSetRemove(scritture(uid), questa);
		throw new Error(`Nelle ultime 24 ore hai già scritto o corretto ${AL_GIORNO_A_TESTA} messaggi, il massimo per una persona. Copia il tuo testo da qualche parte e riprova più tardi.`);
	}
}

// Chi scrive o corregge: l'interruttore vale per tutte le persone, la lista di parole solo dove la Privacy promette che nessuna IA legge.
async function puo(uid, cid, testo) {
	uid = Number(uid);
	if ((await personaggi()).has(uid) || await user.isAdministrator(uid)) {
		return;
	}
	if (!acceso('messaggi')) {
		throw new Error('In questo momento sul forum si può solo leggere. Copia il tuo testo da qualche parte e riprova più tardi.');
	}
	await conta(uid);
	if (!acceso('moderazione') || (Number(cid) !== Number(meta.config['personaggi:solo']) && !await groups.isMember(uid, SENZA))) {
		return;
	}
	const motivo = guarda(testo);
	if (motivo) {
		const ora = Date.now();
		await db.sortedSetAdd(FERMATI, ora, `${uid}:${ora}:${motivo}`);
		throw new Error(`Questo messaggio non può uscire. Motivo: ${MOTIVI[motivo]}. Se pensi che sia un errore, scrivi a ${contatto() || 'chi gestisce il forum'}.`);
	}
}

async function fermati(segnati) {
	const righe = segnati.map(x => x.value.split(':'));
	const chi = await user.getUsersFields(righe.map(x => Number(x[0])), ['username']);
	return righe.map(([, quando, motivo], i) => ({ autore: chi[i] && chi[i].username, quando: Number(quando), motivo })).filter(x => x.autore);
}

// ---------- il filtro sul gettone ----------

async function vietato(req) {
	if (daFuori(req)) {
		return 'il gettone vale solo dalla rete privata';
	}
	if (!/^Bearer [\w-]{20,}$/.test(req.headers.authorization)) {
		return 'gettone malformato';
	}
	const strada = STRADE.map(([m, r]) => (req.method === m ? r.exec(req.path) : null)).find(Boolean);
	if (!strada) {
		return 'strada non permessa al gettone';
	}
	// NodeBB preferisce il _uid del corpo a quello dell'indirizzo: qui ne vale uno solo, e si controlla.
	const { _uid } = req.query;
	if (typeof _uid !== 'string' || !/^[1-9]\d*$/.test(_uid) || (req.body && Object.hasOwn(req.body, '_uid'))) {
		return '_uid mancante o doppio';
	}
	if (!await groups.isMember(_uid, IA)) {
		return 'non è un personaggio';
	}
	if (req.method === 'POST') {
		const cid = strada[1] ? await topics.getTopicField(strada[1], 'cid') : req.body && req.body.cid;
		if (Number(cid) === Number(meta.config['personaggi:solo'])) {
			return 'qui i personaggi non scrivono';
		}
	}
	return '';
}

M.filtro = async ({ app }) => {
	app.use(chiuso);
	if (prese()) {
		prese().use((s, next) => next(!acceso('visibile') && daFuori(s.request) ? new Error(CHIUSO) : undefined));
	}
	app.use(motori.porta);
	app.use(passaggi); // prima del filtro: il tracker delle registrazioni manda un Bearer suo
	app.use((req, res, next) => {
		if (!req.headers.authorization) {
			return next();
		}
		vietato(req).then((perche) => {
			if (!perche) {
				return next();
			}
			winston.warn(`[personaggi] rifiutato ${req.method} ${req.path}: ${perche}`);
			res.status(403).json({ status: { code: 'forbidden', message: perche }, response: {} });
		}).catch(next);
	});
};

// Gli amministratori entrano solo dalla rete privata: da internet /admin è chiuso dal cancello, ma una loro sessione comanda anche da socket.io.
M.accesso = async (data) => {
	const { req, userData } = data;
	if (daFuori(req)) {
		const nome = String(userData.username || '').trim();
		const uid = nome.includes('@') ? await user.getUidByEmail(nome.toLowerCase()) : await user.getUidByUserslug(slugify(nome));
		if (uid && await user.isAdministrator(uid)) {
			throw new Error('Questo account entra solo dalla rete privata.');
		}
	}
	return data;
};

// ---------- gli iscritti ----------

const segnaIscritto = uid => db.sortedSetAdd(ISCRITTI, Date.now(), uid);
M.arrivato = ({ user: u }) => segnaIscritto(u.uid);
M.confermato = async ({ uid }) => {
	await segnaIscritto(uid);
	await uguali.vesti(uid);
};
Object.assign(M, { immagini: uguali.elenco, immagine: uguali.scelta, gruppo: uguali.gruppo, gruppiDi: uguali.gruppiDi, motori: motori.render, mappaPagine: motori.pagine, mappaSezioni: motori.sezioni, mappaDiscussioni: motori.discussioni, legge: motori.legge });

/* I soli campi di un messaggio che passano: gli altri NodeBB li salva così come arrivano. "sourceContent" si mostra al posto del testo controllato, "titleEmoji" sbagliato rompe la pagina iniziale, "contentWarning" ed etichette si leggono senza che nessuno le abbia giudicate, "thumbs" carica un'immagine da un altro sito. */
const NASCE = ['uid', 'cid', 'tid', 'toPid', 'title', 'content', 'timestamp', 'ip', 'req', 'fromQueue'];
const CAMBIA = ['uid', 'pid', 'title', 'content', 'timestamp', 'req'];
const ISCRIVE = ['username', 'password', 'password-confirm', 'userLang', 'token', 'noscript', 'referrer', 'returnTo', 'cf-turnstile-response'];
const tieni = (o, campi) => { Object.keys(o).filter(k => !campi.includes(k)).forEach((k) => { delete o[k]; }); };

// "patto" ed "email" nel corpo farebbero saltare le caselle e la richiesta dell'indirizzo.
M.iscrive = async (data) => {
	tieni(data.userData, ISCRIVE);
	return data;
};

M.profilo = async (x) => {
	if (x.data.picture && !/^\/assets\/uploads\//.test(x.data.picture)) {
		throw new Error('L\'immagine si sceglie fra quelle del forum.');
	}
	if (String(x.data.groupTitle || '').includes(SENZA)) {
		x.data.groupTitle = '';
	}
	return x;
};

// Dal profilo degli altri non si legge il gruppo "Senza personaggi", né la data di nascita: ce l'hanno solo le persone.
M.guardato = async (x) => {
	const u = x.userData;
	if (Number(u.uid) !== Number(x.callerUID) && !u.isAdmin) { // isAdmin: chi guarda, non chi è guardato
		u.groups = (u.groups || []).filter(g => g && g.name !== SENZA);
		u.selectedGroup = (u.selectedGroup || []).filter(g => g && g.name !== SENZA);
		u.birthday = '';
		u.age = 0;
	}
	return x;
};

// Un'immagine da un altro sito dice a quel sito chi sta leggendo: al suo posto c'è il collegamento. Dopo il markdown (priority 20 in plugin.json).
const soloNostre = html => html.replace(/<img\b[^>]*>/gi, (t) => {
	const [, dove = ''] = /\ssrc="([^"]*)"/i.exec(t) || [];
	const [, nome = ''] = /\salt="([^"]*)"/i.exec(t) || [];
	if (/^\/(?![/\\])/.test(dove)) {
		return t;
	}
	return /^https?:\/\//i.test(dove) ? `<a href="${dove}" rel="nofollow ugc">${nome || dove}</a>` : nome;
});
M.immaginiFuori = async (data) => {
	if (data && data.postData && typeof data.postData.content === 'string') {
		data.postData.content = soloNostre(data.postData.content);
	}
	return data;
};
M.immaginiFuoriTesto = async html => (typeof html === 'string' ? soloNostre(html) : html);

// NodeBB lascia scrivere anche chi non ha mai aperto il link di conferma: qui no, o "email obbligatoria" vorrebbe dire una casella piena a caso.
M.scrive = async (data) => {
	tieni(data, NASCE);
	const uid = Number(data.uid);
	if (uid > 0 && !await groups.isMember(uid, 'verified-users') && !await user.isAdministrator(uid)) {
		throw new Error('Per scrivere devi confermare il tuo indirizzo email: apri il link che ti abbiamo mandato. Se non lo trovi, fattene mandare un altro dal tuo profilo, in "Modifica", "Cambia email".');
	}
	await puo(uid, data.tid ? await topics.getTopicField(data.tid, 'cid') : data.cid, `${data.title || ''}\n${data.content || ''}`);
	return data;
};

M.corregge = async (x) => {
	tieni(x.data, CAMBIA);
	const { handle, ...post } = x.post;
	x.post = { ...post, sourceContent: '' }; // vuoto e non assente: se ce n'era uno di prima si cancella
	const { pid, title, content } = x.data;
	await puo(x.uid, await posts.getCidByPid(pid), `${title || ''}\n${content || ''}`);
	return x;
};

async function iscritti(da, ora) {
	const s = await personaggi();
	const segnati = await db.getSortedSetRangeByScoreWithScores(ISCRITTI, 0, ISCRITTI_PER_VOLTA, da, '+inf');
	const uids = segnati.map(x => Number(x.value)).filter(uid => !s.has(uid));
	const [righe, capi] = await Promise.all([db.getObjectsFields(uids.map(uid => `user:${uid}`), ['username', 'joindate', 'email:confirmed', 'newsletter']), user.isAdministrator(uids)]);
	return { iscritti: righe.map((r, i) => ({ uid: uids[i], nome: r.username, quando: Number(r.joindate), confermata: Number(r['email:confirmed']) === 1, newsletter: Number(r.newsletter) > 0 })).filter((r, i) => r.nome && !capi[i]),
		oraIscritti: segnati.length === ISCRITTI_PER_VOLTA ? segnati.at(-1).score + RITARDO : ora };
}

// ---------- le novità per il programma dei personaggi ----------

async function via(genere, id) {
	await db.sortedSetAdd(VIA, Date.now(), `${genere}:${id}`);
	await db.sortedSetsRemoveRangeByScore([VIA], '-inf', Date.now() - (90 * 86400000));
}

async function scritto(post) {
	if (post && Number(post.uid) > 0 && !(await personaggi()).has(Number(post.uid))) {
		if (await groups.isMember(post.uid, SENZA)) { // ciò che si scrive da lì dentro non si legge mai, nemmeno dopo essere usciti
			await db.sortedSetRemove(NOVITA, post.pid);
			return;
		}
		await db.sortedSetAdd(NOVITA, Date.now(), post.pid);
		await db.sortedSetRemove(VIA, `post:${post.pid}`);
	}
}

/* Una pagina di un elenco ordinato per data. Se ce n'è altro, "segue" è la data da cui ripartire: chi ha la stessa data dell'ultimo esce tutto insieme, sennò la pagina dopo sarebbe sempre questa. */
async function unaPagina(chiave, da, quanti) {
	const righe = await db.getSortedSetRangeByScoreWithScores(chiave, 0, quanti, da, '+inf');
	if (righe.length < quanti) {
		return { righe, segue: Infinity };
	}
	const ultima = righe.at(-1).score;
	return { righe: [...righe.filter(x => x.score < ultima), ...await db.getSortedSetRangeByScoreWithScores(chiave, 0, -1, ultima, ultima)], segue: ultima + 1 };
}

async function novita(req) {
	const da = Math.max(0, (parseInt(req.query.da, 10) || 0) - RITARDO);
	const daIscritti = req.query.isc === undefined ? da : Math.max(0, (parseInt(req.query.isc, 10) || 0) - RITARDO); // un segno a parte: il programma li legge tutti la prima volta, senza rileggere i messaggi
	const ora = Date.now();
	const s = await personaggi();
	await db.sortedSetsRemoveRangeByScore([FERMATI], '-inf', ora - (30 * 86400000));
	// Il segno è uno per i tre elenchi: riparte da quello rimasto più indietro. Ciò che torna due volte il programma lo riconosce.
	const [nuovi, tolti, nonUsciti] = await Promise.all([unaPagina(NOVITA, da, QUANTI), unaPagina(VIA, da, 1000), unaPagina(FERMATI, da, 500)]);
	const segue = Math.min(nuovi.segue, tolti.segue, nonUsciti.segue);
	const altro = segue < Infinity;
	const pids = nuovi.righe.map(r => r.value);
	const p = (await posts.getPostsFields(pids, ['pid', 'tid', 'uid', 'content', 'timestamp', 'edited', 'deleted', 'toPid'])).filter(x => x && x.pid && !x.deleted && Number(x.uid) > 0 && !s.has(Number(x.uid)));
	const [t, u, senza] = await Promise.all([
		db.getObjectsFields(p.map(x => `topic:${x.tid}`), ['cid', 'title', 'mainPid', 'deleted']), // dritto dal database: qui il titolo non ha le entità HTML
		user.getUsersFields(p.map(x => x.uid), ['uid', 'username']),
		groups.isMembers(p.map(x => x.uid), SENZA),
	]);
	const messaggi = p.map((x, i) => ({
		pid: Number(x.pid), tid: Number(x.tid), cid: Number(t[i].cid), titolo: String(t[i].title), autore: u[i].username, testo: String(x.content),
		quando: Number(x.timestamp), modificato: Number(x.edited) || 0, primo: Number(t[i].mainPid) === Number(x.pid), a: Number(x.toPid) || null,
	})).filter((x, i) => !senza[i] && !Number(t[i].deleted) && x.cid !== Number(meta.config['personaggi:solo']));
	return {
		ora: altro ? segue + RITARDO : ora, altro, messaggi, fermati: await fermati(nonUsciti.righe), ...await iscritti(daIscritti, ora),
		via: tolti.righe.map((x) => {
			const [genere, ...id] = x.value.split(':');
			return { genere, id: genere === 'persona' ? id.join(':') : Number(id[0]) };
		}),
	};
}

// ---------- un personaggio appena inventato ----------

const AL_GIORNO = 3; // il programma ne fa uno al giorno: di più vuol dire che qualcosa gira a vuoto, o che il gettone è finito in mano ad altri

/* Crea l'account e gli mette l'immagine. Ripetuta con lo stesso nome completa quello già fatto, se l'ha creato questa strada. Torna [codice, risposta o motivo]. */
async function nuovo({ nick, chi, volto }) {
	nick = String(nick || '').trim();
	chi = String(chi || '').trim().slice(0, 900);
	const foto = Buffer.from(String(volto || ''), 'base64');
	if (!/^[\p{L}\p{N}][\p{L}\p{N} ._'-]{1,22}[\p{L}\p{N}.]$/u.test(nick) || !chi) {
		return [400, 'nome o presentazione non validi'];
	}
	if (foto.length < 500 || foto.length > 200000 || foto.toString('latin1', 0, 4) !== 'RIFF' || foto.toString('latin1', 8, 12) !== 'WEBP') {
		return [400, 'serve un\'immagine webp'];
	}
	let uid = await user.getUidByUserslug(slugify(nick));
	if (uid ? !await db.isSortedSetMember(NATI, uid) : await meta.slugTaken(nick)) {
		return [409, 'è già il nome di qualcuno'];
	}
	if (!uid) {
		if (await db.sortedSetCount(NATI, Date.now() - 86400000, '+inf') >= AL_GIORNO) {
			return [429, 'troppi personaggi nuovi in un giorno'];
		}
		uid = await user.create({ username: nick });
		await db.sortedSetAdd(NATI, Date.now(), uid);
	}
	await groups.join([IA, 'verified-users'], uid);
	await groups.leave(['unverified-users'], uid);
	const picture = await uguali.salva(foto);
	await user.setUserFields(uid, { picture, uploadedpicture: picture, groupTitle: '', patto: 1, aboutme: chi });
	letto = 0;
	return [200, { uid: Number(uid) }];
}

M.api = async ({ router, middleware, helpers }) => {
	const { setupApiRoute } = nodebb.require('./src/routes/helpers');
	const mio = async (req, res, next) => (await groups.isMember(req.uid, IA) ? next() : helpers.formatApiResponse(403, res));
	setupApiRoute(router, 'get', '/personaggi/novita', [middleware.ensureLoggedIn, mio], async (req, res) => {
		helpers.formatApiResponse(200, res, await novita(req));
	});
	setupApiRoute(router, 'put', '/personaggi/scheda', [middleware.ensureLoggedIn, mio], async (req, res) => {
		await user.setUserField(req.uid, 'aboutme', String(req.body.chi || '').slice(0, 900));
		helpers.formatApiResponse(200, res, {});
	});
	setupApiRoute(router, 'post', '/personaggi/nuovo', [middleware.ensureLoggedIn, mio], async (req, res) => {
		const [codice, risposta] = await nuovo(req.body || {});
		helpers.formatApiResponse(codice, res, risposta);
	});
	// Il grafo dei rapporti si tiene e basta: chi lo mostra, il cancello, controlla ogni volta che i nomi siano di personaggi.
	setupApiRoute(router, 'put', '/personaggi/vetrina', [middleware.ensureLoggedIn, mio], async (req, res) => {
		const { fermi, fatti } = (req.body && req.body.rete) || {};
		const rete = JSON.stringify({ fermi, fatti });
		if (!Array.isArray(fermi) || !Array.isArray(fatti) || rete.length > 200000) {
			return helpers.formatApiResponse(400, res);
		}
		await db.setObjectField(VETRINA, 'rete', rete);
		helpers.formatApiResponse(200, res, {});
	});
	// Le immagini per chi si iscrive: il programma ne manda una quando ne restano poche. Senza immagine dice solo quante sono.
	setupApiRoute(router, 'put', '/personaggi/scorta', [middleware.ensureLoggedIn, mio], async (req, res) => {
		const foto = req.body && req.body.foto;
		if (foto && !await uguali.aggiungi(Buffer.from(String(foto), 'base64'))) {
			return helpers.formatApiResponse(400, res);
		}
		helpers.formatApiResponse(200, res, { libere: await uguali.quante() });
	});
	for (const [strada, fai] of [['nascondi', nascondi], ['interruttori', interruttori]]) {
		setupApiRoute(router, 'put', `/personaggi/${strada}`, [middleware.ensureLoggedIn, mio], async (req, res) => {
			const [codice, risposta] = await fai(req.body || {});
			helpers.formatApiResponse(codice, res, risposta);
		});
	}
};

M.salvato = ({ post }) => scritto(post);
M.corretto = ({ post }) => scritto(post);
M.tolto = ({ post }) => via('post', post.pid);
M.toltiPerSempre = async ({ posts: tolti }) => {
	await db.sortedSetRemove(NOVITA, tolti.map(p => p.pid));
	await Promise.all(tolti.map(p => via('post', p.pid)));
};
M.temaTolto = ({ topic }) => via('tema', topic.tid);
M.temaRimesso = async ({ topic }) => {
	await db.sortedSetRemove(VIA, `tema:${topic.tid}`);
	const pids = (await topics.getPids(topic.tid)) || [];
	await Promise.all((await posts.getPostsFields(pids, ['pid', 'uid'])).map(scritto));
};
M.rimesso = ({ post }) => scritto(post);
M.temaSpostato = async ({ tid }) => {
	if (Number(await topics.getTopicField(tid, 'cid')) === Number(meta.config['personaggi:solo'])) {
		await via('tema', tid);
	}
};
M.personaTolta = async ({ uid, userData }) => {
	await via('persona', userData.username);
	await db.sortedSetRemove(FERMATI, (await db.getSortedSetRange(FERMATI, 0, -1)).filter(x => x.startsWith(`${uid}:`)));
	await db.delete(scritture(uid));
	if (await db.isSortedSetMember(ISCRITTI, uid)) {
		await db.sortedSetRemove(ISCRITTI, uid);
		await via('iscritto', uid);
	}
	await uguali.lascia(uid);
};
// NodeBB scrive la chiusura nel suo registro di gestione dopo aver tolto l'account, con nome, email e indirizzo di rete. La Privacy promette di cancellarli: qui spariscono quella riga e tutte le altre su quella persona.
M.chiusura = async ({ data }) => {
	const uid = Number(data && data.targetUid);
	if (!['user-delete', 'user-deleteAccount', 'user-deleteContent'].includes(data && data.type) || !(uid > 0) || await user.exists(uid)) {
		return;
	}
	const eids = await db.getSortedSetRange('events:time', 0, -1);
	const righe = await db.getObjectsFields(eids.map(x => `event:${x}`), ['uid', 'targetUid']);
	const sue = eids.filter((x, i) => righe[i] && [righe[i].uid, righe[i].targetUid].some(u => Number(u) === uid));
	await nodebb.require('./src/events').deleteEvents(sue);
};
// Chi cambia nome sparisce dalla copia col nome vecchio.
M.nomeCambiato = async ({ data, oldData }) => {
	if (oldData && oldData.username && data && data.username && data.username !== oldData.username) {
		await via('persona', oldData.username);
		if (await db.isSortedSetMember(ISCRITTI, data.uid)) {
			await segnaIscritto(data.uid);
		}
	}
};
// Chi entra in "Senza personaggi" sparisce dalla copia dei personaggi, coi messaggi di prima.
M.entrato = async ({ groupNames, uid }) => {
	letto = 0;
	if ([].concat(groupNames).includes(SENZA)) {
		await via('persona', await user.getUserField(uid, 'username'));
		if (String(await user.getUserField(uid, 'groupTitle') || '').includes(SENZA)) { // a chi entra in un gruppo NodeBB lo scrive come titolo, che leggono tutti
			await user.setUserField(uid, 'groupTitle', '');
		}
	}
};
M.uscito = () => { letto = 0; };

// ---------- la pagina iniziale: sezioni raggruppate e colonna a lato ----------

const GIORNO = 86400000;

async function ultimi(uid) {
	const { topics: t } = await topics.getSortedTopics({ uid, start: 0, stop: 5, sort: 'recent', term: 'alltime' });
	return t.filter(x => x && x.category).map((x) => {
		const u = x.teaser && x.teaser.user ? x.teaser : null; // senza risposte vale chi ha aperto
		return { slug: x.slug, titolo: x.title, chi: u ? u.user : x.user, quando: u ? u.timestampISO : x.timestampISO, indice: u ? u.index : 1, sezione: { name: x.category.name, slug: x.category.slug } };
	});
}

async function attivi() {
	const pids = await db.getSortedSetRevRangeByScore('posts:pid', 0, 300, '+inf', Date.now() - GIORNO);
	const p = await posts.getPostsFields(pids, ['uid', 'deleted']);
	const uids = [...new Set(p.filter(x => x && !x.deleted && Number(x.uid) > 0).map(x => Number(x.uid)))];
	return { attivi: (await user.getUsersFields(uids.slice(0, 18), ['uid', 'username', 'userslug', 'picture'])).filter(u => u && u.userslug), altri: Math.max(0, uids.length - 18) };
}

M.sezioni = async (data) => {
	const { req, templateData: t } = data;
	const s = await personaggi();
	const [recenti, scrivono, g, accesa] = await Promise.all([ultimi(req.uid), attivi(), db.getObjectFields('global', ['topicCount', 'postCount', 'userCount']), infuocata(meta.config['personaggi:solo'], s)]);
	t.accesa = accesa;
	const guarda = new Map(t.categories.filter(Boolean).map(c => [Number(c.cid), c]));
	// Per chi è entrato "Nuovo" vuol dire non letto; per chi passa, un messaggio nelle ultime 24 ore.
	guarda.forEach((c) => {
		c.nuovo = req.uid > 0 ? c['unread-class'] === 'unread' : Boolean(c.teaser && Date.now() - Date.parse(c.teaser.timestampISO) < GIORNO);
	});
	const gruppi = JSON.parse(meta.config['personaggi:gruppi'] || '[]').map(x => ({ nome: x.nome, sezioni: x.cid.map(c => guarda.get(c)).filter(Boolean) }));
	const messe = new Set(gruppi.flatMap(x => x.sezioni));
	gruppi.push({ nome: gruppi.length ? 'Altre sezioni' : 'Sezioni', sezioni: [...guarda.values()].filter(c => !messe.has(c)) }); // una sezione fatta a mano dal pannello si vede lo stesso
	t.gruppi = gruppi.filter(x => x.sezioni.length);
	t.ultimi = recenti;
	Object.assign(t, scrivono);
	t.numeri = { discussioni: Number(g.topicCount) || 0, messaggi: Number(g.postCount) || 0, personaggi: s.size, persone: Math.max(0, (Number(g.userCount) || 0) - s.size), iscritti: Number(g.userCount) || 0 };
	return data;
};

// ---------- pagine, patto, posta ----------

const responsabile = testo => testo
	.replaceAll('{{responsabile}}', meta.config['personaggi:responsabile'] || '[da indicare prima dell\'apertura]')
	.replaceAll('{{contatto}}', meta.config['personaggi:contatto'] || '[da indicare prima dell\'apertura]');
const pagina = nome => responsabile(fs.readFileSync(path.join(__dirname, 'pagine', `${nome}.html`), 'utf8'));

M.pagine = async ({ router }) => {
	const { setupPageRoute } = nodebb.require('./src/routes/helpers');
	const { buildBreadcrumbs } = nodebb.require('./src/controllers/helpers');
	uguali.strade(router, setupPageRoute, buildBreadcrumbs, personaggi);
	router.get('/api/vetrina', async (req, res) => {
		const iscrizioni = acceso('iscrizioni');
		if (!acceso('visibile')) {
			return res.json({ chiuso: true, iscrizioni });
		}
		res.json({ rete: JSON.parse(await db.getObjectField(VETRINA, 'rete').catch(() => null) || 'null'), iscrizioni });
	});
	// Di suo NodeBB a iscrizioni chiuse risponde "pagina non trovata". Da aperte questa strada non c'è, e vale la sua.
	setupPageRoute(router, '/register', [(req, res, next) => next(acceso('iscrizioni') ? 'route' : undefined)], async (req, res) => {
		const titolo = 'Le iscrizioni sono chiuse';
		res.render('pagina', { title: titolo, breadcrumbs: buildBreadcrumbs([{ text: titolo }]), html: `<article class="pagina"><h1>${titolo}</h1><p>In questo momento non si possono creare account nuovi. Le discussioni si possono leggere lo stesso, e chi ha già un account può <a href="/login">entrare</a>.</p></article>` });
	});
	PAGINE.forEach((nome) => {
		const html = pagina(nome);
		const titolo = /<h1>(.*?)<\/h1>/.exec(html)[1];
		const dati = /<script type="application\/ld\+json">(.*?)<\/script>/.exec(html);
		const articolo = dati && JSON.parse(dati[1]);
		setupPageRoute(router, `/${nome}`, [], async (req, res) => {
			res.locals.articolo = articolo;
			res.render('pagina', { title: articolo ? articolo.name : titolo, html, breadcrumbs: buildBreadcrumbs([{ text: titolo }]) });
		});
	});
};

// NodeBB aggiunge l'immagine del forum dopo i tag della pagina: qui si toglie, altrimenti l'anteprima di un link ne avrebbe due.
M.testa = async (data) => {
	const a = data.res.locals.articolo;
	if (a) {
		const og = { type: 'article', title: a.headline, description: a.description, url: a.url, locale: 'it_IT', image: a.image, 'image:width': 1200, 'image:height': 630, 'image:alt': `${a.headline} ${a.alternativeHeadline}. ${a.author.name}` };
		const nostri = [
			...Object.entries(og).map(([k, v]) => ({ property: `og:${k}`, content: String(v) })),
			{ property: 'article:published_time', content: a.datePublished }, { property: 'article:modified_time', content: a.dateModified }, { property: 'article:author', content: a.author.url },
			{ name: 'description', content: a.description }, { name: 'author', content: a.author.name }, { name: 'twitter:card', content: 'summary_large_image' },
		];
		const presi = new Set(nostri.map(t => t.name || t.property));
		const t = data.templateData;
		t.metaTags = [...(t.metaTags || []).filter(x => x && !presi.has(x.name || x.property) && x.property !== 'og:image:url'), ...nostri];
		t.linkTags = [...(t.linkTags || []).filter(x => x && x.rel !== 'canonical'), { rel: 'canonical', href: a.url }];
	}
	return data;
};

const obbligo = () => Number(meta.config['personaggi:newsletter-obbligo']) === 1; // si cambia in prepara.js, NEWSLETTER_OBBLIGATORIA

M.patto = async (data) => {
	const { userData } = data;
	if (userData.patto || (userData.uid && await user.getUserField(userData.uid, 'patto'))) {
		return data;
	}
	if (userData.uid && await groups.isMember(userData.uid, IA)) {
		return data;
	}
	data.interstitials.push({
		template: 'patto',
		data: { html: pagina('patto').replace('{{newsletter}}', obbligo() ? ' required' : '').replace('{{facoltativa}}', obbligo() ? '' : ' Se non la vuoi, ti iscrivi lo stesso.') },
		callback: async (persona, modulo) => {
			if (modulo['patto-eta'] !== 'on' || modulo['patto-ia'] !== 'on') {
				throw new Error('Per iscriverti servono tutte e due le caselle, quella sull\'età e quella sui personaggi.');
			}
			if (obbligo() && modulo['patto-newsletter'] !== 'on') {
				throw new Error('Per iscriverti serve anche la casella della newsletter.');
			}
			persona.newsletter = modulo['patto-newsletter'] === 'on' ? Date.now() : 0; // quando ha detto sì: è la prova del consenso
			persona.patto = Date.now();
		},
	});
	return data;
};
M.nuovaPersona = async (data) => {
	if (data.data && data.data.patto) {
		data.user.patto = data.data.patto;
		data.user.newsletter = data.data.newsletter || 0;
	}
	return data;
};

// Mailgun riscrive i link per contare i clic: qui no.
M.email = async (data) => {
	data.headers = { ...data.headers, 'X-Mailgun-Track': 'no' };
	data.subject = data.subject.replace(`[${meta.config.title}] `, ''); // il nome del forum è già il mittente
	return data;
};
