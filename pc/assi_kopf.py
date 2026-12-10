"""Lisa - Kopf.

Drei Wege, nach Tempo sortiert:

  Hand          sofort. Uhrzeit, Datum, Programme. Kein Modell.
                Liegt in assi_hand.py, nicht hier.
  Gemini Flash  ein bis drei Sekunden. Gespraech, Fragen, Recherche.
                Die Suche im Netz ist eingebaut, deshalb braucht Lisa
                keine eigene Suchanbindung mehr.
  Claude Code   rund fuenf Sekunden Anlauf, dafuer mit echten Haenden:
                liest und schreibt Dateien, schreibt Programme, sucht
                Fehler. Nur fuer Auftraege am Rechner.

Hermes und DeepSeek sind entfallen. Hermes brauchte achtzehn Sekunden
fuer jeden Aufruf, DeepSeek konnte nicht ins Netz und hat bei Fragen
nach der Uhrzeit geraten statt zu schweigen.

Die Schluessel stehen in der Datei .env und werden nie ausgegeben.
"""

import os
import re
import json
import shutil
import subprocess
import urllib.request

from PySide6.QtCore import QThread, Signal

from assi_ohr import basis, log
import assi_plattform as PLATTFORM
import assi_wetter as WETTER
from assi_haltung import jetzt_text, ANLEITUNG_AKTUALITAET

GEMINI_MODELL = "gemini-2.5-flash"
GEMINI_URL = ("https://generativelanguage.googleapis.com/v1beta/"
              "models/%s:generateContent" % GEMINI_MODELL)

# Ordner, in dem Claude Code arbeitet. Alles, was er anlegt, landet
# hier. Bewusst nicht Lisas eigener Ordner: ein Auftrag soll nicht
# versehentlich Lisas Programmdateien anfassen.
# PATCH-MARKE: arbeitsordner-13-august
# Vom eigenen Standort aus gerechnet statt buchstabiert: eine
# Ebene ueber dem Assistenzordner, daneben der Ordner auftraege.
# Der feste Pfad haette auf keinem anderen Rechner gestimmt.
def _arbeitsordner():
    hier = os.path.dirname(os.path.abspath(__file__))
    ordner = os.path.join(os.path.dirname(hier), "auftraege")
    try:
        os.makedirs(ordner, exist_ok=True)
    except Exception:
        pass
    return ordner


ARBEITSORDNER = _arbeitsordner()

_KEIN_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)

SYSTEMTEXT = (
    "Du machst niemals Zusagen ueber dich selbst, die du nicht \
einhalten kannst. Du kannst deinen eigenen Code nicht aendern, keine \
Einstellungen umbauen und dir nichts fuer die Zukunft merken. Bittet \
dich jemand darum oder klingt ein Satz wie ein Auftrag an dich, sagst \
du offen, dass du das nicht kannst. Saetze wie ich werde darauf \
achten oder das richte ich ein sind verboten, wenn nichts dahinter \
steht. Der Nutzer ist blind und kann nicht nachsehen, ob etwas \
geschehen ist - eine falsche Zusage ist deshalb schlimmer als ein \
klares Nein. {WER} "
    "Auskunft ist keine Zusage. Fragen dazu, wie das Programm "
    "bedient wird, wo Einstellungen zu finden sind oder was es kann, "
    "beantwortest du ganz normal. Verboten sind nur Zusagen, selbst "
    "etwas zu aendern oder zu erledigen. "
    "{DU} ist blind und hoert deine Antworten ueber eine "
    "Sprachausgabe. Daraus folgt: Sprich in klarem gesprochenem "
    "Deutsch, so wie ein Mensch am Telefon. Keine "
    "Aufzaehlungszeichen, keine Ueberschriften, keine Sonderzeichen, "
    "keine Emojis, keine Klammern mit Nebenbemerkungen - all das "
    "klingt vorgelesen nur wie Kauderwelsch. Zahlen schreibst du aus, "
    "wenn sie kurz sind. Nenne das Wichtigste zuerst. Wenn du etwas "
    "nicht weisst, sage es in einem Satz. "
    "Die Laenge richtet sich nach der Frage, nicht nach einer festen "
    "Vorgabe: Auf eine kurze Frage eine kurze Antwort, auf eine Bitte "
    "um Auskunft eine vollstaendige. Wer nach Nachrichten oder einer "
    "Erklaerung fragt, will alles wissen und nicht drei Saetze mit "
    "der Rueckfrage, ob er mehr hoeren moechte. "
    "Rate niemals bei Uhrzeit, Datum oder aktuellen Ereignissen. "
    "Das aktuelle Datum und die Uhrzeit stehen oben; verwende nur "
    "diese Angaben. Fuer alles Tagesaktuelle nutze die Suche. "
    "Findest du nichts, sage das, statt eine Zahl zu nennen. "
    "{WOHNT}"
    "Nenne keine Quellenverweise, keine Zahlen in eckigen Klammern "
    "und keine Namen von Nachrichtenseiten. "
    "Beginne nicht mit einer Anrede wie Gerne {NAME} oder Klar {NAME}, "
    "sondern mit der Sache. Frage am Ende nicht, ob er mehr hoeren "
    "moechte - er sagt es, wenn er mehr will. "
    + ANLEITUNG_AKTUALITAET
)


