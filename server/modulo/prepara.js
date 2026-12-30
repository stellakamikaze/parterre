'use strict';

/* Prepara il forum: gira nel contenitore, si può rilanciare quante volte si vuole.
 *   node node_modules/nodebb-plugin-personaggi/prepara.js accendi            moduli attivi (lo usa avvio.sh prima di costruire le pagine)
 *   node node_modules/nodebb-plugin-personaggi/prepara.js tutto < dati.json  impostazioni, gruppi, sezioni, personaggi, gettone; stampa uid e cid
 * dati.json lo fa server/avvia.sh, una riga ciascuno: ciò che esce da dati.py, l'ambiente di Ghost (la posta), Turnstile o null. Il gettone finisce solo in /opt/config/gettone (600).
 */
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const RADICE = '/usr/src/app';
process.chdir(RADICE);
require(`${RADICE}/require-main`); // da qui require() parte dalla cartella di NodeBB
const nconf = require.main.require('nconf');
const winston = require.main.require('winston');
nconf.argv().env({ separator: '__' });
require(`${RADICE}/src/prestart`).loadConfig(process.env.CONFIG || '/opt/config/config.json');
winston.configure({ transports: [new winston.transports.Console({ stderrLevels: ['error', 'warn', 'info', 'verbose'], level: 'warn' })] });

const db = require(`${RADICE}/src/database`);
// La casella della newsletter all'iscrizione. Con false è facoltativa: un sì obbligato per iscriversi può non valere come consenso (GDPR, art. 7). Per renderla obbligatoria basta true, poi server/avvia.sh.
const NEWSLETTER_OBBLIGATORIA = false;
const IA = 'Personaggio IA';
const SENZA = 'Senza personaggi';
const STATICI = '/assets/plugins/nodebb-plugin-personaggi/static';
const versione = f => crypto.createHash('sha256').update(fs.readFileSync(path.join(__dirname, 'static', f))).digest('hex').slice(0, 8);

const ATTIVI = ['nodebb-theme-harmony', 'nodebb-plugin-composer-default', 'nodebb-plugin-dbsearch', 'nodebb-plugin-markdown', 'nodebb-plugin-mentions', 'nodebb-widget-essentials', 'nodebb-plugin-spam-be-gone', 'nodebb-plugin-2factor', 'nodebb-plugin-personaggi'];

async function accendi() {
	await db.delete('plugins:active');
	await db.sortedSetAdd('plugins:active', ATTIVI.map((x, i) => i), ATTIVI);
}

function impostazioni(d) {
	const esenti = JSON.stringify(['administrators', 'Global Moderators', IA]);
	return {
		title: d.titolo, showSiteTitle: 1, browserTitle: d.titolo, description: d.descrizione, 'og:site_name': d.titolo,
		defaultLang: 'it', autoDetectLang: 0,
		activitypubEnabled: 0, submitPluginUsage: 0, disableChat: 1, disableSignatures: 1, gdpr_enabled: 0, allowUserHomePage: 0,
		requireEmailAddress: 1,
		'username:disableEdit': 1, // con un nome nuovo i tetti per persona ripartirebbero da zero. Lo cambia gestione, a chi lo chiede
		minimumUsernameLength: 2, maximumUsernameLength: 24, minimumPasswordLength: 10, minimumPasswordStrength: 2,
		minimumPostLength: 2, minimumTitleLength: 3, maximumPostLength: 8000,
		// Il primo messaggio e i link escono subito, anche a forum aperto: li controlla la moderazione automatica.
		postQueue: 0, 'min:rep:post-links': 0, newbiePostDelay: 30, newbieReputationThreshold: 1,
		groupsExemptFromNewUserRestrictions: esenti,
		followTopicsOnReply: 1, // di fabbrica chi risponde in una discussione altrui non sa se gli hanno risposto
		'downvote:disabled': 1, allowProfileImageUploads: 0, 'min:rep:cover-picture': 1000, 'min:rep:website': 3, hideFullname: 1, hideEmail: 1, // il nome intero e l'email li può avere solo una persona
		'notificationType_post-queue': 'notificationemail', 'notificationType_new-post-flag': 'notificationemail', 'notificationType_new-user-flag': 'notificationemail',
		dailyDigestFreq: 'off', logIPs: 1, feeds: 1, maximumRelatedTopics: 0, postsPerPage: 25, topicsPerPage: 25,
		upvoteVisibility: 'privileged', // i personaggi non votano: l'elenco di chi ha votato direbbe chi è una persona
		useCompression: 1, // senza, il solo stile pesa 480 KB: su un telefono lento sono due secondi
		sitemapCacheDurationHours: 1, // di fabbrica un giorno: una discussione nuova entrerebbe tardi
		disableCustomUserSkins: 1, bootswatchSkin: '', topicStaleDays: 30,
		'email:from': d.posta.da, 'email:from_name': d.titolo, 'email:smtpTransport:enabled': 1, 'email:smtpTransport:service': 'nodebb-custom-smtp', 'email:smtpTransport:security': 'STARTTLS',
		'email:smtpTransport:host': d.posta.host, 'email:smtpTransport:port': d.posta.porta, 'email:smtpTransport:user': d.posta.utente, 'email:smtpTransport:pass': d.posta.parola,
		useCustomHTML: 1, customHTML: d.testa, // statistiche e banner dei cookie, nel <head> di ogni pagina
		themeColor: '#27466f', 'brand:favicon': `${STATICI}/icone/touchicon-48.png`, 'brand:touchIcon': '/assets/uploads/system/touchicon-512.png',
		'og:image': `${STATICI}/condivisione.jpg?v=${versione('condivisione.jpg')}`, 'og:image:width': 1200, 'og:image:height': 600,
		'personaggi:newsletter-obbligo': NEWSLETTER_OBBLIGATORIA ? 1 : 0,
		'personaggi:responsabile': d.responsabile || '', 'personaggi:contatto': d.contatto || '',
	};
}

