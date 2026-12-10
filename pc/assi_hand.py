"""Lisa - Hand.

Alles, was sie selbst kann, ohne Sprachmodell und ohne Hermes.
Antwortzeit unter einer Zehntelsekunde statt achtzehn Sekunden.

  Uhrzeit, Datum, Wochentag, Kalenderwoche
  Programme oeffnen und schliessen

Erkannt wird nur, was eindeutig ist: ein Verb aus OEFFNEN oder
SCHLIESSEN zusammen mit einem bekannten Programm. Steht kein
bekanntes Programm im Satz, greift die Hand nicht und der Satz geht
weiter an den Kopf. Lieber einmal zu wenig als einmal falsch.

Gesucht wird in drei Stufen: fester Pfad, dann PATH, dann die
Registry unter App Paths. Damit findet Lisa auch Programme, deren
Installationsort sich geaendert hat, ohne dass die Tabelle gepflegt
werden muss.

Schliessen geschieht freundlich, ohne Zwang. Ein Programm mit
ungesicherter Arbeit darf nachfragen. Nur wenn der Benutzer ausdruecklich
sofort oder hart sagt, wird erzwungen.
"""

import os
import re
import shutil
import subprocess
import datetime

try:
    import winreg
except ImportError:
    winreg = None

from PySide6.QtCore import QThread, Signal

import assi_einstellungen as E

from assi_ohr import log

_KEIN_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag",
              "Freitag", "Samstag", "Sonntag"]

MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni",
          "Juli", "August", "September", "Oktober", "November",
          "Dezember"]

OEFFNEN = ["oeffne", "öffne", "oeffnen", "öffnen", "starte", "starten",
           "start", "mach auf", "fahr hoch", "ruf auf", "zeig mir"]

SCHLIESSEN = ["schliesse", "schließe", "schliessen", "schließen",
              "beende", "beenden", "mach zu", "stopp", "stoppe",
              "kill", "abschiessen"]

HART = ["sofort", "hart", "mit gewalt", "erzwing", "notfalls"]

# Jedes Programm: gesprochener Name, Auslöser im Satz, Startwege in
# der Reihenfolge des Versuchs, Prozessname zum Schliessen.
#
# Nur tatsaechlich installierte Software. Geraten wird nichts: eine
# Tabelle voller Programme, die es hier nicht gibt, kostet den Benutzer nur
# Fehlversuche. Kommt spaeter etwas dazu, findet die Registry-Suche es
# meist von allein.
PROGRAMME = [
    {
        "name": "Chrome",
        "worte": ["chrome", "google chrome", "der browser", "browser",
                  "das internet", "internet"],
        "wege": [r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
                 r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
                 "chrome.exe"],
        "prozess": "chrome.exe",
    },
    {
        "name": "Edge",
        "worte": ["edge", "microsoft edge"],
        "wege": [r"%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe",
                 r"%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe",
                 "msedge.exe"],
        "prozess": "msedge.exe",
    },
    {
        "name": "der Editor",
        "worte": ["editor", "notepad", "texteditor", "schreibblock"],
        "wege": [r"%SYSTEMROOT%\System32\notepad.exe", "notepad.exe"],
        "prozess": "notepad.exe",
    },
    {
        "name": "die Eingabeaufforderung",
        "worte": ["terminal", "powershell", "eingabeaufforderung",
                  "konsole", "kommandozeile"],
        "wege": [r"%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe",
                 r"%SYSTEMROOT%\System32\WindowsPowerShell\v1.0\powershell.exe"],
        "prozess": "WindowsTerminal.exe",
    },
    {
        "name": "der Datei-Explorer",
        "worte": ["explorer", "dateiexplorer", "datei explorer",
                  "dateimanager", "arbeitsplatz"],
        "wege": [r"%SYSTEMROOT%\explorer.exe"],
        "prozess": None,
    },
    {
        "name": "der Rechner",
        "worte": ["rechner", "taschenrechner", "calculator"],
        "wege": [r"%SYSTEMROOT%\System32\calc.exe"],
        "prozess": "CalculatorApp.exe",
    },
    {
        "name": "der Task-Manager",
        "worte": ["task manager", "taskmanager", "aufgabenverwaltung"],
        "wege": [r"%SYSTEMROOT%\System32\Taskmgr.exe"],
        "prozess": "Taskmgr.exe",
    },
    {
        "name": "Docker Desktop",
        "worte": ["docker"],
        "wege": [r"%PROGRAMFILES%\Docker\Docker\Docker Desktop.exe"],
        "prozess": "Docker Desktop.exe",
    },
    {
        "name": "Git Bash",
        "worte": ["git bash", "git shell"],
        "wege": [r"%PROGRAMFILES%\Git\git-bash.exe"],
        "prozess": "git-bash.exe",
    },
    {
        "name": "der Videoplayer",
        "worte": ["mpv", "videoplayer", "video player", "der player"],
        "wege": [r"%PROGRAMFILES%\mpv.net\mpvnet.exe",
                 r"%LOCALAPPDATA%\Programs\mpv.net\mpvnet.exe",
                 "mpvnet.exe"],
        "prozess": "mpvnet.exe",
    },
    {
        "name": "Jellyfin",
        "worte": ["jellyfin", "die mediathek", "mediathek"],
        "wege": [r"%PROGRAMFILES%\Jellyfin\Server\jellyfin.exe"],
        "prozess": "jellyfin.exe",
    },
    {
        "name": "die Einstellungen",
        "worte": ["einstellungen", "systemsteuerung", "windows einstellungen"],
        "wege": [r"%SYSTEMROOT%\System32\control.exe"],
        "prozess": None,
    },
]

