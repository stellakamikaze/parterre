"""Gli avvisi a chi gestisce, l'elenco degli iscritti, il consumo di ognuno."""
import json
import time
import unittest
from unittest import mock

from base import A, Caso, Finto, G, V
import avvisi
import demone as D
import freni
import nodebb
import pannello
import video


def uno(uid=70, nome="Ada", fa=0, confermata=True, newsletter=False):
    return {"uid": uid, "nome": nome, "quando": (time.time() - fa) * 1000, "confermata": confermata, "newsletter": newsletter}


class Avvisi(Caso):
    def setUp(self):
        super().setUp()
        self.mandati = []
        A.imposta("avvisi_dal", time.time() - 86400 * 3)

    def coda(self, chiave="%"):
        return [r["testo"] for r in A.righe("SELECT testo FROM avvisi WHERE chiave LIKE ? ORDER BY id", chiave)]

    def fallisce(self, testo, genere="risposta", per="", fa=0):
        with A.scrive() as c:
            c.execute("INSERT INTO uso(quando,genere,modello,secondi,esito,per) VALUES(?,?,'opus:medium',1,?,?)", (time.time() - fa, genere, f"errore: {testo}", per))

    # ---------- mandare ----------

    def test_un_messaggio_solo_per_tutto_cio_che_aspetta(self):
        self.assertEqual(avvisi.invia(self.mandati.append), 0)
        avvisi.avvisa("a", "la prima cosa.")
        avvisi.avvisa("b", "la seconda.")
        self.assertEqual(avvisi.invia(self.mandati.append), 2)
        self.assertEqual(avvisi.invia(self.mandati.append), 0)
        self.assertEqual(self.mandati, [f"Parterre\n- La prima cosa.\n- La seconda.\n\n{avvisi.PANNELLO}"])

    def test_la_stessa_chiave_non_si_ripete_prima_del_tempo(self):
        self.assertEqual([avvisi.avvisa("a", "x", 100), avvisi.avvisa("a", "x", 100), avvisi.avvisa("b", "x", 100)], [True, False, True])
        with A.scrive() as c:
            c.execute("UPDATE avvisi SET quando=quando-200")
        self.assertTrue(avvisi.avvisa("a", "x", 100))

    def test_se_non_parte_resta_in_coda_e_nel_registro_c_e_una_riga(self):
        prove = []

        def no(t):
            prove.append(t)
            raise RuntimeError("tg-notify: invio fallito (HTTP 500)")
        f = avvisi.Filo(no)
        avvisi.avvisa("a", "una cosa.")
        for _ in range(5):
            f.giro()
        self.assertEqual(len(prove), 1)  # aspetta un minuto prima di riprovare
        f.dopo = 0
        f.giro()
        self.assertEqual((len(prove), f.attesa), (2, 120))
        self.assertEqual(A.valore("SELECT count(*) FROM registro WHERE che='avvisi'"), 1)
        self.assertEqual(A.valore("SELECT tentativi FROM avvisi"), 2)
        f.manda, f.dopo = self.mandati.append, 0
        f.giro()
        self.assertEqual(len(self.mandati), 1)

    def test_lo_script_vero_riceve_il_testo_da_stdin(self):
        with mock.patch.object(avvisi.subprocess, "run", return_value=mock.Mock(returncode=0)) as r:
            avvisi.telegram("ciao")
        self.assertEqual((r.call_args.args[0][-1], r.call_args.kwargs["input"]), (str(avvisi.MANDA), "ciao"))
        with mock.patch.object(avvisi.subprocess, "run", return_value=mock.Mock(returncode=3, stderr="HTTP 500")):
            self.assertRaises(RuntimeError, avvisi.telegram, "ciao")

    # ---------- iscritti ----------

    def test_l_avviso_parte_alla_conferma_e_una_volta_sola(self):
        avvisi.iscritto(uno(confermata=False))
        avvisi.guarda()
        self.assertEqual(self.coda(), [])
        for _ in range(2):
            avvisi.iscritto(uno())
            avvisi.guarda()
        self.assertEqual(self.coda(), ["si è iscritto qualcuno di nuovo, Ada."])

    def test_chi_c_era_gia_non_fa_partire_niente(self):
        A.imposta("avvisi_dal", time.time())
        avvisi.iscritto(uno(fa=86400, confermata=False))
        avvisi.iscritto(uno(fa=86400))
        avvisi.iscritto(uno(71, "Bruno", fa=300))  # iscritto mentre si pubblicava
        avvisi.guarda()
        self.assertEqual(self.coda(), ["si è iscritto qualcuno di nuovo, Bruno."])

    def test_cento_iscrizioni_non_sono_cento_avvisi(self):
        for i in range(100):
            avvisi.iscritto(uno(100 + i, f"finto{i}"))
        for _ in range(2):
            avvisi.guarda()
        self.assertEqual((len(self.coda("iscritto:%")), len(self.coda("iscritti"))), (20, 1))

    def test_un_nome_fatto_come_un_sito_non_diventa_un_link(self):
        self.assertNotIn("truffa.com", avvisi.nome("truffa.com"))
        self.assertEqual(len(avvisi.nome("a" * 300)), 40)

    def test_chi_chiude_l_account_sparisce(self):
        avvisi.iscritto(uno())
        avvisi.guarda()
        with freni.per("ada"):
            G.chiedi("risposta", "opus:low", "", "", V.MESSAGGIO)
        n = nodebb.NodeBB.__new__(nodebb.NodeBB)
        n._togli("persona", "Ada")
        n._togli("iscritto", 70)
        self.assertEqual([A.valore(f"SELECT count(*) FROM {t}") for t in ("iscritti", "avvisi")], [0, 0])
        self.assertEqual(A.valore("SELECT per FROM uso"), freni.CHIUSO)

    def test_un_nome_nuovo_non_azzera_il_conto(self):
        avvisi.iscritto(uno())
        freni.segna("risposta", "Ada")
        avvisi.iscritto(uno(nome="Ada Seconda"))
        self.assertEqual((freni.quante("risposta", "ada seconda"), freni.quante("risposta", "ada")), (1, 0))

    # ---------- guasti ----------

    def test_un_errore_provocato_una_riga_e_un_avviso_solo(self):
        def no(*a, **k):
            raise V.Ferma("You've hit your limit · resets 5pm")
        V.chiedi = no
        freno = D.Freno()
        for _ in range(3):
            try:
                G.chiedi("regia", "opus:medium", "", "", V.MESSAGGIO)
            except V.Ferma as x:
                freno.attesa(x)
            avvisi.guarda()
        self.assertEqual(A.valore("SELECT count(*) FROM registro WHERE che='modello'"), 3)  # una riga per chiamata
        self.assertEqual(len(self.coda()), 1)
        self.assertIn("quota dell'abbonamento", self.coda()[0])
        self.assertIn("opus", self.coda()[0])

    def test_i_tipi_di_errore(self):
        for t in ("OAuth session expired", "nessuna risposta in 420 secondi", "boh, \"parole di Maria\"", "appears to violate our Usage Policy"):
            self.fallisce(t)
        avvisi.guarda()
        self.assertEqual([r["chiave"] for r in A.righe("SELECT chiave FROM avvisi ORDER BY id")], ["modello:accesso", "modello:tempo", "modello:altro", "modello:rifiuto"])
        self.assertNotIn("Maria", " ".join(self.coda()))

    def test_gli_errori_di_prima_non_avvisano(self):
        self.fallisce("limit", fa=86400 * 4)
        self.fallisce("limit", fa=86400)
        avvisi.guarda()
        self.assertEqual(self.coda(), [])

    def test_il_forum_muto_avvisa_al_quarto_errore_e_quando_torna(self):
        f = D.Freno()
        for i in range(6):
            f.attesa(nodebb.Guasto("GET novita: 502"))
            self.assertEqual(len(self.coda("muto")), int(i >= 3), i)
        f.attesa()
        f.attesa()
        self.assertEqual(len(self.coda("riparte")), 1)
        for _ in range(3):  # il tempo di pubblicare
            f.attesa(nodebb.Guasto("GET novita: 502"))
        f.attesa()
        self.assertEqual((len(self.coda("muto")), len(self.coda("riparte"))), (1, 1))

    def test_un_errore_del_programma_avvisa_subito_e_dice_dove(self):
        f = D.Freno()
        for _ in range(3):
            try:
                json.loads("{SEGRETO")
            except ValueError as x:
                f.attesa(x)
        self.assertEqual(len(self.coda()), 1)
        self.assertRegex(self.coda()[0], r"JSONDecodeError in \w+\.py, riga \d+")
        self.assertNotIn("SEGRETO", self.coda()[0])

    def test_spento_da_solo(self):
        A.imposta("acceso", 1)
        for _ in range(G.ERRORI_STOP):
            self.fallisce("limit")
        self.assertEqual(G.passo(Finto()), "spento per troppi errori")
        self.assertEqual(len(self.coda("spento")), 1)

    def test_il_demone_fermo(self):
        A.imposta("battito", time.time() - 3 * 3600)
        avvisi.guarda(nato=time.time())  # appena acceso
        self.assertEqual(self.coda(), [])
        avvisi.guarda()
        avvisi.guarda()
        self.assertEqual(len(self.coda("demone")), 1)

    # ---------- consumi ----------

    def test_chi_consuma_molto(self):
        A.imposta("avviso_risposte", 3)
        avvisi.iscritto(uno())
        avvisi.guarda()
        for i in range(5):
            freni.segna("risposta", "ada")
            avvisi.guarda()
            self.assertEqual(len(self.coda("molto:%")), int(i >= 2), i)
        self.assertIn("Ada ha avuto 3 risposte", self.coda("molto:%")[0])
        A.imposta("avviso_risposte", 0)
        for _ in range(9):
            freni.segna("risposta", "bruno")
        avvisi.guarda()
        self.assertEqual(len(self.coda("molto:%")), 1)

    def test_i_tetti_e_chi_viene_fermato(self):
        A.imposta("risposte_a_tutti", 2)
        A.imposta("video_a_tutti", 0)
        A.imposta("chiamate_al_giorno", 1)
        for x in ("a", "b"):
            freni.segna("risposta", x)
        freni.segna("fermo", "Ada")
        with A.scrive() as c:
            c.execute("INSERT INTO uso(quando,genere,modello,secondi,esito) VALUES(?,'regia','x',1,'ok')", (time.time(),))
        for _ in range(2):
            avvisi.guarda()
        self.assertEqual(sorted(r["chiave"].split(":")[0] for r in A.righe("SELECT chiave FROM avvisi")), ["chiamate", "fermo", "pieno"])

    def test_la_chiamata_dice_per_chi_e(self):
        A.imposta("acceso", 1)
        with A.scrive() as c:
            f = c.execute("INSERT INTO fili(esterno,sezione,titolo,nato,ultimo,tetto) VALUES(900,'bar','Il treno',?,?,5)", (time.time() - 700, time.time() - 650)).lastrowid
            c.execute("INSERT INTO messaggi(esterno,filo,autore,umano,testo,quando) VALUES(900,?,'Ada',1,'Che cosa ne pensate del treno?',?)", (f, time.time() - 650))
        with mock.patch.object(G, "sorte", lambda gruppo, m: 0), mock.patch.object(G, "ritmo", lambda qui: 0):
            self.assertEqual(G.passo(Finto()), "risposta a una persona vera")
        self.assertEqual({r["per"] for r in A.righe("SELECT per FROM uso")}, {freni.impronta("Ada")})
        self.assertEqual(freni.adesso_per(), "")
        with A.scrive() as c:
            c.execute("INSERT INTO messaggi(esterno,filo,autore,umano,testo,quando) VALUES(901,?,'Bruno',1,'https://youtu.be/abc',?)", (f, time.time()))
        visti = []
        with mock.patch.object(video, "guarda", lambda u, c: visti.append(freni.adesso_per()) or {}):
            video.passo(None)
        self.assertEqual(visti, [freni.impronta("Bruno")])

    def test_dopo_un_mese_una_chiamata_non_dice_piu_per_chi_era(self):
        with A.scrive() as c:
            for per, fa in (("abc", 40), ("abc", 2), ("", 40)):
                c.execute("INSERT INTO uso(quando,genere,modello,secondi,esito,per) VALUES(?,'x','x',1,'ok',?)", (time.time() - fa * 86400, per))
        avvisi.guarda()
        self.assertEqual([r["per"] for r in A.righe("SELECT per FROM uso ORDER BY id")], [freni.CHIUSO, "abc", ""])

    def test_la_pagina_iscritti(self):
        self.assertIn("Nessuna persona", pannello.iscritti())
        avvisi.iscritto(uno(nome="<b>Ada</b>", newsletter=True))
        avvisi.iscritto(uno(71, "Bruno", confermata=False))
        with A.scrive() as c:
            for per, costo in ((freni.impronta("<b>Ada</b>"), 1.5), ("", 4.5), (freni.CHIUSO, 2)):
                c.execute("INSERT INTO uso(quando,genere,modello,secondi,esito,costo,per) VALUES(?,'x','x',1,'ok',?,?)", (time.time(), costo, per))
        t = pannello.iscritti()
        self.assertNotIn("<b>", t)
        for x in ("2 persone iscritte, 1 con", "1,50\u00a0$", "19%", "4,50\u00a0$", "Chi ha chiuso l'account", "non ancora"):
            self.assertIn(x, t)


class Lettura(Caso):
    def test_gli_iscritti_arrivano_con_le_novita(self):
        n = nodebb.NodeBB.__new__(nodebb.NodeBB)
        n.uid, n.sezioni, chieste = {"Teo": 5}, {}, []
        pagine = [{"ora": 5000, "altro": False, "messaggi": [], "via": [], "iscritti": [uno(), uno(71, "Bruno", confermata=False)], "oraIscritti": 7000},
                  {"ora": 6000, "altro": False, "messaggi": [], "iscritti": [], "oraIscritti": 8000, "via": [{"genere": "persona", "id": "Ada"}, {"genere": "iscritto", "id": 70}]}]
        n.chiama = lambda metodo, strada, uid, **q: chieste.append(q["isc"]) or pagine.pop(0)
        n.leggi()
        self.assertEqual([tuple(r) for r in A.righe("SELECT nome, confermata FROM iscritti ORDER BY uid")], [("Ada", 1), ("Bruno", 0)])
        n.leggi()
        self.assertEqual([r["nome"] for r in A.righe("SELECT nome FROM iscritti")], ["Bruno"])
        self.assertEqual((chieste, A.imp("iscritti_da")), ([0, 7000], "8000"))


if __name__ == "__main__":
    unittest.main()
