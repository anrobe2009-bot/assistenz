"""Assistenz - die Werkzeuge des Gespraechsfuehrers.

Jedes Werkzeug tut genau eines: Es holt Zahlen aus dem Vorrat und
gibt sie zurueck. Es formuliert nicht, es spricht nicht und es
faesst die Oberflaeche nicht an.

WARUM DIE OBERFLAECHE NICHT

Werkzeuge laufen in einem Hintergrundfaden. Wer von dort ein
Qt-Bedienelement anfasst, bekommt entweder einen Absturz oder
ein falsch gezeichnetes Fenster - und zwar nicht zuverlaessig,
sondern manchmal. Solche Fehler sind die teuersten.

Deshalb gibt jedes Werkzeug neben den Daten einen Anzeigewunsch
zurueck. assi.py fuehrt ihn im Hauptfaden aus, ueber denselben
Weg, den die Wetterauskunft schon benutzt: gemerkt wenn die
Daten kommen, gezeigt wenn gesprochen wird.

WAS EIN WERKZEUG ZURUECKGIBT

    {"daten": ...,           was das Modell zu sehen bekommt
     "anzeige": (...)}       was assi.py zeigen soll, oder None

Die Daten gehen als JSON an das Modell. Bewusst als Zahlen und
nicht als fertiger Satz: Ein fertiger Satz waere wieder das
Ablesen, das wir abschaffen.
"""

import datetime

from assi_vorrat import VORRAT

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag",
              "Freitag", "Samstag", "Sonntag"]

MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni",
          "Juli", "August", "September", "Oktober", "November",
          "Dezember"]


# Die Anmeldung. assi.py traegt hier zur Laufzeit weitere
# Werkzeuge nach - das Telefon zum Beispiel braucht die laufende
# Verbindung, die es nur dort gibt.
_ANGEMELDET = {}


# Fachbereich-Routing (Jarvis-Erweiterung, Stufe eins): Jedes
# Werkzeug eines Fachbereichs steht hier fest eingetragen, nicht
# verteilt in jeder Werkzeugdatei - wer ein Werkzeug anmeldet, muss
# sonst wissen, dass es auch hier noch nachgetragen werden muss.
# Unbekannte oder hier nicht gelistete Namen gelten als allgemein.
FACHBEREICHE = {
    "anrufen": "telefon",
    "annehmen": "telefon",
    "auflegen": "telefon",
    "anrufliste": "telefon",
    "telefonbuch_suchen": "telefon",
    "telefonbuch_eintragen": "telefon",
    "telefonbuch_loeschen": "telefon",
    "zurueckrufen": "telefon",
    "kontakt_anlegen": "telefon",
    "kontakt_rueckfrage": "telefon",
    "kontakt_nachschlagen": "telefon",
    "kontakt_aendern": "telefon",

    "post_lesen": "mail",
    "post_vorlesen": "mail",
    "post_antworten": "mail",
    "post_abschicken": "mail",
    "post_wegraeumen": "mail",
    "post_wegraeumen_ja": "mail",

    "termine_nachsehen": "termine",
    "termin_eintragen": "termine",
    "termin_absagen": "termine",

    "notiz_ablegen": "dateien",
    "pdf_ablegen": "dateien",
    "ablage": "dateien",
}


def fachbereich_von(name):
    """Der Fachbereich eines Werkzeugs. Unbekannte gelten als allgemein."""
    return FACHBEREICHE.get(name, "allgemein")


def anmelden(name, beschreibung, felder, funktion):
    """Traegt ein Werkzeug ein.

    funktion bekommt die Argumente als Woerterbuch und gibt
    zurueck, was oben beschrieben ist."""
    _ANGEMELDET[name] = {
        "name": name,
        "beschreibung": beschreibung,
        "felder": felder,
        "funktion": funktion,
    }