# Bewusst grob gehalten. Jede Zeitfrage, die hier durchrutscht,
# landet beim Sprachmodell - und das hat keine Uhr. Es raet dann und
# sagt neun Uhr abends, waehrend es zehn Uhr morgens ist. Lieber
# einmal zu viel treffen als einmal falsch antworten.
ZEIT_MUSTER = [
    "uhrzeit", "wie spaet", "wie spät", "wie viel uhr", "wieviel uhr",
    "wie ist die zeit", "was ist die zeit", "sag mir die zeit",
    "wie viel uhr ist", "spaet ist es", "spät ist es",
]

DATUM_MUSTER = [
    "datum", "wochentag", "welcher tag", "welchen tag",
    "was fuer ein tag", "was für ein tag", "der wievielte",
    "den wievielten", "wievielte ist", "welches jahr",
    "welcher monat", "welches monat", "heute fuer ein tag",
]

WOCHE_MUSTER = ["kalenderwoche", "welche woche", "wievielte woche"]

# Steht ein Ort im Satz, gehoert die Frage nicht der Hand. Die
# Systemuhr kennt nur Koeln. Auf wie spaet ist es in Hongkong mit der
# hiesigen Zeit zu antworten ist schlimmer als gar nicht zu antworten,
# weil die Antwort richtig klingt und falsch ist.
ORT_DAVOR = re.compile(r"\b(?:in|von|fuer|für|auf)\s+([a-zäöüß]{3,})")

# Woerter, die nach in stehen koennen, ohne einen Ort zu meinen.
KEIN_ORT = {
    "der", "die", "das", "dem", "den", "eine", "einem", "einer",
    "ordnung", "ruhe", "zukunft", "moment", "echt", "etwa", "welcher",
    "welche", "welchem", "diesem", "dieser", "meinem", "meiner",
}


def _fremder_ort(klein):
    treffer = ORT_DAVOR.search(klein)
    return bool(treffer) and treffer.group(1) not in KEIN_ORT


def nennt_ort(text):
    """Wahr, wenn im Satz ein Ort steht.

    Wird auch von lisa.py fuer das Wetter gebraucht: Das Wettermodul
    kennt nur Koeln und machte aus New York kurzerhand York. Steht ein
    Ort im Satz, gehoert die Frage an das Sprachmodell, das suchen
    kann."""
    return _fremder_ort(_klein(text))


# ------------------------------------------------------------ Helfer
def _klein(text):
    return re.sub(r"\s+", " ", text.lower()).strip()


