# FILE: assi_einstellungen.py
"""Lisa - Einstellungen.

Laedt einstellungen.json, .env und .env.fritzbox und liefert
Vorgabewerte, wenn eine Datei fehlt. Wird von allen Modulen benutzt,
die wissen muessen, ob eine Freigabe gesetzt ist oder wo ein
Zugangsdatum steht.

Keine Ausnahme beim Fehlen einer Datei: fehlt eine der drei Dateien,
gilt einfach die Vorgabe, bis der Benutzer sie in den Einstellungen setzt.

Schluessel und Passwoerter stehen nie in einstellungen.json, nur in
.env und .env.fritzbox. Wird eine der beiden Dateien beim Speichern
veraendert, sichert eine .bak-Kopie den alten Stand.
"""

import os
import sys
import json
import shutil
import logging
import re
import tempfile

_log = logging.getLogger("assistenz.einstellungen")

from dotenv import dotenv_values


def basis():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


EINSTELLUNGEN_DATEI = os.path.join(basis(), "einstellungen.json")
ENV_DATEI = os.path.join(basis(), ".env")
ENV_FRITZBOX_DATEI = os.path.join(basis(), ".env.fritzbox")

FESTE_WECKWOERTER = {
    "alexa": "Alexa",
    "hey_jarvis": "Hey Jarvis",
    "hey_mycroft": "Hey Mycroft",
    "hey_rhasspy": "Hey Rhasspy",
}
WECKWORT_STANDARD = "alexa"

# Vorgabe, wenn einstellungen.json fehlt oder ein Feld darin fehlt.
VORGABE = {
    # PATCH-MARKE: radio-08-dezember
    # Lieblingssender: name und optional eine feste Adresse (url).
    # Sie gehen vor der Suche im Verzeichnis. Lautstaerke und letzter
    # Sender stehen in radio_zustand.json.
    "radio": {
        "lieblinge": [],
    },
    # PATCH-MARKE: notruf-kette-08-dezember
    # Die Rufkette des Notrufs: erst die Notfallkontakte der Reihe
    # nach (name, nummer, klingelzeit in Sekunden), zum Schluss 112
    # oder 110. Im Testmodus geht jeder Schritt an die Testnummer.
    "notruf": {
        "kontakte": [],
        "testmodus": False,
        "testnummer": "",
        "hinweise": "",
    },
    "freigaben": {
        "pc_zugriff": False,
        "email": False,
        "kalender": False,
        "kontakte": False,
        "drucker": False,
        "smart_home": False,
        "fritzbox": False,
        "handy": False,
        "hintergrundarbeit": False,
        "internet": False,
        "hausgemacht_autostart": False,
    },
    # Wie das Programm heisst und wen es anspricht. Beides waehlt
    # der Nutzer bei der Einrichtung; im Quelltext steht nichts fest.
    "name": "Assistent",
    "nutzer": "",
    # Wohnort fuer Wetter und Suche vor Ort. Leer, bis der Nutzer ihn
    # in den Einstellungen setzt.
    "wohnort": "",
    # Ortsvorwahl fuer Nummern ohne Vorwahl, zum Beispiel 030. Leer
    # heisst: nichts voranstellen.
    "ortsvorwahl": "",
    "weckwort": {
        "art": "fest",
        "name": FESTE_WECKWOERTER[WECKWORT_STANDARD],
        "modell_pfad": "weckwort_frei.json",
        "pruefung": False,
    },
    # Echounterdrueckung (module-echo-cancel, wie HAUSGEMACHT). Nur
    # Linux; bei Fehlern gelten die bisherigen Geraete.
    "echo_unterdrueckung": True,
    # PATCH-MARKE: weckwort-regler-17-oktober
    # Stufenlose Schwelle im Ruhezustand, 0.20 bis 0.90 (siehe
    # weckwort_schwelle). Der Wert fehlt hier mit Absicht: ohne ihn
    # laeuft beim ersten Aufruf die Uebernahme der alten Stufen.
    "stimme": {
        "name": "de-DE-ConradNeural",
        "geschwindigkeit": 0,
        "testsatz": "So klingt meine Stimme.",
        # PATCH-MARKE: audio-bereich-14-oktober
        # Prozent, wirkt sofort - anders als Stimme und
        # Geschwindigkeit braucht die Lautstaerke keinen Neustart,
        # sie wird bei jeder Synthese frisch gelesen.
        "lautstaerke": 100,
    },
    # PATCH-MARKE: audio-bereich-14-oktober
    # Das Ausgabegeraet ist bisher nur gespeichert, nicht mit der
    # tatsaechlichen Wiedergabe verdrahtet - die laeuft ueber Windows
    # Multimedia (MCI) und richtet sich nach dem Windows-Standard-
    # geraet. mikrofon_lage_gemeldet haelt fest, was beim letzten
    # Start zum Mikrofon gesagt wurde, damit dieselbe Meldung nicht
    # bei jedem Start wiederholt wird.
    "audio": {
        "ausgabegeraet": "",
        "mikrofon_lage_gemeldet": "",
    },
    # Wie sich der Assistent bemerkbar macht, ausser durch Sprache.
    # Vorgabe bei frischer Installation: alles an.
    "rueckmeldung": {
        "rahmen": True,
        "rahmen_breite": "mittel",
        # "anzeige_art" (welle_rahmen, nur_welle, nur_rahmen, aus) steht
        # bewusst nicht hier: fehlt sie, gilt die alte Rahmen-Angabe.
        "grossanzeige": True,
        "grossanzeige_anrufe": False,
        "schaubilder": True,
        # Sekunden, die das Nachfrage-Fenster nach einer Antwort
        # offenbleibt, ohne dass das Weckwort noetig ist. Null
        # heisst: kein Fenster, sofort zurueck zum Weckwort.
        "nachfrage_sekunden": 20,
        "nachfrage_ton": True,
        # Zwei Toene im Moment, in dem die Aufnahme endet - lange
        # bevor Whisper und der Gespraechsfuehrer fertig sind.
        "quittungston": True,
        # Ein kurzes gesprochenes Wort (Mach ich, Alles klar ...)
        # sobald ein Auftrag erkannt ist, bevor er ausgefuehrt wird.
        "verstanden_signal": True,
        # Ob die internen Helfernamen (Michael, Florian, Manfred,
        # Helga) beilaeufig genannt werden duerfen. Vorgabe aus -
        # ohne das sagt der Assistent nur sein Verstanden-Signal.
        "helfernamen": False,
    },
    # Welches Whisper-Modell die Spracherkennung laedt. small ist
    # schneller, base erkennt in der Messung etwas genauer.
    "spracherkennung": {
        "modell": "small",
    },
}

