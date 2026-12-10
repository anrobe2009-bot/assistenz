"""Assistenz - Dateien ablegen.

Am 10. August bat der Benutzer darum, eine Liste von
Schmerztherapeuten in der Naehe zusammenzustellen und als PDF
abzulegen. Die Antwort war, das gehe nicht. Sie stimmte: Der
Gespraechsfuehrer hatte kein Werkzeug dafuer.

Jetzt hat er eines. Er kann Text als Datei ablegen, als PDF
setzen und sagen, was im Ablageordner liegt.

EIN FESTER ORDNER

Alles landet unter Dokumente, im Ordner mit dem Namen des
Assistenten. Kein Auswahlfenster, keine Pfadangabe per Sprache.
Wer den Bildschirm nicht sieht, soll nicht raten muessen, wo
etwas hingekommen ist - es liegt immer am selben Platz.

Der Ordner laesst sich in einstellungen.json unter ablage
aendern.

DER NAME

Aus dem Titel gebildet, mit Datum davor: 2026-08-10
Schmerztherapeuten.pdf. Dadurch stehen die Dateien nach Datum
sortiert, und der Titel bleibt vorlesbar. Gibt es den Namen
schon, wird durchnummeriert statt ueberschrieben - was weg ist,
ist weg, und nachsehen kann der Benutzer es nicht.

WAS ES NICHT TUT

Loeschen. Ein Werkzeug, das auf Zuruf Dateien entfernt, ist ein
Werkzeug zu viel: Ein missverstandener Satz kostet dann Arbeit,
die niemand wiederherstellen kann.
"""

import datetime
import os
import re
import subprocess

import assi_werkzeuge as WERKZEUGE
from assi_einstellungen import lade_einstellungen

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


def ablageordner():
    """Wohin geschrieben wird. Wird angelegt, falls noetig."""
    daten = lade_einstellungen() or {}
    eigener = (daten.get("ablage") or "").strip()

    if eigener:
        ordner = eigener
    else:
        name = (daten.get("name") or "Assistent").strip()
        ordner = os.path.join(os.path.expanduser("~"), "Documents",
                              name)

    try:
        os.makedirs(ordner, exist_ok=True)
    except Exception as e:
        log("Ablageordner: %s" % e, "error")
    return ordner


def _dateiname(titel, endung):
    """Ein Dateiname aus dem Titel, mit Datum davor.

    Zeichen, die Windows im Dateinamen nicht mag, fallen weg.
    Umlaute bleiben - sie sind erlaubt und machen den Namen
    vorlesbar."""
    sauber = re.sub(r'[<>:"/\\|?*]', "", titel or "").strip()
    sauber = re.sub(r"\s+", " ", sauber)[:60] or "Notiz"
    heute = datetime.date.today().isoformat()
    return "%s %s.%s" % (heute, sauber, endung)


def _freier_pfad(ordner, name):
    """Ein Pfad, der noch nicht belegt ist.

    Statt zu ueberschreiben wird durchnummeriert. Eine Datei,
    die stillschweigend verschwindet, waere fuer den Benutzer nicht
    bemerkbar."""
    pfad = os.path.join(ordner, name)
    if not os.path.exists(pfad):
        return pfad

    stamm, endung = os.path.splitext(name)
    for zahl in range(2, 100):
        pfad = os.path.join(ordner, "%s (%d)%s" % (stamm, zahl,
                                                   endung))
        if not os.path.exists(pfad):
            return pfad
    return os.path.join(ordner, "%s (neu)%s" % (stamm, endung))


# ------------------------------------------------ Textdatei

