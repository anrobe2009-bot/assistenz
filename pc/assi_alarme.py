"""Assistenz - Timer, Wecker, Erinnerungen und Alarme (Block 378).

Alles hier laeuft ohne Sprachmodell und ohne Netz (nur die Termine
kommen aus dem Kalender, siehe assi_kalender). Jede Einrichtung wird
mit genau dem bestaetigt, was gespeichert wurde; jeder Fehler wird
gesprochen - nie Stille.

SAETZE, DIE ERKANNT WERDEN (analysiere)

  Timer           Stell einen Timer auf zehn Minuten / Timer fuenf Minuten /
                  Timer eine halbe Stunde / Timer 90 Sekunden /
                  Timer Nudeln acht Minuten
  Wecker          Weck mich um sieben Uhr / Wecker auf halb acht /
                  Wecker morgen um 6:45
  Erinnerung      Erinnere mich in zwanzig Minuten an die Waesche /
                  Erinnere mich um 15 Uhr an den Anruf
  Alarm (Termine) Richte fuer meine beiden Termine einen Alarm ein /
                  Alarm fuer den Termin morgen um 10 / ... zehn Minuten
                  vorher. Ohne Angabe: 30 Minuten vor dem Termin und zum
                  Termin selbst.
  Verwalten       Welche Alarme habe ich / Loesche alle Alarme / Stopp

Fehlt etwas ("Alarm einrichten" ohne Zeit), fragt der AlarmDialog genau
einmal nach. Kommt keine brauchbare Antwort: "Ich habe nichts
eingerichtet."

SPEICHER

alarme.json im Datenordner (assi_zeit.ERINNERUNGEN_DATEI, atomar
geschrieben, nicht in git). Eintrag: angelegt, faellig, text (die
Ansage), art (timer, wecker, erinnerung, alarm), optional name.

KLINGELN (AlarmDienst)

Jede Sekunde wird geprueft. Ein faelliger Eintrag klingelt: Ton und
Ansage, die Ansage alle 20 Sekunden wieder, bis Stopp (Sprache, Escape
oder der grosse Knopf), hoechstens 5 Minuten; danach Ruhe und einmal
"Alarm beendet, nicht bestaetigt." Was waehrend der Abwesenheit faellig
wurde, wird beim Start einmal nachgemeldet, nie endlos.
"""

import datetime
import hashlib
import logging
import re
import traceback
import uuid

from PySide6.QtCore import QObject, QTimer, Signal

import assi_einstellungen as E

import assi_zeit as Z

_log = logging.getLogger("assistenz.alarme")

WIEDERHOLEN_SEK = 20
KLINGELN_MAX_SEK = 300
# Ein Timer wird zuerst vorlaeufig gespeichert (Dauer plus Aufschlag) und
# erst am Ende der Ansage "Ab jetzt." genau verankert (siehe verankern).
ANKER_AUFSCHLAG_SEK = 20
ANKER_FRIST_SEK = 25
STANDARD_VORLAUF = (30, 0)          # Minuten vor dem Termin; 0 = zum Termin
NACHMELDEN_HOECHSTENS = 3
TITEL_WOERTER = 6


def log(text, art="info"):
    """Ins Log der Assistenz; nie Terminbeschreibungen oder Namen."""
    try:
        from assi_ohr import log as _l
        _l(text, art)
    except Exception:
        _log.info(text)


# ------------------------------------------------------ Hilfen

PROGRAMMFEHLER_SATZ = ("Der Alarm hat nicht geklappt. Das ist ein Fehler im "
                       "Programm, nicht in deiner Anmeldung.")
NICHT_ERREICHBAR_SATZ = "Der Kalender ist gerade nicht erreichbar."


def fehler_ort(fehler, tiefe=4):
    """Fehlertyp mit Datei, Zeile und Funktion der letzten Stationen des
    Tracebacks. Nie der Text der Ausnahme: Er koennte Termintitel, Namen
    oder Kontodaten enthalten."""
    try:
        stationen = traceback.extract_tb(fehler.__traceback__)[-tiefe:]
        ort = " <- ".join(
            "%s:%d %s" % (s.filename.replace("\\", "/").rsplit("/", 1)[-1],
                          s.lineno, s.name) for s in reversed(stationen))
    except Exception:
        ort = "?"
    return "%s in %s" % (type(fehler).__name__, ort)


def lokal_ohne_zone(zeitpunkt):
    """Ein Zeitpunkt mit Zeitzone (Google, iCal) als Ortszeit ohne Zone,
    wie der Rest der Alarme rechnet (siehe assi_kalender)."""
    import assi_kalender as KAL
    return KAL.lokal_ohne_zone(zeitpunkt)


def zahl(wort):
    return Z._wort_zu_zahl(str(wort or ""))


def uhr_text(zeitpunkt):
    """7 Uhr, 7 Uhr 45."""
    if zeitpunkt.minute == 0:
        return "%d Uhr" % zeitpunkt.hour
    return "%d Uhr %d" % (zeitpunkt.hour, zeitpunkt.minute)


def kurz_titel(titel, woerter=TITEL_WOERTER):
    """Hoechstens die ersten sechs Woerter eines Terminnamens."""
    teile = (titel or "").split()
    text = " ".join(teile[:woerter])
    if len(teile) > woerter:
        text += " ..."
    return text


def tag_text(zeitpunkt, jetzt):
    tage = (zeitpunkt.date() - jetzt.date()).days
    if tage == 0:
        return "heute"
    if tage == 1:
        return "morgen früh" if zeitpunkt.hour < 10 else "morgen"
    if tage == 2:
        return "übermorgen"
    return "am %d.%d." % (zeitpunkt.day, zeitpunkt.month)


# ------------------------------------------------------ Dauer und Zeit

def dauer(text):
    """Eine Dauer in Sekunden aus 'zehn Minuten', 'eine halbe Stunde',
    '90 Sekunden', 'anderthalb Stunden', 'eine Stunde und zehn
    Minuten'. None, wenn nichts Brauchbares da steht."""
    t = (text or "").lower()
    gesamt = 0
    for muster, sek in ((r"\banderthalb\s+stunde\w*", 5400),
                        (r"\bdreiviertel\s*stunde\w*", 2700),
                        (r"\bhalbe?n?\s+stunde\w*", 1800),
                        (r"\bviertel\s*stunde\w*", 900),
                        (r"\bhalbe?n?\s+minute\w*", 30)):
        treffer = re.search(muster, t)
        if treffer:
            gesamt += sek
            t = t.replace(treffer.group(0), " ", 1)
    rest = Z._dauer_aus_text(t)
    if rest:
        gesamt += rest
    return gesamt or None


_TAGWORT = re.compile(r"\b(heute|morgen|uebermorgen|übermorgen)\b")
_WOCHENTAG = re.compile(r"\b(montag|dienstag|mittwoch|donnerstag|freitag|"
                        r"samstag|sonnabend|sonntag)s?\b")
_WOCHENTAG_NR = {"montag": 0, "dienstag": 1, "mittwoch": 2,
                 "donnerstag": 3, "freitag": 4, "samstag": 5,
                 "sonnabend": 5, "sonntag": 6}
_WOCHENTAG_NAME = ("Montag", "Dienstag", "Mittwoch", "Donnerstag",
                   "Freitag", "Samstag", "Sonntag")
