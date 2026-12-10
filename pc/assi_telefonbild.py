# PATCH-MARKE: waehlt-11-august
# Die Kacheln fuer das Telefon. Sie stehen in der Fenstermitte an
# derselben Stelle wie die Timer und verdraengen dort den Zierring.
#
# Zwei Lagen:
#   klingelt   - Annehmen gross oben, darunter Ablehnen und
#                Anrufbeantworter nebeneinander
#   gespraech  - Auflegen gross, mit Anrufer und laufender Dauer
#
# Annehmen ist deutlich groesser und steht allein in einer Reihe. Ein
# Fehlgriff zwischen Annehmen und Ablehnen waere teuer, deshalb
# unterscheiden sie sich in Groesse und Zeile, nicht nur in der Farbe.

import time

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QSizePolicy,
                               QVBoxLayout, QWidget)

try:
    from assi_timerbild import FOKUS, GRAU, HELL
except Exception:
    FOKUS = "#ffd166"
    HELL = "#e6edf5"
    GRAU = "#9aa7b6"

GRUEN = "#3fbf6f"
ROT = "#e05252"
BLAU = "#5aa9e6"

# PATCH-MARKE: auflegen-knopf-08-dezember
# Der Auflegen-Knopf hat eigene Farben und ein Hoerer-Symbol
# (assi_hoerer): dunkles Rot, weisse Schrift.
try:
    from assi_hoerer import ROT_AUFLEGEN, SCHRIFT_AUFLEGEN, hoerer_zeichnen
except Exception:                       # pragma: no cover
    ROT_AUFLEGEN = "#a8201a"
    SCHRIFT_AUFLEGEN = "#ffffff"
    hoerer_zeichnen = None


