"""Tests Block 376: Der Anrufwunsch haengt nie vom Sprachmodell ab und
endet nie still.

Telefon, Stimme und Dialog sind Attrappen; Namen und Nummern sind
erfunden. Das Sprachmodell ist eine Attrappe, die bei Aufruf den Test
scheitern laesst.
"""

import logging
import os
import re
import sys
import types
import unittest

_LOGGER = logging.getLogger("assistenz")
_LOGGER.disabled = True
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import assi
import assi_anruf as A
import assi_werkzeuge as WZ
import assi_werkzeuge_telefon as WT
import test_anruf_antwort as T

HANDY = ("0000001", "Handy")
BUCH = [
    {"name": "Handy", "nummern": [{"nummer": "0000001", "art": "mobil"}]},
    {"name": "Max", "nummern": [{"nummer": "0000002", "art": "festnetz"},
                                   {"nummer": "0000003", "art": "mobil"}]},
    {"name": "Erika", "nummern": [{"nummer": "0000004",
                                       "art": "festnetz"},
                                      {"nummer": "0000005",
                                       "art": "mobil"}]},
    {"name": "Rita", "nummern": [{"nummer": "0000006",
                                  "art": "festnetz"}]},
]


def _lisa(bereit=True):
    T.BUCH = BUCH
    d = T._lisa(bereit=bereit, nachfragen=False)
    d._anrufdialog._eigene = lambda: {"max", "mich", "mir", "ich"}
    d.fuehrer = []

    def kein_sprachmodell(text):
        d.fuehrer.append(text)
        raise AssertionError("Das Sprachmodell wurde gefragt")
    d._fuehrer_starten = kein_sprachmodell
    return d


class OhneSprachmodellTest(unittest.TestCase):
    def test_verben_und_formen_waehlen_sofort_das_handy(self):
        for satz in ("Ruft mein Handy an", "ruf mein Handy an",
                     "Rufe mein Handy an.", "ruf mein Mobiltelefon an",
                     "ruf mich an", "Ruf Max an", "ruft Max an",
                     "rufen Sie mein Handy an", "Anrufen Max",
                     "Max anrufen", "kannst du mein Handy anrufen",
                     "ruf Max an auf dem Handy"):
            d = _lisa()
            d._bearbeiten(satz)
            self.assertEqual(d.fuehrer, [], satz)
            self.assertEqual(d.telefon.gewaehlt, [HANDY], satz)
            self.assertEqual(d.gesagt, ["Ich rufe an."], satz)

    def test_name_und_art(self):
        d = _lisa()
        d._bearbeiten("ruf Erika auf dem Handy an")
        self.assertEqual(d.telefon.gewaehlt, [("0000005", "Erika")])
        d = _lisa()
        d._bearbeiten("ruf Erika zuhause an")
        self.assertEqual(d.telefon.gewaehlt, [("0000004", "Erika")])
        d = _lisa()
        d._bearbeiten("ruft Rita an")
        self.assertEqual(d.telefon.gewaehlt, [("0000006", "Rita")])
        d = _lisa()
        d._bearbeiten("ruf Erika an")
        self.assertEqual(d.telefon.gewaehlt, [])
        self.assertIn("mehrere Nummern", d.gesagt[-1])

    def test_satz_ohne_anrufverb_ist_kein_wunsch(self):
        for satz in ("Mein Handy an und dann hat sie jetzt wird sie pink",
                     "mein Handy", "wo ist mein Handy",
                     "das Handy ist an", "Handy"):
            self.assertFalse(A.ist_anrufwunsch(satz), satz)
        # Auch der Dialog macht daraus nichts.
        d = _lisa()
        a = d._anruf_dialog().starten(
            "Mein Handy an und dann hat sie jetzt wird sie pink")
        self.assertEqual(a.sprich, "Wen soll ich anrufen?")
        self.assertIsNone(a.waehlen)

    def test_fragen_ueber_anrufe_sind_kein_wunsch(self):
        for satz in ("wer ruft mich an", "wer hat angerufen",
                     "ruf an", "zeig die Anrufliste"):
            self.assertFalse(A.ist_anrufwunsch(satz), satz)


