"""Assistenz - der Bereich Stimme.

WAS HIER STEHT

Welche Stimme spricht, wie schnell, womit sie zur Probe spricht,
und ob eine Kachel beim Halten vorgelesen wird.

DAS TEMPO ALS STUFEN, NICHT ALS SCHIEBER

Ein Schieber ist mit der Maus schwer zu treffen und sagt einem
Screenreader nur eine Zahl. Fuenf benannte Stufen sagen, was sie
bedeuten - sehr langsam bis sehr schnell. Ein vorhandener
Zwischenwert bleibt erhalten und wird als eigene Stufe
angeboten, statt beim Oeffnen stillschweigend zu verspringen.

DIE PROBE SPRICHT DAS FELD NICHT SELBST

Es meldet nur, was gesprochen werden soll und womit. Der
Assistent entscheidet, ob gerade telefoniert wird und geschwiegen
werden muss - waehrend eines Gespraechs gehoert das Mikrofon dem
Telefon, und dann redet niemand dazwischen.

DIE STIMME GILT NACH DEM NEUSTART

Der Sprechdienst holt seine Stimme beim Start. Wer das nicht
sagt, waehlt eine neue Stimme, hoert die alte und haelt es fuer
einen Fehler - dasselbe Missverstaendnis gab es schon einmal,
als die Stimme fest im Quelltext stand.
"""

import assi_einstellungen as EINSTELLUNGEN
import assi_einstellungsfeld as FELD

from PySide6.QtCore import Signal

WORT = "Stimme"
SCHLUESSEL = "e_stimme"

# Whisper-Modelle: Wort fuer die Auswahl, dahinter kurz der
# Unterschied - ein blinder Nutzer kann die beiden Namen sonst
# nicht auseinanderhalten.
WHISPER_MODELLE = [
    ("small", "small - schneller"),
    ("base", "base - erkennt in der Messung etwas genauer"),
]

# PATCH-MARKE: google-erkennung-17-oktober
QUELLEN = [
    ("lokal", "auf dem Rechner"),
    ("google", "\u00fcber Google"),
    ("openrouter", "\u00fcber OpenRouter"),
]

FRAGE_GOOGLE = ("Dein gesprochener Satz geht dann zu Google. Das "
                "Weckwort bleibt auf dem Rechner. Einverstanden?")

# Die deutschen Stimmen von edge-tts. Die Beschreibung sagt, wie
# sie klingen - der technische Name allein sagt einem Ohr nichts.
STIMMEN = [
    ("de-DE-KatjaNeural", "Katja, weiblich, ruhig"),
    ("de-DE-ConradNeural", "Conrad, m\u00e4nnlich, sachlich"),
    ("de-DE-AmalaNeural", "Amala, weiblich, w\u00e4rmer"),
    ("de-DE-KillianNeural", "Killian, m\u00e4nnlich, j\u00fcnger"),
]

# Benannte Stufen statt einer freien Zahl.
TEMPI = [
    (-30, "sehr langsam"),
    (-15, "langsam"),
    (0, "normal"),
    (15, "schnell"),
    (30, "sehr schnell"),
]

VORGABE_SATZ = "So klingt meine Stimme."


