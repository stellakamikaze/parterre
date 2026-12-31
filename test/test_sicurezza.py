"""Nessuno fa lavorare gli abbonamenti oltre i tetti, e da qui non si apre la rete privata."""
import socket
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from base import A, Caso, Finto, G, V
import freni
import nodebb
from notizie import scarica  # quella vera: base.Caso la spegne
import rete
import video


class Rete(unittest.TestCase):
    def test_solo_indirizzi_di_internet(self):
        for x in ("127.0.0.1", "10.0.0.1", "192.168.1.1", "100.64.0.1", "169.254.169.254", "0.0.0.0", "224.0.0.1", "::1", "fd7a:115c:a1e0::1", "fe80::1%en0", "::ffff:192.168.1.1", "64:ff9b::7f00:1", "2002:c0a8:101::1"):
            self.assertFalse(rete.di_tutti(x), x)
        for x in ("1.1.1.1", "2606:4700:4700::1111", "::ffff:1.1.1.1"):
            self.assertTrue(rete.di_tutti(x), x)

    def test_il_proxy_non_apre_un_indirizzo_interno(self):
        arrivate = []

        class Interno(BaseHTTPRequestHandler):
            def do_GET(self):
                arrivate.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass
        s = HTTPServer(("127.0.0.1", 0), Interno)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        porta = s.server_address[1]
        apri = urllib.request.build_opener(urllib.request.ProxyHandler({"http": rete.proxy(), "https": rete.proxy()}))
        with mock.patch.object(rete, "PORTE", (80, 443, porta)):
            for u in (f"http://127.0.0.1:{porta}/", f"http://localhost:{porta}/", f"https://127.0.0.1:{porta}/"):
                with self.assertRaises(urllib.error.URLError, msg=u) as x:
                    apri.open(u, timeout=5)
                self.assertIn("403", str(x.exception))
            self.assertEqual(arrivate, [])
            with mock.patch.object(rete, "di_tutti", lambda ip: True):  # la controprova: senza il controllo ci arriva
                apri.open(f"http://127.0.0.1:{porta}/", timeout=5)
        self.assertEqual(arrivate, ["/"])

    def test_si_collega_all_indirizzo_controllato(self):
        visti = []
        with mock.patch.object(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("1.1.1.1", 443))]), mock.patch.object(socket, "create_connection", lambda dove, **k: visti.append(dove)):
            rete.collega("esempio.it", 443)
        self.assertEqual(visti, [("1.1.1.1", 443)])
        self.assertRaises(ValueError, rete.collega, "1.1.1.1", 22)

    def test_le_fonti_passano_dal_proxy(self):
        """Un nome che al controllo sta su internet e alla visita è di casa: il collegamento lo fa il proxy, sull'indirizzo controllato."""
        class Casa(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302 if self.path == "/rinvia" else 200)
                self.send_header("Location", f"http://altrove.prova:{self.server.server_address[1]}/")
                self.end_headers()
                self.wfile.write(b"di casa")

            def log_message(self, *a):
                pass
        s = HTTPServer(("127.0.0.1", 0), Casa)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        porta, vero, chiesti = s.server_address[1], socket.getaddrinfo, []

        def dns(casa, *a, **k):
            if not casa.endswith(".prova"):
                return vero(casa, *a, **k)
            chiesti.append(casa)
            return [(2, 1, 6, "", ("1.1.1.1" if chiesti.count(casa) == 1 else "127.0.0.1", porta))]
        with mock.patch.object(rete, "PORTE", (80, 443, porta)), mock.patch.object(socket, "getaddrinfo", dns), mock.patch.dict("os.environ", {"no_proxy": "*", "NO_PROXY": "*"}):
            for u in (f"http://rimbalzo.prova:{porta}/", f"https://sicuro.prova:{porta}/"):
                with self.assertRaises(urllib.error.URLError, msg=u) as x:
                    scarica(u)
                self.assertIn("403", str(x.exception))
            with mock.patch.object(rete, "indirizzi", lambda casa, p: ["127.0.0.1"]):  # la controprova: con un indirizzo buono arriva, anche dopo un rinvio
                self.assertEqual(scarica(f"http://buono.prova:{porta}/rinvia"), b"di casa")

    def test_tanti_collegamenti_insieme_non_si_perdono(self):
        """I feed si leggono in dodici per volta: con la coda di fabbrica, cinque posti, il proxy ne perdeva fino a quattro a giro."""
        dove, esiti, via = urllib.parse.urlsplit(rete.proxy()), [], threading.Barrier(60)

        def uno():
            via.wait(10)
            try:
                with socket.create_connection((dove.hostname, dove.port), timeout=10) as s:
                    s.sendall(b"GET ftp://x/ HTTP/1.0\r\n\r\n")
                    esiti.append(b"".join(iter(lambda: s.recv(4096), b"")).split()[1])
            except OSError as x:
                esiti.append(type(x).__name__)
        fili = [threading.Thread(target=uno) for _ in range(60)]
        for f in fili:
            f.start()
        for f in fili:
            f.join(15)
        self.assertEqual(esiti, [b"400"] * 60)

    def test_modelli_e_video_passano_dal_proxy(self):
        lanci = []

        def finto(comando, **k):
            lanci.append((comando, k))
            raise V.Ferma("basta così")
        with mock.patch.object(V, "lancia", finto), mock.patch.object(V.shutil, "which", lambda x: x), mock.patch.dict("os.environ", {"NO_PROXY": "*"}):
            for web in (True, False):
                self.assertRaises(V.Ferma, V.chiedi, "sonnet", "low", "", "", {}, web=web)
        self.assertEqual(lanci[0][1]["env"]["HTTPS_PROXY"], rete.proxy())
        self.assertNotIn("NO_PROXY", lanci[0][1]["env"])
        self.assertNotIn("HTTPS_PROXY", lanci[1][1]["env"])
        with mock.patch.object(video, "_lancia", lambda c, *a: lanci.append(c)):
            video._dl("https://youtu.be/x", 1, ".")
        self.assertEqual(lanci[-1][lanci[-1].index("--proxy") + 1], rete.proxy())
        self.assertNotIn("generic", lanci[-1][lanci[-1].index("--use-extractors") + 1])


