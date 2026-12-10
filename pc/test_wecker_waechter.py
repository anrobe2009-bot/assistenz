"""Unit-Tests: Weckwort-Faden darf nie dauerhaft aus bleiben.

Block 65. Ohne Netz und ohne Audio - OWW.WeckWort ist eine Attrappe
wie in test_leise_mithoeren.py, Qt-Zeit wird nicht abgewartet, die
Zeit fuer die Einstellungen-Ansage kommt aus einer Liste statt aus
time.time(). Deckt die im Auftrag genannten Faelle ab:

a) Waechter startet den Faden neu, wenn er ohne ersichtlichen Grund
   stillsteht.
b) Waechter startet nicht, wenn das Mikrofon ausdruecklich aus ist.
c) Waechter startet nicht, waehrend eine Aufnahme/Frage laeuft.
d) Einstellungen-Ansage nur bei nachweislich sichtbarem Fenster.
e) Keine Doppelansage innerhalb von zehn Sekunden, und keine erneute
   Ansage, wenn die Seite schon offen war.
f) Schliessen (Pfeil/Escape) startet den Faden neu.
"""

import types
import unittest

import assi

from test_unterbrechen import _dummy


class FakeWecker:
    """Wie in test_leise_mithoeren.py: steht fuer OWW.WeckWort ohne
    Mikrofon und ohne Modell."""

    instanzen = []

    def __init__(self, weckwort="lisa", spricht=False, parent=None):
        self.weckwort = weckwort
        self.spricht = spricht
        self._laeuft_wert = False
        self.gestartet = False
        self.gestoppt = False
        self.erkannt = types.SimpleNamespace(connect=lambda f: None)
        self.stoerung = types.SimpleNamespace(connect=lambda f: None)
        FakeWecker.instanzen.append(self)

    def isRunning(self):
        return self._laeuft_wert

    def start(self):
        self.gestartet = True
        self._laeuft_wert = True

    def stoppen(self, geduld=3000):
        self.gestoppt = True
        self._laeuft_wert = False
        return True


class FakeSeite:
    """Steht fuer Einstellungsseite: nur isVisible/zeigen/verbergen
    werden hier gebraucht."""

    def __init__(self):
        self._offen = False
        self.gezeigt = 0
        self.verborgen = 0

    def zeigen(self):
        self._offen = True
        self.gezeigt += 1

    def verbergen(self):
        self._offen = False
        self.verborgen += 1

    def ist_offen(self):
        return self._offen


def _dummy_mit_wecker():
    """_dummy() aus test_unterbrechen.py, ergaenzt um alles, was
    _lauschen_starten(), _wecker_waechter() und die
    Einstellungen-Methoden anfassen."""
    d = _dummy()
    # Der Waechter wartet, solange die Stimme spricht (Block 408); hier
    # ist sie still.
    d.stimme.abbrechen()
    d._horcher = None
    d._aufnahme = None
    d._mikrofon_aus = False
    d._mikrofontest = None
    d._messschritt = None
    d._denker = None
    d._telefon_laeuft = False
    d._notruf_laeuft = False
    d._einstellungsseite = None
    d._einstellungen_angesagt_um = 0.0
    d._wecker_mikrofon_loggen = lambda: None
    d._stoerung = lambda *a: None
    d._geweckt = lambda *a: None
    d.zustand = lambda *a, **k: None
    d.WAECHTER_INTERVALL_MS = assi.Lisa.WAECHTER_INTERVALL_MS
    d.EINSTELLUNGEN_ANSAGE_ABSTAND = assi.Lisa.EINSTELLUNGEN_ANSAGE_ABSTAND
    d._im_anruf = types.MethodType(assi.Lisa._im_anruf, d)
    d._anzeige_verbinden = types.MethodType(
        assi.Lisa._anzeige_verbinden, d)
    d._lauschen_starten = types.MethodType(assi.Lisa._lauschen_starten, d)
    d._wecker_waechter = types.MethodType(assi.Lisa._wecker_waechter, d)
    return d


