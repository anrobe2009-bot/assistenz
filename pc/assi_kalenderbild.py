"""Assistenz - der Kalender als Monatsblatt und Tagesansicht.

ZWEI ANSICHTEN IN EINEM FELD

Das Monatsblatt zeigt sieben Spalten und sechs Reihen. In jedem
Tag steht die Zahl und darunter, was ansteht: Uhrzeit und Titel
der ersten zwei Termine, dann wie viele noch folgen.

Ein Antippen oeffnet den Tag. Dort steht jeder Termin einzeln,
mit Vorlesen, Bearbeiten und Loeschen - und darunter der Knopf
fuer einen neuen. Zurueck fuehrt wieder zum Monat.

Beides liegt im selben schwebenden Feld. Kein zweites Fenster:
Der Tastaturweg soll nicht abreissen, und ein Fenster hinter dem
Hauptfenster bleibt ohne Blick auf den Bildschirm unbemerkt.

IM FELD DARF GEKUERZT WERDEN, IM GESPROCHENEN NIE

Der vollstaendige Wortlaut steht im Namen fuer den Screenreader
und wird beim Antippen gesagt.

GELOESCHT WIRD NUR NACH RUECKFRAGE

Mit Nein als Vorbelegung, in der Zeile selbst. Vorher wird der
ganze Termin vorgelesen. Der Kalender ist mit einer weiteren Person
geteilt - was hier verschwindet, verschwindet auch bei ihr.

DIE TERMINE KOMMEN AUS DEM NETZ

Deshalb in einem eigenen Faden. Ein Blatt, das drei Sekunden
einfriert, ist von einem abgestuerzten Programm nicht zu
unterscheiden.
"""

import calendar
import datetime

from PySide6.QtCore import QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

import assi_kalender as KALENDER
import assi_einstellungsfeld as FELD

HELL = "#e8eef4"
GRAU = "#9fb0c0"
FOKUS = "#7fd4ff"
GOLD = "#d8b26a"
LINIE = "#25384c"
FELD_GRUND = "#12202f"
# Die Bereichsfarbe des Kalenders, dieselbe wie in den
# Einstellungen und auf der Kachel.
FARBE = "#f0b0b0"

KUERZEL = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
MONATE = ("Januar", "Februar", "M\u00e4rz", "April", "Mai",
          "Juni", "Juli", "August", "September", "Oktober",
          "November", "Dezember")

# So viele Termine stehen in einer Tageszelle. Was darueber
# liegt, wird gezaehlt statt gezeigt.
IN_ZELLE = 2

DAUERN = ("15 Minuten", "30 Minuten", "1 Stunde",
          "1,5 Stunden", "2 Stunden", "3 Stunden")
DAUER_MINUTEN = (15, 30, 60, 90, 120, 180)


class _Holer(QThread):
    """Holt die Termine eines Monats im Hintergrund."""

    fertig = Signal(object, str)

    def __init__(self, jahr, monat, parent=None):
        super().__init__(parent)
        self.jahr = jahr
        self.monat = monat

    def run(self):
        erster = datetime.date(self.jahr, self.monat, 1)
        tage = calendar.monthrange(self.jahr, self.monat)[1]
        try:
            liste, fehler = KALENDER.termine(von=erster, tage=tage,
                                             hoechstens=250)
        except Exception as fehler:
            self.fertig.emit([], str(fehler))
            return
        self.fertig.emit(liste, fehler)


def _kurzform(termin):
    """Uhrzeit und Titel, wie sie in der Zelle stehen."""
    titel = (termin.get("titel") or "").strip() or "Termin"
    if termin.get("ganztag"):
        return titel
    beginn = termin.get("beginn")
    if beginn is None:
        return titel
    return "%s %s" % (beginn.strftime("%H:%M"), titel)


def _langform(termin):
    """Der ganze Termin, wie er gesprochen wird."""
    titel = (termin.get("titel") or "").strip() or "Termin"
    ort = (termin.get("ort") or "").strip()
    beginn = termin.get("beginn")
    if termin.get("ganztag") or beginn is None:
        satz = "%s, den ganzen Tag" % titel
    else:
        satz = "%s um %d Uhr" % (titel, beginn.hour)
        if beginn.minute:
            satz += " %02d" % beginn.minute
    if ort:
        satz += ", %s" % ort
    return satz


