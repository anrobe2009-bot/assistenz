"""Assistenz - Kontakte mit Beziehung/Rolle.

Getrennt von assi_werkzeug_gedaechtnis.py: Das Gedaechtnis dort ist
fuer freie Notizen ueber den Benutzer und sein Umfeld. Hier steht
stattdessen eine feste Struktur - Name, Beziehung/Rolle,
Telefonnummer, Notiz -, damit "ruf meine Schwiegermutter an"
zuverlaessig auf einen Kontakt trifft statt auf eine Notiz, die
das Modell erst deuten muesste.

Auch getrennt vom Telefonbuch (assi_telefonbuch.py): Das
Telefonbuch kennt nur Namen, keine Rollen, und wird aus dem
Handy-Export gefuellt. Hier stehen die wenigen Menschen, die
der Benutzer nicht ueber ihren Namen, sondern ueber ihre Rolle nennt.
"""

import datetime
import json
import os
import re

from assi_einstellungen import basis
import assi_werkzeuge as WERKZEUGE

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


DATEI = os.path.join(basis(), "kontakte.json")

# Wird eine Rolle mit Besitzwort genannt - meine Schwiegermutter,
# nicht nur Schwiegermutter -, soll die Suche trotzdem treffen.
_BESITZWORT = ("meine ", "meiner ", "meinen ", "meinem ", "mein ")
NAMENSFRAGE = "Alles klar, wie ist der Name?"
_ZIFFERNWOERTER = dict(zip("0123456789+*",
                         ("null", "eins", "zwei", "drei", "vier", "fünf",
                          "sechs", "sieben", "acht", "neun", "plus", "Stern")))


def ist_anlegewunsch(text):
    """Erkennt freie Formulierungen des Anlegewunsches."""
    woerter = re.findall(r"[^\W\d_]+", text.casefold())
    woerter = [wort for wort in woerter if wort not in ("ähm", "äh", "ehm", "hm", "hmm")]
    satz = " ".join(woerter)
    if "kontakt" not in woerter or {"nicht", "kein", "keinen"} & set(woerter):
        return False
    return bool(re.search(
        r"\bneu(?:e[nsrm]?)? kontakt\b|"
        r"\b(?:anlegen|eintragen|speichern|hinzufügen|erstellen)\b|"
        r"\b(?:leg(?:e|en)? .* an|trag(?:e|en)? .* ein|"
        r"speicher(?:e|n)?|füg(?:e|en)? .* hinzu|erstell(?:e|en)?)\b",
        satz))


def nummer_speichern(name, text):
    """Gibt Antwort, nächsten Dialogschritt und die erkannte Rufnummer zurück."""
    nummer = re.sub(r"[\s()./‐–-]+", "", text)
    if not re.fullmatch(r"\+?[0-9]{2,}|\*\*[0-9]+", nummer):
        return ("Welche Telefonnummer soll ich eintragen? Bitte sag die Ziffern.",
                "nummer", None)
    gruppen = nummerngruppen(nummer)
    gesprochen = ", ".join(" ".join(_ZIFFERNWOERTER[z] for z in gruppe)
                           for gruppe in gruppen)
    _, fehler = anlegen(name, telefon=nummer)
    ergebnis = fehler or f"Ich habe {name} gespeichert."
    return f"{ergebnis} Die Nummer lautet: {gesprochen}.", None, nummer


def nummerngruppen(nummer):
    """Gruppiert die normalisierte Nummer vom Ende her in Dreiergruppen."""
    anfang = len(nummer) % 3 or 3
    return [nummer[:anfang]] + [
        nummer[i:i + 3] for i in range(anfang, len(nummer), 3)]


def _bereinigt(text):
    text = (text or "").strip()
    klein = text.lower()
    for wort in _BESITZWORT:
        if klein.startswith(wort):
            return text[len(wort):].strip()
    return text


