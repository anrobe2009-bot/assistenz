"""Dauerhafter Pausenzustand der PC-Assistenz."""

import json
import math
import os
from pathlib import Path
import time

from assi_plattform import zustandsordner


class Pausenspeicher:
    def __init__(self):
        self.datei = Path(zustandsordner()) / "pause.json"

    def laden(self):
        try:
            ende = json.loads(self.datei.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        if ende == "offen":
            return math.inf
        if ende is None:
            return None
        if type(ende) not in (int, float) or not math.isfinite(ende):
            raise ValueError("Ungültiges Pause-Ende")
        return ende if ende > time.time() else None

    def speichern(self, ende):
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        zwischen = self.datei.with_suffix(".tmp")
        with zwischen.open("w", encoding="utf-8") as datei:
            json.dump("offen" if ende == math.inf else ende, datei)
            datei.flush()
            os.fsync(datei.fileno())
        os.replace(zwischen, self.datei)
        if os.name == "posix":
            ordner = os.open(self.datei.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(ordner)
            finally:
                os.close(ordner)
