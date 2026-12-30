'use strict';

/* Porta sul forum le discussioni riscritte da prove/riscrivi.py: gira nel contenitore, non cancella niente per sempre.
 *   node node_modules/nodebb-plugin-personaggi/riscrivi.js < discussioni.json    [{tid, titolo, messaggi: [{pid, uid, a, testo}], via: [pid]}]
 * Per cambiare solo il titolo basta il primo messaggio senza testo: {tid, titolo, messaggi: [{pid, uid}], via: []}.
 * Ogni messaggio tiene il suo numero e la sua ora e cambia testo e autore; il testo di prima resta nella storia delle modifiche. I messaggi in più si nascondono, e "gestione" li può rimettere.
 * Tocca solo i messaggi dei personaggi: se in una discussione trova una persona vera la salta. Dopo si riavvia forum-nodebb, che tiene i testi in memoria.
 */
const RADICE = '/usr/src/app';
process.chdir(RADICE);
require(`${RADICE}/require-main`);
const nconf = require.main.require('nconf');
const winston = require.main.require('winston');
nconf.argv().env({ separator: '__' });
require(`${RADICE}/src/prestart`).loadConfig(process.env.CONFIG || '/opt/config/config.json');
winston.configure({ transports: [new winston.transports.Console({ stderrLevels: ['error', 'warn', 'info', 'verbose'], level: 'warn' })] });

const db = require(`${RADICE}/src/database`);
const IA = 'Personaggio IA';
const GESTIONE = 1;

async function risposta(posts, pid, a) {
	const prima = await posts.getPostField(pid, 'toPid');
	if (prima) {
		await db.sortedSetRemove(`pid:${prima}:replies`, pid);
		await posts.setPostField(prima, 'replies', await db.sortedSetCard(`pid:${prima}:replies`));
	}
	await (a ? posts.setPostField(pid, 'toPid', a) : db.deleteObjectField(`post:${pid}`, 'toPid'));
	if (a) {
		await db.sortedSetAdd(`pid:${a}:replies`, await posts.getPostField(pid, 'timestamp'), pid);
		await posts.setPostField(a, 'replies', await db.sortedSetCard(`pid:${a}:replies`));
	}
}

(async () => {
	const discussioni = JSON.parse(await require('stream/consumers').text(process.stdin));
	await db.init();
	await require(`${RADICE}/src/meta`).configs.init();
	const posts = require(`${RADICE}/src/posts`);
	const topics = require(`${RADICE}/src/topics`);
	const groups = require(`${RADICE}/src/groups`);
	for (const d of discussioni) {
		const pids = await topics.getPids(d.tid);
		const autori = [...new Set(await Promise.all(pids.map(p => posts.getPostField(p, 'uid'))))];
		const nuovi = d.messaggi.map(m => m.uid);
		const noti = new Set(pids.map(Number));
		if (!(await groups.isMembers([...autori, ...nuovi], IA)).every(Boolean) || ![...d.messaggi.map(m => m.pid), ...d.via].every(p => noti.has(p))) {
			console.log(`${d.tid} saltata: c'è un autore che non è un personaggio, o un messaggio che non è suo`);
			continue;
		}
		for (const [i, m] of d.messaggi.entries()) {
			if (Number(await posts.getPostField(m.pid, 'uid')) !== m.uid) {
				await posts.changeOwner([m.pid], m.uid);
			}
			await posts.edit({ pid: m.pid, uid: GESTIONE, content: m.testo ?? await posts.getPostField(m.pid, 'content'), req: {}, ...(i ? {} : { title: d.titolo }) });
			await db.deleteObjectFields(`post:${m.pid}`, ['edited', 'editor']);
			if (m.testo !== undefined) {
				await risposta(posts, m.pid, m.a);
			}
		}
		for (const pid of d.via) {
			if (!await posts.getPostField(pid, 'deleted')) {
				await posts.tools.delete(GESTIONE, pid);
			}
		}
		console.log(`${d.tid} riscritta: ${d.messaggi.length} messaggi, ${d.via.length} nascosti`);
	}
	process.exit(0);
})().catch((e) => {
	console.error(e);
	process.exit(1);
});