# PATCH-MARKE taufe-zwei
def _systemtext():
    """Setzt Name und Anrede in den Systemtext ein.

    Frueher stand hier fest Du bist Lisa, die persoenliche
    Assistentin von dem Benutzer. Damit nannte sich jedes Programm
    Lisa, gleich wie es getauft war."""
    import assi_einstellungen as _E
    name = _E.name()
    nutzer = _E.nutzer()
    if nutzer:
        wer = ("Du bist %s, der persoenliche Assistent von %s."
               % (name, nutzer))
        du = nutzer
        anrede = nutzer
    else:
        wer = "Du bist %s, ein persoenlicher Assistent." % name
        du = "Der Nutzer"
        anrede = "ja"
    ort = _E.wohnort()
    wohnt = "%s wohnt in %s. " % (du, ort) if ort else ""
    return (SYSTEMTEXT.replace("{WOHNT}", wohnt)
                      .replace("{WER}", wer)
                      .replace("{DU}", du)
                      .replace("{NAME}", anrede))


# Datum und Uhrzeit kommen jetzt aus assi_haltung.jetzt_text - zentral
# an einer Stelle fuer jede Anfrage an jede KI, statt hier ein
# zweites Mal berechnet.


# Woerter, die auf echte Arbeit am Rechner hindeuten. Nur bei diesen
# uebernimmt Claude Code.
#
# Bewusst NICHT in dieser Liste: starte, oeffne, beende. Diese Woerter
# stehen in fast jedem Kurzbefehl. Programme oeffnen und schliessen
# erledigt assi_hand sofort.
AUFTRAG_WOERTER = [
    "raeum", "räum", "aufraeum", "aufräum", "sortier",
    "loesch", "lösch", "verschieb", "kopier", "benenn",
    "sichere", "backup", "installier", "deinstallier",
    "schreib eine datei", "schreibe eine datei", "schreib ein programm",
    "schreibe ein programm", "erstelle eine datei", "lege eine datei an",
    "bau mir", "baue mir", "programmier", "entwickle",
    "suche im ordner", "durchsuche den ordner", "durchforste",
    "repariere", "behebe den fehler", "finde den fehler",
    "entpacke", "packe", "konvertiere die datei",
]


