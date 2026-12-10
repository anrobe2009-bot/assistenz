"""Assistenz - die Wetterkachel fuer heute.

DIE FLAECHE IST DAS WETTER

Als einzige Kachel ist sie gefuellt, und ihre Fuellung traegt
selbst die Auskunft: goldener Himmel bei Sonne, graue Schwaden
bei Wolken, blaugrau mit fallenden Tropfen bei Regen, weisse
Flocken bei Schnee. Wer nur Farbflaechen erkennt, weiss damit
schon Bescheid, bevor er eine Zahl liest.

Das Wort steht trotzdem darin. Ein Bildzeichen steht nie allein -
fuer den Screenreader und fuer den, der Formen nicht erkennt.

VIER WERTE

Temperatur gross, dazu Hoechstwert, Regenwahrscheinlichkeit und
Luftfeuchtigkeit. Mehr wuerde die Kachel zur Tabelle machen.

ALLES WAECHST MIT

Kein fester Schriftgrad. Wird das Fenster gross, wird die Schrift
gross; wird es klein, wird sie klein. Die Aufteilung bleibt dabei
gleich, es aendert sich nur der Massstab.
"""

import assi_wetter as WETTER

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter,
                           QPen)
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

from assi_ohr import log

# Alle zehn Minuten nachsehen. Oefter bringt nichts - die
# Vorhersage aendert sich langsamer.
TAKT_MS = 600000

BREITE = 230
HOEHE = 110

GELB = "#f0c419"
HELL = "#f2f6fa"
GRAU = "#9fb0c0"
FOKUS = "#7fd4ff"


def _art(lage):
    """Ordnet die Wetterlage einer der gezeichneten Fassungen zu."""
    text = (lage or "").lower()
    for wort in ("gewitter",):
        if wort in text:
            return "gewitter"
    for wort in ("schnee", "flocken", "graupel"):
        if wort in text:
            return "schnee"
    for wort in ("regen", "niesel", "schauer", "nass"):
        if wort in text:
            return "regen"
    for wort in ("nebel", "dunst"):
        if wort in text:
            return "nebel"
    for wort in ("bedeckt", "bewoelkt", "bewölkt", "wolk", "truebe",
                 "trübe"):
        if wort in text:
            return "wolken"
    return "sonne"


class _Holer(QThread):
    """Holt die Vorhersage im Hintergrund.

    Ein eigener Faden, weil ein Netzzugriff das Fenster sonst
    anhaelt. Fuer einen blinden Nutzer ist ein eingefrorenes
    Fenster besonders schlecht: Er sieht nicht, dass es lebt."""

    fertig = Signal(object)

    def run(self):
        try:
            name, liste = WETTER.vorhersage(tage=7)
            if liste:
                self.fertig.emit({"ort": name, "heute": liste[0]})
        except Exception as e:
            log("Heutekachel: %s" % e, "error")


