"""Logiktests für den Trainingsdialog mit Mikrofon- und Sprachattrappen."""

import contextlib
from dataclasses import replace
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtCore import QEventLoop, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

import assi_einstellungen as E
import assi_weckwort_frei as Frei
import assi_weckwort_training as T
from assi_feld_weckwort_training import (Trainingsdialog, training_laueft,
                                         trainingssperre)


class MikrofonAttrappe:
    def __init__(self, wert=2500):
        self.wert = wert
        self.stroeme = 0

    @contextlib.contextmanager
    def quelle(self):
        self.stroeme += 1
        yield self

    def read(self, groesse):
        return np.full(groesse, self.wert, dtype=np.int16), False


class StimmeAttrappe(QObject):
    gesprochen = Signal()

    def __init__(self):
        super().__init__()
        self.saetze = []

    def sprich(self, text):
        self.saetze.append(text)
        QTimer.singleShot(0, self.gesprochen.emit)


class TrainingTest(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(self.enterContext(TemporaryDirectory(dir=".")))
        self.datei = self.ordner / "einstellungen.json"
        self.enterContext(patch.object(E, "EINSTELLUNGEN_DATEI", self.datei))
        self.enterContext(patch.object(E, "freies_weckwort_pfad",
                                     side_effect=lambda k: self.ordner / k["modell_pfad"]))
        self.enterContext(patch.object(T, "datenordner", return_value=self.ordner))
        self.training = T.Training()
        self.attrappe = MikrofonAttrappe()
        self.mikrofon = T.Mikrofon(self.attrappe.quelle)
        self.modell = Frei.Modell("Saphira", (0.0,) * Frei.MERKMALE, 0.0)

    def aufnahme(self, sekunden):
        return self.mikrofon.aufnehmen(sekunden, lambda *_: None, lambda: False)

    def daten_sammeln(self, rufe=2):
        self.training.name_setzen("Saphira")
        for _ in range(rufe):
            self.training.ruf_hinzufuegen(self.aufnahme(2))
        self.training.hintergrund_hinzufuegen(self.aufnahme(20))

    def test_schritte_mindestzahl_und_namenwarnung(self):
        t = self.training
        self.assertIs(t.schritt, T.Schritt.NAME)
        with self.assertRaises(ValueError):
            t.name_setzen("  ")
        self.assertEqual(t.name_setzen("Li"), T.WARNUNG)
        self.assertEqual(t.name_setzen(" Saphira "), "")
        self.assertEqual(t.name, "Saphira")
        self.assertIs(t.schritt, T.Schritt.RUFE)
        t.ruf_hinzufuegen(self.aufnahme(2))
        with self.assertRaisesRegex(ValueError, "mindestens zwei"):
            t.modell_berechnen()
        t.ruf_hinzufuegen(self.aufnahme(2))
        self.assertIs(t.schritt, T.Schritt.GEGENBEISPIELE)
        t.hintergrund_hinzufuegen(self.aufnahme(20))
        self.assertIs(t.schritt, T.Schritt.TRAINIEREN)
        with patch.object(Frei, "trainieren", return_value=self.modell) as trainieren:
            t.gelernt(t.modell_berechnen())
        self.assertEqual(len(trainieren.call_args.args[0]), 2)
        self.assertIs(t.schritt, T.Schritt.TESTEN)
        t.ergebnis = T.Testergebnis(9, 0)
        self.assertIs(t.schritt, T.Schritt.ERGEBNIS)
        self.assertIn("sehr gut", t.ergebnis.text())

    def test_nochmal_und_nachtrainieren_ueber_vier_und_erneutes_oeffnen(self):
        self.daten_sammeln(4)
        t = self.training
        self.attrappe.wert = 1800
        neuer_ruf = self.aufnahme(2)
        t.ruf_hinzufuegen(neuer_ruf, 1)
        self.assertEqual(len(t.rufe), 4)
        np.testing.assert_array_equal(t.rufe[1], neuer_ruf)
        t.gelernt(self.modell)
        t.speichern()

        geladen = T.Training()
        self.assertEqual(geladen.modell, self.modell)
        self.assertEqual(len(geladen.rufe), 4)
        self.attrappe.wert = 1000
        geladen.ruf_hinzufuegen(self.aufnahme(2))
        self.assertIsNone(geladen.modell)
        for alt, neu in zip(t.rufe, geladen.rufe[:4]):
            np.testing.assert_array_equal(alt, neu)
        with patch.object(Frei, "trainieren", return_value=self.modell) as trainieren:
            geladen.gelernt(geladen.modell_berechnen())
        self.assertEqual(len(trainieren.call_args.args[0]), 5)
        geladen.speichern()
        self.assertEqual(len(T.Training().rufe), 5)

    def test_modell_kann_mit_fuenf_rufen_neu_berechnet_werden(self):
        self.daten_sammeln(5)
        modell = self.training.modell_berechnen()
        self.assertEqual(modell.wort, "Saphira")
        self.assertTrue(np.isfinite(modell.gewichte).all())

    def test_speichert_schluessel_und_stellt_auf_alexa_zurueck(self):
        E.speichere_einstellungen({"eigene_einstellung": 22})
        t = self.training
        self.daten_sammeln()
        with self.assertRaisesRegex(ValueError, "trainiere"):
            t.speichern()
        t.gelernt(self.modell)
        t.speichern()
        daten = E.lade_einstellungen()
        konfig = daten["weckwort"]
        self.assertEqual(konfig["art"], "frei")
        self.assertEqual(konfig["name"], "Saphira")
        self.assertEqual(Frei.Modell.laden(self.ordner / konfig["modell_pfad"]), self.modell)
        self.assertEqual(daten["eigene_einstellung"], 22)

        t.wort_wechseln()
        self.assertIs(t.schritt, T.Schritt.NAME)
        self.assertEqual(E.weckwort(), "Saphira")
        t.alexa_zurueckstellen()
        self.assertEqual(E.weckwort_konfig()["art"], "fest")
        self.assertEqual(E.weckwort(), "Alexa")
        self.assertEqual(len(T.Training().rufe), 2)

    def test_fehlalarm_nur_fuer_das_aktive_modell_und_einmal_pro_ausloesung(self):
        self.daten_sammeln()
        self.training.gelernt(self.modell)
        self.training.speichern()
        self.attrappe.wert = 3000
        ton = self.aufnahme(2)
        T.ausloesung_merken("anderes.json", ton)
        with self.assertRaisesRegex(ValueError, "dieses Modell"):
            self.training.falschalarm_hinzufuegen()
        T.ausloesung_merken(self.training.konfig["modell_pfad"], ton)
        self.training.falschalarm_hinzufuegen()
        self.assertIsNone(self.training.modell)
        self.assertEqual(self.training.negativ.size, 22 * Frei.RATE)
        np.testing.assert_array_equal(self.training.negativ[-Frei.FENSTER:], ton)
        with self.assertRaisesRegex(ValueError, "schon"):
            self.training.falschalarm_hinzufuegen()
        T.ausloesung_merken(self.training.konfig["modell_pfad"], ton)
        self.training.falschalarm_hinzufuegen()
        self.assertEqual(self.training.negativ.size, 24 * Frei.RATE)

    def test_laufende_erkennung_merkt_audio_fuer_den_falschalarm(self):
        import assi_oww as OWW

        self.daten_sammeln()
        modell = replace(self.modell, bias=10.0)
        self.training.gelernt(modell)
        self.training.speichern()
        konfig = self.training.konfig
        faden = OWW.WeckWort()
        auswahl = OWW.Modellauswahl(OWW.FreieErkennung(modell), modell.wort,
                                   frei=True, modell_pfad=konfig["modell_pfad"])
        strom = Mock()

        def lesen(groesse):
            if strom.read.call_count >= 3:
                faden._laeuft = False
            return self.attrappe.read(groesse)

        strom.read.side_effect = lesen
        with patch.object(faden, "_modell_laden", side_effect=lambda: faden._modell_setzen(auswahl)), \
                patch.object(faden, "_modell_pruefen"), \
                patch.object(OWW.sd, "InputStream", return_value=strom), \
                patch("assi_echo.aktiv", return_value=True):
            faden.run()

        wieder_geoeffnet = T.Training()
        wieder_geoeffnet.falschalarm_hinzufuegen()
        ton = wieder_geoeffnet.negativ[-Frei.FENSTER:]
        self.assertEqual(strom.read.call_count, 2)
        self.assertTrue(np.all(ton[-2 * OWW.BLOCK:] == self.attrappe.wert))
        self.assertTrue(np.all(ton[:-2 * OWW.BLOCK] == 0))

    def test_fehlgeschlagenes_speichern_laesst_vorheriges_modell_intakt(self):
        self.daten_sammeln()
        self.training.gelernt(self.modell)
        self.training.speichern()
        vorher = E.weckwort_konfig()
        self.training.ruf_hinzufuegen(self.aufnahme(2))
        self.training.gelernt(self.modell)
        with patch.object(E, "speichere_einstellungen", side_effect=OSError):
            with self.assertRaises(OSError):
                self.training.speichern()
        self.assertEqual(E.weckwort_konfig(), vorher)
        self.assertEqual(len(list(T.trainingsordner().glob("*/modell.json"))), 1)
        self.assertEqual(len(T.Training().rufe), 2)

    def test_auswertung_verwendet_eingestellte_schwelle_und_entprellung(self):
        rufe = [self.aufnahme(T.TEST_RUF_SEK)] * T.TEST_RUFE
        hintergrund = self.aufnahme(20)
        varianten = [np.zeros((2, Frei.MERKMALE))]
        with patch.object(Frei, "_fensterreihen", return_value=varianten):
            with patch.object(E, "weckwort_schwelle", return_value=0.40):
                self.assertEqual(T.test_auswerten(self.modell, rufe, hintergrund),
                                 T.Testergebnis(10, 1))
            with patch.object(E, "weckwort_schwelle", return_value=0.60):
                self.assertEqual(T.test_auswerten(self.modell, rufe, hintergrund),
                                 T.Testergebnis(0, 0))
        with patch.object(Frei, "_fensterreihen", return_value=[varianten[0][:1]]):
            with patch.object(E, "weckwort_schwelle", return_value=0.40):
                self.assertEqual(T.test_auswerten(self.modell, rufe, hintergrund),
                                 T.Testergebnis(0, 0))

    def test_mikrofon_fortschritt_und_abbruch(self):
        messwerte = []
        ton = self.mikrofon.aufnehmen(2, lambda p, a: messwerte.append((p, a)),
                                       lambda: False)
        self.assertEqual(len(ton), Frei.FENSTER)
        self.assertEqual(messwerte[-1], (8, 1.0))
        self.assertIsNone(self.mikrofon.aufnehmen(20, lambda *_: None, lambda: True))

    def test_mikrofonreservierung_freigeben(self):
        pfad = self.ordner / T.SPERRENDATEI
        self.assertFalse(training_laueft(pfad))
        sperre = trainingssperre(pfad)
        self.assertTrue(sperre.tryLock(0))
        try:
            self.assertTrue(training_laueft(pfad))
        finally:
            sperre.unlock()
        self.assertFalse(training_laueft(pfad))

    def test_dialog_knopfablauf_mit_mikrofon_und_stimme(self):
        self.app = QApplication.instance() or QApplication([])
        stimme = StimmeAttrappe()
        dialog = Trainingsdialog(training=self.training, mikrofon=self.mikrofon,
                                 stimme=stimme)

        def warten(bedingung):
            if bedingung():
                return
            schleife = QEventLoop()
            pruefung = QTimer()
            pruefung.timeout.connect(lambda: schleife.quit() if bedingung() else None)
            grenze = QTimer()
            grenze.setSingleShot(True)
            grenze.timeout.connect(schleife.quit)
            pruefung.start(5)
            grenze.start(10000)
            schleife.exec()
            self.assertTrue(bedingung(), f"Dialog wartet bei: {dialog.status.text()}")

        timer = self.enterContext(patch("assi_ton.DIENST.leerlauf", return_value=True))
        ton = self.enterContext(patch("assi_ton.DIENST.beep"))
        self.enterContext(patch.object(Frei, "trainieren", return_value=self.modell))
        self.enterContext(patch.object(T, "test_auswerten", return_value=T.Testergebnis(9, 0)))
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        warten(lambda: bool(stimme.saetze) and dialog.name_ok.isEnabled())
        dialog.name.setText("Saphira")
        dialog.name_ok.click()
        warten(dialog.ruf.isEnabled)
        dialog.ruf.click()
        warten(lambda: len(self.training.rufe) == 1 and dialog.ruf.isEnabled())
        self.assertFalse(dialog.trainieren.isEnabled())
        dialog.ruf.click()
        warten(dialog.hintergrund.isEnabled)
        dialog.hintergrund.click()
        warten(dialog.trainieren.isEnabled)
        dialog.trainieren.click()
        warten(dialog.testen.isEnabled)
        dialog.testen.click()
        warten(dialog.uebernehmen.isEnabled)
        self.assertIn("Erkannt 9 von 10", dialog.ergebnis.text())
        dialog.uebernehmen.click()
        warten(lambda: E.weckwort() == "Saphira" and dialog.alexa.isEnabled())
        self.assertTrue(any("Mein neues Weckwort ist Saphira" in s for s in stimme.saetze))
        dialog.alexa.click()
        warten(lambda: E.weckwort() == "Alexa" and not dialog._beschaeftigt())
        dialog.reject()
        self.assertEqual(self.attrappe.stroeme, 14)
        self.assertEqual(ton.call_count, 14)
        self.assertEqual(timer.call_count, 14)


if __name__ == "__main__":
    unittest.main()
