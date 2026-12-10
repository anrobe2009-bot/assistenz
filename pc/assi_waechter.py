"""Assistenz - Waechter fuer den Hauptthread (die Qt-Ereignisschleife).

WOZU

Haengt die Ereignisschleife, reagieren Knoepfe, Regler und Seitenleiste
nicht mehr. Wer blind ist, merkt nur: nichts geht. Dieser Waechter
schreibt eine Zeile ins Log, sobald die Schleife laenger als 500 ms
nicht reagiert hat: wie lange, und die Funktionsnamen des Stapels des
Hauptthreads (Datei:Zeile Funktion, ohne Inhalte, ohne Ansagetexte, ohne
Variablenwerte).

WIE

Ein QTimer im Hauptthread setzt alle 100 ms einen Zeitstempel. Ein
Hintergrundfaden (Daemon) prueft alle 100 ms, ob der Stempel aelter als
die Schwelle ist; dann liest er den Stapel des Hauptthreads
(sys._current_frames) und merkt ihn. Tickt die Schleife wieder, kommt
die Logzeile mit der Gesamtdauer: den Stapel zu Beginn des Haengers und
den zuletzt gesehenen (steht er woanders, war der Haenger zusammengesetzt).

Kostet fast nichts (zehn Aufrufe pro Sekunde). Abschaltbar in den
Einstellungen (ereignis_waechter, Vorgabe an).
"""

import logging
import os
import sys
import threading
import time

_log = logging.getLogger("assistenz.waechter")

SCHWELLE_SEK = 0.5
TAKT_SEK = 0.1
STAPEL_TIEFE = 12


def stapel_namen(frame, tiefe=STAPEL_TIEFE):
    """Der Stapel als Liste "datei:zeile funktion", innerste Stelle
    zuerst. Nur Namen und Zeilen, keine Werte."""
    namen = []
    while frame is not None and len(namen) < tiefe:
        code = frame.f_code
        namen.append("%s:%d %s" % (os.path.basename(code.co_filename),
                                   frame.f_lineno, code.co_name))
        frame = frame.f_back
    return namen


def _standard_log(text, art="warning"):
    try:
        from assi_ohr import log
        log(text, art)
        return
    except Exception:
        pass
    _log.warning(text)


class Waechter:
    """melden(text) und uhr() sind austauschbar (Tests)."""

    def __init__(self, schwelle=SCHWELLE_SEK, takt=TAKT_SEK, melden=None,
                 uhr=None, haupt_id=None):
        self.schwelle = float(schwelle)
        self.takt = float(takt)
        self._melden = melden or _standard_log
        self._uhr = uhr or time.monotonic
        self._haupt_id = haupt_id or threading.main_thread().ident
        self._tick = self._uhr()
        self._an = False
        self._gen = 0
        self._faden = None
        self._timer = None
        self.haenger = 0           # Zahl der gemeldeten Haenger

    # --- Hauptthread

    def tick(self):
        """Wird vom Hauptthread gerufen (QTimer)."""
        self._tick = self._uhr()

    def an_qt_haengen(self):
        """Der Zeitgeber im Hauptthread. Nur aus dem Hauptthread rufen."""
        from PySide6.QtCore import QTimer
        if self._timer is None:
            self._timer = QTimer()
            self._timer.setInterval(int(self.takt * 1000))
            self._timer.timeout.connect(self.tick)
        self._timer.start()

    # --- Start und Ende

    def starten(self, mit_qt=True):
        if self._an:
            return
        self._an = True
        self._gen += 1
        self._tick = self._uhr()
        if mit_qt:
            self.an_qt_haengen()
        self._faden = threading.Thread(target=self._wachen,
                                       args=(self._gen,), daemon=True,
                                       name="Waechter")
        self._faden.start()

    def stoppen(self):
        self._an = False
        self._gen += 1
        if self._timer is not None:
            self._timer.stop()

    def laeuft(self):
        return self._an

    # --- Hintergrundfaden

    def _stapel_haupt(self):
        frame = sys._current_frames().get(self._haupt_id)
        return stapel_namen(frame) if frame is not None else []

    def _wachen(self, gen):
        beginn = None            # Zeitpunkt des letzten Ticks vor dem Haenger
        erster = []
        letzter = []
        while self._an and gen == self._gen:
            time.sleep(self.takt)
            jetzt = self._uhr()
            stand = jetzt - self._tick
            if stand > self.schwelle:
                letzter = self._stapel_haupt()
                if beginn is None:
                    beginn = self._tick
                    erster = letzter
            elif beginn is not None:
                dauer = self._tick - beginn
                self._bericht(dauer, erster, letzter)
                beginn = None
                erster = letzter = []
        # Beim Beenden mitten im Haenger: nichts melden.

    def _bericht(self, dauer, erster, letzter):
        self.haenger += 1
        text = ("Hauptthread stand %d ms. Stapel am Anfang: %s"
                % (int(dauer * 1000), " < ".join(erster) or "unbekannt"))
        if letzter and letzter != erster:
            text += " | zuletzt: %s" % " < ".join(letzter)
        try:
            self._melden(text)
        except Exception as fehler:
            _log.error("Waechter-Meldung: %s", type(fehler).__name__)


WAECHTER = Waechter()


def anwenden(an):
    """Schaltet den globalen Waechter ein oder aus (Hauptthread)."""
    if an:
        WAECHTER.starten()
    else:
        WAECHTER.stoppen()
