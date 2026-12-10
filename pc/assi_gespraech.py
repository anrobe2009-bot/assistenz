"""Assistenz - Gespraechsmodus und Pause per Sprache.

Weckwort und „Gespraech“: danach geht das Mikrofon nach jeder Antwort ohne
Weckwort wieder auf, bis "Ende", "danke, das war's" oder laengere Stille.
Weckwort und „Pause“: das Mikrofon geht aus; zurueck geht es ueber das
Taskleistenmenue, einen Linksklick auf das Symbol, F7 oder nach
"Jetzt zuhoeren" mit dem Sprachbefehl "Hoer wieder zu".

Reine Logik ohne Qt, damit sie ohne Fenster pruefbar ist. Vorbild ist
die Android-App (Gespraechsmodus.kt).
"""

import logging
import datetime
import re
import time
import unicodedata

import assi_einstellungen as E

LOG = logging.getLogger("assi_gespraech")

STILLE_SEK = 60.0

_START = {
    "gespraech", "gespraechsmodus", "gespraech starten",
    "gespraech beginnen", "gespraechsmodus an", "lass uns reden",
    "lass uns quatschen", "lass uns unterhalten", "lass uns plaudern",
    "lass uns ein gespraech fuehren", "unterhalte dich mit mir",
    "ich moechte mich unterhalten", "starte den gespraechsmodus",
    "starte gespraechsmodus", "gespraechsmodus starten",
}

_ENDE = {
    "tschuess", "tschues", "tschuss", "tschau", "ciao", "ade", "tschuessi",
    "auf wiedersehen", "wiedersehen", "bis spaeter", "bis dann", "ende",
    "gespraech beenden", "gespraech ende", "gespraech aus", "beenden",
    "genug", "das wars", "das war s", "das war es", "gespraechsmodus beenden",
    "gespraechsmodus aus", "schluss", "mach schluss", "gute nacht",
    "das war alles", "das ist alles",
}

_PAUSE = {
    "pause", "pausiere", "mach pause", "pause machen", "mikrofon aus",
    "hoer auf zuzuhoeren", "hoere auf zuzuhoeren", "hoer auf zu zuhoeren",
    "hoer mir nicht mehr zu", "hoere mir nicht mehr zu",
    "hoer nicht mehr zu", "hoere nicht mehr zu", "nicht mehr zuhoeren",
    "hoer jetzt auf zuzuhoeren", "pause bitte", "zuhoeren pausieren",
}

_FUELL = {"bitte", "danke", "ok", "okay", "dann", "also", "ja",
          "so", "mal", "jetzt"}


def norm(text):
    """Kleinschrift, Umlaute aufgeloest, ohne Satzzeichen."""
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"),
                 ("ß", "ss")):
        t = t.replace(a, b)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return " ".join(t.split())


def _kern(text):
    woerter = norm(E.ohne_weckwort(text, am_ende=True)).split()
    return " ".join(w for w in woerter if w not in _FUELL)


def ist_start(text):
    n = norm(text)
    k = _kern(text)
    if n in _START or k in _START:
        return True
    w = k.split()
    return (0 < len(w) <= 4
            and any(x in ("gespraech", "gespraechsmodus") for x in w)
            and not any(x in ("beenden", "aus", "ende", "stopp")
                        for x in w))


def ist_ende(text):
    n = norm(text)
    k = _kern(text)
    if n in _ENDE or k in _ENDE:
        return True
    # "danke, das war's" und Verwandte
    return k in ("tschuess danke", "danke tschuess") or k in _ENDE


def ist_pause(text):
    n = norm(text)
    k = _kern(text)
    return n in _PAUSE or k in _PAUSE


def ist_nicht_gemeint(text):
    return _kern(text) == "du warst nicht gemeint"


def ist_fortsetzen(text):
    return _kern(text) in ("pause beenden", "weiter zuhoeren",
                           "hoer wieder zu", "hoere wieder zu", "mikrofon an")



_NICHT_ZUHOEREN = re.compile(
    r"^hoer(?:e)?(?: mir| uns)?(?: mal| jetzt| bitte)* (.*?)\s*nicht (?:mehr )?zu$")

