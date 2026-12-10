"""Tests fuer die schliessbare Grossanzeige (Auftrag 5712)."""
import os
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


class GrossanzeigeTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        import assi_einstellungen as E
        self.E = E
        self.alt_datei = E.EINSTELLUNGEN_DATEI
        self.tmp = tempfile.mkdtemp()
        E.EINSTELLUNGEN_DATEI = os.path.join(self.tmp, "einst.json")
        import assi_grossanzeige as G
        self.G = G
        self.tafel = G.GrossAnzeige()

    def tearDown(self):
        self.E.EINSTELLUNGEN_DATEI = self.alt_datei

    def test_nicht_im_vordergrund_ausser_dringend(self):
        self.tafel.zeigen("Timer: noch 5 Minuten", "timer")
        self.assertFalse(
            bool(self.tafel.windowFlags() & Qt.WindowStaysOnTopHint))
        self.tafel.zeigen("Timer: noch 30 Sekunden", "timer", dringend=True)
        self.assertTrue(
            bool(self.tafel.windowFlags() & Qt.WindowStaysOnTopHint))
        self.assertTrue(self.tafel.isVisible())

    def test_knoepfe_haben_namen(self):
        self.assertEqual(self.tafel.knopf_groesse.accessibleName(),
                         "Kleiner")
        self.assertEqual(self.tafel.knopf_aus.accessibleName(),
                         "Ausblenden")
        self.assertTrue(self.tafel.knopf_aus.accessibleDescription())

    def test_ausblenden_per_knopf_und_escape(self):
        self.tafel.zeigen("Timer", "timer")
        self.tafel.knopf_aus.click()
        self.assertFalse(self.tafel.isVisible())
        # Bleibt weg, solange nicht dringend.
        self.tafel.zeigen("Timer", "timer")
        self.assertFalse(self.tafel.isVisible())
        self.tafel.einblenden()
        self.tafel.zeigen("Timer", "timer")
        self.assertTrue(self.tafel.isVisible())
        QTest.keyClick(self.tafel, Qt.Key_Escape)
        self.assertFalse(self.tafel.isVisible())

    def test_rueckkehr_in_letzter_minute(self):
        self.tafel.zeigen("Timer", "timer")
        self.tafel.schliessen()
        self.tafel.zeigen("Timer: noch 59 Sekunden", "timer",
                          dringend=True)
        self.assertTrue(self.tafel.isVisible())

    def test_klein_ist_ein_viertel_und_in_der_ecke(self):
        self.tafel.zeigen("Timer", "timer")
        gross = self.tafel.width() * self.tafel.height()
        QTest.keyClick(self.tafel, Qt.Key_Minus, Qt.ControlModifier)
        self.assertTrue(self.tafel.ist_klein())
        klein = self.tafel.width() * self.tafel.height()
        self.assertLess(klein, gross * 0.5)
        self.assertEqual(self.tafel.knopf_groesse.text(), "Groesser")
        feld = self.tafel._bildschirm()
        self.assertGreater(self.tafel.x(), feld.x() + feld.width() // 2)
        QTest.keyClick(self.tafel, Qt.Key_Plus, Qt.ControlModifier)
        self.assertFalse(self.tafel.ist_klein())
        self.assertEqual(self.tafel.knopf_groesse.text(), "Kleiner")

    def test_groesse_und_position_gemerkt(self):
        self.tafel.zeigen("Timer", "timer")
        self.tafel.groesse_setzen(True)
        self.tafel.move(40, 60)
        self.tafel._merke_position()
        self.tafel._speicher.timeout.emit()
        neu = self.G.GrossAnzeige()
        self.assertTrue(neu.ist_klein())
        neu.zeigen("Timer", "timer")
        self.assertEqual((neu.x(), neu.y()), (40, 60))

    def test_ziehen_verschiebt(self):
        self.tafel.zeigen("Timer", "timer")
        x0, y0 = self.tafel.x(), self.tafel.y()
        QTest.mousePress(self.tafel, Qt.LeftButton, Qt.NoModifier,
                         QPoint(50, 90))
        self.tafel.move(x0 + 30, y0 + 20)
        self.tafel._zug = None
        self.tafel._merke_position()
        self.assertEqual(self.tafel._pos[False], (x0 + 30, y0 + 20))

    def test_klick_blendet_nicht_aus(self):
        self.tafel.zeigen("Timer", "timer")
        QTest.mouseClick(self.tafel, Qt.LeftButton, Qt.NoModifier,
                         QPoint(50, 90))
        self.assertTrue(self.tafel.isVisible())

    def test_schliessen_ohne_tafel_meldet_false(self):
        self.assertFalse(self.tafel.schliessen())

    def test_sicherheitsfrist_verbirgt(self):
        self.tafel.zeigen("Timer", "timer")
        self.assertEqual(self.tafel._frist.interval(), 5000)
        self.assertTrue(self.tafel._frist.isActive())
        self.tafel._frist.timeout.emit()
        self.assertFalse(self.tafel.isVisible())


class TimerLaeuftWeiterTest(unittest.TestCase):
    def _lisa(self, rest, klingelt=False):
        import datetime
        gezeigt = []
        faellig = (datetime.datetime.now()
                   + datetime.timedelta(seconds=rest)).isoformat()
        lisa = types.SimpleNamespace(
            telefonfeld=types.SimpleNamespace(lage="", wer=""),
            _grossanzeige=types.SimpleNamespace(
                zeigen=lambda t, k="", dringend=False:
                gezeigt.append((t, k, dringend)),
                verbergen=lambda: gezeigt.append("weg")),
            _grossanzeige_anrufe=lambda: False,
            alarme=types.SimpleNamespace(klingelt_gerade=lambda: klingelt))
        import assi
        lisa._timer_rest = lambda e: assi.Lisa._timer_rest(lisa, e)
        lisa._timer_anzeige_text = lambda o: "Timer"
        return lisa, gezeigt, [{"art": "timer", "faellig": faellig}]

    def _lauf(self, rest, klingelt=False):
        import assi
        alt = assi.ZEIT.laufende_timer
        lisa, gezeigt, timer = self._lisa(rest, klingelt)
        assi.ZEIT.laufende_timer = lambda: timer
        try:
            assi.Lisa._grossanzeige_aktualisieren(lisa)
        finally:
            assi.ZEIT.laufende_timer = alt
        return gezeigt, timer

    def test_normal_nicht_dringend(self):
        gezeigt, _ = self._lauf(300)
        self.assertEqual(gezeigt, [("Timer", "timer", False)])

    def test_letzte_minute_dringend(self):
        gezeigt, _ = self._lauf(45)
        self.assertEqual(gezeigt, [("Timer", "timer", True)])

    def test_alarm_zeigt_abgelaufen(self):
        gezeigt, _ = self._lauf(0, klingelt=True)
        self.assertEqual(gezeigt, [("Timer abgelaufen", "timer", True)])

    def test_ausblenden_beendet_timer_nicht(self):
        import assi_grossanzeige as G
        import assi
        tafel = G.GrossAnzeige()
        tafel.zeigen("Timer", "timer")
        tafel.knopf_aus.click()
        gezeigt, timer = self._lauf(300)
        self.assertEqual(len(timer), 1)           # Timer unveraendert
        self.assertFalse(tafel.isVisible())

    def test_zeig_den_timer_holt_zurueck(self):
        import assi_grossanzeige as G
        tafel = G.GrossAnzeige()
        tafel.zeigen("Timer", "timer")
        tafel.schliessen()
        import assi
        aufrufe = []
        lisa = types.SimpleNamespace(
            _grossanzeige=tafel,
            _grossanzeige_aktualisieren=lambda: tafel.zeigen(
                "Timer", "timer"),
            stimme=types.SimpleNamespace(sprich=aufrufe.append))
        alt = assi.ZEIT.laufende_timer
        assi.ZEIT.laufende_timer = lambda: [{"art": "timer"}]
        try:
            assi.Lisa._timer_zeigen_sprachbefehl(lisa)
        finally:
            assi.ZEIT.laufende_timer = alt
        self.assertTrue(tafel.isVisible())


class AnrufSchalterTest(unittest.TestCase):
    def _lisa(self, anrufe):
        gezeigt, verborgen = [], []
        lisa = types.SimpleNamespace(
            telefonfeld=types.SimpleNamespace(lage="gespraech",
                                              wer="Handy"),
            _grossanzeige=types.SimpleNamespace(
                zeigen=lambda t, k="", dringend=False: gezeigt.append((t, k)),
                verbergen=lambda: verborgen.append(1)),
            _telefon_anzeige_text=lambda f: "Gespräch mit\nHandy",
            _grossanzeige_anrufe=lambda: anrufe,
            _anruf_kachel_sichtbar=lambda: False,
            alarme=types.SimpleNamespace(klingelt_gerade=lambda: False))
        return lisa, gezeigt, verborgen

    def test_anruf_standardmaessig_keine_tafel(self):
        import assi
        import assi_zeit
        alt = assi.ZEIT.laufende_timer
        assi.ZEIT.laufende_timer = lambda: []
        try:
            lisa, gezeigt, verborgen = self._lisa(False)
            assi.Lisa._grossanzeige_aktualisieren(lisa)
            self.assertEqual(gezeigt, [])
            self.assertEqual(verborgen, [1])
            lisa, gezeigt, verborgen = self._lisa(True)
            assi.Lisa._grossanzeige_aktualisieren(lisa)
            self.assertEqual(len(gezeigt), 1)
        finally:
            assi.ZEIT.laufende_timer = alt

    def test_vorgabe_aus(self):
        import assi_einstellungen as E
        alt = E.lade_einstellungen
        E.lade_einstellungen = lambda: {"rueckmeldung": {}}
        try:
            self.assertFalse(E.grossanzeige_anrufe_an())
        finally:
            E.lade_einstellungen = alt
        self.assertFalse(
            E.VORGABE["rueckmeldung"]["grossanzeige_anrufe"]
            )


if __name__ == "__main__":
    unittest.main()
