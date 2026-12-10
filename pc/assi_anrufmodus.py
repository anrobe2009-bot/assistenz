"""Assistenz - der Anrufmodus des Hauptfensters.

WARUM

Das Hauptfenster stapelt viele Dinge untereinander (Kopfzeile, das
Dashboard mit mindestens 270 Pixeln Hoehe, die Telefonkacheln, den
Zustand, drei Knoepfe). Ist das Fenster zu klein, schrumpft Qt die
Eintraege unter ihre Mindesthoehe, und sie ueberlappen sich: Das
Dashboard und die Zustandszeile lagen ueber den Telefonkacheln, die
Klicks auf "Auflegen" kamen dort nie an.

WAS

Solange ein Anruf laeuft (klingelt, waehlt, Gespraech, Rueckrufliste),
sind nur die Telefonkacheln und die Zustandszeile sichtbar; alles
andere ist ausgeblendet und wird danach genau so wiederhergestellt,
wie es war. Die Zustandszeile ist eine reine Anzeige und faengt keine
Mausklicks ab.
"""

import logging

_log = logging.getLogger("assistenz.anrufmodus")


class Anrufmodus:
    """Blendet Widgets aus und stellt sie wieder her. Idempotent: ein
    zweites an() merkt sich nichts Neues."""

    def __init__(self, widgets):
        self._widgets = [w for w in widgets if w is not None]
        self._vorher = []
        self.aktiv = False

    def an(self):
        if self.aktiv:
            return
        self.aktiv = True
        self._vorher = []
        for w in self._widgets:
            try:
                self._vorher.append((w, not w.isHidden()))
                w.hide()
            except Exception as fehler:
                _log.warning("Ausblenden: %s", type(fehler).__name__)

    def aus(self):
        """Stellt zurueck - auch wenn dabei etwas schiefgeht, werden
        die uebrigen Widgets noch erreicht."""
        if not self.aktiv:
            return
        self.aktiv = False
        vorher, self._vorher = self._vorher, []
        for w, war_sichtbar in vorher:
            try:
                if war_sichtbar:
                    w.show()
            except Exception as fehler:
                _log.warning("Wiederherstellen: %s", type(fehler).__name__)
