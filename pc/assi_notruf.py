"""Assistenz - die Ansage beim Notruf.

WARUM

Der Benutzer kann im Notfall reden. Aber er muss dann zuerst erklaeren,
wer er ist und wo er wohnt - und genau das faellt schwer, wenn
jemand vor einem liegt oder wenn es ihm selbst schlecht geht. Die
Ansage nimmt ihm diesen Teil ab: Name, Adresse und der Anlass
gehen in die Leitung, sobald abgenommen wird.

SIE ERSETZT DAS GESPRAECH NICHT

Die Leitstelle fragt zurueck: was passiert ist, ob die Person
atmet, ob sie ansprechbar ist. Eine Ansage kann darauf nicht
antworten. Sie eroeffnet das Gespraech, danach gehoert die
Leitung der Benutzer - deshalb endet sie mit dem Satz, dass er
mithoert.

ZWEIMAL

Wer eine Meldung aufnimmt, schreibt mit. Eine Adresse einmal
gesprochen und nie wiederholt ist zu wenig.

DER ANLASS KOMMT WOERTLICH HINEIN

Sagt der Benutzer meine Frau ist gestuerzt, steht das in der Meldung.
Sagt er ich habe Schmerzen in der Brust, steht das dort. Nichts
wird umformuliert und nichts hinzugedichtet - eine Ansage, die
der Leitstelle etwas anderes meldet als gesagt wurde, waere
schlimmer als keine.

NAME UND ADRESSE STEHEN FEST

Sie kommen aus einem eigenen Eintrag im Gedaechtnis, der mit
NOTRUFDATEN beginnt - nicht aus einer Suche im Text. Der erste
Versuch suchte nach einem Muster und fand den Namen eines
Angehoerigen. Bei einem Notruf ist so etwas nicht hinnehmbar.
"""

import os
import re
import subprocess

import assi_einstellungen as E

from assi_ohr import basis, log

# Die Ansage wird als WAV gebraucht: PJSIP spielt nur WAV in die
# Leitung, edge-tts liefert MP3.
DATEI = os.path.join(basis(), "notrufansage.wav")
ROH = os.path.join(basis(), "notrufansage_roh.mp3")

# PATCH-MARKE: ffmpeg-finden-13-august
# Der Pfad stand fest im Quelltext, samt Versionsnummer. Ein
# Update haette die Notrufansage stumm gemacht, ohne dass
# jemand den Zusammenhang gesehen haette.
_FFMPEG = None


def _ffmpeg():
    """Wo ffmpeg liegt. Einmal gesucht, dann behalten.

    Ein Notruf soll nicht auf eine Ordnersuche warten."""
    global _FFMPEG
    if _FFMPEG is not None:
        return _FFMPEG

    # Erstens: was in den Einstellungen steht.
    try:
        import assi_einstellungen as _E
        wert = (_E.lade_einstellungen() or {}).get("ffmpeg")
        if isinstance(wert, str) and wert.strip() \
                and os.path.exists(wert.strip()):
            _FFMPEG = wert.strip()
            return _FFMPEG
    except Exception:
        pass

    # Zweitens: der Suchpfad des Systems.
    import shutil as _sh
    gefunden = _sh.which("ffmpeg")
    if gefunden:
        _FFMPEG = gefunden
        return _FFMPEG

    # Drittens: die Paketordner von WinGet, neueste zuerst.
    try:
        wurzel = os.path.join(
            os.path.expanduser("~"), "AppData", "Local",
            "Microsoft", "WinGet", "Packages")
        treffer = []
        for ordner, _unter, dateien in os.walk(wurzel):
            if "ffmpeg.exe" in dateien:
                treffer.append(os.path.join(ordner, "ffmpeg.exe"))
        if treffer:
            treffer.sort(reverse=True)
            _FFMPEG = treffer[0]
            return _FFMPEG
    except Exception:
        pass

    # Zuletzt der blosse Name - dann entscheidet das System.
    _FFMPEG = "ffmpeg"
    return _FFMPEG

