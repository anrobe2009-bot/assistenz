"""Assistenz - der Google-Kalender.

WARUM OAUTH UND KEIN SCHLUESSEL

Ein Schluessel gaebe jedem Zugriff auf den Kalender, der ihn
hat. Google verlangt deshalb, dass der Besitzer selbst
zustimmt: einmal im Browser anmelden, danach merkt sich das
Programm die Erlaubnis in google_freigabe.json.

Laeuft die Erlaubnis ab, wird sie still erneuert. Nur wenn das
scheitert, muss noch einmal jemand an den Browser - und das wird
dann gesagt, nicht stumm hingenommen.

DER BENUTZER TEILT DEN KALENDER

Er fuehrt ihn gemeinsam mit seiner Frau. Beide sehen dieselben
Termine, und ein Eintrag von hier erscheint auch bei ihr. Das
ist gewollt, gehoert aber gesagt, wenn etwas angelegt wird.

ZEITEN WERDEN NIE GERATEN

Ein Termin ohne Uhrzeit ist ein ganztaegiger Termin, kein
Termin um Mitternacht. Wer das verwechselt, traegt die
Zahnarztsitzung um null Uhr ein - und ein blinder Nutzer sieht
es nicht.

Die Zeitzone steht fest auf Europe/Berlin. Sie aus dem System zu
holen klingt sauberer, geht aber schief, sobald jemand die
Systemzeit auf UTC stellt.
"""

import datetime
import logging
import os
import re
import threading

_log = logging.getLogger("assistenz.kalender")

ORDNER = os.path.dirname(os.path.abspath(__file__))
ZUGANG = os.path.join(ORDNER, "google_zugang.json")
FREIGABE = os.path.join(ORDNER, "google_freigabe.json")

# Lesen und schreiben. Nur lesen waere zu wenig - der Benutzer will
# Termine auch eintragen.
RECHTE = ["https://www.googleapis.com/auth/calendar"]

ZEITZONE = "Europe/Berlin"

WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag",
              "Freitag", "Samstag", "Sonntag")

_DIENST = None

# Die Google-App steht im Testmodus: Die Erlaubnis laeuft dann sieben
# Tage nach der Erteilung ab (Fehler "invalid_grant" beim Erneuern). Die
# Freigabedatei kennt kein Ausstellungsdatum (nur das Ende des kurzen
# Zugriffsschluessels, etwa eine Stunde). Das Ablaufen wird deshalb am
# Fehler erkannt und klar gesagt, nie still hingenommen.
ABGELAUFEN_SATZ = ("Die Google-Anmeldung ist abgelaufen. "
                   "Bitte neu anmelden.")


def ist_abgelaufen(fehler):
    """Heisst dieser Fehler, dass die Anmeldung neu erteilt werden muss?"""
    text = str(fehler or "").lower()
    return ("invalid_grant" in text or "expired or revoked" in text
            or text == ABGELAUFEN_SATZ.lower())


def _zugriff_fehler(fehler, vorsatz):
    """Der gesprochene Satz zu einem gescheiterten Zugriff. Ins Log kommt
    nur das Wort invalid_grant oder der Fehlertyp, nie der Text."""
    global _DIENST
    if ist_abgelaufen(fehler):
        _DIENST = None
        _log.warning("Kalender: invalid_grant")
        return ABGELAUFEN_SATZ
    _log.warning("Kalender: %s", type(fehler).__name__)
    return "%s: %s" % (vorsatz, fehler)


def konto():
    """Der Kontoname aus der lokalen Freigabedatei (ohne Netz), oder
    leer. Nur fuer die Anzeige, nie fuer das Log."""
    try:
        import json
        with open(FREIGABE, encoding="utf-8") as datei:
            wert = (json.load(datei) or {}).get("account")
        if isinstance(wert, str) and wert.strip():
            return wert.strip()
    except Exception:
        pass
    return ""


