"""Lisa - Stimme.

Katja von edge-tts.

Zwei Beschleuniger, beide gemessen:

- Streaming statt save. Die Messung ergab 0,94 Sekunden mit save und
  0,26 Sekunden mit stream fuer denselben Satz. Die Stuecke kommen
  einzeln an, das erste nach rund 0,2 Sekunden.
- Ein Zwischenspeicher auf der Platte. Was Lisa schon einmal gesagt
  hat, wird nie wieder erzeugt. Bestaetigungen wie "Alles klar" kommen
  dadurch ohne jede Wartezeit.

Mehrere Ausgaben koennen sich ueberlappen. gesprochen wird erst
gemeldet, wenn wirklich alles verklungen ist - sonst greift Lisa auf
das Mikrofon zu, waehrend sie noch selbst spricht.

Zwei Zusaetze fuer das Vorlesen von Nachrichten:

abbrechen() haelt sofort an, mitten im Satz. Ohne das laeuft ein
angefangener Artikel bis zum Ende, auch wenn der Benutzer laengst weiter
will.

gerade() gibt zurueck, was Lisa in diesem Moment sagt. Beim Vorlesen
ist das Mikrofon offen, damit der Benutzer dazwischenrufen kann - und was
dabei hereinkommt, ist meistens Lisas eigene Stimme aus dem
Lautsprecher. Nur wer weiss, was sie gerade sagt, kann das
aussortieren.
"""

import os
import re
import time
import asyncio
import shutil
import hashlib
import threading
import subprocess

from PySide6.QtCore import QObject, QThread, Signal

from assi_ohr import basis, log
from assi_ton import DIENST
import assi_plattform as PLATTFORM

# PATCH-MARKE stimme-aus-einstellungen
# Nicht mehr fest verdrahtet. Der Wert kommt aus
# einstellungen.json, wo ihn das Einstellungsfenster ablegt.
def _stimme_aus_einstellungen():
    try:
        import assi_einstellungen as _EINST
        return _EINST.stimme()
    except Exception:
        return "de-DE-KatjaNeural"


STIMME = _stimme_aus_einstellungen()

_UMLAUT_WOERTER = {
    "loeschen": "löschen",
    "aendern": "ändern",
    "bestaetigen": "bestätigen",
    "ueber": "über",
    "fuer": "für",
    "gruen": "grün",
    "strasse": "Straße",
}
_UMLAUT_MUSTER = re.compile(
    r"(?<!\w)(?:" +
    "|".join(re.escape(wort) for wort in _UMLAUT_WOERTER) +
    r")(?!\w)", re.IGNORECASE)


def fuer_aussprache(text):
    """Schreibt bekannte ASCII-Umlaute für gesprochenen Text aus.

    Nur die Wortliste, nur ganze Wörter; keine allgemeine Umwandlung
    von Suchschlüsseln, Dateinamen oder Bezeichnern."""
    def ersetzen(treffer):
        wort = treffer.group(0)
        ersatz = _UMLAUT_WOERTER[wort.lower()]
        if wort.isupper():
            return ersatz.upper()
        if wort[:1].isupper():
            return ersatz[:1].upper() + ersatz[1:]
        return ersatz

    return _UMLAUT_MUSTER.sub(ersetzen, text)

SPEICHER = os.path.join(basis(), "stimme_cache")
os.makedirs(SPEICHER, exist_ok=True)

# Hoechstens so lange darf eine einzelne Synthese dauern. Ohne Grenze
# haengt edge-tts bei einer Netzstoerung minutenlang, ein Satz nach
# dem anderen - genau das stand am 14.10.2026 ueber drei Minuten im
# Log, Fehler alle sieben bis zehn Sekunden.
ZEITLIMIT_SYNTHESE_SEK = 8.0

# PATCH-MARKE online-stimme-ausfallschutz
# Faellt edge-tts einmal aus, wird es fuer eine Weile gar nicht erst
# wieder versucht - sonst wiederholt sich derselbe Fehler bei jedem
# weiteren Satz der Antwort, jeder Versuch kostet das volle Zeitlimit,
# und die Ausgabe haengt insgesamt minutenlang statt einmal kurz auf
# die lokale Stimme umzuschalten.
ONLINE_SPERRE_SEK = 600.0
_online_sperre_bis = 0.0
_online_sperre_schloss = threading.Lock()


