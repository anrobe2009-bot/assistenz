"""Assistenz - das Grundgeruest der zehn Bereichsfelder.

IMMER DIESELBE FORM

Wer einen Bereich oeffnet, findet in jedem dieselbe Anordnung:

    oben        der Name des Bereichs, in seiner Farbe,
                darunter eine feine Goldlinie
    Mitte       die Einstellungen, rollbar wenn es viele sind
    unten links Zurueck, hellgrau
    unten rechts Speichern, gruen

DERSELBE RAUM, NUR KLARER

Das Feld traegt feld_hintergrund.png - dieselbe Halle wie das
Bild dahinter, ohne Leiterbahnen und ohne Kern. Es hat deshalb
keine festen Felder und kann dem Inhalt nicht in die Quere
kommen. Darueber ein Schleier, sonst laeuft Schrift ueber
Geraete und Regale. An den Ecken goldene Winkel.

FILIGRAN STATT PLUMP

Die Knoepfe sind durchsichtig mit einer feinen Linie in ihrer
Handlungsfarbe, die Schrift in derselben Farbe. Ihre Breite
richtet sich nach dem Wort, nicht nach einer festen Zahl - eine
feste Breite schnitt Speichern zu peichern ab.

Die Farbe kommt weiter aus assi_farben. Nur die Form ist
leichter, die Bedeutung dieselbe.

DER RUNDE SCHALTER

Er sieht aus wie ein Radio-Knopf und ist keiner: Radio-Knoepfe
im selben Feld schliessen sich in Qt gegenseitig aus - in den
Freigaben wuerde das Einschalten eines Schalters die anderen
acht ausschalten. Und ein Screenreader saegte Optionsfeld, also
eins von mehreren.

Es bleibt deshalb ein Kontrollkaestchen, nur rund gezeichnet:
leerer Kreis wenn aus, gefuellter Punkt wenn an. Gezeichnet wird
selbst - wer den Anzeiger eines Kaestchens gestaltet, verliert
das eingebaute Haeckchen von Qt und bekommt in beiden Zustaenden
denselben leeren Kasten.

ALLES SKALIERT

Ein Faktor von aussen streckt Schrift, Polster und Hoehen
zugleich. Kein fester Pixelwert, kein Umbruch.
"""

import os

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QPainter,
                           QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QAbstractSlider,
                               QAbstractSpinBox, QCheckBox, QComboBox,
                               QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QApplication, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

import assi_ansage as ANSAGE
import assi_farben as FARBEN
import assi_masstab as MASS
import assi_statusfeld as STATUS

# PATCH-MARKE: darstellung-17-oktober
# Keine Hintergrundbilder und keine festen Farben: Alle Farben kommen
# aus dem Schema der gewaehlten Darstellung (assi_farben.schema). Hier
# steht keine Farbe.


def sch():
    """Das Farbschema der gewaehlten Darstellung."""
    return FARBEN.schema()

# PATCH-MARKE: fenstermass-17-oktober
# Schrift in Pixeln, mal Fensterfaktor (assi_masstab): eine Quelle der
# Groesse. Die alten Punktwerte blieben nur als Namen fuer Altcode.
TITEL_PX = MASS.TITEL_PX
TEXT_PX = MASS.TEXT_PX
UEBERSCHRIFT_PX = MASS.UEBERSCHRIFT_PX
TITEL_PUNKTE = 26
TEXT_PUNKTE = 15
ZEILE_HOCH = 40
POLSTER = 22


def schrift(faktor, grund_px=None, fett=False):
    """Die Schrift fuer einen Faktor, in Pixeln (nicht Punkten: Punkte
    wuerden ueber die System-DPI ein zweites Mal skalieren)."""
    f = QFont("Segoe UI")
    f.setPixelSize(MASS.px(grund_px or TEXT_PX, max(0.5, float(faktor))))
    f.setBold(bool(fett))
    return f

def mass(faktor):
    """Die Masse aller Bedienelemente, aus der Schrift berechnet.

    PATCH-MARKE: layout-regel-17-oktober
    Bisher hatten Knoepfe, Eingabefelder und Zeilen feste Pixelhoehen
    (32 und 40 mal Faktor) und feste Polster. Wird die Systemschrift
    groesser (der Benutzer: Faktor 1,8), wuchs der Text, die Elemente nicht:
    "Hoerprobe" wurde "Hoerprob", Zeilen quetschten die Schrift. Jetzt
    gilt: Hoehe gleich Zeilenhoehe plus Polster, Breite gleich
    Textbreite plus Polster - beides aus QFontMetrics der aktuellen
    Schrift. Zurueck kommt (Schrift, Metrik, Rand, Polster oben/unten,
    Polster links/rechts)."""
    f = max(0.5, float(faktor))
    schr = schrift(f)
    metrik = QFontMetrics(schr)
    rand = max(1, int(sch()["linie"] * f))
    hoch = metrik.height()
    pad_y = max(int(7 * f), int(hoch * 0.3))
    pad_x = max(int(18 * f), int(hoch * 0.6))
    return schr, metrik, rand, pad_y, pad_x


