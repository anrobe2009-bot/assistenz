"""Assistenz - Internetradio.

WAS HIER STEHT

Befehle erkennen (spiel Radio Koeln, Radio aus, leiser ...), Sender
aufloesen (Lieblinge, Zwischenspeicher, radio-browser.info) und das
Abspielen mit mpv. Alles ohne Qt, damit es sich mit Attrappen pruefen
laesst; die Anbindung an das Hauptfenster steht in assi.py.

REGELN

- Kein Radio von selbst: Beim Start passiert nichts. Auch nach einem
  Anruf geht es nicht von allein wieder an, nur auf Zuruf.
- Die Wiedergabe geht ueber die Echo-Senke (assi_echo), wie die uebrige
  Stimme. So zieht die Echounterdrueckung das Radio aus dem Mikrofon,
  und das Weckwort kann es unterbrechen.
- Waehrend die Assistenz zuhoert, denkt oder spricht, wird das Radio auf etwa
  20 Prozent geduckt (ueber den IPC-Anschluss von mpv), danach wieder
  normal.
- Ein Sender, der nicht startet, wird aus dem Zwischenspeicher
  geworfen.
- Jeder Fehler steht im Log (Modul logging und assi_fehler.log), nie
  mit Adressen von Personen; Senderadressen sind oeffentlich.
"""

import json
import logging
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

import assi_einstellungen as E

LOG = logging.getLogger("assi_radio")

ORDNER = os.path.dirname(os.path.abspath(__file__))
SENDERLISTE = os.path.join(ORDNER, "senderliste.json")
ZUSTAND = os.path.join(ORDNER, "radio_zustand.json")

LAUTSTAERKE_VORGABE = 60
LAUTSTAERKE_SCHRITT = 10
LAUTSTAERKE_MIN = 10
LAUTSTAERKE_MAX = 100
DUCKING = 0.2

DNS_NAME = "all.api.radio-browser.info"
RUECKFALL_SERVER = ("de1.api.radio-browser.info",
                    "de2.api.radio-browser.info",
                    "nl1.api.radio-browser.info",
                    "at1.api.radio-browser.info")
USER_AGENT = "Assistenz-Radio/1.0"
NETZ_FRIST = 6


def _log(text, stufe="info"):
    getattr(LOG, stufe)(text)
    try:
        from assi_ohr import log
        log("Radio: " + text, stufe)
    except Exception:
        pass


# ---------------------------------------------------------------------
# Befehle
# ---------------------------------------------------------------------

def normalisieren(text):
    """Klein, Umlaute als ae/oe/ue/ss, nur Buchstaben, Ziffern, Leerzeichen."""
    klein = (text or "").lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"),
                     ("ß", "ss")):
        klein = klein.replace(alt, neu)
    klein = re.sub(r"[^a-z0-9 ]+", " ", klein)
    return re.sub(r"\s+", " ", klein).strip()


_VORSPANN = r"^(?:bitte )?(?:kannst du )?"
# Woerter hinter "spiel", die kein Sender sind.
_KEIN_SENDER = {
    "musik", "ein lied", "lied", "ein video", "video", "hoerbuch",
    "ein hoerbuch", "meditation", "ein spiel", "schach", "mal",
    "etwas", "was", "irgendwas", "ein lied vor", "die musik",
    "das lied", "den song", "ein lied ab", "mir was vor",
}