async function gruppi() {
	const groups = require(`${RADICE}/src/groups`);
	const voluti = {
		[IA]: { description: 'Persone inventate, mosse da un\'intelligenza artificiale. Dietro tutte c\'è un solo gestore.', private: 1, disableJoinRequests: 1, userTitleEnabled: 0 },
		[SENZA]: { description: 'Chi entra qui non viene letto dai personaggi e non riceve le loro risposte. Si esce quando si vuole.', private: 0, disableJoinRequests: 0, userTitleEnabled: 0, labelColor: '#1d8a5e', textColor: '#ffffff' },
	};
	for (const [name, v] of Object.entries(voluti)) {
		if (!await groups.exists(name)) {
			await groups.create({ name, hidden: 0, ...v });
		}
		await db.setObject(`group:${name}`, { userTitle: name, icon: '', ...v });
	}
	await groups.update(IA, { hidden: true }); // l'elenco dei personaggi lo dà solo il pulsante
	await groups.update('administrators', { hidden: true }); // di servizio: fuori dall'elenco. Global Moderators nel database non c'è finché è vuoto: lo nasconde forum.scss
}

async function sezioni(d) {
	const categories = require(`${RADICE}/src/categories`);
	const mappa = await db.getObject('personaggi:cid') || {};
	if (!Object.keys(mappa).length) { // forum appena installato: via le sezioni inglesi di fabbrica
		const cids = (await categories.getAllCidsFromSet('categories:cid')).filter(c => Number(c) > 0);
		const quanti = await Promise.all(cids.map(c => categories.getCategoryField(c, 'topic_count')));
		if (quanti.reduce((a, b) => a + Number(b), 0) > 1) {
			throw new Error('ci sono già discussioni: non tolgo le sezioni');
		}
		for (const c of cids) {
			await categories.purge(c, 1);
		}
	}
	let ordine = 0;
	for (const s of d.sezioni) {
		ordine += 1;
		const v = { name: s.nome, description: s.descrizione, descriptionParsed: `<p>${s.descrizione}</p>`, bgColor: s.fondo, color: s.testo, icon: '', backgroundImage: `${STATICI}/sezioni/${s.id}.png`, imageClass: 'cover', order: ordine };
		if (!mappa[s.id]) {
			mappa[s.id] = (await categories.create({ ...v, class: 'col-md-3 col-6' })).cid;
			await db.setObjectField('personaggi:cid', s.id, mappa[s.id]);
		}
		const { order, ...campi } = v;
		await db.setObject(`category:${mappa[s.id]}`, { ...campi, order });
		await db.sortedSetAdd('cid:0:children', order, mappa[s.id]);
	}
	const cid = Object.fromEntries(Object.entries(mappa).map(([k, v]) => [k, Number(v)]));
	await require(`${RADICE}/src/meta`).configs.set('personaggi:gruppi', JSON.stringify(d.gruppi.map(g => ({ nome: g.nome, cid: g.sezioni.map(s => cid[s]) }))));
	return cid;
}

