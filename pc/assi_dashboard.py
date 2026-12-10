"""Assistenz - das Dashboard auf des Benutzers Vorlage.

DAS BILD IST DIE OBERFLAECHE

hintergrund.png zeigt zwoelf Rahmen um einen leuchtenden Kern,
verbunden durch goldene Leiterbahnen. Jede Anzeige sitzt in einem
dieser Rahmen. Das Bild fuellt das Fenster randlos - der Eindruck
soll sein, durch das Fenster in einen anderen Raum zu sehen.

DER KERN ZEIGT, WAS SIE TUT

Nicht nur in der Farbe, auch in der Form. Wer nur Farbflaechen
und Bewegung erkennt, soll auf einen Blick unterscheiden koennen,
ob zugehoert, gedacht, gesucht oder gesprochen wird:

    Ruhe        ein ruhiger goldener Punkt, langsam atmend
    Zuhoeren    gruene Ringe wandern nach aussen, wie Schall
    Denken      violette Segmente kreisen umeinander
    Arbeiten    orange Streifen, der Kern ist zerlegt
    Sprechen    blaue Balken schlagen aus, wie eine Stimme

Stille und Stillstand sind die schlechteste Rueckmeldung. Der
Kern steht deshalb nie still.

ZWEI IN EINEM RAHMEN

Zuhoeren und die Einstellungen teilen sich den Rahmen unten
rechts: der Knopf gross, das Zahnrad schmal daneben. Die
Einstellungen werden selten gebraucht und sollen keinen ganzen
Platz belegen - ganz weglassen darf man sie aber nicht, sonst
sind sie nur ueber eine Taste erreichbar.
"""

import math
import os

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QAbstractButton, QWidget

import assi_bereiche as BEREICHE

BILD = "hintergrund.png"

GRUND_OBEN = "#0b1826"
GRUND_UNTEN = "#050c15"
GOLD = "#d8b26a"
FOKUS = "#7fd4ff"

# PATCH-MARKE: zustand-klar-12-august
# Volle Toene, nicht Pastell: Der Zustand ist ein Signal und muss
# sich vom goldenen Kern des Bildes deutlich abheben.
ZUSTANDSFARBEN = {
    "schlaeft": "#f0c020",
    "hoert": "#20e070",
    "denkt": "#b050ff",
    "arbeitet": "#ff8010",
    "spricht": "#20a0ff",
    # PATCH-MARKE: kern-klick-13-august
    # Nach einer Antwort bleibt das Mikrofon offen und nimmt
    # auf. Ohne diesen Eintrag fiel der Kern auf Gold zurueck -
    # die Farbe fuer Ruhe, waehrend sie zuhoerte.
    "offen": "#20e070",
}

# PATCH-MARKE: rahmen-symmetrisch-12-august
# Aus der Symmetrie des Bildes berechnet, nicht geschaetzt:
# Spalte A spiegelt D, B spiegelt C, Reihe 1 spiegelt 4, 2
# spiegelt 3. Alle Rahmen gleich breit, jede Reihe gleich hoch.
#
#   Spalten   A 0.041   B 0.266   C 0.536   D 0.761   Breite 0.198
#   Reihen    1 0.057   2 0.286   3 0.511   4 0.746
RAHMEN = {
    "A1": (0.041, 0.057, 0.198, 0.197),
    "B1": (0.266, 0.057, 0.198, 0.197),
    "C1": (0.536, 0.057, 0.198, 0.197),
    "D1": (0.761, 0.057, 0.198, 0.197),
    "A2": (0.041, 0.286, 0.198, 0.203),
    "A3": (0.041, 0.511, 0.198, 0.203),
    "D2": (0.761, 0.286, 0.198, 0.203),
    "D3": (0.761, 0.511, 0.198, 0.203),
    "A4": (0.041, 0.746, 0.198, 0.197),
    "B4": (0.266, 0.746, 0.198, 0.197),
    "C4": (0.536, 0.746, 0.198, 0.197),
    "D4": (0.761, 0.746, 0.198, 0.197),
}

LAGEN = {
    "wetter": "A1",
    "anrufe": "B1",
    "uhr": "C1",
    "zeit": "D1",
    # PATCH-MARKE: kalender-kachel-13-august
    "kalender": "A2",
    "telefonbuch": "A3",
    "nachrichten": "D2",
    "musik": "D3",
    "ablage": "A4",
    "downloads": "B4",
    # PATCH-MARKE: boerse-12-august
    "boerse": "C4",
    "zuhoeren": "D4",
    # PATCH-MARKE: stop-kachel-12-august
    # Teilt sich den Rahmen mit Zuhoeren und dem Zahnrad.
    "stop": "D4",
}

