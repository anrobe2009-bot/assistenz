# PATCH-MARKE: anrufen-art-11-august
"""Assistenz - das eigene Telefonbuch.

Bisher lag das Telefonbuch in der Fritzbox. Das hat zwei Haken:
Der Benutzer kann es nicht pflegen, weil die Weboberflaeche mit einem
Screenreader muehsam ist, und es enthaelt zwanzig Eintraege, von
denen fuenfzehn interne Geraete sind - Rundruf, Anrufbeantworter,
Mobilteil eins.

Hier liegt es als telefonbuch.json im Ordner assistenz. Es laesst
sich per Sprache ergaenzen, aendern und loeschen, und es nimmt
die Kontakte aus dem Handy auf.

DIE RUFNUMMERN

Eine Nummer steht in vielen Schreibweisen: 030 1234567,
+49 30 1234567, 03012 34567, oder ortsintern nur 1234567.
Fuer den Menschen dasselbe, fuer einen Vergleich vier
verschiedene Dinge.

Deshalb bekommt jede Nummer eine Vergleichsform: alles ausser
Ziffern faellt weg, +49 und 0049 werden zur fuehrenden Null, und
eine Ortsnummer ohne Vorwahl bekommt die Kolner Vorwahl davor.
Gespeichert wird beides - die Vergleichsform zum Suchen, die
lesbare zum Waehlen und Vorlesen.

DIE STRUKTUR

    {"eintraege": [
        {"name": "Erika",
         "nummern": [{"art": "mobil", "nummer": "+49 30 7654321",
                      "vergleich": "03076543210"}],
         "quelle": "fritzbox",
         "notiz": ""}
     ],
     "stand": "2026-08-10T09:40:00"}

Mehrere Nummern je Person sind der Regelfall, nicht die
Ausnahme: Handy, Festnetz, Arbeit.
"""

import datetime
import hashlib
import json
import os
import re
import shutil
import time
import uuid

from assi_einstellungen import basis

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


DATEI = os.path.join(basis(), "telefonbuch.json")

def ortsvorwahl():
    """Die Ortsvorwahl fuer Nummern, die ohne Vorwahl eingetragen sind.

    Im Telefonbuch der Fritzbox stehen Ortsnummern oft ohne Vorwahl,
    waehrend eingehende Anrufe vollstaendig hereinkommen. Die Vorwahl
    kommt aus den Einstellungen (Schluessel ortsvorwahl); im Quelltext
    steht keine. Leer heisst: nichts voranstellen."""
    try:
        from assi_einstellungen import lade_einstellungen
        return str(lade_einstellungen().get("ortsvorwahl") or "").strip()
    except Exception:
        return ""

# Interne Eintraege der Fritzbox. Sie gehoeren nicht in ein
# Telefonbuch von Menschen.
INTERN = ("rundruf", "anrufbeantworter", "ansage", "mobilteil",
          "telefon", "wecker", "assistenz", "alle (")


def vergleichsform(nummer):
    """Die Form, in der zwei Nummern verglichen werden.

    Alles ausser Ziffern faellt weg. Laendervorwahl wird zur
    fuehrenden Null. Eine Ortsnummer ohne Vorwahl bekommt die
    Kolner davor - sonst waere Awo unter 1234567 nie derselbe
    Eintrag wie ein Anruf von 0301234567."""
    if not nummer:
        return ""
    ziffern = re.sub(r"[^\d+]", "", str(nummer))

    if ziffern.startswith("+49"):
        ziffern = "0" + ziffern[3:]
    elif ziffern.startswith("0049"):
        ziffern = "0" + ziffern[4:]
    elif ziffern.startswith("49") and len(ziffern) > 10:
        ziffern = "0" + ziffern[2:]
    ziffern = ziffern.lstrip("+")

    # Interne Kurzwahlen wie 610 oder Stern-Nummern bleiben, wie
    # sie sind.
    if len(ziffern) <= 4:
        return ziffern

    if not ziffern.startswith("0"):
        ziffern = ortsvorwahl() + ziffern
    return ziffern


