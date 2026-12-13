"""Assistenz - die Kategorie "Stimme und Ton".

EINE KATEGORIE, VIER ABSCHNITTE

Stimme, Audio und Mikrofon waren drei getrennte Bereiche, zwei davon
ohne Kachel und kaum zu finden. Jetzt ist es eine Kategorie mit vier
Abschnitten untereinander:

    Stimme                  Stimme, Tempo, Probesatz, Hoerprobe
    Mikrofon                Auswahl mit Pegelbalken, Mikrofon finden,
                            Mikrofontest
    Lautstaerke und Ausgabe Lautstaerke, Ausgabegeraet, Testsatz
    Spracherkennung         Modell, lokal oder Google, Gemini-Schluessel

WIE SIE ZUSAMMENGESETZT IST

Die Kategorie erbt von FeldStimme (Stimme und Spracherkennung). Der
Inhalt von FeldMikrofon und FeldAudio (ohne ihren alten
Mikrofon-Auswahlkasten) wird als Abschnitt dazwischengesetzt; ihre
Logik, Signale und Speicherwege bleiben unveraendert, nur ihre Seiten
werden nicht mehr einzeln gezeigt. teil() gibt den Abschnitt zurueck,
damit der Assistent weiter die Geraeteliste und das Ergebnis des
Mikrofontests erreicht.

DIREKT IN DEN ABSCHNITT

Die Sprachbefehle "Mikrofon einstellen", "Mikrofon finden" und "Audio
einstellen" oeffnen die Kategorie und springen mit springe_zu() in den
richtigen Abschnitt; der Fokus landet dort auf dem ersten Bedienelement.
"""

import logging

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import QLabel, QWidget

import assi_feld_audio as AUDIO
import assi_feld_mikrofon as MIKROFON
import assi_feld_stimme as STIMME
import assi_feld_weckwort as WECKWORT
import assi_feld_anlernen as ANLERNEN

_log = logging.getLogger("assistenz.feld_stimmeton")

SCHLUESSEL = "e_stimmeton"
WORT = "Stimme und Ton"


