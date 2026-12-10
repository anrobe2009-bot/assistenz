"""Lisa - Audio-Ausgabe.

Unter Windows laufen kurze Toene ueber winsound, das ist sofort da.

Fuer die Sprachdateien wird dort die Windows-Multimedia-Schnittstelle
benutzt (winmm.dll, MCI). Sie steckt in jedem Windows, braucht kein
Zusatzpaket und keinen fremden Prozess.

Unter Linux spielt ein kleines Abspielprogramm als Unterprozess:
mpv oder ffplay fuer die Sprachdateien (MP3), paplay, pw-play oder
aplay fuer die kurzen Toene, die als winzige WAV-Datei erzeugt
werden. Der Unterprozess folgt dem Standard-Ausgabegeraet des
Systems und laesst sich zum Abbrechen einfach beenden.

Frueher lief das ueber PowerShell. Das kostete rund eine Sekunde
Startzeit je Ausgabe und war die Hauptursache der langen Wartezeiten.
PowerShell bleibt nur als letzter Rueckfall.

Nichts hier darf den Hauptfaden anhalten. Deshalb Warteschlange und
eigener Arbeitsfaden; wer auf das Ende warten will, wartet auf das
mitgelieferte Ereignis - niemals aus dem Hauptfaden heraus.

Neu ist stoppen(): Beim Vorlesen von Nachrichten muss der Benutzer
dazwischenrufen koennen. Ohne das laeuft eine angefangene Ausgabe bis
zum letzten Wort, und wer nach dem zweiten Satz weiterwill, wartet
trotzdem eine Minute.
"""

import os
import math
import queue
import ctypes
import shutil
import struct
import tempfile
import threading
import subprocess

from assi_ohr import log
import assi_plattform as PLATTFORM

_WINDOWS = PLATTFORM.laeuft_unter_windows()

try:
    import winsound
except ImportError:
    winsound = None

_KEIN_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_MCI = None
if _WINDOWS:
    try:
        _MCI = ctypes.WinDLL("winmm.dll").mciSendStringW
        _MCI.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p,
                         ctypes.c_uint, ctypes.c_void_p]
    except Exception as e:      # sollte unter Windows nie passieren
        _MCI = None
        log("winmm nicht verfuegbar: %s" % e, "error")

# --------------------------------------------------------------- Linux
# Abspielprogramme in der Reihenfolge, in der sie versucht werden.
# Sprachdateien sind MP3, dafuer taugen nur mpv und ffplay sicher.
# Die kurzen Toene sind WAV; dort sind paplay und pw-play am
# schnellsten da.
_PLAYER_DATEI = (
    ("mpv", ["--no-config", "--no-terminal", "--no-video",
             "--really-quiet", "--audio-display=no",
             "--force-window=no", "--load-scripts=no"]),
    ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
)
_PLAYER_TON = (
    ("paplay", []),
    ("pw-play", []),
    ("aplay", ["-q"]),
) + _PLAYER_DATEI

# Lautstaerke der selbst erzeugten Toene (0 bis 1). Bewusst mittel:
# Die Toene sollen auffallen, aber nicht erschrecken.
TON_PEGEL = 0.3
_TON_ABTASTRATE = 44100
_TON_ORDNER = os.path.join(tempfile.gettempdir(), "assistenz_toene")

_gemeldet = set()


def _einmal_melden(schluessel, text, stufe="warning"):
    """Schreibt eine Zeile ins Log, aber nur beim ersten Mal."""
    if schluessel in _gemeldet:
        return
    _gemeldet.add(schluessel)
    log(text, stufe)


def _wiedergabe_umgebung():
    """Umgebung des Abspielprogramms: mit Echo-Senke, wenn die
    Echounterdrueckung aktiv ist (assi_echo), sonst unveraendert."""
    try:
        import assi_echo
        return assi_echo.wiedergabe_umgebung()
    except Exception:
        return None


def _player_finden(liste, ausser=()):
    """Das erste vorhandene Abspielprogramm als fertiger Anfang des
    Befehls, oder None."""
    for name, optionen in liste:
        if name in ausser:
            continue
        pfad = shutil.which(name)
        if pfad:
            return [pfad] + optionen
    return None


