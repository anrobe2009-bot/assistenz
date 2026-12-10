"""Unicode im Wortlaut bis zur Spracherzeugung, ohne Netz oder Audio."""

import datetime
import unittest
from unittest import mock
import sys

from PySide6.QtWidgets import QApplication, QPushButton

sys.modules.setdefault("sounddevice", mock.Mock())

import assi_anruf as ANRUF
import assi_feld_telefonbuch as TELEFONBUCH
import assi_gedaechtnis as GEDAECHTNIS
import assi_kalender as KALENDER
import assi_stimme as STIMME


class SprachausgabeUmlauteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.stimme = STIMME.Stimme()
        for attr, ersatz in (
            ("DIENST", mock.Mock(**{"abgebrochen.return_value": False})),
            ("_dateiname", mock.Mock(return_value="/dev/null/kein-audio")),
            ("_online_gesperrt", mock.Mock(return_value=False)),
            ("_erzeugen", mock.Mock(return_value=True)),
            ("log", mock.Mock()),
        ):
            patch = mock.patch.object(STIMME, attr, ersatz)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(STIMME._Sprecher, "start", STIMME._Sprecher.run)
        patch.start()
        self.addCleanup(patch.stop)

    def erzeugt(self):
        return [aufruf.args[0] for aufruf in STIMME._erzeugen.call_args_list]

    def test_zentrale_umlaute_kommen_bei_der_stimme_an(self):
        self.stimme.sprich(
            "Loeschen Aendern Bestaetigen: ueber fuer gruen, Strasse.")
        self.assertEqual(self.erzeugt(), [
            "Löschen Ändern Bestätigen: über für grün, Straße."])

    def test_zentrale_umlaute_nur_als_ganze_woerter(self):
        satz = "timer_loeschen loeschenknopf uebergruen Strassenname"
        self.stimme.sprich(satz)
        self.assertEqual(self.erzeugt(), [satz])

    def test_vorab_erzeugen_nutzt_dieselben_umlaute(self):
        with mock.patch.object(STIMME.os.path, "exists", return_value=True):
            STIMME.vorab_erzeugen(["Wirklich loeschen?"])
        STIMME._dateiname.assert_called_once_with(
            "Wirklich löschen?", STIMME.STIMME, mock.ANY)

    def test_kalender_spricht_uebermorgen_auch_im_quelltext(self):
        wann = datetime.datetime.now() + datetime.timedelta(days=2)
        satz = KALENDER._tagwort(wann)
        self.assertEqual(satz, "übermorgen")
        self.stimme.sprich(satz)
        self.assertEqual(self.erzeugt(), ["übermorgen"])

    def test_gedaechtnisbericht_spricht_ueber_auch_im_quelltext(self):
        with mock.patch.object(GEDAECHTNIS, "_laden", return_value=[]):
            satz = GEDAECHTNIS.bericht()
        self.assertEqual(satz, "Ich habe noch nichts über dich gespeichert.")
        self.stimme.sprich(satz)
        self.assertEqual(self.erzeugt(), [satz])

    def test_loeschen_und_name_in_der_telefonbuchausgabe(self):
        name = "Änne Müller-Groß"
        kontakt = {"name": name, "nummern": []}
        with mock.patch.object(TELEFONBUCH.BUCH, "alle", return_value=[kontakt]):
            feld = TELEFONBUCH.FeldTelefonbuch("#b8302c")
        self.addCleanup(feld.deleteLater)
        feld.sagen.connect(self.stimme.sprich)
        knoepfe = feld.findChildren(QPushButton)
        next(k for k in knoepfe if k.text() == name + ", 0 Nummern").click()
        next(k for k in knoepfe if k.text() == "Löschen").click()
        self.assertEqual(self.erzeugt(), [
            f"{name}, keine Nummer hinterlegt.",
            f"Wirklich löschen? {name}, keine Nummer hinterlegt.",
        ])

    def test_kalenderansage_mit_unicode(self):
        self.stimme.sprich(KALENDER.satz([], "die Größe der Straße"))
        self.assertEqual(self.erzeugt(), [
            "Für die Größe der Straße steht nichts im Kalender.",
        ])

    def test_anrufdialog_spricht_original_bei_mehrfachtreffer(self):
        dialog = ANRUF.AnrufDialog(
            bereit=lambda: True, eigene=lambda: set(), rollen=lambda: {},
            eintraege=lambda: [{"name": "Jörg Groß"}, {"name": "Joerg Gross"}],
        )
        with mock.patch.object(ANRUF, "lade_bezeichnungen", return_value={}):
            antwort = dialog.starten("Bitte ruf Jörg Groß auf dem Handy an")
        self.stimme.sprich(antwort.sprich)
        self.assertEqual(self.erzeugt(), [
            "Jörg Groß gibt es mehrfach. Das ist mir zu unklar.",
        ])
        self.assertIsNone(antwort.waehlen)

    def test_anrufdialog_spricht_erkannte_bezeichnung_mit_umlaut(self):
        dialog = ANRUF.AnrufDialog(
            bereit=lambda: True, eigene=lambda: set(), rollen=lambda: {},
            eintraege=lambda: [],
        )
        with mock.patch.object(ANRUF, "lade_bezeichnungen", return_value={}):
            antwort = dialog.starten("Ruf meine Ärztin an")
        self.stimme.sprich(antwort.sprich)
        self.assertEqual(self.erzeugt(), ["Ärztin kenne ich nicht. Wer ist das?"])
        self.assertIsNone(antwort.waehlen)
