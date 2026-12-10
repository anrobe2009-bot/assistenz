"""Assistenz - die Sperrliste der Fritzbox.

WARUM DIE BOX UND NICHT DER RECHNER

Wer eine Nummer im Assistenten abweist, laesst das Mobilteil und
den Festnetzapparat weiterklingeln: Die Box verteilt einen Ruf an
alle Geraete, und ein einzelnes Geraet kann ihn nicht fuer alle
beenden. Nur die Sperrliste der Box selbst haelt einen Anruf
davon ab, ueberhaupt anzukommen.

WAS DIE BOX ANBIETET

Ueber TR-064, Dienst X_AVM-DE_OnTel, an der Box selbst
abgefragt statt aus dem Gedaechtnis geschrieben:

    GetCallBarringList          die Liste als Telefonbuch-Adresse
    GetCallBarringEntryByNum    ein Eintrag zu einer Nummer
    SetCallBarringEntry         anlegen
    DeleteCallBarringEntryUID   loeschen, ueber die Kennung

Ein Eintrag ist ein Telefonbuchkontakt mit category eins - so
unterscheidet die Box eine Sperre von einem gewoehnlichen
Kontakt.

DIE VERGLEICHSFORM ENTSCHEIDET

Dieselbe Nummer kommt mal mit Vorwahl, mal mit plus 49, mal mit
Leerzeichen. Verglichen wird deshalb ueber assi_telefonbuch,
nicht Zeichen fuer Zeichen - sonst steht dieselbe Nummer dreimal
in der Liste und wird trotzdem durchgestellt.

WER IM TELEFONBUCH STEHT, WIRD NICHT EINFACH GESPERRT

Das prueft nicht dieses Modul, sondern der Aufrufer. Hier steht
nur die Schnittstelle; die Vorsicht gehoert dorthin, wo der
Wunsch entsteht.
"""

import re
import xml.etree.ElementTree as ET

import assi_fritzbox as FRITZ

try:
    import assi_telefonbuch as BUCH
except Exception:
    BUCH = None

try:
    import requests
except Exception:
    requests = None

DIENST = "X_AVM-DE_OnTel"

# Kopf und Rumpf eines Sperreintrags. category eins ist das, was
# aus einem Kontakt eine Sperre macht.
VORLAGE = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<contact>'
    '<category>1</category>'
    '<person><realName>%s</realName></person>'
    '<telephony nid="1">'
    '<number type="home" prio="1" id="0">%s</number>'
    '</telephony>'
    '<services /><setup />'
    '<uniqueid></uniqueid>'
    '</contact>')


