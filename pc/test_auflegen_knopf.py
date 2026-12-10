"""Tests: der Auflegen-Knopf ist ab der Wahl da.

Ursache des Fehlers (8. Dezember): Das Telefonfeld wurde mit
dashboard.ueberlagern() zum Kind des Dashboards. Der Anrufmodus blendet
das Dashboard waehrend eines Anrufs aus - und mit ihm die rote Kachel.

Ohne Netz, ohne Anruf, ohne Ton: Qt offscreen, Attrappen.
"""

import inspect
import os
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget

import assi_anrufmodus as AM
import assi_anruftasten as AT
import assi_hoerer as H
import assi_telefonbild as TB

app = QApplication.instance() or QApplication([])


class _Haus(QMainWindow):
    """Wie das Hauptfenster: Mitte mit Layout, Dashboard, Telefonfeld."""

    def __init__(self, breite, hoehe):
        super().__init__()
        mitte = QWidget()
        self.setCentralWidget(mitte)
        haupt = QVBoxLayout(mitte)
        self.dashboard = QWidget()
        haupt.addWidget(self.dashboard, 5)
        self.feld = TB.TelefonFeld()
        haupt.addWidget(self.feld, 3, Qt.AlignHCenter)
        self.feld.hide()
        self.modus = AM.Anrufmodus([self.dashboard])
        self.feld.belegt.connect(self.modus.an)
        self.feld.leer.connect(self.modus.aus)
        self.resize(breite, hoehe)
        self.show()
        app.processEvents()


def _innen(widget, fenster):
    """Liegt das Widget ganz im Fenster?"""
    p = widget.mapTo(fenster, QPoint(0, 0))
    return (p.x() >= 0 and p.y() >= 0
            and p.x() + widget.width() <= fenster.width()
            and p.y() + widget.height() <= fenster.height())


