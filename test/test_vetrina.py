import json
import time

from base import A, Caso
import vetrina as W

ORA = time.time()


class Motore:
    def __init__(self):
        self.mandate = []

    def vetrina(self, rete):
        self.mandate.append(rete)


class Vetrina(Caso):
    """Il grafo dei rapporti per la landing: solo personaggi, e niente che riguardi una persona vera."""
    def setUp(self):
        super().setUp()
        W._mandata = W._guasto = None
        with A.scrive() as c:
            c.execute("DELETE FROM storia_rapporti")
            c.execute("DELETE FROM rapporti")

    def cambia(self, chi, con, v, perche, quando=ORA, umano=0):
        with A.scrive() as c:
            c.execute("INSERT INTO storia_rapporti(chi,con,quando,simpatia,confidenza,pensa,perche) SELECT id,?,?,?,1,'',? FROM persone WHERE nick=?", (con, quando, v, perche, chi))
            c.execute("INSERT OR REPLACE INTO rapporti(chi,con,umano,simpatia,confidenza,pensa,cambiato) SELECT id,?,?,?,1,'',? FROM persone WHERE nick=?", (con, umano, v, quando, chi))

    def fatti(self):
        return [(f["a"], f["b"], f["v"], f["che"], f["perche"]) for f in W.rete()["fatti"]]

    def test_i_cambiamenti_in_ordine_con_la_media_dei_due(self):
        self.cambia("Teo", "Dalia", 2, "Porta i conti.", ORA - 50)
        self.cambia("Dalia", "Teo", 1, "Risponde a tono.", ORA - 40)
        self.cambia("Teo", "Dalia", 1, "Ha esagerato.", ORA - 30)
        self.assertEqual(self.fatti(), [("Teo", "Dalia", 2, "su", "Porta i conti"), ("Dalia", "Teo", 1.5, "su", "Risponde a tono"), ("Teo", "Dalia", 1, "giu", "Ha esagerato")])

    def test_delle_persone_non_esce_niente(self):
        f = self.filo()
        self.messaggio(f, "Maria", "Ciao", umano=1, esterno=1)
        with A.scrive() as c:
            c.execute("INSERT INTO iscritti(uid,nome,quando) VALUES(9,'gio.verdi',?)", (ORA,))
        self.cambia("Teo", "Maria", 3, "Simpatica.", umano=1)
        for perche in ("Ha difeso maria.", "Con gio.verdi è stata gentile", "Ti ha dato ragione", "Ha aiutato Persona1"):
            self.cambia("Teo", "Dalia", 1, perche)
        self.cambia("Teo", "Dalia", 1, "Conosce la Marianna")
        r = W.rete()
        self.assertEqual([x["perche"] for x in r["fatti"]], ["", "", "", "", "Conosce la Marianna"])
        self.assertNotRegex(json.dumps(r).replace("Marianna", ""), r"(?i)maria|verdi")

    def test_una_lite_comincia_e_finisce_una_volta_sola(self):
        f = self.filo()
        self.messaggio(f, "Dalia", "No.", esterno=2)
        lite = 'Avete litigato in "Il treno nuovo".'
        for i, (a, b) in enumerate((("Teo", "Dalia"), ("Dalia", "Teo")) * 2):
            self.cambia(a, b, -i, lite, ORA - 60 + i)
        self.assertEqual([x[3:] for x in self.fatti()], [("lite", "Il treno nuovo"), ("fine", "Il treno nuovo")])
        with A.scrive() as c:
            c.execute("INSERT INTO liti(filo,uno,altro,nata,ultima,tetto) VALUES(?,'Dalia','Teo',?,?,4)", (f, ORA, ORA))
        self.assertEqual([x[3] for x in self.fatti()], ["lite"])  # è ancora in corso
        self.messaggio(f, "maria", "Calma", umano=1, esterno=3)
        self.assertEqual(self.fatti()[0][3:], ("lite", ""))  # c'è entrata una persona: il titolo no

    def test_gli_ultimi_fatti_e_prima_com_erano(self):
        prima, W.QUANTI = W.QUANTI, 1
        try:
            self.cambia("Teo", "Dalia", 2, "Uno", ORA - 50)
            self.cambia("Dalia", "Teo", 1, "Due", ORA - 40)
            self.cambia("Teo", "Dalia", 3, "Tre", ORA - 30)
            r = W.rete()
        finally:
            W.QUANTI = prima
        self.assertEqual((r["fermi"], [f["perche"] for f in r["fatti"]]), ([["Dalia", "Teo", 1.5]], ["Tre"]))

    def test_si_manda_solo_quando_cambia_e_un_guasto_non_ferma_i_personaggi(self):
        m = Motore()
        self.cambia("Teo", "Dalia", 2, "Uno")
        W.passo(m), W.passo(m)
        self.assertEqual(len(m.mandate), 1)
        A.imposta("si_landing", 0)
        W.passo(m)
        self.assertEqual(m.mandate[1:], [{"fermi": [], "fatti": []}])
        W._mandata = None
        W.passo(None), W.passo(None)
        self.assertEqual(A.valore("SELECT count(*) FROM registro WHERE testo LIKE 'vetrina:%'"), 1)
        self.assertEqual(A.valore("SELECT count(*) FROM uso"), 0)