def waehlbar(nummer):
    """Die Nummer so, wie sie gewaehlt wird.

    Aus dem Telefonbuch der Fritzbox kam Erika als
    49307654321 - ohne Plus und ohne fuehrende Null. So
    gewaehlt sucht die Box eine Koelner Ortsnummer, die es nicht
    gibt. Die Vergleichsform ist dafuer schon richtig gebaut,
    also wird sie auch zum Waehlen genommen.

    Kurzwahlen und Nummern mit Stern oder Raute bleiben
    unberuehrt: **620 ist das eigene Geraet und darf nicht zu
    einer Ortsnummer werden."""
    roh = str(nummer or "")
    if "*" in roh or "#" in roh:
        return re.sub(r"[^\d+*#]", "", roh)
    fertig = vergleichsform(roh)
    return fertig or re.sub(r"[^\d+*#]", "", roh)


def netz(nummer):
    """Mobil, Festnetz oder Dienst - aus der Vorwahl.

    Die Bezeichnungen aus dem Google-Export waren unbrauchbar:
    Dort stand eine Festnetznummer als Mobile und eine
    Handynummer als Home, und bei dreiundvierzig von
    fuenfundfuenfzig Nummern stand gar nichts. Die Vorwahl
    luegt nicht.

    Das Feld art bleibt daneben fuer zuhause und arbeit. Wer
    nur noch ein Handy hat, dem hilft mobil nicht weiter."""
    ziffern = "".join(z for z in str(nummer or "") if z.isdigit())

    if ziffern.startswith("0049"):
        ziffern = "0" + ziffern[4:]
    elif ziffern.startswith("49") and len(ziffern) > 10:
        ziffern = "0" + ziffern[2:]

    if not ziffern:
        return "unbekannt"
    if not ziffern.startswith("0"):
        return "dienst"
    if len(ziffern) < 7:
        return "dienst"
    if ziffern[:3] in ("015", "016", "017"):
        return "mobil"
    if ziffern[:4] in ("0800", "0900", "0180", "0137"):
        return "dienst"
    return "festnetz"


# Was der Benutzer sagt und was im Buch steht, ist selten dasselbe
# Wort. Er sagt Handy, dort steht mobil. Er sagt privat, dort
# steht zuhause.
SINNVERWANDT = {
    "mobil": ("mobil", "mobile", "handy", "handynummer",
              "mobiltelefon", "mobilnummer", "mobilfunk"),
    "festnetz": ("festnetz", "festnetznummer", "festnetzanschluss",
                 "festanschluss", "apparat"),
    "zuhause": ("zuhause", "zu hause", "privat", "daheim",
                "wohnung", "haus", "privatnummer"),
    "arbeit": ("arbeit", "buero", "bureau", "geschaeftlich",
               "dienstlich", "firma", "arbeitsstelle", "job"),
}


def _begriff(wort):
    """Uebersetzt ein gesprochenes Wort in einen der vier
    Begriffe. Unbekanntes bleibt, wie es kam."""
    wort = (wort or "").strip().lower()
    wort = (wort.replace("\u00fc", "u").replace("\u00f6", "o")
                .replace("\u00e4", "a").replace("\u00df", "ss"))
    for begriff, woerter in SINNVERWANDT.items():
        if wort in woerter:
            return begriff
        for einzeln in woerter:
            if einzeln in wort:
                return begriff
    return wort


def nummer_waehlen(nummern, wunsch):
    """Die passende Nummer zu einem Wunsch wie mobil oder arbeit.

    Gibt None zurueck, wenn keine passt. Dann wird gefragt -
    frueher fiel die Wahl still auf die erste Nummer, und wer
    nicht sehen kann, welche gewaehlt wurde, merkt den Fehler
    erst am falschen Anschluss."""
    gesucht = _begriff(wunsch)
    if not gesucht:
        return None

    # Erst das gepflegte Feld: zuhause und arbeit sind genauer
    # als das Netz, weil der Benutzer sie selbst eingetragen hat.
    for eintrag in nummern:
        if _begriff(eintrag.get("art")) == gesucht:
            return eintrag

    # Dann das Netz aus der Vorwahl.
    for eintrag in nummern:
        if netz(eintrag.get("nummer")) == gesucht:
            return eintrag

    return None


