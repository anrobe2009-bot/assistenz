"""Assistenz - wer bekommt Leertaste und Escape?

Das Hauptfenster hat zwei Fensterkuerzel: Leertaste (wecken) und
Escape (anhalten). Qt reicht eine solche Taste zuerst an das Kuerzel
weiter und erst dann an das Bedienelement im Fokus. Ein Knopf, der die
Leertaste nie bekam, liess sich nur per Maus ausloesen.

Der Waechter beantwortet die Frage ShortcutOverride (Qt fragt: "Willst
du diese Taste selbst?") fuer die Bedienelemente mit Ja. Dann geht die
Taste als normaler Tastendruck an das Element, und das Kuerzel schweigt.

Leertaste: gehoert dem Bedienelement im Fokus, ausser es ist das
Hauptfenster selbst oder sein Dashboard - oder es klingelt/telefoniert
(dann gilt das Telefon).

Escape: gehoert dem Bedienelement, solange die Einstellungen offen
sind und nichts spricht. Es schliesst zuerst Feld oder Dialog, die
Rueckfrage bei ungespeicherten Aenderungen kommt von dort. Spricht
etwas, haelt das erste Escape die Ansage an (Kuerzel).
"""

import logging

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView,
                               QAbstractSpinBox, QApplication, QComboBox,
                               QLineEdit, QPlainTextEdit, QTextEdit)

_log = logging.getLogger("assistenz.tastenregel")

_TEXTFELDER = (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)


def element_hat_taste(taste, fokus, *, haupt, dashboard=None,
                      einstellungen=None, telefon_aktiv=False,
                      spricht=False):
    """True, wenn das Bedienelement im Fokus die Taste selbst behalten
    soll (das Fensterkuerzel also schweigt)."""
    if fokus is None or fokus is haupt or fokus is dashboard:
        return False
    try:
        if fokus.window() is not haupt:
            return False
    except Exception as fehler:
        _log.warning("Fokus ohne Fenster: %s", fehler)
        return False
    if taste == Qt.Key_Space:
        if telefon_aktiv and not isinstance(fokus, _TEXTFELDER):
            return False
        return True
    if taste == Qt.Key_Escape:
        if spricht or einstellungen is None:
            return False
        try:
            return bool(einstellungen is fokus
                        or einstellungen.isAncestorOf(fokus))
        except Exception as fehler:
            _log.warning("Escape-Pruefung: %s", fehler)
            return False
    return False


class Tastenwaechter(QObject):
    """Beantwortet ShortcutOverride fuer das Hauptfenster."""

    def __init__(self, haupt, dashboard_fn=None, einstellungen_fn=None,
                 telefon_fn=None, spricht_fn=None):
        super().__init__(haupt)
        self._haupt = haupt
        self._dashboard = dashboard_fn or (lambda: None)
        self._einstellungen = einstellungen_fn or (lambda: None)
        self._telefon = telefon_fn or (lambda: False)
        self._spricht = spricht_fn or (lambda: False)

    def einhaengen(self):
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def aushaengen(self):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def eventFilter(self, objekt, ereignis):
        if ereignis.type() != QEvent.ShortcutOverride:
            return False
        try:
            if ereignis.key() not in (Qt.Key_Space, Qt.Key_Escape):
                return False
            if element_hat_taste(
                    ereignis.key(), QApplication.focusWidget(),
                    haupt=self._haupt, dashboard=self._dashboard(),
                    einstellungen=self._einstellungen(),
                    telefon_aktiv=bool(self._telefon()),
                    spricht=bool(self._spricht())):
                ereignis.accept()
                return True
        except Exception as fehler:
            _log.error("Tastenwaechter: %s", fehler)
        return False
