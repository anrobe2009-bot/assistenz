"""Lisa - Wetterbild.

Die Woche als Kacheln.

Warum ueberhaupt ein Bild, wenn Lisa vorliest: Nicht jeder, der vor
diesem Rechner sitzt, ist auf das Ohr angewiesen. Der Benutzer selbst hat
vier Prozent Sehkraft - Formen und kraeftige Farben erkennt er, feine
Linien und kleine Zahlen nicht. Und mancher schaut mit.

Daraus folgen die Gestaltungsregeln hier:

Eine grosse Kachel fuer heute, sechs kleine fuer die Folgetage. Grosse
Zahlen, dicke Umrisse, kraeftige Farben. Jedes Wettersymbol wird
gezeichnet, nicht als Schriftzeichen gesetzt - so laesst es sich
beliebig vergroessern und bleibt scharf.

Das Symbol steht nie allein. Neben jeder Sonne, jeder Wolke steht der
Zustand als Wort. Wer das Bildzeichen nicht sicher erkennt, liest das
Wort; wer beides nicht sieht, hoert es.

Jede Kachel ist eine echte Schaltflaeche mit Tastaturfokus. Mit dem
Tabulator wandert man hindurch, Eingabetaste oder Leertaste laesst
Lisa den Tag vorlesen. Die Maus ist ein Weg von zweien, nicht der
einzige.
"""

import math

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QPainter, QPainterPath, QPen,
                           QPolygonF)
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import (QAbstractButton, QGridLayout, QSizePolicy,
                               QVBoxLayout, QWidget)

WARM = "#ff9052"
KALT = "#5ec8ff"
SCHRIFT = "#f2f6fa"
MATT = "#a9c0d4"
REGEN = "#3d6f9e"
SONNE = "#ffcf4d"
WOLKE = "#c6d6e4"
BLITZ = "#ffe066"
SCHNEE = "#eaf4ff"
GRUND = "#132234"
GRUND_HELL = "#1b3049"
RAHMEN = "#2c4c6e"
FOKUS = "#7fd4ff"


# --------------------------------------------------------- Symbole
def _sonne(m, x, y, r, farbe=SONNE):
    m.setPen(Qt.NoPen)
    m.setBrush(QColor(farbe))
    m.drawEllipse(QPointF(x, y), r, r)
    stift = QPen(QColor(farbe))
    stift.setWidth(max(3, int(r / 4)))
    stift.setCapStyle(Qt.RoundCap)
    m.setPen(stift)
    for schritt in range(8):
        winkel = math.radians(schritt * 45)
        m.drawLine(QPointF(x + math.cos(winkel) * r * 1.45,
                           y + math.sin(winkel) * r * 1.45),
                   QPointF(x + math.cos(winkel) * r * 1.95,
                           y + math.sin(winkel) * r * 1.95))
    m.setPen(Qt.NoPen)


def _wolke(m, x, y, b, farbe=WOLKE):
    m.setPen(Qt.NoPen)
    m.setBrush(QColor(farbe))
    weg = QPainterPath()
    weg.addEllipse(QPointF(x - b * 0.28, y), b * 0.30, b * 0.30)
    weg.addEllipse(QPointF(x + b * 0.02, y - b * 0.16), b * 0.36, b * 0.36)
    weg.addEllipse(QPointF(x + b * 0.32, y + b * 0.02), b * 0.27, b * 0.27)
    weg.addRect(QRectF(x - b * 0.28, y, b * 0.60, b * 0.30))
    m.drawPath(weg.simplified())


def _tropfen(m, x, y, b, anzahl=3):
    m.setPen(Qt.NoPen)
    m.setBrush(QColor(KALT))
    for schritt in range(anzahl):
        tx = x + (schritt - (anzahl - 1) / 2) * b * 0.30
        weg = QPainterPath()
        weg.moveTo(tx, y - b * 0.14)
        weg.cubicTo(tx + b * 0.13, y + b * 0.04,
                    tx + b * 0.09, y + b * 0.18,
                    tx, y + b * 0.18)
        weg.cubicTo(tx - b * 0.09, y + b * 0.18,
                    tx - b * 0.13, y + b * 0.04,
                    tx, y - b * 0.14)
        m.drawPath(weg)


