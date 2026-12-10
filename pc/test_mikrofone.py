"""Tests: Mikrofonbereich (Liste, Pegelstufen, Wahl nach Name,
Mikrofon finden, nicht messbare Geraete).

Ohne Mikrofon, ohne Netz, ohne Whisper: Geraeteliste, Strome und
Hauptfenster sind Attrappen. Namen sind erfunden. Es wird kein Ton
gespeichert.
"""

import logging
import os
import sys
import types
import unittest

# Vor allen anderen Importen: Die Tests sollen die echte assi_fehler.log
# nicht beruehren.
_LOGGER = logging.getLogger("assistenz")
_LOGGER_WAR_AUS = _LOGGER.disabled
_LOGGER.disabled = True

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import assi_mikrofone as M


def tearDownModule():
    _LOGGER.disabled = _LOGGER_WAR_AUS


def _quelle(name, beschr, serial="", **rest):
    q = {"name": name, "description": beschr, "properties": {}}
    if serial:
        q["properties"]["device.serial"] = serial
    q.update(rest)
    return q


QUELLEN = [
    _quelle("alsa_output.x.monitor", "Monitor of Lautsprecher",
            monitor_source="alsa_output.x"),
    _quelle("alsa_input.usb.mono", "Sennheiser Test Mono", "SER1"),
    _quelle("alsa_input.usb.stereo", "Sennheiser Test Stereo", "SER1"),
    _quelle("alsa_input.pci.analog", "Onboard Analog", "PCI"),
    _quelle("", "Ohne Namen"),
    _quelle("alsa_input.kamera", "Kamera Mono", "CAM"),
]


class ListeTest(unittest.TestCase):
    def test_linux_filter(self):
        liste = M.filtern_linux(QUELLEN, "alsa_input.usb.stereo")
        namen = [m.name for m in liste]
        self.assertNotIn("Monitor of Lautsprecher", namen)
        self.assertNotIn("Ohne Namen", namen)
        # Dieselbe Hardware nur einmal; der Systemstandard gewinnt.
        self.assertEqual(sum(n.startswith("Sennheiser") for n in namen), 1)
        self.assertIn("Sennheiser Test Stereo", namen)
        self.assertEqual(len(liste), 3)
        standard = [m for m in liste if m.standard]
        self.assertEqual([m.name for m in standard],
                         ["Sennheiser Test Stereo"])

    def test_linux_ungueltige_eintraege(self):
        self.assertEqual(M.filtern_linux(None), [])
        self.assertEqual(M.filtern_linux([{"name": "x"}, {}]), [])

    def test_windows_filter(self):
        sd_liste = [
            {"name": "Mikrofon (Sennheiser Profile)",
             "max_input_channels": 1},
            {"name": "Mikrofon (Sennheiser Profile)",
             "max_input_channels": 2},       # zweite Schnittstelle
            {"name": "Lautsprecher (Sennheiser Profile)",
             "max_input_channels": 0},       # Ausgabe
            {"name": "Stereomix (Realtek)", "max_input_channels": 2},
            {"name": "", "max_input_channels": 1},
            {"name": "Mikrofon (USB Kamera)", "max_input_channels": 1},
        ]
        liste = M.filtern_windows(sd_liste, "Mikrofon (USB Kamera)")
        self.assertEqual([m.name for m in liste],
                         ["Sennheiser Profile", "USB Kamera"])
        self.assertEqual([m.standard for m in liste], [False, True])


class StufeTest(unittest.TestCase):
    def test_grenzen(self):
        self.assertEqual(M.stufe(0.0)[1:], ("still", "grau"))
        self.assertEqual(M.stufe(M.STILL_RMS - 1e-6)[1:],
                         ("still", "grau"))
        self.assertEqual(M.stufe(M.STILL_RMS)[1:], ("Sprache", "gruen"))
        self.assertEqual(M.stufe(0.018)[1:], ("Sprache", "gruen"))
        self.assertEqual(M.stufe(M.ZU_LAUT_RMS)[1:],
                         ("zu laut", "orange"))
        # Uebersteuert: Spitze am Anschlag, auch bei kleinem Mittel.
        self.assertEqual(M.stufe(0.05, 1.0)[1:], ("zu laut", "orange"))

    def test_prozent(self):
        self.assertEqual(M.prozent(0.0), 0)
        self.assertEqual(M.prozent(1.0), 100)
        self.assertEqual(M.prozent(0.001), 0)     # minus 60 dB
        self.assertEqual(M.prozent(0.01), 33)     # minus 40 dB
        self.assertTrue(0 <= M.stufe(0.5)[0] <= 100)

    def test_farben_haben_genug_kontrast(self):
        for name, farbe in M.FARBEN.items():
            self.assertGreaterEqual(M.kontrast(farbe, M.GRUND), 4.5, name)
        self.assertEqual(set(M.FARBEN), set(M.WORTE))
        # Farbe nie allein: jedes Wort ist verschieden.
        self.assertEqual(len(set(M.WORTE.values())), 3)