class FeldStimme(FELD.Feld):

    # Was gesprochen werden soll und womit: Stimme, Tempo, Satz.
    probe = Signal(str, str, str)
    # Wartet auf ein gesprochenes Ja, siehe sichern.
    ja_nein_erwartet = Signal(object)

    def __init__(self, farbe, parent=None):
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self.feld_stimme = self.auswahl(
            ["%s - %s" % (beschreibung, name)
             for name, beschreibung in STIMMEN])
        self.zeile("Stimme", self.feld_stimme,
                   "Gilt nach dem naechsten Neustart.")

        self.feld_tempo = self.auswahl(
            [wort for _, wort in TEMPI])
        self.zeile("Sprechtempo", self.feld_tempo,
                   "Wie schnell gesprochen wird.")

        self.feld_satz = self.text_feld()
        self.zeile("Probesatz", self.feld_satz,
                   "Dieser Satz wird bei der H\u00f6rprobe "
                   "gesprochen.")

        self.abstand(1)
        self.knopf_probe = self.knopf("H\u00f6rprobe", "anzeigen")
        self.knopf_probe.setAccessibleDescription(
            "Spricht den Probesatz mit der hier gew\u00e4hlten "
            "Stimme, ohne zu speichern.")
        self.knopf_probe.clicked.connect(self._probe)
        self.inhalt.addWidget(self.knopf_probe)

        self.abstand(2)
        self.feld_vorlesen = self.kaestchen(
            "Kacheln beim Halten vorlesen", True,
            "Eine halbe Sekunde auf einer Kachel halten liest sie "
            "vor, ohne sie auszul\u00f6sen.")

        self.abstand(2)
        # PATCH-MARKE: stimme-und-ton-17-oktober
        # Merker fuer FeldStimmeTon: Dort werden Mikrofon und Lautstaerke
        # vor diese Ueberschrift eingefuegt.
        self.kopf_erkennung = self.ueberschrift("Spracherkennung")

        # PATCH-MARKE: audio-bereich-14-oktober
        # Die Mikrofonwahl ist in den eigenen Bereich Audio
        # umgezogen - dort zusammengefasst je Geraet, mit
        # Geisterguerte-Filter und einer Meldung, wenn das
        # gespeicherte Geraet fehlt. Zwei Mikrofon-Ausw\u00e4hler an
        # zwei Stellen h\u00e4tten sonst leicht auseinanderlaufen
        # k\u00f6nnen.
        self.feld_whisper = self.auswahl(
            [wort for _, wort in WHISPER_MODELLE])
        self.zeile("Erkennungsmodell", self.feld_whisper,
                   "Wie genau und wie schnell gesprochene S\u00e4tze "
                   "verstanden werden. Gilt nach dem n\u00e4chsten "
                   "Neustart.")

        # PATCH-MARKE: google-erkennung-17-oktober
        self.feld_quelle = self.auswahl(
            [wort for _, wort in QUELLEN])
        self.zeile("Spracherkennung", self.feld_quelle,
                   "Auf dem Rechner oder \u00fcber Google. Bei Google "
                   "geht nur der gesprochene Satz nach dem Weckwort "
                   "ins Netz, das Weckwort bleibt auf dem Rechner. "
                   "Braucht den Gemini-Schl\u00fcssel.")

        # PATCH-MARKE: gemini-schluessel-17-oktober
        # Der Schluessel wird nie angezeigt oder vorgelesen. Im Feld
        # steht nur, ob einer hinterlegt ist. Gespeichert wird nur,
        # was eingetippt wurde, und nur mit dem Knopf (oder Enter).
        self.feld_schluessel = self.text_feld("", geheim=True)
        self.zeile("Gemini-Schl\u00fcssel", self.feld_schluessel,
                   "Zugang f\u00fcr die Erkennung \u00fcber Google. "
                   "Wird nie vorgelesen. Leer lassen \u00e4ndert "
                   "nichts.")
        self.knopf_schluessel = self.knopf(
            "Schl\u00fcssel speichern", "anzeigen", anhaengen=True)
        self.knopf_schluessel.beschriften(
            "Speichert den eingegebenen Gemini-Schl\u00fcssel in "
            "der Konfigurationsdatei.")
        self.knopf_schluessel.clicked.connect(self._schluessel_speichern)
        self.feld_schluessel.returnPressed.connect(
            self._schluessel_speichern)
        self.knopf_schluessel_status = self.knopf(
            "Schl\u00fcssel pr\u00fcfen", "anzeigen", anhaengen=True)
        self.knopf_schluessel_status.beschriften(
            "Sagt nur, ob ein Gemini-Schl\u00fcssel gesetzt ist.")
        self.knopf_schluessel_status.clicked.connect(
            self._schluessel_sagen)

        self.laden()

    # ------------------------------------------------ Umrechnen

    def _stimme_gewaehlt(self):
        stelle = self.feld_stimme.currentIndex()
        if 0 <= stelle < len(STIMMEN):
            return STIMMEN[stelle][0]
        return STIMMEN[0][0]

    def _tempo_gewaehlt(self):
        stelle = self.feld_tempo.currentIndex()
        if 0 <= stelle < len(self._tempi):
            return self._tempi[stelle][0]
        return 0

    # ------------------------------------------------ Laden

    def laden(self):
        daten = EINSTELLUNGEN.lade_einstellungen()
        stimme = daten.get("stimme") or {}

        name = str(stimme.get("name")
                   or "de-DE-KatjaNeural").strip()
        stelle = 0
        for lauf, (kennung, _) in enumerate(STIMMEN):
            if kennung == name:
                stelle = lauf
                break
        else:
            # Eine Stimme, die nicht in der Liste steht, bleibt
            # waehlbar - sonst aendert das blosse Oeffnen der
            # Einstellungen stillschweigend die Stimme.
            self.feld_stimme.addItem(name)
            stelle = self.feld_stimme.count() - 1
        self.feld_stimme.setCurrentIndex(stelle)

        try:
            zahl = int(stimme.get("geschwindigkeit", 0))
        except Exception:
            zahl = 0
        zahl = max(-50, min(50, zahl))

        self._tempi = list(TEMPI)
        stelle = None
        for lauf, (wert, _) in enumerate(self._tempi):
            if wert == zahl:
                stelle = lauf
                break
        if stelle is None:
            self._tempi.append((zahl, "%+d Prozent" % zahl))
            self.feld_tempo.addItem("%+d Prozent" % zahl)
            stelle = len(self._tempi) - 1
        self.feld_tempo.setCurrentIndex(stelle)

        self.feld_satz.setText(
            str(stimme.get("testsatz") or VORGABE_SATZ))
        self.feld_vorlesen.setChecked(
            bool(daten.get("vorlesen", True)))

        self._schluessel_hinweis_setzen()
        quelle = EINSTELLUNGEN.spracherkennung_quelle()
        self.feld_quelle.setCurrentIndex(
            next((i for i, (k, _) in enumerate(QUELLEN)
                  if k == quelle), 0))

        whisper = EINSTELLUNGEN.whisper_modell()
        stelle = next((i for i, (kennung, _)
                       in enumerate(WHISPER_MODELLE)
                       if kennung == whisper), 0)
        self.feld_whisper.setCurrentIndex(stelle)

    # ------------------------------------------------ Probe

    def _probe(self):
        satz = self.feld_satz.text().strip() or VORGABE_SATZ
        self.probe.emit(self._stimme_gewaehlt(),
                        "%+d%%" % self._tempo_gewaehlt(), satz)

    # ------------------------------------------------ Sichern

    def sichern(self):
        daten = EINSTELLUNGEN.lade_einstellungen()
        stimme = dict(daten.get("stimme") or {})

        alt = str(stimme.get("name") or "")
        neu = self._stimme_gewaehlt()

        stimme["name"] = neu
        stimme["geschwindigkeit"] = self._tempo_gewaehlt()
        stimme["testsatz"] = (self.feld_satz.text().strip()
                              or VORGABE_SATZ)
        daten["stimme"] = stimme
        daten["vorlesen"] = bool(self.feld_vorlesen.isChecked())
        EINSTELLUNGEN.speichere_einstellungen(daten)

        teile = ["Stimme gespeichert."]
        stelle = self.feld_tempo.currentIndex()
        if 0 <= stelle < len(self._tempi):
            teile.append("Tempo %s." % self._tempi[stelle][1])
        if neu != alt:
            beschreibung = neu
            for kennung, wort in STIMMEN:
                if kennung == neu:
                    beschreibung = wort.split(",")[0]
                    break
            teile.append("%s spricht nach dem naechsten Neustart."
                         % beschreibung)
        teile.append("Vorlesen beim Halten ist %s."
                     % ("an" if self.feld_vorlesen.isChecked()
                        else "aus"))

        stelle = self.feld_whisper.currentIndex()
        whisper_alt = EINSTELLUNGEN.whisper_modell()
        whisper_neu = (WHISPER_MODELLE[stelle][0]
                      if 0 <= stelle < len(WHISPER_MODELLE)
                      else "small")
        EINSTELLUNGEN.setze_whisper_modell(whisper_neu)

        if whisper_neu != whisper_alt:
            teile.append("Das Erkennungsmodell gilt nach dem "
                         "naechsten Neustart.")
        teile.append(self._quelle_sichern())
        return " ".join(t for t in teile if t)

    # PATCH-MARKE: gemini-schluessel-17-oktober
    def _schluessel_hinweis_setzen(self):
        gesetzt = EINSTELLUNGEN.gemini_schluessel_gesetzt()
        self.feld_schluessel.setPlaceholderText(
            "gesetzt" if gesetzt else "nicht gesetzt")

    def _schluessel_speichern(self):
        wert = self.feld_schluessel.text().strip()
        if not wert:
            self.sagen.emit("Kein Schl\u00fcssel eingegeben.")
            return
        try:
            EINSTELLUNGEN.speichere_gemini_schluessel(wert)
        except Exception as fehler:
            # Nur die Art des Fehlers, nie den Wert.
            self.sagen.emit("Schl\u00fcssel nicht gespeichert: %s"
                            % type(fehler).__name__)
            return
        self.feld_schluessel.clear()
        self._schluessel_hinweis_setzen()
        self.sagen.emit("Schl\u00fcssel gespeichert.")

    def _schluessel_sagen(self):
        self.sagen.emit("Schl\u00fcssel ist gesetzt."
                        if EINSTELLUNGEN.gemini_schluessel_gesetzt()
                        else "Kein Schl\u00fcssel.")

    # PATCH-MARKE: google-erkennung-17-oktober
    def _quelle_sichern(self):
        """Lokal gilt sofort. Google erst nach einem klaren Ja, das
        Assistent und Sprache einholen; ohne Schluessel oder ohne Ja
        bleibt es lokal."""
        stelle = self.feld_quelle.currentIndex()
        neu = (QUELLEN[stelle][0] if 0 <= stelle < len(QUELLEN)
               else "lokal")
        alt = EINSTELLUNGEN.spracherkennung_quelle()
        if neu == "lokal":
            if alt != "lokal":
                EINSTELLUNGEN.setze_spracherkennung_quelle("lokal")
                return "Spracherkennung l\u00e4uft wieder auf dem Rechner."
            return ""
        if neu == "openrouter":
            # Seit 8.12.2026 der Hauptweg (Auftrag der Benutzer): ohne
            # Schluessel bleibt es beim bisherigen Wert.
            if alt == "openrouter":
                return ""
            import assi_openrouter as O
            if not O.hat_schluessel():
                self.feld_quelle.setCurrentIndex(next(
                    (i for i, (k, _) in enumerate(QUELLEN)
                     if k == alt), 0))
                return ("F\u00fcr OpenRouter fehlt der Zugang. Die "
                        "Spracherkennung bleibt, wie sie war.")
            EINSTELLUNGEN.setze_spracherkennung_quelle("openrouter")
            return "Ab jetzt erkennt OpenRouter deine S\u00e4tze."
        if alt == "google":
            return ""
        import assi_google_erkennung as G
        if not G.hat_schluessel():
            self.feld_quelle.setCurrentIndex(0)
            return ("F\u00fcr Google fehlt der Zugang. Die "
                    "Spracherkennung bleibt auf dem Rechner.")
        self.ja_nein_erwartet.emit(self._google_antwort)
        return FRAGE_GOOGLE

    def _google_antwort(self, ja):
        if ja:
            EINSTELLUNGEN.setze_spracherkennung_quelle("google")
            return "Gut, ab jetzt erkennt Google deine S\u00e4tze."
        self.feld_quelle.setCurrentIndex(0)
        return "Es bleibt auf dem Rechner."

    # ------------------------------------------------ Groesse

    def skalieren(self, faktor):
        # PATCH-MARKE: layout-regel-17-oktober
        # Keine feste Breite und Hoehe mehr fuer die Hoerprobe: Der
        # Knopf misst sich selbst aus Wort und Schrift (Knopf.
        # skalieren). Die feste Breite schnitt "Hoerprobe" ab.
        super().skalieren(faktor)
