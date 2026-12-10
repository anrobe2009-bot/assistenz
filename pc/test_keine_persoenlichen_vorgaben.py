"""Prueft, dass im Programm keine persoenlichen Vorgaben fest stehen:
Anrede, Wohnort und Ortsvorwahl sind leer, bis der Nutzer sie setzt."""

import unittest
from unittest import mock

import assi_einstellungen as E
import assi_telefonbuch as TB
import assi_haltung as H


class VorgabenTest(unittest.TestCase):

    def test_vorgaben_sind_leer(self):
        self.assertEqual(E.VORGABE["nutzer"], "")
        self.assertEqual(E.VORGABE["wohnort"], "")
        self.assertEqual(E.VORGABE["ortsvorwahl"], "")

    def test_ortsvorwahl_nur_aus_den_einstellungen(self):
        with mock.patch.object(E, "lade_einstellungen",
                               return_value={"ortsvorwahl": ""}):
            self.assertEqual(TB.vergleichsform("1234567"), "1234567")
        with mock.patch.object(E, "lade_einstellungen",
                               return_value={"ortsvorwahl": "030"}):
            self.assertEqual(TB.vergleichsform("1234567"), "0301234567")

    def test_systemtext_nennt_ohne_wohnort_keinen_ort(self):
        with mock.patch.object(E, "lade_einstellungen",
                               return_value={"name": "Assistent",
                                             "nutzer": "", "wohnort": ""}):
            text = H.systemtext()
        self.assertIn("kein Wohnort hinterlegt", text)

    def test_systemtext_nennt_den_eingetragenen_wohnort(self):
        with mock.patch.object(E, "lade_einstellungen",
                               return_value={"name": "Assistent",
                                             "nutzer": "Max",
                                             "wohnort": "Musterstadt"}):
            text = H.systemtext()
        self.assertIn("Max wohnt in Musterstadt", text)


if __name__ == "__main__":
    unittest.main()