def _laden():
    if not os.path.isfile(DATEI):
        return {"kontakte": []}
    try:
        with open(DATEI, "r", encoding="utf-8") as f:
            daten = json.load(f)
        if isinstance(daten, dict) and isinstance(daten.get("kontakte"), list):
            return daten
    except Exception as e:
        log("Kontakte lesen: %s" % e, "warning")
    return {"kontakte": []}


def _speichern(daten):
    daten["stand"] = datetime.datetime.now().isoformat()
    try:
        with open(DATEI, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log("Kontakte schreiben: %s" % e, "error")
        return False
    return True


def alle():
    return list(_laden().get("kontakte") or [])


def anlegen(name, beziehung="", telefon="", notiz=""):
    """Legt einen Kontakt an. Gibt (Eintrag, Fehlertext) zurueck,
    genau einer der beiden ist None."""
    name = (name or "").strip()
    if not name:
        return None, "Ohne Namen kann ich keinen Kontakt anlegen."

    daten = _laden()
    for k in daten["kontakte"]:
        if (k.get("name") or "").strip().lower() == name.lower():
            return None, "%s steht schon in den Kontakten." % name

    eintrag = {"name": name,
              "beziehung": (beziehung or "").strip(),
              "telefon": (telefon or "").strip(),
              "notiz": (notiz or "").strip()}
    daten["kontakte"].append(eintrag)
    if not _speichern(daten):
        return None, "Ich konnte den Kontakt nicht speichern."
    return eintrag, None


def nachschlagen(suchbegriff):
    """Kontakte, die zum Suchbegriff passen - ueber den Namen oder
    ueber die Beziehung/Rolle, etwa Schwiegermutter oder Chef."""
    begriff = _bereinigt(suchbegriff).lower()
    if not begriff:
        return []
    treffer = []
    for k in alle():
        name = (k.get("name") or "").lower()
        beziehung = (k.get("beziehung") or "").lower()
        if begriff in name or begriff in beziehung or (name and name in begriff):
            treffer.append(k)
    return treffer


def aendern(name, beziehung=None, telefon=None, notiz=None):
    """Aendert nur die uebergebenen Felder eines Kontakts.

    Passt kein oder mehr als ein Eintrag auf den Namen, wird
    nichts geaendert - sonst trifft es womoeglich den falschen."""
    name = (name or "").strip()
    daten = _laden()
    treffer = [k for k in daten["kontakte"]
              if (k.get("name") or "").strip().lower() == name.lower()]
    if len(treffer) != 1:
        return None

    eintrag = treffer[0]
    if beziehung is not None:
        eintrag["beziehung"] = beziehung.strip()
    if telefon is not None:
        eintrag["telefon"] = telefon.strip()
    if notiz is not None:
        eintrag["notiz"] = notiz.strip()
    _speichern(daten)
    return eintrag


# ------------------------------------------------ Werkzeuge

def _kontakt_anlegen(eingabe):
    eintrag, fehler = anlegen(eingabe.get("name"),
                              eingabe.get("beziehung", ""),
                              eingabe.get("telefon", ""),
                              eingabe.get("notiz", ""))
    if fehler:
        return {"daten": {"angelegt": False, "fehler": fehler},
                "anzeige": None}
    return {"daten": {"angelegt": True, "kontakt": eintrag},
            "anzeige": None}


WERKZEUGE.anmelden(
    "kontakt_anlegen",
    ("Legt einen Kontakt mit Namen, Beziehung/Rolle und "
     "Telefonnummer an - getrennt vom Telefonbuch. Fuer Menschen, "
     "die der Benutzer ueber ihre Rolle nennt, etwa meine "
     "Schwiegermutter oder mein Chef, nicht nur ueber den Namen. "
     "Verwende kontakt_rueckfrage, wenn du beim Anlegen nach dem Namen, "
     "der Nummer oder der Bestaetigung fragen musst."),
    {"type": "object",
     "properties": {
         "name": {"type": "string", "description": "Name der Person."},
         "beziehung": {"type": "string",
                      "description": ("Die Rolle oder Beziehung, etwa "
                                      "Schwiegermutter, Chef, "
                                      "Nachbarin. Wird gebraucht, "
                                      "damit ruf meine ... an "
                                      "spaeter trifft.")},
         "telefon": {"type": "string",
                    "description": "Rufnummer mit Vorwahl."},
         "notiz": {"type": "string", "description": "Freitext, optional."},
     },
     "required": ["name"]},
    _kontakt_anlegen)


def namensantwort_abbruch(text):
    """Erkennt nur eine alleinstehende, ausdrueckliche Absage."""
    return text.casefold().strip().strip('.,!?;:„“”"').strip() in (
        "abbrechen", "stopp", "vergiss es")


def _kontakt_rueckfrage(eingabe):
    schritt = eingabe.get("schritt")
    frage = eingabe.get("frage")
    if (schritt not in ("name", "nummer", "bestaetigung")
            or not isinstance(frage, str) or not frage.strip()):
        return {"daten": {"fehler": "Eine Kontakt-Rueckfrage braucht "
                                    "einen gueltigen Schritt und eine Frage."}}
    return {"daten": {"frage": frage.strip(), "schritt": schritt},
            "kontakt_rueckfrage": schritt}


WERKZEUGE.anmelden(
    "kontakt_rueckfrage",
    ("Nur beim Anlegen eines Kontakts: Stelle eine Rueckfrage zum Namen, "
     "zur Telefonnummer oder zur Bestaetigung. Stelle sie immer mit "
     "diesem Werkzeug statt als freie Textantwort. Beende damit diesen "
     "Zug und warte auf des Benutzers Antwort, bevor du den Kontakt anlegst."),
    {"type": "object",
     "properties": {
         "schritt": {"type": "string",
                     "enum": ["name", "nummer", "bestaetigung"]},
         "frage": {"type": "string", "description": "Die gesprochene Frage."},
     },
     "required": ["schritt", "frage"]},
    _kontakt_rueckfrage)


def _kontakt_nachschlagen(eingabe):
    begriff = (eingabe.get("suchbegriff") or "").strip()
    treffer = nachschlagen(begriff)
    return {"daten": {"gesucht": begriff, "anzahl": len(treffer),
                      "kontakte": treffer},
            "anzeige": None}


WERKZEUGE.anmelden(
    "kontakt_nachschlagen",
    ("Sucht einen Kontakt ueber Namen oder Beziehung/Rolle, etwa "
     "Schwiegermutter oder Chef. Benutze dieses Werkzeug, bevor du "
     "anrufen aufrufst, wenn der Benutzer eine Rolle statt eines Namens "
     "nennt."),
    {"type": "object",
     "properties": {
         "suchbegriff": {"type": "string",
                        "description": "Name oder Rolle/Beziehung."}},
     "required": ["suchbegriff"]},
    _kontakt_nachschlagen)


def _kontakt_aendern(eingabe):
    eintrag = aendern(eingabe.get("name"),
                      eingabe.get("beziehung"),
                      eingabe.get("telefon"),
                      eingabe.get("notiz"))
    if eintrag is None:
        return {"daten": {"geaendert": False,
                          "hinweis": ("Diesen Kontakt gibt es nicht "
                                      "eindeutig.")},
                "anzeige": None}
    return {"daten": {"geaendert": True, "kontakt": eintrag},
            "anzeige": None}


WERKZEUGE.anmelden(
    "kontakt_aendern",
    ("Aendert Felder eines bestehenden Kontakts. Nur angegebene "
     "Felder werden ueberschrieben."),
    {"type": "object",
     "properties": {
         "name": {"type": "string",
                  "description": "Name des Kontakts, wie hinterlegt."},
         "beziehung": {"type": "string"},
         "telefon": {"type": "string"},
         "notiz": {"type": "string"},
     },
     "required": ["name"]},
    _kontakt_aendern)


if __name__ == "__main__":
    print("Kontakte:")
    for k in alle():
        print("  -", k.get("name"), "/", k.get("beziehung"), "/",
              k.get("telefon"))
