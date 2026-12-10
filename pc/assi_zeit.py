# FILE: assi_zeit.py
"""Lisa - Zeit und Erinnerungen.

Ohne Netz, ohne Sprachmodell. Beantwortet Uhrzeit, Tag und Datum
direkt aus der Systemuhr und verwaltet Erinnerungen und einen Wecker.

  wie spaet ist es / welcher tag ist heute / welches datum haben wir
  erinnere mich in zwanzig minuten an die waesche
  erinnere mich an den arzttermin um sieben uhr
  weck mich um sieben uhr / stell einen wecker auf halb acht

bearbeite(text) ist der Einstiegspunkt fuer lisa.py: liefert sie eine
Zeichenkette, ist die Antwort fertig. Liefert sie None, ist dieses
Modul nicht zustaendig und der Satz geht weiter an den naechsten
Zustaendigen in _bearbeiten.

Die Liste der Erinnerungen liegt in erinnerungen.json und uebersteht
einen Neustart. ErinnerungsVerwaltung prueft im Hintergrund per
QTimer, was faellig ist, und meldet es ueber das Signal faellig -
lisa.py verbindet dieses Signal mit der vorhandenen Stimme.
"""

import os
import re
import sys
import json
import datetime

from PySide6.QtCore import QObject, QTimer, Signal

from assi_hand import WOCHENTAGE, MONATE


def basis():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


# PATCH-MARKE: alarme-17-oktober
# Timer, Wecker, Erinnerungen und Alarme liegen im Datenordner (nicht
# im Projektverzeichnis, nicht in git). Die alte Datei erinnerungen.json
# im Projektordner wird einmal uebernommen.
def _datenordner():
    try:
        import assi_plattform as _P
        return _P.datenordner()
    except Exception:
        return basis()


ERINNERUNGEN_DATEI = os.path.join(_datenordner(), "alarme.json")
_ALTE_DATEI = os.path.join(basis(), "erinnerungen.json")


def _alte_uebernehmen():
    """Einmal: Eintraege aus erinnerungen.json nach alarme.json."""
    try:
        if (not os.path.isfile(ERINNERUNGEN_DATEI)
                and os.path.isfile(_ALTE_DATEI)):
            with open(_ALTE_DATEI, "r", encoding="utf-8") as f:
                alt = json.load(f)
            if isinstance(alt, list):
                speichere_erinnerungen(alt)
    except Exception:
        pass

# Wie oft ErinnerungsVerwaltung nachsieht, was faellig ist.
PRUEF_ABSTAND_MS = 1000

UHRZEIT_MUSTER = re.compile(
    r"\b(wie\s+spaet|wie\s+spät|wieviel\s+uhr|wie\s+viel\s+uhr)\b")
DATUM_MUSTER = re.compile(
    r"\b(welch(?:er|es)\s+(tag|datum)|welcher\s+wochentag)\b")

ZAHLWORT_EINER = {
    "ein": 1, "eine": 1, "einer": 1, "eins": 1, "zwei": 2, "drei": 3,
    "vier": 4, "fuenf": 5, "fünf": 5, "sechs": 6, "sieben": 7,
    "acht": 8, "neun": 9,
}
ZAHLWORT_TEENS = {
    "zehn": 10, "elf": 11, "zwoelf": 12, "zwölf": 12, "dreizehn": 13,
    "vierzehn": 14, "fuenfzehn": 15, "fünfzehn": 15, "sechzehn": 16,
    "siebzehn": 17, "achtzehn": 18, "neunzehn": 19,
}
ZAHLWORT_ZEHNER = {
    "zwanzig": 20, "dreissig": 30, "dreißig": 30, "vierzig": 40,
    "fuenfzig": 50, "fünfzig": 50,
}


def _wort_zu_zahl(wort):
    """Wandelt eine Zahl als Ziffer oder als deutsches Wort in eine
    Zahl. Liefert None, wenn nichts erkannt wird - dann wird nicht
    geraten."""
    wort = wort.strip().lower()
    if wort.isdigit():
        return int(wort)
    if wort in ZAHLWORT_EINER:
        return ZAHLWORT_EINER[wort]
    if wort in ZAHLWORT_TEENS:
        return ZAHLWORT_TEENS[wort]
    if wort in ZAHLWORT_ZEHNER:
        return ZAHLWORT_ZEHNER[wort]
    if "und" in wort:
        einer, zehner = wort.split("und", 1)
        e = ZAHLWORT_EINER.get(einer)
        z = ZAHLWORT_ZEHNER.get(zehner)
        if e is not None and z is not None:
            return z + e
    return None


