"""Assistenz - der Bereich Kalender.

EIN HAUPTWEG, EIN NEBENWEG

Oben steht in einem Satz, was gerade gilt (angemeldet, nicht
angemeldet, abgelaufen, Verbindung fehlgeschlagen), mit Wort und
Farbe: Gruen nur fuer angemeldet, Rot nur fuer echte Fehler. Die
Pruefung laeuft im Hintergrund; bis sie fertig ist, steht dort "Ich
pruefe die Anmeldung."

Hauptweg: Mit Google anmelden (einmal im Browser zustimmen) oder
Abmelden. Damit liest und traegt die Assistenz Termine ein.

Nebenweg, ganz unten und als solcher beschriftet: Lesen ueber die
geheime Adresse aus den Google-Kalendereinstellungen (iCal). Ohne
Anmeldung, aber nur lesen. Ist man angemeldet, ist er grau; die
Adresse bleibt stehen und greift wieder, wenn die Erlaubnis
zurueckgenommen wird.

DIE ADRESSE IST EIN SCHLUESSEL

Wer sie hat, sieht alle Termine. Sie wird deshalb nie angezeigt,
nur ob eine hinterlegt ist - wie ein Kennwort. Ein leeres Feld
aendert nichts, zum Loeschen gibt es Entfernen.

DER ZUSTAND WIRD GESAGT, NICHT NUR GEZEIGT

Oben steht in einem Satz, was gerade gilt: nichts eingerichtet,
nur lesen, oder lesen und eintragen. Wer nicht nachsehen kann,
muss hoeren, warum ein Termin sich nicht anlegen laesst.
"""

import logging
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

import assi_einstellungen as EINSTELLUNGEN
import assi_einstellungsfeld as FELD
import assi_farben as FARBEN
import assi_kalender as KAL

_log = logging.getLogger("assistenz.feld_kalender")

WORT = "Kalender"
SCHLUESSEL = "e_kalender"

ERKLAERUNG = ("Hier meldest du die Assistenz bei deinem Google-Kalender "
              "an. Dann liest sie deine Termine und tr\u00e4gt neue ein.")

HINWEIS = ("Im Google-Kalender links auf die drei Punkte neben "
           "dem Kalender, dann Einstellungen und Freigabe. Ganz "
           "unten steht die geheime Adresse im iCal-Format.")

# Was oben im Statusbereich steht. Immer Wort und Farbe, nie nur Farbe.
STATUS_TEXTE = {
    "pruefe": "Ich pr\u00fcfe die Anmeldung.",
    "angemeldet": "Angemeldet. Termine lesen und eintragen funktioniert.",
    "nicht": ("Nicht angemeldet. Die Assistenz kennt deine Termine "
              "noch nicht."),
    "nicht_lesen": ("Nicht angemeldet. \u00dcber die geheime Adresse kann "
                    "die Assistenz Termine lesen, aber nicht eintragen."),
    "abgelaufen": "Die Anmeldung ist abgelaufen. Bitte neu anmelden.",
    "fehler": ("Verbindung fehlgeschlagen. Die Anmeldung konnte nicht "
               "gepr\u00fcft werden."),
}

HAUPT_ANMELDEN = ("Es \u00f6ffnet sich eine Google-Seite im Browser. "
                  "Dort stimmst du zu.")
HAUPT_ABMELDEN = ("Mit Abmelden nimmst du der Assistenz die Erlaubnis "
                  "wieder.")
NEBEN_SATZ = ("Mit der geheimen Adresse kann die Assistenz Termine nur "
              "lesen, nicht eintragen. Du brauchst sie nicht, wenn du "
              "angemeldet bist.")


# Die Zeile zum Webseitenkalender, je nach Ergebnis der Kalenderliste.
# Nur "fehler" und "scope" sind echte Fehler (rot); "nicht gefunden" ist
# keiner.
WEBSEITE_TEXTE = {
    "gefunden": ("Webseitenkalender: gefunden", "ok"),
    "nicht": ("Webseitenkalender: nicht gefunden", "ok"),
    "mehrere": ("Webseitenkalender: bitte unten einen auswählen", "ok"),
    "scope": ("Webseitenkalender: " + KAL.NEU_ANMELDEN_SATZ, "fehler"),
    "fehler": ("Webseitenkalender: gerade nicht erreichbar", "fehler"),
}
FAMILIE_TEXT = "Familienkalender: gefunden"


def _echter_pruefer():
    import assi_kalender as KALENDER
    return KALENDER.status()


