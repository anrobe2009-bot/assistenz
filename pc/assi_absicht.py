"""Assistenz - herausfinden, was gemeint war.

WARUM ES DAS GIBT

An einem einzigen Tag scheiterten fuenf Befehle, weil ein Muster
nicht griff:

  Timer drei Minuten     kam als Mach mir ein Dreimal von zehn
  Welche Timer laufen    kam als Ich teile mal laufen
  Erinnere mich          kam als Er renne mich
  Erika anrufen      Verb am Satzende statt am Anfang
  Wetter fuenf Tage      Wetter fiel bei der Erkennung aus

Vier davon lagen an der Spracherkennung, einer an der Wortstellung.
Jedes Mal wurde das Muster erweitert. Nach dem fuenften Mal war klar,
dass sich das nicht gewinnen laesst: Man kann nicht vorhersehen, was
morgen aus Timer wird.

des Benutzers Einwand traf den Kern - wir sitzen auf Sprachmodellen und
raten trotzdem an Zeichenketten herum.

WIE ES LAEUFT

Die Muster bleiben. Sie sind sofort und kosten nichts, und in neun
von zehn Faellen greifen sie.

Greift keins, geht der Satz nicht mehr direkt ins Gespraech, sondern
zuerst hier durch: Ein kleiner Aufruf, der nur die Absicht
zurueckgibt, nicht die Antwort. Kommt etwas Verwertbares heraus,
handelt das Programm danach. Sonst bleibt es beim Gespraech, wie
bisher.

Das kostet rund eine Sekunde - und zwar nur in den Faellen, die
heute vollstaendig scheitern.

WAS ZURUECKKOMMT

Ein kleines JSON-Objekt, etwa:

    {"absicht": "anrufen", "ziel": "Erika"}
    {"absicht": "timer", "dauer": "drei minuten"}
    {"absicht": "wetter", "zeitraum": "woche"}
    {"absicht": "gespraech"}

Der Satz wird dabei auch berichtigt: Aus Erikka anrufen wird das
Ziel Erika, aus Ich teile mal laufen die Absicht timer_frage.

WAS DAS MODELL NICHT DARF

Antworten. Es soll ausschliesslich einordnen. Ein Modell, das
nebenbei Auskunft gibt, wuerde genau die falschen Zusagen machen,
die der Systemtext im Gespraech verbietet.
"""

import json
import urllib.request

from PySide6.QtCore import QThread, Signal

from assi_ohr import log
from assi_kopf import GEMINI_URL, _wert_aus_env

# Nur einordnen, nicht antworten. Die Beispiele sind echte Faelle aus
# dem Log - verstuemmelte Erkennung eingeschlossen.
ANWEISUNG = """Du ordnest einen gesprochenen Satz einer Absicht zu.
Du antwortest NICHT auf den Satz. Du gibst ausschliesslich ein
JSON-Objekt zurueck, ohne Erklaerung, ohne Markdown.

Moegliche Absichten:
  anrufen        jemanden anrufen. Feld ziel: Name oder Nummer.
  timer          einen Timer stellen. Feld dauer: die Zeitangabe.
  timer_frage    wissen wollen welche Timer laufen.
  timer_weg      einen Timer abbrechen. Feld nummer, falls genannt.
  wecker         einen Wecker stellen. Feld zeit.
  erinnerung     an etwas erinnert werden. Felder zeit und inhalt.
  wetter         Wetterfrage. Feld zeitraum: heute, morgen, woche.
  nachrichten    Nachrichten oder Briefing.
  uhrzeit        nach Uhrzeit oder Datum fragen.
  programm       ein Programm oeffnen oder schliessen. Feld name.
  gespraech      alles andere: Wissensfragen, Plaudern, Unklares.

Der Satz kommt aus einer Spracherkennung und kann verstuemmelt sein.
Rate den wahrscheinlichsten Sinn. Beispiele aus der Praxis:

  Mach mir ein Dreimal von zehn Sekunden
  -> {"absicht": "timer", "dauer": "zehn sekunden"}

  Ich teile mal laufen
  -> {"absicht": "timer_frage"}

  Er renne mich in zwei Minuten an den Test
  -> {"absicht": "erinnerung", "zeit": "in zwei minuten",
      "inhalt": "den Test"}

  Erikka anrufen
  -> {"absicht": "anrufen", "ziel": "Erika"}

  Das wird der naechsten fuenf Tage
  -> {"absicht": "wetter", "zeitraum": "fuenf tage"}

  Wer ist das Staatsoberhaupt von Bolivien
  -> {"absicht": "gespraech"}

Bist du unsicher, nimm gespraech. Eine falsche Zuordnung ist
schlimmer als keine: Wer nach dem Wetter fragt und einen Timer
gestellt bekommt, versteht die Welt nicht mehr."""


