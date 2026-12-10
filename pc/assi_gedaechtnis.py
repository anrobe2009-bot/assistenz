"""Assistenz - was der Assistent ueber den Benutzer weiss.

WARUM

Ohne Gedaechtnis faengt jedes Gespraech bei null an. Der Benutzer muss
dann jedes Mal erklaeren, dass er blind ist, dass er Farben
erkennt aber keine Schrift, wie sein Sohn heisst und dass er
keine gespreizte Hoeflichkeit mag. Eine Sekretaerin, der man das
jeden Morgen neu sagen muss, ist keine.

Der Assistent legt deshalb selbst ab, was bleibend ist - im
Gespraech, ohne dass es ihm aufgetragen wird. Und er sagt es
dazu, damit der Benutzer weiss, was ueber ihn gespeichert wird.

WAS BLEIBEND IST

Bleibend ist, was in einem Jahr noch gilt: Behinderung und was
daraus folgt, Vorlieben und Abneigungen, Personen im Umfeld,
Gewohnheiten, feste Umstaende.

Nicht bleibend ist der Tagesbedarf - dass gerade ein Anruf
ansteht oder das Wetter interessiert. Das laeuft ohnehin ueber
die Module.

DER ABRUF

Die Grundlagen stehen immer im Systemtext: Sie gelten fuer jede
Antwort, und ein Suchwerkzeug waere dort zu spaet. Alles Weitere
wird gesucht, wenn es gebraucht wird. Der ganze Bestand im
Systemtext waere mit den Jahren zu teuer und zu unscharf.

NACHSEHEN UND LOESCHEN

Was per Sprache angelegt wird, muss sichtbar sein. Jeder Eintrag
traegt seine Nummer und sein Datum, laesst sich vorlesen und
einzeln loeschen. Ohne das waere es eine Ablage, in die der Benutzer
nicht hineinsehen kann - und darin steht dann irgendwann etwas
Falsches, das er nie erfaehrt.
"""

import datetime
import json
import os
import re

from assi_ohr import basis, log

DATEI = os.path.join(basis(), "gedaechtnis.json")

# Die Grundlagen stehen immer im Systemtext. Sie gelten fuer jede
# Antwort, nicht nur fuer die, in der jemand danach fragt.
IMMER = ("grundlage", "gesundheit")

ARTEN = ("grundlage", "gesundheit", "vorliebe", "abneigung",
         "person", "gewohnheit", "ort", "fakt")

# Mehr passt nicht in einen Systemtext, ohne ihn unscharf zu
# machen. Was darueber hinausgeht, wird gesucht.
KERN_HOECHSTENS = 25


def _laden():
    try:
        with open(DATEI, "r", encoding="utf-8") as f:
            werte = json.load(f)
        return werte if isinstance(werte, list) else []
    except Exception:
        return []


def _speichern(liste):
    try:
        with open(DATEI, "w", encoding="utf-8") as f:
            json.dump(liste, f, indent=2, ensure_ascii=False)
        return True
    except Exception as fehler:
        log("Gedaechtnis speichern: %s" % fehler, "error")
        return False


def _worte(text):
    """Die bedeutungstragenden Woerter eines Satzes."""
    klein = (text or "").lower()
    klein = klein.replace("ä", "ae").replace("ö", "oe")
    klein = klein.replace("ü", "ue").replace("ß", "ss")
    roh = re.findall(r"[a-z0-9]+", klein)
    fuell = {"der", "die", "das", "ein", "eine", "einen", "einem",
             "und", "oder", "aber", "ist", "sind", "war", "hat",
             "haben", "wird", "werden", "mit", "von", "fuer", "auf",
             "in", "im", "am", "an", "zu", "zum", "zur", "er", "sie",
             "es", "ich", "du", "sein", "seine", "ihr", "ihre",
             "nicht", "kein", "keine", "sich", "dass", "wenn", "als"}
    return {wort for wort in roh if len(wort) > 2 and wort not in fuell}


def _aehnlich(eins, zwei):
    """Wie stark sich zwei Saetze inhaltlich decken."""
    a, b = _worte(eins), _worte(zwei)
    if not a or not b:
        return 0.0
    return len(a & b) / float(min(len(a), len(b)))


