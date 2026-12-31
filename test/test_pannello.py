import http.client
import json
import re
import time
import urllib.parse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from base import A, Caso, ForumFinto, G
import interruttori as I
import moderazione as M
import nodebb
import pannello as P


class Pannello(Caso):
    def setUp(self):
        super().setUp()
        P._PROVE.clear()
        self.s = P.avvia(None, 0)
        self.porta = self.s.server_address[1]
        self.id = A.persona("Teo")["id"]
        self.t = TemporaryDirectory()  # mai il forum vero: dove gira il programma dati/forum.json c'è
        casa, uid = Path(self.t.name), {"Teo": 100 + self.id}
        self.f = ForumFinto(uid, {"bar": 4})
        (casa / "forum.json").write_text(json.dumps({"url": self.f.url, "uid": uid, "cid": {"bar": 4}}))
        (casa / "gettone").write_text("segreto")
        (casa / "gettone").chmod(0o600)
        vero = nodebb.NodeBB
        p = mock.patch.object(P.nodebb, "NodeBB", lambda: vero(casa))
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self.f.shutdown()
        self.f.server_close()
        self.t.cleanup()
        self.s.shutdown()
        self.s.server_close()
        super().tearDown()

    def chiedi(self, metodo="GET", strada="/", dati=None, **testate):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=5)
        t = {"Host": f"127.0.0.1:{self.porta}", **({"Origin": f"http://127.0.0.1:{self.porta}", "Content-Type": "application/x-www-form-urlencoded"} if metodo == "POST" else {}), **testate}
        c.request(metodo, strada, urllib.parse.urlencode(dati, doseq=True) if dati is not None else None, {k: v for k, v in t.items() if v is not None})
        r = c.getresponse()
        testo = r.read().decode()
        c.close()
        return r.status, testo, r.getheader("Location")

    def fai(self, **d):
        return self.chiedi("POST", "/", {"g": P.gettone(), **d})

    def campi(self, **sopra):
        p = A.persona("Teo")
        return {**{k: p[k] for k in ("chi", "sa", "scrive", "non_sa", "adesso", "modello", "temi", "parole_da", "parole_a", "apre", "litiga", "chiacchiera")}, "ora_da": p["ora_da"] % 24, "ora_a": p["ora_a"] % 24, "esempi": "\n\n".join(p["esempi"]), "p": self.id, "fai": "scheda", **sopra}

    def test_tutte_le_pagine(self):
        self.filo()
        for s in ("/", f"/?p={self.id}", "/?v=tetti", "/?v=consumo", "/?v=iscritti", "/?v=registro", "/?v=interruttori", "/?v=moderazione", "/?v=privati", f"/?v=prova&p={self.id}"):
            c, t, _ = self.chiedi(strada=s)
            self.assertEqual(c, 200, s)
        self.assertEqual(self.chiedi(strada="/")[1].count('class="nome"'), 39)
        self.assertEqual(self.chiedi(strada="/?p=999")[0], 404)

    def test_accende_e_spegne_il_forum(self):
        self.assertEqual(A.imp("acceso"), "0")
        self.assertEqual(self.fai(fai="acceso", a=1)[0], 303)
        self.assertEqual(A.imp("acceso"), "1")
        self.fai(fai="acceso", a=0)
        self.assertEqual(A.imp("acceso"), "0")

    def riga(self, esterno, esito="dubbio", motivo="altro", stato="", testo="Un testo", autore="Luca", titolo=""):
        with A.scrive() as c:
            return c.execute("INSERT INTO moderazione(esterno,filo,autore,quando,titolo,testo,esito,motivo,stato) VALUES(?,70,?,?,?,?,?,?,?)", (esterno, autore, time.time(), titolo, testo, esito, motivo, stato)).lastrowid

    def stato(self, i):
        return A.valore("SELECT stato FROM moderazione WHERE id=?", i)

    def leve(self):
        t = self.chiedi(strada="/?v=interruttori")[1]
        return dict(re.findall(r'name="p" value="(\w+)"><input type="hidden" name="a" value="\d"><input type="hidden" name="da" value=""><button class="leva" role="switch" aria-checked="(\w+)"', t))

    def test_ogni_interruttore_si_gira_e_torna(self):
        A.imposta("acceso", 1)
        tutti = [k for k, _, _ in (*I.PROGRAMMA, *I.FORUM)]
        self.assertEqual(self.leve(), dict.fromkeys(tutti, "true"))
        for k in tutti:
            self.assertIn("m=girato", self.fai(fai="leva", p=k, a=0)[2])
            self.assertEqual([x for x, v in self.leve().items() if v == "false"], [k])
            self.fai(fai="leva", p=k, a=1)
        self.assertEqual(self.leve(), dict.fromkeys(tutti, "true"))
        self.assertEqual(self.fai(fai="leva", p="inventato", a=0)[0], 400)

    def test_spegni_tutto_e_riaccendi(self):
        A.imposta("acceso", 1)
        self.fai(fai="leva", p="video", a=0)
        prima = self.leve()
        self.assertNotIn("Riaccendi com", self.chiedi(strada="/?v=interruttori")[1])
        self.assertIn("m=tutto", self.fai(fai="spegni_tutto")[2])
        self.assertEqual(set(self.leve().values()), {"false"})
        self.assertIn("m=riacceso", self.fai(fai="riaccendi")[2])
        self.assertEqual(self.leve(), prima)

    def test_forum_giu(self):
        A.imposta("acceso", 1)
        i = self.riga(701)
        self.f.guasto = 502
        self.assertIn("Il forum non risponde", self.chiedi(strada="/?v=interruttori")[1])
        self.assertEqual(self.chiedi(strada="/?v=moderazione")[0], 200)
        self.assertIn("m=giu", self.fai(fai="leva", p="moderazione", a=0)[2])
        self.assertTrue(I.si("moderazione"))
        self.assertIn("m=meta", self.fai(fai="spegni_tutto")[2])
        self.assertEqual((A.imp("acceso"), I.si("moderazione")), ("0", True))
        self.assertIn('class="avviso no" role', self.chiedi(strada="/?v=interruttori&m=meta")[1])
        self.assertIn("m=fermo", self.fai(fai="modera", p=i, che="nascondi")[2])
        self.assertEqual(self.stato(i), "")

    def test_moderazione_si_decide(self):
        a, b, c, d = self.riga(701), self.riga(702), self.riga(703, "pericoloso", "minacce", "nascosto"), self.riga(404, "pericoloso", "spam", "nascosto")
        t = self.chiedi(strada="/?v=moderazione")[1]
        self.assertIn("Moderazione (2)", t)
        self.assertIn(f"{self.f.url}/post/701", t)
        self.fai(fai="modera", p=a, che="bene")
        self.assertEqual((self.stato(a), self.f.nascosti), ("a posto", {}))
        self.fai(fai="modera", p=b, che="nascondi")
        self.assertEqual((self.stato(b), self.f.nascosti), ("nascosto", {702: "altro"}))
        self.fai(fai="modera", p=c, che="rimetti")
        self.assertEqual((self.stato(c), self.f.nascosti[703]), ("a posto", None))
        self.assertIn("m=sparito", self.fai(fai="modera", p=d, che="rimetti")[2])
        self.assertEqual(self.stato(d), "sparito")
        for i, che in ((c, "rimetti"), (b, "bene"), (d, "nascondi"), (999, "bene"), (a, "inventata")):
            self.assertEqual(self.fai(fai="modera", p=i, che=che)[0], 400, (i, che))
        self.fai(fai="modera", p=a, che="nascondi")  # "Va bene" premuto per sbaglio si corregge
        self.assertEqual(self.stato(a), "nascosto")

    def test_una_pagina_superata_non_decide_sul_messaggio_nuovo(self):
        """Il numero di una riga tolta non torna: chi ha la pagina vecchia aperta approverebbe un testo che non ha letto."""
        def arriva(pid, chi, testo):
            M.arrivato({"pid": pid, "tid": 70, "titolo": "", "primo": False, "autore": chi, "testo": testo, "quando": time.time() * 1000})
            i = A.valore("SELECT id FROM moderazione WHERE esterno=?", pid)
            with A.scrive() as c:
                c.execute("UPDATE moderazione SET esito='dubbio', motivo='altro' WHERE id=?", (i,))
            return i
        vista = arriva(701, "Luca", "Prima versione")
        nuova = arriva(701, "Luca", "Seconda versione")
        M.tolto("post", 701)
        altra = arriva(702, "Bruno", "Tutt'altro")
        self.assertEqual(len({vista, nuova, altra}), 3)
        self.assertLess(vista, nuova)
        self.assertLess(nuova, altra)
        for i in (vista, nuova):
            self.assertEqual(self.fai(fai="modera", p=i, che="nascondi")[0], 400)
        self.assertEqual((self.stato(altra), self.f.nascosti), ("", {}))
        self.fai(fai="modera", p=altra, che="bene")
        self.assertEqual(self.stato(altra), "a posto")

    def test_chi_forse_sta_male_non_si_nasconde(self):
        self.riga(700)
        i = self.riga(701, motivo="sta_male", testo="Non ce la faccio più")
        t = self.chiedi(strada="/?v=moderazione")[1]
        self.assertLess(t.index("Non ce la faccio più"), t.index("Un testo"))
        for che in ("nascondi", "bene"):
            self.assertEqual(self.fai(fai="modera", p=i, che=che)[0], 400)
        self.fai(fai="modera", p=i, che="guardato")
        self.assertEqual((self.stato(i), self.f.nascosti), ("guardato", {}))
        self.messaggio(self.filo(), "Luca", "Non ce la faccio più", 1, 701)
        self.assertIsNone(A.riga(f"SELECT 1 FROM messaggi WHERE esterno=701 AND {M.leggibile()}"))

    def test_moderazione_dopo_trenta_giorni_e_non_usciti(self):
        self.riga(701, "pericoloso", "spam", "nascosto", "", "")
        self.riga(-5, "rifiutato", "minacce", testo="", autore="Bruno")
        t = self.chiedi(strada="/?v=moderazione")[1]
        self.assertIn("Sono passati 30 giorni", t)
        self.assertIn("Non usciti", t)
        self.assertNotIn("/post/-5", t)

    def test_accende_e_spegne_un_personaggio(self):
        self.fai(fai="persona", p=self.id, a=0)
        self.assertNotIn("Teo", [p["nick"] for p in G.persone()])
        self.fai(fai="persona", p=self.id, a=1)
        self.assertIn("Teo", [p["nick"] for p in G.persone()])

    def test_salvare_senza_toccare_niente_non_cambia_niente(self):
        for r in A.righe("SELECT id, nick FROM persone"):
            t = self.chiedi(strada=f"/?p={r['id']}")[1]
            self.assertEqual(t.count("<form"), 2, r["nick"])
        self.assertIn("m=uguale", self.fai(**self.campi())[2])
        self.assertEqual(A.valore("SELECT count(*) FROM storia_schede"), 0)

    def test_modifica_e_torna_indietro(self):
        prima = A.persona("Teo")["chi"]
        self.assertIn("m=salvato", self.fai(**self.campi(chi="Un Teo nuovo.", esempi="uno\r\n\r\ndue\r\nancora due", temi=["bar", "inventata"]))[2])
        p = A.persona("Teo")
        self.assertEqual((p["chi"], p["esempi"], p["temi"]), ("Un Teo nuovo.", ["uno", "due\nancora due"], ["bar"]))
        self.assertIn("Torna alla scheda di prima", self.chiedi(strada=f"/?p={self.id}")[1])
        self.fai(fai="indietro", p=self.id, s=A.valore("SELECT max(id) FROM storia_schede"))
        self.assertEqual(A.persona("Teo")["chi"], prima)
        self.assertEqual(A.valore("SELECT count(*) FROM storia_schede"), 2)

    def test_valori_sbagliati(self):
        for x in ({"chi": " "}, {"esempi": "solo uno"}, {"temi": []}, {"parole_da": 90, "parole_a": 10}, {"modello": "--help:low"}, {"modello": "sonnet:max; rm"}, {"ora_da": "x"}):
            self.assertEqual(self.fai(**self.campi(**x))[0], 400, x)
        self.assertEqual(A.valore("SELECT count(*) FROM storia_schede"), 0)

    def test_i_colloqui_privati_si_leggono_qui(self):
        self.assertIn("Nessuno si è ancora scritto", self.chiedi(strada="/?v=privati")[1])
        with A.scrive() as c:
            c.execute("INSERT INTO colloqui(id,uno,altro,perche,nato,ultimo,tetto) VALUES(1,'Teo','Dalia','lite',1,1,4)")
            c.execute("INSERT INTO privati(colloquio,da,a,testo,quando,letto,effetto) VALUES(1,'Teo','Dalia','Ho <b>esagerato</b>.',1,2,'scuse')")
        t = self.chiedi(strada="/?v=privati")[1]
        for x in ("Teo e Dalia, dopo una lite, ancora aperto", "Ho &lt;b&gt;esagerato&lt;/b&gt;.", "Per Dalia: ha chiesto scusa in privato."):
            self.assertIn(x, t)

    def test_tetti(self):
        d = {"fai": "tetti", "messaggi_al_giorno": 50, "notizie_al_giorno": 5, "spunti_al_giorno": 4, "liti_al_giorno": 2, "privati_al_giorno": 6, "nuovi_ogni_ore": 24, "messaggi_per_personaggio": 8, "risposte_per_persona": 3, "risposte_a_tutti": 9, "giudizi_a_tutti": 100, "video_a_tutti": 2, "avviso_risposte": 9, "chiamate_al_giorno": 200, "modello_voce": "opus:low, sonnet:low", "modello_regia": "opus:low", "modello_dossier": "sonnet:low", "modello_controllo": "sonnet:low", "modello_diario": "sonnet:low"}
        self.assertEqual(self.fai(**d)[0], 303)
        self.assertEqual((A.imp("messaggi_al_giorno"), A.imp("modello_voce")), ("50", "opus:low,sonnet:low"))
        self.assertEqual(self.fai(**{**d, "messaggi_al_giorno": 99999})[0], 400)
        self.assertEqual(self.fai(**{**d, "modello_voce": ","})[0], 400)

    def test_rifiuta_chi_viene_da_fuori(self):
        d = {"g": P.gettone(), "fai": "acceso", "a": 1}
        self.assertEqual(self.chiedi("POST", "/", d, Origin="https://male.example")[0], 403)
        self.assertEqual(self.chiedi("POST", "/", d, Origin=None)[0], 403)
        self.assertEqual(self.chiedi("POST", "/", d, Origin="null")[0], 403)
        self.assertEqual(self.chiedi("POST", "/", {**d, "g": "altro"})[0], 403)
        self.assertEqual(self.chiedi("POST", "/", d, Host="male.example", Origin="http://male.example")[0], 421)
        self.assertEqual(self.chiedi("GET", "/", Host="male.example")[0], 421)
        self.assertEqual(A.imp("acceso"), "0")

    def test_dalla_rete_privata(self):
        h = "pannello.esempio.it"
        self.assertEqual(self.chiedi("POST", "/", {"g": P.gettone(), "fai": "acceso", "a": 1}, Host=h, Origin=f"https://{h}")[0], 303)

    def test_nessun_testo_diventa_html(self):
        cattivo = '<script>alert(1)</script>"><img src=x>'
        A.cambia("Teo", {"chi": cattivo, "adesso": cattivo})
        A.cambia("Teo", {"scrive": cattivo})
        f = self.filo(autore="Teo", testo=cattivo)
        self.messaggio(f, cattivo, cattivo, 1)
        A.nota(cattivo, cattivo)
        G.chiedi(cattivo, cattivo, "", "", {"properties": {"va": 1}})
        for i, (esito, stato) in enumerate((("dubbio", ""), ("pericoloso", "nascosto"), ("attesa", ""), ("rifiutato", ""), ("dubbio", "a posto"))):
            self.riga(800 + i, esito, cattivo, stato, cattivo * (20 if i else 1), cattivo, cattivo)
        with A.scrive() as c:
            c.execute("INSERT INTO rapporti VALUES(?,?,1,1,1,?,0)", (self.id, cattivo, cattivo))
            c.execute("INSERT INTO storia_rapporti(chi,con,quando,simpatia,confidenza,pensa,perche) VALUES(?,?,1,1,1,?,?)", (self.id, cattivo, cattivo, cattivo))
            c.execute("INSERT INTO ricordi(chi,testo,quando,con) VALUES(?,?,1,?)", (self.id, cattivo, cattivo))
            c.execute("INSERT INTO idee(chi,prima,adesso,perche,con,quando) VALUES(?,?,?,?,?,1)", (self.id, cattivo, cattivo, cattivo, cattivo))
        for s in ("/", f"/?p={self.id}", "/?v=registro", "/?v=consumo", "/?v=iscritti", "/?v=moderazione", f"/?v=registro&che={urllib.parse.quote(cattivo)}", f"/?m={urllib.parse.quote(cattivo)}"):
            t = self.chiedi(strada=s)[1]
            self.assertNotIn("<script", t, s)
            self.assertNotIn("<img", t, s)

    def test_prova_non_pubblica(self):
        self.detti = ["Io il treno lo prendo sempre."]
        self.assertEqual(self.fai(fai="prova", p=self.id, su="Vi piace il treno?")[0], 303)
        for _ in range(100):
            t = self.chiedi(strada=f"/?v=prova&p={self.id}")[1]
            t = re.sub(r"<style>.*?</style>", "", t, flags=re.S)
            if "sta scrivendo" not in t:
                break
            time.sleep(.02)
        self.assertIn("Io il treno lo prendo sempre.", t)
        self.assertEqual(A.valore("SELECT count(*) FROM messaggi"), 0)
        self.assertIn("Vi piace il treno?", self.chiamate[0][2])

    def test_prova_senza_notizie(self):
        self.fai(fai="prova", p=self.id, su="")
        time.sleep(.2)
        self.assertIn("non c&#x27;è una notizia fresca", self.chiedi(strada=f"/?v=prova&p={self.id}")[1])
