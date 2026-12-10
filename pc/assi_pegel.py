"""Assistenz - Pegel fuer die Sprachwelle.

Zwei Quellen, beide ohne Dauerlauf im Ruhezustand:

  * Mikrofon: die Aufnahme (assi_ohr.Aufnahme) legt den Pegel jedes
    Blocks in pegel_jetzt ab. Hier wird er nur umgerechnet.
  * Ausgabe: abgespielt wird eine Sprachdatei mit einem externen
    Programm, dessen Pegel man nicht abgreifen kann. Darum wird beim
    Start der Wiedergabe die Huellkurve der Datei berechnet (kurz, in
    einem eigenen Faden) und nach der verstrichenen Zeit gelesen.

Alles hier ist reine Rechnung und mit Attrappen pruefbar.
"""

import logging
import math
import threading
import time

LOG = logging.getLogger("assi_pegel")

# Ein Block der Huellkurve in Sekunden.
SCHRITT_SEK = 0.025
# Bis der Abspielprogramm wirklich Ton gibt, vergeht etwas Zeit.
ANLAUF_SEK = 0.15
_MERKEN = 8


def mikrofon_zu_welle(rms):
    """Mikrofon-RMS (0..1, float32) auf 0..1 fuer die Welle.
    -60 dB und leiser ist 0, -20 dB und lauter ist 1."""
    try:
        rms = float(rms)
    except (TypeError, ValueError):
        return 0.0
    if rms <= 1e-6:
        return 0.0
    db = 20.0 * math.log10(rms)
    return max(0.0, min(1.0, (db + 60.0) / 40.0))


def huellkurve_aus_samples(samples, rate, schritt=SCHRITT_SEK):
    """RMS je Schritt, danach auf 0..1 normiert (95. Perzentil = 1).
    samples: Folge von Zahlen -1..1. Leere Eingabe: leere Liste."""
    n = max(1, int(rate * schritt))
    werte = []
    for i in range(0, len(samples), n):
        block = samples[i:i + n]
        if not len(block):
            break
        summe = 0.0
        for s in block:
            summe += float(s) * float(s)
        werte.append(math.sqrt(summe / len(block)))
    if not werte:
        return []
    ordnung = sorted(werte)
    ref = ordnung[min(len(ordnung) - 1, int(len(ordnung) * 0.95))]
    if ref <= 1e-6:
        return [0.0 for _ in werte]
    return [min(1.0, (w / ref) ** 0.8) for w in werte]


def huellkurve_aus_datei(pfad):
    """Die Huellkurve einer Sprachdatei (mp3, wav ...) mit PyAV.
    Scheitert das Lesen, kommt eine leere Liste und ein Logeintrag."""
    try:
        import av
        import numpy as np
        behaelter = av.open(pfad)
        try:
            strom = behaelter.streams.audio[0]
            mischer = av.AudioResampler(format="s16", layout="mono",
                                        rate=16000)
            teile = []
            for paket in behaelter.decode(strom):
                for rahmen in mischer.resample(paket):
                    teile.append(rahmen.to_ndarray().reshape(-1))
        finally:
            behaelter.close()
        if not teile:
            return []
        daten = np.concatenate(teile).astype("float32") / 32768.0
        n = int(16000 * SCHRITT_SEK)
        zahl = len(daten) // n
        if zahl <= 0:
            return []
        bloecke = daten[:zahl * n].reshape(zahl, n)
        rms = np.sqrt((bloecke ** 2).mean(axis=1))
        ref = float(np.percentile(rms, 95))
        if ref <= 1e-6:
            return [0.0] * zahl
        return [float(min(1.0, (w / ref) ** 0.8)) for w in rms]
    except Exception as fehler:
        LOG.error("Huellkurve nicht lesbar: %s", type(fehler).__name__)
        return []


class Ausgabepegel:
    """Die Huellkurve der gerade abgespielten Datei, nach Zeit gelesen.
    beginn() startet, ende() beendet; jetzt() liefert 0..1 oder None,
    wenn nichts bekannt ist (dann malt die Welle ein Ersatzbild)."""

    def __init__(self, uhr=time.monotonic, lader=huellkurve_aus_datei):
        self._uhr = uhr
        self._lader = lader
        self._sperre = threading.Lock()
        self._kurve = None
        self._start = None
        self._pfad = None
        self._cache = {}

    def beginn(self, pfad):
        """Wiedergabe von pfad beginnt jetzt. Kehrt sofort zurueck."""
        with self._sperre:
            self._pfad = pfad
            self._start = self._uhr() + ANLAUF_SEK
            self._kurve = self._cache.get(pfad)
            fehlt = self._kurve is None
        if fehlt:
            threading.Thread(target=self._laden, args=(pfad,),
                             daemon=True).start()

    def _laden(self, pfad):
        kurve = self._lader(pfad)
        with self._sperre:
            if len(self._cache) >= _MERKEN:
                self._cache.pop(next(iter(self._cache)))
            self._cache[pfad] = kurve
            if self._pfad == pfad:
                self._kurve = kurve

    def ende(self):
        with self._sperre:
            self._kurve = None
            self._start = None
            self._pfad = None

    def jetzt(self):
        with self._sperre:
            kurve, start = self._kurve, self._start
        if not kurve or start is None:
            return None
        stelle = int((self._uhr() - start) / SCHRITT_SEK)
        if stelle < 0 or stelle >= len(kurve):
            return 0.0
        return kurve[stelle]


AUSGABE = Ausgabepegel()
