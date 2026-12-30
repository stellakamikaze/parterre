import json
import time
from unittest import mock

from base import A, Caso, Finto, G, R
import demone
import interruttori as I
import liti as L
import privati as D
import vetrina as W

SEGRETO = "ho lasciato il corso di trapezio dopo due lezioni"


class Privati(Caso):
    """Due personaggi si scrivono: il rapporto cambia, il testo resta dentro."""
    def setUp(self):
        super().setUp()
        self.letture, self.detto = [], SEGRETO
        with A.scrive() as c:
            c.execute("DELETE FROM storia_rapporti")
            c.execute("DELETE FROM rapporti")
        for che, con in (("random", lambda: 0), ("choice", lambda x: x[-1])):  # la sorte dice sempre sì, e il colloquio dura sei messaggi
            p = mock.patch.object(D.random, che, con)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(G, "presenti_ora", lambda: {"teo", "dalia"})
        p.start()
        self.addCleanup(p.stop)

    def modello(self, m, s, sis, testo, forma, **k):
        """self.letture: (effetto, risposta) di chi legge, in ordine; poi nessun effetto e nessuna risposta."""
        if "effetto" in forma["properties"]:
            self.chiamate.append((m, sis, testo))
            e, t = self.letture.pop(0) if self.letture else ("niente", "")
            return {"effetto": e, "risponde": bool(t), "testo": t}
        if set(forma["properties"]) == {"testo"}:
            self.chiamate.append((m, sis, testo))
            return {"testo": self.detto}
        if "rapporti" in forma["properties"]:  # il diario
            self.chiamate.append((m, sis, testo))
            return {"rapporti": [], "ricordi": []}
        return super().modello(m, s, sis, testo, forma, **k)

    def insieme(self, **k):
        """Una discussione dove hanno scritto Teo e Dalia."""
        f = self.filo(**k)
        self.messaggio(f, "Dalia", "Il treno nuovo fa rumore nelle curve.", esterno=77)
        return f

    def dopo(self, secondi=D.ASPETTA + 1):
        """Passa del tempo."""
        with A.scrive() as c:
            c.execute("UPDATE colloqui SET ultimo=ultimo-?", (secondi,))

    def simpatia(self, a, b):
        return A.valore("SELECT simpatia FROM rapporti WHERE chi=(SELECT id FROM persone WHERE nick=?) AND con=?", a, b)

    def test_un_messaggio_cambia_il_rapporto_e_il_motivo_arriva_nel_grafo(self):
        self.insieme()
        self.assertRegex(D.passo(), "^messaggio privato di (Teo a Dalia|Dalia a Teo)$")
        c = A.riga("SELECT * FROM colloqui")
        self.assertEqual(D.passo(), "")  # chi lo riceve non lo legge nello stesso minuto, e non ne nasce un altro
        self.dopo()
        self.letture = [("confidenza", "Anch'io avevo smesso, poi ho ripreso.")]
        self.assertEqual(D.passo(), f"{c['altro']} ha letto {c['uno']} in privato e risponde")
        self.assertEqual((self.simpatia(c["altro"], c["uno"]), self.simpatia(c["uno"], c["altro"])), (.4, None))
        self.assertEqual([(f["a"], f["b"], f["v"], f["che"], f["perche"]) for f in W.rete()["fatti"]], [(c["altro"], c["uno"], .4, "su", "Ha confidato una cosa in privato")])
        self.dopo()
        self.letture = [("rinfaccia", "")]
        self.assertEqual(D.passo(), f"{c['uno']} ha letto {c['altro']} in privato")
        self.assertEqual(self.simpatia(c["uno"], c["altro"]), -.6)
        self.assertEqual([f["che"] for f in W.rete()["fatti"]], ["su", "giu"])
        self.assertEqual(A.valore("SELECT chiuso FROM colloqui"), 1)
        self.assertEqual(D.passo(), "")  # gli stessi due non ricominciano subito

    def test_il_testo_non_esce_dalle_sue_tabelle(self):
        f = self.insieme()
        D.passo(), self.dopo()
        self.letture = [("chiarito", f"{SEGRETO}, ma non lo dico a nessuno")]
        D.passo()
        for (t,) in A.righe("SELECT name FROM sqlite_master WHERE type='table' AND name NOT IN ('privati')"):
            self.assertNotIn("trapezio", json.dumps([[str(x) for x in r] for r in A.righe(f"SELECT * FROM {t}")]), t)
        self.assertNotIn("trapezio", json.dumps(W.rete()))
        prima = len(self.chiamate)
        G.rispondi(self.riga(f), Finto())
        for n in ("Teo", "Dalia"):
            R.digerisci(A.persona(n))
        fuori = "\n".join(s + t for _, s, t in self.chiamate[prima:])
        self.assertGreater(len(self.chiamate), prima + 2)
        self.assertNotRegex(fuori, "(?i)trapezio|in privato")  # chi scrive sul forum non sa nemmeno che si sono scritti
        self.assertIn(D.CONOSCENTI, G.vita(A.persona("Teo"), ["Dalia"]) + G.vita(A.persona("Dalia"), ["Teo"]))

    def test_niente_dalle_persone_vere(self):
        f = self.insieme()
        self.messaggio(f, "Maria", "Io ho perso il lavoro per quel treno", umano=1, esterno=78)
        self.assertEqual(D.passo(), "")  # nella discussione c'è una persona: non è un'occasione
        with A.scrive() as c:
            c.execute("INSERT INTO rapporti(chi,con,simpatia,confidenza,pensa,cambiato) SELECT id,'Dalia',2,3,'Ha difeso Maria.',0 FROM persone WHERE nick='Teo'")
        self.detto = "Hai visto che cosa ha scritto maria?"
        self.assertEqual(D.passo(), "messaggio privato scartato")
        self.assertEqual(A.valore("SELECT count(*) FROM privati"), 0)
        self.assertNotRegex("".join(s + t for _, s, t in self.chiamate), "(?i)maria|Persona ?1|perso il lavoro")
        self.assertNotRegex(A.valore("SELECT testo FROM registro WHERE che='privato'"), "(?i)maria")

    def test_una_persona_che_entra_dopo_toglie_la_discussione(self):
        f = self.insieme()
        self.assertIn("rumore nelle curve", D.scena(f, "Teo", "Dalia"))
        self.messaggio(f, "Maria", "Ciao", umano=1, esterno=78)
        self.assertEqual(D.scena(f, "Teo", "Dalia"), "")

    def test_che_cosa_non_parte(self):
        with A.scrive() as c:
            c.execute("INSERT INTO iscritti(uid,nome,quando) VALUES(9,'gio.verdi',0)")
        for t in ("", "Lo dice gio.verdi", "Chiedi a Persona2", "Guarda https://esempio.it", "Scrivimi a teo@esempio.it", "Crepa", "a" * 1300):
            self.assertTrue(D.difetto(t), t[:40])
        self.assertEqual(D.difetto(SEGRETO), "")

    def test_il_tetto_li_ferma(self):
        self.insieme()
        A.imposta("privati_al_giorno", 2)
        D.passo(), self.dopo()
        self.letture = [("chiacchiera", "Sì"), ("chiacchiera", "No")]
        D.passo(), self.dopo()
        n = len(self.chiamate)
        self.assertEqual((D.spese(), D.passo(), len(self.chiamate)), (2, "", n))
        with A.scrive() as c:
            c.execute("UPDATE uso SET esito='errore: quota'")
        self.assertEqual(D.passo(), "")  # contano anche le chiamate andate male
        with A.scrive() as c:
            c.execute("UPDATE uso SET quando=quando-86401")
        self.assertIn("ha letto", D.passo())
        A.imposta("privati_al_giorno", 0)
        self.assertEqual((D.passo(), D.caso({"teo"})), ("", 0))

    def test_l_interruttore(self):
        self.insieme()
        I.metti("privati", False)
        self.assertEqual((D.passo(), self.chiamate), ("", []))
        I.metti("privati", True)
        self.assertIn("messaggio privato", D.passo())

    def test_dopo_una_lite_ci_si_scrive_e_chi_non_risponde_si_paga(self):
        f = self.insieme()
        i = L.comincia(f, "Teo", "Dalia", False)
        self.assertEqual(D.occasioni()[("dalia", "teo")][0], "scambio")  # finché litigano, niente privati sulla lite
        L.chiudi(i)
        self.assertEqual(D.occasioni()[("dalia", "teo")], ("lite", f))
        D.passo(), self.dopo()
        c = A.riga("SELECT * FROM colloqui")
        D.passo()
        self.assertEqual((c["perche"], self.simpatia(c["uno"], c["altro"]), self.simpatia(c["altro"], c["uno"])), ("lite", -.3, None))
        self.assertEqual([f["perche"] for f in W.rete()["fatti"]], [D.SILENZIO[0]])

    def test_ogni_colloquio_finisce_e_un_effetto_conta_una_volta(self):
        self.insieme()
        D.passo()
        self.letture = [("chiacchiera", f"Risposta {x}") for x in "abcdefgh"]
        for _ in range(8):
            self.dopo()
            D.passo()
        self.assertEqual(A.valore("SELECT count(*) FROM privati"), 6)
        self.assertEqual((A.valore("SELECT chiuso FROM colloqui"), A.valore("SELECT count(*) FROM storia_rapporti")), (1, 2))

    def test_in_un_colloquio_solo_non_si_diventa_amici(self):
        self.insieme()
        D.passo()
        c = A.riga("SELECT * FROM colloqui")
        self.letture = [("aiuto", "Sì"), ("niente", "Certo"), ("ragione", "No")]
        for _ in range(3):
            self.dopo()
            D.passo()
        self.assertAlmostEqual(self.simpatia(c["altro"], c["uno"]), .6 + .4 / 2)

    def test_nessuno_lo_legge_e_il_colloquio_finisce_senza_colpa(self):
        self.insieme()
        D.passo(), self.dopo(D.FRESCO + 1)
        D.passo()
        self.assertEqual((A.valore("SELECT chiuso FROM colloqui"), A.valore("SELECT count(*) FROM storia_rapporti")), (1, 0))

    def test_chi_non_c_e_non_legge_e_chi_e_spento_non_riceve(self):
        self.insieme()
        D.passo(), self.dopo()
        with mock.patch.object(G, "presenti_ora", lambda: {"gibo"}):
            self.assertEqual(D.passo(), "")
        with A.scrive() as c:
            c.execute("DELETE FROM privati")
            c.execute("DELETE FROM colloqui")
        A.cambia("Dalia", {"attivo": 0})
        self.assertIsNone(D.coppia({"teo"}))

    def test_i_motivi_si_leggono_sulla_landing(self):
        for m, s, c, _ in D.EFFETTI.values():
            self.assertRegex(m, "^Ha .*privato")
            self.assertFalse(W.DAL_TU.search(m) or len(m) > 200, m)
            self.assertTrue(-1 <= s <= 1 and 0 <= c <= .5)

    def test_il_demone_li_fa_solo_a_personaggi_accesi_e_quando_non_c_e_altro(self):
        self.insieme()
        m = mock.Mock()
        with mock.patch.object(demone.N, "raccogli"), mock.patch.object(demone, "notte", lambda: ""), mock.patch.object(demone.nascite, "passo", lambda m: ""), mock.patch.object(demone.scorta, "passo", lambda m: ""), mock.patch.object(demone.vetrina, "passo"):
            with mock.patch.object(G, "passo", lambda m: "in pausa"):
                demone.minuto(m)
            A.imposta("acceso", 1)
            with mock.patch.object(G, "passo", lambda m: "risposta"):
                demone.minuto(m)
            self.assertEqual(A.valore("SELECT count(*) FROM privati"), 0)
            with mock.patch.object(G, "passo", lambda m: ""):
                self.assertIn("messaggio privato", demone.minuto(m))

    def test_chi_chiude_l_account_sparisce_anche_da_qui(self):
        self.insieme()
        D.passo()
        with A.scrive() as c:
            c.execute("UPDATE privati SET testo='Lo diceva Ciro ieri'")  # si è iscritto con questo nome dopo
        R.dimentica("Ciro")
        self.assertEqual(A.valore("SELECT count(*) FROM privati"), 0)
        self.dopo()
        self.assertEqual(D.passo(), "")
