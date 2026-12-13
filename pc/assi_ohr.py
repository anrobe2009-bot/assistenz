"""Lisa - Ohr.

Zwei Bausteine, streng getrennt:

WeckWort   lauscht in Zwei-Sekunden-Haeppchen mit und meldet, wenn das
           Weckwort faellt.
Aufnahme   nimmt einen ganzen Satz auf, bis zwei Sekunden Stille kommen,
           und liefert den erkannten Text.

Beide greifen auf dasselbe Mikrofon zu. Deshalb gilt die eiserne Regel:
Es laeuft immer nur einer von beiden. Der Wechsel geht ueber stoppen()
und warten, niemals gleichzeitig.
"""

import os
import re
import sys
import json
import math
import time
import difflib
import shutil
import logging
import subprocess

import numpy as np
import sounddevice as sd
import speech_recognition as sr_lib

from PySide6.QtCore import QThread, Signal
import assi_whisper as WHISPER


def basis():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _log_pfad():
    """Wohin das Log geht. Unter unittest oder pytest (oder wenn
    ASSI_LOG_DATEI gesetzt ist) in eine eigene Testdatei im temporaeren
    Ordner: Tests duerfen nie in die echte assi_fehler.log schreiben."""
    wunsch = os.environ.get("ASSI_LOG_DATEI")
    if wunsch:
        return wunsch
    try:
        # python -m unittest setzt argv[0] auf "python -m unittest".
        start = (sys.argv[0] if sys.argv else "") or ""
        if "unittest" in start or "pytest" in start:
            import tempfile
            return os.path.join(tempfile.gettempdir(),
                                "assi_test_fehler.log")
    except Exception:
        pass
    return os.path.join(basis(), "assi_fehler.log")


LOG = logging.getLogger("assistenz")
if not LOG.handlers:
    _h = logging.FileHandler(_log_pfad(), encoding="utf-8")
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(_h)
    LOG.setLevel(logging.INFO)


def log(text, stufe="info"):
    getattr(LOG, stufe)(text)
    for h in LOG.handlers:
        try:
            h.flush()
        except Exception:
            pass


SAMPLERATE = 16000


def _wunsch_aus_env():
    """Liest den Wunsch aus der Datei .env.

    Zulaessig ist eine Nummer oder ein Namensteil, zum Beispiel

        MIKROFON=Sennheiser
        MIKROFON=1

    Ein Name ist die bessere Wahl: Die Geraetenummern verschieben
    sich, sobald ein USB-Geraet ein- oder ausgesteckt wird. Nach
    einmal Umstecken zeigt eine feste Nummer auf ein anderes Mikrofon,
    ohne dass man es merkt."""
    pfad = os.path.join(basis(), ".env")
    if not os.path.exists(pfad):
        return None
    try:
        with open(pfad, "r", encoding="utf-8-sig", errors="replace") as f:
            for zeile in f:
                zeile = zeile.strip()
                if not zeile or zeile.startswith("#") or "=" not in zeile:
                    continue
                name, wert = zeile.split("=", 1)
                if name.strip().upper() in ("MIKROFON", "MIC",
                                            "INPUT_DEVICE"):
                    wert = wert.strip().strip('"').strip("'")
                    return wert or None
    except Exception as e:
        log("Mikrofon aus .env: %s" % e, "warning")
    return None


def _unter_linux():
    return sys.platform.startswith("linux")


def standard_quelle_linux():
    """Die Standard-Aufnahmequelle des Tonservers (PipeWire/Pulse).

    Zurueck kommt (name, beschreibung). Ist gar keine Quelle
    eingestellt, sind beide leer. Laesst sich der Tonserver nicht
    fragen (kein pactl), kommt None."""
    pactl = shutil.which("pactl")
    if not pactl:
        return None
    try:
        antwort = subprocess.run([pactl, "get-default-source"],
                                 capture_output=True, timeout=3)
        name = antwort.stdout.decode("utf-8", "replace").strip()
        if antwort.returncode != 0:
            return None
        if not name:
            return "", ""
        beschreibung = name
        liste = subprocess.run([pactl, "--format=json", "list", "sources"],
                               capture_output=True, timeout=3)
        for quelle in json.loads(liste.stdout.decode("utf-8", "replace")):
            if quelle.get("name") == name:
                beschreibung = quelle.get("description") or name
                break
        return name, beschreibung
    except Exception as e:
        log("Standard-Mikrofon nicht ermittelt: %s" % e, "warning")
        return None


def mikrofon_pruefen():
    """Gibt es ueberhaupt ein Mikrofon? Zurueck kommt (ok, satz); der
    Satz ist fuer die Sprachausgabe gedacht.

    Unter Linux taugt die Geraeteliste von sounddevice dafuer nicht:
    Sie fuehrt auch ohne Mikrofon virtuelle Eintraege wie pipewire
    mit vielen Kanaelen. Dort fragt die Pruefung den Tonserver nach
    der Standardquelle."""
    fehlt = ("Ich finde kein Mikrofon. Bitte stecke eines an oder "
             "waehle in den Systemeinstellungen ein Mikrofon aus.")
    if _unter_linux():
        quelle = standard_quelle_linux()
        if quelle is not None:
            name, _beschreibung = quelle
            if not name:
                return False, fehlt
            if name.endswith(".monitor"):
                return False, ("Als Mikrofon ist nur ein Abhörkanal "
                               "der Lautsprecher eingestellt, kein "
                               "echtes Mikrofon. Bitte wähle in den "
                               "Systemeinstellungen ein Mikrofon aus.")
            return True, ""
    try:
        sd.query_devices(kind="input")
    except Exception:
        return False, fehlt
    return True, ""