def befehl_erkennen(text, laeuft=False):
    """Ein Radiobefehl oder None. Rueckgabe (art, sender).

    art: spielen (sender gesetzt), an, aus, leiser, lauter, welcher.
    Wirkt nur bei "spiel ...", "Radio ..." oder - bei laufendem
    Radio - bei den kurzen Woertern Stopp, Aus, Leiser, Lauter."""
    n = normalisieren(E.ohne_weckwort(text, anrede=True))
    if not n:
        return None
    n = re.sub(_VORSPANN, "", n).strip()
    if not n:
        return None
    woerter = n.split()

    # Welcher Sender laeuft?
    if re.search(r"\b(welcher|was fuer ein) sender\b", n) or \
            re.search(r"\bwas laeuft (gerade )?(im radio|da)\b", n):
        return ("welcher", "")
    if laeuft and re.search(r"\bwas laeuft\b", n):
        return ("welcher", "")

    # Aus
    if re.search(r"\bradio (aus|ausschalten|ausmachen|stopp|stop|beenden|"
                 r"abschalten)\b", n) or \
            re.search(r"\b(schalt|schalte|mach|mache|stell|stelle) (das |den )?"
                      r"radio (aus|ab)\b", n) or \
            re.search(r"\bradio aus\b", n):
        return ("aus", "")
    if laeuft and n in ("stopp", "stop", "aus", "ausmachen", "ausschalten",
                        "mach aus", "mach es aus", "halt", "ruhe",
                        "musik aus", "mach die musik aus", "stopp radio"):
        return ("aus", "")

    # Lauter, leiser
    if re.search(r"\bradio (leiser|lauter)\b", n) or \
            re.search(r"\b(leiser|lauter) (das )?radio\b", n):
        return ("leiser" if "leiser" in n else "lauter", "")
    if laeuft and n in ("leiser", "lauter", "etwas leiser", "etwas lauter",
                        "bisschen leiser", "bisschen lauter",
                        "ein bisschen leiser", "ein bisschen lauter",
                        "mach leiser", "mach lauter", "leiser bitte",
                        "lauter bitte", "mach es leiser", "mach es lauter",
                        "mach das leiser", "mach das lauter"):
        return ("leiser" if "leiser" in n else "lauter", "")

    # An (letzter Sender)
    if re.search(r"^(?:mach|mache|schalt|schalte|stell|stelle)"
                 r"(?: mir| uns)? (?:das |den )?radio (?:an|ein)$", n) or \
            n in ("radio an", "radio einschalten", "radio anmachen",
                  "radio anschalten", "radio spielen", "spiel radio",
                  "spiel das radio", "spiel mal radio", "spiel mir radio",
                  "spiele radio", "radio", "radio bitte", "radio an bitte",
                  "radio ein", "mach radio an bitte"):
        return ("an", "")

    # spiel <Sender>
    treffer = re.match(
        r"^(?:spiel|spiele|spielt|spiel doch)(?: mir| uns| mal| doch| bitte)*"
        r" (.+)$", n)
    if treffer:
        sender = treffer.group(1).strip()
        sender = re.sub(r" (bitte|mal|doch|ab|vor|an)$", "", sender).strip()
        sender = re.sub(r"^(?:den |die |das |dem |ein |einen )?"
                        r"(?:sender |radiosender )", "", sender).strip()
        if sender in _KEIN_SENDER or not sender:
            return None
        if sender in ("radio", "das radio"):
            return ("an", "")
        return ("spielen", sender)

    # hoer <Sender>, mach <Sender> an (nur mit dem Wort Radio)
    treffer = re.match(r"^(?:hoer|hoere|schalt|schalte|mach|mache)"
                       r"(?: mir| uns)? (?:das )?(radio .+?)(?: an| ein)?$", n)
    if treffer:
        return ("spielen", treffer.group(1).strip())
    treffer = re.match(r"^(?:ich moechte|ich will|ich moecht) "
                       r"(radio .+?)(?: hoeren)?$", n)
    if treffer:
        return ("spielen", treffer.group(1).strip())
    return None


# ---------------------------------------------------------------------
# Senderaufloesung
# ---------------------------------------------------------------------

def _json_lesen(pfad, vorgabe):
    try:
        with open(pfad, "r", encoding="utf-8") as datei:
            daten = json.load(datei)
        return daten if isinstance(daten, type(vorgabe)) else vorgabe
    except FileNotFoundError:
        return vorgabe
    except Exception as fehler:
        _log("%s nicht lesbar: %s" % (os.path.basename(pfad),
                                      type(fehler).__name__), "warning")
        return vorgabe


def _json_schreiben(pfad, daten):
    try:
        zwischen = pfad + ".neu"
        with open(zwischen, "w", encoding="utf-8") as datei:
            json.dump(daten, datei, ensure_ascii=False, indent=1)
        os.replace(zwischen, pfad)
        return True
    except Exception as fehler:
        _log("%s nicht schreibbar: %s" % (os.path.basename(pfad),
                                          type(fehler).__name__), "error")
        return False


def cache_holen(anfrage, pfad=None):
    """Ein gespeicherter Treffer zur Anfrage, oder None."""
    liste = _json_lesen(pfad or SENDERLISTE, {})
    eintrag = liste.get(normalisieren(anfrage))
    if isinstance(eintrag, dict) and eintrag.get("url"):
        return eintrag
    return None