class WaechterTest(unittest.TestCase):
    """Faelle a), b), c)."""

    def setUp(self):
        FakeWecker.instanzen = []
        self._original_wecker = assi.OWW.WeckWort
        assi.OWW.WeckWort = FakeWecker

    def tearDown(self):
        assi.OWW.WeckWort = self._original_wecker

    def test_startet_faden_neu_nach_stillstand(self):
        d = _dummy_mit_wecker()
        d._wecker = None
        d._wecker_waechter()
        self.assertEqual(len(FakeWecker.instanzen), 1,
                         "der Waechter muss den Faden selbst starten")
        self.assertTrue(FakeWecker.instanzen[0].gestartet)

    def test_startet_nicht_bei_ausdruecklich_ausgeschaltetem_mikrofon(self):
        d = _dummy_mit_wecker()
        d._wecker = None
        d._mikrofon_aus = True
        d._wecker_waechter()
        self.assertEqual(len(FakeWecker.instanzen), 0,
                         "ausdruecklich ausgeschaltet muss ausgeschaltet "
                         "bleiben")

    def test_startet_nicht_waehrend_aufnahme_laeuft(self):
        d = _dummy_mit_wecker()
        d._wecker = None
        d._aufnahme = object()
        d._wecker_waechter()
        self.assertEqual(len(FakeWecker.instanzen), 0,
                         "waehrend einer Aufnahme darf der Waechter das "
                         "Mikrofon nicht noch einmal oeffnen")

    def test_startet_nicht_waehrend_mikrofontest_laeuft(self):
        d = _dummy_mit_wecker()
        d._wecker = None
        d._mikrofontest = object()
        d._wecker_waechter()
        self.assertEqual(len(FakeWecker.instanzen), 0)

    def test_tut_nichts_wenn_faden_schon_laeuft(self):
        d = _dummy_mit_wecker()
        d._wecker = FakeWecker()
        d._wecker._laeuft_wert = True
        FakeWecker.instanzen = []   # nur den Waechter selbst zaehlen
        d._wecker_waechter()
        self.assertEqual(len(FakeWecker.instanzen), 0,
                         "laeuft der Faden schon, darf kein zweiter "
                         "entstehen")