class Freni(Caso):
    def scrive_una_persona(self, chi="anna", tid=900, testo="Che cosa ne pensate del treno nuovo?"):
        with A.scrive() as c:
            f = c.execute("INSERT INTO fili(esterno,sezione,titolo,nato,ultimo,tetto) VALUES(?,?,?,?,?,5)", (tid, "bar", "Il treno", time.time() - 700, time.time() - 650)).lastrowid
            return c.execute("INSERT INTO messaggi(esterno,filo,autore,umano,testo,quando) VALUES(?,?,?,1,?,?)", (tid, f, chi, testo, time.time() - 650)).lastrowid

    def giro(self):
        A.imposta("acceso", 1)
        with mock.patch.object(G, "sorte", lambda gruppo, m: 0), mock.patch.object(G, "ritmo", lambda qui: 0):
            return G.passo(Finto())

    def test_cancellare_il_messaggio_non_azzera_il_conto(self):
        A.imposta("risposte_per_persona", 2)
        for i in range(4):
            m = self.scrive_una_persona(tid=900 + i, testo=f"Domanda numero {i} sul treno")
            fatto = self.giro()
            self.assertEqual(fatto, "risposta a una persona vera" if i < 2 else "", i)
            with A.scrive() as c:
                c.execute("DELETE FROM messaggi WHERE id=?", (m,))

    def test_anche_le_risposte_non_riuscite_contano(self):
        A.imposta("risposte_per_persona", 2)
        for i in range(3):
            self.scrive_una_persona(tid=900 + i)
        with mock.patch.object(G, "scrivi", lambda *a, **k: None):  # il controllo le scarta tutte
            for _ in range(8):
                self.giro()
        self.assertEqual(freni.quante("risposta", "ANNA"), 2)

    def test_molti_account_hanno_un_tetto_solo(self):
        A.imposta("risposte_a_tutti", 3)
        for i in range(6):
            self.scrive_una_persona(f"finto{i}", 900 + i, f"Domanda numero {i} sul treno")
        self.assertEqual([self.giro() for _ in range(6)].count("risposta a una persona vera"), 3)

    def test_un_rifiuto_del_modello_ferma_chi_l_ha_provocato(self):
        self.scrive_una_persona()

        def no(*a, **k):
            raise V.Ferma("API Error: Claude Code is unable to respond to this request, which appears to violate our Usage Policy")
        V.chiedi = no
        self.assertIn("chiusa", self.giro())
        self.assertTrue(freni.fermo("Anna"))
        self.assertEqual(A.valore("SELECT count(*) FROM messaggi WHERE umano=1"), 0)
        self.assertEqual(self.giro(), "")
        self.assertEqual(A.valore("SELECT count(*) FROM uso"), 1)
        nuovo = {"pid": 77, "tid": 55, "cid": 1, "titolo": "Di nuovo", "autore": "anna", "testo": "ancora", "quando": time.time() * 1000, "primo": True}
        n = nodebb.NodeBB.__new__(nodebb.NodeBB)
        n.sezioni = {}
        self.assertEqual((n._prendi(nuovo), n._prendi({**nuovo, "pid": 78, "tid": 56, "autore": "bruno"})), (0, 1))
        self.assertNotIn("anna", " ".join(r["testo"] for r in A.righe("SELECT testo FROM registro")).lower())

    def test_la_quota_finita_non_e_colpa_di_chi_scrive(self):
        self.scrive_una_persona()

        def no(*a, **k):
            raise V.Ferma("You've hit your limit")
        V.chiedi = no
        self.assertRaises(V.Ferma, self.giro)
        self.assertFalse(freni.fermo("anna"))

    def test_i_video_hanno_un_tetto_per_tutti(self):
        A.imposta("video_a_tutti", 2)
        for i in range(4):
            self.scrive_una_persona(f"finto{i}", 900 + i, f"https://youtu.be/video{i}")
        with mock.patch.object(video, "guarda", lambda u, c: {"url": u}):
            self.assertEqual([bool(video.passo(None)) for _ in range(4)], [True, True, False, False])


if __name__ == "__main__":
    unittest.main()
