"""Unit-Tests: Mithoeren immer an, leise Worte, Timeout nur Synthese.

Ohne Netz, ohne Audio, ohne echtes Modell - ueberall Attrappen. Deckt
die fuenf im Auftrag genannten Faelle ab:

a) Mithoeren startet in den Zustaenden spricht und netz und bei
   laufendem Vorlesen, und wird beim Stimmenwechsel nicht beendet.
b) Pegelanpassung erreicht den Zielpegel, Rauschen bleibt unverstaerkt.
c) Entprellung: ein Block loest nicht aus, zwei hintereinander schon.
d) Empfindlichkeitsstufen ergeben die genannten Schwellen.
e) Timeout zaehlt nur die Synthese, nicht Wartezeit davor.
"""

import math
import time
import types
import unittest

import numpy as np

import assi
import assi_oww as OWW
import assi_stimme

from test_unterbrechen import AttrappeStimme, _dummy


class FakeWecker:
    """Steht fuer OWW.WeckWort, ohne Mikrofon und ohne Modell."""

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


class MithoerenImmerAnTest(unittest.TestCase):
    """Fall a)."""

    def setUp(self):
        FakeWecker.instanzen = []
        self._original_wecker = assi.OWW.WeckWort
        assi.OWW.WeckWort = FakeWecker

    def tearDown(self):
        assi.OWW.WeckWort = self._original_wecker

    def _dummy_mit_mithoeren(self):
        d = _dummy()
        d._horcher = None
        d._aufnahme = None
        d._stoerung = lambda *a: None
        d._wecker_mikrofon_loggen = lambda: None
        d._mithoeren_starten = types.MethodType(
            assi.Lisa._mithoeren_starten, d)
        return d

    def test_startet_im_zustand_spricht(self):
        d = self._dummy_mit_mithoeren()
        d._zustand = "spricht"
        d._mithoeren_starten()
        self.assertEqual(len(FakeWecker.instanzen), 1)
        self.assertTrue(FakeWecker.instanzen[0].gestartet)

    def test_startet_im_zustand_netz(self):
        # Genau der Fall aus dem Log: die Anzeige steht auf netz,
        # waehrend tatsaechlich noch gesprochen wird.
        d = self._dummy_mit_mithoeren()
        d._zustand = "netz"
        d._mithoeren_starten()
        self.assertEqual(len(FakeWecker.instanzen), 1)
        self.assertTrue(FakeWecker.instanzen[0].gestartet)

    def test_uebersprungen_bei_laufendem_vorlesen(self):
        """Kein zweiter Weckwort-Faden waehrend des Vorlesens - der
        Horcher des Vorlesers lauscht in diesem Fall schon selbst
        (siehe Block 47)."""
        d = self._dummy_mit_mithoeren()
        d._zustand = "spricht"
        d._vorleser = types.SimpleNamespace(modus="lesen")
        d._mithoeren_starten()
        self.assertEqual(len(FakeWecker.instanzen), 0,
                         "waehrend des Vorlesens uebernimmt der Horcher")

    def test_nicht_beendet_bei_stimmenwechsel(self):
        """Ein Wechsel von Online- auf lokale Stimme mitten in der
        Antwort darf den schon laufenden Weckwort-Faden nicht
        anfassen - die beiden haben keine Verbindung zueinander."""
        d = self._dummy_mit_mithoeren()
        d._zustand = "spricht"
        d._mithoeren_starten()
        wecker = d._wecker
        self.assertTrue(wecker.isRunning())

        urspruengliche_sperre = assi_stimme._online_sperre_bis
        try:
            assi_stimme._online_sperren()
            self.assertIs(d._wecker, wecker,
                         "der Stimmenwechsel darf den Faden nicht ersetzen")
            self.assertTrue(wecker.isRunning(),
                            "der Stimmenwechsel darf den Faden nicht stoppen")
            self.assertFalse(wecker.gestoppt)
        finally:
            assi_stimme._online_sperre_bis = urspruengliche_sperre


