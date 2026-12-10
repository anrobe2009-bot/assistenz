"""Unit-Tests: Welche Saetze oeffnen die eigenen Einstellungen.

Block 46. Gepruefte Formulierungen, jede mit und ohne "Alexa"
davor: "Einstellungen", "zeig mir deine Einstellungen", "zeig die
Einstellungen", "oeffne die Einstellungen", "mach die
Einstellungen auf", "ich will etwas einstellen".

Dazu die Abgrenzung aus Block 5: "Windows-Einstellungen" und
"Systemsteuerung" duerfen weiterhin NICHT die eigenen
Einstellungen treffen - sie gehoeren dem Handgriff zur echten
Windows-Systemsteuerung (assi_hand.PROGRAMME).

Getestet wird assi.meint_eigene_einstellungen() direkt, ohne ein
Lisa-Fenster aufzubauen - die Funktion ist reine Textpruefung und
hat keine Qt-Abhaengigkeit.
"""

import unittest

from assi import meint_eigene_einstellungen


TRIFFT = [
    "Einstellungen",
    "zeig mir deine Einstellungen",
    "zeig die Einstellungen",
    "öffne die Einstellungen",
    "mach die Einstellungen auf",
    "ich will etwas einstellen",
]

TRIFFT_NICHT = [
    "Windows-Einstellungen",
    "öffne die Windows-Einstellungen",
    "Systemsteuerung",
    "öffne die Systemsteuerung",
]


class EigeneEinstellungenTest(unittest.TestCase):

    def test_trifft_ohne_alexa(self):
        for satz in TRIFFT:
            with self.subTest(satz=satz):
                self.assertTrue(meint_eigene_einstellungen(satz.lower()),
                                "haette treffen muessen: %r" % satz)

    def test_trifft_mit_alexa(self):
        for satz in TRIFFT:
            mit_alexa = "alexa, " + satz
            with self.subTest(satz=mit_alexa):
                self.assertTrue(
                    meint_eigene_einstellungen(mit_alexa.lower()),
                    "haette treffen muessen: %r" % mit_alexa)

    def test_windows_trifft_nicht_ohne_alexa(self):
        for satz in TRIFFT_NICHT:
            with self.subTest(satz=satz):
                self.assertFalse(meint_eigene_einstellungen(satz.lower()),
                                 "haette NICHT treffen duerfen: %r" % satz)

    def test_windows_trifft_nicht_mit_alexa(self):
        for satz in TRIFFT_NICHT:
            mit_alexa = "alexa, " + satz
            with self.subTest(satz=mit_alexa):
                self.assertFalse(
                    meint_eigene_einstellungen(mit_alexa.lower()),
                    "haette NICHT treffen duerfen: %r" % mit_alexa)

    def test_leerer_text(self):
        self.assertFalse(meint_eigene_einstellungen(""))
        self.assertFalse(meint_eigene_einstellungen(None))


if __name__ == "__main__":
    unittest.main()
