"""Assistenz - der Abschnitt Weckwort in "Stimme und Ton".

WAS HIER STEHT

Ein grosser waagerechter Regler "Empfindlichkeit" in Prozent und darunter
eine Live-Anzeige, mit der der Benutzer an seiner eigenen Stimme prueft, ob die
Einstellung stimmt. Der Regler stellt die Schwelle weckwort_schwelle
(einstellungen.json) stufenlos ein; sie wirkt sofort, der laufende
Weckwort-Faden liest sie alle halbe Sekunde neu.

EMPFINDLICHKEIT UND SCHWELLE

Prozent = (1 - Schwelle) * 100. Rechts ist empfindlicher: Die Assistenz
hoert dich leichter, reagiert aber auch eher auf andere Geraeusche. Der
Regler geht von 10 bis 80 Prozent (Schwelle 0.90 bis 0.20).

BEDIENUNG

Pfeiltasten +-1 Prozent, Bild hoch/runter +-10, Pos1 und Ende an die
Enden. Angesagt wird ruhig und kurz "Empfindlichkeit 60 Prozent. Dein
leisester Ruf wäre erkannt.", einmal, beim Loslassen oder nach 1,5 s
Ruhe, nicht bei jedem Zwischenschritt. Jede neue Bewegung bricht eine
laufende Ansage ab (Signal sagen_stopp), nichts wird gestapelt.

LIVE-ANZEIGE

Ein breiter Balken von 0 bis 100 Prozent mit einer senkrechten Marke an
der Schwelle, gleiche Farben und Skalierung wie die Pegelbalken im
Mikrofon. Unter der Schwelle grau, darueber gruen, daneben das Wort
"erkannt" und ein kurzer Ton (abschaltbar). Zaehler und letzter Ruf
stehen darunter. Farbe ist nie allein: Laenge, Zahl und Wort sagen
dasselbe.

SOLANGE DER ABSCHNITT SICHTBAR IST, WECKT DAS WECKWORT NICHT

Die Seite meldet mit anzeige_offen(True) beim Oeffnen und (False) beim
Verlassen (try/finally im Schliessen). Der Assistent startet dann einen
Weckwort-Faden im Anzeigebetrieb, der nur Zahlen meldet und nie eine
Aufnahme ausloest. Es wird kein Ton gespeichert, nur Zahlen.
"""

import logging
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

import assi_einstellungen as E
import assi_einstellungsfeld as FELD
import assi_feld_mikrofon as MIKROFON
import assi_weckwort_test as WT

_log = logging.getLogger("assistenz.feld_weckwort")

WORT = "Weckwort"
SCHLUESSEL = "e_weckwort"

TAKT_MS = 100
ANSAGE_PAUSE_MS = 1500
SPEICHERN_PAUSE_MS = 250
# So lange nach einer eigenen Aenderung gleicht die Anzeige den Regler
# nicht mit dem Wert des Fadens ab (der Faden liest alle halbe Sekunde).
ABGLEICH_SPERRE_SEK = 1.5
HALTEN_SEK = 0.6          # Gipfel kurz stehen lassen
ERKANNT_SEK = 1.0         # "erkannt" so lange zeigen
LETZTE_RUFE = 5

PROZENT_MIN = E.schwelle_prozent(E.SCHWELLE_MAX)     # 10
PROZENT_MAX = E.schwelle_prozent(E.SCHWELLE_MIN)     # 80

HILFE = ("Weiter rechts hört sie dich leichter, reagiert aber auch "
         "eher auf andere Geräusche.")


def ansage_text(prozent):
    return "Empfindlichkeit %d Prozent" % prozent


def hilfe_satz(rufe, schwelle):
    """Der kurze Satz zu den letzten fuenf Rufen, oder "" ohne Rufe.
    Keine Zahlen (die Empfindlichkeit steht schon in der Ansage, die
    Schwelle wird nicht ungefragt genannt). Rein erklaerend: nichts wird
    verstellt."""
    letzte = [float(r) for r in rufe][-LETZTE_RUFE:]
    if not letzte:
        return ""
    if float(schwelle) > min(letzte):
        return "Dein leisester Ruf wäre nicht erkannt."
    return "Dein leisester Ruf wäre erkannt."


