"""Tests: Einkaufszettel per Sprache und "Welche Quelle?".

Ohne HAUSGEMACHT, ohne Netz, ohne Ton: Eingangsordner und Antworten
sind Attrappen.
"""

import json
import logging
import os
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

import assi_einkauf as E
import assi_werkzeug_suche as S


class ErkennenTest(unittest.TestCase):
    def setUp(self):
        # Des Benutzers echtes Weckwort steht nicht in einstellungen.json der Tests.
        import testhilfe
        testhilfe.isoliere(self)

    def test_befehle(self):
        for satz in ("Alexa, trag Blumenkohl in den Einkaufszettel ein",
                     "setz Milch auf die Einkaufsliste",
                     "schreib Eier auf den Einkaufszettel"):
            self.assertTrue(E.ist_einkaufsbefehl(satz), satz)

    def test_alle_zettel_saetze_werden_behandelt(self):
        for satz in ("was steht auf dem Einkaufszettel",
                     "lösch Milch vom Einkaufszettel",
                     "lies den Einkaufszettel vor",
                     "Milch auf den Einkaufszettel"):
            self.assertTrue(E.ist_einkaufsbefehl(satz), satz)
        self.assertFalse(E.ist_einkaufsbefehl("trag Milch ein"))

    def test_ein_artikel(self):
        p = E.lies("Alexa, trag Blumenkohl in den Einkaufszettel ein")
        self.assertEqual([x["artikel"] for x in p], ["Blumenkohl"])

    def test_mehrere(self):
        p = E.lies("trag Milch, Eier und Butter auf den Einkaufszettel")
        self.assertEqual([x["artikel"] for x in p],
                         ["Milch", "Eier", "Butter"])

    def test_mengen_und_markt(self):
        p = E.lies("setz zwei Liter Milch und 3 Äpfel auf den "
                   "Einkaufszettel bei Rewe")
        self.assertEqual(p[0], {"artikel": "Milch", "menge": "2 Liter",
                                "markt": "Rewe"})
        self.assertEqual(p[1]["menge"], "3")
        self.assertEqual(p[1]["markt"], "Rewe")

    def test_eintragen_am_satzende_und_dezimalmenge(self):
        satz = "1,5 Liter Milch auf den Einkaufszettel eintragen"
        self.assertEqual(E.einkaufsaktion(satz), "eintragen")
        self.assertEqual(E.lies(satz),
                         [{"artikel": "Milch", "menge": "1.5 Liter",
                           "markt": ""}])

    def test_hoechstens_fuenfzehn(self):
        satz = "trag " + ", ".join("Ding%d" % i for i in range(30)) \
            + " auf den Einkaufszettel"
        self.assertEqual(len(E.lies(satz)), 15)


class _Haus(threading.Thread):
    """Attrappe von HAUSGEMACHT: beantwortet Anfragen im Ordner."""

    def __init__(self, ordner, antwort):
        super().__init__(daemon=True)
        self.ordner = ordner
        self.antwort = antwort
        self.gesehen = []
        self.halt = False

    def run(self):
        while not self.halt:
            for n in os.listdir(self.ordner):
                if n.startswith("anfrage_") and n.endswith(".json"):
                    pfad = os.path.join(self.ordner, n)
                    with open(pfad, encoding="utf-8") as f:
                        inhalt = json.load(f)
                    self.gesehen.append(inhalt)
                    os.remove(pfad)
                    k = n[len("anfrage_"):-5]
                    with open(os.path.join(self.ordner,
                                           "antwort_%s.json" % k),
                              "w", encoding="utf-8") as f:
                        json.dump(self.antwort(inhalt), f)
            time.sleep(0.02)


class WegTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        datenordner = mock.patch.object(
            E.assi_plattform, "datenordner", return_value=self.t.name)
        datenordner.start()
        self.addCleanup(datenordner.stop)
        import testhilfe
        testhilfe.logger_aktiv(self)   # test_artikel_nie_im_log liest das Protokoll
        # Zustimmung zur Kopplung gespeichert (ohne Ja gilt Nein).
        datei = os.path.join(self.t.name, "einstellungen.json")
        with open(datei, "w", encoding="utf-8") as ziel:
            json.dump({"einkauf": {"hausgemacht": "ja"}}, ziel)
        einstellungen = mock.patch.object(
            E.EINSTELLUNGEN, "EINSTELLUNGEN_DATEI", datei)
        einstellungen.start()
        self.addCleanup(einstellungen.stop)
        self.ordner = os.path.join(self.t.name, "einkauf_eingang")
        os.makedirs(self.ordner)

    def _haus(self, antwort):
        h = _Haus(self.ordner, antwort)
        h.start()
        self.addCleanup(h.join, 1)
        self.addCleanup(setattr, h, "halt", True)
        return h

    def test_hinzufuegen_ueber_dateien(self):
        h = self._haus(lambda a: {"ok": True, "code": "ok", "text": "x"})
        a = E.hinzufuegen({"artikel": "Milch", "menge": "2 Liter",
                           "markt": "Rewe"}, ordner=self.ordner,
                          frist=3, takt=0.02)
        self.assertTrue(a["ok"])
        gesehen = dict(h.gesehen[0])
        self.assertTrue(gesehen.pop("vorgangs_id").startswith("pc_"))
        self.assertEqual(gesehen, {"artikel": "Milch",
                                   "menge": "2 Liter", "markt": "Rewe"})
        self.assertEqual(os.listdir(self.ordner), [])

    def test_ohne_ordner_oder_antwort_ist_none(self):
        self.assertIsNone(E.hinzufuegen(
            {"artikel": "Milch"},
            ordner=os.path.join(self.t.name, "gibtsnicht"), frist=0.1))
        self.assertIsNone(E.hinzufuegen({"artikel": "Milch"},
                                        ordner=self.ordner, frist=0.2,
                                        takt=0.02))
        self.assertEqual(os.listdir(self.ordner), [])

    def test_satz_mehrere_ok(self):
        self._haus(lambda a: {"ok": True, "code": "ok", "text": "x"})
        sender = lambda p: E.hinzufuegen(p, ordner=self.ordner,
                                         frist=3, takt=0.02)
        antwort = E.einkaufszettel_befehl(
            "trag Milch, Eier und Butter auf den Einkaufszettel",
            sender, ordner=self.t.name)
        self.assertEqual(
            antwort,
            "Milch steht auf dem Einkaufszettel. "
            "Eier steht auf dem Einkaufszettel. "
            "Butter steht auf dem Einkaufszettel.")

    def test_mehrere_dateiantworten_mit_teilerfolg(self):
        def antwort(anfrage):
            if anfrage["artikel"] == "Brot":
                return {"ok": False, "text": "Brot steht auf dem Einkaufszettel."}
            return {"ok": True, "markt": "Rewe"}

        haus = self._haus(antwort)
        with mock.patch.object(E, "_prozess_laeuft", return_value=True):
            text = E.einkaufszettel_befehl(
                "Milch, Brot und Käse auf den Einkaufszettel",
                eingangsordner_pfad=self.ordner)
        self.assertEqual(text,
                         "Milch steht auf dem Einkaufszettel bei Rewe. "
                         "Ich kann Brot nicht eintragen. "
                         "Käse steht auf dem Einkaufszettel bei Rewe.")
        self.assertEqual([a["artikel"] for a in haus.gesehen],
                         ["Milch", "Brot", "Käse"])
        self.assertEqual(os.listdir(self.ordner), [])

    def test_ein_artikel_antwort(self):
        antwort = E.einkaufszettel_befehl(
            "Alexa, trag Blumenkohl in den Einkaufszettel ein",
            lambda p: {"ok": True, "code": "ok", "text": ""},
            ordner=self.t.name)
        self.assertEqual(antwort,
                         "Blumenkohl steht auf dem Einkaufszettel.")

    def test_zusammengefasst(self):
        antwort = E.einkaufszettel_befehl(
            "trag Milch auf den Einkaufszettel",
            lambda p: {"ok": True, "code": "ok_zusammengefasst",
                       "text": ""}, ordner=self.t.name)
        self.assertEqual(antwort, "Milch steht auf dem Einkaufszettel.")
        self.assertNotIn("schon drauf", antwort)

    def test_haus_laeuft_nicht(self):
        antwort = E.einkaufszettel_befehl(
            "trag Milch auf den Einkaufszettel", lambda p: None,
            ordner=self.t.name)
        self.assertEqual(antwort, E.TEXT_NICHT_DA.format(artikel="Milch"))
        self.assertIn("habe ich lokal gemerkt", antwort)
        self.assertIn("Milch", antwort)

    def test_fehlertext_aus_haus(self):
        antwort = E.einkaufszettel_befehl(
            "trag Milch auf den Einkaufszettel bei Penny",
            lambda p: {"ok": False, "code": "fehler_markt_unbekannt",
                       "text": "Den Markt Penny gibt es nicht."},
            ordner=self.t.name)
        self.assertEqual(antwort, "Ich kann Milch nicht eintragen. Den Markt Penny gibt es nicht.")

    def test_kein_einkaufsbefehl_ist_none(self):
        self.assertIsNone(E.einkaufszettel_befehl("wie spät ist es"))

    def test_artikel_nie_im_log(self):
        gesammelt = []

        class Sammler(logging.Handler):
            def emit(self, rec):
                gesammelt.append(rec.getMessage())
        h = Sammler()
        logging.getLogger("assistenz").addHandler(h)
        logging.getLogger("assistenz").setLevel(logging.DEBUG)
        self.addCleanup(logging.getLogger("assistenz").removeHandler, h)
        E.einkaufszettel_befehl(
            "trag Blumenkohl auf den Einkaufszettel bei Rewe",
            lambda p: None, ordner=self.t.name)
        E.einkaufszettel_befehl(
            "trag Blumenkohl auf den Einkaufszettel bei Rewe",
            lambda p: {"ok": True, "code": "ok", "text": ""},
            ordner=self.t.name)
        self.assertTrue(gesammelt)
        for z in gesammelt:
            self.assertNotIn("Blumenkohl", z)
            self.assertNotIn("Rewe", z)

    def test_eingangsordner_fehlt_gibt_none(self):
        alt = os.environ.get("HOME"), os.environ.get("APPDATA")
        os.environ["HOME"] = self.t.name
        os.environ.pop("APPDATA", None)
        try:
            self.assertIsNone(E.eingangsordner())
        finally:
            os.environ["HOME"] = alt[0]
            if alt[1] is not None:
                os.environ["APPDATA"] = alt[1]