# -- Uhrzeit und Datum, sofortige Antwort ------------------------------

def _ist_uhrzeit_frage(text):
    return bool(UHRZEIT_MUSTER.search(text))


def _ist_datum_frage(text):
    return bool(DATUM_MUSTER.search(text))


def uhrzeit_text():
    jetzt = datetime.datetime.now()
    if jetzt.minute == 0:
        return f"Es ist {jetzt.hour} Uhr."
    return f"Es ist {jetzt.hour} Uhr {jetzt.minute}."


def datum_text():
    jetzt = datetime.datetime.now()
    wochentag = WOCHENTAGE[jetzt.weekday()]
    monat = MONATE[jetzt.month - 1]
    return f"Heute ist {wochentag}, der {jetzt.day}. {monat} {jetzt.year}."


# -- Erinnerungen ------------------------------------------------

# PATCH-MARKE timer-und-toleranz
# Was Whisper aus erinnere mich macht, wenn es schnell
# gesprochen wird: er renne mich, erinner mich, erinnre mich.
# Ein Muster, das nur die perfekte Schreibweise kennt, ist bei
# gesprochener Sprache zu streng - die Frage landet dann beim
_ERINNERE = (r"(?:erinn?ere?|erinn?re?|errinn?ere?|"
             r"er\s+renne|er\s+rinne)\s+mich")

_MUSTER_ERINNERUNG_ZEIT_ZUERST = re.compile(
    _ERINNERE + r"\s+(?P<zeit>.+?)\s+an\s+(?P<inhalt>.+)", re.IGNORECASE)
_MUSTER_ERINNERUNG_INHALT_ZUERST = re.compile(
    _ERINNERE + r"\s+an\s+(?P<inhalt>.+?)\s+"
    r"(?P<zeit>(in|um)\s+.+)$", re.IGNORECASE)

# PATCH-MARKE wecker-wegweiser
# Das Wegweiserwort um bleibt Teil der Zeit. Wurde es hier
# verbraucht, fand die Zeiterkennung darunter nichts mehr.
_MUSTER_WECKER = re.compile(
    r"(weck(?:e)?\s+mich\s+(?P<zeit1>.+)|"
    r"(?:stell(?:e)?\s+(?:einen\s+)?)?wecker\s+(?P<zeit2>(?:auf|für|fuer|um)\s+.+))",
    re.IGNORECASE)

_MUSTER_RELATIV = re.compile(
    r"in\s+(?P<zahl>\d+|[a-zäöüß]+)\s+(?P<einheit>minute|minuten|stunde|stunden)",
    re.IGNORECASE)

_MUSTER_HALB = re.compile(r"halb\s+(?P<stunde>\d+|[a-zäöüß]+)", re.IGNORECASE)
_MUSTER_ABSOLUT_ZIFFER = re.compile(r"(?P<h>\d{1,2})[:.](?P<m>\d{2})")
_MUSTER_ABSOLUT_WORT = re.compile(
    r"(?:um|auf|für|fuer)\s+(?P<h>\d{1,2}|[a-zäöüß]+)\s*(?:uhr)?\s*(?P<m>\d{1,2}|[a-zäöüß]+)?",
    re.IGNORECASE)


