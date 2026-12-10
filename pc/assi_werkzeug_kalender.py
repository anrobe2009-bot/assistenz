"""Assistenz - die Kalenderwerkzeuge des Gespraechsfuehrers.

DREI WERKZEUGE

    termine_nachsehen   was ansteht
    termin_eintragen    einen neuen anlegen
    termin_absagen      einen wieder entfernen

DAS DATUM RECHNET DAS PROGRAMM, NICHT DAS MODELL

Ein Sprachmodell weiss nicht, welcher Tag heute ist, und rechnet
sich naechsten Dienstag gern falsch aus. Es gibt deshalb keinen
Datumsstring mit, sondern eine Anzahl Tage ab heute - und die
Uhrzeit getrennt davon. Aus beidem baut das Programm den
Zeitpunkt.

Dasselbe Muster wie beim Wetter: Dort las das Modell die Zahl
als Tagesnummer statt als Anzahl, bis die Beschreibung die
Zaehlweise ausdruecklich nannte.

OHNE UHRZEIT HEISST GANZTAEGIG

Nicht Mitternacht. Wer das verwechselt, traegt die
Zahnarztsitzung um null Uhr ein.

ABSAGEN GESCHIEHT NIE AUF VERDACHT

Das Werkzeug loescht nur, was es eindeutig findet. Passen
mehrere Termine auf die Beschreibung, kommt die Liste zurueck
und das Modell muss fragen. Ein geloeschter Termin laesst sich
nicht zurueckholen, und der Benutzer kann nicht nachsehen, welcher
verschwunden ist.
"""

import datetime

import assi_kalender as KALENDER

from assi_werkzeuge import anmelden


def _zeitpunkt(in_tagen, stunde, minute):
    """Aus Anzahl Tage und Uhrzeit einen Zeitpunkt bauen."""
    tag = datetime.date.today() + datetime.timedelta(
        days=max(0, int(in_tagen or 0)))
    if stunde is None:
        return datetime.datetime.combine(tag, datetime.time.min), True
    return datetime.datetime.combine(
        tag, datetime.time(hour=max(0, min(23, int(stunde))),
                           minute=max(0, min(59, int(minute or 0))))), False


# --------------------------------------------------- Nachsehen

def _fehler_daten(fehler):
    """Der Fehler fuer das Gespraech. Eine abgelaufene Anmeldung kommt
    mit dem Satz, der gesagt werden soll: nie Stille."""
    daten = {"fehler": fehler}
    if KALENDER.ist_abgelaufen(fehler):
        daten["sage"] = KALENDER.ABGELAUFEN_SATZ
    return daten


def _nachsehen(eingabe):
    anzahl = eingabe.get("anzahl_tage")
    try:
        anzahl = max(1, min(60, int(anzahl)))
    except Exception:
        anzahl = 1
    ab = eingabe.get("ab_in_tagen")
    try:
        ab = max(0, int(ab or 0))
    except Exception:
        ab = 0

    von = datetime.date.today() + datetime.timedelta(days=ab)
    liste, fehler = KALENDER.termine(von=von, tage=anzahl)
    if fehler:
        return {"daten": _fehler_daten(fehler), "anzeige": None}
    hinweise = KALENDER.hinweise_holen()

    termine = []
    for eintrag in liste:
        beginn = eintrag.get("beginn")
        termine.append({
            "titel": eintrag.get("titel"),
            "ort": eintrag.get("ort"),
            "tag": beginn.date().isoformat() if beginn else "",
            "wochentag": (KALENDER.WOCHENTAGE[beginn.weekday()]
                          if beginn else ""),
            "uhrzeit": ("" if eintrag.get("ganztag") or not beginn
                        else beginn.strftime("%H:%M")),
            "ganztag": bool(eintrag.get("ganztag")),
        })

    return {
        "daten": {
            "heute": datetime.date.today().isoformat(),
            "zeitraum_ab": von.isoformat(),
            "anzahl_tage": anzahl,
            "anzahl_termine": len(termine),
            "termine": termine,
            "hinweis": ("Eine leere Liste heisst, dass nichts "
                        "ansteht. Sage das schlicht, statt "
                        "nachzufragen."),
            **({"kalender_hinweis": " ".join(hinweise),
                "sage_zusaetzlich": " ".join(hinweise)}
               if hinweise else {}),
        },
        "anzeige": None,
    }


anmelden(
    "termine_nachsehen",
    ("Sieht im Kalender nach, was ansteht. Fuer heute, morgen, "
     "eine Woche oder einen beliebigen Zeitraum."),
    {
        "type": "object",
        "properties": {
            "anzahl_tage": {
                "type": "integer",
                "description": (
                    "Wie viele Tage der Zeitraum umfasst. 1 bedeutet "
                    "einen einzigen Tag, 2 zwei Tage, 7 eine Woche, "
                    "31 einen Monat. Ein Ruf deckt immer den ganzen "
                    "Zeitraum ab - rufe das Werkzeug niemals mehrmals "
                    "fuer einzelne Tage."),
            },
            "ab_in_tagen": {
                "type": "integer",
                "description": (
                    "Ab welchem Tag gezaehlt wird, von heute aus. 0 "
                    "bedeutet ab heute, 1 ab morgen, 2 ab "
                    "uebermorgen, 7 ab heute in einer Woche. "
                    "Weglassen bedeutet ab heute."),
            },
        },
        "required": ["anzahl_tage"],
    },
    _nachsehen)


# --------------------------------------------------- Eintragen

