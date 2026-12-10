"""Unit-Tests: neuer Einstellungsbereich Audio.

Ohne Hardware - Attrappen fuer sounddevice.query_devices() und fuer
die Einstellungsdateien (nichts wird auf der echten einstellungen.json
oder .env geschrieben). Deckt die vier im Auftrag genannten Faelle ab:

a) Geraeteliste: ein Eintrag je echtem Geraet, keine Geisterguerte.
b) Gespeicherter Namensteil nicht gefunden: Meldung nennt beide Namen.
c) Auswertung des Mikrofontests fuer drei Pegelstufen.
d) Einstellung bleibt nach Speichern und Neuladen erhalten.
"""

import sys
import unittest

from PySide6.QtWidgets import QApplication

import assi_einstellungen as EINSTELLUNGEN
import assi_feld_audio as AUDIO
import assi_ohr as OHR

_APP = QApplication.instance() or QApplication(sys.argv)


# Wie sie auf des Benutzers Rechner stehen: dasselbe Mikrofon viermal (MME,
# DirectSound, WASAPI ohne "Mikrofon (...)"-Huelle, WDM-KS), dazu
# Iriun Webcam, Realtek Mic und drei Geisterguerte.
FIXTURE_GERAETE = [
    {"name": "Mikrofon (Sennheiser Profile)",
     "max_input_channels": 2, "max_output_channels": 0},
    {"name": "Mikrofon (Sennheiser Profile)",
     "max_input_channels": 2, "max_output_channels": 0},
    {"name": "Sennheiser Profile",
     "max_input_channels": 2, "max_output_channels": 0},
    {"name": "Mikrofon (Sennheiser Profile)",
     "max_input_channels": 2, "max_output_channels": 0},
    {"name": "Mikrofon (Iriun Webcam)",
     "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Mikrofon (Realtek Mic)",
     "max_input_channels": 2, "max_output_channels": 0},
    {"name": "Stereomix (Realtek Audio)",
     "max_input_channels": 2, "max_output_channels": 0},
    {"name": "MIDI-Eingang (USB MIDI)",
     "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Freisprecheinrichtung (Bluetooth Headset)",
     "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Lautsprecher (Sennheiser Profile)",
     "max_input_channels": 0, "max_output_channels": 2},
]


class _FakeSpeicher:
    """Steht fuer einstellungen.json und .env - nur im Speicher,
    nichts landet auf der Platte."""

    def __init__(self):
        self.einstellungen = {}
        self.env = {}

    def lade_einstellungen(self):
        ergebnis = EINSTELLUNGEN._tiefe_kopie(EINSTELLUNGEN.VORGABE)
        for schluessel, wert in self.einstellungen.items():
            if (isinstance(wert, dict)
                    and isinstance(ergebnis.get(schluessel), dict)):
                ergebnis[schluessel].update(wert)
            else:
                ergebnis[schluessel] = wert
        return ergebnis

    def speichere_einstellungen(self, daten):
        self.einstellungen = daten

    def lade_env(self):
        return dict(self.env)

    def speichere_env(self, werte):
        self.env.update(werte)


class GeraetelisteTest(unittest.TestCase):
    """Fall a)."""

    def setUp(self):
        self._original_query = AUDIO.sd.query_devices

    def tearDown(self):
        AUDIO.sd.query_devices = self._original_query

    def test_eine_zeile_je_geraet_keine_geisterguerte(self):
        AUDIO.sd.query_devices = lambda *a, **kw: FIXTURE_GERAETE
        eingaben = AUDIO.eingabegeraete()
        self.assertEqual(eingaben,
                         ["Sennheiser Profile", "Iriun Webcam",
                          "Realtek Mic"])

    def test_ausgabegeraete_ebenfalls_gefiltert(self):
        AUDIO.sd.query_devices = lambda *a, **kw: FIXTURE_GERAETE
        ausgaben = AUDIO.ausgabegeraete()
        self.assertEqual(ausgaben, ["Sennheiser Profile"])


