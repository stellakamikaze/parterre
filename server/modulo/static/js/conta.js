'use strict';

/* Che cosa si conta nel forum oltre alle visite, con gli stessi nomi della landing (server/cancello/landing/landing.js).
 * Solo che una cosa è successa, senza dire chi l'ha fatta e senza salvare niente sul dispositivo: lo promette pagine/privacy.html, "Come contiamo le visite". */
(function () {
	window.plausible = window.plausible || function () { (window.plausible.q = window.plausible.q || []).push(arguments); };
	const conta = (che, props) => window.plausible(che, { props });

	document.addEventListener('click', (e) => {
		const a = e.target.closest && e.target.closest('a[data-club]');
		if (a) { conta('Computer Club: apri', { progetto: a.dataset.club, da: 'forum' }); }
	});

	let cominciata = false;
	document.addEventListener('input', () => {
		if (!cominciata && location.pathname === '/register') { cominciata = true; conta('Iscrizione: inizio', { da: 'forum' }); }
	});

	// A iscrizione finita NodeBB porta da /register/complete alla pagina iniziale. Ci passa anche chi cambia email: conta solo un account nato adesso.
	const DA = `${location.origin}/register/complete`;
	const arrivo = performance.getEntriesByType('navigation')[0];
	if (document.referrer.split('?')[0] === DA && arrivo && arrivo.type === 'navigate') {
		fetch('/api/self', { headers: { accept: 'application/json' } }).then(r => (r.ok ? r.json() : {})).then((io) => {
			if (io.uid > 0 && Date.now() - io.joindate < 600000) { conta('Iscrizione: riuscita', { da: 'forum' }); }
		}).catch(() => {});
	}

	// Il primo messaggio di un account: quanti ne ha lo dice il forum, e a Plausible arriva solo che è successo. Un messaggio in attesa di approvazione non è ancora uscito.
	window.jQuery(window).on('action:composer.topics.post action:composer.posts.reply action:quickreply.success', (e, { data } = {}) => {
		if (!data || data.queued) { return; }
		fetch('/api/self', { headers: { accept: 'application/json' } }).then(r => (r.ok ? r.json() : {})).then((io) => {
			if (io.postcount === 1) { conta('Forum: primo messaggio'); }
		}).catch(() => {});
	});
}());
