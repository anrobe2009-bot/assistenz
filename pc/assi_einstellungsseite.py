"""Assistenz - die Regie der Einstellungen.

WAS SIE TUT

Sie haelt die Flaeche mit den zehn Rahmen und weiss, welches
Bereichsfeld zu welcher Kachel gehoert. Mehr nicht: Die Flaeche
zeichnet, die Felder bedienen, hier wird nur verbunden.

ACHT VON ZEHN

Musik und Kalender bleiben gesperrt, bis es die Funktionen
dahinter gibt. Einstellungen fuer etwas, das nicht existiert,
waeren eine Luege - und ein blinder Nutzer kann nicht nachsehen,
dass sein Schalter ins Leere greift. NVDA sagt bei einer
gesperrten Kachel nicht verfuegbar, und die Beschreibung nennt
den Grund.

Ein Feld wird erst gebaut, wenn es zum ersten Mal geoeffnet
wird, und danach behalten. Zehn Felder beim Start zu bauen wuerde
das Oeffnen der Einstellungen unnoetig zaeh machen.

GESPROCHEN WIRD UEBER EIN SIGNAL

Diese Datei spricht nicht selbst. Sie reicht durch, was gesagt
werden soll - der Assistent entscheidet, ob gerade telefoniert
wird und geschwiegen werden muss.

Dasselbe gilt fuer die Hoerprobe im Bereich Stimme: Sie meldet
Stimme, Tempo und Satz nach oben, statt sich einen zweiten
Sprechdienst neben dem laufenden zu bauen.
"""

from PySide6.QtCore import QObject, Qt, Signal

import assi_einstellungsbild as BILD
import assi_farben as FARBEN
import assi_kategorien as KATEGORIEN

# Welches Feld zu welcher Kategorie gehoert: Modulname und Klasse. Sie
# kommen aus der Datenliste (assi_kategorien); was dort keine Seite hat,
# bleibt gesperrt.
FELDER = KATEGORIEN.seiten()

# Warum ein Bereich noch nicht offen ist. Ohne Grund klingt eine
# gesperrte Zeile nach einem Fehler.
NOCH_NICHT = {k["schluessel"]: k.get("grund", "")
              for k in KATEGORIEN.KATEGORIEN if not k.get("seite")}


