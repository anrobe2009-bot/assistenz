"""Assistenz - Echounterdrueckung ueber PipeWire/PulseAudio.

Wie HAUSGEMACHT (DesktopEchoCancel.kt): module-echo-cancel mit WebRTC,
Quelle hg_echo_quelle, Senke hg_echo_senke, gleiche Parameter. Beide
Programme teilen sich dieselbe Instanz. Die Stimme der Assistenz geht
an die Senke, Weckwort und Aufnahme lesen von der Quelle. Der Echo-
Canceller kennt so die eigene Stimme und zieht sie aus dem Mikrofon.

Regeln:
- Existiert die Instanz schon (zum Beispiel von HAUSGEMACHT), wird sie
  nur benutzt.
- Die Assistenz ENTLAEDT NIE: Ein anderes Programm koennte sie nutzen.
  Die Instanz bleibt bis zur Abmeldung bestehen.
- Der Systemstandard fuer Quelle und Senke wird nie bewusst geaendert;
  hat das Laden ihn verschoben, wird er zurueckgesetzt.
- Jeder Fehler fuehrt still zurueck zu den bisherigen Geraeten, mit
  einer Zeile im Log. Es wird nie gewartet: jeder pactl-Aufruf hat ein
  kurzes Zeitlimit.
- Schalter echo_unterdrueckung in einstellungen.json (Vorgabe an).
Nur Linux. Windows bleibt unveraendert.
"""

import logging
import os
import shutil
import subprocess
import sys
import threading

LOG = logging.getLogger("assistenz.echo")

QUELLE = "hg_echo_quelle"
SENKE = "hg_echo_senke"
PRAEFIX = "hg_echo_"
ZEITLIMIT_SEK = 2.5

_sperre = threading.Lock()
_zustand = {"aktiv": False, "eigenes_modul": None, "grund": "nicht gestartet"}


def _melden(text, stufe="info"):
    """Ins Log der Assistenz (assi_fehler.log), sonst nur ins logging."""
    getattr(LOG, stufe)(text)
    try:
        from assi_ohr import log
        log("Echo: " + text, stufe)
    except Exception:
        pass


def schalter_an():
    """Der Schalter echo_unterdrueckung (Vorgabe an)."""
    try:
        import assi_einstellungen as E
        return bool(E.lade_einstellungen().get("echo_unterdrueckung", True))
    except Exception as fehler:
        LOG.warning("Echo-Schalter nicht lesbar: %s", type(fehler).__name__)
        return True


def einsatz_moeglich():
    return sys.platform.startswith("linux") and bool(shutil.which("pactl"))


def pactl(argumente):
    """Ein pactl-Aufruf. Gibt die Ausgabe zurueck oder None bei Fehler,
    Zeitlimit oder Rueckgabecode ungleich null. Englische Ausgabe."""
    umgebung = dict(os.environ)
    umgebung["LC_ALL"] = "C"
    try:
        lauf = subprocess.run(
            ["pactl"] + list(argumente), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=ZEITLIMIT_SEK, env=umgebung, check=False)
    except (OSError, subprocess.SubprocessError) as fehler:
        LOG.warning("pactl %s: %s", argumente[:1], type(fehler).__name__)
        return None
    if lauf.returncode != 0:
        return None
    return lauf.stdout.decode("utf-8", errors="replace")


# ------------------------------------------------ reine Auswertung

def namen_aus_kurzliste(kurzliste):
    """Namen (Spalte 2) aus 'pactl list short sources' oder '... sinks'."""
    namen = []
    for zeile in (kurzliste or "").splitlines():
        teile = zeile.split()
        if len(teile) >= 2:
            namen.append(teile[1])
    return namen


def standard_aus_info(info):
    """(Standardquelle, Standardsenke) aus 'pactl info'. Monitor-Quellen
    und eigene hg_echo_-Geraete zaehlen nicht als Quelle. None, wenn
    nicht zu finden."""
    def wert(*schluessel):
        for zeile in (info or "").splitlines():
            zeile = zeile.strip()
            for s in schluessel:
                if zeile.startswith(s + ":"):
                    rest = zeile.split(":", 1)[1].strip()
                    if rest and rest != "n/a":
                        return rest
        return None
    quelle = wert("Default Source")
    if quelle and quelle.endswith(".monitor"):
        quelle = None
    return quelle, wert("Default Sink")


def ist_eigenes_geraet(name):
    return bool(name) and name.startswith(PRAEFIX)


def lade_befehl(quelle, senke):
    """Dieselben Parameter wie HAUSGEMACHT."""
    return ["load-module", "module-echo-cancel", "aec_method=webrtc",
            "source_name=" + QUELLE, "sink_name=" + SENKE,
            "source_master=" + quelle, "sink_master=" + senke]