def lesbar(nummer):
    """Die Nummer ohne Trennzeichen, wie sie gespeichert wird."""
    return re.sub(r"[^\d+*#]", "", str(nummer or ""))


def _jetzt():
    return datetime.datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------- Lesen

def laden():
    """Das ganze Telefonbuch.

    Fehlt die Datei, kommt ein leeres zurueck - nicht ein
    Fehler. Ein Programm, das ohne Telefonbuch gar nicht mehr
    startet, waere schlimmer als eines ohne Kontakte."""
    if not os.path.isfile(DATEI):
        return {"eintraege": [], "stand": ""}
    try:
        with open(DATEI, "r", encoding="utf-8-sig") as f:
            daten = json.load(f)
    except Exception as e:
        log("Telefonbuch lesen: %s" % e, "error")
        return {"eintraege": [], "stand": ""}
    if not isinstance(daten, dict):
        return {"eintraege": [], "stand": ""}
    daten.setdefault("eintraege", [])
    return daten


def alle():
    """Alle Eintraege, nach Namen sortiert."""
    eintraege = laden().get("eintraege") or []
    return sorted(eintraege, key=lambda e: (e.get("name") or "").lower())


def anzahl():
    return len(laden().get("eintraege") or [])


# Woerter, die in einem gesprochenen Namen stehen, aber nicht
# zum Namen gehoeren. Der Benutzer sagt mein Handy, im Buch steht
# Handy - ohne diese Liste findet die Suche nichts, und er kann
# nicht nachsehen, woran es liegt.
FUELLWOERTER = {
    "mein", "meine", "meinen", "meinem", "meiner", "meins",
    "der", "die", "das", "den", "dem", "des",
    "bei", "von", "zu", "zum", "zur", "an", "auf",
    "bitte", "mal", "doch", "eben", "nummer", "rufnummer",
    "telefon", "telefonnummer", "kontakt", "eintrag",
}


def _kern(text):
    """Der Name ohne Fuellwoerter, klein geschrieben."""
    woerter = re.findall(r"[\wäöüß]+", (text or "").lower())
    ohne = [w for w in woerter if w not in FUELLWOERTER]
    return " ".join(ohne or woerter)


def suchen(name):
    """Eintraege, deren Name passt.

    Vier Stufen, von genau nach ungenau. Die Erkennung liefert
    Eigennamen selten buchstabengetreu - aus Erika wurde
    schon Erikka und Erika-Hilde -, und der Benutzer spricht
    nicht in Karteikarten: Er sagt mein Handy, nicht Handy."""
    roh = (name or "").strip().lower()
    if not roh:
        return []

    gesucht = _kern(roh)
    eintraege = laden().get("eintraege") or []
    if not eintraege:
        return []

    # Eins: genau, mit und ohne Fuellwoerter.
    genau = [e for e in eintraege
             if (e.get("name") or "").lower() == roh
             or _kern(e.get("name")) == gesucht]
    if genau:
        return genau

    # Zwei: der eine Name steckt im anderen.
    teil = [e for e in eintraege
            if gesucht and (gesucht in _kern(e.get("name"))
                            or _kern(e.get("name")) in gesucht)]
    if teil:
        return teil

    # Drei: ein einzelnes Wort trifft. Handy in Handy der Benutzer.
    worte = set(gesucht.split())
    wortweise = [e for e in eintraege
                 if worte & set(_kern(e.get("name")).split())]
    if wortweise:
        return wortweise

    # Vier: aehnlich genug. Erst hier wird geraten, und nur
    # knapp.
    import difflib
    namen = {_kern(e.get("name")): e for e in eintraege}
    treffer = difflib.get_close_matches(gesucht, list(namen.keys()),
                                        n=3, cutoff=0.72)
    return [namen[t] for t in treffer]


def name_zu_nummer(nummer):
    """Wer hat diese Nummer? Fuer eingehende Anrufe."""
    gesucht = vergleichsform(nummer)
    if not gesucht:
        return ""
    for eintrag in laden().get("eintraege") or []:
        for n in eintrag.get("nummern") or []:
            if n.get("vergleich") == gesucht:
                return eintrag.get("name") or ""
    return ""


