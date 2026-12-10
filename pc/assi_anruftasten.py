"""Assistenz - Enter legt auf, solange ein Anruf laeuft.

WARUM

Wer gewaehlt hat und wieder auflegen will, soll nicht nach einer Maus
greifen muessen: Escape und Enter legen auf. Escape steht als Kuerzel
in assi.py (_abbrechen). Enter kommt hier dazu: ein Filter auf der
Anwendung, der die Eingabetaste nur dann abfaengt, wenn

  - ein Anruf laeuft (es wird gewaehlt oder gesprochen) und
  - das Hauptfenster das aktive Fenster ist.

Klingelt es nur, gehoert Enter dem Annehmen-Knopf (er hat den Fokus).
Ohne Anruf bleibt Enter unberuehrt - Textfelder und Listen funktionieren
wie immer.

Fehler stehen im Log (Modul logging); der Filter laesst die Taste im
Zweifel durch.
"""

import logging

from PySide6.QtCore import QEvent, QObject, Qt

_log = logging.getLogger("assistenz.anruftasten")


class AnrufTasten(QObject):

    def __init__(self, anruf_laeuft, fenster_aktiv, auflegen, parent=None):
        super().__init__(parent)
        self._anruf_laeuft = anruf_laeuft
        self._fenster_aktiv = fenster_aktiv
        self._auflegen = auflegen

    def eventFilter(self, objekt, ereignis):
        try:
            if ereignis.type() == QEvent.KeyPress and \
                    ereignis.key() in (Qt.Key_Return, Qt.Key_Enter) \
                    and not ereignis.isAutoRepeat() \
                    and self._anruf_laeuft() and self._fenster_aktiv():
                _log.info("Anruf per Eingabetaste beendet")
                self._auflegen()
                return True
        except Exception as fehler:
            _log.warning("Anruftasten: %s", type(fehler).__name__)
        return False
