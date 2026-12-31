import datetime
import random
import subprocess
import time

from base import _VERO, A, Caso, Finto, G, N, R, V

SORTE = _VERO["sorte"]


class Giro(Caso):
    def test_la_regia_decide_chi_e_chi_scrive_che_cosa(self):
        f = self.filo(autore="Teo")
        self.assertTrue(G.rispondi(A.riga("SELECT * FROM fili WHERE id=?", f), Finto()))
        (_, regia, _), (chi_sceglie, sceglie, compito), (chi_scrive, scrive, scritto) = self.chiamate[:3]
        self.assertEqual(regia, V.REGISTA)
        self.assertIn("CHI PUÒ SCRIVERE ADESSO", self.chiamate[0][2])
        nick = G.filo_di(f)[-1]["autore"]
        for s in (sceglie, scrive):  # decide lui, con la sua scheda e il suo modello
            self.assertIn(f"CHI SEI: {nick}.", s)
        self.assertEqual(chi_sceglie, chi_scrive)
        self.assertIn("decidi tu che cosa ci porti", compito)
        self.assertIn("Che cosa porti: un argomento nuovo", scritto)
        self.assertIn("L'hai deciso tu", scritto)
        self.assertIn(G.filo_di(f)[-1]["mossa"], V.GENERI)

    def test_la_regia_dice_che_cosa_portare_solo_in_una_lite(self):
        campi = lambda lite: set(V.regia_di(["Teo"], ["informa"], lite)["properties"])
        self.assertFalse(campi(None) & {"porta", "cerca", "idea"})
        self.assertEqual(campi({"n": 1}) - campi(None), {"porta", "cerca"})
        r = G.regia(None, [("Dalia", "ciao")], "Titolo", [A.persona("Teo")], lite={"contro": "Dalia", "n": 1, "umano": False, "fine": "", "primo": True})
        quante = len(self.chiamate)
        self.assertIs(G.sceglie(A.persona("Teo"), None, [("Dalia", "ciao")], r), r)
        self.assertEqual(len(self.chiamate), quante)

    def test_a_chi_chiede_di_smettere_si_risponde_con_garbo_e_basta(self):
        self.clima = "basta"
        for lunga in (False, True):  # solo se la discussione è appena nata chi scrive decide anche che cosa dire
            f = self.filo(autore="maria", umano=1, esterno=600 + lunga)
            if lunga:
                for n in range(3):
                    self.messaggio(f, "Teo", f"Dico la cosa numero {n}.")
            self.chiamate.clear()
            self.cerca = "Quanti passeggeri porta il treno nuovo?"
            self.assertTrue(G.rispondi(self.riga(f), Finto(), G.filo_di(f)[0]))
            self.assertIn("Lascia cadere la discussione", next(t for _, _, t in self.chiamate if "ADESSO scrivi" in t))
            self.assertEqual(any("decidi tu" in t for _, _, t in self.chiamate), not lunga)
            self.assertFalse(any(s == V.CERCA_RISPOSTA for _, s, _ in self.chiamate))

    def test_la_regia_chiude_una_discussione_finita(self):
        self.finita, f = True, self.filo(autore="Teo")
        self.assertFalse(G.rispondi(A.riga("SELECT * FROM fili WHERE id=?", f), Finto()))
        self.assertEqual(A.valore("SELECT tetto FROM fili WHERE id=?", f), 1)
        self.assertIsNone(G.filo_vivo())

    def test_una_discussione_non_si_chiude_su_una_domanda(self):
        f = self.filo(tetto=1)
        self.assertIsNone(G.filo_vivo())
        with A.scrive() as c:
            c.execute("UPDATE messaggi SET mossa='chiede' WHERE filo=?", (f,))
        self.assertEqual(G.filo_vivo()["id"], f)
        self.finita = True  # se nemmeno la regia trova una risposta non si riprova a ogni minuto
        self.assertEqual(G.rispondi(G.filo_vivo(), Finto()), 0)
        self.assertIsNone(G.filo_vivo())

    def test_chi_scrive_vede_i_suoi_ultimi_messaggi(self):
        p = A.scheda(A.riga("SELECT * FROM persone WHERE nick='Teo'"))
        self.filo(autore="Teo", testo="Mo questo treno costa troppo.")
        G.scrivi(p, None, [("marta_tornio", "Il treno costa.")], {"genere": "osserva", "porta": "x", "risponde_a": 1, "parole": 20})
        self.assertTrue(any("Mo questo treno costa troppo." in t for _, _, t in self.chiamate))

    def test_a_una_persona_vera_si_risponde_anche_se_la_regia_dice_finita(self):
        self.finita, f = True, self.filo(autore="maria", umano=1)
        r = A.riga("SELECT * FROM fili WHERE id=?", f)
        self.assertTrue(G.rispondi(r, Finto(), G.filo_di(f)[0]))

    def test_i_generi_non_si_ripetono(self):
        for _ in range(20):
            G.regia(None, [("Teo", "ciao")], "Titolo", [A.persona("Dalia")], 0, ["chiede", "obietta"])
            generi = self.chiamate[-1][2].split("I GENERI")[1]
            self.assertNotIn("- chiede:", generi)
            self.assertNotIn("- obietta:", generi)

    def test_le_lunghezze_cambiano(self):
        m = [V.misura() for _ in range(400)]
        self.assertTrue(min(m) < 23 and max(m) > 99 and sum(x < 51 for x in m) > sum(x > 90 for x in m))

    def test_il_dossier_si_cerca_una_volta_e_tiene_solo_le_pagine_che_esistono(self):
        self.notizia()
        n = G.documenta(N.di(1))
        self.assertEqual([x["testata"] for x in n["dossier"]["fatti"]], ["Il Comune"])
        quante = len(self.chiamate)
        self.assertEqual(G.documenta(N.di(1))["dossier"], n["dossier"])
        self.assertEqual(len(self.chiamate), quante)

    def test_la_fonte_non_si_ripete_e_non_sta_sotto_una_domanda(self):
        r = lambda mossa: {"mossa": mossa, "fonte": {"url": "u"}}
        self.assertEqual([bool(G.da_citare(r("informa"), [])), bool(G.da_citare(r("informa"), ["u"])), bool(G.da_citare(r("chiede"), []))], [True, False, False])

    def test_senza_dossier_si_parla_lo_stesso(self):
        self.notizia()
        def rotto(*a, **k):
            raise V.Ferma("giù")
        V.chiedi = rotto
        self.assertEqual(G.documenta(N.di(1))["dossier"], {})

    def test_la_fonte_arriva_con_il_messaggio(self):
        self.notizia()
        self.fonte = 1
        r = G.scrivi(A.persona("Teo"), G.documenta(N.di(1)), [("Dalia", "ciao")])
        self.assertEqual(r["fonte"]["url"], "https://esempio.it/bilancio")
        self.fonte = 9
        self.assertIsNone(G.scrivi(A.persona("Teo"), N.di(1), [("Dalia", "ciao")])["fonte"])

    def test_tetto_per_personaggio(self):
        f = self.filo(autore="maria", umano=1)
        A.imposta("messaggi_per_personaggio", 2)
        for i in range(2):
            self.messaggio(f, "Dalia", f"prova {i}", quando=time.time() - 100)
        self.assertNotIn("Dalia", [p["nick"] for p, _ in G.adatti("ia", [], "maria", "Dalia, ci sei?")])
        A.imposta("messaggi_per_personaggio", 0)
        self.assertEqual(G.adatti("ia", [], "maria"), [])

    def test_scarta_il_doppione_di_un_altro_filo(self):
        frase = "Il treno di stamattina era pieno di gente con la bicicletta in mano"
        self.filo(esterno=700, testo=frase)
        f = self.filo(esterno=800, autore="maria", umano=1)
        self.detti = [frase, frase]
        self.assertFalse(G.rispondi(A.riga("SELECT * FROM fili WHERE id=?", f), Finto()))

    def test_errori_di_fila_spengono(self):
        A.imposta("acceso", 1)
        with A.scrive() as c:
            for _ in range(G.ERRORI_STOP):
                c.execute("INSERT INTO uso(quando,genere,modello,secondi,esito) VALUES(?,?,?,?,?)", (time.time(), "risposta", "x", 1, "errore: finto"))
        self.assertEqual(G.passo(Finto()), "spento per troppi errori")
        self.assertEqual((A.imp("acceso"), self.chiamate), ("0", []))

    def test_spento_non_chiama_nessun_modello(self):
        self.filo(autore="maria", umano=1)
        self.assertEqual(G.passo(Finto()), "in pausa")
        self.assertEqual(self.chiamate, [])

    def test_porta_una_notizia_e_la_segna(self):
        for i in range(4):
            self.notizia(f"{'gatti cani leoni orsi'.split()[i]} scoperti ieri {'Roma Pisa Bari Como'.split()[i]}", link=f"https://esempio.it/{i}", testata=f"Testata {i}")
        N.raggruppa()
        self.assertTrue(G.apri(Finto()))
        self.assertEqual(A.valore("SELECT count(*) FROM notizie WHERE stato='usata'"), 1)
        self.assertEqual(A.valore("SELECT mossa FROM messaggi"), "apre")

    def test_le_aperture_sono_diverse(self):
        caso, visti = random.Random(3), []
        for _ in range(200):
            visti.append(V.apertura(V.DA_NOTIZIA, [f"{x['tipo']}/{x['titolo']}" for x in visti[-8:]], caso))
        self.assertEqual({x["tipo"] for x in visti}, set(V.DA_NOTIZIA))
        self.assertEqual({x["titolo"] for x in visti}, {k for k, x in V.TITOLI.items() if not x[3] or set(x[3]) & set(V.DA_NOTIZIA)})
        self.assertLess(sum(a["titolo"] == b["titolo"] for a, b in zip(visti, visti[1:])), 12)
        self.assertLess(sum(a["tipo"] == b["tipo"] for a, b in zip(visti, visti[1:])), 25)
        self.assertGreater(sum(x["parole"] < 60 for x in visti), 60)
        for x in visti:
            self.assertTrue(not V.TITOLI[x["titolo"]][3] or x["tipo"] in V.TITOLI[x["titolo"]][3])

    def test_aperture_che_si_somigliano(self):
        d = lambda x: V.difetto_apertura(x, {"parole": 50}, ["Secondo me va rifatto."])
        self.assertEqual(d("Il prezzo sale."), "")
        self.assertTrue(d("Secondo me il prezzo sale."))
        self.assertTrue(d("parola " * 120))

    def test_titoli_che_non_vanno(self):
        usciti = ["Milano, una mostra", "iPhone: un difetto", "[lungo] i treni", "e poi..."]
        d = lambda t, k: V.difetto_titolo(t, "Le uova costano 3 euro, cioè un furto legale.", {"titolo": k}, usciti)
        for t, k in (("uova a 3 euro", "numero"), ("Ma le uova?", "domanda corta"), ("prezzo delle uova (e nessuno dice niente)", "due pezzi")):
            self.assertEqual(d(t, k), "", t)
        for t, k in (("", "chiave"), ("uova che ormai costano davvero troppo per tutti", "chiave"), ("Milano e uova", "chiave"), ("Uova: il prezzo", "chiave"), ("uova a 4 euro", "numero"), ("uova a tre euro", "numero"),
                     ("Quanto costano ormai le uova", "domanda"), ("[domanda] uova care", "etichetta"), ("quindi le uova...", "a metà")):
            self.assertTrue(d(t, k), t)

    def test_il_titolo_si_sceglie_fra_quelli_buoni(self):
        come = {"tipo": "bar", "titolo": "domanda corta", "lungo": 3}
        self.titoli = [["Uova", "Le uova oggi?", "E le uova?", "Un titolo oscuro?"]]
        self.assertEqual(G.titola(G.persone()[0], "Le uova costano.", come, ["Le mele rosse"]), "E le uova?")
        self.titoli = [[""]] * 3
        self.assertEqual(G.titola(G.persone()[0], "Le uova costano.", come, []), "")

    def test_uno_spunto_senza_notizia(self):
        self.cerca = "Quanto dura una lampadina a led?"
        m = Finto()
        self.assertTrue(G.spunto(m))
        f = A.riga("SELECT * FROM fili")
        self.assertIsNone(f["notizia"])
        self.assertNotEqual(f["sezione"], "notizie")
        self.assertEqual(len(G.recenti()), 1)
        self.assertEqual(A.valore("SELECT mossa FROM messaggi"), "apre")
        self.assertTrue(G.rispondi(f, m))

    def test_risponde_a_una_persona_vera_e_poi_basta(self):
        A.imposta("acceso", 1)
        f = self.filo(autore="maria", umano=1, testo="Teo, tu che ne dici?", quando=time.time() - 700)
        self.assertEqual(G.passo(Finto()), "risposta a una persona vera")
        self.assertEqual(len(G.filo_di(f)), 2)
        self.assertEqual(G.da_rispondere(), (None, None))

    def test_il_nome_delle_persone_non_arriva_ai_modelli(self):
        f = self.filo(autore="Maria Bianchi", umano=1, testo="Teo, tu che ne dici?")
        self.messaggio(f, "io", "Per me ha ragione @Maria Bianchi, io ci credo.", 1)
        self.detti = ["Ha ragione persona 1, il treno di stamattina era in orario"] * 3
        self.assertTrue(G.rispondi(A.riga("SELECT * FROM fili WHERE id=?", f), Finto()))
        for _, sis, testo in self.chiamate:
            self.assertNotIn("Bianchi", sis + testo)
        self.assertIn("Persona2 (persona vera", self.chiamate[0][2])
        self.assertIn("Persona1, io ci credo", self.chiamate[0][2])  # "io" resta: è anche una parola
        self.assertEqual(G.filo_di(f)[-1]["testo"], "Ha ragione Maria Bianchi, il treno di stamattina era in orario")

    def test_dopo_tre_tentativi_lascia_perdere(self):
        A.imposta("acceso", 1)
        self.filo(autore="maria", umano=1, quando=time.time() - 700)
        self.detti = ["il punto è questo"] * 20
        for _ in range(5):
            try:
                random.seed(1)
                G.passo(Finto())
            except Exception:
                pass
        self.assertEqual(A.valore("SELECT tentativi FROM messaggi WHERE umano=1"), G.TENTATIVI)
        self.assertEqual(G.da_rispondere(), (None, None))

    def test_di_notte_senza_nessuno_non_si_conta_il_tentativo(self):
        A.imposta("acceso", 1)
        A.imposta("messaggi_al_giorno", 0)
        self.filo(autore="maria", umano=1, quando=time.time() - 700)
        G.ora_di = lambda p, h: False
        G.passo(Finto())
        self.assertEqual(A.valore("SELECT tentativi FROM messaggi"), 0)

    def test_chi_scrive_cento_messaggi_non_riceve_cento_risposte(self):
        A.imposta("risposte_per_persona", 2)
        adesso = time.time()
        for i in range(4):
            f = self.filo(esterno=600 + i, autore="troll", umano=1, quando=adesso - 650)
            if i < 2:
                self.messaggio(f, "Teo", "ciao")
                G.risposto(G.filo_di(f), G.filo_di(f)[0]["id"])
        if G.oggi() < adesso - 700:  # nei primi minuti dopo mezzanotte il conto del giorno riparte
            self.assertEqual(G.da_rispondere(), (None, None))
        A.imposta("risposte_per_persona", 12)
        self.assertIsNotNone(G.da_rispondere()[0])

    def test_per_rispondere_si_cerca_sul_web_e_il_link_sta_nel_testo(self):
        f = self.filo(autore="maria", umano=1, testo="Quante persone porta il treno nuovo?")
        self.cerca = "Quanti passeggeri porta il treno nuovo?"
        self.detti = ["Ne porta parecchie, [quattrocento a corsa](1), secondo chi lo gestisce."]
        m, visto = Finto(), {}
        m.rispondi = lambda p, filo, testo, a=None, nome="", altra=None, indirizzi=None: visto.update(testo=testo, altra=altra, indirizzi=indirizzi) or 77
        self.assertTrue(G.rispondi(self.riga(f), m, G.filo_di(f)[0]))
        self.assertEqual((visto["indirizzi"], visto["altra"]), ({1: "https://esempio.it/treno"}, None))
        self.assertIn("[quattrocento a corsa](1)", visto["testo"])
        mio = G.filo_di(f)[-1]
        self.assertEqual((mio["testo"], mio["registro"]), ("Ne porta parecchie, quattrocento a corsa, secondo chi lo gestisce.", "https://esempio.it/treno"))
        ricerca = next(t for _, s, t in self.chiamate if s == V.CERCA_RISPOSTA)
        self.assertNotIn("Quante persone porta", ricerca)  # al modello che cerca non arriva il messaggio
        self.assertIn("Il treno porta 400 persone", next(t for _, _, t in self.chiamate if "ADESSO scrivi" in t))

    def test_in_rete_non_va_niente_di_una_persona(self):
        self.filo(autore="Maria Bianchi", umano=1)
        filo = [("Maria Bianchi" + G.VERA, "mio figlio ha la febbre da tre giorni e il pediatra non risponde")]
        for d, ok in (("Quando serve il pediatra per la febbre di un bambino?", True), ("che cosa ha scritto Maria Bianchi", False), ("il problema di Persona1 col treno", False), ("chi è mario@esempio.it", False), ("di chi è il 3331234567", False),
                      ("mio figlio ha la febbre da tre giorni, che faccio", False), ("", False)):
            self.assertEqual(G.cercabile(d, filo), ok, d)

    def test_piu_messaggi_di_fila_hanno_una_risposta_sola(self):
        t = time.time() - 5000
        f = self.filo(autore="maria", umano=1, quando=t)
        due = self.messaggio(f, "maria", "E aggiungo una cosa.", 1, 5001, t + 10)
        self.messaggio(f, "luca", "Per me no.", 1, 5002, t + 20)
        self.messaggio(f, "Teo", "Io dico la mia.", 0, 5003, t + 30)  # parlava d'altro: non è una risposta a loro
        chi = []
        for _ in range(3):
            g, m = G.da_rispondere()
            if g:
                chi.append((m["autore"], m["id"]))
                self.assertTrue(G.rispondi(g, Finto(), m))
        self.assertEqual(chi, [("maria", due), ("luca", due + 1)])

    def test_chi_sta_ancora_scrivendo_si_aspetta(self):
        f = self.filo(autore="maria", umano=1, quando=time.time() - 700)
        self.messaggio(f, "maria", "aspetta che finisco", 1, 5001, time.time() - 5)
        self.assertEqual(G.da_rispondere(), (None, None))

    def test_cio_che_non_sta_piu_in_vista_si_sa_lo_stesso(self):
        f = self.filo(autore="maria", umano=1, testo="Come si accende un camino?", tetto=60)
        self.messaggio(f, "Dalia", "Prova con la corteccia di betulla secca.")
        self.messaggio(f, "maria", "Un segreto di maria.", umano=1)
        for i in range(16):
            self.messaggio(f, ("Teo", "Dalia")[i % 2], f"Risposta numero {i}.")
        self.cerca = "Quale legna secca prende fuoco prima?"
        G.rispondi(A.riga("SELECT * FROM fili WHERE id=?", f), Finto())
        scritto = [t for _, sis, t in self.chiamate if "GIÀ USCITO" in t]
        self.assertGreaterEqual(len(scritto), 4)  # la regia, chi scrive quando sceglie e dopo una ricerca, chi controlla
        self.assertTrue(all("- Dalia: Prova con la corteccia di betulla secca." in t and "segreto" not in t for t in scritto))
        corta = self.filo(esterno=501)
        self.assertIsNone(G.materia(A.riga("SELECT * FROM fili WHERE id=?", corta), G.in_vista(G.filo_di(corta))[1]))

    def test_fra_personaggi_si_cerca_poche_volte(self):
        f, self.cerca = self.filo(autore="Teo"), "Quanti passeggeri porta il treno nuovo?"
        for _ in range(G.RICERCHE + 2):
            G.rispondi(self.riga(f), Finto())
        self.assertEqual(sum(s == V.CERCA_RISPOSTA for _, s, _ in self.chiamate), G.RICERCHE)

    def test_tetto_di_chiamate(self):
        A.imposta("acceso", 1)
        A.imposta("chiamate_al_giorno", 1)
        G.chiedi("prova", "sonnet:low", "", "", V.MESSAGGIO)
        self.filo(autore="maria", umano=1, quando=time.time() - 700)
        self.assertEqual(G.passo(Finto()), "tetto di chiamate raggiunto")
        self.assertEqual(len(self.chiamate), 1)

    def test_il_rapporto_con_una_persona_arriva_al_modello(self):
        p = A.persona("Teo")
        with A.scrive() as c:
            c.execute("INSERT INTO rapporti VALUES(?,?,1,2,1,?,0)", (p["id"], "maria", "Avete parlato di treni."))
        G.scrivi(p, None, [("maria" + G.VERA, "ciao a tutti")])
        self.assertIn("Avete parlato di treni.", self.chiamate[2][1])  # prima ci sono la regia e la scelta di che cosa portare
        self.assertNotIn("Avete parlato di treni.", self.chiamate[1][1])  # da lì esce una domanda che va in rete

    def test_spenti_e_muti_non_parlano(self):
        A.cambia("Teo", {"attivo": 0})
        A.cambia("Dalia", {"chiacchiera": 0})
        self.assertNotIn("Teo", [p["nick"] for p, _ in G.adatti("ia", [], "", "Teo ci sei?")])
        self.assertNotIn("Dalia", [p["nick"] for p, _ in G.adatti("ia", [], "")])
        self.assertIn("Dalia", [p["nick"] for p, _ in G.adatti("ia", [], "", "e Dalia che dice?")])

    def test_messaggio_scartato_si_riprova_una_volta(self):
        self.detti = ["il punto è un altro", "A me quel treno piace."]
        r = G.scrivi(A.persona("Teo"), None, [("Dalia", "ciao")])
        self.assertEqual(r["testo"], "A me quel treno piace.")
        self.assertIn("frase fatta", A.valore("SELECT testo FROM registro"))


    def test_nel_registro_niente_parole_di_una_persona(self):
        self.detti = ["il punto è che SEGRETISSIMO", "ecco"]
        G.scrivi(A.persona("Teo"), None, [("maria" + G.VERA, "SEGRETISSIMO")])
        self.assertNotIn("SEGRETISSIMO", A.valore("SELECT testo FROM registro"))