_MONATE = ("januar", "februar", "märz", "april", "mai", "juni", "juli",
           "august", "september", "oktober", "november", "dezember")
_DATUM = re.compile(
    r"\b(\d{1,2})\.\s*(januar|februar|märz|maerz|april|mai|juni|juli|"
    r"august|september|oktober|november|dezember)\b"
    r"|\b(\d{1,2})\.(\d{1,2})\.(?!\d)")
_ZEIT_GENANNT = re.compile(r"\bum\s+\w+|\b\d{1,2}[:.]\d{2}\b|"
                          r"\b\d{1,2}\s*uhr\b")
_KEIN_TITEL = {"termin", "termine", "tag", "morgen", "heute", "uebermorgen",
               "übermorgen", "abend", "nachmittag", "vormittag", "nacht",
               "woche", "monat", "wecker", "alarm", "mittag", "morgens",
               "naechsten", "nächsten", "ganzen", "restlichen", "beiden",
               "erste", "zweite", "letzte", "kommenden", "naechste",
               "nächste"}


def _datum_aus(t, jetzt):
    """Das genannte Datum (Wochentag oder Tag und Monat) als date, oder
    None. Ein Wochentag ist der naechste dieses Namens, heute eingerechnet;
    ein Datum in der Vergangenheit gilt fuers naechste Jahr."""
    heute = jetzt.date()
    wort = _WOCHENTAG.search(t)
    if wort:
        ziel = _WOCHENTAG_NR[wort.group(1)]
        return heute + datetime.timedelta(days=(ziel - heute.weekday()) % 7)
    treffer = _DATUM.search(t)
    if not treffer:
        return None
    try:
        if treffer.group(1):
            tag = int(treffer.group(1))
            name = treffer.group(2).replace("ae", "ä") \
                if treffer.group(2) == "maerz" else treffer.group(2)
            monat = _MONATE.index(name) + 1
        else:
            tag, monat = int(treffer.group(3)), int(treffer.group(4))
        ziel = datetime.date(heute.year, monat, tag)
        if ziel < heute:
            ziel = datetime.date(heute.year + 1, monat, tag)
        return ziel
    except Exception:
        return None
_ABEND = re.compile(r"\b(abends?|nachmittags?|nachts)\b")
_VIERTEL = re.compile(
    r"\b(?P<art>viertel|dreiviertel)\s+(?P<w>nach|vor)?\s*"
    r"(?P<h>\d{1,2}|[a-zäöüß]+)\b")


def _absolut(t, jetzt):
    """Eine Uhrzeit ('halb acht', 'um sieben Uhr', '6:45') am heutigen
    Tag, oder am naechsten, wenn sie schon vorbei ist. Mit der Uhr, die
    uebergeben wird (assi_zeit liest die Systemuhr selbst)."""
    treffer = Z._MUSTER_HALB.search(t)
    if treffer:
        stunde = zahl(treffer.group("stunde"))
        if stunde is None:
            return None
        stunde, minute = (stunde - 1) % 24, 30
    else:
        treffer = Z._MUSTER_ABSOLUT_ZIFFER.search(t)
        if treffer:
            stunde, minute = int(treffer.group("h")), int(
                treffer.group("m"))
        else:
            treffer = Z._MUSTER_ABSOLUT_WORT.search(t)
            if not treffer:
                return None
            stunde = zahl(treffer.group("h"))
            minute_wort = treffer.group("m")
            minute = zahl(minute_wort) if minute_wort else 0
            if stunde is None or minute is None:
                return None
    if not (0 <= stunde <= 23 and 0 <= minute <= 59):
        return None
    ziel = jetzt.replace(hour=stunde, minute=minute, second=0,
                         microsecond=0)
    if ziel <= jetzt:
        ziel += datetime.timedelta(days=1)
    return ziel


def zeitpunkt(text, jetzt=None):
    """Der Zeitpunkt aus 'in zwanzig Minuten', 'um sieben Uhr', 'halb
    acht', 'morgen um 6:45', 'heute um 15 Uhr'. None, wenn nichts
    Eindeutiges dasteht - dann wird nachgefragt, nicht geraten."""
    jetzt = jetzt or datetime.datetime.now()
    t = (text or "").lower().strip()
    if not t:
        return None
    # Relativ: "in ... Minuten/Stunden/Sekunden"
    treffer = re.search(r"\bin\s+(?P<rest>.+)$", t)
    if treffer:
        sek = dauer(treffer.group("rest"))
        if sek:
            return jetzt + datetime.timedelta(seconds=sek)
    tag = None
    wort = _TAGWORT.search(t)
    if wort:
        tag = wort.group(1).replace("ü", "ue")
        t = (t[:wort.start()] + " " + t[wort.end():]).strip()
    abends = bool(_ABEND.search(t))
    ziel = None
    treffer = _VIERTEL.search(t)
    if treffer:
        h = zahl(treffer.group("h"))
        if h is not None and 0 <= h <= 24:
            art, richtung = treffer.group("art"), treffer.group("w")
            if richtung == "nach":
                ziel = jetzt.replace(hour=h % 24, minute=15, second=0,
                                     microsecond=0)
            elif richtung == "vor":
                ziel = jetzt.replace(hour=(h - 1) % 24, minute=45,
                                     second=0, microsecond=0)
            elif art == "dreiviertel":
                ziel = jetzt.replace(hour=(h - 1) % 24, minute=45,
                                     second=0, microsecond=0)
            else:
                ziel = jetzt.replace(hour=(h - 1) % 24, minute=15,
                                     second=0, microsecond=0)
    if ziel is not None and ziel <= jetzt and tag is None:
        ziel += datetime.timedelta(days=1)
    if ziel is None:
        ziel = _absolut(t, jetzt)
    if ziel is None:
        return None
    if abends and ziel.hour < 12:
        ziel = ziel.replace(hour=ziel.hour + 12)
    if tag == "heute":
        ziel = ziel.replace(year=jetzt.year, month=jetzt.month,
                            day=jetzt.day)
        if ziel <= jetzt:
            return None
    elif tag == "morgen":
        morgen = jetzt.date() + datetime.timedelta(days=1)
        ziel = ziel.replace(year=morgen.year, month=morgen.month,
                            day=morgen.day)
    elif tag == "uebermorgen":
        tag2 = jetzt.date() + datetime.timedelta(days=2)
        ziel = ziel.replace(year=tag2.year, month=tag2.month, day=tag2.day)
    return ziel


# ------------------------------------------------------ Erkennung

_WOERTER_STOPP = {"stopp", "stop", "ruhe", "aus", "genug", "danke",
                  "alarm", "wecker", "timer"}
_FUELL_TIMER = {"stell", "stelle", "mach", "mache", "setz", "setze",
                "einen", "ein", "mir", "mal", "bitte", "auf", "fuer",
                "für", "von", "den", "dem", "timer", "teimer", "eieruhr",
                "kannst", "du", "kurzzeitwecker", "und", "noch", "gib"}
_ZAHLWORTE = (set(Z.ZAHLWORT_EINER) | set(Z.ZAHLWORT_TEENS)
              | set(Z.ZAHLWORT_ZEHNER) | {"halbe", "halben", "halb",
                                           "viertel", "dreiviertel",
                                           "anderthalb"})
_EINHEIT = re.compile(r"^(stunde|stunden|minute|minuten|min|sekunde|"
                      r"sekunden|sek|viertelstunde|dreiviertelstunde)$")