# So beginnt der Eintrag im Gedaechtnis, aus dem Name und Adresse
# kommen: Name, Strasse mit Hausnummer, Postleitzahl und Ort,
# durch Kommata getrennt.
KENNUNG = "NOTRUFDATEN:"

# Woerter, die den Notruf ausloesen. Sie gehoeren nicht in die
# Meldung - die Leitstelle interessiert der Anlass, nicht der
# Befehl an den Assistenten.
BEFEHLSWOERTER = (
    "ruf", "rufe", "rufst", "an", "mal", "bitte", "doch",
    "schnell", "sofort", "den", "die", "das", "einen", "eine",
    "notruf", "krankenwagen", "notarzt", "rettungswagen",
    "rettungsdienst", "feuerwehr", "polizei", "sanitaeter",
    "verbinde", "verbinden", "hol", "hole", "brauche",
)


def anlass_aus_satz(text):
    """Was der Benutzer als Grund genannt hat.

    Die Befehlswoerter fallen vorn weg. Was danach kommt, bleibt
    wortwoertlich stehen - umformulieren waere hier gefaehrlich.

    Das Wort ich steht bewusst nicht in der Liste: Ich habe
    Schmerzen in der Brust muss vollstaendig ankommen."""
    text = E.ohne_weckwort(text)
    if not text:
        return ""

    worte = text.split()
    while worte:
        blank = re.sub(r"[^a-zA-Z\u00e4\u00f6\u00fc\u00df]", "",
                       worte[0]).lower()
        blank = blank.replace("\u00e4", "ae").replace("\u00f6", "oe")
        blank = blank.replace("\u00fc", "ue").replace("\u00df", "ss")
        if blank in BEFEHLSWOERTER or not blank:
            worte.pop(0)
            continue
        break

    return " ".join(worte).strip(" ,.;:!?")


def _eintraege():
    try:
        import assi_gedaechtnis as GEDAECHTNIS
        return GEDAECHTNIS.alle()
    except Exception as fehler:
        log("Notrufansage, Gedaechtnis: %s" % fehler, "error")
        return []


def person():
    """Name und Adresse aus dem festen Eintrag."""
    for eintrag in _eintraege():
        text = (eintrag.get("text") or "").strip()
        if not text.upper().startswith(KENNUNG):
            continue
        rest = text.split(":", 1)[1].strip().rstrip(".")
        stuecke = [s.strip() for s in rest.split(",") if s.strip()]
        if not stuecke:
            return "", ""
        return stuecke[0], ", ".join(stuecke[1:])
    return "", ""


def hinweise():
    """Das optionale Feld Hinweise aus den Notruf-Einstellungen."""
    try:
        import assi_einstellungen as E
        roh = (E.lade_einstellungen().get("notruf") or {})
        return str(roh.get("hinweise") or "").strip()
    except Exception as fehler:
        log("Notrufansage, Hinweise: %s" % type(fehler).__name__, "error")
        return ""


# PATCH-MARKE: notruf-kette-08-dezember
TASTE_BITTE = "Bitte dr\u00fccken Sie die Taste 1, wenn Sie helfen k\u00f6nnen."


def text_bauen(anlass="", art="leitstelle", test=False, hinweis=""):
    """Der Wortlaut der Ansage.

    art: leitstelle (110/112) oder kontakt (Notfallkontakt, mit der
    Bitte um die Taste 1). Im Testmodus beginnt sie mit dem Satz
    Dies ist ein Testnotruf. Der Hinweis (etwa Blindheit) kommt nur
    hinein, wenn er in den Notrufdaten eingetragen ist."""
    name, adresse = person()

    teile = []
    if test:
        teile.append("Dies ist ein Testnotruf.")
    if name:
        teile.append("Hier spricht die Assistenz von %s, ein "
                     "automatisches Notrufsystem." % name)
    else:
        teile.append("Hier spricht ein automatisches Notrufsystem.")
    if adresse:
        teile.append("Adresse: %s." % adresse)
    if anlass:
        teile.append("Anlass: %s." % anlass)
    else:
        # Ohne genannten Grund wird nichts erfunden. Dass keiner
        # vorliegt, ist selbst eine Auskunft.
        teile.append("Anlass: nicht genannt.")
    if hinweis:
        teile.append("Hinweis: %s." % hinweis.strip().rstrip("."))
    teile.append("%s h\u00f6rt \u00fcber Lautsprecher mit und kann sprechen."
                 % (name or "Der Anrufer"))
    if art == "kontakt":
        teile.append(TASTE_BITTE)
        teile.append("Ich wiederhole: " + TASTE_BITTE)

    return " ".join(teile)