# Fachbereich-Erkennung (Jarvis-Erweiterung, Stufe eins): dasselbe
# Prinzip wie oben bei der Absicht - Muster zuerst, weil sie sofort
# da sind und nichts kosten. Anders als bei der Absicht gibt es
# hier keinen Fehlerfall: Kein Treffer heisst allgemein, und mit
# allgemein kommt der Gespraechsfuehrer weiterhin durch, nur ohne
# die Werkzeuge eines bestimmten Fachbereichs. Deshalb bleibt diese
# Erkennung ganz ohne Modell und ohne Netz - sie darf den Auftrag
# an den Gespraechsfuehrer um keine spuerbare Zeit verzoegern.
FACHBEREICH_MUSTER = {
    "mail": ("mail", "email", "e-mail", "postfach", "posteingang"),
    "termine": ("termin", "kalender", "verabredung"),
    "dateien": ("datei", "dateien", "dokument", "notiz", "pdf",
                "ablage", "ablegen"),
    # PATCH-MARKE: nummer-fachbereich-30-september
    # "nummer" fehlte hier. Wie ist die Nummer von X traf keines
    # der anderen Muster, galt als allgemein und bekam damit nicht
    # das Werkzeug telefonbuch_suchen - das Telefonbuch blieb dem
    # Modell verschlossen, obwohl die Daten da waren.
    "telefon": ("anruf", "ruf ", "waehl", "wähl", "telefonbuch",
                "kontakt", "handy", "festnetz", "nummer"),
}


def fachbereich_erkennen(satz):
    """Der Fachbereich einer Anfrage - mail, termine, dateien,
    telefon oder allgemein. Rein ueber Muster, ohne Modell."""
    klein = (satz or "").lower()
    for bereich, woerter in FACHBEREICH_MUSTER.items():
        if any(wort in klein for wort in woerter):
            return bereich
    return "allgemein"


def _text_aus(ergebnis):
    """Das letzte Textstueck aus der Antwort.

    Gemini liefert bei aktiver Suche manchmal zwei Stuecke: einen
    Entwurf und die fertige Antwort. Es zaehlt nur das letzte."""
    try:
        teile = ergebnis["candidates"][0]["content"]["parts"]
    except Exception:
        return ""
    texte = [t.get("text", "") for t in teile if t.get("text")]
    return texte[-1] if texte else ""


def _json_aus(text):
    """Holt das JSON-Objekt aus der Antwort.

    Auch wenn ein Modell entgegen der Anweisung Codezaeune oder einen
    Satz davor setzt - lieber robust lesen als an einem Backtick
    scheitern."""
    text = (text or "").strip()
    if not text:
        return None
    anfang = text.find("{")
    ende = text.rfind("}")
    if anfang < 0 or ende <= anfang:
        return None
    try:
        return json.loads(text[anfang:ende + 1])
    except Exception:
        return None