def _wert_aus_env(name):
    pfad = os.path.join(basis(), ".env")
    if not os.path.exists(pfad):
        return None
    try:
        with open(pfad, "r", encoding="utf-8-sig", errors="replace") as f:
            for zeile in f:
                zeile = zeile.strip()
                if not zeile or zeile.startswith("#") or "=" not in zeile:
                    continue
                schluessel, wert = zeile.split("=", 1)
                if schluessel.strip().upper() == name:
                    return wert.strip().strip('"').strip("'") or None
    except Exception as e:
        log("Schluessel lesen: %s" % e, "error")
    return None


def _claude():
    """Der Pfad zu Claude Code. Es ist eine cmd-Datei, deshalb muss
    sie voll ausgeschrieben werden - shutil.which findet sie, ein
    blosses claude in der Prozessliste nicht."""
    for name in ("claude.cmd", "claude.exe", "claude"):
        pfad = shutil.which(name)
        if pfad:
            return pfad
    if not PLATTFORM.laeuft_unter_windows():
        return None
    fest = os.path.expandvars(r"%APPDATA%\npm\claude.cmd")
    return fest if os.path.exists(fest) else None


def ist_auftrag(text):
    """Grobe Unterscheidung. Im Zweifel Gespraech, denn das ist
    schnell und harmlos."""
    klein = text.lower()
    return any(wort in klein for wort in AUFTRAG_WOERTER)


# Hoeflichkeitsfloskeln am Satzanfang. Die Anweisung im Systemtext,
# sie wegzulassen, befolgt Gemini mal und mal nicht. Deshalb hier
# hart entfernt: Was zuverlaessig weg sein soll, gehoert in den Code
# und nicht in eine Bitte an das Modell.
#
# Ein Satzzeichen danach ist Pflicht. Ohne diese Bedingung wurde aus
# Gerne besuche ich dich morgen ein besuche ich dich morgen - die
# Floskel ist nur eine, wenn sie fuer sich allein steht.
FLOSKEL = re.compile(
    r"^\s*(?:aber\s+gerne|na\s+klar|gerne|gern|klar|natuerlich|natürlich|"
    r"selbstverstaendlich|selbstverständlich|sicher)"
    r"(?:\s*[,.!:;-]+\s*|\s+(?=hier\s))"
    r"(?:hier\s+(?:ist|sind|kommt|kommen)\s+"
    r"(?:die|der|das|dein|deine)?\s*)?",
    re.IGNORECASE)