def _zeit_aus_text(zeittext):
    """Versucht, aus einem Zeitausdruck einen faelligen Zeitpunkt zu
    lesen. Liefert None, wenn nichts Eindeutiges gefunden wird - dann
    wird nicht geraten, sondern nachgefragt."""
    zeittext = zeittext.strip().lower()
    jetzt = datetime.datetime.now()

    treffer = _MUSTER_RELATIV.search(zeittext)
    if treffer:
        zahl = _wort_zu_zahl(treffer.group("zahl"))
        if zahl is None:
            return None
        einheit = treffer.group("einheit")
        if einheit.startswith("minute"):
            return jetzt + datetime.timedelta(minutes=zahl)
        return jetzt + datetime.timedelta(hours=zahl)

    treffer = _MUSTER_HALB.search(zeittext)
    if treffer:
        stunde = _wort_zu_zahl(treffer.group("stunde"))
        if stunde is None:
            return None
        ziel = jetzt.replace(hour=(stunde - 1) % 24, minute=30,
                              second=0, microsecond=0)
        if ziel <= jetzt:
            ziel += datetime.timedelta(days=1)
        return ziel

    treffer = _MUSTER_ABSOLUT_ZIFFER.search(zeittext)
    if treffer:
        stunde, minute = int(treffer.group("h")), int(treffer.group("m"))
    else:
        treffer = _MUSTER_ABSOLUT_WORT.search(zeittext)
        if not treffer:
            return None
        stunde = _wort_zu_zahl(treffer.group("h"))
        minute_wort = treffer.group("m")
        minute = _wort_zu_zahl(minute_wort) if minute_wort else 0
        if stunde is None or minute is None:
            return None

    if not (0 <= stunde <= 23 and 0 <= minute <= 59):
        return None

    ziel = jetzt.replace(hour=stunde, minute=minute, second=0, microsecond=0)
    if ziel <= jetzt:
        ziel += datetime.timedelta(days=1)
    return ziel


def _erinnerung_erkennen(text):
    treffer = _MUSTER_ERINNERUNG_ZEIT_ZUERST.search(text)
    if treffer:
        return treffer.group("zeit"), treffer.group("inhalt")
    treffer = _MUSTER_ERINNERUNG_INHALT_ZUERST.search(text)
    if treffer:
        return treffer.group("zeit"), treffer.group("inhalt")
    return None


# Timer. Mach mir einen Timer von sechs Minuten, oder kurz:
# Timer sechs Minuten. Auch stell einen Timer auf zehn Minuten.
_MUSTER_TIMER = re.compile(
    r"(?:mach|stell|setz)?\s*(?:mir|mal)?\s*(?:einen?\s+)?"
    r"(?:timer|tei?mer|kurzzeitwecker|eieruhr)\s*"
    r"(?:von|auf|f\u00fcr|fuer|ueber|\u00fcber)?\s*"
    r"(?P<dauer>.+)", re.IGNORECASE)

# Wie lange - Minuten und Sekunden, auch zusammen.
_MUSTER_DAUER = re.compile(
    r"(?:(?P<std>\d+|[a-z\u00e4\u00f6\u00fc\u00df]+)\s*stund)?\s*"
    r"(?:(?P<min>\d+|[a-z\u00e4\u00f6\u00fc\u00df]+)\s*(?:minute|min\b))?\s*"
    r"(?:und\s*)?"
    r"(?:(?P<sek>\d+|[a-z\u00e4\u00f6\u00fc\u00df]+)\s*(?:sekunde|sek\b))?", re.IGNORECASE)


def _dauer_aus_text(text):
    """Wandelt einen Dauerausdruck in Sekunden.

    Jede Einheit wird einzeln gesucht. Ein einziger grosser Ausdruck
    scheiterte an Fuellwoertern: Bei sechs Minuten und zehn Sekunden
    blieben die Sekunden leer, weil das und nicht hineinpasste.

    Liefert None, wenn nichts Brauchbares dasteht - dann wird nicht
    geraten, sondern nachgefragt."""
    klein = (text or "").lower()
    gesamt = 0
    for einheit, faktor in (("stund", 3600), ("minute", 60),
                            ("min", 60), ("sekunde", 1), ("sek", 1)):
        treffer = re.search(r"(\d+|[a-z\u00e4\u00f6\u00fc\u00df]+)\s*"
                            + einheit, klein)
        if not treffer:
            continue
        zahl = _wort_zu_zahl(treffer.group(1))
        if zahl is None:
            continue
        gesamt += zahl * faktor
        # Damit min nicht noch einmal zaehlt, was minute schon hat.
        klein = klein.replace(treffer.group(0), " ", 1)
    return gesamt or None


def _timer_erkennen(text):
    treffer = _MUSTER_TIMER.search(text or "")
    if not treffer:
        return None
    return treffer.group("dauer")