def _rollenfarbe(rolle):
    """Die Farbe einer Handlung in der gewaehlten Darstellung (auf Hell
    und Hohem Kontrast abgedunkelt, damit sie als Text auf Weiss
    lesbar ist, siehe assi_farben.rollenfarbe)."""
    try:
        return FARBEN.rollenfarbe(rolle)
    except Exception:
        return sch()["rand"]


def _rollenwort(rolle):
    """Der Farbname zur Handlung, fuer den Screenreader."""
    try:
        return FARBEN.ROLLEN.get(rolle, "grau")
    except Exception:
        return "grau"


class Knopf(QPushButton):
    """Ein filigraner Knopf in der Farbe seiner Handlung.

    Durchsichtig mit feiner Linie, Schrift in derselben Farbe.
    Der Farbname steht in der Beschreibung, damit der Benutzer ihn
    nachhoeren kann.
    """

    def __init__(self, wort, rolle, parent=None):
        super().__init__(wort, parent)
        self.rolle = rolle
        self.farbe = _rollenfarbe(rolle)
        self.faktor = 1.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(wort)
        self.skalieren(1.0)

    def keyPressEvent(self, ereignis):
        """Eingabe loest wie die Leertaste aus (Tastaturbedienung)."""
        if (ereignis.key() in (Qt.Key_Return, Qt.Key_Enter)
                and self.isEnabled()):
            self.click()
            return
        super().keyPressEvent(ereignis)

    def _kategorie_farbe(self):
        """Die Kategoriefarbe des Feldes, in dem der Knopf sitzt (fuer
        den Rand); ohne Feld darueber der Randton des Schemas."""
        p = self.parentWidget()
        while p is not None:
            if hasattr(p, "kategoriefarbe"):
                try:
                    return p.kategoriefarbe()
                except Exception:
                    break
            p = p.parentWidget()
        return None

    def skalieren(self, faktor):
        self.faktor = max(0.5, float(faktor))
        f = self.faktor
        farben = sch()
        kf = FARBEN.knopf_farben(self.rolle, self._kategorie_farbe())
        self.farbe = kf["rand"]
        schrift, mass_, _rand0, pad_y, pad_x = mass(f)
        self.setFont(schrift)
        # Rand: 2 Pixel mal Faktor (Hoher Kontrast: dicker).
        rand = max(2, int(round(max(2.0, farben["linie"]) * f)))

        # Breite und Hoehe aus Text und Schrift, nicht aus Zahlen:
        # Eine feste Breite schnitt Speichern zu peichern ab, eine
        # feste Hoehe quetschte die Schrift bei grosser Systemschrift.
        breit = (mass_.horizontalAdvance(self.text())
                 + 2 * pad_x + 2 * rand + 2)
        hoch = mass_.height() + 2 * pad_y + 2 * rand + 2
        self.setMinimumWidth(breit)
        self.setMinimumHeight(hoch)

        fokus = max(3, int(farben["fokus_dicke"] * f))
        self.setStyleSheet(
            "QPushButton {"
            " background: %s; color: %s;"
            " border: %dpx solid %s; border-radius: 0px;"
            " padding: %dpx %dpx; }"
            "QPushButton:hover { background: %s; }"
            "QPushButton:pressed { background: %s; }"
            "QPushButton:focus { border: %dpx solid %s; }"
            "QPushButton:disabled { color: %s; border-color: %s;"
            " background: %s; }"
            % (kf["flaeche"], kf["text"], rand, kf["rand"], pad_y, pad_x,
               kf["hover"], kf["gedrueckt"], fokus, farben["fokus"],
               farben["aus"], farben["trenner"], kf["flaeche"]))

    def beschriften(self, beschreibung):
        self.setAccessibleDescription(
            "%s Farbe %s." % (beschreibung, _rollenwort(self.rolle)))


