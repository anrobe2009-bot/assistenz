"""Tests: zentrale Ansage (NVDA da / nicht da / Fehler, kein Doppel),
zweiter Start, Schluessel- und Mikrofonsatz."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import assi_ansage as A

_APP = QApplication.instance() or QApplication([])


class FalscheStimme:
    def __init__(self, wirft=False):
        self.gesagt = []
        self.wirft = wirft
        self.gewartet = 0

    def sprich(self, text, **kw):
        if self.wirft:
            raise RuntimeError("Lautsprecher weg")
        self.gesagt.append(text)

    def abbrechen(self):
        self.gesagt.append("<abbruch>")

    def warten(self, ms=0):
        self.gewartet += 1


class FalscheNvda:
    def __init__(self, laeuft=True, nimmt=True):
        self._laeuft, self._nimmt = laeuft, nimmt
        self.gesprochen = []
        self.abgebrochen = 0

    def laeuft(self):
        return self._laeuft

    def sprechen(self, text):
        self.gesprochen.append(text)
        return self._nimmt

    def abbrechen(self):
        self.abgebrochen += 1


class Basis(unittest.TestCase):
    def setUp(self):
        self.meldungen, self.fehler = [], []
        b = A.bruecke()
        b.neu.connect(self.meldungen.append)
        b.fehler.connect(self.fehler.append)
        self.addCleanup(b.neu.disconnect, self.meldungen.append)
        self.addCleanup(b.fehler.disconnect, self.fehler.append)

    def windows(self, nvda):
        for p in (mock.patch.object(A, "_windows", return_value=True),
                  mock.patch.object(A, "NVDA", nvda),
                  mock.patch.object(A, "_fertig_melden")):
            p.start()
            self.addCleanup(p.stop)


class Ablauf(Basis):
    def test_linux_nur_eigene_stimme(self):
        nvda = FalscheNvda()
        stimme = FalscheStimme()
        with mock.patch.object(A, "_windows", return_value=False), \
                mock.patch.object(A, "NVDA", nvda):
            weg = A.sage("Hallo", stimme)
        self.assertEqual(weg, "eigene")
        self.assertEqual(stimme.gesagt, ["Hallo"])
        self.assertEqual(nvda.gesprochen, [])

    def test_nvda_da_eigene_stimme_schweigt(self):
        nvda = FalscheNvda()
        self.windows(nvda)
        stimme = FalscheStimme()
        weg = A.sage("Gespeichert.", stimme)
        self.assertEqual(weg, "nvda")
        self.assertEqual(nvda.gesprochen, ["Gespeichert."])
        self.assertEqual(stimme.gesagt, [])      # kein Doppel

    def test_nvda_nicht_da_rueckfall(self):
        nvda = FalscheNvda(laeuft=False)
        self.windows(nvda)
        stimme = FalscheStimme()
        self.assertEqual(A.sage("Hallo", stimme), "eigene")
        self.assertEqual(stimme.gesagt, ["Hallo"])
        self.assertEqual(nvda.gesprochen, [])

    def test_nvda_lehnt_ab_rueckfall_ohne_doppel(self):
        nvda = FalscheNvda(nimmt=False)
        self.windows(nvda)
        stimme = FalscheStimme()
        self.assertEqual(A.sage("Hallo", stimme), "eigene")
        self.assertEqual(stimme.gesagt, ["Hallo"])

    def test_dll_fehlt_leiser_rueckfall(self):
        neu = A._Nvda()
        with mock.patch.object(A, "_windows", return_value=True), \
                mock.patch.object(A._Nvda, "kandidaten", return_value=[]):
            self.assertFalse(neu.laeuft())
            self.assertFalse(neu.sprechen("x"))
            neu.abbrechen()          # wirft nicht

    def test_dll_wirft_beim_sprechen(self):
        neu = A._Nvda()
        dll = mock.Mock()
        dll.nvdaController_testIfRunning.return_value = 0
        dll.nvdaController_speakText.side_effect = OSError("kaputt")
        neu._dll, neu._versucht = dll, True
        self.assertTrue(neu.laeuft())
        self.assertFalse(neu.sprechen("x"))

    def test_dll_nicht_laufendes_nvda(self):
        neu = A._Nvda()
        dll = mock.Mock()
        dll.nvdaController_testIfRunning.return_value = 1722
        neu._dll, neu._versucht = dll, True
        self.assertFalse(neu.laeuft())

    def test_dll_suche_nur_neben_exe_programm_und_pfad(self):
        with mock.patch.dict(os.environ, {"PATH": "/pfad/a"}):
            liste = A._Nvda.kandidaten()
        namen = {os.path.basename(p) for p in liste}
        self.assertEqual(namen, set(A.DLL_NAMEN))
        self.assertTrue(any(p.startswith("/pfad/a") for p in liste))

    def test_stimme_faellt_aus_fehler_im_status_und_log(self):
        stimme = FalscheStimme(wirft=True)
        with mock.patch.object(A, "_windows", return_value=False), \
                self.assertLogs("assistenz.ansage", "ERROR"):
            weg = A.sage("Hallo", stimme)
        self.assertEqual(weg, "fehler")
        self.assertEqual(len(self.fehler), 1)
        self.assertIn("ausgefallen", self.fehler[0])

    def test_ohne_stimme_ist_ein_fehler(self):
        with mock.patch.object(A, "_windows", return_value=False), \
                self.assertLogs("assistenz.ansage", "ERROR"):
            self.assertEqual(A.sage("Hallo", None), "fehler")
        self.assertTrue(self.fehler)

    def test_jede_ansage_wird_geloggt_und_gemeldet(self):
        stimme = FalscheStimme()
        with mock.patch.object(A, "_windows", return_value=False), \
                self.assertLogs("assistenz.ansage", "INFO") as log:
            A.sage("Ein Satz", stimme)
        self.assertTrue(any("Ein Satz" in z for z in log.output))
        self.assertEqual(self.meldungen, ["Ein Satz"])

    def test_vertraulich_nicht_im_log_und_nicht_im_status(self):
        stimme = FalscheStimme()
        with mock.patch.object(A, "_windows", return_value=False), \
                self.assertLogs("assistenz.ansage", "INFO") as log:
            A.sage("Geheim 1234", stimme, vertraulich=True)
        self.assertFalse(any("1234" in z for z in log.output))
        self.assertEqual(self.meldungen, [])

    def test_leerer_text(self):
        stimme = FalscheStimme()
        self.assertEqual(A.sage("  ", stimme), "leer")
        self.assertEqual(stimme.gesagt, [])

    def test_abbrechen_geht_an_beide(self):
        nvda = FalscheNvda()
        self.windows(nvda)
        stimme = FalscheStimme()
        A.abbrechen(stimme)
        self.assertEqual(nvda.abgebrochen, 1)
        self.assertEqual(stimme.gesagt, ["<abbruch>"])

    def test_nvda_meldet_fertig_damit_der_ablauf_weitergeht(self):
        nvda = FalscheNvda()
        for p in (mock.patch.object(A, "_windows", return_value=True),
                  mock.patch.object(A, "NVDA", nvda)):
            p.start()
            self.addCleanup(p.stop)
        stimme = FalscheStimme()
        with mock.patch.object(A.QCoreApplication, "instance",
                               return_value=None):
            A.sage("Hallo", stimme)
        self.assertEqual(stimme.gesagt, [""])   # Fertigmeldung, kein Ton


class Startsaetze(Basis):
    def test_zweiter_start_ist_hoerbar(self):
        stimme = FalscheStimme()
        with mock.patch.object(A, "_windows", return_value=False):
            satz = A.zweiter_start_ansagen(stimme)
        self.assertEqual(satz, "Die Assistenz läuft schon.")
        self.assertEqual(stimme.gesagt, ["Die Assistenz läuft schon."])
        self.assertEqual(stimme.gewartet, 1)     # wartet auf das Ende

    def test_zweiter_start_mit_nvda(self):
        nvda = FalscheNvda()
        self.windows(nvda)
        with mock.patch("time.sleep") as schlaf:
            A.zweiter_start_ansagen(FalscheStimme())
        self.assertEqual(nvda.gesprochen, ["Die Assistenz läuft schon."])
        schlaf.assert_called_once()

    def test_zweiter_start_stimme_kaputt_wirft_nicht(self):
        with mock.patch.object(A, "_windows", return_value=False), \
                self.assertLogs("assistenz.ansage", "ERROR"):
            A.zweiter_start_ansagen(FalscheStimme(wirft=True))
        self.assertTrue(self.fehler)

    def test_kein_schluessel_nennt_den_ort(self):
        import assi_denker
        with mock.patch.object(assi_denker, "anbieter_mit_schluessel",
                               return_value=[]):
            satz = A.schluessel_hinweis()
        self.assertIn("Einstellungen", satz)
        self.assertIn("Anbieter", satz)

    def test_mit_schluessel_kein_satz(self):
        import assi_denker
        with mock.patch.object(assi_denker, "anbieter_mit_schluessel",
                               return_value=[{"name": "x"}]):
            self.assertIsNone(A.schluessel_hinweis())

    def test_kein_mikrofon_nie_leer(self):
        self.assertIn("Mikrofon", A.mikrofon_hinweis(""))
        self.assertIn("Mikrofon", A.mikrofon_hinweis(None))
        self.assertEqual(A.mikrofon_hinweis("Ist abgesteckt."),
                         "Ist abgesteckt.")


if __name__ == "__main__":
    unittest.main()