class MikrofonFehltMeldungTest(unittest.TestCase):
    """Fall b)."""

    def setUp(self):
        self._speicher = _FakeSpeicher()
        self._original_lade_env = EINSTELLUNGEN.lade_env
        self._original_suchen = OHR.mikrofon_suchen
        self._original_geraet = OHR._geraet
        self._original_query = AUDIO.sd.query_devices
        EINSTELLUNGEN.lade_env = self._speicher.lade_env
        # Die .env-Wahl gilt nur auf Windows (unter Linux gilt das
        # Standardmikrofon des Systems). Der Test prueft den Windows-
        # Zweig deterministisch, unabhaengig vom Rechner, und die
        # Mikrofon-Seite (assi_mikrofone) meldet nichts.
        import assi_mikrofone as _M
        self._M = _M
        self._original_fehlt = _M.fehlt_meldung
        self._original_linux = AUDIO._LINUX
        _M.fehlt_meldung = lambda: None
        AUDIO._LINUX = False

    def tearDown(self):
        self._M.fehlt_meldung = self._original_fehlt
        AUDIO._LINUX = self._original_linux
        EINSTELLUNGEN.lade_env = self._original_lade_env
        OHR.mikrofon_suchen = self._original_suchen
        OHR._geraet = self._original_geraet
        AUDIO.sd.query_devices = self._original_query

    def test_meldung_enthaelt_beide_namen(self):
        self._speicher.env["MIKROFON"] = "USB Audio Device"
        OHR.mikrofon_suchen = lambda wunsch: None  # nicht gefunden
        OHR._geraet = lambda: None                  # Windows waehlt
        AUDIO.sd.query_devices = lambda *a, **kw: (
            {"name": "Mikrofon (Sennheiser Profile)"})

        meldung = AUDIO.mikrofon_fehlt_meldung()

        self.assertIsNotNone(meldung)
        self.assertIn("USB Audio Device", meldung)
        self.assertIn("Sennheiser Profile", meldung)

    def test_keine_meldung_wenn_gefunden(self):
        self._speicher.env["MIKROFON"] = "Sennheiser Profile"
        OHR.mikrofon_suchen = lambda wunsch: 3   # gefunden, Geraet 3
        meldung = AUDIO.mikrofon_fehlt_meldung()
        self.assertIsNone(meldung)

    def test_keine_meldung_ohne_gespeicherte_wahl(self):
        OHR.mikrofon_suchen = lambda wunsch: None
        meldung = AUDIO.mikrofon_fehlt_meldung()
        self.assertIsNone(meldung)

    def test_unter_linux_keine_env_meldung(self):
        """Unter Linux gilt das Systemmikrofon, die .env-Wahl zaehlt
        nicht - auch nicht, wenn sie nicht gefunden wird."""
        AUDIO._LINUX = True
        self._speicher.env["MIKROFON"] = "USB Audio Device"
        OHR.mikrofon_suchen = lambda wunsch: None
        self.assertIsNone(AUDIO.mikrofon_fehlt_meldung())


class MikrofontestAuswertungTest(unittest.TestCase):
    """Fall c)."""

    def test_pegel_stumm(self):
        text = AUDIO.mikrofontest_auswertung(0.0001, 0.6)
        self.assertIn("Ich höre nichts", text)

    def test_pegel_leise(self):
        text = AUDIO.mikrofontest_auswertung(0.005, 0.6)
        self.assertIn("nur sehr leise", text)

    def test_pegel_gut(self):
        text = AUDIO.mikrofontest_auswertung(0.05, 0.6)
        self.assertIn("Ich höre dich gut", text)

    def test_weckwort_erkannt_mit_zahl(self):
        text = AUDIO.mikrofontest_auswertung(0.05, 0.6)
        self.assertIn("erkannt, höchster Wert 0,6", text)

    def test_weckwort_nicht_erkannt(self):
        text = AUDIO.mikrofontest_auswertung(0.05, 0.1)
        self.assertIn("nicht erkannt", text)


class EinstellungBleibtErhaltenTest(unittest.TestCase):
    """Fall d)."""

    def setUp(self):
        self._speicher = _FakeSpeicher()
        self._original_lade = EINSTELLUNGEN.lade_einstellungen
        self._original_speichere = EINSTELLUNGEN.speichere_einstellungen
        self._original_lade_env = EINSTELLUNGEN.lade_env
        self._original_speichere_env = EINSTELLUNGEN.speichere_env
        self._original_query = AUDIO.sd.query_devices
        EINSTELLUNGEN.lade_einstellungen = self._speicher.lade_einstellungen
        EINSTELLUNGEN.speichere_einstellungen = (
            self._speicher.speichere_einstellungen)
        EINSTELLUNGEN.lade_env = self._speicher.lade_env
        EINSTELLUNGEN.speichere_env = self._speicher.speichere_env
        AUDIO.sd.query_devices = lambda *a, **kw: FIXTURE_GERAETE

    def tearDown(self):
        EINSTELLUNGEN.lade_einstellungen = self._original_lade
        EINSTELLUNGEN.speichere_einstellungen = self._original_speichere
        EINSTELLUNGEN.lade_env = self._original_lade_env
        EINSTELLUNGEN.speichere_env = self._original_speichere_env
        AUDIO.sd.query_devices = self._original_query

    def test_mikrofon_und_lautstaerke_ueberleben_speichern_und_laden(self):
        feld = AUDIO.FeldAudio("#ffffff")
        stelle = feld.feld_mikrofon.findText("Iriun Webcam")
        self.assertGreaterEqual(stelle, 0)
        feld.feld_mikrofon.setCurrentIndex(stelle)
        feld.feld_lautstaerke.setCurrentIndex(
            AUDIO.LAUTSTAERKEN.index(70))

        feld.sichern()

        neues_feld = AUDIO.FeldAudio("#ffffff")
        self.assertEqual(neues_feld.feld_mikrofon.currentText(),
                         "Iriun Webcam")
        self.assertEqual(neues_feld.feld_lautstaerke.currentIndex(),
                         AUDIO.LAUTSTAERKEN.index(70))
        self.assertEqual(self._speicher.env.get("MIKROFON"),
                         "Iriun Webcam")
        self.assertEqual(
            EINSTELLUNGEN.stimme_lautstaerke(), 70)


if __name__ == "__main__":
    unittest.main()