def _dauertext(sekunden):
    sekunden = max(0, int(sekunden))
    return "%d:%02d" % (sekunden // 60, sekunden % 60)


class Kachel(QAbstractButton):
    """Eine Schaltflaeche mit Wort, Farbe und Zusatzzeile."""

    def __init__(self, wort, farbe, gross=True, parent=None,
                 auflegen=False):
        super().__init__(parent)
        self.wort = wort
        self.farbe = farbe
        self.zusatz = ""
        self.gross = gross
        # Der Auflegen-Knopf: groesser als alles andere, weisse Schrift
        # auf dunklem Rot, mit Hoerer.
        self.ist_auflegen = bool(auflegen)
        # Nur per Tab fokussierbar, nicht per Klick - ein Fokusrahmen,
        # den man mit der Maus setzt und nicht wieder loswird, stoert
        # nur.
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        # PATCH-MARKE: auflegen-knopf-08-dezember
        # Keine festen Pixel mehr: Die Groesse folgt dem Fenster
        # (sizeHint), mit einer kleinen Untergrenze. Ein Fenster mit 800
        # mal 650 bekommt eine kleinere Kachel, die ganz hineinpasst.
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setAccessibleName(wort)

    def _fensterbreite(self):
        try:
            fenster = self.window()
            breite = fenster.width() if fenster is not None else 0
        except Exception:
            breite = 0
        return breite if breite > 100 else 1000

    def _fensterhoehe(self):
        try:
            fenster = self.window()
            hoehe = fenster.height() if fenster is not None else 0
        except Exception:
            hoehe = 0
        return hoehe if hoehe > 100 else 700

    def sizeHint(self):
        b, h = self._fensterbreite(), self._fensterhoehe()
        if self.ist_auflegen:
            breite = max(300, min(int(b * 0.62), 920))
            hoehe = max(150, min(int(breite * 0.40), int(h * 0.34), 360))
        elif self.gross:
            breite = max(280, min(int(b * 0.46), 640))
            hoehe = max(130, min(int(breite * 0.38), int(h * 0.26), 260))
        else:
            breite = max(160, min(int(b * 0.22), 320))
            hoehe = max(80, min(int(breite * 0.45), int(h * 0.15), 150))
        return QSize(breite, hoehe)

    def minimumSizeHint(self):
        if self.ist_auflegen:
            return QSize(260, 130)       # nie unter 120 mal 120
        if self.gross:
            return QSize(240, 110)
        return QSize(150, 76)

    def setze_zusatz(self, text):
        self.zusatz = text or ""
        self.update()

    def keyPressEvent(self, ereignis):
        """Enter und Leertaste loesen aus (QAbstractButton kennt von
        sich aus nur die Leertaste)."""
        if ereignis.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            return
        super().keyPressEvent(ereignis)

    # PATCH-MARKE: auflegen-knopf-08-dezember
    def grundfarbe(self):
        return ROT_AUFLEGEN if self.ist_auflegen else self.farbe

    def schriftfarbe(self):
        return SCHRIFT_AUFLEGEN if self.ist_auflegen else "#11161d"

    def _text_flaeche(self, breite):
        """Wie breit der Platz fuer das Wort ist (beim Auflegen-Knopf
        neben dem Hoerer)."""
        if self.ist_auflegen and hoerer_zeichnen is not None:
            hoehe = self.height()
            seite = min(hoehe * 0.55, breite * 0.26)
            links = breite * 0.06 + seite + breite * 0.02
        else:
            links = 0.0
        return links, max(1.0, breite - links - breite * 0.03)

    def schrift_pixel(self):
        """(Gewuenschte, tatsaechliche) Pixelgroesse des Wortes: aus
        der Hoehe der Kachel, verkleinert, bis das Wort ganz in den
        Platz passt. Der Layout-Pruefer liest hier mit."""
        hoehe = self.height()
        if self.gross:
            wunsch = max(14, int(hoehe * 0.20))
        else:
            wunsch = max(9, int(hoehe * (0.20 if len(self.wort) < 12
                                         else 0.15)))
        _, platz = self._text_flaeche(self.width())
        font = QFont("Segoe UI")
        font.setBold(True)
        px = wunsch
        font.setPixelSize(px)
        while px > 8 and QFontMetrics(font).horizontalAdvance(
                self.wort) > platz:
            px -= 1
            font.setPixelSize(px)
        return wunsch, px

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        schriftfarbe = self.schriftfarbe()
        grund = self.grundfarbe()

        flaeche = QRectF(4, 4, breite - 8, hoehe - 8)
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(grund))
        m.drawRoundedRect(flaeche, 16, 16)

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(5)
            m.setPen(stift)
            m.setBrush(Qt.NoBrush)
            m.drawRoundedRect(QRectF(2, 2, breite - 4, hoehe - 4), 18, 18)

        m.setPen(QColor(schriftfarbe))
        # Schriftgroessen aus der Hoehe der Kachel, nie fest.
        if self.gross:
            schrift = max(14, int(hoehe * 0.20))
            klein = max(10, int(hoehe * 0.10))
        else:
            schrift = max(9, int(hoehe * (0.20 if len(self.wort) < 12
                                          else 0.15)))
            klein = max(8, int(hoehe * 0.12))

        text_links = 0.0
        if self.ist_auflegen and hoerer_zeichnen is not None:
            # Der Hoerer links, der Text rechts davon.
            seite = min(hoehe * 0.55, breite * 0.26)
            hoerer_zeichnen(
                m, QRectF(breite * 0.06, (hoehe - seite) / 2.0,
                          seite, seite), schriftfarbe)
            text_links = breite * 0.06 + seite + breite * 0.02
        text = QRectF(text_links, 0, breite - text_links - breite * 0.03,
                      hoehe)
        schriftfont = QFont("Segoe UI")
        schriftfont.setBold(True)
        schriftfont.setPixelSize(schrift)
        # Das Wort muss ganz hineinpassen: lieber kleiner als
        # abgeschnitten.
        while schrift > 8 and QFontMetrics(schriftfont).horizontalAdvance(
                self.wort) > text.width():
            schrift -= 1
            schriftfont.setPixelSize(schrift)
        m.setFont(schriftfont)
        if self.zusatz:
            m.drawText(QRectF(text.left(), hoehe * 0.14, text.width(),
                              hoehe * 0.46), Qt.AlignCenter, self.wort)
            kleinfont = QFont("Segoe UI")
            kleinfont.setPixelSize(klein)
            while klein > 7 and QFontMetrics(kleinfont).horizontalAdvance(
                    self.zusatz) > text.width():
                klein -= 1
                kleinfont.setPixelSize(klein)
            m.setFont(kleinfont)
            m.drawText(QRectF(text.left(), hoehe * 0.58, text.width(),
                              hoehe * 0.32), Qt.AlignCenter, self.zusatz)
        else:
            m.drawText(text, Qt.AlignCenter, self.wort)


