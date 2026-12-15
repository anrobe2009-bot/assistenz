"""Tests: Tastaturbedienung (WCAG 2.1.1, 2.1.2, 2.4.3): Eingabetaste,
Tab-Reihenfolge mit Auswahlfeldern, Fokus nach Dialogen, Hilfe-Kuerzel.
Nur Offscreen-Pruefung, kein Test mit NVDA oder Orca."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QComboBox, QLineEdit, QWidget)

import assi_bereiche as BEREICHE
import assi_einstellungsbild as BILD
import assi_einstellungsfeld as FELD
import assi_hilfe as HILFE

_APP = QApplication.instance() or QApplication([])


def _fenster_mit(widget):
    fenster = QWidget()
    widget.setParent(fenster)
    fenster.resize(600, 400)
    fenster.show()
    widget.setFocus()
    return fenster


class Eingabetaste(unittest.TestCase):
    def _zaehle(self, widget, taste):
        zahl = []
        fenster = _fenster_mit(widget)
        widget.clicked.connect(lambda *_: zahl.append(1))
        QTest.keyClick(widget, taste)
        fenster.close()
        return len(zahl)

    def test_knopf_loest_mit_eingabe_und_leertaste_aus(self):
        for taste in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.assertEqual(
                self._zaehle(FELD.Knopf("X", "speichern"), taste), 1, taste)

    def test_zurueck_pfeil(self):
        for taste in (Qt.Key_Return, Qt.Key_Space):
            self.assertEqual(self._zaehle(BILD.Zurueck(), taste), 1, taste)

    def test_kachel(self):
        for taste in (Qt.Key_Return, Qt.Key_Space):
            self.assertEqual(
                self._zaehle(BEREICHE.Bereich("e_x", "X", "Satz"), taste),
                1, taste)

    def test_gesperrter_knopf_tut_nichts(self):
        k = FELD.Knopf("X", "speichern")
        k.setEnabled(False)
        self.assertEqual(self._zaehle(k, Qt.Key_Return), 0)


class TabReihenfolge(unittest.TestCase):
    def test_auswahlfeld_ist_in_der_tabfolge(self):
        feld = FELD.Feld("e_test", "Test", "#ffffff")
        zeile = feld.text_feld("a")
        feld.zeile("Name", zeile)
        box = feld.auswahl(["eins", "zwei"])
        feld.zeile("Wahl", box)
        feld.resize(800, 600)
        feld.show()
        liste = BILD.Einstellungsflaeche._fokussierbare(feld)
        self.assertIn(box, liste)
        self.assertIn(zeile, liste)
        # Die Reihenfolge folgt der Lage: Textzeile vor Auswahl.
        self.assertLess(liste.index(zeile), liste.index(box))
        # Das Statusfeld bleibt zuletzt.
        self.assertIs(liste[-1], feld.status)

    def test_alle_bedienelemente_haben_namen(self):
        feld = FELD.Feld("e_test", "Test", "#ffffff")
        feld.zeile("Name", feld.text_feld("a"))
        feld.zeile("Wahl", feld.auswahl(["eins"]))
        feld.zeile("Schalter", feld.kaestchen("Ein"))
        feld.show()
        for w in feld.findChildren(QWidget):
            if (isinstance(w, (QLineEdit, QComboBox))
                    and not w.objectName().startswith("qt_")
                    and w.isVisibleTo(feld)):
                self.assertTrue(w.accessibleName(), type(w).__name__)


class FokusNachDialog(unittest.TestCase):
    def test_nein_gibt_den_fokus_dem_element_davor_zurueck(self):
        feld = FELD.Feld("e_test", "Test", "#ffffff")
        zeile = feld.text_feld("a")
        feld.zeile("Name", zeile)
        feld.resize(800, 600)
        feld.show()
        feld.activateWindow()
        QTest.qWaitForWindowActive(feld)
        feld.merken()
        zeile.setText("neu")
        zeile.setFocus()
        QTimer.singleShot(100, lambda: QTest.keyClick(
            QApplication.activeModalWidget(), Qt.Key_Return))
        self.assertFalse(feld.verwerfen_fragen())
        QTest.qWait(50)
        self.assertIs(QApplication.focusWidget(), zeile)

    def test_hilfe_escape_schliesst_und_fokus_kehrt_zurueck(self):
        fenster = QWidget()
        feld = QLineEdit(fenster)
        fenster.show()
        fenster.activateWindow()
        QTest.qWaitForWindowActive(fenster)
        feld.setFocus()
        QTimer.singleShot(100, lambda: QTest.keyClick(
            QApplication.activeModalWidget(), Qt.Key_Escape))
        self.assertTrue(HILFE.zeigen(fenster))
        self.assertIsNone(QApplication.activeModalWidget())
        QTest.qWait(50)
        self.assertIs(QApplication.focusWidget(), feld)
        fenster.close()

    def test_hilfe_nennt_eingabe_und_mikrofonkuerzel(self):
        text = HILFE.hilfetext()
        self.assertIn("Eingabe", text)
        self.assertIn("Strg und M", text)


if __name__ == "__main__":
    unittest.main()
