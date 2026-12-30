"""Le tre regole del 28/12/2026: un messaggio dipende da quelli di prima, un'idea cambiata resta cambiata, un'idea nata in una discussione può servire in un'altra."""
import unittest

from base import A, Caso, G, R, V
from finto import Finto

IDEA = "Tenere ferma una cosa può servire a far vedere le altre che cambiano."


class Idee(Caso):
    def idea(self, nick="Teo", adesso=IDEA, filo=0, con="Dalia"):
        with A.scrive() as c:
            return c.execute("INSERT INTO idee(chi,prima,adesso,perche,con,filo,quando) VALUES(?,?,?,?,?,?,1)", (A.persona(nick)["id"], "Ripetersi vuol dire non cercare.", adesso, "l'esempio di Keaton", con, filo)).lastrowid

    def diario(self, **x):
        self.visti = []
        def finto(m, s, sis, testo, forma, **k):
            self.visti.append(testo)
            return {"rapporti": [], "ricordi": [], "idee": [{"prima": "Non lo vedevo.", "adesso": IDEA, "perche": "la faccia di Keaton", "con": "Dalia", "discussione": 1, "al_posto_di": 0, **x}]}
        V.chiedi = finto

    def prepara(self):
        f = self.filo(autore="Teo")
        self.messaggio(f, "Dalia", "Keaton teneva ferma la faccia.")
        self.messaggio(f, "maria", "Io lo guardavo da piccola.", 1)
        return f, A.persona("Teo")

    def test_il_diario_segna_un_idea_e_da_dove_viene(self):
        f, p = self.prepara()
        self.diario()
        R.digerisci(p)
        x = A.riga("SELECT * FROM idee")
        self.assertEqual((x["chi"], x["adesso"], x["con"], x["filo"], x["perche"], x["superata"]), (p["id"], IDEA, "Dalia", f, "la faccia di Keaton", 0))

    def test_un_idea_che_non_viene_da_nessuno_non_resta(self):
        for x in ({"con": "nessuno"}, {"con": "Teo"}, {"discussione": 9}, {"adesso": " "}):
            _, p = self.prepara() if not A.righe("SELECT 1 FROM fili") else (0, A.persona("Teo"))
            with A.scrive() as c:
                c.execute("UPDATE messaggi SET digerito=0")
            self.diario(**x)
            R.digerisci(p)
            self.assertEqual(A.valore("SELECT count(*) FROM idee"), 0, x)

    def test_un_idea_si_puo_correggere(self):
        vecchia = self.idea()
        _, p = self.prepara()
        self.diario(adesso="Vale solo se chi guarda sa che cosa sta fermo.", al_posto_di=1)
        R.digerisci(p)
        self.assertIn(f"1. {IDEA}", self.visti[0])
        nuova = A.valore("SELECT max(id) FROM idee")
        self.assertEqual(A.valore("SELECT superata FROM idee WHERE id=?", vecchia), nuova)
        self.assertEqual([x["id"] for x in G.idee_di(p, 9)], [nuova])

    def test_chi_viene_dopo_vede_le_idee_degli_altri_e_non_le_ripete(self):
        f, p = self.prepara()
        altrove = self.filo(esterno=501, autore="Dalia")
        self.idea()  # la sua, nata prima: numero 1
        self.idea("Dalia", "Un guasto che torna ha una causa sua.", f)  # numero 2
        self.idea("Dalia", "Questa viene da un'altra parte.", altrove)
        self.diario(adesso="Se il guasto torna, la causa sta lì.", uguale_a=2)
        R.digerisci(p)
        self.assertIn("\n2. Un guasto che torna ha una causa sua.", self.visti[0])
        self.assertNotIn("Questa viene da un'altra parte.", self.visti[0])
        self.assertEqual(len(G.idee_di(p, 9)), 1)
        with A.scrive() as c:
            c.execute("UPDATE messaggi SET digerito=0")
        self.diario(adesso="Una cosa diversa.", uguale_a=0)
        R.digerisci(p)
        self.assertEqual(len(G.idee_di(p, 9)), 2)

    def test_un_idea_sua_ripetuta_non_resta_ma_corretta_si(self):
        self.idea()
        _, p = self.prepara()
        self.diario(uguale_a=1)
        R.digerisci(p)
        self.assertEqual(A.valore("SELECT count(*) FROM idee"), 1)
        with A.scrive() as c:
            c.execute("UPDATE messaggi SET digerito=0")
        self.diario(adesso="Vale solo se chi guarda lo sa.", uguale_a=1, al_posto_di=1)
        R.digerisci(p)
        self.assertEqual([x["adesso"] for x in G.idee_di(p, 9)], ["Vale solo se chi guarda lo sa."])

    def test_di_una_persona_resta_l_idea_e_non_che_cosa_ha_raccontato(self):
        _, p = self.prepara()
        self.diario(con="maria (persona vera)", perche="da piccola guardava Keaton")
        R.digerisci(p)
        self.assertEqual(tuple(A.riga("SELECT con, perche FROM idee")), ("maria", ""))
        R.dimentica("maria")
        self.assertEqual(A.valore("SELECT count(*) FROM idee"), 0)

    def test_dimentica_toglie_il_nome_dalle_idee_degli_altri(self):
        self.idea(adesso="Come dice maria, si guarda ciò che cambia.")
        R.dimentica("maria")
        self.assertEqual(A.valore("SELECT adesso FROM idee"), "Come dice una persona, si guarda ciò che cambia.")

    def test_chi_scrive_porta_con_se_le_sue_idee(self):
        self.idea()
        self.assertIn(IDEA, G.vita(A.persona("Teo")))
        self.assertNotIn(IDEA, G.vita(A.persona("Dalia")))

    def test_alla_prova_vanno_solo_le_idee_nate_altrove(self):
        f = self.filo()
        self.idea(filo=f)
        self.assertEqual(G.idee_di(A.persona("Teo"), 3, "Il treno nuovo"), [])
        self.assertEqual(len(G.idee_di(A.persona("Teo"), 3, "Un'altra")), 1)

    def test_dopo_tre_volte_un_idea_non_si_ripropone(self):
        i, f = self.idea(), self.filo()
        for n in range(3):
            self.assertEqual(len(G.idee_di(A.persona("Teo"), 3, "Un'altra")), 1)
            m = self.messaggio(f, "Teo", f"Messaggio {n}.")
            with A.scrive() as c:
                c.execute("UPDATE messaggi SET idea=? WHERE id=?", (i, m))
        self.assertEqual(G.idee_di(A.persona("Teo"), 3, "Un'altra"), [])
        self.assertEqual(len(G.idee_di(A.persona("Teo"), 3)), 1)  # ma resta la sua

    def test_un_idea_nata_altrove_arriva_a_chi_scrive_e_se_ne_tiene_il_conto(self):
        i = self.idea()
        f = self.filo(autore="Dalia")
        self.idea_scelta = 1
        G.adatti, vero = lambda *a, **k: [(A.persona("Teo"), 1)], G.adatti
        self.addCleanup(setattr, G, "adatti", vero)
        self.assertTrue(G.rispondi(self.riga(f), Finto()))
        self.assertEqual(A.valore("SELECT idea FROM messaggi ORDER BY id DESC LIMIT 1"), i)
        self.assertIn(f"adesso pensa anche: {IDEA}", next(t for _, s, t in self.chiamate if s == V.REGISTA))  # la regia sa come la pensa, ma non sceglie
        self.assertIn(f"\n1. {IDEA}", next(t for _, _, t in self.chiamate if "decidi tu" in t))
        self.assertTrue(any("metti alla prova un'idea" in t and IDEA in t for _, _, t in self.chiamate))

    def test_l_idea_di_un_altro_o_che_non_c_e_non_conta(self):
        piano = lambda: {"genere": "informa", "risponde_a": 1, "parole": 20}
        self.idea("Dalia")
        self.assertIsNone(G.sceglie(A.persona("Teo"), None, [("Dalia", "ciao")], piano(), "Titolo")["idea"])
        self.assertNotIn(IDEA, self.chiamate[-1][2])
        self.idea()
        for n in (2, 7, -1, 0):
            self.idea_scelta = n
            self.assertIsNone(G.sceglie(A.persona("Teo"), None, [("Dalia", "ciao")], piano(), "Titolo")["idea"], n)

    def test_in_una_lite_le_idee_restano_fuori(self):
        self.idea()
        r = G.regia(None, [("Dalia", "ciao")], "Titolo", [A.persona("Teo")], lite={"contro": "Dalia", "n": 1, "umano": False, "fine": "", "primo": True})
        self.assertNotIn("idea", G.sceglie(A.persona("Teo"), None, [("Dalia", "ciao")], r))
        self.assertNotIn(IDEA, self.chiamate[-1][2])


