"""Assistenz - der Browser als Werkzeug.

Block 21 wollte das schon einmal, ist aber nie angekommen - Block
46 wiederholt den Auftrag. Der Benutzer soll eine Internetseite nennen
oder ein Anliegen schildern und sie im Standardbrowser vor sich
haben, ohne selbst zu tippen oder zu klicken.

DREI WERKZEUGE, EINE GRENZE

webseite_oeffnen bringt den Benutzer zu einer Seite - direkt, wenn das
Modell die Adresse sicher kennt, sonst ueber eine Suche nach der
passendsten offiziellen Seite. datei_herunterladen laedt ein
Dokument in die Downloads. seite_schliessen macht das zuletzt
geoeffnete Fenster wieder zu.

Was keines von ihnen tut: sich irgendwo anmelden, ein Kennwort
eintippen, etwas kaufen oder kuendigen. Sie bringen den Benutzer bis zur
richtigen Seite - den Rest macht er selbst, mit seinem eigenen
Screenreader.

DIE FREIGABE ENTSCHEIDET

Ohne die Freigabe Internet und Browser (Einstellungen, Bereich
Freigaben) ruehrt keines dieser Werkzeuge das Netz an. Anders als
die uebrigen acht Freigaben, die bislang nur eine Absicht
speichern, sperrt diese hier wirklich - ein Assistent, der ohne
Erlaubnis im Netz unterwegs ist, waere die schlechtere Wahl.

WARUM EIN EIGENER BROWSERSTART, NICHT WEBBROWSER.OPEN

Chrom-basierte Browser (Edge, Chrome und Verwandte) laufen als
eine einzige Instanz. Ein zweiter Start meldet der laufenden nur,
eine neue Seite zu oeffnen, und beendet sich selbst - der
Rueckgabewert von subprocess waere nutzlos. --new-window erzwingt
trotzdem ein echtes, eigenes Fenster mit eigenem Fenstergriff.
Darueber laesst sich genau dieses eine Fenster wiederfinden und
spaeter schliessen, ohne andere Fenster oder Tabs zu beruehren.
Kennt dieser Code den Standardbrowser nicht oder ist es keiner der
bekannten, oeffnet os.startfile die Seite trotzdem - nur weiss
seite_schliessen dann ehrlich, dass sie nichts sicher schliessen
kann.
"""

import ctypes
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
import urllib.error
from ctypes import wintypes

import assi_werkzeuge as WERKZEUGE
from assi_einstellungen import freigabe, lade_env

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


GEMINI_ADRESSE = ("https://generativelanguage.googleapis.com/"
                  "v1beta/models/gemini-2.5-flash:generateContent")

SUCH_AUFTRAG = """\
Finde im Internet die eine offizielle Internetseite, die am \
besten zu dieser Absicht passt: %s

Bevorzuge immer die offizielle Seite des Anbieters selbst, nicht \
einen Vergleichsdienst, ein Forum oder einen Nachrichtenartikel. \
Geht es um eine Kuendigung, eine Kontoaenderung oder etwas \
Aehnliches, suche direkt die passende Hilfe- oder Kontoseite \
dafuer, nicht nur die Startseite.

Antworte in genau diesem Aufbau, zwei Zeilen, sonst nichts:
ADRESSE: die vollstaendige Internetadresse mit https
SATZ: ein kurzer Satz in gesprochenem Deutsch, was auf dieser \
Seite zu tun ist

Findest du nichts Passendes, schreibe in die erste Zeile \
ADRESSE: nichts gefunden."""

# Downloads liegt hier auch schon fest, fuer die Kachel, die den
# Ordner im Explorer oeffnet - derselbe Ort, keine zweite Quelle.
def _download_ordner():
    ordner = os.path.join(os.path.expanduser("~"), "Downloads")
    try:
        os.makedirs(ordner, exist_ok=True)
    except Exception:
        pass
    return ordner