def status():
    """Zustand der Anmeldung fuer die Einstellungsseite: Wort
    "angemeldet", "nicht", "abgelaufen" oder "fehler". Kann im Netz
    warten (Erneuern): nur aus einem Hintergrundfaden aufrufen."""
    if not freigegeben():
        return {"zustand": "nicht", "konto": ""}
    try:
        dienst, fehler = _dienst()
    except Exception as ausnahme:
        if ist_abgelaufen(ausnahme):
            return {"zustand": "abgelaufen", "konto": ""}
        _log.warning("Kalender-Status: %s", type(ausnahme).__name__)
        return {"zustand": "fehler", "konto": ""}
    if dienst is not None:
        erg = {"zustand": "angemeldet", "konto": konto(),
               "webseite": "fehler", "kandidaten": []}
        try:
            z = kalender_zustand(dienst)
            erg["webseite"] = z["zustand"]
            erg["kandidaten"] = z["kandidaten"]
        except Exception as ausnahme:
            if ist_abgelaufen(ausnahme):
                return {"zustand": "abgelaufen", "konto": ""}
        return erg
    if ist_abgelaufen(fehler) or "noch nicht freigegeben" in fehler:
        return {"zustand": "abgelaufen", "konto": ""}
    return {"zustand": "fehler", "konto": ""}


# ------------------------------------------------------ Zwei Kalender
#
# Familienkalender = der Hauptkalender ("primary"). Webseitenkalender =
# der einzige weitere Kalender mit Schreibrecht (Besitzer oder Autor),
# kein Geburtstags- und kein Feiertagskalender. Beide heissen in Google
# oft gleich, Namen taugen also nicht zur Unterscheidung. Die ID des
# Webseitenkalenders steht in einstellungen.json (kalender.webseite),
# nie im Log. Eine Kennung eines Termins im Webseitenkalender beginnt
# mit "w:", alles andere gehoert zum Familienkalender.

FAMILIE = "familie"
WEBSEITE = "webseite"
NAMEN = {FAMILIE: "Familienkalender", WEBSEITE: "Webseitenkalender"}
SCHREIBRECHT = ("owner", "writer", "writerWithoutPrivateAccess")
NEBEN_KENNUNG = "w:"

NEU_ANMELDEN_SATZ = "Für den zweiten Kalender bitte neu anmelden."
RUECKFRAGE_SATZ = ("Es gibt mehrere Kalender, in die ich schreiben darf. "
                   "Bitte wähle auf der Seite Kalender den "
                   "Webseitenkalender aus.")

_ZUSTAND = {}            # Ergebnis der Kalenderliste, einmal je Sitzung
_GEMELDET = set()        # welche Hinweise schon gesagt wurden
_HINWEISE = []           # Hinweise, die der Aufrufer sagen soll
_SPERRE = threading.Lock()
_FADEN = threading.local()   # Was der letzte termine()-Aufruf dieses Fadens sah


def ausgefallen():
    """Die Rollen (familie/webseite), die beim letzten termine()-Aufruf
    dieses Fadens nicht antworteten. Wer daraus Termine ableitet (die
    automatischen Alarme), darf bei Luecken nichts entfernen."""
    return list(getattr(_FADEN, "ausfall", []))


def kalender_vergessen():
    """Die Kalenderliste wird beim naechsten Zugriff neu geholt."""
    with _SPERRE:
        _ZUSTAND.clear()


def hinweis_vormerken(schluessel, satz):
    """Merkt einen Satz zum Sagen vor, jeden Schluessel nur einmal."""
    with _SPERRE:
        if schluessel in _GEMELDET:
            return
        _GEMELDET.add(schluessel)
        _HINWEISE.append(satz)


def hinweis_zuruecknehmen(schluessel):
    """Ein Kalender antwortet wieder: Ein spaeterer Ausfall wird neu
    gesagt."""
    with _SPERRE:
        _GEMELDET.discard(schluessel)


def hinweise_holen():
    """Die vorgemerkten Saetze (und leert die Liste)."""
    with _SPERRE:
        saetze = list(_HINWEISE)
        del _HINWEISE[:]
    return saetze


def kennung_teilen(kennung):
    """(Rolle, Google-Kennung) einer internen Kennung."""
    kennung = kennung or ""
    if kennung.startswith(NEBEN_KENNUNG):
        return WEBSEITE, kennung[len(NEBEN_KENNUNG):]
    return FAMILIE, kennung


def kennung_bauen(rolle, google_kennung):
    google_kennung = google_kennung or ""
    if rolle == WEBSEITE and google_kennung:
        return NEBEN_KENNUNG + google_kennung
    return google_kennung


def _kein_nebenkalender(eintrag):
    """Geburtstage, Feiertage und aehnliches sind keine Ziele."""
    kennung = (eintrag.get("id") or "").lower()
    return ("#holiday@" in kennung or "#contacts@" in kennung
            or "addressbook" in kennung or "#weather@" in kennung)


