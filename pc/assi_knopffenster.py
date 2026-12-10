"""Assistenz - der grosse Anruf-Knopf als eigenes Fenster ueber allem.

WARUM

Die rote Kachel im Hauptfenster (assi_telefonbild) hilft nur, wenn das
Hauptfenster vorn liegt. Unter Wayland kann sich ein Programm nicht
selbst nach vorn holen (Qt meldet "This plugin does not support
raise()"); liegt ein anderes Programm vorn, bleibt die Kachel verdeckt.
Menschen im Raum, die sehen koennen, brauchen aber einen Knopf, der
waehrend jedes Anrufs zu sehen ist.

WAS

Ein grosses Fenster unten in der Mitte des Hauptbildschirms, etwa
halb so breit wie der Bildschirm und gut ein Fuenftel so hoch.

  auflegen   roter Knopf "Auflegen", darunter der Zustand und der Name
  eingehend  links gruen "Annehmen", rechts rot "Ablehnen"
  stopp      gelber Knopf "Stopp" (nur beim Klingeln eines Alarms),
             darunter der Text des Alarms

Ein Klick (auch Touch) irgendwo auf dem Knopf loest aus: Das Fenster
meldet geklickt(aktion) mit auflegen, annehmen, ablehnen oder stopp. Es nimmt
nie den Tastaturfokus (WindowDoesNotAcceptFocus) und verschiebt
nichts.

Im Fenster steht nie eine Rufnummer, nur ein Name oder "Handy"
(text_sicher).

Farben: die Anruffarben der Kachel (assi_telefonbild: ROT, GRUEN) mit
der Schriftfarbe der Kachel; Kontrast mindestens 4,5 zu 1 (geprueft in
test_anruf_knopf und im Layout-Pruefer). Groessen aus dem Massstab
(assi_masstab). Diese Datei laedt keine Audio-Module: Sie laeuft auch im
Hilfsprozess (assi_rand_prozess, XWayland).
"""

import re

from PySide6.QtCore import QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

try:
    from assi_telefonbild import GRUEN, ROT
except Exception:                       # Hilfsprozess ohne die Kachel
    GRUEN = "#3fbf6f"
    ROT = "#e05252"
TEXT = "#11161d"                        # Schriftfarbe der Kachel
# PATCH-MARKE: auflegen-knopf-08-dezember
# Der Auflegen-Knopf: dunkles Rot, weisse Schrift, Hoerer-Symbol.
try:
    from assi_hoerer import ROT_AUFLEGEN, SCHRIFT_AUFLEGEN, hoerer_zeichnen
except Exception:                       # pragma: no cover
    ROT_AUFLEGEN = "#a8201a"
    SCHRIFT_AUFLEGEN = "#ffffff"
    hoerer_zeichnen = None
try:                                    # Gelb: Achtung (assi_farben)
    from assi_farben import farbe as _farbe
    GELB = _farbe("achtung")["rand"]
except Exception:
    GELB = "#DBCB61"

BREITE_ANTEIL = 0.50
HOEHE_ANTEIL = 0.22
RAND_UNTEN_ANTEIL = 0.04
MIN_BREITE = 240
MIN_HOEHE = 120
# Eingehend sind es zwei Haelften: Jedes Wort ("Annehmen", "Ablehnen")
# braucht seine Breite, auch auf schmalen Bildschirmen.
MIN_BREITE_EINGEHEND = 560

ZUSTAENDE = ("Wird gewählt", "Es klingelt", "Gespräch läuft")


def text_sicher(text):
    """Der Anzeigetext ohne Rufnummer: Enthaelt er fuenf oder mehr
    Ziffern (auch verteilt), wird er zu 'unbekannt'."""
    t = (text or "").strip()
    if len(re.findall(r"\d", t)) >= 5:
        return "unbekannt"
    return t[:60]