# -------------------------------------------------- Schreiben

def _signatur(eintrag):
    """Kurzer Fingerabdruck von Name, Notiz und Nummern. Aendert er
    sich, wurde der Eintrag veraendert."""
    nummern = sorted(
        (str(n.get("art") or ""), vergleichsform(n.get("nummer")))
        for n in (eintrag.get("nummern") or []) if isinstance(n, dict))
    roh = json.dumps([str(eintrag.get("name") or ""),
                      str(eintrag.get("notiz") or ""), nummern],
                     ensure_ascii=False)
    return hashlib.sha1(roh.encode("utf-8")).hexdigest()[:16]


def _stand_ms(text):
    try:
        return int(datetime.datetime.fromisoformat(str(text)).timestamp()
                   * 1000)
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


def _stempeln(daten, alt):
    """Gibt jedem Eintrag eine Kennung (id) und den Zeitpunkt seiner
    letzten Aenderung (geaendert, Millisekunden seit 1970, UTC). Das
    braucht der Abgleich mit dem Handy (docs/KOPPLUNG_PROTOKOLL.md).

    Ein Eintrag, dessen Fingerabdruck (sig) noch stimmt, behaelt seinen
    Zeitpunkt. Ein Eintrag aus der Zeit vor dem Abgleich (ohne sig) und
    unveraendert gegenueber der Datei bekommt den frueheren Stand der
    Datei, alles andere bekommt jetzt."""
    alte_sig = {_signatur(e) for e in (alt.get("eintraege") or [])
                if isinstance(e, dict)}
    alter_stand = _stand_ms(alt.get("stand"))
    if not alter_stand:
        try:
            alter_stand = int(os.path.getmtime(DATEI) * 1000)
        except OSError:
            alter_stand = 0
    jetzt = int(time.time() * 1000)
    for eintrag in daten.get("eintraege") or []:
        if not isinstance(eintrag, dict):
            continue
        if not eintrag.get("id"):
            eintrag["id"] = uuid.uuid4().hex
        sig = _signatur(eintrag)
        if eintrag.get("sig") == sig and "geaendert" in eintrag:
            continue
        if ("sig" not in eintrag and sig in alte_sig and alter_stand):
            eintrag["geaendert"] = alter_stand
        else:
            eintrag["geaendert"] = jetzt
        eintrag["sig"] = sig


def speichern(daten):
    """Schreibt das Telefonbuch, mit Sicherung."""
    _stempeln(daten, laden())
    daten["stand"] = _jetzt()
    if os.path.isfile(DATEI):
        try:
            shutil.copy2(DATEI, DATEI + ".bak")
        except Exception as e:
            log("Telefonbuch sichern: %s" % e, "warning")
    with open(DATEI, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=2)
    return daten


def eintragen(name, nummer, art="", notiz="", quelle="sprache"):
    """Legt einen Eintrag an oder ergaenzt einen vorhandenen.

    Gibt zurueck, was geschehen ist: neu, ergaenzt oder
    vorhanden. Das Modell soll es sagen koennen - wer nicht
    sehen kann, was in einer Datei steht, muss es hoeren."""
    name = (name or "").strip()
    if not name:
        return "fehler", "Ohne Namen geht es nicht."

    roh = waehlbar(nummer)
    if not roh:
        return "fehler", "Ohne Rufnummer geht es nicht."
    vergleich = vergleichsform(roh)

    daten = laden()
    eintraege = daten.setdefault("eintraege", [])

    for eintrag in eintraege:
        if (eintrag.get("name") or "").lower() != name.lower():
            continue
        for n in eintrag.get("nummern") or []:
            if n.get("vergleich") == vergleich:
                return "vorhanden", name
        eintrag.setdefault("nummern", []).append(
            {"art": art, "nummer": roh, "vergleich": vergleich})
        if notiz:
            eintrag["notiz"] = notiz
        speichern(daten)
        return "ergaenzt", name

    eintraege.append({
        "name": name,
        "nummern": [{"art": art, "nummer": roh,
                     "vergleich": vergleich}],
        "quelle": quelle,
        "notiz": notiz,
    })
    speichern(daten)
    return "neu", name