class Difetti(Caso):
    def test_ognuno_dei_difetti(self):
        p = {"esempi": ["Da noi il robot è arrivato nel 2019 e fa i pezzi grossi"]}
        filo = [("Teo", "ieri sera ho mangiato una pizza con mio cugino")]
        d = lambda t, n=None: V.difetto(t, p, filo, n)
        self.assertEqual(d("Che bella giornata oggi."), "")
        self.assertIn("vuoto", d(""))
        self.assertIn("frase fatta", d("Il punto è che costa."))
        self.assertIn("indirizzo", d("guarda https://esempio.it"))
        self.assertIn("ricopia", d("sai che da noi il robot è arrivato nel 2019?"))
        self.assertIn("alfabeto", d("come va il软件 dei chip"))
        self.assertIn("ripete", d("ieri sera ho mangiato una pizza anche io"))
        n = {"testo": "il consiglio comunale ha approvato con venti voti a favore la nuova linea del tram fino alla stazione"}
        self.assertIn("articolo", d("pare che il consiglio comunale ha approvato con venti voti a favore la nuova linea del tram fino alla fine", n))

    def test_dare_ragione_e_toglierla(self):
        for t in ("Sulla paga hai ragione. Però a Melfi non ci va nessuno.", "D'accordo sul prezzo, ma chi paga?", "Però chi legge aggiorna e si crede al sicuro.", "Per lunedì ci può stare. Ma quando?"):
            self.assertTrue(V.concede_e_toglie(t), t)
        for t in ("Hai ragione, non ci avevo pensato.", "Il prezzo si fa in Turchia. Un aiuto non lo sposta.", "La paga è bassa, ma il guaio sono le notti."):
            self.assertFalse(V.concede_e_toglie(t), t)
        filo, t = [("Teo", "Il treno costa."), ("Pam_fa_giochi", "Hai ragione, però serve.")], "D'accordo, ma i binari sono vecchi."
        self.assertIn("motivo", V.difetto(t, {"esempi": []}, filo))
        self.assertEqual(V.difetto(t, {"esempi": []}, filo[:1]), "")
        self.assertIn("motivo", V.difetto(t, {"esempi": []}, [], None, ["Ma i soldi?"]))
        for x in ("Quel prezzo però si fa in Turchia.", "Lì però non resteranno.", "C'è però una cosa.", "Non si sa, però insegnava."):
            self.assertIn("motivo", V.difetto(x, {"esempi": []}, [], None, ["Ma i soldi?"]), x)
        self.assertEqual(V.difetto("Il treno costa, i binari sono vecchi, però la gente lo prende.", {"esempi": []}, [], None, ["Ma i soldi?"]), "")

    def test_i_link(self):
        ind = {0: "https://esempio.it/a", 2: "https://esempio.it/b"}
        self.assertEqual(V.collega("Lo dice [il Comune](2), non [il sindaco](7). [Ancora il Comune](2), e [la notizia](0).", ind), ("Lo dice [il Comune](2), non il sindaco. Ancora il Comune, e [la notizia](0).", {2: ind[2], 0: ind[0]}))
        self.assertEqual(V.senza_link("Lo dice [il Comune](2)."), "Lo dice il Comune.")
        for t in ("guarda [qui](https://esempio.it)", "lo dice il Comune [2]", "lo dice il Comune (fatto 2)"):
            self.assertTrue(V.difetto(t, {"esempi": []}, []), t)

    def test_la_rete_di_casa_non_si_apre(self):
        for u in ("http://10.0.0.3:7900/", "http://127.0.0.1:8798/", "http://100.100.1.1/", "http://[::1]/", "file:///etc/passwd", "http://localhost/"):
            self.assertRaises(ValueError, N.fuori_casa, u)

    def test_non_si_cita_il_testo_grezzo_di_un_libro(self):
        N.scarica, N.permesso, vero = lambda *a: b"pagina", lambda u: True, N.permesso
        try:
            self.assertFalse(_VERO["citabile"]("https://archive.org/stream/un_libro/un_libro_djvu.txt"))
            self.assertTrue(_VERO["citabile"]("https://archive.org/details/un_libro"))
        finally:
            N.permesso = vero

    def test_a_modo(self):
        self.assertEqual(V.a_modo("«Ciao» — disse **lui**"), '"Ciao", disse lui')
        self.assertEqual(V.a_modo('\\"Prima della gara\\", e poi'), '"Prima della gara", e poi')

    def test_il_tempo_scaduto_non_porta_con_se_il_comando(self):
        with self.assertRaises(V.Ferma) as x:
            V.lancia(["sleep", "5", ], timeout=.05)
        self.assertNotIn("sleep", str(x.exception))
        self.assertNotIsInstance(x.exception, subprocess.TimeoutExpired)


