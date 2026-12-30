import json
import tempfile
import time
from pathlib import Path

from base import A, Caso, ForumFinto, G, N
import demone as D
import vetrina as W
import nodebb as B


def msg(pid, tid=77, primo=False, testo="Ciao a tutti", autore="maria", cid=2, modificato=0):
    return {"pid": pid, "tid": tid, "cid": cid, "titolo": "Una domanda", "autore": autore, "testo": testo, "quando": int(time.time() * 1000) - 5000, "modificato": modificato, "primo": primo, "a": None}


class Forum(Caso):
    def setUp(self):
        super().setUp()
        uid = {r["nick"]: 100 + r["id"] for r in A.righe("SELECT * FROM persone")}
        cid = {s: i for i, (s, _, _) in enumerate(A.P.SEZIONI, 1)}
        self.f = ForumFinto(uid, cid)
        self.t = tempfile.TemporaryDirectory()
        self.casa = Path(self.t.name)
        (self.casa / "forum.json").write_text(json.dumps({"url": self.f.url, "pubblico": "https://forum.esempio.it", "uid": uid, "cid": cid}))
        (self.casa / "gettone").write_text("segreto\n")
        (self.casa / "gettone").chmod(0o600)
        self.b = B.NodeBB(self.casa)

    def tearDown(self):
        self.f.shutdown()
        self.f.server_close()
        self.t.cleanup()
        super().tearDown()

    def pagina(self, messaggi=(), via=(), altro=False, ora=1000):
        self.f.pagine.append({"ora": ora, "altro": altro, "messaggi": list(messaggi), "via": list(via)})

    def test_i_link_nel_testo_diventano_veri(self):
        f = B.con_link("*Lo dice* [il Comune](2): 3 * 2 fa [sei](9).\n- [altro](0)", {2: "https://esempio.it/a_(b)", 0: "https://esempio.it/?q=1"})
        self.assertEqual(f, r"\*Lo dice\* [il Comune](https://esempio.it/a_%28b%29): 3 \* 2 fa sei." + "\n\\- [altro](https://esempio.it/?q=1)")

    def test_gettone_leggibile_da_altri(self):
        (self.casa / "gettone").chmod(0o644)
        with self.assertRaisesRegex(B.Guasto, "chmod 600"):
            B.NodeBB(self.casa)

    def test_file_mancante(self):
        with self.assertRaisesRegex(B.Guasto, "forum.json"):
            B.NodeBB(self.casa / "vuota")

    def test_apre_con_la_fonte_e_risponde(self):
        p, n = A.persona("Teo"), N.di(self.notizia("Tre [cose] nuove"))
        self.assertEqual(p["esterno"], self.b.uid["Teo"])
        tid, pid = self.b.apri(p, "ia", "Un titolo", "Ho letto *questa*", n)
        che, uid, c = self.f.pubblicati[0]
        self.assertEqual((che, uid, c["cid"]), ("tema", p["esterno"], self.b.cid["ia"]))
        self.assertTrue(c["content"].endswith("La notizia: [Tre \\[cose\\] nuove](https://esempio.it/a), La Testata"), c["content"])
        self.assertIn("\\*questa\\*", c["content"])
        self.assertTrue(self.b.rispondi(p, tid, "ecco", pid, "Dalia"))
        self.assertEqual(self.f.pubblicati[1][2]["toPid"], pid)
        self.b.rispondi(p, tid, "ecco")
        self.assertNotIn("toPid", self.f.pubblicati[2][2])

    def test_markdown(self):
        for prima, dopo in (("- voce", "\\- voce"), ("1. uno", "1\\. uno"), ("marta_tornio", "marta_tornio"), ("_piano_", "\\_piano\\_"), ("<b>x</b>", "\\<b\\>x\\</b\\>"), ("# no", "\\# no"), ("costa 3.50 euro", "costa 3.50 euro")):
            self.assertEqual(B.markdown(prima), dopo)

    def test_legge_pagine_correzioni_e_cancellazioni(self):
        self.pagina([msg(10, primo=True), msg(11, autore="luca")], altro=True, ora=900)
        self.pagina([msg(12)], ora=1000)
        self.assertEqual(self.b.leggi(), 3)
        self.assertEqual(self.f.viste, [(0, 0), (11, 900)])
        self.assertEqual((A.imp("novita_dal"), A.imp("novita_da")), ("12", "1000"))
        self.assertEqual(A.valore("SELECT sezione FROM fili"), "ia")
        self.pagina([msg(10, primo=True, testo="Corretto", modificato=5)], [{"genere": "post", "id": 11}])
        self.assertEqual(self.b.leggi(), 0)
        self.assertEqual([r["testo"] for r in A.righe("SELECT testo FROM messaggi ORDER BY esterno")], ["Corretto", "Ciao a tutti"])
        self.pagina(via=[{"genere": "tema", "id": 77}])
        self.b.leggi()
        self.assertEqual(A.valore("SELECT count(*) FROM fili"), 0)

    def test_tema_dei_personaggi_tolto_non_si_riapre(self):
        f = self.filo(self.notizia(), esterno=77)
        self.pagina(via=[{"genere": "tema", "id": 77}])
        self.b.leggi()
        self.assertEqual((A.valore("SELECT chiuso FROM fili WHERE id=?", f), A.valore("SELECT count(*) FROM messaggi")), (1, 0))

    def test_chi_chiude_l_account_sparisce(self):
        self.pagina([msg(10, primo=True)])
        self.b.leggi()
        self.pagina(via=[{"genere": "persona", "id": "maria"}])
        self.b.leggi()
        self.assertEqual(A.valore("SELECT count(*) FROM messaggi"), 0)

    def test_chi_esce_da_senza_personaggi_e_scrive_subito_viene_letto(self):
        self.pagina([msg(10, primo=True)], [{"genere": "persona", "id": "maria"}])
        self.assertEqual(self.b.leggi(), 1)
        self.assertEqual(A.valore("SELECT count(*) FROM messaggi"), 1)

    def test_filo_di_chi_non_vuole_essere_letto(self):
        self.pagina([msg(10, tid=99)])
        self.assertEqual(self.b.leggi(), 0)

    def test_schede_solo_se_cambiate(self):
        self.assertEqual(self.b.schede(), 39)
        A.cambia("Teo", {"chi": "Un altro Teo."})
        self.assertEqual(self.b.schede(), 1)
        self.assertEqual(self.f.pubblicati[-1][2], {"chi": "Un altro Teo."})

    def test_da_spento_porta_le_schede_e_non_scrive(self):
        self.pagina()
        self.b.schede()
        A.cambia("Teo", {"chi": "Teo da spento."})
        self.assertEqual(D.minuto(self.b), "in pausa")
        self.assertEqual([x[0::2] for x in self.f.pubblicati[-2:]], [("scheda", {"chi": "Teo da spento."}), ("vetrina", W.rete())])
        self.assertEqual(A.valore("SELECT count(*) FROM uso"), 0)

    def test_errori_chiari_e_senza_segreti(self):
        self.f.guasto = 500
        with self.assertRaises(B.Guasto) as x:
            self.b.leggi()
        self.assertIn("500 guasto di prova", str(x.exception))
        self.f.shutdown()
        self.f.server_close()
        with self.assertRaises(B.Guasto) as x:
            self.b.leggi()
        self.assertNotIn("segreto", str(x.exception))

    def test_giro_intero_col_forum(self):
        A.imposta("acceso", 1)
        A.imposta("feed", time.time())
        m = msg(10, primo=True, testo="SEGRETISSIMO, Teo che ne pensi?")
        m["quando"] -= 700_000
        self.pagina([m])
        self.assertEqual(D.minuto(self.b), "risposta a una persona vera")
        self.assertEqual([x[0] for x in self.f.pubblicati if x[0] != "scheda"], [77])
        self.assertNotIn("SEGRETISSIMO", json.dumps([tuple(r) for t in ("registro", "uso") for r in A.righe(f"SELECT * FROM {t}")]))