def mikrofon_suchen(wunsch=None):
    """Findet die Geraetenummer zum Wunsch. Ohne Wunsch nimmt das
    System sein Standardgeraet.

    Unter Linux gibt es keine festen Nummern und keine direkten
    Hardware-Eintraege (hw:...): Der Tonserver haelt das Geraet,
    ein direktes Oeffnen scheitert. Dort nimmt die Assistenz immer
    das Standardmikrofon des Systems; gewaehlt wird es in den
    Systemeinstellungen."""
    if wunsch is None:
        return None
    wunsch = str(wunsch).strip()
    if _unter_linux():
        log("Mikrofonwunsch %s wird unter Linux nicht direkt benutzt: "
            "es gilt das Standardmikrofon des Systems." % wunsch,
            "warning")
        return None
    if wunsch.isdigit():
        nummer = int(wunsch)
        try:
            angaben = sd.query_devices(nummer)
            if angaben["max_input_channels"] > 0:
                return nummer
        except Exception:
            pass
        log("Geraet Nummer %s ist kein Mikrofon." % wunsch, "warning")
        return None

    gesucht = wunsch.lower()
    for i, angaben in enumerate(sd.query_devices()):
        if angaben["max_input_channels"] < 1:
            continue
        if gesucht in angaben["name"].lower():
            return i
    log("Kein Mikrofon mit dem Namensteil %s gefunden." % wunsch, "warning")
    return None


MIKROFON = mikrofon_suchen(_wunsch_aus_env())
try:
    if MIKROFON is not None:
        log("Mikrofon: Nummer %d, %s"
            % (MIKROFON, sd.query_devices(MIKROFON)["name"]))
    elif _unter_linux():
        _quelle = standard_quelle_linux()
        log("Standardmikrofon des Systems: %s"
            % ((_quelle and _quelle[1]) or "keines gefunden"),
            "info" if _quelle and _quelle[0] else "error")
    else:
        log("Kein Mikrofon festgelegt, Windows waehlt: %s"
            % sd.query_devices(kind="input")["name"], "warning")
except Exception as _fehler:
    log("Mikrofon nicht abfragbar: %s" % _fehler, "error")


def mikrofon_neu_suchen():
    """Nach dem Ein- oder Ausstecken eines Geraetes aufrufen."""
    global MIKROFON
    MIKROFON = mikrofon_suchen(_wunsch_aus_env())
    return MIKROFON


def _geraet():
    """Fuer Aufrufe, die das Geraet ausdruecklich brauchen.

    PATCH-MARKE: mikrofonbereich-17-oktober
    Jede Stelle, die ein Mikrofon oeffnet, fragt hier. Ist in den
    Einstellungen ein Mikrofon gewaehlt und angeschlossen, gilt es
    (assi_mikrofone.sd_geraet); sonst der bisherige Weg ueber .env und
    Systemstandard."""
    try:
        import assi_mikrofone as _M
        gewaehlt, geraet = _M.sd_geraet()
        if gewaehlt:
            return geraet
    except Exception as fehler:
        log("Mikrofonwahl: %s" % fehler, "warning")
    return MIKROFON

# Die Schwelle, ab der ein Signal als Sprache gilt. Der Wert wird beim
# Start gemessen, nicht geraten. Grund: Die Messung auf diesem Rechner
# ergab Grundrauschen 0,00002 und Sprache bis 0,00087 - eine feste
# Zahl war um den Faktor hundert daneben. Sobald jemand am Rad des
# Mikrofons dreht, waere sie es wieder.
SCHWELLE = {"stille": 0.00010, "wach": 0.00008, "grund": 0.00002}

# Google versteht ein einzelnes kurzes Wort ohne Zusammenhang nur
# selten richtig. Der Test ergab aus sechs Rufen: einmal "lisa",
# zweimal "liz", einmal "luisa", zweimal gar nichts. Deshalb gelten
# auch die Verwechslungen. Lieber einmal zu oft wach als taub.
# Wer hier eine Funktion eintraegt, bekommt jedes verstandene
# Haeppchen gemeldet, zusammen mit dem Urteil darueber. Gedacht fuer
# das Mithoerfenster. Bleibt die Liste leer, kostet es nichts.
MITHOEREN = []


def melden(text, urteil):
    """Sagt allen Mithoerern Bescheid.

    Faellt ein Mithoerer aus, wird das stillschweigend uebergangen:
    Eine kaputte Anzeige darf das Zuhoeren nicht anhalten."""
    for empfaenger in list(MITHOEREN):
        try:
            empfaenger(text, urteil)
        except Exception:
            pass


WECKWORTE = [
    "lisa", "liza", "lissa", "elisa", "eliza", "alisa",
    "liz", "lis", "lies", "luisa", "louisa", "leisa", "leiser",
    "risa", "wieser", "lise", "lisas",
    # Nachgetragen aus dem Log. Google machte aus dem gerufenen Lisa
    # dreimal hintereinander deezer - ein sauber erkanntes Wort, nur
    # eben das falsche. Solche Verwechslungen kann man nicht ausdenken,
    # man findet sie nur im Log.
    "deezer", "diesa", "disa", "liesa", "lieza", "lisar", "leaser",
    "lissi", "lizzy", "liesel", "lisaa",
]

# Bewusst NICHT in der Liste: diese, dieser, dies. Das sind gewoehnliche
# deutsche Woerter; sie wuerden Lisa bei jedem zweiten Satz wecken.

# Steht hinter dem Weckwort nur eines dieser Woerter, ist das kein
# Auftrag, sondern Anrede oder Fuellsel. Dann nimmt Lisa regulaer auf.
FUELLWOERTER = {
    "bitte", "hallo", "hey", "ja", "mal", "du", "da", "los", "sag",
    "komm", "ey", "he", "hi", "moin", "guten", "morgen", "abend",
    "hoer", "hoerst", "hörst", "hör", "hoere", "höre",
}


# Woerter, die einem Weckwort aehneln, aber im Deutschen zu haeufig
# sind, um als Ruf zu gelten. Ohne diese Sperre weckt der Aehnlichkeits-
# vergleich Lisa mitten im Gespraech.
NIE_WECKWORT = {
    "diese", "dieser", "dieses", "diesem", "dies", "liest", "list",
    "lassen", "lesen", "leise", "eis", "reise", "weise", "wiese",
    "riesig", "krise", "wisst", "misst", "ist", "isst",
}


def _aehnlich(wort):
    """Vergleicht ein gehoertes Wort mit den Weckwoertern.

    Die Liste oben deckt ab, was bisher aufgetreten ist. Sie wird nie
    vollstaendig sein: Google erfindet je nach Betonung und
    Hintergrundgeraeusch immer neue Varianten. Der Aehnlichkeits-
    vergleich faengt die naechste ab, bevor sie im Log landet und
    nachgetragen werden muss.

    Die Schwelle liegt hoch, weil ein falsches Wecken laestiger ist
    als ein verpasstes: Wer einmal umsonst gerufen hat, ruft noch
    einmal. Wer staendig ungewollt geweckt wird, schaltet ab."""
    if len(wort) < 4 or wort in NIE_WECKWORT:
        return False
    for muster in ("lisa", "liesa", "elisa"):
        if difflib.SequenceMatcher(None, wort, muster).ratio() >= 0.8:
            return True
    return False


