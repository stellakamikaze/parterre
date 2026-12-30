"""La scorta di immagini per chi si iscrive (scorta.py): quando ne fa una, quando aspetta, che cosa succede se va male. Niente rete e niente modelli."""
import json
import time
import unittest

from base import A
from test_forum import Forum
import nascite as N
import scorta as S


class Scorta(Forum):
    def setUp(self):
        super().setUp()
        self.vero = N.datetime.datetime, N.dipingi, N.in_jpg, N.in_webp
        self.mette_ore(11)
        self.dipinte, self.va = [], True
        N.dipingi = lambda soggetto, stile, dove: self.dipinte.append((soggetto, stile))
        N.in_jpg = lambda t: (t / "v.jpg").write_bytes(b"jpg")
        N.in_webp = lambda t: b"immagine"

    def tearDown(self):
        N.datetime.datetime, N.dipingi, N.in_jpg, N.in_webp = self.vero
        super().tearDown()

    def mette_ore(self, h):
        class Ore(self.vero[0]):
            @classmethod
            def fromtimestamp(cls, t, tz=None):
                return super().fromtimestamp(t, tz).replace(hour=h)
        N.datetime.datetime = Ore

    def modello(self, m, s, sis, testo, forma, **k):
        c = set(forma["properties"])
        if c == {"soggetto"}:
            self.chiamate.append((m, sis, testo))
            return {"soggetto": f"a red kettle {len(self.chiamate)}"}
        if "difetti" in c:
            return {"difetti": "nessuno", "va": self.va, "motivo": "" if self.va else "si legge una marca"}
        return super().modello(m, s, sis, testo, forma, **k)

    def scorte(self):
        return [x for x in self.f.pubblicati if x[0] == "scorta"]

    def test_se_bastano_conta_e_aspetta(self):
        self.assertEqual(S.passo(self.b), "")
        self.assertEqual((self.dipinte, self.scorte()), ([], []))
        self.assertAlmostEqual(float(A.imp("scorta_dopo")), time.time() + S.GUARDA, delta=20)

    def test_quando_sono_poche_ne_fa_una_all_ora(self):
        self.f.libere = S.MINIMA - 1
        self.assertIn(f"ora sono {S.MINIMA}", S.passo(self.b))
        self.assertEqual(self.scorte(), [("scorta", min(self.b.uid.values()), "aW1tYWdpbmU=")])
        self.f.libere = 3
        self.assertEqual(S.passo(self.b), "")  # la prossima fra un'ora
        A.imposta("scorta_dopo", 0)
        S.passo(self.b)
        self.assertIn("a red kettle 1", self.chiamate[-1][2])  # quello di prima non si rifà
        self.assertEqual(json.loads(A.imp("scorta_usati")), ["a red kettle 1", "a red kettle 2"])

    def test_scartata_non_esce(self):
        self.f.libere, self.va = 0, False
        self.assertIn("scartata", S.passo(self.b))
        self.assertEqual(self.scorte(), [])
        self.assertIn("si legge una marca", A.valore("SELECT testo FROM registro ORDER BY id DESC"))

    def test_un_guasto_non_ferma_il_forum(self):
        self.f.guasto = 500
        self.assertEqual(S.passo(self.b), "scorta rimandata")
        self.f.guasto, self.f.libere = 0, 0
        self.assertEqual(S.passo(self.b), "")
        A.imposta("scorta_dopo", 0)
        N.dipingi = lambda *a: (_ for _ in ()).throw(OSError("quota finita"))
        self.assertEqual(S.passo(self.b), "scorta rimandata")
        self.assertIn("quota finita", A.valore("SELECT testo FROM registro ORDER BY id DESC"))

    def test_di_notte_e_a_nascite_spente_non_fa_niente(self):
        self.f.libere = 0
        self.mette_ore(3)
        self.assertEqual(S.passo(self.b), "")
        self.mette_ore(11)
        vero, S.I.si = S.I.si, lambda k: k != "nascite"
        try:
            self.assertEqual(S.passo(self.b), "")
        finally:
            S.I.si = vero


for n in [n for n in dir(Forum) if n.startswith("test_")]:  # le sue prove girano già in test_forum.py
    setattr(Scorta, n, None)
del Forum
if __name__ == "__main__":
    unittest.main()
