'use strict';

/* Il ponte verso la newsletter: porta in Ghost chi all'iscrizione ha spuntato la casella e poi ha confermato l'email.
 * Gira in un contenitore suo (forum-ponte), senza porte: la chiave di Ghost apre tutto il blog, e nel contenitore del forum, che riceve visite da internet, non deve stare.
 *   GHOST_ADMIN_KEY_ID e GHOST_ADMIN_KEY_SECRET vengono da segreti/ghost.env. Con "una" fa un giro solo ed esce.
 * Una persona si porta una volta sola (campo "newsletter:portata"): se poi si cancella dalle email, da qui non ci rientra. Nel registro va solo il numero dell'account, mai l'indirizzo.
 */
const crypto = require('crypto');

const LISTE = ['default-newsletter', 'arturo']; // Stella Kamikaze e Arturo, come scritto nella casella e nella privacy
const ETICHETTA = 'parterre';
const ISCRITTI = 'personaggi:iscritti';
const PAUSA = 5 * 60000;

const b64 = x => Buffer.from(x).toString('base64url');
function gettone(id, segreto, ora = Math.floor(Date.now() / 1000)) {
	const t = `${b64(JSON.stringify({ alg: 'HS256', typ: 'JWT', kid: id }))}.${b64(JSON.stringify({ iat: ora, exp: ora + 300, aud: '/admin/' }))}`;
	return `${t}.${crypto.createHmac('sha256', Buffer.from(segreto, 'hex')).update(t).digest('base64url')}`;
}

function ghost({ id, segreto, base, prendi = fetch }) {
	return async (metodo, strada, corpo) => {
		const r = await prendi(`${base}/ghost/api/admin${strada}`, {
			method: metodo, signal: AbortSignal.timeout(20000), body: corpo && JSON.stringify(corpo),
			headers: { Authorization: `Ghost ${gettone(id, segreto)}`, 'Accept-Version': 'v5.0', 'Content-Type': 'application/json' },
		});
		if (!r.ok) {
			throw Object.assign(new Error(`Ghost ${metodo} ${strada.split('?')[0]}: ${r.status}`), { stato: r.status }); // il testo della risposta può contenere l'indirizzo
		}
		return r.json();
	};
}

async function liste(chiedi) {
	const { newsletters } = await chiedi('GET', '/newsletters/?limit=100');
	return LISTE.map((slug) => {
		const n = newsletters.find(x => x.slug === slug && x.status === 'active');
		if (!n) { throw new Error(`in Ghost non c'è una newsletter attiva "${slug}"`); }
		return n.id;
	});
}

async function porta(chiedi, ids, email) {
	const filtro = encodeURIComponent(`email:'${email.replace(/['\\]/g, '\\$&')}'`);
	const [m] = (await chiedi('GET', `/members/?limit=1&include=newsletters,labels&filter=${filtro}`)).members;
	const nl = [...new Set([...((m && m.newsletters) || []).map(x => x.id), ...ids])].map(id => ({ id }));
	const et = [...new Set([...((m && m.labels) || []).map(x => x.name), ETICHETTA])].map(name => ({ name }));
	if (m) {
		await chiedi('PUT', `/members/${m.id}/`, { members: [{ newsletters: nl, labels: et }] });
	} else {
		await chiedi('POST', '/members/', { members: [{ email, newsletters: nl, labels: et }] });
	}
}

async function giro(db, chiedi, scrivi = console.log) {
	if (Number(await db.getObjectField('config', 'personaggi:si-newsletter') ?? 1) === 0) { return 0; } // spenta dal pannello: chi l'ha chiesta aspetta
	const uids = await db.getSortedSetRange(ISCRITTI, 0, -1);
	const righe = await db.getObjectsFields(uids.map(u => `user:${u}`), ['email', 'email:confirmed', 'newsletter', 'newsletter:portata']);
	const attesa = righe.map((r, i) => ({ ...r, uid: uids[i] })).filter(r => r.email && Number(r['email:confirmed']) === 1 && Number(r.newsletter) > 0 && !Number(r['newsletter:portata']));
	if (!attesa.length) { return 0; }
	const ids = await liste(chiedi);
	let fatti = 0;
	for (const r of attesa) {
		try {
			await porta(chiedi, ids, r.email);
			await db.setObjectField(`user:${r.uid}`, 'newsletter:portata', Date.now());
			fatti += 1;
			scrivi(`iscritto ${r.uid}: nella newsletter`);
		} catch (x) {
			scrivi(`iscritto ${r.uid}: ${x.message}`);
			if (x.stato !== 422) { throw x; } // Ghost non risponde o la chiave non vale: si riprova al giro dopo
			await db.setObjectField(`user:${r.uid}`, 'newsletter:portata', -Date.now()); // Ghost non accetta l'indirizzo: riprovare non serve
		}
	}
	return fatti;
}

module.exports = { gettone, ghost, porta, giro };

if (require.main === module) {
	(async () => {
		const { GHOST_ADMIN_KEY_ID: id, GHOST_ADMIN_KEY_SECRET: segreto, GHOST_URL: base = 'https://stellakamikaze.org' } = process.env;
		if (!id || !segreto) { throw new Error('manca la chiave di Ghost: segreti/ghost.env'); }
		const RADICE = '/usr/src/app';
		process.chdir(RADICE);
		require(`${RADICE}/require-main`);
		const nconf = require.main.require('nconf');
		nconf.argv().env({ separator: '__' });
		require(`${RADICE}/src/prestart`).loadConfig(process.env.CONFIG || '/opt/config/config.json');
		const db = require(`${RADICE}/src/database`);
		await db.init();
		const chiedi = ghost({ id, segreto, base });
		await liste(chiedi); // all'avvio si vede subito se la chiave vale
		console.log('ponte acceso');
		for (;;) {
			try { await giro(db, chiedi); } catch (x) { console.error(x.message); if (process.argv[2] === 'una') { process.exit(1); } }
			if (process.argv[2] === 'una') { process.exit(0); }
			await new Promise((r) => { setTimeout(r, PAUSA); });
		}
	})().catch((x) => { console.error(x.message); process.exit(1); });
}