def _flocken(m, x, y, b, anzahl=3):
    stift = QPen(QColor(SCHNEE))
    stift.setWidth(max(2, int(b / 22)))
    stift.setCapStyle(Qt.RoundCap)
    m.setPen(stift)
    for schritt in range(anzahl):
        fx = x + (schritt - (anzahl - 1) / 2) * b * 0.30
        r = b * 0.11
        for winkel in (0, 60, 120):
            bogen = math.radians(winkel)
            m.drawLine(QPointF(fx - math.cos(bogen) * r,
                               y - math.sin(bogen) * r),
                       QPointF(fx + math.cos(bogen) * r,
                               y + math.sin(bogen) * r))
    m.setPen(Qt.NoPen)


def _blitz(m, x, y, b):
    m.setPen(Qt.NoPen)
    m.setBrush(QColor(BLITZ))
    m.drawPolygon(QPolygonF([
        QPointF(x + b * 0.06, y - b * 0.18),
        QPointF(x - b * 0.12, y + b * 0.06),
        QPointF(x - b * 0.01, y + b * 0.06),
        QPointF(x - b * 0.08, y + b * 0.26),
        QPointF(x + b * 0.14, y - b * 0.02),
        QPointF(x + b * 0.02, y - b * 0.02)]))


def _nebel(m, x, y, b):
    stift = QPen(QColor(MATT))
    stift.setWidth(max(3, int(b / 14)))
    stift.setCapStyle(Qt.RoundCap)
    m.setPen(stift)
    for schritt in range(3):
        sy = y - b * 0.14 + schritt * b * 0.18
        weite = b * (0.34 if schritt == 1 else 0.28)
        m.drawLine(QPointF(x - weite, sy), QPointF(x + weite, sy))
    m.setPen(Qt.NoPen)


def _lage_pruefen(lage, regen):
    """Streicht Regen aus der Lage, wenn kaum welcher zu erwarten ist.

    Der Wetterdienst liefert Lage und Wahrscheinlichkeit getrennt. Die
    Lage beschreibt, was irgendwann am Tag vorkommen kann, die
    Prozentzahl sagt wie wahrscheinlich. Beides passt nicht immer
    zusammen: An einem Montag stand leichter Nieselregen bei acht
    Prozent - auf der Kachel erschienen Tropfen, obwohl der Benutzer zu
    Recht sagte, davon werde niemand nass.

    Unter zwanzig Prozent gewinnt deshalb die Zahl, und aus dem
    Nieselregen wird eine Wolke."""
    if regen is None or regen >= 20:
        return lage
    wort = (lage or "").lower()
    if any(w in wort for w in ("regen", "niesel", "schauer")):
        return "bedeckt"
    return lage


def zeichne_symbol(m, mitte_x, mitte_y, groesse, lage):
    """Malt das Wettersymbol zur Lage. Die Lage kommt als deutsches
    Wort aus assi_wetter, deshalb wird auf Wortteile geprueft und
    nicht auf Zahlenschluessel - das bleibt lesbar."""
    wort = (lage or "").lower()
    b = groesse

    if "gewitter" in wort:
        _wolke(m, mitte_x, mitte_y - b * 0.10, b)
        _blitz(m, mitte_x, mitte_y + b * 0.24, b)
        return
    if "schnee" in wort or "griesel" in wort:
        _wolke(m, mitte_x, mitte_y - b * 0.10, b)
        _flocken(m, mitte_x, mitte_y + b * 0.26, b)
        return
    if "regen" in wort or "nieselregen" in wort or "schauer" in wort:
        _wolke(m, mitte_x, mitte_y - b * 0.10, b)
        _tropfen(m, mitte_x, mitte_y + b * 0.24, b)
        return
    if "neblig" in wort:
        _nebel(m, mitte_x, mitte_y, b)
        return
    if "bedeckt" in wort:
        _wolke(m, mitte_x, mitte_y, b)
        return
    if "teilweise" in wort or "ueberwiegend klar" in wort:
        _sonne(m, mitte_x - b * 0.20, mitte_y - b * 0.16, b * 0.20)
        _wolke(m, mitte_x + b * 0.06, mitte_y + b * 0.08, b * 0.86)
        return
    _sonne(m, mitte_x, mitte_y, b * 0.26)