# ------------------------------------------------ Ablauf

def _vorhanden():
    """True, wenn Echo-Quelle und -Senke schon existieren."""
    quellen = pactl(["list", "short", "sources"])
    senken = pactl(["list", "short", "sinks"])
    if quellen is None or senken is None:
        return None
    return (QUELLE in namen_aus_kurzliste(quellen)
            and SENKE in namen_aus_kurzliste(senken))


def _standard_zuruecksetzen(vorher):
    jetzt = standard_aus_info(pactl(["info"]) or "")
    if (jetzt[0] and ist_eigenes_geraet(jetzt[0]) and vorher[0]
            and not ist_eigenes_geraet(vorher[0])):
        pactl(["set-default-source", vorher[0]])
    if (jetzt[1] and ist_eigenes_geraet(jetzt[1]) and vorher[1]
            and not ist_eigenes_geraet(vorher[1])):
        pactl(["set-default-sink", vorher[1]])


def _aus(grund, stufe="warning"):
    with _sperre:
        _zustand.update(aktiv=False, grund=grund)
    _melden("Echounterdrueckung nicht aktiv: %s. Es gelten die "
            "bisherigen Geraete." % grund, stufe)
    return False


def starten(quelle_master=None):
    """Prueft beim Start, ob die Echo-Cancel-Geraete existieren; wenn
    nicht, laedt es das Modul. Gibt True zurueck, wenn danach Quelle und
    Senke benutzt werden koennen. Wirft nie.

    quelle_master: Quelle, von der der Canceller liest (sonst der
    Systemstandard). Wirkt nur beim Laden; eine bestehende Instanz wird
    unveraendert benutzt."""
    try:
        if not sys.platform.startswith("linux"):
            with _sperre:
                _zustand.update(aktiv=False, grund="nicht Linux")
            return False
        if not schalter_an():
            with _sperre:
                _zustand.update(aktiv=False, grund="Schalter aus")
            _melden("Echounterdrueckung ist ausgeschaltet.")
            return False
        if not einsatz_moeglich():
            return _aus("pactl fehlt")
        da = _vorhanden()
        if da is None:
            return _aus("pactl nicht lesbar")
        if da:
            with _sperre:
                _zustand.update(aktiv=True, eigenes_modul=None,
                                grund="bestehende Instanz")
            _melden("Echounterdrueckung: bestehende Instanz wird "
                    "mitbenutzt.")
            return True
        vorher = standard_aus_info(pactl(["info"]) or "")
        quelle = quelle_master or vorher[0]
        senke = vorher[1]
        if not quelle or not senke:
            return _aus("keine Standardquelle oder -senke gefunden")
        if ist_eigenes_geraet(quelle) or ist_eigenes_geraet(senke):
            return _aus("Standardgeraet ist schon ein hg_echo_-Geraet")
        antwort = pactl(lade_befehl(quelle, senke))
        kennung = (antwort or "").strip().splitlines()
        if not kennung or not kennung[0].strip().isdigit():
            return _aus("Modul konnte nicht geladen werden")
        _standard_zuruecksetzen(vorher)
        if _vorhanden() is not True:
            return _aus("Geraete nach dem Laden nicht zu finden")
        with _sperre:
            _zustand.update(aktiv=True, eigenes_modul=int(kennung[0]),
                            grund="geladen")
        _melden("Echounterdrueckung geladen (Modul %s), bleibt bis zur "
                "Abmeldung bestehen." % kennung[0].strip())
        return True
    except Exception as fehler:
        return _aus("Ausnahme %s" % type(fehler).__name__, "error")


def aktiv():
    with _sperre:
        return bool(_zustand["aktiv"])


def grund():
    with _sperre:
        return str(_zustand["grund"])


def fuer_wiedergabe(umgebung):
    """Setzt in der Umgebung eines Wiedergabeprozesses die Echo-Senke,
    nur wenn die Echounterdrueckung aktiv ist. PULSE_SINK gilt fuer
    paplay, mpv, ffplay und espeak-ng, PIPEWIRE_NODE fuer ALSA ueber
    PipeWire. Gibt die Umgebung zurueck."""
    if aktiv():
        umgebung["PULSE_SINK"] = SENKE
        umgebung["PIPEWIRE_NODE"] = SENKE
    return umgebung


def wiedergabe_umgebung():
    """Eine Kopie der Prozessumgebung, mit Echo-Senke falls aktiv."""
    return fuer_wiedergabe(dict(os.environ))