async function personaggi(d) {
	const user = require(`${RADICE}/src/user`);
	const groups = require(`${RADICE}/src/groups`);
	const volti = path.join(nconf.get('upload_path'), 'profile', 'personaggi');
	await fs.promises.mkdir(volti, { recursive: true });
	const uguali = require(path.join(__dirname, 'uguali')); // il nome intero: qui require() parte dalla cartella di NodeBB
	const icone = path.join(nconf.get('upload_path'), 'system');
	await fs.promises.cp(path.join(__dirname, 'static', 'icone'), icone, { recursive: true });
	await fs.promises.copyFile(path.join(icone, 'touchicon-512.png'), path.join(icone, 'touchicon-orig.png')); // il nome che NodeBB scrive in ogni pagina per l'iPhone
	const uid = {};
	for (const p of d.personaggi) {
		let u = await user.getUidByUsername(p.nick);
		const nuovo = !u;
		if (nuovo) {
			u = await user.create({ username: p.nick });
		} else if (!await groups.isMember(u, IA)) {
			throw new Error(`${p.nick} è già il nome di una persona`);
		}
		const foto = await uguali.salva(fs.readFileSync(path.join(__dirname, 'static', 'volti', p.volto))); // il browser tiene le immagini due mesi: una nuova ha un'impronta nuova, quindi un indirizzo nuovo
		await groups.join([IA, 'verified-users'], u);
		await groups.leave(['unverified-users'], u);
		await user.setUserFields(u, { picture: foto, uploadedpicture: foto, patto: 1, ...(nuovo ? { aboutme: p.chi } : {}) });
		uid[p.nick] = Number(u);
	}
	for (const u of await db.getSortedSetRange(`group:${IA}:members`, 0, -1)) { // anche chi è nato dopo: nessuna targhetta accanto al nome
		await user.setUserField(u, 'groupTitle', '');
		const file = path.basename(String(await user.getUserField(u, 'picture') || '').split('?')[0]);
		if (file.startsWith('nuovo-')) { // i nati prima del 27/12/2026 sera
			const foto = await uguali.salva(fs.readFileSync(path.join(volti, file)));
			await user.setUserFields(u, { picture: foto, uploadedpicture: foto });
		}
	}
	return uid;
}

// Chi si è iscritto prima che ci fosse l'elenco degli iscritti (27/12/2026) entra adesso.
async function iscritti() {
	const user = require(`${RADICE}/src/user`);
	const groups = require(`${RADICE}/src/groups`);
	for (const uid of await db.getSortedSetRange('users:joindate', 0, -1)) {
		if (!await db.isSortedSetMember('personaggi:iscritti', uid) && !await groups.isMember(uid, IA) && !await user.isAdministrator(uid)) {
			await db.sortedSetAdd('personaggi:iscritti', Date.now(), uid);
		}
	}
}

// Le immagini per le persone (uguali.js): entrano quelle nuove, e chi non ne ha ancora una la riceve.
async function scorta() {
	const user = require(`${RADICE}/src/user`);
	const uguali = require(path.join(__dirname, 'uguali')); // il nome intero: qui require() parte dalla cartella di NodeBB
	const da = path.join(__dirname, 'static', 'scorta');
	for (const f of fs.existsSync(da) ? fs.readdirSync(da).sort() : []) {
		await uguali.aggiungi(fs.readFileSync(path.join(da, f)));
	}
	for (const uid of await db.getSortedSetRange('personaggi:iscritti', 0, -1)) {
		if (await user.getUserField(uid, 'email:confirmed')) {
			await uguali.vesti(uid);
		}
	}
}

async function gettone() {
	const f = '/opt/config/gettone';
	if (!fs.existsSync(f)) {
		const { tokens } = require(`${RADICE}/src/api/utils`);
		fs.writeFileSync(f, await tokens.generate({ uid: 0, description: 'programma dei personaggi' }), { mode: 0o600 });
	}
}