def dauer_gesprochen(sekunden):
    """Eine Dauer so, wie man sie sagt."""
    sekunden = int(sekunden)
    std, rest = divmod(sekunden, 3600)
    minuten, sek = divmod(rest, 60)
    teile = []
    if std:
        teile.append("eine Stunde" if std == 1
                     else "%d Stunden" % std)
    if minuten:
        teile.append("eine Minute" if minuten == 1
                     else "%d Minuten" % minuten)
    if sek:
        teile.append("eine Sekunde" if sek == 1
                     else "%d Sekunden" % sek)
    if not teile:
        return "null Sekunden"
    if len(teile) == 1:
        return teile[0]
    return " und ".join([", ".join(teile[:-1]), teile[-1]])


def laufende_timer():
    """Alle Timer, die noch nicht abgelaufen sind."""
    # Ein klingelnder Timer (klingelt gesetzt, siehe assi_alarme) laeuft
    # nicht mehr und gehoert nicht in die Anzeige.
    # Ein noch nicht verankerter Timer (ankern gesetzt, siehe assi_alarme)
    # steht waehrend der Ansage "Ab jetzt." noch nicht fest: Er wird nicht
    # angezeigt, damit nie ein falscher Wert zu sehen ist.
    return [e for e in lade_erinnerungen()
            if e.get("art") == "timer" and not e.get("klingelt")
            and not e.get("ankern")]


def _wecker_erkennen(text):
    treffer = _MUSTER_WECKER.search(text)
    if not treffer:
        return None
    return treffer.group("zeit1") or treffer.group("zeit2")


def lade_erinnerungen():
    if not os.path.isfile(ERINNERUNGEN_DATEI):
        _alte_uebernehmen()
    if not os.path.isfile(ERINNERUNGEN_DATEI):
        return []
    try:
        with open(ERINNERUNGEN_DATEI, "r", encoding="utf-8") as f:
            daten = json.load(f)
        return daten if isinstance(daten, list) else []
    except Exception:
        return []


def speichere_erinnerungen(liste):
    """Atomar: erst eine Zwischendatei, dann ersetzen - ein Absturz
    mitten im Schreiben laesst die alte Datei heil."""
    zwischen = ERINNERUNGEN_DATEI + ".%d.teil" % os.getpid()
    try:
        with open(zwischen, "w", encoding="utf-8") as f:
            json.dump(liste, f, ensure_ascii=False, indent=2)
        os.replace(zwischen, ERINNERUNGEN_DATEI)
    finally:
        if os.path.exists(zwischen):
            try:
                os.remove(zwischen)
            except OSError:
                pass


def _eintrag_anlegen(faellig, inhalt, art):
    liste = lade_erinnerungen()
    liste.append({
        # PATCH-MARKE timerbild
        # Wann der Eintrag entstand. Ohne das weiss die
        # Timer-Anzeige nicht, wie voll der Ring sein soll.
        "angelegt": datetime.datetime.now().isoformat(
            timespec="seconds"),
        "faellig": faellig.isoformat(timespec="seconds"),
        "text": inhalt.strip(),
        "art": art,
    })
    speichere_erinnerungen(liste)


def _zeit_gesprochen(zeitpunkt):
    if zeitpunkt.minute == 0:
        return f"{zeitpunkt.hour} Uhr"
    return f"{zeitpunkt.hour} Uhr {zeitpunkt.minute}"