def _ist_stopp(t):
    woerter = re.findall(r"[a-zäöüß]+", t)
    return (0 < len(woerter) <= 3 and "stopp" in woerter
            or woerter in (["stop"], ["ruhe"], ["alarm", "aus"],
                           ["wecker", "aus"], ["alarm", "stopp"],
                           ["alarm", "beenden"], ["genug"]))


def _timer_name(t):
    """Ein Name im Timer-Satz ("Timer Nudeln acht Minuten"): die
    Woerter, die weder Fuellwort, Zahl noch Einheit sind."""
    rest = []
    for w in re.findall(r"[a-zäöüß0-9]+", (t or "").lower()):
        if (w in _FUELL_TIMER or w in _ZAHLWORTE or w.isdigit()
                or _EINHEIT.match(w) or w == "und"):
            continue
        rest.append(w)
    return " ".join(rest[:3]).strip().capitalize() if rest else ""


def _vorlauf_aus(t):
    """Die Vorlaufzeit in Minuten aus 'zehn Minuten vorher', 'eine
    halbe Stunde davor'. Leer, wenn nichts genannt wird."""
    treffer = re.search(r"(?P<d>.+?)\s*(?:vorher|davor|frueher|früher|"
                        r"vor dem termin)", t)
    if not treffer:
        return None
    sek = dauer(treffer.group("d")[-40:])
    return int(round(sek / 60.0)) if sek else None


def analysiere(text, jetzt=None):
    """Erkennt einen Zeitbefehl. Gibt ein Woerterbuch mit art zurueck
    (timer, wecker, erinnerung, termin_alarm, frage, liste, loeschen,
    stopp) oder None, wenn dieses Modul nicht zustaendig ist. Wirkt
    nicht: Es wird nichts angelegt."""
    jetzt = jetzt or datetime.datetime.now()
    original = E.ohne_weckwort(text)
    t = original.lower()
    if not t:
        return None
    if _ist_stopp(t):
        return {"art": "stopp"}
    # Fragen und Loeschen rund um Timer bleiben bei assi_zeit.
    if Z._MUSTER_TIMER_FRAGE.search(t) or Z._MUSTER_TIMER_WEG.search(t):
        return None
    hat_alarm = bool(re.search(r"\b(alarm\w*|wecker\w*)\b", t))
    # Die automatischen Alarme fuer Termine ein- und ausschalten
    if (re.search(r"\bautomatisch\w*\b", t)
            and re.search(r"\balarm\w*\b", t)
            and re.search(r"\btermin\w*\b", t)):
        aus = re.search(r"\b(aus\w*|abschalt\w*|deaktivier\w*|"
                        r"nicht\s+mehr|ohne)\b", t)
        return {"art": "auto_schalter", "an": not aus}
    # Verwalten
    if re.search(r"\b(welche|was\s+fuer|was\s+für|wie\s+viele?|zeig\w*|"
                 r"lies\w*|sag\w*|hab\w*)\b.*\b(alarm\w*|wecker\w*|"
                 r"erinnerung\w*)\b", t) and not re.search(
                     r"\b(einricht\w*|stell\w*|setz\w*)\b", t):
        return {"art": "liste"}
    if re.search(r"\b(l[oö]e?sch\w*|entfern\w*|stornier\w*|"
                 r"brich\w*|abbrech\w*)\b.*\b(alarm\w*|wecker\w*|"
                 r"erinnerung\w*)\b", t):
        return {"art": "loeschen",
                "alle": bool(re.search(r"\balle\w*\b", t))}
    # Alarm fuer Termine
    hat_termin = bool(re.search(r"\btermin\w*\b", t))
    erinnern = bool(re.search(r"\berinner\w*\b", t))
    zeit_genannt = bool(_ZEIT_GENANNT.search(_DATUM.sub(" ", t)))
    datum = _datum_aus(t, jetzt)
    alle = bool(re.search(r"\balle[nrs]?\b", t))
    beide = bool(re.search(r"\b(beide[nrs]?|zwei(?!\s*uhr)|2(?!\s*uhr|:))\b",
                           t))
    titel = None
    if hat_alarm and not hat_termin and not zeit_genannt and datum is None:
        wort = re.search(r"\b(?:fuer|für)\s+(?:den|die|das|dem|meinen|"
                         r"meine|mein)\s+([a-zäöüß][a-zäöüß-]{3,})", t)
        if wort and wort.group(1) not in _KEIN_TITEL:
            titel = wort.group(1)
    if (hat_termin and (hat_alarm or erinnern)) or (
            hat_alarm and not zeit_genannt
            and (datum is not None or alle or beide or titel)):
        auftrag = {"art": "termin_alarm", "tag": None, "uhrzeit": None,
                   "anzahl": None, "vorlauf": None, "datum": datum,
                   "titel": titel, "alle": False, "einzeln": False}
        wort = _TAGWORT.search(t)
        if wort and datum is None:
            auftrag["tag"] = wort.group(1).replace("ü", "ue")
        zeit = re.search(r"\bum\s+(\d{1,2})(?:[:.](\d{2}))?\s*(?:uhr)?\b",
                         t)
        if zeit:
            auftrag["uhrzeit"] = (int(zeit.group(1)),
                                  int(zeit.group(2) or 0))
        if beide:
            auftrag["anzahl"] = 2
        elif alle:
            auftrag["alle"] = True
        elif re.search(r"\b(naechsten|nächsten)\s+termin\b", t):
            auftrag["anzahl"] = 1
        elif re.search(r"\b(den|dem|diesen|einen|diesem)\s+termin\b", t):
            # Ein einzelner Termin ist gemeint; passen mehrere, wird
            # nachgefragt statt geraten.
            auftrag["einzeln"] = True
        auftrag["vorlauf"] = _vorlauf_aus(t)
        return auftrag
    # Timer
    if re.search(r"\b(timer|teimer|eieruhr|kurzzeitwecker)\b", t):
        sek = dauer(t)
        if sek:
            return {"art": "timer", "sekunden": sek,
                    "name": _timer_name(t)}
        return {"art": "frage", "was": "timer"}
    # Erinnerung
    treffer = Z._erinnerung_erkennen(original)
    if treffer:
        zeit_text, inhalt = treffer
        ziel = zeitpunkt(zeit_text, jetzt)
        if ziel is None:
            return {"art": "frage", "was": "erinnerung",
                    "inhalt": inhalt.strip()}
        return {"art": "erinnerung", "zeit": ziel,
                "inhalt": inhalt.strip()}
    # Wecker und Alarm mit Uhrzeit
    if hat_alarm or re.search(r"\bweck\w*\s+mich\b", t):
        ziel = zeitpunkt(t, jetzt)
        name = "alarm" if re.search(r"\balarm\w*\b", t) else "wecker"
        if ziel is None:
            return {"art": "frage", "was": name}
        return {"art": "wecker", "zeit": ziel, "wort": name}
    return None


def ist_alarmbefehl(text):
    """Wahr, wenn dieses Modul zustaendig ist (ohne etwas zu tun)."""
    try:
        return analysiere(text) is not None
    except Exception:
        return False


# ------------------------------------------------------ Speicher

def _schluessel(eintrag):
    roh = "%s|%s|%s" % (eintrag.get("faellig"), eintrag.get("art"),
                        eintrag.get("text"))
    return hashlib.md5(roh.encode("utf-8")).hexdigest()