def _frei():
    """Ob die Freigabe Internet und Browser gesetzt ist. Fehlt sie
    oder laesst sie sich nicht lesen, gilt zu - ein Werkzeug, das im
    Zweifel ins Netz geht, waere die falsche Seite des Irrtums."""
    try:
        return bool(freigabe("internet"))
    except Exception:
        return False


def _gesperrt():
    return {"daten": {"fehler": ("Dafuer fehlt die Freigabe Internet "
                                 "und Browser. Sie steht in den "
                                 "Einstellungen, Bereich Freigaben, "
                                 "und ist dort abgeschaltet.")},
            "anzeige": None}


def _http_pruefen(adresse):
    """Nur http und https. file:// oder aehnliches oeffnet hier nichts."""
    teile = urllib.parse.urlsplit(adresse)
    return teile.scheme in ("http", "https") and bool(teile.netloc)


# ------------------------------------------------ Standardbrowser

# Bekannte Chrom-Browser und ihr Schalter fuer ein eigenes Fenster.
# Firefox bekommt denselben Schalter mit einem Strich statt zweien -
# auch dort entsteht damit ein echtes neues Fenster, kein Tab in
# einem bestehenden.
_NEUES_FENSTER = {
    "msedge.exe": "--new-window",
    "chrome.exe": "--new-window",
    "brave.exe": "--new-window",
    "vivaldi.exe": "--new-window",
    "opera.exe": "--new-window",
    "chromium.exe": "--new-window",
    "firefox.exe": "-new-window",
}


def _standardbrowser():
    """Pfad zum Standardbrowser und sein Schalter fuer ein neues
    Fenster, oder (None, None), wenn er nicht ermittelt werden kann
    oder keiner der bekannten ist."""
    try:
        import winreg
        with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer"
                r"\FileExts\.html\UserChoice") as schluessel:
            progid = winreg.QueryValueEx(schluessel, "ProgId")[0]
        with winreg.OpenKey(
                winreg.HKEY_CLASSES_ROOT,
                r"%s\shell\open\command" % progid) as schluessel:
            befehl = winreg.QueryValueEx(schluessel, None)[0]
    except Exception as e:
        log("Standardbrowser nicht ermittelt: %s" % e, "warning")
        return None, None

    treffer = re.match(r'\s*"([^"]+)"', befehl or "")
    pfad = treffer.group(1) if treffer else (befehl or "").split()[0]
    if not pfad or not os.path.isfile(pfad):
        return None, None
    basisname = os.path.basename(pfad).lower()
    schalter = _NEUES_FENSTER.get(basisname)
    if not schalter:
        return None, None
    return pfad, schalter


# ------------------------------------------------ Fenster wiederfinden

# Fenstergriffe gibt es nur unter Windows. Unter Linux bleibt
# _user32 leer, der Import laeuft trotzdem durch.
_user32 = ctypes.windll.user32 if os.name == "nt" else None
WM_CLOSE = 0x0010

# Das zuletzt selbst geoeffnete Fenster, damit seite_schliessen
# weiss, was gemeint ist. Nur ein einziges - der Benutzer schliesst, was
# gerade eben aufging, nicht ein beliebiges frueheres.
_letztes_fenster = None


def _fenster_von_prozessen(basisname):
    """Alle sichtbaren Top-Level-Fenster von Prozessen mit diesem
    Dateinamen, etwa msedge.exe."""
    if _user32 is None:
        return set()
    try:
        import psutil
        pids = {p.info["pid"] for p in
                psutil.process_iter(["pid", "name"])
                if (p.info.get("name") or "").lower() == basisname}
    except Exception as e:
        log("Prozessliste: %s" % e, "warning")
        return set()
    if not pids:
        return set()

    treffer = set()
    EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                  wintypes.LPARAM)

    def _pruefen(hwnd, _lparam):
        if not _user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            treffer.add(hwnd)
        return True

    _user32.EnumWindows(EnumProc(_pruefen), 0)
    return treffer


