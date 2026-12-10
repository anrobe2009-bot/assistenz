"""Assistenz - die Suche als Werkzeug.

Beim Umbau auf den Gespraechsfuehrer ist die Suche unter den
Tisch gefallen. Vorher ging alles Unbekannte an Gemini mit
eingebauter Google-Suche; danach hatte der Fuehrer vier
Werkzeuge, und keines davon konnte ins Netz sehen.

Am 10. August bat der Benutzer darum, die Nummer einer Arztpraxis
in der Naehe herauszusuchen und ins Telefonbuch
einzutragen. Die Antwort war, es bestehe kein Zugriff auf das
Internet. Das stimmte sogar - und war trotzdem eine
Verschlechterung gegenueber dem Tag davor.

WARUM GEMINI UND NICHT DER GEWAEHLTE ANBIETER

Die Google-Suche ist bei Gemini eingebaut und arbeitet auch bei
abgeschaltetem Nachdenken - das ist am selben Tag beim
Nachrichtenabruf bestaetigt worden. DeepSeek und Claude koennen
von sich aus nicht suchen; dort braeuchte es einen eigenen
Suchdienst mit eigenem Schluessel.

Deshalb fuehrt DeepSeek weiter das Gespraech, und fuer die Suche
wird Gemini geholt. Das Ergebnis kommt als Text zurueck, aus dem
der Gespraechsfuehrer dann selbst formuliert.

WAS ZURUECKKOMMT

Absichtlich nicht die fertige Antwort, sondern der Fund. Sonst
laese der Assistent wieder etwas ab, das ein anderes Modell
geschrieben hat - genau das Ablesen, gegen das der ganze Umbau
gerichtet war.
"""

import json
import urllib.request
import urllib.error

import assi_einstellungen as E

import assi_werkzeuge as WERKZEUGE
from assi_einstellungen import lade_env
from assi_haltung import jetzt_text, ANLEITUNG_AKTUALITAET

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


ADRESSE = ("https://generativelanguage.googleapis.com/"
           "v1beta/models/gemini-2.5-flash:generateContent")

def _ort():
    """Der Wohnort aus den Einstellungen. Ohne diesen Zusatz findet
    eine Suche nach einer Praxis Treffer in ganz Deutschland. Leer,
    wenn keiner eingetragen ist."""
    try:
        from assi_einstellungen import wohnort
        return wohnort()
    except Exception:
        return ""

AUFTRAG = """\
Suche im Internet nach dieser Frage und gib zurück, was du \
findest: %s

Antworte knapp und sachlich, in ganzen Sätzen, ohne \
Aufzählungszeichen und ohne Quellenangaben.

Geht es um einen Ort, ein Geschäft, eine Praxis oder eine \
Behörde, dann nenne immer den vollständigen Namen, die \
Anschrift und die Telefonnummer, sofern du sie findest. Die \
Telefonnummer schreibst du als zusammenhängende Ziffernfolge \
mit Vorwahl, etwa 03012345678.

Findest du etwas nicht, sage das ausdrücklich, statt zu raten. \
Eine erfundene Telefonnummer ist schlimmer als keine."""

# PATCH-MARKE: datum-am-anfang-30-september
# Ohne das aktuelle Datum am Anfang griff die Suche auf veraltetes
# Trainingswissen zurueck statt auf das laufende Jahr - eine Bitte
# um E-Autos unter 25000 Euro brachte eine Liste von 2023.


# Quellen der letzten Netzrecherche: nur Seitennamen, nie Adressen.
# Auf "Welche Quelle?" wird daraus vorgelesen.
_LETZTE_QUELLEN = []

_QUELLEN_FRAGEN = {
    "quelle", "quellen", "welche quelle", "welche quellen",
    "was ist die quelle", "was war die quelle", "nenne die quelle",
    "nenn die quelle", "nenne mir die quelle", "woher weisst du das",
    "woher hast du das", "woher hast du diese information",
    "woher stammt das", "wo stand das",
}


def quellen_leeren():
    del _LETZTE_QUELLEN[:]


def seitenname(adresse="", titel=""):
    """Name der Seite: der Titel, wenn er wie ein Seitenname aussieht
    (Gemini liefert dort die Domain), sonst der Rechnername der
    Adresse ohne www."""
    t = (titel or "").strip()
    if t and len(t) <= 60 and "." in t and " " not in t:
        return t.lower().replace("www.", "", 1)
    rest = (adresse or "").split("://", 1)[-1]
    rechner = rest.split("/", 1)[0].split("?", 1)[0]
    if rechner.startswith("www."):
        rechner = rechner[4:]
    if rechner and "vertexaisearch" not in rechner:
        return rechner.lower()
    return t[:60]


def quellen_merken(ergebnis):
    """Liest die Quellen aus der Gemini-Antwort (groundingChunks)."""
    quellenliste = []
    for kandidat in ergebnis.get("candidates") or []:
        gm = kandidat.get("groundingMetadata") or {}
        for chunk in gm.get("groundingChunks") or []:
            web = chunk.get("web") or {}
            name = seitenname(web.get("uri", ""), web.get("title", ""))
            if name and name not in quellenliste:
                quellenliste.append(name)
    _LETZTE_QUELLEN[:] = quellenliste[:3]


