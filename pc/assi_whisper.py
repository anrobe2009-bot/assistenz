"""Lisa - Spracherkennung ortsfest.

Ersetzt Google beim Verstehen ganzer Saetze.

Der Anlass war eine Messung ueber einen Nachmittag. Fuer denselben
kurzen Satz brauchte Google einmal 0,6 Sekunden, dann 1,6, dann 10,
dann 29,9. Nicht die Rechenlast schwankte, sondern das Netz. Eine
Wartezeit, die man nicht vorhersagen kann, ist im Betrieb schlimmer
als eine lange, auf die man sich einstellt - der Benutzer wusste nie, ob
Lisa arbeitet oder haengt.

faster-whisper liegt auf diesem Rechner bei rund 0,4 Sekunden mit dem
Modell base, gleichbleibend, ohne Netz. Damit faellt die letzte
Abhaengigkeit von Google weg: Das Weckwort laeuft bereits ueber
openWakeWord, die Sprachausgabe ueber edge-tts.

Das Modell wird einmal geladen und gehalten. Beim ersten Mal kostet
das eine knappe Sekunde; danach nie wieder.
"""

import threading
import time

import numpy as np

import assi_einstellungen as E


def log(text, art="info"):
    """Reicht an das Log von assi_ohr weiter - aber erst beim Rufen.

    Ein Import ganz oben wuerde einen Ring bilden: assi_ohr laedt
    dieses Modul, dieses Modul laedt assi_ohr, und beim Start bricht
    alles mit einem ImportError ab. Zum Zeitpunkt des ersten Aufrufs
    ist assi_ohr dagegen laengst fertig geladen."""
    try:
        from assi_ohr import log as echtes_log
        echtes_log(text, art)
    except Exception:
        print(text)

# base genuegt fuer kurze Befehle und Wetterfragen und ist mehr als
# doppelt so schnell wie small. Wer bessere Erkennung braucht, traegt
# hier small ein - gemessen wurden 1,1 statt 0,4 Sekunden.
#
# PATCH-MARKE: whisper-messung-30-september
# Nachgemessen am 30.09.2026 mit erzeugter Sprache (fuenf kurze
# Befehle, edge-tts): small brauchte im Schnitt 3,6 s, base 1,1 s -
# derselbe Faktor drei wie oben, nur insgesamt langsamer als beim
# ersten Mal gemessen (anderer Rechnerzustand, plus vad_filter, das
# es damals noch nicht gab). Ob small auf des Benutzers eigener Stimme
# wirklich besser erkennt als base, laesst sich mit erzeugter
# Sprache nicht pruefen - deshalb bleibt es bei small, bis das an
# echten Aufnahmen belegt ist.
#
# PATCH-MARKE: whisper-aus-einstellungen-30-september
# Steht jetzt im Bereich Stimme der Einstellungen statt fest hier -
# small bleibt die Vorgabe, wer base ausprobieren will, muss dafuer
# nicht mehr den Quelltext anfassen.
def _modell_name():
    try:
        import assi_einstellungen as _E
        return _E.whisper_modell()
    except Exception:
        return "small"

# int8 rechnet auf der CPU deutlich schneller als float32, bei einem
# Qualitaetsverlust, der bei gesprochenen Kurzbefehlen nicht auffaellt.
RECHENART = "int8"

SAMPLERATE = 16000

_modell = None
_sperre = threading.Lock()


def modell_holen():
    """Laedt das Modell beim ersten Mal und haelt es danach.

    Welches Modell das ist, steht in den Einstellungen und wird
    hier einmalig gelesen - eine Aenderung waehrend des Betriebs
    gilt erst nach einem Neustart, das Modell haengt ja schon im
    Speicher."""
    global _modell
    with _sperre:
        if _modell is None:
            from faster_whisper import WhisperModel
            import assi_modelle as MODELLE
            name = _modell_name()
            # Erst der Paketordner (geprueft), dann der Cache. Im
            # Paket nie ein Download. Fehlt das Modell, kommt
            # ModellFehlt mit einem Satz fuer die Sprachausgabe.
            quelle, nur_lokal = MODELLE.whisper_quelle(name)
            start = time.time()
            try:
                _modell = WhisperModel(quelle, device="cpu",
                                       compute_type=RECHENART,
                                       local_files_only=nur_lokal)
            except MODELLE.ModellFehlt:
                raise
            except Exception as fehler:
                if nur_lokal and quelle == name:
                    raise MODELLE.ModellFehlt(
                        "Das Spracherkennungsmodell fehlt. "
                        "Bitte Assistenz neu installieren.",
                        "Whisper %s weder im Paket noch im Cache: %s"
                        % (name, fehler))
                raise
            log("Whisper-Modell %s geladen in %.1f s (%s)"
                % (name, time.time() - start, quelle))
        return _modell