# Vorgabe, wenn .env.fritzbox fehlt oder ein Feld darin fehlt.
VORGABE_FRITZBOX = {
    "FRITZ_ADRESSE": "http://fritz.box:49000",
    "FRITZ_BENUTZER": "",
    "FRITZ_PASSWORT": "",
    "FRITZ_MONITOR_PORT": "1012",
    "FRITZ_MONITOR_AKTIV": "1",
    "FRITZ_LAND": "49",
    "FRITZ_VORWAHL": "221",
}


def _tiefe_kopie(d):
    return json.loads(json.dumps(d))


def lade_einstellungen():
    """Liest einstellungen.json. Fehlt die Datei oder ist sie kaputt,
    gilt die Vorgabe."""
    ergebnis = _tiefe_kopie(VORGABE)
    if not os.path.isfile(EINSTELLUNGEN_DATEI):
        return ergebnis
    try:
        with open(EINSTELLUNGEN_DATEI, "r", encoding="utf-8") as f:
            daten = json.load(f)
    except Exception:
        return ergebnis
    if not isinstance(daten, dict):
        return ergebnis
    for schluessel, wert in daten.items():
        if isinstance(wert, dict) and isinstance(ergebnis.get(schluessel), dict):
            ergebnis[schluessel].update(wert)
        else:
            ergebnis[schluessel] = wert
    ergebnis["weckwort"] = weckwort_konfig(ergebnis)
    return ergebnis


def speichere_einstellungen(daten):
    """Schreibt einstellungen.json. Die alte Fassung wird vorher als
    .bak gesichert."""
    pfad = os.fspath(EINSTELLUNGEN_DATEI)
    # Der Weckwort-Faden liest während des Speicherns weiter.
    datei = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=os.path.dirname(os.path.abspath(pfad)),
        delete=False)
    try:
        with datei:
            json.dump(daten, datei, ensure_ascii=False, indent=2)
        if os.path.isfile(pfad):
            shutil.copyfile(pfad, pfad + ".bak")
            shutil.copymode(pfad, datei.name)
        os.replace(datei.name, pfad)
    finally:
        if os.path.exists(datei.name):
            os.unlink(datei.name)