# Pause-Woerter, auch so, wie die Spracherkennung sie verhoert
# ("10 Minuten Pause" kam am 09.12.2026 als "10 Minuten Pause." an;
# der alte Ausloeser verlangte Pause am Satzanfang).
_PAUSEWOERTER = {"pause", "pausen", "pausiere", "pausieren", "pausier",
                 "pausiert", "paus", "bause", "pausa"}
# Nur mit Zeitangabe als Pause-Wort gelesen.
_PAUSE_NUR_MIT_ZEIT = {"paul", "pase", "pose", "pasa"}
_FUELL_PAUSE = {"mach", "mache", "machst", "machen", "mal", "jetzt",
                "bitte", "eine", "ne", "kleine", "kleinen", "fuer", "von",
                "ab", "noch", "dich", "mir", "uns", "zeit", "auf", "du",
                "kannst", "koenntest", "und", "so", "ein", "einmal",
                "ich", "moechte", "moechten", "brauche", "gerne", "gern",
                "will", "haette", "haetten"}
# "20-minuetige Pause" (Bindestrich ist schon zu Leerzeichen geworden).
_MINUETIG = {"minuetige", "minuetigen", "minuetiges", "minuetiger",
             "minuetig"}

_ZEIT_WOERTER = {"minute", "minuten", "min", "stunde", "stunden", "std",
                 "sekunde", "sekunden", "sek", "halbe", "halben", "halb",
                 "viertel", "dreiviertel", "viertelstunde",
                 "dreiviertelstunde", "anderthalb", "eineinhalb", "bis",
                 "uhr", "um", "in", "nach", "vor", "morgen", "frueh", "morgens", "abends",
                 "nachmittags", "vormittags", "fruehs"}