def webseite_waehlen(eintraege, gespeichert=""):
    """Aus der Kalenderliste: (zustand, id, kandidaten).

    zustand: "gefunden" (id gesetzt), "nicht" (keiner) oder "mehrere"
    (kandidaten: Liste (id, Anzeigename), nichts wird geraten). Eine
    gespeicherte ID, die noch schreibbar ist, gilt vor allem anderen."""
    kandidaten = []
    for eintrag in eintraege or []:
        if eintrag.get("primary") or not eintrag.get("id"):
            continue
        if eintrag.get("accessRole") not in SCHREIBRECHT:
            continue
        if _kein_nebenkalender(eintrag):
            continue
        name = (eintrag.get("summaryOverride")
                or eintrag.get("summary") or "").strip()
        kandidaten.append((eintrag["id"], name))
    if gespeichert and any(k[0] == gespeichert for k in kandidaten):
        return "gefunden", gespeichert, kandidaten
    if len(kandidaten) == 1:
        return "gefunden", kandidaten[0][0], kandidaten
    if not kandidaten:
        return "nicht", "", []
    return "mehrere", "", kandidaten


def _gespeicherte_webseite():
    try:
        import assi_einstellungen as _E
        wert = ((_E.lade_einstellungen() or {}).get("kalender")
                or {}).get("webseite")
        return wert.strip() if isinstance(wert, str) else ""
    except Exception:
        return ""


def webseite_speichern(kennung):
    """Merkt die Webseitenkalender-ID in einstellungen.json (nie im Log)."""
    try:
        import assi_einstellungen as _E
        daten = _E.lade_einstellungen() or {}
        kalender = dict(daten.get("kalender") or {})
        kalender["webseite"] = kennung or ""
        daten["kalender"] = kalender
        _E.speichere_einstellungen(daten)
        return True
    except Exception as fehler:
        _log.warning("Webseitenkalender merken: %s", type(fehler).__name__)
        return False


def kalender_zustand(dienst):
    """Die beiden Kalender dieser Sitzung: Woerterbuch mit zustand
    ("gefunden", "nicht", "mehrere", "scope", "fehler"), id und
    kandidaten. Holt die Kalenderliste einmal und merkt sie."""
    with _SPERRE:
        if _ZUSTAND:
            return dict(_ZUSTAND)
    try:
        antwort = dienst.calendarList().list().execute()
    except Exception as fehler:
        if ist_abgelaufen(fehler):
            raise
        text = str(fehler).lower()
        if "insufficient" in text or "forbidden" in text:
            _log.warning("Kalenderliste: Rechte reichen nicht")
            return {"zustand": "scope", "id": "", "kandidaten": []}
        _log.warning("Kalenderliste: %s", type(fehler).__name__)
        return {"zustand": "fehler", "id": "", "kandidaten": []}
    zustand, kennung, kandidaten = webseite_waehlen(
        (antwort or {}).get("items") or [], _gespeicherte_webseite())
    if zustand == "gefunden" and kennung != _gespeicherte_webseite():
        webseite_speichern(kennung)
    ergebnis = {"zustand": zustand, "id": kennung,
                "kandidaten": kandidaten}
    with _SPERRE:
        _ZUSTAND.update(ergebnis)
    return dict(ergebnis)


def kalender_id(dienst, rolle):
    """Die Google-ID zur Rolle, oder leer (kein Webseitenkalender)."""
    if rolle != WEBSEITE:
        return "primary"
    try:
        return kalender_zustand(dienst).get("id", "")
    except Exception:
        return ""


def webseite_auswaehlen(kennung):
    """Die Auswahl der Seite Kalender: merkt die ID und laedt neu."""
    ok = webseite_speichern(kennung)
    kalender_vergessen()
    hinweis_zuruecknehmen("mehrere")
    return ok


def lokal_ohne_zone(zeitpunkt):
    """Ein Zeitpunkt mit Zeitzone als Ortszeit ohne Zone (so rechnen die
    Alarme); ohne Zone unveraendert."""
    if getattr(zeitpunkt, "tzinfo", None) is None:
        return zeitpunkt
    try:
        import zoneinfo
        return zeitpunkt.astimezone(
            zoneinfo.ZoneInfo(ZEITZONE)).replace(tzinfo=None)
    except Exception:
        return zeitpunkt.astimezone().replace(tzinfo=None)


def eingetragen_im(rolle):
    return "Eingetragen im %s." % NAMEN[rolle]


