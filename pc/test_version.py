"""Versionsfrage und anklickbaren Tray-Eintrag ohne Ton testen."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtWidgets import QApplication

from assi import Lisa
from assi_einstellungsbild import Einstellungsflaeche
from assi_tray import Symbol
from assi_version import ANSAGE, SCHILD, ist_versionsfrage, version_sprechen


class VersionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        import testhilfe
        testhilfe.isoliere(self)

    def test_sprachbefehle_gehen_direkt_an_die_stimme(self):
        lisa = SimpleNamespace(
            _alarm_bearbeiten=Mock(return_value=False),
            _notruf_erkannt=Mock(return_value=None),
            stimme=SimpleNamespace(sprich=Mock()),
        )
        lisa._version_ansagen = lambda: Lisa._version_ansagen(lisa)
        lisa._seite_sagt = lambda text: Lisa._seite_sagt(lisa, text)
        for satz in (
            "Welche Version?", "Versionsnummer", "welche Versionsnummer hast du",
            "Version aufsagen", "Alexa, welche Version hast du?",
            "Welche Vision?", "Alexa: Versions-Nummer!", "Version aus sagen",
        ):
            with self.subTest(satz=satz):
                self.assertTrue(ist_versionsfrage(satz))
                lisa.stimme.sprich.reset_mock()
                Lisa._bearbeiten(lisa, satz)
                lisa.stimme.sprich.assert_called_once_with(ANSAGE)

    def test_fremde_versionsfragen_und_leerer_text(self):
        for satz in ("Welche Version hat Python?", "Version installieren",
                     "Welche Vision hast du für morgen?", "", None):
            with self.subTest(satz=satz):
                self.assertFalse(ist_versionsfrage(satz))

    def test_zahlformat_und_versionsquelle(self):
        self.assertEqual(version_sprechen("1.2.3"), "eins Punkt zwei Punkt drei")
        self.assertEqual(version_sprechen("10.24.0"),
                         "eins null Punkt zwei vier Punkt null")
        quelle = Path(__file__).with_name("version.json")
        version = json.loads(quelle.read_text(encoding="utf-8"))["version"]
        self.assertEqual(version, "1.3.10")
        self.assertEqual(SCHILD, f"Version {version}")
        self.assertEqual(ANSAGE,
                         f"Ich bin die Assistenz, Version {version_sprechen(version)}")

    def test_einstellungskopf_und_tray_tooltip_zeigen_version(self):
        flaeche = Einstellungsflaeche()
        self.assertIn(SCHILD, flaeche.titel.text())
        tray = Symbol()
        self.assertIn(SCHILD, tray.toolTip())
        for aus in (True, False):
            tray.mikrofon_beschriften(aus)
            self.assertIn(SCHILD, tray.toolTip())
            self.assertEqual("Mikrofon aus" in tray.toolTip(), aus)

    def test_erster_tray_eintrag_sagt_dieselbe_ansage(self):
        tray = Symbol()
        lisa = SimpleNamespace(_seite_sagt=Mock())
        tray.version_gewuenscht.connect(lambda: Lisa._version_ansagen(lisa))
        eintrag = tray.contextMenu().actions()[0]
        self.assertEqual(eintrag.text(), SCHILD)
        self.assertFalse(eintrag.icon().isNull())
        eintrag.trigger()
        lisa._seite_sagt.assert_called_once_with(ANSAGE)
