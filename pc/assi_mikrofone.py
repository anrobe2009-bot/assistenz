"""Assistenz - welche Mikrofone es gibt, wie laut sie gerade sind und
welches benutzt wird.

WARUM ES DIESE DATEI GIBT

Der Benutzer wusste nicht sicher, welches Mikrofon die Assistenz benutzt. Die
Wahl im Bereich Audio wurde unter Linux nie angewendet: Der
Weckwort-Faden oeffnete immer "default". Hier steht deshalb an einer
Stelle, was gewaehlt ist (einstellungen.json, Schluessel "mikrofon":
Name und Kennung, nie eine Nummer), und assi_ohr._geraet() fragt hier
nach. Jede Stelle, die ein Mikrofon oeffnet, geht ueber _geraet().

LINUX
Die Liste kommt vom Tonserver (pactl): echte Aufnahmequellen, ohne
"Monitor of ..." und ohne Dubletten derselben Hardware. Geoeffnet wird
das Geraet "pulse" von PortAudio mit der Umgebungsvariable
PULSE_SOURCE, die libpulse beim Verbinden jedes Stroms liest (am
17.10.2026 mit zwei Quellen nachgeprueft: der Strom hing jeweils an der
gewaehlten Quelle). Der Pegel fuer die Anzeige wird dagegen mit je einem
parec-Prozess gemessen, damit viele Mikrofone gleichzeitig laufen, ohne
sich um die Umgebungsvariable zu streiten.

WINDOWS
Die Liste kommt aus sounddevice, zusammengefasst ueber den Kernnamen
(assi_feld_audio). Geoeffnet wird ueber den Namensteil wie bisher
(assi_ohr.mikrofon_suchen). Das Windows-Verhalten ist hier nicht
ausprobiert, siehe Bericht.

Die reinen Teile (Filtern, Pegelstufen, Wahl nach Name, Auswertung von
"Mikrofon finden") brauchen weder Mikrofon noch Qt und sind so
testbar. Es wird nie Ton gespeichert, nur Zahlen gemerkt.
"""

import json
import logging
import math
import os
import shutil
import subprocess
import sys
import threading
import time

_log = logging.getLogger("assistenz.mikrofone")

try:
    from assi_ohr import log as _hauptlog
except Exception:  # pragma: no cover
    _hauptlog = None


def log(text, art="info"):
    """Ins Log der Assistenz, ersatzweise ueber logging."""
    try:
        if _hauptlog is not None:
            _hauptlog(text, art)
            return
    except Exception:
        pass
    _log.log(logging.ERROR if art == "error" else logging.INFO, text)


LINUX = sys.platform.startswith("linux")
RATE = 16000
BLOCK_SEK = 0.1

# ------------------------------------------------------ Pegelstufen

# Prozent aus Dezibel: minus 60 dB ist 0 Prozent, 0 dB ist 100.
DB_UNTEN = -60.0
# Bis hier gilt es als still, darueber als Sprache, ab ZU_LAUT_RMS oder
# bei Spitze ab ZU_LAUT_SPITZE als zu laut / uebersteuert. Die Werte
# stammen aus dem Log dieses Rechners: Ruhe 0,0009, Sprache 0,018.
STILL_RMS = 0.003
ZU_LAUT_RMS = 0.2
ZU_LAUT_SPITZE = 0.99

# Farben des Balkens auf dem dunklen Grund FELD_GRUND. Alle haben
# mindestens 4,5:1 Kontrast (siehe kontrast() und den Test).
GRUND = "#12202f"
FARBEN = {"grau": "#9fb0c0", "gruen": "#7fd99a", "orange": "#ffb066"}
WORTE = {"grau": "still", "gruen": "Sprache", "orange": "zu laut"}


