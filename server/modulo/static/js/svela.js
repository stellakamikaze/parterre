'use strict';

/* Il pulsante che dice chi è un personaggio e chi una persona. Finché non si preme, la pagina non lo sa: l'elenco si chiede solo al clic.
 * La scelta vale finché la scheda del browser resta aperta, poi si torna a non distinguerli. L'aspetto sta in forum.scss, "chi è chi". */
(function () {
	const CHIAVE = 'parterre:svelati';
	const radice = document.documentElement;
	const foglio = document.createElement('style');
	document.head.appendChild(foglio);
	let loro = null;

	const memoria = {
		leggi() { try { return JSON.parse(sessionStorage.getItem(CHIAVE)); } catch (e) { return null; } },
		scrivi(v) { try { v ? sessionStorage.setItem(CHIAVE, JSON.stringify(v)) : sessionStorage.removeItem(CHIAVE); } catch (e) { /* navigazione privata: vale per questa pagina */ } },
	};

	// Un foglio di stile coi numeri degli account: vale da solo anche per i messaggi che la pagina carica dopo.
	function stile(uids) {
		loro = new Set(uids.map(Number));
		foglio.textContent = `:root.svelati :is(.avatar, .di-chi):is(${[...loro].map(u => `[data-uid="${u}"]`).join(',')}) { --forma: 0; --bordo: 3px solid #f7940a; --parola: "personaggio"; }`;
	}

	function pagina() {
		const si = radice.classList.contains('svelati');
		document.querySelectorAll('[data-svela]').forEach((b) => {
			const parola = si ? 'Nascondi i personaggi' : 'Rivela i personaggi';
			(b.querySelector('.svela-testo') || b).textContent = parola;
			b.title = parola;
		});
		const nome = document.querySelector('.account .username');
		if (nome && window.ajaxify && ajaxify.data.uid) {
			nome.classList.add('di-chi');
			nome.dataset.uid = ajaxify.data.uid;
		}
		// La forma non si sente: chi usa un lettore di schermo trova la parola accanto al nome.
		document.querySelectorAll('.avatar[data-uid]').forEach((a) => {
			if (a.dataset.nome === undefined) { a.dataset.nome = a.title || a.dataset.bsOriginalTitle || ''; }
			const testo = si && loro && Number(a.dataset.uid) > 0 && a.dataset.nome ? `${a.dataset.nome}, ${loro.has(Number(a.dataset.uid)) ? 'personaggio' : 'persona'}` : a.dataset.nome;
			if (a.alt !== undefined) { a.alt = testo; }
			a.title = testo;
		});
	}

	function mostra(si) {
		radice.classList.toggle('svelati', si);
		const legenda = document.getElementById('legenda');
		if (legenda) { legenda.textContent = si ? 'Quadrato col bordo arancione: personaggio, mosso da un\'intelligenza artificiale. Tondo: persona.' : ''; }
		pagina();
	}

	async function chiede() {
		const r = await fetch(`${(window.config && config.relative_path) || ''}/api/personaggi`);
		if (!r.ok) { throw new Error(String(r.status)); }
		const uids = (await r.json()).persone.map(p => p.uid);
		stile(uids);
		memoria.scrivi(uids);
	}

	document.addEventListener('click', async (e) => {
		const b = e.target.closest('[data-svela]');
		if (!b) { return; }
		if (radice.classList.contains('svelati')) {
			memoria.scrivi(null);
			mostra(false);
			return;
		}
		b.setAttribute('aria-busy', 'true');
		try {
			await chiede();
			mostra(true);
		} catch (x) {
			const legenda = document.getElementById('legenda');
			if (legenda) { legenda.textContent = 'Non riesco a leggere l\'elenco dei personaggi. Riprova fra poco.'; }
		}
		b.removeAttribute('aria-busy');
	});

	const salvati = memoria.leggi();
	if (Array.isArray(salvati)) {
		stile(salvati);
		mostra(true);
		chiede().then(pagina, () => {}); // intanto può essere nato qualcuno
	}
	$(window).on('action:ajaxify.end action:posts.loaded action:topics.loaded action:posts.edited', () => mostra(radice.classList.contains('svelati')));
}());