class Schalter(QCheckBox):
    """Ein runder Ein-Aus-Schalter.

    Sieht aus wie ein Radio-Knopf und ist keiner: Es bleibt ein
    Kontrollkaestchen, damit mehrere nebeneinander unabhaengig
    bleiben und der Screenreader aktiviert oder deaktiviert sagt.

    Gezeichnet wird selbst - leerer Kreis wenn aus, gefuellter
    Punkt wenn an. Der Unterschied liegt in der Form, nicht in
    der Farbe.
    """

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.faktor = 1.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(text)

    def skalieren(self, faktor):
        self.faktor = max(0.5, float(faktor))
        self.setFont(schrift(self.faktor))
        self.updateGeometry()
        self.update()

    def _kreis(self):
        # Der Kreis waechst mit der Schrift, nicht nur mit dem Faktor:
        # Bei grosser Systemschrift sonst ein Pünktchen neben grossem Text.
        zeile = QFontMetrics(self.font()).height()
        return max(16, int(22 * self.faktor), int(zeile * 0.75))

    def sizeHint(self):
        mass = QFontMetrics(self.font())
        kreis = self._kreis()
        breit = (kreis + int(12 * self.faktor)
                 + mass.horizontalAdvance(self.text())
                 + int(8 * self.faktor))
        hoch = max(kreis, mass.height()) + int(10 * self.faktor)
        return QSize(breit, hoch)

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        f = self.faktor
        kreis = self._kreis()
        oben = (self.height() - kreis) / 2.0
        links = int(2 * f)
        feld = QRectF(links, oben, kreis, kreis)

        farben = sch()
        # Der Kreis. Gefuellt, damit er auf dem Grund als Flaeche
        # erkennbar ist; sein Ring hat mindestens 3:1 zum Grund.
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(farben["schalter_flaeche"]))
        m.drawEllipse(feld)

        stift = QPen(QColor(farben["schalter_ring"]))
        stift.setWidth(max(2, int(farben["linie"] * 1.6 * f)))
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        m.drawEllipse(feld)

        if self.hasFocus():
            # Der Fokus umschliesst den ganzen Schalter samt Text:
            # mindestens 3 Pixel mal Faktor, hoher Kontrast.
            fokus = QPen(QColor(farben["fokus"]))
            fokus.setWidth(max(3, int(farben["fokus_dicke"] * f)))
            m.setPen(fokus)
            halb = fokus.width() / 2.0
            m.drawRect(QRectF(halb, halb, self.width() - fokus.width(),
                              self.height() - fokus.width()))

        if self.isChecked():
            # Ein satter Punkt in der Mitte. Bei wenig Sehkraft
            # ist die gefuellte Flaeche der Unterschied, nicht
            # ein Farbwechsel.
            m.setPen(Qt.NoPen)
            m.setBrush(QColor(farben["schalter_punkt"]))
            innen = kreis * 0.30
            m.drawEllipse(feld.adjusted(innen, innen,
                                        -innen, -innen))

        m.setPen(QColor(farben["text"] if self.isEnabled()
                        else farben["aus"]))
        m.setFont(self.font())
        text_links = links + kreis + int(12 * f)
        m.drawText(QRectF(text_links, 0,
                          self.width() - text_links, self.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, self.text())


class FeldZeile(QWidget):
    """Eine Zeile aus Wort und Bedienelement.

    PATCH-MARKE: layout-regel-17-oktober
    Nebeneinander, solange beides Platz hat; sonst steht das Wort
    ueber dem Bedienelement, das dann die ganze Breite bekommt. Das
    Wort bricht um, statt abgeschnitten zu werden, und die Zeile
    waechst mit der Schrift. Eine Auswahl mit langem Eintrag (Name
    einer Stimme, Modellkennung) zeigt so ihren Text ganz."""

    def __init__(self, beschriftung, steuer, parent=None):
        super().__init__(parent)
        self.setObjectName("zeile")
        self._steuer = steuer
        self._gestapelt = None
        self._raster = QGridLayout(self)
        self._raster.setContentsMargins(0, 0, 0, 0)

        self.wort = QLabel(beschriftung, self)
        self.wort.setWordWrap(True)
        self.wort.setFocusPolicy(Qt.NoFocus)
        self.wort.setBuddy(steuer)
        self.wort.setSizePolicy(QSizePolicy.Preferred,
                                QSizePolicy.Preferred)
        steuer.setParent(self)
        self._ordnen(False)

    def _ordnen(self, gestapelt):
        if gestapelt == self._gestapelt:
            return
        self._gestapelt = gestapelt
        for w in (self.wort, self._steuer):
            self._raster.removeWidget(w)
        self._raster.setColumnStretch(0, 0)
        self._raster.setColumnStretch(1, 0)
        if gestapelt:
            self._raster.addWidget(self.wort, 0, 0)
            self._raster.addWidget(self._steuer, 1, 0)
            self._raster.setColumnStretch(0, 1)
        else:
            self._raster.addWidget(self.wort, 0, 0, Qt.AlignVCenter)
            self._raster.addWidget(self._steuer, 0, 1)
            self._raster.setColumnStretch(0, 4)
            self._raster.setColumnStretch(1, 6)

    def _steuer_breite(self):
        """Breite, die das Bedienelement fuer seinen ganzen Inhalt
        braucht: der gewaehlte Text (oder Hinweistext) plus Polster und
        Pfeil, mindestens sein sizeHint."""
        # Erst die Schrift aus dem Stylesheet anwenden lassen, sonst
        # misst die Metrik noch die Anwendungsschrift.
        self._steuer.ensurePolished()
        fm = self._steuer.fontMetrics()
        if isinstance(self._steuer, QComboBox):
            text = self._steuer.currentText()
        elif isinstance(self._steuer, QLineEdit):
            text = self._steuer.text() or self._steuer.placeholderText()
        else:
            return self._steuer.sizeHint().width()
        return max(self._steuer.sizeHint().width(),
                   fm.horizontalAdvance(text) + 3 * fm.height())

    def _noetig(self):
        """Breite, die nebeneinander gebraucht wird: das Bedienelement
        mit seinem ganzen Inhalt und fuers Wort mindestens sein
        laengstes Einzelwort, ein Drittel der Zeile oder das ganze Wort,
        wenn es kuerzer ist."""
        self.wort.ensurePolished()
        fm = self.wort.fontMetrics()
        langes = max([fm.horizontalAdvance(w)
                      for w in self.wort.text().split()] or [0])
        ganz = fm.horizontalAdvance(self.wort.text())
        wort = max(langes, min(ganz, int(self.width() * 0.4)),
                   int(self.width() * 0.25))
        return (self._steuer_breite() + wort
                + self._raster.horizontalSpacing() + 12)

    def _spalten_minimum(self, gestapelt):
        """Nebeneinander bekommen beide Spalten mindestens, was ihr
        Inhalt braucht (laengstes Wort, ganzer Auswahltext); die
        Verteilung 4 zu 6 gilt nur fuer den Rest."""
        if gestapelt:
            self._raster.setColumnMinimumWidth(0, 0)
            self._raster.setColumnMinimumWidth(1, 0)
            return
        self.wort.ensurePolished()
        fm = self.wort.fontMetrics()
        langes = max([fm.horizontalAdvance(w)
                      for w in self.wort.text().split()] or [0])
        self._raster.setColumnMinimumWidth(0, langes + 2)
        self._raster.setColumnMinimumWidth(1, self._steuer_breite())

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        gestapelt = self.width() < self._noetig()
        self._ordnen(gestapelt)
        self._spalten_minimum(gestapelt)
        self.updateGeometry()


class _TraegerWaechter(QObject):
    """Haelt jeden Eintrag im Inhalt mindestens so hoch, wie er sich
    wuenscht.

    WARUM: Das Layout des Inhalts rechnet mit der Mindesthoehe der
    Eintraege, gibt ihnen aber bei Umbruchtexten und Knoepfen mit
    Rahmen weniger als ihre Wunschhoehe (Hoehe zur Breite). Bei grosser
    Schrift (Hoher Kontrast) wurden umbrochene Hinweistexte und Knoepfe
    dadurch unten abgeschnitten. Der Waechter setzt die Mindesthoehe
    jedes Eintrags auf seine Wunschhoehe; der Rollbereich wird dann
    entsprechend hoeher."""

    def __init__(self, traeger, layout):
        super().__init__(traeger)
        self._traeger = traeger
        self._layout = layout
        self._laeuft = False
        traeger.installEventFilter(self)

    def eventFilter(self, objekt, ereignis):
        if (objekt is self._traeger and ereignis.type() in (
                QEvent.Resize, QEvent.LayoutRequest, QEvent.Show)):
            self.sichern()
        return False

    def sichern(self):
        if self._laeuft:
            return
        self._laeuft = True
        try:
            lay = self._layout
            lay.activate()
            for i in range(lay.count()):
                stueck = lay.itemAt(i).widget()
                if stueck is None or stueck.isHidden():
                    continue
                if stueck.minimumHeight() == stueck.maximumHeight():
                    continue            # feste Hoehe (Abstaende)
                if stueck.hasHeightForWidth():
                    noetig = stueck.heightForWidth(stueck.width())
                else:
                    noetig = stueck.sizeHint().height()
                if noetig < 0:
                    continue
                if stueck.minimumHeight() != noetig and \
                        stueck.maximumHeight() >= noetig:
                    stueck.setMinimumHeight(noetig)
        finally:
            self._laeuft = False


class Feld(QWidget):
    """Ein Bereich der Einstellungen, als Overlay ueber dem Bild.

    Die Unterklassen fuellen nur `self.inhalt` und beantworten
    `laden` und `sichern`.
    """

    zurueck = Signal()
    gespeichert = Signal(str)
    sagen = Signal(str)

    def __init__(self, schluessel, wort, farbe, parent=None):
        super().__init__(parent)
        self.schluessel = schluessel
        self.wort = wort
        self.farbe = farbe
        self.faktor = 1.0

        self._bild = None
        self._bildmass = (0, 0)
        self._knoepfe = []
        self._schalter = []
        self._zeilen_liste = []
        self._abstaende = []

        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Einstellungen %s" % wort)

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(POLSTER, POLSTER, POLSTER, POLSTER)
        aussen.setSpacing(POLSTER)

        # ---------------------------------------- Titel
        self.titel = QLabel(wort, self)
        self.titel.setAccessibleName("Bereich %s" % wort)
        self.titel.setFocusPolicy(Qt.NoFocus)
        self.titel.setWordWrap(True)
        self.titel.setObjectName("titel")
        aussen.addWidget(self.titel)

        self.linie = QFrame(self)
        self.linie.setFrameShape(QFrame.NoFrame)
        self.linie.setObjectName("goldlinie")
        self.linie.setFocusPolicy(Qt.NoFocus)
        aussen.addWidget(self.linie)

        # PATCH-MARKE: seitenleiste-17-oktober
        # Der kurze Satz der Kategorie, als Hilfe unter dem Namen: In der
        # Leiste hat er bei schmaler Breite keinen Platz.
        self.hilfe = QLabel("", self)
        self.hilfe.setObjectName("hilfe")
        self.hilfe.setWordWrap(True)
        self.hilfe.setFocusPolicy(Qt.NoFocus)
        self.hilfe.setVisible(False)
        aussen.addWidget(self.hilfe)

        # ---------------------------------------- Mitte
        self.rollen = QScrollArea(self)
        self.rollen.setWidgetResizable(True)
        self.rollen.setFrameShape(QFrame.NoFrame)
        self.rollen.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAlwaysOff)
        self.rollen.setAccessibleName("Einstellungen %s" % wort)
        self.rollen.viewport().setAutoFillBackground(False)

        self._traeger = QWidget()
        self._traeger.setObjectName("traeger")
        self.inhalt = QVBoxLayout(self._traeger)
        self.inhalt.setContentsMargins(0, 0, 0, 0)
        self.inhalt.setSpacing(12)
        self.inhalt.setAlignment(Qt.AlignTop)
        self.rollen.setWidget(self._traeger)
        self._traeger_waechter = _TraegerWaechter(self._traeger,
                                                  self.inhalt)
        aussen.addWidget(self.rollen, 1)

        # ---------------------------------------- Unten
        leiste = QHBoxLayout()
        leiste.setContentsMargins(0, 0, 0, 0)
        leiste.setSpacing(12)

        self.knopf_zurueck = self.knopf("Zur\u00fcck", "zurueck")
        self.knopf_zurueck.beschriften(
            "Schließt diesen Bereich, ohne zu speichern. Bei "
            "ungespeicherten Änderungen fragt das Programm nach.")
        self.knopf_zurueck.clicked.connect(self.zurueck_gewuenscht)
        leiste.addWidget(self.knopf_zurueck)

        leiste.addStretch(1)

        self.knopf_speichern = self.knopf("Speichern", "speichern")
        self.knopf_speichern.beschriften(
            "Übernimmt die Änderungen in diesem Bereich.")
        self.knopf_speichern.clicked.connect(self._speichern)
        leiste.addWidget(self.knopf_speichern)

        aussen.addLayout(leiste)

        # PATCH-MARKE: statusfeld-13-dezember
        # Die letzte Meldung als lesbares Feld, ganz unten, nach
        # Speichern: Wer die Ansage verpasst hat, tabbt dorthin.
        self.status = STATUS.Statusfeld(self)
        self.status.verbinden()
        self.sagen.connect(self.status.meldung)
        aussen.addWidget(self.status)
        QWidget.setTabOrder(self.knopf_speichern, self.status)

        # Stand der Werte nach dem Laden; Grundlage der Rueckfrage.
        self._stand_werte = None

        self.skalieren(1.0)

    # ------------------------------------------------ Bausteine

    def knopf(self, wort, rolle, anhaengen=False):
        stueck = Knopf(wort, rolle, self)
        stueck.skalieren(self.faktor)
        self._knoepfe.append(stueck)
        if anhaengen:
            stueck.setParent(self._traeger)
            self.inhalt.addWidget(stueck, 0, Qt.AlignLeft)
        return stueck

    def zeile(self, beschriftung, bedienelement, hinweis=""):
        """Eine Zeile aus Wort und Bedienelement (FeldZeile).

        Das Wort wird zum Namen des Bedienelements - NVDA sagt
        sonst nur Eingabefeld und laesst offen, wofuer."""
        reihe = FeldZeile(beschriftung, bedienelement, self._traeger)
        bedienelement.setAccessibleName(beschriftung)
        if hinweis:
            bedienelement.setAccessibleDescription(hinweis)
        self._zeilen_liste.append(reihe)
        self.inhalt.addWidget(reihe)
        return reihe

    def text_feld(self, inhalt="", geheim=False):
        feld = QLineEdit(inhalt)
        if geheim:
            feld.setEchoMode(QLineEdit.Password)
        return feld

    def auswahl(self, eintraege, gewaehlt=None):
        feld = QComboBox()
        # Die Mindestbreite haengt NICHT am laengsten Eintrag: Ein
        # langer Eintrag in der Liste darf die Seite nicht breiter
        # machen als die Anzeige. FeldZeile stapelt, wenn der
        # gewaehlte Text nebeneinander nicht passt.
        feld.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        feld.setMinimumContentsLength(12)
        feld.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        for eintrag in eintraege:
            feld.addItem(eintrag)
        if gewaehlt is not None:
            stelle = feld.findText(gewaehlt)
            if stelle >= 0:
                feld.setCurrentIndex(stelle)
        return feld

    def kaestchen(self, beschriftung, gesetzt=False, hinweis=""):
        """Ein runder Ein-Aus-Schalter mit eigener Zeile."""
        feld = Schalter(beschriftung, self._traeger)
        feld.setChecked(bool(gesetzt))
        if hinweis:
            feld.setAccessibleDescription(hinweis)
        feld.skalieren(self.faktor)
        self._schalter.append(feld)
        self.inhalt.addWidget(feld)
        return feld

    def ueberschrift(self, text):
        wort = QLabel(text, self._traeger)
        wort.setObjectName("zwischen")
        wort.setFocusPolicy(Qt.NoFocus)
        self.inhalt.addWidget(wort)
        return wort

    def _abstand_hoehe(self, hoehe):
        """Ein Abstand waechst mit der Schrift, nicht nur mit dem
        Faktor: mindestens ein Drittel Zeilenhoehe je Einheit."""
        _s, metrik, _r, _py, _px = mass(self.faktor)
        return max(int(8 * hoehe * self.faktor),
                   int(metrik.height() * 0.35 * hoehe))

    def abstand(self, hoehe=1):
        leer = QWidget(self._traeger)
        leer.setFixedHeight(self._abstand_hoehe(hoehe))
        self._abstaende.append((leer, hoehe))
        self.inhalt.addWidget(leer)
        return leer

    # ------------------------------------------------ Aenderungen

    def _werte_lesen(self):
        """Die Werte aller Bedienelemente des Feldes (Text, Auswahl,
        Schalter, Regler), schluesselt nach dem Widget."""
        werte = {}
        for w in self._traeger.findChildren(QWidget):
            if isinstance(w, QLineEdit):
                if not w.isReadOnly():
                    werte[id(w)] = w.text()
            elif isinstance(w, QComboBox):
                werte[id(w)] = w.currentIndex()
            elif isinstance(w, QAbstractButton):
                if w.isCheckable():
                    werte[id(w)] = w.isChecked()
            elif isinstance(w, (QAbstractSlider, QAbstractSpinBox)):
                werte[id(w)] = w.value()
            elif isinstance(w, QPlainTextEdit):
                if not w.isReadOnly():
                    werte[id(w)] = w.toPlainText()
        return werte

    def merken(self):
        """Haelt den jetzigen Stand fest (nach dem Laden und nach dem
        Speichern). Alles danach gilt als Aenderung."""
        self._stand_werte = self._werte_lesen()

    def geaendert(self):
        if self._stand_werte is None:
            return False
        return self._werte_lesen() != self._stand_werte

    FRAGE_VERWERFEN = ("Es gibt ungespeicherte Änderungen. "
                       "Wirklich ohne Speichern schließen?")

    def _frage_bauen(self):
        """Der Ja/Nein-Dialog. Fokus auf Nein, Name und Beschreibung
        gesetzt, Escape heisst Nein."""
        dialog = QMessageBox(self.window())
        dialog.setIcon(QMessageBox.Question)
        dialog.setWindowTitle("Ungespeicherte Änderungen")
        dialog.setText(self.FRAGE_VERWERFEN)
        ja = dialog.addButton("Ja", QMessageBox.YesRole)
        nein = dialog.addButton("Nein", QMessageBox.NoRole)
        dialog.setDefaultButton(nein)
        dialog.setEscapeButton(nein)
        dialog.setAccessibleName("Ungespeicherte Änderungen")
        dialog.setAccessibleDescription(self.FRAGE_VERWERFEN)
        ja.setAccessibleName("Ja")
        ja.setAccessibleDescription(
            "Schließt den Bereich und verwirft die Änderungen.")
        nein.setAccessibleName("Nein")
        nein.setAccessibleDescription(
            "Bleibt im Bereich, damit die Änderungen gespeichert werden "
            "können.")
        nein.setFocus()
        dialog._ja = ja
        dialog._nein = nein
        return dialog

    def verwerfen_fragen(self):
        """True, wenn der Bereich ohne Speichern geschlossen werden
        darf (keine Aenderung oder Ja). Die Frage steht im Statusfeld
        und wird gesprochen; NVDA liest den Dialog ohnehin selbst."""
        if not self.geaendert():
            return True
        self.status.meldung(self.FRAGE_VERWERFEN)
        if not ANSAGE.nvda_aktiv():
            self.sagen.emit(self.FRAGE_VERWERFEN)
        vorher = QApplication.focusWidget()
        dialog = self._frage_bauen()
        dialog.exec()
        antwort = dialog.clickedButton() is dialog._ja
        if not antwort:
            self.status.meldung("Der Bereich bleibt offen.")
            # Elternfenster aktivieren, dann den Fokus auf das Element
            # davor zurueckgeben (nicht nur auf das Feld).
            self.window().activateWindow()
            ziel = vorher if (vorher is not None and
                              self.isAncestorOf(vorher)) else self
            ziel.setFocus(Qt.OtherFocusReason)
        return antwort

    def zurueck_gewuenscht(self):
        """Zurueck-Knopf und Escape: ohne Aenderung sofort, sonst erst
        nach der Rueckfrage."""
        if self.verwerfen_fragen():
            self.zurueck.emit()

    # ------------------------------------------------ Speichern

    def _speichern(self):
        """Sichert und sagt es. Stille ist die schlechteste
        Rueckmeldung."""
        meldung = self.sichern()
        if not meldung:
            meldung = "%s gespeichert." % self.wort
        self.merken()
        self.sagen.emit(meldung)
        self.gespeichert.emit(self.schluessel)

    def laden(self):
        """Holt die Werte aus den Einstellungen. Unterklasse."""

    def sichern(self):
        """Schreibt die Werte zurueck. Gibt den Satz zurueck, der
        gesprochen werden soll. Unterklasse."""
        return ""

    # ------------------------------------------------ Groesse

    def skalieren(self, faktor):
        self.faktor = max(0.5, float(faktor))
        f = self.faktor

        rand = int(POLSTER * f)
        self.layout().setContentsMargins(rand, rand, rand, rand)
        self.layout().setSpacing(int(POLSTER * 0.55 * f))
        # Der Abstand zwischen Zeilen und Schaltern waechst mit der
        # Zeilenhoehe, sonst stehen die Optionsfelder bei grosser
        # Schrift dicht aufeinander.
        _s, metrik, _r, _py, _px = mass(f)
        abstand = max(int(12 * f), int(metrik.height() * 0.45))
        self.inhalt.setSpacing(abstand)
        for zeile in self._zeilen_liste:
            zeile.layout().setHorizontalSpacing(max(12, int(0.6 * metrik.height())))
            zeile.layout().setVerticalSpacing(max(4, int(0.2 * metrik.height())))
            zeile.layout().setContentsMargins(
                0, 0, 0, max(int(8 * f), int(metrik.height() * 0.3)))
        for leer, hoehe in self._abstaende:
            leer.setFixedHeight(self._abstand_hoehe(hoehe))

        self.titel.setFont(schrift(f, TITEL_PX, True))
        self.linie.setFixedHeight(max(1, int(1.5 * f)))

        for stueck in self._knoepfe:
            stueck.skalieren(f)
            # Ein Knopf im Inhalt misst sich selbst und bleibt links,
            # statt ueber die ganze Breite zu laufen.
            if self.inhalt.indexOf(stueck) >= 0:
                self.inhalt.setAlignment(stueck, Qt.AlignLeft)
        for stueck in self._schalter:
            stueck.skalieren(f)

        self.setStyleSheet(self._stil())
        self.update()

    def setze_hilfe(self, text):
        """Der kurze Satz zur Kategorie als Hilfe oben im Inhalt."""
        self.hilfe.setText(text or "")
        self.hilfe.setVisible(bool(text))
        self.hilfe.setAccessibleName(text or "")

    # ------------------------------------------------ Farben

    def _kategorie(self):
        """Der Schluessel der Kategorie, deren Farbe dieses Feld traegt
        (die Regie setzt ihn nach dem Bauen)."""
        return getattr(self, "kategorie", None) or self.schluessel

    def kategoriefarbe(self):
        return FARBEN.kategoriefarbe(self._kategorie())

    def _stil(self):
        """Das Stylesheet des Feldes. Alle Farben aus dem Schema der
        gewaehlten Darstellung (assi_farben), alle Groessen aus der
        Schrift und dem Faktor."""
        f = self.faktor
        farben = sch()
        _schrift, metrik, rand, pad_y, _pad_x = mass(f)
        # Hoehe aus der Zeilenhoehe der aktuellen Schrift: Zeile plus
        # Polster oben und unten plus Rand. min-height gilt hier als
        # Innenhoehe, deshalb ohne das Polster noch einmal.
        werte = {
            "text_farbe": farben["text"],
            "text_px": MASS.px(TEXT_PX, f),
            "kopf_px": MASS.px(UEBERSCHRIFT_PX, f),
            "hilfe_px": MASS.px(MASS.NEBENTEXT_PX, f),
            "kategorie": self.kategoriefarbe(),
            "trenner": farben["trenner"],
            "zeilenlinie": farben["rand"],
            "feld": farben["feld"],
            "feld_rand": farben["feld_rand"],
            "linie": rand,
            "pad_y": pad_y,
            "pad_x": max(int(7 * f), int(metrik.height() * 0.3)),
            "hoch": metrik.height() + 2 * rand,
            "fokus_dicke": max(3, int(farben["fokus_dicke"] * f)),
            "fokus": farben["fokus"],
            "aus": farben["aus"],
            "leise": farben["text_leise"],
            "wahl_text": farben["gewaehlt_text"],
            "scroll_grund": farben["scroll_grund"],
            "scroll_griff": farben["scroll_griff"],
            "scroll_breit": MASS.px(16, f),
            "scroll_hoch": MASS.px(32, f),
            "trenn_px": max(1, int(round(farben["linie"] * f / 1.5))),
        }
        return (
            # Alles Unbenannte durchsichtig auf der Inhaltsflaeche und in
            # der Textfarbe des Schemas. Der Stil des Hauptfensters
            # (QWidget { background: dunkel }) liegt im Betrieb darueber;
            # ohne diese Zeile standen schwarze Streifen hinter Zeilen
            # und Knoepfen.
            "QWidget { background: transparent;"
            " color: %(text_farbe)s; }"
            "QLabel { color: %(text_farbe)s; font-size: %(text_px)dpx;"
            " background: transparent; }"
            "QLabel#titel { color: %(kategorie)s; }"
            "QLabel#hilfe { color: %(leise)s;"
            " font-size: %(hilfe_px)dpx; }"
            "QLabel#zwischen { color: %(kategorie)s;"
            " font-size: %(kopf_px)dpx; font-weight: bold; }"
            "QFrame#goldlinie { background: %(kategorie)s; border: none; }"
            "QWidget#traeger { background: transparent; }"
            "QWidget#zeile { border-bottom: %(trenn_px)dpx solid"
            " %(zeilenlinie)s; background: transparent; }"
            "QLineEdit, QComboBox {"
            " background: %(feld)s; color: %(text_farbe)s;"
            " border: %(linie)dpx solid %(feld_rand)s;"
            " border-radius: 0px; padding: %(pad_y)dpx %(pad_x)dpx;"
            " font-size: %(text_px)dpx; min-height: %(hoch)dpx; }"
            "QLineEdit { placeholder-text-color: %(leise)s; }"
            "QPlainTextEdit#status { background: %(feld)s;"
            " color: %(text_farbe)s; border: %(linie)dpx solid"
            " %(feld_rand)s; font-size: %(text_px)dpx; }"
            "QPlainTextEdit#status:focus {"
            " border: %(fokus_dicke)dpx solid %(fokus)s; }"
            "QLineEdit:focus, QComboBox:focus {"
            " border: %(fokus_dicke)dpx solid %(fokus)s; }"
            "QLineEdit:disabled, QComboBox:disabled"
            " { color: %(aus)s; }"
            "QComboBox QAbstractItemView { background: %(feld)s;"
            " color: %(text_farbe)s; border: %(linie)dpx solid"
            " %(feld_rand)s; selection-background-color: %(kategorie)s;"
            " selection-color: %(wahl_text)s; }"
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: %(scroll_grund)s;"
            " width: %(scroll_breit)dpx; }"
            "QScrollBar::handle:vertical { background: %(scroll_griff)s;"
            " min-height: %(scroll_hoch)dpx; border-radius: 0px; }"
            "QScrollBar::add-line:vertical,"
            " QScrollBar::sub-line:vertical { height: 0px; }"
            % werte)

    # ------------------------------------------------ Zeichnen

    def paintEvent(self, _):
        """Eine klare Flaeche mit Randlinie: keine Bilder, keine Winkel."""
        m = QPainter(self)
        farben = sch()
        f = self.faktor
        m.fillRect(self.rect(), QColor(farben["flaeche"]))
        stift = QPen(QColor(farben["rand"]))
        stift.setWidth(max(1, int(farben["linie"] * f)))
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        halb = stift.width() / 2.0
        m.drawRect(QRectF(halb, halb, self.width() - stift.width(),
                          self.height() - stift.width()))

    def keyPressEvent(self, ereignis):
        """Escape schliesst - derselbe Weg wie der Knopf."""
        if ereignis.key() == Qt.Key_Escape:
            self.zurueck_gewuenscht()
            return
        super().keyPressEvent(ereignis)
