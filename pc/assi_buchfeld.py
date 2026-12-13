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

import logging

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout,
                               QLabel, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

import assi_masstab as MASS

_log = logging.getLogger("assistenz.buchfeld")

GRUEN = "#3fbf6f"
VIOLETT = "#b39ddb"
GRAU = "#9aa7b6"
# PATCH-MARKE: buchfeld-bearbeiten-12-august
# Blau traegt im Farbschema das Aendern.
BLAU = "#5aa9e6"
HELL = "#e8eef4"
FOKUS = "#7fd4ff"

# Grundmasse bei Faktor 1,0. Wirklich verwendet werden sie mal dem
# Fensterfaktor (assi_masstab), nicht als feste Pixel.
# Damit das Feld die Fenstermitte nicht sprengt. Was darueber
# hinausgeht, wird gerollt.
HOECHSTE_HOEHE = 430
BREITE = 560
ZEILE_HOEHE = 62
KNOPF_BREITE = 214
KNOPF_HOEHE = 62


def _f(widget):
    """Der Faktor des Fensters, in dem das Widget sitzt."""
    return MASS.faktor_von(widget)


def _tastendruck_loest_aus(knopf, ereignis):
    """Eingabe loest einen Knopf wie die Leertaste aus. True, wenn
    behandelt."""
    if ereignis.key() in (Qt.Key_Return, Qt.Key_Enter):
        knopf.click()
        ereignis.accept()
        return True
    return False


class Zeile(QAbstractButton):
    """Ein Kontakt mit genau einer Nummer."""

    def __init__(self, name, zusatz, parent=None):
        super().__init__(parent)
        self.name = name
        self.zusatz = zusatz or ""
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

    def sizeHint(self):
        return QSize(0, MASS.px(ZEILE_HOEHE, _f(self)))

    def minimumSizeHint(self):
        return self.sizeHint()

    def keyPressEvent(self, ereignis):
        if not _tastendruck_loest_aus(self, ereignis):
            super().keyPressEvent(ereignis)

    def paintEvent(self, _):
        f = _f(self)
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        rand = MASS.px(4, f)

        stift = QPen(QColor(GRUEN))
        stift.setWidth(MASS.px(3, f))
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        m.drawRoundedRect(QRectF(rand, rand, breite - 2 * rand,
                                 hoehe - 2 * rand), 10 * f, 10 * f)

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(MASS.px(4, f))
            m.setPen(stift)
            m.drawRoundedRect(QRectF(1, 1, breite - 2, hoehe - 2),
                              12 * f, 12 * f)

        luft = MASS.px(18, f)
        schrift = QFont("Segoe UI")
        schrift.setBold(True)
        schrift.setPixelSize(MASS.px(24, f))
        m.setPen(QColor(HELL))
        m.setFont(schrift)
        m.drawText(QRectF(luft, 0, breite * 0.62, hoehe),
                   Qt.AlignLeft | Qt.AlignVCenter, self.name)

        if self.zusatz:
            klein = QFont("Segoe UI")
            klein.setPixelSize(MASS.px(19, f))
            m.setPen(QColor(GRUEN))
            m.setFont(klein)
            m.drawText(QRectF(breite * 0.62, 0,
                              breite * 0.38 - luft, hoehe),
                       Qt.AlignRight | Qt.AlignVCenter, self.zusatz)


class Knopf(QAbstractButton):
    """Der Knopf zum Schliessen."""

    def __init__(self, wort, farbe, parent=None):
        super().__init__(parent)
        self.wort = wort
        self.farbe = farbe
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAccessibleName(wort)

    def _schrift(self):
        schrift = QFont("Segoe UI")
        schrift.setBold(True)
        schrift.setPixelSize(MASS.px(25, _f(self)))
        return schrift

    def sizeHint(self):
        f = _f(self)
        text = QFontMetrics(self._schrift()).horizontalAdvance(self.wort)
        return QSize(max(MASS.px(KNOPF_BREITE, f), text + MASS.px(40, f)),
                     MASS.px(KNOPF_HOEHE, f))

    def minimumSizeHint(self):
        return self.sizeHint()

    def keyPressEvent(self, ereignis):
        if not _tastendruck_loest_aus(self, ereignis):
            super().keyPressEvent(ereignis)

    def paintEvent(self, _):
        f = _f(self)
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        rand = MASS.px(4, f)
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(self.farbe))
        m.drawRoundedRect(QRectF(rand, rand, breite - 2 * rand,
                                 hoehe - 2 * rand), 12 * f, 12 * f)
        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(MASS.px(4, f))
            m.setPen(stift)
            m.setBrush(Qt.NoBrush)
            m.drawRoundedRect(QRectF(2, 2, breite - 4, hoehe - 4),
                              14 * f, 14 * f)
        m.setPen(QColor("#11161d"))
        m.setFont(self._schrift())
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
        self.skalieren()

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

    def skalieren(self):
        """Breite und Hoehe folgen dem Fensterfaktor, nicht festen
        Pixeln."""
        f = _f(self)
        self.setFixedWidth(MASS.px(BREITE, f))
        self.setMaximumHeight(MASS.px(HOECHSTE_HOEHE, f))
        aufbau = getattr(self, "_aufbau", None)
        if aufbau is not None:
            aufbau.setSpacing(MASS.px(8, f))
            aufbau.setContentsMargins(0, 0, MASS.px(12, f), 0)
            for teil in self.findChildren(QAbstractButton):
                teil.updateGeometry()
                teil.update()

    def showEvent(self, ereignis):
        self.skalieren()
        # Waechst oder schrumpft das Fenster, folgt das Feld.
        fenster = self.window()
        if fenster is not self and fenster is not getattr(
                self, "_beobachtet", None):
            self._beobachtet = fenster
            fenster.installEventFilter(self)
        super().showEvent(ereignis)

    def eventFilter(self, objekt, ereignis):
        if ereignis.type() == QEvent.Resize and self.isVisible():
            self.skalieren()
        return False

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
                    "color: %s; font-size: %dpx; font-weight: bold;"
                    % (VIOLETT, MASS.px(22, _f(self))))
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