def ist_weckwort(text, extra=None):
    """Wahr, wenn eines der Weckwoerter im Text vorkommt."""
    roh = (text or "").lower().replace(",", " ") \
        .replace(".", " ").replace("?", " ").replace("!", " ")
    klein = " " + roh + " "
    from assi_einstellungen import weckwort_muster

    if re.search(weckwort_muster(), text or "", flags=re.IGNORECASE):
        return True
    if not extra:
        return False
    liste = [*WECKWORTE, str(extra).lower()]
    for wort in liste:
        if " " + wort + " " in klein:
            return True
    for wort in roh.split():
        if _aehnlich(wort):
            log("Weckwort ueber Aehnlichkeit erkannt: %s" % wort)
            return True
    return False


def satz_nach_weckwort(text):
    """Gibt den Auftrag hinter dem aktiven Weckwort zurück."""
    if not text:
        return None
    from assi_einstellungen import weckwort_muster

    treffer = re.search(weckwort_muster(), text, flags=re.IGNORECASE)
    if treffer is None:
        return None

    rest = text[treffer.end():].strip(" ,.!?:;-")
    woerter = rest.split()
    if not woerter:
        return None
    if len(woerter) == 1:
        einzeln = woerter[0].lower().strip(".,!?")
        if einzeln in FUELLWOERTER or len(einzeln) < 4:
            return None
    return rest


MESSDATEI = os.path.join(basis(), "mikrofon.json")


# PATCH-MARKE einmessen-automatisch
def geraetename():
    """Der Name des tatsaechlich benutzten Mikrofons.

    Nicht die Nummer: Die vergibt Windows nach Reihenfolge und
    sie aendert sich, sobald ein anderes Geraet dazukommt. Der
    Name bleibt."""
    try:
        import sounddevice
        # PATCH-MARKE: mikrofonbereich-17-oktober
        # Ist eines gewaehlt, ist sein klarer Name der Geraetename.
        try:
            import assi_mikrofone as _M
            gewaehlt = _M.aktuelles_mikrofon()
            if gewaehlt is not None:
                return gewaehlt.name
        except Exception:
            pass
        nummer = _geraet()
        if nummer is None:
            if _unter_linux():
                # Der Name der echten Standardquelle: Steckt jemand
                # ein anderes Mikrofon an, merkt die Einmessung es.
                quelle = standard_quelle_linux()
                if quelle and quelle[1]:
                    return quelle[1]
            return "Standard"
        return str(sounddevice.query_devices(nummer).get(
            "name", "Standard"))
    except Exception as e:
        log("Geraetename: %s" % e, "warning")
        return "unbekannt"


def einmessung_noetig():
    """Wahr, wenn eingemessen werden muss.

    Zwei Faelle: Es wurde noch nie eingemessen, oder das
    Mikrofon ist ein anderes als beim letzten Mal. Werte vom
    falschen Geraet sind schlimmer als keine - sie sehen
    gueltig aus."""
    try:
        with open(MESSDATEI, "r", encoding="utf-8") as f:
            werte = json.load(f)
    except Exception:
        return True, "Ich habe dein Mikrofon noch nicht eingemessen."
    frueher = werte.get("geraet")
    if not frueher:
        return True, ("Ich habe dein Mikrofon noch nicht "
                      "richtig eingemessen.")
    jetzt = geraetename()
    if frueher != jetzt:
        log("Geraetewechsel: frueher %s, jetzt %s" % (frueher, jetzt))
        return True, ("Du hast dein Mikrofon gewechselt. "
                      "Wir messen es kurz neu ein.")
    return False, ""


def messwerte_laden():
    """Holt die einmal eingemessenen Werte von der Platte.

    Ein eingemessener Wert schlaegt jede Schaetzung. Er kennt nicht
    nur die Ruhe im Raum, sondern auch, wie laut der Benutzer tatsaechlich
    spricht - und genau zwischen beiden gehoert die Schwelle hin. Die
    automatische Messung beim Start kennt nur die Ruhe und muss den
    Rest raten."""
    try:
        with open(MESSDATEI, "r", encoding="utf-8") as f:
            werte = json.load(f)
        wach = float(werte["wach"])
        stille = float(werte["stille"])
    except Exception:
        return False
    if not (0 < wach < stille < 1.0):
        log("Messwerte unbrauchbar, ignoriere sie.", "warning")
        return False
    SCHWELLE["wach"] = wach
    SCHWELLE["stille"] = stille
    SCHWELLE["grund"] = float(werte.get("ruhe", wach / 2.0))
    SCHWELLE["gemessen"] = True
    log("Eingemessen: Weckschwelle %.6f, Stilleschwelle %.6f "
        "(Ruhe %.6f, Sprache %.6f)"
        % (wach, stille, werte.get("ruhe", 0), werte.get("sprache", 0)))
    return True


def messwerte_setzen(ruhe, sprache):
    """Rechnet aus Ruhe und Sprache die beiden Schwellen und legt sie
    ab.

    Genommen wird das geometrische Mittel, nicht das arithmetische:
    Zwischen 0,0006 und 0,05 liegt die Mitte bei 0,025 und damit weit
    oberhalb jeder normalen Sprechlautstaerke. Das geometrische Mittel
    landet bei 0,0055 - deutlich ueber der Ruhe, deutlich unter der
    Stimme. Die Weckschwelle liegt noch einmal darunter, weil ein
    Satzanfang leiser ist als seine Mitte."""
    ruhe = max(float(ruhe), 0.000005)
    sprache = max(float(sprache), ruhe * 3.0)
    mitte = math.sqrt(ruhe * sprache)

    wach = max(mitte * 0.45, ruhe * 2.0)
    stille = max(mitte * 0.9, wach * 1.6)

    SCHWELLE["wach"] = wach
    SCHWELLE["stille"] = stille
    SCHWELLE["grund"] = ruhe
    SCHWELLE["gemessen"] = True
    try:
        with open(MESSDATEI, "w", encoding="utf-8") as f:
            json.dump({"ruhe": ruhe, "sprache": sprache,
                       "wach": wach, "stille": stille,
                       # Ohne diesen Namen laesst sich ein
                       # Geraetewechsel nicht erkennen, und die
                       # Werte des alten Mikrofons wirken
                       # weiter, als waeren sie gueltig.
                       "geraet": geraetename()}, f, indent=2)
    except Exception as e:
        log("Messwerte speichern: %s" % e, "error")
    log("Eingemessen: Ruhe %.6f, Sprache %.6f, Weckschwelle %.6f, "
        "Stilleschwelle %.6f" % (ruhe, sprache, wach, stille))
    return wach, stille