def anlegen(faellig, art, text, name="", jetzt=None, **extra):
    """Ein Eintrag im Speicher. Gibt ihn zurueck."""
    jetzt = jetzt or datetime.datetime.now()
    eintrag = {"angelegt": jetzt.isoformat(timespec="seconds"),
               "faellig": faellig.isoformat(timespec="seconds"),
               "text": text, "art": art}
    if name:
        eintrag["name"] = name
    eintrag.update(extra)
    liste = Z.lade_erinnerungen()
    liste.append(eintrag)
    Z.speichere_erinnerungen(liste)
    return eintrag


def alle():
    return [e for e in Z.lade_erinnerungen() if not e.get("klingelt")]


# ------------------------------------------------------ Ausfuehren

class Antwort:
    """sprich: der Satz; termine: ein Auftrag fuer den Kalender
    (asynchron, siehe termin_alarme) oder None; offen: eine Frage
    wartet auf Antwort."""

    def __init__(self, sprich="", termine=None, offen=False, anker=None,
                 auto=False):
        self.sprich = sprich
        self.termine = termine
        self.offen = offen
        self.anker = anker        # Kennung eines Timers zum Verankern
        self.auto = auto          # die automatischen Alarme jetzt abgleichen

    def __repr__(self):
        return "Antwort(%r, termine=%s, offen=%s)" % (
            self.sprich, bool(self.termine), self.offen)


_ZAHL_WORT = {2: "zwei", 3: "drei", 4: "vier", 5: "fünf", 6: "sechs"}


def _timer_anlegen(auftrag, jetzt):
    """Legt den Timer VORLAEUFIG an (jetzt + Dauer + 20 Sekunden, mit der
    Markierung ankern) und gibt (Satz, Kennung) zurueck. Der Satz endet
    mit "Ab jetzt."; am Ende der Ansage ruft die Oberflaeche
    verankern(kennung) und der Timer laeuft genau ab diesem Moment."""
    sek = int(auftrag["sekunden"])
    name = auftrag.get("name") or ""
    vorher = len([e for e in Z.lade_erinnerungen()
                  if e.get("art") == "timer" and not e.get("klingelt")])
    vorlaeufig = jetzt + datetime.timedelta(seconds=sek
                                            + ANKER_AUFSCHLAG_SEK)
    kennung = uuid.uuid4().hex[:12]
    anlegen(vorlaeufig, "timer", ("Timer %s" % name).strip(), name, jetzt,
            ankern=True, kennung=kennung, dauer=sek)
    kopf = "Timer %s, %s." % (name, Z.dauer_gesprochen(sek)) if name \
        else "Timer %s." % Z.dauer_gesprochen(sek)
    satz = kopf
    if vorher:
        n = vorher + 1
        satz += " Es laufen jetzt %s Timer." % _ZAHL_WORT.get(n, n)
    satz += " Ab jetzt."
    return satz, kennung


def verankern(kennung, jetzt=None):
    """Verankert einen vorlaeufigen Timer genau: angelegt = jetzt, faellig
    = jetzt + Dauer (ohne Aufschlag), Markierung weg, atomar gespeichert.
    Gibt True zurueck, wenn der Eintrag gefunden wurde."""
    jetzt = jetzt or datetime.datetime.now()
    liste = Z.lade_erinnerungen()
    for e in liste:
        if e.get("kennung") == kennung and e.get("ankern"):
            sek = int(e.get("dauer") or 0)
            if sek <= 0:
                e.pop("ankern", None)
                break
            e["angelegt"] = jetzt.isoformat(timespec="seconds")
            e["faellig"] = (jetzt + datetime.timedelta(seconds=sek)
                            ).isoformat(timespec="seconds")
            e.pop("ankern", None)
            Z.speichere_erinnerungen(liste)
            return True
    return False


def anker_entfernen(kennung):
    """Nur die Markierung weg; der vorlaeufige Wert (Dauer plus 20
    Sekunden) bleibt. True, wenn es etwas zu entfernen gab."""
    liste = Z.lade_erinnerungen()
    for e in liste:
        if e.get("kennung") == kennung and e.get("ankern"):
            e.pop("ankern", None)
            Z.speichere_erinnerungen(liste)
            return True
    return False


def anker_bereinigen():
    """Beim Laden/Start: Markierungen von einem frueheren Lauf entfernen
    (der vorlaeufige Wert bleibt, der Timer geht nicht verloren)."""
    liste = Z.lade_erinnerungen()
    geaendert = False
    for e in liste:
        if e.get("ankern"):
            e.pop("ankern", None)
            geaendert = True
    if geaendert:
        Z.speichere_erinnerungen(liste)
        log("Timer nicht neu verankert")
    return geaendert


def _wecker_anlegen(auftrag, jetzt):
    ziel = auftrag["zeit"]
    wort = "Alarm" if auftrag.get("wort") == "alarm" else "Wecker"
    anlegen(ziel, "wecker", "%s." % wort, "", jetzt)
    return "%s auf %s gestellt, %s." % (wort, uhr_text(ziel),
                                        tag_text(ziel, jetzt))


def _erinnerung_anlegen(auftrag, jetzt):
    ziel = auftrag["zeit"]
    inhalt = auftrag["inhalt"]
    anlegen(ziel, "erinnerung", "Erinnerung: %s." % inhalt, "", jetzt)
    return "Ich erinnere dich %s um %s an %s." % (
        tag_text(ziel, jetzt), uhr_text(ziel), inhalt)


def _liste_sagen(jetzt):
    eintraege = sorted(alle(), key=lambda e: e.get("faellig", ""))
    if not eintraege:
        return "Du hast keinen Alarm gestellt."
    teile = []
    for e in eintraege[:6]:
        try:
            f = datetime.datetime.fromisoformat(e["faellig"])
        except Exception:
            continue
        art = {"timer": "Timer", "wecker": "Wecker",
               "erinnerung": "Erinnerung", "alarm": "Alarm"}.get(
                   e.get("art"), "Alarm")
        if e.get("art") == "timer":
            rest = max(0, int((f - jetzt).total_seconds()))
            teile.append("Timer, noch %s" % Z.dauer_gesprochen(
                int(round(rest / 60.0)) * 60 if rest > 90 else rest))
        else:
            name = ""
            if e.get("art") == "alarm":
                name = ", " + kurz_titel(e.get("titel") or "", 4)
            teile.append("%s um %s %s%s" % (art, uhr_text(f),
                                            tag_text(f, jetzt), name))
    satz = ("Du hast %d Einträge: " % len(eintraege)
            if len(eintraege) > 1 else "Du hast einen Eintrag: ")
    satz += "; ".join(teile) + "."
    if len(eintraege) > 6:
        satz += " Und weitere."
    return satz


def _loeschen(auftrag):
    vorhanden = Z.lade_erinnerungen()
    weg = [e for e in vorhanden if e.get("art") != "timer"
           and not e.get("klingelt")]
    if not weg:
        return "Es ist kein Alarm gestellt."
    behalten = [e for e in vorhanden if e not in weg]
    Z.speichere_erinnerungen(behalten)
    if len(weg) == 1:
        return "Ein Alarm gelöscht."
    return "%d Alarme gelöscht." % len(weg)