class WerkzeugTest(unittest.TestCase):
    def setUp(self):
        WT.anmelden(types.SimpleNamespace())
        self._log = WT.log
        self.logs = []
        WT.log = lambda t, art="info": self.logs.append(t)

    def tearDown(self):
        WT.log = self._log

    def _wahl(self, eingabe):
        d = _lisa()
        ergebnis = WZ.ausfuehren("anrufen", eingabe)
        self.assertEqual(ergebnis["anzeige"][0], "anruf_wunsch")
        d._anzeige_wunsch(ergebnis["anzeige"])
        return d

    def test_art_mobil_mit_name_leer_und_mein_handy_gleicher_anruf(self):
        for eingabe in ({"art": "mobil", "wen": "Max"},
                        {"art": "mobil", "wen": ""},
                        {"art": "mobil"},
                        {"art": "mobil", "wen": "mein Handy"},
                        {"wen": "Max"}, {"wen": "mein Handy"},
                        {"art": "handy", "wen": ""}):
            d = self._wahl(eingabe)
            self.assertEqual(d.telefon.gewaehlt, [HANDY], eingabe)
            self.assertEqual(d.gesagt, ["Ich rufe an."], eingabe)

    def test_ohne_alles_fragt_das_system_wen(self):
        d = self._wahl({})
        self.assertEqual(d.telefon.gewaehlt, [])
        self.assertEqual(d.gesagt, ["Wen soll ich anrufen?"])

    def test_art_wird_beachtet(self):
        d = self._wahl({"wen": "Erika", "art": "mobil"})
        self.assertEqual(d.telefon.gewaehlt, [("0000005", "Erika")])

    def test_ausnahme_im_werkzeug_wird_gesprochen_und_geloggt(self):
        class Kaputt:
            def get(self, *a):
                raise RuntimeError("Nummer 0000007 kaputt")
        ergebnis = WZ.ausfuehren("anrufen", Kaputt())
        self.assertEqual(ergebnis["anzeige"], ("anruf_fehler",))
        d = _lisa()
        d._anzeige_wunsch(ergebnis["anzeige"])
        self.assertEqual(d.gesagt, ["Der Anruf hat nicht geklappt."])
        text = " ".join(self.logs)
        self.assertIn("RuntimeError", text)
        self.assertRegex(text, r"assi_werkzeuge_telefon\.py:\d+")
        self.assertNotIn("0000007", text)

    def test_ausnahme_ausserhalb_des_werkzeugs_auch(self):
        original = WZ._ANGEMELDET["anrufen"]["funktion"]
        WZ._ANGEMELDET["anrufen"]["funktion"] = lambda e: 1 / 0
        try:
            ergebnis = WZ.ausfuehren("anrufen", {"wen": "Rita"})
        finally:
            WZ._ANGEMELDET["anrufen"]["funktion"] = original
        self.assertEqual(ergebnis["anzeige"], ("anruf_fehler",))