class PegelanpassungTest(unittest.TestCase):
    """Fall b)."""

    def setUp(self):
        self._original_grund = OWW._AUFNAHME_SCHWELLE.get("grund")
        OWW._AUFNAHME_SCHWELLE["grund"] = 0.01

    def tearDown(self):
        OWW._AUFNAHME_SCHWELLE["grund"] = self._original_grund

    @staticmethod
    def _sinus_block(rms_normalisiert, laenge=1280):
        amplitude = rms_normalisiert * math.sqrt(2) * 32768.0
        t = np.arange(laenge)
        welle = amplitude * np.sin(2 * np.pi * 440 * t / 16000.0)
        return np.clip(welle, -32768, 32767).astype(np.int16)

    @staticmethod
    def _pegel(block):
        werte = block.astype(np.float64) / 32768.0
        return float(np.sqrt(np.mean(werte ** 2)))

    def test_abgesenktes_signal_erreicht_zielpegel(self):
        normal = self._sinus_block(0.2)
        abgesenkt = (normal.astype(np.float64) * 0.1).astype(np.int16)
        self.assertLess(self._pegel(abgesenkt), OWW.PEGEL_ZIEL / 2)

        angepasst = OWW.pegel_anpassen(abgesenkt)
        self.assertAlmostEqual(self._pegel(angepasst), OWW.PEGEL_ZIEL,
                              delta=0.02)

    def test_verstaerkung_auf_achtfaches_begrenzt(self):
        # Knapp ueber dem Rauschtor (0,01), aber weit genug darunter,
        # dass das Achtfache nicht reicht, um den Zielpegel (0,1) zu
        # erreichen - ohne Grenze waere das Neunfache noetig.
        sehr_leise = self._sinus_block(0.011)
        angepasst = OWW.pegel_anpassen(sehr_leise)
        faktor = (self._pegel(angepasst)
                 / max(self._pegel(sehr_leise), 1e-9))
        self.assertLessEqual(faktor, OWW.PEGEL_VERSTAERKUNG_MAX + 0.5)

    def test_rauschen_unter_rauschtor_bleibt_unveraendert(self):
        rng = np.random.default_rng(0)
        rauschen = (rng.normal(0, 0.001, 1280) * 32768.0).astype(np.int16)
        self.assertLess(self._pegel(rauschen), OWW._AUFNAHME_SCHWELLE["grund"])

        ergebnis = OWW.pegel_anpassen(rauschen)
        np.testing.assert_array_equal(ergebnis, rauschen)


class EntprellungTest(unittest.TestCase):
    """Fall c)."""

    def test_ein_block_loest_nicht_aus(self):
        w = OWW.WeckWort("alexa", spricht=False)
        ueber_schwelle = {"alexa": w._schwelle_ruhe + 0.05}
        treffer, _ = w._pruefe_block(ueber_schwelle, time.time())
        self.assertIsNone(treffer,
                          "ein einzelner Block ueber der Schwelle darf "
                          "nicht ausloesen")

    def test_zwei_bloecke_hintereinander_loesen_aus(self):
        w = OWW.WeckWort("alexa", spricht=False)
        ueber_schwelle = {"alexa": w._schwelle_ruhe + 0.05}
        jetzt = time.time()
        w._pruefe_block(ueber_schwelle, jetzt)
        treffer, _ = w._pruefe_block(ueber_schwelle, jetzt + 0.08)
        self.assertEqual(treffer, "alexa")

    def test_unterbrochene_folge_beginnt_neu(self):
        w = OWW.WeckWort("alexa", spricht=False)
        ueber = {"alexa": w._schwelle_ruhe + 0.05}
        unter = {"alexa": w._schwelle_ruhe - 0.05}
        jetzt = time.time()
        w._pruefe_block(ueber, jetzt)
        w._pruefe_block(unter, jetzt + 0.08)
        treffer, _ = w._pruefe_block(ueber, jetzt + 0.16)
        self.assertIsNone(treffer,
                          "nach einer Unterbrechung muss die Folge neu "
                          "beginnen, nicht beim zweiten Block erneut "
                          "ausloesen")


class SchwellenTest(unittest.TestCase):
    """Fall d): stufenlose Schwelle statt fester Stufen."""

    def test_schwellen_folgt_der_einstellung(self):
        import assi_einstellungen as EINST
        original = EINST.weckwort_schwelle
        try:
            EINST.weckwort_schwelle = lambda daten=None: 0.7
            # Abzug seit 10.12.2026: 0.05 (siehe test_weckwort_regler).
            self.assertEqual(OWW.schwellen(), (0.7, 0.65))
            EINST.weckwort_schwelle = lambda daten=None: 0.3
            self.assertEqual(OWW.schwellen(), (0.3, 0.25))
            EINST.weckwort_schwelle = lambda daten=None: 0.22
            self.assertEqual(OWW.schwellen(), (0.22, 0.2),
                             "waehrend des Sprechens nie unter 0.20")
            EINST.weckwort_schwelle = lambda daten=None: 0.2
            self.assertEqual(OWW.schwellen(), (0.2, 0.2))
        finally:
            EINST.weckwort_schwelle = original