def knopf_rechteck(bildschirm, faktor=1.0, art="auflegen"):
    """Lage und Groesse des Knopfes in Bildschirmkoordinaten: unten in
    der Mitte, 50 Prozent breit, 22 Prozent hoch (mindestens 240 mal 120
    mal Massstab, eingehend mindestens 560 breit), mit Abstand zum
    unteren Rand; nie ausserhalb."""
    faktor = max(0.5, float(faktor))
    mindest = MIN_BREITE_EINGEHEND if art == "eingehend" else MIN_BREITE
    breite = max(int(round(mindest * faktor)),
                 int(round(bildschirm.width() * BREITE_ANTEIL)))
    hoehe = max(int(round(MIN_HOEHE * faktor)),
                int(round(bildschirm.height() * HOEHE_ANTEIL)))
    breite = min(breite, bildschirm.width())
    # Auf hohen, schmalen Bildschirmen nicht hoeher als halb so breit wie
    # der Knopf (sonst werden die Haelften schmale Streifen).
    hoehe = min(hoehe, max(int(round(MIN_HOEHE * faktor)), breite // 2))
    hoehe = min(hoehe, bildschirm.height())
    unten = int(round(bildschirm.height() * RAND_UNTEN_ANTEIL))
    x = bildschirm.x() + (bildschirm.width() - breite) // 2
    y = bildschirm.y() + bildschirm.height() - hoehe - unten
    y = max(bildschirm.y(), y)
    return QRect(x, y, breite, hoehe)


def anpassen(schrift, text, breite, start_px, min_px=8):
    """Die groesste Pixelgroesse bis start_px, bei der der Text in die
    Breite passt (nie unter min_px)."""
    px = int(start_px)
    while px > min_px:
        schrift.setPixelSize(px)
        if QFontMetrics(schrift).horizontalAdvance(text) <= breite:
            return px
        px -= 1
    schrift.setPixelSize(min_px)
    return min_px


class KnopfFenster(QWidget):
    """Das Fenster. art: auflegen oder eingehend."""

    geklickt = Signal(str)

    def __init__(self):
        super().__init__(None)
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                 | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        try:
            if QGuiApplication.platformName().lower() == "xcb":
                flags |= Qt.X11BypassWindowManagerHint
        except Exception:
            pass
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        # Die Ecken des runden Knopfes sind durchsichtig (der Compositor
        # zeigt dort den Bildschirm darunter).
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Anruf")
        self.art = "auflegen"
        self.zustand = ""
        self.name = ""

    # ------------------------------------------------ Zustand

    def setze(self, art, zustand="", name="", bildschirm=None,
              faktor=1.0):
        """Stellt Inhalt und Lage ein (bildschirm: QRect des
        Hauptbildschirms)."""
        self.art = art if art in ("auflegen", "eingehend", "stopp") \
            else "auflegen"
        self.zustand = text_sicher(zustand)
        self.name = text_sicher(name)
        if bildschirm is None:
            bildschirm = QGuiApplication.primaryScreen().geometry()
        self._faktor = faktor
        self.setGeometry(knopf_rechteck(bildschirm, faktor, self.art))
        self.update()

    def aktion_bei(self, x):
        """Welche Aktion ein Klick an der Stelle x ausloest."""
        if self.art == "eingehend":
            return "annehmen" if x < self.width() / 2.0 else "ablehnen"
        if self.art == "stopp":
            return "stopp"
        return "auflegen"

    # ------------------------------------------------ Bedienung

    def mousePressEvent(self, ereignis):
        try:
            x = ereignis.position().x()
        except Exception:
            x = ereignis.x()
        self.geklickt.emit(self.aktion_bei(x))
        ereignis.accept()

    # ------------------------------------------------ Zeichnen

    def _knopf_zeichnen(self, maler, rechteck, farbe, wort, zeilen,
                        textfarbe=TEXT, hoerer=False):
        """Ein Knopf: grosses Wort oben, darunter bis zu zwei kleine
        Zeilen (text, fett). Jede Zeile hat ihr eigenes Feld; die Schrift
        wird so gross gewaehlt, dass sie in Feld und Breite passt."""
        rand = max(4, int(round(rechteck.height() * 0.04)))
        flaeche = QRectF(rechteck).adjusted(rand, rand, -rand, -rand)
        maler.setPen(Qt.NoPen)
        maler.setBrush(QColor(farbe))
        radius = flaeche.height() * 0.14
        maler.drawRoundedRect(flaeche, radius, radius)
        maler.setPen(QColor(textfarbe))
        innen = flaeche.adjusted(rand * 2, rand, -rand * 2, -rand)
        if hoerer and hoerer_zeichnen is not None:
            # Der Hoerer links, Wort und Zeilen rechts davon.
            seite = min(innen.height() * 0.62, innen.width() * 0.30)
            hoerer_zeichnen(
                maler, QRectF(innen.left(), innen.top()
                              + (innen.height() - seite) / 2.0,
                              seite, seite), textfarbe)
            innen = innen.adjusted(seite + rand * 2, 0, 0, 0)
        zeilen = [z for z in zeilen if z[0]]
        # Anteile der Hoehe: Wort 100 Prozent allein, sonst 46 Prozent,
        # der Rest geteilt auf die Zeilen.
        wort_anteil = 0.46 if zeilen else 1.0
        wort_feld = QRectF(innen.left(), innen.top(), innen.width(),
                           innen.height() * wort_anteil)
        schrift = QFont("Segoe UI")
        schrift.setBold(True)
        anpassen(schrift, wort, wort_feld.width(),
                 wort_feld.height() * 0.78)
        maler.setFont(schrift)
        maler.drawText(wort_feld, Qt.AlignCenter, wort)
        if not zeilen:
            return
        rest = innen.height() * (1.0 - wort_anteil)
        je = rest / len(zeilen)
        y = innen.top() + innen.height() * wort_anteil
        for text, fett in zeilen:
            feld = QRectF(innen.left(), y, innen.width(), je)
            klein = QFont("Segoe UI")
            klein.setBold(fett)
            anpassen(klein, text, feld.width(), feld.height() * 0.70)
            maler.setFont(klein)
            maler.drawText(feld, Qt.AlignCenter, text)
            y += je

    def paintEvent(self, _):
        maler = QPainter(self)
        maler.setRenderHint(QPainter.Antialiasing, True)
        maler.setRenderHint(QPainter.TextAntialiasing, True)
        voll = QRect(0, 0, self.width(), self.height())
        if self.art == "eingehend":
            haelfte = voll.width() // 2
            links = QRect(0, 0, haelfte, voll.height())
            rechts = QRect(haelfte, 0, voll.width() - haelfte,
                           voll.height())
            self._knopf_zeichnen(maler, links, GRUEN, "Annehmen",
                                 [(self.name, True)])
            self._knopf_zeichnen(maler, rechts, ROT, "Ablehnen", [])
        elif self.art == "stopp":
            self._knopf_zeichnen(maler, voll, GELB, "Stopp",
                                 [(self.zustand, False)])
        else:
            self._knopf_zeichnen(
                maler, voll, ROT_AUFLEGEN, "Auflegen",
                [(self.zustand, False), (self.name, True)],
                textfarbe=SCHRIFT_AUFLEGEN, hoerer=True)