class NieStillTest(unittest.TestCase):
    def setUp(self):
        self._log = assi.log
        self.logs = []
        assi.log = lambda t, art="info": self.logs.append(t)

    def tearDown(self):
        assi.log = self._log

    def test_jeder_ausgang_hat_einen_gesprochenen_satz(self):
        faelle = []
        # Name nicht gefunden
        d = _lisa()
        d._bearbeiten("ruf Zorro an")
        faelle.append(("unbekannt", d.gesagt))
        # unklar
        d = _lisa()
        d._anzeige_wunsch(("anruf_wunsch", "", ""))
        faelle.append(("unklar", d.gesagt))
        # Dienst nicht erreichbar (Dialog)
        d = _lisa(bereit=False)
        d._bearbeiten("ruf mein Handy an")
        faelle.append(("dialog nicht bereit", d.gesagt))
        # Dienst nicht erreichbar (Wahl)
        d = _lisa()
        d._telefon_bereit = lambda: False
        d._telefon_startbar = lambda: False
        d._bearbeiten("ruf mein Handy an")
        faelle.append(("wahl nicht bereit", d.gesagt))
        # Wahl scheitert
        d = _lisa()
        d.telefon.waehlen = lambda n, m="": False
        d._bearbeiten("ruf mein Handy an")
        faelle.append(("wahl scheitert", d.gesagt))
        # Ausnahme beim Waehlen
        d = _lisa()

        def wirft(n, m=""):
            raise OSError("0000001 weg")
        d.telefon.waehlen = wirft
        d._bearbeiten("ruf mein Handy an")
        faelle.append(("wahl wirft", d.gesagt))
        erwartet = {
            "unbekannt": "Ich finde diesen Namen nicht im Telefonbuch.",
            "unklar": "Wen soll ich anrufen?",
            "dialog nicht bereit":
                "Das Telefon ist gerade nicht erreichbar.",
            "wahl nicht bereit":
                "Das Telefon ist gerade nicht erreichbar.",
            "wahl scheitert": "Das Telefon ist gerade nicht erreichbar.",
            "wahl wirft": "Der Anruf hat nicht geklappt.",
        }
        for name, gesagt in faelle:
            self.assertTrue(gesagt, "STILL: %s" % name)
            self.assertEqual(gesagt[-1], erwartet[name], name)
        text = " ".join(self.logs)
        self.assertNotIn("0000001", text)

    def test_unterdrueckung_nur_wenn_ein_satz_kommt(self):
        # Der Dialog antwortet immer; leere Antwort wird zum Fehlersatz.
        d = _lisa()
        d._anruf_dialog().starten = lambda *a, **k: A.Antwort()
        d._anruf_dialog_starten("irgendwas", ist_ziel=True)
        self.assertEqual(d.gesagt, ["Der Anruf hat nicht geklappt."])

    def test_sprachmodell_behauptet_nichts_ueber_anrufe(self):
        for satz in ("Okay, ich rufe dein Handy an.",
                     "Ich habe nicht angerufen.",
                     "Ich habe jetzt angerufen.",
                     "Ich habe gerade dein Handy gewaehlt."):
            self.assertTrue(A.behauptet_anruf(satz), satz)
        self.assertFalse(A.behauptet_anruf("Ich rufe die Nachrichten ab."))

    def test_sprachmodell_antwort_zum_anruf_wird_ersetzt(self):
        d = _lisa()
        d._anruf_fuehrer_stumm = False
        d._verlauf = []
        d._verlauf_vom_fuehrer = True
        d._ohne_weckwort = False
        d._verlauf_verwerfen = False
        d._zwischenruf_stoppen = lambda: None
        d.lbl_antwort = types.SimpleNamespace(setText=lambda t: None)
        d._denker = None
        try:
            assi.Lisa._geantwortet(d, "Mein Handy an", "Ich habe nicht "
                                   "angerufen.")
        except Exception:
            pass
        sprich = [g for g in d.gesagt]
        self.assertNotIn("Ich habe nicht angerufen.", sprich)


class WindowsResteTest(unittest.TestCase):
    def test_linux_start_loggt_keine_windll_warnung(self):
        import assi_anruf_hotkey as HK
        zeilen = []
        original = HK.log
        HK.log = lambda t, art="info": zeilen.append((art, t))
        fenster = types.SimpleNamespace(winId=lambda: 1)
        try:
            if not sys.platform.startswith("linux"):
                self.skipTest("nur unter Linux")
            HK.einrichten(fenster, lambda: None)
            HK.abbauen(fenster)
        finally:
            HK.log = original
        text = " ".join(t for _a, t in zeilen)
        self.assertNotIn("windll", text)
        self.assertEqual(len(zeilen), 1)
        self.assertEqual(zeilen[0][0], "info")
        self.assertIn("nur unter Windows", zeilen[0][1])


if __name__ == "__main__":
    unittest.main()