def freigabe(name):
    """True, wenn die Freigabe mit diesem Namen gesetzt ist."""
    return bool(lade_einstellungen().get("freigaben", {}).get(name, False))


def hausgemacht_verbinden():
    """Einwilligung zur Kopplung des Einkaufszettels an HAUSGEMACHT.

    "ja", "nein" oder "offen" (noch nicht entschieden). Nur ein
    gespeichertes "ja" erlaubt den Zugriff; fehlt der Wert, gilt
    "offen", auch in bestehenden Installationen."""
    wert = (lade_einstellungen().get("einkauf") or {}).get("hausgemacht")
    return wert if wert in ("ja", "nein") else "offen"


def setze_hausgemacht_verbinden(wert):
    """Die Entscheidung "ja" oder "nein" (oder "offen") speichern."""
    if wert not in ("ja", "nein", "offen"):
        raise ValueError("Ungültiger Wert für die HAUSGEMACHT-Kopplung")
    daten = lade_einstellungen()
    einkauf = dict(daten.get("einkauf") or {})
    einkauf["hausgemacht"] = wert
    daten["einkauf"] = einkauf
    speichere_einstellungen(daten)


def lade_env():
    """Liest die .env. Fehlt sie, kommt ein leeres Woerterbuch."""
    if not os.path.isfile(ENV_DATEI):
        return {}
    werte = dotenv_values(ENV_DATEI, encoding="utf-8-sig")
    return {k: v for k, v in werte.items() if v is not None}


def lade_env_fritzbox():
    """Liest die .env.fritzbox. Fehlt sie oder ein Feld darin, gilt
    die Vorgabe aus VORGABE_FRITZBOX."""
    ergebnis = dict(VORGABE_FRITZBOX)
    if os.path.isfile(ENV_FRITZBOX_DATEI):
        werte = dotenv_values(ENV_FRITZBOX_DATEI, encoding="utf-8-sig")
        ergebnis.update({k: v for k, v in werte.items() if v is not None})
    return ergebnis


def _aktualisiere_env_datei(pfad, werte):
    """Setzt die uebergebenen Schluessel in einer .env-Datei, ohne
    andere Zeilen anzutasten. Fehlende Schluessel werden angehaengt.
    Die alte Fassung wird vorher als .bak gesichert."""
    zeilen = []
    if os.path.isfile(pfad):
        shutil.copyfile(pfad, pfad + ".bak")
        with open(pfad, "r", encoding="utf-8-sig") as f:
            zeilen = f.read().splitlines()

    offen = dict(werte)
    neue_zeilen = []
    for zeile in zeilen:
        streifen = zeile.strip()
        if not streifen or streifen.startswith("#") or "=" not in streifen:
            neue_zeilen.append(zeile)
            continue
        schluessel = streifen.split("=", 1)[0].strip()
        if schluessel in offen:
            neue_zeilen.append(f"{schluessel}={offen.pop(schluessel)}")
        else:
            neue_zeilen.append(zeile)

    for schluessel, wert in offen.items():
        neue_zeilen.append(f"{schluessel}={wert}")

    with open(pfad, "w", encoding="utf-8") as f:
        f.write("\n".join(neue_zeilen) + "\n")
    try:
        os.chmod(pfad, 0o600)
        if os.path.isfile(pfad + ".bak"):
            os.chmod(pfad + ".bak", 0o600)
    except OSError:
        pass


def speichere_env(werte):
    """Setzt Schluessel in der .env, alle anderen Zeilen bleiben."""
    _aktualisiere_env_datei(ENV_DATEI, werte)


def gemini_schluessel_gesetzt(pfad=None):
    """Steht ein GEMINI_API_KEY in der .env? Gibt nur ja oder nein
    zurueck, nie den Schluessel."""
    pfad = pfad or ENV_DATEI
    if not os.path.isfile(pfad):
        return False
    werte = dotenv_values(pfad, encoding="utf-8-sig")
    return bool((werte.get("GEMINI_API_KEY") or "").strip())