def loeschen(name):
    """Loescht einen Eintrag vollstaendig.

    Gibt zurueck, wie viele geloescht wurden. Bei mehreren
    Treffern wird nichts geloescht - wer nicht sehen kann, was
    verschwindet, darf nicht raten."""
    gesucht = (name or "").strip().lower()
    if not gesucht:
        return 0, []

    daten = laden()
    eintraege = daten.get("eintraege") or []
    treffer = [e for e in eintraege
               if (e.get("name") or "").lower() == gesucht]

    if not treffer:
        treffer = [e for e in eintraege
                   if gesucht in (e.get("name") or "").lower()]

    if len(treffer) != 1:
        return 0, [e.get("name") for e in treffer]

    daten["eintraege"] = [e for e in eintraege if e is not treffer[0]]
    speichern(daten)
    return 1, [treffer[0].get("name")]


def nummer_loeschen(name, nummer):
    """Loescht eine einzelne Nummer, nicht den ganzen Eintrag."""
    vergleich = vergleichsform(nummer)
    daten = laden()
    for eintrag in daten.get("eintraege") or []:
        if (eintrag.get("name") or "").lower() != (name or "").lower():
            continue
        vorher = len(eintrag.get("nummern") or [])
        eintrag["nummern"] = [n for n in eintrag.get("nummern") or []
                              if n.get("vergleich") != vergleich]
        nachher = len(eintrag["nummern"])
        if nachher == 0:
            daten["eintraege"] = [e for e in daten["eintraege"]
                                  if e is not eintrag]
        if vorher != nachher:
            speichern(daten)
            return True
    return False


# -------------------------------------------------- Einlesen

def aus_fritzbox():
    """Uebernimmt die Kontakte aus der Fritzbox.

    Interne Eintraege bleiben draussen. Sie sind Geraete, keine
    Menschen, und in der Namenssuche stoeren sie nur."""
    try:
        import assi_fritzbox as FRITZ
        buch = FRITZ.telefonbuch_holen(erzwingen=True)
    except Exception as e:
        log("Fritzbox-Telefonbuch: %s" % e, "error")
        return 0, 0

    if not buch:
        return 0, 0

    paare = buch.items() if isinstance(buch, dict) else []
    neu = uebersprungen = 0

    for nummer, name in paare:
        if not name or any(w in str(name).lower() for w in INTERN):
            uebersprungen += 1
            continue
        art, _ = eintragen(str(name), str(nummer), quelle="fritzbox")
        if art in ("neu", "ergaenzt"):
            neu += 1
        else:
            uebersprungen += 1

    return neu, uebersprungen


def _name_aus_zeile(zeile):
    """Baut den Namen aus den Spalten von Google Kontakte.

    Google legt Vor-, Mittel- und Nachnamen getrennt ab. Wer nur
    die erste gefuellte Namensspalte nimmt, bekommt bloss den
    Vornamen - aus Erika Meier wuerde Erika, und im
    Telefonbuch staenden dann drei Personen namens Michael.

    Firmen und Praxen haben oft gar keinen Vornamen, dafuer
    einen Organisationsnamen."""
    teile = [(zeile.get(s) or "").strip()
             for s in ("First Name", "Middle Name", "Last Name")]
    name = " ".join(t for t in teile if t).strip()
    if name:
        return name

    for spalte in ("File As", "Organization Name", "Nickname",
                   "Name", "Display Name"):
        wert = (zeile.get(spalte) or "").strip()
        if wert:
            return wert
    return ""


