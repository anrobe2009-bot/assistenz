"""Assistenz - Uhr und Datum.

Oben rechts im Fenster, gross und in warmem Gelb.

Warum das mehr ist als Zierde: Der Benutzer hat vier Prozent Sehkraft.
Kleine Schrift kann er nicht lesen, eine grosse Zahl in kraeftiger
Farbe auf dunklem Grund oft schon. Die Uhrzeit ist damit eine der
wenigen Angaben, die er wirklich sehen statt hoeren kann - wenn sie
gross genug ist.

Der erste Versuch stapelte zwei Textfelder in eine Schaltflaeche.
Das ging schief: Die Schaltflaeche wuchs nicht mit dem Inhalt, der
Text wurde abgeschnitten, und der Programmstil faerbte die Flaeche
mintgruen ein - Schaltflaechen sehen dort nun einmal so aus.

Deshalb jetzt derselbe Weg wie bei den Wetterkacheln: eine Flaeche,
die sich selbst zeichnet. Sie bestimmt ihre Groesse selbst, nimmt
keine Farbe von aussen an und bleibt trotzdem eine Schaltflaeche mit
Tastaturfokus.

Kein Rahmen. Der Benutzer wollte ausdruecklich keinen - die Farbe reicht,
um es hervorzuheben.
"""

import datetime

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

GELB = "#ffd24d"
FOKUS = "#7fd4ff"

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag",
              "Freitag", "Samstag", "Sonntag"]

# PATCH-MARKE heutekachel
# Der Monatsname wird beim Datum vorgelesen - umschrieben
# klaenge er wie Ma-erz.
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni",
          "Juli", "August", "September", "Oktober", "November",
          "Dezember"]


def gesprochen(jetzt=None):
    """Datum und Uhrzeit als ganzer Satz, wie man sie sagt."""
    jetzt = jetzt or datetime.datetime.now()
    tag = WOCHENTAGE[jetzt.weekday()]
    monat = MONATE[jetzt.month - 1]
    if jetzt.minute == 0:
        zeit = "%d Uhr" % jetzt.hour
    else:
        zeit = "%d Uhr %d" % (jetzt.hour, jetzt.minute)
    return "Es ist %s, %s, der %d. %s %d." % (
        zeit, tag, jetzt.day, monat, jetzt.year)


class Uhr(QAbstractButton):
    """Grosse Uhrzeit mit Datum darunter, anklickbar zum Vorlesen.

    Eine Schaltflaeche und kein blosses Textfeld: Nur so bekommt sie
    den Tastaturfokus und meldet sich beim Screenreader. Wer sie
    ausloest, bekommt Datum und Uhrzeit gesprochen.

    QAbstractButton statt QPushButton, weil diese Klasse nichts von
    sich aus zeichnet - kein Knopfrand, keine Fuellfarbe aus dem
    Stil. Was zu sehen ist, steht in paintEvent."""

    vorlesen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        # PATCH-MARKE: mitwachsen-zwei-12-august
        self.faktor = 1.0
        self.setFixedSize(300, 110)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAccessibleDescription(
            "Eingabetaste sagt Datum und Uhrzeit an.")

        self._zeit = ""
        self._datum = ""
        self.clicked.connect(self._ansagen)

        self._takt = QTimer(self)
        self._takt.timeout.connect(self._stellen)
        # Jede Sekunde nachsehen, aber nur bei einem Wechsel neu
        # zeichnen. Eine Uhr, die im Minutentakt prueft, springt
        # sonst bis zu neunundfuenfzig Sekunden zu spaet um.
        self._takt.start(1000)
        self._stellen()

    def _stellen(self):
        jetzt = datetime.datetime.now()
        zeit = jetzt.strftime("%H:%M")
        if zeit == self._zeit:
            return
        self._zeit = zeit
        self._datum = "%s, %d. %s %d" % (
            WOCHENTAGE[jetzt.weekday()], jetzt.day,
            MONATE[jetzt.month - 1], jetzt.year)
        # Der Name der Schaltflaeche ist das, was der Screenreader
        # vorliest. Er wandert mit der Uhrzeit mit.
        self.setAccessibleName(gesprochen(jetzt))
        self.update()

    def skalieren(self, faktor):
        """Groesse und Schrift im selben Verhaeltnis."""
        self.faktor = max(0.45, float(faktor))
        self.setFixedSize(int(300 * self.faktor),
                          int(110 * self.faktor))
        self.update()

    def _schrift(self, punkte, fett=False):
        """Der Schriftgrad haengt an der Hoehe der Kachel, nicht
        an einer festen Zahl."""
        groesse = max(7, int(punkte * max(self.height(), 1) / 110.0))
        return QFont("Segoe UI", groesse,
                     QFont.Bold if fett else QFont.Normal)

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        flaeche = QRectF(0, 0, self.width(), self.height())

        # Nur beim Fokus eine Umrandung, damit man sieht wo man ist.
        # Sonst nichts - kein Rahmen, keine Fuellung.
        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(4)
            m.setPen(stift)
            m.setBrush(Qt.NoBrush)
            m.drawRoundedRect(flaeche.adjusted(2, 2, -2, -2), 10, 10)

        m.setPen(QColor(GELB))
        m.setFont(self._schrift(50, True))
        m.drawText(QRectF(0, self.height() * 0.04,
                          self.width(),
                          self.height() * 0.62),
                   Qt.AlignHCenter | Qt.AlignVCenter, self._zeit)

        m.setFont(self._schrift(15))
        m.drawText(QRectF(0, self.height() * 0.68,
                          self.width(),
                          self.height() * 0.26),
                   Qt.AlignHCenter | Qt.AlignVCenter, self._datum)

    def _ansagen(self):
        self.vorlesen.emit(gesprochen())

# PATCH-MARKE: zustand-klar-12-august
