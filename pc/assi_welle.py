"""Assistenz - die Sprachwelle in der Bildschirmmitte.

WARUM

Der Rahmen allein ist fuer den Benutzer zu unscheinbar. Er sieht Farben und
grosse Formen: eine grosse, grelle Welle in der Mitte zeigt sofort, dass
und wie die Assistenz gerade arbeitet. Gleiche Anzeige wie die
Android-App (ab 1.2.1).

  hoert    grelles Gelb, Ausschlag live nach dem Mikrofonpegel
  denkt    Tuerkis, ruhig pulsierend
  spricht  Gold/Orange, Ausschlag nach dem Pegel der Ausgabe
  sonst    nichts: das Fenster ist weg, der Bildschirm frei

RESSOURCEN

Im Ruhezustand gibt es kein Fenster und keinen laufenden Zeitgeber.
Der Zeichentakt (etwa 30 Bilder je Sekunde) laeuft nur, solange die
Welle sichtbar ist.

FENSTER

Randlos, immer oben, ohne Fokus, fuer Mausklicks durchlaessig (dieselben
Flags wie der Rahmen, siehe assi_randanzeige._durchlaessig). Unter
Wayland malt sie der Hilfsprozess ueber XWayland (assi_rand_prozess),
sonst das eigene Programm. Groesse und Lage sind Anteile des
Bildschirms, keine festen Pixel.
"""

import logging
import math
import sys
import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

LOG = logging.getLogger("assistenz.welle")

FARBEN = {
    "hoert": "#ffee00",     # grelles Gelb
    "denkt": "#00c2b2",     # Tuerkis
    "spricht": "#ff9f1a",   # Gold/Orange
}
MODI = tuple(FARBEN)

# Anteile des Bildschirms.
BREITE_ANTEIL = 0.62
HOEHE_ANTEIL = 0.32
BALKEN = 45
TAKT_MS = 33


def modus_fuer_zustand(zustand):
    """Der Wellenmodus zu einem Zustandsnamen der Assistenz, sonst None
    (dann ist die Welle weg)."""
    if zustand == "hoert":
        return "hoert"
    if zustand in ("denkt", "arbeitet", "netz"):
        return "denkt"
    if zustand == "spricht":
        return "spricht"
    return None


def balkenhoehen(modus, verlauf, t, anzahl=BALKEN):
    """Die Hoehe jedes Balkens (0..1) fuer den Zeitpunkt t (Sekunden).
    hoert und spricht: der Verlauf der letzten Pegel, neuester in der
    Mitte, nach aussen aelter; denkt: eine langsame, ruhige Woge."""
    mitte = anzahl // 2
    hoehen = []
    for i in range(anzahl):
        if modus == "denkt":
            woge = 0.5 + 0.5 * math.sin(2 * math.pi * 0.7 * t
                                        - 0.22 * abs(i - mitte))
            huellkurve = 1.0 - 0.55 * abs(i - mitte) / max(1, mitte)
            hoehen.append(0.10 + 0.34 * woge * huellkurve)
        else:
            abstand = abs(i - mitte)
            stelle = len(verlauf) - 1 - abstand
            wert = verlauf[stelle] if 0 <= stelle < len(verlauf) else 0.0
            hoehen.append(wert)
    return hoehen