# Die Mitte des Kerns im Bild, ausgemessen an hintergrund.png.
KERN = (0.500, 0.500)
# Groesser als zuvor. Die Formen gingen zwischen den
# goldenen Ringen der Vorlage unter.
KERN_RADIUS = 0.072


class Zahnrad(QAbstractButton):
    """Die Einstellungen. Teilt sich den Rahmen mit Zuhoeren."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(46, 46)
        self.setAccessibleName("Einstellungen")
        self.setAccessibleDescription(
            "Oeffnet die Einstellungen in einem eigenen Fenster.")

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        seite = min(self.width(), self.height())
        mitte = QPointF(self.width() / 2.0, self.height() / 2.0)
        radius = seite * 0.27

        stift = QPen(QColor(FOKUS if self.hasFocus() else "#c4ccd6"))
        stift.setWidthF(max(1.6, seite * 0.05))
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        m.drawEllipse(mitte, radius, radius)
        m.drawEllipse(mitte, radius * 0.36, radius * 0.36)

        # Acht Zaehne. Ein Zahnrad ist auch bei wenig Sehkraft an
        # seiner Silhouette zu erkennen.
        for lauf in range(8):
            winkel = lauf * math.pi / 4.0
            innen = QPointF(mitte.x() + math.cos(winkel) * radius,
                            mitte.y() + math.sin(winkel) * radius)
            aussen = QPointF(
                mitte.x() + math.cos(winkel) * radius * 1.45,
                mitte.y() + math.sin(winkel) * radius * 1.45)
            m.drawLine(innen, aussen)


class Ausschalter(QAbstractButton):
    """Faehrt den Assistenten herunter. Oben links.

    PATCH-MARKE ausschalter-15-august
    Spiegelbild des Zahnrads: gleiche Groesse, gleicher
    Randabstand, andere Seite. Wer die eine Ecke kennt, findet
    die andere.

    Rosa nach dem Farbschema - unwiderruflich, nicht dringend.
    Rot traegt im Assistenten das Auflegen und der Notruf.

    Das Ein-Aus-Zeichen ist ein offener Ring mit einem Strich
    nach oben, weltweit dasselbe. Bei wenig Sehkraft zaehlt die
    Silhouette, und die ist deutlich anders als die des
    Zahnrads: rund und geschlossen gegen rund und gezackt."""

    ROSA = "#EF9FB7"
    ROSA_RAND = "#EB2963"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(46, 46)
        self._gefragt = False
        self.setAccessibleName("Assistent beenden")
        self.setAccessibleDescription(
            "Rosa. Faehrt den Assistenten und das Telefon "
            "herunter. Zweimal druecken.")

    def frist_laeuft(self, ja):
        """Waehrend der Frist steht der Knopf voll in Rosa,
        damit der Zustand auch ohne Ton erkennbar ist."""
        self._gefragt = bool(ja)
        self.update()

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        seite = min(self.width(), self.height())
        mitte = QPointF(self.width() / 2.0, self.height() / 2.0)
        radius = seite * 0.30

        if self._gefragt:
            farbe = QColor(self.ROSA_RAND)
        elif self.hasFocus():
            farbe = QColor(FOKUS)
        else:
            farbe = QColor(self.ROSA)

        stift = QPen(farbe)
        stift.setWidthF(max(1.8, seite * 0.055))
        stift.setCapStyle(Qt.RoundCap)
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)

        # Der offene Ring. Die Luecke sitzt oben, dort steht
        # der Strich. Qt rechnet in Sechzehntelgrad, Null ist
        # rechts und gezaehlt wird gegen den Uhrzeigersinn.
        kasten = QRectF(mitte.x() - radius, mitte.y() - radius,
                        radius * 2.0, radius * 2.0)
        m.drawArc(kasten, -60 * 16, 300 * 16)

        # Der Strich nach oben, aus der Mitte in die Luecke.
        m.drawLine(QPointF(mitte.x(), mitte.y() - radius * 0.20),
                   QPointF(mitte.x(), mitte.y() - radius * 1.15))


class Dashboard(QWidget):
    """Der Bildhintergrund samt allen Anzeigen."""

    gewaehlt = Signal(str)
    einstellungen = Signal()
    # PATCH-MARKE ausschalter-15-august
    ausschalten = Signal()
    # PATCH-MARKE: kern-klick-13-august
    # Ein Klick auf den Kern legt sie schlafen.
    kern_geklickt = Signal()
    # PATCH-MARKE: vorlesen-anbinden-12-august
    # Was beim Halten auf einer Kachel gesagt werden soll.
    vorlesen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(480, 270)

        ordner = os.path.dirname(os.path.abspath(__file__))
        self._quelle = QPixmap(os.path.join(ordner, BILD))
        if self._quelle.isNull():
            self._quelle = None
        self._bild = None
        self._feld = QRectF()

        self.kacheln = {}
        for schluessel, wort, beschreibung, bereit in BEREICHE.PLAETZE:
            if schluessel not in LAGEN:
                continue
            kachel = BEREICHE.Bereich(schluessel, wort,
                                      beschreibung, bereit, self)
            kachel.gewaehlt.connect(self.gewaehlt.emit)
            kachel.vorlesen.connect(self.vorlesen.emit)
            self.kacheln[schluessel] = kachel

        self._gaeste = {}
        # PATCH-MARKE: schweben-12-august
        # Felder, die sich bei Bedarf ueber das Bild legen.
        self._schweber = []

        self.zahnrad = Zahnrad(self)
        self.zahnrad.clicked.connect(self.einstellungen.emit)

        # PATCH-MARKE ausschalter-15-august
        self.ausschalter = Ausschalter(self)
        self.ausschalter.clicked.connect(self.ausschalten.emit)

        self._zustand = "schlaeft"
        self._phase = 0.0

        self._takt = QTimer(self)
        self._takt.setInterval(70)
        self._takt.timeout.connect(self._weiter)
        self._takt.start()

    # ------------------------------------------------ Gaeste

    def einsetzen(self, schluessel, widget):
        """Setzt eine vorhandene Anzeige in ihren Rahmen."""
        if schluessel not in LAGEN:
            return False
        widget.setParent(self)
        widget.show()
        # Die Ursprungsbreite merken - daraus ergibt sich spaeter
        # der Faktor fuer jede Fenstergroesse.
        self._gaeste[schluessel] = (widget, max(widget.width(), 1))
        self._legen()
        return True

    def ueberlagern(self, widget):
        """Legt ein Feld ueber das Bild statt darunter.

        Es nimmt dem Bild keinen Platz mehr weg - erscheint es,
        schiebt sich nichts, es legt sich nur etwas darauf."""
        widget.setParent(self)
        widget.hide()
        if widget not in self._schweber:
            self._schweber.append(widget)
        return True

    def _schweber_mittig(self):
        """Haelt die schwebenden Felder in der Mitte.

        Im Takt, nicht nur beim Ziehen: Ein Feld, das mitten im
        Betrieb erscheint, muss sofort richtig sitzen."""
        for widget in self._schweber:
            if not widget.isVisible():
                continue
            widget.move(
                int((self.width() - widget.width()) / 2.0),
                int((self.height() - widget.height()) / 2.0))
            widget.raise_()

    # ------------------------------------------------ Zustand

    def zustand_setzen(self, name):
        self._zustand = name if name in ZUSTANDSFARBEN else "schlaeft"
        self.update()

    def _weiter(self):
        self._phase = (self._phase + 0.04) % 1.0
        self._schweber_mittig()
        self.update()

    # ------------------------------------------------ Groessen

    def _feld_berechnen(self):
        """Wohin das Bild passt - ausfuellend, ohne Rand."""
        breite, hoehe = self.width(), self.height()
        if self._quelle is None:
            self._feld = QRectF(0, 0, breite, hoehe)
            self._bild = None
            return

        # PATCH-MARKE: strecken-12-august
        # Strecken statt einpassen oder beschneiden. Das Bild nimmt
        # die Form des Fensters an - kein Rand, kein Beschnitt,
        # alle zwoelf Rahmen bleiben vollstaendig sichtbar.
        #
        # Die Verzerrung bei sehr verschiedenen Formen ist gewollt:
        # Ein ovaler Kern ist hinnehmbar, ein abgeschnittener
        # Bedienknopf nicht.
        breit = breite
        hoch = hoehe

        self._feld = QRectF((breite - breit) / 2.0,
                            (hoehe - hoch) / 2.0, breit, hoch)
        # Einmal skalieren und behalten. Ein Bild dieser Groesse bei
        # jedem Atemzug neu zu rechnen wuerde das Fenster lahmlegen.
        self._bild = self._quelle.scaled(
            int(breit), int(hoch), Qt.IgnoreAspectRatio,
            Qt.SmoothTransformation)

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        self._feld_berechnen()
        self._legen()

    def _platz(self, marke):
        links, oben, breit, hoch = RAHMEN[marke]
        return QRectF(self._feld.x() + self._feld.width() * links,
                      self._feld.y() + self._feld.height() * oben,
                      self._feld.width() * breit,
                      self._feld.height() * hoch)

    def _legen(self):
        """Setzt jede Anzeige in ihren Rahmen."""
        if self._feld.isEmpty():
            return

        for schluessel, kachel in self.kacheln.items():
            kasten = self._platz(LAGEN[schluessel])
            # Zuhoeren teilt sich den Rahmen mit dem Zahnrad und
            # rueckt dafuer nach links.
            # PATCH-MARKE: rahmen-fuellen-12-august
            # Die Kachel fuellt ihren Rahmen ganz aus. Damit sind
            # alle gleich gross - so wie die Felder im Bild - und
            # keine kann darin verrutschen.
            if schluessel in ("zuhoeren", "stop"):
                # Zwei in einem Feld, jeder knapp zur Haelfte.
                kb = kasten.width() * 0.48
                links = kasten.x() + (0 if schluessel == "zuhoeren"
                                      else kasten.width() * 0.52)
            else:
                kb = kasten.width()
                links = kasten.x()

            kh = kasten.height()
            kachel.faktor = max(0.5, kb / float(BEREICHE.BREITE))
            kachel.setFixedSize(int(kb), int(kh))
            kachel.move(int(links), int(kasten.y()))
            kachel.update()

        for schluessel, (gast, eigen) in self._gaeste.items():
            kasten = self._platz(LAGEN[schluessel])
            # Mitwachsen wie die Kacheln. Wer die Methode nicht
            # hat, behaelt seine Groesse.
            # Dasselbe fuer Wetter, Uhr, Anrufe und Boerse:
            # ganzes Feld, keine eigene Rechnung je Kachel.
            if hasattr(gast, "skalieren"):
                gast.skalieren(kasten.width() / float(eigen))
            gast.setFixedSize(int(kasten.width()),
                              int(kasten.height()))
            gast.move(int(kasten.x()), int(kasten.y()))
            gast.update()

        # Das Zahnrad sitzt rechts im selben Rahmen wie Zuhoeren.
        # Oben rechts, ausserhalb der Rahmen. Im Rahmen war
        # es zu eng fuer drei Bedienelemente.
        seite = int(min(self._feld.height() * 0.055,
                        self._feld.width() * 0.031))
        seite = max(28, seite)
        self.zahnrad.setFixedSize(seite, seite)
        self.zahnrad.move(
            int(self._feld.right() - seite
                - self._feld.width() * 0.012),
            int(self._feld.y() + self._feld.height() * 0.012))
        self.zahnrad.raise_()

        # PATCH-MARKE ausschalter-15-august
        # Dieselbe Groesse, derselbe Randabstand, linke Ecke.
        self.ausschalter.setFixedSize(seite, seite)
        self.ausschalter.move(
            int(self._feld.x() + self._feld.width() * 0.012),
            int(self._feld.y() + self._feld.height() * 0.012))
        self.ausschalter.raise_()

    # ------------------------------------------------ Zeichnen

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        m.setRenderHint(QPainter.SmoothPixmapTransform)

        grund = QLinearGradient(0, 0, 0, self.height())
        grund.setColorAt(0.0, QColor(GRUND_OBEN))
        grund.setColorAt(1.0, QColor(GRUND_UNTEN))
        m.setPen(Qt.NoPen)
        m.setBrush(grund)
        m.drawRect(0, 0, self.width(), self.height())

        if self._bild is not None:
            m.drawPixmap(int(self._feld.x()), int(self._feld.y()),
                         self._bild)

        self._kern_zeichnen(m)

    def _kern_zeichnen(self, m):
        """Der Kern - je Zustand eine eigene Form und Bewegung."""
        if self._feld.isEmpty():
            return

        mitte = QPointF(self._feld.x() + self._feld.width() * KERN[0],
                        self._feld.y() + self._feld.height() * KERN[1])
        # Rund bleiben, auch wenn das Bild gestreckt ist:
        # Der Radius haengt an der kleineren Seite.
        radius = min(self._feld.width() * 0.56,
                     self._feld.height()) * KERN_RADIUS
        farbe = QColor(ZUSTANDSFARBEN.get(self._zustand,
                                          ZUSTANDSFARBEN["schlaeft"]))
        atem = 0.5 + 0.5 * math.sin(self._phase * 2 * math.pi)

        # Ein durchscheinender Schleier ueber dem runden
        # Bereich, wie hinter der Schrift in den Kacheln.
        # Der Kern des Bildes bleibt sichtbar, nur
        # gedaempft - und der Zustand leuchtet darauf.
        dunkel = QRadialGradient(mitte, radius * 4.2)
        dunkel.setColorAt(0.0, QColor(4, 10, 18, 200))
        dunkel.setColorAt(0.72, QColor(4, 10, 18, 165))
        dunkel.setColorAt(1.0, QColor(4, 10, 18, 0))
        m.setPen(Qt.NoPen)
        m.setBrush(dunkel)
        m.drawEllipse(mitte, radius * 4.2, radius * 4.2)

        # Ein weicher Schein unter allem, damit der Kern leuchtet
        # statt als Scheibe aufzuliegen.
        schein = QRadialGradient(mitte, radius * 3.6)
        innen = QColor(farbe)
        innen.setAlpha(int(110 + 70 * atem))
        aussen = QColor(farbe)
        aussen.setAlpha(0)
        schein.setColorAt(0.0, innen)
        schein.setColorAt(1.0, aussen)
        m.setPen(Qt.NoPen)
        m.setBrush(schein)
        m.drawEllipse(mitte, radius * 3.6, radius * 3.6)
        # Ein heller Punkt in der Mitte, in jeder Form. Er
        # sagt auch bei wenig Sehkraft, wo der Kern ist.
        hell = QColor(255, 255, 255, 210)
        m.setBrush(hell)
        m.drawEllipse(mitte, radius * 0.22, radius * 0.22)

        art = self._zustand
        # PATCH-MARKE: kern-klick-13-august
        # Offen heisst: Das Mikrofon ist auf. Dieselbe Form wie
        # beim Zuhoeren, weil es dasselbe ist.
        if art == "offen":
            art = "hoert"
        if art == "hoert":
            self._wellen(m, mitte, radius, farbe)
        elif art == "denkt":
            self._segmente(m, mitte, radius, farbe)
        elif art == "arbeitet":
            self._plasma(m, mitte, radius, farbe)
        elif art == "spricht":
            self._balken(m, mitte, radius, farbe)
        else:
            self._ruhe(m, mitte, radius, farbe, atem)

    def _ruhe(self, m, mitte, radius, farbe, atem):
        """Ein ruhiger Punkt, langsam atmend."""
        m.setPen(Qt.NoPen)
        m.setBrush(farbe)
        m.drawEllipse(mitte, radius * (0.78 + 0.14 * atem),
                      radius * (0.78 + 0.14 * atem))

    def _wellen(self, m, mitte, radius, farbe):
        """Ringe wandern nach aussen - der Kern hoert zu."""
        m.setPen(Qt.NoPen)
        m.setBrush(farbe)
        m.drawEllipse(mitte, radius * 0.62, radius * 0.62)

        m.setBrush(Qt.NoBrush)
        for lauf in range(3):
            weite = (self._phase + lauf / 3.0) % 1.0
            ring = radius * (0.8 + weite * 2.2)
            ton = QColor(farbe)
            ton.setAlpha(int(200 * (1.0 - weite)))
            stift = QPen(ton)
            stift.setWidthF(max(1.5, radius * 0.16 * (1.0 - weite)))
            m.setPen(stift)
            m.drawEllipse(mitte, ring, ring)

    def _segmente(self, m, mitte, radius, farbe):
        """Segmente kreisen umeinander - der Kern denkt nach."""
        m.setBrush(Qt.NoBrush)
        for lauf, anteil in enumerate((1.5, 1.1, 0.75)):
            ring = radius * anteil
            ton = QColor(farbe)
            ton.setAlpha(255 - lauf * 20)
            stift = QPen(ton)
            stift.setWidthF(max(2.6, radius * 0.30))
            stift.setCapStyle(Qt.FlatCap)
            m.setPen(stift)
            kasten = QRectF(mitte.x() - ring, mitte.y() - ring,
                            ring * 2, ring * 2)
            richtung = 1 if lauf % 2 == 0 else -1
            start = int((self._phase * 360 * richtung
                         + lauf * 90) * 16)
            m.drawArc(kasten, start, 110 * 16)
            m.drawArc(kasten, start + 180 * 16, 110 * 16)

        m.setPen(Qt.NoPen)
        m.setBrush(farbe)
        m.drawEllipse(mitte, radius * 0.34, radius * 0.34)

    def _plasma(self, m, mitte, radius, farbe):
        """Eine wabernde Welle - sie arbeitet.

        PATCH-MARKE: plasma-12-august
        Der Umriss entsteht aus drei ueberlagerten Wellen mit
        verschiedener Geschwindigkeit. Dadurch sieht die Form nie
        zweimal gleich aus und zappelt trotzdem nicht."""
        from PySide6.QtGui import QPainterPath

        takt = self._phase * 2 * math.pi
        m.setPen(Qt.NoPen)

        # Drei Umrisse, der aeusserste am schwaechsten. Das gibt
        # der Flaeche Tiefe, statt sie flach aufliegen zu lassen.
        for schicht, (weite, deckung, versatz) in enumerate(
                ((1.85, 55, 0.0), (1.45, 110, 1.1), (1.05, 235, 2.2))):
            weg = QPainterPath()
            schritte = 72
            for schritt in range(schritte + 1):
                winkel = schritt * 2 * math.pi / schritte
                wellen = (0.22 * math.sin(3 * winkel + takt * 1.6
                                          + versatz)
                          + 0.15 * math.sin(5 * winkel - takt * 1.1
                                            + versatz)
                          + 0.09 * math.sin(7 * winkel + takt * 2.3))
                strecke = radius * weite * (1.0 + wellen)
                punkt = QPointF(mitte.x() + math.cos(winkel) * strecke,
                                mitte.y() + math.sin(winkel) * strecke)
                if schritt == 0:
                    weg.moveTo(punkt)
                else:
                    weg.lineTo(punkt)
            weg.closeSubpath()

            ton = QColor(farbe)
            ton.setAlpha(deckung)
            m.setBrush(ton)
            m.drawPath(weg)

    def _balken(self, m, mitte, radius, farbe):
        """Balken schlagen aus - sie spricht."""
        m.setPen(Qt.NoPen)
        anzahl = 5
        breit = radius * 0.30
        abstand = radius * 0.52
        for lauf in range(anzahl):
            takt = abs(math.sin(self._phase * 2 * math.pi
                                + lauf * 1.1))
            hoch = radius * (0.5 + 1.5 * takt)
            ton = QColor(farbe)
            ton.setAlpha(int(180 + 70 * takt))
            m.setBrush(ton)
            x = mitte.x() + (lauf - (anzahl - 1) / 2.0) * abstand
            m.drawRoundedRect(
                QRectF(x - breit / 2.0, mitte.y() - hoch / 2.0,
                       breit, hoch),
                breit * 0.45, breit * 0.45)

    def mousePressEvent(self, ereignis):
        """Ein Klick auf den Kern legt sie schlafen.

        PATCH-MARKE: kern-klick-13-august
        Grosszuegig getroffen: der ganze Bereich um den Kern,
        nicht nur die kleine Scheibe. Ein Knopf, den man
        verfehlt, ist keiner."""
        if self._feld.isEmpty():
            super().mousePressEvent(ereignis)
            return

        mitte_x = self._feld.x() + self._feld.width() * KERN[0]
        mitte_y = self._feld.y() + self._feld.height() * KERN[1]
        radius = min(self._feld.width() * 0.56,
                     self._feld.height()) * KERN_RADIUS * 3.4

        stelle = ereignis.position()
        weit = ((stelle.x() - mitte_x) ** 2
                + (stelle.y() - mitte_y) ** 2) ** 0.5
        if weit <= radius:
            self.kern_geklickt.emit()
            return
        super().mousePressEvent(ereignis)

    # ------------------------------------------------ Kacheln

    def kachel(self, schluessel):
        return self.kacheln.get(schluessel)

    def zusatz_setzen(self, schluessel, text):
        kachel = self.kacheln.get(schluessel)
        if kachel is not None:
            kachel.setze_zusatz(text)