class Entprellung:
    """Die Ruhezeit hinter der Ansage, ohne Qt und ohne Audio (t wird
    uebergeben, in Sekunden). Jede Aenderung schiebt die Faelligkeit
    hinaus; solange der Regler gezogen wird, ist nie etwas faellig.
    Faellig ist hoechstens einmal je Aenderungsserie."""

    def __init__(self, ruhe_sek=ANSAGE_PAUSE_MS / 1000.0):
        self.ruhe = float(ruhe_sek)
        self._letzte = None
        self._gehalten = False

    def aenderung(self, t, gehalten=False):
        self._letzte = float(t)
        self._gehalten = bool(gehalten)

    def loslassen(self):
        """Sofort faellig, falls es etwas anzusagen gibt."""
        self._gehalten = False
        if self._letzte is not None:
            self._letzte = -1e9

    def faellig(self, t):
        """True genau einmal, sobald Ruhe herrscht."""
        if (self._letzte is None or self._gehalten
                or float(t) - self._letzte < self.ruhe):
            return False
        self._letzte = None
        return True


class Stand:
    """Was die Anzeige gerade zeigt."""

    def __init__(self, prozent, marke, ueber, erkannt, neu_erkannt,
                 zaehler, letzter):
        self.prozent = prozent
        self.marke = marke
        self.ueber = ueber
        self.erkannt = erkannt
        self.neu_erkannt = neu_erkannt
        self.zaehler = zaehler
        self.letzter = letzter      # Prozent des letzten Rufs oder None


class AnzeigeRechnung:
    """Die Zahlen hinter der Live-Anzeige, ohne Qt und ohne Zeit von
    aussen (t wird uebergeben): Gipfel mit kurzem Nachhalten, Zaehler,
    Rufe."""

    def __init__(self):
        self.zuruecksetzen()

    def zuruecksetzen(self):
        self.gipfel = 0.0
        self._gipfel_t = -1e9
        self._neu = 0.0
        self.schwelle = E.SCHWELLE_VORGABE
        self.zaehler = 0
        self._gemeldet = 0
        self._treffer_t = -1e9
        self._ruf = WT.RufZaehler()
        self.rufe = []

    def meldung(self, wert, schwelle, treffer, t):
        self._neu = max(self._neu, float(wert))
        self.schwelle = float(schwelle)
        if treffer:
            self.zaehler += 1
            self._treffer_t = t
        if self._ruf.block(float(wert), t):
            self.rufe.append(self._ruf.rufe[-1])

    def tick(self, t):
        neu, self._neu = self._neu, 0.0
        if neu >= self.gipfel or t - self._gipfel_t > HALTEN_SEK:
            self.gipfel = neu
            self._gipfel_t = t
        neu_erkannt = self.zaehler > self._gemeldet
        self._gemeldet = self.zaehler
        letzter = (int(round(self.rufe[-1] * 100)) if self.rufe
                   else None)
        return Stand(int(round(self.gipfel * 100)),
                     int(round(self.schwelle * 100)),
                     self.gipfel >= self.schwelle,
                     t - self._treffer_t < ERKANNT_SEK, neu_erkannt,
                     self.zaehler, letzter)


class Regler(QSlider):
    """Grosser waagerechter Regler, selbst gezeichnet in den Farben des
    Schemas. Die Bedienung (Pfeile, Bild hoch/runter, Pos1/Ende) kommt
    von QSlider."""

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.faktor = 1.0
        self.setRange(PROZENT_MIN, PROZENT_MAX)
        self.setSingleStep(1)
        self.setPageStep(10)
        self.setTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

    def skalieren(self, faktor):
        self.faktor = max(0.55, float(faktor))
        self.setFont(FELD.schrift(self.faktor))
        self.setFixedHeight(self._hoehe())
        self.updateGeometry()
        self.update()

    def _hoehe(self):
        return int(2.2 * QFontMetrics(self.font()).height())

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).height() * 12,
                     self._hoehe())

    def wheelEvent(self, ereignis):
        # Das Rad blaettert die Seite, solange der Regler nicht den
        # Fokus hat.
        if self.hasFocus():
            super().wheelEvent(ereignis)
        else:
            ereignis.ignore()

    def _griff_breite(self):
        return max(int(QFontMetrics(self.font()).height() * 0.9), 14)

    def _x_von(self, wert):
        griff = self._griff_breite()
        spanne = max(1, self.maximum() - self.minimum())
        return (griff / 2.0 + (self.width() - griff)
                * (wert - self.minimum()) / spanne)

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        farben = FELD.sch()
        f = self.faktor
        linie = max(2, int(farben["linie"] * 1.6 * f))
        bahn_h = self.height() * 0.38
        bahn = QRectF(0, (self.height() - bahn_h) / 2.0, self.width(),
                      bahn_h)
        radius = bahn_h / 2.0
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(farben["pegel_grund"]))
        m.drawRoundedRect(bahn, radius, radius)
        x = self._x_von(self.value())
        m.setBrush(QColor(farben["pegel"]["grau"]))
        m.drawRoundedRect(QRectF(bahn.left(), bahn.top(), x, bahn.height()),
                          radius, radius)
        stift = QPen(QColor(farben["pegel_rand"]))
        stift.setWidth(linie)
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        halb = linie / 2.0
        m.drawRoundedRect(bahn.adjusted(halb, halb, -halb, -halb),
                          radius, radius)

        griff = self._griff_breite()
        kasten = QRectF(x - griff / 2.0, 0, griff, self.height())
        kasten = kasten.adjusted(halb, halb, -halb, -halb)
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(farben["text"]))
        m.drawRoundedRect(kasten, griff / 3.0, griff / 3.0)
        if self.hasFocus():
            fokus = QPen(QColor(farben["fokus"]))
            fokus.setWidth(max(3, int(farben["fokus_dicke"] * f)))
            m.setPen(fokus)
            m.setBrush(Qt.NoBrush)
            h = fokus.width() / 2.0
            m.drawRoundedRect(QRectF(h, h, self.width() - fokus.width(),
                                     self.height() - fokus.width()),
                              radius, radius)