def bearbeite(text):
    """Sofortige Bearbeitung ohne Netz und ohne Sprachmodell.

    Liefert eine fertige Antwort als Text, wenn dieses Modul
    zustaendig ist, sonst None."""
    t = (text or "").strip()
    if not t:
        return None
    tl = t.lower()

    if _ist_uhrzeit_frage(tl):
        return uhrzeit_text()

    if _ist_datum_frage(tl):
        return datum_text()

    # Erst fragen und abbrechen, dann anlegen. Das Wort Timer
    # steht in allen drei Faellen, und das Anlege-Muster wuerde
    # eine Frage sonst abfangen und nach einer Dauer suchen.
    if _MUSTER_TIMER_FRAGE.search(t):
        return timer_bericht()
    weg = _MUSTER_TIMER_WEG.search(t)
    if weg:
        roh = weg.group("nummer") or weg.group("nummer2")
        if roh and roh.lower() in ("alle", "allen", "samtliche"):
            return timer_loeschen(0)
        if "alle" in t.lower():
            return timer_loeschen(0)
        return timer_loeschen(_wort_zu_zahl(roh) if roh else None)
    dauertext = _timer_erkennen(t)
    if dauertext:
        sekunden = _dauer_aus_text(dauertext)
        if sekunden is None:
            return ("Ich habe die Dauer nicht verstanden. "
                    "Sag zum Beispiel: Timer auf zehn Minuten.")
        vorher = len(laufende_timer())
        faellig = (datetime.datetime.now()
                   + datetime.timedelta(seconds=sekunden))
        _eintrag_anlegen(faellig, "Timer", "timer")
        if vorher:
            return ("Timer %d läuft, %s. Es laufen jetzt %d."
                    % (vorher + 1, dauer_gesprochen(sekunden),
                       vorher + 1))
        return "Timer läuft, %s." % dauer_gesprochen(sekunden)
    treffer = _erinnerung_erkennen(t)
    if treffer:
        zeittext, inhalt = treffer
        zeitpunkt = _zeit_aus_text(zeittext)
        if zeitpunkt is None:
            return ("Ich habe die Zeit dafür nicht verstanden. "
                    "Sag zum Beispiel: in zwanzig Minuten, oder: um sieben Uhr.")
        _eintrag_anlegen(zeitpunkt, inhalt, "erinnerung")
        return f"Ich erinnere dich um {_zeit_gesprochen(zeitpunkt)} an {inhalt.strip()}."

    zeittext = _wecker_erkennen(t)
    if zeittext:
        zeitpunkt = _zeit_aus_text(zeittext)
        if zeitpunkt is None:
            return ("Ich habe die Uhrzeit für den Wecker nicht verstanden. "
                    "Sag zum Beispiel: Wecker um sieben Uhr.")
        _eintrag_anlegen(zeitpunkt, "Wecker", "wecker")
        return f"Wecker gestellt für {_zeit_gesprochen(zeitpunkt)}."

    return None


# PATCH-MARKE timer-fragen
_MUSTER_TIMER_FRAGE = re.compile(
    r"(?:welche|welcher|wie\s*viele?|was\s+f\u00fcr|was\s+fuer|"
    r"gibt\s+es|laufen|l\u00e4uft|laeuft|noch)\s+.{0,30}?"
    r"(?:timer|tei?mer)|"
    r"(?:timer|tei?mer)\s+(?:noch\s+)?(?:offen|\u00fcbrig|uebrig|aktiv)",
    re.IGNORECASE)

_MUSTER_TIMER_WEG = re.compile(
    r"(?:l\u00f6sch|loesch|brich|breche|abbrechen|beend|stopp|stop|weg)"
    r"\w*\s+(?:den\s+|die\s+|alle\s+)?(?:timer|tei?mer)"
    r"(?:\s+(?P<nummer>\d+|[a-z\u00e4\u00f6\u00fc\u00df]+))?|"
    r"(?:timer|tei?mer)\s+(?P<nummer2>\d+|[a-z\u00e4\u00f6\u00fc\u00df]+)?"
    r"\s*(?:l\u00f6schen|loeschen|abbrechen|stoppen|beenden|weg)",
    re.IGNORECASE)


def _timer_sortiert():
    """Laufende Timer, der zuerst faellige zuerst.

    Timer eins ist der naechste, nicht der zuerst gestellte. Wer
    hoert, dass Timer eins fertig ist, meint den, der gerade
    geklingelt hat."""
    return sorted(laufende_timer(), key=lambda e: e.get("faellig", ""))


def _restzeit(eintrag):
    """Wie lange dieser Timer noch laeuft, in Sekunden."""
    try:
        faellig = datetime.datetime.fromisoformat(eintrag["faellig"])
    except Exception:
        return 0
    rest = max(0, int((faellig - datetime.datetime.now()).total_seconds()))
    if rest > 90:
        return int(round(rest / 60.0)) * 60
    return rest