def prozent(rms):
    """Pegel als Prozent auf einer Dezibel-Skala, 0 bis 100."""
    if rms <= 0.0:
        return 0
    db = 20.0 * math.log10(rms)
    return int(round(max(0.0, min(100.0, (db - DB_UNTEN)
                                  / (0.0 - DB_UNTEN) * 100.0))))


def stufe(rms, spitze=0.0):
    """(Prozent, Wort, Farbname) zu einem Pegel. Die Farbe ist nie der
    einzige Traeger: Wort und Zahl gehoeren immer dazu."""
    if rms >= ZU_LAUT_RMS or spitze >= ZU_LAUT_SPITZE:
        farbe = "orange"
    elif rms >= STILL_RMS:
        farbe = "gruen"
    else:
        farbe = "grau"
    return prozent(rms), WORTE[farbe], farbe


def _hell(hexfarbe):
    """Relative Leuchtdichte nach WCAG."""
    h = hexfarbe.lstrip("#")
    kanaele = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        kanaele.append(c / 12.92 if c <= 0.03928
                       else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * kanaele[0] + 0.7152 * kanaele[1] + 0.0722 * kanaele[2]


def kontrast(farbe_a, farbe_b):
    a, b = _hell(farbe_a), _hell(farbe_b)
    hell, dunkel = max(a, b), min(a, b)
    return (hell + 0.05) / (dunkel + 0.05)


# ------------------------------------------------------ Geraeteliste

class Mikrofon:
    """Ein echtes Mikrofon. kennung ist stabil (Linux: Name der Quelle),
    name ist der klare Name zum Anzeigen und Sprechen."""

    def __init__(self, kennung, name, standard=False):
        self.kennung = kennung
        self.name = name
        self.standard = bool(standard)

    def __repr__(self):
        return "Mikrofon(%r)" % (self.name,)


def filtern_linux(quellen, standard_kennung=""):
    """Aus der pactl-Liste (list sources, JSON) nur echte Mikrofone.

    Weg fallen Abhoerkanaele ("Monitor of ..."), Eintraege ohne Namen
    und Software-Dubletten derselben Hardware (gleiche Karte, gleiche
    Seriennummer: ein USB-Geraet erscheint sonst einmal je Profil).
    Der Systemstandard gewinnt die Dublette, sonst der erste."""
    ergebnis = []
    gesehen = {}
    for q in quellen or []:
        name = str(q.get("name") or "").strip()
        beschreibung = str(q.get("description") or "").strip()
        if not name or not beschreibung:
            continue
        if name.endswith(".monitor") or q.get("monitor_of_sink") \
                or str(q.get("monitor_source") or "").strip() \
                or beschreibung.lower().startswith("monitor of"):
            continue
        eig = q.get("properties") or {}
        schluessel = (eig.get("device.serial") or eig.get("alsa.card_name")
                      or eig.get("device.bus_path") or beschreibung)
        schluessel = str(schluessel).strip().lower()
        ist_standard = bool(standard_kennung) and name == standard_kennung
        if schluessel in gesehen:
            alt = ergebnis[gesehen[schluessel]]
            if ist_standard and not alt.standard:
                ergebnis[gesehen[schluessel]] = Mikrofon(
                    name, beschreibung, True)
            continue
        gesehen[schluessel] = len(ergebnis)
        ergebnis.append(Mikrofon(name, beschreibung, ist_standard))
    return ergebnis


def filtern_windows(angabenliste, standard_name=""):
    """Aus sd.query_devices() ein Eintrag je Hardware: Ausgabegeraete,
    Geisterguerte (Stereomix, Freisprech ...) und ungueltige Eintraege
    fallen weg, gleiche Hardware aus mehreren Schnittstellen zaehlt
    einmal. Die Kernarbeit macht assi_feld_audio._geraeteliste."""
    import assi_feld_audio as A
    namen = A._geraeteliste(angabenliste, "max_input_channels")
    standard = A._kernname(standard_name).lower() if standard_name else ""
    return [Mikrofon(n, n, n.lower() == standard) for n in namen]


def _pactl_json(*args):
    pactl = shutil.which("pactl")
    if not pactl:
        raise OSError("pactl fehlt")
    antwort = subprocess.run([pactl, "--format=json"] + list(args),
                             capture_output=True, timeout=4)
    if antwort.returncode != 0:
        raise OSError("pactl: Rueckgabe %d" % antwort.returncode)
    return json.loads(antwort.stdout.decode("utf-8", "replace"))


def liste_holen():
    """Die Mikrofone dieses Rechners, Systemstandard gekennzeichnet.
    Leer, wenn sich nichts ermitteln laesst (dann kein Absturz)."""
    try:
        if LINUX:
            standard = ""
            try:
                standard = subprocess.run(
                    [shutil.which("pactl") or "pactl", "get-default-source"],
                    capture_output=True, timeout=3
                ).stdout.decode("utf-8", "replace").strip()
            except Exception:
                standard = ""
            return filtern_linux(_pactl_json("list", "sources"), standard)
        import sounddevice as sd
        try:
            std = str(sd.query_devices(kind="input").get("name") or "")
        except Exception:
            std = ""
        return filtern_windows(sd.query_devices(), std)
    except Exception as fehler:
        log("Mikrofonliste: %s" % fehler, "warning")
        return []


# ------------------------------------------------------ Gewaehltes

def gewaehlt_lesen():
    """(name, kennung) aus einstellungen.json, oder ('', '')."""
    try:
        import assi_einstellungen as E
        roh = E.lade_einstellungen().get("mikrofon") or {}
        return (str(roh.get("name") or "").strip(),
                str(roh.get("kennung") or "").strip())
    except Exception as fehler:
        log("Mikrofonwahl lesen: %s" % fehler, "warning")
        return "", ""


def gewaehlt_speichern(mikrofon):
    """Speichert Name und Kennung (nie einen Index)."""
    import assi_einstellungen as E
    daten = E.lade_einstellungen()
    daten["mikrofon"] = {"name": mikrofon.name,
                         "kennung": mikrofon.kennung}
    E.speichere_einstellungen(daten)


def aufloesen(gespeichert, liste):
    """Findet das gespeicherte Mikrofon in der Liste.

    gespeichert ist (name, kennung). Zurueck kommt (Mikrofon oder None,
    Hinweis). Nichts gespeichert: (None, ''). Gespeichert, aber nicht
    da (abgesteckt): (None, Satz) - der Systemstandard gilt."""
    name, kennung = gespeichert
    if not name and not kennung:
        return None, ""
    for m in liste:
        if kennung and m.kennung == kennung:
            return m, ""
    for m in liste:
        if name and m.name.strip().lower() == name.lower():
            return m, ""
    return None, ("Dein Mikrofon %s ist nicht angeschlossen. Ich "
                  "nutze das Standardmikrofon." % (name or kennung))


def aktuell_aufloesen():
    """Die jetzt gueltige Wahl nach der echten Geraeteliste."""
    return aufloesen(gewaehlt_lesen(), liste_holen())


_AKTUELL = {"fertig": False, "mikrofon": None, "wirkt": False}
_SPERRE = threading.Lock()


def neu_aufloesen():
    """Liest die Wahl neu und setzt sie fuer alle kuenftigen Strome
    in Kraft. Aufrufen nach dem Speichern und beim Start."""
    mikrofon, _hinweis = aktuell_aufloesen()
    with _SPERRE:
        _AKTUELL["fertig"] = True
        _AKTUELL["mikrofon"] = mikrofon
        _AKTUELL["wirkt"] = False
        if LINUX:
            if _echo_aktiv():
                # Echounterdrueckung: Weckwort und Aufnahme lesen von der
                # Echo-Quelle (sie liest ihrerseits vom gewaehlten
                # Mikrofon, siehe echo_vorbereiten).
                import assi_echo as _ECHO
                os.environ["PULSE_SOURCE"] = _ECHO.QUELLE
                _AKTUELL["wirkt"] = True
            elif mikrofon is not None:
                os.environ["PULSE_SOURCE"] = mikrofon.kennung
                _AKTUELL["wirkt"] = True
            else:
                os.environ.pop("PULSE_SOURCE", None)
        elif mikrofon is not None:
            _AKTUELL["wirkt"] = True
    log("Mikrofonwahl: %s" % (mikrofon.name if mikrofon
                              else "Systemstandard"))
    return mikrofon


def _echo_aktiv():
    try:
        import assi_echo as _ECHO
        return _ECHO.aktiv()
    except Exception:
        return False


def echo_vorbereiten():
    """Beim Start vor dem ersten Mikrofongebrauch aufrufen: prueft und
    laedt die Echounterdrueckung (das gewaehlte Mikrofon wird ihr
    Master) und loest die Mikrofonwahl danach neu auf. Wirft nie; ohne
    Echounterdrueckung bleibt alles wie bisher."""
    try:
        import assi_echo as _ECHO
        mikrofon, _hinweis = aktuell_aufloesen()
        _ECHO.starten(mikrofon.kennung if mikrofon is not None else None)
    except Exception as fehler:
        log("Echounterdrueckung: %s" % type(fehler).__name__, "warning")
    return neu_aufloesen()


def aktuelles_mikrofon():
    """Das gewaehlte Mikrofon (einmal beim ersten Gebrauch aufgeloest),
    oder None fuer den Systemstandard."""
    with _SPERRE:
        fertig = _AKTUELL["fertig"]
    if not fertig:
        neu_aufloesen()
    with _SPERRE:
        return _AKTUELL["mikrofon"]


def sd_geraet():
    """Fuer assi_ohr._geraet(): (gewaehlt, geraet). gewaehlt ist False,
    wenn nichts gewaehlt ist oder das Mikrofon fehlt - dann gilt der
    bisherige Weg. Sonst ist geraet das, was sounddevice als device
    bekommt."""
    m = aktuelles_mikrofon()
    if LINUX and _echo_aktiv():
        return True, "pulse"
    if m is None:
        return False, None
    if LINUX:
        # PULSE_SOURCE steht seit neu_aufloesen() in der Umgebung.
        return True, "pulse"
    try:
        import assi_ohr as OHR
        nummer = OHR.mikrofon_suchen(m.name)
        if nummer is not None:
            return True, nummer
    except Exception as fehler:
        log("Mikrofon oeffnen: %s" % fehler, "warning")
    return False, None


def fehlt_meldung():
    """Satz, wenn ein gespeichertes Mikrofon fehlt, sonst None. Gedacht
    fuer die einmalige Ansage beim Start."""
    gespeichert = gewaehlt_lesen()
    if not gespeichert[0] and not gespeichert[1]:
        return None
    m, hinweis = aufloesen(gespeichert, liste_holen())
    return hinweis or None


# ------------------------------------------------------ Messen

def rms_spitze(daten):
    """RMS und Spitze eines Blocks (float, -1 bis 1)."""
    if len(daten) == 0:
        return 0.0, 0.0
    quadrat = 0.0
    spitze = 0.0
    for w in daten:
        a = abs(float(w))
        quadrat += a * a
        if a > spitze:
            spitze = a
    return math.sqrt(quadrat / len(daten)), spitze


def bloecke_linux(mikrofon):
    """Erzeugt (rms, spitze) je 100 ms ueber einen parec-Prozess. Der
    Prozess wird im finally beendet, auch wenn der Aufrufer die
    Schleife abbricht. Wirft OSError, wenn er nicht startet."""
    parec = shutil.which("parec")
    if not parec:
        raise OSError("parec fehlt")
    prozess = subprocess.Popen(
        [parec, "--device=%s" % mikrofon.kennung, "--rate=%d" % RATE,
         "--channels=1", "--format=s16le", "--latency-msec=100"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        gross = int(RATE * BLOCK_SEK) * 2
        while True:
            roh = prozess.stdout.read(gross)
            if not roh or len(roh) < gross:
                raise OSError("Mikrofon liefert nichts")
            werte = [int.from_bytes(roh[i:i + 2], "little", signed=True)
                     / 32768.0 for i in range(0, len(roh), 2)]
            yield rms_spitze(werte)
    finally:
        try:
            prozess.terminate()
            prozess.wait(timeout=2)
        except Exception:
            try:
                prozess.kill()
            except Exception:
                pass


def bloecke_windows(mikrofon):
    """Wie bloecke_linux, ueber einen sounddevice-Strom. Der Strom wird
    im finally geschlossen."""
    import sounddevice as sd
    import assi_ohr as OHR
    nummer = OHR.mikrofon_suchen(mikrofon.name)
    strom = sd.InputStream(samplerate=RATE, channels=1, dtype="float32",
                           blocksize=int(RATE * BLOCK_SEK), device=nummer)
    try:
        strom.start()
        while True:
            daten, _ = strom.read(int(RATE * BLOCK_SEK))
            yield rms_spitze(daten.flatten())
    finally:
        try:
            strom.stop()
            strom.close()
        except Exception:
            pass


def bloecke_standard(mikrofon):
    return bloecke_linux(mikrofon) if LINUX else bloecke_windows(mikrofon)


class Messgruppe:
    """Misst alle uebergebenen Mikrofone gleichzeitig, je ein eigener
    Faden und ein eigener Strom. Ein Geraet, das sich nicht oeffnen
    laesst, steht auf 'nicht messbar' und stoert die anderen nicht.

    quelle(mikrofon) liefert (rms, spitze) im Takt von etwa 100 ms; sie
    ist fuer Tests austauschbar."""

    # Wie lange auf den ersten Block gewartet wird, bevor ein Geraet
    # als nicht messbar gilt.
    ERSTER_BLOCK_SEK = 3.0

    def __init__(self, mikrofone, quelle=None):
        self.mikrofone = list(mikrofone)
        self._quelle = quelle or bloecke_standard
        self._sperre = threading.Lock()
        self._halt = threading.Event()
        self._faeden = []
        self._stand = {m.kennung: {"rms": 0.0, "spitze": 0.0,
                                   "messbar": True, "gesehen": False}
                       for m in self.mikrofone}
        self._summe = {}
        self._start = 0.0

    def starten(self):
        self._halt.clear()
        self._start = time.time()
        for m in self.mikrofone:
            f = threading.Thread(target=self._lauf, args=(m,),
                                 daemon=True)
            self._faeden.append(f)
            f.start()

    def _lauf(self, mikrofon):
        kennung = mikrofon.kennung
        erzeuger = None
        try:
            erzeuger = self._quelle(mikrofon)
            for rms, spitze in erzeuger:
                if self._halt.is_set():
                    break
                with self._sperre:
                    s = self._stand[kennung]
                    s["rms"], s["spitze"] = rms, spitze
                    s["messbar"], s["gesehen"] = True, True
                    if kennung in self._summe:
                        summe = self._summe[kennung]
                        summe[0] += rms * rms
                        summe[1] += 1
        except Exception as fehler:
            # Nur die Art, nie Inhalt: belegt, exklusiv oder weg.
            log("Mikrofon %s nicht messbar: %s"
                % (mikrofon.name, type(fehler).__name__), "warning")
            with self._sperre:
                s = self._stand[kennung]
                s["messbar"], s["rms"], s["spitze"] = False, 0.0, 0.0
        finally:
            try:
                if erzeuger is not None:
                    erzeuger.close()
            except Exception:
                pass

    def stand(self):
        """kennung -> {rms, spitze, messbar}. Ein Geraet ohne ersten
        Block nach ERSTER_BLOCK_SEK gilt als nicht messbar."""
        jetzt = time.time()
        with self._sperre:
            ergebnis = {}
            for kennung, s in self._stand.items():
                messbar = s["messbar"]
                if (messbar and not s["gesehen"]
                        and jetzt - self._start > self.ERSTER_BLOCK_SEK
                        and self._start):
                    messbar = False
                ergebnis[kennung] = {"rms": s["rms"],
                                     "spitze": s["spitze"],
                                     "messbar": messbar}
            return ergebnis

    def sammeln_start(self):
        """Ab jetzt zaehlt jeder Block fuer den Gesamtpegel."""
        with self._sperre:
            self._summe = {m.kennung: [0.0, 0] for m in self.mikrofone}

    def sammeln_ende(self):
        """kennung -> mittlerer Pegel (RMS ueber alle Bloecke), oder None
        fuer nicht messbar."""
        with self._sperre:
            ergebnis = {}
            for kennung, (quadrate, anzahl) in self._summe.items():
                if not self._stand[kennung]["messbar"] or anzahl == 0:
                    ergebnis[kennung] = None
                else:
                    ergebnis[kennung] = math.sqrt(quadrate / anzahl)
            self._summe = {}
            return ergebnis

    def stoppen(self, geduld=3.0):
        """Beendet alle Faeden und damit alle Stroeme."""
        self._halt.set()
        ende = time.time() + geduld
        for f in self._faeden:
            f.join(max(0.0, ende - time.time()))
        self._faeden = []

    def laeuft(self):
        return any(f.is_alive() for f in self._faeden)


# ------------------------------------------------------ Mikrofon finden

NAHE_FAKTOR = 1.5
NICHTS_RMS = STILL_RMS

SATZ_ANSAGE = ("Sprich jetzt normal. Ich sage dir, welches Mikrofon dich "
               "hoert.")
SATZ_NICHTS = ("Ich habe nichts gehört. Prüfe, ob dein Mikrofon "
               "eingeschaltet ist.")
SATZ_FRAGE = "Soll ich dieses Mikrofon verwenden?"


def finden_auswerten(pegel, mikrofone):
    """Wertet die Messung von 'Mikrofon finden' aus.

    pegel: kennung -> RMS oder None (nicht messbar).
    Zurueck: (art, namen, satz) mit art 'nichts', 'eins' oder 'mehrere'.
    'mehrere', wenn ein zweites Mikrofon nahezu gleich laut hoert
    (Abstand unter dem Faktor NAHE_FAKTOR)."""
    namen = {m.kennung: m.name for m in mikrofone}
    gueltig = [(w, k) for k, w in pegel.items() if w is not None]
    gueltig.sort(reverse=True)
    if not gueltig or gueltig[0][0] < NICHTS_RMS:
        return "nichts", [], SATZ_NICHTS
    bester = gueltig[0][0]
    nahe = [k for w, k in gueltig if w * NAHE_FAKTOR > bester
            and w >= NICHTS_RMS]
    if len(nahe) > 1:
        liste = [namen.get(k, k) for k in nahe]
        return "mehrere", liste, ("Mehrere Mikrofone hören dich: "
                                  "%s." % ", ".join(liste))
    name = namen.get(gueltig[0][1], gueltig[0][1])
    return "eins", [name], "Das Mikrofon %s hört dich am besten." % name


def mikrofon_zu_name(mikrofone, name):
    for m in mikrofone:
        if m.name == name:
            return m
    return None


class Finden:
    """'Mikrofon finden' fuer das Hauptfenster (host): Ansage, Stille
    abwarten, Starton, acht Sekunden messen, Ergebnis ansagen, fragen,
    nur nach klarem Ja speichern. Der Weckwort-Faden und das
    Nachfrage-Fenster sind waehrenddessen aus (wie beim Mikrofontest
    des Weckworts) und gehen am Ende wieder an."""

    MESS_SEK = 8.0
    STILLE_MAX_MS = 30000

    def __init__(self, host, gruppe, mikrofone, zeit=None,
                 speichern=None, ton=None):
        self.host = host
        self.gruppe = gruppe
        self.mikrofone = list(mikrofone)
        self._zeit = zeit          # zeit(sekunden, funktion): wartet
        self._speichern = speichern or gewaehlt_speichern
        self._ton = ton or _ton_start
        self.laeuft = False

    def starten(self):
        h = self.host
        if self.laeuft or getattr(h, "_telefon_laeuft", False) \
                or getattr(h, "_weckwort_test", None) is not None:
            return False
        self.laeuft = True
        try:
            h._nachlauf.stop()
            h._im_nachlauf = False
            h._hatte_gespraech = False
            h._lauschen_stoppen()
            h.stimme.abbrechen()
            h._weckwort_test = self
            h._mikrofontest = self
            h.zustand("spricht")
            h.stimme.sprich(SATZ_ANSAGE)
            h._warte_auf_stille_dann(self._geschuetzt(self._messen),
                                     hoechstens_ms=self.STILLE_MAX_MS)
        except Exception as fehler:
            log("Mikrofon finden, Start: %s" % fehler, "error")
            self._beenden("Das hat nicht geklappt.")
        return True

    def _geschuetzt(self, funktion):
        def lauf(*args):
            if not self.laeuft:
                return
            try:
                funktion(*args)
            except Exception as fehler:
                log("Mikrofon finden: %s" % fehler, "error")
                self._beenden("Das hat nicht geklappt.")
        return lauf

    def _messen(self):
        self._ton()
        self.host.zustand("hoert")
        self.gruppe.sammeln_start()
        self._zeit(self.MESS_SEK, self._geschuetzt(self._fertig))

    def _fertig(self):
        pegel = self.gruppe.sammeln_ende()
        art, namen, satz = finden_auswerten(pegel, self.mikrofone)
        log("Mikrofon finden: %s, Pegel %s"
            % (art, ", ".join("%.4f" % w for w in pegel.values()
                              if w is not None) or "keine"))
        if art != "eins":
            self._beenden(satz)
            return
        mikrofon = mikrofon_zu_name(self.mikrofone, namen[0])
        # Test zu Ende; die Antwort nimmt das Nachfrage-Fenster
        # (oder das Weckwort gefolgt von „ja“) entgegen.
        self._beenden("%s %s" % (satz, SATZ_FRAGE), lauschen=False)
        self.host._ja_nein_erwarten(
            lambda ja: self._nach_antwort(ja, mikrofon))

    def abbrechen(self):
        self._beenden(lauschen=False)

    def _nach_antwort(self, ja, mikrofon):
        if not ja or mikrofon is None:
            return "Gut, ich lasse alles, wie es ist."
        self._speichern(mikrofon)
        neu_aufloesen()
        try:
            self.host._mikrofon_gewechselt()
        except Exception as fehler:
            log("Mikrofon gewechselt: %s" % fehler, "warning")
        return "Gespeichert. Ich nutze jetzt %s." % mikrofon.name

    def _beenden(self, satz=None, lauschen=True):
        h = self.host
        self.laeuft = False
        h._weckwort_test = None
        h._mikrofontest = None
        if satz:
            try:
                h.zustand("spricht")
                h.stimme.sprich(satz)
            except Exception as fehler:
                log("Mikrofon finden, Ansage: %s" % fehler, "error")
        if lauschen:
            try:
                h._lauschen_starten()
            except Exception as fehler:
                log("Mikrofon finden, Weckwort wieder an: %s" % fehler,
                    "error")


def _ton_start():
    try:
        from assi_ton import DIENST
        DIENST.beep(880, 120)
    except Exception as fehler:
        log("Mikrofon finden, Ton: %s" % fehler, "warning")