def _programm(klein):
    """Das Programm mit dem laengsten passenden Auslöser. Laenge
    entscheidet, damit google chrome nicht an chrome haengen bleibt
    und texteditor nicht an editor."""
    treffer = None
    laenge = -1
    for eintrag in PROGRAMME:
        for wort in eintrag["worte"]:
            if wort in klein and len(wort) > laenge:
                treffer = eintrag
                laenge = len(wort)
    return treffer


def _verb(klein):
    for wort in SCHLIESSEN:
        if wort in klein:
            return "zu"
    for wort in OEFFNEN:
        if wort in klein:
            return "auf"
    return None


def _registry(name):
    """Windows fuehrt unter App Paths eine Liste installierter
    Programme. Das findet auch, was nicht im PATH steht."""
    if winreg is None:
        return None
    unter = r"Software\Microsoft\Windows\CurrentVersion\App Paths\%s" % name
    for wurzel in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(wurzel, unter) as schluessel:
                pfad = winreg.QueryValue(schluessel, None)
            pfad = os.path.expandvars((pfad or "").strip('"'))
            if pfad and os.path.exists(pfad):
                return pfad
        except OSError:
            continue
    return None


def _weg(kandidaten):
    """Der erste Startweg, den es auf diesem Rechner wirklich gibt."""
    for eintrag in kandidaten:
        pfad = os.path.expandvars(eintrag)
        if os.path.sep in pfad or ":" in pfad:
            if os.path.exists(pfad):
                return pfad
            continue
        gefunden = shutil.which(pfad)
        if gefunden:
            return gefunden
        gefunden = _registry(pfad)
        if gefunden:
            return gefunden
    return None


# ------------------------------------------------------------ Auskunft
def uhrzeit():
    jetzt = datetime.datetime.now()
    if jetzt.minute == 0:
        return "Es ist %d Uhr." % jetzt.hour
    return "Es ist %d Uhr %d." % (jetzt.hour, jetzt.minute)


def datum():
    heute = datetime.date.today()
    return "Heute ist %s, der %d. %s %d." % (
        WOCHENTAGE[heute.weekday()], heute.day,
        MONATE[heute.month - 1], heute.year)


def kalenderwoche():
    return ("Wir haben Kalenderwoche %d."
            % datetime.date.today().isocalendar()[1])


# ------------------------------------------------------------ Programme
def oeffne(eintrag):
    pfad = _weg(eintrag["wege"])
    if not pfad:
        return "%s ist auf diesem Rechner nicht installiert." % eintrag["name"]
    try:
        subprocess.Popen([pfad], creationflags=_KEIN_FENSTER,
                         close_fds=True)
    except Exception as e:
        log("Oeffnen %s: %s" % (pfad, e), "error")
        return "%s lässt sich nicht starten." % eintrag["name"]
    log("Geoeffnet: %s" % pfad)
    return "%s ist offen." % eintrag["name"]


def schliesse(eintrag, hart=False):
    prozess = eintrag.get("prozess")
    if not prozess:
        return "%s kann ich nicht schließen." % eintrag["name"]
    befehl = ["taskkill", "/IM", prozess]
    if hart:
        befehl.append("/F")
    try:
        lauf = subprocess.run(befehl, capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              timeout=15, creationflags=_KEIN_FENSTER)
    except Exception as e:
        log("Schliessen %s: %s" % (prozess, e), "error")
        return "%s lässt sich nicht schließen." % eintrag["name"]
    if lauf.returncode == 0:
        return "%s ist zu." % eintrag["name"]
    meldung = ((lauf.stdout or "") + (lauf.stderr or "")).lower()
    if "nicht gefunden" in meldung or "not found" in meldung:
        return "%s läuft gerade nicht." % eintrag["name"]
    return ("%s reagiert nicht. Sage schließe sofort, dann erzwinge "
            "ich es." % eintrag["name"])


# ------------------------------------------------------------ Zugang
def ist_handgriff(text):
    """Wahr, wenn Lisa das selbst erledigen kann. Im Zweifel falsch,
    dann uebernimmt der Kopf."""
    klein = _klein(text)
    zeitlich = (any(m in klein for m in WOCHE_MUSTER)
                or any(m in klein for m in ZEIT_MUSTER)
                or any(m in klein for m in DATUM_MUSTER))
    if zeitlich:
        return not _fremder_ort(klein)
    return _verb(klein) is not None and _programm(klein) is not None


