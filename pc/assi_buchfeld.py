"""Assistenz - die Kontakte zum Antippen, in der Fenstermitte.

WARUM

Der Benutzer bedient den Rechner auch mit dem Finger. Dafuer braucht es
keine Bearbeitungsmasken, sondern eine Liste, aus der sich jemand
antippen und anrufen laesst. Geaendert wird im Telefonbuchfenster,
hier wird nur gewaehlt.

EINE ZEILE JE NUMMER

Wer zwei Nummern hat, steht zweimal da - einmal mobil, einmal
festnetz. Sonst muesste ein Antipper nachfragen, welche gemeint
ist, oder raten. Raten hat schon einmal den falschen Apparat
klingeln lassen.

NACH BUCHSTABEN GEORDNET

Vor jeder Gruppe steht ihr Anfangsbuchstabe als Ueberschrift.
Bei einundzwanzig Gruppen und sechzig Zeilen ist das die einzige
Ordnung, die sich blind durchtabben laesst.

FARBE

Gruen traegt das Anrufen, wie bei Annehmen - es ist dieselbe
Handlung. Gefuellt ist nichts: Sechzig gruene Flaechen
untereinander tragen keine Bedeutung mehr. Die Farbe sitzt im
Rand, der Buchstabe daneben ist violett.
"""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout,
                               QLabel, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

GRUEN = "#3fbf6f"
VIOLETT = "#b39ddb"
GRAU = "#9aa7b6"
# PATCH-MARKE: buchfeld-bearbeiten-12-august
# Blau traegt im Farbschema das Aendern.
BLAU = "#5aa9e6"
HELL = "#e8eef4"
FOKUS = "#7fd4ff"

# Damit das Feld die Fenstermitte nicht sprengt. Was darueber
# hinausgeht, wird gerollt.
HOECHSTE_HOEHE = 430
BREITE = 560


class Zeile(QAbstractButton):
    """Ein Kontakt mit genau einer Nummer."""

    def __init__(self, name, zusatz, parent=None):
        super().__init__(parent)
        self.name = name
        self.zusatz = zusatz or ""
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(62)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()

        stift = QPen(QColor(GRUEN))
        stift.setWidth(3)
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        m.drawRoundedRect(QRectF(4, 4, breite - 8, hoehe - 8), 10, 10)

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(4)
            m.setPen(stift)
            m.drawRoundedRect(QRectF(1, 1, breite - 2, hoehe - 2), 12, 12)

        m.setPen(QColor(HELL))
        m.setFont(QFont("Segoe UI", 18, QFont.Bold))
        m.drawText(QRectF(18, 0, breite * 0.62, hoehe),
                   Qt.AlignLeft | Qt.AlignVCenter, self.name)

        if self.zusatz:
            m.setPen(QColor(GRUEN))
            m.setFont(QFont("Segoe UI", 14))
            m.drawText(QRectF(breite * 0.62, 0, breite * 0.38 - 18, hoehe),
                       Qt.AlignRight | Qt.AlignVCenter, self.zusatz)


class Knopf(QAbstractButton):
    """Der Knopf zum Schliessen."""

    def __init__(self, wort, farbe, parent=None):
        super().__init__(parent)
        self.wort = wort
        self.farbe = farbe
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(214, 62)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAccessibleName(wort)

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(self.farbe))
        m.drawRoundedRect(QRectF(4, 4, breite - 8, hoehe - 8), 12, 12)
        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(4)
            m.setPen(stift)
            m.setBrush(Qt.NoBrush)
            m.drawRoundedRect(QRectF(2, 2, breite - 4, hoehe - 4), 14, 14)
        m.setPen(QColor("#11161d"))
        m.setFont(QFont("Segoe UI", 19, QFont.Bold))
        m.drawText(QRectF(0, 0, breite, hoehe), Qt.AlignCenter, self.wort)