# --------------------------------------------------------- Kacheln
class Kachel(QAbstractButton):
    """Eine Kachel ist eine Schaltflaeche, keine Zeichnung.

    Das ist der Unterschied, auf den es hier ankommt: Als Schaltflaeche
    bekommt sie den Tastaturfokus, taucht beim Durchgehen mit dem
    Tabulator auf, meldet dem Screenreader ihren Namen und laesst sich
    mit der Eingabetaste ausloesen. Eine gemalte Flaeche kann das
    alles nicht."""

    def __init__(self, gross=False, parent=None):
        super().__init__(parent)
        self._gross = gross
        self._tag = {}
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        if gross:
            self.setMinimumHeight(210)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        else:
            self.setMinimumHeight(150)
            self.setMinimumWidth(104)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def setze(self, tag, ort=""):
        self._tag = dict(tag or {})
        self._ort = ort or ""
        self.setAccessibleName(self.satz())
        self.setAccessibleDescription(
            "Eingabetaste laesst Lisa diesen Tag vorlesen.")
        self.setToolTip(self.satz())
        self.update()

    def satz(self):
        """Derselbe Inhalt in Worten. Wird vorgelesen und ist zugleich
        der Name, den der Screenreader beim Fokus meldet - so hoert
        der Benutzer dasselbe, ob er tabbt oder ausloest."""
        tag = self._tag
        if not tag:
            return ""
        teile = []
        name = tag.get("tag") or tag.get("kurz") or ""
        if self._gross:
            kopf = "Heute"
            if tag.get("aktuell") is not None:
                kopf += ", gerade %d Grad" % tag["aktuell"]
            teile.append(kopf)
        elif name:
            teile.append(name)
        if tag.get("lage"):
            teile.append(tag["lage"])
        if tag.get("hoch") is not None and tag.get("tief") is not None:
            teile.append("zwischen %d und %d Grad"
                         % (tag["tief"], tag["hoch"]))
        if self._gross and tag.get("feuchte") is not None:
            teile.append("Luftfeuchtigkeit %d Prozent" % tag["feuchte"])
        if tag.get("regen"):
            teile.append("Regenwahrscheinlichkeit %d Prozent" % tag["regen"])
        return ", ".join(teile) + "."

    # ------------------------------------------------------- Malen
    def paintEvent(self, _):
        if not self._tag:
            return
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        flaeche = QRectF(3, 3, self.width() - 6, self.height() - 6)

        m.setPen(Qt.NoPen)
        # PATCH-MARKE: wetter-stil-13-august
        # Keine Fuellung: Das Feld darunter traegt den
        # Schleier. Sieben gefuellte Kaesten nebeneinander
        # tragen keine Bedeutung mehr.
        m.setBrush(Qt.NoBrush)
        m.drawRoundedRect(flaeche, 16, 16)

        # Der Fokusrahmen ist absichtlich dick und hell. Ein duenner
        # Strich ist bei vier Prozent Sehkraft kein Rahmen, sondern
        # eine Vermutung.
        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(5)
            m.setPen(stift)
        else:
            # PATCH-MARKE: wetter-stil-13-august
            # Durchsichtig statt eines eigenen Randes. Die
            # Trennung entsteht durch Abstand.
            stift = QPen(QColor(0, 0, 0, 0))
            stift.setWidth(2)
            m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        m.drawRoundedRect(flaeche, 16, 16)

        if self._gross:
            self._malen_gross(m, flaeche)
        else:
            self._malen_klein(m, flaeche)

    def _malen_gross(self, m, flaeche):
        tag = self._tag
        links = QRectF(flaeche.left(), flaeche.top(),
                       flaeche.width() * 0.44, flaeche.height())

        zeichne_symbol(m, links.center().x(),
                       links.top() + links.height() * 0.40,
                       min(links.width(), links.height()) * 0.44,
                       _lage_pruefen(tag.get("lage"), tag.get("regen")))

        m.setPen(QColor(SCHRIFT))
        m.setFont(QFont("Segoe UI", 15, QFont.Bold))
        m.drawText(QRectF(links.left(), links.bottom() - 52,
                          links.width(), 30),
                   Qt.AlignCenter, (tag.get("lage") or "").capitalize())
        m.setPen(QColor(MATT))
        m.setFont(QFont("Segoe UI", 12))
        m.drawText(QRectF(links.left(), links.bottom() - 26,
                          links.width(), 24),
                   Qt.AlignCenter, "Heute")

        rechts = QRectF(flaeche.left() + flaeche.width() * 0.46,
                        flaeche.top() + 12,
                        flaeche.width() * 0.50, flaeche.height() - 24)

        m.setPen(QColor(SCHRIFT))
        m.setFont(QFont("Segoe UI", 46, QFont.Bold))
        jetzt = ("%d" % tag["aktuell"] if tag.get("aktuell") is not None
                 else "--")
        m.drawText(QRectF(rechts.left(), rechts.top(),
                          rechts.width(), 62),
                   Qt.AlignLeft | Qt.AlignVCenter, jetzt + " Grad")

        zeile = rechts.top() + 70
        hoehe = 30
        m.setFont(QFont("Segoe UI", 14, QFont.Bold))
        for beschriftung, wert, farbe in (
                ("Hoechst", tag.get("hoch"), WARM),
                ("Tiefst", tag.get("tief"), KALT),
                ("Feuchte", tag.get("feuchte"), MATT),
                ("Regen", tag.get("regen"), REGEN)):
            m.setPen(QColor(MATT))
            m.drawText(QRectF(rechts.left(), zeile, rechts.width() * 0.52,
                              hoehe),
                       Qt.AlignLeft | Qt.AlignVCenter, beschriftung)
            m.setPen(QColor(farbe))
            if wert is None:
                text = "unbekannt"
            elif beschriftung in ("Feuchte", "Regen"):
                text = "%d %%" % wert
            else:
                text = "%d Grad" % wert
            m.drawText(QRectF(rechts.left() + rechts.width() * 0.52, zeile,
                              rechts.width() * 0.48, hoehe),
                       Qt.AlignLeft | Qt.AlignVCenter, text)
            zeile += hoehe

    def _malen_klein(self, m, flaeche):
        tag = self._tag
        m.setPen(QColor(SCHRIFT))
        m.setFont(QFont("Segoe UI", 14, QFont.Bold))
        m.drawText(QRectF(flaeche.left(), flaeche.top() + 8,
                          flaeche.width(), 24),
                   Qt.AlignCenter, tag.get("kurz") or "")

        zeichne_symbol(m, flaeche.center().x(),
                       flaeche.top() + flaeche.height() * 0.42,
                       min(flaeche.width(), flaeche.height()) * 0.36,
                       _lage_pruefen(tag.get("lage"), tag.get("regen")))

        m.setPen(QColor(WARM))
        m.setFont(QFont("Segoe UI", 17, QFont.Bold))
        m.drawText(QRectF(flaeche.left(), flaeche.bottom() - 58,
                          flaeche.width(), 26),
                   Qt.AlignCenter,
                   "--" if tag.get("hoch") is None else "%d" % tag["hoch"])
        m.setPen(QColor(KALT))
        m.setFont(QFont("Segoe UI", 15, QFont.Bold))
        m.drawText(QRectF(flaeche.left(), flaeche.bottom() - 32,
                          flaeche.width(), 26),
                   Qt.AlignCenter,
                   "--" if tag.get("tief") is None else "%d" % tag["tief"])


