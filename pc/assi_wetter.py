"""Lisa - Wetter.

Holt die Vorhersage bei Open-Meteo. Der Dienst braucht keine
Anmeldung und keinen Schluessel, das erspart eine weitere Baustelle.

Die Antwort ist fuer das Ohr gemacht: ganze Saetze, keine Tabellen,
keine Abkuerzungen, keine Gradzeichen. Zahlen werden gerundet, weil
21,3 Grad vorgelesen nur stoert.

Dazu liefert vorhersage() dieselben Daten als Liste, damit sie als
Kacheln gezeichnet und Tag fuer Tag durchgegangen werden koennen. Im
ersten Tag stehen zusaetzlich die aktuelle Temperatur und die
Luftfeuchtigkeit - die grosse Kachel zeigt beides, und so kommt alles
mit einem einzigen Abruf herein statt mit zweien.
"""

import json
import re
import datetime
import threading
import time
import urllib.parse
import urllib.request

from assi_ohr import log

# Der Standardort ist der Wohnort aus den persoenlichen Einstellungen.
# Im Quelltext steht keiner fest; ist keiner eingetragen, gibt es ohne
# genannten Ort keine Wettervorhersage. Die Koordinaten bekannter
# Orte stehen unten in HEIMAT, damit nicht erst gesucht wird - die
# Ortssuche lieferte fuer Koeln schon einmal einen Ort namens Quinoa.
KOELN_KOORDINATEN = {"name": "Köln", "breite": 50.9375,
                     "laenge": 6.9603}

# Orte, die niemals ueber die Suche laufen duerfen.
#
# Der Grund ist kein Geschmack, sondern ein handfester Fehler: Die
# Ortssuche kennt Koeln in deutscher Schreibweise ueberhaupt nicht.
# Sie antwortet mit Koelnoah in Indonesien und Koelnagar in Indien.
# Zusammen mit dem Namenskniff weiter unten sagte Lisa daraufhin
# fluessig, in Koeln seien es dreissig Grad - und meinte Indonesien.
# Eine Antwort, die richtig klingt und falsch ist, ist schlimmer als
# gar keine.
HEIMAT = {
    "koeln": KOELN_KOORDINATEN,
    "köln": KOELN_KOORDINATEN,
    "cologne": KOELN_KOORDINATEN,
}

_ORT_URL = "https://geocoding-api.open-meteo.com/v1/search"
_WETTER_URL = "https://api.open-meteo.com/v1/forecast"

# ------------------------------------------------------- Vorrat
#
# Wetterdaten aendern sich nicht im Sekundentakt. Wer zweimal
# hintereinander fragt, bekommt zweimal dasselbe - nur beim zweiten Mal
# nach einer weiteren Wartezeit. Deshalb liegt jede Antwort zehn
# Minuten lang bereit.
#
# Der Vorrat sitzt bewusst hier und nicht in lisa.py: So kommt jeder
# Aufrufer in den Genuss, ohne dass irgendwo eine zweite Buchhaltung
# entsteht.
_CACHE_DAUER = 600.0
_cache = {}


def _cache_holen(schluessel):
    eintrag = _cache.get(schluessel)
    if not eintrag:
        return None
    wann, wert = eintrag
    if time.time() - wann > _CACHE_DAUER:
        return None
    return wert


def _cache_setzen(schluessel, wert):
    _cache[schluessel] = (time.time(), wert)
    return wert


def vorwaermen(ort=None):
    """Holt Wetter und Vorhersage im Hintergrund auf Vorrat.

    Wird beim Programmstart einmal angestossen. Fragt der Benutzer danach
    nach dem Wetter, liegt die Antwort schon da und kommt ohne
    Wartezeit - das ist der ganze Zweck.

    Laeuft still. Geht etwas schief, steht im Log eine Zeile und sonst
    passiert nichts; der naechste regulaere Abruf holt die Daten dann
    eben selbst."""
    def arbeiten():
        # PATCH-MARKE vorrat-lange-fassung
        # Frueher lag nur der heutige Tag im Vorrat. Jede Frage
        # ueber mehrere Tage musste deshalb erst laden, obwohl
        # genau dafuer der Vorrat da ist. Jetzt liegen auch die
        # Woche und die vollen sechzehn Tage bereit.
        try:
            vorhersage(ort)
            vorhersage(ort, 16)
            wetter(ort, 1, ausfuehrlich=False)
            wetter(ort, 1, stufe="temperatur")
            wetter(ort, 1, stufe="ganz")
            for anzahl in (2, 3, 7, 14, 16):
                wetter(ort, anzahl, ausfuehrlich=True,
                       ohne_heute=True)
            # Wer nach morgen fragt, geht in einen eigenen Zweig.
            wetter(ort, 2, heute_weglassen=True, ausfuehrlich=True)
            log("Wetter liegt auf Vorrat bereit.")
        except Exception as e:
            log("Vorwaermen Wetter: %s" % e, "error")

    faden = threading.Thread(target=arbeiten, daemon=True)
    faden.start()
    return faden


# Die Zahlen stammen aus dem WMO-Schluessel. Formuliert fuer das Ohr.
LAGE = {
    0: "klar", 1: "überwiegend klar", 2: "teilweise bewölkt",
    3: "bedeckt", 45: "neblig", 48: "neblig mit Reifbildung",
    51: "leichter Nieselregen", 53: "Nieselregen",
    55: "starker Nieselregen", 56: "gefrierender Nieselregen",
    57: "starker gefrierender Nieselregen",
    61: "leichter Regen", 63: "Regen", 65: "starker Regen",
    66: "gefrierender Regen", 67: "starker gefrierender Regen",
    71: "leichter Schneefall", 73: "Schneefall",
    75: "starker Schneefall", 77: "Schneegriesel",
    80: "leichte Schauer", 81: "Schauer", 82: "kräftige Schauer",
    85: "leichte Schneeschauer", 86: "Schneeschauer",
    95: "Gewitter", 96: "Gewitter mit Hagel",
    99: "schweres Gewitter mit Hagel",
}

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag",
              "Freitag", "Samstag", "Sonntag"]

KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _holen(url, felder):
    ganz = url + "?" + urllib.parse.urlencode(felder)
    with urllib.request.urlopen(ganz, timeout=15) as antwort:
        return json.loads(antwort.read().decode("utf-8", errors="replace"))


def ort_suchen(name):
    """Findet die Koordinaten zu einem Ortsnamen.

    Frueher wurde nur der erste Treffer genommen. Bei New York lieferte
    der Dienst damit ein englisches York, und Lisa nannte seelenruhig
    die Temperatur der falschen Stadt - eine Antwort, die richtig
    klingt und falsch ist, ist schlimmer als gar keine. Deshalb werden
    jetzt fuenf Treffer geholt und der genommen, der zum gesprochenen
    Namen passt."""
    try:
        daten = _holen(_ORT_URL, {"name": name, "count": 5,
                                  "language": "de", "format": "json"})
    except Exception as e:
        log("Ortssuche: %s" % e, "error")
        return None
    treffer = daten.get("results") or []
    if not treffer:
        return None

    gewuenscht = (name or "").strip().lower()
    bester = None
    for eintrag in treffer:
        gefunden = (eintrag.get("name") or "").strip().lower()
        if gefunden == gewuenscht:
            bester = eintrag
            break
        if bester is None and gefunden.startswith(gewuenscht[:4]):
            bester = eintrag
    if bester is None:
        bester = treffer[0]

    # Der Dienst haengt an Ortsnamen manchmal einen Ortsteil an, aus
    # Koeln wird dann Koelnoah. Vorgelesen klingt das falsch, deshalb
    # bleibt der vom Nutzer genannte Name stehen, wenn er passt.
    # Frueher genuegten vier gleiche Anfangsbuchstaben. Das bestanden
    # Koelnoah und Koelnagar muehelos, und beide wurden anschliessend
    # als Koeln vorgelesen. Jetzt muss der Fund zusaetzlich ungefaehr
    # gleich lang sein - haengt der Dienst mehr als zwei Buchstaben an,
    # ist es ein anderer Ort und behaelt seinen eigenen Namen.
    gefunden = (bester.get("name") or name).strip()
    passt = (gewuenscht
             and gefunden.lower().startswith(gewuenscht[:4])
             and len(gefunden) <= len(gewuenscht) + 2)
    anzeige = (name or "").strip().title() if passt else gefunden
    return {"name": anzeige,
            "breite": bester["latitude"],
            "laenge": bester["longitude"]}