def cache_merken(anfrage, sender, pfad=None):
    pfad = pfad or SENDERLISTE
    liste = _json_lesen(pfad, {})
    liste[normalisieren(anfrage)] = {
        "name": sender.get("name", ""),
        "url": sender.get("url", ""),
        "bitrate": sender.get("bitrate", 0),
        "zeit": int(time.time()),
    }
    return _json_schreiben(pfad, liste)


def cache_vergessen(anfrage, pfad=None):
    pfad = pfad or SENDERLISTE
    liste = _json_lesen(pfad, {})
    if liste.pop(normalisieren(anfrage), None) is not None:
        _json_schreiben(pfad, liste)


def lieblinge_laden():
    """Die Lieblingssender aus den Einstellungen: [{name, url}]."""
    try:
        import assi_einstellungen as E
        roh = (E.lade_einstellungen().get("radio") or {}).get("lieblinge")
    except Exception as fehler:
        _log("Lieblingssender: %s" % type(fehler).__name__, "warning")
        return []
    ergebnis = []
    for eintrag in roh or []:
        # Diktierte Namen kommen oft mit Satzzeichen am Ende an
        # (Radio Koeln.): Sie gehoeren nicht zum Namen.
        name = str(eintrag.get("name") or "").strip(" .,;:!?") \
            if isinstance(eintrag, dict) else ""
        if name:
            ergebnis.append({"name": name,
                             "url": str(eintrag.get("url") or "").strip()})
    return ergebnis


def liebling_finden(anfrage, lieblinge):
    """Der Liebling, der zur Anfrage passt: gleicher Name zuerst, dann
    ein Name, der alle Woerter der Anfrage enthaelt."""
    a = normalisieren(anfrage)
    if not a:
        return None
    for eintrag in lieblinge:
        if normalisieren(eintrag["name"]) == a:
            return eintrag
    worte = a.split()
    for eintrag in lieblinge:
        n = normalisieren(eintrag["name"])
        if all(w in n.split() for w in worte):
            return eintrag
    return None


def _http_json(url, frist=NETZ_FRIST):
    anfrage = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT,
                      "Accept": "application/json"})
    with urllib.request.urlopen(anfrage, timeout=frist) as antwort:
        return json.loads(antwort.read().decode("utf-8", "replace"))


def server_liste():
    """Server von radio-browser.info: erst per DNS der Sammelname, dann
    die Rueckfallliste. Jeder Eintrag ist ein Hostname."""
    namen = []
    try:
        _, _, adressen = socket.gethostbyname_ex(DNS_NAME)
        for adresse in adressen:
            try:
                name = socket.gethostbyaddr(adresse)[0]
                if name and name not in namen:
                    namen.append(name)
            except Exception:
                continue
    except Exception as fehler:
        _log("DNS fuer radio-browser: %s" % type(fehler).__name__, "warning")
    for name in RUECKFALL_SERVER:
        if name not in namen:
            namen.append(name)
    return namen


def punkte(anfrage, eintrag):
    """Wie gut ein Treffer zur Anfrage passt. Gleicher Name vor
    enthaltenem Namen, dann Land Deutschland, dann Stimmen, dann
    Bitrate."""
    a = normalisieren(anfrage)
    n = normalisieren(eintrag.get("name"))
    worte = a.split()
    gleich = 1 if n == a else 0
    beginnt = 1 if n.startswith(a) else 0
    alle = 1 if worte and all(w in n.split() for w in worte) else 0
    de = 1 if str(eintrag.get("countrycode") or "").upper() == "DE" else 0
    try:
        stimmen = int(eintrag.get("votes") or 0)
    except Exception:
        stimmen = 0
    try:
        bitrate = int(eintrag.get("bitrate") or 0)
    except Exception:
        bitrate = 0
    return (gleich, alle, beginnt, de, stimmen, bitrate)


def treffer_waehlen(anfrage, eintraege):
    """Der beste brauchbare Treffer als {name, url, bitrate}, oder None.
    Unbrauchbar: nicht geprueft ok, keine Adresse, ohne die Woerter der
    Anfrage im Namen."""
    a = normalisieren(anfrage)
    worte = a.split()
    kandidaten = []
    for eintrag in eintraege or []:
        if not isinstance(eintrag, dict):
            continue
        url = eintrag.get("url_resolved") or eintrag.get("url") or ""
        if not url.startswith(("http://", "https://")):
            continue
        if str(eintrag.get("lastcheckok", 1)) in ("0", "False"):
            continue
        n = normalisieren(eintrag.get("name"))
        if worte and not all(w in n for w in worte):
            continue
        kandidaten.append((punkte(anfrage, eintrag), eintrag, url))
    if not kandidaten:
        return None
    kandidaten.sort(key=lambda k: k[0], reverse=True)
    _, eintrag, url = kandidaten[0]
    try:
        bitrate = int(eintrag.get("bitrate") or 0)
    except Exception:
        bitrate = 0
    return {"name": str(eintrag.get("name") or "").strip(), "url": url,
            "bitrate": bitrate}