def ziel_waehlen(titel, wunsch=None):
    """(rolle, bereinigter Titel): Webseitenkalender bei "Stammtisch" im
    Titel oder bei "im/in den Webseitenkalender"; sonst Familie. Das
    Zusatzwort gehoert nicht in den Titel."""
    titel = (titel or "").strip()
    muster = re.compile(r"\s*\b(?:im|in den|in dem|ins)\s+"
                        r"webseiten-?kalender\b[,.]?", re.IGNORECASE)
    ausdruecklich = bool(muster.search(titel))
    titel = muster.sub(" ", titel).strip(" ,.") or titel
    if wunsch in (FAMILIE, WEBSEITE):
        return wunsch, titel
    if ausdruecklich or "stammtisch" in titel.lower():
        return WEBSEITE, titel
    return FAMILIE, titel


def eingerichtet():
    """Liegt die Zugangsdatei aus der Google Cloud Console?"""
    return os.path.exists(ZUGANG)


def freigegeben():
    """Hat jemand die Erlaubnis schon erteilt?"""
    return os.path.exists(FREIGABE)


def _dienst(anmelden_erlaubt=False):
    """Die Verbindung zum Kalender.

    anmelden_erlaubt oeffnet notfalls den Browser. Im laufenden
    Betrieb ist das aus: Ein Fenster, das sich ungefragt
    aufmacht, waehrend jemand telefoniert, ist das Letzte, was
    gebraucht wird."""
    global _DIENST
    if _DIENST is not None:
        return _DIENST, ""

    if not eingerichtet():
        return None, ("Die Zugangsdatei google_zugang.json fehlt "
                      "im Ordner assistenz.")

    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except Exception as fehler:
        return None, "Die Google-Bibliotheken fehlen: %s" % fehler

    erlaubnis = None
    if freigegeben():
        try:
            erlaubnis = Credentials.from_authorized_user_file(
                FREIGABE, RECHTE)
        except Exception:
            erlaubnis = None

    if erlaubnis is not None and erlaubnis.valid:
        pass
    elif (erlaubnis is not None and erlaubnis.expired
            and erlaubnis.refresh_token):
        # Still erneuern. Der Normalfall - eine Erlaubnis laeuft
        # nach einer Stunde ab.
        try:
            erlaubnis.refresh(Request())
        except Exception as fehler:
            erlaubnis = None
            if not anmelden_erlaubt:
                if ist_abgelaufen(fehler):
                    _log.warning("Kalender: invalid_grant")
                    return None, ABGELAUFEN_SATZ
                _log.warning("Kalender: %s", type(fehler).__name__)
                return None, ("Die Erlaubnis ließ sich nicht "
                              "erneuern: %s" % fehler)
    else:
        erlaubnis = None

    if erlaubnis is None:
        if not anmelden_erlaubt:
            return None, ("Der Kalender ist noch nicht "
                          "freigegeben.")
        try:
            fluss = InstalledAppFlow.from_client_secrets_file(
                ZUGANG, RECHTE)
            erlaubnis = fluss.run_local_server(port=0)
        except Exception as fehler:
            return None, "Die Anmeldung scheiterte: %s" % fehler

    try:
        with open(FREIGABE, "w", encoding="utf-8") as datei:
            datei.write(erlaubnis.to_json())
    except Exception:
        pass

    try:
        _DIENST = build("calendar", "v3", credentials=erlaubnis,
                        cache_discovery=False)
    except Exception as fehler:
        return None, "Der Kalender antwortet nicht: %s" % fehler
    return _DIENST, ""


def anmelden():
    """Einmalige Anmeldung im Browser.

    Zurueck kommt ein Paar aus Erfolg und Meldung, so
    formuliert, dass sie unveraendert gesprochen werden kann."""
    global _DIENST
    _DIENST = None
    kalender_vergessen()
    dienst, fehler = _dienst(anmelden_erlaubt=True)
    if dienst is None:
        return False, fehler
    return True, ("Der Kalender ist freigegeben. Ich kann "
                  "Termine lesen und eintragen.")


# ------------------------------------------------------- Lesen

def _zeitpunkt(eintrag, feld):
    """Beginn oder Ende als Datum und Uhrzeit.

    Ganztaegige Termine haben nur ein Datum. Der Unterschied
    entscheidet, wie der Termin spaeter gesagt wird."""
    stueck = eintrag.get(feld) or {}
    wann = stueck.get("dateTime")
    if wann:
        try:
            return datetime.datetime.fromisoformat(wann), False
        except Exception:
            return None, False
    tag = stueck.get("date")
    if tag:
        try:
            return (datetime.datetime.fromisoformat(tag + "T00:00:00"),
                    True)
        except Exception:
            return None, True
    return None, False