def _seite_oeffnen(adresse):
    """Oeffnet die Adresse im Standardbrowser. Gelingt es, ueber
    einen eigenen Browserstart ein neues Fenster zu erkennen, wird
    es fuer seite_schliessen gemerkt - sonst bleibt die Seite trotzdem
    offen, nur ohne die Moeglichkeit, sie gezielt wieder zuzumachen."""
    global _letztes_fenster
    _letztes_fenster = None

    pfad, schalter = _standardbrowser()
    if not pfad:
        try:
            os.startfile(adresse)
        except Exception as e:
            return False, str(e)
        return True, None

    basisname = os.path.basename(pfad).lower()
    vorher = _fenster_von_prozessen(basisname)
    try:
        subprocess.Popen([pfad, schalter, adresse])
    except Exception as e:
        log("Browser starten: %s" % e, "warning")
        try:
            os.startfile(adresse)
        except Exception as e2:
            return False, str(e2)
        return True, None

    # Bis zu vier Sekunden abwarten, bis das neue Fenster auftaucht -
    # ein frischer Browserstart braucht einen Moment.
    ende = time.time() + 4.0
    neu = None
    while time.time() < ende:
        time.sleep(0.25)
        zusatz = _fenster_von_prozessen(basisname) - vorher
        if zusatz:
            neu = next(iter(zusatz))
            break
    _letztes_fenster = neu
    return True, None


# ------------------------------------------------ Suche nach der Seite

