"""Assistenz - Agentenprofile fuer die Fachbereiche.

Bisher stand der Zusatztext je Fachbereich fest im Code von
assi_fuehrer.py. Jede Feinheit - ein anderer Tonfall, ein Detail
ueber eine bestimmte Person - brauchte eine Codeaenderung.

Hier liegt er stattdessen als Profil: ein Name, eine kurze
Hauptaufgabe und eine Wissensbasis, die von Anfang an leer ist
und die der Benutzer im Laufe der Zeit selbst befuellt - ueber die
Agentenverwaltung (assi_agentenbild.py), ohne Code anzufassen.

NUR DAS EINE PASSENDE PROFIL WIRD GELADEN

Vier Profile auf einmal in jede Anfrage zu haengen, waere derselbe
Fehler, an dem Hermes gescheitert ist: Je mehr Text vor jeder
Antwort mitgeschleppt wird, desto laenger dauert sie. assi_fuehrer
laedt deshalb ueber profil_text() immer nur das Profil des
tatsaechlich erkannten Fachbereichs. Fuer den kurzen Ueberblick,
wer wofuer zustaendig ist, reicht uebersicht_text() - eine Zeile
pro Agent, nicht deren vollstaendiges Wissen.
"""

import datetime
import json
import os

from assi_einstellungen import basis

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


DATEI = os.path.join(basis(), "agenten.json")

# Fachbereich ist der Schluessel - derselbe, den
# assi_absicht.fachbereich_erkennen liefert und den
# assi_werkzeuge.FACHBEREICHE benutzt.
VORGABE = {
    "mail": {
        "name": "Michael",
        "hauptaufgabe": (
            "Kuemmert sich um E-Mails. Sachlich-freundlich im Ton, "
            "formuliert Antworten immer erst als Entwurf zur "
            "Bestaetigung, schickt nie eigenmaechtig ab."),
        "wissensbasis": "",
    },
    "termine": {
        "name": "Florian",
        "hauptaufgabe": (
            "Kuemmert sich um Termine und den Kalender. Arbeitet "
            "genau, weist von selbst auf Ueberschneidungen mit "
            "bestehenden Terminen hin."),
        "wissensbasis": "",
    },
    "dateien": {
        "name": "Manfred",
        "hauptaufgabe": (
            "Kuemmert sich um Notizen, PDFs und die Ablage. Geht "
            "vorsichtig vor, fragt bei uneindeutigen Aktionen nach "
            "statt zu raten."),
        "wissensbasis": "",
    },
    "telefon": {
        "name": "Helga",
        "hauptaufgabe": (
            "Kuemmert sich um Anrufe, das Telefonbuch und die "
            "Kontakte. Kennt die Kontakte, schlaegt bei Rollen wie "
            "Schwiegermutter oder Chef im Kontaktbuch nach, "
            "bestaetigt vor dem Waehlen, wen sie anruft."),
        "wissensbasis": "",
    },
}

# Anzeige- und Aufzaehlreihenfolge - dieselbe wie in der Aufgabe genannt.
REIHENFOLGE = ("mail", "termine", "dateien", "telefon")


def _tiefe_kopie(daten):
    return json.loads(json.dumps(daten))


def laden():
    """Alle Profile, je Fachbereich eines. Fehlt die Datei oder
    fehlt darin ein Feld, gilt die Vorgabe dafuer."""
    ergebnis = _tiefe_kopie(VORGABE)
    if not os.path.isfile(DATEI):
        return ergebnis
    try:
        with open(DATEI, "r", encoding="utf-8") as f:
            gespeichert = json.load(f)
        if isinstance(gespeichert, dict):
            for bereich, profil in gespeichert.items():
                if bereich in ergebnis and isinstance(profil, dict):
                    for feld in ("name", "hauptaufgabe", "wissensbasis"):
                        if feld in profil:
                            ergebnis[bereich][feld] = profil[feld]
    except Exception as e:
        log("Agentenprofile lesen: %s" % e, "warning")
    return ergebnis