class FeldStimmeTon(STIMME.FeldStimme):

    ABSCHNITTE = {
        "stimme": "Stimme",
        "mikrofon": "Mikrofon",
        "weckwort": "Weckwort",
        "anlernen": "Weckwort anlernen",
        "lautstaerke": "Lautstärke und Ausgabe",
        "erkennung": "Spracherkennung",
    }

    # Von FeldMikrofon, FeldAudio und dem Weckwort-Test weitergereicht.
    finden_angefordert = Signal()
    mikrofon_gewechselt = Signal()
    seite_offen = Signal(bool)
    testsatz_angefordert = Signal()
    mikrofon_test_angefordert = Signal()
    weckwort_test_angefordert = Signal()
    # True/False, solange der Abschnitt Weckwort sichtbar ist.
    weckwort_anzeige = Signal(bool)
    # Aus dem Abschnitt Weckwort anlernen.
    anlernen_angefordert = Signal(str)
    neu_lernen_angefordert = Signal()

    def __init__(self, farbe, parent=None):
        self._teile_fertig = False
        self._koepfe = {}
        super().__init__(farbe, parent)
        self.schluessel = SCHLUESSEL
        self.wort = WORT
        self.titel.setText(WORT)
        self.titel.setAccessibleName("Bereich %s" % WORT)
        self.setAccessibleName("Einstellungen %s" % WORT)
        self.rollen.setAccessibleName("Einstellungen %s" % WORT)

        # --- die Abschnitte aufbauen
        self.teil_mikrofon = MIKROFON.FeldMikrofon(farbe)
        self.teil_mikrofon._eingebettet = True
        self.teil_weckwort = WECKWORT.FeldWeckwort(farbe)
        self.teil_weckwort._eingebettet = True
        self.teil_weckwort.anzeige_offen.connect(
            self.weckwort_anzeige.emit)
        self.teil_anlernen = ANLERNEN.FeldAnlernen(farbe)
        self.teil_anlernen._eingebettet = True
        self.teil_anlernen.anlernen_angefordert.connect(
            self.anlernen_angefordert.emit)
        self.teil_anlernen.neu_lernen_angefordert.connect(
            self.neu_lernen_angefordert.emit)
        self.teil_anlernen.ja_nein_erwartet.connect(
            self.ja_nein_erwartet.emit)
        self.teil_audio = AUDIO.FeldAudio(farbe, eingebettet=True)
        for teil in (self.teil_mikrofon, self.teil_weckwort,
                     self.teil_anlernen, self.teil_audio):
            teil.sagen.connect(self.sagen.emit)
        self.teil_mikrofon.finden_angefordert.connect(
            self.finden_angefordert.emit)
        self.teil_mikrofon.mikrofon_gewechselt.connect(
            self.mikrofon_gewechselt.emit)
        self.teil_mikrofon.seite_offen.connect(self.seite_offen.emit)
        self.teil_audio.testsatz_angefordert.connect(
            self.testsatz_angefordert.emit)
        self.teil_audio.mikrofon_test_angefordert.connect(
            self.mikrofon_test_angefordert.emit)

        # Stimme-Ueberschrift ganz oben, die Spracherkennung behaelt
        # ihre (kopf_erkennung); Mikrofon und Lautstaerke davor.
        self._koepfe["stimme"] = self._kopf("Stimme")
        self.inhalt.insertWidget(0, self._koepfe["stimme"])
        self._koepfe["erkennung"] = self.kopf_erkennung
        stelle = max(0, self.inhalt.indexOf(self.kopf_erkennung) - 1)

        teile = [self._abstand_los(2)]
        self._koepfe["mikrofon"] = self._kopf(
            self.ABSCHNITTE["mikrofon"])
        teile.append(self._koepfe["mikrofon"])
        teile.append(self._traeger_von(self.teil_mikrofon))
        self.knopf_weckwort_test = self.knopf("Mikrofontest", "anzeigen")
        self.knopf_weckwort_test.beschriften(
            "Stellt die Weckwort-Schwelle nach deiner Stimme ein. "
            "Drei Messungen zu je fünfzehn Sekunden, jeweils mit "
            "Ansage und Ton.")
        self.knopf_weckwort_test.clicked.connect(
            self.weckwort_test_angefordert.emit)
        teile.append(self.knopf_weckwort_test)
        teile.append(self._abstand_los(2))
        self._koepfe["weckwort"] = self._kopf(
            self.ABSCHNITTE["weckwort"])
        teile.append(self._koepfe["weckwort"])
        teile.append(self._traeger_von(self.teil_weckwort))
        self.knopf_eigenes_weckwort = self.knopf("Eigenes Weckwort", "bearbeiten")
        self.knopf_eigenes_weckwort.beschriften(
            "Öffnet den Dialog, um ein persönliches Weckwort aufzunehmen, "
            "zu trainieren und zu testen.")
        self.knopf_eigenes_weckwort.clicked.connect(self._eigenes_weckwort)
        teile.append(self.knopf_eigenes_weckwort)
        teile.append(self._abstand_los(2))
        self._koepfe["anlernen"] = self._kopf(
            self.ABSCHNITTE["anlernen"])
        teile.append(self._koepfe["anlernen"])
        teile.append(self._traeger_von(self.teil_anlernen))
        teile.append(self._abstand_los(2))
        self._koepfe["lautstaerke"] = self._kopf(
            self.ABSCHNITTE["lautstaerke"])
        teile.append(self._koepfe["lautstaerke"])
        teile.append(self._traeger_von(self.teil_audio))
        for lauf, w in enumerate(teile):
            self.inhalt.insertWidget(stelle + lauf, w)

        self._teile_fertig = True
        self.laden()
        self.skalieren(self.faktor)

    # ------------------------------------------------ Aufbau

    def _kopf(self, text):
        kopf = QLabel(text, self._traeger)
        kopf.setObjectName("zwischen")
        kopf.setWordWrap(True)
        kopf.setFocusPolicy(Qt.NoFocus)
        kopf.setAccessibleName("Abschnitt %s" % text)
        return kopf

    def _abstand_los(self, hoehe=1):
        """Ein Abstand, der noch in keinem Layout steht (er wird gleich
        an die richtige Stelle gesetzt) und mit der Schrift waechst."""
        leer = QWidget(self._traeger)
        leer.setFixedHeight(self._abstand_hoehe(hoehe))
        self._abstaende.append((leer, hoehe))
        return leer

    @staticmethod
    def _traeger_von(feld):
        """Nimmt den Inhalt eines Bereichs aus seinem Rollfeld, damit er
        hier als Abschnitt stehen kann. Das Feld selbst bleibt bestehen
        (Logik, Signale, Speichern) und wird nie angezeigt."""
        inhalt = feld.rollen.takeWidget()
        return inhalt

    def _eigenes_weckwort(self):
        from assi_feld_weckwort_training import oeffnen

        oeffnen(self)

    def teil(self, abschnitt):
        """Der Bereich hinter einem Abschnitt (fuer Geraeteliste und
        Ergebnis des Mikrofontests)."""
        if abschnitt == "mikrofon":
            return self.teil_mikrofon
        if abschnitt == "weckwort":
            return self.teil_weckwort
        if abschnitt == "anlernen":
            return self.teil_anlernen
        if abschnitt == "lautstaerke":
            return self.teil_audio
        return self

    # ------------------------------------------------ Laden, Sichern

    def laden(self):
        super().laden()
        if self._teile_fertig:
            self.teil_mikrofon.laden()
            self.teil_weckwort.laden()
            self.teil_anlernen.laden()
            self.teil_audio.laden()

    def sichern(self):
        text = super().sichern()
        audio = self.teil_audio.sichern() if self._teile_fertig else ""
        if self._teile_fertig:
            self.teil_weckwort.sichern()
        return " ".join(t for t in (text, audio) if t)

    def skalieren(self, faktor):
        super().skalieren(faktor)
        if getattr(self, "_teile_fertig", False):
            self.teil_mikrofon.skalieren(faktor)
            self.teil_weckwort.skalieren(faktor)
            self.teil_anlernen.skalieren(faktor)
            self.teil_audio.skalieren(faktor)
            self._tab_neu()

    # ------------------------------------------------ Messen

    def showEvent(self, ereignis):
        super().showEvent(ereignis)
        if self._teile_fertig:
            self.teil_mikrofon.seite_oeffnen()
            self.teil_weckwort.seite_oeffnen()
            self.teil_anlernen.seite_oeffnen()
            QTimer.singleShot(0, self._tab_neu)

    def hideEvent(self, ereignis):
        super().hideEvent(ereignis)
        if self._teile_fertig:
            try:
                self.teil_mikrofon.seite_schliessen()
            finally:
                self.teil_weckwort.seite_schliessen()

    # ------------------------------------------------ Springen, Tab

    def _fokussierbare(self):
        """Alle bedienbaren Elemente des Inhalts von oben nach unten."""
        liste = []
        for w in self._traeger.findChildren(QWidget):
            if (w.focusPolicy() != Qt.NoFocus and w.isVisibleTo(self)
                    and w.isEnabled()
                    and w.focusPolicy() != Qt.ClickFocus):
                p = w.mapTo(self._traeger, QPoint(0, 0))
                liste.append((p.y(), p.x(), w))
        liste.sort(key=lambda t: (t[0], t[1]))
        return [w for _y, _x, w in liste]

    def _tab_neu(self):
        """Tab folgt der Leserichtung, auch ueber die zusammengesetzten
        Abschnitte hinweg (sonst kaemen Mikrofon und Lautstaerke nach
        der Spracherkennung, weil sie spaeter gebaut wurden)."""
        kette = self._fokussierbare()
        kette += [self.knopf_zurueck, self.knopf_speichern, self.status]
        for a, b in zip(kette, kette[1:]):
            QWidget.setTabOrder(a, b)

    def springe_zu(self, abschnitt):
        """Scrollt zum Abschnitt, setzt den Fokus auf sein erstes
        Bedienelement und gibt den Namen fuer die Ansage zurueck."""
        kopf = self._koepfe.get(abschnitt)
        if kopf is None:
            return ""

        def tun():
            y = kopf.mapTo(self._traeger, QPoint(0, 0)).y()
            self.rollen.verticalScrollBar().setValue(max(0, y))
            for w in self._fokussierbare():
                if w.mapTo(self._traeger, QPoint(0, 0)).y() >= y:
                    w.setFocus(Qt.OtherFocusReason)
                    break
        QTimer.singleShot(0, tun)
        return self.ABSCHNITTE.get(abschnitt, "")
