"""Assistenz - laufende Timer, gross in der Fenstermitte.

WARUM

Ein Timer, den man nicht sieht, ist ein Timer, an den man denken
muss. Genau das soll er einem abnehmen.

Der Benutzer sagte: Ich sage Timer fuenf Minuten, dann sollte sofort ein
Timerfeld aufgehen und die Zeit laufen. Solange Timer laufen,
verdraengen sie den Zierring - der ist Dekoration, ein laufender
Timer ist eine Information.

WIE DIE ZAHL LAEUFT

Durchgehend Minuten und Sekunden: 7:05, 7:04, 7:03. Wer Eier sieben
Minuten fuenf Sekunden kocht, will die Sekunden von Anfang an laufen
sehen. Eine Anzeige, die erst Minuten zeigt und spaeter auf Sekunden
umspringt, muss beim Lesen jedes Mal neu eingeordnet werden.

FARBE UND FORM

Jeder Timer hat seine eigene Farbe, aber die Farbe steht nie
allein: Die Nummer steht als Ziffer daneben. Ein Formunterschied
ist erkennbar, ein Farbunterschied nicht - dieselbe Regel wie bei
den Kontrollkaestchen und den Wettersymbolen.

Der Ring um die Zahl leert sich, waehrend die Zeit ablaeuft. Das
ist die eine Angabe, die auch aus dem Augenwinkel etwas sagt.
"""

import datetime

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QSizePolicy,
                               QWidget)

import assi_zeit as ZEIT

# Genug Abstand zueinander, damit sie sich nicht aehneln. Die Farbe
# ist Beiwerk - die Nummer steht immer als Ziffer daneben.
FARBEN = ["#ffd24d", "#7fd4ff", "#a8e05f", "#ff9d5c", "#d9a8ff"]
HELL = "#e8eef4"
GRAU = "#9fb0c0"
FOKUS = "#7fd4ff"


def _zeittext(rest):
    """Die Restzeit, wie sie auf der Kachel steht.

    Durchgehend Minuten und Sekunden: 7:05, 7:04, 7:03. Der Benutzer kocht
    Eier sieben Minuten fuenf Sekunden und will die Sekunden von
    Anfang an laufen sehen, nicht erst am Ende. Eine Zahl, die von
    Minuten auf Sekunden umspringt, muss beim Lesen erst wieder
    eingeordnet werden."""
    rest = max(0, int(rest))
    stunden, rest_ = divmod(rest, 3600)
    minuten, sek = divmod(rest_, 60)
    if stunden:
        return "%d:%02d:%02d" % (stunden, minuten, sek)
    return "%d:%02d" % (minuten, sek)


def _einheit(rest):
    """Was unter der Zahl steht."""
    return "Std:Min:Sek" if rest >= 3600 else "Min:Sek"


