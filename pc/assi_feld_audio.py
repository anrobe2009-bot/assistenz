"""Assistenz - der Bereich Audio.

WAS HIER STEHT

Welches Mikrofon zuhoert, welches Geraet spricht, wie laut, und ob
das gewaehlte Mikrofon ueberhaupt angeschlossen ist. Anlass: Im Log
stand bei jedem Start "Kein Mikrofon mit dem Namensteil USB Audio
Device gefunden", ohne dass der Benutzer das sehen oder aendern konnte.

WARUM EINE EIGENE ZUSAMMENFASSUNG DER GERAETE

Windows liefert dasselbe Mikrofon mehrfach - einmal je Schnittstelle
(MME, DirectSound, WASAPI, WDM-KS). Eine ungefilterte Liste zeigt
der Benutzer dieselbe Sennheiser vier Mal und dazwischen Geisterguerte wie
Stereomix oder ein Bluetooth-Freisprechgeraet mit 8000 Hz, mit dem
weder das Weckwort noch die Spracherkennung etwas anfangen koennen.
Zusammengefasst wird ueber den Kernnamen ohne das "Mikrofon (...)"
oder "Lautsprecher (...)" drumherum.

GESPEICHERT WIRD WIE BISHER

Die Mikrofonwahl bleibt ein Namensteil in der .env-Datei (Schluessel
MIKROFON), damit eine schon bestehende Einstellung weiter gilt und
assi_ohr.mikrofon_suchen() sie unveraendert findet.

DAS AUSGABEGERAET IST NUR GESPEICHERT

Die eigentliche Wiedergabe laeuft ueber Windows Multimedia (MCI, in
assi_ton.py) und richtet sich nach dem Windows-Standardgeraet. Eine
Auswahl hier aendert daran nichts - ehrlich gesagt, statt eine
Weiterleitung vorzutaeuschen, die es nicht gibt.

DER MIKROFONTEST LAEUFT WEIT WEG VON HIER

Dieses Feld nimmt selbst nichts auf. Es meldet nur den Wunsch nach
oben (mikrofon_test_angefordert) - der Assistent haelt den
Weckwort-Faden an, nimmt auf und laesst das Weckwortmodell nur zum
Messen mitlaufen (assi_ohr.MikrofonTest), und schickt das Ergebnis
hierher zurueck."""

import re
import sys

import sounddevice as sd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel

import assi_einstellungen as EINSTELLUNGEN
import assi_einstellungsfeld as FELD

WORT = "Audio"
SCHLUESSEL = "e_audio"

_LINUX = sys.platform.startswith("linux")

# Der Eintrag, der "kein bestimmtes Geraet" heisst. Der Name bleibt
# WINDOWS_STANDARD, damit nichts anderes umbenannt werden muss.
WINDOWS_STANDARD = "System-Standard" if _LINUX else "Windows-Standard"

LAUTSTAERKEN = [50, 70, 85, 100]

# Woerter, die ein Geraet als Geisterguerte ausweisen: nichts, was
# der Benutzer als Mikrofon oder Lautsprecher benutzen koennte.
_GEISTER_STICHWORTE = (
    "stereomix", "stereo mix", "midi", "wave mapper", "mapper",
    "freisprech", "hands-free", "hfp", "kommunikationsgeraet",
    "kommunikationsgerät", "primary sound", "primärer soundtreiber",
    "primärer soundaufnahmetreiber", "soundtreiber",
    "soundaufnahmetreiber",
)

# Nur unter Linux: virtuelle Eintraege des Tonservers.
_GEISTER_LINUX = (
    "pipewire", "pulse", "default", "sysdefault", "hdmi", "dmix",
    "dsnoop", "surround", "front:", "iec958", "spdif",
)

# "Mikrofon (X)" oder "Lautsprecher (X)" -> X. MME schneidet lange
# Namen ab; der laengste gefundene Name gilt deshalb als der echte.
_WRAPPER = re.compile(r"^[^(]*\((.+)\)\s*$")


def _kernname(roh):
    roh = (roh or "").strip()
    treffer = _WRAPPER.match(roh)
    return treffer.group(1).strip() if treffer else roh


def _ist_geisterwort(name):
    klein = (name or "").strip().lower()
    if not klein:
        return True
    woerter = _GEISTER_STICHWORTE + (_GEISTER_LINUX if _LINUX else ())
    return any(wort in klein for wort in woerter)