def timer_bericht():
    """Was gerade laeuft, als ganzer Satz."""
    offen = _timer_sortiert()
    if not offen:
        return "Es läuft gerade kein Timer."
    if len(offen) == 1:
        return ("Ein Timer läuft, noch %s."
                % dauer_gesprochen(_restzeit(offen[0])))
    teile = []
    for i, e in enumerate(offen, 1):
        teile.append("Timer %d, noch %s" % (i, dauer_gesprochen(_restzeit(e))))
    return "Es laufen %d Timer. %s." % (len(offen), ". ".join(teile))


def timer_loeschen(nummer=None):
    """Loescht einen Timer nach Nummer, oder alle.

    Ohne Nummer und bei nur einem laufenden Timer ist klar, welcher
    gemeint ist. Bei mehreren wird nachgefragt statt geraten - einen
    falschen Timer zu loeschen faellt erst auf, wenn er nicht
    klingelt."""
    offen = _timer_sortiert()
    if not offen:
        return "Es läuft gerade kein Timer."
    alle = lade_erinnerungen()
    if nummer is None:
        if len(offen) > 1:
            return ("Es laufen %d Timer. Sag welchen, zum Beispiel: "
                    "Timer zwei abbrechen." % len(offen))
        nummer = 1
    if nummer == 0:
        rest = [e for e in alle if e.get("art") != "timer"]
        speichere_erinnerungen(rest)
        return "Alle Timer sind abgebrochen."
    if not (1 <= nummer <= len(offen)):
        return "So einen Timer habe ich nicht."
    weg = offen[nummer - 1]
    rest = [e for e in alle if e is not weg and e != weg]
    speichere_erinnerungen(rest)
    if len(offen) > 1:
        return "Timer %d ist abgebrochen." % nummer
    return "Der Timer ist abgebrochen."


# PATCH-MARKE pruefung-ohne-wirkung
def ist_zeitbefehl(text):
    """Wahr, wenn dieses Modul zustaendig ist - ohne etwas zu tun.

    Reine Erkennung, keine Wirkung. bearbeite() legt Timer und
    Erinnerungen tatsaechlich an; wer nur wissen will ob dieses Modul
    antworten wuerde, muss diese Funktion nehmen.

    Der Unterschied kostete einen halben Nachmittag: bearbeite wurde
    zur Pruefung aufgerufen und legte dabei jeden Timer ein zweites
    Mal an. Auf dem Bildschirm standen dann zwei Timer mit identischer
    Restzeit."""
    t = (text or "").strip()
    if not t:
        return False
    tl = t.lower()
    if _ist_uhrzeit_frage(tl) or _ist_datum_frage(tl):
        return True
    if _MUSTER_TIMER_FRAGE.search(t):
        return True
    if _MUSTER_TIMER_WEG.search(t):
        return True
    if _timer_erkennen(t):
        return True
    if _erinnerung_erkennen(t):
        return True
    if _wecker_erkennen(t):
        return True
    return False


class ErinnerungsVerwaltung(QObject):
    """Prueft im Hintergrund per QTimer, was faellig ist, und meldet
    jede faellige Erinnerung ueber das Signal faellig. lisa.py
    verbindet dieses Signal mit der vorhandenen Stimme."""

    faellig = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._pruefen)
        self._timer.start(PRUEF_ABSTAND_MS)

    def _pruefen(self):
        liste = lade_erinnerungen()
        if not liste:
            return
        jetzt = datetime.datetime.now()
        rest = []
        for eintrag in liste:
            try:
                faellig = datetime.datetime.fromisoformat(eintrag["faellig"])
            except Exception:
                continue
            if faellig <= jetzt:
                vorsatz = "Wecker" if eintrag.get("art") == "wecker" else "Erinnerung"
                if eintrag.get("art") == "timer":
                    # Timer haben eine eigene Meldung: Nummer
                    # statt Vorsatz, damit bei mehreren klar
                    # ist, welcher gemeint war.
                    self.faellig.emit("TIMER")
                else:
                    self.faellig.emit(f"{vorsatz}: {eintrag['text']}")
            else:
                rest.append(eintrag)
        if len(rest) != len(liste):
            speichere_erinnerungen(rest)

# PATCH-MARKE umlaute-quelle
