"""Desktop-Einbindung mit lokalen Testdateien, ohne Mikrofon."""
from dataclasses import replace
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

with patch.object(logging.getLogger("assistenz"), "disabled", True):
    import assi
    import assi_alarme
    import assi_anruf
    import assi_einkauf
    import assi_einstellungen as E
    import assi_ohr
    import assi_oww as OWW
    import assi_radio
    import assi_weckwort_frei as Frei


class WeckwortEinbindungTest(unittest.TestCase):
    def setUp(self):
        import testhilfe
        testhilfe.treffersperre_zuruecksetzen(self)
        ordner = self.enterContext(TemporaryDirectory(dir="."))
        self.einstellungen = Path(ordner) / "einstellungen.json"
        self.modell_pfad = Path(ordner) / "Computer.json"
        self.enterContext(patch.object(E, "EINSTELLUNGEN_DATEI", self.einstellungen))
        self.enterContext(patch("assi_plattform.datenordner", return_value=ordner))
        self.enterContext(patch.object(E, "_weckwort_rueckfall", None))
        self.enterContext(patch.object(OWW, "_freier_stand", None))
        self.enterContext(patch.object(OWW, "_freie_auswahl", None))
        self.enterContext(patch.object(OWW, "_rueckfall_gemeldet", False))
        self.festes_modell = self.enterContext(patch.object(OWW, "_festes_modell_holen"))
        self.log = self.enterContext(patch.object(OWW, "log"))
        self.modell = Frei.Modell("Mein Computer", (0.0,) * Frei.MERKMALE, 0.0)

    def freie_einstellung(self, **werte):
        konfig = dict(art="frei", name=self.modell.wort,
                      modell_pfad=self.modell_pfad.name)
        konfig.update(werte)
        self.einstellungen.write_text(json.dumps({"weckwort": konfig}))

    def test_migration_ohne_datei_und_mit_alter_wahl(self):
        k = E.lade_einstellungen()["weckwort"]
        self.assertEqual((k["art"], k["name"], k["pruefung"]),
                         ("fest", "Alexa", False))
        self.assertFalse(self.einstellungen.exists())
        for kennung, name in E.FESTE_WECKWOERTER.items():
            alt = json.dumps({"weckwort": kennung})
            self.einstellungen.write_text(alt)
            self.assertEqual(E.weckwort(), name)
            self.assertEqual(OWW._gewaehlt(), kennung)
            self.assertEqual(self.einstellungen.read_text(), alt)

    def test_praefixe_folgen_dem_aktiven_mehrwortnamen(self):
        self.freie_einstellung()
        self.assertTrue(assi_ohr.ist_weckwort("Mein Computer!"))
        self.assertFalse(assi_ohr.ist_weckwort("Alexa!"))
        self.assertEqual(assi_ohr.satz_nach_weckwort("Mein Computer: Stopp."),
                         "Stopp")
        self.assertEqual(E.ohne_weckwort("Mein Computerraum"), "Mein Computerraum")
        self.assertEqual(assi_radio.befehl_erkennen("Hallo Mein Computer, stopp", True),
                         ("aus", ""))
        self.assertEqual(assi_anruf.wunsch_aus_satz("Mein Computer, ruf Eva an"),
                         ("eva", ""))
        self.assertEqual(assi_alarme.analysiere("Mein Computer, stell einen Timer auf 3 Minuten")["sekunden"],
                         180)
        self.assertEqual(assi_einkauf.lies("Mein Computer, trag Zimt ein")[0]["artikel"],
                         "Zimt")
        host = SimpleNamespace(telefon=SimpleNamespace(es_klingelt=True),
                               _telefon_annehmen=Mock())
        self.assertTrue(assi.Lisa._anruf_sprachbefehl(host, "Mein Computer, annehmen"))
        host._telefon_annehmen.assert_called_once()

    def test_fehlendes_und_defektes_modell_mit_rueckfall_und_reparatur(self):
        self.freie_einstellung()
        for defekt in (False, True):
            with self.subTest(defekt=defekt):
                if defekt:
                    self.modell_pfad.write_text("{kaputt", encoding="utf-8")
                faden = OWW.WeckWort()
                hinweise = []
                faden.hinweis.connect(hinweise.append)
                faden._modell_laden()
                self.assertEqual(faden.weckwort, "Alexa")
                self.assertEqual(E.weckwort(), "Alexa")
                self.festes_modell.assert_called_with("alexa")
                self.assertIn("stattdessen auf Alexa", hinweise[0])
                self.assertIn("Rückfall auf Alexa", self.log.call_args.args[0])
                faden._modell_laden()
                self.assertEqual(len(hinweise), 1)
        self.modell.speichern(self.modell_pfad)
        faden._modell_pruefen(1000)
        self.assertTrue(faden._auswahl.frei)
        self.assertEqual(E.weckwort(), self.modell.wort)

    def test_json_modelle_werden_lokal_geladen_und_neu_geladen(self):
        self.freie_einstellung()
        self.modell.speichern(self.modell_pfad)
        auswahl = OWW.modellauswahl_holen()
        self.assertTrue(auswahl.frei)
        self.assertFalse(auswahl.pruefung)
        self.assertEqual(auswahl.modell.modell, self.modell)
        block = np.zeros(OWW.BLOCK, dtype=np.int16)
        self.assertEqual(auswahl.modell.predict(block), {self.modell.wort: 0.5})
        self.assertIs(OWW.modellauswahl_holen(), auswahl)
        nachtrainiert = replace(self.modell, bias=1.0)
        nachtrainiert.speichern(self.modell_pfad)
        self.assertEqual(OWW.modellauswahl_holen().modell.modell, nachtrainiert)
        self.festes_modell.assert_not_called()

    def test_lauschschleife_verwendet_das_freie_modell(self):
        self.freie_einstellung()
        replace(self.modell, bias=3.0).speichern(self.modell_pfad)
        strom = Mock()
        ton = np.zeros(OWW.BLOCK, dtype=np.int16)
        # Beim dritten Lesen beendet die Testattrappe einen eventuellen
        # Fehlversuch, damit die Schleife auch bei einem Defekt terminiert.
        faden = OWW.WeckWort()
        def lesen(_groesse):
            if strom.read.call_count >= 3:
                faden._laeuft = False
            return ton, False

        strom.read.side_effect = lesen
        treffer = []
        faden.erkannt.connect(treffer.append)
        with patch.object(OWW.sd, "InputStream", return_value=strom, create=True), \
                patch("assi_echo.aktiv", return_value=True):
            faden.run()
        self.assertEqual(treffer, [self.modell.wort])
        self.assertEqual(strom.read.call_count, 2)
        strom.close.assert_called_once()
        self.festes_modell.assert_not_called()

    def test_regler_und_optionale_pruefung_nutzen_aktive_schwelle(self):
        self.freie_einstellung(pruefung=True)
        self.modell.speichern(self.modell_pfad)
        faden = OWW.WeckWort()
        faden._modell_laden()
        self.assertTrue(faden._auswahl.pruefung)
        ergebnis = {self.modell.wort: 0.5}
        with patch.object(E, "weckwort_schwelle", return_value=E.schwelle_aus_prozent(10)):
            self.assertIsNone(faden._pruefe_block(ergebnis, 1000)[0])
        with patch.object(E, "weckwort_schwelle", return_value=E.schwelle_aus_prozent(80)):
            self.assertIsNone(faden._pruefe_block(ergebnis, 1001)[0])
            self.assertEqual(faden._pruefe_block(ergebnis, 1001.1)[0], self.modell.wort)
        whisper = Mock()
        whisper.transcribe.return_value = ([SimpleNamespace(text=self.modell.wort)], None)
        with patch("assi_whisper.modell_holen", return_value=whisper):
            self.assertTrue(faden._modell.bestaetigen(0.5, faden.letzte_schwelle))
        whisper.transcribe.assert_called_once()


if __name__ == "__main__":
    unittest.main()
