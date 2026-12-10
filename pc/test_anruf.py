"""Tests fuer den Anrufdialog und die Schwelle der Aufnahme.

Ohne echte Anrufe, ohne Whisper, ohne Mikrofon. Telefonbuch,
Bereitschaft und Nachfrage-Schalter sind Attrappen; die
Bezeichnungsdatei liegt in einem Temporaerordner. Namen und
Nummern sind erfunden.
"""

import os
import tempfile
import unittest

import numpy as np

import assi_anruf as A

BUCH = [
    {"name": "Handy", "nummern": [{"nummer": "0000001", "art": ""}]},
    {"name": "Erika", "nummern": [{"nummer": "0000002", "art": ""}]},
    {"name": "Müller", "nummern": [{"nummer": "0000003", "art": ""}]},
]


class DialogTest(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.mkdtemp()
        self.datei = os.path.join(self.ordner, "bez.json")

    def dialog(self, bereit=True, nachfragen=True, buch=BUCH):
        return A.AnrufDialog(bereit=lambda: bereit,
                             nachfragen=lambda: nachfragen,
                             eintraege=lambda: buch,
                             rollen=lambda: {},
                             bezeichnungen_datei=self.datei)

    def test_exakter_treffer_umlaut(self):
        d = self.dialog()
        a = d.starten("Ruf Mueller an")
        self.assertEqual(a.sprich, "Müller anrufen?")
        self.assertIsNone(a.waehlen)

    def test_aehnlich_wird_nicht_geraten(self):
        d = self.dialog()
        for satz in ("Ruf Erik an", "ruf meine Haende an"):
            a = d.starten(satz)
            self.assertIsNone(a.waehlen)
            self.assertNotIn("Erika anrufen", a.sprich)
        self.assertEqual(d.starten("Ruf Erik an").sprich,
                         "Ich finde diesen Namen nicht im Telefonbuch.")

    def test_mein_handy_ist_fest(self):
        d = self.dialog()
        self.assertEqual(d.starten("ruf mein Handy an").sprich,
                         "Handy anrufen?")

    def test_lernen_einer_bezeichnung(self):
        d = self.dialog()
        a = d.starten("ruf meine Schwiegermutter an")
        self.assertEqual(a.sprich,
                         "Schwiegermutter kenne ich nicht. Wer ist das?")
        a = d.antwort("meine Schwiegermutter ist Erika")
        self.assertIn("Erika anrufen?", a.sprich)
        self.assertEqual(A.lade_bezeichnungen(self.datei),
                         {"schwiegermutter": "Erika"})
        with open(self.datei, encoding="utf-8") as f:
            self.assertNotIn("0000002", f.read())
        # Beim naechsten Mal ohne Rueckfrage nach der Bedeutung.
        d2 = self.dialog()
        self.assertEqual(d2.starten("ruf meine Schwiegermutter an").sprich,
                         "Erika anrufen?")

    def test_lernen_name_nicht_exakt(self):
        d = self.dialog()
        d.starten("ruf meine Schwiegermutter an")
        a = d.antwort("meine Schwiegermutter ist Erik")
        self.assertIn("finde", a.sprich)
        self.assertTrue(d.offen)
        self.assertEqual(A.lade_bezeichnungen(self.datei), {})
        a = d.antwort("Erik")
        self.assertFalse(d.offen)
        self.assertIsNone(a.waehlen)

    def test_nachfrage_ja_waehlt(self):
        d = self.dialog()
        d.starten("ruf Erika an")
        a = d.antwort("Ja")
        self.assertEqual(a.waehlen, ("Erika", "0000002"))
        self.assertFalse(d.offen)

    def test_nachfrage_nein_waehlt_nicht(self):
        for antwort in ("Nein", "nein danke", "Nee", "nicht anrufen"):
            d = self.dialog()
            d.starten("ruf Erika an")
            a = d.antwort(antwort)
            self.assertIsNone(a.waehlen, antwort)
            self.assertFalse(d.offen)

    def test_ja_varianten_zaehlen_als_ja(self):
        for antwort in ("ja", "Ja.", "JA!", "jawohl", "ja bitte", "mach das",
                        "Okay", "klar", "genau", "los", "Ja, mach das.",
                        "ja doch"):
            d = self.dialog()
            d.starten("ruf Erika an")
            a = d.antwort(antwort)
            self.assertEqual(a.waehlen, ("Erika", "0000002"), antwort)
            self.assertEqual(A.antwort_art(antwort), "ja", antwort)

    def test_unklar_fragt_einmal_nach_dann_nein(self):
        for antwort in ("vielleicht", "", "Hm", "   "):
            d = self.dialog()
            d.starten("ruf Erika an")
            a = d.antwort(antwort)
            self.assertEqual(a.sprich, "Bitte sag ja oder nein.", antwort)
            self.assertIsNone(a.waehlen)
            self.assertTrue(d.offen, "bleibt offen fuer die zweite Antwort")
            a = d.antwort(antwort)                  # wieder unklar
            self.assertIsNone(a.waehlen, antwort)
            self.assertFalse(d.offen)
            self.assertEqual(a.sprich, "Gut, ich rufe nicht an.")

    def test_unklar_dann_ja_waehlt(self):
        d = self.dialog()
        d.starten("ruf Erika an")
        d.antwort("")
        a = d.antwort("Ja.")
        self.assertEqual(a.waehlen, ("Erika", "0000002"))

    def test_antwort_art_nie_ja_bei_leer_oder_fremd(self):
        for text in (None, "", " ", "Hallo", "Wetter", "vielleicht"):
            self.assertEqual(A.antwort_art(text), "unklar", text)
        self.assertEqual(A.antwort_art("ja nein"), "nein")

    def test_log_ohne_erkannten_text(self):
        zeilen = []
        original = A.log
        A.log = lambda t, art="info": zeilen.append(t)
        try:
            d = self.dialog()
            d.starten("ruf Erika an")
            d.antwort("Ja, bitte Erika")
        finally:
            A.log = original
        self.assertEqual(zeilen, ["Antwort auf die Rueckfrage: ja"])

    def test_schweigen_bricht_ab(self):
        d = self.dialog()
        d.starten("ruf Erika an")
        a = d.abbrechen()
        self.assertIsNone(a.waehlen)
        self.assertFalse(d.offen)

    def test_ohne_nachfrage_schalter_waehlt_gleich(self):
        d = self.dialog(nachfragen=False)
        a = d.starten("ruf Erika an")
        self.assertEqual(a.waehlen, ("Erika", "0000002"))

    def test_telefon_nicht_bereit(self):
        d = self.dialog(bereit=False)
        a = d.starten("ruf Erika an")
        self.assertEqual(a.sprich, "Das Telefon ist gerade nicht erreichbar.")
        self.assertIsNone(a.waehlen)
        self.assertFalse(d.offen)
        self.assertNotIn("rufe", a.sprich.lower())

    def test_erkennung_des_wunsches(self):
        self.assertTrue(A.ist_anrufwunsch("Ruf mein Handy an."))
        self.assertTrue(A.ist_anrufwunsch("Erika anrufen"))
        self.assertFalse(A.ist_anrufwunsch("Wer hat angerufen?"))
        self.assertFalse(A.ist_anrufwunsch("Wie wird das Wetter"))


class SchwelleTest(unittest.TestCase):
    def test_umgebungspegel_ignoriert_ausreisser(self):
        import assi_ohr as OHR
        ruhig = [np.full(512, 0.001, dtype=np.float32)] * 4
        laut = [np.full(512, 0.2, dtype=np.float32)]
        pegel = OHR._umgebungspegel(laut + ruhig)
        self.assertLess(pegel, 0.002)

    def test_schwelle_hat_obergrenze(self):
        import assi_ohr as OHR
        grenze = OHR.SCHWELLE["stille"] * OHR.SCHWELLE_OBERGRENZE_FAKTOR
        self.assertLess(grenze, 0.0179)  # unter dem Sprachpegel


if __name__ == "__main__":
    unittest.main()
