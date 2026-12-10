"""Assistenz - Windows oder Linux, und wo was liegt.

Eine Stelle, die weiss, auf welchem System die Assistenz laeuft und in
welchen Ordnern ihre Dateien liegen. Kein anderes Modul soll feste
Windows-Laufwerkspfade kennen.

ORDNER
Wo schon Nutzerdaten liegen (einstellungen.json, gedaechtnis.json oder
telefonbuch.json im Projektordner), bleibt es dabei: Diese Daten gehen
nicht verloren und werden nicht verschoben. Nur eine frische
Installation ohne Daten bekommt die ueblichen Ordner des Systems:

  Linux    ~/.local/share/assistenz, ~/.config/assistenz,
           ~/.local/state/assistenz (oder XDG_*_HOME, falls gesetzt)
  Windows  %LOCALAPPDATA%\\Assistenz

Die Ordner werden erst angelegt, wenn jemand danach fragt.
"""

import logging
import os
import sys

_log = logging.getLogger("assistenz.plattform")

# Dateien, an denen man erkennt, dass im Projektordner schon
# Nutzerdaten liegen.
_DATENDATEIEN = ("einstellungen.json", "gedaechtnis.json",
                 "telefonbuch.json")


def laeuft_unter_windows():
    return sys.platform.startswith("win")


def laeuft_unter_linux():
    return sys.platform.startswith("linux")


def projektordner():
    """Der Ordner, in dem die Programmdateien liegen."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _hat_daten(ordner):
    return any(os.path.isfile(os.path.join(ordner, name))
               for name in _DATENDATEIEN)


def _heim():
    return os.path.expanduser("~")


def _xdg(variable, unterordner):
    basis = os.environ.get(variable, "").strip()
    if not basis or not os.path.isabs(basis):
        basis = os.path.join(_heim(), unterordner)
    return os.path.join(basis, "assistenz")


def _windows_ordner():
    basis = os.environ.get("LOCALAPPDATA", "").strip()
    if not basis:
        basis = os.path.join(_heim(), "AppData", "Local")
    return os.path.join(basis, "Assistenz")


def _ordner(art):
    """art: 'daten', 'konfig' oder 'log'."""
    projekt = projektordner()
    if _hat_daten(projekt):
        return projekt
    if laeuft_unter_windows():
        ordner = _windows_ordner()
    elif art == "daten":
        ordner = _xdg("XDG_DATA_HOME", os.path.join(".local", "share"))
    elif art == "konfig":
        ordner = _xdg("XDG_CONFIG_HOME", ".config")
    else:
        ordner = _xdg("XDG_STATE_HOME", os.path.join(".local", "state"))
    try:
        os.makedirs(ordner, exist_ok=True)
    except OSError as fehler:
        _log.error("Ordner %s laesst sich nicht anlegen: %s",
                   ordner, fehler)
    return ordner


def datenordner():
    return _ordner("daten")


def konfigordner():
    return _ordner("konfig")


def logordner():
    return _ordner("log")


def zustandsordner():
    """Dauerhafter Benutzerzustand ausserhalb des Programmordners."""
    if laeuft_unter_windows():
        return _windows_ordner()
    return _xdg("XDG_STATE_HOME", os.path.join(".local", "state"))


def cwb_ordner():
    """Der Ordner des Werkzeugs CWB, in dem die Projektliste steht.
    Unter Linux liegt er im Benutzerverzeichnis. Unter Windows lag er
    bisher auf dem Schreibtisch unter start; gibt es ihn dort noch,
    gilt weiter dieser."""
    heim = _heim()
    if laeuft_unter_windows():
        alt = os.path.join(heim, "Desktop", "start", "CWB")
        if os.path.isdir(alt):
            return alt
    return os.path.join(heim, "CWB")


def python_fuer_dienste():
    """Das Python, mit dem Hilfsprozesse wie der SIP-Dienst starten.
    Unter Windows lief der Telefondienst bisher mit einem eigenen
    Python 3.12; gibt es das noch, bleibt es dabei. Sonst dasselbe
    Python wie die Assistenz selbst, also das der virtuellen Umgebung."""
    if laeuft_unter_windows():
        alt = os.path.join(os.environ.get("LOCALAPPDATA", ""),
                           "Programs", "Python", "Python312",
                           "python.exe")
        if os.path.exists(alt):
            return alt
    return sys.executable
