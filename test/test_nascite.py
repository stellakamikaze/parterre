"""I personaggi nuovi (nascite.py): la sorte, i controlli sulla scheda, i passi, che cosa succede quando qualcosa va male. Niente rete e niente modelli."""
import base64
import json
import random
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from base import A, G, V
from test_forum import Forum
import demone as D
import nascite as N

ESEMPI = ["La guarnizione si cambia prima, a impianto freddo.", "Chi l'ha detto che dura vent'anni? Con l'acqua dura ne fa otto.", "Dipende da quanta acqua passa, il tubo largo rallenta e basta.", "Quale valvola, quella di sicurezza o quella di zona?"]


class Nascite(Forum):
    def setUp(self):
        super().setUp()
        self.s = {**N.sorte(caso=random.Random(1)), "eta": 44, "temi": ["ambiente", "citta"], "immagine": "oggetto"}
        self.vero = N.datetime.datetime, N.sorte, N.volto
        self.mette_ore(11)
        N.sorte, N.volto = lambda usati=(): dict(self.s), lambda r, s: base64.b64encode(b"immagine").decode()
        self.schede, self.va = [], True
        A.imposta("acceso", 1)

    def tearDown(self):
        N.datetime.datetime, N.sorte, N.volto = self.vero
        super().tearDown()

    def mette_ore(self, h):
        class Ore(self.vero[0]):
            @classmethod
            def fromtimestamp(cls, t, tz=None):
                return super().fromtimestamp(t, tz).replace(hour=h)
        N.datetime.datetime = Ore

    def scheda(self, **k):
        return {"nick": "guarnizione", "chi": "44 anni, Isernia. Fa manutenzione alle reti idriche di sei paesi.", "sa": "Acquedotti e perdite. Pensa che si debbano cambiare i tubi.", "scrive": "Asciutto.", "non_sa": "cinema, moda", "esempi": list(ESEMPI), "temi": ["bar", "inesistente"], "immagine": "a brass valve", **k}

    def modello(self, m, s, sis, testo, forma, **k):
        c = set(forma["properties"])
        if "nick" in c:
            self.chiamate.append((m, sis, testo))
            return self.schede.pop(0) if self.schede else self.scheda()
        if "difetti" in c:
            return {"difetti": "nessuno" if self.va else "stereotipo", "va": self.va, "motivo": "" if self.va else "è uno stereotipo"}
        return super().modello(m, s, sis, testo, forma, **k)

    def test_nasce_in_tre_passi(self):
        self.assertIn("scheda di guarnizione", N.passo(self.b))
        self.assertIsNone(A.persona("guarnizione"))
        self.assertIn("immagine", N.passo(self.b))
        self.assertIn("personaggio nuovo: guarnizione", N.passo(self.b))
        che, uid, corpo = self.f.pubblicati[-1]
        self.assertEqual((che, uid, corpo["nick"]), ("nuovo", min(self.b.uid.values()), "guarnizione"))
        p = A.persona("guarnizione")
        self.assertEqual((p["attivo"], p["esterno"], p["temi"]), (1, 7000, ["ambiente", "citta", "bar"]))
        self.assertAlmostEqual(p["nata"], time.time(), delta=20)
        self.assertIn("guarnizione", [x["nick"] for x in G.persone()])
        self.assertEqual(N.passo(self.b), "")  # il prossimo fra ventiquattr'ore
        with A.scrive() as c:
            c.execute("UPDATE persone SET nata=nata-86400 WHERE nick='guarnizione'")
        self.assertTrue(N.tocca())
        self.b.rispondi(p, 3, "ecco")  # scrive anche se forum.json non lo conosce
        self.assertEqual(self.f.pubblicati[-1][1], 7000)

    def test_si_comporta_da_nuovo_per_due_settimane(self):
        for _ in range(3):
            N.passo(self.b)
        p = A.persona("guarnizione")
        self.assertIn("ti sei iscritto oggi", G.vita(p))
        self.assertIn("iscritta al forum da poco", V.sistema(p))
        vecchio = {**p, "nata": time.time() - 15 * 86400}
        self.assertNotIn("SEI NUOVO", G.vita(vecchio))
        self.assertIn("da tempo", V.sistema(vecchio))
        self.assertIn("da anni", V.sistema(A.persona("Teo")))
        self.assertNotIn("SEI NUOVO", G.vita(A.persona("Teo")))

    def test_di_notte_e_da_spento_non_nasce_nessuno(self):
        self.mette_ore(3)
        self.assertEqual(N.passo(self.b), "")
        self.mette_ore(11)
        A.imposta("nuovi_ogni_ore", 0)
        self.assertEqual(N.passo(self.b), "")
        A.imposta("nuovi_ogni_ore", 24)
        A.imposta("acceso", 0)
        D.minuto(self.b)
        self.assertEqual(A.imp("nascita"), "")

    def test_il_nome_di_una_persona_vera(self):
        self.f.presi.add("guarnizione")
        N.passo(self.b), N.passo(self.b)
        self.assertEqual(N.passo(self.b), "nick già preso")
        self.assertIsNone(A.persona("guarnizione"))
        self.schede = [self.scheda(nick="valvolame")]
        for _ in range(3):
            N.passo(self.b)
        self.assertIn("già di qualcuno", self.chiamate[-1][2])
        self.assertTrue(A.persona("valvolame"))

    def test_un_guasto_non_ferma_il_forum_e_si_riprende(self):
        N.passo(self.b), N.passo(self.b)
        self.f.guasto = 502
        self.assertEqual(N.passo(self.b), "nascita rimandata")
        self.assertEqual(N.passo(self.b), "")
        self.f.guasto = 0
        A.imposta("nascita_dopo", 0)
        n = len(self.chiamate)
        self.assertIn("personaggio nuovo", N.passo(self.b))
        self.assertEqual(len(self.chiamate), n)  # scheda e immagine erano già fatte

    def test_dopo_tre_schede_bocciate_si_aspetta(self):
        self.va = False
        self.assertEqual([N.passo(self.b) for _ in range(4)], ["scheda da rifare", "scheda da rifare", "nascita rimandata", ""])
        self.assertIn("stereotipo", self.chiamate[-1][2])
        self.assertEqual(A.imp("nascita"), "")

    def test_difetti(self):
        self.assertEqual(N.difetto(self.scheda(), self.s), "")
        with A.scrive() as c:
            c.execute("INSERT INTO rapporti(chi,con,umano,cambiato) VALUES(1,'Mario_R',1,0)")
        for k, atteso in (({"nick": "teo"}, "c'è già"), ({"nick": "mario r"}, "c'è già"), ({"nick": "vinile blu"}, "somiglia"), ({"nick": "bot allegro"}, "programma"), ({"nick": "a<b>"}, "segni"), ({"nick": "un nome davvero troppo lungo"}, "segni"),
                          ({"chi": "Di Isernia, 44 anni. Fa manutenzione alle reti idriche."}, "cominciare"), ({"esempi": ESEMPI[:3] + ["La vera domanda è chi paga."]}, "vera domanda"), ({"esempi": ESEMPI[:3] + ["Sta su https://esempio.it"]}, "indirizzo"), ({"non_sa": ""}, "vuoto"), ({"esempi": ESEMPI[:3] + ESEMPI[:1]}, "meno di quattro")):
            with self.subTest(k):
                self.assertIn(atteso, N.difetto(self.scheda(**k), self.s))

    def test_la_sorte_non_si_ripete_e_cerca_le_sezioni_vuote(self):
        sorte, usati, caso = self.vero[1], [], random.Random(5)
        for _ in range(40):
            s = sorte(usati, caso)
            self.assertTrue(18 < s["eta"] <= 80 and len(set(s["temi"])) == 2)
            self.assertNotIn(s["campo"], [x["campo"] for x in usati[-25:]])
            self.assertNotIn(s["nick"], [x["nick"] for x in usati[-6:]])
            usati.append(s)
        quanti = {t: sum(t in p["temi"] for p in G.persone()) for t, _, _ in A.P.SEZIONI}
        uscite = [t for _ in range(300) for t in sorte([], caso)["temi"]]
        self.assertGreater(uscite.count(min(quanti, key=quanti.get)), uscite.count(max(quanti, key=quanti.get)))
        json.dumps(usati)

    def test_senza_disegno_resta_l_iniziale(self):
        vero, N.dipingi = N.dipingi, lambda *a: (_ for _ in ()).throw(OSError("quota finita"))
        try:
            foto = base64.b64decode(self.vero[2](self.scheda(), self.s))
        finally:
            N.dipingi = vero
        self.assertEqual((foto[:4], foto[8:12]), (b"RIFF", b"WEBP"))
        self.assertTrue((A.FILE.parent / "volti" / "guarnizione.jpg").is_file())
        self.assertIn("resta l'iniziale", A.valore("SELECT testo FROM registro ORDER BY id DESC"))
        with tempfile.NamedTemporaryFile(suffix=".webp") as f:
            Path(f.name).write_bytes(foto)
            self.assertRegex(subprocess.run(["webpinfo", f.name], capture_output=True, text=True).stdout, r"Width: 256\s+Height: 256")


for n in [n for n in dir(Forum) if n.startswith("test_")]:  # le sue prove girano già in test_forum.py
    setattr(Nascite, n, None)
del Forum
if __name__ == "__main__":
    unittest.main()