def speichere_gemini_schluessel(wert, pfad=None):
    """Schreibt GEMINI_API_KEY in die .env: alte Zeile ersetzen,
    alle anderen Zeilen unveraendert, Dateirechte 600. Anders als
    _aktualisiere_env_datei bleibt keine .bak-Kopie mit dem alten
    Schluessel liegen. Der Schluessel wird nicht protokolliert."""
    wert = (wert or "").strip()
    if not wert or "\n" in wert or "\r" in wert:
        raise ValueError("kein brauchbarer Schluessel")
    pfad = pfad or ENV_DATEI
    zeilen = []
    if os.path.isfile(pfad):
        with open(pfad, "r", encoding="utf-8-sig") as f:
            zeilen = f.read().splitlines()
    neu = []
    ersetzt = False
    for zeile in zeilen:
        streifen = zeile.strip()
        if (streifen and not streifen.startswith("#")
                and "=" in streifen
                and streifen.split("=", 1)[0].strip()
                == "GEMINI_API_KEY"):
            if not ersetzt:
                neu.append("GEMINI_API_KEY=%s" % wert)
                ersetzt = True
            continue
        neu.append(zeile)
    if not ersetzt:
        neu.append("GEMINI_API_KEY=%s" % wert)
    inhalt = "\n".join(neu) + "\n"
    zwischen = pfad + ".neu"
    fd = os.open(zwischen, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(inhalt)
    try:
        os.chmod(zwischen, 0o600)
    except OSError:
        pass
    os.replace(zwischen, pfad)
    try:
        os.chmod(pfad, 0o600)
    except OSError:
        pass


def speichere_env_fritzbox(werte):
    """Setzt Schluessel in der .env.fritzbox, alle anderen Zeilen
    bleiben."""
    _aktualisiere_env_datei(ENV_FRITZBOX_DATEI, werte)


def name():
    """Wie das Programm heisst. Vorgabe Assistent."""
    return (lade_einstellungen().get("name") or "Assistent").strip()


def nutzer():
    """Wie das Programm den Menschen anspricht.

    Leer ist ausdruecklich erlaubt und die Vorgabe: Ohne Anrede zu
    reden ist besser, als jemanden mit einem falschen Namen
    anzusprechen."""
    return (lade_einstellungen().get("nutzer") or "").strip()


def wohnort():
    """Der Wohnort des Nutzers aus den Einstellungen. Vorgabe: leer."""
    return (lade_einstellungen().get("wohnort") or "").strip()


# PATCH-MARKE taufe-zwei
def stimme():
    """Der Name der Sprechstimme aus den Einstellungen.

    PATCH-MARKE stimme-aus-einstellungen
    Frueher stand die Stimme fest in assi_stimme. Das
    Einstellungsfenster speicherte den gewaehlten Wert, und
    niemand las ihn - wer eine weibliche Stimme einstellte,
    bekam weiter die maennliche und konnte den Grund nicht
    sehen.

    Faellt der Wert weg, gilt Katja. Ein Programm, das wegen
    einer fehlenden Einstellung gar nicht mehr spricht, waere
    schlimmer als eines mit der falschen Stimme."""
    daten = lade_einstellungen()
    wert = (daten.get("stimme") or {}).get("name")
    if isinstance(wert, str) and wert.strip():
        return wert.strip()
    return "de-DE-KatjaNeural"


def stimme_tempo():
    """Die Sprechgeschwindigkeit als Prozentwert fuer edge-tts.

    PATCH-MARKE stimme-aus-einstellungen
    Gespeichert wird eine Zahl wie minus zehn oder plus zwanzig.
    edge-tts erwartet daraus einen Text wie -10% oder +20%."""
    daten = lade_einstellungen()
    wert = (daten.get("stimme") or {}).get("geschwindigkeit", 0)
    try:
        zahl = int(wert)
    except Exception:
        zahl = 0
    zahl = max(-50, min(50, zahl))
    return "%+d%%" % zahl


def stimme_lautstaerke():
    """Die Lautstaerke der Sprachausgabe in Prozent: 50, 70, 85
    oder 100. Vorgabe 100 - volle Lautstaerke, bis der Benutzer sie
    ausdruecklich senkt."""
    daten = lade_einstellungen()
    wert = (daten.get("stimme") or {}).get("lautstaerke", 100)
    try:
        zahl = int(wert)
    except Exception:
        zahl = 100
    return zahl if zahl in (50, 70, 85, 100) else 100


def stimme_lautstaerke_edge_tts():
    """Dieselbe Lautstaerke als Text fuer edge-tts: eine Abweichung
    von hundert Prozent, zum Beispiel -30% bei siebzig Prozent."""
    return "%+d%%" % (stimme_lautstaerke() - 100)


def vorlesen():
    """Ob Kacheln beim Halten vorgelesen werden.

    PATCH-MARKE: vorlesen-anbinden-12-august
    Vorgabe an: Wer es nicht braucht, schaltet es ab; wer es
    braucht und nichts davon weiss, haette es sonst nie."""
    try:
        return bool(_laden().get("vorlesen", True))
    except Exception:
        return True


def weckwort_konfig(daten=None):
    """Übernimmt auch die alte Einstellung mit einem openWakeWord-Modellnamen."""
    if daten is None:
        daten = lade_einstellungen()
    roh = daten.get("weckwort")
    konfig = dict(VORGABE["weckwort"])
    if isinstance(roh, dict):
        konfig.update(roh)
    elif isinstance(roh, str) and roh.strip():
        konfig["name"] = roh.strip()
    if konfig["art"] != "frei":
        konfig["art"] = "fest"
        modell = festes_weckwort_modell(konfig["name"])
        konfig["name"] = FESTE_WECKWOERTER.get(modell, modell)
    return konfig


def festes_weckwort_modell(name):
    if not isinstance(name, str) or not name.strip():
        return WECKWORT_STANDARD
    kennung = name.strip().lower().replace(" ", "_")
    return kennung if kennung in FESTE_WECKWOERTER else name.strip()


def freies_weckwort_pfad(konfig):
    from pathlib import Path
    from assi_plattform import datenordner

    return Path(datenordner()) / konfig["modell_pfad"]


# Die Erkennung setzt den Ersatznamen für genau die fehlgeschlagene Konfiguration.
_weckwort_rueckfall = None


def weckwort_rueckfall_setzen(konfig):
    global _weckwort_rueckfall
    _weckwort_rueckfall = konfig


def weckwort():
    """Anzeigename des aktiven Weckworts, auch beim Rückfall."""
    konfig = weckwort_konfig()
    if konfig == _weckwort_rueckfall:
        return FESTE_WECKWOERTER[WECKWORT_STANDARD]
    name = konfig["name"]
    return name.strip() if isinstance(name, str) else ""


def weckwort_muster(name=None):
    teile = re.findall(r"[^\W_]+", weckwort() if name is None else name)
    if not teile:
        return r"(?!)"
    return r"(?<!\w)" + r"[\W_]+".join(map(re.escape, teile)) + r"(?!\w)"


def ohne_weckwort(text, *, anrede=False, am_ende=False):
    """Entfernt das aktive Weckwort am Satzanfang, optional auch am Satzende."""
    text = (text or "").strip()
    wort = weckwort_muster()
    gruss = r"(?:(?:hey|hallo)[\s,]+)?" if anrede else ""
    neu, ersetzt = re.subn(r"^" + gruss + wort + r"[\s,.:;!?-]*",
                           "", text, count=1, flags=re.IGNORECASE)
    if am_ende and not ersetzt:
        neu = re.sub(r"[\s,]*" + wort + r"[\s,.:;!?-]*$",
                     "", neu, count=1, flags=re.IGNORECASE)
    return neu


ANZEIGE_ARTEN = ("welle_rahmen", "nur_welle", "nur_rahmen", "aus")


def anzeige_art():
    """Wie sich der Zustand zeigt: welle_rahmen (Vorgabe), nur_welle,
    nur_rahmen oder aus. Fehlt die Angabe, gilt die alte Rahmen-
    Einstellung: Rahmen an heisst Welle und Rahmen, Rahmen aus heisst
    aus (wer den Rahmen abgeschaltet hat, wollte weniger Anzeige)."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    wert = str(daten.get("anzeige_art") or "").strip().lower()
    if wert in ANZEIGE_ARTEN:
        return wert
    return "welle_rahmen" if daten.get("rahmen", True) else "aus"


def rahmen_an():
    """Ob der Randrahmen als Zustandsanzeige erscheint."""
    return anzeige_art() in ("welle_rahmen", "nur_rahmen")


def welle_an():
    """Ob die Sprachwelle in der Bildschirmmitte erscheint."""
    return anzeige_art() in ("welle_rahmen", "nur_welle")


def rahmen_breite():
    """schmal, mittel oder breit. Vorgabe mittel."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    wert = str(daten.get("rahmen_breite") or "mittel").strip().lower()
    return wert if wert in ("schmal", "mittel", "breit") else "mittel"


def grossanzeige_an():
    """Ob Timer und Anruf gross in der Bildschirmmitte erscheinen.
    Vorgabe an."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("grossanzeige", True))


def grossanzeige_anrufe_an():
    """Ob auch Anrufe gross eingeblendet werden. Vorgabe aus: Der
    Gespraechszustand steht im Assistenzfenster beim Auflegen-Knopf."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("grossanzeige_anrufe", False))


def grossanzeige_gemerkt():
    """Gemerkte Zustand der Grossanzeige: (klein, pos_gross, pos_klein).
    Positionen sind [x, y] oder None."""
    daten = lade_einstellungen().get("rueckmeldung") or {}

    def pos(wert):
        try:
            return (int(wert[0]), int(wert[1]))
        except Exception:
            return None
    return (bool(daten.get("grossanzeige_klein", False)),
            pos(daten.get("grossanzeige_pos_gross")),
            pos(daten.get("grossanzeige_pos_klein")))


def schaubilder_an():
    """Ob das grosse Wetter-Schaubild fuer vierzehn Tage erscheint.
    Vorgabe an."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("schaubilder", True))


def nachfrage_sekunden(rueckmeldung=None):
    """Wie lange das Nachfrage-Fenster nach einer Antwort offen-
    bleibt: 0, 3, 5, 8, 12, 20 oder 30 Sekunden. Vorgabe 20.
    Null heisst kein Fenster - sofort zurueck zum Weckwort."""
    if rueckmeldung is None:
        rueckmeldung = lade_einstellungen().get("rueckmeldung") or {}
    vorgabe = VORGABE["rueckmeldung"]["nachfrage_sekunden"]
    try:
        wert = int(rueckmeldung.get("nachfrage_sekunden", vorgabe))
    except (TypeError, ValueError, OverflowError):
        return vorgabe
    return wert if wert in (0, 3, 5, 8, 12, 20, 30) else vorgabe


def nachfrage_ohne_weckwort():
    """Ob Rueckfragen und das Nachfrage-Fenster ohne erneutes Weckwort
    zuhoeren duerfen. Vorgabe aus (seit 8.12.2026): Sie hoert nur auf
    ihren Namen. Telefon-, Notruf- und Kontaktanlegen-Rueckfragen sind
    davon ausgenommen."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("nachfrage_ohne_weckwort", False))


def startbegruessung_an():
    """Ob beim Start ein Bereit-Satz gesprochen wird. Vorgabe aus: Sie
    redet nicht von selbst los."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("startbegruessung", False))


def nachfrage_ton_an():
    """Ob am Ende des Nachfrage-Fensters ein leiser Ton kommt.
    Vorgabe an."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("nachfrage_ton", True))


def auto_alarme_an():
    """Ob die Assistenz Alarme fuer alle Termine der naechsten 14 Tage
    von selbst einrichtet. Vorgabe an."""
    daten = lade_einstellungen().get("alarme") or {}
    return bool(daten.get("termine_automatisch", True))


def setze_auto_alarme(an):
    """Schaltet die automatischen Termin-Alarme (nur dieser Schluessel)."""
    daten = lade_einstellungen()
    alarme = dict(daten.get("alarme") or {})
    alarme["termine_automatisch"] = bool(an)
    daten["alarme"] = alarme
    speichere_einstellungen(daten)


def quittungston_an():
    """Ob im Moment, in dem die Aufnahme endet, ein kurzer Ton
    kommt. Vorgabe an."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("quittungston", True))


def verstanden_signal_an():
    """Ob ein kurzes Wort wie Mach ich kommt, sobald ein Auftrag
    erkannt ist. Vorgabe an."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("verstanden_signal", True))


def helfernamen_an():
    """Ob die internen Helfernamen (Michael, Florian, Manfred,
    Helga) beilaeufig genannt werden duerfen. Vorgabe aus - ohne
    das sagt der Assistent nur sein Verstanden-Signal, ganz ohne
    einen der internen Namen."""
    daten = lade_einstellungen().get("rueckmeldung") or {}
    return bool(daten.get("helfernamen", False))


def setze_rueckmeldung(**werte):
    """Setzt einzelne Rueckmeldung-Werte (rahmen, rahmen_breite,
    grossanzeige, schaubilder, nachfrage_sekunden, nachfrage_ton,
    quittungston, verstanden_signal, helfernamen) und speichert
    sofort. Unbekannte Schluessel werden ignoriert, damit ein
    Tippfehler nichts Falsches hinterlegt."""
    daten = lade_einstellungen()
    aktuell = dict(daten.get("rueckmeldung") or {})
    for schluessel in ("rahmen", "rahmen_breite", "anzeige_art",
                       "grossanzeige", "grossanzeige_anrufe", "grossanzeige_klein",
                       "grossanzeige_pos_gross", "grossanzeige_pos_klein",
                       "schaubilder", "nachfrage_sekunden",
                       "nachfrage_ton", "quittungston",
                       "verstanden_signal", "helfernamen"):
        if schluessel in werte:
            aktuell[schluessel] = werte[schluessel]
    daten["rueckmeldung"] = aktuell
    speichere_einstellungen(daten)


def whisper_modell():
    """Welches Whisper-Modell die Spracherkennung laedt: small
    oder base. Vorgabe small - schneller, und ohne Beleg an
    des Benutzers eigener Stimme, dass base besser erkennt."""
    daten = lade_einstellungen().get("spracherkennung") or {}
    wert = str(daten.get("modell") or "small").strip().lower()
    return wert if wert in ("small", "base") else "small"


def setze_whisper_modell(name):
    """Setzt das Whisper-Modell und speichert sofort."""
    daten = lade_einstellungen()
    spracherkennung = dict(daten.get("spracherkennung") or {})
    spracherkennung["modell"] = name
    daten["spracherkennung"] = spracherkennung
    speichere_einstellungen(daten)


# PATCH-MARKE: weckwort-regler-17-oktober
SCHWELLE_MIN = 0.20
SCHWELLE_MAX = 0.90
SCHWELLE_VORGABE = 0.50
SPRECH_ABZUG = 0.05
# Alte Stufen -> neuer Wert. Nur "hoch" bleibt ausdruecklich bei
# seinem Wert; alles andere (auch das frueher aktive "niedrig" mit
# 0.7) wird auf die Vorgabe gesetzt.
_ALTE_STUFEN = {"hoch": 0.30}


def schwelle_begrenzen(wert):
    """Auf 0.20 bis 0.90 begrenzt, auf 0.01 gerundet."""
    try:
        wert = float(wert)
    except (TypeError, ValueError):
        return SCHWELLE_VORGABE
    if wert != wert:
        return SCHWELLE_VORGABE
    return round(max(SCHWELLE_MIN, min(SCHWELLE_MAX, wert)), 2)


def sprech_schwelle(ruhe):
    """Schwelle, waehrend die Assistenz spricht: Ruhe minus 0.05, nie
    unter 0.20."""
    return round(max(SCHWELLE_MIN, float(ruhe) - SPRECH_ABZUG), 2)


def schwelle_prozent(schwelle):
    """Empfindlichkeit in Prozent: (1 - Schwelle) * 100, gerundet."""
    return int(round((1.0 - float(schwelle)) * 100.0))


def schwelle_aus_prozent(prozent):
    return schwelle_begrenzen(1.0 - float(prozent) / 100.0)


def weckwort_schwelle(daten=None):
    """Die Weckwort-Schwelle im Ruhezustand (0.20 bis 0.90). Liest nur.

    Fehlt der Wert, kommt er aus der alten Stufe (nur "hoch" behaelt
    ihren Wert, sonst 0.50). Gespeichert wird das einmal beim Start
    von weckwort_schwelle_uebernehmen."""
    if daten is None:
        daten = lade_einstellungen()
    if daten.get("weckwort_schwelle") is not None:
        return schwelle_begrenzen(daten["weckwort_schwelle"])
    stufe = str(daten.get("weckwort_empfindlichkeit") or "").strip().lower()
    return _ALTE_STUFEN.get(stufe, SCHWELLE_VORGABE)


def weckwort_gelernt_an():
    """Ob das angelernte Weckwort benutzt wird (Vorgabe an, wirkt, sobald
    ein gelerntes Modell da ist)."""
    try:
        return bool(lade_einstellungen().get("weckwort_gelernt", True))
    except Exception:
        return True


def setze_weckwort_gelernt_an(an):
    daten = lade_einstellungen()
    daten["weckwort_gelernt"] = bool(an)
    speichere_einstellungen(daten)


def ereignis_waechter_an():
    """Ob der Waechter fuer den Hauptthread laeuft (Vorgabe an)."""
    try:
        return bool(lade_einstellungen().get("ereignis_waechter", True))
    except Exception:
        return True


def weckwort_schwelle_uebernehmen():
    """Beim ersten Start: schreibt die aus der alten Stufe abgeleitete
    Schwelle als weckwort_schwelle und entfernt die alten Schluessel.
    Gibt (wert, alte_stufe) zurueck, wenn uebernommen wurde, sonst
    None (Wert war schon da)."""
    daten = lade_einstellungen()
    if daten.get("weckwort_schwelle") is not None:
        return None
    stufe = str(daten.get("weckwort_empfindlichkeit") or "").strip().lower()
    wert = weckwort_schwelle(daten)
    daten["weckwort_schwelle"] = wert
    daten.pop("weckwort_empfindlichkeit", None)
    daten.pop("weckwort_schwelle_angepasst", None)
    speichere_einstellungen(daten)
    return wert, stufe


def setze_weckwort_schwelle(wert):
    """Speichert die Schwelle (begrenzt) und gibt sie zurueck."""
    daten = lade_einstellungen()
    wert = schwelle_begrenzen(wert)
    daten["weckwort_schwelle"] = wert
    daten.pop("weckwort_empfindlichkeit", None)
    daten.pop("weckwort_schwelle_angepasst", None)
    speichere_einstellungen(daten)
    return wert


def spracherkennung_quelle():
    """Wer den Satz nach dem Weckwort erkennt: lokal (Whisper, Vorgabe)
    oder google. Das Weckwort bleibt immer lokal."""
    daten = lade_einstellungen().get("spracherkennung") or {}
    wert = str(daten.get("quelle") or "lokal").strip().lower()
    return wert if wert in ("lokal", "google", "openrouter") else "lokal"


def setze_spracherkennung_quelle(quelle):
    """Setzt lokal oder google und speichert sofort."""
    if quelle not in ("lokal", "google", "openrouter"):
        quelle = "lokal"
    daten = lade_einstellungen()
    spracherkennung = dict(daten.get("spracherkennung") or {})
    spracherkennung["quelle"] = quelle
    daten["spracherkennung"] = spracherkennung
    speichere_einstellungen(daten)


def anruf_nachfragen():
    """Fragt die Assistenz vor dem Waehlen 'Name anrufen?'.
    Vorgabe aus (seit Block 375): Hat sie den Anruf verstanden, waehlt
    sie sofort; wer es anders will, schaltet es in den Einstellungen
    ein. Mit der Rueckfrage wird nur nach klarem Ja gewaehlt."""
    telefon = lade_einstellungen().get("telefon") or {}
    wert = telefon.get("nachfragen")
    return False if wert is None else bool(wert)


def anruf_nachfragen_abschalten_einmalig():
    """Beim ersten Start nach Block 375: steht die Rueckfrage auf an
    (oder fehlt der Wert), wird sie einmal auf aus gesetzt. Eine spaetere
    bewusste Einschaltung bleibt erhalten (Merker nachfragen_migriert).
    Gibt True zurueck, wenn etwas geaendert wurde."""
    daten = lade_einstellungen()
    telefon = dict(daten.get("telefon") or {})
    if telefon.get("nachfragen_migriert"):
        return False
    telefon["nachfragen_migriert"] = True
    war_an = telefon.get("nachfragen") is not False
    telefon["nachfragen"] = False
    daten["telefon"] = telefon
    speichere_einstellungen(daten)
    return war_an


def anrede(vorsatz="", nachsatz=""):
    """Setzt die Anrede zusammen, wenn ein Name hinterlegt ist.

    Beispiel: anrede(", ") liefert bei gesetztem Namen die
    Zeichenfolge Komma Leerzeichen der Benutzer, sonst nichts. So laesst
    sich ein Satz bauen, der mit und ohne Namen richtig klingt."""
    wer = nutzer()
    if not wer:
        return ""
    return "%s%s%s" % (vorsatz, wer, nachsatz)