class WahlTest(unittest.TestCase):
    LISTE = [M.Mikrofon("k1", "Sennheiser Test"),
             M.Mikrofon("k2", "Onboard Analog", True)]

    def test_nach_kennung_und_name(self):
        self.assertEqual(M.aufloesen(("alt", "k2"), self.LISTE)[0].name,
                         "Onboard Analog")
        self.assertEqual(
            M.aufloesen(("sennheiser test", ""), self.LISTE)[0].kennung,
            "k1")

    def test_nichts_gespeichert(self):
        self.assertEqual(M.aufloesen(("", ""), self.LISTE), (None, ""))

    def test_abgesteckt_faellt_auf_standard_zurueck_und_sagt_es(self):
        m, satz = M.aufloesen(("Weg Mikro", "kx"), self.LISTE)
        self.assertIsNone(m)
        self.assertIn("Weg Mikro", satz)
        self.assertIn("Standardmikrofon", satz)

    def test_speichern_und_neu_aufloesen(self):
        speicher = {}
        orig = (M.gewaehlt_lesen, M.liste_holen)
        env_vorher = os.environ.get("PULSE_SOURCE")
        try:
            M.liste_holen = lambda: list(self.LISTE)
            M.gewaehlt_lesen = lambda: ("Sennheiser Test", "k1")
            m = M.neu_aufloesen()
            self.assertEqual(m.kennung, "k1")
            if M.LINUX:
                self.assertEqual(os.environ.get("PULSE_SOURCE"), "k1")
                self.assertEqual(M.sd_geraet(), (True, "pulse"))
            M.gewaehlt_lesen = lambda: ("Weg", "kx")
            self.assertIsNone(M.neu_aufloesen())
            self.assertEqual(M.sd_geraet(), (False, None))
            self.assertNotIn("PULSE_SOURCE", os.environ)
        finally:
            M.gewaehlt_lesen, M.liste_holen = orig
            if env_vorher is None:
                os.environ.pop("PULSE_SOURCE", None)
            else:
                os.environ["PULSE_SOURCE"] = env_vorher
            M.neu_aufloesen()


class FindenAuswertungTest(unittest.TestCase):
    MIKS = [M.Mikrofon("a", "Eins"), M.Mikrofon("b", "Zwei"),
            M.Mikrofon("c", "Drei")]

    def test_eindeutig(self):
        art, namen, satz = M.finden_auswerten(
            {"a": 0.020, "b": 0.004, "c": None}, self.MIKS)
        self.assertEqual((art, namen), ("eins", ["Eins"]))
        self.assertEqual(satz, "Das Mikrofon Eins hört dich am "
                               "besten.")

    def test_zwei_fast_gleich(self):
        art, namen, satz = M.finden_auswerten(
            {"a": 0.020, "b": 0.016, "c": 0.004}, self.MIKS)
        self.assertEqual(art, "mehrere")
        self.assertEqual(namen, ["Eins", "Zwei"])
        self.assertTrue(satz.startswith("Mehrere Mikrofone hören dich"))

    def test_abstand_genau_beim_faktor(self):
        # 0,020 / 1,5 = 0,01333: knapp darunter ist eindeutig.
        art, _, _ = M.finden_auswerten(
            {"a": 0.020, "b": 0.0133, "c": 0.0}, self.MIKS)
        self.assertEqual(art, "eins")

    def test_stille(self):
        art, namen, satz = M.finden_auswerten(
            {"a": 0.001, "b": 0.0005, "c": None}, self.MIKS)
        self.assertEqual((art, namen), ("nichts", []))
        self.assertIn("eingeschaltet", satz)

    def test_alle_nicht_messbar(self):
        art, _, _ = M.finden_auswerten({"a": None, "b": None}, self.MIKS)
        self.assertEqual(art, "nichts")


