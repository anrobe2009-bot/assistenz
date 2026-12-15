"""Assistenz - die Hilfe auf F1.

Ein kleiner Dialog mit den Tastenkuerzeln und Bedienhinweisen. Der
Text steht in einem fokussierbaren, schreibgeschuetzten Feld: Mit den
Pfeiltasten lesbar, auch ohne Maus. Escape oder Eingabe auf dem Knopf
schliessen.

Farben aus assi_farben, Groessen aus der Schrift und dem Fensterfaktor
(assi_masstab). Keine festen Pixel, keine festen Farben.
"""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QPlainTextEdit, QPushButton,
                               QVBoxLayout)

import assi_farben as FARBEN
import assi_masstab as MASS

_log = logging.getLogger("assistenz.hilfe")

TITEL = "Hilfe"

# (Taste, Wirkung). Die ersten Zeilen sind die Hinweise der
# ausgeblendeten Zeile im Hauptfenster.
KUERZEL = (
    ("Leertaste", "weckt das Programm. Steht ein Knopf oder Schalter im "
                  "Fokus, löst sie diesen aus. Bei einem Anruf nimmt sie "
                  "ihn an oder legt auf."),
    ("Escape", "hält die Ansage an. In den Einstellungen schließt es "
               "zuerst den offenen Bereich und fragt bei ungespeicherten "
               "Änderungen nach."),
    ("F eins", "öffnet diese Hilfe."),
    ("F zwei", "misst das Mikrofon ein."),
    ("F vier", "öffnet die Einstellungen."),
    ("F sechs", "öffnet die Agentenverwaltung."),
    ("F sieben", "beendet die Pause."),
    ("Strg und M", "schaltet das Mikrofon aus oder wieder an."),
    ("Rollen-Taste", "legt bei einem Anruf auf und hält die Ansage an."),
    ("Strg und Q", "beendet das Programm."),
)

BEDIENUNG = (
    "Tab und Umschalt plus Tab wechseln das Bedienelement.",
    "Pfeiltasten wählen in Listen und Auswahlfeldern.",
    "Eingabe oder Leertaste lösen einen Knopf aus.",
    "In den Einstellungen steht das Feld Status ganz unten: Es enthält "
    "die letzte Meldung zum Nachlesen.",
)


def hilfetext():
    zeilen = ["Tastenkürzel"]
    for taste, wirkung in KUERZEL:
        zeilen.append("%s: %s" % (taste, wirkung))
    zeilen.append("")
    zeilen.append("Bedienung")
    zeilen.extend(BEDIENUNG)
    return "\n".join(zeilen)


class Hilfedialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(TITEL)
        self.setAccessibleName(TITEL)
        self.setModal(True)
        faktor = MASS.faktor_von(parent) if parent is not None else 1.0

        aussen = QVBoxLayout(self)
        self.text = QPlainTextEdit(self)
        self.text.setReadOnly(True)
        self.text.setPlainText(hilfetext())
        self.text.setAccessibleName("Tastenkürzel und Bedienhinweise")
        self.text.setAccessibleDescription(
            "Mit den Pfeiltasten lesen. Escape schließt die Hilfe.")
        self.text.setFocusPolicy(Qt.StrongFocus)
        self.text.setTabChangesFocus(True)
        aussen.addWidget(self.text, 1)

        self.schliessen = QPushButton("Schließen", self)
        self.schliessen.setAccessibleName("Schließen")
        self.schliessen.setAutoDefault(True)
        self.schliessen.clicked.connect(self.accept)
        aussen.addWidget(self.schliessen)

        QDialog.setTabOrder(self.text, self.schliessen)
        self._stil_setzen(faktor)
        # Breite und Hoehe aus der Schrift, nicht aus Pixelzahlen.
        metrik = self.text.fontMetrics()
        self.resize(metrik.averageCharWidth() * 70,
                    metrik.lineSpacing() * 22)
        self.text.setFocus()

    def _stil_setzen(self, faktor):
        f = FARBEN.schema()
        px = MASS.px(MASS.TEXT_PX, faktor)
        pad = MASS.px(8, faktor)
        self.setStyleSheet(
            "QDialog { background: %(fenster)s; }"
            "QPlainTextEdit { background: %(feld)s; color: %(text)s;"
            " border: 2px solid %(feld_rand)s; font-size: %(px)dpx; }"
            "QPlainTextEdit:focus { border: %(dicke)dpx solid %(fokus)s; }"
            "QPushButton { background: %(flaeche)s; color: %(text)s;"
            " border: 2px solid %(rand)s; font-size: %(px)dpx;"
            " padding: %(pad)dpx; }"
            "QPushButton:focus { border: %(dicke)dpx solid %(fokus)s; }"
            % {"fenster": f["fenster"], "feld": f["feld"],
               "text": f["text"], "feld_rand": f["feld_rand"],
               "fokus": f["fokus"], "flaeche": f["flaeche"],
               "rand": f["rand"], "px": px, "pad": pad,
               "dicke": max(3, int(f["fokus_dicke"] * faktor))})


def fokus_zurueck(fenster, vorher):
    """Nach einem Dialog: Das Elternfenster wird aktiv, der Fokus geht
    zurueck auf das Element davor (WCAG 2.4.3)."""
    try:
        if fenster is not None:
            fenster.window().activateWindow()
        if vorher is not None:
            vorher.setFocus(Qt.OtherFocusReason)
    except Exception as fehler:
        _log.warning("Fokus zurueck: %s", fehler)


def zeigen(eltern=None):
    """Oeffnet die Hilfe und wartet, bis sie geschlossen wird."""
    try:
        vorher = QApplication.focusWidget()
        dialog = Hilfedialog(eltern)
        dialog.exec()
        dialog.deleteLater()
        fokus_zurueck(eltern, vorher)
        return True
    except Exception as fehler:
        _log.error("Hilfe: %s", fehler)
        return False
