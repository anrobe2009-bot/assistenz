"""Tests: Sprachwelle (assi_welle), Pegel (assi_pegel), Einstellung."""
import math
import os
import struct
import tempfile
import unittest
import wave
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

import assi_pegel as P
import assi_welle as W

_app = QApplication.instance() or QApplication([])


class PegelRechnung(unittest.TestCase):
    def test_mikrofon_umrechnung(self):
        self.assertEqual(P.mikrofon_zu_welle(0.0), 0.0)
        self.assertEqual(P.mikrofon_zu_welle(0.0005), 0.0)
        self.assertAlmostEqual(P.mikrofon_zu_welle(0.01), 0.5, places=2)
        self.assertEqual(P.mikrofon_zu_welle(0.5), 1.0)
        self.assertEqual(P.mikrofon_zu_welle("quatsch"), 0.0)

    def test_huellkurve_aus_samples(self):
        leise = [0.0] * 400
        laut = [0.8 * math.sin(i / 3.0) for i in range(400)]
        k = P.huellkurve_aus_samples(leise + laut, 16000, 0.0125)
        self.assertEqual(len(k), 4)
        self.assertEqual(k[0], 0.0)
        self.assertGreater(k[-1], 0.9)
        self.assertEqual(P.huellkurve_aus_samples([], 16000), [])

    def test_huellkurve_aus_datei(self):
        pfad = os.path.join(tempfile.mkdtemp(), "t.wav")
        with wave.open(pfad, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            stille = struct.pack("<h", 0) * 8000
            ton = b"".join(struct.pack("<h", int(12000 * math.sin(i / 4.0)))
                           for i in range(8000))
            w.writeframes(stille + ton)
        k = P.huellkurve_aus_datei(pfad)
        self.assertGreater(len(k), 15)
        self.assertLess(k[2], 0.05)
        self.assertGreater(k[-3], 0.8)
        self.assertEqual(P.huellkurve_aus_datei("/gibt/es/nicht.mp3"), [])


class AusgabePegel(unittest.TestCase):
    def test_nach_zeit_gelesen(self):
        zeit = [100.0]
        a = P.Ausgabepegel(uhr=lambda: zeit[0],
                           lader=lambda pfad: [0.0, 0.5, 1.0, 0.25])
        self.assertIsNone(a.jetzt())
        a.beginn("x.mp3")
        for _ in range(100):           # Ladefaden abwarten
            if a.jetzt() is not None:
                break
            import time
            time.sleep(0.01)
        zeit[0] = 100.0 + P.ANLAUF_SEK + 2.5 * P.SCHRITT_SEK
        self.assertEqual(a.jetzt(), 1.0)
        zeit[0] = 100.0 + P.ANLAUF_SEK + 10 * P.SCHRITT_SEK
        self.assertEqual(a.jetzt(), 0.0)
        a.ende()
        self.assertIsNone(a.jetzt())


class Darstellung(unittest.TestCase):
    def test_modus_fuer_zustand(self):
        self.assertEqual(W.modus_fuer_zustand("hoert"), "hoert")
        for z in ("denkt", "arbeitet", "netz"):
            self.assertEqual(W.modus_fuer_zustand(z), "denkt")
        self.assertEqual(W.modus_fuer_zustand("spricht"), "spricht")
        for z in ("schlaeft", "offen", "fehler", "gespraech", ""):
            self.assertIsNone(W.modus_fuer_zustand(z))

    def test_balken(self):
        h = W.balkenhoehen("hoert", [0.1, 0.9], 0.0, anzahl=7)
        self.assertEqual(h[3], 0.9)           # neuester in der Mitte
        self.assertEqual(h[2], 0.1)
        self.assertEqual(h[1], 0.0)
        d = W.balkenhoehen("denkt", [], 0.4, anzahl=7)
        self.assertTrue(all(0.0 < x < 0.6 for x in d))

    def test_fenster_flags_lage_und_takt(self):
        f = W.WelleFenster(lambda m: 0.5)
        fl = f.windowFlags()
        for flag in (Qt.WindowStaysOnTopHint, Qt.FramelessWindowHint,
                     Qt.WindowTransparentForInput,
                     Qt.WindowDoesNotAcceptFocus):
            self.assertTrue(fl & flag)
        self.assertTrue(f.testAttribute(Qt.WA_TransparentForMouseEvents))
        self.assertFalse(f.ist_aktiv())      # Ruhe: kein Takt
        f.zeige("hoert")
        self.assertTrue(f.ist_aktiv())
        from PySide6.QtGui import QGuiApplication
        s = QGuiApplication.primaryScreen().geometry()
        self.assertAlmostEqual(f.width() / float(s.width()),
                               W.BREITE_ANTEIL, delta=0.01)
        self.assertAlmostEqual(f.geometry().center().x(),
                               s.center().x(), delta=2)
        f.verberge()
        self.assertFalse(f.ist_aktiv())      # weg: kein Takt, kein Fenster
        self.assertFalse(f.isVisible())

    def test_bild_farben(self):
        erwartet = {"hoert": (255, 238, 0), "denkt": (0, 194, 178),
                    "spricht": (255, 159, 26)}
        for modus, rgb in erwartet.items():
            bild = W.bild_rendern(modus, pegel=lambda p: 0.9)
            gefunden = False
            for x in range(0, bild.width(), 3):
                c = QColor(bild.pixel(x, bild.height() // 2))
                if abs(c.red() - rgb[0]) < 8 and abs(c.green() - rgb[1]) < 8 \
                        and abs(c.blue() - rgb[2]) < 8:
                    gefunden = True
                    break
            self.assertTrue(gefunden, modus)
        pfad = os.environ.get("WELLE_BILD")
        if pfad:
            W.bild_rendern("hoert", pegel=lambda p: 0.2 + 0.8 * abs(
                math.sin(p * 14))).save(pfad)

    def test_bild_transparent_mit_weichem_auslauf(self):
        bild = W.bild_rendern("hoert", pegel=lambda _: 0.9,
                             breite=900, hoehe=300)
        mitte = bild.height() // 2
        self.assertEqual(bild.pixelColor(450, 0).alpha(), 0)
        self.assertEqual(bild.pixelColor(10, mitte).alpha(), 0)
        self.assertEqual(bild.pixelColor(890, mitte).alpha(), 0)
        alpha_rand = bild.pixelColor(50, mitte).alpha()
        self.assertGreater(alpha_rand, 0)
        self.assertLess(alpha_rand, bild.pixelColor(150, mitte).alpha())
        self.assertEqual(bild.pixelColor(450, mitte).alpha(), 255)
        self.assertEqual(bild.pixelColor(50, mitte - 40).alpha(), 0)
        self.assertEqual(bild.pixelColor(450, mitte - 40).alpha(), 255)


class Steuerung(unittest.TestCase):
    class Hilfe:
        def __init__(self):
            self.zeilen = []

        def senden(self, zeile, starten=True):
            self.zeilen.append((zeile, starten))
            return True

    def test_wayland_sendet_an_hilfsprozess(self):
        h = self.Hilfe()
        w = W.Welle(hilfe=h, wayland=True, mikro=lambda: 0.4,
                    ausgabe=lambda: None, senden_takt_ms=10)
        w.setze("hoert")
        self.assertEqual(h.zeilen[0], ("welle hoert", True))
        w._pegel_senden()
        self.assertEqual(h.zeilen[-1][0], "pegel 0.40")
        w.setze("spricht")
        w._pegel_senden()                     # Pegel unbekannt
        self.assertEqual(h.zeilen[-1][0], "pegel -1.00")
        w.setze("denkt")
        self.assertFalse(w._pegeltakt.isActive())
        w.setze(None)
        self.assertEqual(h.zeilen[-1], ("welle aus", False))

    def test_freigabe_aus_zeigt_nichts(self):
        h = self.Hilfe()
        w = W.Welle(hilfe=h, wayland=True)
        w.freigeben(False)
        w.setze("hoert")
        self.assertEqual(h.zeilen[-1], ("welle aus", False))
        w.freigeben(True)
        self.assertEqual(h.zeilen[-1], ("welle hoert", True))

    def test_ohne_wayland_eigenes_fenster(self):
        w = W.Welle(wayland=False, mikro=lambda: 0.3)
        w.setze("hoert")
        self.assertTrue(w.fenster.isVisible())
        w.setze(None)
        self.assertFalse(w.fenster.isVisible())
        self.assertFalse(w.fenster.ist_aktiv())

    def test_sperre_verbirgt_eigenes_fenster_bis_zur_freigabe(self):
        w = W.Welle()
        self.addCleanup(w.beenden)
        w.setze("hoert")
        self.assertTrue(w.fenster.isVisible())
        w.sperren(True)
        w.setze("spricht")
        self.assertFalse(w.fenster.isVisible())
        self.assertFalse(w.fenster.ist_aktiv())
        w.sperren(False)
        self.assertTrue(w.fenster.isVisible())


class Hilfsprozess(unittest.TestCase):
    def test_befehle(self):
        import assi_rand_prozess as R
        self.assertEqual(R.befehl_auswerten("welle hoert"),
                         ("welle", "hoert", None))
        self.assertEqual(R.befehl_auswerten("welle aus"),
                         ("welle", "aus", None))
        self.assertEqual(R.befehl_auswerten("pegel 0.5"),
                         ("pegel", 0.5, None))
        self.assertEqual(R.befehl_auswerten("pegel x"), (None, None, None))
        self.assertEqual(R.befehl_auswerten("an #fff mittel")[0], "an")


class Einstellung(unittest.TestCase):
    def _mit(self, rueck):
        import assi_einstellungen as E
        return mock.patch.object(E, "lade_einstellungen",
                                 return_value={"rueckmeldung": rueck})

    def test_arten(self):
        import assi_einstellungen as E
        for art, rahmen, welle in (("welle_rahmen", True, True),
                                   ("nur_welle", False, True),
                                   ("nur_rahmen", True, False),
                                   ("aus", False, False)):
            with self._mit({"anzeige_art": art}):
                self.assertEqual((E.rahmen_an(), E.welle_an()),
                                 (rahmen, welle))

    def test_vorgabe_und_alte_einstellung(self):
        import assi_einstellungen as E
        with self._mit({}):
            self.assertEqual(E.anzeige_art(), "welle_rahmen")
        with self._mit({"rahmen": False}):
            self.assertEqual(E.anzeige_art(), "aus")
        with self._mit({"anzeige_art": "quatsch", "rahmen": True}):
            self.assertEqual(E.anzeige_art(), "welle_rahmen")

    def test_art_mit(self):
        import assi
        self.assertEqual(assi.Lisa._art_mit("welle_rahmen", rahmen=False),
                         "nur_welle")
        self.assertEqual(assi.Lisa._art_mit("aus", welle=True), "nur_welle")
        self.assertEqual(assi.Lisa._art_mit("nur_welle", rahmen=True),
                         "welle_rahmen")

    def test_aufnahme_hat_pegel(self):
        import assi_ohr
        self.assertEqual(assi_ohr.Aufnahme().pegel_jetzt, 0.0)


if __name__ == "__main__":
    unittest.main()
