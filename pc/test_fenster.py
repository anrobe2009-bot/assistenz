"""Tests: Massstab aus der Fenstergroesse und Fenster merken.

Ohne Bildschirm (Qt offscreen), ohne Mikrofon, ohne Netz. Die
einstellungen.json ist eine temporaere Datei; die echte wird nie
gelesen oder geschrieben.
"""

import logging
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
logging.getLogger("assistenz").disabled = True

import assi_fenster as F
import assi_masstab as M


class MasstabTest(unittest.TestCase):
    def test_basis_ist_faktor_eins(self):
        self.assertEqual(M.faktor_fuer(960, 720), 1.0)

    def test_die_kleinere_seite_gewinnt(self):
        self.assertAlmostEqual(M.faktor_fuer(1920, 720), 1.0)
        self.assertAlmostEqual(M.faktor_fuer(960, 1440), 1.0)
        self.assertAlmostEqual(M.faktor_fuer(1920, 1440), 2.0)

    def test_grenzen(self):
        self.assertEqual(M.faktor_fuer(10, 10), M.MIN_FAKTOR)
        self.assertEqual(M.faktor_fuer(9000, 9000), M.MAX_FAKTOR)
        # Die kleinste Fenstergroesse ergibt genau die Untergrenze.
        self.assertAlmostEqual(
            M.faktor_fuer(M.MIN_BREITE, M.MIN_HOEHE), M.MIN_FAKTOR)
        self.assertEqual(M.faktor_fuer(None, None), 1.0)

    def test_alle_quellen_sind_eine(self):
        import assi_farben as FARBEN
        for g in ((640, 480), (1280, 960), (2560, 1440), (2400, 600)):
            self.assertEqual(FARBEN.faktor_fuer(*g),
                             M.faktor_fuer(*g))

    def test_px_waechst_proportional(self):
        self.assertEqual(M.px(20, 1.0), 20)
        self.assertEqual(M.px(20, 2.0), 40)
        self.assertGreaterEqual(M.px(0.1, 0.5), 1)

    def test_schrift_in_pixeln_nicht_in_punkten(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import assi_einstellungsfeld as FELD
        f1 = FELD.schrift(1.0)
        f2 = FELD.schrift(2.0)
        self.assertEqual(f1.pixelSize(), M.TEXT_PX)
        self.assertEqual(f2.pixelSize(), 2 * M.TEXT_PX)
        self.assertEqual(f1.pointSize(), -1)   # keine Punktgroesse


BILD = [(0, 0, 1920, 1080)]
ZWEI = [(0, 0, 1920, 1080), (1920, 0, 1280, 1024)]


class RechnungTest(unittest.TestCase):
    def test_ohne_werte_standard_zentriert(self):
        e = F.wiederherstellung(None, BILD)
        self.assertEqual((e["breite"], e["hoehe"]), (960, 720))
        self.assertEqual((e["x"], e["y"]), (480, 180))
        self.assertFalse(e["maximiert"])
        self.assertEqual(e["grund"], "standard")
        # Faktor beim ersten Start: 1,0.
        self.assertEqual(M.faktor_fuer(e["breite"], e["hoehe"]), 1.0)

    def test_gespeichert_wird_wiederhergestellt(self):
        e = F.wiederherstellung(
            {"breite": 1200, "hoehe": 800, "x": 100, "y": 50,
             "maximiert": True}, BILD)
        self.assertEqual((e["breite"], e["hoehe"], e["x"], e["y"]),
                         (1200, 800, 100, 50))
        self.assertTrue(e["maximiert"])
        self.assertEqual(e["grund"], "gespeichert")

    def test_position_auf_abgestecktem_bildschirm_faellt_zurueck(self):
        e = F.wiederherstellung(
            {"breite": 1000, "hoehe": 700, "x": 2500, "y": 100}, BILD)
        self.assertEqual(e["grund"], "bildschirm_weg")
        self.assertEqual((e["breite"], e["hoehe"]), (960, 720))
        self.assertFalse(e["maximiert"])
        # Auf dem zweiten Bildschirm ist es noch gueltig.
        e = F.wiederherstellung(
            {"breite": 1000, "hoehe": 700, "x": 2500, "y": 100}, ZWEI)
        self.assertEqual(e["grund"], "gespeichert")

    def test_titelleiste_bleibt_unter_dem_rand(self):
        # y = -3 stand am 17.10.2026 in der Datei (Wegrutschen nach oben).
        e = F.wiederherstellung(
            {"breite": 960, "hoehe": 644, "x": 180, "y": -3}, BILD)
        self.assertEqual(e["grund"], "gespeichert")
        self.assertGreaterEqual(e["y"], F.TITELLEISTE)
        e = F.wiederherstellung(
            {"breite": 960, "hoehe": 644, "x": 180, "y": 90}, BILD)
        self.assertEqual(e["y"], 90)

    def test_kaum_sichtbar_gilt_als_weg(self):
        # Nur 50 Pixel ragen noch in den Bildschirm.
        e = F.wiederherstellung(
            {"breite": 1000, "hoehe": 700, "x": 1870, "y": 100}, BILD)
        self.assertEqual(e["grund"], "bildschirm_weg")

    def test_wayland_nur_groesse(self):
        e = F.wiederherstellung(
            {"breite": 1100, "hoehe": 800, "x": 100, "y": 50,
             "maximiert": False}, BILD, wayland=True)
        self.assertEqual((e["breite"], e["hoehe"]), (1100, 800))
        self.assertIsNone(e["x"])
        self.assertIsNone(e["y"])
        self.assertEqual(e["grund"], "wayland")

    def test_zu_klein_und_zu_gross_wird_begrenzt(self):
        e = F.wiederherstellung(
            {"breite": 100, "hoehe": 100, "x": 10, "y": 10}, BILD)
        self.assertEqual((e["breite"], e["hoehe"]),
                         (M.MIN_BREITE, M.MIN_HOEHE))
        e = F.wiederherstellung(
            {"breite": 9000, "hoehe": 9000, "x": 0, "y": 0}, BILD)
        self.assertEqual((e["breite"], e["hoehe"]), (1920, 1080))

    def test_kaputte_werte(self):
        for kaputt in ({"breite": "x"}, {"hoehe": 1}, 5, [], ""):
            e = F.wiederherstellung(kaputt, BILD)
            self.assertEqual(e["grund"], "standard")


class MerkenTest(unittest.TestCase):
    """Neustart-Attrappe: zwei Fenster nacheinander, eine temporaere
    einstellungen.json dazwischen."""

    def setUp(self):
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        import assi_einstellungen as E
        self.E = E
        self.ordner = tempfile.mkdtemp()
        self.alt = E.EINSTELLUNGEN_DATEI
        E.EINSTELLUNGEN_DATEI = os.path.join(self.ordner,
                                             "einstellungen.json")

    def tearDown(self):
        self.E.EINSTELLUNGEN_DATEI = self.alt

    def _merker(self, fenster, wayland=False):
        return F.FensterMerker(
            fenster, bildschirme_fn=lambda: [(0, 0, 3000, 2000)],
            wayland_fn=lambda: wayland)

    def test_groesse_und_lage_ueberleben_den_neustart(self):
        from PySide6.QtWidgets import QWidget
        w1 = QWidget()
        m1 = self._merker(w1)
        erste = m1.wiederherstellen()
        self.assertEqual(erste["grund"], "standard")
        w1.show()
        w1.resize(1234, 876)
        w1.move(210, 130)
        self.app.processEvents()
        lage1 = (w1.x(), w1.y())
        self.assertTrue(m1.speichern())
        w1.close()
        daten = F.lesen()
        self.assertEqual((daten["breite"], daten["hoehe"]), (1234, 876))

        w2 = QWidget()
        m2 = self._merker(w2)
        zweite = m2.wiederherstellen()
        self.assertEqual(zweite["grund"], "gespeichert")
        self.assertEqual((w2.width(), w2.height()), (1234, 876))
        # Dieselbe Lage - und nach noch einem Neustart kein Wegrutschen.
        w2.show()
        self.app.processEvents()
        self.assertEqual((w2.x(), w2.y()), lage1)
        m2.speichern()
        w2.close()
        w3 = QWidget()
        self._merker(w3).wiederherstellen()
        w3.show()
        self.app.processEvents()
        self.assertEqual((w3.x(), w3.y()), lage1)
        w3.close()

    def test_entprellt_gespeichert(self):
        from PySide6.QtWidgets import QWidget
        w = QWidget()
        m = self._merker(w)
        gespeichert = []
        m._schreiben = lambda werte: gespeichert.append(werte) or True
        for _ in range(20):          # Ziehen: viele Aenderungen
            m.geaendert()
        self.assertEqual(gespeichert, [])    # noch nichts
        self.assertTrue(m._takt.isActive())
        m.speichern()                        # Schliessen: sofort
        self.assertEqual(len(gespeichert), 1)
        self.assertFalse(m._takt.isActive())

    def test_waehrend_wiederherstellung_wird_nichts_vorgemerkt(self):
        from PySide6.QtWidgets import QWidget
        w = QWidget()
        m = self._merker(w)
        m._wiederherstellend = True
        m.geaendert()
        self.assertFalse(m._takt.isActive())

    def test_maximiert_wird_gemerkt(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QWidget
        w = QWidget()
        m = self._merker(w)
        m.wiederherstellen()
        w.resize(900, 700)
        w.setWindowState(w.windowState() | Qt.WindowMaximized)
        m.speichern()
        daten = F.lesen()
        self.assertTrue(daten["maximiert"])
        # Gemerkt ist die normale Groesse, nicht der ganze Bildschirm.
        self.assertEqual((daten["breite"], daten["hoehe"]), (900, 700))
        w2 = QWidget()
        self._merker(w2).wiederherstellen()
        self.assertTrue(w2.windowState() & Qt.WindowMaximized)

    def test_wayland_setzt_die_position_nicht(self):
        from PySide6.QtWidgets import QWidget
        F.schreiben({"breite": 1000, "hoehe": 800, "x": 321, "y": 123,
                     "maximiert": False})
        w = QWidget()
        w.move(5, 6)
        erg = self._merker(w, wayland=True).wiederherstellen()
        self.assertEqual(erg["grund"], "wayland")
        self.assertEqual((w.width(), w.height()), (1000, 800))
        self.assertEqual((w.x(), w.y()), (5, 6))


class EinbauTest(unittest.TestCase):
    """Das Hauptfenster benutzt den Massstab und merkt sich die Groesse."""

    def test_lisa_hat_kleinste_groesse_und_merker(self):
        import inspect
        import assi
        quelle = inspect.getsource(assi.Lisa.__init__)
        self.assertIn("MIN_BREITE", quelle)
        self.assertIn("FensterMerker", quelle)
        self.assertIn("faktor_fuer",
                      inspect.getsource(assi.Lisa._zoomfaktor))
        for methode in (assi.Lisa.resizeEvent, assi.Lisa.moveEvent,
                        assi.Lisa.changeEvent):
            self.assertIn("_fenster_merker",
                          inspect.getsource(methode))
        self.assertIn("_fenster_merker.speichern",
                      inspect.getsource(assi.Lisa.closeEvent))
        quelle = inspect.getsource(assi.Lisa._fenster_verbergen)
        self.assertIn("_fenster_merker", quelle)
        self.assertIn("merker.speichern()", quelle)


if __name__ == "__main__":
    unittest.main()