def einordnen(satz, zeitgrenze=8):
    """Die Absicht hinter einem Satz. Liefert ein Dictionary oder None.

    Laeuft ortsfremd ueber Gemini und braucht rund eine Sekunde.
    Deshalb nur aufrufen, wenn kein Muster gegriffen hat."""
    schluessel = _wert_aus_env("GEMINI_API_KEY")
    if not schluessel or not (satz or "").strip():
        return None

    daten = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": satz}]}],
        "systemInstruction": {"parts": [{"text": ANWEISUNG}]},
        "generationConfig": {
            "maxOutputTokens": 200,
            # Niedrig: Hier soll nichts erfunden werden, hier soll
            # eingeordnet werden.
            "temperature": 0.1,
            "thinkingConfig": {"thinkingBudget": 0},
            "responseMimeType": "application/json",
        },
    }).encode("utf-8")

    anfrage = urllib.request.Request(
        GEMINI_URL, data=daten,
        headers={"Content-Type": "application/json",
                 "x-goog-api-key": schluessel},
        method="POST")

    try:
        with urllib.request.urlopen(anfrage, timeout=zeitgrenze) as roh:
            ergebnis = json.loads(roh.read().decode("utf-8", "replace"))
    except Exception as e:
        log("Absicht: %s" % e, "warning")
        return None

    gefunden = _json_aus(_text_aus(ergebnis))
    if not gefunden or "absicht" not in gefunden:
        return None
    log("Absicht erkannt: %s" % gefunden)
    return gefunden


def satz_bauen(absicht):
    """Formt aus der erkannten Absicht einen Satz fuer die Module.

    Die Module verstehen deutsche Saetze - sie wurden dafuer gebaut
    und bleiben so auch ohne Sprachmodell brauchbar. Statt ueberall
    eine zweite Schnittstelle einzuziehen, wird hier ein sauberer
    Satz erzeugt und durch dieselbe Verteilung geschickt.

    Liefert None, wenn sich daraus nichts bauen laesst."""
    if not absicht:
        return None
    art = absicht.get("absicht")

    if art == "anrufen":
        ziel = (absicht.get("ziel") or "").strip()
        return "ruf %s an" % ziel if ziel else None

    if art == "timer":
        dauer = (absicht.get("dauer") or "").strip()
        return "timer %s" % dauer if dauer else None

    if art == "timer_frage":
        return "welche timer laufen"

    if art == "timer_weg":
        nummer = (absicht.get("nummer") or "").strip()
        if nummer:
            return "timer %s abbrechen" % nummer
        return "timer abbrechen"

    if art == "wecker":
        zeit = (absicht.get("zeit") or "").strip()
        return "wecker %s" % zeit if zeit else None

    if art == "erinnerung":
        zeit = (absicht.get("zeit") or "").strip()
        inhalt = (absicht.get("inhalt") or "").strip()
        if zeit and inhalt:
            return "erinnere mich %s an %s" % (zeit, inhalt)
        return None

    if art == "wetter":
        zeitraum = (absicht.get("zeitraum") or "").strip()
        return "wie wird das wetter %s" % zeitraum if zeitraum \
            else "wie wird das wetter"

    if art == "nachrichten":
        return "was gibt es neues"

    if art == "uhrzeit":
        return "wie spaet ist es"

    if art == "programm":
        name = (absicht.get("name") or "").strip()
        return "oeffne %s" % name if name else None

    return None


class Einordner(QThread):
    """Ordnet einen Satz im Hintergrund ein.

    Eigener Faden, weil der Aufruf rund eine Sekunde braucht und das
    Fenster solange nicht stehen darf."""

    fertig = Signal(str, str)   # urspruenglicher Satz, gebauter Satz
    nichts = Signal(str)        # nichts erkannt, weiter als Gespraech

    def __init__(self, satz, parent=None):
        super().__init__(parent)
        self.satz = satz

    def run(self):
        absicht = einordnen(self.satz)
        gebaut = satz_bauen(absicht)
        if gebaut:
            self.fertig.emit(self.satz, gebaut)
        else:
            self.nichts.emit(self.satz)