def liste(bereich=None):
    """Werkzeuge in der Form, die assi_denker erwartet.

    Ohne bereich kommen alle - so haben die Werkzeugproben und
    der Modellwettbewerb weiterhin die volle Liste.

    Mit bereich kommen nur die allgemeinen Werkzeuge (Wetter,
    Uhrzeit und Aehnliches, die zu jedem Thema passen) plus die
    des genannten Fachbereichs. Das haelt die Liste klein, die
    der Gespraechsfuehrer je Anfrage angeboten bekommt: Ein
    Mail-Auftrag soll nicht zugleich das Kalenderwerkzeug sehen."""
    alle = [{"name": w["name"],
             "beschreibung": w["beschreibung"],
             "felder": w["felder"]}
            for w in _ANGEMELDET.values()]
    if bereich is None:
        return alle
    if bereich == "allgemein":
        return [w for w in alle if fachbereich_von(w["name"]) == "allgemein"]
    return [w for w in alle
            if fachbereich_von(w["name"]) in (bereich, "allgemein")]


def ausfuehren(name, eingabe):
    """Fuehrt ein Werkzeug aus.

    Faellt es aus, kommt der Fehler als Text zurueck statt einer
    Ausnahme. Das Modell kann damit umgehen und sagt es dem Benutzer -
    ein Absturz mitten im Gespraech koennte das nicht."""
    werkzeug = _ANGEMELDET.get(name)
    if werkzeug is None:
        log("Unbekanntes Werkzeug: %s" % name, "warning")
        return {"daten": {"fehler": "Dieses Werkzeug gibt es nicht."},
                "anzeige": None}
    try:
        ergebnis = werkzeug["funktion"](eingabe or {})
    except Exception as e:
        log("Werkzeug %s: %s" % (name, type(e).__name__), "error")
        if name == "anrufen":
            # Nie still: Der Fehler beim Anruf wird vom System
            # gesprochen (assi._anzeige_wunsch), nicht vom Modell.
            return {"daten": {"hinweis": "Sage nichts weiter."},
                    "anzeige": ("anruf_fehler",)}
        return {"daten": {"fehler": "Das hat nicht geklappt: %s" % e},
                "anzeige": None}

    if not isinstance(ergebnis, dict):
        ergebnis = {"daten": ergebnis, "anzeige": None}
    ergebnis.setdefault("anzeige", None)
    return ergebnis


# ------------------------------------------------------ Zeit

def _jetzt(eingabe):
    jetzt = datetime.datetime.now()
    return {
        "daten": {
            "uhrzeit": jetzt.strftime("%H:%M"),
            "stunde": jetzt.hour,
            "minute": jetzt.minute,
            "wochentag": WOCHENTAGE[jetzt.weekday()],
            "tag": jetzt.day,
            "monat": MONATE[jetzt.month - 1],
            "jahr": jetzt.year,
            "datum": jetzt.strftime("%Y-%m-%d"),
        },
        "anzeige": None,
    }


anmelden(
    "jetzt",
    ("Gibt die aktuelle Uhrzeit und das heutige Datum. Benutze "
     "dieses Werkzeug immer, wenn es auf den heutigen Tag, einen "
     "Wochentag oder die Uhrzeit ankommt - rate niemals."),
    {"type": "object", "properties": {}},
    _jetzt)


# ---------------------------------------------------- Wetter

