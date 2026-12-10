"""Tests zur OpenRouter-Schluesseleingabe (Attrappen, kein Netz)."""

import os
import stat
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ASSI_LOG_DATEI", os.path.join(
    tempfile.gettempdir(), "assi_test_schluessel.log"))

from PySide6.QtWidgets import QApplication

import assi_einstellungen as E
import assi_openrouter as O
import assi_feld_anbieter as FA

_APP = QApplication.instance() or QApplication(sys.argv)
KEY = "sk-or-v1-erfunden0123456789"


class FeldTest(unittest.TestCase):

    def setUp(self):
        self.ordner = tempfile.mkdtemp()
        self.env = os.path.join(self.ordner, ".env")
        with open(self.env, "w") as f:
            f.write("DEEPSEEK_API_KEY=alt-deepseek\n")
        self.patches = [
            mock.patch.object(E, "ENV_DATEI", self.env),
            mock.patch.object(O, "SCHLUESSEL_DATEI",
                              os.path.join(self.ordner, "nix.key")),
            mock.patch.dict(os.environ, {}, clear=False),
        ]
        for p in self.patches:
            p.start()
        os.environ.pop("OPENROUTER_API_KEY", None)
        self.feld = FA.FeldAnbieter(1.0)
        self.meldungen = []
        self.feld.sagen.connect(self.meldungen.append)

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def _env(self):
        return E.lade_env() or {}

    def test_speichern_und_rechte(self):
        self.feld.felder["OPENROUTER_API_KEY"].setText(KEY)
        self.feld.sichern()
        self.assertEqual(self._env().get("OPENROUTER_API_KEY"), KEY)
        self.assertEqual(self._env().get("DEEPSEEK_API_KEY"),
                         "alt-deepseek")
        self.assertEqual(stat.S_IMODE(os.stat(self.env).st_mode), 0o600)

    def test_anzeige_ohne_wert(self):
        f = self.feld.felder["OPENROUTER_API_KEY"]
        self.assertEqual(f.placeholderText(), "Kein Schlüssel")
        f.setText(KEY)
        self.feld.sichern()
        f = self.feld.felder["OPENROUTER_API_KEY"]
        self.assertEqual(f.placeholderText(), "Schlüssel vorhanden")
        self.assertEqual(f.text(), "")
        for text in (f.placeholderText(), f.accessibleDescription(),
                     f.accessibleName(), " ".join(self.meldungen)):
            self.assertNotIn(KEY, text)
            self.assertNotIn(KEY[:8], text)

    def test_leeres_feld_loescht_nicht(self):
        E.speichere_env({"OPENROUTER_API_KEY": KEY})
        self.feld.laden()
        self.feld.felder["OPENROUTER_API_KEY"].setText("   ")
        self.feld.sichern()
        self.assertEqual(self._env().get("OPENROUTER_API_KEY"), KEY)

    def test_hilfesatz_vorhanden(self):
        self.assertIn("einen einzigen Zugang", FA.HILFE_OPENROUTER)
        d = self.feld.felder["OPENROUTER_API_KEY"].accessibleDescription()
        self.assertIn("einen einzigen Zugang", d)


class PruefenTest(unittest.TestCase):

    def test_erfolg(self):
        ok, satz = O.verbindung_pruefen(
            KEY, sender=lambda a, f: (200, b"{}"))
        self.assertTrue(ok)
        self.assertEqual(satz, "Verbindung in Ordnung.")

    def test_401(self):
        def sender(a, f):
            raise urllib.error.HTTPError("u", 401, "x", {}, None)
        ok, satz = O.verbindung_pruefen(KEY, sender=sender)
        self.assertFalse(ok)
        self.assertIn("ungueltig", satz)
        self.assertNotIn(KEY, satz)

    def test_kein_netz(self):
        def sender(a, f):
            raise urllib.error.URLError("weg")
        ok, satz = O.verbindung_pruefen(KEY, sender=sender)
        self.assertFalse(ok)
        self.assertIn("Kein Netz", satz)

    def test_ohne_schluessel(self):
        with mock.patch.object(O, "schluessel", return_value=""):
            ok, satz = O.verbindung_pruefen()
        self.assertFalse(ok)

    def test_lesereihenfolge(self):
        with tempfile.TemporaryDirectory() as d:
            datei = os.path.join(d, "k")
            with open(datei, "w") as f:
                f.write("aus-datei")
            with mock.patch.object(O, "SCHLUESSEL_DATEI", datei), \
                    mock.patch.object(E, "lade_env",
                                      return_value={"OPENROUTER_API_KEY":
                                                    "aus-env"}):
                with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY":
                                                  "aus-umgebung"}):
                    self.assertEqual(O.schluessel(), "aus-umgebung")
                os.environ.pop("OPENROUTER_API_KEY", None)
                self.assertEqual(O.schluessel(), "aus-env")
            with mock.patch.object(O, "SCHLUESSEL_DATEI", datei), \
                    mock.patch.object(E, "lade_env", return_value={}):
                os.environ.pop("OPENROUTER_API_KEY", None)
                self.assertEqual(O.schluessel(), "aus-datei")


if __name__ == "__main__":
    unittest.main()