class Wetterbild(QWidget):
    """Die ganze Woche: eine grosse Kachel oben, sechs kleine darunter.

    Das Wetterbild spricht nicht selbst. Es meldet ueber das Signal
    vorlesen, was gesagt werden soll, und ueberlaesst das Reden der
    Stimme - sonst haette jede Anzeige ihren eigenen Sprechweg."""

    vorlesen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("Wetter der Woche")
        self.setAccessibleDescription(
            "Eine grosse Kachel fuer heute, darunter sechs Kacheln fuer "
            "die Folgetage. Mit dem Tabulator durchgehen, mit der "
            "Eingabetaste vorlesen lassen.")
        self._ort = ""

        haupt = QVBoxLayout(self)
        haupt.setContentsMargins(0, 0, 0, 0)
        haupt.setSpacing(10)

        self.heute = Kachel(gross=True)
        self.heute.clicked.connect(self._gesprochen)
        haupt.addWidget(self.heute, 3)

        reihe = QGridLayout()
        reihe.setSpacing(8)
        self.tage = []
        # PATCH-MARKE: wetter-zwei-reihen-13-august
        # Vierzehn Kacheln, zwei Reihen zu je sieben. Was
        # nicht gebraucht wird, bleibt versteckt und nimmt
        # keinen Platz.
        for spalte in range(14):
            kachel = Kachel(gross=False)
            kachel.clicked.connect(self._gesprochen)
            kachel.hide()
            reihe.addWidget(kachel, spalte // 7,
                            spalte % 7)
            self.tage.append(kachel)
        haupt.addLayout(reihe, 2)

    # Der dritte Wert bleibt stehen, auch wenn immer Kacheln gezeigt
    # werden: lisa.py ruft mit drei Werten auf, und ein Aufruf, der
    # frueher lief, soll nicht am Umbau scheitern.
    def setze(self, ort, tage, modus="kacheln"):
        self._ort = ort or ""
        liste = list(tage or [])
        if not liste:
            self.leeren()
            return
        self.heute.setze(liste[0], self._ort)
        self.heute.show()
        for stelle, kachel in enumerate(self.tage):
            if stelle + 1 < len(liste):
                kachel.setze(liste[stelle + 1], self._ort)
                kachel.show()
            else:
                kachel.hide()
        self.setVisible(True)
        self.update()

    def paintEvent(self, _):
        """Schleier und goldene Winkel, wie bei den
        Einstellungsfeldern.

        PATCH-MARKE: wetter-stil-13-august
        Seit dem Umbau schwebt die Anzeige ueber dem Dashboard.
        Ohne Schleier laufen die Zahlen ueber Leiterbahnen und
        Rahmen und sind nicht mehr zu lesen."""
        from PySide6.QtGui import QPainter, QPen, QColor
        from PySide6.QtCore import Qt as _Qt

        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()

        m.setPen(_Qt.NoPen)
        m.setBrush(QColor(6, 14, 24, 214))
        m.drawRect(0, 0, breite, hoehe)

        gold = QPen(QColor("#d8b26a"))
        gold.setWidth(3)
        gold.setCapStyle(_Qt.FlatCap)
        m.setPen(gold)
        m.setBrush(_Qt.NoBrush)
        laenge = max(16, int(min(breite, hoehe) * 0.06))
        versatz = 4
        for x, y, richtung_x, richtung_y in (
                (versatz, versatz, 1, 1),
                (breite - versatz, versatz, -1, 1),
                (versatz, hoehe - versatz, 1, -1),
                (breite - versatz, hoehe - versatz, -1, -1)):
            m.drawLine(x, y, x + laenge * richtung_x, y)
            m.drawLine(x, y, x, y + laenge * richtung_y)

    def leeren(self):
        self.hide()

    def _gesprochen(self):
        absender = self.sender()
        if absender is not None:
            satz = absender.satz()
            if satz:
                self.vorlesen.emit(satz)


def zeilen(tage):
    """Dieselben Angaben als Text, eine Zeile je Tag.

    Wird zurzeit nicht angezeigt - die Kacheln tragen ihren Inhalt
    selbst als Namen und werden vom Screenreader vorgelesen. Die
    Funktion bleibt, weil andere Stellen sie noch aufrufen."""
    fertig = []
    for tag in tage:
        teil = "%s: %s bis %s Grad" % (
            tag["tag"],
            "unbekannt" if tag["tief"] is None else tag["tief"],
            "unbekannt" if tag["hoch"] is None else tag["hoch"])
        if tag.get("lage"):
            teil += ", %s" % tag["lage"]
        if tag.get("regen"):
            nass = any(w in tag["lage"].lower()
                       for w in ("regen", "schauer", "niesel", "gewitter"))
            teil += (", Wahrscheinlichkeit %d Prozent" % tag["regen"]
                     if nass else
                     ", Regenwahrscheinlichkeit %d Prozent" % tag["regen"])
        fertig.append(teil)
    return fertig