class MessgruppeTest(unittest.TestCase):
    def test_nicht_messbares_geraet_stoert_die_anderen_nicht(self):
        geschlossen = []

        def quelle(m):
            if m.kennung == "kaputt":
                raise OSError("belegt")
            try:
                while True:
                    yield (0.02, 0.1)
            finally:
                geschlossen.append(m.kennung)

        miks = [M.Mikrofon("gut", "Gut"), M.Mikrofon("kaputt", "Kaputt")]
        g = M.Messgruppe(miks, quelle)
        g.starten()
        import time
        for _ in range(50):
            stand = g.stand()
            if stand["gut"]["rms"] > 0 and not stand["kaputt"]["messbar"]:
                break
            time.sleep(0.02)
        stand = g.stand()
        self.assertTrue(stand["gut"]["messbar"])
        self.assertAlmostEqual(stand["gut"]["rms"], 0.02)
        self.assertFalse(stand["kaputt"]["messbar"])
        g.stoppen()
        # Alle Stroeme sind zu (finally im Erzeuger gelaufen).
        self.assertEqual(geschlossen, ["gut"])
        self.assertFalse(g.laeuft())

    def test_sammeln_gibt_mittel_und_none(self):
        def quelle(m):
            if m.kennung == "weg":
                raise OSError("weg")
            while True:
                yield (0.02, 0.1)
        miks = [M.Mikrofon("gut", "Gut"), M.Mikrofon("weg", "Weg")]
        g = M.Messgruppe(miks, quelle)
        g.sammeln_start()
        g.starten()
        import time
        time.sleep(0.2)
        werte = g.sammeln_ende()
        g.stoppen()
        self.assertAlmostEqual(werte["gut"], 0.02, places=3)
        self.assertIsNone(werte["weg"])


class _Host:
    def __init__(self):
        self.gesagt, self.ereignisse, self.ja_nein = [], [], []
        self.stimme = types.SimpleNamespace(
            sprich=lambda t: self.gesagt.append(t),
            abbrechen=lambda: None)
        self._nachlauf = types.SimpleNamespace(stop=lambda: None)
        self._im_nachlauf = self._hatte_gespraech = True
        self._weckwort_test = None
        self._mikrofontest = None

    def zustand(self, *a, **k):
        pass

    def _lauschen_stoppen(self):
        self.ereignisse.append("aus")

    def _lauschen_starten(self):
        self.ereignisse.append("an")

    def _warte_auf_stille_dann(self, f, hoechstens_ms=None):
        f()

    def _ja_nein_erwarten(self, cb):
        self.ja_nein.append(cb)

    def _mikrofon_gewechselt(self):
        self.ereignisse.append("gewechselt")


class _Gruppe:
    def __init__(self, pegel):
        self.pegel = pegel

    def sammeln_start(self):
        pass

    def sammeln_ende(self):
        return self.pegel


class FindenAblaufTest(unittest.TestCase):
    MIKS = [M.Mikrofon("a", "Eins"), M.Mikrofon("b", "Zwei")]

    def _lauf(self, pegel):
        h = _Host()
        gespeichert = []
        orig = M.neu_aufloesen
        M.neu_aufloesen = lambda: None
        try:
            f = M.Finden(h, _Gruppe(pegel), self.MIKS,
                         zeit=lambda s, fn: fn(),
                         speichern=lambda m: gespeichert.append(m.name),
                         ton=lambda: None)
            f.starten()
            return h, gespeichert
        finally:
            M.neu_aufloesen = orig

    def test_eindeutig_speichert_nur_nach_ja(self):
        h, gespeichert = self._lauf({"a": 0.02, "b": 0.003})
        self.assertEqual(h.gesagt[0], M.SATZ_ANSAGE)
        self.assertIn("Das Mikrofon Eins hört dich am besten.",
                      h.gesagt[-1])
        self.assertTrue(h.gesagt[-1].endswith(M.SATZ_FRAGE))
        self.assertEqual(gespeichert, [])
        orig = M.neu_aufloesen
        M.neu_aufloesen = lambda: None
        try:
            self.assertIn("Gut", h.ja_nein[0](False))
            self.assertEqual(gespeichert, [])
            h.ja_nein[0](True)
        finally:
            M.neu_aufloesen = orig
        self.assertEqual(gespeichert, ["Eins"])
        self.assertIn("gewechselt", h.ereignisse)

    def test_zwei_fast_gleich_keine_frage(self):
        h, gespeichert = self._lauf({"a": 0.02, "b": 0.018})
        self.assertTrue(h.gesagt[-1].startswith("Mehrere Mikrofone"))
        self.assertEqual(h.ja_nein, [])
        self.assertEqual(h.ereignisse[-1], "an")

    def test_stille(self):
        h, gespeichert = self._lauf({"a": 0.0005, "b": 0.0004})
        self.assertEqual(h.gesagt[-1], M.SATZ_NICHTS)
        self.assertEqual(h.ja_nein, [])
        self.assertEqual(gespeichert, [])
        self.assertIsNone(h._weckwort_test)

    def test_weckwort_ist_waehrenddessen_aus_und_danach_an(self):
        h, _ = self._lauf({"a": 0.0, "b": 0.0})
        self.assertEqual(h.ereignisse[0], "aus")
        self.assertEqual(h.ereignisse[-1], "an")