class Tag(QAbstractButton):
    """Ein Tag im Monatsblatt."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tag = None
        self.termine = []
        self.heute = False
        self.faktor = 1.0
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        # Ein Knopf ohne Beschriftung verlangt keinen Platz. Ohne
        # eigene Mindestgroesse faellt die Reihe auf null
        # zusammen.
        self.setSizePolicy(QSizePolicy.Expanding,
                           QSizePolicy.Expanding)
        self.setMinimumSize(34, 52)

    def setze(self, tag, termine, heute=False):
        self.tag = tag
        self.termine = list(termine or [])
        self.heute = bool(heute)
        self.setEnabled(tag is not None)

        if tag is None:
            self.setAccessibleName("")
            self.setAccessibleDescription("")
            self.update()
            return

        wochentag = KALENDER.WOCHENTAGE[tag.weekday()]
        kopf = "%s, %d. %s" % (wochentag, tag.day,
                               MONATE[tag.month - 1])
        if self.heute:
            kopf = "Heute, " + kopf

        if not self.termine:
            name = "%s, nichts" % kopf
        else:
            name = "%s, %s" % (
                kopf, ", ".join(_kurzform(t) for t in self.termine))
        self.setAccessibleName(name)
        self.setAccessibleDescription(
            "\u00d6ffnet den Tag zum Bearbeiten.")
        self.update()

    def paintEvent(self, _):
        if self.tag is None:
            return
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        f = self.faktor

        m.setPen(Qt.NoPen)
        if self.tag.weekday() >= 5:
            m.setBrush(QColor(255, 255, 255, 14))
            m.drawRect(0, 0, breite, hoehe)

        stift = QPen(QColor(LINIE))
        stift.setWidth(1)
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        m.drawRect(QRectF(0.5, 0.5, breite - 1, hoehe - 1))

        if self.heute:
            stift = QPen(QColor(GOLD))
            stift.setWidth(max(2, int(2.5 * f)))
            m.setPen(stift)
            m.drawRect(QRectF(1, 1, breite - 2, hoehe - 2))

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(max(2, int(3 * f)))
            m.setPen(stift)
            m.drawRect(QRectF(2, 2, breite - 4, hoehe - 4))

        rand = max(3.0, 5 * f)
        zahlhoch = max(14.0, 20 * f)
        m.setPen(QColor(GRAU if self.tag.weekday() >= 5 else HELL))
        m.setFont(QFont("Segoe UI", max(9, int(14 * f)),
                        QFont.Bold))
        m.drawText(QRectF(rand, rand, breite - 2 * rand, zahlhoch),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   str(self.tag.day))

        if not self.termine:
            return

        m.setFont(QFont("Segoe UI", max(7, int(10 * f))))
        mass = QFontMetrics(m.font())
        zeilenhoch = mass.height() + max(1, int(2 * f))
        oben = rand + zahlhoch
        platz = int((hoehe - oben - rand) // max(1, zeilenhoch))
        zeigbar = max(0, min(IN_ZELLE, platz, len(self.termine)))

        m.setPen(QColor(FARBE))
        for lauf in range(zeigbar):
            text = mass.elidedText(
                _kurzform(self.termine[lauf]), Qt.ElideRight,
                int(breite - 2 * rand))
            m.drawText(QRectF(rand, oben + lauf * zeilenhoch,
                              breite - 2 * rand, zeilenhoch),
                       Qt.AlignLeft | Qt.AlignVCenter, text)

        rest = len(self.termine) - zeigbar
        if rest > 0 and platz > zeigbar:
            m.setPen(QColor(GRAU))
            wort = ("+1 weiterer" if rest == 1
                    else "+%d weitere" % rest)
            m.drawText(QRectF(rand, oben + zeigbar * zeilenhoch,
                              breite - 2 * rand, zeilenhoch),
                       Qt.AlignLeft | Qt.AlignVCenter, wort)


class Monatsblatt(QWidget):
    """Kalender eines Monats samt Tagesansicht."""

    zurueck = Signal()
    sagen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.faktor = 1.0
        self._holer = None
        self._termine = []
        self._tag_offen = None
        self._zusatz = None
        self._zeilen = []

        heute = datetime.date.today()
        self.jahr = heute.year
        self.monat = heute.month

        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Kalender")

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(22, 22, 22, 22)
        aussen.setSpacing(10)

        # ------------------------------------------- Kopf
        kopfzeile = QHBoxLayout()
        kopfzeile.setSpacing(12)

        self.titel = QLabel("", self)
        self.titel.setFocusPolicy(Qt.NoFocus)
        kopfzeile.addWidget(self.titel, 1)

        self.knopf_zurueckblaettern = self._knopf(
            "Voriger", "anzeigen", "Zeigt den vorigen Monat.")
        self.knopf_zurueckblaettern.clicked.connect(
            lambda: self._blaettern(-1))
        kopfzeile.addWidget(self.knopf_zurueckblaettern)

        self.knopf_heute = self._knopf(
            "Heute", "anzeigen", "Springt zum laufenden Monat.")
        self.knopf_heute.clicked.connect(self._heute)
        kopfzeile.addWidget(self.knopf_heute)

        self.knopf_weiter = self._knopf(
            "N\u00e4chster", "anzeigen",
            "Zeigt den n\u00e4chsten Monat.")
        self.knopf_weiter.clicked.connect(
            lambda: self._blaettern(1))
        kopfzeile.addWidget(self.knopf_weiter)

        aussen.addLayout(kopfzeile)

        self.linie = QFrame(self)
        self.linie.setFrameShape(QFrame.NoFrame)
        self.linie.setObjectName("goldlinie")
        self.linie.setFocusPolicy(Qt.NoFocus)
        aussen.addWidget(self.linie)

        # ------------------------------------------- Monat
        self.rasterfeld = QWidget(self)
        raster = QGridLayout(self.rasterfeld)
        raster.setContentsMargins(0, 0, 0, 0)
        raster.setSpacing(0)

        self.kuerzel = []
        for spalte, wort in enumerate(KUERZEL):
            zelle = QLabel(wort, self.rasterfeld)
            zelle.setAlignment(Qt.AlignCenter)
            zelle.setFocusPolicy(Qt.NoFocus)
            zelle.setObjectName("kuerzel")
            raster.addWidget(zelle, 0, spalte)
            self.kuerzel.append(zelle)

        self.zellen = []
        for reihe in range(6):
            for spalte in range(7):
                zelle = Tag(self.rasterfeld)
                zelle.clicked.connect(
                    lambda _=False, z=zelle: self._tag_oeffnen(z))
                raster.addWidget(zelle, reihe + 1, spalte)
                self.zellen.append(zelle)

        for reihe in range(1, 7):
            raster.setRowStretch(reihe, 1)
        for spalte in range(7):
            raster.setColumnStretch(spalte, 1)

        aussen.addWidget(self.rasterfeld, 1)

        # ------------------------------------------- Tag
        self.tagesfeld = QWidget(self)
        tagesbau = QVBoxLayout(self.tagesfeld)
        tagesbau.setContentsMargins(0, 0, 0, 0)
        tagesbau.setSpacing(8)

        self.tageskopf = QLabel("", self.tagesfeld)
        self.tageskopf.setFocusPolicy(Qt.NoFocus)
        self.tageskopf.setObjectName("tageskopf")
        tagesbau.addWidget(self.tageskopf)

        self.rollen = QScrollArea(self.tagesfeld)
        self.rollen.setWidgetResizable(True)
        self.rollen.setFrameShape(QFrame.NoFrame)
        self.rollen.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAlwaysOff)
        self.rollen.viewport().setAutoFillBackground(False)
        self._traeger = QWidget()
        self._traeger.setObjectName("traeger")
        self.inhalt = QVBoxLayout(self._traeger)
        self.inhalt.setContentsMargins(0, 0, 0, 0)
        self.inhalt.setSpacing(8)
        self.inhalt.setAlignment(Qt.AlignTop)
        self.rollen.setWidget(self._traeger)
        tagesbau.addWidget(self.rollen, 1)

        self.tagesfeld.hide()
        aussen.addWidget(self.tagesfeld, 1)

        # ------------------------------------------- Unten
        leiste = QHBoxLayout()
        leiste.setSpacing(12)

        self.knopf_zu = self._knopf(
            "Zur\u00fcck", "zurueck", "Schliesst den Kalender.")
        self.knopf_zu.clicked.connect(self._zurueck)
        leiste.addWidget(self.knopf_zu)

        leiste.addStretch(1)

        self.knopf_neu = self._knopf(
            "Neuer Termin", "anlegen",
            "Legt einen Termin an diesem Tag an.")
        self.knopf_neu.clicked.connect(self._neu)
        self.knopf_neu.hide()
        leiste.addWidget(self.knopf_neu)

        self.knopf_vorlesen = self._knopf(
            "Monat vorlesen", "anzeigen",
            "Liest alle Termine des Monats vor.")
        self.knopf_vorlesen.clicked.connect(self._monat_sagen)
        leiste.addWidget(self.knopf_vorlesen)

        aussen.addLayout(leiste)

        self.skalieren(1.0)
        self.laden()

    def _knopf(self, wort, rolle, beschreibung, eltern=None):
        stueck = FELD.Knopf(wort, rolle, eltern or self)
        stueck.beschriften(beschreibung)
        stueck.skalieren(self.faktor)
        return stueck

    # ------------------------------------------------ Laden

    def laden(self):
        """Holt die Termine des Monats im Hintergrund."""
        self._titel_setzen(laedt=True)
        self._raster_fuellen()

        if self._holer is not None and self._holer.isRunning():
            # Ein laufender QThread wird nie freigegeben - das
            # risse den ganzen Prozess mit.
            return

        self._holer = _Holer(self.jahr, self.monat, self)
        self._holer.fertig.connect(self._gekommen)
        self._holer.start()

    def _gekommen(self, liste, fehler):
        if fehler:
            self._termine = []
            wort = "%s %d \u2013 %s" % (MONATE[self.monat - 1],
                                        self.jahr, fehler)
            self.titel.setText(wort)
            self.titel.setAccessibleName(wort)
            self.sagen.emit("Der Kalender antwortet nicht.")
            self._raster_fuellen()
            return
        self._termine = list(liste or [])
        self._titel_setzen()
        self._raster_fuellen()
        if self._tag_offen is not None:
            self._tagesliste_bauen()

    def _titel_setzen(self, laedt=False):
        wort = "%s %d" % (MONATE[self.monat - 1], self.jahr)
        if laedt:
            wort += " \u2013 wird geholt"
        elif len(self._termine) == 1:
            wort += " \u2013 ein Termin"
        elif self._termine:
            wort += " \u2013 %d Termine" % len(self._termine)
        else:
            wort += " \u2013 nichts eingetragen"
        self.titel.setText(wort)
        self.titel.setAccessibleName(wort)

    def _am_tag(self, tag):
        liste = []
        for termin in self._termine:
            beginn = termin.get("beginn")
            if beginn is not None and beginn.date() == tag:
                liste.append(termin)
        return liste

    def _raster_fuellen(self):
        heute = datetime.date.today()
        erster = datetime.date(self.jahr, self.monat, 1)
        vorlauf = erster.weekday()
        tage_im_monat = calendar.monthrange(self.jahr,
                                            self.monat)[1]

        for stelle, zelle in enumerate(self.zellen):
            nummer = stelle - vorlauf + 1
            if 1 <= nummer <= tage_im_monat:
                tag = datetime.date(self.jahr, self.monat, nummer)
                zelle.setze(tag, self._am_tag(tag), tag == heute)
            else:
                zelle.setze(None, [])

    # ------------------------------------------------ Monat

    def _blaettern(self, richtung):
        monat = self.monat + richtung
        jahr = self.jahr
        if monat < 1:
            monat, jahr = 12, jahr - 1
        elif monat > 12:
            monat, jahr = 1, jahr + 1
        self.monat, self.jahr = monat, jahr
        self.sagen.emit("%s %d." % (MONATE[monat - 1], jahr))
        self.laden()

    def _heute(self):
        heute = datetime.date.today()
        self.jahr, self.monat = heute.year, heute.month
        self.laden()
        self.sagen.emit("%s %d." % (MONATE[self.monat - 1],
                                    self.jahr))

    def _monat_sagen(self):
        if not self._termine:
            self.sagen.emit("Im %s steht nichts an."
                            % MONATE[self.monat - 1])
            return
        self.sagen.emit(
            "%d Termine im %s. %s"
            % (len(self._termine), MONATE[self.monat - 1],
               KALENDER.satz(self._termine,
                             MONATE[self.monat - 1])))

    # ------------------------------------------------ Tag

    def _tag_oeffnen(self, zelle):
        if zelle.tag is None:
            return
        self._tag_offen = zelle.tag
        self.rasterfeld.hide()
        self.tagesfeld.show()
        self.knopf_neu.show()
        self.knopf_vorlesen.hide()
        self._tagesliste_bauen()
        self.sagen.emit(self._tagessatz())

    def _tagessatz(self):
        tag = self._tag_offen
        wochentag = KALENDER.WOCHENTAGE[tag.weekday()]
        kopf = "%s, der %d. %s" % (wochentag, tag.day,
                                   MONATE[tag.month - 1])
        liste = self._am_tag(tag)
        if not liste:
            return "%s. Da steht nichts an." % kopf
        return "%s. %s" % (
            kopf, ". ".join(_langform(t) for t in liste))

    def _zurueck_zum_monat(self):
        self._zusatz_weg()
        self._leeren()
        self._tag_offen = None
        self.tagesfeld.hide()
        self.rasterfeld.show()
        self.knopf_neu.hide()
        self.knopf_vorlesen.show()

    def _zurueck(self):
        """Der untere Knopf. Erst zum Monat, dann hinaus."""
        if self._tag_offen is not None:
            self._zurueck_zum_monat()
            return
        self.zurueck.emit()

    def _leeren(self):
        for stueck in self._zeilen:
            self.inhalt.removeWidget(stueck)
            stueck.setParent(None)
            stueck.deleteLater()
        self._zeilen = []
        self._zusatz = None

    def _zusatz_weg(self):
        if self._zusatz is None:
            return
        stueck = self._zusatz
        self._zusatz = None
        if stueck in self._zeilen:
            self._zeilen.remove(stueck)
        self.inhalt.removeWidget(stueck)
        stueck.setParent(None)
        stueck.deleteLater()

    def _tagesliste_bauen(self):
        self._leeren()
        tag = self._tag_offen
        if tag is None:
            return

        wochentag = KALENDER.WOCHENTAGE[tag.weekday()]
        kopf = "%s, %d. %s %d" % (wochentag, tag.day,
                                  MONATE[tag.month - 1], tag.year)
        liste = self._am_tag(tag)
        if not liste:
            kopf += " \u2013 nichts eingetragen"
        elif len(liste) == 1:
            kopf += " \u2013 ein Termin"
        else:
            kopf += " \u2013 %d Termine" % len(liste)
        self.tageskopf.setText(kopf)
        self.tageskopf.setAccessibleName(kopf)

        for termin in liste:
            self._terminzeile(termin)

    def _terminzeile(self, termin):
        reihe = QWidget(self._traeger)
        reihe.setObjectName("zeile")
        legen = QHBoxLayout(reihe)
        legen.setContentsMargins(0, 0, 0, int(6 * self.faktor))
        legen.setSpacing(10)

        voll = _langform(termin)

        lesen = self._knopf(_kurzform(termin), "anzeigen",
                            "Liest den Termin vor.", reihe)
        lesen.setAccessibleName(voll)
        lesen.clicked.connect(
            lambda _=False, satz=voll: self.sagen.emit(satz))
        legen.addWidget(lesen, 1)

        aendern = self._knopf("Bearbeiten", "bearbeiten",
                              "\u00d6ffnet den Termin zum "
                              "\u00c4ndern.", reihe)
        aendern.clicked.connect(
            lambda _=False, t=termin, r=reihe:
            self._maske(t, r))
        legen.addWidget(aendern)

        weg = self._knopf("L\u00f6schen", "loeschen",
                          "Fragt nach und l\u00f6scht dann.", reihe)
        weg.clicked.connect(
            lambda _=False, t=termin, r=reihe: self._fragen(t, r))
        legen.addWidget(weg)

        self.inhalt.addWidget(reihe)
        self._zeilen.append(reihe)

    # ------------------------------------------------ Maske

    def _zahlfeld(self, wert, breit=3):
        feld = QLineEdit(str(wert))
        feld.setMaxLength(4)
        feld.setFixedWidth(int(22 * breit * self.faktor))
        return feld

    def _maske(self, termin, reihe):
        """Die Maske zum Anlegen und Aendern, in der Zeile."""
        self._zusatz_weg()

        neu = termin is None
        tag = self._tag_offen
        beginn = None if neu else termin.get("beginn")
        ganztag = bool(termin.get("ganztag")) if not neu else False

        maske = QWidget(self._traeger)
        maske.setObjectName("zeile")
        aussen = QVBoxLayout(maske)
        aussen.setContentsMargins(0, int(6 * self.faktor), 0,
                                  int(8 * self.faktor))
        aussen.setSpacing(int(8 * self.faktor))

        # Titel
        zeile_titel = QHBoxLayout()
        zeile_titel.setSpacing(10)
        zeile_titel.addWidget(QLabel("Titel", maske), 2)
        self._feld_titel = QLineEdit(
            "" if neu else (termin.get("titel") or ""))
        self._feld_titel.setAccessibleName("Titel des Termins")
        zeile_titel.addWidget(self._feld_titel, 8)
        aussen.addLayout(zeile_titel)

        # Datum und Uhrzeit
        zeile_zeit = QHBoxLayout()
        zeile_zeit.setSpacing(10)
        zeile_zeit.addWidget(QLabel("Tag", maske))
        self._feld_tag = self._zahlfeld(
            tag.day if beginn is None else beginn.day)
        self._feld_tag.setAccessibleName("Tag im Monat")
        zeile_zeit.addWidget(self._feld_tag)

        zeile_zeit.addWidget(QLabel("Monat", maske))
        self._feld_monat = self._zahlfeld(
            tag.month if beginn is None else beginn.month)
        self._feld_monat.setAccessibleName("Monat")
        zeile_zeit.addWidget(self._feld_monat)

        zeile_zeit.addWidget(QLabel("Uhr", maske))
        self._feld_stunde = self._zahlfeld(
            "" if beginn is None or ganztag else beginn.hour)
        self._feld_stunde.setAccessibleName(
            "Stunde, leer lassen f\u00fcr ganzt\u00e4gig")
        zeile_zeit.addWidget(self._feld_stunde)

        zeile_zeit.addWidget(QLabel("Minute", maske))
        self._feld_minute = self._zahlfeld(
            "" if beginn is None or ganztag
            else "%02d" % beginn.minute)
        self._feld_minute.setAccessibleName("Minute")
        zeile_zeit.addWidget(self._feld_minute)

        zeile_zeit.addStretch(1)
        aussen.addLayout(zeile_zeit)

        # Dauer und Ort
        zeile_rest = QHBoxLayout()
        zeile_rest.setSpacing(10)
        zeile_rest.addWidget(QLabel("Dauer", maske))
        from PySide6.QtWidgets import QComboBox
        self._feld_dauer = QComboBox()
        for wort in DAUERN:
            self._feld_dauer.addItem(wort)
        self._feld_dauer.setCurrentIndex(2)
        self._feld_dauer.setAccessibleName("Dauer des Termins")
        zeile_rest.addWidget(self._feld_dauer, 3)

        zeile_rest.addWidget(QLabel("Ort", maske))
        self._feld_ort = QLineEdit(
            "" if neu else (termin.get("ort") or ""))
        self._feld_ort.setAccessibleName("Ort des Termins")
        zeile_rest.addWidget(self._feld_ort, 5)
        aussen.addLayout(zeile_rest)

        # Knoepfe
        leiste = QHBoxLayout()
        leiste.setSpacing(10)
        leiste.addStretch(1)

        ab = self._knopf("Abbrechen", "abbrechen",
                         "\u00c4ndert nichts.", maske)
        ab.clicked.connect(self._zusatz_weg)
        leiste.addWidget(ab)

        ok = self._knopf(
            "Anlegen" if neu else "\u00dcbernehmen",
            "anlegen" if neu else "uebernehmen",
            "Schreibt den Termin in den Kalender.", maske)
        ok.clicked.connect(
            lambda _=False, t=termin: self._uebernehmen(t))
        leiste.addWidget(ok)
        aussen.addLayout(leiste)

        if reihe is None:
            self.inhalt.addWidget(maske)
        else:
            self.inhalt.insertWidget(
                self.inhalt.indexOf(reihe) + 1, maske)
        self._zeilen.append(maske)
        self._zusatz = maske
        self._feld_titel.setFocus(Qt.OtherFocusReason)
        self.sagen.emit("Neuer Termin." if neu
                        else "%s wird bearbeitet."
                             % (termin.get("titel") or "Termin"))

    def _neu(self):
        self._maske(None, None)

    def _zahl(self, feld, vorgabe=None):
        text = feld.text().strip()
        if not text:
            return vorgabe
        try:
            return int(text)
        except Exception:
            return vorgabe

    def _uebernehmen(self, termin):
        neu = termin is None
        titel = self._feld_titel.text().strip()
        if not titel:
            self.sagen.emit("Ohne Titel lässt sich nichts "
                            "eintragen.")
            return

        tag = self._zahl(self._feld_tag)
        monat = self._zahl(self._feld_monat)
        if tag is None or monat is None:
            self.sagen.emit("Tag und Monat müssen Zahlen sein.")
            return
        try:
            datum = datetime.date(self._tag_offen.year, monat, tag)
        except Exception:
            self.sagen.emit("Diesen Tag gibt es nicht.")
            return

        stunde = self._zahl(self._feld_stunde)
        # Leere Uhrzeit heisst ganztaegig, nicht Mitternacht.
        ganztag = stunde is None
        minute = self._zahl(self._feld_minute, 0) or 0
        if ganztag:
            beginn = datetime.datetime.combine(datum,
                                               datetime.time.min)
        else:
            try:
                beginn = datetime.datetime.combine(
                    datum, datetime.time(hour=stunde,
                                         minute=minute))
            except Exception:
                self.sagen.emit("Diese Uhrzeit gibt es nicht.")
                return

        stelle = self._feld_dauer.currentIndex()
        dauer = DAUER_MINUTEN[stelle] if 0 <= stelle < len(
            DAUER_MINUTEN) else 60
        ort = self._feld_ort.text().strip()

        try:
            if neu:
                geklappt, meldung = KALENDER.eintragen(
                    titel, beginn, dauer, ort, ganztag)
            else:
                geklappt, meldung = KALENDER.aendern(
                    termin.get("kennung"), titel, beginn, dauer,
                    ort, ganztag)
        except Exception as fehler:
            self.sagen.emit("Das hat nicht geklappt: %s" % fehler)
            return

        self.sagen.emit(meldung)
        if not geklappt:
            return
        self._zusatz_weg()
        # Der Monat wird neu geholt: Ein verschobener Termin kann
        # jetzt an einem anderen Tag stehen.
        self.laden()

    # ------------------------------------------------ Loeschen

    def _fragen(self, termin, reihe):
        self._zusatz_weg()
        voll = _langform(termin)
        self.sagen.emit("Wirklich löschen? %s. Andrea sieht den "
                        "Kalender auch." % voll)

        frage = QWidget(self._traeger)
        frage.setObjectName("zeile")
        legen = QHBoxLayout(frage)
        legen.setContentsMargins(0, 0, 0, int(6 * self.faktor))
        legen.setSpacing(10)

        wort = QLabel("Wirklich l\u00f6schen?", frage)
        wort.setFocusPolicy(Qt.NoFocus)
        legen.addWidget(wort, 1)

        nein = self._knopf("Nein", "abbrechen",
                           "L\u00e4sst den Termin stehen.", frage)
        nein.clicked.connect(self._zusatz_weg)
        legen.addWidget(nein)

        ja = self._knopf("Ja, l\u00f6schen", "loeschen",
                         "L\u00f6scht unwiderruflich.", frage)
        ja.clicked.connect(
            lambda _=False, t=termin: self._loeschen(t))
        legen.addWidget(ja)

        self.inhalt.insertWidget(
            self.inhalt.indexOf(reihe) + 1, frage)
        self._zeilen.append(frage)
        self._zusatz = frage
        nein.setFocus(Qt.OtherFocusReason)

    def _loeschen(self, termin):
        self._zusatz_weg()
        try:
            geklappt, meldung = KALENDER.loeschen(
                termin.get("kennung"))
        except Exception as fehler:
            self.sagen.emit("Löschen scheiterte: %s" % fehler)
            return
        self.sagen.emit("%s. %s" % (meldung,
                                    termin.get("titel") or ""))
        if geklappt:
            self.laden()

    # ------------------------------------------------ Groesse

    def skalieren(self, faktor):
        self.faktor = max(0.55, float(faktor))
        f = self.faktor

        rand = int(22 * f)
        self.layout().setContentsMargins(rand, rand, rand, rand)
        self.layout().setSpacing(int(10 * f))

        self.titel.setFont(QFont("Segoe UI", max(12, int(23 * f)),
                                 QFont.Bold))
        self.linie.setFixedHeight(max(1, int(1.5 * f)))
        if hasattr(self, "tageskopf"):
            self.tageskopf.setFont(
                QFont("Segoe UI", max(11, int(19 * f)), QFont.Bold))

        for zelle in self.kuerzel:
            zelle.setFont(QFont("Segoe UI", max(8, int(11 * f)),
                                QFont.Bold))
            zelle.setMinimumHeight(max(16, int(22 * f)))
        for zelle in self.zellen:
            zelle.faktor = f
            zelle.setMinimumSize(max(34, int(42 * f)),
                                 max(52, int(66 * f)))
            zelle.update()
        for stueck in self.findChildren(FELD.Knopf):
            stueck.skalieren(f)

        text = max(9, int(14 * f))
        self.setStyleSheet(
            "QLabel { color: %s; background: transparent;"
            " font-size: %dpt; }"
            "QLabel#kuerzel { color: %s; }"
            "QLabel#tageskopf { color: %s; }"
            "QFrame#goldlinie { background: %s; border: none; }"
            "QWidget#traeger { background: transparent; }"
            "QWidget#zeile { border-bottom: 1px solid %s; }"
            "QScrollArea { background: transparent; border: none; }"
            "QLineEdit, QComboBox { background: %s; color: %s;"
            " border: 1px solid #2a3a4a; border-radius: 0px;"
            " padding: %dpx; font-size: %dpt;"
            " min-height: %dpx; }"
            "QLineEdit:focus, QComboBox:focus {"
            " border: 2px solid %s; }"
            % (HELL, text, GRAU, FARBE, GOLD, LINIE,
               FELD_GRUND, HELL, int(5 * f), text,
               max(24, int(32 * f)), FOKUS))
        self.update()

    # ------------------------------------------------ Zeichnen

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        f = self.faktor

        m.setPen(Qt.NoPen)
        m.setBrush(QColor(6, 14, 24, 224))
        m.drawRect(0, 0, breite, hoehe)

        stift = QPen(QColor(FARBE))
        stift.setWidth(max(2, int(2.5 * f)))
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        halb = stift.width() / 2.0
        m.drawRect(int(halb), int(halb),
                   int(breite - stift.width()),
                   int(hoehe - stift.width()))

        gold = QPen(QColor(GOLD))
        gold.setWidth(max(2, int(3 * f)))
        gold.setCapStyle(Qt.FlatCap)
        m.setPen(gold)
        laenge = max(16, int(min(breite, hoehe) * 0.055))
        versatz = max(3, int(5 * f))
        for x, y, rx, ry in (
                (versatz, versatz, 1, 1),
                (breite - versatz, versatz, -1, 1),
                (versatz, hoehe - versatz, 1, -1),
                (breite - versatz, hoehe - versatz, -1, -1)):
            m.drawLine(x, y, x + laenge * rx, y)
            m.drawLine(x, y, x, y + laenge * ry)

    def keyPressEvent(self, ereignis):
        """Escape geht eine Ebene zurueck, nicht gleich hinaus."""
        if ereignis.key() == Qt.Key_Escape:
            self._zurueck()
            return
        super().keyPressEvent(ereignis)