class Demone(Caso):
    def test_freno(self):
        f = D.Freno()
        self.assertEqual([f.attesa(ValueError("x")) for _ in range(8)], [60, 120, 240, 480, 960, 1920, 3600, 3600])
        self.assertEqual(f.attesa(), 60)
        self.assertEqual(f.attesa(ValueError("x")), 60)
        self.assertEqual(D.errore(ValueError('dice "ciao sono maria" e basta')), "ValueError: dice … e basta")

    def test_un_solo_demone(self):
        uno = D.uno_solo()
        with self.assertRaises(SystemExit):
            D.uno_solo()
        uno.close()

    def test_la_notte_un_personaggio_per_volta(self):
        class Ore(D.datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 28, 4, 0)
        vero, D.datetime.datetime = D.datetime.datetime, Ore
        fatti = []
        dig, vita, D.R.digerisci, D.R.vita_nuova = D.R.digerisci, D.R.vita_nuova, lambda p: fatti.append(p["nick"]), lambda p: fatti.append(p["id"])
        try:
            self.filo(autore="Teo")
            self.assertEqual(D.notte(), "diario di Teo")
            while D.notte():
                pass
        finally:
            D.datetime.datetime, D.R.digerisci, D.R.vita_nuova = vero, dig, vita
        self.assertEqual(fatti[0], "Teo")
        self.assertEqual(fatti[1:], [r["id"] for r in A.righe("SELECT id FROM persone WHERE id%7=0 ORDER BY id")])
