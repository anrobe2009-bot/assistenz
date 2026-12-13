"""Eigenständiger Few-Shot-Prototyp mit den openWakeWord-ONNX-Grundmodellen.

Audio ist ein eindimensionales NumPy-Array bei 16 kHz, als int16-PCM
oder Float im Bereich [-1, 1]. Für den laufenden Betrieb bekommt
Modell.erkennen alle 80 ms die letzten zwei Sekunden Audio.

JSON-Version 1 beschreibt die Vorverarbeitung und enthält die fertig
skalierten Gewichte. Der Wert ist sigmoid(bias + dot(gewichte, features)),
wobei features die 16 Embeddings in zeitlicher Reihenfolge enthält,
jeweils mit 96 Komponenten in der Reihenfolge des ONNX-Ausgangs.
"""
import json
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

import numpy as np


RATE = 16000
SCHRITT = 1280
FENSTER = 32000
EMBEDDINGS = 16
MERKMALE = EMBEDDINGS * 96
MIN_NEGATIV_SEK = 10
SPERRE_SEK = 2.0
VORGABE_SCHWELLE = 0.8
PIPELINE = {
    "rate": RATE,
    "audio_fenster_samples": FENSTER,
    "audio_schritt_samples": SCHRITT,
    "mel_modell": "melspectrogram.onnx",
    "mel_skala": 0.1,
    "mel_offset": 2.0,
    "embedding_modell": "embedding_model.onnx",
    "mel_fenster_frames": 76,
    "mel_schritt_frames": 8,
    "embedding_anzahl": EMBEDDINGS,
    "embedding_dimension": 96,
}


@lru_cache(maxsize=1)
def _sitzungen():
    import onnxruntime as ort

    import assi_modelle as MODELLE

    # Erst der geprüfte Paketordner, dann der Cache von openWakeWord.
    paketordner = MODELLE.weckwort_paket()
    if paketordner is not None:
        ordner = Path(paketordner)
    else:
        paket = find_spec("openwakeword")
        if paket is None:
            raise RuntimeError("Das installierte openWakeWord-Paket wurde nicht gefunden.")
        ordner = Path(paket.origin).parent / "resources" / "models"
    optionen = ort.SessionOptions()
    optionen.intra_op_num_threads = 1
    optionen.inter_op_num_threads = 1
    sitzungen = []
    for name in (PIPELINE["mel_modell"], PIPELINE["embedding_modell"]):
        pfad = ordner / name
        if not pfad.is_file():
            raise FileNotFoundError(f"Lokales ONNX-Modell fehlt: {pfad}")
        sitzungen.append(ort.InferenceSession(
            str(pfad), sess_options=optionen, providers=["CPUExecutionProvider"]
        ))
    return tuple(sitzungen)


def _pcm(audio):
    werte = np.asarray(audio)
    if werte.ndim != 1 or not werte.size:
        raise ValueError("Eine nicht leere Mono-Aufnahme mit 16 kHz wird benötigt.")
    if werte.dtype == np.int16:
        return werte
    if (werte.dtype.kind != "f" or not np.isfinite(werte).all()
            or np.max(np.abs(werte)) > 1):
        raise ValueError("Audio muss int16-PCM oder Float zwischen -1 und 1 sein.")
    return np.clip(np.rint(werte.astype(np.float64) * 32768.0), -32768, 32767).astype(np.int16)


def _mittig(ton, versatz=0):
    links = (FENSTER - len(ton)) // 2 + versatz
    return np.pad(ton, (links, FENSTER - len(ton) - links))


