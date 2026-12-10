"""Assistenz - Werkzeuge fuer das eigene Gedaechtnis.

Drei Werkzeuge: ablegen, nachschlagen, vergessen.

Das Ablegen geschieht von selbst. Erfaehrt der Assistent im
Gespraech etwas Bleibendes ueber den Benutzer, legt er es ab, ohne dass
es ihm aufgetragen wird - und sagt in einem Halbsatz dazu, dass
er es sich gemerkt hat. Ein Gedaechtnis, in das ungefragt
hineingeschrieben wird und das nichts davon sagt, ist bei einem
blinden Nutzer nicht hinnehmbar: Er kann nicht nachsehen.

Was bleibend ist, steht in der Beschreibung des Werkzeugs. Ohne
eine ausdrueckliche Abgrenzung legt ein Sprachmodell auch den
Tagesbedarf ab, und nach einer Woche steht dort dreissigmal, dass
der Benutzer das Wetter wissen wollte.
"""

import assi_gedaechtnis as GEDAECHTNIS
import assi_werkzeuge as WERKZEUGE

from assi_ohr import log


def _merken(eingabe):
    art = (eingabe.get("art") or "fakt").strip().lower()
    text = (eingabe.get("text") or "").strip()

    if not text:
        return {"daten": {"fehler": "Es war nichts zu merken dabei."},
                "anzeige": None}

    was, nummer = GEDAECHTNIS.merken(art, text)

    if was == "vorhanden":
        return {"daten": {"ergebnis": "stand schon so da",
                          "nummer": nummer,
                          "hinweis": ("Nichts Neues. Sag nichts davon, "
                                      "das war schon bekannt.")},
                "anzeige": None}

    return {"daten": {"ergebnis": was,
                      "nummer": nummer,
                      "gemerkt": text,
                      "hinweis": ("Sag in einem Halbsatz, dass du dir "
                                  "das gemerkt hast. Der Benutzer kann nicht "
                                  "nachsehen, was ueber ihn "
                                  "gespeichert wird - er muss es "
                                  "hören.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "merken",
    ("Legt etwas Bleibendes ueber den Benutzer ab, damit du es in "
     "spaeteren Gespraechen noch weisst. Benutze das von dir aus, "
     "sobald du etwas erfaehrst, das in einem Jahr noch gilt - "
     "warte nicht, bis er darum bittet.\n"
     "Bleibend ist zum Beispiel: seine Behinderung und was daraus "
     "folgt, Vorlieben und Abneigungen, Namen und Verhaeltnisse von "
     "Personen um ihn herum, Gewohnheiten, feste Umstaende seines "
     "Lebens.\n"
     "Nicht bleibend ist der Tagesbedarf: dass er gerade das Wetter "
     "wissen wollte, dass ein Anruf ansteht, worueber ihr euch "
     "gerade unterhaltet. So etwas gehoert nicht hierher."),
    {
        "type": "object",
        "properties": {
            "art": {
                "type": "string",
                "description": (
                    "grundlage fuer das Wichtigste ueber ihn, "
                    "gesundheit fuer Koerperliches und was daraus "
                    "folgt, vorliebe, abneigung, person fuer "
                    "Menschen um ihn herum, gewohnheit, ort, fakt "
                    "fuer alles Uebrige."),
            },
            "text": {
                "type": "string",
                "description": (
                    "Ein bis zwei Saetze, in sich verstaendlich. "
                    "Wer sie in einem Jahr liest, muss sie ohne "
                    "Zusammenhang verstehen. Also nicht er mag das "
                    "nicht, sondern der Benutzer mag keine gespreizte "
                    "Hoeflichkeit."),
            },
        },
        "required": ["text"],
    },
    _merken)


def _nachschlagen(eingabe):
    begriff = (eingabe.get("wonach") or "").strip()
    treffer = GEDAECHTNIS.suchen(begriff)

    if not treffer:
        return {"daten": {"gefunden": False,
                          "hinweis": ("Dazu weisst du nichts. Sag das "
                                      "offen, statt etwas zu "
                                      "erfinden.")},
                "anzeige": None}

    return {"daten": {"gefunden": True,
                      "eintraege": [
                          {"nummer": e.get("nummer"),
                           "art": e.get("art"),
                           "text": e.get("text"),
                           "seit": e.get("wann")}
                          for e in treffer]},
            "anzeige": None}


WERKZEUGE.anmelden(
    "nachschlagen",
    ("Sieht nach, was du ueber den Benutzer gespeichert hast. Benutze das, "
     "wenn eine Frage von seinen Umstaenden abhaengt und du dir "
     "nicht sicher bist, oder wenn er wissen will, was du ueber ihn "
     "weisst. Ohne Suchbegriff kommt das Zuletztgespeicherte."),
    {
        "type": "object",
        "properties": {
            "wonach": {
                "type": "string",
                "description": (
                    "Ein Stichwort, etwa der Name einer Person oder "
                    "ein Thema. Weglassen fuer einen Ueberblick."),
            },
        },
    },
    _nachschlagen)


def _vergessen(eingabe):
    nummer = eingabe.get("nummer")
    weg = GEDAECHTNIS.loeschen(nummer)

    if weg is None:
        return {"daten": {"geloescht": False,
                          "hinweis": ("Die Nummer gibt es nicht. "
                                      "Schlag erst nach, welche "
                                      "Nummer der Eintrag hat.")},
                "anzeige": None}

    log("Gedaechtnis: Nummer %s geloescht" % nummer)
    return {"daten": {"geloescht": True, "war": weg,
                      "hinweis": "Sag kurz, was du vergessen hast."},
            "anzeige": None}


WERKZEUGE.anmelden(
    "vergessen",
    ("Loescht einen Eintrag aus deinem Gedaechtnis ueber den Benutzer. "
     "Nur auf seinen ausdruecklichen Wunsch, nie von dir aus. Die "
     "Nummer bekommst du ueber nachschlagen."),
    {
        "type": "object",
        "properties": {
            "nummer": {
                "type": "integer",
                "description": "Die Nummer des Eintrags.",
            },
        },
        "required": ["nummer"],
    },
    _vergessen)

log("Gedaechtniswerkzeuge angemeldet.")