def fuehre_aus(auftrag, jetzt=None):
    """Fuehrt einen erkannten Auftrag aus. Gibt eine Antwort zurueck;
    Fehler werden als Satz zurueckgegeben, nie als Ausnahme."""
    jetzt = jetzt or datetime.datetime.now()
    try:
        art = auftrag["art"]
        if art == "timer":
            satz, kennung = _timer_anlegen(auftrag, jetzt)
            return Antwort(satz, anker=kennung)
        if art == "wecker":
            return Antwort(_wecker_anlegen(auftrag, jetzt))
        if art == "erinnerung":
            return Antwort(_erinnerung_anlegen(auftrag, jetzt))
        if art == "liste":
            return Antwort(_liste_sagen(jetzt))
        if art == "loeschen":
            return Antwort(_loeschen(auftrag))
        if art == "termin_alarm":
            return Antwort("", termine=auftrag)
        if art == "auto_schalter":
            return _auto_schalter(auftrag)
        if art == "frage":
            return Antwort(FRAGEN.get(auftrag.get("was"), FRAGEN["alarm"]),
                           offen=True)
    except Exception as fehler:
        log("Alarm einrichten: %s" % type(fehler).__name__, "error")
        return Antwort("Das hat nicht geklappt. %s" % BEISPIEL)
    return Antwort("Das habe ich nicht verstanden. %s" % BEISPIEL)


BEISPIEL = "Sag zum Beispiel: Timer auf zehn Minuten."
FRAGEN = {
    "timer": "Wie lange soll der Timer laufen?",
    "wecker": "Für wann soll der Wecker sein?",
    "alarm": ("Für wann soll der Alarm sein? Sag zum Beispiel: um sieben "
              "Uhr, oder: für meine Termine."),
    "erinnerung": "Für wann soll ich dich erinnern?",
}
NICHTS = "Ich habe nichts eingerichtet."
NICHTS_STILLE = "Ich habe keine Antwort gehört. Ich habe nichts eingerichtet."
NICHTS_UNKLAR = ("Das habe ich nicht verstanden. Ich habe nichts "
                 "eingerichtet.")


# ------------------------------------------------------ Termine

def termin_kennung(termin):
    """Stabile Kennung eines Termins aus Beginn, Titel und (bei einem
    Termin im Webseitenkalender) dessen Kennung. Die Alarme zu einem
    Termin tragen sie als "termin"."""
    herkunft = ("|" + termin["kennung"]
                if str(termin.get("kennung") or "").startswith("w:")
                else "")
    return hashlib.md5(("%s|%s%s" % (
        termin["beginn"].isoformat(), termin.get("titel", ""), herkunft)
    ).encode("utf-8")).hexdigest()[:12]


def _lokal(liste):
    """Beginn als Ortszeit ohne Zone (Google und iCal liefern Zonen)."""
    return [dict(t, beginn=lokal_ohne_zone(t["beginn"]))
            if t.get("beginn") is not None else t for t in liste]


def _termine_waehlen(auftrag, liste, jetzt):
    """Die Termine, fuer die Alarme gestellt werden: Zukunft, nicht
    ganztaegig, nach Beginn sortiert; dazu die genannten Einschraenkungen
    (Datum, Tag, Titel, Uhrzeit, gewaehlte Beginne, Anzahl)."""
    # Termine mit Zeitzone (Google, iCal) werden zu Ortszeit ohne Zone;
    # sonst scheitert jeder Vergleich mit der Uhr (TypeError).
    kommende = [t for t in _lokal(liste)
                if t.get("beginn") is not None and not t.get("ganztag")
                and t["beginn"] > jetzt]
    kommende.sort(key=lambda t: t["beginn"])
    datum = auftrag.get("datum")
    if datum is None and auftrag.get("tag"):
        tage = {"heute": 0, "morgen": 1, "uebermorgen": 2}.get(
            auftrag["tag"])
        if tage is not None:
            datum = jetzt.date() + datetime.timedelta(days=tage)
    if datum is not None:
        kommende = [t for t in kommende if t["beginn"].date() == datum]
    if auftrag.get("titel"):
        wort = auftrag["titel"].lower()
        kommende = [t for t in kommende
                    if wort in (t.get("titel") or "").lower()]
    if auftrag.get("uhrzeit") is not None:
        h, m = auftrag["uhrzeit"]
        kommende = [t for t in kommende
                    if (t["beginn"].hour, t["beginn"].minute) == (h, m)]
    if auftrag.get("auswahl"):
        wahl = set(auftrag["auswahl"])
        kommende = [t for t in kommende if t["beginn"] in wahl]
    if auftrag.get("anzahl"):
        kommende = kommende[:int(auftrag["anzahl"])]
    return kommende


def _kalender_fehler_satz(fehler, liste):
    """Der Satz, wenn der Kalenderzugriff scheiterte (sonst leer). Eine
    abgelaufene Google-Anmeldung wird beim Namen genannt."""
    if not fehler or liste:
        return ""
    import assi_kalender as KAL
    if KAL.ist_abgelaufen(fehler):
        return KAL.ABGELAUFEN_SATZ + " Es wurde nichts eingerichtet."
    return NICHT_ERREICHBAR_SATZ


def tag_wort(beginn, jetzt):
    """heute, morgen, uebermorgen, am Mittwoch (innerhalb einer Woche),
    sonst am 21.10."""
    tage = (beginn.date() - jetzt.date()).days
    if tage == 0:
        return "heute"
    if tage == 1:
        return "morgen"
    if tage == 2:
        return "übermorgen"
    if 0 < tage < 7:
        return "am %s" % _WOCHENTAG_NAME[beginn.weekday()]
    return "am %d.%d." % (beginn.day, beginn.month)


def _schon_gesagt(termine, jetzt):
    """Der Satz zu Terminen, fuer die es schon Alarme gibt."""
    tage = [tag_wort(t["beginn"], jetzt) for t in termine]
    if len(tage) == 1:
        return "Für den Termin %s gibt es schon Alarme." % tage[0]
    return ("Für die Termine %s gibt es schon Alarme."
            % " und ".join(tage))


def _frage_wahl(termine, jetzt):
    """Eine Rueckfrage in einem Satz, welcher Termin gemeint ist."""
    teile = ["%s um %s" % (tag_wort(t["beginn"], jetzt),
                           uhr_text(t["beginn"])) for t in termine[:4]]
    return "Für welchen Termin soll ich Alarme stellen: %s?" % \
        " oder ".join(teile)


def termin_alarme(auftrag, kalender=None, jetzt=None):
    """Der Satz zu den Termin-Alarmen (Kurzform fuer Tests und alte
    Aufrufer); siehe termin_alarme_voll."""
    return termin_alarme_voll(auftrag, kalender, jetzt)[0]


def termin_alarme_voll(auftrag, kalender=None, jetzt=None):
    """(Satz, Wahl): Der Satz zu den Termin-Alarmen, bei der echten
    Kalenderabfrage mit den Hinweisen zu den Kalendern (einer nicht
    erreichbar, Auswahl offen). Wahl ist None oder ein Woerterbuch mit
    auftrag und kandidaten (Beginne): Der Satz ist dann eine Rueckfrage,
    welcher Termin gemeint ist. Blockiert (Netz): nur aus einem
    Hintergrundfaden aufrufen."""
    echt = kalender is None
    satz, wahl = _termin_alarme_satz(auftrag, kalender, jetzt)
    if echt:
        try:
            import assi_kalender as KAL
            hinweise = [h for h in KAL.hinweise_holen() if h not in satz]
            if hinweise:
                satz = "%s %s" % (satz, " ".join(hinweise))
        except Exception as fehler:
            log("Termin-Hinweise: %s" % fehler_ort(fehler), "error")
    return satz, wahl