def vorwaermen():
    """Laedt das Modell beim Programmstart im Hintergrund."""
    def arbeiten():
        try:
            modell_holen()
        except Exception as e:
            log("Whisper vorwaermen: %s" % e, "error")

    faden = threading.Thread(target=arbeiten, daemon=True)
    faden.start()
    return faden


# PATCH-MARKE telefonwoerter
# Whisper richtet sich nach diesem Text: Was hier vorkommt,
# hoert es lieber. Deshalb stehen die haeufigen Befehlswoerter
# darin, seit dem 10. August auch die Telefonwoerter.
_GRUNDTEXT = ("Stell einen Timer auf zehn Minuten. Welche "
              "Timer laufen noch? Timer zwei abbrechen. Erinnere "
              "mich in zwanzig Minuten an die Wäsche. Wecker um "
              "sieben Uhr. Wie wird das Wetter diese Woche in "
              "Köln? Was gibt es Neues? Wie spät ist es? "
              # PATCH-MARKE: whisper-kalender-13-august
              # Kalendereintrag wurde als Galenteeintrag
              # verstanden, sieben Uhr dreissig als
              # siebenunddreissig Uhr.
              "Trag mir einen Termin in den Kalender ein. "
              "Kalendereintrag für morgen um sieben Uhr "
              "dreißig. Termin am Dienstag um halb acht. "
              "Was steht diese Woche an? Sag den Termin "
              "ab. Zahnarzt um Viertel nach zehn. "
              "Ich möchte, dass du anrufst. Ruf bitte an. "
              "Ruf mein Handy an. "
              "Annehmen. Auflegen. Wer hat angerufen?")


def _namen_aus_telefonbuch():
    """Die Namen aus dem Telefonbuch, fuer die Erkennung.

    Eigennamen sind das, woran die Erkennung am haeufigsten
    scheitert - aus Erika wurde Erikka, aus Erika
    auch schon Erika-Hilde. Die Liste ist kurz und bekannt,
    also gehoert sie hier hinein.

    Faellt die Fritzbox aus, bleibt es beim Grundtext. Ein
    Programm, das wegen eines fehlenden Telefonbuchs gar nicht
    mehr hoert, waere schlimmer."""
    try:
        import assi_fritzbox as FRITZ
        buch = FRITZ.telefonbuch_holen()
    except Exception:
        return ""
    if not buch:
        return ""
    namen = list(buch.values()) if isinstance(buch, dict) else list(buch)
    # Interne Eintraege wie Rundruf oder Anrufbeantworter helfen
    # der Erkennung nicht und verwaessern den Text nur.
    weg = ("rundruf", "anrufbeantworter", "ansage", "mobilteil",
           "telefon", "wecker", "assistenz")
    echte = []
    for n in namen:
        if not n or not isinstance(n, str):
            continue
        if any(w in n.lower() for w in weg):
            continue
        if n not in echte:
            echte.append(n)
    if not echte:
        return ""
    return " Im Telefonbuch stehen " + ", ".join(echte[:20]) + "."


ANFANGSTEXT = _GRUNDTEXT + _namen_aus_telefonbuch()


# PATCH-MARKE: google-erkennung-17-oktober
# Wahlweise Google statt Whisper (Einstellung Spracherkennung, Vorgabe
# lokal). Bei jedem Fehler sofort lokal; gesagt wird der Rueckfall nur
# beim ersten Mal nach einem Wechsel. Wer sprechen soll, setzt
# rueckfall_melder (assi.py: ein Qt-Signal, das aus dem
# Aufnahmefaden heraus sicher ist).
rueckfall_melder = None
_letzte_quelle = None
_rueckfall_gemeldet = False


def _quelle():
    try:
        import assi_einstellungen as _E
        return _E.spracherkennung_quelle()
    except Exception:
        return "lokal"


# Mindestens so viele Sekunden ueber der Sprachschwelle muss eine
# Aufnahme haben, sonst geht sie nicht zu Google (Datensparsamkeit,
# und kein Netzaufruf fuer Stille oder ein Zimmergeraeusch).
MINDEST_SPRACHE_SEK = 0.3