def ical_adresse():
    """Die geheime Adresse aus den Einstellungen, oder leer.

    PATCH-MARKE: kalender-ical-13-august
    Sie steht in einstellungen.json unter kalender, Schluessel
    ical. Wer sie hat, sieht alle Termine - sie wird deshalb
    behandelt wie ein Kennwort und nie angezeigt."""
    try:
        import assi_einstellungen as _E
        wert = ((_E.lade_einstellungen() or {}).get("kalender")
                or {}).get("ical")
        if isinstance(wert, str) and wert.strip():
            return wert.strip()
    except Exception:
        pass
    return ""


def _aus_ical(von, tage, hoechstens):
    """Termine aus der geheimen Adresse holen.

    Wiederkehrende Termine werden dabei aufgefaltet. Eine
    iCal-Datei enthaelt einen woechentlichen Termin nur einmal,
    mit einer Regel dazu - ohne Auffalten stuende er genau
    einmal im Kalender."""
    adresse = ical_adresse()
    if not adresse:
        return None, "Es ist keine Kalenderadresse hinterlegt."

    try:
        import requests
    except Exception as fehler:
        return None, "Das Paket requests fehlt: %s" % fehler

    try:
        antwort = requests.get(adresse, timeout=12)
        if antwort.status_code != 200:
            return None, ("Der Kalender antwortet mit %d."
                          % antwort.status_code)
        roh = antwort.content
    except Exception as fehler:
        return None, "Der Kalender ist nicht erreichbar: %s" % fehler

    try:
        import icalendar
        import recurring_ical_events
    except Exception as fehler:
        return None, ("Die Kalenderbibliotheken fehlen: %s"
                      % fehler)

    try:
        buch = icalendar.Calendar.from_ical(roh)
    except Exception as fehler:
        return None, "Der Kalender ist unlesbar: %s" % fehler

    anfang = von
    ende = von + datetime.timedelta(days=max(1, int(tage)))

    try:
        eintraege = recurring_ical_events.of(buch).between(
            anfang, ende)
    except Exception as fehler:
        return None, "Der Kalender ließ sich nicht auffalten: %s" % fehler

    liste = []
    for eintrag in eintraege:
        beginn = eintrag.get("DTSTART")
        schluss = eintrag.get("DTEND")
        beginn = beginn.dt if beginn is not None else None
        schluss = schluss.dt if schluss is not None else None

        # Ein ganztaegiger Termin kommt als Datum, ein
        # gewoehnlicher als Zeitpunkt. Der Unterschied
        # entscheidet, wie er spaeter gesagt wird.
        ganztag = (beginn is not None
                   and not isinstance(beginn, datetime.datetime))
        if ganztag:
            beginn = datetime.datetime.combine(
                beginn, datetime.time.min)
            if schluss is not None and not isinstance(
                    schluss, datetime.datetime):
                schluss = datetime.datetime.combine(
                    schluss, datetime.time.min)

        titel = str(eintrag.get("SUMMARY") or "").strip()
        ort = str(eintrag.get("LOCATION") or "").strip()
        liste.append({
            # Ohne Anmeldung laesst sich nichts aendern, also
            # gibt es auch keine Kennung zum Loeschen.
            "kennung": "",
            "titel": titel or "Ohne Titel",
            "ort": ort,
            "beginn": beginn,
            "ende": schluss,
            "ganztag": ganztag,
        })

    liste.sort(key=lambda e: e.get("beginn")
               or datetime.datetime.max)
    return liste[:max(1, int(hoechstens))], ""


def nur_lesen():
    """Laeuft der Kalender ueber die geheime Adresse?

    Dann gibt es kein Eintragen und kein Loeschen. Das gehoert
    gesagt, statt es stumm scheitern zu lassen."""
    return bool(ical_adresse()) and not freigegeben()


