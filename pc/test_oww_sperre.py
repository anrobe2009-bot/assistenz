"""Die Sperrzeit nach einem Treffer gilt ueber Faden- und Instanzwechsel."""

import unittest

import assi_oww as O


class SperreTest(unittest.TestCase):

    def setUp(self):
        O._treffer_global[0] = float("-inf")

    def tearDown(self):
        O._treffer_global[0] = float("-inf")

    def _treffer(self, e, jetzt):
        # Treffer, wenn irgendein Block ausloest: Hat die Folge schon
        # gezaehlt, loest der erste Block aus, der zweite ist gesperrt.
        erg = False
        for i in range(O.ENTPRELLUNG_BLOECKE):
            erg = e.block("computer", 0.9, 0.5, jetzt) or erg
        return erg

    def test_sperre_gilt_ueber_neue_instanz(self):
        self.assertTrue(self._treffer(O.RufEntprellung(modulweit=True), 100.0))
        neu = O.RufEntprellung(modulweit=True)
        self.assertFalse(self._treffer(neu, 100.0 + O.SPERRE_SEK / 2))
        self.assertTrue(self._treffer(neu, 100.0 + O.SPERRE_SEK + 0.1))

    def test_lokale_instanz_bleibt_unabhaengig(self):
        self.assertTrue(self._treffer(O.RufEntprellung(), 100.0))
        self.assertTrue(self._treffer(O.RufEntprellung(), 100.0))


if __name__ == "__main__":
    unittest.main()