class HeuteKachel(QAbstractButton):
    """Das Wetter fuer heute, als Flaeche und als Zahlen."""

    vorlesen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(BREITE, HOEHE)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        self.faktor = 1.0
        self._ort = ""
        self._aktuell = None
        self._lage = ""
        self._hoch = None
        self._tief = None
        self._regen = None
        self._feuchte = None
        self._holer = None

        self._leer_beschriften()
        self.clicked.connect(self._ansagen)

        self._takt = QTimer(self)
        self._takt.timeout.connect(self.auffrischen)
        self._takt.start(TAKT_MS)
        # Nicht sofort: Beim Start laeuft das Vorwaermen bereits.
        QTimer.singleShot(3000, self.auffrischen)

    # ------------------------------------------------- Groesse

    def skalieren(self, faktor):
        self.faktor = max(0.45, float(faktor))
        self.setFixedSize(int(BREITE * self.faktor),
                          int(HOEHE * self.faktor))
        self.update()

    def _schrift(self, punkte, fett=False):
        hoehe = max(self.height(), 1)
        # Die Schrift haengt an der Hoehe der Kachel, nicht an
        # einem festen Grad. So bleibt das Verhaeltnis gleich,
        # egal wie gross das Fenster gezogen wird.
        groesse = max(7, int(punkte * hoehe / float(HOEHE)))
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
        heute = paket.get("heute") or {}
        self._ort = paket.get("ort") or ""
        self._aktuell = heute.get("aktuell")
        self._lage = heute.get("lage") or ""
        self._hoch = heute.get("hoch")
        self._tief = heute.get("tief")
        self._regen = heute.get("regen")
        for schluessel in ("feuchte", "luftfeuchte", "feuchtigkeit"):
            if heute.get(schluessel) is not None:
                self._feuchte = heute.get(schluessel)
                break
        self._beschriften()
        self.update()

    # -------------------------------------------- Screenreader

    def _leer_beschriften(self):
        self.setAccessibleName("Wetter heute, wird geladen")
        self.setAccessibleDescription(
            "Eingabetaste liest das Wetter fuer heute vor.")

    def _beschriften(self):
        teile = ["Wetter heute"]
        if self._aktuell is not None:
            teile.append("%d Grad" % self._aktuell)
        if self._lage:
            teile.append(self._lage)
        if self._hoch is not None:
            teile.append("hoechstens %d Grad" % self._hoch)
        if self._regen is not None:
            teile.append("%d Prozent Regen" % self._regen)
        if self._feuchte is not None:
            teile.append("%d Prozent Luftfeuchte" % self._feuchte)
        self.setAccessibleName(", ".join(teile))

    # ------------------------------------------------ Zeichnen

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        # PATCH-MARKE: wetterkante-12-august
        # Eckig wie die uebrigen Kacheln - sie soll im Bild
        # liegen, nicht darauf.
        ecke = 0
        flaeche = QRectF(0, 0, breite, hoehe)

        m.setClipping(True)
        weg = self._runde_flaeche(flaeche, ecke)
        m.setClipPath(weg)
        # PATCH-MARKE: wetterkachel-schlicht-13-august
        self._symbol(m, breite, hoehe)
        m.setClipping(False)

        # Kein eigener Rand: Der goldene Rahmen des Bildes
        # steht schon da, ein zweiter daneben ergibt einen
        # Doppelstrich.

        if self.hasFocus():
            # PATCH-MARKE: fokusrahmen-13-august
            # Den Pinsel zuruecknehmen. _symbol laesst ihn gelb
            # gesetzt zurueck, und ein Rechteck wird mit dem
            # Pinsel gefuellt, der gerade eingestellt ist - die
            # Kachel war danach ganz gelb.
            m.setBrush(Qt.NoBrush)
            stift = QPen(QColor(FOKUS))
            stift.setWidth(max(2, int(hoehe * 0.035)))
            m.setPen(stift)
            m.drawRect(QRectF(1, 1, breite - 2, hoehe - 2))

        if self._aktuell is None:
            m.setPen(QColor(HELL))
            m.setFont(self._schrift(15))
            m.drawText(QRectF(0, 0, breite, hoehe), Qt.AlignCenter,
                       "Wetter laedt")
            return

        self._nur_temperatur(m, breite, hoehe)

    @staticmethod
    def _runde_flaeche(kasten, ecke):
        from PySide6.QtGui import QPainterPath
        weg = QPainterPath()
        weg.addRoundedRect(kasten, ecke, ecke)
        return weg

    def _symbol(self, m, breite, hoehe):
        """Das Wettersymbol rechts, freistehend.

        PATCH-MARKE: wetterkachel-schlicht-13-august
        Ohne Grundflaeche: Die Kachel soll im Bild liegen, nicht
        darauf. Form und Farbe zugleich - die Silhouette traegt
        bei wenig Sehkraft mehr als der Farbton."""
        from PySide6.QtGui import QPolygonF

        art = _art(self._lage)
        mitte_x = breite * 0.78
        mitte_y = hoehe * 0.42
        gross = min(breite * 0.13, hoehe * 0.26)

        m.setPen(Qt.NoPen)

        if art == "sonne":
            schein = QColor(255, 214, 92, 70)
            m.setBrush(schein)
            m.drawEllipse(QPointF(mitte_x, mitte_y),
                          gross * 1.7, gross * 1.7)
            m.setBrush(QColor(255, 205, 60))
            m.drawEllipse(QPointF(mitte_x, mitte_y), gross, gross)

            # Acht Strahlen. Sie machen die Sonne auch dann
            # erkennbar, wenn der Kreis klein wird.
            import math
            stift = QPen(QColor(255, 205, 60))
            stift.setWidthF(max(1.8, gross * 0.20))
            stift.setCapStyle(Qt.RoundCap)
            m.setPen(stift)
            for lauf in range(8):
                winkel = lauf * math.pi / 4.0
                innen = QPointF(
                    mitte_x + math.cos(winkel) * gross * 1.35,
                    mitte_y + math.sin(winkel) * gross * 1.35)
                aussen = QPointF(
                    mitte_x + math.cos(winkel) * gross * 1.85,
                    mitte_y + math.sin(winkel) * gross * 1.85)
                m.drawLine(innen, aussen)
            return

        m.setPen(Qt.NoPen)
        if art in ("wolken", "regen", "schnee", "gewitter",
                   "nebel"):
            wolke = QColor(214, 224, 234,
                           170 if art == "nebel" else 235)
            m.setBrush(wolke)
            for x, y, r in ((-0.75, 0.18, 0.62),
                            (0.0, -0.12, 0.90),
                            (0.78, 0.20, 0.58)):
                m.drawEllipse(
                    QPointF(mitte_x + gross * x,
                            mitte_y + gross * y),
                    gross * r, gross * r)

        if art == "regen":
            stift = QPen(QColor(150, 200, 245))
            stift.setWidthF(max(1.6, gross * 0.20))
            stift.setCapStyle(Qt.RoundCap)
            m.setPen(stift)
            for lauf, versatz in enumerate((-0.75, 0.0, 0.75)):
                oben = mitte_y + gross * 0.95
                m.drawLine(
                    QPointF(mitte_x + gross * versatz, oben),
                    QPointF(mitte_x + gross * (versatz - 0.18),
                            oben + gross * 0.75))
        elif art == "schnee":
            m.setPen(Qt.NoPen)
            m.setBrush(QColor(240, 248, 255))
            for versatz in (-0.75, 0.0, 0.75):
                m.drawEllipse(
                    QPointF(mitte_x + gross * versatz,
                            mitte_y + gross * 1.25),
                    gross * 0.17, gross * 0.17)
        elif art == "gewitter":
            m.setPen(Qt.NoPen)
            m.setBrush(QColor(255, 216, 80))
            blitz = QPolygonF([
                QPointF(mitte_x + gross * 0.10,
                        mitte_y + gross * 0.75),
                QPointF(mitte_x - gross * 0.35,
                        mitte_y + gross * 1.60),
                QPointF(mitte_x - gross * 0.02,
                        mitte_y + gross * 1.60),
                QPointF(mitte_x - gross * 0.28,
                        mitte_y + gross * 2.30),
                QPointF(mitte_x + gross * 0.55,
                        mitte_y + gross * 1.35),
                QPointF(mitte_x + gross * 0.16,
                        mitte_y + gross * 1.35)])
            m.drawPolygon(blitz)

    def _nur_temperatur(self, m, breite, hoehe):
        """Die aktuelle Temperatur, sonst nichts.

        PATCH-MARKE: wetterkachel-schlicht-13-august
        Hoechstwert, Regen und Luftfeuchte fallen aus der Kachel
        heraus. Sie stehen weiter im gesprochenen Satz und im
        Namen fuer den Screenreader - dort kosten sie keinen
        Platz und sind vollstaendig.

        Die Schrift traegt ihren Schatten selbst: Ueber einer
        goldenen Leiterbahn waere helle Schrift sonst nicht zu
        lesen, und eine Flaeche darunter sah aus wie ein
        aufgeklebter Kasten."""
        rand = breite * 0.07
        versatz = max(1.0, hoehe * 0.016)
        text = "%d\u00b0" % self._aktuell
        kasten = QRectF(rand, 0, breite * 0.60, hoehe)
        richtung = Qt.AlignLeft | Qt.AlignVCenter

        m.setFont(self._schrift(44, True))
        m.setPen(QColor(4, 10, 18, 220))
        for dx, dy in ((-versatz, 0), (versatz, 0),
                       (0, -versatz), (0, versatz)):
            m.drawText(kasten.translated(dx, dy), richtung, text)
        m.setPen(QColor(HELL))
        m.drawText(kasten, richtung, text)

    def _randfarbe(self):
        art = _art(self._lage)
        return {"sonne": "#f0c419", "wolken": "#b6c2ce",
                "regen": "#7fb2e0", "schnee": "#e6f0f8",
                "gewitter": "#c9a0e0",
                "nebel": "#c0c8d0"}.get(art, "#f0c419")

    def _himmel(self, m, breite, hoehe):
        """Das Wettersymbol rechts in der Kachel.

        PATCH-MARKE: wetter-klar-12-august
        Frueher war hier ein gemalter Himmel ueber die halbe
        Kachel. Zusammen mit dem Schleier hinter der Schrift ergab
        das einen zweifarbigen Kasten, der aussah, als sei etwas
        kaputt. Jetzt scheint das Bild durch, und nur das Symbol
        steht darauf."""
        art = _art(self._lage)
        mitte_x = breite * 0.80
        mitte_y = hoehe * 0.42
        gross = hoehe * 0.26

        if art == "sonne":
            m.setPen(Qt.NoPen)
            schein = QColor(255, 214, 92, 90)
            m.setBrush(schein)
            m.drawEllipse(QPointF(mitte_x, mitte_y),
                          gross * 1.5, gross * 1.5)
            m.setBrush(QColor(255, 205, 60))
            m.drawEllipse(QPointF(mitte_x, mitte_y), gross, gross)
            return

        # Alles Uebrige hat eine Wolke.
        m.setPen(Qt.NoPen)
        wolke = QColor(228, 236, 244, 245)
        if art == "gewitter":
            wolke = QColor(176, 186, 200, 245)
        m.setBrush(wolke)
        for x, y, r in ((-0.55, 0.10, 0.62), (0.0, -0.20, 0.86),
                        (0.60, 0.10, 0.55)):
            m.drawEllipse(QPointF(mitte_x + gross * x,
                                  mitte_y + gross * y),
                          gross * r, gross * r)

        if art == "regen":
            stift = QPen(QColor(120, 200, 255))
            stift.setWidthF(max(2.0, hoehe * 0.032))
            stift.setCapStyle(Qt.RoundCap)
            m.setPen(stift)
            for lauf, versatz in enumerate((-0.7, 0.0, 0.7)):
                oben = mitte_y + gross * 0.85
                m.drawLine(
                    QPointF(mitte_x + gross * versatz, oben),
                    QPointF(mitte_x + gross * (versatz - 0.18),
                            oben + gross * 0.75))
        elif art == "schnee":
            m.setPen(Qt.NoPen)
            m.setBrush(QColor(255, 255, 255))
            for lauf, versatz in enumerate((-0.7, 0.0, 0.7)):
                m.drawEllipse(
                    QPointF(mitte_x + gross * versatz,
                            mitte_y + gross * (1.1 + (lauf % 2) * 0.4)),
                    gross * 0.14, gross * 0.14)
        elif art == "gewitter":
            from PySide6.QtGui import QPolygonF
            m.setPen(Qt.NoPen)
            m.setBrush(QColor(255, 216, 80))
            blitz = QPolygonF([
                QPointF(mitte_x + gross * 0.10, mitte_y + gross * 0.75),
                QPointF(mitte_x - gross * 0.32, mitte_y + gross * 1.55),
                QPointF(mitte_x - gross * 0.02, mitte_y + gross * 1.55),
                QPointF(mitte_x - gross * 0.22, mitte_y + gross * 2.20),
                QPointF(mitte_x + gross * 0.42, mitte_y + gross * 1.30),
                QPointF(mitte_x + gross * 0.10, mitte_y + gross * 1.30)])
            m.drawPolygon(blitz)
        return

    def _himmel_alt(self, m, breite, hoehe):
        """Nicht mehr benutzt - der alte gemalte Himmel."""
        art = _art(self._lage)
        verlauf = QLinearGradient(0, 0, 0, hoehe)

        if art == "sonne":
            verlauf.setColorAt(0.0, QColor("#2a6ea8"))
            verlauf.setColorAt(1.0, QColor("#8fc4e8"))
        elif art == "wolken":
            verlauf.setColorAt(0.0, QColor("#43505e"))
            verlauf.setColorAt(1.0, QColor("#8794a2"))
        elif art == "regen":
            verlauf.setColorAt(0.0, QColor("#2b3a4a"))
            verlauf.setColorAt(1.0, QColor("#5a7286"))
        elif art == "schnee":
            verlauf.setColorAt(0.0, QColor("#4a5a6c"))
            verlauf.setColorAt(1.0, QColor("#aebecd"))
        elif art == "gewitter":
            verlauf.setColorAt(0.0, QColor("#232a3a"))
            verlauf.setColorAt(1.0, QColor("#4c4460"))
        else:
            verlauf.setColorAt(0.0, QColor("#4a5560"))
            verlauf.setColorAt(1.0, QColor("#98a3ad"))

        m.setPen(Qt.NoPen)
        m.setBrush(verlauf)
        m.drawRect(0, 0, breite, hoehe)

        if art == "sonne":
            m.setBrush(QColor(255, 214, 92, 235))
            m.drawEllipse(QPointF(breite * 0.80, hoehe * 0.26),
                          hoehe * 0.20, hoehe * 0.20)
            schein = QColor(255, 214, 92, 70)
            m.setBrush(schein)
            m.drawEllipse(QPointF(breite * 0.80, hoehe * 0.26),
                          hoehe * 0.32, hoehe * 0.32)
            return

        if art in ("wolken", "regen", "schnee", "gewitter", "nebel"):
            wolke = QColor(236, 241, 246, 210 if art != "gewitter" else 150)
            m.setBrush(wolke)
            for x, y, r in ((0.66, 0.28, 0.17), (0.78, 0.22, 0.21),
                            (0.90, 0.29, 0.15)):
                m.drawEllipse(QPointF(breite * x, hoehe * y),
                              hoehe * r, hoehe * r)

        if art == "regen":
            stift = QPen(QColor(190, 224, 255, 220))
            stift.setWidthF(max(1.4, hoehe * 0.022))
            stift.setCapStyle(Qt.RoundCap)
            m.setPen(stift)
            for lauf, x in enumerate((0.64, 0.72, 0.80, 0.88)):
                oben = hoehe * (0.52 + (lauf % 2) * 0.07)
                m.drawLine(QPointF(breite * x, oben),
                           QPointF(breite * (x - 0.02),
                                   oben + hoehe * 0.17))
        elif art == "schnee":
            m.setPen(Qt.NoPen)
            m.setBrush(QColor(255, 255, 255, 235))
            for lauf, x in enumerate((0.65, 0.73, 0.81, 0.89)):
                y = hoehe * (0.58 + (lauf % 2) * 0.10)
                m.drawEllipse(QPointF(breite * x, y),
                              hoehe * 0.033, hoehe * 0.033)
        elif art == "gewitter":
            m.setPen(Qt.NoPen)
            m.setBrush(QColor(255, 226, 120, 245))
            from PySide6.QtGui import QPolygonF
            blitz = QPolygonF([
                QPointF(breite * 0.79, hoehe * 0.48),
                QPointF(breite * 0.73, hoehe * 0.74),
                QPointF(breite * 0.78, hoehe * 0.74),
                QPointF(breite * 0.74, hoehe * 0.95),
                QPointF(breite * 0.85, hoehe * 0.66),
                QPointF(breite * 0.79, hoehe * 0.66)])
            m.drawPolygon(blitz)

    def _werte(self, m, breite, hoehe):
        """Temperatur gross, darunter die drei kleinen Angaben."""
        # Ein dunkler Schleier nur links, wo die Schrift steht -
        # ueber einer hellen Wolke waere sie sonst nicht lesbar.
        # PATCH-MARKE: wetterschrift-12-august
        # Kein Schleier: Seine Kante lief sichtbar mitten
        # durch die Kachel. Die Schrift traegt ihren
        # Schatten jetzt selbst.

        rand = breite * 0.055

        def mit_schatten(kasten, ausrichtung, text, farbe):
            """Schreibt mit dunklem Schatten dahinter.

            Ueber einer goldenen Leiterbahn waere helle Schrift
            sonst nicht zu lesen - und eine Flaeche darunter sah
            aus wie ein aufgeklebter Kasten."""
            versatz = max(1.0, hoehe * 0.014)
            m.setPen(QColor(4, 10, 18, 220))
            for dx, dy in ((-versatz, 0), (versatz, 0),
                           (0, -versatz), (0, versatz)):
                m.drawText(kasten.translated(dx, dy),
                           ausrichtung, text)
            m.setPen(QColor(farbe))
            m.drawText(kasten, ausrichtung, text)

        m.setFont(self._schrift(38, True))
        mit_schatten(
            QRectF(rand, hoehe * 0.04, breite * 0.56,
                   hoehe * 0.50),
            Qt.AlignLeft | Qt.AlignVCenter,
            "%d\u00b0" % self._aktuell, HELL)

        m.setFont(self._schrift(13))
        mit_schatten(
            QRectF(rand, hoehe * 0.52, breite * 0.60,
                   hoehe * 0.22),
            Qt.AlignLeft | Qt.AlignVCenter,
            self._lage.capitalize()[:22], HELL)

        # Drei Werte in einer Zeile, jeder mit seinem Wort davor.
        teile = []
        if self._hoch is not None:
            teile.append("max %d\u00b0" % self._hoch)
        if self._regen is not None:
            teile.append("Regen %d%%" % self._regen)
        if self._feuchte is not None:
            teile.append("Feuchte %d%%" % self._feuchte)

        if teile:
            m.setFont(self._schrift(10))
            mit_schatten(
                QRectF(rand * 0.6, hoehe * 0.76,
                       breite - rand * 1.2, hoehe * 0.20),
                Qt.AlignLeft | Qt.AlignVCenter,
                "  ".join(teile), GELB)

    # ---------------------------------------------------- Ansage

    def satz(self):
        """Der heutige Tag als ganzer Satz, wie man ihn sagt."""
        if self._aktuell is None:
            return "Die Wetterdaten habe ich noch nicht."
        teile = ["In %s ist es gerade %d Grad, %s."
                 % (self._ort or "K\u00f6ln", self._aktuell, self._lage)]
        if self._hoch is not None and self._tief is not None:
            teile.append("Heute zwischen %d und %d Grad."
                         % (self._tief, self._hoch))
        if self._feuchte is not None:
            teile.append("Luftfeuchtigkeit %d Prozent." % self._feuchte)
        if self._regen is not None:
            if self._regen < 20:
                teile.append("Regen ist kaum zu erwarten.")
            elif self._regen < 60:
                teile.append("Regenwahrscheinlichkeit %d Prozent."
                             % self._regen)
            else:
                teile.append("Es regnet mit %d Prozent "
                             "Wahrscheinlichkeit, den Schirm brauchst "
                             "du." % self._regen)
        return " ".join(teile)

    def _ansagen(self):
        self.vorlesen.emit(self.satz())