def _geraeteliste(angabenliste, kanalfeld):
    """Eine Zeile je echtem Geraet, ohne Schnittstellenname und ohne
    Geisterguerte. angabenliste kommt entweder von sd.query_devices()
    oder - in Tests - von einer Attrappe in derselben Form."""
    gefunden = {}
    reihenfolge = []
    for angaben in angabenliste:
        if (angaben.get(kanalfeld) or 0) <= 0:
            continue
        name = str(angaben.get("name") or "").strip()
        if _ist_geisterwort(name):
            continue
        if _LINUX and "(hw:" in name:
            # Direkte ALSA-Geraete lassen sich unter PipeWire nicht
            # oeffnen; gewaehlt wird in den Systemeinstellungen.
            continue
        kern = _kernname(name)
        schluessel = kern.lower()
        bisher = gefunden.get(schluessel)
        if bisher is None:
            reihenfolge.append(schluessel)
            gefunden[schluessel] = kern
        elif len(kern) > len(bisher):
            # MME kappt lange Namen - der laengere, vollstaendigere
            # Name einer anderen Schnittstelle gilt als der echte.
            gefunden[schluessel] = kern
    return [gefunden[s] for s in reihenfolge]


def eingabegeraete():
    """Die Mikrofone, ein Eintrag je Geraet. Leer, wenn die Abfrage
    scheitert - dann bleibt nur Windows-Standard waehlbar."""
    try:
        return _geraeteliste(sd.query_devices(), "max_input_channels")
    except Exception:
        return []


def ausgabegeraete():
    """Die Ausgabegeraete, ein Eintrag je Geraet."""
    try:
        return _geraeteliste(sd.query_devices(), "max_output_channels")
    except Exception:
        return []


def _tatsaechliches_mikrofon():
    """Das Geraet, das gerade wirklich benutzt wird - ob eine Wahl
    gespeichert ist oder Windows waehlt."""
    try:
        import assi_ohr as OHR
        nummer = OHR._geraet()
        if nummer is not None:
            angaben = sd.query_devices(nummer)
        else:
            angaben = sd.query_devices(kind="input")
        return _kernname(str(angaben.get("name") or "")) or "unbekannt"
    except Exception:
        return "unbekannt"


def mikrofon_fehlt_meldung():
    """Satz, wenn das in der .env gespeicherte Mikrofon gerade nicht
    angeschlossen ist - oder None, wenn alles passt oder nichts
    gespeichert ist (dann waehlt Windows selbst)."""
    # PATCH-MARKE: mikrofonbereich-17-oktober
    # Das im Bereich Mikrofon gewaehlte Geraet: fehlt es, gilt der
    # Systemstandard, und das wird einmal gesagt.
    try:
        import assi_mikrofone as _M
        satz = _M.fehlt_meldung()
        if satz:
            return satz
    except Exception:
        pass
    if _LINUX:
        # Unter Linux gibt es sonst kein gespeichertes Mikrofon: Es
        # gilt das Standardmikrofon des Systems.
        return None
    try:
        import assi_ohr as OHR
        gespeichert = str((EINSTELLUNGEN.lade_env() or {})
                         .get("MIKROFON") or "").strip()
        if not gespeichert:
            return None
        if OHR.mikrofon_suchen(gespeichert) is not None:
            return None
        return ("Das gespeicherte Mikrofon %s ist nicht angeschlossen. "
                "Genutzt wird Mikrofon %s."
                % (gespeichert, _tatsaechliches_mikrofon()))
    except Exception:
        return None


def mikrofon_lage_pruefen():
    """Wie mikrofon_fehlt_meldung(), aber nur beim ersten Mal fuer
    diese Lage. Ein Merker in den Einstellungen haelt fest, was
    zuletzt gemeldet wurde - sonst saegt der Satz bei jedem
    Programmstart dasselbe, auch wenn der Benutzer ihn schon kennt."""
    meldung = mikrofon_fehlt_meldung()
    lage = meldung or ""
    daten = EINSTELLUNGEN.lade_einstellungen()
    audio = dict(daten.get("audio") or {})
    if audio.get("mikrofon_lage_gemeldet", "") == lage:
        return None
    audio["mikrofon_lage_gemeldet"] = lage
    daten["audio"] = audio
    EINSTELLUNGEN.speichere_einstellungen(daten)
    return meldung


# ---------------------------------------------------- Mikrofontest

PEGEL_STUMM = 0.0005
PEGEL_LEISE = 0.01
WECKWORT_SCHWELLE_TEST = 0.15


def _pegel_auswertung(pegel):
    if pegel <= PEGEL_STUMM:
        return ("Ich höre nichts. Das Mikrofon ist stumm, nicht "
                "angeschlossen oder falsch gewählt.")
    if pegel <= PEGEL_LEISE:
        return ("Ich höre dich nur sehr leise. Stell das Mikrofon "
                "lauter oder geh näher heran.")
    return "Ich höre dich gut."