def erledige(text):
    """Fuehrt aus und gibt den gesprochenen Satz zurueck. Gibt None
    zurueck, wenn nichts passt."""
    klein = _klein(text)
    if not _fremder_ort(klein):
        if any(m in klein for m in WOCHE_MUSTER):
            return kalenderwoche()
        if any(m in klein for m in ZEIT_MUSTER):
            return uhrzeit()
        if any(m in klein for m in DATUM_MUSTER):
            return datum()

    eintrag = _programm(klein)
    richtung = _verb(klein)
    if eintrag is None or richtung is None:
        return None
    if richtung == "auf":
        return oeffne(eintrag)
    return schliesse(eintrag, hart=any(w in klein for w in HART))


class Handgriff(QThread):
    """Eigener Faden, damit ein haengendes taskkill die Oberflaeche
    nicht einfriert. Dauert normalerweise Millisekunden."""

    antwort = Signal(str)
    stoerung = Signal(str)

    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.text = text

    def run(self):
        try:
            ergebnis = erledige(self.text)
        except Exception as e:
            log("Hand: %s" % e, "error")
            self.stoerung.emit("Das hat nicht geklappt.")
            return
        if not ergebnis:
            self.stoerung.emit("Das habe ich nicht zuordnen können.")
            return
        self.antwort.emit(ergebnis)

# PATCH-MARKE umlaute-quelle


# PATCH-MARKE floskeln
# Hoeflichkeit ist keine Frage. Wer danke sagt, will keine Auskunft
# und schon gar keine Suche im Netz - er will ein kurzes Wort zurueck.
FLOSKELN = {
    "danke": ["Gern geschehen.", "Immer wieder gern.", "Kein Problem.",
              "Nichts zu danken."],
    "bitte": ["Gern.", "Klar."],
    "hallo": ["Hallo.", "Hi.", "Da bin ich."],
    "tschuess": ["Bis sp\u00e4ter.", "Tsch\u00fcss.", "Mach es gut."],
    "nacht": ["Gute Nacht.", "Schlaf gut."],
    "wiegehts": ["Alles bestens. Und bei dir?",
                 "Bei mir läuft alles. Was brauchst du?"],
    "lob": ["Freut mich.", "Danke dir.", "Das h\u00f6re ich gern."],
    # PATCH-MARKE: abschied-30-september
    "abschied": ["Gut.", "Bin still.", "Ist gut."],
}

# Diese Arten beenden das Zuhoeren sofort: kurze Antwort, danach
# wieder nur das Weckwort, kein Nachlauf. Hallo, Bitte, Wie gehts
# und Lob bleiben mitten im Gespraech moeglich, ohne es zu beenden.
ABSCHIEDS_ARTEN = frozenset(("danke", "tschuess", "nacht", "abschied"))

# Der ganze Satz muss die Floskel sein. Danke, wie wird das Wetter
# ist eine Wetterfrage - da darf die Floskel nicht gewinnen.
_FLOSKEL_SAETZE = {
    "danke": ("danke", "danke dir", "dankeschoen", "danke schoen",
              "vielen dank", "besten dank", "ich danke dir",
              "danke sehr", "merci", "dankeschön", "danke schön"),
    "bitte": ("bitte", "bitteschoen", "bitte schoen", "bittesch\u00f6n"),
    "hallo": ("hallo", "hi", "hey", "guten morgen", "guten tag",
              "guten abend", "moin", "servus"),
    "tschuess": ("tschuess", "tsch\u00fcss", "ciao", "bis spaeter",
                 "bis sp\u00e4ter", "auf wiedersehen", "bis dann"),
    "nacht": ("gute nacht", "schlaf gut", "nacht"),
    "wiegehts": ("wie geht es dir", "wie gehts dir", "wie geht es",
                 "wie gehts", "alles klar bei dir", "wie laeufts"),
    "lob": ("gut gemacht", "sehr gut", "prima", "super", "klasse",
            "das war gut", "perfekt", "toll"),
    # PATCH-MARKE: abschied-30-september
    "abschied": ("stopp", "stop", "halt", "abbrechen", "ruhe",
                 "das wars", "das war's"),
}