def _eintragen(eingabe):
    titel = (eingabe.get("titel") or "").strip()
    if not titel:
        return {"daten": {"fehler": "Ohne Titel geht es nicht."},
                "anzeige": None}

    stunde = eingabe.get("stunde")
    try:
        stunde = None if stunde is None else int(stunde)
    except Exception:
        stunde = None

    beginn, ganztag = _zeitpunkt(eingabe.get("in_tagen"),
                                 stunde, eingabe.get("minute"))

    dauer = eingabe.get("dauer_minuten")
    try:
        dauer = max(5, min(1440, int(dauer)))
    except Exception:
        dauer = 60

    wunsch = eingabe.get("kalender")
    geklappt, meldung = KALENDER.eintragen(
        titel, beginn, dauer,
        (eingabe.get("ort") or "").strip(), ganztag,
        wunsch if wunsch in (KALENDER.FAMILIE, KALENDER.WEBSEITE)
        else None)

    return {
        "daten": {
            "geklappt": bool(geklappt),
            "meldung": meldung,
            "hinweis": ("Sage die Meldung sinngemaess weiter, "
                        "damit der Benutzer hoert, was im Kalender "
                        "steht. Der Kalender ist mit seiner Frau "
                        "geteilt."),
        },
        "anzeige": None,
    }


anmelden(
    "termin_eintragen",
    ("Traegt einen Termin in den Kalender ein. Der Kalender ist "
     "mit einer weiteren Person geteilt - sie sieht den Termin auch."),
    {
        "type": "object",
        "properties": {
            "titel": {
                "type": "string",
                "description": ("Worum es geht, kurz. Zum Beispiel "
                                "Zahnarzt oder Werkstatt."),
            },
            "in_tagen": {
                "type": "integer",
                "description": (
                    "An welchem Tag, von heute aus gezaehlt. 0 "
                    "bedeutet heute, 1 morgen, 2 uebermorgen, 7 "
                    "heute in einer Woche. Rechne Wochentage selbst "
                    "in diese Anzahl um."),
            },
            "stunde": {
                "type": "integer",
                "description": (
                    "Die volle Stunde im Vierundzwanzig-Stunden-"
                    "Format, also 15 fuer drei Uhr nachmittags. "
                    "Weglassen, wenn keine Uhrzeit genannt wurde - "
                    "dann wird der Termin ganztaegig. Trage niemals "
                    "0 ein, wenn keine Uhrzeit genannt wurde."),
            },
            "minute": {
                "type": "integer",
                "description": ("Die Minute. Weglassen bedeutet "
                                "null."),
            },
            "dauer_minuten": {
                "type": "integer",
                "description": ("Wie lange der Termin dauert. "
                                "Weglassen bedeutet eine Stunde."),
            },
            "ort": {
                "type": "string",
                "description": ("Wo der Termin stattfindet. "
                                "Weglassen, wenn nichts genannt "
                                "wurde."),
            },
            "kalender": {
                "type": "string",
                "enum": ["familie", "webseite"],
                "description": (
                    "Nur setzen, wenn der Benutzer den Kalender nennt: "
                    "webseite bei im Webseitenkalender oder in den "
                    "Webseitenkalender, familie bei im "
                    "Familienkalender. Sonst weglassen, das Programm "
                    "waehlt selbst (Stammtisch kommt in den "
                    "Webseitenkalender). Den Kalendernamen nie in "
                    "den Titel schreiben."),
            },
        },
        "required": ["titel", "in_tagen"],
    },
    _eintragen)


# ----------------------------------------------------- Absagen

def _absagen(eingabe):
    suche = (eingabe.get("titel") or "").strip().lower()
    anzahl = eingabe.get("anzahl_tage")
    try:
        anzahl = max(1, min(60, int(anzahl or 14)))
    except Exception:
        anzahl = 14

    liste, fehler = KALENDER.termine(tage=anzahl)
    if fehler:
        return {"daten": _fehler_daten(fehler), "anzeige": None}

    treffer = [t for t in liste
               if suche and suche in (t.get("titel") or "").lower()]

    if not treffer:
        return {
            "daten": {"geklappt": False,
                      "meldung": ("Kein Termin mit diesem Namen "
                                  "in den naechsten %d Tagen."
                                  % anzahl)},
            "anzeige": None,
        }

    if len(treffer) > 1:
        # Nie auf Verdacht loeschen. Ein geloeschter Termin ist
        # weg, und der Benutzer kann nicht nachsehen, welcher.
        return {
            "daten": {
                "geklappt": False,
                "mehrdeutig": True,
                "gefunden": [
                    {"titel": t.get("titel"),
                     "tag": (t["beginn"].date().isoformat()
                             if t.get("beginn") else "")}
                    for t in treffer],
                "hinweis": ("Mehrere Termine passen. Frage nach, "
                            "welcher gemeint ist, statt zu raten."),
            },
            "anzeige": None,
        }

    termin = treffer[0]
    geklappt, meldung = KALENDER.loeschen(termin.get("kennung"))
    return {
        "daten": {
            "geklappt": bool(geklappt),
            "meldung": meldung,
            "titel": termin.get("titel"),
        },
        "anzeige": None,
    }


anmelden(
    "termin_absagen",
    ("Entfernt einen Termin aus dem Kalender. Passen mehrere, "
     "wird nichts geloescht - dann muss nachgefragt werden."),
    {
        "type": "object",
        "properties": {
            "titel": {
                "type": "string",
                "description": ("Ein Wort aus dem Titel des "
                                "Termins, etwa Zahnarzt."),
            },
            "anzahl_tage": {
                "type": "integer",
                "description": ("In wie vielen Tagen ab heute "
                                "gesucht wird. Weglassen bedeutet "
                                "vierzehn."),
            },
        },
        "required": ["titel"],
    },
    _absagen)