def _merkmale(ton, anzahl):
    """Berechnet überlappende Fenster gemeinsam, mit identischem Mel-Raster."""
    melmodell, embeddingmodell = _sitzungen()
    mel = melmodell.run(None, {"input": ton[None, :].astype(np.float32)})[0][0, 0]
    mel = mel * PIPELINE["mel_skala"] + PIPELINE["mel_offset"]
    # Je Fenster beginnen die 16 Ausschnitte bei Frame 0, 8, ..., 120.
    mel_fenster = np.stack([
        mel[start * 8:start * 8 + 76] for start in range(anzahl + EMBEDDINGS - 1)
    ])
    embeddings = embeddingmodell.run(None, {"input_1": mel_fenster[..., None]})[0]
    return np.stack([
        embeddings[i:i + EMBEDDINGS].reshape(MERKMALE) for i in range(anzahl)
    ])


def _fensterreihen(ton):
    """Liefert höchstens 64 Fenster pro ONNX-Aufruf, auch bei langen Aufnahmen."""
    anzahl = (len(ton) - FENSTER) // SCHRITT + 1
    for start in range(0, anzahl, 64):
        block = min(64, anzahl - start)
        ende = (start + block - 1) * SCHRITT + FENSTER
        yield _merkmale(ton[start * SCHRITT:ende], block)


def _sigmoid(wert):
    return 0.5 + 0.5 * np.tanh(0.5 * wert)


@dataclass(frozen=True)
class Modell:
    wort: str
    gewichte: tuple[float, ...]
    bias: float
    schwelle: float = VORGABE_SCHWELLE

    def _werte(self, merkmale):
        return _sigmoid(merkmale @ np.asarray(self.gewichte) + self.bias)

    def erkennen(self, audio_fenster):
        """Gibt einen Wert von 0 bis 1 zurück, unabhängig von der Schwelle.

        Kürzere Einzelaufnahmen werden mittig mit Stille aufgefüllt.
        Bei längerem Audio zählt das jüngste Zwei-Sekunden-Fenster.
        """
        ton = _pcm(audio_fenster)
        ton = _mittig(ton) if len(ton) < FENSTER else ton[-FENSTER:]
        return float(self._werte(_merkmale(ton, 1))[0])

    def treffer(self, wert):
        return wert >= self.schwelle

    def zu_json(self):
        return json.dumps({
            "version": 1, "pipeline": PIPELINE, "wort": self.wort,
            "gewichte": self.gewichte, "bias": self.bias, "schwelle": self.schwelle,
        }, ensure_ascii=False, allow_nan=False)

    def speichern(self, pfad):
        """Schreibt das Modell als UTF-8-JSON und ersetzt eine Vorgängerversion atomar."""
        pfad = Path(pfad)
        inhalt = self.zu_json()
        datei = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=pfad.parent, delete=False
        )
        ersetzt = Path(datei.name)
        try:
            with datei:
                datei.write(inhalt)
            ersetzt.replace(pfad)
        finally:
            ersetzt.unlink(missing_ok=True)

    @classmethod
    def laden(cls, pfad):
        return cls.aus_json(Path(pfad).read_text(encoding="utf-8"))

    @classmethod
    def aus_json(cls, inhalt):
        """Lädt den portablen JSON-Text und prüft Version, Dimensionen und Werte."""
        try:
            daten = json.loads(inhalt)
            if daten["version"] != 1 or daten["pipeline"] != PIPELINE:
                raise ValueError("Unbekannte Modellversion oder Audio-Pipeline.")
            gewichte = np.asarray(daten["gewichte"], dtype=float)
            bias, schwelle = float(daten["bias"]), float(daten["schwelle"])
            wort = _weckwort(daten["wort"])
            if (gewichte.shape != (MERKMALE,) or not np.isfinite(gewichte).all()
                    or not np.isfinite(bias) or not 0 <= schwelle <= 1):
                raise ValueError("Ungültige Gewichte, Bias oder Schwelle.")
        except (KeyError, TypeError, ValueError, OverflowError) as fehler:
            raise ValueError(f"Weckwort-Modell ungültig: {fehler}") from fehler
        return cls(wort, tuple(gewichte.tolist()), bias, schwelle)