def _bereinigt(text):
    """Satzzeichen weg, klein, Weckwort weg.

    Das Weckwort steht oft mit im Satz, wenn beides in einem Zug
    gesprochen wurde, etwa beim Bedanken."""
    t = E.ohne_weckwort(text, am_ende=True).lower()
    for zeichen in ".,!?;:":
        t = t.replace(zeichen, " ")
    worte = [w for w in t.split()
             if w not in ("mal", "nochmal",
                          "auch", "dir", "ihnen") or w == "dir"]
    return " ".join(worte).strip()


def ist_floskel(text):
    """Wahr, wenn der ganze Satz nur Hoeflichkeit ist."""
    return _floskel_art(text) is not None


def ist_abschied(text):
    """Wahr, wenn der Satz eine der Floskeln ist, die das Zuhoeren
    sofort beenden: Danke, Tschuess, Gute Nacht, Stopp, Halt,
    Abbrechen, Ruhe, Das war's - auch mit dem Weckwort davor oder
    dahinter, das entfernt schon _bereinigt()."""
    return _floskel_art(text) in ABSCHIEDS_ARTEN


# PATCH-MARKE floskel-zerlegen
# Fuellwoerter, die zwischen Floskeln stehen duerfen, ohne dass
# der Satz dadurch Inhalt bekommt. Ja danke bleibt danke.
_FLOSKEL_FUELLER = (
    "ja", "nein", "ok", "okay", "so", "na", "und", "ach", "achso",
    "sehr", "echt", "wirklich", "schon", "aber", "doch", "halt",
)


def _floskel_phrasen():
    """Alle bekannten Floskelphrasen, laengste zuerst.

    Laengste zuerst, damit danke schoen als eine Phrase erkannt
    wird und nicht als danke mit dem Rest schoen."""
    liste = []
    for art, saetze in _FLOSKEL_SAETZE.items():
        for satz in saetze:
            liste.append((satz.split(), art))
    liste.sort(key=lambda p: len(p[0]), reverse=True)
    return liste


def _floskel_art(text):
    """Die Art der Floskel, oder None wenn der Satz Inhalt hat.

    PATCH-MARKE floskel-zerlegen
    Frueher wurde der ganze Satz mit einer Liste verglichen. Sehr
    gut. Danke. stand dort nicht und landete deshalb bei Gemini -
    mit Wartesatz davor. Jetzt wird der Satz zerlegt: Besteht er
    restlos aus Floskeln und Fuellwoertern, ist er Hoeflichkeit.
    Bleibt ein inhaltliches Wort uebrig, ist er es nicht.

    Zurueck kommt die Art der letzten gefundenen Floskel. Bei
    danke tschuess ist die Verabschiedung der Schlusspunkt, bei
    sehr gut danke der Dank."""
    sauber = _bereinigt(text)
    if not sauber:
        return None
    worte = sauber.split()
    # Eine Obergrenze bleibt: Wer sechs Woerter spricht, meint
    # in aller Regel mehr als Hoeflichkeit.
    if len(worte) > 6:
        return None

    phrasen = _floskel_phrasen()
    gefunden = []
    stelle = 0
    while stelle < len(worte):
        treffer = None
        for teile, art in phrasen:
            n = len(teile)
            if worte[stelle:stelle + n] == teile:
                treffer = (n, art)
                break
        if treffer:
            gefunden.append(treffer[1])
            stelle += treffer[0]
            continue
        if worte[stelle] in _FLOSKEL_FUELLER:
            stelle += 1
            continue
        # Ein Wort, das weder Floskel noch Fuellwort ist:
        # Der Satz hat Inhalt und gehoert nicht hierher.
        return None

    if not gefunden:
        return None
    return gefunden[-1]


def floskel_antwort(text):
    """Die kurze Antwort auf eine Floskel, oder None."""
    art = _floskel_art(text)
    if art is None:
        return None
    import random
    return random.choice(FLOSKELN[art])


# PATCH-MARKE fritzbox-anbinden
import re as _re