def merken(art, text, ersetzen=True):
    """Legt etwas Bleibendes ab.

    Steht schon etwas sehr Aehnliches da, wird es ersetzt statt
    ein zweites Mal angelegt. Sonst stuenden nach einem halben
    Jahr fuenf Fassungen desselben Satzes nebeneinander, und keine
    waere als die gueltige zu erkennen.

    Zurueck kommt ein Paar aus Vorgang und Nummer: neu, ersetzt
    oder vorhanden."""
    text = (text or "").strip()
    if not text:
        return ("leer", None)
    art = (art or "fakt").strip().lower()
    if art not in ARTEN:
        art = "fakt"

    liste = _laden()

    for eintrag in liste:
        gleich = _aehnlich(eintrag.get("text", ""), text)
        if gleich >= 0.85:
            if eintrag.get("text", "").strip() == text:
                return ("vorhanden", eintrag.get("nummer"))
            if not ersetzen:
                return ("vorhanden", eintrag.get("nummer"))
            eintrag["text"] = text
            eintrag["art"] = art
            eintrag["wann"] = datetime.date.today().isoformat()
            _speichern(liste)
            return ("ersetzt", eintrag.get("nummer"))

    nummer = 1 + max([e.get("nummer", 0) for e in liste] or [0])
    liste.append({
        "nummer": nummer,
        "art": art,
        "text": text,
        "wann": datetime.date.today().isoformat(),
    })
    _speichern(liste)
    return ("neu", nummer)


def suchen(begriff, hoechstens=8):
    """Findet Eintraege zu einem Stichwort.

    Ohne Begriff kommt alles. Gesucht wird ueber gemeinsame
    Woerter, nicht ueber genaue Zeichenfolgen - wer nach Sohn
    fragt, soll auch finden, was unter Marc abgelegt ist, wenn
    beides im selben Satz steht."""
    liste = _laden()
    begriff = (begriff or "").strip()
    if not begriff:
        return liste[-hoechstens:]

    gesucht = _worte(begriff)
    treffer = []
    for eintrag in liste:
        text = eintrag.get("text", "")
        eigene = _worte(text)
        gemeinsam = len(gesucht & eigene)
        if gemeinsam or begriff.lower() in text.lower():
            treffer.append((gemeinsam, eintrag))
    treffer.sort(key=lambda paar: paar[0], reverse=True)
    return [eintrag for _, eintrag in treffer[:hoechstens]]


def kern():
    """Was immer im Systemtext steht.

    Die Grundlagen und alles zur Gesundheit gelten fuer jede
    Antwort. Der Rest wird bei Bedarf gesucht."""
    liste = _laden()
    wichtig = [e for e in liste if e.get("art") in IMMER]
    if len(wichtig) < KERN_HOECHSTENS:
        rest = [e for e in liste if e.get("art") not in IMMER]
        wichtig += rest[-(KERN_HOECHSTENS - len(wichtig)):]
    return wichtig[:KERN_HOECHSTENS]


def kerntext():
    """Der Kern als Absatz fuer den Systemtext."""
    eintraege = kern()
    if not eintraege:
        return ""
    zeilen = ["Das weisst du ueber ihn:"]
    for eintrag in eintraege:
        zeilen.append("- %s" % eintrag.get("text", ""))
    return "\n".join(zeilen)


def alle():
    return _laden()


def loeschen(nummer):
    """Entfernt einen Eintrag. Zurueck kommt sein Text."""
    try:
        nummer = int(nummer)
    except Exception:
        return None
    liste = _laden()
    for stelle, eintrag in enumerate(liste):
        if eintrag.get("nummer") == nummer:
            weg = liste.pop(stelle)
            _speichern(liste)
            return weg.get("text")
    return None


def bericht():
    """Alles Gespeicherte als vorlesbarer Text."""
    liste = _laden()
    if not liste:
        return "Ich habe noch nichts über dich gespeichert."
    zeilen = ["Ich habe %d Dinge über dich gespeichert."
              % len(liste)]
    for eintrag in liste:
        zeilen.append("Nummer %d, %s: %s"
                      % (eintrag.get("nummer", 0),
                         eintrag.get("art", "fakt"),
                         eintrag.get("text", "")))
    return " ".join(zeilen)