def erkennen(ton, google=None, sprache_sek=None, kurz=False,
             openrouter=None):
    """Wandelt Ton in Text. Erwartet float32 zwischen minus eins und
    eins bei sechzehntausend Hertz.

    Steht die Spracherkennung auf google, geht der Satz zuerst
    dorthin; scheitert das, erkennt Whisper lokal. Das Netz wird
    bei lokal nie angefasst. google ist fuer Tests austauschbar.

    sprache_sek ist die Zeit ueber der Sprachschwelle, wie die
    Aufnahme sie gemessen hat. Ist sie bekannt und kleiner als
    MINDEST_SPRACHE_SEK, wird nichts zu Google geschickt.

    kurz: Es wird eine kurze Antwort erwartet (Ja oder Nein auf eine
    Rueckfrage). Dann gilt keine Mindestsprechdauer, und der lokale
    Filter fuer Sprechpausen bleibt aus - sonst fiel ein leises "Ja"
    (0,03 bis 0,23 Sekunden ueber der Schwelle) als Stille weg und
    wurde als Nein gewertet (Block 375)."""
    global _letzte_quelle, _rueckfall_gemeldet
    if kurz:
        sprache_sek = None
    quelle = _quelle()
    if quelle != _letzte_quelle:
        _letzte_quelle = quelle
        _rueckfall_gemeldet = False
    online = quelle in ("google", "openrouter")
    if online and sprache_sek is not None \
            and sprache_sek < MINDEST_SPRACHE_SEK:
        log("Online-Erkennung uebersprungen: nur %.2f s Sprache"
            % sprache_sek)
        return _lokal_waehlen(ton, kurz)
    if not online:
        return _lokal_waehlen(ton, kurz)
    # Kette: OpenRouter (MAI-Transcribe 2), dann Gemini, dann Whisper.
    stufen = []
    if quelle == "openrouter":
        stufen.append(("OpenRouter", openrouter))
    stufen.append(("Google", google))
    letzter_fehler = None
    for anbieter, ersatz in stufen:
        start = time.time()
        try:
            text = _online_erkennen(anbieter, ersatz, ton)
            _rueckfall_gemeldet = False
            log("Erkennung: Anbieter %s, %d ms"
                % (anbieter, round((time.time() - start) * 1000)))
            return text
        except Exception as fehler:
            letzter_fehler = fehler
            log("Erkennung: Anbieter %s, %d ms, Fehler (%s)"
                % (anbieter, round((time.time() - start) * 1000),
                   type(fehler).__name__), "warning")
            log("%s-Erkennung: %s" % (anbieter, fehler), "warning")
    log("Online-Erkennung fehlgeschlagen, nutze Whisper", "warning")
    # Eine leere Antwort ist kein Netzfehler: nur ins Log.
    if getattr(letzter_fehler, "meldepflichtig", True):
        if not _rueckfall_gemeldet:
            _rueckfall_gemeldet = True
            if rueckfall_melder is not None:
                try:
                    rueckfall_melder()
                except Exception as e2:
                    log("Rueckfall-Meldung: %s" % e2, "warning")
    return _lokal_waehlen(ton, kurz)


def _online_erkennen(anbieter, ersatz, ton):
    """Ein Online-Versuch. ersatz ist fuer Tests austauschbar."""
    if ersatz is None:
        if anbieter == "OpenRouter":
            import assi_openrouter as _O
            ersatz = _O.transkribieren
        else:
            import assi_google_erkennung as _G
            ersatz = _G.erkennen
    return ersatz(ton)


def _lokal_waehlen(ton, kurz):
    """Lokal erkennen; bei einer kurzen Antwort ohne Pausenfilter."""
    if kurz:
        return _lokal_erkennen(ton, vad=False)
    return _lokal_erkennen(ton)


def _lokal_erkennen(ton, vad=True):
    """Die Erkennung mit Whisper auf dem Rechner (der Standard).

    Gibt den erkannten Text zurueck oder eine leere Zeichenkette, wenn
    nichts Verwertbares darin war. Ein Fehler wird als Ausnahme
    weitergereicht, damit der Aufrufer den Unterschied zwischen nichts
    verstanden und etwas kaputt kennt."""
    modell = modell_holen()
    werte = np.asarray(ton, dtype=np.float32).flatten()

    start = time.time()
    # PATCH-MARKE: whisper-messung-30-september
    # Nachgemessen: beam_size aendert die Zeit kaum (3,62 s bei
    # drei gegen 3,66 s bei eins, fuenf Testsaetze). Die Zeit
    # steckt im Modell selbst, nicht in der Suchbreite - deshalb
    # bleibt es bei drei fuer die etwas sicherere Suche.
    stuecke, _ = modell.transcribe(werte, language="de", beam_size=3,
                                   initial_prompt=f"{E.weckwort()}, {ANFANGSTEXT}",
                                   vad_filter=bool(vad))
    text = " ".join(s.text for s in stuecke).strip()
    log("ZEIT %5.2f s : Whisper fertig" % (time.time() - start))
    return text
