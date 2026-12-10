"""Mechaniktests mit synthetischem Audio und den installierten ONNX-Modellen."""
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

import assi_weckwort_frei as frei


def ton(frequenz, sekunden=1.35):
    zeit = np.arange(round(frei.RATE * sekunden)) / frei.RATE
    huelle = np.sin(np.pi * zeit / sekunden) ** 2
    signal = np.sin(2 * np.pi * frequenz * zeit) * huelle
    return np.rint(signal * 10000).astype(np.int16)


def rauschen(sekunden=20, seed=2):
    rng = np.random.default_rng(seed)
    return np.rint(rng.normal(0, 1700, int(frei.RATE * sekunden))).astype(np.int16)


def trainiert():
    return frei.trainieren([ton(430), ton(455, 1.41)], rauschen(), "Saphira")


class WeckwortFreiTest(unittest.TestCase):
    def test_training_mit_onnx(self):
        modell = trainiert()
        positiv = modell.erkennen(ton(442, 1.38))
        negativ = modell.erkennen(rauschen(2, seed=7))
        self.assertTrue(0 <= negativ < positiv <= 1)
        self.assertGreater(positiv - negativ, 0.3)

    def test_json_rundlauf(self):
        modell = frei.trainieren([ton(hz) for hz in (420, 435, 450, 465)],
                                 rauschen(), "Saphira")
        with TemporaryDirectory(dir=".") as ordner:
            pfad = Path(ordner) / "weckwort.json"
            modell.speichern(pfad)
            geladen = frei.Modell.laden(pfad)
        self.assertEqual(modell, geladen)
        self.assertEqual(modell.erkennen(ton(448)), geladen.erkennen(ton(448)))
        with self.assertRaisesRegex(ValueError, "Weckwort-Modell ungültig"):
            frei.Modell.aus_json(modell.zu_json().replace('"version": 1', '"version": 2'))

    def test_schwelle_und_auswertung(self):
        modell = trainiert()
        hintergrund = rauschen(8, seed=7)
        aufnahmen = [(ton(440), True), (hintergrund, False)]
        niedrig = frei.testen(replace(modell, schwelle=0.0), aufnahmen)
        hoch = frei.testen(replace(modell, schwelle=1.0), aufnahmen)
        self.assertEqual(niedrig["trefferquote"], 1.0)
        self.assertEqual(niedrig["fehlalarme"], 1)
        self.assertEqual(niedrig["fehlalarme_pro_stunde"], 450.0)
        self.assertEqual(hoch["trefferquote"], 0.0)
        self.assertEqual(hoch["fehlalarme_pro_stunde"], 0.0)

    def test_zu_wenig_aufnahmen(self):
        with patch.object(frei, "_sitzungen") as onnx:
            with self.assertRaisesRegex(ValueError, "2 bis 4 getrennte Aufnahmen"):
                frei.trainieren([ton(430)], rauschen(), "Saphira")
            with self.assertRaisesRegex(ValueError, "Hintergrund"):
                frei.trainieren([ton(430), ton(455)], rauschen(2), "Saphira")
            onnx.assert_not_called()

    def test_fensterreihe_entspricht_einzelaufruf(self):
        aufnahme = rauschen(8)
        reihe = np.concatenate(list(frei._fensterreihen(aufnahme)))
        for index in (0, 12, 63, 64, len(reihe) - 1):
            start = index * frei.SCHRITT
            einzeln = frei._merkmale(aufnahme[start:start + frei.FENSTER], 1)[0]
            np.testing.assert_allclose(reihe[index], einzeln, rtol=1e-4, atol=1e-5)

    def test_optionale_whisper_pruefung(self):
        modell = frei.Modell("Saphira", (0.0,) * frei.MERKMALE, 0.0)
        whisper = Mock()
        audio = ton(430)
        self.assertFalse(frei.whisper_pruefen(modell, 0.3, audio, aktiv=True,
                                             whisper_modell=whisper))
        self.assertTrue(frei.whisper_pruefen(modell, 0.9, audio, whisper_modell=whisper))
        whisper.transcribe.assert_not_called()
        whisper.transcribe.return_value = ([SimpleNamespace(text="Hallo, Safira!")], None)
        self.assertFalse(frei.whisper_pruefen(modell, 0.9, audio, aktiv=True,
                                             whisper_modell=whisper))
        whisper.transcribe.return_value = ([SimpleNamespace(text="Hallo, Saphyra!")], None)
        self.assertTrue(frei.whisper_pruefen(modell, 0.9, audio, aktiv=True,
                                            whisper_modell=whisper))
        self.assertEqual(whisper.transcribe.call_args.args[0].dtype, np.float32)


if __name__ == "__main__":
    unittest.main()