def _grad(wert):
    if wert is None:
        return None
    return int(round(float(wert)))


def _heimat(ort):
    """Gibt feste Koordinaten zurueck, wenn der Ort bekannt ist.

    Wird vor jeder Suche gefragt. Damit ist es gleichgueltig, ob der Benutzer
    nichts sagt oder ausdruecklich Koeln sagt - beides landet auf
    denselben Koordinaten."""
    schluessel = (ort or "").strip().lower()
    treffer = HEIMAT.get(schluessel)
    return dict(treffer) if treffer else None


# Einmal aufgeloeste Wohnorte, damit nicht bei jeder Frage gesucht wird.
_WOHNORT_STELLEN = {}


def _standardstelle():
    """Koordinaten des Wohnorts aus den Einstellungen, sonst None."""
    try:
        import assi_einstellungen as _E
        wohnort = _E.wohnort()
    except Exception as e:
        log("Wohnort nicht lesbar: %s" % e, "error")
        return None
    if not wohnort:
        return None
    schluessel = wohnort.lower()
    if schluessel not in _WOHNORT_STELLEN:
        stelle = _heimat(wohnort) or ort_suchen(wohnort)
        if stelle is None:
            return None
        _WOHNORT_STELLEN[schluessel] = stelle
    return dict(_WOHNORT_STELLEN[schluessel])


def _stelle(ort):
    if not ort:
        return _standardstelle()
    return _heimat(ort) or ort_suchen(ort.strip())


def vorhersage(ort=None, tage=7):
    """Dieselben Daten wie wetter(), aber als Liste statt als Satz.

    Grundlage fuer die Kacheln. Gibt Ortsname und eine Liste von Tagen
    zurueck. Der erste Tag traegt zusaetzlich die Felder aktuell und
    feuchte - die Werte von jetzt, die nur fuer heute Sinn ergeben."""
    stelle = _stelle(ort)
    if stelle is None:
        return None, []

    schluessel = ("vorhersage", round(stelle["breite"], 3),
                  round(stelle["laenge"], 3), int(tage))
    liegt_bereit = _cache_holen(schluessel)
    if liegt_bereit is not None:
        return liegt_bereit

    try:
        daten = _holen(_WETTER_URL, {
            "latitude": stelle["breite"],
            "longitude": stelle["laenge"],
            "current": "temperature_2m,relative_humidity_2m,weather_code,"
                       "precipitation",
            "hourly": "precipitation_probability",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                     "precipitation_probability_max",
            "timezone": "Europe/Berlin",
            "forecast_days": max(1, min(int(tage), 16)),  # PATCH-MARKE sechzehn-tage
        })
    except Exception as e:
        log("Vorhersage: %s" % e, "error")
        return stelle["name"], []

    taeglich = daten.get("daily", {})
    jetzt = daten.get("current", {})
    datumsliste = taeglich.get("time") or []
    hoch = taeglich.get("temperature_2m_max") or []
    tief = taeglich.get("temperature_2m_min") or []
    regen = taeglich.get("precipitation_probability_max") or []
    codes = taeglich.get("weather_code") or []

    fertig = []
    for i, roh in enumerate(datumsliste):
        try:
            wann = datetime.date.fromisoformat(roh)
        except Exception:
            continue
        fertig.append({
            "datum": roh,
            "tag": WOCHENTAGE[wann.weekday()],
            "kurz": KURZ[wann.weekday()],
            "hoch": _grad(hoch[i]) if i < len(hoch) else None,
            "tief": _grad(tief[i]) if i < len(tief) else None,
            "regen": (int(regen[i]) if i < len(regen)
                      and regen[i] is not None else 0),
            "lage": LAGE.get(codes[i] if i < len(codes) else None,
                             "wechselhaft"),
        })

    # Die Werte von jetzt gehoeren an den heutigen Tag, nicht in einen
    # eigenen Rueckgabewert: So bleibt die Signatur unveraendert und
    # jede Stelle, die vorhersage() schon aufruft, laeuft weiter.
    if fertig:
        fertig[0]["aktuell"] = _grad(jetzt.get("temperature_2m"))
        feuchte = jetzt.get("relative_humidity_2m")
        fertig[0]["feuchte"] = (int(round(float(feuchte)))
                                if feuchte is not None else None)
        # Fuer heute zaehlt die Lage von jetzt mehr als das Mittel des
        # ganzen Tages. Wer aus dem Fenster schaut, will nicht hoeren,
        # es sei bedeckt, waehrend die Sonne scheint.
        code_jetzt = jetzt.get("weather_code")
        if code_jetzt is not None and code_jetzt in LAGE:
            fertig[0]["lage"] = LAGE[code_jetzt]
        # Schirm-Rat als feste Vorgabe (siehe schirm_rat).
        rat = schirm_rat(jetzt, daten.get("hourly", {}), taeglich)
        fertig[0]["regen_jetzt"] = rat["regen_jetzt"]
        fertig[0]["regen_naechste_stunden"] = rat["prozent"]
        fertig[0]["schirm_rat"] = rat["satz"]

    return _cache_setzen(schluessel, (stelle["name"], fertig))


