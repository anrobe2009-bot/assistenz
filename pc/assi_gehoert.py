"""Lisa - Gehoerte Meldungen.

Was gestern schon vorgelesen wurde, wird heute nicht wiederholt.

Warum das ein eigenes Modul ist und nicht drei Zeilen in den
Nachrichten: Die Entscheidung, ob zwei Schlagzeilen dasselbe Ereignis
meinen, ist der eigentliche Kern. Ein Zeichenvergleich taugt dafuer
nicht. Dieselbe Meldung kommt am naechsten Tag mit anderer
Ueberschrift - aus Grossbrand in Koelner Lagerhalle wird Feuerwehr
beendet Einsatz an Lagerhalle in Koeln. Buchstabe fuer Buchstabe ist
das etwas voellig anderes, gemeint ist dasselbe.

Deshalb wird ueber Wortstaemme verglichen, dieselbe Technik, die schon
bei der Themenauswahl funktioniert: Sechs Anfangsbuchstaben je Wort,
damit deutsche Beugung und Zusammensetzung nicht stoeren. Ueberschneidet
sich genug, gilt die Meldung als bekannt.

Die Schwelle liegt bei der Haelfte. Sie ist bewusst nicht hoeher: Eine
Wiederholung zu unterdruecken kostet nichts, eine Wiederholung
vorzulesen kostet des Benutzers Zeit und aergert ihn zu Recht. Im Zweifel
lieber weglassen.

Gespeichert wird in einer schlichten JSON-Datei. Eine Datenbank waere
Ueberbau fuer ein paar hundert Zeilen, die nach einer Woche ohnehin
verfallen.
"""

import json
import os
import re
import datetime

from assi_ohr import log

DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "gehoert.json")

# Wie lange eine Meldung als bekannt gilt. Nach einer Woche darf ein
# Thema wieder auftauchen - dann ist es meist ohnehin ein neuer Stand.
TAGE_HALTBAR = 7

# Anteil gemeinsamer Wortstaemme, ab dem zwei Schlagzeilen als
# dasselbe Ereignis gelten.
SCHWELLE = 0.5

# Woerter ohne Aussagekraft. Stuenden sie mit im Vergleich, haetten
# zwei voellig verschiedene Meldungen schon durch der, die, das eine
# hohe Uebereinstimmung.
LEER = {
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen",
    "einem", "einer", "und", "oder", "aber", "auch", "noch", "schon",
    "nach", "vor", "bei", "mit", "von", "aus", "fuer", "über", "ueber",
    "unter", "gegen", "ohne", "durch", "ist", "sind", "war", "waren",
    "wird", "werden", "wurde", "wurden", "hat", "haben", "hatte",
    "sich", "nicht", "mehr", "sehr", "wieder", "immer", "heute",
    "gestern", "morgen", "jetzt", "neue", "neuer", "neues", "neu",
}


def _staemme(text):
    """Fuenf Anfangsbuchstaben je Wort.

    Sechs waren zu lang. Aus Koelner wurde koelne, aus Koeln wurde
    koeln - fuer den Vergleich zwei verschiedene Woerter, obwohl es
    dieselbe Stadt ist. Bei fuenf fallen sie zusammen.

    Kuerzer als fuenf wird es nicht: Polizei und Politik muessen
    unterscheidbar bleiben, sonst gilt jede zweite Meldung als schon
    gehoert."""
    roh = (text or "").lower()
    roh = re.sub(r"[^a-zäöüß ]", " ", roh)
    ergebnis = set()
    for wort in roh.split():
        if len(wort) < 4 or wort in LEER:
            continue
        ergebnis.add(wort[:5])
    return ergebnis


def _laden():
    if not os.path.exists(DATEI):
        return []
    try:
        with open(DATEI, "r", encoding="utf-8") as datei:
            return json.load(datei) or []
    except Exception as e:
        log("Gehoerte Meldungen lesen: %s" % e, "warning")
        return []


def _sichern(eintraege):
    try:
        with open(DATEI, "w", encoding="utf-8") as datei:
            json.dump(eintraege, datei, ensure_ascii=False)
    except Exception as e:
        log("Gehoerte Meldungen schreiben: %s" % e, "error")


def _frisch(eintraege):
    """Wirft weg, was aelter ist als die Haltbarkeit."""
    grenze = (datetime.date.today()
              - datetime.timedelta(days=TAGE_HALTBAR)).isoformat()
    return [e for e in eintraege if (e.get("wann") or "") >= grenze]


def ist_bekannt(titel, eintraege=None):
    """Wahr, wenn diese Schlagzeile schon einmal vorgelesen wurde."""
    neu = _staemme(titel)
    if not neu:
        return False
    if eintraege is None:
        eintraege = _frisch(_laden())
    for eintrag in eintraege:
        alt = set(eintrag.get("staemme") or [])
        if not alt:
            continue
        gemeinsam = len(neu & alt)
        # Am kleineren Satz gemessen: Eine kurze Schlagzeile, die
        # vollstaendig in einer laengeren steckt, ist dieselbe Meldung.
        if gemeinsam / max(1, min(len(neu), len(alt))) >= SCHWELLE:
            return True
    return False


def merken(titel):
    """Haelt eine Schlagzeile als vorgelesen fest."""
    staemme = _staemme(titel)
    if not staemme:
        return
    eintraege = _frisch(_laden())
    eintraege.append({"titel": (titel or "")[:200],
                      "staemme": sorted(staemme),
                      "wann": datetime.date.today().isoformat()})
    _sichern(eintraege)


def filtern(artikel, merken_auch=True):
    """Streicht alles, was der Benutzer schon gehoert hat.

    Gibt die verbliebenen Meldungen zurueck und haelt sie zugleich als
    gehoert fest - denn was jetzt zurueckgegeben wird, wird gleich
    vorgelesen."""
    eintraege = _frisch(_laden())
    uebrig = []
    for eintrag in artikel or []:
        titel = eintrag.get("titel") or ""
        if ist_bekannt(titel, eintraege):
            continue
        # Auch gegen die schon durchgelassenen pruefen: Ein Schwung
        # enthaelt oft dieselbe Meldung zweimal, einmal aus Koeln und
        # einmal aus der Welt.
        neu = _staemme(titel)
        eintraege.append({"titel": titel[:200],
                          "staemme": sorted(neu),
                          "wann": datetime.date.today().isoformat()})
        uebrig.append(eintrag)

    gestrichen = len(artikel or []) - len(uebrig)
    if gestrichen:
        log("Nachrichten: %d bereits gehoerte Meldungen weggelassen."
            % gestrichen)
    if merken_auch and uebrig:
        _sichern(eintraege)
    return uebrig


def vergessen():
    """Loescht das Gedaechtnis. Fuer den Fall, dass der Benutzer doch noch
    einmal alles hoeren will."""
    try:
        if os.path.exists(DATEI):
            os.remove(DATEI)
        log("Gehoerte Meldungen geloescht.")
    except Exception as e:
        log("Gehoerte Meldungen loeschen: %s" % e, "error")


if __name__ == "__main__":
    probe = [{"titel": "Grossbrand in Koelner Lagerhalle"},
             {"titel": "Feuerwehr beendet Einsatz an Lagerhalle in Koeln"},
             {"titel": "Bundestag beschliesst neues Haushaltsgesetz"}]
    print("Durchgelassen:", [a["titel"] for a in filtern(probe)])
    print("Beim zweiten Mal:", [a["titel"] for a in filtern(probe)])
    vergessen()
