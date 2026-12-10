"""Assistenz - die systemweite Auflegen-Taste.

WARUM

Der grosse Auflegen-Knopf hilft nur, wenn die Assistenz gerade im
Vordergrund steht. Klingelt es waehrend der Benutzer in einem anderen
Programm arbeitet, braucht er einen Weg, der unabhaengig vom
Fenster mit dem Tastaturfokus wirkt - eine echte, systemweite
Tastenkombination, kein Kurzbefehl, der nur im eigenen Fenster
greift.

WARUM DIE ROLLEN-TASTE (SCROLL LOCK), NICHT PAUSE

Vorgeschlagen war Pause. Sie kollidiert nicht mit CWB (F1 bis
F12, Strg-Kombinationen, Escape, Eingabetaste), war aber auf
des Benutzers Rechner bereits systemweit vergeben - der Test dazu
(RegisterHotKey liefert bei Pause den Windows-Fehler 1409,
ERROR_HOTKEY_ALREADY_REGISTERED, selbst ganz ohne eigenes
Fenster) zeigt das eindeutig, welches Programm sie haelt bleibt
offen. Rollen ist auf modernen Tastaturen praktisch ungenutzt,
kollidiert ebenfalls nicht mit CWB und war im selben Test frei.

WIE ES TECHNISCH GEHT

Windows liefert dafuer RegisterHotKey: Eine Taste, angemeldet auf
ein Fenster-Handle, loest unabhaengig vom Fokus eine Nachricht
WM_HOTKEY aus. Qt reicht solche Nachrichten ueber einen nativen
Eventfilter durch, bevor es sie selbst verarbeitet.
"""

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)

MOD_NOREPEAT = 0x4000
VK_SCROLL = 0x91
WM_HOTKEY = 0x0312
HOTKEY_ID = 1


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt_x", wintypes.LONG),
        ("pt_y", wintypes.LONG),
    ]


class _AuflegenFilter(QAbstractNativeEventFilter):
    """Faengt WM_HOTKEY ab, bevor Qt selbst die Nachricht sieht."""

    def __init__(self, ruf_auf):
        super().__init__()
        self._ruf_auf = ruf_auf

    def nativeEventFilter(self, eventType, message):
        if eventType == b"windows_generic_MSG":
            try:
                msg = _MSG.from_address(int(message))
            except Exception:
                return False, 0
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                try:
                    self._ruf_auf()
                except Exception as fehler:
                    log("Auflegen-Taste: %s" % fehler, "error")
        return False, 0


_filter = None


def einrichten(fenster, ruf_auf):
    """Registriert die Rollen-Taste (Scroll Lock) systemweit.
    Scheitert die Anmeldung - etwa weil ein anderes Programm die
    Taste schon haelt - bleibt nur der Sprachbefehl und der Knopf
    uebrig, aber nichts stuerzt ab."""
    global _filter
    # PATCH-MARKE: windows-reste-17-oktober
    # Die systemweite Taste gibt es nur unter Windows (Win32). Unter Linux
    # bleiben Knopf und Escape; hoechstens eine Info, nie eine Warnung.
    if not sys.platform.startswith("win"):
        log("Auflegen-Taste nur unter Windows; hier gelten Knopf und "
            "Escape.")
        return
    try:
        hwnd = int(fenster.winId())
        ok = ctypes.windll.user32.RegisterHotKey(
            hwnd, HOTKEY_ID, MOD_NOREPEAT, VK_SCROLL)
        if not ok:
            log("Auflegen-Taste (Rollen) liess sich nicht anmelden - "
                "vermutlich von einem anderen Programm belegt.",
                "warning")
            return
        _filter = _AuflegenFilter(ruf_auf)
        QCoreApplication.instance().installNativeEventFilter(_filter)
        log("Auflegen-Taste (Rollen) ist systemweit angemeldet.")
    except Exception as fehler:
        log("Auflegen-Taste: %s" % fehler, "warning")


def abbauen(fenster):
    if not sys.platform.startswith("win"):
        return
    try:
        hwnd = int(fenster.winId())
        ctypes.windll.user32.UnregisterHotKey(hwnd, HOTKEY_ID)
    except Exception:
        pass