def aus_google_csv(pfad):
    """Liest eine Kontaktdatei aus Google Kontakte.

    Google gibt beim Ausfuehren als CSV eine Datei mit rund
    dreissig Spalten. Gebraucht werden der Name und die
    Rufnummern - je Kontakt bis zu vier, unter Phone 1 bis
    Phone 4.

    Die Art der Nummer steht in der Spalte daneben und heisst
    Label, nicht Type. Sie wird nur uebernommen, wenn ein
    Kontakt mehrere Nummern hat: Bei einer einzigen Nummer
    waere mobil nur ein Anhaengsel, das beim Anrufen im Weg
    steht."""
    import csv

    if not os.path.isfile(pfad):
        return 0, 0, "Die Datei gibt es nicht."

    neu = uebersprungen = 0

    try:
        with open(pfad, "r", encoding="utf-8-sig", newline="") as f:
            leser = csv.DictReader(f)
            spalten = leser.fieldnames or []

            nummernspalten = [s for s in spalten if s
                              and "phone" in s.lower()
                              and "value" in s.lower()]

            if not nummernspalten:
                return 0, 0, ("In der Datei stehen keine "
                              "Rufnummern-Spalten.")

            for zeile in leser:
                name = _name_aus_zeile(zeile)
                if not name:
                    uebersprungen += 1
                    continue

                # Erst sammeln, dann eintragen: Ob die Art
                # gebraucht wird, entscheidet sich erst, wenn
                # feststeht wie viele Nummern es sind.
                gefunden = []
                for spalte in nummernspalten:
                    roh = (zeile.get(spalte) or "").strip()
                    if not roh:
                        continue
                    art_spalte = spalte.replace("Value", "Label")
                    art = (zeile.get(art_spalte) or "").strip()
                    # Mehrere Nummern in einem Feld trennt Google
                    # mit drei Doppelpunkten.
                    for einzeln in roh.split(":::"):
                        einzeln = einzeln.strip()
                        if einzeln:
                            gefunden.append((einzeln, art))

                if not gefunden:
                    uebersprungen += 1
                    continue

                mehrere = len(gefunden) > 1
                for nummer, art in gefunden:
                    was, _ = eintragen(name, nummer,
                                       art=art if mehrere else "",
                                       quelle="google")
                    if was in ("neu", "ergaenzt"):
                        neu += 1

    except Exception as e:
        log("Google-CSV: %s" % e, "error")
        return neu, uebersprungen, "Die Datei war nicht lesbar: %s" % e

    return neu, uebersprungen, ""


def aus_vcard(pfad):
    """Liest eine vCard-Datei, wie Google sie ebenfalls anbietet.

    vCard ist zeilenweise und braucht keine Bibliothek: FN ist
    der Anzeigename, TEL die Rufnummer."""
    if not os.path.isfile(pfad):
        return 0, 0, "Die Datei gibt es nicht."

    neu = uebersprungen = 0
    name = ""
    nummern = []

    try:
        with open(pfad, "r", encoding="utf-8-sig",
                  errors="replace") as f:
            for zeile in f:
                zeile = zeile.strip()
                gross = zeile.upper()

                if gross.startswith("BEGIN:VCARD"):
                    name, nummern = "", []
                elif gross.startswith("FN:"):
                    name = zeile[3:].strip()
                elif gross.startswith("TEL"):
                    teil = zeile.split(":", 1)
                    if len(teil) == 2 and teil[1].strip():
                        art = ""
                        if "CELL" in gross or "MOBILE" in gross:
                            art = "mobil"
                        elif "HOME" in gross:
                            art = "privat"
                        elif "WORK" in gross:
                            art = "arbeit"
                        nummern.append((teil[1].strip(), art))
                elif gross.startswith("END:VCARD"):
                    if name and nummern:
                        for nummer, art in nummern:
                            was, _ = eintragen(name, nummer, art=art,
                                               quelle="google")
                            if was in ("neu", "ergaenzt"):
                                neu += 1
                    else:
                        uebersprungen += 1
                    name, nummern = "", []

    except Exception as e:
        log("vCard: %s" % e, "error")
        return neu, uebersprungen, "Die Datei war nicht lesbar: %s" % e

    return neu, uebersprungen, ""


if __name__ == "__main__":
    daten = laden()
    eintraege = daten.get("eintraege") or []
    print("Eintraege:", len(eintraege))
    print("Stand:", daten.get("stand") or "nie")
    print()
    for eintrag in alle():
        nummern = ", ".join(n.get("nummer", "")
                            for n in eintrag.get("nummern") or [])
        print("  %-24s %s" % (eintrag.get("name"), nummern))