def speichern(daten):
    """Schreibt alle Profile zurueck."""
    zu_schreiben = dict(daten)
    zu_schreiben["stand"] = datetime.datetime.now().isoformat()
    try:
        with open(DATEI, "w", encoding="utf-8") as f:
            json.dump(zu_schreiben, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log("Agentenprofile schreiben: %s" % e, "error")


def profil(fachbereich):
    """Das Profil eines einzelnen Fachbereichs, oder None."""
    return laden().get(fachbereich)


def aendern(fachbereich, name=None, hauptaufgabe=None, wissensbasis=None):
    """Aendert nur die uebergebenen Felder eines Profils."""
    daten = laden()
    if fachbereich not in daten:
        return None
    eintrag = daten[fachbereich]
    if name is not None:
        eintrag["name"] = name.strip()
    if hauptaufgabe is not None:
        eintrag["hauptaufgabe"] = hauptaufgabe.strip()
    if wissensbasis is not None:
        eintrag["wissensbasis"] = wissensbasis.strip()
    speichern(daten)
    return eintrag


def uebersicht_text():
    """Eine kurze Zeile je Agent - wer wofuer zustaendig ist. Wird
    bei jeder Anfrage geladen, egal welcher Fachbereich erkannt
    wurde, damit auch im allgemeinen Gespraech beilaeufig auf
    einen Agenten verwiesen werden kann. Absichtlich kurz: das
    volle Profil folgt nur fuer den tatsaechlich erkannten
    Fachbereich, siehe profil_text()."""
    daten = laden()
    zeilen = []
    for bereich in REIHENFOLGE:
        eintrag = daten.get(bereich) or {}
        name = eintrag.get("name") or bereich
        kern = (eintrag.get("hauptaufgabe") or "").split(".")[0].strip()
        zeilen.append("%s: %s." % (name, kern) if kern else name + ".")
    return ("Intern arbeiten vier Namen fuer dich mit, nur fuer "
           "dich, nie eine eigene Ansprache nach aussen: "
           + " ".join(zeilen))


def profil_text(fachbereich, helfernamen=True):
    """Das volle Profil eines Fachbereichs als Zusatztext fuer den
    Gespraechsfuehrer - Hauptaufgabe und Wissensbasis. Nur fuer den
    erkannten Fachbereich geladen, nicht fuer alle vier: mehr Text
    vor jeder Antwort heisst mehr Zeit.

    helfernamen kommt aus den Einstellungen (Rueckmeldung, Vorgabe
    aus). Steht er aus, darf der interne Name nie fallen - dann
    bleibt es beim Verstanden-Signal, ganz ohne Namen."""
    eintrag = profil(fachbereich)
    if not eintrag:
        return ""
    name = eintrag.get("name") or fachbereich
    teile = ["Fuer dieses Anliegen bist du gerade intern %s - nur "
            "fuer dich, nie eine eigene Ansprache. %s"
            % (name, eintrag.get("hauptaufgabe") or "")]
    wissen = (eintrag.get("wissensbasis") or "").strip()
    if wissen:
        teile.append("Dazu weisst du: " + wissen)
    if helfernamen:
        teile.append("Erwaehnst du diesen Teil deiner Arbeit, dann "
                     "hoechstens beilaeufig in der dritten Person, "
                     "etwa %s kuemmert sich darum." % name)
    else:
        teile.append("Nenne diesen internen Namen niemals gegenueber "
                     "ihm. Sag hoechstens kurz und ohne Namen, dass "
                     "du dich darum kuemmerst.")
    return "\n\n".join(teile)


if __name__ == "__main__":
    for bereich in REIHENFOLGE:
        print(bereich, "->", profil(bereich))
    print()
    print(uebersicht_text())
    print()
    print(profil_text("telefon"))
