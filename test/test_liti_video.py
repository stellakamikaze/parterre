"""I video linkati dalle persone (video.py) e le liti (liti.py). Niente rete e niente modelli."""
import json
import random
import signal
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from base import A, Caso, Finto, G, V
import liti as L
import rapporti as R
import video

U = "https://www.youtube.com/watch?v=abc"
SCHEDA = {"url": U, "titolo": "Un video", "canale": "Uno", "dura": "10:00", "sentito": True, "visto": True, "riassunto": "Parla di treni.", "tesi": "", "punti": [{"minuto": "2:05", "che": "I treni costano."}], "si_vede": [], "frasi": [], "dubbi": []}


class Video(Caso):
    def setUp(self):
        super().setUp()
        self.vero, video.guarda = video.guarda, lambda u, chiedi: SCHEDA

    def tearDown(self):
        video.guarda = self.vero
        super().tearDown()

    def test_solo_i_siti_dei_video(self):
        self.assertEqual(video.trova(f"guardate ({U}). E http://192.168.1.1/a.mp4 https://youtube.com.male.it/x https://a@youtu.be/x https://youtu.be:9/x https://youtu.be/x!"), [U, "https://youtu.be/x"])

    def test_il_link_apre_al_minuto(self):
        self.assertEqual(video.al_minuto(U + "&t=3", "1:02:05"), U + "&t=3725s")
        self.assertEqual(video.al_minuto("https://vimeo.com/1", "2:05"), "https://vimeo.com/1")

    def test_i_sottotitoli(self):
        with TemporaryDirectory() as t:
            f = Path(t) / "s.it.vtt"
            f.write_text("WEBVTT\n\n00:01:02.000 --> 00:01:04.000\n<b>Ciao</b> a tutti\n\n00:01:04.000 --> 00:01:05.000\nCiao a tutti\n")
            self.assertEqual(video.righe_sottotitoli(f), [(62, "Ciao a tutti")])

    def test_un_parlato_anomalo_si_accorcia_e_finisce(self):
        """Pochi blocchi enormi: togliendone uno ogni otto non si scendeva mai sotto il massimo, e il programma restava lì."""
        def basta(*a):
            raise AssertionError("a_blocchi non finisce")
        prima = signal.signal(signal.SIGALRM, basta)
        self.addCleanup(signal.signal, signal.SIGALRM, prima)
        self.addCleanup(signal.setitimer, signal.ITIMER_REAL, 0)
        for r in ([(0, "a" * 200_000)], [(n * 30, "b" * 40_000) for n in range(7)], [(n * 30, "c" * 1000) for n in range(500)]):
            signal.setitimer(signal.ITIMER_REAL, 2)
            t = video.a_blocchi(r)
            self.assertTrue(50 < len(t) <= 111_000 + 12 * len(t.splitlines()), len(t))
        self.assertEqual(video.a_blocchi([(0, "ciao"), (3, "a tutti"), (60, "fine")]), "[0:00] ciao a tutti\n[1:00] fine")

    def test_prima_si_guarda_poi_si_risponde(self):
        A.imposta("acceso", 1)
        f = self.filo(autore="maria", umano=1, testo=f"Che ne pensate? {U}", quando=time.time() - 3000)
        self.assertEqual(G.passo(Finto()), "video guardato")
        self.detti = ["I treni costano e basta, si sapeva da anni.", "Il video [dice che costano](101), e su questo non mi convince proprio."]
        self.assertEqual(G.passo(Finto()), "risposta a una persona vera")
        m = G.filo_di(f)[-1]
        self.assertEqual((m["testo"], m["registro"]), ("Il video dice che costano, e su questo non mi convince proprio.", U + "&t=125s"))
        self.assertTrue(any("I treni costano" in t for _, _, t in self.chiamate))
        R.dimentica("maria")
        self.assertEqual(A.valore("SELECT count(*) FROM video"), 0)

    def test_un_video_che_non_si_apre_si_dice(self):
        def rotto(u, chiedi):
            raise RuntimeError("niente")
        video.guarda = rotto
        f = self.filo(autore="maria", umano=1, testo=U)
        self.assertEqual([video.passo(None) for _ in range(3)], ["video non guardato", "video non guardato", ""])
        self.assertIn("NON SI APRE", V.materiale(G.materia(A.riga("SELECT * FROM fili WHERE id=?", f))))