def ton_datei(hoehe, dauer_ms):
    """Eine kleine WAV-Datei mit einem Sinuston. Wird einmal erzeugt
    und danach wiederverwendet. Weicher Ein- und Ausklang, damit es
    nicht knackt."""
    hoehe = max(50, min(int(hoehe), 8000))
    dauer_ms = max(10, min(int(dauer_ms), 5000))
    name = "ton_%d_%d_%d.wav" % (hoehe, dauer_ms, int(TON_PEGEL * 1000))
    pfad = os.path.join(_TON_ORDNER, name)
    if os.path.exists(pfad):
        return pfad
    os.makedirs(_TON_ORDNER, exist_ok=True)
    n = int(_TON_ABTASTRATE * dauer_ms / 1000.0)
    rampe = min(n // 2, int(_TON_ABTASTRATE * 0.005))
    daten = bytearray()
    for i in range(n):
        h = 1.0
        if rampe:
            if i < rampe:
                h = i / rampe
            elif i >= n - rampe:
                h = (n - 1 - i) / rampe
        wert = TON_PEGEL * h * math.sin(
            2.0 * math.pi * hoehe * i / _TON_ABTASTRATE)
        daten += struct.pack("<h", int(wert * 32767))
    import wave
    vorlaeufig = pfad + ".%d.teil" % os.getpid()
    with wave.open(vorlaeufig, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(_TON_ABTASTRATE)
        w.writeframes(bytes(daten))
    os.replace(vorlaeufig, pfad)
    return pfad


def _mci(befehl, puffer=False):
    if _MCI is None:
        return None
    if puffer:
        raum = ctypes.create_unicode_buffer(256)
        rc = _MCI(befehl, raum, 256, None)
        return raum.value if rc == 0 else None
    return "" if _MCI(befehl, None, 0, None) == 0 else None


class TonDienst:

    def __init__(self):
        self._schlange = queue.Queue()
        self._arbeiter = None
        self._nummer = 0
        self.pausiert = False
        self._abbruch = threading.Event()
        self._laeuft = None            # Aliasname der laufenden Datei
        self._sperre = threading.Lock()

    # ----------------------------------------------------- oeffentlich
    def beep(self, hoehe, dauer_ms):
        """Kehrt sofort zurueck. Aus dem Hauptfaden gefahrlos."""
        if not self.pausiert:
            self.einreihen(("BEEP", int(hoehe), int(dauer_ms)))

    def play(self, pfad, warten=False, grenze=180.0):
        """warten nur aus einem Hintergrundfaden benutzen."""
        if not os.path.exists(pfad):
            return False
        ereignis = threading.Event() if warten else None
        self.einreihen(("PLAY", pfad), ereignis)
        if ereignis is None:
            return True
        return ereignis.wait(grenze)

    def einreihen(self, auftrag, ereignis=None):
        """Auftrag in die Schlange. Kehrt sofort zurueck."""
        self._arbeiter_sicherstellen()
        self._schlange.put((auftrag, ereignis))

    def leerlauf(self, grenze=180.0):
        """Wartet, bis alles Vorherige abgearbeitet ist. Nur aus einem
        Hintergrundfaden aufrufen."""
        ereignis = threading.Event()
        self.einreihen(("NICHTS",), ereignis)
        return ereignis.wait(grenze)

    def stoppen(self):
        """Bricht die laufende Ausgabe ab und wirft die Warteschlange
        weg. Wartende Ereignisse werden gesetzt, sonst haengt jemand
        auf ewig in leerlauf fest.

        Danach muss weiter() aufgerufen werden, sonst schluckt der
        Dienst auch alles Nachfolgende."""
        self._abbruch.set()
        weggeworfen = 0
        while True:
            try:
                _, ereignis = self._schlange.get_nowait()
            except queue.Empty:
                break
            if ereignis is not None:
                ereignis.set()
            weggeworfen += 1
        with self._sperre:
            name = self._laeuft
        if name:
            if isinstance(name, str):
                _mci("stop %s" % name)
            else:
                self._prozess_beenden(name)
        if weggeworfen:
            log("Ausgabe abgebrochen: %d Stuecke verworfen." % weggeworfen)
        return weggeworfen

    def weiter(self):
        """Hebt den Abbruch auf. Ohne das bleibt Lisa stumm."""
        self._abbruch.clear()

    def abgebrochen(self):
        return self._abbruch.is_set()

    def beschaeftigt(self):
        """Wahr, solange noch etwas abgespielt wird oder in der
        Warteschlange wartet.

        Grundlage fuer das Warten auf echte Stille, bevor das
        Mikrofon wieder aufgeht: Ein MCI-Stop wirkt sofort, aber erst
        wenn hier nichts mehr laeuft, ist auch sicher nichts mehr aus
        dem Lautsprecher zu hoeren."""
        with self._sperre:
            laeuft = self._laeuft is not None
        return laeuft or not self._schlange.empty()

    def beenden(self):
        self.einreihen(None)
        if self._arbeiter is not None:
            self._arbeiter.join(timeout=3)

    # ---------------------------------------------------------- intern
    def _arbeiter_sicherstellen(self):
        if self._arbeiter is not None and self._arbeiter.is_alive():
            return
        self._arbeiter = threading.Thread(target=self._arbeiten, daemon=True)
        self._arbeiter.start()

    def _arbeiten(self):
        while True:
            auftrag, ereignis = self._schlange.get()
            if auftrag is None:
                if ereignis is not None:
                    ereignis.set()
                return
            try:
                art = auftrag[0]
                # Nach einem Abbruch wird nichts mehr abgespielt, aber
                # NICHTS muss durch - daran haengt leerlauf().
                if self._abbruch.is_set() and art != "NICHTS":
                    continue
                if art == "BEEP":
                    self._beep(auftrag[1], auftrag[2])
                elif art == "PLAY":
                    self._play(auftrag[1])
            except Exception as e:
                log("Audio: %s" % e, "error")
            finally:
                if ereignis is not None:
                    ereignis.set()

    def _beep(self, hoehe, dauer):
        if not _WINDOWS:
            try:
                pfad = ton_datei(hoehe, dauer)
            except Exception as e:
                log("Ton erzeugen: %s" % e, "error")
                return
            self._linux_abspielen(pfad, _PLAYER_TON)
            return
        if winsound is not None:
            try:
                winsound.Beep(hoehe, dauer)
                return
            except Exception as e:
                log("winsound.Beep: %s" % e, "warning")
        self._powershell("[console]::beep(%d,%d)" % (hoehe, dauer))

    def _linux_abspielen(self, pfad, liste):
        """Spielt eine Datei mit dem ersten brauchbaren Programm und
        wartet, bis es fertig ist. Scheitert eines, kommt das naechste
        dran; das Scheitern steht nur einmal im Log."""
        versucht = []
        while True:
            befehl = _player_finden(liste, ausser=versucht)
            if befehl is None:
                _einmal_melden(
                    "kein_player",
                    "Kein Abspielprogramm gefunden (mpv, ffplay, "
                    "paplay, pw-play, aplay): Ausgabe bleibt stumm.",
                    "error")
                return False
            versucht.append(os.path.basename(befehl[0]))
            with self._sperre:
                if self._abbruch.is_set():
                    return True
                try:
                    prozess = subprocess.Popen(
                        befehl + [pfad], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        env=_wiedergabe_umgebung())
                except OSError as e:
                    _einmal_melden("start_" + versucht[-1],
                                   "%s startet nicht: %s"
                                   % (versucht[-1], e))
                    continue
                self._laeuft = prozess
            try:
                rc = prozess.wait()
            finally:
                with self._sperre:
                    self._laeuft = None
            if rc == 0 or self._abbruch.is_set() or rc < 0:
                return True
            _einmal_melden("rc_" + versucht[-1],
                           "%s meldet Fehler %s, versuche das naechste "
                           "Abspielprogramm." % (versucht[-1], rc))

    @staticmethod
    def _prozess_beenden(prozess):
        try:
            if prozess.poll() is None:
                prozess.terminate()
        except Exception as e:
            log("Abspielprogramm beenden: %s" % e, "warning")

    def _play(self, pfad):
        # Fuer die Sprachwelle: Huellkurve der Datei, nach Zeit gelesen.
        try:
            import assi_pegel
            assi_pegel.AUSGABE.beginn(pfad)
        except Exception as e:
            log("Ausgabepegel: %s" % type(e).__name__, "warning")
        try:
            self._play_spielen(pfad)
        finally:
            try:
                import assi_pegel
                assi_pegel.AUSGABE.ende()
            except Exception:
                pass

    def _play_spielen(self, pfad):
        if not _WINDOWS:
            self._linux_abspielen(pfad, _PLAYER_DATEI)
            return
        self._nummer += 1
        name = "lisa%d" % self._nummer
        kurz = self._kurzname(pfad)
        if _mci('open "%s" type mpegvideo alias %s' % (kurz, name)) is None:
            log("MCI oeffnen fehlgeschlagen, weiche aus.", "warning")
            self._notfall_abspielen(pfad)
            return
        with self._sperre:
            self._laeuft = name
        try:
            _mci("play %s wait" % name)
        finally:
            with self._sperre:
                self._laeuft = None
            _mci("close %s" % name)

    @staticmethod
    def _kurzname(pfad):
        """MCI verdaut Leerzeichen und Umlaute schlecht. Der kurze
        8.3-Name von Windows umgeht beides."""
        try:
            puffer = ctypes.create_unicode_buffer(512)
            if ctypes.windll.kernel32.GetShortPathNameW(pfad, puffer, 512):
                return puffer.value
        except Exception:
            pass
        return pfad

    def _notfall_abspielen(self, pfad):
        datei = pfad.replace("\\", "\\\\")
        self._powershell(
            "Add-Type -AssemblyName presentationCore; "
            "$p = New-Object System.Windows.Media.MediaPlayer; "
            '$p.Open([uri]"%s"); '
            "$w=0; while(-not $p.NaturalDuration.HasTimeSpan -and $w -lt 60)"
            "{Start-Sleep -Milliseconds 25; $w++}; $p.Play(); "
            "if($p.NaturalDuration.HasTimeSpan)"
            "{Start-Sleep -Milliseconds "
            "($p.NaturalDuration.TimeSpan.TotalMilliseconds+200)}"
            "else{Start-Sleep -Seconds 5}; $p.Stop(); $p.Close()" % datei)

    @staticmethod
    def _powershell(inhalt, grenze=120):
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-Command", inhalt],
                creationflags=_KEIN_FENSTER, timeout=grenze,
                capture_output=True)
            return True
        except Exception as e:
            log("PowerShell-Rueckfall: %s" % e, "error")
            return False


DIENST = TonDienst()