class KnopfAbDerWahl(unittest.TestCase):

    GROESSEN = ((800, 650), (1920, 1080))

    def test_knopf_sichtbar_ab_wahl_in_beiden_groessen(self):
        for b, h in self.GROESSEN:
            haus = _Haus(b, h)
            haus.feld.waehlt("Handy")
            app.processEvents()
            knopf = haus.feld.knopf_auflegen
            self.assertTrue(knopf.isVisible(), (b, h))
            self.assertFalse(haus.dashboard.isVisible())
            self.assertGreaterEqual(knopf.width(), 120)
            self.assertGreaterEqual(knopf.height(), 120)
            self.assertTrue(_innen(knopf, haus), (b, h))
            haus.close()

    def test_knopf_sichtbar_im_gespraech(self):
        for b, h in self.GROESSEN:
            haus = _Haus(b, h)
            haus.feld.gespraech_laeuft("Handy")
            app.processEvents()
            knopf = haus.feld.knopf_auflegen
            self.assertTrue(knopf.isVisible())
            self.assertTrue(_innen(knopf, haus), (b, h))
            haus.close()

    def test_eingehend_alle_knoepfe_im_fenster(self):
        for b, h in self.GROESSEN:
            haus = _Haus(b, h)
            haus.feld.es_klingelt("Handy")
            app.processEvents()
            for k in (haus.feld.knopf_annehmen, haus.feld.knopf_ablehnen,
                      haus.feld.knopf_anrufbeantworter):
                self.assertTrue(k.isVisible())
                self.assertTrue(_innen(k, haus), (b, h, k.wort))
            haus.close()

    def test_knopf_verdeckt_nichts_und_nichts_verdeckt_ihn(self):
        haus = _Haus(800, 650)
        haus.feld.waehlt("Handy")
        app.processEvents()
        knopf = haus.feld.knopf_auflegen
        mitte = QPoint(knopf.width() // 2, knopf.height() // 2)
        # Das Widget an der Stelle des Knopfes ist der Knopf selbst.
        ziel = haus.childAt(knopf.mapTo(haus, mitte))
        self.assertIs(ziel, knopf)
        haus.close()

    def test_klick_loest_auflegen_aus(self):
        haus = _Haus(800, 650)
        gesehen = []
        haus.feld.auflegen.connect(lambda: gesehen.append(1))
        haus.feld.waehlt("Handy")
        app.processEvents()
        QTest.mouseClick(haus.feld.knopf_auflegen, Qt.LeftButton)
        self.assertEqual(gesehen, [1])
        haus.close()

    def test_enter_auf_dem_knopf_loest_aus(self):
        haus = _Haus(800, 650)
        gesehen = []
        haus.feld.auflegen.connect(lambda: gesehen.append(1))
        haus.feld.waehlt("Handy")
        app.processEvents()
        QTest.keyClick(haus.feld.knopf_auflegen, Qt.Key_Return)
        self.assertEqual(gesehen, [1])
        haus.close()

    def test_knopf_nach_dem_auflegen_weg_und_dashboard_zurueck(self):
        haus = _Haus(800, 650)
        haus.feld.waehlt("Handy")
        app.processEvents()
        haus.feld.vorbei()
        app.processEvents()
        self.assertFalse(haus.feld.knopf_auflegen.isVisible())
        self.assertTrue(haus.dashboard.isVisible())
        haus.close()

    def test_zugaenglicher_name(self):
        haus = _Haus(800, 650)
        self.assertEqual(haus.feld.knopf_auflegen.accessibleName(),
                         "Auflegen")
        haus.feld.waehlt("Handy")
        self.assertIn("Handy",
                      haus.feld.knopf_auflegen.accessibleDescription())
        haus.close()


class Aussehen(unittest.TestCase):

    def test_rot_mit_weisser_schrift_und_hoher_kontrast(self):
        import assi_farben as FARBEN
        self.assertGreaterEqual(
            FARBEN.kontrast(H.SCHRIFT_AUFLEGEN, H.ROT_AUFLEGEN), 7.0)
        self.assertEqual(H.SCHRIFT_AUFLEGEN.lower(), "#ffffff")

    def test_knopf_ist_groesser_als_die_kacheln(self):
        haus = _Haus(1280, 800)
        haus.feld.es_klingelt("Handy")
        haus.feld.gespraech_laeuft("Handy")
        app.processEvents()
        gross = haus.feld.knopf_auflegen.sizeHint()
        klein = haus.feld.knopf_ablehnen.sizeHint()
        self.assertGreater(gross.width(), klein.width() * 1.8)
        self.assertGreater(gross.height(), klein.height() * 1.5)
        haus.close()

    def test_bild_hat_rot_weiss_und_den_hoerer(self):
        haus = _Haus(1280, 800)
        haus.feld.waehlt("Handy")
        app.processEvents()
        bild = haus.feld.knopf_auflegen.grab().toImage()
        rot = weiss = 0
        for y in range(0, bild.height(), 3):
            for x in range(0, bild.width(), 3):
                f = bild.pixelColor(x, y)
                if (f.red(), f.green(), f.blue()) == (0xa8, 0x20, 0x1a):
                    rot += 1
                if (f.red(), f.green(), f.blue()) == (255, 255, 255):
                    weiss += 1
        self.assertGreater(rot, 200)
        # Weisse Pixel gibt es im Hoerer und in der Schrift.
        self.assertGreater(weiss, 60)
        # Der linke Teil (Hoerer) hat weisse Pixel, nicht nur der Text.
        links = sum(1 for y in range(bild.height())
                    for x in range(0, bild.width() // 4)
                    if bild.pixelColor(x, y).red() > 240
                    and bild.pixelColor(x, y).blue() > 240)
        self.assertGreater(links, 40)
        haus.close()

    def test_hoerer_zeichnen_wirft_nie(self):
        from PySide6.QtGui import QImage, QPainter
        bild = QImage(40, 40, QImage.Format_ARGB32)
        maler = QPainter(bild)
        H.hoerer_zeichnen(maler, None)          # kaputt: kein Absturz
        H.hoerer_zeichnen(maler, __import__("PySide6.QtCore",
                                            fromlist=["QRectF"]).QRectF(
            0, 0, 2, 2))                        # zu klein: nichts
        maler.end()


class Aufbau(unittest.TestCase):
    """Zusagen am Quelltext von assi.py."""

    def test_telefonfeld_schwebt_nicht_im_dashboard(self):
        import assi
        quelle = inspect.getsource(assi.Lisa._aufbau)
        i = quelle.index("for _feld in (getattr(self, 'buchfeld'")
        schleife = quelle[i:i + 200]
        self.assertNotIn("telefonfeld", schleife)

    def test_hauptfenster_aktiv_verlangt_sichtbare_kachel(self):
        import assi
        feld = types.SimpleNamespace(
            lage="waehlt",
            knopf_auflegen=types.SimpleNamespace(
                isVisible=lambda: False, width=lambda: 400,
                height=lambda: 150),
            knopf_annehmen=types.SimpleNamespace(
                isVisible=lambda: False, width=lambda: 400,
                height=lambda: 150))
        lisa = types.SimpleNamespace(
            telefonfeld=feld, isVisible=lambda: True,
            isActiveWindow=lambda: True, isMinimized=lambda: False)
        lisa._anruf_kachel_sichtbar = types.MethodType(
            assi.Lisa._anruf_kachel_sichtbar, lisa)
        # Fenster aktiv, aber Kachel unsichtbar: der schwebende Knopf
        # muss kommen.
        self.assertFalse(assi.Lisa._hauptfenster_aktiv(lisa))
        feld.knopf_auflegen.isVisible = lambda: True
        self.assertTrue(assi.Lisa._hauptfenster_aktiv(lisa))
        feld.lage = ""
        self.assertTrue(assi.Lisa._hauptfenster_aktiv(lisa))

    def test_grossanzeige_verdeckt_den_knopf_nicht(self):
        import assi
        gezeigt, verborgen = [], []
        feld = types.SimpleNamespace(lage="gespraech", wer="Handy")
        lisa = types.SimpleNamespace(
            telefonfeld=feld,
            _grossanzeige=types.SimpleNamespace(
                zeigen=lambda t, k="", dringend=False: gezeigt.append((t, k)),
                verbergen=lambda: verborgen.append(1)),
            _telefon_anzeige_text=lambda f: "Gespräch mit\nHandy",
            _grossanzeige_anrufe=lambda: True,
            alarme=types.SimpleNamespace(klingelt_gerade=lambda: False),
            _anruf_kachel_sichtbar=lambda: True)
        assi.Lisa._grossanzeige_aktualisieren(lisa)
        self.assertEqual(gezeigt, [])
        self.assertEqual(verborgen, [1])
        # Steht der Knopf nicht im vorderen Fenster, bleibt die Tafel.
        lisa._anruf_kachel_sichtbar = lambda: False
        assi.Lisa._grossanzeige_aktualisieren(lisa)
        self.assertEqual(gezeigt, [("Gespräch mit\nHandy", "anruf")])

    def test_escape_legt_auf_auch_wenn_sie_spricht(self):
        import assi
        aufgelegt = []
        lisa = types.SimpleNamespace(
            alarme=types.SimpleNamespace(klingelt_gerade=lambda: False),
            stimme=types.SimpleNamespace(beschaeftigt=lambda: True),
            _im_anruf=lambda: True,
            _ausgabe_stoppen=lambda *a: True,
            _telefon_auflegen=lambda: aufgelegt.append(1))
        assi.Lisa._abbrechen(lisa)
        self.assertEqual(aufgelegt, [1])

    def test_ohne_anruf_bleibt_escape_wie_es_war(self):
        import assi
        aufgelegt = []
        lisa = types.SimpleNamespace(
            alarme=types.SimpleNamespace(klingelt_gerade=lambda: False),
            stimme=types.SimpleNamespace(beschaeftigt=lambda: False),
            _im_anruf=lambda: False,
            _einstellungsseite=None, _horcher=None,
            _telefon_auflegen=lambda: aufgelegt.append(1))
        assi.Lisa._abbrechen(lisa)
        self.assertEqual(aufgelegt, [])


class EnterFilter(unittest.TestCase):

    def _taste(self, taste=Qt.Key_Return):
        return QKeyEvent(QEvent.KeyPress, taste, Qt.NoModifier)

    def test_enter_legt_auf_waehrend_eines_anrufs(self):
        gesehen = []
        f = AT.AnrufTasten(lambda: True, lambda: True,
                           lambda: gesehen.append(1))
        for taste in (Qt.Key_Return, Qt.Key_Enter):
            self.assertTrue(f.eventFilter(None, self._taste(taste)))
        self.assertEqual(gesehen, [1, 1])

    def test_ohne_anruf_bleibt_enter_unberuehrt(self):
        gesehen = []
        f = AT.AnrufTasten(lambda: False, lambda: True,
                           lambda: gesehen.append(1))
        self.assertFalse(f.eventFilter(None, self._taste()))
        self.assertEqual(gesehen, [])

    def test_anderes_fenster_aktiv_bleibt_unberuehrt(self):
        gesehen = []
        f = AT.AnrufTasten(lambda: True, lambda: False,
                           lambda: gesehen.append(1))
        self.assertFalse(f.eventFilter(None, self._taste()))
        self.assertEqual(gesehen, [])

    def test_andere_tasten_bleiben_unberuehrt(self):
        gesehen = []
        f = AT.AnrufTasten(lambda: True, lambda: True,
                           lambda: gesehen.append(1))
        self.assertFalse(f.eventFilter(None, self._taste(Qt.Key_A)))
        self.assertEqual(gesehen, [])

    def test_fehler_im_filter_laesst_die_taste_durch(self):
        def kaputt():
            raise RuntimeError("x")
        f = AT.AnrufTasten(kaputt, lambda: True, lambda: None)
        self.assertFalse(f.eventFilter(None, self._taste()))


class Tafel(unittest.TestCase):

    def _hell(self, bild, spalten):
        for y in range(bild.height()):
            for x in spalten:
                f = bild.pixelColor(x, y)
                if f.red() > 200 and f.green() > 200 and f.blue() > 200 \
                        and f.alpha() > 200:
                    return True
        return False

    def test_text_wird_nicht_rechts_abgeschnitten(self):
        import assi_grossanzeige as G
        tafel = G.GrossAnzeige()
        for text in ("Gespräch mit\nHandy",
                     "Gespräch mit\nEin Name der sehr sehr lang ist",
                     "Anruf von\nMaximilian Mustermann-Musterfrau"):
            tafel.zeigen(text)
            app.processEvents()
            bild = tafel.grab().toImage()
            b = bild.width()
            # Links und rechts bleibt ein Rand ohne Schrift.
            self.assertFalse(self._hell(bild, range(int(b * 0.97), b)),
                             text)
            self.assertFalse(self._hell(bild, range(0, int(b * 0.03))),
                             text)
            # Und die Schrift ist da.
            self.assertTrue(self._hell(bild, range(int(b * 0.2),
                                                   int(b * 0.8))), text)
        tafel.close()


class SchwebenderKnopf(unittest.TestCase):

    def test_knopffenster_auflegen_hat_neue_farben(self):
        import assi_knopffenster as K
        self.assertEqual(K.ROT_AUFLEGEN, H.ROT_AUFLEGEN)
        self.assertEqual(K.SCHRIFT_AUFLEGEN.lower(), "#ffffff")

    def test_knopffenster_zeichnet_ohne_fehler(self):
        import assi_knopffenster as K
        fenster = K.KnopfFenster()
        fenster.setze("auflegen", "Gespräch läuft", "Handy",
                      None, 1.0)
        fenster.show()
        app.processEvents()
        bild = fenster.grab().toImage()
        self.assertGreater(bild.width(), 120)
        self.assertGreater(bild.height(), 120)
        fenster.close()


if __name__ == "__main__":
    unittest.main()