def _dateien(art):
    return (os.path.join(basis(), "notrufansage_vorlage_%s.mp3" % art),
            os.path.join(basis(), "notrufansage_vorlage_%s.wav" % art))


def ansage_erzeugen(anlass="", art="leitstelle", test=False):
    """Erzeugt die Ansage als WAV und gibt Pfad und Text zurueck.

    Zurueck kommt None als Pfad, wenn etwas schiefging - dann
    laeuft der Notruf trotzdem, nur ohne Ansage. Ein gescheiterter
    Tonschnitt darf einen Notruf nie aufhalten.

    Die Leitstelle bekommt die Meldung zweimal (wer mitschreibt,
    braucht die Wiederholung), ein Kontakt einmal - die Bitte um die
    Taste 1 steht darin schon doppelt."""
    satz = text_bauen(anlass, art=art, test=test, hinweis=hinweise())
    # Keine Werte im Log: nur Art und Laenge.
    log("Notrufansage erzeugt: Art %s, %d Zeichen" % (art, len(satz)))

    roh, wav = _dateien(art)
    try:
        import assi_stimme as STIMME
        # _erzeugen will Text, Stimme und Zielpfad. Die Stimme
        # kommt aus den Einstellungen, wie bei jeder Ausgabe.
        gelungen = STIMME._erzeugen(
            satz, STIMME._stimme_aus_einstellungen(), roh)
    except Exception as fehler:
        log("Notrufansage, Stimme: %s" % fehler, "error")
        return None, satz

    if not os.path.exists(roh):
        log("Notrufansage: keine Sprachdatei (%s)" % gelungen,
            "error")
        return None, satz

    if art == "kontakt":
        filter_ = "[0:a]anull[out]"
    else:
        filter_ = "[0:a][0:a]concat=n=2:v=0:a=1[out]"
    befehl = [_ffmpeg(), "-y", "-i", roh,
              "-filter_complex", filter_,
              "-map", "[out]", "-ar", "16000", "-ac", "1", wav]

    try:
        ergebnis = subprocess.run(
            befehl, capture_output=True, timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if ergebnis.returncode != 0:
            log("ffmpeg: %s"
                % ergebnis.stderr.decode("utf-8", "ignore")[-300:],
                "error")
            return None, satz
    except Exception as fehler:
        log("Notrufansage, ffmpeg: %s" % fehler, "error")
        return None, satz
    finally:
        try:
            os.remove(roh)
        except Exception:
            pass

    return wav, satz


def vorlagen_loeschen(ansagen=None):
    """Loescht die Vorlagen (nach dem Start der Kette nicht mehr noetig)."""
    for art in ("kontakt", "leitstelle"):
        for pfad in _dateien(art):
            try:
                if os.path.isfile(pfad):
                    os.remove(pfad)
            except Exception:
                pass


def aufraeumen():
    """Loescht alles, was von frueheren Notrufen liegen blieb: Vorlagen
    und Kopien der einzelnen Anrufe. Vor jedem neuen Notruf."""
    try:
        for name in os.listdir(basis()):
            if name.startswith("notrufansage"):
                try:
                    os.remove(os.path.join(basis(), name))
                except Exception:
                    pass
    except Exception:
        pass
