"""Assistenz - der Bereich Mikrofon.

WAS HIER STEHT

Alle echten Mikrofone des Rechners, je eine Zeile mit Name und einem
grossen Pegelbalken, der zehnmal pro Sekunde zeigt, wie laut es dort
gerade ist. Wer sich ein Mikrofon ansehen will, spricht oder klopft
darauf und sieht, welcher Balken ausschlaegt. Dazu der Knopf
"Mikrofon finden": Die Assistenz sagt an, welches Mikrofon dich am
besten hoert, und fragt, ob sie es verwenden soll.

FARBE IST NIE ALLEIN

Grau heisst still, gruen Sprache, orange zu laut. Daneben steht immer
die Zahl in Prozent und das Wort, und die Laenge des Balkens zeigt den
Pegel. Wer keine Farben erkennt, verliert nichts. Der Balken ist eine
breite Flaeche, mindestens zwei Zeilen hoch, mit hohem Kontrast.

ALLES SKALIERT

Hoehen und Abstaende richten sich nach der Schrift, nicht nach festen
Pixeln. Die Farben der Balken stehen in assi_mikrofone (FARBEN) und
sind auf mindestens 4,5:1 zum Grund geprueft; gezeichnet wird selbst,
wie bei den Schaltern in assi_einstellungsfeld.

BEDIENUNG PER TASTATUR

Tab springt von Zeile zu Zeile (zum Knopf "Dieses Mikrofon verwenden"),
die Pfeiltasten hoch und runter ebenfalls, Eingabe waehlt. Jedes
Element hat einen Namen fuer die Sprachausgabe.

DIESE DATEI SPRICHT UND NIMMT SELBST NICHTS AUF

Sie meldet nach oben (sagen, finden_angefordert, mikrofon_gewechselt,
seite_offen). Gemessen wird nur, solange die Seite sichtbar ist; beim
Verlassen werden alle Stroeme geschlossen.
"""

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout, QWidget)

import assi_einstellungsfeld as FELD
import assi_mikrofone as M

WORT = "Mikrofon"
SCHLUESSEL = "e_mikrofon"

TAKT_MS = 100