def _notiz(eingabe):
    titel = (eingabe.get("titel") or "").strip()
    inhalt = eingabe.get("inhalt") or ""

    if not inhalt.strip():
        return {"daten": {"fehler": "Es war kein Inhalt dabei."},
                "anzeige": None}

    ordner = ablageordner()
    pfad = _freier_pfad(ordner, _dateiname(titel, "txt"))

    try:
        with open(pfad, "w", encoding="utf-8") as f:
            if titel:
                f.write(titel + "\n")
                f.write("=" * len(titel) + "\n\n")
            f.write(inhalt)
    except Exception as e:
        log("Notiz schreiben: %s" % e, "error")
        return {"daten": {"fehler": "Konnte nicht schreiben: %s" % e},
                "anzeige": None}

    log("Abgelegt: %s" % pfad)
    return {"daten": {"gespeichert": True,
                      "datei": os.path.basename(pfad),
                      "ordner": ordner,
                      "hinweis": ("Sag den Dateinamen, damit der Benutzer "
                                  "ihn wiederfindet. Den ganzen Pfad "
                                  "vorzulesen wäre zu lang.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "notiz_ablegen",
    ("Legt Text als Datei ab. Für alles, was der Benutzer behalten "
     "will: Listen, Notizen, Zusammenfassungen. Willst du eine "
     "ansehnliche Fassung zum Ausdrucken oder Weitergeben, nimm "
     "stattdessen pdf_ablegen."),
    {
        "type": "object",
        "properties": {
            "titel": {
                "type": "string",
                "description": ("Kurze Überschrift, wird Teil des "
                                "Dateinamens."),
            },
            "inhalt": {
                "type": "string",
                "description": ("Der ganze Text. Zeilenumbrüche "
                                "sind erlaubt."),
            },
        },
        "required": ["titel", "inhalt"],
    },
    _notiz)


# ------------------------------------------------------ PDF

def _pdf(eingabe):
    titel = (eingabe.get("titel") or "").strip()
    inhalt = eingabe.get("inhalt") or ""

    if not inhalt.strip():
        return {"daten": {"fehler": "Es war kein Inhalt dabei."},
                "anzeige": None}

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import (getSampleStyleSheet,
                                          ParagraphStyle)
        from reportlab.lib.units import mm
        from reportlab.platypus import (SimpleDocTemplate, Paragraph,
                                        Spacer)
    except Exception as e:
        log("reportlab fehlt: %s" % e, "error")
        return {"daten": {"fehler": "Für PDF fehlt mir eine "
                                    "Bibliothek."},
                "anzeige": None}

    ordner = ablageordner()
    pfad = _freier_pfad(ordner, _dateiname(titel, "pdf"))

    try:
        stile = getSampleStyleSheet()
        # Grosse Schrift und viel Zeilenabstand: Auch ein PDF,
        # das der Benutzer selbst nicht liest, wird oft von jemandem
        # gelesen, dem grosse Schrift entgegenkommt - und
        # gedruckt schadet sie nie.
        kopf = ParagraphStyle("Kopf", parent=stile["Title"],
                              fontSize=20, leading=26,
                              spaceAfter=10 * mm)
        fliess = ParagraphStyle("Fliess", parent=stile["Normal"],
                                fontSize=12, leading=18,
                                spaceAfter=4 * mm)

        stuecke = []
        if titel:
            stuecke.append(Paragraph(_xml_sicher(titel), kopf))

        for absatz in inhalt.split("\n"):
            absatz = absatz.strip()
            if absatz:
                stuecke.append(Paragraph(_xml_sicher(absatz), fliess))
            else:
                stuecke.append(Spacer(1, 4 * mm))

        SimpleDocTemplate(pfad, pagesize=A4,
                          leftMargin=22 * mm, rightMargin=22 * mm,
                          topMargin=22 * mm, bottomMargin=22 * mm,
                          title=titel or "Notiz").build(stuecke)
    except Exception as e:
        log("PDF schreiben: %s" % e, "error")
        return {"daten": {"fehler": "Konnte kein PDF machen: %s" % e},
                "anzeige": None}

    log("PDF abgelegt: %s" % pfad)
    return {"daten": {"gespeichert": True,
                      "datei": os.path.basename(pfad),
                      "ordner": ordner,
                      "hinweis": ("Sag den Dateinamen. Den ganzen "
                                  "Pfad vorzulesen wäre zu lang.")},
            "anzeige": None}


def _xml_sicher(text):
    """Zeichen entschaerfen, die reportlab als Auszeichnung liest."""
    return (str(text).replace("&", "&amp;")
                     .replace("<", "&lt;")
                     .replace(">", "&gt;"))


WERKZEUGE.anmelden(
    "pdf_ablegen",
    ("Legt Text als PDF ab, mit Überschrift und großer Schrift. "
     "Für alles, was ausgedruckt, weitergegeben oder aufbewahrt "
     "werden soll - Listen von Adressen, Zusammenstellungen, "
     "Schreiben."),
    {
        "type": "object",
        "properties": {
            "titel": {
                "type": "string",
                "description": ("Überschrift des Dokuments, wird "
                                "auch Teil des Dateinamens."),
            },
            "inhalt": {
                "type": "string",
                "description": ("Der ganze Text. Jede Zeile wird ein "
                                "Absatz, eine Leerzeile ergibt einen "
                                "Abstand. Keine Sonderzeichen zur "
                                "Gliederung, keine Sternchen - "
                                "schreib in ganzen Sätzen oder in "
                                "Zeilen."),
            },
        },
        "required": ["titel", "inhalt"],
    },
    _pdf)


# --------------------------------------------------- Ablage

def _ablage(eingabe):
    ordner = ablageordner()
    oeffnen = bool(eingabe.get("oeffnen"))

    try:
        eintraege = []
        for name in sorted(os.listdir(ordner), reverse=True):
            pfad = os.path.join(ordner, name)
            if os.path.isfile(pfad):
                eintraege.append(
                    {"datei": name,
                     "groesse_kb": round(os.path.getsize(pfad) / 1024,
                                         1)})
    except Exception as e:
        return {"daten": {"fehler": "Ordner nicht lesbar: %s" % e},
                "anzeige": None}

    if oeffnen:
        try:
            subprocess.Popen(["explorer", ordner])
        except Exception as e:
            log("Ordner oeffnen: %s" % e, "warning")

    return {"daten": {"ordner": ordner,
                      "anzahl": len(eintraege),
                      "dateien": eintraege[:25],
                      "geoeffnet": oeffnen,
                      "hinweis": ("Trage die Namen vor, nicht die "
                                  "Größen. Bei mehr als zehn nenne "
                                  "die Anzahl und die neuesten "
                                  "drei.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "ablage",
    ("Sagt, was im Ablageordner liegt, und öffnet ihn auf Wunsch "
     "im Explorer."),
    {
        "type": "object",
        "properties": {
            "oeffnen": {
                "type": "boolean",
                "description": ("Auf wahr setzen, wenn der Ordner im "
                                "Explorer aufgehen soll."),
            },
        },
    },
    _ablage)


if __name__ == "__main__":
    import json
    print("Ablageordner:", ablageordner())
    print()
    ergebnis = _pdf({"titel": "Probe",
                     "inhalt": "Erste Zeile.\n\nZweite Zeile mit "
                               "Umlauten: Köln, Straße, Übung."})
    print(json.dumps(ergebnis["daten"], ensure_ascii=False, indent=2))
    print()
    print(json.dumps(_ablage({})["daten"], ensure_ascii=False,
                     indent=2))