def wochen_ueberblick(tage):
    """Ein Satz ueber die kommenden Tage.

    Bewusst ohne Sprachmodell: Ob es trocken bleibt und wie warm es
    wird, steht in den Zahlen und laesst sich ausrechnen. Ein Modell zu
    fragen kostet Sekunden, kann sich irren und braucht Netz - fuer
    einen Mittelwert ist das der falsche Aufwand."""
    folge = [t for t in (tage or [])[1:] if t.get("hoch") is not None]
    if not folge:
        return ""

    hoechst = [t["hoch"] for t in folge]
    mittel = sum(hoechst) / len(hoechst)

    # Regentage beim Namen nennen, nicht nur zaehlen. Der Benutzer will
    # hoeren, dass es am Mittwoch regnet und er einen Schirm braucht -
    # nicht, dass an einem von sechs Tagen Niederschlag faellt.
    #
    # Die Schwelle liegt bei dreissig Prozent. Zusaetzlich zaehlt ein
    # Tag, der sich deutlich von den uebrigen abhebt: Eine Woche mit
    # fuenf Prozent und einem Tag mit fuenfundzwanzig hat einen
    # Regentag, auch wenn keine Schwelle erreicht wird.
    werte = [(t.get("regen") or 0) for t in folge]
    ruhig = sorted(werte)[len(werte) // 2]
    nasse = [t for t in folge
             if (t.get("regen") or 0) >= 30
             or ((t.get("regen") or 0) >= 15
                 and (t.get("regen") or 0) >= ruhig + 15)]

    if not nasse:
        wetterteil = "es bleibt trocken"
    elif len(nasse) == 1:
        wetterteil = ("am %s soll es regnen, da brauchst du einen "
                      "Schirm" % nasse[0]["tag"])
    elif len(nasse) == 2:
        wetterteil = ("am %s und am %s soll es regnen"
                      % (nasse[0]["tag"], nasse[1]["tag"]))
    elif len(nasse) >= len(folge) - 1:
        wetterteil = "es regnet fast durchgehend"
    else:
        namen = ", ".join(t["tag"] for t in nasse[:-1])
        wetterteil = ("Regen gibt es am %s und am %s"
                      % (namen, nasse[-1]["tag"]))

    if mittel < 5:
        waermeteil = "kalt um %d Grad" % round(mittel)
    elif mittel < 12:
        waermeteil = "kühl um %d Grad" % round(mittel)
    elif mittel < 20:
        waermeteil = "mild um %d Grad" % round(mittel)
    elif mittel < 27:
        waermeteil = "warm um %d Grad" % round(mittel)
    else:
        waermeteil = "heiß um %d Grad" % round(mittel)

    schwankung = max(hoechst) - min(hoechst)
    # PATCH-MARKE zeitraum-benennen
    # Der Satz sagt jetzt, worueber er spricht. Frueher hiess es
    # immer Die naechsten Tage - bei sieben wie bei vierzehn. Wer
    # nur hoert, kann eine richtige Antwort dann nicht von einer
    # falschen unterscheiden.
    satz = "%s: %s, %s." % (_zeitraum_wort(len(folge)),
                            wetterteil, waermeteil)
    if schwankung >= 8:
        satz += " Dabei geht es um %d Grad auf und ab." % schwankung
    return satz


def _zeitraum_wort(anzahl):
    """Wie der Zeitraum genannt wird, ueber den gesprochen wird.

    PATCH-MARKE zeitraum-benennen
    Ohne diese Angabe klingt die Antwort auf vierzehn Tage genau
    wie die auf sieben."""
    if anzahl <= 2:
        return "Die nächsten zwei Tage"
    if anzahl <= 6:
        return "Die nächsten %d Tage" % anzahl
    if anzahl <= 8:
        return "Diese Woche"
    return "Die nächsten %d Tage" % anzahl


def langer_ueberblick(tage):
    """Zwei Saetze fuer einen langen Zeitraum.

    PATCH-MARKE zeitraum-benennen
    Bei vierzehn Tagen kommt jeder Wochentag zweimal vor. Am
    Dienstag soll es regnen laesst dann offen, welcher Dienstag
    gemeint ist. Deshalb erst die kommende Woche, dann die Woche
    darauf - jede mit ihren eigenen Tagen.

    Unter neun Tagen ist die Teilung unnoetig; dann kommt der
    gewoehnliche Satz."""
    folge = [t for t in (tage or [])[1:] if t.get("hoch") is not None]
    if len(folge) < 9:
        return wochen_ueberblick(tage)

    erste = folge[:7]
    zweite = folge[7:]

    # wochen_ueberblick ueberspringt selbst den ersten Eintrag,
    # weil das dort der heutige Tag ist. Hier sind es schon
    # Folgetage - deshalb bekommt es je einen Platzhalter vorweg.
    satz_eins = wochen_ueberblick([{"hoch": None}] + erste)
    satz_zwei = wochen_ueberblick([{"hoch": None}] + zweite)

    # Der erste Satz benennt sich selbst als Woche, der zweite
    # muss sagen, dass er die Woche darauf meint.
    satz_zwei = satz_zwei.replace("Diese Woche:",
                                  "Die Woche darauf:", 1)
    for wieviel in range(2, 9):
        satz_zwei = satz_zwei.replace(
            "Die nächsten %d Tage:" % wieviel,
            "Die Woche darauf:", 1)
    satz_zwei = satz_zwei.replace("Die nächsten zwei Tage:",
                                  "Die Woche darauf:", 1)

    return (satz_eins + " " + satz_zwei).strip()


# ------------------------------------------------------- Schirm-Rat
#
# PATCH-MARKE: schirm-regel-09-dezember
# Am 09.12.2026 hiess es: "Draussen regnet es, du koenntest den Schirm
# aber zu Hause lassen." Ursache: Die Lage kam aus dem Wettercode von
# JETZT (Regen), der Schirm-Satz aus dem Tagesmaximum der
# Regenwahrscheinlichkeit - zwei Datenpunkte, die einander widersprechen
# duerfen (Open-Meteo, daily gegen current). Dazu formulierte das
# Sprachmodell den Rat frei. Jetzt gibt es EINE Regel, die aus
# denselben Daten Lage und Rat ableitet; das Modell bekommt den Rat
# als feste Vorgabe.
#
# Regel: Regnet es jetzt (Wettercode oder gemessener Niederschlag), oder
# liegt die Regenwahrscheinlichkeit der naechsten Stunden bei 40 Prozent
# oder mehr, dann Schirm mitnehmen. Sonst nach Stufen.

# Wettercodes mit Regen, Nieselregen, Schauern und Gewitter.
REGEN_CODES = frozenset((51, 53, 55, 56, 57, 61, 63, 65, 66, 67,
                         80, 81, 82, 95, 96, 99))
# So viele Stunden ab jetzt zaehlen fuer "die naechsten Stunden".
SCHIRM_STUNDEN = 6
SCHIRM_GRENZE = 40


def regnet_jetzt(jetzt):
    """Regnet es gerade? Wettercode von jetzt oder gemessener
    Niederschlag (mindestens 0,1 mm)."""
    jetzt = jetzt or {}
    if jetzt.get("weather_code") in REGEN_CODES:
        return True
    for feld in ("precipitation", "rain", "showers"):
        wert = jetzt.get(feld)
        try:
            if wert is not None and float(wert) >= 0.1:
                return True
        except (TypeError, ValueError):
            pass
    return False


def regen_naechste_stunden(jetzt, hourly, stunden=SCHIRM_STUNDEN):
    """Hoechste Regenwahrscheinlichkeit (Prozent) der naechsten Stunden
    (laufende Stunde eingeschlossen) oder None, wenn keine stuendlichen
    Werte da sind."""
    zeiten = (hourly or {}).get("time") or []
    wahrsch = (hourly or {}).get("precipitation_probability") or []
    if not zeiten or not wahrsch:
        return None
    try:
        jetzt_zeit = datetime.datetime.fromisoformat(
            str((jetzt or {}).get("time")))
    except Exception:
        jetzt_zeit = datetime.datetime.now()
    start = jetzt_zeit.replace(minute=0, second=0, microsecond=0)
    ende = start + datetime.timedelta(hours=stunden)
    beste = None
    for i, roh in enumerate(zeiten):
        if i >= len(wahrsch) or wahrsch[i] is None:
            continue
        try:
            wann = datetime.datetime.fromisoformat(roh)
        except Exception:
            continue
        if start <= wann < ende:
            wert = int(round(float(wahrsch[i])))
            beste = wert if beste is None else max(beste, wert)
    return beste


def schirm_rat(jetzt, hourly=None, taeglich=None):
    """Der Schirm-Rat aus den Daten, ohne Sprachmodell.

    Gibt ein Woerterbuch zurueck:
      regen_jetzt  Regnet es gerade
      prozent      Regenwahrscheinlichkeit der naechsten Stunden (oder,
                   ohne stuendliche Werte, das Tagesmaximum), sonst None
      mitnehmen    Schirm mitnehmen (ja/nein)
      satz         der fertige Rat, immer zur Lage passend"""
    nass_jetzt = regnet_jetzt(jetzt)
    prozent = regen_naechste_stunden(jetzt, hourly)
    if prozent is None:
        tag = ((taeglich or {}).get("precipitation_probability_max")
               or [None])[0]
        prozent = int(tag) if tag is not None else None

    if nass_jetzt:
        if prozent is not None and prozent >= 70:
            satz = ("Es regnet und bleibt nass, ohne Schirm gehst du "
                    "besser nicht raus.")
        else:
            satz = "Es regnet gerade, nimm den Schirm mit."
        mitnehmen = True
    elif prozent is None:
        satz, mitnehmen = "", False
    elif prozent >= 70:
        satz = ("Ohne Schirm gehst du besser nicht raus, %d Prozent "
                "Regenwahrscheinlichkeit." % prozent)
        mitnehmen = True
    elif prozent >= SCHIRM_GRENZE:
        satz = ("Nimm den Schirm mit, %d Prozent "
                "Regenwahrscheinlichkeit." % prozent)
        mitnehmen = True
    elif prozent >= 20:
        satz = ("Bleibt wohl trocken, %d Prozent "
                "Regenwahrscheinlichkeit." % prozent)
        mitnehmen = False
    elif prozent == 0:
        satz, mitnehmen = "Regen ist heute kein Thema.", False
    else:
        satz = ("Den Schirm kannst du zu Hause lassen, nur %d Prozent "
                "Regenwahrscheinlichkeit." % prozent)
        mitnehmen = False
    return {"regen_jetzt": nass_jetzt, "prozent": prozent,
            "mitnehmen": mitnehmen, "satz": satz}


def kurz_antwort(stelle, jetzt, taeglich, hourly=None):
    """Die knappe Fassung. Zwei Angaben, mehr nicht.

    Wer beilaeufig fragt, ob er einen Schirm braucht, will nicht
    hoeren, wie hoch die Luftfeuchtigkeit steht. Er will wissen, wie
    warm es ist und ob es trocken bleibt. Alles Weitere ist im Weg.

    Ein paar schmueckende Worte drumherum sind ausdruecklich erlaubt -
    was nicht hineingehoert, sind zusaetzliche Messwerte."""
    grad = _grad(jetzt.get("temperature_2m"))
    hoch = taeglich.get("temperature_2m_max") or []
    regen = taeglich.get("precipitation_probability_max") or []
    hoechst = _grad(hoch[0]) if hoch else None

    teile = []
    if grad is not None:
        satz = "Im Moment sind es %d Grad" % grad
        if hoechst is not None and hoechst - grad >= 3:
            satz += ", bis %d Grad werden es heute noch" % hoechst
        teile.append(satz + ".")
    elif hoechst is not None:
        teile.append("Heute bis %d Grad." % hoechst)

    # Keine Kleiderberatung. Bei zwanzig Grad weiss der Benutzer selbst,
    # was er anzieht, und der Hinweis verwaessert nur die eine
    # Angabe, auf die es ankommt. Nur bei echter Kaelte oder Hitze
    # bleibt ein Wort stehen - das ist dann keine Beratung mehr,
    # sondern eine Warnung.
    massstab = hoechst if hoechst is not None else grad
    if massstab is not None:
        if massstab < 3:
            teile.append("Richtig kalt heute.")
        elif massstab >= 30:
            teile.append("Also richtig heiß.")
    rat_satz = schirm_rat(jetzt, hourly, taeglich)["satz"]
    if rat_satz:
        teile.append(rat_satz)

    if not teile:
        return "Ich habe keine Wetterdaten bekommen."
    return " ".join(teile)


# Woerter, die eine ausfuehrliche Auskunft verlangen. Ohne eines
# davon bleibt es bei der knappen Fassung.
AUSFUEHRLICH_WOERTER = [
    "wetterbericht", "bericht", "prognose", "vorhersage",
    "aussichten", "ausfuehrlich", "ausführlich", "genau", "alles",
    "woche", "wochenende", "naechsten tage", "nächsten tage",
    "kommenden tage", "mehrere tage", "luftfeuchtigkeit",
    "gefuehlt", "gefühlt", "wind", "im detail", "details",
]


def ausfuehrlich_gewuenscht(text):
    """Wahr, wenn der Benutzer die lange Fassung will.

    PATCH-MARKE tageszahl-entscheidet
    Zwei Wege fuehren zur langen Fassung. Erstens ein Wort aus der
    Liste, etwa Wetterbericht oder Aussichten. Zweitens - und das ist
    der wichtigere - die Frage nach mehr als einem Tag.

    Frueher entschied allein die Wortliste. Die Frage nach den
    naechsten 14 Tagen enthaelt aber nicht die Zeichenkette
    naechsten tage, weil die Zahl dazwischen steht. Sie galt damit
    als beilaeufig und bekam die Kurzfassung fuer heute - eine
    fluessige, richtig klingende Antwort auf eine andere Frage.

    Die Tageszahl kennt tage_aus_frage laengst. Sie zu fragen ist
    verlaesslicher als jede Wortliste, die sich beliebig erweitern
    laesst und trotzdem immer eine Formulierung uebersieht."""
    klein = (text or "").lower()
    if any(wort in klein for wort in AUSFUEHRLICH_WOERTER):
        return True
    try:
        return tage_aus_frage(text) > 1
    except Exception:
        return False


# Woerter, die allein die reine Temperatur verlangen - keine Spanne,
# kein Regen, kein Schirm. Gilt nur, solange nichts Weitergehendes
# mitschwingt, siehe nur_temperatur_gewuenscht.
NUR_TEMPERATUR_WOERTER = [
    "wie warm", "wie kalt", "wieviel grad", "wie viel grad",
    "wie viele grad", "temperatur",
]


def nur_temperatur_gewuenscht(text):
    """Wahr, wenn nur die reine Temperatur gefragt ist.

    Faengt wie warm ist es, wie kalt ist es, wieviel Grad und
    Temperatur ab. Aber nur dann, wenn nichts anderes mitschwingt:
    Ein Wort aus AUSFUEHRLICH_WOERTER, das Wort wetter, eine
    Tageszahl ueber eins oder ein Hinweis auf morgen beziehungsweise
    uebermorgen verlangen mehr als einen Satz und gehoeren nicht
    hierher. Wie warm wird es morgen ist deshalb KEINE reine
    Temperaturfrage."""
    klein = (text or "").lower()
    if not any(wort in klein for wort in NUR_TEMPERATUR_WOERTER):
        return False
    if "wetter" in klein:
        return False
    if any(wort in klein for wort in AUSFUEHRLICH_WOERTER):
        return False
    if "morgen" in klein or "uebermorgen" in klein or "übermorgen" in klein:
        return False
    try:
        if tage_aus_frage(text) > 1:
            return False
    except Exception:
        pass
    return True


# Wendungen, die auf die ausfuehrliche Fassung fuer heute hindeuten,
# auch ohne ein Wort aus AUSFUEHRLICH_WOERTER: Wetter heute und wie
# wird das Wetter klingen beilaeufig, meinen aber den ganzen Tag.
GANZ_TRIGGER_WOERTER = ["heute", "wird"]


def ganz_gewuenscht(text):
    """Wahr, wenn die ausfuehrliche Fassung fuer HEUTE gemeint ist.

    Zwei Wege fuehren hierher: ein Wort aus AUSFUEHRLICH_WOERTER wie
    Wetterbericht, oder die Wendung heute beziehungsweise wird wie in
    Wetter heute oder wie wird das Wetter. Beides zaehlt nur, solange
    es um den heutigen Tag geht - mehrere Tage und morgen laufen ueber
    tage_aus_frage schon vorher aus dem Rennen."""
    if nur_temperatur_gewuenscht(text):
        return False
    klein = (text or "").lower()
    if "wetter" not in klein:
        return False
    try:
        if tage_aus_frage(text) > 1:
            return False
    except Exception:
        pass
    if ausfuehrlich_gewuenscht(text):
        return True
    return any(wort in klein for wort in GANZ_TRIGGER_WOERTER)


def rat(hoch, tief, regen, wind=None):
    """Der praktische Schluss aus den Zahlen.

    Der Benutzer will nicht hoeren, die Regenwahrscheinlichkeit betrage
    zwanzig Prozent. Er will hoeren, dass der Schirm zu Hause bleiben
    kann - die Zahl ist der Beleg, nicht die Nachricht. Also steht der
    Schluss vorn und die Zahl dahinter.

    Bewusst ohne Sprachmodell: Ob ein Schirm noetig ist, steht in den
    Zahlen. Ein Modell zu fragen kostet Sekunden und kann sich irren."""
    teile = []

    if regen is not None:
        if regen < 20:
            teile.append("Den Schirm kannst du zu Hause lassen")
        elif regen < 40:
            teile.append("Der Schirm kann wahrscheinlich zu Hause "
                         "bleiben")
        elif regen < 70:
            teile.append("Nimm den Schirm lieber mit")
        else:
            teile.append("Ohne Schirm gehst du besser nicht raus")

    # Auch hier keine Jacke mehr. Nur die Aeusseren beiden Faelle
    # bleiben, weil sie eine Warnung sind und keine Beratung.
    if hoch is not None:
        if hoch < 3:
            teile.append("und zieh dich warm an")
        elif hoch >= 30:
            teile.append("es wird richtig heiß")

    if wind is not None and wind >= 35:
        teile.append("und es weht kräftig")

    if not teile:
        return ""
    satz = ", ".join(teile)
    return satz[0].upper() + satz[1:] + "."


def _hoechst_uhrzeit(hourly, heute=None):
    """Stunde und Gradzahl des waermsten Zeitpunkts von heute.

    Der tagesweite Hoechstwert aus dem daily-Block sagt nichts
    darueber, wann er erreicht wird. Dafuer muessen die stuendlichen
    Werte durchsucht werden. Gibt (None, None), wenn nichts passt."""
    zeiten = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    heute = heute or datetime.date.today()

    beste_stunde = None
    bester_wert = None
    for i, roh in enumerate(zeiten):
        try:
            wann = datetime.datetime.fromisoformat(roh)
        except Exception:
            continue
        if wann.date() != heute or i >= len(temps) or temps[i] is None:
            continue
        wert = float(temps[i])
        if bester_wert is None or wert > bester_wert:
            bester_wert = wert
            beste_stunde = wann.hour
    if beste_stunde is None:
        return None, None
    return beste_stunde, _grad(bester_wert)


def _regen_zeitraeume(hourly, jetzt=None):
    """Zusammenhaengende Regen-Stunden von heute, ab jetzt gerechnet.

    Schwelle: ab 40 Prozent Regenwahrscheinlichkeit UND ab 0,1
    Millimeter Niederschlag - beides zusammen, damit eine hohe
    Wahrscheinlichkeit bei Nieselmengen unter der Messgrenze nicht
    schon als Regen gilt. Vergangene Stunden von heute zaehlen nicht
    mehr mit, die sind fuer die Vorhersage uninteressant."""
    zeiten = hourly.get("time") or []
    wahrsch = hourly.get("precipitation_probability") or []
    menge = hourly.get("precipitation") or []
    jetzt = jetzt or datetime.datetime.now()
    heute = jetzt.date()

    stunden = []
    for i, roh in enumerate(zeiten):
        try:
            wann = datetime.datetime.fromisoformat(roh)
        except Exception:
            continue
        if wann.date() != heute or wann.hour < jetzt.hour:
            continue
        w = wahrsch[i] if i < len(wahrsch) and wahrsch[i] is not None else 0
        m = menge[i] if i < len(menge) and menge[i] is not None else 0
        stunden.append((wann.hour, w >= 40 and m >= 0.1))

    zeitraeume = []
    start = None
    for stunde, regnet in stunden:
        if regnet and start is None:
            start = stunde
        elif not regnet and start is not None:
            zeitraeume.append((start, stunde))
            start = None
    if start is not None:
        zeitraeume.append((start, stunden[-1][0] + 1))
    return zeitraeume


def _regen_satz(zeitraeume):
    """Der gesprochene Satz zu den Regenzeitraeumen.

    Bei mehr als zwei Zeitraeumen werden nur die ersten beiden
    genannt - mehr Uhrzeiten hintereinander sind nicht mehr zu
    merken, sondern nur noch zu ertragen."""
    if not zeitraeume:
        return "Heute bleibt es trocken."
    teile = ["von %d bis %d Uhr" % (a, b) for a, b in zeitraeume[:2]]
    return "Regen ist %s wahrscheinlich." % " und ".join(teile)


def _ganz_antwort(stelle, jetzt, taeglich, hourly):
    """Die ausfuehrliche Fassung fuer heute.

    Drei Teile: Temperatur jetzt mit Lage, Spanne mit Uhrzeit des
    Hoechstwerts, und ob beziehungsweise wann es heute noch regnet.
    Die Regenangabe kommt allein aus den stuendlichen Werten - der
    alte Satz mit der taeglichen Regenwahrscheinlichkeit faellt hier
    weg, sonst staende die Zahl zweimal da."""
    grad = _grad(jetzt.get("temperature_2m"))
    gefuehlt = _grad(jetzt.get("apparent_temperature"))
    lage = LAGE.get(jetzt.get("weather_code"), "wechselhaft")

    teile = []
    if grad is not None:
        satz = "In %s ist es gerade %d Grad und %s" % (
            stelle["name"], grad, lage)
        if gefuehlt is not None and abs(gefuehlt - grad) >= 3:
            satz += ", gefühlt %d Grad" % gefuehlt
        satz += "."
        teile.append(satz)

    hoch = taeglich.get("temperature_2m_max") or []
    tief = taeglich.get("temperature_2m_min") or []
    if hoch and tief:
        stunde, hoechst_grad = _hoechst_uhrzeit(hourly)
        satz = "Heute zwischen %d und %d Grad" % (
            _grad(tief[0]), _grad(hoch[0]))
        if stunde is not None and hoechst_grad is not None:
            satz += (", am wärmsten wird es gegen %d Uhr mit %d Grad"
                     % (stunde, hoechst_grad))
        satz += "."
        teile.append(satz)

    rat = schirm_rat(jetzt, hourly, taeglich)
    zeitraeume = _regen_zeitraeume(hourly)
    if rat["regen_jetzt"] and not zeitraeume:
        # Es regnet gerade; "heute bleibt es trocken" waere falsch.
        teile.append("Es regnet gerade.")
    else:
        teile.append(_regen_satz(zeitraeume))
    if rat["mitnehmen"]:
        teile.append("Nimm den Schirm mit.")

    if not teile:
        return "Ich habe keine Wetterdaten bekommen."
    return " ".join(teile)


def _temperatur_antwort(jetzt):
    """Die Stufe nur Temperatur: ein Satz, mehr nicht."""
    grad = _grad(jetzt.get("temperature_2m"))
    if grad is None:
        return "Ich habe keine Temperatur bekommen."
    return "Im Moment sind es %d Grad." % grad


# PATCH-MARKE vorrat-immer-frisch
def heute_rohdaten(ort=None):
    """Holt die Rohbloecke fuer HEUTE: Stelle, aktueller Block,
    Tagesblock, Stundenblock - alles, was alle_stufen() fuer die
    drei Fassungen auf einmal braucht.

    Eigens von vorhersage() getrennt: vorhersage() liefert die
    aufbereitete Tagesliste fuer die Kacheln und kennt die
    stuendlichen Werte nicht, die die ganze Fassung fuer den
    Regenzeitraum braucht. Ein zweiter Abruf kostet bei Open-Meteo
    nichts und bleibt klarer als ein gemeinsamer mit zwei
    Bedeutungen."""
    if not ort:
        stelle = _standardstelle()
    else:
        ort = ort.strip()
        stelle = _heimat(ort) or ort_suchen(ort)
    if stelle is None:
        return None, {}, {}, {}

    felder = {
        "latitude": stelle["breite"],
        "longitude": stelle["laenge"],
        "current": "temperature_2m,apparent_temperature,weather_code,"
                   "relative_humidity_2m,wind_speed_10m,precipitation",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max",
        "hourly": "precipitation_probability,precipitation,temperature_2m",
        "timezone": "Europe/Berlin",
        "forecast_days": 1,
    }
    try:
        daten = _holen(_WETTER_URL, felder)
    except Exception as e:
        log("Rohdaten heute: %s" % e, "error")
        return stelle, {}, {}, {}

    return (stelle, daten.get("current", {}), daten.get("daily", {}),
            daten.get("hourly", {}))


def alle_stufen(stelle, jetzt, taeglich, hourly):
    """Alle drei Stufen auf einen Schlag, aus denselben Rohdaten.

    PATCH-MARKE vorrat-immer-frisch
    Fuer den Vorrat, der sie bei jeder Auffrischung vorberechnen
    und ablegen will, statt bei jeder Frage neu zu rechnen oder gar
    ins Netz zu gehen. Dieselben drei Bausteine, die wetter() auch
    beim Live-Abruf benutzt - eine Quelle, kein zweites Rezept."""
    return {
        "temperatur": _temperatur_antwort(jetzt),
        "kurz": kurz_antwort(stelle, jetzt, taeglich, hourly),
        "ganz": _ganz_antwort(stelle, jetzt, taeglich, hourly),
    }


# PATCH-MARKE wochenfrage-ohne-heute
def wetter(ort=None, tage=1, heute_weglassen=False,
           ausfuehrlich=True, ohne_heute=False, stufe=None):
    """Liefert einen fertigen Satz fuer die Sprachausgabe.

    Ohne genannten Ort wird der Wohnort aus den Einstellungen
    genommen. Nur wenn im Satz ausdruecklich ein Ort steht, wird
    gesucht."""
    if not ort:
        stelle = _standardstelle()
        if stelle is None:
            return ("Es ist kein Wohnort eingetragen. Nenne einen Ort "
                    "oder trage deinen Wohnort in den Einstellungen ein.")
    else:
        ort = ort.strip()
        stelle = _heimat(ort) or ort_suchen(ort)
        if stelle is None:
            return "Den Ort %s habe ich nicht gefunden." % ort

    schluessel = ("satz", round(stelle["breite"], 3),
                  round(stelle["laenge"], 3), int(tage),
                  bool(heute_weglassen), bool(ausfuehrlich), stufe)
    liegt_bereit = _cache_holen(schluessel)
    if liegt_bereit is not None:
        return liegt_bereit

    felder = {
        "latitude": stelle["breite"],
        "longitude": stelle["laenge"],
        "current": "temperature_2m,apparent_temperature,weather_code,"
                   "relative_humidity_2m,wind_speed_10m,precipitation",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max",
        "timezone": "Europe/Berlin",
        "forecast_days": max(1, min(int(tage), 16)),  # PATCH-MARKE sechzehn-tage
    }
    # Die ganze Fassung braucht die stuendlichen Werte fuer die
    # Uhrzeit des Hoechstwerts und den Regenzeitraum - die beiden
    # anderen Stufen kommen ohne sie aus.
    # Der Schirm-Rat braucht die stuendlichen Werte in jeder Stufe.
    felder["hourly"] = "precipitation_probability,precipitation,temperature_2m"

    try:
        daten = _holen(_WETTER_URL, felder)
    except Exception as e:
        log("Wetterabfrage: %s" % e, "error")
        return "Ich komme gerade nicht an die Wetterdaten."

    jetzt = daten.get("current", {})
    taeglich = daten.get("daily", {})

    if stufe == "temperatur":
        return _cache_setzen(schluessel, _temperatur_antwort(jetzt))

    if stufe == "ganz":
        return _cache_setzen(
            schluessel,
            _ganz_antwort(stelle, jetzt, taeglich, daten.get("hourly", {})))

    # Die knappe Fassung braucht nichts weiter als diese beiden
    # Bloecke und ist damit hier schon fertig.
    if not ausfuehrlich and not heute_weglassen:
        return _cache_setzen(schluessel,
                             kurz_antwort(stelle, jetzt, taeglich,
                                          daten.get("hourly", {})))

    teile = []

    if heute_weglassen:
        # Wer nach morgen fragt, will nicht hoeren wie es heute ist.
        hoch = taeglich.get("temperature_2m_max") or []
        tief = taeglich.get("temperature_2m_min") or []
        regen = taeglich.get("precipitation_probability_max") or []
        codes = taeglich.get("weather_code") or []
        if len(hoch) > 1 and len(tief) > 1:
            morgen = datetime.date.today() + datetime.timedelta(days=1)
            name = WOCHENTAGE[morgen.weekday()]
            satz = "%s wird es in %s %s, zwischen %d und %d Grad" % (
                name, stelle["name"],
                LAGE.get(codes[1] if len(codes) > 1 else None,
                         "wechselhaft"),
                _grad(tief[1]), _grad(hoch[1]))
            if len(regen) > 1 and regen[1] is not None and regen[1] >= 30:
                satz += ", Regenwahrscheinlichkeit %d Prozent" % regen[1]
            satz += "."
            return _cache_setzen(schluessel, satz)
        return "Für morgen habe ich keine Vorhersage bekommen."

    grad = _grad(jetzt.get("temperature_2m"))
    gefuehlt = _grad(jetzt.get("apparent_temperature"))
    lage = LAGE.get(jetzt.get("weather_code"), "wechselhaft")
    wind = _grad(jetzt.get("wind_speed_10m"))
    feuchte = jetzt.get("relative_humidity_2m")

    # Bei einer Wochenfrage faellt der heutige Tag heraus: Er
    # steht dauerhaft auf der Kachel oben links, aendert sich
    # nicht mehr und wurde heute schon einmal erzaehlt.
    if grad is not None and not ohne_heute:
        satz = "In %s ist es gerade %d Grad und %s" % (
            stelle["name"], grad, lage)
        if gefuehlt is not None and abs(gefuehlt - grad) >= 3:
            satz += ", gefühlt %d Grad" % gefuehlt
        satz += "."
        teile.append(satz)

    # Nur nennen, wenn es auffaellt. Achtundfuenfzig Prozent
    # Luftfeuchtigkeit sind eine Zahl ohne Nachricht; neunzig Prozent
    # sind eine.
    if feuchte is not None and not ohne_heute:
        wert = int(round(float(feuchte)))
        if wert >= 85 or wert <= 35:
            teile.append("Die Luftfeuchtigkeit liegt bei %d Prozent."
                         % wert)

    if wind is not None and wind >= 25:
        teile.append("Es weht kräftiger Wind mit %d Kilometern pro "
                     "Stunde." % wind)

    hoch = taeglich.get("temperature_2m_max") or []
    tief = taeglich.get("temperature_2m_min") or []
    regen = taeglich.get("precipitation_probability_max") or []
    codes = taeglich.get("weather_code") or []

    # Der heutige Tag stand frueher zweimal da: einmal als aktueller
    # Wert, gleich darauf noch einmal als Spanne. Jetzt beides in
    # einem Satz.
    if hoch and tief and not ohne_heute:
        satz = "Heute zwischen %d und %d Grad" % (
            _grad(tief[0]), _grad(hoch[0]))
        satz += "."
        teile.append(satz)
        # Der Schirm-Rat kommt aus EINER Regel (schirm_rat), passend zur
        # Lage von jetzt - nie mehr aus dem Tagesmaximum allein.
        rat_satz = schirm_rat(jetzt, daten.get("hourly", {}),
                              taeglich)["satz"]
        if rat_satz:
            teile.append(rat_satz)

    # Statt den morgigen Tag einzeln aufzuzaehlen ein Satz ueber die
    # ganze Woche. Frueher hoerte die Ansage nach morgen auf, und wer
    # nach der Woche gefragt hatte, bekam zwei Tage.
    if int(tage) > 1 and len(hoch) > 1:
        folge = []
        for i in range(len(hoch)):
            folge.append({
                "hoch": _grad(hoch[i]),
                "tief": _grad(tief[i]) if i < len(tief) else None,
                "regen": (int(regen[i]) if i < len(regen)
                          and regen[i] is not None else 0),
                "tag": WOCHENTAGE[
                    (datetime.date.today()
                     + datetime.timedelta(days=i)).weekday()],
            })
        # PATCH-MARKE langer-ueberblick-anschluss
        # Ab neun Tagen zwei Saetze: kommende Woche und die
        # Woche darauf. Sonst waere jeder Wochentagsname
        # doppelt vergeben und damit mehrdeutig.
        if len(folge) > 9:
            ueberblick = langer_ueberblick(folge)
        else:
            ueberblick = wochen_ueberblick(folge)
        if ueberblick:
            teile.append(ueberblick)

    if not teile:
        return "Ich habe keine Wetterdaten bekommen."
    return _cache_setzen(schluessel, " ".join(teile))


# ------------------------------------------------------- Erkennung

SCHLUESSELWOERTER = ["wetter", "regnet", "regen", "temperatur",
                     "wie warm", "wie kalt", "grad draussen",
                     "sonne", "schneit", "vorhersage", "aussichten"]

# Kurze Nachfragen ohne das Wort Wetter. Nur gueltig, wenn die letzte
# Antwort schon eine Wetterauskunft war. "Und morgen?" nach dem
# Wetterbericht meint das Wetter, nach einer anderen Frage nicht.
NACHFRAGE_WOERTER = ["morgen", "uebermorgen", "übermorgen", "heute",
                     "abend", "nachmittag", "wochenende", "woche",
                     "naechste", "nächste", "und dann"]

# Woerter, die vor einem Ortsnamen stehen.
# PATCH-MARKE ort-wortbildung
# Endungen, die ein Wort als Sachbegriff ausweisen und nicht als
# Ortsnamen. Bewusst Endungen und keine ganzen Woerter: So faellt
# auch Wetterdaten, Regenwerte oder Temperaturangaben heraus,
# ohne dass jemand sie einzeln eintraegt. Eine Wortliste war
# genau der Fehler - sie kannte wetterbericht und
# wettervorhersage, aber nicht wetterdaten.
#
# Ortsnamen wie Regensburg oder Wetterfeld bleiben unberuehrt,
# ihnen fehlen diese Endungen.
_KEINE_ORT_ENDUNGEN = (
    "daten", "bericht", "berichte", "werte", "angaben",
    "vorhersage", "aussichten", "schirm", "jacke", "prognose",
    "uebersicht", "übersicht", "verlauf", "trend",
)

# Woerter mit Zeitangabe. Steht so etwas im Kandidaten, ist er
# kein Ort, sondern ein Rest der Frage.
_ZEIT_IM_ORT = (
    "tag", "tage", "tagen", "woche", "wochen", "monat",
    "stunde", "stunden", "naechst", "nächst", "kommend",
    "morgen", "heute", "uebermorgen", "übermorgen",
)


def _kann_ort_sein(kandidat):
    """Wahr, wenn der Kandidat ueberhaupt ein Ortsname sein kann.

    PATCH-MARKE ort-wortbildung
    Geprueft wird die Wortbildung statt einer Liste bekannter
    Woerter. Ziffern schliessen einen Ort aus - in 14 Tage
    steckt keine Stadt."""
    if not kandidat:
        return False
    for wort in kandidat.split():
        klein = wort.lower().strip(".,;:!?")
        if not klein:
            continue
        if any(z.isdigit() for z in klein):
            return False
        if klein in FUELLWOERTER:
            return False
        if klein.endswith(_KEINE_ORT_ENDUNGEN):
            return False
        if any(zeit in klein for zeit in _ZEIT_IM_ORT):
            return False
    return True


ORT_MARKER = [" in ", " fuer ", " für ", " bei ", " um "]


def ist_wetterfrage(text, letzte_war_wetter=False):
    klein = (text or "").lower()
    if any(wort in klein for wort in SCHLUESSELWOERTER):
        return True
    # Kurze Nachfrage im laufenden Wettergespraech.
    if letzte_war_wetter and len(klein.split()) <= 5:
        return any(wort in klein for wort in NACHFRAGE_WOERTER)
    return False


# Alles, was in einer Wetterfrage vorkommt und kein Ort ist. Was nach
# dem Streichen uebrig bleibt, ist der Ort.
FUELLWOERTER = {
    "wie", "was", "wo", "ist", "sind", "wird", "werden", "war", "sein",
    "das", "der", "die", "den", "dem", "des", "ein", "eine", "einen",
    "es", "und", "oder", "aber", "denn", "doch", "mal", "bitte", "mir",
    "mich", "du", "ich", "sag", "sage", "erzaehl", "erzähl", "zeig",
    "zeige", "gib", "hol", "hole", "schau", "guck", "kannst", "koennen",
    "können", "wetter", "temperatur", "temperaturen", "grad", "regen",
    "regnet", "regnen", "sonne", "sonnig", "schnee", "schneit", "wind",
    "vorhersage", "aussichten", "wettervorhersage", "wetterbericht",
    "heute", "morgen", "uebermorgen", "übermorgen", "gestern", "jetzt",
    "gerade", "spaeter", "später", "nachher", "abend", "abends",
    "nachmittag", "vormittag", "nacht", "frueh", "früh",
    "woche", "wochenende", "wochen", "tage", "tagen", "naechste",
    "nächste", "naechsten", "nächsten", "kommende", "kommenden",
    "in", "im", "am", "an", "auf", "bei", "beim", "fuer", "für", "um",
    "von", "vom", "nach", "zu", "zum", "zur", "aus", "eigentlich",
    "denn", "gleich", "draussen", "draußen", "warm", "kalt", "kuehl",
    "kühl", "heiss", "heiß", "lisa", "hier", "dort", "da", "so",
    "viel", "wieviel", "wie viel", "prozent", "wahrscheinlich",
    "luftfeuchtigkeit", "feuchtigkeit", "feucht",
    # Ohne diese Woerter suchte Lisa nach einer Stadt namens
    # Regenwahrscheinlichkeit, sobald der Benutzer danach fragte.
    "regenwahrscheinlichkeit", "wahrscheinlichkeit", "schirm",
    "regenschirm", "jacke", "brauche", "braucht", "brauchen",
    "hoechsttemperatur", "höchsttemperatur", "tiefsttemperatur",
    "aussicht", "bewoelkt", "bewölkt", "bewoelkung", "bewölkung",
    "gewitter", "sturm", "nebel", "frost", "hitze", "grade",
    "draussen", "wetterlage", "windig", "regnerisch",
}


def ort_aus_frage(text):
    """Zieht einen Ortsnamen aus der Frage, falls einer genannt wird.

    Zwei Wege wurden hier schon probiert, und beide waren falsch.

    Der erste suchte nach einem Woertchen wie in oder fuer und nahm,
    was dahinter stand. Das brach bei Wetter Hongkong ohne das in.

    Der zweite drehte es um: Alles Bekannte streichen, der Rest sei
    der Ort. Das ist ein Fass ohne Boden. Fragte der Benutzer, ob er einen
    Regenschirm mitnehmen muss, suchte Lisa eine Stadt namens
    Regenschirm. Es gibt immer ein Wort mehr, das noch fehlt.

    Jetzt beides zusammen und in dieser Reihenfolge: Steht ein
    Wegweiser wie in oder fuer im Satz, wird genommen was dahinter
    kommt. Steht keiner, wird nur dann gesucht, wenn ein Wort mit
    grossem Anfangsbuchstaben uebrig bleibt, das kein bekanntes
    Wetterwort ist. Bleibt nichts uebrig, gilt der Wohnort - ohne Nachfrage,
    ohne Suche, ohne Umweg.

    Der entscheidende Unterschied zu vorher: Im Zweifel gilt der Wohnort.
    Frueher galt im Zweifel, dass irgendein Wort ein Ort sein muesse."""
    roh = (text or "").strip()
    if not roh:
        return None
    for zeichen in "?!,.;:":
        roh = roh.replace(zeichen, " ")

    # Weg eins: hinter dem Wegweiser.
    klein = " " + roh.lower() + " "
    for marker in ORT_MARKER:
        stelle = klein.find(marker)
        if stelle < 0:
            continue
        rest = roh[stelle + len(marker) - 1:].split()
        uebrig = [w for w in rest if w.lower() not in FUELLWOERTER]
        if uebrig:
            kandidat = " ".join(uebrig[:3]).strip()
            if len(kandidat) >= 3 and _kann_ort_sein(kandidat):
                return kandidat

    # Weg zwei: ein grossgeschriebenes Wort, das kein Wetterwort ist.
    # Die Spracherkennung schreibt Ortsnamen zuverlaessig gross,
    # gewoehnliche Woerter am Satzanfang allerdings auch - deshalb
    # bleibt das erste Wort aussen vor.
    woerter = roh.split()
    for wort in woerter[1:]:
        sauber = wort.strip()
        if len(sauber) < 3 or not sauber[0].isupper():
            continue
        if sauber.lower() in FUELLWOERTER:
            continue
        if not _kann_ort_sein(sauber):
            continue
        return sauber

    return None


def tage_aus_frage(text):
    """Wie viele Tage die Frage umfasst.

    Woche und Wochenende lieferten frueher zwei Tage, genau wie
    morgen. Wer nach der Woche fragte, bekam heute und morgen und
    sonst nichts - der Benutzer merkte es daran, dass die Ansage nach dem
    Samstag aufhoerte."""
    klein = (text or "").lower()
    # Eine ausdrueckliche Zahl gewinnt. Vierzehn Tage ergab
    # frueher zwei, weil nur die naechsten traf.
    zahl = re.search(r"(\d{1,2})\s*tag", klein)
    if zahl:
        return max(1, min(16, int(zahl.group(1))))
    for wort, wieviel in (("vierzehn tag", 14), ("zehn tag", 10),
                          ("sieben tag", 7), ("drei tag", 3),
                          ("zwei tag", 2)):
        if wort in klein:
            return wieviel
    # PATCH-MARKE: zwei-wochen-30-september
    # Zwei Wochen enthaelt die Zeichenkette woche und landete
    # frueher bei der allgemeinen Wochen-Regel mit sieben Tagen.
    wochenzahl = re.search(r"(\d{1,2})\s*woche", klein)
    if wochenzahl:
        return max(1, min(16, int(wochenzahl.group(1)) * 7))
    if "zwei wochen" in klein:
        return 14
    if ("woche" in klein or "wochenende" in klein
            or "naechsten tage" in klein or "nächsten tage" in klein
            or "kommenden tage" in klein):
        return 7
    if "uebermorgen" in klein or "übermorgen" in klein:
        return 3
    if "morgen" in klein or "die naechsten" in klein:
        return 2
    return 1


def nur_morgen(text):
    """Wahr, wenn ausdruecklich nur nach morgen gefragt wird. Dann
    interessiert das heutige Wetter nicht."""
    klein = (text or "").lower()
    return ("morgen" in klein and "heute" not in klein
            and "übermorgen" not in klein and "uebermorgen" not in klein)


def ort_gemeint(text):  # noqa: bleibt fuer Rueckwaertsvertraeglichkeit
    """Wahr, wenn im Satz ueberhaupt ein Ort gemeint war.

    Wichtig fuer den Fall, dass die Spracherkennung den Ortsnamen
    verschluckt hat: Aus wie ist das Wetter in Hongkong wird dann wie
    ist das Wetter in - und ohne diese Pruefung antwortet Lisa
    seelenruhig fuer Koeln. Der Benutzer hoert eine fluessige, richtig
    klingende Antwort und merkt nicht, dass sie zur falschen Stadt
    gehoert. Lieber nachfragen als still das Falsche sagen."""
    klein = " " + (text or "").lower() + " "
    return any(marker in klein for marker in ORT_MARKER)


# PATCH-MARKE heutekachel
def _heute_gemeint(text):
    """Wahr, wenn ausdruecklich nach dem heutigen Tag gefragt wird.

    Der heutige Tag steht dauerhaft auf der Kachel oben links
    und faellt deshalb aus gesprochenen Antworten heraus,
    sobald es um mehrere Tage geht. Eine direkte Frage bekommt
    trotzdem eine direkte Antwort."""
    klein = (text or "").lower()
    return ("heute" in klein or "jetzt" in klein
            or "gerade" in klein or "draussen" in klein
            or "draußen" in klein or "aktuell" in klein)


def _stufe_aus_frage(text):
    """Welche der drei Stufen eine beilaeufige Frage nach heute
    meint: temperatur, ganz oder kurz."""
    if nur_temperatur_gewuenscht(text):
        return "temperatur"
    if ganz_gewuenscht(text):
        return "ganz"
    return "kurz"


def antwort(text):
    """Beantwortet eine Wetterfrage.

    Kurz oder ausfuehrlich, je nachdem wie gefragt wurde. Die
    Rueckfrage nach einem nicht verstandenen Ort entfaellt: Wird kein
    Ort erkannt, gilt der Wohnort. Das war frueher anders und fuehrte dazu,
    dass Lisa bei jedem unbekannten Wort nachfragte statt einfach zu
    antworten.

    Drei Stufen fuer die beilaeufige Frage nach dem heutigen Wetter
    ohne Ortsangabe: reine Temperatur, die ganze Fassung mit
    Regenzeitraum, oder die gewohnte knappe Fassung dazwischen.
    Mehrere Tage, morgen, uebermorgen und ein genannter Ort laufen
    unveraendert ueber den alten Weg - die Stufen gelten nur fuer die
    beilaeufige Frage nach heute.

    PATCH-MARKE vorrat-immer-frisch
    Genau diese beilaeufige Frage kommt jetzt zuerst aus
    assi_vorrat: fertig formuliert, alle fuenfzehn Minuten
    aufgefrischt, kein Netz und keine Rechnung mehr je Frage. Liegt
    dort noch nichts (ganz am Anfang, bevor der erste Durchgang
    fertig ist), zaehlt der alte Weg mit Live-Abruf unveraendert
    weiter."""
    ort = ort_aus_frage(text)
    tage = tage_aus_frage(text)
    morgen_only = nur_morgen(text)
    mehrtage = tage > 1

    if ort or mehrtage or morgen_only:
        return wetter(ort, tage,
                      heute_weglassen=morgen_only,
                      ausfuehrlich=ausfuehrlich_gewuenscht(text),
                      ohne_heute=(mehrtage and not morgen_only
                                  and not _heute_gemeint(text)))

    stufe = _stufe_aus_frage(text)
    try:
        import assi_vorrat as _VORRATMODUL
        eintrag = _VORRATMODUL.VORRAT.wetter_stufe_bereit(stufe)
    except Exception as e:
        log("Vorrat Wetter: %s" % e, "warning")
        eintrag = None
    if eintrag is not None:
        text_antwort, zeitpunkt = eintrag
        return text_antwort + _VORRATMODUL._alt_zusatz(
            zeitpunkt, _VORRATMODUL.ALT_WETTER_SEK)

    if stufe == "temperatur":
        return wetter(ort, 1, stufe="temperatur")
    if stufe == "ganz":
        return wetter(ort, 1, stufe="ganz")
    return wetter(ort, 1, ausfuehrlich=False)


if __name__ == "__main__":
    for frage in ("Wie ist das Wetter",
                  "Wie ist das Wetter, muss ich einen Regenschirm "
                  "mitnehmen",
                  "Ich brauche den Wetterbericht fuer heute",
                  "Wie wird das Wetter in Hamburg",
                  "Wetter Hongkong"):
        print(frage)
        print("  ->", antwort(frage))
        print()
    name, liste = vorhersage("Musterstadt")
    print(wochen_ueberblick(liste))


def liegt_bereit(frage):
    """Wahr, wenn die Antwort auf diese Frage schon im Vorrat liegt.

    Damit kann der Aufrufer entscheiden, ob er die Wartezeit
    ankuendigt. Steht die Antwort ohnehin in Sekundenbruchteilen
    bereit, klingt ein Satz wie ich hole die Wetterdaten wie eine
    Ausrede fuer etwas, das gar nicht dauert."""
    try:
        ort = ort_aus_frage(frage)

        tage = tage_aus_frage(frage)
        morgen_only = nur_morgen(frage)
        mehrtage = tage > 1

        # PATCH-MARKE vorrat-immer-frisch
        # Dieselbe Weiche wie in antwort(): Liegt die beilaeufige
        # Frage nach heute schon im Vorrat, ist sie sofort da -
        # unabhaengig vom alten Zwischenspeicher weiter unten.
        if not (ort or mehrtage or morgen_only):
            try:
                import assi_vorrat as _VORRATMODUL
                if _VORRATMODUL.VORRAT.wetter_stufe_bereit(
                        _stufe_aus_frage(frage)) is not None:
                    return True
            except Exception:
                pass

        # Erst hier wird der Ort aufgeloest: Der Vorrat oben braucht
        # keinen, ein fehlender Wohnort darf ihn nicht ausbremsen.
        stelle = _stelle(ort)
        if stelle is None:
            return False

        # Dieselbe Weiche wie in antwort(): Nur ohne Ort, ohne
        # mehrere Tage und ohne reine Morgenfrage greifen die drei
        # Stufen - sonst zaehlt der alte Schluessel weiter.
        if ort or mehrtage or morgen_only:
            stufe = None
            ausfuehrlich = ausfuehrlich_gewuenscht(frage)
        elif nur_temperatur_gewuenscht(frage):
            stufe, tage, morgen_only, ausfuehrlich = "temperatur", 1, False, True
        elif ganz_gewuenscht(frage):
            stufe, tage, morgen_only, ausfuehrlich = "ganz", 1, False, True
        else:
            stufe, tage, morgen_only, ausfuehrlich = None, 1, False, False

        schluessel = ("satz", round(stelle["breite"], 3),
                      round(stelle["laenge"], 3), int(tage),
                      bool(morgen_only), bool(ausfuehrlich), stufe)
        return _cache_holen(schluessel) is not None
    except Exception:
        return False

# PATCH-MARKE umlaute-quelle