class WeckwortBalken(MIKROFON.PegelBalken):
    """Der Pegelbalken mit einer senkrechten Marke an der Schwelle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._marke = 0.5

    def setze_marke(self, prozent):
        marke = max(0.0, min(1.0, prozent / 100.0))
        if marke != self._marke:
            self._marke = marke
            self.update()

    def paintEvent(self, ereignis):
        super().paintEvent(ereignis)
        m = QPainter(self)
        farben = FELD.sch()
        stift = QPen(QColor(farben["text"]))
        stift.setWidth(max(3, int(farben["linie"] * 2 * self.faktor)))
        m.setPen(stift)
        x = int(self.width() * self._marke)
        x = max(stift.width() // 2, min(self.width() - stift.width() // 2,
                                        x))
        m.drawLine(x, 0, x, self.height())


class FeldWeckwort(FELD.Feld):

    # True beim Oeffnen, False beim Verlassen: Der Assistent startet
    # dann den Anzeigebetrieb (nie eine Aufnahme) bzw. beendet ihn.
    anzeige_offen = Signal(bool)
    # Der Regler wurde bewegt: eine laufende Ansage muss abbrechen.
    sagen_stopp = Signal()

    def __init__(self, farbe, parent=None, speichern=None, ton=None,
                 zeit=None):
        self._speichern_fkt = speichern or E.setze_weckwort_schwelle
        self._ton_fkt = ton or _ton_standard
        self._zeit = zeit or time.monotonic
        self._eingebettet = False
        self._offen = False
        self._rechnung = AnzeigeRechnung()
        self._faden_schwelle = None
        self._letzte_aenderung = -1e9
        self._ladend = False
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self.hinweis = QLabel(HILFE, self._traeger)
        self.hinweis.setWordWrap(True)
        self.hinweis.setFocusPolicy(Qt.NoFocus)
        self.inhalt.addWidget(self.hinweis)

        self.wert = QLabel("", self._traeger)
        self.wert.setFocusPolicy(Qt.NoFocus)
        self.wert.setWordWrap(True)
        self.inhalt.addWidget(self.wert)

        self.regler = Regler(self._traeger)
        self.regler.setAccessibleName("Empfindlichkeit in Prozent")
        self.regler.setAccessibleDescription(
            "Weiter rechts hört sie dich leichter. Pfeiltasten ändern "
            "um ein Prozent, Bild hoch und runter um zehn.")
        self.inhalt.addWidget(self.regler)

        enden = QHBoxLayout()
        enden.setContentsMargins(0, 0, 0, 0)
        self.links = QLabel("unempfindlich", self._traeger)
        self.rechts = QLabel("empfindlich", self._traeger)
        for w in (self.links, self.rechts):
            w.setFocusPolicy(Qt.NoFocus)
        self.rechts.setAlignment(Qt.AlignRight)
        enden.addWidget(self.links, 1)
        enden.addWidget(self.rechts, 1)
        self.inhalt.addLayout(enden)

        self.abstand(1)
        self.live_titel = QLabel("Live-Anzeige: sprich dein Weckwort",
                                 self._traeger)
        self.live_titel.setFocusPolicy(Qt.NoFocus)
        self.live_titel.setWordWrap(True)
        self.inhalt.addWidget(self.live_titel)

        self.balken = WeckwortBalken(self._traeger)
        self.balken.setAccessibleName("Weckwort-Wert")
        self.inhalt.addWidget(self.balken)
        self.balken_wert = QLabel("", self._traeger)
        self.balken_wert.setFocusPolicy(Qt.NoFocus)
        self.balken_wert.setWordWrap(True)
        self.inhalt.addWidget(self.balken_wert)

        self.zaehler = QLabel("", self._traeger)
        self.zaehler.setFocusPolicy(Qt.NoFocus)
        self.letzter = QLabel("", self._traeger)
        self.letzter.setFocusPolicy(Qt.NoFocus)
        self.inhalt.addWidget(self.zaehler)
        self.inhalt.addWidget(self.letzter)

        self.hilfe_zeile = QLabel("", self._traeger)
        self.hilfe_zeile.setWordWrap(True)
        self.hilfe_zeile.setFocusPolicy(Qt.NoFocus)
        self.inhalt.addWidget(self.hilfe_zeile)

        self.schalter_ton = self.kaestchen(
            "Ton bei Erkennung", True,
            "Ein kurzer Ton in der Live-Anzeige, wenn das Weckwort "
            "erkannt wird.")
        self.schalter_ton.setAccessibleName("Ton bei Erkennung")

        self._ansage = QTimer(self)
        self._ansage.setSingleShot(True)
        self._ansage.setInterval(ANSAGE_PAUSE_MS)
        self._ansage.timeout.connect(self._ansagen)
        self._sichern_zeit = QTimer(self)
        self._sichern_zeit.setSingleShot(True)
        self._sichern_zeit.setInterval(SPEICHERN_PAUSE_MS)
        self._sichern_zeit.timeout.connect(self._schwelle_sichern)
        self._takt = QTimer(self)
        self._takt.setInterval(TAKT_MS)
        self._takt.timeout.connect(self._aktualisieren)

        self.regler.valueChanged.connect(self._geaendert)
        self.regler.sliderReleased.connect(self._ansagen)

        self.laden()
        self._tab_folge()

    # ------------------------------------------------ Laden, Sichern

    def schwelle(self):
        return E.schwelle_aus_prozent(self.regler.value())

    def laden(self):
        self._ladend = True
        try:
            prozent = E.schwelle_prozent(E.weckwort_schwelle())
            prozent = max(PROZENT_MIN, min(PROZENT_MAX, prozent))
            self.regler.blockSignals(True)
            self.regler.setValue(prozent)
            self.regler.blockSignals(False)
            ton = E.lade_einstellungen().get("weckwort_anzeige_ton", True)
            self.schalter_ton.setChecked(bool(ton))
        except Exception as fehler:
            _log.error("Weckwort laden: %s", type(fehler).__name__)
        finally:
            self._ladend = False
        self._beschriften()
        self._anzeige_leeren()

    def sichern(self):
        """Der Regler speichert selbst; hier nur der Ton-Schalter."""
        try:
            daten = E.lade_einstellungen()
            daten["weckwort_anzeige_ton"] = bool(
                self.schalter_ton.isChecked())
            E.speichere_einstellungen(daten)
        except Exception as fehler:
            _log.error("Weckwort sichern: %s", type(fehler).__name__)
            return "Das Weckwort konnte nicht gespeichert werden."
        return ""

    def _schwelle_sichern(self):
        self._sichern_zeit.stop()
        try:
            self._speichern_fkt(self.schwelle())
        except Exception as fehler:
            _log.error("Schwelle speichern: %s", type(fehler).__name__)

    # ------------------------------------------------ Regler

    def _beschriften(self):
        prozent = self.regler.value()
        self.wert.setText("Empfindlichkeit: %d Prozent" % prozent)
        self.regler.setAccessibleDescription(
            "%d Prozent. Weiter rechts hört sie dich leichter. "
            "Pfeiltasten ändern um ein Prozent, Bild hoch und runter "
            "um zehn." % prozent)
        self.balken.setze_marke(self.schwelle() * 100.0)

    def _geaendert(self, _wert):
        if self._ladend:
            return
        self._letzte_aenderung = self._zeit()
        self._beschriften()
        self._sichern_zeit.start()
        self.sagen_stopp.emit()
        if self.regler.isSliderDown():
            # Beim Ziehen nichts sagen; beim Loslassen kommt die Ansage.
            self._ansage.stop()
        else:
            self._ansage.start()

    def _ansagen(self):
        """Beim Loslassen oder nach der Ruhezeit: speichern und EINMAL
        kurz ansagen."""
        self._ansage.stop()
        self._schwelle_sichern()
        text = ansage_text(self.regler.value())
        satz = hilfe_satz(self._rechnung.rufe, self.schwelle())
        self.hilfe_zeile.setText(satz)
        self.sagen.emit(text + ". " + satz if satz else text)

    # ------------------------------------------------ Live-Anzeige

    def melden(self, wert, schwelle, treffer):
        """Vom Weckwort-Faden im Anzeigebetrieb, etwa zwoelfmal pro
        Sekunde."""
        self._faden_schwelle = float(schwelle)
        self._rechnung.meldung(wert, schwelle, treffer, self._zeit())

    def _anzeige_leeren(self):
        self.balken.setze(0, "grau", True)
        self.balken_wert.setText("keine Messung")
        self.zaehler.setText("Erkannt: 0")
        self.letzter.setText("Letzter Ruf: noch keiner")
        self.balken.setAccessibleDescription("keine Messung")

    def _aktualisieren(self):
        t = self._zeit()
        stand = self._rechnung.tick(t)
        farbe = "gruen" if stand.ueber else "grau"
        self.balken.setze(stand.prozent, farbe, True)
        self.balken.setze_marke(self.schwelle() * 100.0)
        if stand.erkannt:
            wort = "erkannt"
        elif stand.ueber:
            wort = "über der Schwelle"
        else:
            wort = "unter der Schwelle"
        text = "%d Prozent, %s" % (stand.prozent, wort)
        if self.balken_wert.text() != text:
            self.balken_wert.setText(text)
        if self.balken.accessibleDescription() != wort:
            self.balken.setAccessibleDescription(wort)
        self.zaehler.setText("Erkannt: %d" % stand.zaehler)
        self.letzter.setText(
            "Letzter Ruf: %d Prozent" % stand.letzter
            if stand.letzter is not None else "Letzter Ruf: noch keiner")
        if stand.neu_erkannt and self.schalter_ton.isChecked():
            try:
                self._ton_fkt()
            except Exception as fehler:
                _log.warning("Ton bei Erkennung: %s",
                             type(fehler).__name__)
        self._regler_abgleichen(t)

    def _regler_abgleichen(self, t):
        """Wurde die Schwelle anderswo geaendert (zum Beispiel im
        Mikrofontest), folgt der Regler dem Wert des Fadens."""
        if (self._faden_schwelle is None or self.regler.isSliderDown()
                or self._ansage.isActive() or self._sichern_zeit.isActive()
                or t - self._letzte_aenderung < ABGLEICH_SPERRE_SEK):
            return
        prozent = max(PROZENT_MIN, min(PROZENT_MAX, E.schwelle_prozent(
            self._faden_schwelle)))
        if prozent != self.regler.value():
            self.regler.blockSignals(True)
            self.regler.setValue(prozent)
            self.regler.blockSignals(False)
            self._beschriften()

    # ------------------------------------------------ Oeffnen, Schliessen

    def seite_oeffnen(self):
        """Der Abschnitt wird sichtbar: Anzeige an, Weckwort weckt
        nicht mehr."""
        if self._offen:
            return
        self._offen = True
        self._rechnung.zuruecksetzen()
        self._faden_schwelle = None
        self._anzeige_leeren()
        self._takt.start()
        self.anzeige_offen.emit(True)

    def seite_schliessen(self):
        """Immer am Ende, auch nach einem Fehler: Anzeige aus, das
        Weckwort weckt wieder."""
        if not self._offen:
            return
        self._offen = False
        try:
            self._takt.stop()
            if self._sichern_zeit.isActive() or self._ansage.isActive():
                self._ansage.stop()
                self._schwelle_sichern()
        finally:
            self.anzeige_offen.emit(False)

    # ------------------------------------------------ Groesse, Tab

    def skalieren(self, faktor):
        super().skalieren(faktor)
        if not hasattr(self, "regler"):
            return
        f = self.faktor
        self.regler.skalieren(f)
        self.balken.skalieren(f)

    def _tab_folge(self):
        kette = [self.regler, self.schalter_ton, self.knopf_zurueck,
                 self.knopf_speichern, self.status]
        for a, b in zip(kette, kette[1:]):
            QWidget.setTabOrder(a, b)


def _ton_standard():
    from assi_ton import DIENST
    DIENST.beep(660, 90)