def netz_suche(anfrage, abruf=_http_json, server=None):
    """Sucht im Verzeichnis. Deutschland zuerst, dann weltweit. Wirft
    OSError, wenn kein Server antwortet (kein Netz); gibt sonst den
    besten Treffer oder None zurueck."""
    server = server if server is not None else server_liste()
    ersetzt = anfrage.replace("ä", "ae").replace("ö", "oe") \
        .replace("ü", "ue")
    namen = [anfrage] + ([ersetzt] if ersetzt != anfrage else [])
    letzter_fehler = None
    for host in server:
        try:
            for land in ("DE", ""):
                for name in namen:
                    parameter = {"name": name, "hidebroken": "true",
                                 "order": "votes", "reverse": "true",
                                 "limit": "30"}
                    if land:
                        parameter["countrycode"] = land
                    url = "https://%s/json/stations/search?%s" % (
                        host, urllib.parse.urlencode(parameter))
                    treffer = treffer_waehlen(anfrage, abruf(url))
                    if treffer:
                        return treffer
            return None          # Server antwortet, aber nichts gefunden
        except Exception as fehler:
            letzter_fehler = fehler
            _log("radio-browser %s: %s" % (host, type(fehler).__name__),
                 "warning")
            continue
    raise OSError("kein Server erreichbar: %s" % (
        type(letzter_fehler).__name__ if letzter_fehler else "keiner"))


def aufloesen(anfrage, lieblinge=None, cache_pfad=None, suche=None):
    """Sender zur Anfrage: Lieblinge, Zwischenspeicher, Verzeichnis.

    Rueckgabe: {"name", "url", "bitrate", "quelle"} oder None. Wirft
    OSError, wenn das Verzeichnis nicht erreichbar war."""
    lieblinge = lieblinge if lieblinge is not None else lieblinge_laden()
    liebling = liebling_finden(anfrage, lieblinge)
    if liebling and liebling.get("url"):
        return {"name": liebling["name"], "url": liebling["url"],
                "bitrate": 0, "quelle": "liebling"}
    such = liebling["name"] if liebling else anfrage
    gemerkt = cache_holen(such, cache_pfad)
    if gemerkt:
        return {"name": gemerkt["name"], "url": gemerkt["url"],
                "bitrate": gemerkt.get("bitrate", 0), "quelle": "speicher"}
    treffer = (suche or netz_suche)(such)
    if treffer:
        cache_merken(such, treffer, cache_pfad)
        treffer = dict(treffer, quelle="netz")
    return treffer


# ---------------------------------------------------------------------
# Wiedergabe
# ---------------------------------------------------------------------