class EinstellungenSichtbarkeitTest(unittest.TestCase):
    """Fall d) und e)."""

    def _dummy_mit_einstellungen(self, jetzt_liste):
        d = _dummy_mit_wecker()
        d._einstellungsseite = FakeSeite()
        d.sichtbar = True
        d.minimiert = False
        d.isVisible = lambda: d.sichtbar
        d.isMinimized = lambda: d.minimiert
        d._fenster_zeigen = lambda: None
        d._zeit = lambda: jetzt_liste[0]
        d._einstellungen_oeffnen = types.MethodType(
            assi.Lisa._einstellungen_oeffnen, d)
        # _einstellungen_oeffnen() baut beim ersten Mal eine echte
        # Einstellungsseite - hier ist sie schon da, also wird nur
        # der zweite Teil der Methode durchlaufen (zeigen + Ansage).
        return d

    def test_ansage_nur_bei_sichtbarem_fenster(self):
        jetzt = [1000.0]
        d = self._dummy_mit_einstellungen(jetzt)
        d.sichtbar = False
        gesagt = []
        d.stimme.sprich = lambda text: gesagt.append(text)
        d._einstellungen_oeffnen()
        self.assertEqual(gesagt, ["Die Einstellungen konnten nicht "
                                 "angezeigt werden."])

    def test_ansage_bei_minimiertem_fenster_unterbleibt(self):
        jetzt = [1000.0]
        d = self._dummy_mit_einstellungen(jetzt)
        d.minimiert = True
        gesagt = []
        d.stimme.sprich = lambda text: gesagt.append(text)
        d._einstellungen_oeffnen()
        self.assertEqual(gesagt, ["Die Einstellungen konnten nicht "
                                 "angezeigt werden."])

    def test_ansage_bei_sichtbarem_fenster(self):
        jetzt = [1000.0]
        d = self._dummy_mit_einstellungen(jetzt)
        gesagt = []
        d.stimme.sprich = lambda text: gesagt.append(text)
        d._einstellungen_oeffnen()
        self.assertEqual(gesagt, ["Die Einstellungen sind offen. "
                                 "Zurueck geht oben rechts."])

    def test_keine_doppelansage_innerhalb_zehn_sekunden(self):
        jetzt = [1000.0]
        d = self._dummy_mit_einstellungen(jetzt)
        gesagt = []
        d.stimme.sprich = lambda text: gesagt.append(text)
        d._einstellungsseite._offen = False
        d._einstellungen_oeffnen()
        d._einstellungsseite._offen = False   # erneut "frisch" geoeffnet
        jetzt[0] += 5.0
        d._einstellungen_oeffnen()
        self.assertEqual(len(gesagt), 1,
                         "innerhalb von zehn Sekunden darf nicht erneut "
                         "angesagt werden")

    def test_ansage_nach_zehn_sekunden_wieder_erlaubt(self):
        jetzt = [1000.0]
        d = self._dummy_mit_einstellungen(jetzt)
        gesagt = []
        d.stimme.sprich = lambda text: gesagt.append(text)
        d._einstellungsseite._offen = False
        d._einstellungen_oeffnen()
        d._einstellungsseite._offen = False
        jetzt[0] += 11.0
        d._einstellungen_oeffnen()
        self.assertEqual(len(gesagt), 2)

    def test_keine_erneute_ansage_wenn_schon_offen(self):
        jetzt = [1000.0]
        d = self._dummy_mit_einstellungen(jetzt)
        gesagt = []
        d.stimme.sprich = lambda text: gesagt.append(text)
        d._einstellungsseite._offen = False
        d._einstellungen_oeffnen()
        jetzt[0] += 30.0
        # Seite blieb offen (niemand hat sie geschlossen).
        d._einstellungen_oeffnen()
        self.assertEqual(len(gesagt), 1,
                         "bleibt das Fenster offen, gibt es keinen Grund, "
                         "es noch einmal anzusagen")


class SchliessenStartetFadenTest(unittest.TestCase):
    """Fall f)."""

    def setUp(self):
        FakeWecker.instanzen = []
        self._original_wecker = assi.OWW.WeckWort
        assi.OWW.WeckWort = FakeWecker

    def tearDown(self):
        assi.OWW.WeckWort = self._original_wecker

    def _dummy_mit_fenster(self):
        d = _dummy_mit_wecker()
        d._wecker = None
        d._einstellungsseite = FakeSeite()
        d._einstellungsseite._offen = True
        d.hide = lambda: None
        d._fenster_verbergen = types.MethodType(
            assi.Lisa._fenster_verbergen, d)
        d._einstellungen_zu = types.MethodType(
            assi.Lisa._einstellungen_zu, d)
        return d

    def test_pfeil_startet_weckwort_faden_neu(self):
        d = self._dummy_mit_fenster()
        gesagt = []
        d.stimme.sprich = lambda text: gesagt.append(text)
        d._einstellungen_zu()
        self.assertEqual(len(FakeWecker.instanzen), 1,
                         "nach dem Schliessen muss der Faden wieder "
                         "laufen")
        self.assertTrue(FakeWecker.instanzen[0].gestartet)
        self.assertEqual(gesagt, ["Einstellungen geschlossen."])
        self.assertEqual(d._einstellungsseite.verborgen, 1)

    def test_escape_schliesst_offene_einstellungen(self):
        d = self._dummy_mit_fenster()
        gesagt = []
        d.stimme.sprich = lambda text: gesagt.append(text)
        d.stimme.beschaeftigt = lambda: False
        d._abbrechen = types.MethodType(assi.Lisa._abbrechen, d)
        d._abbrechen()
        self.assertEqual(gesagt, ["Einstellungen geschlossen."])
        self.assertEqual(len(FakeWecker.instanzen), 1)


if __name__ == "__main__":
    unittest.main()
