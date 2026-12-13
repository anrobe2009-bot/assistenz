"""Assistenz - das Taskleistensymbol.

WAS ES TUT

Im Alltag gibt es kein sichtbares Fenster. Sichtbar bleibt nur
dieses Symbol im Infobereich der Taskleiste. Linksklick oeffnet
die Einstellungen, Rechtsklick zeigt ein Menue mit denselben
Einstellungen, dem Mikrofon-Schalter und Beenden.

WARUM EIN GEZEICHNETES BILD

Im Projekt lag kein Symbol bereit, und ein fremdes Icon waere kein
eigenes Bild. Der goldene Ring auf dunklem Grund gehoert schon zum
Dashboard - Gold hat auf Dunkelblau den staerksten Kontrast, auch
in der kleinen Groesse der Taskleiste.

GESPROCHEN WIRD NICHT HIER

Diese Datei spricht nicht selbst. Sie meldet nur, was gewaehlt
wurde - der Assistent entscheidet, was er dazu sagt und ob gerade
telefoniert wird und geschwiegen werden muss.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QIcon, QPainter,
                           QPixmap)
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

import assi_einstellungen as E

from assi_ohr import log
from assi_version import SCHILD


def _tooltip():
    return f"Assistenz, {E.weckwort()} - {SCHILD}"


HG = "#0a0f14"
RING = "#ffd166"


def symbol(farbe=None):
    """Zeichnet das Taskleistensymbol: ein grosses dunkles A auf
    goldener Scheibe (oder in der Zustandsfarbe, siehe zustand_faerben). Dunkel auf Gold hat den staerksten Kontrast und
    der Buchstabe bleibt auch in der kleinen Groesse erkennbar."""
    groesse = 256
    bild = QPixmap(groesse, groesse)
    bild.fill(Qt.transparent)

    maler = QPainter(bild)
    maler.setRenderHint(QPainter.Antialiasing, True)
    maler.setRenderHint(QPainter.TextAntialiasing, True)

    maler.setPen(Qt.NoPen)
    maler.setBrush(QColor(farbe or RING))
    maler.drawEllipse(4, 4, groesse - 8, groesse - 8)

    schrift = QFont("Segoe UI")
    schrift.setBold(True)
    schrift.setPixelSize(int(groesse * 0.74))
    maler.setFont(schrift)
    maler.setPen(QColor(HG))
    maler.drawText(bild.rect(), Qt.AlignCenter, "A")

    maler.end()
    return QIcon(bild)

class Symbol(QSystemTrayIcon):
    """Das Taskleistensymbol samt Menue.

    Der Menuepunkt Einstellungen oeffnet sie immer. Linksklick meint
    dasselbe Ziel, ausser Lisa spricht gerade oder eine Ausgabe steht
    an - dann stoppt der Klick erst nur sie (siehe symbol_geklickt
    unten); das entscheidet assi.py, nicht diese Datei."""

    einstellungen_gewuenscht = Signal()
    version_gewuenscht = Signal()
    symbol_geklickt = Signal()
    mikrofon_umschalten_gewuenscht = Signal()
    sprachausgabe_stoppen_gewuenscht = Signal()
    beenden_gewuenscht = Signal()

    def __init__(self, parent=None):
        super().__init__(symbol(), parent)
        self.setToolTip(_tooltip())

        menue = QMenu()

        tat_version = QAction(symbol(), SCHILD, menue)
        schrift = tat_version.font()
        schrift.setBold(True)
        tat_version.setFont(schrift)
        tat_version.setIconVisibleInMenu(True)
        tat_version.triggered.connect(self.version_gewuenscht.emit)
        menue.addAction(tat_version)
        menue.addSeparator()

        tat_einstellungen = QAction("Einstellungen", menue)
        tat_einstellungen.triggered.connect(
            self.einstellungen_gewuenscht.emit)
        menue.addAction(tat_einstellungen)

        # Beschriftung wechselt zwischen aus und an - Text statt
        # Haekchen, damit ein Screenreader den Zustand vorliest,
        # nicht nur ein Symbol zeigt.
        self.tat_mikrofon = QAction("Mikrofon aus", menue)
        self.tat_mikrofon.triggered.connect(
            self.mikrofon_umschalten_gewuenscht.emit)
        menue.addAction(self.tat_mikrofon)

        # Notbremse ueber das Menue - erreichbar, auch wenn gerade
        # keine Taste und kein Zuruf durchkommt.
        tat_stoppen = QAction("Sprachausgabe stoppen", menue)
        tat_stoppen.triggered.connect(
            self.sprachausgabe_stoppen_gewuenscht.emit)
        menue.addAction(tat_stoppen)

        menue.addSeparator()

        tat_beenden = QAction("Beenden", menue)
        tat_beenden.triggered.connect(self.beenden_gewuenscht.emit)
        menue.addAction(tat_beenden)

        self.setContextMenu(menue)
        self.activated.connect(self._geklickt)

        try:
            if not QSystemTrayIcon.isSystemTrayAvailable():
                log("Kein Infobereich verfuegbar.", "warning")
        except Exception as fehler:
            log("Taskleistensymbol: %s" % fehler, "warning")

    def _geklickt(self, grund):
        # Linksklick meldet sich eigens (symbol_geklickt), nicht ueber
        # einstellungen_gewuenscht - ob er die Einstellungen oeffnet
        # oder nur die Ausgabe stoppt, entscheidet assi.py. Das
        # Rechtsklick-Menue oeffnet Qt von selbst.
        if grund == QSystemTrayIcon.Trigger:
            self.symbol_geklickt.emit()

    def zustand_faerben(self, farbe):
        """Die Scheibe zeigt die Zustandsfarbe (dieselben Farben wie der
        Rahmen); ohne Farbe (schlaeft) wieder Gold. Das ist der
        Rueckmeldekanal, wenn der Rahmen sich nicht zeigen laesst."""
        self._tooltip_setzen()
        if farbe == getattr(self, "_farbe", None):
            return
        self._farbe = farbe
        try:
            self.setIcon(symbol(farbe))
        except Exception as fehler:
            log("Symbolfarbe: %s" % type(fehler).__name__, "warning")

    def _tooltip_setzen(self):
        """Der Tooltip nennt auch den Zustand und ob das Mikrofon aus
        ist - wer das Symbol anfokussiert, hoert, wie es um die
        Assistenz steht."""
        text = _tooltip()
        zustand = getattr(self, "_zustand_text", "")
        if zustand:
            text = f"{text} - {zustand}"
        if getattr(self, "_mikrofon_aus", False):
            text = f"{text} - Mikrofon aus"
        self.setToolTip(text)

    def zustand_text(self, text):
        """Setzt den Zustand (schlaeft, hoert ...) in Worten."""
        self._zustand_text = text or ""
        self._tooltip_setzen()

    def mikrofon_beschriften(self, aus):
        """Haelt Menuebeschriftung und Tooltip im Einklang mit dem
        tatsaechlichen Zustand.

        PATCH-MARKE: mikrofon-tooltip-14-oktober
        Bisher stand nur im Menue, ob das Mikrofon aus ist - wer das
        Menue nicht oeffnet (oder es per Screenreader nicht sieht),
        bekam das nirgends mit, bis die Weckworterkennung ausblieb."""
        self._mikrofon_aus = aus
        self.tat_mikrofon.setText("Mikrofon an" if aus else "Mikrofon aus")
        self._tooltip_setzen()