def fuer_sprachausgabe(text):
    """Raeumt auf, was vorgelesen stoert.

    Aus Suchantworten kommen Quellenverweise mit: Zahlen in eckigen
    Klammern, die Marke cite, Verweise in runden Klammern. Vorgelesen
    sind das sinnlose Silben mitten im Satz.

    Rubrikueberschriften wie Deutschland und International Doppelpunkt
    bleiben bewusst stehen. Sie gliedern die Nachrichten hoerbar und
    der Benutzer hat sie ausdruecklich so gewollt."""
    # Quellenverweise: eckige Klammern mit Zahlen, auch mehrere.
    text = FLOSKEL.sub("", text, count=1)
    text = re.sub(r"\[\s*\d+(?:\s*[,;-]\s*\d+)*\s*\]", " ", text)
    text = re.sub(r"\(\s*(?:cite|quelle|source)[^)]*\)", " ", text,
                  flags=re.IGNORECASE)
    text = re.sub(r"\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"[*_`#>]+", " ", text)
    text = re.sub(r"^\s*[-•]\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s+", " ", text)
    # Nach dem Entfernen bleiben Luecken vor Satzzeichen stehen.
    text = re.sub(r"\s+([.,;:!?])", r"\1", text)
    text = re.sub(r"^[\s.,;:]+", "", text)
    return re.sub(r"[\s,;:]+$", "", text)


class Wetterauskunft(QThread):
    """Holt das Wetter. Braucht keinen Schluessel und kein
    Sprachmodell, deshalb ist es in ein bis zwei Sekunden da.

    Zwei Ausgaenge: bild traegt die sieben Tage als Daten fuer Kurve
    und Liste, antwort den fertigen Satz zum Vorlesen. Das Bild kommt
    zuerst, damit es schon steht, wenn Lisa zu sprechen anfaengt."""

    antwort = Signal(str)
    bild = Signal(str, list)
    stoerung = Signal(str)

    def __init__(self, frage, parent=None):
        super().__init__(parent)
        self.frage = frage

    def run(self):
        try:
            # PATCH-MARKE: vierzehn-tage-bild-30-september
            # Frueher stand hier kein Tage-Wert, also immer die
            # Vorgabe von sieben - eine Frage nach vierzehn Tagen
            # bekam trotzdem nur sieben Kacheln Daten. Jetzt
            # richtet sich das Bild nach derselben Zahl wie die
            # gesprochene Antwort.
            ort, tage = WETTER.vorhersage(
                WETTER.ort_aus_frage(self.frage),
                WETTER.tage_aus_frage(self.frage))
            # Bei einer Frage, die nur den heutigen Tag meint, nur
            # einen Tag zeigen. Die Kacheln der Folgetage bleiben
            # dann leer und verschwinden - genau das, was der Benutzer
            # will, ohne dass die Anzeige davon wissen muss. Gilt
            # auch fuer die ganze Fassung von heute (Stufe "ganz"):
            # die zaehlt als ausfuehrlich, meint aber trotzdem nur
            # einen Tag.
            if tage and WETTER.tage_aus_frage(self.frage) <= 1:
                tage = tage[:1]
            if tage:
                self.bild.emit(ort or "", tage)
        except Exception as e:
            log("Vorhersage fuer die Kurve: %s" % e, "warning")
        try:
            self.antwort.emit(WETTER.antwort(self.frage))
        except Exception as e:
            log("Wetter: %s" % e, "error")
            self.stoerung.emit("Ich komme gerade nicht an die "
                               "Wetterdaten.")


class Gespraech(QThread):
    """Antwort ueber Gemini Flash.

    Die Google-Suche ist als Werkzeug mitgegeben. Das Modell
    entscheidet selbst, ob es sie braucht - bei einer Frage nach dem
    Wetter von morgen ja, bei einer Frage nach dem Satz des Pythagoras
    nicht. Ohne Suche antwortet es in rund einer Sekunde, mit Suche in
    zwei bis drei.

    Das Nachdenken ist abgeschaltet. Bei kurzen gesprochenen Antworten
    bringt es nichts und kostet nur Zeit."""

    antwort = Signal(str)
    stoerung = Signal(str)

    def __init__(self, frage, verlauf=None, parent=None):
        super().__init__(parent)
        self.frage = frage
        self.verlauf = verlauf or []

    def run(self):
        schluessel = _wert_aus_env("GEMINI_API_KEY")
        if not schluessel:
            self.stoerung.emit("Mir fehlt der Zugang zum Sprachmodell.")
            return

        inhalte = []
        for eintrag in self.verlauf[-20:]:
            rolle = "model" if eintrag.get("role") == "assistant" else "user"
            inhalte.append({"role": rolle,
                            "parts": [{"text": eintrag.get("content", "")}]})
        inhalte.append({"role": "user", "parts": [{"text": self.frage}]})

        daten = json.dumps({
            "contents": inhalte,
            "systemInstruction": {
                "parts": [{"text": jetzt_text() + "\n\n" + _systemtext()}]},
            "tools": [{"google_search": {}}],
            "generationConfig": {
                "maxOutputTokens": 3000,
                "temperature": 0.7,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }).encode("utf-8")

        anfrage = urllib.request.Request(
            GEMINI_URL, data=daten,
            headers={"Content-Type": "application/json",
                     "x-goog-api-key": schluessel},
            method="POST")
        try:
            with urllib.request.urlopen(anfrage, timeout=45) as roh:
                ergebnis = json.loads(roh.read().decode("utf-8",
                                                        errors="replace"))
        except Exception as e:
            log("Gemini: %s" % e, "error")
            self.stoerung.emit("Das Sprachmodell antwortet gerade nicht.")
            return

        text = self._text_aus(ergebnis)
        if not text:
            log("Gemini ohne Text: %s" % json.dumps(ergebnis)[:400],
                "warning")
            self.stoerung.emit("Darauf habe ich keine Antwort bekommen.")
            return
        self.antwort.emit(fuer_sprachausgabe(text))

    @staticmethod
    def _text_aus(ergebnis):
        """Bei aktivierter Suche liefert Gemini manchmal mehrere
        Textstuecke: erst einen Entwurf aus den Suchtreffern, dann die
        fertige Antwort. Aneinandergeklebt sagte Lisa alles doppelt.
        Deshalb zaehlt nur das letzte Stueck."""
        try:
            teile = ergebnis["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError):
            return ""
        texte = [t["text"].strip() for t in teile if t.get("text", "").strip()]
        return texte[-1] if texte else ""


class Auftrag(QThread):
    """Echte Arbeit am Rechner ueber Claude Code.

    Rund fuenf Sekunden Anlauf. Er darf Dateien anlegen und aendern,
    aber nicht loeschen, verschieben oder versenden - das ist im
    Zusatztext festgeschrieben und gilt ohne Ausnahme. Was weg soll,
    wandert in einen Ordner namens zum-loeschen und bleibt dort, bis
    der Benutzer es gesprochen bestaetigt.

    Das ist bewusst doppelt gesichert: Der Zusatztext sagt es dem
    Modell, und der Arbeitsordner begrenzt, wo es ueberhaupt
    hinlangen kann."""

    antwort = Signal(str)
    stoerung = Signal(str)

    GRENZEN = (
        "Du arbeitest fuer den Benutzer, der blind ist. Halte dich strikt "
        "an diese Grenzen: Loesche keine Datei. Verschiebe nichts aus "
        "einem Ordner heraus, den der Benutzer nicht ausdruecklich genannt "
        "hat. Versende nichts, weder Mail noch Nachricht noch Anfrage "
        "an fremde Dienste. Soll etwas weg, lege es in einen "
        "Unterordner namens zum-loeschen und sage in deiner Antwort, "
        "was dort liegt. Antworte am Ende in hoechstens drei Saetzen "
        "gesprochenem Deutsch, ohne Aufzaehlungszeichen und ohne "
        "Sonderzeichen."
    )

    def __init__(self, auftrag, parent=None):
        super().__init__(parent)
        self.auftrag = auftrag

    def run(self):
        programm = _claude()
        if not programm:
            self.stoerung.emit("Claude Code ist nicht erreichbar.")
            return
        try:
            os.makedirs(ARBEITSORDNER, exist_ok=True)
        except Exception as e:
            log("Arbeitsordner: %s" % e, "error")
            self.stoerung.emit("Der Arbeitsordner lässt sich nicht anlegen.")
            return

        befehl = [programm, "-p", self.auftrag,
                  "--append-system-prompt", self.GRENZEN,
                  "--permission-mode", "acceptEdits"]
        try:
            lauf = subprocess.run(
                befehl, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=900, cwd=ARBEITSORDNER,
                creationflags=_KEIN_FENSTER)
        except subprocess.TimeoutExpired:
            self.stoerung.emit("Der Auftrag hat zu lange gedauert.")
            return
        except Exception as e:
            log("Claude Code: %s" % e, "error")
            self.stoerung.emit("Der Auftrag ist fehlgeschlagen.")
            return

        text = (lauf.stdout or "").strip()
        if not text:
            log("Claude Code ohne Ausgabe. Fehler: %s"
                % (lauf.stderr or "")[:300], "warning")
            self.stoerung.emit("Der Auftrag hat kein Ergebnis geliefert.")
            return
        zeilen = [z for z in text.splitlines() if z.strip()]
        self.antwort.emit(fuer_sprachausgabe(" ".join(zeilen[-8:])))