def _termin_alarme_satz(auftrag, kalender=None, jetzt=None):
    """Stellt Alarme fuer Termine aus dem Kalender. Gibt (Satz, Wahl)
    zurueck. kalender(von, tage) -> (liste, fehler), Vorgabe
    assi_kalender.termine. Fehler werden zum Satz, nie zur Ausnahme."""
    jetzt = jetzt or datetime.datetime.now()
    try:
        if kalender is None:
            import assi_kalender as KAL
            kalender = lambda von, tage: KAL.termine(von, tage, 250)
        tag = auftrag.get("tag")
        datum = auftrag.get("datum")
        weit = bool(auftrag.get("alle") or auftrag.get("anzahl")
                    or auftrag.get("titel") or auftrag.get("uhrzeit")
                    or auftrag.get("einzeln") or auftrag.get("auswahl"))
        von = jetzt.date()
        tage = AUTO_TAGE if weit else 2
        if datum is not None:
            von, tage = datum, 1
        elif tag == "morgen":
            von = von + datetime.timedelta(days=1)
            tage = 1
        elif tag == "uebermorgen":
            von = von + datetime.timedelta(days=2)
            tage = 1
        elif tag == "heute":
            tage = 1
        liste, fehler = kalender(von, tage)
        keine_verbindung = _kalender_fehler_satz(fehler, liste)
        if keine_verbindung:
            return keine_verbindung, None
        termine = _termine_waehlen(auftrag, liste, jetzt)
        if not termine and not weit and not tag and datum is None:
            # Heute und morgen leer: eine Woche weiter schauen.
            liste, fehler = kalender(jetzt.date(), 7)
            keine_verbindung = _kalender_fehler_satz(fehler, liste)
            if keine_verbindung:
                return keine_verbindung, None
            termine = _termine_waehlen(auftrag, liste, jetzt)
        if not termine:
            if auftrag.get("uhrzeit"):
                return "Ich finde keinen Termin zu dieser Uhrzeit.", None
            if datum is not None or auftrag.get("titel"):
                return "Ich finde dazu keinen Termin.", None
            return "Ich finde keinen kommenden Termin.", None
        if (auftrag.get("einzeln") and not auftrag.get("anzahl")
                and len(termine) > 1):
            # Nichts raten: ein Satz Rueckfrage, die Antwort wertet der
            # Dialog aus.
            return _frage_wahl(termine, jetzt), {
                "auftrag": auftrag,
                "kandidaten": [t["beginn"] for t in termine]}
        vorlauf = auftrag.get("vorlauf")
        minuten = ((int(vorlauf), 0) if vorlauf else STANDARD_VORLAUF)
        gestellt, schon = [], []
        liste_neu = [e for e in Z.lade_erinnerungen()]
        vorhanden = {e.get("termin") for e in liste_neu
                     if e.get("art") == "alarm" and e.get("termin")
                     and not e.get("klingelt")}
        for termin in termine:
            kennung = termin_kennung(termin)
            if kennung in vorhanden:
                schon.append(termin)
                continue
            titel = kurz_titel(termin.get("titel"))
            for v in minuten:
                faellig = termin["beginn"] - datetime.timedelta(minutes=v)
                if faellig <= jetzt:
                    continue
                text = ("In %d Minuten: %s" % (v, titel) if v
                        else "Termin jetzt: %s" % titel)
                liste_neu.append({
                    "angelegt": jetzt.isoformat(timespec="seconds"),
                    "faellig": faellig.isoformat(timespec="seconds"),
                    "text": text, "art": "alarm", "termin": kennung,
                    "titel": titel})
            gestellt.append(termin)
        if gestellt:
            Z.speichere_erinnerungen(liste_neu)
        if not gestellt:
            if schon:
                return _schon_gesagt(schon, jetzt), None
            return "Ich habe nichts eingerichtet.", None
        teile = ["%s, %s" % (uhr_text(t["beginn"]),
                             kurz_titel(t.get("titel")))
                 for t in gestellt]
        wann = tag_text(gestellt[0]["beginn"], jetzt)
        wann = {"morgen früh": "morgen"}.get(wann, wann)
        anzahl = len(gestellt)
        kopf = ("Für deinen Termin %s habe ich Alarme gestellt: " % wann
                if anzahl == 1 else
                "Für deine %s Termine %s habe ich Alarme gestellt: "
                % ({2: "zwei", 3: "drei"}.get(anzahl, str(anzahl)), wann))
        satz = kopf + ". ".join(teile) + "."
        if vorlauf:
            satz += " Jeweils %d Minuten vorher und zum Termin." % vorlauf
        else:
            satz += " Jeweils 30 Minuten vorher und zum Termin."
        if schon:
            satz += " " + _schon_gesagt(schon, jetzt).replace(
                "gibt es", "gab es")
        return satz, None
    except Exception as fehler:
        log("Termin-Alarme: %s" % fehler_ort(fehler), "error")
        return PROGRAMMFEHLER_SATZ, None


# ------------------------------------------------------ Automatische Alarme
#
# Die Assistenz richtet von selbst Alarme fuer alle Termine der naechsten
# AUTO_TAGE Tage ein (beide Kalender, Block 407): 30 Minuten vorher und
# zum Termin (STANDARD_VORLAUF), ganztaegige Termine ausgenommen. Der
# Abgleich ist idempotent: Jeder Alarm hat eine stabile auto_id aus Termin
# (Kalender, Kennung, Beginn, Titel) und Vorlauf. Verschobene Termine
# bekommen neue Alarme, die alten verschwinden; ebenso bei geloeschten.
# Automatische Alarme tragen "auto": true in alarme.json - Alarme, Timer
# und Wecker von Hand bleiben unberuehrt.

AUTO_TAGE = 14
AUTO_ABGLEICH_SEK = 300
AUTO_FEHLER_PAUSE_SEK = 3600


def auto_termine_holen(kalender=None, jetzt=None):
    """Holt die Termine fuer den Abgleich (Netz: nur im Hintergrund).
    Gibt None zurueck, wenn gar kein Kalender eingerichtet ist, sonst ein
    Woerterbuch mit liste, fehler, vollstaendig und hinweise."""
    jetzt = jetzt or datetime.datetime.now()
    hinweise = []
    vollstaendig = True
    if kalender is None:
        import assi_kalender as KAL
        if not (KAL.freigegeben() or KAL.ical_adresse()):
            return None
        kalender = lambda von, tage: KAL.termine(von, tage, 250)
        liste, fehler = kalender(jetzt.date(), AUTO_TAGE)
        vollstaendig = not KAL.ausgefallen()
        hinweise = KAL.hinweise_holen()
    else:
        liste, fehler = kalender(jetzt.date(), AUTO_TAGE)
    return {"liste": liste or [], "fehler": fehler or "",
            "vollstaendig": vollstaendig, "hinweise": hinweise}


def auto_entfernen():
    """Entfernt alle automatischen Alarme, die noch nicht klingeln. Gibt
    die Anzahl zurueck."""
    liste = Z.lade_erinnerungen()
    rest = [e for e in liste if not e.get("auto") or e.get("klingelt")]
    if len(rest) != len(liste):
        Z.speichere_erinnerungen(rest)
    return len(liste) - len(rest)