class QuelleTest(unittest.TestCase):
    def setUp(self):
        import testhilfe
        testhilfe.isoliere(self)
        S.quellen_leeren()
        self.addCleanup(S.quellen_leeren)

    def _antwort(self, *paare):
        return {"candidates": [{"groundingMetadata": {
            "groundingChunks": [
                {"web": {"uri": u, "title": t}} for u, t in paare]}}]}

    def test_ohne_suche_keine_quelle(self):
        self.assertEqual(S.quelle_sagen(), "Dazu habe ich keine Quelle.")

    def test_eine_quelle_titel_domain(self):
        S.quellen_merken(self._antwort(
            ("https://vertexaisearch.cloud.google.com/x/abc",
             "tagesschau.de")))
        self.assertEqual(S.quelle_sagen(),
                         "Die Quelle ist tagesschau.de.")

    def test_adresse_wenn_titel_ein_satz(self):
        S.quellen_merken(self._antwort(
            ("https://www.wdr.de/nachrichten/a.html",
             "Das ist ein langer Titel der Seite")))
        self.assertEqual(S.quelle_sagen(), "Die Quelle ist wdr.de.")

    def test_mehrere_hoechstens_drei_ohne_doppelte(self):
        S.quellen_merken(self._antwort(
            ("", "a.de"), ("", "b.de"), ("", "a.de"), ("", "c.de"),
            ("", "d.de")))
        self.assertEqual(S.quelle_sagen(),
                         "Die Quellen sind a.de, b.de und c.de.")

    def test_keine_adresse_im_satz(self):
        S.quellen_merken(self._antwort(("https://www.wdr.de/a?b=1", "")))
        self.assertNotIn("http", S.quelle_sagen())
        self.assertNotIn("/", S.quelle_sagen())

    def test_erkennung(self):
        for satz in ("Welche Quelle?", "welche Quellen", "Alexa, welche "
                     "Quelle?", "Woher weißt du das?", "Quelle"):
            self.assertTrue(S.ist_quellenfrage(satz), satz)
        for satz in ("Welche Quelle hat der Sender Radio Köln",
                     "wie wird das Wetter"):
            self.assertFalse(S.ist_quellenfrage(satz), satz)

    def test_leeren(self):
        S.quellen_merken(self._antwort(("", "a.de")))
        S.quellen_leeren()
        self.assertEqual(S.quelle_sagen(), "Dazu habe ich keine Quelle.")