class Messung(QThread):
    """Misst einen Abschnitt und meldet den kennzeichnenden Pegel.

    anteil bestimmt, welcher Rang genommen wird: unten fuer die Ruhe,
    damit ein einzelnes Knacken sie nicht verdirbt, oben fuer die
    Sprache, damit die Pausen zwischen den Woertern sie nicht
    kleinrechnen."""

    fertig = Signal(float)

    def __init__(self, dauer=3.0, anteil=0.25, parent=None):
        super().__init__(parent)
        self.dauer = float(dauer)
        self.anteil = float(anteil)

    def run(self):
        try:
            ton = sd.rec(int(SAMPLERATE * self.dauer),
                         samplerate=SAMPLERATE, channels=1,
                         dtype="float32", blocking=True, device=_geraet())
        except Exception as e:
            log("Einmessen: %s" % e, "error")
            self.fertig.emit(0.0)
            return
        werte = ton.flatten()
        pegel = []
        breite = int(SAMPLERATE * 0.1)
        for i in range(max(1, len(werte) // breite)):
            teil = werte[i * breite:(i + 1) * breite]
            if len(teil):
                pegel.append(float(np.sqrt(np.mean(teil ** 2))))
        if not pegel:
            self.fertig.emit(0.0)
            return
        pegel.sort()
        stelle = min(len(pegel) - 1, int(len(pegel) * self.anteil))
        self.fertig.emit(pegel[stelle])


# PATCH-MARKE: audio-bereich-14-oktober
class MikrofonTest(QThread):
    """Nimmt ein paar Sekunden auf, misst den Pegel Block fuer Block
    und laesst das Weckwortmodell mitlaufen - nur zum Messen, es
    loest dabei nichts aus und ruft nichts auf.

    Fuer den Knopf Mikrofon testen im Bereich Audio. Der
    Weckwort-Faden muss vorher sauber angehalten sein: Zwei Faeden,
    die gleichzeitig dasselbe Mikrofon oeffnen, bekommen beide ein
    belegtes Geraet und hoeren beide nichts."""

    fertig = Signal(float, float)

    # Dieselbe Blockgroesse wie openWakeWord (assi_oww.BLOCK) - das
    # Modell erwartet Bloecke von achtzig Millisekunden.
    BLOCK = 1280

    def __init__(self, dauer=8.0, parent=None):
        super().__init__(parent)
        self.dauer = float(dauer)

    def run(self):
        try:
            ton = sd.rec(int(SAMPLERATE * self.dauer),
                         samplerate=SAMPLERATE, channels=1,
                         dtype="int16", blocking=True, device=_geraet())
        except Exception as e:
            log("Mikrofontest: %s" % e, "error")
            self.fertig.emit(0.0, 0.0)
            return

        werte = ton.flatten()
        pegel = []
        hoechster_weckwert = 0.0

        # Das Weckwortmodell wird nur geliehen, nicht veraendert -
        # assi_oww.py bleibt unangetastet. Ein frischer Lauschgang
        # danach raeumt mit reset() ohnehin jeden Rest dieses Tests
        # wieder weg.
        #
        # PATCH-MARKE: audio-bereich-14-oktober
        # Der Block geht unveraendert an das Modell, ohne
        # pegel_anpassen() - assi_oww.py wurde waehrend dieser
        # Arbeit live auf genau das umgestellt (Pegelanpassung
        # senkte die echten Modellwerte um rund 40 Prozent). Der
        # Test soll zeigen, was der Weckwort-Faden tatsaechlich
        # bekommt, nicht eine andere Rechnung.
        modell = None
        try:
            import assi_oww as OWW
            modell = OWW.modell_holen()
            modell.reset()
        except Exception as e:
            log("Mikrofontest, Weckwortmodell: %s" % e, "warning")

        for i in range(len(werte) // self.BLOCK):
            block = werte[i * self.BLOCK:(i + 1) * self.BLOCK]
            if len(block) < self.BLOCK:
                continue
            normiert = block.astype(np.float64) / 32768.0
            pegel.append(float(np.sqrt(np.mean(normiert ** 2))))

            if modell is not None:
                try:
                    ergebnis = modell.predict(block)
                    for wert in ergebnis.values():
                        if wert > hoechster_weckwert:
                            hoechster_weckwert = wert
                except Exception as e:
                    log("Mikrofontest, Vorhersage: %s" % e, "warning")
                    modell = None

        if not pegel:
            self.fertig.emit(0.0, hoechster_weckwert)
            return
        # Das obere Ende zaehlt, nicht der Durchschnitt: Wer "einmal
        # normal und einmal leise" sagt, soll am lauteren Teil
        # gemessen werden, nicht an den Pausen dazwischen.
        pegel.sort()
        stelle = min(len(pegel) - 1, int(len(pegel) * 0.85))
        self.fertig.emit(pegel[stelle], hoechster_weckwert)


def kalibrieren(dauer=1.5, versuche=2):
    """Misst den Grundpegel und setzt die Schwellen darueber.

    Zwei Erfahrungen stecken hier drin:

    Erstens wird der untere Rand der Messwerte genommen, nicht der
    obere. Ein einzelnes Geraeusch waehrend der Messung wuerde sonst
    die Schwelle verderben.

    Zweitens richtet sich alles nach dem gemessenen Rauschen, ohne
    feste Obergrenze. Eine solche Grenze gab es einmal, gedacht fuer
    ein sehr leises Mikrofon. Nachdem die Verstaerkung hochgedreht
    war, lag das Eigenrauschen bei 0,0064 und damit weit ueber der
    Grenze von 0,0008 - das Rauschen selbst galt dann als Sprache und
    die Aufnahme endete nie. Dreizehn Sekunden fuer ein "danke"."""
    UNTEN = 0.00002

    # Eingemessene Werte sind besser als jede Messung des blossen
    # Umgebungsgeraeusches. Dann wird gar nicht erst gemessen - das
    # spart nebenbei drei Sekunden beim Start.
    if SCHWELLE.get("gemessen"):
        log("Eingemessene Werte vorhanden, Kalibrierung entfaellt.")
        return SCHWELLE["stille"]

    grund = None
    for versuch in range(1, versuche + 1):
        gemessen = _grundpegel(dauer)
        if gemessen is None:
            return SCHWELLE["stille"]
        if grund is None or gemessen < grund:
            grund = gemessen
        if versuch < versuche:
            time.sleep(0.4)

    grund = max(grund, UNTEN)

    # Die Aufnahme braucht eine hoehere Schwelle als das Weckwort.
    # Sonst gilt schon das Luftholen zwischen zwei Woertern als Ende
    # des Satzes und Lisa faellt einem ins Wort.
    stille = grund * 6.0
    # Frueher 2.5. Zu hoch: Ein Satz beginnt leiser als er endet. Bei
    # laufendem Ventilator lag Grundrauschen 0,001268, Schwelle also
    # 0,003170 - das Wort Lisa am Satzanfang blieb darunter und wurde
    # verworfen, waehrend der lautere Rest durchkam. Im Log stand dann
    # Gehoert wie wird das Wetter, ohne den Namen davor.
    wach = grund * 1.5
    SCHWELLE["stille"] = stille
    SCHWELLE["wach"] = wach
    # Der gemessene Grundpegel bleibt als Anker stehen. Die laufende
    # Nachjustierung darf sich davon nur begrenzt entfernen.
    SCHWELLE["grund"] = grund
    log("Kalibrierung: Grundrauschen %.6f, Schwelle Stille %.6f, "
        "Schwelle Weckwort %.6f" % (grund, stille, wach))
    if grund > 0.003:
        log("Das Mikrofon rauscht kraeftig (%.6f). Die Verstaerkung "
            "steht vermutlich zu hoch." % grund, "warning")
    return stille


def _grundpegel(dauer):
    """Misst den ruhigen Anteil des Umgebungsgeraeusches."""
    try:
        ton = sd.rec(int(SAMPLERATE * dauer), samplerate=SAMPLERATE,
                     channels=1, dtype="float32", blocking=True,
                     device=_geraet())
    except Exception as e:
        log("Kalibrierung nicht moeglich: %s" % e, "warning")
        return None

    werte = ton.flatten()
    bloecke = max(1, int(dauer / 0.1))
    pegel = []
    for i in range(bloecke):
        teil = werte[int(i * SAMPLERATE * 0.1):int((i + 1) * SAMPLERATE * 0.1)]
        if len(teil):
            pegel.append(float(np.sqrt(np.mean(teil ** 2))))
    if not pegel:
        return None
    pegel.sort()
    # Unteres Viertel: das ist die tatsaechliche Ruhe, unbeeindruckt
    # von einzelnen Geraeuschen.
    return pegel[max(0, int(len(pegel) * 0.25))]


def _verstaerken(ton, ziel=0.25):
    """Sehr leise Aufnahmen anheben. Google kommt damit besser klar,
    ohne dass an der Aufnahme selbst etwas veraendert wird."""
    hoechst = float(np.max(np.abs(ton))) if len(ton) else 0.0
    if hoechst <= 0.0 or hoechst >= ziel:
        return ton
    faktor = min(ziel / hoechst, 60.0)
    return np.clip(ton * faktor, -1.0, 1.0)


def _stream_mit_wiederholung(**kw):
    """Das Mikrofon kann kurz belegt sein, wenn der andere Baustein es
    gerade freigibt. Vier Versuche mit Pause, statt sofort aufzugeben."""
    letzter = None
    for _ in range(4):
        try:
            s = sd.InputStream(**kw)
            s.start()
            return s, None
        except Exception as e:
            letzter = e
            time.sleep(0.3)
    return None, letzter


# Beim Laden des Moduls einmal nachsehen, ob eingemessen wurde.
messwerte_laden()


def _neue_schwelle(pegel):
    """Zieht die Weckschwelle an der gemessenen Ruhe nach.

    Zwei Sicherungen stecken hier drin, beide teuer bezahlt.

    Erstens das unterste Zehntel statt des unteren Viertels. Wird viel
    gesprochen, ist auch das untere Viertel schon Sprache und nicht
    mehr Ruhe. Die Schwelle frisst sich dann selbst nach oben.

    Zweitens eine harte Klammer um den beim Start gemessenen
    Grundpegel. Ohne sie lief die Schwelle von 0,000881 auf 0,048885
    davon, das Fuenfundfuenfzigfache, und des Benutzers Stimme galt danach
    als zu leise. Ein Raum wird lauter oder leiser, aber nicht um den
    Faktor fuenfzig. Alles darueber ist ein Rechenfehler und kein
    Ventilator."""
    if SCHWELLE.get("gemessen"):
        return None
    if len(pegel) < 20:
        return None
    ruhe = sorted(pegel)[max(0, len(pegel) // 10)]
    neu = max(ruhe * 1.5, 0.00003)

    anker = SCHWELLE.get("grund") or 0.00002
    neu = min(neu, anker * 4.0)
    neu = max(neu, anker * 0.4)

    alt = SCHWELLE["wach"]
    if alt > 0 and 0.7 < (neu / alt) < 1.4:
        return None
    return neu


class WeckWort(QThread):
    """Lauscht dauerhaft mit und meldet das Weckwort.

    Wichtig ist die Ueberlappung. Frueher wurden getrennte Haeppchen
    von 1,2 Sekunden gepruefte. Faellt der Name dabei genau auf die
    Grenze - die erste Silbe im einen Haeppchen, die zweite im
    naechsten - versteht Google keines von beiden. Etwa jeder dritte
    Ruf ging so verloren.

    Jetzt wandert ein Fenster von 1,6 Sekunden in Schritten von 0,8
    Sekunden. Damit liegt jedes gesprochene Wort mindestens einmal
    vollstaendig in einem Fenster. Das kostet doppelt so viele
    Anfragen, die aber nichts kosten."""

    erkannt = Signal(str)
    stoerung = Signal(str)

    FENSTER_SEK = 1.6
    SCHRITT_SEK = 0.8

    def __init__(self, weckwort="lisa", parent=None):
        super().__init__(parent)
        self.weckwort = weckwort.lower()
        self._laeuft = False
        self._rec = sr_lib.Recognizer()

    def stoppen(self):
        """Beendet die Schleife und wartet, bis das Mikrofon frei ist."""
        self._laeuft = False
        self.wait(4000)

    def run(self):
        self._laeuft = True
        schritt = int(SAMPLERATE * self.SCHRITT_SEK)
        fenster = int(SAMPLERATE * self.FENSTER_SEK)
        puffer = np.zeros(0, dtype="float32")
        fehler_serie = 0
        # Ohne diese Zaehler steht im Log nur, wenn das Weckwort faellt.
        # Faellt es nicht, sieht man nicht, woran es lag: zu leise, von
        # Google nicht verstanden, oder falsch verstanden. Drei ganz
        # verschiedene Ursachen mit drei verschiedenen Loesungen.
        zu_leise = 0
        nichts_verstanden = 0
        nachhall = 0
        letzter_bericht = time.time()
        # Laufende Nachmessung. Eine einmalige Messung beim Start
        # taugt nicht: Ein Ventilator geht an, ein Stuhl rueckt,
        # Windows dreht selbsttaetig am Eingangspegel - und Lisa
        # arbeitet stundenlang mit einer Zahl von vorhin. Deshalb
        # merkt sie sich die Pegel der letzten Fenster und richtet
        # die Schwelle immer wieder neu daran aus.
        pegel_verlauf = []

        log("Weckwort-Faden laeuft, Schwelle %.6f" % SCHWELLE["wach"])

        while self._laeuft:
            try:
                stueck = sd.rec(schritt, samplerate=SAMPLERATE, channels=1,
                                dtype="float32", blocking=True,
                                device=_geraet())
                if not self._laeuft:
                    break
                puffer = np.concatenate([puffer, stueck.flatten()])
                if len(puffer) > fenster:
                    puffer = puffer[-fenster:]
                if len(puffer) < fenster:
                    continue

                rms = float(np.sqrt(np.mean(puffer ** 2)))

                pegel_verlauf.append(rms)
                if len(pegel_verlauf) > 60:
                    pegel_verlauf = pegel_verlauf[-60:]

                jetzt = time.time()
                if jetzt - letzter_bericht > 15.0:
                    neu = _neue_schwelle(pegel_verlauf)
                    log("Weckwort-Bilanz: %d zu leise, %d nicht "
                        "verstanden, letzter Pegel %.6f, Schwelle %.6f"
                        % (zu_leise, nichts_verstanden, rms,
                           SCHWELLE["wach"]))
                    if neu is not None:
                        log("Schwelle nachgezogen: %.6f statt %.6f"
                            % (neu, SCHWELLE["wach"]))
                        SCHWELLE["wach"] = neu
                    zu_leise = 0
                    nichts_verstanden = 0
                    letzter_bericht = jetzt

                # Nach einem lauten Fenster werden die naechsten zwei
                # mitgeschickt, auch wenn sie leise sind. Sonst reisst
                # die Erkennung mitten im Satz ab und Google bekommt
                # Bruchstuecke statt eines ganzen Wortes.
                if rms >= SCHWELLE["wach"]:
                    nachhall = 2
                elif nachhall > 0:
                    nachhall -= 1
                else:
                    zu_leise += 1
                    continue

                roh = (_verstaerken(puffer) * 32767) \
                    .astype(np.int16).tobytes()
                daten = sr_lib.AudioData(roh, SAMPLERATE, 2)
                try:
                    text = self._rec.recognize_google(
                        daten, language="de-DE").lower()
                except sr_lib.UnknownValueError:
                    nichts_verstanden += 1
                    melden("", "nichts verstanden")
                    continue
                except sr_lib.RequestError as e:
                    fehler_serie += 1
                    log("Google nicht erreichbar: %s" % e, "warning")
                    if fehler_serie >= 3:
                        self.stoerung.emit(
                            "Keine Verbindung zur Spracherkennung.")
                        fehler_serie = 0
                    time.sleep(2.0)
                    continue
                fehler_serie = 0
                log("Gehoert: %s" % text)
                war_weckwort = ist_weckwort(text, self.weckwort)
                melden(text, "WECKWORT" if war_weckwort
                       else "kein Weckwort")
                if war_weckwort:
                    log("Weckwort erkannt in: %s" % text)
                    self._laeuft = False
                    self.erkannt.emit(text)
                    return
            except Exception as e:
                log("Weckwort-Schleife: %s" % e, "error")
                time.sleep(0.5)


# PATCH-MARKE: quittungston-30-september
# Zwei kurze, aufsteigende Toene statt eines einzelnen Pieps -
# anders als ein etwaiger Weckwort-Ton, und weich genug, um
# nicht wie ein Fehlerton zu klingen. Abschaltbar in den
# Einstellungen unter Rueckmeldung.
def _quittungston():
    try:
        import assi_einstellungen as _EINST
        if not _EINST.quittungston_an():
            return
    except Exception:
        pass
    try:
        from assi_ton import DIENST
        DIENST.beep(520, 55)
        DIENST.beep(760, 70)
    except Exception as fehler:
        log("Quittungston: %s" % fehler, "warning")


# PATCH-MARKE: adaptive-schwelle-14-oktober
def _schwelle_aus_umgebung(umgebungspegel, mindestwert, faktor=3.0):
    """Sprache gilt ab dem Faktor-fachen des gemessenen
    Umgebungspegels - mindestens aber der uebergebene Mindestwert
    (die alte Kalibrierung, als Fallback fuer ein noch nicht
    eingemessenes oder sehr leises Mikrofon).

    Eine feste Zahl aus alter Kalibrierung (anderes Mikrofon)
    erkannte beim Sennheiser Profile das Satzende nicht mehr: Die
    Aufnahme lief am 14.10.2026 bis zur Hoechstdauer durch, weil der
    Umgebungspegel schon ueber der alten Schwelle lag."""
    return max(float(umgebungspegel) * float(faktor), float(mindestwert))


# Obergrenze der Schwelle, als Vielfaches des Mindestwerts. Am
# 17.10.2026 stieg die Schwelle nach dem Weckwort auf 0,065 und
# 0,148 (Umgebungspegel 0,022 und 0,049), obwohl Sprache hier bei
# etwa 0,018 liegt und das ruhige Zimmer bei 0,0009: Der Satz blieb
# unter der Schwelle, "keine Sprache".
SCHWELLE_OBERGRENZE_FAKTOR = 3.0


def _umgebungspegel(bloecke):
    """Ruhiger Anteil der ersten Messblöcke: das untere Quartil der
    Blockpegel statt des Mittels ueber alles. Ein kurzer Knall,
    Nachhall oder der Rest des eigenen Weckworts im Messfenster
    hebt das Mittel stark, das untere Quartil kaum."""
    pegel = [float(np.sqrt(np.mean(b ** 2))) for b in bloecke if len(b)]
    if not pegel:
        return None
    return float(np.percentile(pegel, 25))


def _aufnahme_stopp_grund(verstrichen, begonnen, zeit_seit_ton,
                          stille_sek, hoechstdauer_sek,
                          nicht_sprechen_frist):
    """Derselbe Entscheidungsweg wie in Aufnahme.run(), als reine
    Funktion - testbar mit synthetischen Pegelreihen, ohne Mikrofon
    und ohne echte Wartezeit.

    verstrichen und zeit_seit_ton sind Sekunden seit Aufnahmebeginn
    beziehungsweise seit dem letzten erkannten Ton. Gibt "Stille",
    "Hoechstdauer", "keine Sprache" oder None (weiterhoeren)
    zurueck."""
    if verstrichen > hoechstdauer_sek:
        return "Hoechstdauer"
    if begonnen and zeit_seit_ton > stille_sek:
        return "Stille"
    if not begonnen and verstrichen > nicht_sprechen_frist:
        return "keine Sprache"
    return None


class Aufnahme(QThread):
    """Nimmt einen Satz auf und liefert den erkannten Text."""

    fertig = Signal(str)
    leer = Signal()
    stoerung = Signal(str)

    # PATCH-MARKE: adaptive-schwelle-14-oktober
    # 0,9 statt 1,4 Sekunden Pause - mit der adaptiven Schwelle
    # erkennt das Satzende zuverlaessiger, eine kuerzere Frist wartet
    # dann nicht mehr unnoetig lang nach.
    STILLE_SEK = 0.9
    NAMENS_PAUSE_SEK = 1.5
    HOECHSTDAUER_SEK = 15.0
    MINDESTDAUER_SEK = 0.5
    # Wie lange der Umgebungspegel vor der ersten Entscheidung
    # gemessen wird.
    UMGEBUNG_MESSDAUER_SEK = 0.3
    # Kommt innerhalb dieser Frist kein einziger Ton, der ueber die
    # Schwelle reicht, wird nicht bis zur vollen Geduld (geduld_sek)
    # gewartet.
    KEINE_SPRACHE_SEK = 4.0
    KONTAKT_SPRACHBEGINN_SEK = 0.12
    SPRACHE_FAKTOR = 3.0

    def __init__(self, parent=None, geduld_sek=7.0, quelle="pc",
                 kurz=False, volle_geduld=False, freier_name=False,
                 kontaktfrage=False, vertraulich=False):
        super().__init__(parent)
        # PATCH-MARKE: rueckfrage-ja-17-oktober
        # kurz: Antwort auf eine Rueckfrage (Ja, Nein). Niedrigere
        # Sprachschwelle, keine Mindestsprechdauer bei der Erkennung.
        self.freier_name = freier_name
        self.kontaktfrage = kontaktfrage
        self.vertraulich = vertraulich
        self.kurz = bool(kurz or freier_name)
        self._rec = sr_lib.Recognizer()
        # PATCH-MARKE aufnahme-stoppen
        # Ohne Abbruchweg blieb von aussen nur terminate, und
        # das reisst den Faden mitten im Mikrofonzugriff ab.
        self._abbruch = False
        # Wie lange gewartet wird, bis ueberhaupt jemand anfaengt zu
        # sprechen. Im Nachlauf eines Gespraechs deutlich laenger.
        self.geduld_sek = geduld_sek
        self.volle_geduld = volle_geduld
        # Woher der Ton kam. Heute immer pc, das einzige
        # Mikrofon, das es gibt. Vorbereitung fuer spaetere
        # Quellen (Satelliten), ohne dass diese Klasse dafuer
        # umgebaut werden muss.
        self.quelle = quelle or "pc"
        # Pegel des letzten Blocks, fuer die Sprachwelle (assi_welle).
        self.pegel_jetzt = 0.0

    def stoppen(self):
        """Beendet die Aufnahme beim naechsten Schleifendurchgang.

        Eine abgebrochene Aufnahme meldet nichts - weder fertig
        noch leer noch stoerung. Wer sie abbricht, hat schon
        etwas anderes vor."""
        self._abbruch = True

    def run(self):
        puffer = []
        umgebung_puffer = []
        letzter_ton = [0.0]
        ueber_schwelle = [0]
        begonnen = [False]
        sprachbeginn = [None]
        anlauf_seit = [None]
        anlauf_frames = [0]
        schwelle = [SCHWELLE["stille"]]
        # Bei Kontaktantworten gilt die Mikrofonkalibrierung vom ersten
        # Audioblock an, damit eine sofortige Antwort nicht verloren geht.
        sofort_bereit = self.freier_name or self.kontaktfrage
        schwelle_bereit = [sofort_bereit]

        def rueckruf(daten, frames, zeit, status):
            if status:
                log("Aufnahme-Status: %s" % status, "warning")
            puffer.append(daten.copy())
            if not schwelle_bereit[0]:
                umgebung_puffer.append(daten.copy())
                # fuer die Sprachwelle auch schon vor der Schwelle
                self.pegel_jetzt = float(np.sqrt(np.mean(daten ** 2)))
                return
            rms = float(np.sqrt(np.mean(daten ** 2)))
            self.pegel_jetzt = rms
            if self.kontaktfrage and not begonnen[0]:
                if rms < schwelle[0]:
                    anlauf_seit[0] = None
                    anlauf_frames[0] = 0
                    return
                jetzt = time.time()
                if anlauf_seit[0] is None:
                    blockbeginn = jetzt - frames / SAMPLERATE
                    if blockbeginn > start + self.geduld_sek:
                        return
                    anlauf_seit[0] = blockbeginn
                anlauf_frames[0] += frames
                # Ein Knacken soll die Satzende-Erkennung nicht starten.
                if anlauf_frames[0] >= self.KONTAKT_SPRACHBEGINN_SEK * SAMPLERATE:
                    letzter_ton[0] = jetzt
                    sprachbeginn[0] = anlauf_seit[0]
                    ueber_schwelle[0] = anlauf_frames[0]
                    begonnen[0] = True
                return
            if rms >= schwelle[0]:
                letzter_ton[0] = time.time()
                if not begonnen[0]:
                    sprachbeginn[0] = letzter_ton[0]
                begonnen[0] = True
                ueber_schwelle[0] += len(daten)

        start = vor = time.time()
        strom, fehler = _stream_mit_wiederholung(
            samplerate=SAMPLERATE, channels=1, dtype="float32",
            callback=rueckruf, device=_geraet())
        log("ZEIT %5.2f s : Mikrofon geoeffnet" % (time.time() - vor))
        if strom is None:
            log("Mikrofon nicht verfuegbar: %s" % fehler, "error")
            self.stoerung.emit("Das Mikrofon ist gerade belegt.")
            return

        start = time.time()
        # PATCH-MARKE: adaptive-schwelle-14-oktober
        # Erst den Umgebungspegel messen, dann die Schwelle setzen -
        # eine feste Zahl aus alter Kalibrierung (anderes Mikrofon)
        # erkannte beim Sennheiser Profile das Satzende nicht mehr,
        # siehe assi_fehler.log vom 14.10.2026. Die alte Kalibrierung
        # bleibt nur als Mindestwert erhalten (_schwelle_aus_umgebung).
        if not sofort_bereit:
            time.sleep(self.UMGEBUNG_MESSDAUER_SEK)
        if self._abbruch:
            try:
                strom.stop()
                strom.close()
            except Exception:
                pass
            log("Aufnahme abgebrochen, es wird nichts gemeldet.")
            return
        umgebung = _umgebungspegel(umgebung_puffer)
        if umgebung is None:
            umgebung = SCHWELLE.get("grund", 0.00002)
        if not sofort_bereit:
            schwelle[0] = _schwelle_aus_umgebung(
                umgebung, SCHWELLE["stille"],
                2.0 if self.kurz else self.SPRACHE_FAKTOR)
        grenze = SCHWELLE["stille"] * SCHWELLE_OBERGRENZE_FAKTOR
        if schwelle[0] > grenze:
            log("Schwelle %.6f zu hoch (Umgebungspegel %.6f), "
                "begrenzt auf %.6f" % (schwelle[0], umgebung, grenze),
                "warning")
            schwelle[0] = grenze
        schwelle_bereit[0] = True
        if not sofort_bereit:
            letzter_ton[0] = time.time()
        nicht_sprechen_frist = min(self.geduld_sek, self.KEINE_SPRACHE_SEK)
        if self.volle_geduld or self.freier_name:
            nicht_sprechen_frist = self.geduld_sek
        stille_sek = self.NAMENS_PAUSE_SEK if self.freier_name else self.STILLE_SEK

        grund = None
        try:
            while True:
                time.sleep(0.1)
                if self._abbruch:
                    break
                jetzt = time.time()
                hat_begonnen = begonnen[0]
                fristbeginn = start
                hoechstdauer = self.HOECHSTDAUER_SEK
                if self.freier_name:
                    hoechstdauer = float("inf")
                elif self.volle_geduld:
                    if hat_begonnen:
                        fristbeginn = sprachbeginn[0]
                    else:
                        hoechstdauer = float("inf")
                wartefrist = nicht_sprechen_frist
                anlauf = anlauf_seit[0]
                if not hat_begonnen and anlauf is not None:
                    # Einen vor Ablauf begonnenen Laut noch bestaetigen.
                    wartefrist = max(wartefrist, anlauf - start
                                     + self.KONTAKT_SPRACHBEGINN_SEK + 0.1)
                grund = _aufnahme_stopp_grund(
                    jetzt - fristbeginn, hat_begonnen, jetzt - letzter_ton[0],
                    stille_sek, hoechstdauer,
                    wartefrist)
                if grund is not None:
                    break
        finally:
            try:
                strom.stop()
                strom.close()
            except Exception:
                pass

        if self._abbruch:
            log("Aufnahme abgebrochen, es wird nichts gemeldet.")
            return
        log("Aufnahme beendet: Grund %s, Dauer %.2f s, "
            "Umgebungspegel %.6f, Schwelle %.6f"
            % (grund, time.time() - start, umgebung, schwelle[0]))
        if not begonnen[0] or not puffer:
            self.leer.emit()
            return

        # PATCH-MARKE: quittungston-30-september
        # Genau hier, nicht erst wenn Whisper fertig ist: Der Benutzer
        # soll im selben Moment hoeren, dass die Aufnahme
        # angekommen ist - Whisper braucht danach noch ein bis
        # drei Sekunden.
        _quittungston()

        ton = np.concatenate(puffer, axis=0)
        if len(ton) / SAMPLERATE < self.MINDESTDAUER_SEK:
            self.leer.emit()
            return

        # Ortsfest statt bei Google. Der Ton geht unveraendert an
        # Whisper - keine Umwandlung in Ganzzahlen, kein Verpacken,
        # keine Netzverbindung.
        try:
            text = WHISPER.erkennen(
                _verstaerken(ton.flatten()),
                sprache_sek=ueber_schwelle[0] / float(SAMPLERATE),
                kurz=self.kurz)
        except Exception as e:
            log("Whisper: %s" % e, "error")
            self.stoerung.emit("Die Spracherkennung antwortet nicht.")
            return
        if not text:
            self.leer.emit()
            return
        if self._abbruch:
            return
        if not self.vertraulich:
            log("Verstanden: %s" % text)
        self.fertig.emit(text)