def _auto_id(kennung, vorlauf):
    return hashlib.md5(("auto|%s|%d" % (kennung, vorlauf)).encode("utf-8")
                       ).hexdigest()[:12]


def auto_anwenden(abruf, jetzt=None, an=True):
    """Gleicht die automatischen Alarme mit den Terminen ab (nur Dateizugriff,
    kein Netz; im Hauptfaden aufrufen, damit nichts neben dem AlarmDienst
    schreibt). Gibt neu_alarme, neu_termine, entfernt, fehler zurueck."""
    jetzt = jetzt or datetime.datetime.now()
    ergebnis = {"neu_alarme": 0, "neu_termine": 0, "entfernt": 0,
                "fehler": ""}
    if not an:
        ergebnis["entfernt"] = auto_entfernen()
        return ergebnis
    if abruf is None:
        return ergebnis
    liste, fehler = abruf["liste"], abruf["fehler"]
    if fehler and not liste:
        ergebnis["fehler"] = fehler          # bestehende Alarme bleiben
        return ergebnis
    termine = _termine_waehlen({}, liste, jetzt)
    termine = [t for t in termine
               if t["beginn"] <= jetzt + datetime.timedelta(days=AUTO_TAGE)]
    bestand = Z.lade_erinnerungen()
    von_hand = {e.get("termin") for e in bestand
                if e.get("art") == "alarm" and not e.get("auto")
                and e.get("termin") and not e.get("klingelt")}
    soll = {}
    termin_von_id = {}
    for termin in termine:
        kennung = termin_kennung(termin)
        if kennung in von_hand:
            continue                          # von Hand schon eingerichtet
        titel = kurz_titel(termin.get("titel"))
        for v in STANDARD_VORLAUF:
            faellig = termin["beginn"] - datetime.timedelta(minutes=v)
            if faellig <= jetzt:
                continue
            aid = _auto_id(kennung, v)
            soll[aid] = {
                "angelegt": jetzt.isoformat(timespec="seconds"),
                "faellig": faellig.isoformat(timespec="seconds"),
                "text": ("In %d Minuten: %s" % (v, titel) if v
                         else "Termin jetzt: %s" % titel),
                "art": "alarm", "termin": kennung, "titel": titel,
                "auto": True, "auto_id": aid}
            termin_von_id[aid] = kennung
    vorhanden = {e.get("auto_id") for e in bestand if e.get("auto")}
    neu = [soll[a] for a in soll if a not in vorhanden]
    behalten, entfernt = [], 0
    for e in bestand:
        if (e.get("auto") and not e.get("klingelt")
                and e.get("auto_id") not in soll
                and abruf.get("vollstaendig", True)):
            entfernt += 1                     # verschoben oder geloescht
            continue
        behalten.append(e)
    if neu or entfernt:
        Z.speichere_erinnerungen(behalten + neu)
    ergebnis["neu_alarme"] = len(neu)
    ergebnis["neu_termine"] = len({termin_von_id[e["auto_id"]]
                                   for e in neu})
    ergebnis["entfernt"] = entfernt
    return ergebnis


def auto_satz(ergebnis):
    """Die Ansage zum Abgleich: nur wenn etwas Neues dazukam."""
    n = (ergebnis or {}).get("neu_termine", 0)
    if not n:
        return ""
    wort = "einen Termin" if n == 1 else "%s Termine" % (
        _ZAHL_WORT.get(n, n))
    return "Ich habe Alarme für %s eingerichtet." % wort


def auto_fehler_satz(fehler):
    """Die Ansage, wenn der Abgleich am Kalender scheiterte."""
    import assi_kalender as KAL
    if KAL.ist_abgelaufen(fehler):
        return KAL.ABGELAUFEN_SATZ
    return "Der Kalender ist gerade nicht erreichbar."


def _auto_schalter(auftrag):
    """Sprachbefehl: Alarme fuer Termine automatisch ein- oder ausschalten."""
    import assi_einstellungen as E
    an = bool(auftrag.get("an"))
    E.setze_auto_alarme(an)
    if an:
        return Antwort("Automatische Alarme für Termine sind an. Ich "
                       "gleiche gleich mit dem Kalender ab.", auto=True)
    n = auto_entfernen()
    if n:
        return Antwort("Automatische Alarme für Termine sind aus. Ich "
                       "habe die %d automatischen Alarme entfernt." % n
                       if n > 1 else "Automatische Alarme für Termine "
                       "sind aus. Ich habe den automatischen Alarm "
                       "entfernt.")
    return Antwort("Automatische Alarme für Termine sind aus. Es gab "
                   "keine automatischen Alarme zu entfernen.")


def wahl_aufloesen(text, kandidaten, jetzt):
    """Die gewaehlten Beginne aus der Antwort auf "Fuer welchen Termin?":
    Wochentag, heute/morgen/uebermorgen, erster/zweiter/letzter, beide
    oder alle. Leer, wenn nichts Eindeutiges dasteht."""
    t = (text or "").lower()
    if re.search(r"\b(beide[nrs]?|alle[nrs]?)\b", t):
        return list(kandidaten)
    gewaehlt = []
    for wort in _WOCHENTAG.finditer(t):
        nr = _WOCHENTAG_NR[wort.group(1)]
        gewaehlt += [k for k in kandidaten if k.weekday() == nr]
    for wort, tage in (("heute", 0), ("morgen", 1), ("uebermorgen", 2),
                       ("übermorgen", 2)):
        if re.search(r"\b%s\b" % wort, t):
            ziel = jetzt.date() + datetime.timedelta(days=tage)
            gewaehlt += [k for k in kandidaten if k.date() == ziel]
    if re.search(r"\b(erst\w*|fr\u00fch\w*|naechst\w*|n\u00e4chst\w*)\b",
                 t):
        gewaehlt.append(kandidaten[0])
    elif re.search(r"\b(zweit\w*)\b", t) and len(kandidaten) > 1:
        gewaehlt.append(kandidaten[1])
    elif re.search(r"\b(letzt\w*|spaet\w*|sp\u00e4t\w*)\b", t):
        gewaehlt.append(kandidaten[-1])
    eindeutig = []
    for k in gewaehlt:
        if k not in eindeutig:
            eindeutig.append(k)
    return eindeutig


# ------------------------------------------------------ Dialog