class TimerKachel(QAbstractButton):
    """Ein einzelner Timer mit Nummer, Restzeit und leerem Ring.

    Anklickbar: Wer sie ausloest, hoert die Restzeit."""

    vorlesen = Signal(str)

    def __init__(self, nummer, parent=None):
        super().__init__(parent)
        self.nummer = nummer
        self.rest = 0
        self.gesamt = 1
        # Nur per Tab-Taste fokussierbar, nicht per Klick. Ein
        # Fokusrahmen, den man mit der Maus setzt und nicht wieder
        # loswird, ist fuer jemanden, der ihn kaum sieht, nur
        # stoerend.
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(190, 200)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAccessibleName("Timer %d" % nummer)
        self.setAccessibleDescription(
            "Eingabetaste sagt die restliche Zeit an.")
        self.clicked.connect(self._ansagen)

    def setze(self, rest, gesamt):
        """Neue Restzeit uebernehmen.

        Der Name der Schaltflaeche wird hier ausdruecklich NICHT
        gesetzt. Er aendert sich sonst im Sekundentakt, und der
        Screenreader liest bei jeder Aenderung vor - der Benutzer bekam die
        Restzeit endlos wiederholt und wurde sie nicht mehr los.

        Wer die Zeit hoeren will, loest die Kachel aus."""
        self.rest = max(0, int(rest))
        self.gesamt = max(1, int(gesamt))
        self.update()

    @property
    def farbe(self):
        return FARBEN[(self.nummer - 1) % len(FARBEN)]

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(4)
            m.setPen(stift)
            m.setBrush(Qt.NoBrush)
            m.drawRoundedRect(QRectF(2, 2, breite - 4, hoehe - 4), 12, 12)

        # Der Ring leert sich, waehrend die Zeit ablaeuft. Die eine
        # Angabe, die auch aus dem Augenwinkel etwas sagt.
        rand = 18
        feld = QRectF(rand, rand, breite - 2 * rand, breite - 2 * rand)

        stift = QPen(QColor("#2a3340"))
        stift.setWidth(12)
        m.setPen(stift)
        m.drawArc(feld, 0, 360 * 16)

        anteil = self.rest / float(self.gesamt)
        stift = QPen(QColor(self.farbe))
        stift.setWidth(12)
        stift.setCapStyle(Qt.RoundCap)
        m.setPen(stift)
        m.drawArc(feld, 90 * 16, -int(360 * 16 * anteil))

        # Die Zahl in der Mitte des Rings.
        m.setPen(QColor(self.farbe))
        m.setFont(QFont("Segoe UI", 34, QFont.Bold))
        m.drawText(feld, Qt.AlignCenter, _zeittext(self.rest))

        # Nummer und Einheit darunter. Die Ziffer ist der eigentliche
        # Unterschied zwischen zwei Timern, nicht die Farbe.
        m.setPen(QColor(HELL))
        m.setFont(QFont("Segoe UI", 15, QFont.Bold))
        m.drawText(QRectF(0, breite - rand + 6, breite, 26),
                   Qt.AlignCenter, "Timer %d" % self.nummer)

        m.setPen(QColor(GRAU))
        m.setFont(QFont("Segoe UI", 11))
        m.drawText(QRectF(0, breite - rand + 32, breite, 22),
                   Qt.AlignCenter, _einheit(self.rest))

    def _ansagen(self):
        self.vorlesen.emit(
            "Timer %d, noch %s." % (self.nummer,
                                    ZEIT.dauer_gesprochen(self.rest)))


class TimerFeld(QWidget):
    """Alle laufenden Timer nebeneinander.

    Meldet ueber leer und belegt, ob gerade welche laufen - damit
    das Fenster den Zierring aus- und wieder einblenden kann."""

    vorlesen = Signal(str)
    leer = Signal()
    belegt = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._reihe = QHBoxLayout(self)
        self._reihe.setContentsMargins(0, 0, 0, 0)
        self._reihe.setSpacing(22)
        self._kacheln = []
        self._hatte = 0

        self._takt = QTimer(self)
        self._takt.timeout.connect(self.auffrischen)
        self._takt.start(1000)
        self.auffrischen()

    def auffrischen(self):
        offen = sorted(ZEIT.laufende_timer(),
                       key=lambda e: e.get("faellig", ""))

        # Nur so viele Kacheln bauen, wie gebraucht werden.
        while len(self._kacheln) < len(offen):
            k = TimerKachel(len(self._kacheln) + 1, self)
            k.vorlesen.connect(self.vorlesen)
            self._reihe.addWidget(k)
            self._kacheln.append(k)

        for i, kachel in enumerate(self._kacheln):
            if i >= len(offen):
                kachel.hide()
                continue
            eintrag = offen[i]
            rest = self._rest(eintrag)
            kachel.setze(rest, self._gesamt(eintrag, rest))
            kachel.show()

        if len(offen) != self._hatte:
            self._hatte = len(offen)
            (self.belegt if offen else self.leer).emit()

    def _rest(self, eintrag):
        try:
            faellig = datetime.datetime.fromisoformat(eintrag["faellig"])
        except Exception:
            return 0
        return max(0, int((faellig - datetime.datetime.now()).total_seconds()))

    def _gesamt(self, eintrag, rest):
        """Die urspruengliche Laufzeit, fuer den Ring.

        Steht sie nicht in der Ablage, wird die Restzeit genommen -
        dann ist der Ring eben von Anfang an voll. Besser als ein
        Ring, der aus dem Nichts springt."""
        try:
            angelegt = datetime.datetime.fromisoformat(eintrag["angelegt"])
            faellig = datetime.datetime.fromisoformat(eintrag["faellig"])
            return max(1, int((faellig - angelegt).total_seconds()))
        except Exception:
            return max(1, rest)