def _weckwort_auswertung(hoechster_wert):
    if hoechster_wert < WECKWORT_SCHWELLE_TEST:
        return "Das Weckwort habe ich nicht erkannt."
    zahl = ("%.1f" % hoechster_wert).replace(".", ",")
    return "Das Weckwort habe ich erkannt, höchster Wert %s." % zahl


def mikrofontest_auswertung(pegel, hoechster_weckwert):
    """Zwei Saetze: erst der Pegel, dann das Weckwort. Dieselbe
    Auswertung traegt die gesprochene Antwort wie den Text im
    Bereich - eine Quelle fuer beides."""
    return "%s %s" % (_pegel_auswertung(pegel),
                      _weckwort_auswertung(hoechster_weckwert))


class FeldAudio(FELD.Feld):

    # Meldet den Wunsch nach oben - diese Datei nimmt selbst nichts
    # auf und spricht selbst nichts, siehe Modulkopf.
    mikrofon_test_angefordert = Signal()
    testsatz_angefordert = Signal()
    # PATCH-MARKE: mikrofonbereich-17-oktober
    bereich_oeffnen = Signal(str)

    def __init__(self, farbe, parent=None, eingebettet=False):
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        # PATCH-MARKE: stimme-und-ton-17-oktober
        # Eingebettet in "Stimme und Ton" gehoert das Mikrofon dem Bereich
        # Mikrofon (alle Geraete mit Pegel); der alte Auswahlkasten waere
        # eine zweite, unter Linux wirkungslose Wahl. Dann zeigt dieses
        # Feld nur Lautstaerke und Ausgabe.
        self._mit_mikrofon = not eingebettet
        self._eingebettet = bool(eingebettet)

        if self._mit_mikrofon:
            self.ueberschrift("Mikrofon")

            self._mikrofone = eingabegeraete()
            self.feld_mikrofon = self.auswahl(
                [WINDOWS_STANDARD] + self._mikrofone)
            self.zeile("Mikrofon", self.feld_mikrofon,
                       "Welches Gerät auf das Weckwort hört."
                       if not _LINUX else
                       "Gilt unter Linux nicht. Wähle dein Mikrofon im "
                       "Bereich Mikrofon.")

            # PATCH-MARKE: mikrofonbereich-17-oktober
            self.knopf_mikrofone = self.knopf(
                "Mikrofone und Pegel", "anzeigen", anhaengen=True)
            self.knopf_mikrofone.beschriften(
                "Öffnet den Bereich Mikrofon: alle Mikrofone mit Pegel, "
                "Mikrofon finden und Auswahl.")
            self.knopf_mikrofone.clicked.connect(
                lambda: self.bereich_oeffnen.emit("e_mikrofon"))

            self.status_mikrofon = QLabel("", self._traeger)
            self.status_mikrofon.setWordWrap(True)
            self.status_mikrofon.setObjectName("warnung")
            self.status_mikrofon.setFocusPolicy(Qt.NoFocus)
            self.inhalt.addWidget(self.status_mikrofon)

            self.abstand(1)
            self.knopf_test = self.knopf("Mikrofon testen", "anzeigen")
            self.knopf_test.setAccessibleDescription(
                "Spricht eine Anweisung, nimmt acht Sekunden auf und "
                "sagt, wie laut es ankommt und ob das Weckwort erkannt "
                "wurde.")
            self.knopf_test.clicked.connect(
                self.mikrofon_test_angefordert.emit)
            self.inhalt.addWidget(self.knopf_test)

            self.ergebnis_test = QLabel("", self._traeger)
            self.ergebnis_test.setWordWrap(True)
            self.ergebnis_test.setFocusPolicy(Qt.NoFocus)
            self.ergebnis_test.setAccessibleName("Ergebnis des Mikrofontests")
            self.inhalt.addWidget(self.ergebnis_test)


        if self._mit_mikrofon:
            self.abstand(2)
            self.ueberschrift("Ausgabe")

        self._ausgaben = ausgabegeraete()
        self.feld_ausgabe = self.auswahl(
            [WINDOWS_STANDARD] + self._ausgaben)
        self.zeile("Ausgabegerät", self.feld_ausgabe,
                   "Nur gespeichert, nicht mit der Wiedergabe "
                   "verdrahtet - die läuft über das "
                   "Windows-Standardgerät.")

        self.feld_lautstaerke = self.auswahl(
            ["%d Prozent" % wert for wert in LAUTSTAERKEN])
        self.zeile("Lautstärke", self.feld_lautstaerke,
                   "Wie laut die Sprachausgabe ist. Gilt sofort, "
                   "ohne Neustart.")

        self.abstand(1)
        self.knopf_testsatz = self.knopf("Testsatz sprechen", "anzeigen")
        self.knopf_testsatz.setAccessibleDescription(
            "Spricht den gespeicherten Probesatz mit der "
            "gespeicherten Lautstärke. Erst speichern, dann testen.")
        self.knopf_testsatz.clicked.connect(
            self.testsatz_angefordert.emit)
        self.inhalt.addWidget(self.knopf_testsatz)

        self.laden()

    # ------------------------------------------------ Laden

    def laden(self):
        daten = EINSTELLUNGEN.lade_einstellungen()
        audio = daten.get("audio") or {}

        if self._mit_mikrofon:
            gewuenscht = ""
            try:
                gewuenscht = str((EINSTELLUNGEN.lade_env() or {})
                                .get("MIKROFON") or "").strip()
            except Exception:
                pass
            self._mikrofon_alt = gewuenscht
            if gewuenscht:
                stelle = self.feld_mikrofon.findText(gewuenscht)
                if stelle < 0:
                    # Ein eingetragenes Geraet, das gerade nicht
                    # angeschlossen ist, bleibt trotzdem waehlbar -
                    # sonst loescht das blosse Oeffnen die Wahl.
                    self.feld_mikrofon.addItem(gewuenscht)
                    stelle = self.feld_mikrofon.count() - 1
                self.feld_mikrofon.setCurrentIndex(stelle)
            else:
                self.feld_mikrofon.setCurrentIndex(0)

            meldung = mikrofon_fehlt_meldung()
            self.status_mikrofon.setText(meldung or "")
            self.status_mikrofon.setVisible(bool(meldung))
            self.status_mikrofon.setAccessibleName(meldung or "")
            if meldung:
                self.status.meldung(meldung)

        ausgabe_alt = str(audio.get("ausgabegeraet") or "").strip()
        self._ausgabe_alt = ausgabe_alt
        if ausgabe_alt:
            stelle = self.feld_ausgabe.findText(ausgabe_alt)
            if stelle < 0:
                self.feld_ausgabe.addItem(ausgabe_alt)
                stelle = self.feld_ausgabe.count() - 1
            self.feld_ausgabe.setCurrentIndex(stelle)
        else:
            self.feld_ausgabe.setCurrentIndex(0)

        lautstaerke = EINSTELLUNGEN.stimme_lautstaerke()
        stelle = (LAUTSTAERKEN.index(lautstaerke)
                 if lautstaerke in LAUTSTAERKEN else len(LAUTSTAERKEN) - 1)
        self.feld_lautstaerke.setCurrentIndex(stelle)

        if self._mit_mikrofon:
            self.ergebnis_test.setText("")

    # ------------------------------------------------ Sichern

    def sichern(self):
        daten = EINSTELLUNGEN.lade_einstellungen()
        audio = dict(daten.get("audio") or {})

        mikrofon_neu = ""
        if self._mit_mikrofon:
            mikrofon = self.feld_mikrofon.currentText().strip()
            mikrofon_neu = ("" if mikrofon == WINDOWS_STANDARD
                            else mikrofon)
            try:
                EINSTELLUNGEN.speichere_env({"MIKROFON": mikrofon_neu})
            except Exception as fehler:
                return ("Das Mikrofon ließ sich nicht speichern: %s"
                        % fehler)

        ausgabe = self.feld_ausgabe.currentText().strip()
        audio["ausgabegeraet"] = (
            "" if ausgabe == WINDOWS_STANDARD else ausgabe)
        daten["audio"] = audio

        stimme = dict(daten.get("stimme") or {})
        stelle = self.feld_lautstaerke.currentIndex()
        stimme["lautstaerke"] = (LAUTSTAERKEN[stelle]
                                 if 0 <= stelle < len(LAUTSTAERKEN)
                                 else 100)
        daten["stimme"] = stimme

        EINSTELLUNGEN.speichere_einstellungen(daten)

        teile = ["Audio gespeichert."]
        teile.append("Lautstärke %d Prozent." % stimme["lautstaerke"])
        if self._mit_mikrofon:
            if mikrofon_neu != getattr(self, "_mikrofon_alt", ""):
                teile.append("Das Mikrofon gilt nach dem nächsten "
                             "Neustart.")

            meldung = mikrofon_fehlt_meldung()
            self.status_mikrofon.setText(meldung or "")
            self.status_mikrofon.setVisible(bool(meldung))
            if meldung:
                teile.append(meldung)
        return " ".join(teile)

    # ------------------------------------------------ Ergebnis des Tests

    def ergebnis_zeigen(self, text):
        """Vom Assistenten gerufen, sobald der Mikrofontest fertig
        ist - dieselbe Auswertung, die gerade gesprochen wurde,
        steht hier auch als Text."""
        if text:
            # Das Ergebnis steht auch im fokussierbaren Statusfeld.
            self.status.meldung(text)
        if self._mit_mikrofon:
            self.ergebnis_test.setText(text or "")