class Einstellungsseite(QObject):
    """Die Flaeche samt ihren Bereichsfeldern."""

    zurueck = Signal()
    sagen = Signal(str)
    # Eine laufende Ansage der Felder soll abbrechen (zum Beispiel
    # weil der Weckwort-Regler erneut bewegt wurde).
    sagen_stopp = Signal()
    # Hoerprobe: Stimme, Tempo, Satz.
    probe = Signal(str, str, str)
    # Ein Bereich wurde gespeichert - der Assistent kann daraufhin
    # nachladen, was ihn betrifft.
    gespeichert = Signal(str)
    # PATCH-MARKE: audio-bereich-14-oktober
    # Der Bereich Audio nimmt selbst nichts auf. Beide Wuensche
    # gehen nach oben, der Assistent entscheidet, ob gerade
    # telefoniert wird und ob das Mikrofon gerade frei ist.
    mikrofon_test_angefordert = Signal()
    testsatz_angefordert = Signal()
    # PATCH-MARKE: google-erkennung-17-oktober
    # Ein Feld wartet auf ein gesprochenes Ja; das Argument wird mit
    # True (klares Ja) oder False (alles andere) gerufen.
    ja_nein_erwartet = Signal(object)
    # PATCH-MARKE: weckwort-test-17-oktober
    # Knopf Mikrofontest im Bereich Name und Anzeige.
    weckwort_test_angefordert = Signal()
    # PATCH-MARKE: mikrofonbereich-17-oktober
    mikrofon_finden_angefordert = Signal()
    mikrofon_gewechselt = Signal()
    mikrofon_seite_offen = Signal(bool)
    # PATCH-MARKE: weckwort-regler-17-oktober
    # Der Abschnitt Weckwort ist sichtbar (True) oder nicht mehr (False).
    weckwort_anzeige = Signal(bool)
    # PATCH-MARKE: stimmen-anlernen-17-oktober
    anlernen_angefordert = Signal(str)
    neu_lernen_angefordert = Signal()
    # PATCH-MARKE: handy-koppeln-11-dezember
    koppeln_angefordert = Signal()
    koppeln_antwort = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.flaeche = BILD.Einstellungsflaeche()
        self.flaeche.gewaehlt.connect(self._oeffnen)
        self.flaeche.zurueck.connect(self._zurueck)
        self.flaeche.vorlesen.connect(self.sagen.emit)
        self.flaeche.knopf_koppeln.gewaehlt.connect(self._koppeln)

        self._gebaut = {}

        for schluessel, kachel in self.flaeche.kacheln.items():
            if schluessel in FELDER:
                # PATCH-MARKE: regie-freischalten-13-august
                # Ausdruecklich freischalten. Die Kachel wird
                # in assi_einstellungsbild mit ihrem
                # Bereitschaftszustand angelegt, und Kalender
                # stand dort als gesperrt - gebaut, angemeldet
                # und trotzdem zu.
                kachel.freigeben(True)
                continue
            grund = NOCH_NICHT.get(schluessel) or "Noch nicht gebaut."
            kachel.freigeben(
                False,
                "%s %s" % (kachel.accessibleDescription(), grund))

    # ------------------------------------------------ Oeffnen

    def _koppeln(self):
        # Das Ausloesen ist die Zustimmung (Protokoll Version 2): Es gibt
        # keinen Code und kein Ja mehr. Der Knopf liegt im Postfach, dort
        # zeigt die Seite auch "Verbunden mit Handy".
        self._oeffnen("e_nachrichten", ansagen=False)
        self.koppeln_angefordert.emit()

    def _feld(self, schluessel):
        """Baut das Feld beim ersten Mal und behaelt es."""
        if schluessel in self._gebaut:
            return self._gebaut[schluessel]
        eintrag = FELDER.get(schluessel)
        if eintrag is None:
            return None

        modulname, klassenname = eintrag
        try:
            modul = __import__(modulname)
            klasse = getattr(modul, klassenname)
            farbe = FARBEN.kategoriefarbe(schluessel)
            feld = klasse(farbe)
            # Die Farbe der Kategorie kommt aus dem Schema der
            # gewaehlten Darstellung; das Feld merkt sich nur, welche
            # Kategorie es ist.
            feld.kategorie = schluessel
        except Exception as fehler:
            # Sagen, statt still nichts zu tun. Eine Kachel, die
            # sich klicken laesst und schweigt, ist der
            # schlimmste Zustand.
            self.sagen.emit(
                "Der Bereich lässt sich nicht öffnen: %s"
                % fehler)
            return None

        feld.zurueck.connect(self._feld_schliessen)
        feld.sagen.connect(self.sagen.emit)
        if hasattr(feld, "sagen_stopp"):
            feld.sagen_stopp.connect(self.sagen_stopp.emit)
        feld.gespeichert.connect(self.gespeichert.emit)
        # Nicht jedes Feld hat eine Hoerprobe. Wer eine hat,
        # meldet sie nach oben.
        if hasattr(feld, "probe"):
            feld.probe.connect(self.probe.emit)
        # PATCH-MARKE: darstellung-17-oktober
        if hasattr(feld, "darstellung_geaendert"):
            feld.darstellung_geaendert.connect(self.flaeche.schema_neu)
        if hasattr(feld, "finden_angefordert"):
            feld.finden_angefordert.connect(
                self.mikrofon_finden_angefordert.emit)
        if hasattr(feld, "mikrofon_gewechselt"):
            feld.mikrofon_gewechselt.connect(
                self.mikrofon_gewechselt.emit)
        if hasattr(feld, "seite_offen"):
            feld.seite_offen.connect(self.mikrofon_seite_offen.emit)
        if hasattr(feld, "anlernen_angefordert"):
            feld.anlernen_angefordert.connect(
                self.anlernen_angefordert.emit)
        if hasattr(feld, "neu_lernen_angefordert"):
            feld.neu_lernen_angefordert.connect(
                self.neu_lernen_angefordert.emit)
        if hasattr(feld, "weckwort_anzeige"):
            feld.weckwort_anzeige.connect(self.weckwort_anzeige.emit)
        if hasattr(feld, "bereich_oeffnen"):
            feld.bereich_oeffnen.connect(self.oeffne_bereich)
        if hasattr(feld, "weckwort_test_angefordert"):
            feld.weckwort_test_angefordert.connect(
                self.weckwort_test_angefordert.emit)
        if hasattr(feld, "ja_nein_erwartet"):
            feld.ja_nein_erwartet.connect(self.ja_nein_erwartet.emit)
        # PATCH-MARKE: handy-koppeln-11-dezember
        if hasattr(feld, "koppeln_angefordert"):
            feld.koppeln_angefordert.connect(self.koppeln_angefordert.emit)
        if hasattr(feld, "koppeln_antwort"):
            feld.koppeln_antwort.connect(self.koppeln_antwort.emit)
        # PATCH-MARKE: audio-bereich-14-oktober
        if hasattr(feld, "mikrofon_test_angefordert"):
            feld.mikrofon_test_angefordert.connect(
                self.mikrofon_test_angefordert.emit)
        if hasattr(feld, "testsatz_angefordert"):
            feld.testsatz_angefordert.connect(
                self.testsatz_angefordert.emit)
        self.flaeche.ueberlagern(feld)
        self._gebaut[schluessel] = feld
        return feld

    def _oeffnen(self, schluessel, ansagen=True):
        """Zeigt die Kategorie als Inhalt rechts (bzw. als ganze Ansicht
        im schmalen Modus) und sagt ihren Namen an. Wer die Kategorie
        nur still zeigen will (Einstellungen oeffnen), setzt ansagen
        auf False."""
        feld = self._feld(schluessel)
        if feld is None:
            return
        # Beim Oeffnen frisch laden. Wer einen Wert anderswo
        # geaendert hat, soll hier nicht den alten sehen.
        try:
            feld.laden()
        except Exception as fehler:
            self.sagen.emit("Der Bereich %s lässt sich nicht "
                            "laden: %s" % (feld.wort, fehler))
        # Stand merken: Alles danach gilt als ungespeicherte Aenderung.
        if hasattr(feld, "merken"):
            try:
                feld.merken()
            except Exception as fehler:
                self.sagen.emit("Der Bereich %s lässt sich nicht "
                                "vermerken: %s" % (feld.wort, fehler))
        # Der kurze Satz der Kategorie als Hilfe oben im Inhalt.
        kat = KATEGORIEN.finde(schluessel)
        if kat is not None and hasattr(feld, "setze_hilfe"):
            feld.setze_hilfe(kat["satz"])
        self.flaeche.waehle(schluessel, melden=False)
        self.flaeche.oeffnen(feld)
        if ansagen:
            self.sagen.emit("%s." % feld.wort)

    def _feld_schliessen(self):
        """Zurueck-Knopf oder Escape im Inhalt. Schmales Fenster: zur
        Liste. Breites Fenster: der Fokus geht in die Leiste (die
        Einstellungen bleiben offen)."""
        if self.flaeche.ist_schmal():
            self.flaeche.zur_liste()
            return
        aktiv = self.flaeche.kachel(self.flaeche.aktive() or "")
        if aktiv is not None:
            aktiv.setFocus(Qt.OtherFocusReason)

    def _zurueck(self):
        """Der Pfeil oben rechts und Escape in der Leiste: aus den
        Einstellungen zurueck zum Dashboard. Ist ein Bereich mit
        ungespeicherten Aenderungen offen, kommt zuerst die
        Rueckfrage."""
        if not self.schliessen_erlaubt():
            return
        self.zurueck.emit()

    def schliessen_erlaubt(self):
        """False, wenn ein offener Bereich ungespeicherte Aenderungen
        hat und der Benutzer in der Rueckfrage Nein gesagt hat."""
        feld = self.flaeche.inhalt()
        if feld is not None and hasattr(feld, "verwerfen_fragen"):
            return bool(feld.verwerfen_fragen())
        return True

    # ------------------------------------------------ Einbau

    def einhaengen(self, eltern):
        """Macht die Flaeche zum Kind des Dashboards.

        PATCH-MARKE: seite-einhaengen-13-august
        Die Elternschaft wird ausdruecklich gesetzt: Ein Widget
        ohne Eltern ist in Qt ein eigenes Fenster und traegt den
        Anwendungsnamen. Daher kam das Geisterfenster beim
        Telefonieren.

        Die Groesse folgt dem Dashboard ueber einen
        Ereignisfilter. Ein Takt waere hier falsch - ein Bild
        dieser Groesse alle siebzig Millisekunden neu zu rechnen
        legt das Fenster lahm."""
        self._eltern = eltern
        self.flaeche.setParent(eltern)
        self.flaeche.hide()
        eltern.installEventFilter(self)
        self._passen()
        return True

    def eventFilter(self, wen, ereignis):
        from PySide6.QtCore import QEvent
        if (wen is getattr(self, "_eltern", None)
                and ereignis.type() == QEvent.Resize):
            self._passen()
        return False

    def _passen(self):
        eltern = getattr(self, "_eltern", None)
        if eltern is None:
            return
        # Randlos ueber das ganze Dashboard. Kein eigener Rand,
        # kein Rest vom Bild darunter - sonst sieht es aus wie
        # ein Fenster, das darauf liegt.
        self.flaeche.setGeometry(0, 0, eltern.width(),
                                 eltern.height())

    def zeigen(self):
        """Legt die Einstellungen ueber das Dashboard."""
        self._handy_status_anzeigen()
        self._passen()
        self.flaeche.show()
        self.flaeche.raise_()
        # PATCH-MARKE: seitenleiste-17-oktober
        # Die zuletzt gewaehlte Kategorie ist gewaehlt (gemerkt, sonst
        # die erste) und ihr Inhalt steht sofort rechts - still: Das
        # Oeffnen der Einstellungen sagt der Assistent selbst an.
        letzte = self._letzte_kategorie()
        self.flaeche._legen()
        self._oeffnen(letzte, ansagen=False)
        if self.flaeche.ist_schmal():
            # Schmales Fenster: erst die Liste, ein Druck oeffnet den
            # Inhalt. Die Auswahl bleibt.
            self.flaeche.zur_liste()
        self.flaeche.knopf_koppeln.setFocus(Qt.OtherFocusReason)

    def oeffne_bereich(self, schluessel):
        """Zeigt die Einstellungen und springt direkt in einen
        Bereich - fuer Sprachbefehle wie "Anzeige einstellen", die
        nicht erst durch die Kacheln tabben wollen."""
        # PATCH-MARKE: stimme-und-ton-17-oktober
        # Alte Schluessel (e_stimme, e_audio, e_mikrofon) fuehren in
        # den passenden Abschnitt von "Stimme und Ton".
        kategorie, abschnitt = KATEGORIEN.aufloesen(schluessel)
        self.zeigen()
        self._oeffnen(kategorie)
        if abschnitt:
            feld = self._gebaut.get(kategorie)
            if feld is not None and hasattr(feld, "springe_zu"):
                try:
                    wort = feld.springe_zu(abschnitt)
                    if wort:
                        self.sagen.emit("%s." % wort)
                except Exception as fehler:
                    self.sagen.emit("Der Abschnitt lässt sich nicht "
                                    "zeigen: %s" % fehler)

    def koppeln_frage(self, code):
        """Zeigt den Vergleich im Postfach, auch beim Start per Stimme."""
        if code:
            self._oeffnen("e_nachrichten", ansagen=False)
        else:
            self._handy_status_anzeigen()
        feld = self.feld("e_nachrichten")
        if feld is not None:
            feld.koppeln_frage(code)

    def _handy_status_anzeigen(self):
        from assi_kopplung import verbindungstext

        self.flaeche.handy_status_setzen(verbindungstext())

    def openrouter_verbinden(self):
        """Sprachbefehl "verbinde mit OpenRouter": Seite Anbieter
        zeigen und die Anmeldung starten."""
        self.zeigen()
        self._oeffnen("e_anbieter")
        feld = self._gebaut.get("e_anbieter")
        if feld is not None and hasattr(feld, "verbinden"):
            feld.verbinden()

    def _letzte_kategorie(self):
        """Die zuletzt gewaehlte Kategorie (gemerkt in
        einstellungen.json), sonst die erste."""
        gueltig = [k["schluessel"] for k in KATEGORIEN.KATEGORIEN
                   if k["bereit"] and k.get("seite")]
        try:
            import assi_einstellungen as E
            wert = ((E.lade_einstellungen() or {})
                    .get("einstellungen_letzte") or "")
        except Exception:
            wert = ""
        if wert in gueltig:
            return wert
        return gueltig[0]

    def _letzte_merken(self):
        aktiv = self.flaeche.aktive()
        if not aktiv:
            return
        try:
            import assi_einstellungen as E
            daten = E.lade_einstellungen() or {}
            if daten.get("einstellungen_letzte") != aktiv:
                daten["einstellungen_letzte"] = aktiv
                E.speichere_einstellungen(daten)
        except Exception as fehler:
            self.sagen.emit("Die Auswahl ließ sich nicht merken: %s"
                            % fehler)

    def _offen_feld(self):
        """Das gerade gezeigte Feld (fuer den Pruefer)."""
        return self.flaeche._inhalt

    def verbergen(self):
        """Nimmt die Einstellungen wieder weg."""
        self._letzte_merken()
        self.flaeche.schliessen()
        self.flaeche.hide()

    def ist_offen(self):
        return self.flaeche.isVisible()

    def feld(self, schluessel):
        """Das schon gebaute Feld zu einem Schluessel, oder None.

        PATCH-MARKE: audio-bereich-14-oktober
        Fuer das Ergebnis des Mikrofontests: Es kommt verzoegert
        aus einem eigenen Faden zurueck, lange nachdem der Knopf
        gedrueckt wurde - der Assistent muss das offene Feld dann
        erneut finden koennen, nicht nur beim Knopfdruck selbst."""
        kategorie, abschnitt = KATEGORIEN.aufloesen(schluessel)
        feld = self._gebaut.get(kategorie)
        if feld is not None and abschnitt and hasattr(feld, "teil"):
            return feld.teil(abschnitt)
        return feld

    # ------------------------------------------------ Aussen

    def widget(self):
        return self.flaeche

    def schliessen(self):
        self.flaeche.schliessen()

    def freigeben(self, schluessel, bereit=True, beschreibung=None):
        self.flaeche.freigeben(schluessel, bereit, beschreibung)