def _online_gesperrt():
    with _online_sperre_schloss:
        return time.time() < _online_sperre_bis


def _online_sperren():
    """Schaltet fuer die Dauer von ONLINE_SPERRE_SEK auf die lokale
    Stimme um. Meldet den Wechsel genau einmal, nicht bei jedem
    weiteren Satz, der sonst denselben Fehler wiederholen wuerde."""
    global _online_sperre_bis
    with _online_sperre_schloss:
        schon_gesperrt = time.time() < _online_sperre_bis
        _online_sperre_bis = time.time() + ONLINE_SPERRE_SEK
    if not schon_gesperrt:
        log("Online-Stimme nicht erreichbar, wechsle fuer %d Minuten "
            "auf die lokale Stimme." % int(ONLINE_SPERRE_SEK // 60),
            "warning")


def klang(hoehe, dauer_ms):
    """Kurzer Ton. Nur dort, wo ein Satz im Weg waere - beim Aufwachen
    und beim Beginn des Zuhoerens."""
    DIENST.beep(hoehe, dauer_ms)


def _lautstaerke_text():
    """Die eingestellte Lautstaerke als edge-tts-Text (zum Beispiel
    -30%). Fehlt die Einstellung oder laesst sie sich nicht lesen,
    gilt volle Lautstaerke."""
    try:
        import assi_einstellungen as _EINST
        return _EINST.stimme_lautstaerke_edge_tts()
    except Exception:
        return "+0%"


def _dateiname(text, stimme, lautstaerke="", motor=None):
    """PATCH-MARKE: audio-bereich-14-oktober

    Die Lautstaerke gehoert mit in den Schluessel. Ohne sie bliebe
    ein einmal zwischengespeicherter Satz fuer immer bei der
    Lautstaerke von damals - eine Aenderung haette dann bei jedem
    schon gesprochenen Satz keine Wirkung."""
    schluessel = hashlib.md5(
        (stimme + "|" + text + "|" + lautstaerke
         + (_motor_kennung() if motor is None else motor)).encode("utf-8")
    ).hexdigest()
    return os.path.join(SPEICHER, schluessel + ".mp3")


_espeak_gemeldet = False

# Umbau OpenRouter, 8.12.2026: Die Stimme kommt zuerst von OpenRouter
# (MAI-Voice, Harper). Faellt sie aus, spricht edge-tts (Katja), und
# fuer kurze Zeit wird OpenRouter gar nicht erst gefragt, damit nicht
# jeder Satz die Frist abwartet.
# Rueckfallsaetze: Wurde ein Satz fuer den OpenRouter-Namen angefragt,
# aber mit edge-tts erzeugt, steht die Datei unter dem edge-Namen
# (Zwischenspeicher-Schluessel = tatsaechlicher Sprecher). Hier steht,
# wohin der Abspieler greifen muss: {angefragter Pfad: tatsaechlicher}.
_UMLEITUNG = {}
_OR_SPERRE_SEK = 60.0
_or_gesperrt_bis = 0.0
_or_gemeldet = False


def _or_aktiv():
    """Soll OpenRouter jetzt die Stimme sein? Schluessel da,
    eingeschaltet, nicht gerade wegen Ausfall gesperrt."""
    if time.time() < _or_gesperrt_bis:
        return False
    try:
        import assi_openrouter as _O
        return _O.stimme_an()
    except Exception as e:
        log("OpenRouter-Stimme: %s" % type(e).__name__, "warning")
        return False


def _wiedergabe_umgebung():
    """Mit Echo-Senke, wenn die Echounterdrueckung aktiv ist."""
    try:
        import assi_echo
        return assi_echo.wiedergabe_umgebung()
    except Exception:
        return None


_ffmpeg_gemeldet = False


def _lautstaerke_anwenden(audio):
    """Die eingestellte Lautstaerke (unter 100 Prozent) auf die mp3
    von OpenRouter legen; edge-tts erledigt das selbst beim Erzeugen.
    Ohne ffmpeg bleibt die Datei unveraendert (steht im Log)."""
    try:
        import assi_einstellungen as _EINST
        pegel = _EINST.stimme_lautstaerke()
    except Exception:
        pegel = 100
    if pegel >= 100:
        return audio
    programm = shutil.which("ffmpeg")
    if not programm:
        global _ffmpeg_gemeldet
        if not _ffmpeg_gemeldet:
            _ffmpeg_gemeldet = True
            log("Die eingestellte Lautstaerke (%d %%) wirkt bei der "
                "OpenRouter-Stimme nicht: ffmpeg fehlt. Die Stimme "
                "spricht in voller Lautstaerke." % pegel, "warning")
        return audio
    try:
        lauf = subprocess.run(
            [programm, "-loglevel", "error", "-i", "pipe:0",
             "-filter:a", "volume=%.2f" % (pegel / 100.0),
             "-f", "mp3", "pipe:1"],
            input=audio, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=5)
        if lauf.returncode == 0 and len(lauf.stdout) > 200:
            return lauf.stdout
    except Exception as e:
        log("Lautstaerke anwenden: %s" % type(e).__name__, "warning")
    return audio


def _motor_kennung():
    """Gehoert in den Dateinamen der Zwischenspeicher-Datei: andere
    Stimme oder anderes Tempo heisst andere Datei. Bei edge-tts bleibt
    der Name wie vor dem Umbau."""
    if not _or_aktiv():
        return ""
    try:
        import assi_openrouter as _O
        modell, stimme = _O.stimmen_kennung()
        return "|or|%s|%s|%.2f" % (modell, stimme, _O.tempo())
    except Exception:
        return ""


def _espeak(text, sprecher=None):
    """Die lokale Stimme unter Linux: espeak-ng als Unterprozess.

    Wie bei SAPI wird in kurzen Schritten gewartet, damit ein Abbruch
    mitten im Satz wirkt. Dass die lokale Stimme einspringt, steht
    nur einmal im Log, nicht bei jedem Satz."""
    global _espeak_gemeldet
    programm = shutil.which("espeak-ng") or shutil.which("espeak")
    if not programm:
        if not _espeak_gemeldet:
            _espeak_gemeldet = True
            log("Lokale Stimme fehlt: espeak-ng ist nicht installiert.",
                "error")
        return False
    if not _espeak_gemeldet:
        _espeak_gemeldet = True
        log("Online-Stimme faellt aus, die lokale Stimme espeak-ng "
            "spricht (ab jetzt ohne weitere Meldung).", "warning")
    pegel = 100
    try:
        import assi_einstellungen as _EINST
        pegel = _EINST.stimme_lautstaerke()
    except Exception:
        pass
    try:
        # UTF-8 auf beiden Seiten der Prozessgrenze festlegen.
        prozess = subprocess.Popen(
            [programm, "-v", "de", "-b", "1", "-a", str(pegel),
             "-s", "160", "--", text.encode("utf-8")],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=_wiedergabe_umgebung())
    except OSError as e:
        log("espeak-ng startet nicht: %s" % type(e).__name__, "error")
        return False
    while prozess.poll() is None:
        if sprecher is not None and (sprecher._stopp
                                     or DIENST.abgebrochen()):
            prozess.terminate()
            return True
        time.sleep(0.05)
    return prozess.returncode == 0


def _sapi(text, sprecher=None):
    """Letzter Rueckfall, wenn edge-tts nicht erreichbar ist.

    Unter Linux uebernimmt espeak-ng diese Rolle.

    Spricht asynchron (SVSFlagsAsync) und wartet dann in kurzen
    Schritten, statt den Faden mit einem blockierenden Speak() zu
    belegen. Nur so kann ein Abbruch mitten im Satz wirken - sonst
    wuerde ein Ausfall der Online-Stimme ausgerechnet das
    Unterbrechen selbst verhindern."""
    if not PLATTFORM.laeuft_unter_windows():
        return _espeak(text, sprecher)
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        stimme = win32com.client.Dispatch("SAPI.SpVoice")
        try:
            # PATCH-MARKE: audio-bereich-14-oktober
            import assi_einstellungen as _EINST
            stimme.Volume = _EINST.stimme_lautstaerke()
        except Exception:
            pass
        SVSF_ASYNC = 1
        SVSF_PURGE = 2
        stimme.Speak(text, SVSF_ASYNC)
        while stimme.Status.RunningState != 1:  # 1 = fertig/wartend
            if sprecher is not None and (sprecher._stopp
                                         or DIENST.abgebrochen()):
                stimme.Speak("", SVSF_PURGE)
                return True
            time.sleep(0.05)
        return True
    except Exception as e:
        log("SAPI: %s" % type(e).__name__, "error")
        return False


def _erzeugen(text, stimme, pfad):
    """Erzeugt die Sprachdatei: erst OpenRouter, dann edge-tts."""
    global _or_gesperrt_bis, _or_gemeldet
    or_versucht = False
    if _or_aktiv():
        or_versucht = True
        vor = time.time()
        try:
            import assi_openrouter as _O
            audio = _lautstaerke_anwenden(_O.sprechen(text))
            vorlaeufig = "%s.%d.%d.teil" % (pfad, os.getpid(),
                                            threading.get_ident())
            with open(vorlaeufig, "wb") as f:
                f.write(audio)
            os.replace(vorlaeufig, pfad)
            _or_gemeldet = False
            log("Stimme: Anbieter OpenRouter, %d ms"
                % round((time.time() - vor) * 1000))
            return True
        except Exception as e:
            _or_gesperrt_bis = time.time() + _OR_SPERRE_SEK
            log("Stimme: Anbieter OpenRouter, %d ms, Fehler (%s), "
                "edge-tts springt ein"
                % (round((time.time() - vor) * 1000), e), "warning")
            _wegwerfen(pfad + ".teil")
    vor = time.time()
    ziel = pfad
    if or_versucht:
        # Eigener Name fuer die Katja-Datei, nie unter dem Harper-Namen.
        ziel = _dateiname(text, stimme, _lautstaerke_text(), motor="")
        _UMLEITUNG[pfad] = ziel
    if ziel != pfad and os.path.exists(ziel):
        erfolg = True
    else:
        erfolg = _erzeugen_edge(text, stimme, ziel)
    log("Stimme: Anbieter edge-tts, %d ms%s"
        % (round((time.time() - vor) * 1000),
           "" if erfolg else ", Fehler"))
    return erfolg


def abspielpfad(pfad):
    """Der Pfad der tatsaechlich erzeugten Datei (nach einem Rueckfall
    auf edge-tts ein anderer als angefragt)."""
    return _UMLEITUNG.pop(pfad, pfad)


def _erzeugen_edge(text, stimme, pfad):
    """Holt die Sprachdatei von edge-tts im Streaming-Verfahren.

    Hoechstens ZEITLIMIT_SYNTHESE_SEK Sekunden: Ohne Grenze haengt
    eine gestoerte Online-Stimme hier beliebig lange, Satz fuer Satz,
    und die ganze Antwort kommt nur noch in Zeitlupe."""
    try:
        import edge_tts
    except Exception as e:
        log("edge-tts fehlt: %s" % e, "warning")
        return False

    # Eindeutig je Vorgang. Hiess die vorlaeufige Datei fuer
    # denselben Satz immer gleich, gerieten zwei gleichzeitige
    # Faeden aneinander: Einer hielt sie offen, der andere scheiterte
    # beim Umbenennen - und Lisa fiel auf die Windows-Stimme zurueck.
    vorlaeufig = "%s.%d.%d.teil" % (pfad, os.getpid(),
                                    threading.get_ident())

    # PATCH-MARKE: timeout-nur-synthese-14-oktober
    # Haelt fest, wie weit _hole() gekommen ist, bevor ein Timeout
    # dazwischenfunkt - Grundlage fuer die Phase im Log (Verbindung
    # oder Daten). Das Zeitlimit selbst umschliesst ausschliesslich
    # diese Funktion: Verbindungsaufbau bis letztes Audiopaket eines
    # einzelnen Stuecks. Wartezeit auf Wiedergabe, auf die
    # Zehn-Minuten-Sperre oder in der Warteschlange liegt ausserhalb
    # von _erzeugen() (siehe _Sprecher.run()) und zaehlt hier nicht
    # mit.
    fortschritt = {"start": time.time()}

    async def _hole():
        with open(vorlaeufig, "wb") as f:
            kommunikator = edge_tts.Communicate(
                text, stimme, volume=_lautstaerke_text())
            async for stueck in kommunikator.stream():
                if "erstes_paket" not in fortschritt:
                    fortschritt["erstes_paket"] = time.time()
                if stueck["type"] == "audio":
                    f.write(stueck["data"])
                    fortschritt["letztes_paket"] = time.time()

    try:
        asyncio.run(asyncio.wait_for(_hole(), ZEITLIMIT_SYNTHESE_SEK))
    except asyncio.TimeoutError:
        jetzt = time.time()
        erstes = fortschritt.get("erstes_paket")
        if erstes is None:
            wo = ("Verbindung (kein Paket in %.1f s)"
                 % (jetzt - fortschritt["start"]))
        else:
            letztes = fortschritt.get("letztes_paket", erstes)
            wo = ("Daten (Verbindung nach %.1f s, dann %.1f s ohne "
                 "weiteres Paket)" % (erstes - fortschritt["start"],
                                     jetzt - letztes))
        log("edge-tts: Zeitueberschreitung nach %.0f s - Zeit verging "
            "bei: %s" % (ZEITLIMIT_SYNTHESE_SEK, wo), "error")
        _wegwerfen(vorlaeufig)
        return False
    except Exception as e:
        log("edge-tts: %s" % type(e).__name__, "error")
        _wegwerfen(vorlaeufig)
        return False

    if not os.path.exists(vorlaeufig) or os.path.getsize(vorlaeufig) < 200:
        _wegwerfen(vorlaeufig)
        return False
    try:
        os.replace(vorlaeufig, pfad)
    except Exception as e:
        _wegwerfen(vorlaeufig)
        # Liegt am Ziel bereits eine brauchbare Datei, ist der
        # Vorgang gelungen: der Name wird aus dem Text gebildet,
        # der Inhalt ist derselbe. Sie war nur gerade gesperrt,
        # weil sie abgespielt wurde. Ohne diesen Zweig faellt
        # die Ausgabe auf die Windows-Stimme Hedda zurueck.
        if os.path.exists(pfad) and os.path.getsize(pfad) > 200:
            return True
        log("Umbenennen: %s" % e, "error")
        return False
    return True


def _wegwerfen(pfad):
    try:
        if os.path.exists(pfad):
            os.remove(pfad)
    except Exception:
        pass


# PATCH-MARKE vorrat-immer-frisch
def vorab_erzeugen(texte):
    """Erzeugt die Sprachdateien zu einer Liste von Saetzen vorab,
    mit der eingestellten Stimme und Lautstaerke.

    Fuer assi_vorrat: Liegt ein Satz schon im Zwischenspeicher,
    wenn der Benutzer fragt, beginnt die Wiedergabe sofort statt erst zu
    synthetisieren. Laeuft synchron im aufrufenden Faden - der
    Vorrat hat schon einen eigenen Hintergrundfaden, ein zweiter
    waere nur Mehraufwand. Ein Fehlschlag wird nur geloggt: Die
    eigentliche Synthese holt eine fehlende Datei beim naechsten
    Sprechen ohnehin nach, der Vorrat darf daran nicht haengen
    bleiben."""
    lautstaerke = _lautstaerke_text()
    neu = 0
    for text in texte or []:
        text = fuer_aussprache((text or "").strip())
        if not text:
            continue
        pfad = _dateiname(text, STIMME, lautstaerke)
        if os.path.exists(pfad):
            continue
        try:
            if _erzeugen(text, STIMME, pfad):
                neu += 1
        except Exception as e:
            log("Vorab erzeugen: %s" % e, "warning")
    if neu:
        log("Vorrat: %d Sprachbausteine vorab erzeugt." % neu)
    return neu


class _Vorwaermer(QThread):
    """Legt die festen Saetze beim Start in den Zwischenspeicher."""

    def __init__(self, saetze, stimme, parent=None):
        super().__init__(parent)
        self.saetze = saetze
        self.stimme = stimme

    def run(self):
        neu = 0
        lautstaerke = _lautstaerke_text()
        for satz in self.saetze:
            satz = fuer_aussprache(satz)
            pfad = _dateiname(satz, self.stimme, lautstaerke)
            if os.path.exists(pfad):
                continue
            if _erzeugen(satz, self.stimme, pfad):
                neu += 1
        if neu:
            log("Zwischenspeicher: %d Saetze vorbereitet." % neu)


class _Sprecher(QThread):
    """Erzeugt und spielt ab, ohne die Oberflaeche anzuhalten.

    Lange Antworten werden in Stuecke zerlegt. Katja beginnt mit dem
    ersten, waehrend das zweite noch entsteht.

    PATCH-MARKE: vorsprung-begrenzen-14-oktober
    Ohne Grenze lief die Synthese der ganzen Antwort in einem Zug
    durch, weit schneller als das Vorlesen selbst - bei 25 Stuecken
    stand jede Zeile im Log, bevor auch nur das erste Wort zu hoeren
    war. Das kostet unnoetig Netz (jeder Satz wird synthetisiert, egal
    ob er noch gebraucht wird) und macht einen Abbruch teuer: Es liegt
    dann viel fertig erzeugtes, nie gespieltes Material herum. Ab mehr
    als VORSPRUNG_AB_STUECKEN Stuecken wird deshalb gedrosselt."""

    fertig = Signal(object)

    # Ab so vielen Stuecken wird gedrosselt. Darunter lohnt sich die
    # Buchfuehrung nicht - eine kurze Antwort ist ohnehin schnell
    # durch.
    VORSPRUNG_AB_STUECKEN = 6
    # Hoechstens so viele Stuecke duerfen gleichzeitig erzeugt, aber
    # noch nicht abgespielt sein.
    VORSPRUNG_MAX = 3

    def __init__(self, text, stimme, parent=None, *, vertraulich=False):
        super().__init__(parent)
        self.text = text
        self.vertraulich = vertraulich
        self.stimme = stimme
        self._stopp = False

    def stoppen(self):
        self._stopp = True

    def _teile(self):
        roh = re.split(r"(?<=[.!?])\s+", self.text.strip())
        stuecke = []
        puffer = ""
        for satz in roh:
            if not satz:
                continue
            if len(puffer) + len(satz) < 140:
                puffer = (puffer + " " + satz).strip()
            else:
                if puffer:
                    stuecke.append(puffer)
                puffer = satz
        if puffer:
            stuecke.append(puffer)
        return stuecke or [self.text]

    def _warte_auf_platz(self, unbestaetigt):
        """Wartet, bis das aelteste der vorausgefertigten Stuecke
        nachweislich gespielt wurde - in kurzen Schritten, damit ein
        Abbruch sofort durchschlaegt statt bis zu einer vollen
        Wiedergabe zu warten."""
        while unbestaetigt and not unbestaetigt[0].wait(0.2):
            if self._stopp or DIENST.abgebrochen():
                return False
        if unbestaetigt:
            unbestaetigt.pop(0)
        return True

    def run(self):
        start = time.time()
        etwas_gesagt = False
        stuecke = self._teile()
        drosseln = len(stuecke) > self.VORSPRUNG_AB_STUECKEN
        unbestaetigt = []
        lautstaerke = _lautstaerke_text()
        try:
            for stueck in stuecke:
                if self._stopp or DIENST.abgebrochen():
                    log("Sprecher abgebrochen.")
                    return
                if drosseln and len(unbestaetigt) >= self.VORSPRUNG_MAX:
                    if not self._warte_auf_platz(unbestaetigt):
                        return
                logtext = "[vertraulich]" if self.vertraulich else stueck[:40]
                pfad = _dateiname(stueck, self.stimme, lautstaerke)
                erzeugt = os.path.exists(pfad)
                if erzeugt:
                    log("ZEIT  0.00 s : aus Zwischenspeicher: %s"
                        % logtext)
                else:
                    if not _online_gesperrt():
                        vor = time.time()
                        erzeugt = _erzeugen(stueck, self.stimme, pfad)
                        if erzeugt:
                            log("ZEIT %5.2f s : edge-tts erzeugt: %s"
                                % (time.time() - vor, logtext))
                        elif not (self._stopp or DIENST.abgebrochen()):
                            # PATCH-MARKE: timeout-nur-synthese-14-oktober
                            # Ein einzelner Fehlschlag sperrt noch
                            # nicht - ein kurzer Netzwackler ist
                            # normal und ein sofortiger zweiter
                            # Versuch kostet nur die eine Sekunde, die
                            # er eben braucht. Erst wenn der auch
                            # scheitert, gilt die Stoerung als echt.
                            log("edge-tts fehlgeschlagen, ein neuer "
                                "Versuch: %s" % logtext, "warning")
                            vor = time.time()
                            erzeugt = _erzeugen(stueck, self.stimme, pfad)
                            if erzeugt:
                                log("ZEIT %5.2f s : edge-tts erzeugt "
                                    "(zweiter Versuch): %s"
                                    % (time.time() - vor, logtext))
                            else:
                                _online_sperren()
                    if not erzeugt:
                        if self._stopp or DIENST.abgebrochen():
                            return
                        if _sapi(stueck, self):
                            etwas_gesagt = True
                        elif not etwas_gesagt:
                            log("Keine Sprachausgabe moeglich (online "
                                "und lokal nicht erreichbar), Antwort "
                                "wird verworfen.", "error")
                            _sapi("Meine Online-Stimme ist gerade nicht "
                                 "erreichbar.", self)
                            return
                        continue
                if self._stopp or DIENST.abgebrochen():
                    return
                pfad = abspielpfad(pfad)
                ereignis = threading.Event() if drosseln else None
                DIENST.einreihen(("PLAY", pfad), ereignis)
                if not etwas_gesagt:
                    log("Stimme: erster Ton nach %d ms"
                        % round((time.time() - start) * 1000))
                if drosseln:
                    unbestaetigt.append(ereignis)
                etwas_gesagt = True
            # Warten, bis der Dienst alles abgearbeitet hat. Hier
            # gefahrlos, weil dies ein eigener Faden ist.
            vor = time.time()
            DIENST.leerlauf()
            log("ZEIT %5.2f s : Wiedergabe fertig (gesamt %5.2f s)"
                % (time.time() - vor, time.time() - start))
        finally:
            self.fertig.emit(self)


class Stimme(QObject):
    """Sprachausgabe.

    gesprochen wird erst gemeldet, wenn keine Ausgabe mehr laeuft."""

    gesprochen = Signal()
    # PATCH-MARKE: mithoeren-an-ausgabe-gekoppelt-14-oktober
    # Fruehrer haengte lisa.py das Mithoeren an bestimmte Namen des
    # Anzeigezustands (spricht, fehler). Eine Werkzeug-Taetigkeit
    # (netz, denkt) konnte die Anzeige danach ueberschreiben, ohne
    # dass sich an der Ausgabe selbst etwas aenderte - das Mithoeren
    # startete dann gar nicht erst. begonnen() feuert stattdessen
    # genau dann, wenn wirklich etwas zu sprechen beginnt.
    begonnen = Signal()

    def __init__(self, stimme=STIMME, parent=None):
        super().__init__(parent)
        self.stimme = stimme
        self._aktive = []          # Referenzen halten, sonst raeumt Qt auf
        self._sperre = threading.Lock()
        # PATCH-MARKE abbruch-haelt
        # Steht dieser Merker, bleibt der Tondienst gesperrt.
        # Ohne ihn hob der erste abgemeldete Sprecher den
        # Abbruch fuer alle anderen wieder auf.
        self._abgebrochen = False
        # PATCH-MARKE gesprochen-einmal
        # Je Sprechvorgang wird gesprochen genau einmal
        # gemeldet. Zwei Meldungen starten zwei Aufnahmen auf
        # demselben Mikrofon, und jede bekommt nur die Haelfte
        # des Satzes.
        self._gemeldet = False
        self._waermer = None
        self._gerade = ""
        self.pausiert = False

    def vorbereiten(self, saetze):
        self._waermer = _Vorwaermer(saetze, self.stimme, self)
        self._waermer.start()

    def beschaeftigt(self):
        with self._sperre:
            return bool(self._aktive)

    def gerade(self):
        """Was Lisa in diesem Moment sagt. Grundlage dafuer, ihre
        eigene Stimme im Mikrofon vom Zuruf des Benutzers zu unterscheiden."""
        with self._sperre:
            return self._gerade

    def sprich(self, text, *, pause_bestaetigen=False, vertraulich=False):
        if self.pausiert and not pause_bestaetigen:
            return
        text = fuer_aussprache((text or "").strip())
        # Mitschreiben, was zuletzt gesagt wurde. Der Echofilter
        # braucht es, um Lisas eigene Stimme aus dem Mikrofon von
        # des Benutzers Stimme unterscheiden zu koennen. Zwei Saetze
        # genuegen: Laenger zurueck reicht das Echo nicht.
        if text:
            frueher = getattr(self, "zuletzt_gesagt", [])
            self.zuletzt_gesagt = (frueher + [text])[-2:]
        if not text:
            if not self.beschaeftigt():
                self.gesprochen.emit()
            return
        # Erst hier wird der Abbruch aufgehoben. Wer wieder
        # sprechen will, meint es auch so.
        with self._sperre:
            self._abgebrochen = False
            self._gemeldet = False
        DIENST.weiter()
        sprecher = _Sprecher(text, self.stimme, self, vertraulich=vertraulich)
        sprecher.fertig.connect(self._abgeschlossen)
        with self._sperre:
            self._aktive.append(sprecher)
            self._gerade = text
        sprecher.start()
        self.begonnen.emit()

    def abbrechen(self):
        """Haelt sofort an, mitten im Satz. Meldet danach ganz normal
        gesprochen, damit der Ablauf in lisa.py weiterlaeuft und nicht
        auf ein Ende wartet, das nie kommt.

        Gibt zurueck, wie viele Stuecke aus der Warteschlange
        verworfen wurden - die Notbremse protokolliert damit, ob
        wirklich etwas zu stoppen war."""
        with self._sperre:
            liste = list(self._aktive)
            self._abgebrochen = True
            # Die Liste wird geleert: Ein abgebrochener
            # Sprecher soll den Zustand nicht mehr halten.
            self._aktive = []
            self._gerade = ""
        for sprecher in liste:
            sprecher.stoppen()
        verworfen = DIENST.stoppen()
        # Einmal melden, damit der Ablauf weiterlaeuft und
        # nicht auf ein Ende wartet, das nie kommt.
        with self._sperre:
            schon = self._gemeldet
            self._gemeldet = True
        if not schon:
            self.gesprochen.emit()
        return verworfen or 0

    def _abgeschlossen(self, sprecher):
        with self._sperre:
            if sprecher in self._aktive:
                self._aktive.remove(sprecher)
            leer = not self._aktive
            if leer:
                self._gerade = ""
        if leer and not self._abgebrochen:
            DIENST.weiter()
            with self._sperre:
                schon = self._gemeldet
                self._gemeldet = True
            if not schon:
                self.gesprochen.emit()
        elif leer:
            # Abgebrochen: Der Tondienst bleibt gesperrt, bis
            # jemand wirklich wieder sprechen will. Gemeldet
            # wurde schon in abbrechen.
            log("Sprecher nach Abbruch abgemeldet, Dienst bleibt zu.")

    def warten(self, ms=8000):
        with self._sperre:
            liste = list(self._aktive)
        for s in liste:
            s.wait(ms)