# Ruf Erika an, rufe die Awo an, waehle 030 4567.
_MUSTER_ANRUF = _re.compile(
    r"(?:ruf|rufe|w\u00e4hl|w\u00e4hle|waehl|waehle|telefonier\w*)\s+"
    r"(?:mal\s+|bitte\s+|die\s+|den\s+|das\s+)?"
    r"(?P<ziel>.+?)"
    r"(?:\s+an)?$", _re.IGNORECASE)

_ANRUF_WOERTER = ("ruf", "rufe", "w\u00e4hl", "w\u00e4hle", "waehl",
                  "waehle", "telefonier")


def ist_anruf(text):
    """Wahr, wenn jemand angerufen werden soll.

    Reine Erkennung ohne Wirkung - dieselbe Trennung wie bei
    ist_zeitbefehl. Wer nur pruefen will, darf nicht waehlen."""
    klein = (text or "").lower().strip()
    if not klein:
        return False
    erstes = klein.split()[0]
    if not any(erstes.startswith(w) for w in _ANRUF_WOERTER):
        return False
    return bool(_MUSTER_ANRUF.match(klein))


def _nummer_aus_text(text):
    """Eine gesprochene Ziffernfolge als Nummer.

    Whisper schreibt Telefonnummern mal mit Leerzeichen, mal ohne.
    Alles was keine Ziffer ist, faellt weg."""
    ziffern = _re.sub(r"[^\d]", "", text or "")
    return ziffern if len(ziffern) >= 3 else None


def anruf_ziel(text):
    """Sucht das Ziel im Telefonbuch. Liefert Name, Nummer
    und einen Satz. Gewaehlt wird nicht hier, sondern ueber
    den SIP-Dienst - die Waehlhilfe der Fritzbox verband
    immer zwei Telefone und war dafuer wertlos."""
    import assi_fritzbox as FRITZ
    treffer = _MUSTER_ANRUF.match((text or '').lower().strip())
    if not treffer:
        return None, None, 'Wen soll ich anrufen?'
    ziel = treffer.group('ziel').strip()
    if not ziel:
        return None, None, 'Wen soll ich anrufen?'

    nummer = _nummer_aus_text(ziel)
    if nummer:
        return None, nummer, ''

    gefunden = FRITZ.nummern_zu_name(ziel)
    if not gefunden:
        return (None, None,
                '%s finde ich nicht im Telefonbuch.'
                % ziel.capitalize())
    if len(gefunden) > 1:
        namen = ', '.join(n for n, _ in gefunden[:4])
        return (None, None,
                'Da habe ich mehrere: %s. Wen genau?' % namen)
    name, nummer = gefunden[0]
    return name, nummer, ''


def anruf_ausfuehren(text):
    """Sucht das Ziel und waehlt. Liefert den Satz zum Sprechen.

    Es wird nicht ueber den Rechner telefoniert: Die Fritzbox baut
    die Verbindung auf, danach klingelt das eigene Telefon."""
    import assi_fritzbox as FRITZ
    treffer = _MUSTER_ANRUF.match((text or "").lower().strip())
    if not treffer:
        return "Wen soll ich anrufen?"
    ziel = treffer.group("ziel").strip()
    if not ziel:
        return "Wen soll ich anrufen?"

    if not FRITZ.eingerichtet():
        return ("Die Fritzbox ist noch nicht eingerichtet. "
                "Trage das Kennwort in den Einstellungen ein.")

    # Erst als Nummer versuchen, dann als Name.
    nummer = _nummer_aus_text(ziel)
    if nummer:
        ok, satz = FRITZ.anrufen(nummer)
        if ok:
            return "Ich rufe %s an. %s" % (" ".join(nummer), satz)
        return satz

    gefunden = FRITZ.nummern_zu_name(ziel)
    if not gefunden:
        return "%s finde ich nicht im Telefonbuch." % ziel.capitalize()
    if len(gefunden) > 1:
        namen = ", ".join(n for n, _ in gefunden[:4])
        return ("Da habe ich mehrere: %s. Wen genau?" % namen)

    name, nummer = gefunden[0]
    ok, satz = FRITZ.anrufen(nummer)
    if ok:
        # Der Name wird laut wiederholt, bevor gewaehlt wird. Wer
        # nicht sehen kann wen er anruft, soll es hoeren.
        return "Ich rufe %s an. %s" % (name, satz)
    return satz
