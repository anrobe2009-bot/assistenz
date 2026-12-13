"""Gemeinsame Hilfe fuer Tests: Einstellungen ohne des Benutzers echte Datei.

Tests duerfen nie von der echten einstellungen.json abhaengen (dort
steht des Benutzers Weckwort und seine Schwelle). Wer das Weckwort "Alexa"
und die Vorgaben erwartet, ruft isoliere(self) im setUp auf.
"""
import json
import os
import tempfile
from unittest import mock

import assi_einstellungen as E


def isoliere(test, inhalt=None):
    """Zeigt assi_einstellungen fuer die Dauer des Tests auf eine
    eigene Datei (ohne inhalt: gar keine, es gelten die Vorgaben)."""
    ordner = tempfile.TemporaryDirectory()
    test.addCleanup(ordner.cleanup)
    pfad = os.path.join(ordner.name, "einstellungen.json")
    if inhalt is not None:
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(inhalt, f)
    patcher = mock.patch.object(E, "EINSTELLUNGEN_DATEI", pfad)
    patcher.start()
    test.addCleanup(patcher.stop)
    return pfad


def treffersperre_zuruecksetzen(test):
    """Der Zeitpunkt des letzten Weckwort-Treffers gilt modulweit
    (assi_oww._treffer_global). Tests mit eigenen Zeitreihen setzen ihn
    zurueck, sonst haengt ihr Ergebnis von den Tests davor ab."""
    import assi_oww as O
    alt = O._treffer_global[0]
    O._treffer_global[0] = float("-inf")
    test.addCleanup(O._treffer_global.__setitem__, 0, alt)


def logger_aktiv(test):
    """Andere Testmodule schalten den Logger "assistenz" beim Import ab.
    Wer das Protokoll pruefen will (assertLogs, eigener Handler), muss
    ihn fuer die Dauer des Tests einschalten, sonst prueft er nichts."""
    import logging
    patcher = mock.patch.object(logging.getLogger("assistenz"),
                                "disabled", False)
    patcher.start()
    test.addCleanup(patcher.stop)