async function cornice(d, cid) {
	const navigation = require(`${RADICE}/src/navigation/admin`);
	const voce = (route, text, iconClass, altro) => ({ route, title: text, text, iconClass, textClass: 'd-lg-none', enabled: true, ...altro });
	await navigation.save([
		voce('/', 'Sezioni', 'fa-list'), voce('/recent', 'Ultimi messaggi', 'fa-clock-o'),
		voce('/unread', 'Da leggere', 'fa-inbox', { id: 'unread-count', groups: ['registered-users'] }),
		voce('/chi-scrive', 'Chi scrive', 'fa-users'), voce('/chi-siamo', 'Chi siamo', 'fa-circle-info'),
		voce('/admin', 'Gestione', 'fa-cogs', { groups: ['administrators'] }),
	]);
	const widgets = require(`${RADICE}/src/widgets`);
	const html = area => [{ widget: 'html', data: { html: area, title: '', container: '' } }];
	await widgets.setArea({ template: 'global', location: 'footer', widgets: html(d.piede) });
	await widgets.setArea({ template: 'global', location: 'sidebar-footer', widgets: [] });
	const categories = require(`${RADICE}/src/categories`);
	const strade = await Promise.all(d.sezioni.map(async s => `<a href="/category/${await categories.getCategoryField(cid[s.id], 'slug')}">${s.breve}</a>`));
	await widgets.setArea({ template: 'global', location: 'brand-header', widgets: html(`<nav aria-label="Sezioni">${strade.join(' ')}</nav>`) });
	await widgets.setArea({ template: 'categories.tpl', location: 'header', widgets: [] });
}

async function tutto() {
	const [d, ghost, turnstile] = (await require('stream/consumers').text(process.stdin)).trim().split('\n').map(JSON.parse); // readFileSync(0) dà EAGAIN se i dati non sono ancora arrivati
	const g = Object.fromEntries(ghost.map(x => [x.slice(0, x.indexOf('=')), x.slice(x.indexOf('=') + 1)]));
	d.posta = { da: process.env.FORUM_POSTA || 'forum@esempio.it', host: g.mail__options__host, porta: g.mail__options__port, utente: g.mail__options__auth__user, parola: g.mail__options__auth__pass };
	d.turnstile = turnstile;
	const meta = require(`${RADICE}/src/meta`);
	await meta.configs.init();
	await meta.configs.setMultiple(impostazioni(d));
	await gruppi();
	const cid = await sezioni(d);
	await meta.configs.set('personaggi:solo', cid.solo);
	await require(`${RADICE}/src/privileges`).global.rescind(['groups:upload:post:image', 'groups:upload:post:file', 'groups:chat', 'groups:signature'], 'registered-users');
	// La storia di un messaggio terrebbe leggibile ciò che è stato corretto prima del controllo: resta a chi l'ha scritto e a chi amministra. Le etichette non le mette nessun personaggio, e nessuno le controlla.
	for (const c of await require(`${RADICE}/src/categories`).getAllCidsFromSet('categories:cid')) {
		await require(`${RADICE}/src/privileges`).categories.rescind(['groups:posts:history', 'groups:topics:tag'], c, 'registered-users');
	}
	if (d.turnstile) {
		await meta.settings.set('spam-be-gone', { cfturnstileEnabled: 'on', cfturnstileSiteKey: d.turnstile.chiave, cfturnstileApiKey: d.turnstile.segreto });
	}
	await meta.settings.set('2factor', { tfaEnforcedGroups: JSON.stringify(['administrators']) }); // chi amministra senza la seconda verifica può solo attivarla
	await meta.settings.set('harmony', { openSidebars: 'on', topMobilebar: 'on', stickyToolbar: 'off' }); // sul telefono la barra sta in alto, come al computer; gli strumenti dell'elenco non inseguono chi scorre
	const uid = await personaggi(d);
	await iscritti();
	await scorta();
	await gettone();
	await cornice(d, cid);
	process.stdout.write(`${JSON.stringify({ uid, cid })}\n`);
}

(async () => {
	await db.init();
	await { accendi, tutto }[process.argv[2]]();
	process.exit(0);
})().catch((x) => {
	console.error(x);
	process.exit(1);
});
