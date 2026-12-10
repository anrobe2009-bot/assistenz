"""Assistenz - der Bereich Anbieter.

WAS HIER STEHT

Wer das Gespraech fuehrt, wer einspringt, und die Zugangs-
schluessel dazu - samt dem Weg dorthin, wo man sie bekommt.

ZWEI ANBIETER, NICHT VIER

Faellt der erste aus, wird einmal der Ausweich versucht. Danach
nicht weiter: Wer sich durch vier Anbieter hangelt, wartet eine
Minute und weiss am Ende nicht mehr, wer geredet hat.

SCHLUESSEL WERDEN NIE ANGEZEIGT

Im Feld steht nur, ob einer hinterlegt ist. Ein Schluessel im
Klartext landet im naechsten Bildschirmfoto - und der Benutzer kann
nicht sehen, wer hinter ihm steht.

Ein neuer Schluessel ersetzt den alten. Ein leeres Feld aendert
nichts: Beim Eintragen eines neuen gingen schon einmal zwei
vorhandene verloren. Wer einen Schluessel wirklich loswerden
will, nimmt Entfernen - mit Rueckfrage.

DER WEG ZUM ANBIETER

Jede Zeile hat einen Knopf, der die Schluesselseite im Browser
oeffnet. Einen Schluessel zu tauschen nuetzt nichts, wenn man
nicht dorthin kommt, wo man einen neuen bekommt - und eine
Adresse zum Abtippen ist fuer einen blinden Nutzer keine
Antwort.

UMLAUTE UND UNSICHTBARE ZEICHEN

Die .env wird mit utf-8-sig gelesen. Ein Schluessel mit
Byte-Order-Marke am Zeilenanfang ist fuer Python ein anderer
Name und gilt als nicht vorhanden, obwohl er dasteht.
"""

import logging
import threading

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel,
                               QWidget)

import assi_einstellungen as EINSTELLUNGEN
import assi_einstellungsfeld as FELD
import assi_openrouter as OPENROUTER
import assi_openrouter_anmeldung as ANMELDUNG

LOG = logging.getLogger("assistenz.feld_anbieter")

WORT = "Anbieter"
SCHLUESSEL = "e_anbieter"

# Rueckfall, falls anbieter.json fehlt.
RUECKFALL = ["DeepSeek", "Claude Haiku", "OpenAI GPT",
             "Gemini Flash", "Claude Sonnet"]

# Schluesselname in der .env, Wort, Adresse der Schluesselseite.
# Der Name muss genau stimmen - er ist der, den Python sucht.
HILFE_OPENROUTER = ("Mit einem OpenRouter-Schl\u00fcssel denkt, h\u00f6rt "
                    "und spricht die Assistenz \u00fcber einen einzigen "
                    "Zugang.")

SCHLUESSELFELDER = [
    ("OPENROUTER_API_KEY", "OpenRouter",
     "https://openrouter.ai/keys"),
    ("DEEPSEEK_API_KEY", "DeepSeek",
     "https://platform.deepseek.com/api_keys"),
    ("ANTHROPIC_API_KEY", "Anthropic, f\u00fcr Claude",
     "https://console.anthropic.com/settings/keys"),
    ("OPENAI_API_KEY", "OpenAI",
     "https://platform.openai.com/api-keys"),
    ("GEMINI_API_KEY", "Google Gemini, auch f\u00fcr die Suche",
     "https://aistudio.google.com/apikey"),
]