def ist_quellenfrage(text):
    text = E.ohne_weckwort(text)
    n = " ".join(
        "".join(c for c in (text or "").lower().replace("ß", "ss")
                if c.isalnum() or c == " ").split())
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue")):
        n = n.replace(a, b)
    return n in _QUELLEN_FRAGEN


def quelle_sagen():
    namen = list(_LETZTE_QUELLEN)
    if not namen:
        return "Dazu habe ich keine Quelle."
    if len(namen) == 1:
        return "Die Quelle ist %s." % namen[0]
    return "Die Quellen sind %s und %s." % (", ".join(namen[:-1]),
                                            namen[-1])


def _schluessel():
    werte = lade_env() or {}
    return (werte.get("GEMINI_API_KEY") or "").strip()


def _suchen(eingabe):
    frage = (eingabe.get("frage") or "").strip()
    if not frage:
        return {"daten": {"fehler": "Es war keine Frage dabei."},
                "anzeige": None}

    if eingabe.get("hier") and _ort():
        frage = "%s (in %s)" % (frage, _ort())

    schluessel = _schluessel()
    if not schluessel:
        return {"daten": {"fehler": "Für die Suche fehlt der "
                                    "Zugang."},
                "anzeige": None}

    text = (jetzt_text() + "\n\n" + (AUFTRAG % frage) + "\n\n"
            + ANLEITUNG_AKTUALITAET)

    inhalt = {
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {
            "maxOutputTokens": 2000,
            "temperature": 0.3,
        },
    }

    anfrage = urllib.request.Request(
        ADRESSE,
        data=json.dumps(inhalt).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "x-goog-api-key": schluessel},
        method="POST")

    try:
        with urllib.request.urlopen(anfrage, timeout=45) as roh:
            ergebnis = json.loads(
                roh.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        leib = ""
        try:
            leib = e.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        log("Suche meldet %s: %s" % (e.code, leib), "error")
        return {"daten": {"fehler": "Die Suche antwortet nicht."},
                "anzeige": None}
    except Exception as e:
        log("Suche: %s" % e, "error")
        return {"daten": {"fehler": "Ich komme gerade nicht ins "
                                    "Netz."},
                "anzeige": None}

    # Gemini liefert bei eingeschalteter Suche manchmal zwei
    # Textstuecke: einen Entwurf aus den Treffern und danach die
    # fertige Antwort. Aneinandergehaengt stuende alles doppelt
    # da - es zaehlt das letzte Stueck.
    stuecke = []
    for kandidat in ergebnis.get("candidates") or []:
        for teil in (kandidat.get("content") or {}).get("parts") or []:
            if teil.get("text"):
                stuecke.append(teil["text"])

    text = (stuecke[-1] if stuecke else "").strip()
    try:
        quellen_merken(ergebnis)
    except Exception as e:
        log("Suche: Quellen nicht lesbar (%s)" % type(e).__name__,
            "error")

    if not text:
        return {"daten": {"fehler": "Dazu habe ich nichts "
                                    "gefunden."},
                "anzeige": None}

    log("Suche: %s -> %d Zeichen" % (frage[:60], len(text)))

    return {
        "daten": {
            "frage": frage,
            "gefunden": text,
            "hinweis": ("Das ist der Fund, nicht die Antwort. "
                        "Formuliere selbst und lies nicht ab. Ist "
                        "eine Telefonnummer dabei und soll sie "
                        "gespeichert werden, benutze anschließend "
                        "telefonbuch_eintragen."),
        },
        "anzeige": None,
    }


WERKZEUGE.anmelden(
    "suchen",
    ("Sucht im Internet. Benutze das Werkzeug für alles, was du "
     "nicht sicher weißt: Öffnungszeiten, Telefonnummern, "
     "Anschriften, Preise, aktuelle Ereignisse, Namen, Fakten. "
     "Rate niemals, wenn du auch suchen kannst. Findest du dabei "
     "eine Telefonnummer, die gespeichert werden soll, trage sie "
     "danach mit telefonbuch_eintragen ein."),
    {
        "type": "object",
        "properties": {
            "frage": {
                "type": "string",
                "description": ("Wonach gesucht wird, als ganzer "
                                "Satz oder als Suchbegriff."),
            },
            "hier": {
                "type": "boolean",
                "description": ("Auf wahr setzen, wenn es um etwas "
                                "in der Nähe geht - eine Praxis, ein "
                                "Geschäft, eine Behörde. Dann wird "
                                "des Benutzers Wohnort mitgesucht. Bei "
                                "allgemeinen Fragen weglassen."),
            },
        },
        "required": ["frage"],
    },
    _suchen)


if __name__ == "__main__":
    import sys
    frage = " ".join(sys.argv[1:]) or "Arztpraxis in der Naehe"
    ergebnis = _suchen({"frage": frage, "hier": True})
    print(json.dumps(ergebnis["daten"], ensure_ascii=False, indent=2))
