"""Assistenz - Notizen fuer andere Projekte.

Block 46. Der Benutzer arbeitet aus dieser Assistenz heraus manchmal
nebenbei an einem anderen Projekt, das CWB fuehrt. Eine Idee, die
ihm dabei einfaellt, soll nicht warten, bis er dort selbst sitzt.

WOHER DIE PROJEKTE KOMMEN

CWB fuehrt die Liste schon, unter zusatzprojekte in seiner
einstellungen.json - Name und Ordner. Diese Datei wird hier nur
gelesen, nie geschrieben: Anlegen und Verwalten von Projekten ist
CWBs Aufgabe, nicht die dieses Werkzeugs.

WAS DAZUKOMMT, WAS NICHT

Jede Notiz haengt an wissen\\ideen.md des Zielprojekts, mit Datum
und Uhrzeit davor. Nie ueberschrieben, immer angehaengt. Keine
andere Datei als diese eine Markdown-Datei unter wissen\\ wird
angefasst - Code zu aendern ist nicht die Aufgabe dieses
Werkzeugs.

UNSCHARF, WEIL SPRACHERKENNUNG UNSCHARF IST

Hausgemacht und Haus gemacht sind fuer ein Ohr dasselbe Wort.
projekt_finden() vergleicht deshalb ohne Leerzeichen und
Grossschreibung, nicht Zeichen fuer Zeichen.
"""

import datetime
import json
import os
import re

import assi_plattform as PLATTFORM
import assi_werkzeuge as WERKZEUGE

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


CWB_EINSTELLUNGEN = os.path.join(PLATTFORM.cwb_ordner(),
                                 "einstellungen.json")

# Die Assistenz kennt wenigstens sich selbst, auch wenn CWBs Datei
# fehlt oder sich selbst nicht auffuehrt.
EIGENER_ORDNER = os.path.dirname(os.path.abspath(__file__))
EIGENER_NAME = "assistenz"


def _normalisiert(text):
    return re.sub(r"[^a-z0-9äöüß]", "", (text or "").lower())


def _zusatzprojekte():
    """Name und Ordner jedes Projekts, aus CWBs einstellungen.json.
    Kommt die Datei nicht oder ist sie kaputt, gibt es wenigstens
    die Assistenz selbst - eine Notiz soll nie ins Leere gehen."""
    eigene = {"name": EIGENER_NAME, "pfad": EIGENER_ORDNER}
    try:
        with open(CWB_EINSTELLUNGEN, "r", encoding="utf-8") as f:
            daten = json.load(f)
        liste = daten.get("zusatzprojekte") or []
        ergebnis = [{"name": e.get("name"), "pfad": e.get("pfad")}
                    for e in liste if e.get("name") and e.get("pfad")]
        if not any(_normalisiert(e["name"]) == _normalisiert(EIGENER_NAME)
                   for e in ergebnis):
            ergebnis.append(eigene)
        return ergebnis
    except Exception as e:
        log("Zusatzprojekte lesen: %s" % e, "warning")
        return [eigene]


def projekt_finden(genannt):
    """Das Projekt, das am ehesten gemeint ist - erst der genaue
    Treffer ohne Leerzeichen und Grossschreibung, dann ein
    Teilstring in beide Richtungen. None, wenn nichts passt."""
    gesucht = _normalisiert(genannt)
    if not gesucht:
        return None
    projekte = _zusatzprojekte()
    for eintrag in projekte:
        if _normalisiert(eintrag["name"]) == gesucht:
            return eintrag
    for eintrag in projekte:
        norm = _normalisiert(eintrag["name"])
        if norm and (gesucht in norm or norm in gesucht):
            return eintrag
    return None


def _ideen_datei(projekt_ordner):
    wissen = os.path.join(projekt_ordner, "wissen")
    os.makedirs(wissen, exist_ok=True)
    return os.path.join(wissen, "ideen.md")


def _unbekannt_fehler(genannt):
    bekannt = ", ".join(e["name"] for e in _zusatzprojekte())
    return ("Das Projekt %s kenne ich nicht. Bekannt sind: %s. Frag "
           "nach, welches Projekt gemeint ist - sagt der Benutzer, es "
           "soll trotzdem irgendwo stehen, leg es unter der "
           "Assistenz selbst ab." % (genannt, bekannt))


# ------------------------------------------------ Werkzeug: ablegen

