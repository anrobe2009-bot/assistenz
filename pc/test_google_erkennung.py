"""Tests fuer die wahlweise Spracherkennung ueber Google.

Ohne Netz, ohne Whisper-Modell, ohne Schluessel: Sender, Schluessel
und lokale Erkennung sind Attrappen. Der Schluessel hier ist erfunden.
"""

import json
import sys
import types
import unittest
import urllib.error

import numpy as np

# assi_whisper fragt beim Import die Fritzbox nach Namen; hier nicht.
_attrappe = types.ModuleType("assi_fritzbox")
_attrappe.telefonbuch_holen = lambda: {}
sys.modules.setdefault("assi_fritzbox", _attrappe)

import assi_google_erkennung as G
import assi_whisper as W

TON = np.zeros(16000, dtype=np.float32)
ANTWORT = json.dumps({"candidates": [{"content": {"parts": [
    {"text": " Wie spaet ist es "}]}}]})


class GoogleTest(unittest.TestCase):
    def test_erfolg_header_und_anfrage(self):
        gesehen = {}

        def sender(adresse, kopf, koerper, zeitlimit):
            gesehen.update(adresse=adresse, kopf=kopf,
                           koerper=json.loads(koerper),
                           zeitlimit=zeitlimit)
            return ANTWORT
        text = G.erkennen(TON, sender=sender, schluessel_wert="TESTKEY")
        self.assertEqual(text, "Wie spaet ist es")
        self.assertEqual(gesehen["kopf"]["x-goog-api-key"], "TESTKEY")
        self.assertNotIn("TESTKEY", gesehen["adresse"])
        self.assertNotIn("key=", gesehen["adresse"])
        self.assertEqual(gesehen["zeitlimit"], 8.0)
        konfig = gesehen["koerper"]["generationConfig"]
        self.assertEqual(konfig["thinkingConfig"]["thinkingBudget"], 0)
        self.assertGreaterEqual(konfig["maxOutputTokens"], 256)
        teile = gesehen["koerper"]["contents"][0]["parts"]
        self.assertEqual(teile[1]["inline_data"]["mime_type"],
                         "audio/wav")

    def test_fehlender_schluessel(self):
        with self.assertRaises(G.GoogleFehler):
            G.erkennen(TON, sender=lambda *a: ANTWORT,
                       schluessel_wert="")

    def test_netzfehler_und_leere_antwort(self):
        def netz(*a):
            raise OSError("weg")

        def http(*a):
            raise urllib.error.HTTPError("u", 403, "x", {}, None)
        for sender in (netz, http, lambda *a: "{}",
                       lambda *a: json.dumps({"candidates": [
                           {"content": {"parts": [{"text": " "}]}}]})):
            with self.assertRaises(G.GoogleFehler):
                G.erkennen(TON, sender=sender, schluessel_wert="K")

    def test_fehlertext_ohne_schluessel(self):
        def http(*a):
            raise urllib.error.HTTPError("u?key=GEHEIM", 403, "x", {},
                                         None)
        try:
            G.erkennen(TON, sender=http, schluessel_wert="GEHEIM")
        except G.GoogleFehler as fehler:
            self.assertNotIn("GEHEIM", str(fehler))


class WahlTest(unittest.TestCase):
    def setUp(self):
        self._lokal = W._lokal_erkennen
        self._quelle = W._quelle
        self._melder = W.rueckfall_melder
        W._lokal_erkennen = lambda ton: "lokal"
        W._letzte_quelle = None
        W._rueckfall_gemeldet = False
        self.meldungen = []
        W.rueckfall_melder = lambda: self.meldungen.append(1)

    def tearDown(self):
        W._lokal_erkennen = self._lokal
        W._quelle = self._quelle
        W.rueckfall_melder = self._melder

    def test_lokal_ruft_das_netz_nie(self):
        W._quelle = lambda: "lokal"

        def verboten(ton):
            raise AssertionError("Netz aufgerufen")
        self.assertEqual(W.erkennen(TON, google=verboten), "lokal")

    def test_google_erfolg(self):
        W._quelle = lambda: "google"
        self.assertEqual(W.erkennen(TON, google=lambda t: "online"),
                         "online")
        self.assertEqual(self.meldungen, [])

    def test_rueckfall_wird_nur_einmal_gemeldet(self):
        W._quelle = lambda: "google"

        def kaputt(ton):
            raise G.GoogleFehler("Netz")
        for _ in range(3):
            self.assertEqual(W.erkennen(TON, google=kaputt), "lokal")
        self.assertEqual(len(self.meldungen), 1)
        # Nach einem Erfolg und erneutem Fehler wieder melden.
        W.erkennen(TON, google=lambda t: "online")
        W.erkennen(TON, google=kaputt)
        self.assertEqual(len(self.meldungen), 2)

    def test_leere_antwort_faellt_zurueck(self):
        W._quelle = lambda: "google"

        def leer(ton):
            return G.erkennen(ton, sender=lambda *a: "{}",
                              schluessel_wert="K")
        self.assertEqual(W.erkennen(TON, google=leer), "lokal")

    def test_ja_erkennung(self):
        import assi_anruf as A
        self.assertTrue(A.klares_ja("Ja, einverstanden"))
        self.assertFalse(A.klares_ja("Nein"))
        self.assertFalse(A.klares_ja(""))


if __name__ == "__main__":
    unittest.main()
