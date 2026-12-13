"""Assistenz - das Statusfeld.

Ein fokussierbares, schreibgeschuetztes Textfeld mit der letzten
Meldung. Name "Status". Wer die Ansage verpasst hat oder keinen Ton
hoert, erreicht es mit Tab und liest es mit den Pfeiltasten (NVDA
liest ein schreibgeschuetztes Textfeld mit Cursor).

Es hat dieselbe Schnittstelle wie ein Label (setText, text), damit
vorhandener Code und Tests weiter funktionieren.
"""

import logging

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QPlainTextEdit, QSizePolicy

import assi_ansage as ANSAGE

_log = logging.getLogger("assistenz.statusfeld")

NAME = "Status"
BESCHREIBUNG = ("Die letzte Meldung. Mit den Pfeiltasten zu lesen, "
                "nicht zu ändern.")


class Statusfeld(QPlainTextEdit):
    """Die letzte Meldung, lesbar und per Tab erreichbar."""

    def __init__(self, parent=None, zeilen=2):
        super().__init__(parent)
        self._zeilen = max(1, int(zeilen))
        self.setReadOnly(True)
        self.setAccessibleName(NAME)
        self.setAccessibleDescription(BESCHREIBUNG)
        self.setObjectName("status")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setTextInteractionFlags(
            Qt.TextSelectableByKeyboard | Qt.TextSelectableByMouse)

    # Label-Schnittstelle
    def setText(self, text):
        self.setPlainText(text or "")

    def text(self):
        return self.toPlainText()

    def sizeHint(self):
        zeile = self.fontMetrics().lineSpacing()
        rand = 2 * self.frameWidth() + int(2 * self.document().documentMargin())
        return QSize(super().sizeHint().width(),
                     zeile * self._zeilen + rand)

    def minimumSizeHint(self):
        return self.sizeHint()

    def changeEvent(self, ereignis):
        super().changeEvent(ereignis)
        self.updateGeometry()

    # Meldungen
    def meldung(self, text):
        self.setText(text)

    def fehler(self, text):
        self.setText(text)

    def verbinden(self):
        """Haengt das Feld an die zentrale Ansage: Jede Ansage und
        jeder Ausfall der Stimme erscheint hier."""
        brucke = ANSAGE.bruecke()
        brucke.neu.connect(self.meldung)
        brucke.fehler.connect(self.fehler)
