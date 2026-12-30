'use strict';

/* La discussione più infuocata della giornata, in cima alla pagina iniziale.
 *   calore = messaggi + 2 per ogni messaggio di chi si risponde a vicenda
 * Un elenco di pareri scalda poco, due che si rispondono scaldano molto. Serve almeno un secondo autore. La discussione può essere anche fra persone, la frase in evidenza è solo di un personaggio: se lì non ne ha scritto nessuno, niente frase. Se nelle ultime 24 ore non c'è niente, valgono gli ultimi sette giorni.
 */
const nodebb = globalThis.nodebb || require.main;
const db = nodebb.require('./src/database');
const user = nodebb.require('./src/user');
const posts = nodebb.require('./src/posts');
const topics = nodebb.require('./src/topics');
const categories = nodebb.require('./src/categories');
const privileges = nodebb.require('./src/privileges');

const GIORNO = 86400000;
const PERIODI = [[GIORNO, 'delle ultime 24 ore'], [7 * GIORNO, 'degli ultimi sette giorni']];
const TETTO = 3000;
const PRIMA = 10 * 60000; // un messaggio finisce in vetrina solo dopo dieci minuti: la moderazione l'ha già guardato
const DURA = 60000;
const PAROLE = 220;

/* messaggi: [{pid, tid, uid, toPid, timestamp}], autore: pid -> uid. Torna le discussioni dalla più calda. */
function classifica(messaggi, autore) {
	const temi = new Map();
	for (const m of messaggi) {
		if (!temi.has(m.tid)) {
			temi.set(m.tid, { tid: m.tid, messaggi: [], chi: new Map(), coppie: new Map() });
		}
		const t = temi.get(m.tid);
		t.messaggi.push(m);
		t.chi.set(m.uid, (t.chi.get(m.uid) || 0) + 1);
		const altro = m.toPid ? autore.get(Number(m.toPid)) : 0;
		if (altro && altro !== m.uid) {
			const chiave = [m.uid, altro].sort((a, b) => a - b).join(':');
			const c = t.coppie.get(chiave) || {};
			c[m.uid] = (c[m.uid] || 0) + 1;
			t.coppie.set(chiave, c);
		}
	}
	return [...temi.values()].filter(t => t.chi.size > 1).map((t) => {
		const duelli = [...t.coppie].map(([k, c]) => ({ uids: k.split(':').map(Number), volte: Object.values(c).reduce((a, b) => a + b, 0), tutti: Object.keys(c).length > 1 })).filter(d => d.tutti).sort((a, b) => b.volte - a.volte);
		return { tid: t.tid, messaggi: t.messaggi, autori: [...t.chi].sort((a, b) => b[1] - a[1]).map(x => x[0]), duello: duelli[0] || null, calore: t.messaggi.length + 2 * duelli.reduce((a, d) => a + d.volte, 0), ultimo: Math.max(...t.messaggi.map(m => m.timestamp)) };
	}).sort((a, b) => b.calore - a.calore || b.ultimo - a.ultimo);
}

/* Il messaggio senza segni di Markdown, citazioni e indirizzi, tagliato a parola intera. */
function frase(testo, quante = PAROLE) {
	const t = String(testo || '').replace(/^\s*>.*$/gm, ' ').replace(/!\[[^\]]*\]\([^)]*\)/g, ' ').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/https?:\/\/\S+/g, ' ')
		.replace(/<[^>]*>/g, ' ').replace(/[*`#]+|(?<![\p{L}\p{N}])_+|_+(?![\p{L}\p{N}])/gu, '')
		.trim().replace(/(?<=\S)(?<![.,;:!?…]["')]?)[^\S\n]*\n\s*/g, '. ').replace(/\s+/g, ' '); // chi va a capo senza punto: su una riga sola le frasi si attaccherebbero
	return t.length <= quante ? t : `${t.slice(0, quante + 1).replace(/\s+\S*$/, '').replace(/[,;:.\s]+$/, '')}…`;
}

async function cerca(da, ora, salta, loro) {
	const pids = await db.getSortedSetRevRangeByScore('posts:pid', 0, TETTO, '+inf', da);
	let p = (await posts.getPostsFields(pids, ['pid', 'tid', 'uid', 'toPid', 'timestamp', 'deleted'])).filter(x => x && x.pid && !Number(x.deleted) && Number(x.uid) > 0)
		.map(x => ({ pid: Number(x.pid), tid: Number(x.tid), uid: Number(x.uid), toPid: Number(x.toPid) || 0, timestamp: Number(x.timestamp) }));
	const aperti = new Set((await privileges.topics.filterTids('topics:read', [...new Set(p.map(x => x.tid))], 0)).map(Number)); // ciò che può leggere chi passa
	p = p.filter(x => aperti.has(x.tid));
	const autore = new Map(p.map(x => [x.pid, x.uid]));
	const fuori = [...new Set(p.map(x => x.toPid).filter(x => x && !autore.has(x)))];
	(await posts.getPostsFields(fuori, ['pid', 'uid'])).forEach(x => x && x.pid && autore.set(Number(x.pid), Number(x.uid)));
	for (const t of classifica(p, autore)) {
		const tema = await topics.getTopicFields(t.tid, ['tid', 'title', 'slug', 'cid']);
		if (Number(tema.cid) === Number(salta)) { // "Solo persone" si è tirata fuori: non finisce in mostra
			continue;
		}
		const di = t.duello ? t.duello.uids : t.autori.slice(0, 2);
		const pronti = t.messaggi.filter(m => loro.has(m.uid) && m.timestamp <= ora - PRIMA).sort((a, b) => b.timestamp - a.timestamp);
		const detto = pronti.find(m => di.includes(m.uid) && di.includes(autore.get(m.toPid))) || pronti[0];
		const [volti, sezione, testo] = await Promise.all([
			user.getUsersFields([...new Set([...di, detto ? detto.uid : di[0]])], ['uid', 'username', 'userslug', 'picture']),
			categories.getCategoryFields(tema.cid, ['name', 'slug']), detto ? posts.getPostField(detto.pid, 'content') : '',
		]);
		const chi = uid => volti.find(v => Number(v.uid) === uid);
		return { titolo: tema.title, slug: tema.slug, sezione, messaggi: t.messaggi.length, autori: t.autori.length, due: di.map(chi).filter(Boolean), volte: t.duello ? t.duello.volte : 0,
			frase: frase(testo), pid: detto ? detto.pid : 0, chi: detto ? chi(detto.uid) : null, quando: detto ? new Date(detto.timestamp).toISOString() : '' };
	}
	return null;
}

let tenuta = { quando: 0, dati: null };
/* loro: gli uid dei personaggi */
async function infuocata(salta, loro, ora = Date.now()) {
	if (ora - tenuta.quando > DURA) {
		let dati = null;
		for (const [quanto, periodo] of PERIODI) {
			dati = await cerca(ora - quanto, ora, salta, loro);
			if (dati) {
				dati.periodo = periodo;
				break;
			}
		}
		tenuta = { quando: ora, dati };
	}
	return tenuta.dati;
}

module.exports = { infuocata, classifica, frase };