def _wetter(eingabe):
    anzahl = eingabe.get("anzahl_tage")
    try:
        anzahl = int(anzahl)
    except Exception:
        anzahl = 1
    anzahl = max(1, min(anzahl, 16))

    ort = (eingabe.get("ort") or "").strip() or None

    bestand = VORRAT.wetter(ort)
    if not bestand:
        return {"daten": {"fehler": "Ich habe gerade keine "
                                    "Wetterdaten."},
                "anzeige": None}

    tage = (bestand.get("tage") or [])[:anzahl]
    name = bestand.get("ort")

    return {
        "daten": {
            "ort": name,
            "anzahl_tage": len(tage),
            "tage": tage,
            "schirm_rat": (tage[0].get("schirm_rat") if tage else ""),
            "hinweis": ("hoch und tief sind Grad Celsius, regen ist "
                        "die Regenwahrscheinlichkeit in Prozent. Der "
                        "erste Tag ist heute und traegt zusaetzlich "
                        "die Felder aktuell und feuchte, die Werte "
                        "von jetzt, lage ist die Lage von jetzt. "
                        "FESTE VORGABE: schirm_rat ist der fertige Rat, "
                        "ob ein Schirm mitzunehmen ist. Gib ihn sinngemaess "
                        "wieder und widersprich ihm nie, auch nicht "
                        "durch eigene Schluesse aus regen oder lage."),
        },
        # Die Kacheln zeichnet assi.py. Der Anzeigewunsch nennt
        # nur, was gezeigt werden soll.
        "anzeige": ("wetter", name, tage, "kacheln"),
    }


anmelden(
    "wetter",
    ("Liefert die Wettervorhersage. Ohne Ortsangabe gilt der Wohnort aus den Einstellungen, wo "
     "der Benutzer wohnt - frage niemals nach dem Ort, wenn keiner "
     "genannt wurde. Der Ruf zeigt zugleich die Wetterkacheln auf "
     "dem Bildschirm."),
    {
        "type": "object",
        "properties": {
            "anzahl_tage": {
                "type": "integer",
                "description": (
                    "Wie viele Tage der Zeitraum insgesamt umfasst, "
                    "gezaehlt ab heute. 1 bedeutet nur heute, 2 heute "
                    "und morgen, 3 heute bis uebermorgen, 7 die "
                    "kommende Woche, 14 die naechsten zwei Wochen. "
                    "Hoechstens 16. Ein Ruf deckt immer den ganzen "
                    "Zeitraum ab - rufe das Werkzeug niemals mehrmals "
                    "fuer einzelne Tage."),
            },
            "ort": {
                "type": "string",
                "description": ("Ortsname. Weglassen, wenn kein Ort "
                                "genannt wurde - dann gilt der Wohnort."),
            },
        },
        "required": ["anzahl_tage"],
    },
    _wetter)


# ----------------------------------------------- Nachrichten

def _nachrichten(eingabe):
    thema = (eingabe.get("thema") or "").strip() or None
    gebiet = (eingabe.get("gebiet") or "").strip() or None

    meldungen = VORRAT.nachrichten(thema)
    if not meldungen:
        return {"daten": {"fehler": "Ich habe gerade keine "
                                    "Meldungen."},
                "anzeige": None}

    if gebiet:
        gefiltert = [m for m in meldungen
                     if (m.get("gebiet") or "").lower()
                     == gebiet.lower()]
        if gefiltert:
            meldungen = gefiltert

    # Durchnummeriert, damit der Benutzer nachfassen kann: Erzaehl mir
    # mehr zu der dritten. Ohne Nummer muesste das Modell die
    # gemeinte Meldung ueber den Titel wiederfinden, und bei
    # aehnlichen Titeln geht das schief.
    knapp = []
    for i, m in enumerate(meldungen, 1):
        knapp.append({"nummer": i,
                      "gebiet": m.get("gebiet"),
                      "titel": m.get("titel"),
                      "abriss": m.get("abriss")})

    gebiete = {}
    for m in knapp:
        name = m.get("gebiet") or "ohne"
        gebiete[name] = gebiete.get(name, 0) + 1

    return {
        "daten": {
            "thema": thema or "alle",
            "anzahl": len(knapp),
            "gebiete": gebiete,
            "meldungen": knapp,
            "hinweis": ("Jede Meldung hat Schlagzeile und einen "
                        "Abriss. Trage sie zusammenhaengend vor, "
                        "nicht als Liste und nicht mit Nummern. "
                        "Will der Benutzer eine Meldung ausfuehrlich, "
                        "benutze das Werkzeug artikel mit ihrer "
                        "Nummer."),
        },
        "anzeige": None,
    }