class WelleFenster(QWidget):
    """Das Fenster mit der Welle. Zeichnet nur, solange es sichtbar ist."""

    def __init__(self, pegel_quelle=None):
        super().__init__(None)
        from assi_randanzeige import _durchlaessig
        _durchlaessig(self)
        self.setAutoFillBackground(False)
        self._quelle = pegel_quelle
        self._extern = 0.0
        self._modus = None
        self._verlauf = []
        self._glatt = 0.0
        self._t0 = time.monotonic()
        self._takt = QTimer(self)
        self._takt.setInterval(TAKT_MS)
        self._takt.timeout.connect(self._schritt)

    @property
    def modus(self):
        return self._modus

    def ist_aktiv(self):
        return self._takt.isActive()

    def setze_pegel(self, wert):
        """Pegel von aussen (Hilfsprozess), 0..1."""
        try:
            self._extern = max(0.0, min(1.0, float(wert)))
        except (TypeError, ValueError):
            pass

    def _lage(self):
        schirm = QGuiApplication.primaryScreen().geometry()
        b = int(schirm.width() * BREITE_ANTEIL)
        h = int(schirm.height() * HOEHE_ANTEIL)
        self.setGeometry(schirm.x() + (schirm.width() - b) // 2,
                         schirm.y() + (schirm.height() - h) // 2, b, h)

    def zeige(self, modus):
        if modus not in MODI:
            self.verberge()
            return
        wechsel = modus != self._modus
        self._modus = modus
        if wechsel:
            self._verlauf = []
            self._glatt = 0.0
        self._lage()
        self.show()
        if not self._takt.isActive():
            self._takt.start()
        self.update()

    def verberge(self):
        """Welle weg und Zeichentakt aus: im Ruhezustand kostet sie nichts."""
        self._takt.stop()
        self._modus = None
        self._verlauf = []
        self.hide()

    def _pegel(self):
        wert = None
        if self._quelle is not None:
            try:
                wert = self._quelle(self._modus)
            except Exception as fehler:
                LOG.error("Pegelquelle: %s", type(fehler).__name__)
        else:
            wert = self._extern
        if wert is None:
            # Kein Pegel bekannt (zum Beispiel lokale Stimme): ein
            # lebendiges Ersatzbild statt einer stehenden Linie.
            t = time.monotonic() - self._t0
            if self._modus == "spricht":
                wert = 0.35 + 0.25 * abs(math.sin(t * 7.3)) \
                    * abs(math.sin(t * 2.9))
            else:
                wert = 0.0
        return max(0.0, min(1.0, wert))

    def _schritt(self):
        if self._modus in ("hoert", "spricht"):
            roh = self._pegel()
            # schnell hoch, langsam runter: wirkt ruhig und bleibt lesbar
            if roh > self._glatt:
                self._glatt = roh
            else:
                self._glatt = self._glatt * 0.82 + roh * 0.18
            self._verlauf.append(self._glatt)
            if len(self._verlauf) > BALKEN:
                self._verlauf = self._verlauf[-BALKEN:]
        self.update()

    def paintEvent(self, _):
        if self._modus not in MODI:
            return
        t = time.monotonic() - self._t0
        hoehen = balkenhoehen(self._modus, self._verlauf, t)
        maler = QPainter(self)
        maler.setRenderHint(QPainter.Antialiasing, True)
        b, h = self.width(), self.height()
        feld = b / float(len(hoehen))
        balken = feld * 0.62
        mitte_y = h / 2.0
        farbe = QColor(FARBEN[self._modus])
        dunkel = QColor(0, 0, 0)
        mitte = (len(hoehen) - 1) / 2
        for i, wert in enumerate(hoehen):
            # Weicher Auslauf im aeusseren Drittel jeder Seite.
            rand = min(1.0, (1.0 - abs(i - mitte) / mitte) * 3.0)
            auslauf = rand * rand * (3.0 - 2.0 * rand)
            if auslauf == 0.0:
                continue
            laenge = max(h * 0.07, wert * h * 0.96) * auslauf
            x = i * feld + (feld - balken) / 2.0
            rund = min(balken, laenge) / 2.0
            farbe.setAlphaF(auslauf)
            dunkel.setAlphaF(0.65 * auslauf)
            maler.setPen(QPen(dunkel, 1.0))
            maler.setBrush(farbe)
            maler.drawRoundedRect(
                QRectF(x, mitte_y - laenge / 2.0, balken, laenge),
                rund, rund)


class Welle(QObject):
    """Steuerung im Hauptprogramm. Unter Wayland sendet sie Befehle an
    den Hilfsprozess (und dazu etwa 25 Mal je Sekunde den Pegel, aber
    nur, solange die Welle an ist); sonst besitzt sie das Fenster."""

    def __init__(self, hilfe=None, wayland=False, mikro=None, ausgabe=None,
                 senden_takt_ms=40):
        super().__init__()
        self._hilfe = hilfe
        self._wayland = bool(wayland)
        self._mikro = mikro
        self._ausgabe = ausgabe
        self._frei = True
        self._gesperrt = False
        self._modus = None
        self._fenster = None
        self._pegeltakt = None
        self._senden_takt_ms = senden_takt_ms

    @property
    def modus(self):
        return self._modus

    @property
    def fenster(self):
        return self._fenster

    def freigeben(self, an):
        """Die Einstellung: Welle erlaubt oder nicht."""
        self._frei = bool(an)
        self._anwenden()

    def setze(self, modus):
        """Der gewuenschte Modus (hoert, denkt, spricht) oder None."""
        self._modus = modus if modus in MODI else None
        self._anwenden()

    def sperren(self, gesperrt):
        """Blendet die Welle bei ausgeschaltetem Mikrofon aus."""
        self._gesperrt = gesperrt
        self._anwenden()

    def _quelle(self, modus):
        fkt = self._mikro if modus == "hoert" else self._ausgabe
        return fkt() if fkt is not None else None

    def _anwenden(self):
        try:
            modus = self._modus if self._frei and not self._gesperrt else None
            if self._wayland:
                self._anwenden_prozess(modus)
            else:
                self._anwenden_fenster(modus)
        except Exception as fehler:
            LOG.error("Welle: %s", type(fehler).__name__)

    def _anwenden_fenster(self, modus):
        if modus is None:
            if self._fenster is not None:
                self._fenster.verberge()
            return
        if self._fenster is None:
            self._fenster = WelleFenster(self._quelle)
        self._fenster.zeige(modus)

    def _anwenden_prozess(self, modus):
        if self._hilfe is None:
            return
        if modus is None:
            if self._pegeltakt is not None:
                self._pegeltakt.stop()
            self._hilfe.senden("welle aus", starten=False)
            return
        self._hilfe.senden("welle " + modus)
        if modus == "denkt":
            if self._pegeltakt is not None:
                self._pegeltakt.stop()
            return
        if self._pegeltakt is None:
            self._pegeltakt = QTimer(self)
            self._pegeltakt.setInterval(self._senden_takt_ms)
            self._pegeltakt.timeout.connect(self._pegel_senden)
        if not self._pegeltakt.isActive():
            self._pegeltakt.start()

    def _pegel_senden(self):
        if self._modus not in ("hoert", "spricht"):
            self._pegeltakt.stop()
            return
        wert = self._quelle(self._modus)
        if wert is None:
            wert = 0.0 if self._modus == "hoert" else -1.0
        self._hilfe.senden("pegel %.2f" % wert, starten=False)

    def beenden(self):
        if self._pegeltakt is not None:
            self._pegeltakt.stop()
        if self._fenster is not None:
            self._fenster.verberge()


def bild_rendern(modus, pegel=None, breite=900, hoehe=500, schritte=60):
    """Rendert die Welle in ein QImage (zum Pruefen ohne Bildschirm).
    pegel: Funktion t (0..1 Fortschritt) -> 0..1."""
    from PySide6.QtGui import QImage
    f = WelleFenster(None)
    f._modus = modus
    f.resize(breite, hoehe)
    pegel = pegel or (lambda p: 0.5 + 0.5 * math.sin(p * 18))
    for i in range(schritte):
        wert = max(0.0, pegel(i / float(schritte)))
        f._glatt = wert
        f._verlauf.append(wert)
    f._verlauf = f._verlauf[-BALKEN:]
    teil = f.grab()
    bild = QImage(breite, hoehe, QImage.Format_ARGB32)
    bild.fill(Qt.transparent)
    maler = QPainter(bild)
    maler.drawPixmap(0, 0, teil)
    maler.end()
    return bild


def _probe(sekunden=3.0, bild=None):
    """Zeigt nacheinander hoert, denkt, spricht mit erfundenen Pegeln.
    Mit bild (Pfad) wird mitten in der ersten Phase der ganze Bildschirm
    aufgenommen. Aufruf:
    QT_QPA_PLATFORM=xcb python assi_welle.py probe [Sekunden] [bild.png]"""
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    start = time.monotonic()

    def quelle(modus):
        t = time.monotonic() - start
        return max(0.0, 0.5 + 0.45 * math.sin(t * 9) * math.sin(t * 2.3))

    f = WelleFenster(quelle)
    reihe = ["hoert", "denkt", "spricht"]
    stand = {"i": 0}

    def weiter():
        if stand["i"] >= len(reihe):
            f.verberge()
            app.quit()
            return
        f.zeige(reihe[stand["i"]])
        stand["i"] += 1
        QTimer.singleShot(int(sekunden * 1000), weiter)

    def aufnehmen():
        try:
            schirm = QGuiApplication.primaryScreen()
            ok = schirm.grabWindow(0).save(bild)
            LOG.info("Bildschirmfoto %s: %s", bild, "ok" if ok else "FEHLER")
            print("Bildschirmfoto", bild, "ok" if ok else "FEHLER",
                  flush=True)
        except Exception as fehler:
            print("Bildschirmfoto:", type(fehler).__name__, flush=True)

    QTimer.singleShot(200, weiter)
    if bild:
        QTimer.singleShot(int(sekunden * 500) + 200, aufnehmen)
    app.exec()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "probe":
        _probe(float(sys.argv[2]) if len(sys.argv) > 2 else 3.0,
               sys.argv[3] if len(sys.argv) > 3 else None)
