"""Tests: Google-Erkennung, falsche Fehlermeldung (B) und
Schluesselfeld (C). Ohne Netz, ohne Whisper-Modell. Schluessel sind
erfunden, die .env liegt in einem Temporaerordner."""

import json
import os
import stat
import sys
import tempfile
import types
import unittest

import numpy as np

_attrappe = types.ModuleType("assi_fritzbox")
_attrappe.telefonbuch_holen = lambda: {}
sys.modules.setdefault("assi_fritzbox", _attrappe)

import assi_einstellungen as E
import assi_google_erkennung as G
import assi_whisper as W

TON = np.zeros(16000, dtype=np.float32)


class RueckfallTest(unittest.TestCase):
    def setUp(self):
        self._lokal, self._quelle = W._lokal_erkennen, W._quelle
        self._melder = W.rueckfall_melder
        W._lokal_erkennen = lambda ton: "lokal"
        W._quelle = lambda: "google"
        W._letzte_quelle = None
        W._rueckfall_gemeldet = False
        self.meldungen = []
        W.rueckfall_melder = lambda: self.meldungen.append(1)

    def tearDown(self):
        W._lokal_erkennen, W._quelle = self._lokal, self._quelle
        W.rueckfall_melder = self._melder

    def test_zu_wenig_sprache_geht_nicht_zu_google(self):
        def verboten(ton):
            raise AssertionError("an Google geschickt")
        self.assertEqual(
            W.erkennen(TON, google=verboten, sprache_sek=0.05), "lokal")
        self.assertEqual(self.meldungen, [])

    def test_genug_sprache_geht_zu_google(self):
        self.assertEqual(
            W.erkennen(TON, google=lambda t: "online", sprache_sek=1.0),
            "online")

    def test_leere_antwort_ist_kein_netzfehler(self):
        def leer(ton):
            return G.erkennen(
                ton, sender=lambda *a: json.dumps(
                    {"candidates": [{"finishReason": "STOP"}]}),
                schluessel_wert="K")
        self.assertEqual(W.erkennen(TON, google=leer, sprache_sek=1.0),
                         "lokal")
        self.assertEqual(self.meldungen, [])

    def test_finish_reason_im_fehlertext(self):
        roh = json.dumps({"candidates": [{"finishReason": "MAX_TOKENS"}]})
        self.assertEqual(G.lies_grund(roh), "MAX_TOKENS")
        self.assertEqual(G.lies_grund("{}"), "ohne Grund")
        with self.assertRaises(G.LeereAntwort) as k:
            G.erkennen(TON, sender=lambda *a: "{}", schluessel_wert="K")
        self.assertIn("ohne Grund", str(k.exception))

    def test_netz_zeit_schluessel_melden_weiter(self):
        for fehler in (OSError("weg"), TimeoutError("zeit")):
            W._rueckfall_gemeldet = False
            self.meldungen.clear()

            def kaputt(ton, f=fehler):
                return G.erkennen(
                    ton, sender=lambda *a: (_ for _ in ()).throw(f),
                    schluessel_wert="K")
            W.erkennen(TON, google=kaputt, sprache_sek=1.0)
            self.assertEqual(len(self.meldungen), 1)
        W._rueckfall_gemeldet = False
        self.meldungen.clear()
        W.erkennen(TON, sprache_sek=1.0, google=lambda t: (_ for _ in ())
                   .throw(G.GoogleFehler("kein Schluessel")))
        self.assertEqual(len(self.meldungen), 1)

    def test_anfangstext_kennt_mein_handy(self):
        self.assertIn("Ruf mein Handy an", W.ANFANGSTEXT)


class SchluesselTest(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.mkdtemp()
        self.env = os.path.join(self.ordner, ".env")

    def lesen(self):
        with open(self.env, encoding="utf-8") as f:
            return f.read()

    def test_neu_anlegen_mit_rechten_600(self):
        E.speichere_gemini_schluessel("abc123", self.env)
        self.assertEqual(self.lesen(), "GEMINI_API_KEY=abc123\n")
        if os.name == "posix":
            self.assertEqual(
                stat.S_IMODE(os.stat(self.env).st_mode), 0o600)
        self.assertTrue(E.gemini_schluessel_gesetzt(self.env))

    def test_ersetzt_nur_die_eigene_zeile(self):
        with open(self.env, "w", encoding="utf-8") as f:
            f.write("# Kommentar\nANDERES=eins\nGEMINI_API_KEY=alt\n"
                    "ZULETZT=zwei\n")
        E.speichere_gemini_schluessel("neu456", self.env)
        self.assertEqual(
            self.lesen(), "# Kommentar\nANDERES=eins\n"
                          "GEMINI_API_KEY=neu456\nZULETZT=zwei\n")
        self.assertFalse(os.path.exists(self.env + ".bak"))
        self.assertNotIn("alt", self.lesen())

    def test_leer_speichert_nichts(self):
        with self.assertRaises(ValueError):
            E.speichere_gemini_schluessel("  ", self.env)
        self.assertFalse(os.path.exists(self.env))
        self.assertFalse(E.gemini_schluessel_gesetzt(self.env))

    def test_status_gibt_nie_den_wert(self):
        E.speichere_gemini_schluessel("geheim789", self.env)
        self.assertIs(E.gemini_schluessel_gesetzt(self.env), True)


class FeldTest(unittest.TestCase):
    """Das Feld selbst: Sprechtext ohne Schluessel."""

    def test_feld_speichert_und_sagt_nur_gespeichert(self):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        import assi_feld_stimme as F
        ordner = tempfile.mkdtemp()
        env = os.path.join(ordner, ".env")
        alt = E.ENV_DATEI
        E.ENV_DATEI = env
        orig = E.speichere_gemini_schluessel
        E.speichere_gemini_schluessel = (
            lambda wert, pfad=None: orig(wert, env))
        gesagt = []
        try:
            feld = F.FeldStimme("#c4ccd6")
            feld.sagen.connect(gesagt.append)
            feld._schluessel_speichern()
            self.assertEqual(gesagt, ["Kein Schlüssel eingegeben."])
            feld.feld_schluessel.setText("topgeheim")
            feld._schluessel_speichern()
            self.assertEqual(gesagt[-1], "Schlüssel gespeichert.")
            self.assertEqual(feld.feld_schluessel.text(), "")
            feld._schluessel_sagen()
            self.assertEqual(gesagt[-1], "Schlüssel ist gesetzt.")
            self.assertFalse(any("topgeheim" in t for t in gesagt))
            self.assertEqual(feld.feld_schluessel.accessibleName(),
                             "Gemini-Schlüssel")
        finally:
            E.ENV_DATEI = alt
            E.speichere_gemini_schluessel = orig


if __name__ == "__main__":
    unittest.main()
