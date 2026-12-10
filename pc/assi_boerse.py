"""Assistenz - DAX und Dow Jones als Kurve.

WARUM EINE KURVE

Eine Zahl sagt nichts. Sechsundzwanzigtausendvierhundert ist
weder gut noch schlecht - erst der Verlauf sagt, ob es rauf oder
runter geht. Wer eine Reihe von Zahlen vorgelesen bekommt, muss
sie im Kopf vergleichen; eine Linie sagt dasselbe auf einen
Blick.

Gruen steigt, rosa faellt. Das folgt das Farbschema, in dem
Rosa das Unerfreuliche traegt.

ZWEI KURVEN IN EINER KACHEL

DAX oben, Dow Jones unten, jede mit ihrem Kuerzel daneben. Ein
Bildzeichen steht nie allein - neben jeder Linie steht das Wort
und die Veraenderung in Prozent.

DIE DATEN

Von Yahoo Finance, ohne Anmeldung und ohne Schluessel. Ein Monat
Tageswerte je Kurve, aufgefrischt alle fuenfzehn Minuten. Der
Abruf laeuft in einem eigenen Faden - ein Netzzugriff im
Hauptfaden haelt das Fenster an, und ein eingefrorenes Fenster
kann der Benutzer nicht sehen.
"""

import json
import urllib.request

from PySide6.QtCore import (QPointF, QRectF, Qt, QThread, QTimer,
                            Signal)
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

from assi_ohr import log

BREITE = 230
HOEHE = 110

# Alle fuenfzehn Minuten. Oefter bringt nichts - es sind
# Tageswerte.
TAKT_MS = 900000

GRUEN = "#3fbf6f"
ROSA = "#f0a0b8"
HELL = "#e8eef4"
GRAU = "#9fb0c0"
FOKUS = "#7fd4ff"

MAERKTE = (
    ("DAX", "%5EGDAXI"),
    ("Dow", "%5EDJI"),
)

ADRESSE = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           "%s?range=1mo&interval=1d")


