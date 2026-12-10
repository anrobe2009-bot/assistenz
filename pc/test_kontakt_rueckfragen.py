"""Kontaktanlegen am PC mit ausgeschaltetem Nachfrage-Schalter."""

import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import QApplication, QLabel, QWidget

import assi
import assi_absicht as ABSICHT
import assi_einstellungen as E
import assi_feld_name as NAME
import assi_fuehrer as F
import assi_kontakte  # Meldet die Kontaktwerkzeuge an.
import assi_ohr as O


class KontaktRueckfragenTest(unittest.TestCase):
    def setUp(self):
        self.host = types.SimpleNamespace(
            _zustand="spricht", _hatte_gespraech=True, _messschritt=None,
            _denker=None, _vorleser=None, _aufnahme=None, _audioquelle="pc",
            _verlauf=[], _alarm_dialog=types.SimpleNamespace(offen=False),
            _nachlauf=mock.Mock(), _welle=mock.Mock(), uhr=mock.Mock(),
            stimme=mock.Mock(zuletzt_gesagt=[]), lbl_antwort=mock.Mock(),
            _timer_verankern=mock.Mock(), _lauschen_starten=mock.Mock(),
            _lauschen_stoppen=mock.Mock(), _zwischenruf_stoppen=mock.Mock(),
            _klingt_nach_nachhall=mock.Mock(return_value=False),
            _gespraech_satz=mock.Mock(return_value=False),
            _ist_wortfetzen=mock.Mock(return_value=True),
            _fuehrer_starten=mock.Mock(), _stoerung=mock.Mock())
        self.host.zustand = lambda wert: setattr(self.host, "_zustand", wert)
        for name in ("_ohne_alexa_erlaubt", "_rueckfrage_offen",
                     "_nach_dem_sprechen", "_aufnehmen", "_verstanden",
                     "_geantwortet", "_nichts_gehoert", "_nachfrage_sekunden"):
            setattr(self.host, name, types.MethodType(getattr(assi.Lisa, name),
                                                       self.host))
        for patch in (
            mock.patch.object(E, "nachfrage_ohne_weckwort", return_value=False),
            mock.patch.object(E, "nachfrage_sekunden", return_value=0),
            mock.patch.object(assi, "melde"),
            mock.patch.object(assi, "log"),
            mock.patch.object(assi.Lisa, "_anruf_sprachbefehl", return_value=False),
            mock.patch.object(assi.QTimer, "singleShot",
                              side_effect=lambda ms, funktion: funktion()),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_name_nummer_und_bestaetigung_ohne_alexa(self):
        for schritt, frage, antwort in (
            ("name", "Wie heißt der Kontakt?", "Anna"),
            ("nummer", "Welche Nummer soll ich eintragen?", "030 123456"),
            ("bestaetigung", "Soll ich Anna so speichern?", "Ja"),
        ):
            with self.subTest(schritt=schritt):
                ruf = {"name": "kontakt_rueckfrage", "kennung": "frage",
                       "eingabe": {"schritt": schritt, "frage": frage}}
                faden = F.Fuehrer("Lege einen Kontakt an", fachbereich="telefon")
                gesagt = []
                faden.antwort.connect(gesagt.append)
                with mock.patch.object(F.DENKER, "frage",
                                       return_value={"rufe": [ruf]}) as modell:
                    faden.run()
                modell.assert_called_once()
                self.assertIn("kontakt_rueckfrage",
                              [w["name"] for w in modell.call_args.kwargs["werkzeuge"]])
                self.assertEqual(gesagt, [frage])
                self.host._geantwortet(faden.text, gesagt[0], faden.kontakt_rueckfrage)

                with mock.patch.object(assi, "Aufnahme") as aufnahme:
                    self.host._nach_dem_sprechen()
                self.assertEqual(self.host._zustand, "offen")
                self.assertEqual(aufnahme.call_args.kwargs["geduld_sek"], 20.0)
                self.assertTrue(aufnahme.call_args.kwargs["volle_geduld"])
                self.host._fuehrer_starten.reset_mock()
                self.host._verstanden(antwort)
                if schritt == "name":
                    self.assertTrue(aufnahme.call_args.kwargs["freier_name"])
                    self.host.stimme.sprich.assert_called_with(
                        "Ich habe Anna verstanden. Welche Nummer soll ich eintragen?")
                    self.host._fuehrer_starten.assert_not_called()
                    self.assertEqual(self.host._kontakt_rueckfrage, "nummer")
                else:
                    self.host._fuehrer_starten.assert_called_once_with(
                        antwort, kontaktantwort=schritt)
                    self.assertIsNone(self.host._kontakt_rueckfrage)
                self.host._ist_wortfetzen.assert_not_called()
        self.host._lauschen_starten.assert_not_called()

    def test_alarm_rueckfrage_wartet_weiter_auf_alexa(self):
        self.host._alarm_dialog.offen = True
        self.host._geantwortet("Alarm einrichten", "Um welche Uhrzeit?")
        with mock.patch.object(assi, "Aufnahme") as aufnahme:
            self.host._nach_dem_sprechen()
        aufnahme.assert_not_called()
        self.host._lauschen_starten.assert_called_once()

    def test_neuer_kontakt_am_pc_wird_lokal_gespeichert(self):
        satz = "Ähm, ich möchte einen neuen Kontakt anlegen"
        self.assertEqual(ABSICHT.fachbereich_erkennen(satz), "telefon")
        for name in ("_bearbeiten", "_fuehrer_starten"):
            setattr(self.host, name, types.MethodType(getattr(assi.Lisa, name),
                                                       self.host))
        self.host._im_nachlauf = False
        self.host._alarm_bearbeiten = mock.Mock(return_value=False)
        self.host._notruf_erkannt = mock.Mock(return_value=None)
        self.host._wetterschaubild = mock.Mock()
        self.host._letzte_war_wetter = False
        self.host._aufraeumen = mock.Mock()
        self.host._verstanden_satz = mock.Mock(return_value="")
        app = QApplication.instance() or QApplication([])
        fenster = QWidget()
        self.host.lbl_kontakt = QLabel(fenster)
        self.host.lbl_kontakt.hide()
        fenster.show()
        self.addCleanup(fenster.close)

        with (tempfile.TemporaryDirectory() as ordner,
              mock.patch.object(assi, "Aufnahme") as aufnahme,
              mock.patch.object(assi, "Fuehrer") as modell):
            datei = Path(ordner) / "kontakte.json"
            with mock.patch.object(assi_kontakte, "DATEI", datei):
                self.host._verstanden(satz)
                self.host.stimme.sprich.assert_called_once_with(
                    "Alles klar, wie ist der Name?")
                aufnahme.assert_not_called()
                self.host._nach_dem_sprechen()
                aufnahme.return_value.start.assert_called_once()
                self.assertTrue(aufnahme.call_args.kwargs["freier_name"])
                self.assertTrue(aufnahme.call_args.kwargs["kontaktfrage"])
                self.assertEqual(aufnahme.call_args.kwargs["geduld_sek"], 20.0)
                self.assertEqual(self.host._aufnahme, aufnahme.return_value)

                self.host._verstanden("Schrank")
                self.assertTrue(self.host.lbl_kontakt.isVisible())
                self.assertEqual(self.host.lbl_kontakt.text(), "Name: Schrank")
                self.host._nach_dem_sprechen()
                self.assertTrue(self.host.lbl_kontakt.isVisible())
                self.assertEqual(self.host.lbl_kontakt.text(), "Name: Schrank")
                self.host._welle.setze.assert_called_with("hoert")
                self.assertEqual(aufnahme.return_value.start.call_count, 2)
                self.assertTrue(aufnahme.call_args.kwargs["volle_geduld"])
                self.assertTrue(aufnahme.call_args.kwargs["kontaktfrage"])
                self.assertEqual(aufnahme.call_args.kwargs["geduld_sek"], 20.0)
                assi.melde.reset_mock()
                self.host._verstanden("030 123456")
                self.host._nach_dem_sprechen()
                erwartet = "Name: Schrank\nNummer: 0 3 0   1 2 3   4 5 6"
                self.assertTrue(self.host.lbl_kontakt.isVisible())
                self.assertEqual(self.host.lbl_kontakt.text(), erwartet)
                zugang = QAccessible.queryAccessibleInterface(self.host.lbl_kontakt)
                self.assertEqual(zugang.text(QAccessible.Text.Name), erwartet)
                assi.melde.assert_any_call(self.host.lbl_kontakt, erwartet)
                self.assertNotIn(mock.call(self.host.lbl_antwort, "030 123456"),
                                 assi.melde.call_args_list)
                self.assertEqual(aufnahme.return_value.start.call_count, 2)
                self.assertEqual([(k["name"], k["telefon"]) for k in assi_kontakte.alle()],
                                 [("Schrank", "030123456")])
            modell.assert_not_called()
        self.assertEqual(self.host.stimme.sprich.call_args_list, [
            mock.call("Alles klar, wie ist der Name?"),
            mock.call("Und die Nummer?"),
            mock.call("Ich habe Schrank gespeichert. "
                      "Die Nummer lautet: null drei null, "
                      "eins zwei drei, vier fünf sechs."),
        ])
        self.host._lauschen_starten.assert_called_once()

    def test_anlegewunsch_mit_fuelllauten_und_verschiedenen_verben(self):
        for satz in ("Kontakt anlegen", "Neuen Kontakt", "Kontakt eintragen",
                     "Kontakt, ähm, speichern", "Lege bitte einen Kontakt an"):
            with self.subTest(satz=satz):
                self.assertTrue(assi_kontakte.ist_anlegewunsch(satz))
        for satz in ("Kontakte zeigen", "Kontakt anrufen", "Keinen Kontakt speichern"):
            with self.subTest(satz=satz):
                self.assertFalse(assi_kontakte.ist_anlegewunsch(satz))

    def test_freie_frage_und_eingabeaufforderung_oeffnen_das_mikrofon(self):
        for antwort in ("Kontakt anlegen, klar. Wie heißt die Person? ",
                        "Bitte nenne mir den Namen."):
            with self.subTest(antwort=antwort):
                self.host._geantwortet("Auftrag", antwort)
                with mock.patch.object(assi, "Aufnahme") as aufnahme:
                    self.host._nach_dem_sprechen()
                aufnahme.return_value.start.assert_called_once()
                self.assertEqual(aufnahme.call_args.kwargs["geduld_sek"], 20.0)
                self.assertTrue(aufnahme.call_args.kwargs["kurz"])
                self.host._bearbeiten = mock.Mock()
                self.host._letzter_satz = ("", 0)
                self.host._verstanden_satz = mock.Mock(return_value="")
                self.host._verstanden("Schrank")
                self.host._bearbeiten.assert_called_once_with("Schrank")
        self.host._ist_wortfetzen.assert_not_called()

    def test_stille_beendet_die_nummernfrage(self):
        self.host._geantwortet("Kontakt anlegen", "Welche Nummer?",
                                kontakt_rueckfrage="nummer")
        self.host._im_nachlauf = True
        self.host._nachfrage_ton_an = lambda: False
        self.host._nichts_gehoert()
        self.assertIsNone(self.host._kontakt_rueckfrage)
        self.host._lauschen_starten.assert_called_once()
        self.host._fuehrer_starten.assert_not_called()

    def test_freie_namen_auch_nach_zwei_nachfragen(self):
        self.host.stimme.zuletzt_gesagt = ["Wie ist der Name?"]
        self.host._echo_moeglich = mock.Mock(return_value=True)
        for name, nachfragen in (("Schrank", 0), ("Koffer", 2),
                                 ("Stopp Technik", 2), ("NICHT_GEMEINT", 0)):
            with self.subTest(name=name):
                self.host.stimme.sprich.reset_mock()
                self.host._verlauf_vom_fuehrer = True
                self.host._geantwortet("Kontakt anlegen", "Wie ist der Name?",
                                        kontakt_rueckfrage="name")
                # Auch ein identischer, unmittelbar vorheriger Satz gilt.
                self.host._letzter_satz = (
                    (name, assi.time.time()) if name == "Koffer" else ("", 0))
                with (mock.patch.object(assi, "Aufnahme") as aufnahme,
                      mock.patch.object(assi.NEWS, "ist_echo", return_value=True) as echo):
                    aufnahme.return_value.isRunning.return_value = False
                    for _ in range(nachfragen):
                        self.host._nach_dem_sprechen()
                        self.host._nichts_gehoert()
                    self.host._nach_dem_sprechen()
                    self.assertTrue(aufnahme.call_args.kwargs["freier_name"])
                    if name == "Koffer":
                        vorher = aufnahme.call_count
                        self.host._nichts_gehoert()
                        self.assertEqual(aufnahme.call_count, vorher + 1)
                    self.host._verstanden(name)
                    echo.assert_not_called()
                    self.host._nach_dem_sprechen()
                    self.assertFalse(aufnahme.call_args.kwargs.get("freier_name", False))
                    self.host._aufnahme = None
                self.assertEqual(
                    self.host.stimme.sprich.call_args_list,
                    [mock.call("Wie ist der Name?")] * (1 + nachfragen)
                    + [mock.call(f"Ich habe {name} verstanden. Welche Nummer soll ich eintragen?")])
                self.assertEqual(self.host._kontakt_rueckfrage, "nummer")
                self.assertEqual(self.host._verlauf[-2]["text"], name)
        self.host._klingt_nach_nachhall.assert_not_called()
        self.host._gespraech_satz.assert_not_called()
        self.host._fuehrer_starten.assert_not_called()
        self.host._lauschen_starten.assert_not_called()

    def test_ausdruecklicher_abbruch(self):
        for wort in ("Abbrechen", "Stopp!", "Vergiss es."):
            with self.subTest(wort=wort):
                self.host._geantwortet("Kontakt anlegen", "Wie ist der Name?",
                                        kontakt_rueckfrage="name")
                self.host.stimme.sprich.reset_mock()
                self.host._im_nachlauf = True
                self.host._verstanden(wort)
                self.host._lauschen_starten.assert_called_once()
                self.host._lauschen_starten.reset_mock()
                self.host.stimme.sprich.assert_not_called()


class AufnahmeGeduldTest(unittest.TestCase):
    def aufnahme(self, geduld, volle_geduld, sprachbeginn=None, *,
                 freier_name=False, sprachphasen=(), text="Anna",
                 kontaktfrage=False):
        sekunden = 0.0
        rueckruf = None

        def stream(**optionen):
            nonlocal rueckruf
            rueckruf = optionen["callback"]
            return mock.Mock(), None

        def schlafen(dauer):
            nonlocal sekunden
            sekunden += dauer
            pegel = 0.4 if any(von <= sekunden < bis
                               for von, bis in sprachphasen) else 0.0
            daten = np.full((round(O.SAMPLERATE * dauer), 1), pegel,
                            dtype=np.float32)
            rueckruf(daten, len(daten), None, None)

        uhr = types.SimpleNamespace(time=lambda: sekunden, sleep=schlafen)
        if sprachbeginn is not None:
            sprachphasen = [(sprachbeginn, sprachbeginn + 0.6)]
        aufnahme = O.Aufnahme(geduld_sek=geduld, volle_geduld=volle_geduld,
                              freier_name=freier_name, kontaktfrage=kontaktfrage,
                              kurz=kontaktfrage)
        antworten, leer = [], []
        aufnahme.fertig.connect(antworten.append)
        aufnahme.leer.connect(lambda: leer.append(True))
        with (mock.patch.object(O, "time", uhr),
              mock.patch.object(O, "_stream_mit_wiederholung", side_effect=stream),
              mock.patch.object(O, "_geraet", return_value=None),
              mock.patch.object(O, "_quittungston"),
              mock.patch.object(O, "log"),
              mock.patch.object(O.WHISPER, "erkennen", return_value=text)):
            aufnahme.run()
        return sekunden, antworten, leer

    def test_name_sofort_und_mit_sprachpause(self):
        dauer, antworten, leer = self.aufnahme(
            20, True, freier_name=True,
            sprachphasen=[(0.0, 0.25), (1.3, 1.6)], text="Schrank")
        self.assertEqual(antworten, ["Schrank"])
        self.assertEqual(leer, [])
        self.assertGreaterEqual(dauer, 3.0)
        self.assertLess(dauer, 3.3)

    def test_name_kurz_vor_ablauf_des_hoerfensters(self):
        dauer, antworten, leer = self.aufnahme(
            20, True, 19.8, freier_name=True, text="Koffer")
        self.assertEqual(antworten, ["Koffer"])
        self.assertEqual(leer, [])
        self.assertGreater(dauer, 21.5)

    def test_spaeter_satz_hat_normales_satzende(self):
        for geduld in (20, 30):
            with self.subTest(geduld=geduld):
                sprachbeginn = geduld - 0.2
                dauer, antworten, leer = self.aufnahme(geduld, True, sprachbeginn)
                self.assertEqual(antworten, ["Anna"])
                self.assertEqual(leer, [])
                self.assertGreater(dauer, geduld)
                self.assertLess(dauer, geduld + 2.0)

    def test_stille_wird_erst_nach_der_vollen_geduld_gemeldet(self):
        for volle_geduld, erwartet in ((True, 20.0), (False, 4.0)):
            with self.subTest(volle_geduld=volle_geduld):
                dauer, antworten, leer = self.aufnahme(20, volle_geduld)
                self.assertEqual(antworten, [])
                self.assertEqual(leer, [True])
                self.assertGreaterEqual(dauer, erwartet)
                self.assertLess(dauer, erwartet + 0.2)

    def test_kurze_pegelspitze_beendet_warten_auf_name_oder_nummer_nicht(self):
        for namensfrage, text in ((True, "Anna"), (False, "030 123456")):
            for sprachbeginn in (None, 19.8, 19.95):
                with self.subTest(namensfrage=namensfrage, sprachbeginn=sprachbeginn):
                    phasen = [(1.95, 2.04)]
                    antwortet = sprachbeginn is not None
                    if antwortet:
                        phasen.append((sprachbeginn, sprachbeginn + 0.6))
                    dauer, antworten, leer = self.aufnahme(
                        20, True, freier_name=namensfrage,
                        sprachphasen=phasen, text=text, kontaktfrage=True)
                    self.assertGreaterEqual(dauer, 20)
                    self.assertLess(dauer, 22.2)
                    self.assertEqual(antworten, [text] if antwortet else [])
                    self.assertEqual(leer, [] if antwortet else [True])


class NachfragestufenTest(unittest.TestCase):
    def test_standard_und_stufen(self):
        self.assertEqual(E.VORGABE["rueckmeldung"]["nachfrage_sekunden"], 20)
        self.assertEqual(E.nachfrage_sekunden({}), 20)
        self.assertEqual(E.nachfrage_sekunden({"nachfrage_sekunden": "x"}), 20)
        self.assertEqual([wert for wert, _ in NAME.NACHFRAGE_STUFEN],
                         [0, 3, 5, 8, 12, 20, 30])
        for wert, _ in NAME.NACHFRAGE_STUFEN:
            self.assertEqual(E.nachfrage_sekunden({"nachfrage_sekunden": wert}),
                             wert)