def _schuetzen(text):
    """Sonderzeichen, die sonst das XML zerreissen."""
    return (str(text or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def _vergleich(nummer):
    """Die Form, in der zwei Nummern verglichen werden."""
    if BUCH is not None:
        try:
            return BUCH.vergleichsform(nummer)
        except Exception:
            pass
    return re.sub(r"[^\d]", "", str(nummer or ""))


def _rufen(aktion, felder=None):
    """Eine Aktion des Dienstes aufrufen."""
    adresse, benutzer, passwort = "", "", ""
    try:
        werte = FRITZ._zugang()
        if isinstance(werte, (list, tuple)) and len(werte) >= 3:
            adresse, benutzer, passwort = werte[0], werte[1], werte[2]
        elif isinstance(werte, (list, tuple)) and len(werte) == 2:
            adresse, passwort = werte[0], werte[1]
    except Exception as fehler:
        return None, "Zugang nicht lesbar: %s" % fehler

    if not adresse:
        return None, "Keine Adresse der Fritzbox hinterlegt."

    try:
        art, pfad = FRITZ._pfad_fuer(DIENST)
    except Exception as fehler:
        return None, "Dienst nicht gefunden: %s" % fehler
    if not pfad:
        return None, "Die Box kennt den Dienst %s nicht." % DIENST

    try:
        antwort = FRITZ._soap(adresse, benutzer, passwort, pfad,
                              art, aktion, felder or {})
    except Exception as fehler:
        return None, "%s scheiterte: %s" % (aktion, fehler)
    return antwort, ""


def _text_aus(antwort, feldname):
    """Ein Feld aus der Antwort holen, gleich welcher Namensraum."""
    if antwort is None:
        return ""
    # Die Antwort kann Text oder schon geparst sein.
    if isinstance(antwort, str):
        treffer = re.search(
            r"<%s>(.*?)</%s>" % (feldname, feldname),
            antwort, re.S)
        return treffer.group(1).strip() if treffer else ""
    try:
        for feld in antwort.iter():
            if feld.tag.endswith(feldname):
                return (feld.text or "").strip()
    except Exception:
        pass
    return ""


# ------------------------------------------------------- Lesen

def liste():
    """Alle gesperrten Nummern.

    Zurueck kommt eine Liste aus Name, Nummer und Kennung. Die
    Kennung braucht es zum Loeschen - die Box loescht ueber sie,
    nicht ueber die Nummer."""
    antwort, fehler = _rufen("GetCallBarringList")
    if fehler:
        return [], fehler

    ziel = _text_aus(antwort, "NewPhonebookURL")
    if not ziel:
        return [], "Die Box nennt keine Adresse der Sperrliste."
    if requests is None:
        return [], "Das Paket requests fehlt."

    try:
        seite = requests.get(ziel, timeout=8)
        if seite.status_code != 200:
            return [], ("Die Sperrliste antwortet mit %d."
                        % seite.status_code)
        baum = ET.fromstring(seite.content)
    except Exception as fehler:
        return [], "Sperrliste nicht lesbar: %s" % fehler

    eintraege = []
    for kontakt in baum.iter("contact"):
        name = ""
        person = kontakt.find("person")
        if person is not None:
            name = (person.findtext("realName") or "").strip()
        kennung = (kontakt.findtext("uniqueid") or "").strip()
        for nummer in kontakt.iter("number"):
            wert = (nummer.text or "").strip()
            if wert:
                eintraege.append({
                    "name": name,
                    "nummer": wert,
                    "kennung": kennung,
                })
    return eintraege, ""


def ist_gesperrt(nummer):
    """Steht diese Nummer schon auf der Sperrliste?"""
    gesucht = _vergleich(nummer)
    if not gesucht:
        return False
    eintraege, fehler = liste()
    if fehler:
        return False
    for eintrag in eintraege:
        if _vergleich(eintrag.get("nummer")) == gesucht:
            return True
    return False


def kennung_zu_nummer(nummer):
    """Die Kennung eines vorhandenen Eintrags, oder leer."""
    antwort, fehler = _rufen("GetCallBarringEntryByNum",
                             {"NewNumber": str(nummer or "")})
    if fehler:
        return "", fehler
    daten = _text_aus(antwort, "NewPhonebookEntryData")
    if not daten:
        return "", ""
    treffer = re.search(r"<uniqueid>(.*?)</uniqueid>", daten, re.S)
    return (treffer.group(1).strip() if treffer else ""), ""


# ------------------------------------------------------ Aendern

def sperren(nummer, name=""):
    """Legt eine Nummer auf die Sperrliste der Box.

    Zurueck kommt ein Paar aus Erfolg und Meldung. Die Meldung
    ist so formuliert, dass sie unveraendert gesprochen werden
    kann - wer nicht nachsehen kann, muss hoeren, was geschah."""
    roh = str(nummer or "").strip()
    if not roh:
        return False, "Ohne Nummer lässt sich nichts sperren."

    if ist_gesperrt(roh):
        return True, "Die Nummer stand schon auf der Sperrliste."

    daten = VORLAGE % (_schuetzen(name or "Gesperrt"),
                       _schuetzen(roh))
    antwort, fehler = _rufen("SetCallBarringEntry",
                             {"NewPhonebookEntryData": daten})
    if fehler:
        return False, fehler

    return True, ("Die Nummer ist gesperrt. Sie klingelt jetzt "
                  "an keinem Telefon mehr.")


def entsperren(nummer):
    """Nimmt eine Nummer wieder von der Sperrliste."""
    roh = str(nummer or "").strip()
    if not roh:
        return False, "Ohne Nummer lässt sich nichts entsperren."

    kennung, fehler = kennung_zu_nummer(roh)
    if fehler:
        return False, fehler
    if not kennung:
        return False, "Die Nummer steht nicht auf der Sperrliste."

    antwort, fehler = _rufen("DeleteCallBarringEntryUID",
                             {"NewPhonebookEntryUniqueID": kennung})
    if fehler:
        return False, fehler
    return True, "Die Sperre ist aufgehoben."


if __name__ == "__main__":
    # Nur lesen. Zeigt, was zurzeit gesperrt ist.
    eintraege, fehler = liste()
    if fehler:
        print("Fehler:", fehler)
    elif not eintraege:
        print("Die Sperrliste ist leer.")
    else:
        print("%d Eintraege:" % len(eintraege))
        for eintrag in eintraege:
            print("  %-20s %-18s %s"
                  % (eintrag["name"], eintrag["nummer"],
                     eintrag["kennung"]))