def _holen(zeichen):
    """Schlusskurse eines Monats. Zurueck kommt eine Liste."""
    anfrage = urllib.request.Request(
        ADRESSE % zeichen,
        headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(anfrage, timeout=15) as antwort:
        daten = json.load(antwort)
    ergebnis = daten["chart"]["result"][0]
    kurse = ergebnis["indicators"]["quote"][0]["close"]
    # Fehlende Tage - Feiertage, Handelspausen - fallen heraus.
    return [wert for wert in kurse if wert]


class _Holer(QThread):
    """Holt beide Kurven im Hintergrund."""

    fertig = Signal(object)

    def run(self):
        paket = {}
        for name, zeichen in MAERKTE:
            try:
                kurse = _holen(zeichen)
                if len(kurse) > 1:
                    paket[name] = kurse
            except Exception as fehler:
                log("Boerse %s: %s" % (name, fehler), "error")
        if paket:
            self.fertig.emit(paket)


class BoersenKachel(QAbstractButton):
    """DAX und Dow Jones als Kurvenverlauf."""

    vorlesen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(BREITE, HOEHE)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        self.faktor = 1.0
        self._kurse = {}
        self._holer = None

        self.setAccessibleName("Börse, wird geladen")
        self.setAccessibleDescription(
            "Eingabetaste liest die Kurse von DAX und Dow Jones vor.")
        self.clicked.connect(self._ansagen)

        self._takt = QTimer(self)
        self._takt.timeout.connect(self.auffrischen)
        self._takt.start(TAKT_MS)
        QTimer.singleShot(4000, self.auffrischen)

    # ------------------------------------------------- Groesse

    def skalieren(self, faktor):
        self.faktor = max(0.45, float(faktor))
        self.setFixedSize(int(BREITE * self.faktor),
                          int(HOEHE * self.faktor))
        self.update()

    def _schrift(self, punkte, fett=False):
        groesse = max(7, int(punkte * max(self.height(), 1) / HOEHE))
        return QFont("Segoe UI", groesse,
                     QFont.Bold if fett else QFont.Normal)

    # --------------------------------------------------- Daten

    def auffrischen(self):
        if self._holer is not None and self._holer.isRunning():
            return
        self._holer = _Holer(self)
        self._holer.fertig.connect(self._daten_da)
        self._holer.start()

    def _daten_da(self, paket):
        self._kurse = paket
        self._beschriften()
        self.update()

    def _wandel(self, name):
        """Veraenderung in Prozent ueber den Zeitraum."""
        kurse = self._kurse.get(name) or []
        if len(kurse) < 2 or not kurse[0]:
            return None
        return (kurse[-1] - kurse[0]) / kurse[0] * 100.0

    def _beschriften(self):
        teile = []
        for name, _ in MAERKTE:
            kurse = self._kurse.get(name)
            if not kurse:
                continue
            wandel = self._wandel(name)
            richtung = "hoch" if (wandel or 0) >= 0 else "runter"
            teile.append("%s %d Punkte, %s %.1f Prozent im Monat"
                         % (name, round(kurse[-1]), richtung,
                            abs(wandel or 0)))
        self.setAccessibleName("Börse. " + ". ".join(teile)
                               if teile else "Börse, keine Daten")

    # ------------------------------------------------ Zeichnen

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(max(3, int(hoehe * 0.04)))
            m.setPen(stift)
            m.setBrush(Qt.NoBrush)
            # PATCH-MARKE: fokusrahmen-13-august
            # Eckig wie alle uebrigen Kacheln. Runde Ecken vor
            # den eckigen goldenen Rahmen des Bildes sehen
            # aufgeklebt aus.
            m.drawRect(QRectF(2, 2, breite - 4, hoehe - 4))

        if not self._kurse:
            m.setPen(QColor(GRAU))
            m.setFont(self._schrift(14))
            m.drawText(QRectF(0, 0, breite, hoehe), Qt.AlignCenter,
                       "Börse lädt")
            return

        for lauf, (name, _) in enumerate(MAERKTE):
            oben = hoehe * (0.06 + lauf * 0.48)
            self._eine_kurve(m, name, oben, hoehe * 0.42)

    def _eine_kurve(self, m, name, oben, hoch):
        kurse = self._kurse.get(name)
        breite = self.width()

        if not kurse:
            return

        wandel = self._wandel(name) or 0.0
        farbe = QColor(GRUEN if wandel >= 0 else ROSA)

        # Links das Kuerzel, damit die Linie nie allein steht.
        m.setPen(QColor(HELL))
        m.setFont(self._schrift(12, True))
        m.drawText(QRectF(breite * 0.04, oben, breite * 0.20, hoch),
                   Qt.AlignLeft | Qt.AlignVCenter, name)

        # Rechts die Veraenderung als Zahl - die Linie zeigt die
        # Richtung, die Zahl sagt wie stark.
        m.setPen(farbe)
        m.setFont(self._schrift(11, True))
        m.drawText(QRectF(breite * 0.74, oben, breite * 0.22, hoch),
                   Qt.AlignRight | Qt.AlignVCenter,
                   "%+.1f%%" % wandel)

        # Die Kurve dazwischen.
        links = breite * 0.25
        rechts = breite * 0.72
        tiefst, hoechst = min(kurse), max(kurse)
        spanne = (hoechst - tiefst) or 1.0

        punkte = QPolygonF()
        for stelle, wert in enumerate(kurse):
            x = links + (rechts - links) * stelle / float(
                max(len(kurse) - 1, 1))
            y = oben + hoch * 0.88 - (hoch * 0.76
                                      * (wert - tiefst) / spanne)
            punkte.append(QPointF(x, y))

        stift = QPen(farbe)
        stift.setWidthF(max(1.6, self.height() * 0.022))
        stift.setCapStyle(Qt.RoundCap)
        stift.setJoinStyle(Qt.RoundJoin)
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        m.drawPolyline(punkte)

        # Ein Punkt am Ende der Linie: Hier steht sie heute.
        if punkte.count():
            m.setPen(Qt.NoPen)
            m.setBrush(farbe)
            letzter = punkte.at(punkte.count() - 1)
            r = max(2.0, self.height() * 0.030)
            m.drawEllipse(letzter, r, r)

    # ---------------------------------------------------- Ansage

    def satz(self):
        if not self._kurse:
            return "Die Kurse habe ich noch nicht."
        teile = []
        for name, _ in MAERKTE:
            kurse = self._kurse.get(name)
            if not kurse:
                continue
            wandel = self._wandel(name) or 0.0
            if abs(wandel) < 0.5:
                lage = "kaum verändert"
            elif wandel > 0:
                lage = "%.1f Prozent im Plus" % wandel
            else:
                lage = "%.1f Prozent im Minus" % abs(wandel)
            teile.append("Der %s steht bei %d Punkten, im letzten "
                         "Monat %s." % (name, round(kurse[-1]), lage))
        return " ".join(teile) or "Die Kurse habe ich noch nicht."

    def _ansagen(self):
        self.vorlesen.emit(self.satz())