def _prctl_tod():
    """Im Kindprozess: stirbt der Vater, stirbt mpv mit (nur Linux)."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, 15)
    except Exception:
        pass


class Radio:
    """Ein mpv-Prozess, seine Lautstaerke und der letzte Sender."""

    def __init__(self, popen=subprocess.Popen, zustand_pfad=None,
                 ipc_senden=None, umgebung=None, uhr=time.time):
        self._popen = popen
        self._zustand_pfad = zustand_pfad or ZUSTAND
        self._ipc_senden_fn = ipc_senden or self._ipc_senden
        self._umgebung = umgebung
        self._uhr = uhr
        self.prozess = None
        self.sender = None            # {"name", "url", "anfrage"}
        self.gestartet = 0.0
        self.geduckt = False
        daten = _json_lesen(self._zustand_pfad, {})
        try:
            self.lautstaerke = int(daten.get("lautstaerke",
                                             LAUTSTAERKE_VORGABE))
        except Exception:
            self.lautstaerke = LAUTSTAERKE_VORGABE
        self.lautstaerke = max(LAUTSTAERKE_MIN,
                               min(LAUTSTAERKE_MAX, self.lautstaerke))
        letzter = daten.get("letzter")
        self.letzter = letzter if isinstance(letzter, dict) \
            and letzter.get("url") else None
        self._ipc = os.path.join(tempfile.gettempdir(),
                                 "assi_radio_%d.sock" % os.getpid())

    # --- Zustand ---

    def laeuft(self):
        return bool(self.prozess is not None and self.prozess.poll() is None)

    def _speichern(self):
        _json_schreiben(self._zustand_pfad, {
            "lautstaerke": self.lautstaerke,
            "letzter": self.letzter})

    def _effektiv(self):
        wert = self.lautstaerke * (DUCKING if self.geduckt else 1.0)
        return int(round(wert))

    # --- mpv ---

    def befehl(self, url):
        argumente = ["mpv", "--no-config", "--no-terminal", "--no-video",
                     "--really-quiet", "--audio-display=no",
                     "--force-window=no", "--load-scripts=no",
                     "--volume=%d" % self._effektiv(),
                     "--cache=yes", "--network-timeout=10"]
        if sys.platform.startswith("linux"):
            argumente.append("--input-ipc-server=%s" % self._ipc)
        argumente.append(url)
        return argumente

    def _umgebung_holen(self):
        if self._umgebung is not None:
            return self._umgebung() if callable(self._umgebung) \
                else self._umgebung
        try:
            import assi_echo
            return assi_echo.wiedergabe_umgebung()
        except Exception:
            return dict(os.environ)

    def starten(self, name, url, anfrage=""):
        """Spielt einen Sender. Ein laufender wird vorher beendet."""
        self.stoppen("neuer Sender")
        try:
            kwargs = {}
            if sys.platform.startswith("linux"):
                kwargs["preexec_fn"] = _prctl_tod
            self.prozess = self._popen(
                self.befehl(url), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=self._umgebung_holen(), **kwargs)
        except Exception as fehler:
            self.prozess = None
            _log("mpv startet nicht: %s" % type(fehler).__name__, "error")
            return False
        self.sender = {"name": name, "url": url, "anfrage": anfrage}
        self.letzter = {"name": name, "url": url, "anfrage": anfrage}
        self.gestartet = self._uhr()
        self._speichern()
        _log("spielt %s" % name)
        return True

    def stoppen(self, grund=""):
        """Beendet die Wiedergabe. Der letzte Sender bleibt gemerkt."""
        prozess, self.prozess = self.prozess, None
        war = prozess is not None and prozess.poll() is None
        if prozess is not None:
            try:
                if prozess.poll() is None:
                    prozess.terminate()
                    try:
                        prozess.wait(timeout=1.5)
                    except Exception:
                        prozess.kill()
            except Exception as fehler:
                _log("mpv beenden: %s" % type(fehler).__name__, "warning")
        self.sender = None
        self.geduckt = False
        try:
            if os.path.exists(self._ipc):
                os.remove(self._ipc)
        except Exception:
            pass
        if war:
            _log("Radio gestoppt (%s)" % (grund or "ohne Grund"))
        return war

    def fruehes_ende(self, sekunden=6):
        """Ist mpv kurz nach dem Start schon wieder beendet? Dann
        ging der Sender nicht."""
        if self.prozess is None or self.sender is None:
            return False
        return self.prozess.poll() is not None and \
            (self._uhr() - self.gestartet) < sekunden

    # --- Lautstaerke ---

    def _ipc_senden(self, befehl):
        if not sys.platform.startswith("linux"):
            return False
        try:
            klient = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            klient.settimeout(0.5)
            klient.connect(self._ipc)
            klient.sendall((json.dumps({"command": befehl}) + "\n").encode())
            klient.close()
            return True
        except Exception as fehler:
            _log("mpv-Anschluss: %s" % type(fehler).__name__, "warning")
            return False

    def _anwenden(self):
        if self.laeuft():
            self._ipc_senden_fn(["set_property", "volume", self._effektiv()])

    def duecken(self, an):
        """Die Assistenz hoert oder spricht: Radio auf etwa 20 Prozent."""
        an = bool(an)
        if an == self.geduckt:
            return
        self.geduckt = an
        self._anwenden()

    def lauter(self):
        self.lautstaerke = min(LAUTSTAERKE_MAX,
                               self.lautstaerke + LAUTSTAERKE_SCHRITT)
        self._speichern()
        self._anwenden()
        return self.lautstaerke

    def leiser(self):
        self.lautstaerke = max(LAUTSTAERKE_MIN,
                               self.lautstaerke - LAUTSTAERKE_SCHRITT)
        self._speichern()
        self._anwenden()
        return self.lautstaerke
