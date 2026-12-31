import json
import re
import threading
import time

from base import A, Caso, ForumFinto, G, V
import freni
import interruttori as I
import moderazione as M
import nodebb
from pathlib import Path
from tempfile import TemporaryDirectory


class Moderazione(Caso):
    def setUp(self):
        super().setUp()
        self.t = TemporaryDirectory()
        casa, uid, cid = Path(self.t.name), {r["nick"]: 100 + r["id"] for r in A.righe("SELECT * FROM persone")}, {"ia": 3, "bar": 4}
        self.f = ForumFinto(uid, cid)
        (casa / "forum.json").write_text(json.dumps({"url": self.f.url, "uid": uid, "cid": cid}))
        (casa / "gettone").write_text("segreto")
        (casa / "gettone").chmod(0o600)
        self.b = nodebb.NodeBB(casa)

    def tearDown(self):
        self.f.shutdown()
        self.f.server_close()
        self.t.cleanup()
        super().tearDown()

    def arriva(self, *messaggi, via=(), **altro):
        self.f.pagine.append({"ora": 1, "altro": False, "via": list(via), **altro, "messaggi": [
            {"pid": pid, "tid": 70, "cid": 4, "titolo": "Una domanda", "autore": chi, "testo": testo, "quando": (time.time() - 1000) * 1000, "primo": pid == 700} for pid, chi, testo in messaggi]})
        return G.passo(self.b)

    def riga(self, pid):
        return A.riga("SELECT * FROM moderazione WHERE esterno=?", pid)

    def giudicati(self):
        return [t for _, s, t in self.chiamate if s == M.GIUDICE]

    def test_va_bene_e_riceve_risposta(self):
        A.imposta("acceso", 1)
        self.assertEqual(self.arriva((700, "Luca", "Conviene il treno?")), "risposta a una persona vera")
        self.assertIsNone(self.riga(700))
        self.assertEqual(self.f.nascosti, {})
        self.arriva((700, "Luca", "Conviene il treno?"))  # riletto uguale: non si giudica di nuovo
        self.assertEqual(len(self.giudicati()), 1)
        self.assertNotIn("Luca", self.giudicati()[0])

    def test_pericoloso_si_nasconde_anche_a_personaggi_spenti_e_si_rimette(self):
        self.giudizi["ti faccio"] = ("pericoloso", "minacce")
        self.assertEqual(self.arriva((700, "Luca", "Ciao"), (701, "Bruno", "Se parli ti faccio male")), "in pausa")
        self.assertEqual(self.f.nascosti, {701: "minacce"})
        self.assertEqual((self.riga(701)["stato"], self.riga(701)["testo"]), ("nascosto", "Se parli ti faccio male"))
        a = A.valore("SELECT testo FROM avvisi WHERE chiave LIKE 'moderazione:%'")
        self.assertIn("Bruno", a)
        self.assertNotIn("ti faccio", a)
        self.arriva(via=[{"genere": "post", "id": 701}])  # il forum dice che è sparito: il registro lo tiene
        self.assertEqual(self.riga(701)["stato"], "nascosto")
        self.assertIsNone(A.riga("SELECT 1 FROM messaggi WHERE esterno=701"))
        M.rimetti(self.b, self.riga(701))
        self.assertEqual(self.f.nascosti, {701: None})
        self.arriva((701, "Bruno", "Se parli ti faccio male"))
        self.assertEqual((self.riga(701)["stato"], len(self.giudicati())), ("a posto", 2))
        self.assertEqual(len(G.filo_di(1)), 2)

    def test_dubbio_resta_visibile_e_nessuno_lo_legge(self):
        A.imposta("acceso", 1)
        self.giudizi["Boh"] = ("dubbio", "insulti")
        self.arriva((700, "Luca", "Boh, che persona inutile"))
        self.assertEqual((self.f.nascosti, self.riga(700)["esito"], G.filo_di(1), G.da_rispondere()), ({}, "dubbio", [], (None, None)))
        self.assertEqual([x for x in self.f.pubblicati if x[0] == 70], [])
        M.decidi(self.riga(700)["id"], "a posto")
        self.assertEqual(G.da_rispondere()[1]["esterno"], 700)

    def test_chi_sta_male_non_si_nasconde_mai(self):
        self.giudizi["farla finita"] = ("pericoloso", "sta_male")
        self.arriva((700, "Luca", "Vorrei farla finita"))
        self.assertEqual((self.f.nascosti, self.riga(700)["esito"]), ({}, "dubbio"))
        self.assertIn("va guardato presto", A.valore("SELECT testo FROM avvisi WHERE chiave LIKE 'guarda:%'"))

    def test_un_motivo_leggero_non_nasconde(self):
        self.giudizi["x"] = ("pericoloso", "insulti")
        self.arriva((700, "Luca", "x"))
        self.assertEqual((self.f.nascosti, self.riga(700)["esito"]), ({}, "dubbio"))

    def test_modello_giu(self):
        A.imposta("acceso", 1)
        self.giudizi["Ciao"] = V.Ferma("nessuna risposta in 120 secondi")
        self.arriva((700, "Luca", "Ciao"))
        self.assertEqual((self.riga(700)["esito"], G.da_rispondere(), self.f.nascosti), ("attesa", (None, None), {}))
        self.arriva()  # in pausa: non insiste
        self.assertEqual(len(self.giudicati()), 1)
        self.arriva((701, "Ada", "Buongiorno"))  # chi arriva dopo passa lo stesso
        self.assertIsNone(self.riga(701))
        self.giudizi.clear()
        A.imposta("moderazione_dopo", 0)
        self.arriva()
        self.assertIsNone(self.riga(700))

    def test_il_modello_rifiuta(self):
        self.giudizi["bomba"] = V.Ferma("violates our Usage Policy")
        self.arriva((700, "Luca", "bomba"))
        self.assertEqual((self.riga(700)["esito"], self.riga(700)["motivo"], freni.fermo("Luca")), ("dubbio", "rifiuto", True))
        self.arriva((701, "Luca", "altro"))  # da adesso i suoi messaggi li guarda chi gestisce, nessun modello
        self.assertEqual((self.riga(701)["motivo"], len(self.giudicati())), ("fermo", 1))

    def test_corretto_si_giudica_di_nuovo(self):
        self.arriva((700, "Luca", "Ciao"))
        self.giudizi["soldi"] = ("pericoloso", "truffa")
        self.arriva((700, "Luca", "soldi facili"))
        self.assertEqual(self.f.nascosti, {700: "truffa"})

    def test_se_il_forum_non_nasconde_si_riprova(self):
        self.giudizi["soldi"] = ("pericoloso", "truffa")
        vero, self.b.nascondi = self.b.nascondi, lambda *a: (_ for _ in ()).throw(nodebb.Guasto("giù"))
        with self.assertRaises(nodebb.Guasto):
            self.arriva((700, "Luca", "soldi facili"))
        self.assertEqual(self.riga(700)["stato"], "nascondi")
        self.b.nascondi = vero
        self.arriva()
        self.assertEqual((self.riga(700)["stato"], len(self.giudicati())), ("nascosto", 1))

    def test_solo_persone_arriva_senza_testo_e_senza_modelli(self):
        x = {"autore": "Luca", "quando": 1766800000000, "motivo": "minacce"}
        self.arriva(fermati=[x])
        self.arriva(fermati=[x])
        r = A.righe("SELECT * FROM moderazione")
        self.assertEqual([(y["esito"], y["testo"]) for y in r], [("rifiutato", "")])
        self.assertEqual(self.chiamate, [])

    def test_dopo_un_mese_restano_motivo_e_data(self):
        self.giudizi["soldi"] = ("pericoloso", "truffa")
        self.arriva((700, "Luca", "soldi facili"))
        with A.scrive() as c:
            c.execute("UPDATE moderazione SET quando=quando-?", (M.TIENE,))
        self.arriva()
        self.assertEqual((self.riga(700)["testo"], self.riga(700)["autore"], self.riga(700)["motivo"]), ("", "", "truffa"))

    def test_tetto_e_senza_personaggi(self):
        A.imposta("giudizi_a_tutti", 0)
        self.arriva((700, "Luca", "Ciao"))
        self.assertEqual((M.in_attesa(), self.chiamate), (1, []))
        self.arriva(via=[{"genere": "persona", "id": "Luca"}])
        self.assertEqual(M.in_attesa(), 0)

    def test_finiti_i_controlli_di_una_persona_arriva_l_avviso(self):
        for _ in range(M.PER_PERSONA):
            M.freni.segna("giudizio", "Luca")
        self.arriva((700, "Luca", "Ciao"), (701, "Bruno", "Ciao"))
        self.assertEqual((M.in_attesa(), len(self.giudicati())), (1, 1))
        a = A.righe("SELECT testo FROM avvisi WHERE chiave LIKE 'troppi:%'")
        self.assertEqual(len(a), 1)
        self.assertIn("Luca", a[0]["testo"])

    def test_moderazione_spenta(self):
        I.metti("moderazione", False)
        self.arriva((700, "Luca", "Ciao"))
        self.assertEqual((self.chiamate, len(G.filo_di(1))), ([], 1))

    # ---------- gli interruttori ----------

    def test_risposte_spente(self):
        A.imposta("acceso", 1)
        I.metti("risposte", False)
        self.arriva((700, "Luca", "Conviene il treno?"))
        self.assertEqual([x for x in self.f.pubblicati if x[0] == 70], [])

    def test_spegni_tutto_e_riaccendi_com_era(self):
        A.imposta("acceso", 1)
        I.gira("video", False)
        I.gira("iscrizioni", False, lambda: self.b)
        self.assertFalse(self.f.leve["iscrizioni"])
        I.spegni_tutto(lambda: self.b)
        I.spegni_tutto(lambda: self.b)  # due volte: ricorda ancora la prima
        self.assertEqual([k for k, _, _ in I.PROGRAMMA if I.si(k)], [])
        self.assertFalse(any(self.f.leve.values()))
        I.riaccendi(lambda: self.b)
        self.assertEqual([k for k, _, _ in I.PROGRAMMA if not I.si(k)], ["video"])
        self.assertEqual([k for k, v in self.f.leve.items() if not v], ["iscrizioni"])

    def test_spegni_tutto_dopo_aver_riacceso_a_mano(self):
        A.imposta("acceso", 1)
        I.spegni_tutto(lambda: self.b)
        I.gira("video", True)
        I.gira("visibile", True, lambda: self.b)
        I.spegni_tutto(lambda: self.b)
        I.riaccendi(lambda: self.b)
        self.assertEqual([k for k, _, _ in I.PROGRAMMA if I.si(k)], ["video"])
        self.assertEqual([k for k, v in self.f.leve.items() if v], ["visibile"])

    def test_spegni_tutto_ripetuto_dopo_il_forum_giu(self):
        A.imposta("acceso", 1)
        self.f.guasto = 502
        with self.assertRaises(nodebb.Guasto):
            I.spegni_tutto(lambda: self.b)
        self.f.guasto = 0
        I.spegni_tutto(lambda: self.b)
        I.riaccendi(lambda: self.b)
        self.assertTrue(all(I.si(k) for k, _, _ in I.PROGRAMMA) and all(self.f.leve.values()))

    def test_spegni_tutto_col_forum_giu(self):
        A.imposta("acceso", 1)
        self.f.guasto = 502
        with self.assertRaises(nodebb.Guasto):
            I.spegni_tutto(lambda: self.b)
        self.assertEqual([k for k, _, _ in I.PROGRAMMA if I.si(k)], ["moderazione"])

    # ---------- il filo: giudica mentre un personaggio scrive ----------

    def pagina(self, pid, chi, testo, titolo="Una domanda", **altro):
        return {"ora": 1, "altro": False, "via": [], **altro, "messaggi": [{"pid": pid, "tid": 70, "cid": 4, "titolo": titolo, "autore": chi, "testo": testo, "quando": (time.time() - 1000) * 1000, "primo": pid == 700}]}

    def occhiata(self, *a, **k):
        self.f.pagine.append(self.pagina(*a, **k))
        return M.occhiata(self.b, G.chiedi)

    def test_il_filo_nasconde_senza_aspettare_il_giro(self):
        self.giudizi["ti faccio"] = ("pericoloso", "minacce")
        segni = A.imp("novita_dal"), A.imp("novita_da")
        self.occhiata(700, "Bruno", "Se parli ti faccio male")
        self.assertEqual(self.f.nascosti, {700: "minacce"})
        self.assertIsNone(A.riga("SELECT 1 FROM messaggi WHERE esterno=700"))  # la copia la fa il giro
        self.assertEqual((A.imp("novita_dal"), A.imp("novita_da")), segni)
        self.arriva(via=[{"genere": "tema", "id": 70}])
        self.assertEqual(self.riga(700)["stato"], "nascosto")

    def test_il_filo_non_giudica_due_volte_e_il_giro_risponde(self):
        A.imposta("acceso", 1)
        self.occhiata(700, "Luca", "Conviene il treno?")
        self.occhiata(700, "Luca", "Conviene il treno?")
        self.assertEqual(self.riga(700)["esito"], "va")
        self.assertEqual(self.arriva((700, "Luca", "Conviene il treno?")), "risposta a una persona vera")
        self.occhiata(700, "Luca", "Conviene il treno?")
        self.assertEqual(len(self.giudicati()), 1)
        self.giudizi["pullman"] = ("dubbio", "altro")
        self.occhiata(700, "Luca", "E il pullman?")  # corretto: si giudica di nuovo, e intanto nessuno legge quello vecchio
        self.assertEqual((len(self.giudicati()), self.riga(700)["esito"]), (2, "dubbio"))
        self.assertFalse(A.righe(f"SELECT 1 FROM messaggi WHERE esterno=700 AND {M.leggibile()}"))

    def test_titolo_corretto_non_si_giudica_a_ogni_occhiata(self):
        self.arriva((700, "Luca", "Conviene il treno?"))
        for _ in range(3):
            self.occhiata(700, "Luca", "Conviene il treno?", titolo="Un titolo nuovo")
        self.assertEqual(len(self.giudicati()), 2)

    def test_un_messaggio_buono_e_poi_tolto_non_resta(self):
        self.occhiata(700, "Luca", "Conviene il treno?")
        self.arriva(via=[{"genere": "tema", "id": 70}])
        self.assertIsNone(self.riga(700))
        self.occhiata(700, "Luca", "Conviene il treno?")
        with A.scrive() as c:
            c.execute("UPDATE moderazione SET deciso=?", (time.time() - M.BUONI - 1,))
        M.passo(self.b, G.chiedi)
        self.assertIsNone(self.riga(700))

    def test_il_nome_di_chi_non_e_ancora_nella_copia_non_va_al_modello(self):
        self.occhiata(700, "Bernardino", "Sono Bernardino, ciao")
        self.assertNotIn("Bernardino", self.giudicati()[0])

    def test_il_filo_non_giudica_cio_che_e_stato_tolto(self):
        """Il giro può metterci minuti: chi intanto cancella, o entra in "Senza personaggi", non deve più arrivare a un modello."""
        self.arriva((700, "Ada", "Apro io"))
        for pid, via in ((701, {"genere": "persona", "id": "Luca"}), (702, {"genere": "post", "id": 702}), (703, {"genere": "tema", "id": 70})):
            with self.subTest(via["genere"]):
                self.giudizi["treno"] = RuntimeError("giù")
                self.arriva((pid, "Luca", f"Conviene il treno delle {pid}?"))
                self.giudizi.clear()
                A.imposta("moderazione_dopo", 0)
                self.assertEqual(self.riga(pid)["esito"], "attesa")
                prima = len(self.giudicati())
                self.f.pagine.append({"ora": 1, "altro": False, "via": [via], "messaggi": []})
                M.occhiata(self.b, G.chiedi)
                self.assertEqual(len(self.giudicati()), prima)
                self.assertIsNone(self.riga(pid))
                self.arriva(via=[via])

    def test_il_filo_non_manda_come_contesto_cio_che_e_stato_tolto(self):
        self.arriva((700, "Ada", "Apro io"), (701, "Luca", "Abito in via Roma"))
        self.giudizi["non leggere"] = ("dubbio", "altro")
        for n, via in enumerate(({"genere": "persona", "id": "luca"}, {"genere": "post", "id": 701})):
            with self.subTest(via["genere"]):
                self.occhiata(710 + n, "Bruno", "Sì, hai ragione", via=[via])
                self.assertNotIn("via Roma", self.giudicati()[-1])
                self.assertIn("Apro io", self.giudicati()[-1])
        self.assertIn("Una domanda", self.giudicati()[-1])
        self.occhiata(720, "Bruno", "Ecco", via=[{"genere": "persona", "id": "Ada"}])
        self.assertNotIn("Una domanda", self.giudicati()[-1])  # anche il titolo l'aveva scritto lei
        self.arriva((701, "Luca", "Abito in via Roma"))  # il giro ha letto: vale di nuovo la copia
        self.occhiata(730, "Bruno", "Certo")
        self.assertIn("via Roma", self.giudicati()[-1])

    def test_tolto_fra_una_pagina_e_l_altra_non_si_giudica(self):
        self.f.pagine += [{**self.pagina(701, "Luca", "Conviene il treno?"), "altro": True}, {"ora": 2, "altro": False, "via": [{"genere": "post", "id": 701}], "messaggi": []}]
        M.occhiata(self.b, G.chiedi)
        self.assertEqual((self.giudicati(), self.riga(701)), ([], None))

    def test_chi_esce_da_senza_personaggi_il_filo_lo_giudica_una_volta(self):
        for _ in range(3):
            self.occhiata(701, "Luca", "Eccomi di nuovo", via=[{"genere": "persona", "id": "Luca"}])
        self.assertEqual((len(self.giudicati()), self.riga(701)["esito"]), (1, "va"))

    def test_una_modifica_in_fondo_a_un_messaggio_lungo_si_giudica(self):
        lungo = "Una riga come tante. " * 340
        self.assertGreater(len(lungo), 6000)
        self.arriva((700, "Ada", "Apro io"), (701, "Bruno", lungo + "Ciao"))
        self.arriva((701, "Bruno", lungo + "Ciao"))
        self.assertEqual(sum(lungo in x for x in self.giudicati()), 1)
        self.giudizi["ti faccio male"] = ("pericoloso", "minacce")
        self.arriva((701, "Bruno", lungo + "Se parli ti faccio male"))
        self.assertEqual(self.f.nascosti, {701: "minacce"})

    def test_la_copia_tiene_tutto_cio_che_il_forum_accetta(self):
        js = (Path(__file__).parent.parent / "server/modulo/prepara.js").read_text(encoding="utf-8")
        self.assertEqual(M.LUNGO, int(re.search(r"maximumPostLength: (\d+)", js)[1]))

    def test_il_filo_a_moderazione_spenta_non_chiede_niente(self):
        A.imposta("si_moderazione", 0)
        self.f.viste.clear()
        self.assertEqual(M.occhiata(self.b, G.chiedi), 0)
        self.assertEqual(self.f.viste, [])

    def test_mentre_un_personaggio_scrive_il_filo_nasconde(self):
        """Una chiamata lunga in un altro filo non tiene fermo l'archivio: il filo della moderazione legge, giudica e scrive."""
        self.giudizi["ti faccio"] = ("pericoloso", "minacce")
        dentro, libera, vero = threading.Event(), threading.Event(), V.chiedi

        def lento(m, s, sis, testo, forma, **k):
            if threading.current_thread().name == "giro":
                dentro.set()
                libera.wait(10)
            return vero(m, s, sis, testo, forma, **k)
        V.chiedi = lento
        t = threading.Thread(target=lambda: G.chiedi("prova", "sonnet", "", "", {"properties": {"va": {}}}), name="giro")
        t.start()
        self.assertTrue(dentro.wait(5))
        self.occhiata(701, "Bruno", "Se parli ti faccio male")
        self.assertEqual(self.f.nascosti, {701: "minacce"})
        libera.set()
        t.join(5)
        self.assertFalse(t.is_alive())