def termine(von=None, tage=1, hoechstens=20):
    """Die Termine eines Zeitraums.

    von ist ein Datum, tage die Anzahl ab diesem Tag. Eins
    bedeutet nur diesen Tag, sieben eine ganze Woche."""
    if von is None:
        von = datetime.date.today()

    # PATCH-MARKE: kalender-ical-13-august
    # Ohne Anmeldung, aber mit hinterlegter Adresse: der
    # einfache Weg. Wer angemeldet ist, bekommt den vollen -
    # er kann mehr.
    if nur_lesen():
        liste, fehler = _aus_ical(von, tage, hoechstens)
        if liste is not None:
            return liste, fehler
        return [], fehler

    dienst, fehler = _dienst()
    if dienst is None:
        return [], fehler

    anfang = datetime.datetime.combine(von, datetime.time.min)
    ende = anfang + datetime.timedelta(days=max(1, int(tage)))

    ziele = [(FAMILIE, "primary")]
    try:
        zustand = kalender_zustand(dienst)
    except Exception as ausnahme:
        return [], _zugriff_fehler(ausnahme, "Der Kalender antwortet nicht")
    if zustand["zustand"] == "gefunden":
        ziele.append((WEBSEITE, zustand["id"]))
    elif zustand["zustand"] == "mehrere":
        hinweis_vormerken("mehrere", RUECKFRAGE_SATZ)
    elif zustand["zustand"] == "fehler":
        hinweis_vormerken("liste", "Der Webseitenkalender ist gerade "
                          "nicht erreichbar.")

    gesamt, fehlgeschlagen, erster_fehler = [], [], ""
    _FADEN.ausfall = []
    for rolle, kennung in ziele:
        liste, fehler = _termine_aus(dienst, kennung, rolle, anfang, ende,
                                     hoechstens)
        if fehler:
            if fehler == ABGELAUFEN_SATZ:
                return [], fehler
            fehlgeschlagen.append(rolle)
            erster_fehler = erster_fehler or fehler
            continue
        hinweis_zuruecknehmen("aus-" + rolle)
        gesamt.extend(liste)
    _FADEN.ausfall = list(fehlgeschlagen)
    if zustand["zustand"] in ("fehler", "scope", "mehrere"):
        _FADEN.ausfall.append(WEBSEITE)
    if len(fehlgeschlagen) == len(ziele):
        return [], erster_fehler
    for rolle in fehlgeschlagen:
        hinweis_vormerken("aus-" + rolle, "Der %s ist gerade nicht "
                          "erreichbar." % NAMEN[rolle])

    # Mischen: nach Beginn in Ortszeit; derselbe Termin in beiden
    # Kalendern (gleiche iCalUID, sonst gleicher Beginn und Titel) nur
    # einmal.
    gesehen, gemischt = set(), []
    for termin in sorted(gesamt, key=_sortzeit):
        # Die Instanzen einer Serie teilen die iCalUID: Der Beginn gehoert
        # mit in den Schluessel.
        schluessel = (termin.get("uid") or (termin.get("titel") or "")
                      .lower(), _sortzeit(termin))
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        gemischt.append(termin)
    return gemischt[:max(1, int(hoechstens))], ""


def _sortzeit(termin):
    beginn = termin.get("beginn")
    return lokal_ohne_zone(beginn) if beginn else datetime.datetime.max


def _termine_aus(dienst, kennung, rolle, anfang, ende, hoechstens):
    """Die Termine eines Kalenders als (liste, fehlertext)."""
    try:
        antwort = dienst.events().list(
            calendarId=kennung,
            timeMin=anfang.astimezone().isoformat(),
            timeMax=ende.astimezone().isoformat(),
            singleEvents=True,
            orderBy="startTime",
            maxResults=int(hoechstens)).execute()
    except Exception as fehler:
        return [], _zugriff_fehler(
            fehler, "Der %s antwortet nicht" % NAMEN[rolle])

    liste = []
    for eintrag in antwort.get("items", []):
        beginn, ganztag = _zeitpunkt(eintrag, "start")
        schluss, _ = _zeitpunkt(eintrag, "end")
        liste.append({
            "kennung": kennung_bauen(rolle, eintrag.get("id") or ""),
            "kalender": rolle,
            "uid": eintrag.get("iCalUID") or "",
            "titel": (eintrag.get("summary") or "").strip()
                     or "Ohne Titel",
            "ort": (eintrag.get("location") or "").strip(),
            "beginn": beginn,
            "ende": schluss,
            "ganztag": ganztag,
        })
    return liste, ""


def _tagwort(wann):
    """Heute, morgen, uebermorgen - sonst der Wochentag."""
    heute = datetime.date.today()
    tag = wann.date()
    abstand = (tag - heute).days
    if abstand == 0:
        return "heute"
    if abstand == 1:
        return "morgen"
    if abstand == 2:
        return "übermorgen"
    if 0 < abstand < 7:
        return "am %s" % WOCHENTAGE[tag.weekday()]
    return "am %d. %d." % (tag.day, tag.month)