class FeldTest(unittest.TestCase):
    def test_zeilen_balken_und_aufraeumen(self):
        from PySide6.QtGui import QFontMetrics
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        import assi_feld_mikrofon as F
        miks = [M.Mikrofon("a", "Eins", True), M.Mikrofon("b", "Zwei")]
        geschlossen = []

        def quelle(m):
            try:
                while True:
                    yield ((0.02, 0.1) if m.kennung == "a" else (0.0, 0.0))
            finally:
                geschlossen.append(m.kennung)

        feld = F.FeldMikrofon("#c4ccd6", liste=lambda: list(miks),
                              quelle=quelle)
        feld.skalieren(1.8)
        feld.show()
        app.processEvents()
        self.assertEqual(len([z for z in feld._zeilen if "balken" in z]), 2)
        z = feld._zeilen[0]
        zeile = QFontMetrics(z["balken"].font()).height()
        self.assertGreaterEqual(z["balken"].height(), 2 * zeile)
        self.assertEqual(z["balken"].accessibleName(), "Pegel Eins")
        self.assertIn("Systemstandard", z["name"].text())
        self.assertEqual(z["knopf"].accessibleName(),
                         "Dieses Mikrofon verwenden: Eins")
        self.assertTrue(feld.gruppe.laeuft())
        import time
        for _ in range(30):
            app.processEvents()
            feld._aktualisieren()
            if "Sprache" in z["wert"].text():
                break
            time.sleep(0.05)
        self.assertIn("Sprache", z["wert"].text())
        self.assertIn("Prozent", z["wert"].text())
        # Verlassen: alle Stroeme zu.
        feld.hide()
        app.processEvents()
        self.assertIsNone(feld.gruppe)
        self.assertEqual(sorted(geschlossen), ["a", "b"])

    def test_waehlen_speichert_den_namen(self):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        import assi_feld_mikrofon as F
        miks = [M.Mikrofon("a", "Eins"), M.Mikrofon("b", "Zwei")]
        gespeichert = []
        origs = (M.gewaehlt_speichern, M.neu_aufloesen)
        M.gewaehlt_speichern = lambda m: gespeichert.append(
            (m.name, m.kennung))
        M.neu_aufloesen = lambda: None
        try:
            feld = F.FeldMikrofon("#c4ccd6", liste=lambda: list(miks),
                                  quelle=lambda m: iter(()))
            sagen = []
            feld.sagen.connect(sagen.append)
            feld._zeilen[1]["knopf"].click()
            self.assertEqual(gespeichert, [("Zwei", "b")])
            self.assertEqual(sagen[-1], "Ich nutze jetzt Zwei.")
        finally:
            M.gewaehlt_speichern, M.neu_aufloesen = origs


class GeraetTest(unittest.TestCase):
    def test_geraet_folgt_der_wahl_mit_rueckfall(self):
        import assi_ohr as OHR
        orig = M.sd_geraet
        try:
            M.sd_geraet = lambda: (True, "pulse")
            self.assertEqual(OHR._geraet(), "pulse")
            M.sd_geraet = lambda: (False, None)
            self.assertEqual(OHR._geraet(), OHR.MIKROFON)

            def kaputt():
                raise RuntimeError("x")
            M.sd_geraet = kaputt
            self.assertEqual(OHR._geraet(), OHR.MIKROFON)
        finally:
            M.sd_geraet = orig


if __name__ == "__main__":
    unittest.main()