class FeldKalender(FELD.Feld):
    """pruefer: Funktion ohne Argument, die den Zustand der Anmeldung als
    Woerterbuch (zustand, konto) liefert; sie laeuft im Hintergrund."""

    _status_da = Signal(int, object)
    _anmeldung_da = Signal(bool, str)

    def __init__(self, farbe, parent=None, pruefer=None):
        self._pruefer = pruefer
        self._lauf = 0
        self._zustand = "pruefe"
        self._nebenweg = []
        super().__init__(SCHLUESSEL, WORT, farbe, parent)
        self._status_da.connect(self._status_zeigen)
        self._anmeldung_da.connect(self._anmeldung_fertig)

        # 1. Was die Seite tut, in zwei Saetzen.
        self.erklaerung = QLabel(ERKLAERUNG, self._traeger)
        self.erklaerung.setFocusPolicy(Qt.NoFocus)
        self.erklaerung.setWordWrap(True)
        self.erklaerung.setObjectName("erklaerung")
        self.inhalt.addWidget(self.erklaerung)

        # 2. Der Zustand: gross, mit Wort und Farbe.
        self.stand = QLabel("", self._traeger)
        self.stand.setFocusPolicy(Qt.NoFocus)
        self.stand.setWordWrap(True)
        self.stand.setObjectName("stand")
        self.inhalt.addWidget(self.stand)

        self.konto_zeile = QLabel("", self._traeger)
        self.konto_zeile.setFocusPolicy(Qt.NoFocus)
        self.konto_zeile.setWordWrap(True)
        self.konto_zeile.setObjectName("konto")
        self.konto_zeile.setVisible(False)
        self.inhalt.addWidget(self.konto_zeile)

        # Eine kurze Zeile je Kalender (nur wenn angemeldet).
        self.zeile_familie = QLabel("", self._traeger)
        self.zeile_familie.setFocusPolicy(Qt.NoFocus)
        self.zeile_familie.setObjectName("kalenderzeile")
        self.zeile_familie.setVisible(False)
        self.inhalt.addWidget(self.zeile_familie)
        self.zeile_webseite = QLabel("", self._traeger)
        self.zeile_webseite.setFocusPolicy(Qt.NoFocus)
        self.zeile_webseite.setWordWrap(True)
        self.zeile_webseite.setObjectName("kalenderzeile")
        self.zeile_webseite.setVisible(False)
        self.inhalt.addWidget(self.zeile_webseite)

        # Gibt es mehrere Kalender mit Schreibrecht, waehlt der Benutzer.
        self.wahl_webseite = self.auswahl([])
        self.zeile_wahl = self.zeile(
            "Webseitenkalender wählen", self.wahl_webseite,
            "Die Kalender heißen oft gleich. Sie sind nummeriert.")
        self.knopf_wahl = self.knopf("Als Webseitenkalender nehmen",
                                     "speichern", anhaengen=True)
        self.knopf_wahl.beschriften(
            "Merkt sich den gewählten Kalender für Termine der Webseite.")
        self.knopf_wahl.clicked.connect(self._webseite_waehlen)
        self.zeile_wahl.setVisible(False)
        self.knopf_wahl.setVisible(False)

        # 3. Der Hauptweg: anmelden oder abmelden.
        self.abstand(1)
        self.ueberschrift("Anmeldung")
        self.haupt_satz = QLabel("", self._traeger)
        self.haupt_satz.setFocusPolicy(Qt.NoFocus)
        self.haupt_satz.setWordWrap(True)
        self.inhalt.addWidget(self.haupt_satz)

        self.knopf_anmelden = self.knopf("Mit Google anmelden", "anlegen",
                                         anhaengen=True)
        self.knopf_anmelden.beschriften(
            "\u00d6ffnet den Browser zur einmaligen Zustimmung.")
        self.knopf_anmelden.clicked.connect(self._anmelden)

        self.knopf_abmelden = self.knopf("Abmelden", "entfernen",
                                         anhaengen=True)
        self.knopf_abmelden.beschriften(
            "Nimmt die Erlaubnis zur\u00fcck. Danach gilt wieder "
            "die Adresse, falls eine hinterlegt ist.")
        self.knopf_abmelden.clicked.connect(self._abmelden)

        # Alarme fuer Termine: von selbst oder nicht.
        self.abstand(1)
        self.ueberschrift("Alarme für Termine")
        self.schalter_auto = self.kaestchen(
            "Alarme für Termine automatisch einrichten",
            EINSTELLUNGEN.auto_alarme_an(),
            "Die Assistenz richtet Alarme für alle Termine der nächsten "
            "14 Tage ein: 30 Minuten vorher und zum Termin. Ganztägige "
            "Termine bekommen keinen Alarm.")
        satz_auto = QLabel(
            "Wenn du das ausschaltest und speicherst, entfernt die "
            "Assistenz die automatischen Alarme. Alarme von Hand bleiben.",
            self._traeger)
        satz_auto.setFocusPolicy(Qt.NoFocus)
        satz_auto.setWordWrap(True)
        satz_auto.setObjectName("erklaerung")
        self.inhalt.addWidget(satz_auto)

        # 4. Der Nebenweg, klar abgesetzt und als Nebenweg benannt.
        self.abstand(2)
        self.trennlinie = QFrame(self._traeger)
        self.trennlinie.setObjectName("trennlinie")
        self.trennlinie.setFrameShape(QFrame.NoFrame)
        self.trennlinie.setFocusPolicy(Qt.NoFocus)
        self.inhalt.addWidget(self.trennlinie)
        self.abstand(1)

        kopf = self.ueberschrift("Einfacher, aber nur lesen")
        kopf.setObjectName("nebenweg_kopf")
        self._nebenweg.append(kopf)
        neben = QLabel(NEBEN_SATZ, self._traeger)
        neben.setFocusPolicy(Qt.NoFocus)
        neben.setWordWrap(True)
        neben.setObjectName("nebenweg")
        self.inhalt.addWidget(neben)
        self._nebenweg.append(neben)

        self.feld_ical = self.text_feld("", geheim=True)
        self.zeile("Geheime Kalenderadresse", self.feld_ical,
                   "Leer lassen \u00e4ndert nichts.")

        reihe = QWidget(self._traeger)
        legen = QHBoxLayout(reihe)
        legen.setContentsMargins(0, 0, 0, 0)
        legen.setSpacing(12)

        self.knopf_hinweis = self.knopf("Wo finde ich sie",
                                        "anzeigen")
        self.knopf_hinweis.beschriften(
            "Liest vor, wo die Adresse im Google-Kalender "
            "steht.")
        self.knopf_hinweis.clicked.connect(
            lambda: self.sagen.emit(HINWEIS))
        legen.addWidget(self.knopf_hinweis)

        self.knopf_weg = self.knopf("Entfernen", "entfernen")
        self.knopf_weg.beschriften(
            "L\u00f6scht die hinterlegte Adresse nach "
            "R\u00fcckfrage.")
        self.knopf_weg.clicked.connect(self._fragen)
        legen.addWidget(self.knopf_weg)

        legen.addStretch(1)
        self.inhalt.addWidget(reihe)

        self._frage = None
        self.laden()

    def setze_hilfe(self, text):
        """Der Satz der Kategorie entfaellt: Die Seite erklaert sich
        selbst (ERKLAERUNG)."""
        self.hilfe.setVisible(False)

    # ------------------------------------------------ Zustand

    def _satz(self):
        try:
            import assi_kalender as KALENDER
            angemeldet = KALENDER.freigegeben()
            adresse = bool(KALENDER.ical_adresse())
        except Exception as fehler:
            return "Der Kalender lässt sich nicht prüfen: %s" % fehler

        if angemeldet:
            return ("Angemeldet. Termine lassen sich lesen, "
                    "eintragen und absagen.")
        if adresse:
            return ("Eine Adresse ist hinterlegt. Termine "
                    "lassen sich lesen, aber nicht eintragen.")
        return ("Noch nichts eingerichtet. Der Kalender ist "
                "leer, bis eine Adresse eingetragen oder eine "
                "Anmeldung erfolgt ist.")

    def laden(self):
        try:
            import assi_kalender as KALENDER
            hinterlegt = bool(KALENDER.ical_adresse())
            vorhanden = KALENDER.freigegeben()
        except Exception:
            hinterlegt, vorhanden = False, False
        self._hinterlegt = hinterlegt

        if hasattr(self, "schalter_auto"):
            self.schalter_auto.setChecked(EINSTELLUNGEN.auto_alarme_an())
        self.feld_ical.clear()
        self.feld_ical.setPlaceholderText(
            "hinterlegt" if hinterlegt else "nicht hinterlegt")
        self.feld_ical.setAccessibleDescription(
            "Zurzeit %s. Leer lassen \u00e4ndert nichts."
            % ("hinterlegt" if hinterlegt else "nicht hinterlegt"))

        # Ein Knopf, der nichts bewirkt, wird ausgeblendet statt
        # gezeigt. Gesperrt sagt NVDA zwar an, aber leer ist
        # klarer.
        self.knopf_weg.setVisible(hinterlegt)

        # Bis die Pruefung fertig ist, gilt, was die lokale Datei sagt;
        # nichts geht verloren, nichts wird falsch gezeigt.
        self._anzeigen("pruefe", "", vorhanden)
        self._pruefen_starten()

    def _kalender_zeilen(self, angemeldet, webseite, kandidaten):
        """Die Zeilen zu den beiden Kalendern und die Auswahl."""
        zeigen = bool(angemeldet) and webseite is not None
        self.zeile_familie.setVisible(zeigen)
        self.zeile_webseite.setVisible(zeigen)
        mehrere = zeigen and webseite == "mehrere"
        self.zeile_wahl.setVisible(mehrere)
        self.knopf_wahl.setVisible(mehrere)
        if not zeigen:
            return
        self.zeile_familie.setText(FAMILIE_TEXT)
        self.zeile_familie.setProperty("art", "ok")
        text, art = WEBSEITE_TEXTE.get(webseite, WEBSEITE_TEXTE["fehler"])
        self.zeile_webseite.setText(text)
        self.zeile_webseite.setProperty("art", art)
        for zeile in (self.zeile_familie, self.zeile_webseite):
            zeile.setAccessibleName(zeile.text())
            self._neu_stilen(zeile)
        if mehrere:
            self.wahl_webseite.clear()
            for nummer, (kennung, name) in enumerate(kandidaten, 1):
                self.wahl_webseite.addItem(
                    "Kalender %d: %s" % (nummer, name) if name
                    else "Kalender %d" % nummer, kennung)

    def _webseite_waehlen(self):
        kennung = self.wahl_webseite.currentData()
        if not kennung:
            return
        if KAL.webseite_auswaehlen(kennung):
            self.sagen.emit("Der Webseitenkalender ist gemerkt.")
        else:
            self.sagen.emit("Das Merken hat nicht geklappt.")
        self.laden()

    def _anzeigen(self, zustand, konto, angemeldet, webseite=None,
                  kandidaten=()):
        """Setzt Statusbereich, Knoepfe und den Nebenweg."""
        self._kalender_zeilen(angemeldet and zustand == "angemeldet",
                              webseite, kandidaten)
        self._zustand = zustand
        schluessel = zustand
        if zustand == "nicht" and getattr(self, "_hinterlegt", False):
            schluessel = "nicht_lesen"
        satz = STATUS_TEXTE.get(schluessel, STATUS_TEXTE["fehler"])
        self.stand.setText(satz)
        self.stand.setAccessibleName(satz)
        self.status.meldung(satz)
        self.stand.setProperty("zustand", zustand)
        self._neu_stilen(self.stand)

        konto = (konto or "").strip()
        self.konto_zeile.setVisible(bool(konto) and zustand == "angemeldet")
        self.konto_zeile.setText("Konto: %s" % konto if konto else "")
        self.konto_zeile.setAccessibleName(self.konto_zeile.text())

        self.knopf_anmelden.setVisible(not angemeldet)
        self.knopf_abmelden.setVisible(bool(angemeldet))
        self.haupt_satz.setText(HAUPT_ABMELDEN if angemeldet
                                else HAUPT_ANMELDEN)

        gedaempft = "true" if zustand == "angemeldet" else "false"
        for stueck in self._nebenweg:
            stueck.setProperty("gedaempft", gedaempft)
            self._neu_stilen(stueck)

    @staticmethod
    def _neu_stilen(stueck):
        stil = stueck.style()
        stil.unpolish(stueck)
        stil.polish(stueck)
        stueck.update()

    # ------------------------------------------------ Pruefung

    def _pruefen_starten(self):
        """Fragt den Zustand im Hintergrund ab (das Erneuern im Netz kann
        dauern); das Ergebnis kommt als Signal zurueck."""
        self._lauf += 1
        lauf = self._lauf
        pruefer = self._pruefer or _echter_pruefer

        def arbeit():
            try:
                ergebnis = pruefer()
            except Exception as fehler:
                _log.warning("Kalender-Pr\u00fcfung: %s",
                             type(fehler).__name__)
                ergebnis = {"zustand": "fehler", "konto": ""}
            try:
                self._status_da.emit(lauf, ergebnis)
            except RuntimeError:        # die Seite ist schon weg
                pass

        threading.Thread(target=arbeit, daemon=True).start()

    def _status_zeigen(self, lauf, ergebnis):
        if lauf != self._lauf:          # ein neuerer Lauf ist unterwegs
            return
        zustand = (ergebnis or {}).get("zustand")
        if zustand not in STATUS_TEXTE:
            zustand = "fehler"
        angemeldet = zustand == "angemeldet"
        self._anzeigen(zustand, (ergebnis or {}).get("konto", ""),
                       angemeldet, (ergebnis or {}).get("webseite"),
                       (ergebnis or {}).get("kandidaten") or ())

    # ------------------------------------------------ Anmelden

    def _anmelden(self):
        """Der Browser wartet auf die Zustimmung: nie im Hauptfaden."""
        self.sagen.emit("Der Browser geht auf. Wähle dein "
                        "Google-Konto und erlaube den Zugriff.")
        self.knopf_anmelden.setEnabled(False)
        threading.Thread(target=self._anmelden_arbeit,
                         daemon=True).start()

    def _anmelden_arbeit(self):
        try:
            import assi_kalender as KALENDER
            geklappt, meldung = KALENDER.anmelden()
        except Exception as fehler:
            _log.warning("Kalender-Anmeldung: %s", type(fehler).__name__)
            geklappt, meldung = False, "Die Anmeldung scheiterte."
        try:
            self._anmeldung_da.emit(bool(geklappt), str(meldung))
        except RuntimeError:
            pass

    def _anmeldung_fertig(self, geklappt, meldung):
        self.knopf_anmelden.setEnabled(True)
        self.sagen.emit(meldung)
        self.laden()

    def _abmelden(self):
        try:
            import os

            import assi_kalender as KALENDER
            if os.path.exists(KALENDER.FREIGABE):
                os.remove(KALENDER.FREIGABE)
            KALENDER._DIENST = None
            KALENDER.kalender_vergessen()
        except Exception as fehler:
            self.sagen.emit("Abmelden scheiterte: %s" % fehler)
            return
        self.laden()
        self.sagen.emit("Abgemeldet. %s" % self._satz())

    # ------------------------------------------------ Entfernen

    def _fragen(self):
        self._frage_weg()
        self.sagen.emit("Die Kalenderadresse wirklich entfernen? "
                        "Danach kommen keine Termine mehr.")

        frage = QWidget(self._traeger)
        frage.setObjectName("zeile")
        legen = QHBoxLayout(frage)
        legen.setContentsMargins(0, 0, 0, int(8 * self.faktor))
        legen.setSpacing(12)

        wort = QLabel("Adresse entfernen?", frage)
        wort.setFocusPolicy(Qt.NoFocus)
        legen.addWidget(wort, 1)

        nein = FELD.Knopf("Nein", "abbrechen", frage)
        nein.skalieren(self.faktor)
        nein.beschriften("L\u00e4sst die Adresse stehen.")
        nein.clicked.connect(self._frage_weg)
        legen.addWidget(nein)

        ja = FELD.Knopf("Ja, entfernen", "entfernen", frage)
        ja.skalieren(self.faktor)
        ja.beschriften("Entfernt die Adresse.")
        ja.clicked.connect(self._entfernen)
        legen.addWidget(ja)

        self.inhalt.addWidget(frage)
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

    def _entfernen(self):
        self._frage_weg()
        daten = EINSTELLUNGEN.lade_einstellungen()
        kalender = dict(daten.get("kalender") or {})
        kalender["ical"] = ""
        daten["kalender"] = kalender
        EINSTELLUNGEN.speichere_einstellungen(daten)
        self.laden()
        self.sagen.emit("Die Kalenderadresse ist entfernt. %s"
                        % self._satz())

    # ------------------------------------------------ Sichern

    def sichern(self):
        """Speichert den Schalter fuer die automatischen Alarme und die
        Adresse; gesprochen wird beides, nie Stille."""
        alarm = self._auto_sichern()
        adresse = self._adresse_sichern()
        return ("%s %s" % (alarm, adresse)).strip() if alarm else adresse

    def _auto_sichern(self):
        """Der Satz zum Schalter, nur wenn er sich geaendert hat."""
        an = self.schalter_auto.isChecked()
        try:
            vorher = EINSTELLUNGEN.auto_alarme_an()
            if an == vorher:
                return ""
            EINSTELLUNGEN.setze_auto_alarme(an)
            if an:
                return ("Automatische Alarme für Termine sind an. Ich "
                        "gleiche gleich mit dem Kalender ab.")
            import assi_alarme as ALARME
            n = ALARME.auto_entfernen()
            if n:
                return ("Automatische Alarme für Termine sind aus. Ich "
                        "habe %d automatische Alarme entfernt." % n)
            return ("Automatische Alarme für Termine sind aus. Es gab "
                    "keine automatischen Alarme zu entfernen.")
        except Exception as fehler:
            _log.warning("Auto-Alarme speichern: %s", type(fehler).__name__)
            return ("Der Schalter für die automatischen Alarme hat nicht "
                    "geklappt.")

    def _adresse_sichern(self):
        neu = self.feld_ical.text().strip()
        if neu:
            if not neu.lower().startswith(("http://", "https://",
                                           "webcal://")):
                return ("Das sieht nicht nach einer "
                        "Kalenderadresse aus. Sie beginnt mit "
                        "https.")
            # webcal ist dieselbe Adresse mit anderem Vorsatz.
            if neu.lower().startswith("webcal://"):
                neu = "https://" + neu[9:]
            daten = EINSTELLUNGEN.lade_einstellungen()
            kalender = dict(daten.get("kalender") or {})
            kalender["ical"] = neu
            daten["kalender"] = kalender
            EINSTELLUNGEN.speichere_einstellungen(daten)

        self.laden()

        if not neu:
            return "Kalender gespeichert. %s" % self._satz()

        # Sofort proben. Eine Adresse, die nicht antwortet, soll
        # jetzt auffallen und nicht erst beim naechsten Blick in
        # den Kalender.
        try:
            import assi_kalender as KALENDER
            liste, fehler = KALENDER.termine(tage=14)
        except Exception as fehler:
            return ("Die Adresse ist gespeichert, aber die Probe "
                    "scheiterte: %s" % fehler)
        if fehler:
            return ("Die Adresse ist gespeichert, der Kalender "
                    "antwortet aber nicht: %s" % fehler)
        return ("Kalender gespeichert. In den nächsten "
                "vierzehn Tagen stehen %d Termine." % len(liste))

    # ------------------------------------------------ Groesse

    def _stil(self):
        """Das Stylesheet des Feldes plus die Farben dieser Seite: Gruen
        und Rot gibt es nur im Statusbereich (Rot nur fuer echte Fehler),
        Titel und Zwischenueberschriften stehen in der Textfarbe."""
        f = self.faktor
        farben = FELD.sch()
        gruen = FARBEN.rollenfarbe("speichern")
        rot = FARBEN.loeschfarbe("loeschen")
        kopf_px = FELD.MASS.px(FELD.UEBERSCHRIFT_PX, f)
        balken = FELD.MASS.px(6, f)
        innen = FELD.MASS.px(10, f)
        werte = {"text": farben["text"], "leise": farben["text_leise"],
                 "rand": farben["rand"], "trenner": farben["trenner"],
                 "gruen": gruen, "rot": rot, "kopf": kopf_px,
                 "balken": balken, "innen": innen,
                 "linie": max(1, int(round(farben["linie"] * f)))}
        return super()._stil() + (
            "QLabel#titel, QLabel#zwischen { color: %(text)s; }"
            "QFrame#goldlinie { background: %(rand)s; }"
            "QLabel#stand { color: %(text)s; font-size: %(kopf)dpx;"
            " font-weight: bold; padding: %(innen)dpx;"
            " border-left: %(balken)dpx solid %(rand)s; }"
            "QLabel#stand[zustand=\"angemeldet\"] { color: %(gruen)s;"
            " border-left-color: %(gruen)s; }"
            "QLabel#stand[zustand=\"abgelaufen\"],"
            " QLabel#stand[zustand=\"fehler\"] { color: %(rot)s;"
            " border-left-color: %(rot)s; }"
            "QLabel#kalenderzeile { color: %(text)s; }"
            "QLabel#kalenderzeile[art=\"fehler\"] { color: %(rot)s;"
            " font-weight: bold; }"
            "QLabel#nebenweg, QLabel#nebenweg_kopf { color: %(text)s; }"
            "QLabel#nebenweg_kopf { font-size: %(kopf)dpx;"
            " font-weight: bold; }"
            "QLabel#nebenweg[gedaempft=\"true\"],"
            " QLabel#nebenweg_kopf[gedaempft=\"true\"]"
            " { color: %(leise)s; }"
            "QFrame#trennlinie { background: %(trenner)s; border: none;"
            " min-height: %(linie)dpx; max-height: %(linie)dpx; }"
            % werte)