class AnbindungTest(unittest.TestCase):
    """Der feste Weg in assi.py, mit Attrappe statt Fenster."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        datenordner = mock.patch.object(
            E.assi_plattform, "datenordner", return_value=self.t.name)
        datenordner.start()
        self.addCleanup(datenordner.stop)
        # Der Weg zu HAUSGEMACHT gilt nur mit gespeichertem Ja.
        import testhilfe
        testhilfe.isoliere(self, {"einkauf": {"hausgemacht": "ja"}})

    def _lisa(self):
        import assi
        gesagt, fertig = [], []
        d = types.SimpleNamespace(_letzte_war_wetter=True)
        d._radio_sagen = gesagt.append
        d._einkauf_fertig = types.SimpleNamespace(emit=fertig.append)
        d._einkauf_quelle_befehl = types.MethodType(
            assi.Lisa._einkauf_quelle_befehl, d)
        return d, gesagt, fertig

    def test_einkauf_laeuft_im_faden_und_meldet(self):
        d, gesagt, fertig = self._lisa()
        eingang = os.path.join(self.t.name, "einkauf_eingang")
        os.mkdir(eingang)
        with mock.patch.object(E, "eingangsordner", return_value=eingang), \
                mock.patch.object(E, "_prozess_laeuft", return_value=True), \
                mock.patch.object(E, "hinzufuegen", return_value={"ok": True}):
            self.assertTrue(d._einkauf_quelle_befehl(
                "Alexa, Gekochter Schinken auf den Einkaufszettel"))
            for _ in range(100):
                if fertig:
                    break
                time.sleep(0.02)
        self.assertEqual(fertig,
                         ["Gekochter Schinken steht auf dem Einkaufszettel."])

    def test_quelle_wird_gesagt(self):
        d, gesagt, fertig = self._lisa()
        S.quellen_leeren()
        self.addCleanup(S.quellen_leeren)
        S.quellen_merken({"candidates": [{"groundingMetadata": {
            "groundingChunks": [{"web": {"uri": "", "title": "wdr.de"}}]}}]})
        self.assertTrue(d._einkauf_quelle_befehl("Welche Quelle?"))
        self.assertEqual(gesagt, ["Die Quelle ist wdr.de."])

    def test_anderer_satz_bleibt_unberuehrt(self):
        d, gesagt, fertig = self._lisa()
        self.assertFalse(d._einkauf_quelle_befehl("wie wird das Wetter"))
        self.assertEqual((gesagt, fertig), ([], []))

    def test_befehl_steht_vor_dem_modell(self):
        import inspect
        import assi
        q = inspect.getsource(assi.Lisa._bearbeiten)
        self.assertLess(q.index("_einkauf_quelle_befehl(self, text)"),
                        q.index("self._fuehrer_starten(text)"))


if __name__ == "__main__":
    unittest.main()