def satz(liste, zeitraum="heute"):
    """Die Termine als gesprochener Satz.

    Ohne Nummern und ohne Aufzaehlung: Was in einem Satz gesagt
    werden kann, wird in einem Satz gesagt."""
    if not liste:
        return "Für %s steht nichts im Kalender." % zeitraum

    teile = []
    for termin in liste:
        beginn = termin.get("beginn")
        titel = termin.get("titel")
        ort = termin.get("ort")

        if beginn is None:
            stueck = titel
        elif termin.get("ganztag"):
            stueck = "%s %s, den ganzen Tag" % (
                _tagwort(beginn), titel)
        else:
            stueck = "%s um %d Uhr %s" % (
                _tagwort(beginn), beginn.hour, titel)
            if beginn.minute:
                stueck = "%s um %d Uhr %02d %s" % (
                    _tagwort(beginn), beginn.hour,
                    beginn.minute, titel)
        if ort:
            stueck += ", %s" % ort
        teile.append(stueck)

    if len(teile) == 1:
        return teile[0] + "."
    return ". ".join(teile) + "."


# ------------------------------------------------------ Anlegen

def eintragen(titel, beginn, dauer_minuten=60, ort="",
              ganztag=False, kalender=None):
    """Legt einen Termin an.

    beginn ist ein datetime. Ohne Uhrzeit gehoert ganztag auf
    wahr - ein Termin ohne Uhrzeit ist ein ganztaegiger Termin,
    kein Termin um Mitternacht."""
    dienst, fehler = _dienst()
    if dienst is None:
        return False, fehler

    wunsch, titel = ziel_waehlen(titel, kalender)
    if not titel:
        return False, "Ohne Titel lässt sich kein Termin anlegen."
    if beginn is None:
        return False, "Ohne Zeitpunkt lässt sich nichts eintragen."

    if ganztag:
        tag = beginn.date() if hasattr(beginn, "date") else beginn
        koerper = {
            "summary": titel,
            "start": {"date": tag.isoformat()},
            "end": {"date": (tag
                             + datetime.timedelta(days=1)).isoformat()},
        }
        wann = "%s, den ganzen Tag" % _tagwort(
            datetime.datetime.combine(tag, datetime.time.min))
    else:
        ende = beginn + datetime.timedelta(
            minutes=max(5, int(dauer_minuten)))
        koerper = {
            "summary": titel,
            "start": {"dateTime": beginn.isoformat(),
                      "timeZone": ZEITZONE},
            "end": {"dateTime": ende.isoformat(),
                    "timeZone": ZEITZONE},
        }
        wann = "%s um %d Uhr" % (_tagwort(beginn), beginn.hour)
        if beginn.minute:
            wann += " %02d" % beginn.minute

    if ort:
        koerper["location"] = ort

    rolle, zusatz = wunsch, ""
    ziel = kalender_id(dienst, rolle)
    if rolle == WEBSEITE and not ziel:
        # Kein Webseitenkalender (oder noch nicht gewaehlt): Familie,
        # und das wird klar gesagt.
        rolle, ziel = FAMILIE, "primary"
        try:
            offen = kalender_zustand(dienst)["zustand"] == "mehrere"
        except Exception:
            offen = False
        zusatz = (" " + RUECKFRAGE_SATZ if offen else
                  " Einen Webseitenkalender habe ich nicht gefunden.")
    try:
        dienst.events().insert(calendarId=ziel,
                               body=koerper).execute()
    except Exception as fehler:
        return False, _zugriff_fehler(fehler, "Eintragen scheiterte")

    # Vollstaendig zurueckmelden. Wer nicht nachsehen kann, muss
    # hoeren, was im Kalender steht - und in welchem.
    meldung = "%s ist eingetragen, %s." % (titel, wann)
    if ort:
        meldung = "%s ist eingetragen, %s, %s." % (titel, wann, ort)
    return True, "%s %s%s" % (meldung, eingetragen_im(rolle), zusatz)