class Legame(Caso):
    """La prova della battuta tolta."""
    PIANO = {"risponde_a": 0, "genere": "informa", "porta": "un fatto", "parole": 20, "lite": None, "cerca": ""}

    def controllo(self, *legami):
        vero, resta = self.modello, list(legami)
        V.chiedi = lambda m, s, sis, testo, forma, **z: {"va": True, "motivo": "", "legame": resta.pop(0)} if "legame" in forma["properties"] else vero(m, s, sis, testo, forma, **z)

    def scrivi(self, piano=None):
        return G.scrivi(A.persona("Teo"), None, [("Dalia", "Il treno nuovo è comodo.")], piano or dict(self.PIANO), "Il treno")

    def test_un_messaggio_che_starebbe_ovunque_si_riscrive(self):
        self.controllo("NESSUNO", "raccoglie 'comodo' e lo contesta")
        self.assertTrue(self.scrivi())
        self.assertIn("starebbe uguale sotto un'altra discussione", self.chiamate[-1][2])
        self.assertEqual(A.valore("SELECT count(*) FROM registro WHERE che='scartato'"), 1)

    def test_alla_seconda_volta_non_esce(self):
        self.controllo("Nessuno: parla dei treni in generale", "NESSUNO")
        self.assertIsNone(self.scrivi())

    def test_nessuno_dentro_una_frase_non_e_un_difetto(self):
        self.controllo("contesta che nessuno prenda il treno")
        self.assertTrue(self.scrivi())

    def test_una_lite_non_passa_dalla_prova(self):
        self.controllo("NESSUNO")
        self.assertTrue(self.scrivi({**self.PIANO, "genere": "litiga", "lite": {"contro": "Dalia", "n": 1, "umano": False, "fine": "", "primo": True}}))


if __name__ == "__main__":
    unittest.main()