class Liti(Caso):
    def setUp(self):
        super().setUp()
        A.imposta("liti_al_giorno", 5)
        self.caso, random.random = random.random, lambda: .25  # accende una lite, non fa entrare un terzo
        self.pieni, G.presenti_ora = G.presenti_ora, lambda: set()

    def tearDown(self):
        random.random, G.presenti_ora = self.caso, self.pieni
        super().tearDown()

    def riga(self, f):
        return A.riga("SELECT * FROM fili WHERE id=?", f)

    def test_fra_personaggi_nasce_va_avanti_e_finisce(self):
        f = self.filo(autore="bastian.contrario")
        with A.scrive() as c:
            c.execute("UPDATE persone SET attivo=0 WHERE nick NOT IN ('laZanzara','bastian.contrario')")
        G.rispondi(self.riga(f), Finto())
        l = A.riga("SELECT * FROM liti")
        self.assertEqual((l["uno"], l["altro"], l["battute"], l["chiusa"]), ("laZanzara", "bastian.contrario", 1, 0))
        self.assertLess(L.simpatia(A.persona("laZanzara"), "bastian.contrario"), -2)
        self.assertEqual(G.ritmo(set()), .3)
        for _ in range(12):
            if A.valore("SELECT chiusa FROM liti"):
                break
            G.rispondi(self.riga(f), Finto())
        self.assertEqual(A.valore("SELECT chiusa FROM liti"), 1)
        autori = [x["autore"] for x in G.filo_di(f)]
        self.assertTrue(all(a != b for a, b in zip(autori, autori[1:])))
        self.assertEqual(A.valore("SELECT battute FROM liti"), l["tetto"])

    def test_con_una_persona_e_poi_basta(self):
        f, self.clima = self.filo(autore="maria", umano=1), "acceso"
        with A.scrive() as c:
            c.execute("UPDATE persone SET litiga=1")  # chi risponde esce a sorte, e qualcuno non litiga mai
        random.random = lambda: 0
        G.rispondi(self.riga(f), Finto(), G.filo_di(f)[-1])
        self.assertEqual(A.valore("SELECT count(*) FROM liti WHERE umano=1 AND altro='maria' AND chiusa=0"), 1)
        self.assertTrue(L.in_pace("maria"))  # nessun altro se la prende con lei
        self.assertNotIn("maria", " ".join(t for _, _, t in self.chiamate))
        self.clima = "basta"
        self.messaggio(f, "maria", "Basta, per favore.", 1)
        G.rispondi(self.riga(f), Finto(), G.filo_di(f)[-1])
        self.assertEqual(G.filo_di(f)[-1]["mossa"], "informa")
        self.assertEqual(A.valore("SELECT chiusa FROM liti"), 2)
        self.assertFalse(L.se_la_prende(A.persona("laZanzara"), {"autore": "maria"}, "acceso"))

    def test_chi_non_provoca_e_nuovo_non_viene_attaccato(self):
        random.random = lambda: 0
        self.filo(autore="maria", umano=1)
        self.assertFalse(L.se_la_prende(A.persona("laZanzara"), {"autore": "maria"}, "normale"))
        self.assertFalse(L.se_la_prende(A.persona("suor Tecla"), {"autore": "maria"}, "acceso"))
        A.imposta("liti_al_giorno", 0)
        self.assertFalse(L.se_la_prende(A.persona("laZanzara"), {"autore": "maria"}, "acceso"))

    def test_lo_sfogo_gia_uscito_non_torna(self):
        piano = {"risponde_a": 1, "porta": "x", "genere": "litiga", "parole": 30, "lite": {"contro": "Caspar", "umano": False, "fine": ""}}
        chiede = lambda testo: V.compito_risposta({"nick": "marta_tornio"}, None, [("Caspar", testo)], piano)
        self.assertIn("non usarle: cavolo.", chiede("Un rottame, Cavolo!"))
        self.assertNotIn("non usarle", chiede("Un cavolfiore."))

    def test_certe_parole_non_passano_mai(self):
        self.assertTrue(L.MAI.search("sei un ritardato") and L.MAI.search("so dove abiti"))
        self.assertFalse(L.MAI.search("hai scritto una cazzata e non hai letto"))