anmelden(
    "nachrichten",
    ("Liefert aktuelle Nachrichten zum Weltgeschehen (Politik, "
     "Wirtschaft, Sport, Koeln) mit Schlagzeile und kurzem Abriss. "
     "Ohne Thema kommen alle vorgehaltenen. Die Meldungen liegen "
     "bereits bereit und kosten keine Wartezeit.\n"
     "NIEMALS mit dem Namen einer Person als Thema rufen. Sagt "
     "Der Benutzer Nachricht oder Nachrichten von einer Person (die "
     "letzte Nachricht von Anna), meint er die E-Mail: Benutze "
     "dann post_lesen mit dem Feld absender und post_vorlesen."),
    {
        "type": "object",
        "properties": {
            "thema": {
                "type": "string",
                "description": ("Zum Beispiel Koeln, Deutschland, "
                                "Welt oder Kuenstliche Intelligenz. "
                                "Weglassen fuer alles zusammen."),
            },
            "gebiet": {
                "type": "string",
                "description": ("Nur ein Gebiet, etwa Politik, "
                                "Wirtschaft, Sport, Kultur, Technik, "
                                "Wissenschaft, Gesundheit oder "
                                "Vermischtes. Weglassen fuer alle."),
            },
        },
    },
    _nachrichten)


def _artikel(eingabe):
    nummer = eingabe.get("nummer")
    thema = (eingabe.get("thema") or "").strip() or None

    meldungen = VORRAT.nachrichten(thema)
    try:
        nummer = int(nummer)
    except Exception:
        nummer = 0
    if not meldungen or nummer < 1 or nummer > len(meldungen):
        return {"daten": {"fehler": "Diese Meldung finde ich nicht."},
                "anzeige": None}

    gewaehlt = meldungen[nummer - 1]
    titel = gewaehlt.get("titel") or ""

    # assi_nachrichten holt den Volltext ueber die Suche. Das
    # kostet Zeit, deshalb nur auf ausdruecklichen Wunsch - genau
    # dafuer ist dieses Werkzeug getrennt.
    try:
        import assi_nachrichten as NEWS
        leser = NEWS.Volltext(titel)
        leser.run()
        text = getattr(leser, "_ergebnis", "") or ""
    except Exception as e:
        log("Volltext: %s" % e, "error")
        text = ""

    if not text:
        return {"daten": {"titel": titel,
                          "abriss": gewaehlt.get("abriss"),
                          "hinweis": ("Mehr als der Abriss war nicht "
                                      "zu bekommen. Sage das offen.")},
                "anzeige": None}

    return {"daten": {"titel": titel, "volltext": text},
            "anzeige": None}


anmelden(
    "artikel",
    ("Holt eine einzelne Meldung ausfuehrlich. Nur benutzen, wenn "
     "der Benutzer ausdruecklich mehr zu einer bestimmten Meldung will - "
     "das dauert einige Sekunden."),
    {
        "type": "object",
        "properties": {
            "nummer": {
                "type": "integer",
                "description": ("Die Nummer der Meldung aus dem "
                                "Werkzeug nachrichten."),
            },
            "thema": {
                "type": "string",
                "description": ("Dasselbe Thema wie beim Ruf von "
                                "nachrichten, sonst stimmen die "
                                "Nummern nicht."),
            },
        },
        "required": ["nummer"],
    },
    _artikel)


if __name__ == "__main__":
    import json
    print("Angemeldete Werkzeuge:")
    for w in liste():
        print("  -", w["name"])
    print()
    print("jetzt:")
    print(json.dumps(ausfuehren("jetzt", {})["daten"],
                     ensure_ascii=False, indent=2))
    print()
    print("wetter, 3 Tage:")
    ergebnis = ausfuehren("wetter", {"anzahl_tage": 3})
    print(json.dumps(ergebnis["daten"], ensure_ascii=False, indent=2))
    print("Anzeigewunsch:", ergebnis["anzeige"][0],
          ergebnis["anzeige"][1], len(ergebnis["anzeige"][2]), "Tage")