class PegelBalken(QWidget):
    """Eine breite Flaeche, die sich mit dem Pegel fuellt. Mindestens
    zwei Textzeilen hoch. Farbe, Laenge und (daneben) Zahl und Wort
    sagen dasselbe."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.faktor = 1.0
        self._anteil = 0.0
        self._farbe = "grau"
        self._messbar = True
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def skalieren(self, faktor):
        self.faktor = max(0.55, float(faktor))
        self.setFont(FELD.schrift(self.faktor))
        self.setFixedHeight(self.hoehe())
        self.updateGeometry()
        self.update()

    def hoehe(self):
        """Zwei Textzeilen hoch, mindestens."""
        return 2 * QFontMetrics(self.font()).height()

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).height() * 12,
                     self.hoehe())

    def setze(self, prozent_wert, farbe, messbar=True):
        anteil = max(0.0, min(1.0, prozent_wert / 100.0))
        if (anteil, farbe, messbar) == (self._anteil, self._farbe,
                                        self._messbar):
            return
        self._anteil, self._farbe, self._messbar = anteil, farbe, messbar
        self.update()

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        farben = FELD.sch()
        flaeche = QRectF(0, 0, self.width(), self.height())
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(farben["pegel_grund"]))
        m.drawRect(flaeche)
        if self._messbar and self._anteil > 0.0:
            m.setBrush(QColor(farben["pegel"][self._farbe]))
            m.drawRect(QRectF(0, 0, self.width() * self._anteil,
                              self.height()))
        # Randlinie und Skalenstriche bei 25, 50 und 75 Prozent: Die
        # Laenge ist auch ohne Farbe ablesbar.
        stift = QPen(QColor(farben["pegel_rand"]))
        stift.setWidth(max(1, int(farben["linie"] * self.faktor)))
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        halb = stift.width() / 2.0
        m.drawRect(flaeche.adjusted(halb, halb, -halb, -halb))
        for viertel in (0.25, 0.5, 0.75):
            x = self.width() * viertel
            m.drawLine(int(x), int(self.height() * 0.7), int(x),
                       self.height())


class ZeilenKnopf(FELD.Knopf):
    """Der Knopf einer Mikrofonzeile: Pfeiltasten wechseln die Zeile,
    Eingabe waehlt."""

    def __init__(self, wort, rolle, feld, parent=None):
        super().__init__(wort, rolle, parent)
        self._feld = feld

    def keyPressEvent(self, ereignis):
        taste = ereignis.key()
        if taste in (Qt.Key_Down, Qt.Key_Right):
            self._feld.fokus_weiter(self, +1)
            return
        if taste in (Qt.Key_Up, Qt.Key_Left):
            self._feld.fokus_weiter(self, -1)
            return
        if taste in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            return
        super().keyPressEvent(ereignis)


class FeldMikrofon(FELD.Feld):

    finden_angefordert = Signal()
    mikrofon_gewechselt = Signal()
    # True beim Oeffnen, False beim Verlassen der Seite: Der Assistent
    # haelt den Weckwort-Faden an, wenn ein Geraet nur exklusiv zu
    # oeffnen ist (Windows). Unter Linux teilen sich alle den Tonserver.
    seite_offen = Signal(bool)

    def __init__(self, farbe, parent=None, liste=None, quelle=None):
        self._zeilen = []
        self._eingebettet = False
        self._gewaehlt_name = ""
        self._gruppe = None
        self._mikrofone = []
        self._liste = liste or M.liste_holen
        self._quelle = quelle
        self._offen = False
        self._messung_gesperrt = False
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self.hinweis = QLabel(
            "Sprich oder klopfe auf ein Mikrofon. Der Balken, der "
            "ausschlägt, gehört zu diesem Mikrofon.", self._traeger)
        self.hinweis.setWordWrap(True)
        self.hinweis.setFocusPolicy(Qt.NoFocus)
        self.inhalt.addWidget(self.hinweis)

        self._behaelter = QWidget(self._traeger)
        self._behaelter.setObjectName("traeger")
        self._zeilenlayout = QVBoxLayout(self._behaelter)
        self._zeilenlayout.setContentsMargins(0, 0, 0, 0)
        self.inhalt.addWidget(self._behaelter)

        self.abstand(1)
        self.knopf_finden = self.knopf("Mikrofon finden", "anzeigen",
                                       anhaengen=True)
        self.knopf_finden.beschriften(
            "Du sprichst acht Sekunden. Die Assistenz sagt, welches "
            "Mikrofon dich am besten hört, und fragt, ob sie es "
            "verwenden soll.")
        self.knopf_finden.clicked.connect(self.finden_angefordert.emit)

        self.knopf_standard = self.knopf(
            "Systemstandard verwenden", "anzeigen", anhaengen=True)
        self.knopf_standard.beschriften(
            "Hebt die eigene Wahl auf. Dann gilt das Mikrofon, das im "
            "System eingestellt ist.")
        self.knopf_standard.clicked.connect(self._standard_waehlen)

        self._takt = QTimer(self)
        self._takt.setInterval(TAKT_MS)
        self._takt.timeout.connect(self._aktualisieren)

        self.laden()

    # ------------------------------------------------ Laden

    @property
    def gruppe(self):
        return self._gruppe

    @property
    def mikrofone(self):
        return list(self._mikrofone)

    def laden(self):
        """Baut die Zeilen nach der aktuellen Geraeteliste neu auf."""
        war_offen = self._offen
        self._messen_stoppen()
        self._zeilen_leeren()
        self._mikrofone = list(self._liste())
        gewaehlt, _hinweis = M.aktuell_aufloesen() \
            if self._liste is M.liste_holen else (None, "")
        self._gewaehlt_name = gewaehlt.name if gewaehlt else ""
        if not self._mikrofone:
            leer = QLabel("Ich finde kein Mikrofon. Stecke eines an.",
                          self._behaelter)
            leer.setWordWrap(True)
            leer.setFocusPolicy(Qt.NoFocus)
            leer.setAccessibleName("Kein Mikrofon gefunden")
            self._zeilenlayout.addWidget(leer)
            self._zeilen.append({"widget": leer})
        for m in self._mikrofone:
            self._zeile_bauen(m)
        self._tab_folge()
        self.skalieren(self.faktor)
        if war_offen:
            self._messen_starten()

    def _zeilen_leeren(self):
        for z in self._zeilen:
            if "knopf" in z and z["knopf"] in self._knoepfe:
                self._knoepfe.remove(z["knopf"])
            z["widget"].setParent(None)
            z["widget"].deleteLater()
        self._zeilen = []

    def _zeile_bauen(self, m):
        zeile = QWidget(self._behaelter)
        zeile.setObjectName("zeile")
        senkrecht = QVBoxLayout(zeile)
        senkrecht.setContentsMargins(0, 0, 0, 0)

        name = QLabel(zeile)
        name.setFocusPolicy(Qt.NoFocus)
        name.setWordWrap(True)
        senkrecht.addWidget(name)

        mitte = QHBoxLayout()
        balken = PegelBalken(zeile)
        wert = QLabel("", zeile)
        wert.setFocusPolicy(Qt.NoFocus)
        mitte.addWidget(balken, 1)
        mitte.addWidget(wert, 0)
        senkrecht.addLayout(mitte)

        knopf = ZeilenKnopf("Dieses Mikrofon verwenden", "speichern",
                            self, zeile)
        knopf.clicked.connect(lambda _=False, mik=m: self._waehlen(mik))
        senkrecht.addWidget(knopf, 0, Qt.AlignLeft)

        self._zeilenlayout.addWidget(zeile)
        eintrag = {"widget": zeile, "mikrofon": m, "name": name,
                   "balken": balken, "wert": wert, "knopf": knopf,
                   "wort": None}
        self._zeilen.append(eintrag)
        self._beschriften(eintrag, 0, "still", True)
        self._knoepfe.append(knopf)
        knopf.skalieren(self.faktor)

    def _titel(self, m):
        teile = [m.name]
        if m.standard:
            teile.append("Systemstandard")
        if m.name == self._gewaehlt_name:
            teile.append("wird verwendet")
        return ", ".join(teile)

    def _beschriften(self, z, prozent_wert, wort, messbar):
        m = z["mikrofon"]
        titel = self._titel(m)
        z["name"].setText(titel)
        if not messbar:
            text = "nicht messbar"
        else:
            text = "%d Prozent, %s" % (prozent_wert, wort)
        z["wert"].setText(text)
        z["balken"].setAccessibleName("Pegel %s" % m.name)
        z["wert"].setAccessibleName("Pegel %s: %s" % (m.name, text))
        z["knopf"].setAccessibleName(
            "Dieses Mikrofon verwenden: %s" % m.name)
        # Die Beschreibung nur bei Wechsel des Wortes aendern, sonst
        # meldet die Sprachausgabe zehnmal pro Sekunde Neues.
        if z["wort"] != text.split(", ")[-1]:
            z["wort"] = text.split(", ")[-1]
            z["balken"].setAccessibleDescription(text)
            z["knopf"].setAccessibleDescription(
                "%s. Pegel jetzt: %s." % (titel, text))

    def _tab_folge(self):
        """Tab folgt der Leserichtung: Zeilen, dann Finden, dann
        Systemstandard, dann Zurueck und Speichern."""
        kette = [z["knopf"] for z in self._zeilen if "knopf" in z]
        kette += [self.knopf_finden, self.knopf_standard,
                  self.knopf_zurueck, self.knopf_speichern, self.status]
        for a, b in zip(kette, kette[1:]):
            QWidget.setTabOrder(a, b)

    def fokus_weiter(self, von, richtung):
        knoepfe = [z["knopf"] for z in self._zeilen if "knopf" in z]
        if von not in knoepfe:
            return
        ziel = knoepfe.index(von) + richtung
        if 0 <= ziel < len(knoepfe):
            knoepfe[ziel].setFocus(Qt.TabFocusReason)

    # ------------------------------------------------ Messen

    def messen_sperren(self, gesperrt):
        if self._messung_gesperrt == gesperrt:
            return
        self._messung_gesperrt = gesperrt
        if gesperrt:
            self._messen_stoppen()
        elif self._offen:
            self._messen_starten()

    def _messen_starten(self):
        if self._messung_gesperrt or self._gruppe is not None or not self._mikrofone:
            return
        self._gruppe = M.Messgruppe(self._mikrofone, self._quelle)
        self._gruppe.starten()
        self._takt.start()

    def _messen_stoppen(self):
        """Schliesst alle Stroeme, auch bei einem Fehler."""
        self._takt.stop()
        gruppe, self._gruppe = self._gruppe, None
        if gruppe is not None:
            try:
                gruppe.stoppen()
            except Exception as fehler:
                M.log("Mikrofonseite, Stoppen: %s" % fehler, "warning")

    def _aktualisieren(self):
        if self._gruppe is None:
            return
        stand = self._gruppe.stand()
        for z in self._zeilen:
            if "mikrofon" not in z:
                continue
            s = stand.get(z["mikrofon"].kennung)
            if s is None:
                continue
            if not s["messbar"]:
                z["balken"].setze(0, "grau", False)
                self._beschriften(z, 0, "", False)
                continue
            proz, wort, farbe = M.stufe(s["rms"], s["spitze"])
            z["balken"].setze(proz, farbe, True)
            self._beschriften(z, proz, wort, True)

    def seite_oeffnen(self):
        """Die Seite ist sichtbar: Messen beginnt. Wird vom eigenen
        showEvent gerufen - und von FeldStimmeTon, wenn dieser Bereich
        als Abschnitt eingebettet ist und selbst nie angezeigt wird."""
        if not self._offen:
            self._offen = True
            try:
                self.seite_offen.emit(True)
                self._messen_starten()
            except Exception as fehler:
                M.log("Mikrofonseite, Start: %s" % fehler, "error")

    def seite_schliessen(self):
        """Die Seite wird verlassen: alle Stroeme zu."""
        if self._offen:
            self._offen = False
            try:
                self._messen_stoppen()
            finally:
                self.seite_offen.emit(False)

    def showEvent(self, ereignis):
        super().showEvent(ereignis)
        if not getattr(self, "_eingebettet", False):
            self.seite_oeffnen()

    def hideEvent(self, ereignis):
        super().hideEvent(ereignis)
        if not getattr(self, "_eingebettet", False):
            self.seite_schliessen()

    # ------------------------------------------------ Waehlen

    def _waehlen(self, m):
        try:
            M.gewaehlt_speichern(m)
            M.neu_aufloesen()
        except Exception as fehler:
            M.log("Mikrofon speichern: %s" % fehler, "error")
            self.sagen.emit("Das Mikrofon ließ sich nicht speichern.")
            return
        self._gewaehlt_name = m.name
        for z in self._zeilen:
            if "mikrofon" in z:
                self._beschriften(z, 0, z["wort"] or "still",
                                  z["wert"].text() != "nicht messbar")
        self.sagen.emit("Ich nutze jetzt %s." % m.name)
        self.mikrofon_gewechselt.emit()

    def _standard_waehlen(self):
        try:
            import assi_einstellungen as E
            daten = E.lade_einstellungen()
            daten.pop("mikrofon", None)
            E.speichere_einstellungen(daten)
            M.neu_aufloesen()
        except Exception as fehler:
            M.log("Systemstandard setzen: %s" % fehler, "error")
            self.sagen.emit("Das hat nicht geklappt.")
            return
        self._gewaehlt_name = ""
        self.sagen.emit("Ich nutze jetzt das Standardmikrofon des "
                        "Systems.")
        self.mikrofon_gewechselt.emit()

    def sichern(self):
        """Gewaehlt wird sofort beim Druck auf den Knopf der Zeile."""
        return "Das Mikrofon wird beim Auswählen gleich gespeichert."

    # ------------------------------------------------ Groesse

    def skalieren(self, faktor):
        super().skalieren(faktor)
        f = self.faktor
        for z in getattr(self, "_zeilen", []):
            if "balken" not in z:
                continue
            z["balken"].skalieren(f)
            z["knopf"].skalieren(f)
            schrift = FELD.schrift(f)
            z["wert"].setFont(schrift)
            # Platz fuer "100 Prozent, Sprache" ohne Umbruch.
            z["wert"].setMinimumWidth(QFontMetrics(schrift)
                                      .horizontalAdvance(
                                          "100 Prozent, Sprache"))
        if hasattr(self, "_zeilenlayout"):
            self._zeilenlayout.setSpacing(int(14 * f))