if __name__ == "__main__":
    # Zum Ansehen und Anhoeren ohne den Assistenten. Hier darf die
    # Probe wirklich sprechen - es laeuft ja kein zweiter
    # Sprechdienst daneben.
    import sys

    from PySide6.QtWidgets import QApplication, QMainWindow

    anwendung = QApplication(sys.argv)
    fenster = QMainWindow()
    fenster.setWindowTitle("Einstellungen - Probe")
    seite = Einstellungsseite()
    seite.zurueck.connect(lambda: print("zurueck zum Dashboard"))

    _stimmen = {}

    def _sprechen_stopp():
        try:
            if "" in _stimmen:
                _stimmen[""].abbrechen()
        except Exception as fehler:
            print("Abbrechen scheiterte:", fehler)

    def _sprechen_satz(text):
        print("gesagt:", text)
        try:
            import assi_stimme as STIMME
            if "" not in _stimmen:
                _stimmen[""] = STIMME.Stimme()
            _sprechen_stopp()
            _stimmen[""].sprich(text)
        except Exception as fehler:
            print("Sprechen scheiterte:", fehler)

    def _sprechen_probe(name, tempo, satz):
        print("Probe:", name, tempo, satz)
        try:
            import assi_stimme as STIMME
            if name not in _stimmen:
                _stimmen[name] = STIMME.Stimme(name)
            _stimmen[name].sprich(satz)
        except Exception as fehler:
            print("Probe scheiterte:", fehler)

    seite.sagen.connect(_sprechen_satz)
    seite.sagen_stopp.connect(_sprechen_stopp)
    seite.probe.connect(_sprechen_probe)

    fenster.setCentralWidget(seite.widget())
    fenster.resize(1180, 720)
    fenster.show()
    sys.exit(anwendung.exec())