_EINER = {"ein": 1, "eins": 1, "eine": 1, "zwei": 2, "drei": 3, "vier": 4,
          "fuenf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9}
_TEENS = {"zehn": 10, "elf": 11, "zwoelf": 12, "dreizehn": 13,
          "vierzehn": 14, "fuenfzehn": 15, "sechzehn": 16,
          "siebzehn": 17, "achtzehn": 18, "neunzehn": 19}
_ZEHNER = {"zwanzig": 20, "dreissig": 30, "vierzig": 40, "fuenfzig": 50,
           "sechzig": 60}


def _zahlwort(wort):
    """Zahl zu einem Zahlwort (eins bis sechzig, auch zusammengesetzt wie
    fuenfundvierzig) oder None. Eingabe ist normalisiert (norm())."""
    if wort in _TEENS:
        return _TEENS[wort]
    if wort in _ZEHNER:
        return _ZEHNER[wort]
    if wort in _EINER and wort not in ("ein", "eine"):
        return _EINER[wort]
    if "und" in wort:
        a, _, z = wort.partition("und")
        if a in _EINER and z in _ZEHNER:
            return _ZEHNER[z] + _EINER[a]
    return None


def _ziffern(text):
    """Zahlwoerter durch Ziffern ersetzen, damit eine Dauer gelesen
    werden kann. 'ein', 'eine' bleiben (eine Stunde, eine halbe ...)."""
    teile = []
    for wort in text.split():
        zahl = _zahlwort(wort)
        teile.append(str(zahl) if zahl is not None else wort)
    return " ".join(teile)


def _zeit_lesen(rest, jetzt, lokale_uhr):
    """Sekunden aus 'zehn minuten', 'eine halbe stunde', 'bis 9 uhr'
    oder None."""
    import assi_alarme as A
    rest = _ziffern(rest)
    if re.search(r"\bbis\b", rest):
        nach = rest.split("bis", 1)[1].strip()
        if not nach:
            return None
        morgen = nach == "morgen" or nach.startswith("morgen ")
        if morgen:
            nach = nach.removeprefix("morgen").strip()
            if nach == "frueh":
                nach = "7 uhr"
            else:
                nach = nach.removeprefix("frueh ").strip()
        nach = nach.removeprefix("um ")
        bezug = jetzt.replace(hour=0, minute=0, second=0, microsecond=0)
        ziel = A.zeitpunkt("um " + nach, bezug)
        if ziel is None:
            return None
        ziel = jetzt.replace(hour=ziel.hour, minute=ziel.minute,
                              second=0, microsecond=0)
        if morgen or ziel <= jetzt:
            ziel += datetime.timedelta(days=1)
        if lokale_uhr:
            return ziel.timestamp() - jetzt.timestamp()
        return (ziel - jetzt).total_seconds()
    sek = A.dauer(rest)
    return int(sek) if sek else None


def pause_befehl(text, jetzt=None):
    """Erkennt Pause-Befehle wie die Android-App (Pausenbefehl.kt), aber
    mit dem Pause-Wort an beliebiger Stelle.

    Rueckgabe: None (kein Pausenbefehl, auch bei unlesbarer Zeit),
    ("offen", None) oder ("zeit", sekunden). "Pause bis 9 Uhr" wird in
    Sekunden bis zur naechsten solchen Uhrzeit umgerechnet."""
    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", r"\1 uhr \2", text or "")
    n = norm(E.ohne_weckwort(text, am_ende=True))
    lokale_uhr = jetzt is None
    jetzt = jetzt or datetime.datetime.now()
    try:
        treffer = _NICHT_ZUHOEREN.match(n)
        if treffer and treffer.group(1).strip():
            sek = _zeit_lesen(treffer.group(1).strip(), jetzt, lokale_uhr)
            return ("zeit", sek) if sek else None
        woerter = n.split()
        stelle = next((i for i, w in enumerate(woerter)
                       if w in _PAUSEWOERTER), None)
        mit_zeit_nur = False
        if stelle is None:
            stelle = next((i for i, w in enumerate(woerter)
                           if w in _PAUSE_NUR_MIT_ZEIT), None)
            mit_zeit_nur = True
        if stelle is None:
            return None
        rest = [("minuten" if w in _MINUETIG else w)
                for i, w in enumerate(woerter)
                if i != stelle and w not in _FUELL_PAUSE]
        if not rest:
            return None if mit_zeit_nur else ("offen", None)
        # Nur Zeitangaben duerfen uebrig bleiben: "Die Pause beginnt in
        # zehn Minuten" oder "Paul kommt in zehn Minuten" sind keine
        # Befehle.
        if any(not (w.isdigit() or w in _ZEIT_WOERTER)
               for w in _ziffern(" ".join(rest)).split()):
            return None
        sek = _zeit_lesen(" ".join(rest), jetzt, lokale_uhr)
        if not sek:
            return None
        return ("zeit", sek)
    except Exception as fehler:
        LOG.error("Pausenzeit nicht lesbar: %s", type(fehler).__name__)
        return None


def dauer_sagen(sek):
    """'10 Minuten', '1 Stunde 30 Minuten', '45 Sekunden'."""
    sek = max(0, int(sek))
    h, m, r = sek // 3600, (sek % 3600) // 60, sek % 60
    teile = []
    if h:
        teile.append("1 Stunde" if h == 1 else "%d Stunden" % h)
    if m:
        teile.append("1 Minute" if m == 1 else "%d Minuten" % m)
    if r and not h:
        teile.append("1 Sekunde" if r == 1 else "%d Sekunden" % r)
    return " ".join(teile) or "0 Sekunden"


def rest_text(sek):
    """Restzeit, auf ganze Minuten aufgerundet: 'noch 9 Minuten'."""
    if sek <= 0:
        return "gleich"
    if sek < 60:
        return "noch weniger als eine Minute"
    return "noch " + dauer_sagen(((int(sek) + 59) // 60) * 60)


class Gespraech:
    """Zustand des Gespraechsmodus. Die Uhr laeuft ab der letzten
    Aktivitaet; zum Pruefen gibt es eine austauschbare Zeitquelle."""

    def __init__(self, stille_sek=STILLE_SEK, uhr=time.monotonic):
        self.stille_sek = float(stille_sek)
        self._uhr = uhr
        self.aktiv = False
        self._letzte = 0.0

    def starten(self):
        self.aktiv = True
        self._letzte = self._uhr()
        LOG.info("Gespraechsmodus an")

    def aktivitaet(self):
        if self.aktiv:
            self._letzte = self._uhr()

    def beenden(self, grund=""):
        if self.aktiv:
            LOG.info("Gespraechsmodus aus %s", grund)
        self.aktiv = False

    def abgelaufen(self):
        return self.aktiv and self._uhr() - self._letzte >= self.stille_sek

    def rest_sek(self):
        if not self.aktiv:
            return 0.0
        return max(0.0, self._letzte + self.stille_sek - self._uhr())