def _passende_seite(anliegen):
    """Fragt Gemini nach der einen passenden offiziellen Seite.
    Gibt (adresse, satz) zurueck, oder (None, fehlertext)."""
    werte = lade_env() or {}
    schluessel = (werte.get("GEMINI_API_KEY") or "").strip()
    if not schluessel:
        return None, "Für die Suche fehlt der Zugang."

    import json
    inhalt = {
        "contents": [{"role": "user",
                      "parts": [{"text": SUCH_AUFTRAG % anliegen}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"maxOutputTokens": 500, "temperature": 0.2},
    }
    anfrage = urllib.request.Request(
        GEMINI_ADRESSE,
        data=json.dumps(inhalt).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "x-goog-api-key": schluessel},
        method="POST")

    try:
        with urllib.request.urlopen(anfrage, timeout=45) as roh:
            ergebnis = json.loads(
                roh.read().decode("utf-8", errors="replace"))
    except Exception as e:
        log("Seitensuche: %s" % e, "error")
        return None, "Die Suche antwortet gerade nicht."

    text = ""
    for kandidat in ergebnis.get("candidates") or []:
        for teil in (kandidat.get("content") or {}).get("parts") or []:
            text += teil.get("text") or ""

    treffer_adresse = re.search(r"ADRESSE:\s*(\S+)", text)
    treffer_satz = re.search(r"SATZ:\s*(.+)", text)
    adresse = treffer_adresse.group(1).strip() if treffer_adresse else ""
    if not adresse or "nichts gefunden" in adresse.lower():
        return None, "Dazu habe ich keine passende Seite gefunden."
    if not _http_pruefen(adresse):
        return None, "Die gefundene Adresse war nicht brauchbar."
    satz = treffer_satz.group(1).strip() if treffer_satz else ""
    return adresse, satz


# ------------------------------------------------ Werkzeug: oeffnen

def _webseite(eingabe):
    if not _frei():
        return _gesperrt()

    adresse = (eingabe.get("adresse") or "").strip()
    suche = (eingabe.get("suche") or "").strip()

    satz = ""
    if not adresse:
        if not suche:
            return {"daten": {"fehler": "Es war weder eine Adresse "
                                        "noch ein Anliegen dabei."},
                    "anzeige": None}
        gefunden, rest = _passende_seite(suche)
        if not gefunden:
            return {"daten": {"fehler": rest}, "anzeige": None}
        adresse = gefunden
        satz = rest
    else:
        if not re.match(r"^https?://", adresse, re.IGNORECASE):
            adresse = "https://" + adresse
        if not _http_pruefen(adresse):
            return {"daten": {"fehler": "Diese Adresse ist nicht "
                                        "brauchbar."},
                    "anzeige": None}

    erfolg, fehler = _seite_oeffnen(adresse)
    if not erfolg:
        return {"daten": {"fehler": "Die Seite liess sich nicht "
                                    "oeffnen: %s" % fehler},
                "anzeige": None}

    log("Seite geoeffnet: %s" % adresse)
    return {"daten": {"geoeffnet": True, "adresse": adresse,
                      "hinweis": (satz or
                                  "Sag in einem Satz, welche Seite "
                                  "du geoeffnet hast.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "webseite_oeffnen",
    ("Öffnet eine Internetseite im Standardbrowser. Kennst du die "
     "offizielle Adresse sicher, trage sie in adresse ein - etwa "
     "bei öffne die Seite von der Sparkasse Musterstadt. Bist du unsicher "
     "oder soll die passendste offizielle Seite zu einem Anliegen "
     "gefunden werden, etwa eine Kündigungs- oder Hilfeseite, "
     "beschreibe es in suche; dann wird zuerst gesucht. Sag in "
     "deinem Begleitsatz, welche Seite du öffnest. Meldet dich dort "
     "nie an, gib kein Kennwort ein, kaufe und kündige nichts selbst "
     "- du bringst der Benutzer nur bis zur richtigen Seite."),
    {
        "type": "object",
        "properties": {
            "adresse": {
                "type": "string",
                "description": ("Die offizielle Internetadresse, "
                                "wenn du sie sicher kennst."),
            },
            "suche": {
                "type": "string",
                "description": ("Wonach gesucht werden soll, wenn "
                                "keine Adresse bekannt ist - das "
                                "Anliegen in eigenen Worten, etwa "
                                "Abo bei OpenAI kündigen."),
            },
        },
    },
    _webseite)


# ------------------------------------------------ Werkzeug: schliessen

def _schliessen(eingabe):
    global _letztes_fenster
    hwnd = _letztes_fenster
    if not hwnd or _user32 is None or not _user32.IsWindow(hwnd):
        return {"daten": {"geschlossen": False,
                          "hinweis": ("Ich kann nicht sicher sagen, "
                                      "welches Fenster gemeint ist, "
                                      "deshalb schließe ich nichts. "
                                      "Sag das offen.")},
                "anzeige": None}
    try:
        _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    except Exception as e:
        return {"daten": {"geschlossen": False,
                          "fehler": "Schließen scheiterte: %s" % e},
                "anzeige": None}
    _letztes_fenster = None
    return {"daten": {"geschlossen": True}, "anzeige": None}


WERKZEUGE.anmelden(
    "seite_schliessen",
    ("Schließt das Browserfenster, das zuletzt über webseite_oeffnen "
     "geöffnet wurde - nur wenn das technisch sicher möglich ist. "
     "Geht es nicht, sag das ehrlich statt so zu tun, als sei es "
     "geschehen."),
    {"type": "object", "properties": {}},
    _schliessen)


# ------------------------------------------------ Werkzeug: herunterladen

def _dateiname_aus(adresse, kopfzeilen, wunschname):
    """Der Dateiname: erst der Wunsch, dann Content-Disposition,
    dann der letzte Teil der Adresse, nie leer."""
    if wunschname:
        sauber = re.sub(r'[<>:"/\\|?*]', "", wunschname).strip()
        if sauber:
            return sauber

    angabe = kopfzeilen.get("Content-Disposition") or ""
    treffer = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?',
                        angabe)
    if treffer:
        name = urllib.parse.unquote(treffer.group(1).strip())
        name = re.sub(r'[<>:"/\\|?*]', "", name).strip()
        if name:
            return name

    pfad = urllib.parse.urlsplit(adresse).path
    name = os.path.basename(urllib.parse.unquote(pfad)).strip()
    name = re.sub(r'[<>:"/\\|?*]', "", name)
    return name or "Download"


def _freier_pfad(ordner, name):
    """Wie beim Ablegen: nicht ueberschreiben, sondern durchnummerieren."""
    pfad = os.path.join(ordner, name)
    if not os.path.exists(pfad):
        return pfad
    stamm, endung = os.path.splitext(name)
    for zahl in range(2, 100):
        pfad = os.path.join(ordner, "%s (%d)%s" % (stamm, zahl, endung))
        if not os.path.exists(pfad):
            return pfad
    return os.path.join(ordner, "%s (neu)%s" % (stamm, endung))


# Grenze gegen ausufernde Downloads. Ein Dokument, das der Benutzer
# unterwegs erwaehnt, ist damit laengst gedeckt - alles darueber
# ist wahrscheinlich kein einzelnes Dokument mehr.
_HOECHSTGROESSE = 40 * 1024 * 1024


def _herunterladen(eingabe):
    if not _frei():
        return _gesperrt()

    adresse = (eingabe.get("adresse") or "").strip()
    if not adresse:
        return {"daten": {"fehler": "Es war kein Link dabei."},
                "anzeige": None}
    if not re.match(r"^https?://", adresse, re.IGNORECASE):
        adresse = "https://" + adresse
    if not _http_pruefen(adresse):
        return {"daten": {"fehler": "Dieser Link ist nicht brauchbar."},
                "anzeige": None}

    anfrage = urllib.request.Request(
        adresse, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            kopfzeilen = dict(antwort.headers)
            laenge = antwort.headers.get("Content-Length")
            if laenge and int(laenge) > _HOECHSTGROESSE:
                return {"daten": {"fehler": "Die Datei ist zu groß "
                                            "für einen Download hier."},
                        "anzeige": None}

            name = _dateiname_aus(adresse, kopfzeilen,
                                  (eingabe.get("name") or "").strip())
            ordner = _download_ordner()
            pfad = _freier_pfad(ordner, name)

            gelesen = 0
            with open(pfad, "wb") as ziel:
                while True:
                    stueck = antwort.read(65536)
                    if not stueck:
                        break
                    gelesen += len(stueck)
                    if gelesen > _HOECHSTGROESSE:
                        ziel.close()
                        os.remove(pfad)
                        return {"daten": {"fehler": "Die Datei ist zu "
                                                    "groß für einen "
                                                    "Download hier."},
                                "anzeige": None}
                    ziel.write(stueck)
    except urllib.error.HTTPError as e:
        return {"daten": {"fehler": "Der Download antwortet mit "
                                    "Fehler %s." % e.code},
                "anzeige": None}
    except Exception as e:
        log("Download: %s" % e, "error")
        return {"daten": {"fehler": "Der Download hat nicht "
                                    "geklappt: %s" % e},
                "anzeige": None}

    log("Heruntergeladen: %s" % pfad)
    return {"daten": {"gespeichert": True,
                      "datei": os.path.basename(pfad),
                      "ordner": ordner,
                      "hinweis": ("Sag den Dateinamen und dass er in "
                                  "den Downloads liegt. Den ganzen "
                                  "Pfad vorzulesen wäre zu lang.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "datei_herunterladen",
    ("Lädt ein Dokument von einem direkten Link herunter, etwa ein "
     "PDF, in den Downloads-Ordner. Nur für einen Link, der direkt "
     "auf die Datei zeigt, nicht für eine gewöhnliche Webseite."),
    {
        "type": "object",
        "properties": {
            "adresse": {
                "type": "string",
                "description": "Der direkte Link auf das Dokument.",
            },
            "name": {
                "type": "string",
                "description": ("Gewünschter Dateiname mit Endung. "
                                "Weglassen übernimmt den Namen aus "
                                "dem Download."),
            },
        },
        "required": ["adresse"],
    },
    _herunterladen)


if __name__ == "__main__":
    print("Standardbrowser:", _standardbrowser())
    print("Freigabe Internet und Browser:", _frei())