class Rapporti(Caso):
    def diario(self, *r, ricordi=()):
        V.chiedi = lambda *a: {"rapporti": [dict(zip(("con", "simpatia", "confidenza", "pensa", "perche"), x)) for x in r], "ricordi": [{"testo": t, "con": c} for t, c in ricordi]}

    def prepara(self):
        f = self.filo(autore="Teo")
        self.messaggio(f, "Dalia", "Bello.")
        self.messaggio(f, "maria", "Io lo prendo ogni giorno.", 1)
        return A.persona("Teo")

    def di(self, con):
        return A.riga("SELECT * FROM rapporti r JOIN persone p ON p.id=r.chi WHERE p.nick='Teo' AND con=?", con)

    def test_un_passo_piccolo_per_volta(self):
        p = self.prepara()
        self.diario(("Dalia", -9, 9, "Mah.", "ha detto bello"), ("Dalia", -9, 9, "Due volte.", "di nuovo"), ("nessuno", 1, 1, "x", "y"))
        self.assertEqual(R.digerisci(p), 1)
        self.assertEqual((self.di("Dalia")["simpatia"], self.di("Dalia")["confidenza"]), (-R.PASSO_S, R.PASSO_C))
        self.assertIsNone(self.di("nessuno"))
        self.assertEqual(R.digerisci(p), 0)  # già riletto

    def test_una_persona_vera_puo_diventare_antipatica(self):
        p = self.prepara()
        self.diario(("maria (persona vera)", -1, .5, "Avete parlato di treni.", "il suo messaggio"))
        R.digerisci(p)
        self.assertEqual((self.di("maria")["simpatia"], self.di("maria")["umano"]), (-1, 1))

    def test_i_limiti(self):
        p = self.prepara()
        for _ in range(8):
            self.diario(("Dalia", 1, .5, "Che forte.", "ride"))
            R.digerisci(p)
            with A.scrive() as c:
                c.execute("UPDATE messaggi SET digerito=0")
        self.assertLessEqual(self.di("Dalia")["simpatia"], 5)

    def test_dimentica_toglie_tutto(self):
        p = self.prepara()
        suo = self.filo(esterno=700, autore="maria", umano=1)
        self.diario(("maria", 1, .5, "Avete parlato di treni.", "x"), ("Dalia", 1, .1, "Ha difeso Maria.", "maria aveva ragione"), ricordi=[("maria ha raccontato del treno", ""), ("mariano non c'entra", "")])
        R.digerisci(p)
        A.nota("scartato", "Teo: ripete ciò che dice maria")
        R.dimentica("maria")
        for t in ("messaggi", "rapporti", "storia_rapporti", "ricordi", "registro"):
            for r in A.righe(f"SELECT * FROM {t}"):
                self.assertNotRegex(" ".join(map(str, r)).lower(), r"\bmaria\b", t)
        self.assertEqual(self.di("Dalia")["pensa"], "Ha difeso una persona.")
        self.assertEqual(A.valore("SELECT count(*) FROM ricordi"), 1)
        self.assertEqual(tuple(A.riga("SELECT chiuso, titolo FROM fili WHERE id=?", suo)), (1, ""))

    def test_dimentica_chi_si_chiama_come_una_parola_qualunque(self):
        """Un nome scelto apposta non fa sparire ciò che parla d'altro (revisione del 30/12/2026)."""
        p, t = A.persona("Teo"), time.time()
        for n in range(3):
            self.notizia(f"Il comune cambia gli orari {n}", "Da oggi i bus passano ogni dieci minuti. " * 9, f"https://esempio.it/{n}")
        with A.scrive() as c:
            c.executemany("INSERT INTO ricordi(chi,testo,quando,con) VALUES(?,?,?,?)", [(p["id"], "Dalia mi ha detto che oggi piove.", t, "Dalia"), (p["id"], "Oggi ho riso.", t, ""), (p["id"], "Mi ha raccontato del treno.", t, "oggi"), (p["id"], "Ho discusso con Oggi del treno.", t, ""), (p["id"], "Ha ragione @oggi.", t, "")])
            c.execute("INSERT INTO colloqui(id,uno,altro,perche,nato,ultimo,tetto) VALUES(1,'Teo','Dalia','x',?,?,4)", (t, t))
            c.execute("INSERT INTO privati(colloquio,da,a,testo,quando) VALUES(1,'Teo','Dalia','Oggi non ho voglia, facciamo domani?',?)", (t,))
            c.execute("INSERT INTO idee(chi,prima,adesso,quando) VALUES(?,'','Quello che oggi costa poco domani si paga.',?)", (p["id"], t))
        A.nota("demone", "oggi riparte")
        R.dimentica("oggi")
        self.assertEqual([r["testo"] for r in A.righe("SELECT testo FROM ricordi ORDER BY id")], ["Dalia mi ha detto che oggi piove.", "Oggi ho riso."])
        self.assertEqual([A.valore(f"SELECT count(*) FROM {x}") for x in ("privati", "registro")], [1, 1])
        self.assertEqual(A.valore("SELECT adesso FROM idee"), "Quello che oggi costa poco domani si paga.")

    def test_dimentica_un_nome_vero_anche_se_i_giornali_lo_scrivono(self):
        for n in range(3):
            self.notizia(f"Maria De Filippi torna in tv {n}", "Maria ha detto di sì. " * 9, f"https://esempio.it/{n}")
        with A.scrive() as c:
            c.execute("INSERT INTO ricordi(chi,testo,quando) VALUES(1,'maria ha raccontato del treno',?)", (time.time(),))
        R.dimentica("maria")
        self.assertEqual(A.valore("SELECT count(*) FROM ricordi"), 0)

    def test_la_vita_va_avanti_senza_toccare_la_scheda(self):
        prima = A.persona("Teo")
        R.vita_nuova(prima)
        dopo = A.persona("Teo")
        self.assertTrue(dopo["adesso"])
        self.assertEqual(prima["chi"], dopo["chi"])