class TimeoutNurSyntheseTest(unittest.TestCase):
    """Fall e)."""

    def setUp(self):
        self._original_erzeugen = assi_stimme._erzeugen
        self._original_sperre_bis = assi_stimme._online_sperre_bis
        assi_stimme._online_sperre_bis = 0.0

    def tearDown(self):
        assi_stimme._erzeugen = self._original_erzeugen
        assi_stimme._online_sperre_bis = self._original_sperre_bis

    def test_wartezeit_vor_der_synthese_loest_keinen_wechsel_aus(self):
        """Eine lange Wartezeit, bevor _erzeugen() ueberhaupt
        aufgerufen wird (hier: der Vorsprung aus Block 47 wartet auf
        Platz), darf die Sperre nicht ausloesen - nur die Synthese
        selbst zaehlt dafuer."""
        erzeugen_aufrufe = []

        def fake_erzeugen(text, stimme, pfad):
            erzeugen_aufrufe.append(text)
            return True

        assi_stimme._erzeugen = fake_erzeugen
        original_einreihen = assi_stimme.DIENST.einreihen
        assi_stimme.DIENST.einreihen = lambda auftrag, ereignis=None: (
            ereignis.set() if ereignis is not None else None)
        try:
            sprecher = assi_stimme._Sprecher("irrelevant", "stimme-test")
            # Mehr als sechs Stuecke, damit der Vorsprung aus Block 47
            # greift und vor manchen Stuecken tatsaechlich gewartet
            # wird - ohne reale Verzoegerung, da jedes Stueck sofort
            # als "gespielt" gilt (siehe einreihen oben).
            sprecher._teile = lambda: ["Stueck %d" % i for i in range(10)]
            sprecher.run()
        finally:
            assi_stimme.DIENST.einreihen = original_einreihen

        self.assertEqual(len(erzeugen_aufrufe), 10)
        self.assertFalse(assi_stimme._online_gesperrt(),
                         "Warten auf Wiedergabe darf keine Sperre ausloesen")

    def test_einzelner_fehlschlag_erholt_sich_am_zweiten_versuch(self):
        """Ein einzelner Fehlschlag fuehrt zu einem neuen Versuch -
        gelingt der, bleibt die Online-Stimme fuer die naechsten
        Stuecke im Einsatz."""
        aufrufe = []

        def fake_erzeugen(text, stimme, pfad):
            aufrufe.append(text)
            return len(aufrufe) >= 2   # erster Versuch scheitert, zweiter klappt

        assi_stimme._erzeugen = fake_erzeugen
        sprecher = assi_stimme._Sprecher("irrelevant", "stimme-test")
        sprecher._teile = lambda: ["Nur ein Satz"]
        original_einreihen = assi_stimme.DIENST.einreihen
        assi_stimme.DIENST.einreihen = lambda auftrag, ereignis=None: (
            ereignis.set() if ereignis is not None else None)
        try:
            sprecher.run()
        finally:
            assi_stimme.DIENST.einreihen = original_einreihen

        self.assertEqual(len(aufrufe), 2,
                         "ein Fehlschlag bekommt genau einen weiteren "
                         "Versuch")
        self.assertFalse(assi_stimme._online_gesperrt(),
                         "nach einem erfolgreichen zweiten Versuch bleibt "
                         "die Online-Stimme im Einsatz")

    def test_zwei_fehlschlaege_hintereinander_loesen_wechsel_aus(self):
        def fake_erzeugen(text, stimme, pfad):
            return False

        assi_stimme._erzeugen = fake_erzeugen
        sprecher = assi_stimme._Sprecher("irrelevant", "stimme-test")
        sprecher._teile = lambda: ["Nur ein Satz"]
        original_sapi = assi_stimme._sapi
        assi_stimme._sapi = lambda text, sprecher=None: True
        try:
            sprecher.run()
        finally:
            assi_stimme._sapi = original_sapi

        self.assertTrue(assi_stimme._online_gesperrt(),
                        "zwei Fehlschlaege hintereinander muessen auf "
                        "die lokale Stimme umschalten")


class NotbremseProtokollTest(unittest.TestCase):
    """Zusatz zu Teil D: die drei Logzeilen der Notbremse-Taste."""

    def _dummy_mit_hotkey(self):
        d = _dummy()
        d._auflegen_hotkey_ausgeloest = types.MethodType(
            assi.Lisa._auflegen_hotkey_ausgeloest, d)
        return d

    def _log_aufzeichnen(self, d):
        eintraege = []
        d_log = assi.log

        def fake_log(text, stufe="info"):
            eintraege.append(text)

        assi.log = fake_log
        return eintraege, d_log

    def test_ausgabe_gestoppt_mit_anzahl(self):
        d = self._dummy_mit_hotkey()
        d.stimme = AttrappeStimme(beschaeftigt=True, verworfene_stuecke=4)
        eintraege, original = self._log_aufzeichnen(d)
        try:
            d._auflegen_hotkey_ausgeloest()
        finally:
            assi.log = original
        self.assertIn(
            "Notbremse-Taste: Ausgabe gestoppt (4 Stuecke verworfen)",
            eintraege)

    def test_nichts_zu_stoppen(self):
        d = self._dummy_mit_hotkey()
        d.stimme = AttrappeStimme(beschaeftigt=False)
        eintraege, original = self._log_aufzeichnen(d)
        try:
            d._auflegen_hotkey_ausgeloest()
        finally:
            assi.log = original
        self.assertIn("Notbremse-Taste: nichts zu stoppen", eintraege)

    def test_telefonat_beendet(self):
        d = self._dummy_mit_hotkey()
        d.telefonfeld.lage = "verbunden"
        d._telefon_auflegen = lambda: None
        eintraege, original = self._log_aufzeichnen(d)
        try:
            d._auflegen_hotkey_ausgeloest()
        finally:
            assi.log = original
        self.assertIn("Notbremse-Taste: Telefonat beendet", eintraege)


if __name__ == "__main__":
    unittest.main()