def _zeilen_bauen():
    """Alle Nummern als einzelne Zeilen, nach Namen geordnet.

    Zurueck kommt eine Liste aus Buchstabe, Name, Art und Nummer."""
    try:
        import assi_telefonbuch as BUCH
        eintraege = BUCH.alle()
    except Exception:
        return []

    zeilen = []
    for eintrag in eintraege:
        name = (eintrag.get("name") or "").strip()
        if not name:
            continue
        nummern = eintrag.get("nummern") or []
        for teil in nummern:
            nummer = (teil.get("nummer") or "").strip()
            if not nummer:
                continue
            zeilen.append((name[0].upper(), name,
                           (teil.get("art") or "").strip(), nummer))
    zeilen.sort(key=lambda z: (z[0], z[1].lower(), z[2]))
    return zeilen


class BuchFeld(QWidget):
    """Die Kontakte in der Fenstermitte, zum Antippen."""

    anrufen = Signal(str, str)
    zu = Signal()
    bearbeiten = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(BREITE)
        self.setMaximumHeight(HOECHSTE_HOEHE)

        self._inhalt = QWidget()
        self._aufbau = QVBoxLayout(self._inhalt)
        self._aufbau.setSpacing(8)
        self._aufbau.setContentsMargins(0, 0, 12, 0)

        self._rollen = QScrollArea()
        self._rollen.setWidget(self._inhalt)
        self._rollen.setWidgetResizable(True)
        self._rollen.setFrameShape(QScrollArea.NoFrame)
        self._rollen.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self._zurueck = Knopf("Schliessen", GRAU)
        self._zurueck.setAccessibleDescription(
            "Schliesst die Kontakte, ohne jemanden anzurufen.")
        self._zurueck.clicked.connect(self.zu.emit)

        aussen = QVBoxLayout(self)
        aussen.setSpacing(10)
        aussen.setContentsMargins(0, 0, 0, 0)
        self._bearbeiten = Knopf("Bearbeiten", BLAU)
        self._bearbeiten.setAccessibleDescription(
            "Oeffnet das Telefonbuch zum Anlegen, Aendern und "
            "Loeschen in einem eigenen Fenster.")
        self._bearbeiten.clicked.connect(self.bearbeiten.emit)

        # Zwei Knoepfe nebeneinander: aendern und schliessen.
        unten = QWidget()
        reihe = QHBoxLayout(unten)
        reihe.setSpacing(12)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.addWidget(self._bearbeiten)
        reihe.addWidget(self._zurueck)

        aussen.addWidget(self._rollen)
        aussen.addWidget(unten, 0, Qt.AlignHCenter)

        self._erste = None
        self.hide()

    def _leeren(self):
        while self._aufbau.count():
            posten = self._aufbau.takeAt(0)
            widget = posten.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._erste = None

    def aufbauen(self):
        """Baut die Liste neu. Kontakte aendern sich."""
        self._leeren()
        zeilen = _zeilen_bauen()
        if not zeilen:
            return 0

        letzter = ""
        for buchstabe, name, art, nummer in zeilen:
            if buchstabe != letzter:
                letzter = buchstabe
                kopf = QLabel(buchstabe)
                kopf.setStyleSheet(
                    "color: %s; font-size: 22px; font-weight: bold;"
                    % VIOLETT)
                # Der Buchstabe ist eine Ueberschrift, kein Ziel -
                # sonst tabbt der Benutzer durch einundzwanzig leere
                # Stationen.
                kopf.setFocusPolicy(Qt.NoFocus)
                kopf.setAccessibleName("Buchstabe %s" % buchstabe)
                self._aufbau.addWidget(kopf)

            zeile = Zeile(name, art)
            zeile.setAccessibleName(
                "%s%s" % (name, ", %s" % art if art else ""))
            zeile.setAccessibleDescription(
                "Ruft %s an." % name)
            zeile.clicked.connect(
                lambda _geklickt=False, n=nummer, w=name:
                self.anrufen.emit(n, w))
            self._aufbau.addWidget(zeile)
            if self._erste is None:
                self._erste = zeile

        self._aufbau.addStretch(1)
        return len(zeilen)

    def zeigen(self):
        anzahl = self.aufbauen()
        if not anzahl:
            return 0
        self.show()
        if self._erste is not None:
            self._erste.setFocus()
        return anzahl

    def verbergen(self):
        self.hide()
        self._leeren()