class TelefonFeld(QWidget):
    """Enthaelt die Kacheln und schaltet zwischen den Lagen um."""

    annehmen = Signal()
    ablehnen = Signal()
    auflegen = Signal()
    umleiten = Signal()
    # PATCH-MARKE: rueckruf-kacheln-12-august
    # Nummer und Name der Kachel, die angeklickt wurde.
    rueckruf = Signal(str, str)
    rueckruf_ab = Signal()
    # PATCH-MARKE: sperren-kachel-13-august
    # Nummer und Wort der Kachel, die gesperrt werden soll.
    sperren = Signal(str, str)
    vorlesen = Signal(str)
    belegt = Signal()
    leer = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lage = ""
        self.wer = ""
        self.beginn = 0.0

        self.knopf_annehmen = Kachel("Annehmen", GRUEN, True)
        self.knopf_ablehnen = Kachel("Ablehnen", ROT, False)
        self.knopf_anrufbeantworter = Kachel("Anrufbeantworter",
                                             BLAU, False)
        self.knopf_auflegen = Kachel("Auflegen", ROT, True, auflegen=True)

        self.knopf_annehmen.clicked.connect(self.annehmen.emit)
        self.knopf_ablehnen.clicked.connect(self.ablehnen.emit)
        self.knopf_anrufbeantworter.clicked.connect(self.umleiten.emit)
        self.knopf_auflegen.clicked.connect(self.auflegen.emit)

        # Untere Reihe: die beiden kleinen nebeneinander
        self.untere_reihe = QWidget()
        reihe = QHBoxLayout(self.untere_reihe)
        reihe.setSpacing(12)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.addWidget(self.knopf_ablehnen)
        reihe.addWidget(self.knopf_anrufbeantworter)

        aufbau = QVBoxLayout(self)
        aufbau.setSpacing(12)
        aufbau.setContentsMargins(0, 0, 0, 0)
        # PATCH-MARKE: auflegen-knopf-08-dezember
        # Die Kacheln stehen eng beieinander in der Mitte, nicht
        # ueber die ganze Fensterhoehe verteilt.
        aufbau.addStretch(1)
        aufbau.addWidget(self.knopf_annehmen, 0, Qt.AlignHCenter)
        aufbau.addWidget(self.untere_reihe, 0, Qt.AlignHCenter)
        aufbau.addWidget(self.knopf_auflegen, 0, Qt.AlignHCenter)

        # Die Rueckrufkacheln werden bei jedem Oeffnen neu gebaut -
        # die Liste aendert sich, sobald jemand anruft.
        self.rueckruf_feld = QWidget()
        self._rueckruf_aufbau = QVBoxLayout(self.rueckruf_feld)
        self._rueckruf_aufbau.setSpacing(10)
        self._rueckruf_aufbau.setContentsMargins(0, 0, 0, 0)
        self._rueckruf_kacheln = []
        aufbau.addWidget(self.rueckruf_feld, 0, Qt.AlignHCenter)
        aufbau.addStretch(1)
        self.rueckruf_feld.hide()

        self.knopf_annehmen.hide()
        self.untere_reihe.hide()
        self.knopf_auflegen.hide()

        self.takt = QTimer(self)
        self.takt.setInterval(1000)
        self.takt.timeout.connect(self._auffrischen)

    # PATCH-MARKE: auflegen-knopf-08-dezember
    # Aendert sich die Fenstergroesse, passen sich die Kacheln an
    # (ihre Groesse kommt aus dem Fenster, nicht aus festen Pixeln).
    def showEvent(self, ereignis):
        super().showEvent(ereignis)
        try:
            fenster = self.window()
            if fenster is not None and fenster is not self \
                    and fenster is not getattr(self, "_beobachtet", None):
                if getattr(self, "_beobachtet", None) is not None:
                    self._beobachtet.removeEventFilter(self)
                fenster.installEventFilter(self)
                self._beobachtet = fenster
        except Exception:
            pass
        self._kacheln_anpassen()

    def eventFilter(self, objekt, ereignis):
        if ereignis.type() == QEvent.Resize:
            self._kacheln_anpassen()
        return False

    def _kacheln_anpassen(self):
        for kachel in self.findChildren(Kachel):
            kachel.updateGeometry()
        self.updateGeometry()

    def es_klingelt(self, wer):
        """Annehmen gross oben, darunter die beiden kleinen. Der
        Fokus liegt auf Annehmen, damit die Eingabetaste ohne Zielen
        annimmt."""
        self.wer = wer or "Unbekannt"
        self._rueckruf_leeren()
        self.lage = "klingelt"
        self.knopf_annehmen.setze_zusatz(self.wer)
        self.knopf_annehmen.setAccessibleDescription(
            "Anruf von %s annehmen." % self.wer)
        self.knopf_ablehnen.setAccessibleDescription(
            "Anruf von %s abweisen." % self.wer)
        self.knopf_anrufbeantworter.setAccessibleDescription(
            "Anruf auf den Anrufbeantworter leiten.")
        self.knopf_annehmen.show()
        self.untere_reihe.show()
        self.knopf_auflegen.hide()
        self.show()
        self.knopf_annehmen.setFocus()
        self.belegt.emit()

    def gespraech_laeuft(self, wer=None):
        """Eine Kachel, an derselben Stelle, jetzt zum Auflegen."""
        if wer:
            self.wer = wer
        self._rueckruf_leeren()
        self.lage = "gespraech"
        self.beginn = time.time()
        self.knopf_annehmen.hide()
        self.untere_reihe.hide()
        self.knopf_auflegen.setze_zusatz(self.wer)
        self.knopf_auflegen.setAccessibleDescription(
            "Gespraech mit %s beenden." % self.wer)
        self.knopf_auflegen.show()
        self.show()
        self.knopf_auflegen.setFocus()
        self.takt.start()
        self.belegt.emit()

    def waehlt(self, wer=None):
        """Es wird gewaehlt, es klingelt beim anderen.

        Dieselbe Kachel wie im Gespraech, damit der Benutzer sofort
        auflegen kann - aber ohne Uhr. Eine Dauer waehrend des
        Freizeichens waere eine falsche Auskunft, und er kann
        sie nicht am Bildschirm gegenpruefen."""
        if wer:
            self.wer = wer
        self._rueckruf_leeren()
        self.lage = "waehlt"
        self.beginn = 0.0
        self.knopf_annehmen.hide()
        self.untere_reihe.hide()
        self.knopf_auflegen.setze_zusatz("%s   waehlt" % self.wer)
        self.knopf_auflegen.setAccessibleDescription(
            "Es wird gewaehlt. Anruf an %s abbrechen." % self.wer)
        self.knopf_auflegen.show()
        self.show()
        self.knopf_auflegen.setFocus()
        self.belegt.emit()

    def vorbei(self):
        self.takt.stop()
        self.lage = ""
        self.wer = ""
        self.beginn = 0.0
        self.knopf_annehmen.hide()
        self.untere_reihe.hide()
        self.knopf_auflegen.hide()
        self.hide()
        self._rueckruf_leeren()
        self.leer.emit()

    # ---------------------------------------------- Rueckruf

    # Mehr passt nicht in die Fenstermitte: drei Kacheln und die
    # zum Abbrechen. Was darueber hinausgeht, geht auf Zuruf.
    HOECHSTENS = 3

    def _rueckruf_leeren(self):
        for kachel in getattr(self, "_rueckruf_kacheln", []):
            self._rueckruf_aufbau.removeWidget(kachel)
            kachel.setParent(None)
            kachel.deleteLater()
        self._rueckruf_kacheln = []
        if hasattr(self, "rueckruf_feld"):
            self.rueckruf_feld.hide()

    def rueckruf_zeigen(self, zeilen):
        """Die offenen Anrufe als Kacheln.

        zeilen ist eine Liste aus wort, zusatz, nummer und
        Beschreibung. Ein Klick waehlt sofort - die rote Kachel
        zum Auflegen ist die Notbremse, falls es der falsche
        war."""
        self._rueckruf_leeren()
        self.takt.stop()
        self.lage = "rueckruf"
        self.knopf_annehmen.hide()
        self.untere_reihe.hide()
        self.knopf_auflegen.hide()

        gezeigt = list(zeilen)[:self.HOECHSTENS]
        gross = len(gezeigt) == 1
        # PATCH-MARKE: sperren-kachel-13-august
        self._erste_rueckrufkachel = None

        for wort, zusatz, nummer, beschreibung in gezeigt:
            kachel = Kachel(wort, GRUEN, gross)
            kachel.setze_zusatz(zusatz)
            kachel.setAccessibleName(wort)
            kachel.setAccessibleDescription(beschreibung)
            kachel.clicked.connect(
                lambda _geklickt=False, n=nummer, w=wort:
                self.rueckruf.emit(n, w))
            # PATCH-MARKE: sperren-kachel-13-august
            # Zwei Kacheln in einer Zeile: links zurueckrufen,
            # rechts sperren. Der Behaelter selbst bekommt
            # keinen Fokus, er ist nur die Klammer.
            from PySide6.QtWidgets import QHBoxLayout, QWidget
            zeile = QWidget()
            quer = QHBoxLayout(zeile)
            quer.setContentsMargins(0, 0, 0, 0)
            quer.setSpacing(10)
            quer.addWidget(kachel, 1)

            sperr = Kachel("Sperren", ROT, False)
            sperr.setAccessibleName("Sperren, %s" % wort)
            sperr.setAccessibleDescription(
                "Traegt die Nummer in die Sperrliste der "
                "Fritzbox ein. Danach klingelt sie an keinem "
                "Telefon mehr.")
            sperr.clicked.connect(
                lambda _geklickt=False, n=nummer, w=wort:
                self.sperren.emit(n, w))
            quer.addWidget(sperr)

            self._rueckruf_aufbau.addWidget(zeile, 0,
                                            Qt.AlignHCenter)
            self._rueckruf_kacheln.append(zeile)
            if self._erste_rueckrufkachel is None:
                self._erste_rueckrufkachel = kachel

        zurueck = Kachel("Abbrechen", GRAU, False)
        zurueck.setAccessibleDescription(
            "Schliesst die Liste, ohne jemanden anzurufen.")
        zurueck.clicked.connect(self.rueckruf_ab.emit)
        self._rueckruf_aufbau.addWidget(zurueck, 0, Qt.AlignHCenter)
        self._rueckruf_kacheln.append(zurueck)

        self.rueckruf_feld.show()
        self.show()
        # PATCH-MARKE: sperren-kachel-13-august
        # Auf die Kachel, nicht auf die Zeile: Ein Behaelter
        # nimmt keinen Fokus, und der Tastaturweg begaenne im
        # Leeren.
        _erste = getattr(self, "_erste_rueckrufkachel", None)
        if _erste is not None:
            _erste.setFocus()
        elif self._rueckruf_kacheln:
            self._rueckruf_kacheln[0].setFocus()
        self.belegt.emit()

    def _auffrischen(self):
        """Die Dauer steht in der Kachel, nicht im Namen der
        Schaltflaeche. Ein Name, der sich im Sekundentakt aendert,
        wird vom Screenreader endlos vorgelesen."""
        if self.lage != "gespraech" or not self.beginn:
            return
        self.knopf_auflegen.setze_zusatz(
            "%s   %s" % (self.wer, _dauertext(time.time() - self.beginn)))

    def dauer(self):
        if not self.beginn:
            return 0
        return int(time.time() - self.beginn)
