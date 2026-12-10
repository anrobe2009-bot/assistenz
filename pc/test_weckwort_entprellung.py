"""Logiktest fuer die Ansage des Weckwort-Reglers (ohne Audio, ohne Fenster)."""

import unittest

import assi_feld_weckwort as W


class EntprellungTest(unittest.TestCase):

    def test_nichts_ohne_aenderung(self):
        self.assertFalse(W.Entprellung().faellig(100.0))

    def test_erst_nach_ruhe(self):
        e = W.Entprellung(1.5)
        e.aenderung(10.0)
        self.assertFalse(e.faellig(11.0))
        self.assertTrue(e.faellig(11.5))

    def test_serie_gibt_eine_ansage(self):
        e = W.Entprellung(1.5)
        for i in range(20):
            e.aenderung(10.0 + i * 0.2)
            self.assertFalse(e.faellig(10.0 + i * 0.2))
        self.assertTrue(e.faellig(20.0))
        self.assertFalse(e.faellig(21.0))

    def test_ziehen_schweigt_loslassen_sagt_einmal(self):
        e = W.Entprellung(1.5)
        e.aenderung(10.0, gehalten=True)
        self.assertFalse(e.faellig(99.0))
        e.loslassen()
        self.assertTrue(e.faellig(99.0))
        self.assertFalse(e.faellig(100.0))

    def test_loslassen_ohne_aenderung_schweigt(self):
        e = W.Entprellung()
        e.loslassen()
        self.assertFalse(e.faellig(5.0))

    def test_pause_ist_anderthalb_sekunden(self):
        self.assertEqual(W.ANSAGE_PAUSE_MS, 1500)


class SatzTest(unittest.TestCase):

    def test_ohne_rufe_leer(self):
        self.assertEqual(W.hilfe_satz([], 0.5), "")

    def test_erkannt(self):
        self.assertEqual(W.hilfe_satz([0.6, 0.9], 0.5),
                         "Dein leisester Ruf wäre erkannt.")

    def test_nicht_erkannt(self):
        self.assertEqual(W.hilfe_satz([0.3, 0.9], 0.54),
                         "Dein leisester Ruf wäre nicht erkannt.")

    def test_keine_schwelle_und_keine_doppelten_zahlen(self):
        satz = W.hilfe_satz([0.3], 0.54)
        self.assertNotIn("Schwelle", satz)
        self.assertFalse(any(z.isdigit() for z in satz))


if __name__ == "__main__":
    unittest.main()