class AlarmDialog:
    """Ein Zeitbefehl von der Aeusserung bis zur Einrichtung. Fehlt
    etwas, wird genau einmal nachgefragt; eine unklare oder leere
    Antwort heisst: nichts eingerichtet."""

    def __init__(self, uhr=None):
        self._uhr = uhr or datetime.datetime.now
        self.zustand = None            # None oder "frage"
        self._frage = None

    @property
    def offen(self):
        return self.zustand is not None

    def abbrechen(self):
        war = self.offen
        self.zustand = None
        self._frage = None
        return Antwort(NICHTS if war else "")

    def starten(self, text):
        self.zustand = None
        self._frage = None
        auftrag = analysiere(text, self._uhr())
        if auftrag is None:
            return Antwort()
        antwort = fuehre_aus(auftrag, self._uhr())
        if antwort.offen:
            self.zustand = "frage"
            self._frage = auftrag
        return antwort

    def wahl_setzen(self, auftrag, kandidaten):
        """Nach der Rueckfrage, welcher Termin gemeint ist: Die naechste
        Aeusserung waehlt unter den Beginnen."""
        self.zustand = "frage"
        self._frage = {"was": "wahl", "auftrag": auftrag,
                       "kandidaten": list(kandidaten)}

    def antwort(self, text):
        """Die Aeusserung auf die Rueckfrage. Jeder Weg endet mit einem
        Satz: Auftrag verstanden, nicht verstanden oder keine Antwort."""
        frage, self._frage = self._frage, None
        self.zustand = None
        if not frage:
            return Antwort(NICHTS)
        if not (text or "").strip():
            return Antwort(NICHTS_STILLE)
        jetzt = self._uhr()
        was = frage.get("was")
        t = (text or "").strip()
        auftrag = None
        if was == "wahl":
            auswahl = wahl_aufloesen(t, frage["kandidaten"], jetzt)
            if auswahl:
                auftrag = dict(frage["auftrag"], einzeln=False,
                               auswahl=auswahl)
                return Antwort("", termine=auftrag)
            return Antwort(NICHTS_UNKLAR + " Sag zum Beispiel: Alarm für "
                           "den Mittwoch.")
        if was == "timer":
            sek = dauer(t)
            if sek:
                auftrag = {"art": "timer", "sekunden": sek,
                           "name": _timer_name(t)}
        elif was in ("wecker", "alarm"):
            if re.search(r"\btermin\w*\b", t):
                auftrag = analysiere("alarm " + t, jetzt)
            else:
                ziel = zeitpunkt(t, jetzt)
                if ziel is not None:
                    auftrag = {"art": "wecker", "zeit": ziel, "wort": was}
        elif was == "erinnerung":
            ziel = zeitpunkt(t, jetzt)
            if ziel is not None:
                auftrag = {"art": "erinnerung", "zeit": ziel,
                           "inhalt": frage.get("inhalt") or "etwas"}
        if auftrag is None:
            return Antwort(NICHTS_UNKLAR)
        return fuehre_aus(auftrag, jetzt)


# ------------------------------------------------------ Klingeln

def ansage(eintrag):
    """Der Text, der beim Klingeln gesprochen wird."""
    art = eintrag.get("art")
    if art == "timer":
        name = eintrag.get("name") or ""
        return ("Timer %s abgelaufen." % name if name
                else "Timer abgelaufen.")
    return eintrag.get("text") or "Alarm."


def verpasst_text(eintrag, f):
    art = eintrag.get("art")
    uhr = uhr_text(f)
    if art == "timer":
        return "Dein Timer ist um %s abgelaufen." % uhr
    if art == "wecker":
        return "Du hattest einen Wecker um %s." % uhr
    if art == "erinnerung":
        return "Du hattest eine Erinnerung um %s." % uhr
    return "Du hattest einen Alarm um %s." % uhr


class AlarmDienst(QObject):
    """Prueft jede Sekunde, was faellig ist, und laesst es klingeln.

    Signale: klingelt(text) bei jedem Anlauf (erst sofort, dann alle 20
    Sekunden), gestoppt(), unbestaetigt() nach 5 Minuten,
    nachgemeldet(text) einmal beim Start fuer Verpasstes."""

    klingelt = Signal(str)
    gestoppt = Signal()
    unbestaetigt = Signal()
    nachgemeldet = Signal(str)

    def __init__(self, parent=None, uhr=None, takt_ms=1000):
        super().__init__(parent)
        self._uhr = uhr or datetime.datetime.now
        self._ringt = {}          # Schluessel -> {"eintrag", "seit", "letzte"}
        self.klingel_zaehler = 0
        self._takt = QTimer(self)
        self._takt.setInterval(int(takt_ms))
        self._takt.timeout.connect(self.pruefen)

    def starten(self):
        """Beim Start: Verpasstes einmal nachmelden, dann Takt."""
        self.beim_start()
        self._takt.start()

    def beenden(self):
        self._takt.stop()

    def klingelt_gerade(self):
        return bool(self._ringt)

    # ------------------------------------------------ Start

    def beim_start(self, jetzt=None):
        """Was waehrend der Abwesenheit faellig war, wird einmal
        gemeldet und entfernt - nie endlos."""
        jetzt = jetzt or self._uhr()
        anker_bereinigen()
        liste = Z.lade_erinnerungen()
        verpasst, rest = [], []
        for e in liste:
            try:
                f = datetime.datetime.fromisoformat(e["faellig"])
            except Exception:
                continue                # unbrauchbar: verwerfen
            if f <= jetzt:
                verpasst.append((f, e))
            else:
                rest.append(e)
        if not verpasst:
            return
        Z.speichere_erinnerungen(rest)
        verpasst.sort(key=lambda p: p[0])
        saetze = [verpasst_text(e, f) for f, e in
                  verpasst[:NACHMELDEN_HOECHSTENS]]
        if len(verpasst) > NACHMELDEN_HOECHSTENS:
            saetze.append("Und %d weitere."
                          % (len(verpasst) - NACHMELDEN_HOECHSTENS))
        log("Verpasste Alarme nachgemeldet: %d" % len(verpasst))
        self.nachgemeldet.emit(" ".join(saetze))

    # ------------------------------------------------ Takt

    def pruefen(self, jetzt=None):
        jetzt = jetzt or self._uhr()
        liste = Z.lade_erinnerungen()
        geaendert = False
        for e in liste:
            if e.get("klingelt"):
                continue
            try:
                f = datetime.datetime.fromisoformat(e["faellig"])
            except Exception:
                continue
            if f <= jetzt:
                e["klingelt"] = True
                e["klingelt_seit"] = jetzt.isoformat(timespec="seconds")
                self._ringt[_schluessel(e)] = {"eintrag": e, "seit": jetzt,
                                               "letzte": None}
                geaendert = True
        if geaendert:
            Z.speichere_erinnerungen(liste)
            log("Alarm klingelt (%d)" % len(self._ringt))
        texte, ende = [], []
        for schluessel, r in list(self._ringt.items()):
            if (jetzt - r["seit"]).total_seconds() >= KLINGELN_MAX_SEK:
                ende.append(schluessel)
            elif (r["letzte"] is None or (jetzt - r["letzte"]
                                          ).total_seconds()
                  >= WIEDERHOLEN_SEK):
                r["letzte"] = jetzt
                t = ansage(r["eintrag"])
                if t not in texte:
                    texte.append(t)
        if texte:
            self.klingel_zaehler += 1
            self.klingelt.emit(" ".join(texte))
        if ende:
            self._entfernen(ende)
            log("Alarm nach 5 Minuten beendet, nicht bestaetigt")
            self.unbestaetigt.emit()

    def _entfernen(self, schluessel_liste):
        weg = set(schluessel_liste)
        for s in weg:
            self._ringt.pop(s, None)
        rest = [e for e in Z.lade_erinnerungen()
                if _schluessel(e) not in weg]
        Z.speichere_erinnerungen(rest)

    def stopp(self):
        """Beendet alles, was klingelt. Gibt die Anzahl zurueck."""
        if not self._ringt:
            return 0
        n = len(self._ringt)
        self._entfernen(list(self._ringt))
        self._ringt.clear()
        log("Alarm gestoppt (%d)" % n)
        self.gestoppt.emit()
        return n