def _woerter(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.findall(r"[^\W_]+", text)


def _weckwort(wort):
    if not isinstance(wort, str) or not _woerter(wort):
        raise ValueError("Bitte ein Weckwort eingeben.")
    return wort.strip()


def _positive_varianten(ton, zufall):
    yield _mittig(ton)
    for tempo, lautstaerke, rauschen in ((0.94, 0.8, 0.012), (1.06, 1.15, 0.02),
                                        (1.12, 0.65, 0.035), (1.0, 1.25, 0.008)):
        laenge = min(FENSTER, round(len(ton) / tempo))
        neu = np.interp(np.linspace(0, len(ton) - 1, laenge), np.arange(len(ton)), ton)
        pegel = np.sqrt(np.mean(neu ** 2))
        neu = neu * lautstaerke + zufall.normal(0, pegel * rauschen, laenge)
        spielraum = min((FENSTER - laenge) // 2, SCHRITT)
        versatz = int(zufall.integers(-spielraum, spielraum + 1))
        yield _mittig(np.clip(np.rint(neu), -32768, 32767).astype(np.int16), versatz)


def _logistische_regression(positive, negative):
    """L2-regularisierte logistische Regression mit gleichem Klassengewicht."""
    x = np.concatenate((positive, negative)).astype(np.float64)
    ziel = np.r_[np.ones(len(positive)), np.zeros(len(negative))]
    anteil = np.r_[np.full(len(positive), 0.5 / len(positive)),
                   np.full(len(negative), 0.5 / len(negative))]
    mittel = anteil @ x
    x -= mittel
    skala = np.maximum(np.sqrt(anteil @ (x ** 2)), 0.1)
    x /= skala

    l2 = 0.1
    # Obergrenze für die Krümmung der logistischen Verlustfunktion.
    schritt = 1 / (0.25 * (anteil @ np.einsum("ij,ij->i", x, x) + 1) + l2)
    gewichte = np.zeros(MERKMALE)
    bias = 0.0
    for _ in range(800):
        fehler = (_sigmoid(x @ gewichte + bias) - ziel) * anteil
        gewichte -= schritt * (fehler @ x + l2 * gewichte)
        bias -= schritt * float(fehler.sum())
    gewichte /= skala
    return gewichte, bias - float(mittel @ gewichte)


def trainieren(positive, negative, wort):
    """Trainiert aus mindestens zwei getrennten Rufen und Hintergrundaudio.

    Weckwort-Clips dauern 1–2 Sekunden. Die Hintergrundaufnahme soll etwa
    20 Sekunden dauern (mindestens 10), mit Sprache und Raumgeräuschen
    ohne Weckwort. Varianten der Weckwort-Clips bleiben positive Beispiele.
    Bei Eingabefehlern gibt es eine ValueError und kein neues Modell.
    """
    wort = _weckwort(wort)
    positive = list(positive)
    if len(positive) < 2:
        raise ValueError("Bitte 2 bis 4 getrennte Aufnahmen des Weckworts einsprechen. "
                         "Beim Nachtrainieren sind weitere Rufe möglich.")
    positive = [_pcm(ton) for ton in positive]
    if any(not RATE <= len(ton) <= FENSTER for ton in positive):
        raise ValueError("Jede Weckwort-Aufnahme muss 1 bis 2 Sekunden lang sein.")
    if any(not np.any(ton) for ton in positive):
        raise ValueError("Eine Weckwort-Aufnahme enthält nur Stille.")
    negative = _pcm(negative)
    if len(negative) < MIN_NEGATIV_SEK * RATE or not np.any(negative):
        raise ValueError("Bitte etwa 20 Sekunden Hintergrund mit Sprache und Geräuschen aufnehmen (mindestens 10 Sekunden).")

    zufall = np.random.default_rng(42)
    pos = np.concatenate([
        _merkmale(variante, 1)
        for ton in positive for variante in _positive_varianten(ton, zufall)
    ])
    neg = np.concatenate(list(_fensterreihen(negative)))
    gewichte, bias = _logistische_regression(pos, neg)
    return Modell(wort, tuple(gewichte.tolist()), bias)


def testen(modell, aufnahmen):
    """Wertet getrennte Testaufnahmen als Paare (audio, enthält_weckwort) aus.

    Positive Clips enthalten je einen Ruf. In langen Clips wird alle 80 ms
    gewertet. Ein zusammenhängender Ausschlag zählt einmal. Zwischen
    Auslösungen liegen mindestens zwei Sekunden. Negative Testaufnahmen
    brauchen je mindestens ein volles Fenster. Raten ohne passende
    Aufnahmen sind None. Werte jeweils ohne Whisper.
    """
    rufe = treffer = fehlalarme = negativ_samples = 0
    sperre_fenster = int(np.ceil(SPERRE_SEK * RATE / SCHRITT))
    for audio, enthaelt_weckwort in aufnahmen:
        ton = _pcm(audio)
        if enthaelt_weckwort:
            rufe += 1
            if len(ton) < FENSTER:
                ton = _mittig(ton)
        else:
            if len(ton) < FENSTER:
                raise ValueError("Negative Testaufnahmen brauchen mindestens zwei Sekunden Audio.")
            negativ_samples += len(ton)

        index = 0
        vorher_treffer = False
        letzte_ausloesung = -sperre_fenster
        ausloesungen = 0
        for reihe in _fensterreihen(ton):
            for wert in modell._werte(reihe):
                aktuell = modell.treffer(wert)
                if aktuell and not vorher_treffer and index - letzte_ausloesung >= sperre_fenster:
                    letzte_ausloesung = index
                    ausloesungen += 1
                vorher_treffer = aktuell
                index += 1
        if enthaelt_weckwort:
            treffer += bool(ausloesungen)
        else:
            fehlalarme += ausloesungen

    negativ_sek = negativ_samples / RATE
    return {
        "trefferquote": treffer / rufe if rufe else None,
        "fehlalarme_pro_stunde": fehlalarme * 3600 / negativ_sek if negativ_sek else None,
        "treffer": treffer, "weckrufe": rufe,
        "fehlalarme": fehlalarme, "hintergrund_sekunden": negativ_sek,
    }


def _aehnlich(wort, kandidat):
    if wort == kandidat:
        return True
    if len(wort) < 5 or abs(len(wort) - len(kandidat)) > 1:
        return False
    if len(wort) == len(kandidat):
        return sum(a != b for a, b in zip(wort, kandidat)) == 1
    kurz, lang = sorted((wort, kandidat), key=len)
    return any(lang[:i] + lang[i + 1:] == kurz for i in range(len(lang)))


def whisper_pruefen(modell, wert, audio_fenster, *, aktiv=False, whisper_modell=None, schwelle=None):
    """Bestätigt einen Ersttreffer optional mit einem geladenen lokalen Whisper.

    Für Desktop kann der spätere Aufrufer das bereits geladene faster-whisper-
    Modell aus assi_whisper (derselbe Motor wie in assi_ohr) übergeben.
    Fehler der Transkription werden an den Aufrufer weitergereicht.
    """
    grenze = modell.schwelle if schwelle is None else schwelle
    if not wert >= grenze:
        return False
    if not aktiv:
        return True
    if whisper_modell is None:
        raise ValueError("Für die Prüfung wird ein geladenes lokales Whisper-Modell benötigt.")

    ton = _pcm(audio_fenster)[-FENSTER:].astype(np.float32) / 32768.0
    segmente, _ = whisper_modell.transcribe(
        ton, language="de", beam_size=3, vad_filter=False, condition_on_previous_text=False
    )
    text = _woerter(" ".join(segment.text for segment in segmente))
    wort = _woerter(modell.wort)
    return any(
        all(_aehnlich(teil, kandidat) for teil, kandidat in zip(wort, text[i:i + len(wort)]))
        for i in range(len(text) - len(wort) + 1)
    )