class Ritmo(Caso):
    P = {"nick": "Dalia", "orari": (20, 3), "chiacchiera": 1.0}

    def setUp(self):
        super().setUp()
        G.ora_di = _VERO["ora_di"]

    def test_le_visite_stanno_nelle_ore_e_non_cambiano(self):
        g = datetime.date(2027, 1, 12)
        tutte = [v for n in range(60) for v in G.visite({**self.P, "nick": f"n{n}"}, g)]
        self.assertTrue(tutte)
        for da, a in tutte:
            h = datetime.datetime.fromtimestamp(da).hour
            self.assertTrue(h >= 20 or h < 3, h)
            self.assertTrue(300 <= a - da <= 5400)
        self.assertEqual(G.visite(self.P, g), G.visite(self.P, g))
        assenti = sum(not G.visite(self.P, g + datetime.timedelta(x)) for x in range(300))
        self.assertTrue(20 < assenti < 80, assenti)

    def test_senza_nessuno_il_forum_tace(self):
        self.assertEqual(G.ritmo(set()), 0)
        A.imposta("messaggi_al_giorno", 0)
        self.assertEqual(G.ritmo({"dalia"}), 0)

    def test_piu_gente_piu_messaggi(self):
        self.assertGreater(G.ritmo({"dalia", "teo"}), G.ritmo({"dalia"}))

    def test_chi_c_e_passa_davanti(self):
        buoni = [({"nick": f"n{i}"}, 1) for i in range(20)]
        fuori = [p["nick"] for p in G.candidati(buoni, qui={"n3", "n4"})]
        self.assertEqual((set(fuori[:2]), len(fuori)), ({"n3", "n4"}, 4))

    def esiti(self, testo, primo=False, quanti=600):
        """(quota senza risposta, quota presto, quota tardi) per lo stesso messaggio con tanti numeri diversi."""
        f = self.filo(esterno=800 + len(A.righe("SELECT id FROM fili")))
        m = G.filo_di(f)
        self.messaggio(f, "maria", testo, 1)
        suo = dict(G.filo_di(f)[-1])
        x = [G.sorte([{**suo, "id": i}], [{"id": i}] if primo else m) for i in range(1000, 1000 + quanti)]
        c = [y for y in x if y is not None]
        self.assertTrue(all(G.PRESTO[0] <= y <= G.PRESTO[1] or G.TARDI[0] <= y <= G.TARDI[1] for y in c))
        presto = sum(y <= G.PRESTO[1] for y in c)
        return (quanti - len(c)) / quanti, presto / quanti, (len(c) - presto) / quanti

    def test_a_una_persona_si_risponde_presto_tardi_o_mai(self):
        G.sorte = SORTE
        mai, presto, tardi = self.esiti("Anche da me il treno è così.")
        self.assertTrue(.48 < mai < .62 and presto > .1 and tardi > .2, (mai, presto, tardi))
        domanda, nome, apre = self.esiti("Quanto costa il biglietto?"), self.esiti("Teo, anche da me è così."), self.esiti("Ciao a tutti.", primo=True)
        self.assertTrue(nome[0] < apre[0] < domanda[0] < mai, (nome, apre, domanda, mai))
        self.assertGreater(nome[1], domanda[1])

    def test_chi_chiede_di_smettere_ha_sempre_la_sua_risposta(self):
        G.sorte = SORTE
        self.assertEqual(self.esiti("Adesso basta.")[0], 0)
        f = self.filo(esterno=700)
        self.messaggio(f, "luca", "Non è vero niente.", 1)
        m = G.filo_di(f)
        self.assertEqual(G.che_cosa_e(m[-1:], m), "dice")
        G.L.comincia(f, "Teo", "luca", True)
        self.assertEqual(G.che_cosa_e(m[-1:], m), "lite")

    def test_chi_e_chiamato_per_nome_risponde_lui(self):
        for i, nome in enumerate(("Teo", "suor Tecla", "Dalia")):
            f = self.filo(esterno=700 + i, autore="maria", umano=1, testo=f"{nome}, su questo la penso come te.")
            self.assertTrue(G.rispondi(self.riga(f), Finto(), G.filo_di(f)[0]))
            self.assertEqual(G.filo_di(f)[-1]["autore"], nome)

    def test_la_sorte_non_cambia_a_ogni_giro(self):
        G.sorte = SORTE
        f = self.filo(autore="maria", umano=1, testo="Quanto costa?")
        m = G.filo_di(f)
        self.assertEqual({G.sorte(m, m) for _ in range(20)}, {G.sorte(m, m)})

    def test_senza_risposta_il_discorso_va_avanti(self):
        A.imposta("acceso", 1)
        G.sorte = lambda gruppo, m: None
        f = self.filo(testo="Il treno nuovo mi piace.")
        self.messaggio(f, "maria", "Io non lo prendo mai.", 1, 5001, time.time() - 700)
        self.assertEqual(G.da_rispondere(), (None, None))
        self.assertTrue(G.rispondi(self.riga(f), Finto()))
        self.assertTrue(any("I messaggi [2] sono di persone vere" in t for _, _, t in self.chiamate))
        self.assertTrue(any("I messaggi [2] questa volta li lasci lì" in t for _, _, t in self.chiamate))
        self.assertEqual([x["risposto"] for x in G.filo_di(f)], [0, 0, 0])

    def test_una_discussione_aperta_da_una_persona_aspetta_la_sua_risposta(self):
        f = self.filo(autore="maria", umano=1)
        self.assertIsNone(G.filo_vivo())
        self.assertTrue(G.rispondi(self.riga(f), Finto(), G.filo_di(f)[0]))
        self.assertEqual(G.filo_vivo()["id"], f)

    def test_finita_vuol_dire_finita_anche_con_una_persona(self):
        f = self.filo()
        self.messaggio(f, "maria", "Io no.", 1)
        self.finita = True
        self.assertEqual(G.rispondi(self.riga(f), Finto()), 0)
        self.assertIsNone(G.filo_vivo())
        self.messaggio(f, "maria", "Anzi sì.", 1)
        self.assertIsNotNone(G.filo_vivo())

    def test_a_un_messaggio_rimasto_indietro_si_risponde_lo_stesso(self):
        f = self.filo()
        suo = self.messaggio(f, "maria", "Quanto costa il biglietto del treno?", 1, 5001)
        for i in range(20):
            self.messaggio(f, ("Teo", "Dalia")[i % 2], f"Risposta numero {i}.", 0, 6000 + i)
        m, visto = Finto(), {}
        m.rispondi = lambda p, filo, testo, a=None, nome="", altra=None, indirizzi=None: visto.update(a=a, nome=nome) or 77
        self.assertTrue(G.rispondi(self.riga(f), m, next(x for x in G.filo_di(f) if x["id"] == suo)))
        self.assertEqual(visto, {"a": 5001, "nome": "maria"})