class FeldAnbieter(FELD.Feld):

    # Aus dem Anmeldefaden in den Hauptfaden: ok, Satz, Guthaben leer.
    _anmeldung_fertig = Signal(bool, str, bool)

    def __init__(self, farbe, parent=None):
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self._anzeige_zu_name = {}

        self.feld_denker = self.auswahl([])
        self.zeile("Gespr\u00e4chsf\u00fchrer", self.feld_denker,
                   "F\u00fchrt das Gespr\u00e4ch und ruft die "
                   "Werkzeuge. Nur Anbieter mit hinterlegtem "
                   "Schl\u00fcssel stehen zur Wahl.")

        self.feld_ausweich = self.auswahl([])
        self.zeile("Ausweich", self.feld_ausweich,
                   "Springt ein, wenn der erste ausf\u00e4llt. "
                   "Danach wird kein weiterer versucht.")

        self.abstand(2)
        self.ueberschrift("Zugangsschl\u00fcssel")

        self.stand = {}
        self.felder = {}
        self._frage = None
        self._anmeldung = None
        self._anmeldung_fertig.connect(self._anmeldung_beendet)
        for name, wort, adresse in SCHLUESSELFELDER:
            self._schluesselzeile(name, wort, adresse)

        self.abstand(1)
        self.knopf_pruefen = self.knopf("Schl\u00fcssel pr\u00fcfen",
                                        "anzeigen", anhaengen=True)
        self.knopf_pruefen.beschriften(
            "Sagt, f\u00fcr welche Anbieter ein Schl\u00fcssel "
            "hinterlegt ist.")
        self.knopf_pruefen.clicked.connect(self._pruefen)

        self.laden()

    # ------------------------------------------------ Aufbau

    def _schluesselzeile(self, name, wort, adresse):
        """Eine Zeile je Zugangsschluessel.

        PATCH-MARKE: layout-regel-17-oktober
        Frueher standen Wort, Eingabefeld und zwei Knoepfe in einer
        Reihe (3 zu 5 zu je einem Knopf). Bei grosser Systemschrift
        ergab das einen Hinweistext ("hinterlegt, neuer ersetzt ihn"),
        der im schmalen Feld abgeschnitten war, und eine Seite, die
        breiter war als die Anzeige. Jetzt untereinander: das Wort
        (bricht um), das Eingabefeld ueber die volle Breite, darunter
        die beiden Knoepfe."""
        reihe = QWidget(self._traeger)
        reihe.setObjectName("zeile")
        raster = QGridLayout(reihe)
        raster.setContentsMargins(0, 0, 0, int(8 * self.faktor))

        beschriftung = QLabel(wort, reihe)
        beschriftung.setWordWrap(True)
        beschriftung.setFocusPolicy(Qt.NoFocus)
        raster.addWidget(beschriftung, 0, 0, 1, 3)

        hilfe = None
        if name == "OPENROUTER_API_KEY":
            hilfe = QLabel(HILFE_OPENROUTER, reihe)
            hilfe.setWordWrap(True)
            hilfe.setFocusPolicy(Qt.NoFocus)
            raster.addWidget(hilfe, 1, 0, 1, 3)

        versatz = 0
        if name == "OPENROUTER_API_KEY":
            verbinden = FELD.Knopf("Mit OpenRouter verbinden", "oeffnen",
                                   reihe)
            verbinden.skalieren(self.faktor)
            verbinden.beschriften(
                "\u00d6ffnet OpenRouter im Browser. Nach dem Zustimmen "
                "wird der Schl\u00fcssel automatisch gespeichert, ohne "
                "Abtippen.")
            verbinden.clicked.connect(self.verbinden)
            raster.addWidget(verbinden, 2, 0, 1, 2)
            self._knoepfe.append(verbinden)
            self.knopf_verbinden = verbinden

            aufladen = FELD.Knopf("Guthaben aufladen", "oeffnen", reihe)
            aufladen.skalieren(self.faktor)
            aufladen.beschriften(
                "\u00d6ffnet die Seite zum Aufladen des Guthabens bei "
                "OpenRouter im Browser.")
            aufladen.clicked.connect(
                lambda _=False: self._oeffnen(
                    ANMELDUNG.ADRESSE_AUFLADEN, "OpenRouter"))
            raster.addWidget(aufladen, 2, 2)
            aufladen.setVisible(False)
            self._knoepfe.append(aufladen)
            self.knopf_aufladen = aufladen
            versatz = 1

        feld = self.text_feld("", geheim=True)
        feld.setParent(reihe)
        feld.setAccessibleName("Schl\u00fcssel %s" % wort)
        beschriftung.setBuddy(feld)
        raster.addWidget(feld, (2 if hilfe else 1) + versatz, 0, 1, 3)
        self.felder[name] = feld
        zeile_knoepfe = (3 if hilfe else 2) + versatz

        seite = FELD.Knopf("Seite \u00f6ffnen", "oeffnen", reihe)
        seite.skalieren(self.faktor)
        seite.beschriften(
            "\u00d6ffnet die Schl\u00fcsselseite von %s im "
            "Browser." % wort)
        seite.clicked.connect(
            lambda _=False, a=adresse, w=wort:
            self._oeffnen(a, w))
        raster.addWidget(seite, zeile_knoepfe, 0)

        weg = FELD.Knopf("Entfernen", "entfernen", reihe)
        weg.skalieren(self.faktor)
        weg.beschriften("L\u00f6scht den hinterlegten "
                        "Schl\u00fcssel nach R\u00fcckfrage.")
        weg.clicked.connect(
            lambda _=False, n=name, w=wort, r=reihe:
            self._fragen(n, w, r))
        raster.addWidget(weg, zeile_knoepfe, 1)
        raster.setColumnStretch(2, 1)
        if name == "OPENROUTER_API_KEY":
            pruefen = FELD.Knopf("Verbindung pr\u00fcfen", "anzeigen",
                                 reihe)
            pruefen.skalieren(self.faktor)
            pruefen.beschriften(
                "Fragt bei OpenRouter an, ob der Schl\u00fcssel "
                "g\u00fcltig ist. Ein eingetippter, noch nicht "
                "gespeicherter Schl\u00fcssel wird daf\u00fcr "
                "benutzt, sonst der hinterlegte.")
            pruefen.clicked.connect(self._verbindung_pruefen)
            raster.addWidget(pruefen, zeile_knoepfe + 1, 0)
            self._knoepfe.append(pruefen)
            self.knopf_verbindung = pruefen

        # Spalten, Abstaende und Skalierung gehoeren der Basis.
        self._zeilen_liste.append(reihe)
        self._knoepfe.extend([seite, weg])
        self.inhalt.addWidget(reihe)

    # ------------------------------------------------ Anbieter

    def _anbieter_eintraege(self):
        """Name, Modell und Schlüsselname aus anbieter.json, in
        ihrer Reihenfolge. Ohne die Datei ein Rückfall ohne
        Modellangabe."""
        try:
            import json
            import os
            pfad = os.path.join(EINSTELLUNGEN.basis(),
                                "anbieter.json")
            with open(pfad, "r", encoding="utf-8") as datei:
                liste = json.load(datei)
            eintraege = [
                (str(e.get("name") or "").strip(),
                 str(e.get("modell") or "").strip(),
                 str(e.get("schluessel") or "").strip())
                for e in liste]
            eintraege = [e for e in eintraege if e[0]]
            if eintraege:
                return eintraege
        except Exception:
            pass
        return [(name, "", "") for name in RUECKFALL]

    def _anzeige(self, name, modell):
        return "%s (%s)" % (name, modell) if modell else name

    def _fuelle_anbieter_felder(self, aktueller_fuehrer,
                                aktueller_ausweich):
        """Baut beide Auswahlfelder neu: nur Anbieter mit
        hinterlegtem Schlüssel, dazu immer die beiden gerade
        gewählten - sonst ändert das bloße Öffnen der Einstellungen
        stillschweigend die Auswahl."""
        self._anzeige_zu_name = {}
        optionen = []
        for name, modell, schluesselname in self._anbieter_eintraege():
            hat_schluessel = bool(self.stand.get(schluesselname))
            if (not hat_schluessel
                    and name not in (aktueller_fuehrer, aktueller_ausweich)):
                continue
            anzeige = self._anzeige(name, modell)
            self._anzeige_zu_name[anzeige] = name
            optionen.append(anzeige)

        for feld, aktuell in ((self.feld_denker, aktueller_fuehrer),
                              (self.feld_ausweich, aktueller_ausweich)):
            feld.clear()
            feld.addItems(optionen)
            self._waehlen(feld, aktuell)

    def _vorhanden(self):
        """Welche Schluessel hinterlegt sind. Nie ihr Inhalt."""
        try:
            werte = EINSTELLUNGEN.lade_env() or {}
        except Exception:
            werte = {}
        ergebnis = {}
        for name, _, _ in SCHLUESSELFELDER:
            wert = werte.get(name)
            ergebnis[name] = bool(
                isinstance(wert, str) and wert.strip())
        try:
            if not ergebnis.get("OPENROUTER_API_KEY"):
                ergebnis["OPENROUTER_API_KEY"] = (
                    OPENROUTER.hat_schluessel())
        except Exception:
            pass
        return ergebnis

    # ------------------------------------------------ Laden

    def laden(self):
        daten = EINSTELLUNGEN.lade_einstellungen()
        denker = daten.get("denker") or {}

        self.stand = self._vorhanden()
        self._fuelle_anbieter_felder(
            str(denker.get("anbieter") or "DeepSeek"),
            str(denker.get("ausweich") or "Claude Haiku"))

        for name, feld in self.felder.items():
            feld.clear()
            hinterlegt = self.stand.get(name)
            if name == "OPENROUTER_API_KEY":
                feld.setPlaceholderText(
                    "Schl\u00fcssel vorhanden" if hinterlegt
                    else "Kein Schl\u00fcssel")
                feld.setAccessibleDescription(
                    "%s. %s Ein neuer Schl\u00fcssel ersetzt den "
                    "alten, leer lassen \u00e4ndert nichts."
                    % ("Schl\u00fcssel vorhanden" if hinterlegt
                       else "Kein Schl\u00fcssel", HILFE_OPENROUTER))
                continue
            feld.setPlaceholderText(
                "hinterlegt, neuer ersetzt ihn" if hinterlegt
                else "nicht hinterlegt")
            feld.setAccessibleDescription(
                "Zurzeit %s. Ein neuer Schl\u00fcssel ersetzt "
                "den alten, leer lassen \u00e4ndert nichts."
                % ("hinterlegt" if hinterlegt
                   else "nicht hinterlegt"))

    def _waehlen(self, feld, name):
        """Stellt das Feld auf den Anbieter mit diesem echten Namen.
        Steht er nicht in der Liste - kein Schlüssel, aber gerade
        gewählt -, wird er als schlichter Name ergänzt, statt die
        Auswahl stillschweigend zu ändern."""
        anzeige = next((a for a, n in self._anzeige_zu_name.items()
                        if n == name), None)
        if anzeige is None:
            anzeige = name
            self._anzeige_zu_name[anzeige] = name
            feld.addItem(anzeige)
        stelle = feld.findText(anzeige)
        if stelle < 0:
            feld.addItem(anzeige)
            stelle = feld.count() - 1
        feld.setCurrentIndex(stelle)

    # ------------------------------------------------ Seite

    def _oeffnen(self, adresse, wort):
        self.sagen.emit("Ich öffne die Schlüsselseite von %s "
                        "im Browser." % wort)
        try:
            QDesktopServices.openUrl(QUrl(adresse))
        except Exception as fehler:
            self.sagen.emit("Der Browser lässt sich nicht "
                            "öffnen: %s" % fehler)

    # ------------------------------------------------ Verbinden

    def verbinden(self, *_):
        """Knopf und Sprachbefehl: OpenRouter per OAuth verbinden."""
        if self._anmeldung is not None:
            self.sagen.emit("Die Anmeldung bei OpenRouter l\u00e4uft "
                            "schon. Tippe im Browser auf Zustimmen.")
            return
        try:
            anmeldung = ANMELDUNG.Anmeldung(self._anmeldung_fertig.emit)
            adresse = anmeldung.start()
        except Exception as fehler:
            LOG.warning("Anmeldung starten: %s", type(fehler).__name__)
            self.sagen.emit("Die Anmeldung bei OpenRouter lie\u00df sich "
                            "nicht starten.")
            return
        self._anmeldung = anmeldung
        self.sagen.emit(ANMELDUNG.ANSAGE_START)
        try:
            if not QDesktopServices.openUrl(QUrl(adresse)):
                import webbrowser
                webbrowser.open(adresse)
        except Exception as fehler:
            LOG.warning("Browser: %s", type(fehler).__name__)
            self.sagen.emit("Der Browser lie\u00df sich nicht \u00f6ffnen.")
            anmeldung.abbrechen()

    def _anmeldung_beendet(self, ok, satz, leer):
        self._anmeldung = None
        if ok:
            self.laden()
        self.knopf_aufladen.setVisible(bool(leer))
        self.sagen.emit(satz)

    # ------------------------------------------------ Entfernen

    def _fragen(self, name, wort, reihe):
        self._frage_weg()

        if not self.stand.get(name):
            self.sagen.emit("Für %s ist kein Schlüssel "
                            "hinterlegt." % wort)
            return

        self.sagen.emit(
            "Den Schlüssel für %s wirklich entfernen? Danach "
            "antwortet dieser Anbieter nicht mehr." % wort)

        frage = QWidget(self._traeger)
        frage.setObjectName("zeile")
        legen = QHBoxLayout(frage)
        legen.setContentsMargins(0, 0, 0, int(8 * self.faktor))
        legen.setSpacing(12)

        text = QLabel("Schl\u00fcssel %s entfernen?" % wort, frage)
        text.setWordWrap(True)
        text.setFocusPolicy(Qt.NoFocus)
        legen.addWidget(text, 1)

        nein = FELD.Knopf("Nein", "abbrechen", frage)
        nein.skalieren(self.faktor)
        nein.beschriften("L\u00e4sst den Schl\u00fcssel stehen.")
        nein.clicked.connect(self._frage_weg)
        legen.addWidget(nein)

        ja = FELD.Knopf("Ja, entfernen", "entfernen", frage)
        ja.skalieren(self.faktor)
        ja.beschriften("Entfernt den Schl\u00fcssel.")
        ja.clicked.connect(
            lambda _=False, n=name, w=wort: self._entfernen(n, w))
        legen.addWidget(ja)

        stelle = self.inhalt.indexOf(reihe)
        self.inhalt.insertWidget(stelle + 1, frage)
        self._frage = frage
        nein.setFocus(Qt.OtherFocusReason)

    def _frage_weg(self):
        if self._frage is None:
            return
        frage = self._frage
        self._frage = None
        self.inhalt.removeWidget(frage)
        frage.setParent(None)
        frage.deleteLater()

    def _entfernen(self, name, wort):
        self._frage_weg()
        try:
            EINSTELLUNGEN.speichere_env({name: ""})
        except Exception as fehler:
            self.sagen.emit("Entfernen scheiterte: %s" % fehler)
            return
        self.laden()
        self.sagen.emit("Der Schlüssel für %s ist entfernt."
                        % wort)

    # ------------------------------------------------ Pruefen

    def _verbindung_pruefen(self):
        feld = self.felder.get("OPENROUTER_API_KEY")
        getippt = feld.text().strip() if feld is not None else ""
        self.sagen.emit("Ich prüfe die Verbindung zu OpenRouter.")
        threading.Thread(target=self._verbindung_lauf,
                         args=(getippt or None,), daemon=True).start()

    def _verbindung_lauf(self, key):
        try:
            _ok, satz = OPENROUTER.verbindung_pruefen(key)
        except Exception as fehler:
            LOG.warning("Verbindungspruefung: %s", type(fehler).__name__)
            satz = "Die Pruefung ist gescheitert."
        self.sagen.emit(satz)

    def _pruefen(self):
        self.stand = self._vorhanden()
        da = [wort for name, wort, _ in SCHLUESSELFELDER
              if self.stand.get(name)]
        fehlt = [wort for name, wort, _ in SCHLUESSELFELDER
                 if not self.stand.get(name)]

        teile = []
        if da:
            teile.append("Hinterlegt: %s." % ", ".join(da))
        if fehlt:
            teile.append("Es fehlt: %s." % ", ".join(fehlt))
        if not teile:
            teile.append("Es ist kein Schluessel hinterlegt.")
        self.sagen.emit(" ".join(teile))

    # ------------------------------------------------ Sichern

    def sichern(self):
        daten = EINSTELLUNGEN.lade_einstellungen()
        denker = dict(daten.get("denker") or {})

        fuehrer = self._anzeige_zu_name.get(
            self.feld_denker.currentText().strip(),
            self.feld_denker.currentText().strip())
        ausweich = self._anzeige_zu_name.get(
            self.feld_ausweich.currentText().strip(),
            self.feld_ausweich.currentText().strip())
        denker["anbieter"] = fuehrer
        denker["ausweich"] = ausweich
        daten["denker"] = denker
        EINSTELLUNGEN.speichere_einstellungen(daten)

        # Nur was eingetippt wurde. Ein leeres Feld loescht
        # nichts - dafuer gibt es Entfernen.
        neue = {}
        for name, feld in self.felder.items():
            wert = feld.text().strip()
            if wert:
                neue[name] = wert
        if neue:
            try:
                EINSTELLUNGEN.speichere_env(neue)
            except Exception as fehler:
                return ("Anbieter gespeichert, aber die "
                        "Schluessel nicht: %s" % fehler)

        self.laden()

        teile = ["Anbieter gespeichert."]
        if fuehrer == ausweich:
            teile.append("Achtung: Fuehrer und Ausweich sind "
                         "derselbe Anbieter. Faellt er aus, "
                         "gibt es keinen Ersatz.")
        else:
            teile.append("%s fuehrt, %s springt ein."
                         % (fuehrer, ausweich))
        if neue:
            teile.append("%d Schluessel neu eingetragen. Sie "
                         "gelten nach dem naechsten Neustart."
                         % len(neue))
        return " ".join(teile)