def _notiz(eingabe):
    genannt = (eingabe.get("projekt") or "").strip()
    text = (eingabe.get("text") or "").strip()

    if not text:
        return {"daten": {"fehler": "Es war kein Text dabei."},
                "anzeige": None}
    if not genannt:
        return {"daten": {"fehler": "Es war kein Projekt dabei."},
                "anzeige": None}

    projekt = projekt_finden(genannt)
    if projekt is None:
        return {"daten": {"fehler": _unbekannt_fehler(genannt)},
                "anzeige": None}

    try:
        pfad = _ideen_datei(projekt["pfad"])
        neu = not os.path.exists(pfad)
        jetzt = datetime.datetime.now()
        zeile = "- %s: %s\n" % (jetzt.strftime("%Y-%m-%d %H:%M"), text)
        with open(pfad, "a", encoding="utf-8") as f:
            if neu:
                f.write("# Ideen\n\n")
            f.write(zeile)
    except Exception as e:
        log("Notiz fuer %s: %s" % (projekt["name"], e), "error")
        return {"daten": {"fehler": "Konnte nicht schreiben: %s" % e},
                "anzeige": None}

    log("Notiz fuer %s abgelegt: %s" % (projekt["name"], pfad))
    return {"daten": {"gespeichert": True,
                      "projekt": projekt["name"],
                      "hinweis": ("Bestätige nur kurz, etwa Notiert "
                                  "für %s. Den Text nicht vorlesen."
                                  % projekt["name"].upper())},
            "anzeige": None}


WERKZEUGE.anmelden(
    "notiz_projekt_ablegen",
    ("Speichert eine Notiz oder Idee für ein anderes Projekt, das "
     "der Benutzer bei CWB führt - ausgelöst durch Sätze wie Notiz für "
     "Hausgemacht Doppelpunkt ..., Idee für ... oder merk dir für "
     "das Projekt .... projekt ist der genannte Projektname, auch "
     "ungenau oder mit Leerzeichen wie Haus gemacht statt "
     "Hausgemacht. text ist der Inhalt wörtlich, ohne ihn "
     "umzuformulieren oder zu kürzen. Bestätige nur kurz mit dem "
     "Projektnamen, lies den Text nie vor."),
    {
        "type": "object",
        "properties": {
            "projekt": {
                "type": "string",
                "description": "Der genannte Projektname.",
            },
            "text": {
                "type": "string",
                "description": "Der Inhalt der Notiz, wörtlich.",
            },
        },
        "required": ["projekt", "text"],
    },
    _notiz)


# ------------------------------------------------ Werkzeug: lesen

def _notizen_lesen(eingabe):
    genannt = (eingabe.get("projekt") or "").strip()
    if not genannt:
        return {"daten": {"fehler": "Es war kein Projekt dabei."},
                "anzeige": None}
    try:
        anzahl = max(1, min(int(eingabe.get("anzahl") or 5), 20))
    except Exception:
        anzahl = 5

    projekt = projekt_finden(genannt)
    if projekt is None:
        return {"daten": {"fehler": _unbekannt_fehler(genannt)},
                "anzeige": None}

    pfad = _ideen_datei(projekt["pfad"])
    if not os.path.exists(pfad):
        return {"daten": {"projekt": projekt["name"], "eintraege": [],
                          "hinweis": ("Für %s liegt noch keine Notiz "
                                      "vor." % projekt["name"])},
                "anzeige": None}

    try:
        with open(pfad, "r", encoding="utf-8") as f:
            zeilen = [z.strip() for z in f if z.strip().startswith("-")]
    except Exception as e:
        return {"daten": {"fehler": "Konnte nicht lesen: %s" % e},
                "anzeige": None}

    letzte = zeilen[-anzahl:]
    return {"daten": {"projekt": projekt["name"],
                      "anzahl": len(letzte),
                      "eintraege": letzte,
                      "hinweis": ("Trage sie der Reihe nach vor, "
                                  "die neueste zuletzt.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "notizen_projekt_lesen",
    ("Liest die letzten Notizen zu einem Projekt vor - ausgelöst "
     "durch Sätze wie Lies meine Notizen für Hausgemacht."),
    {
        "type": "object",
        "properties": {
            "projekt": {
                "type": "string",
                "description": "Der genannte Projektname.",
            },
            "anzahl": {
                "type": "integer",
                "description": ("Wie viele der letzten Einträge, "
                                "Vorgabe fünf."),
            },
        },
        "required": ["projekt"],
    },
    _notizen_lesen)


if __name__ == "__main__":
    print("Bekannte Projekte:")
    for e in _zusatzprojekte():
        print(" -", e["name"], "->", e["pfad"])
