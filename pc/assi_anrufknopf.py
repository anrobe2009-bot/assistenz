"""Steuert das Anruffenster und den Stopp-Knopf für Alarme."""

import json
import logging
from time import monotonic

from PySide6.QtCore import QObject, Signal

import assi_knopffenster as K
from assi_anruffenster import AnrufFenster

ZUSTAND = {"waehlt": "Wird gewählt", "ruft": "Es klingelt",
           "gespraech": "Gespräch läuft", "eingehend": "Es klingelt"}
AKTIONEN = ("auflegen", "annehmen", "ablehnen", "stopp", "abbrechen")


def log(text, art="info"):
    logging.getLogger("assistenz.anrufknopf").log(
        logging.WARNING if art == "warning" else logging.INFO, text)


class AnrufKnopf(QObject):
    geklickt = Signal(str)

    def __init__(self, prozess=None, wayland=False, bildschirm=None,
                 fenster_fabrik=None):
        super().__init__()
        self._prozess = prozess if wayland else None
        self._bildschirm = bildschirm
        self._fenster_fabrik = fenster_fabrik or AnrufFenster
        self._fenster = None
        self._alarmfenster = None
        self.lage = ""
        self.name = ""
        self.alarm = ""
        self.notruf = False
        self._beginn = None
        self._gezeigt = None
        self.verfuegbar = True
        if self._prozess is not None:
            self._prozess.zeile.connect(self._zeile)

    def setze_lage(self, lage, name=None):
        self.lage = lage if lage in ZUSTAND else ""
        if self.lage == "gespraech":
            if self._beginn is None:
                self._beginn = monotonic()
        else:
            self._beginn = None
        if not self.lage:
            self.name = ""
        elif name is not None:
            self.name = " ".join(str(name).split())[:60]
        self._auswerten()

    def setze_notruf(self, aktiv):
        self.notruf = bool(aktiv)
        self._auswerten()

    def setze_alarm(self, text):
        self.alarm = K.text_sicher(text)
        self._auswerten()

    def _inhalt(self):
        if self.lage or self.notruf:
            return {"art": "eingehend" if self.lage == "eingehend" else "auflegen",
                    "zustand": ZUSTAND.get(self.lage, "Nächster Anruf wird vorbereitet"),
                    "name": self.name, "notruf": self.notruf,
                    "beginn": self._beginn}
        if self.alarm:
            return {"art": "stopp", "zustand": self.alarm, "name": ""}
        return None

    def _auswerten(self):
        inhalt = self._inhalt()
        if inhalt == self._gezeigt:
            return
        try:
            self._anzeigen(inhalt)
            self._gezeigt = inhalt
            self.verfuegbar = True
        except Exception as fehler:
            self.verfuegbar = False
            log("Anruffenster: %s" % type(fehler).__name__, "warning")

    def _anzeigen(self, inhalt):
        if self._prozess is not None:
            befehl = "knopf " + (json.dumps(inhalt, ensure_ascii=False)
                                 if inhalt else "aus")
            if self._prozess.senden(befehl, starten=inhalt is not None):
                return
            self._prozess = None

        if self._fenster is not None and self._fenster.isVisible():
            if not inhalt or inhalt["art"] == "stopp":
                self._fenster.hide()
        if self._alarmfenster is not None:
            self._alarmfenster.hide()
        if not inhalt:
            return

        schirm = self._bildschirm() if self._bildschirm else None
        if inhalt["art"] == "stopp":
            if self._alarmfenster is None:
                self._alarmfenster = K.KnopfFenster()
                self._alarmfenster.geklickt.connect(self._geklickt)
            self._alarmfenster.setze("stopp", inhalt["zustand"], "", schirm)
            self._alarmfenster.show()
        else:
            if self._fenster is None:
                self._fenster = self._fenster_fabrik()
                self._fenster.geklickt.connect(self._geklickt)
            self._fenster.anzeigen(inhalt, schirm)

    def _zeile(self, text):
        if text.startswith("geklickt:"):
            self._geklickt(text.split(":", 1)[1].strip())

    def _geklickt(self, aktion):
        if aktion in AKTIONEN:
            self.geklickt.emit(aktion)

    def beenden(self):
        self.lage = self.alarm = ""
        self.notruf = False
        self._auswerten()