def aendern(kennung, titel=None, beginn=None,
            dauer_minuten=None, ort=None, ganztag=None):
    """Aendert einen vorhandenen Termin.

    PATCH-MARKE: kalender-aendern-13-august
    Geschrieben wird nur, was uebergeben wurde. Was None bleibt,
    bleibt stehen - ein Aufruf, der die Uhrzeit verschiebt, darf
    den Ort nicht loeschen."""
    dienst, fehler = _dienst()
    if dienst is None:
        return False, fehler
    if not kennung:
        return False, "Ohne Kennung lässt sich nichts ändern."

    rolle, google = kennung_teilen(kennung)
    ziel = kalender_id(dienst, rolle)
    if not ziel:
        return False, "Der %s ist gerade nicht erreichbar." % NAMEN[rolle]
    try:
        vorhanden = dienst.events().get(calendarId=ziel,
                                        eventId=google).execute()
    except Exception as fehler:
        return False, _zugriff_fehler(fehler, "Der Termin ist nicht mehr da")

    if titel is not None:
        neuer_titel = str(titel).strip()
        if not neuer_titel:
            return False, "Ohne Titel geht es nicht."
        vorhanden["summary"] = neuer_titel

    if ort is not None:
        vorhanden["location"] = str(ort).strip()

    if beginn is not None:
        alt_beginn, alt_ganztag = _zeitpunkt(vorhanden, "start")
        ist_ganztag = (alt_ganztag if ganztag is None
                       else bool(ganztag))

        if ist_ganztag:
            tag = beginn.date() if hasattr(beginn, "date") else beginn
            vorhanden["start"] = {"date": tag.isoformat()}
            vorhanden["end"] = {
                "date": (tag
                         + datetime.timedelta(days=1)).isoformat()}
        else:
            # Die Dauer bleibt, wenn keine genannt wurde. Ein
            # verschobener Termin soll nicht ploetzlich eine
            # Stunde dauern statt drei.
            if dauer_minuten is None:
                alt_ende, _ = _zeitpunkt(vorhanden, "end")
                if alt_beginn is not None and alt_ende is not None:
                    dauer = max(
                        5,
                        int((alt_ende - alt_beginn).total_seconds()
                            // 60))
                else:
                    dauer = 60
            else:
                dauer = max(5, int(dauer_minuten))
            ende = beginn + datetime.timedelta(minutes=dauer)
            vorhanden["start"] = {"dateTime": beginn.isoformat(),
                                  "timeZone": ZEITZONE}
            vorhanden["end"] = {"dateTime": ende.isoformat(),
                                "timeZone": ZEITZONE}

    try:
        dienst.events().update(calendarId=ziel,
                               eventId=google,
                               body=vorhanden).execute()
    except Exception as fehler:
        return False, _zugriff_fehler(fehler, "Ändern scheiterte")

    # Vollstaendig zurueckmelden, wie es jetzt dasteht.
    neu_beginn, neu_ganztag = _zeitpunkt(vorhanden, "start")
    name = (vorhanden.get("summary") or "Der Termin").strip()
    if neu_beginn is None:
        return True, "%s ist geaendert." % name
    if neu_ganztag:
        wann = "%s, den ganzen Tag" % _tagwort(neu_beginn)
    else:
        wann = "%s um %d Uhr" % (_tagwort(neu_beginn),
                                 neu_beginn.hour)
        if neu_beginn.minute:
            wann += " %02d" % neu_beginn.minute
    stelle = (vorhanden.get("location") or "").strip()
    if stelle:
        return True, "%s steht jetzt %s, %s." % (name, wann, stelle)
    return True, "%s steht jetzt %s." % (name, wann)


def loeschen(kennung):
    """Entfernt einen Termin ueber seine Kennung."""
    dienst, fehler = _dienst()
    if dienst is None:
        return False, fehler
    if not kennung:
        return False, "Ohne Kennung lässt sich nichts löschen."
    rolle, google = kennung_teilen(kennung)
    ziel = kalender_id(dienst, rolle)
    if not ziel:
        return False, "Der %s ist gerade nicht erreichbar." % NAMEN[rolle]
    try:
        dienst.events().delete(calendarId=ziel,
                               eventId=google).execute()
    except Exception as fehler:
        return False, _zugriff_fehler(fehler, "Löschen scheiterte")
    return True, "Der Termin ist gelöscht."


if __name__ == "__main__":
    # Erster Lauf: meldet an und zeigt die naechsten sieben Tage.
    if not eingerichtet():
        print("google_zugang.json fehlt.")
    else:
        if not freigegeben():
            print("Noch nicht freigegeben. Der Browser geht "
                  "gleich auf.")
            geklappt, meldung = anmelden()
            print(meldung)
            if not geklappt:
                raise SystemExit(1)
        liste, fehler = termine(tage=7)
        if fehler:
            print("Fehler:", fehler)
        else:
            print("%d Termine in sieben Tagen." % len(liste))
            print(satz(liste, "die naechsten sieben Tage"))
