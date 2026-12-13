"""Tests: Modellsuche, Pruefsummen und Zeitgrenzen beim Start.

Ohne Audio, ohne Netz, ohne echtes Whisper-Modell: Das Modell ist eine
kleine Attrappe aus Dateien mit bekanntem Inhalt.
"""

import hashlib
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

import assi_modelle as M
import assi_start as S


def _sha(daten):
    return hashlib.sha256(daten).hexdigest()


def attrappe_bauen(wurzel, name="small", summen=True):
    """Legt wurzel/faster-whisper-<name>/ samt PRUEFSUMMEN.txt an."""
    ordner = os.path.join(wurzel, "faster-whisper-%s" % name)
    os.makedirs(ordner)
    inhalt = {"model.bin": b"M" * 5000, "config.json": b"{}",
              "tokenizer.json": b"{\"a\": 1}", "vocabulary.txt": b"hallo\n"}
    zeilen = ["# Attrappe"]
    for datei, daten in inhalt.items():
        with open(os.path.join(ordner, datei), "wb") as f:
            f.write(daten)
        zeilen.append("%s  %d  faster-whisper-%s/%s"
                      % (_sha(daten), len(daten), name, datei))
    if summen:
        with open(os.path.join(wurzel, M.PRUEFSUMMEN), "w",
                  encoding="utf-8") as f:
            f.write("\n".join(zeilen) + "\n")
    return ordner


class Grundlage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wurzel = self.tmp.name
        patch = mock.patch.dict(os.environ, {"ASSI_MODELLE": self.wurzel})
        patch.start()
        self.addCleanup(patch.stop)
        M.vergessen()
        self.addCleanup(M.vergessen)


class ModellSuche(Grundlage):
    def test_paketordner_wird_gefunden(self):
        ordner = attrappe_bauen(self.wurzel)
        self.assertEqual(M.whisper_ordner("small"), ordner)

    def test_ohne_paketordner_kein_treffer(self):
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]):
            self.assertIsNone(M.whisper_ordner("small"))

    def test_paketordner_vor_cache(self):
        ordner = attrappe_bauen(self.wurzel)
        quelle, nur_lokal = M.whisper_quelle("small")
        self.assertEqual(quelle, ordner)
        self.assertTrue(nur_lokal)

    def test_linux_ohne_paketordner_nimmt_den_cache(self):
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]), \
                mock.patch.object(M, "ist_paket", return_value=False):
            self.assertEqual(M.whisper_quelle("small"), ("small", False))

    def test_im_paket_ohne_ordner_nie_ein_download(self):
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]), \
                mock.patch.object(M, "ist_paket", return_value=True):
            self.assertEqual(M.whisper_quelle("small"), ("small", True))

    def test_exe_ordner_steht_im_paketmodus_in_der_suche(self):
        with mock.patch.dict(os.environ, {"ASSI_MODELLE": ""}), \
                mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "_MEIPASS", "/x/_internal",
                                  create=True), \
                mock.patch.object(sys, "executable", "/x/Assistenz.exe"):
            ordner = M.basisordner()
        self.assertEqual(ordner[0], os.path.join("/x", "modelle"))
        self.assertIn(os.path.join("/x/_internal", "modelle"), ordner)


class Pruefsummen(Grundlage):
    def test_ok(self):
        ordner = attrappe_bauen(self.wurzel)
        self.assertIsNone(M.whisper_ordner_pruefen(ordner))

    def test_datei_fehlt(self):
        ordner = attrappe_bauen(self.wurzel)
        os.remove(os.path.join(ordner, "model.bin"))
        with self.assertRaises(M.ModellFehlt) as ctx:
            M.whisper_ordner_pruefen(ordner)
        self.assertIn("Das Spracherkennungsmodell fehlt", ctx.exception.ansage)
        self.assertIn("neu installieren", ctx.exception.ansage)

    def test_falsche_pruefsumme(self):
        ordner = attrappe_bauen(self.wurzel)
        with open(os.path.join(ordner, "model.bin"), "wb") as f:
            f.write(b"X" * 5000)               # gleiche Groesse, anderer Inhalt
        with self.assertRaises(M.ModellFehlt) as ctx:
            M.whisper_ordner_pruefen(ordner)
        self.assertIn("Pruefsumme", ctx.exception.detail)
        self.assertIn("beschädigt", ctx.exception.ansage)

    def test_falsche_groesse(self):
        ordner = attrappe_bauen(self.wurzel)
        with open(os.path.join(ordner, "model.bin"), "ab") as f:
            f.write(b"Z")
        with self.assertRaises(M.ModellFehlt) as ctx:
            M.whisper_ordner_pruefen(ordner)
        self.assertIn("Groesse", ctx.exception.detail)

    def test_ohne_pruefsummendatei_gilt_nicht_als_ok(self):
        ordner = attrappe_bauen(self.wurzel, summen=False)
        with self.assertRaises(M.ModellFehlt):
            M.whisper_ordner_pruefen(ordner)

    def test_quelle_wirft_bei_defektem_paket_statt_auszuweichen(self):
        ordner = attrappe_bauen(self.wurzel)
        os.remove(os.path.join(ordner, "tokenizer.json"))
        with self.assertRaises(M.ModellFehlt):
            M.whisper_quelle("small")


class ModellLaden(Grundlage):
    """assi_whisper.modell_holen nutzt den Paketordner und meldet
    ein fehlendes Modell als ModellFehlt."""

    def setUp(self):
        super().setUp()
        import assi_whisper as W
        self.W = W
        alt = W._modell
        W._modell = None
        self.addCleanup(setattr, W, "_modell", alt)
        self.aufrufe = []
        aufrufe = self.aufrufe

        class Attrappe:
            def __init__(self, quelle, **kw):
                aufrufe.append((quelle, kw))

        modul = types.ModuleType("faster_whisper")
        modul.WhisperModel = Attrappe
        patch = mock.patch.dict(sys.modules, {"faster_whisper": modul})
        patch.start()
        self.addCleanup(patch.stop)
        patch2 = mock.patch.object(W, "_modell_name", return_value="small")
        patch2.start()
        self.addCleanup(patch2.stop)

    def test_laedt_aus_dem_paketordner(self):
        ordner = attrappe_bauen(self.wurzel)
        self.W.modell_holen()
        self.assertEqual(self.aufrufe[0][0], ordner)
        self.assertTrue(self.aufrufe[0][1]["local_files_only"])

    def test_defektes_paket_ist_ein_klartextfehler(self):
        ordner = attrappe_bauen(self.wurzel)
        os.remove(os.path.join(ordner, "model.bin"))
        with self.assertRaises(M.ModellFehlt):
            self.W.modell_holen()
        self.assertEqual(self.aufrufe, [])

    def test_im_paket_ohne_modell_klartext_statt_download(self):
        def wirft(quelle, **kw):
            raise OSError("nicht im Cache")
        sys.modules["faster_whisper"].WhisperModel = wirft
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]), \
                mock.patch.object(M, "ist_paket", return_value=True):
            with self.assertRaises(M.ModellFehlt) as ctx:
                self.W.modell_holen()
        self.assertIn("fehlt", ctx.exception.ansage)

    def test_linux_ohne_paketordner_nimmt_den_namen(self):
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]), \
                mock.patch.object(M, "ist_paket", return_value=False):
            self.W.modell_holen()
        self.assertEqual(self.aufrufe[0][0], "small")
        self.assertFalse(self.aufrufe[0][1]["local_files_only"])


class Zeitgrenzen(unittest.TestCase):
    def setUp(self):
        self.gesagt = []
        self.sagen = self.gesagt.append

    def test_ok_ist_still(self):
        e = S.ausfuehren(S.Schritt("A", lambda: None, 1, "zeit", "fehler"),
                         self.sagen)
        self.assertTrue(e.ok)
        self.assertEqual(self.gesagt, [])

    def test_haengender_schritt_wird_nach_der_grenze_angesagt(self):
        halten = threading.Event()
        self.addCleanup(halten.set)
        start = time.time()
        e = S.ausfuehren(S.Schritt("A", halten.wait, 0.3,
                                   "Das dauert zu lange.", "Fehler."),
                         self.sagen)
        self.assertEqual(e.status, "zeit")
        self.assertLess(time.time() - start, 2.0)
        self.assertEqual(self.gesagt, ["Das dauert zu lange."])

    def test_fehler_mit_eigenem_satz(self):
        def wirft():
            raise M.ModellFehlt("Das Spracherkennungsmodell fehlt.", "d")
        e = S.ausfuehren(S.Schritt("A", wirft, 1, "zeit", "allgemein"),
                         self.sagen)
        self.assertEqual(e.status, "fehler")
        self.assertEqual(self.gesagt, ["Das Spracherkennungsmodell fehlt."])

    def test_fehler_ohne_eigenen_satz_nimmt_den_schrittsatz(self):
        def wirft():
            raise RuntimeError("x")
        S.ausfuehren(S.Schritt("A", wirft, 1, "zeit", "allgemein"),
                     self.sagen)
        self.assertEqual(self.gesagt, ["allgemein"])

    def test_ansage_scheitert_ohne_den_start_zu_kippen(self):
        def kaputt(text):
            raise RuntimeError("keine Stimme")
        e = S.ausfuehren(S.Schritt("A", lambda: 1 / 0, 1, "z", "f"), kaputt)
        self.assertEqual(e.status, "fehler")

    def test_gesamtlauf_bleibt_unter_der_grenze_und_sagt_alles_an(self):
        halten = threading.Event()
        self.addCleanup(halten.set)
        schritte = [
            S.Schritt("hang", halten.wait, 0.3, "Hang.", "F"),
            S.Schritt("gut", lambda: None, 1, "Z", "F"),
            S.Schritt("kaputt", lambda: 1 / 0, 1, "Z", "Kaputt."),
        ]
        start = time.time()
        erg = S.laufen_lassen(schritte, self.sagen)
        self.assertLess(time.time() - start, 2.0)
        self.assertEqual([e.status for e in erg], ["zeit", "ok", "fehler"])
        # Jeder Misserfolg wurde gesprochen, "bereit" kam nicht.
        self.assertIn("Hang.", self.gesagt)
        self.assertIn("Kaputt.", self.gesagt)
        self.assertNotIn("Ich bin bereit.", self.gesagt)
        self.assertIn("Der Start ist nur teilweise gelungen.", self.gesagt)

    def test_bereit_nur_wenn_gewuenscht(self):
        S.laufen_lassen([S.Schritt("A", lambda: None, 1, "z", "f")],
                        self.sagen, bereit_ansagen=False)
        self.assertEqual(self.gesagt, [])
        S.laufen_lassen([S.Schritt("A", lambda: None, 1, "z", "f")],
                        self.sagen, bereit_ansagen=True)
        self.assertEqual(self.gesagt[-1], "Ich bin bereit.")
        self.assertEqual(len(self.gesagt), 2)

    def test_ohne_schluessel_sagt_bereit_dass_lokal_gearbeitet_wird(self):
        S.laufen_lassen([S.Schritt("A", lambda: None, 1, "z", "f")],
                        self.sagen, bereit_ansagen=True, lokal_hinweis=True)
        self.assertIn("lokal", self.gesagt[-1])

    def test_standardschritte_haben_grenze_unter_60_und_saetze(self):
        for netz in (False, True):
            schritte = S.standard_schritte(threading.Event(), mit_netz=netz)
            namen = [s.name for s in schritte]
            for pflicht in ("Spracherkennung", "Mikrofon", "Weckwort",
                            "Einpegeln"):
                self.assertIn(pflicht, namen)
            self.assertEqual("Netz" in namen, netz)
            for s in schritte:
                self.assertLess(s.grenze, S.GESAMT_GRENZE)
                self.assertTrue(s.zeit_text.strip())
                self.assertTrue(s.fehler_text.strip())

    def test_einpegeln_wartet_auf_das_ereignis(self):
        geeicht = threading.Event()
        schritt = [s for s in S.standard_schritte(geeicht)
                   if s.name == "Einpegeln"][0]
        geeicht.set()
        e = S.ausfuehren(schritt, self.sagen)
        self.assertTrue(e.ok)

    def test_start_mit_unmoeglicher_umgebung_wirft_nicht(self):
        with mock.patch.object(S, "hat_schluessel", side_effect=RuntimeError):
            faden = S.starten(self.sagen)
            faden.join(5)
        self.assertFalse(faden.is_alive())


class BauSkript(Grundlage):
    """modell_laden.py: Sollwerte pruefen und PRUEFSUMMEN.txt schreiben."""

    def test_schreiben_und_pruefen_passen_zusammen(self):
        import modell_laden as L
        ordner = os.path.join(self.wurzel, "faster-whisper-small")
        os.makedirs(ordner)
        soll = {}
        for datei, daten in (("model.bin", b"A" * 100), ("config.json", b"{}"),
                             ("tokenizer.json", b"{}"),
                             ("vocabulary.txt", b"x")):
            with open(os.path.join(ordner, datei), "wb") as f:
                f.write(daten)
            soll[datei] = (_sha(daten), len(daten))
        self.assertEqual(L.dateien_pruefen(ordner, soll), [])
        L.pruefsummen_schreiben(self.wurzel, soll=soll)
        self.assertIsNone(M.whisper_ordner_pruefen(ordner))

    def test_abweichung_wird_gefunden(self):
        import modell_laden as L
        ordner = os.path.join(self.wurzel, "faster-whisper-small")
        os.makedirs(ordner)
        with open(os.path.join(ordner, "model.bin"), "wb") as f:
            f.write(b"B" * 10)
        soll = {"model.bin": (_sha(b"A" * 10), 10),
                "config.json": (_sha(b"{}"), 2)}
        fehler = L.dateien_pruefen(ordner, soll)
        self.assertEqual(len(fehler), 2)

    def test_revision_ist_fest_und_vollstaendig(self):
        import modell_laden as L
        self.assertRegex(L.REVISION, r"^[0-9a-f]{40}$")
        self.assertEqual(set(L.DATEIEN),
                         {"config.json", "model.bin", "tokenizer.json",
                          "vocabulary.txt"})
        for summe, groesse in L.DATEIEN.values():
            self.assertRegex(summe, r"^[0-9a-f]{64}$")
            self.assertGreater(groesse, 0)

    def test_sollwerte_stimmen_mit_dem_lokalen_cache(self):
        import glob
        import modell_laden as L
        treffer = glob.glob(os.path.expanduser(
            "~/.cache/huggingface/hub/models--Systran--faster-whisper-small"
            "/snapshots/%s" % L.REVISION))
        if not treffer:
            self.skipTest("Kein lokaler Cache dieser Revision")
        self.assertEqual(L.dateien_pruefen(treffer[0]), [])


def weckwort_attrappe_bauen(wurzel, summen=True):
    """Legt wurzel/openwakeword/ mit allen Weckwort-Dateien an und
    haengt deren Pruefsummen an wurzel/PRUEFSUMMEN.txt an."""
    ordner = os.path.join(wurzel, M.WECKWORT_UNTER)
    os.makedirs(ordner)
    zeilen = []
    for i, name in enumerate(M.weckwort_dateien()):
        daten = ("onnx-%d-%s" % (i, name)).encode() * 20
        with open(os.path.join(ordner, name), "wb") as f:
            f.write(daten)
        zeilen.append("%s  %d  %s/%s" % (_sha(daten), len(daten),
                                         M.WECKWORT_UNTER, name))
    if summen:
        with open(os.path.join(wurzel, M.PRUEFSUMMEN), "a",
                  encoding="utf-8") as f:
            f.write("\n".join(zeilen) + "\n")
    return ordner


class WeckwortSuche(Grundlage):
    """Paketordner vor Cache; im Paket nie nachladen."""

    def test_paketordner_wird_gefunden(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        self.assertEqual(M.weckwort_ordner(), ordner)

    def test_ohne_paketordner_kein_treffer(self):
        self.assertIsNone(M.weckwort_ordner())

    def test_paketordner_vor_cache(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        pfade, extra = M.weckwort_modell_args("alexa")
        self.assertEqual(pfade, [os.path.join(ordner, "alexa_v0.1.onnx")])
        self.assertEqual(extra["melspec_model_path"],
                         os.path.join(ordner, "melspectrogram.onnx"))
        self.assertEqual(extra["embedding_model_path"],
                         os.path.join(ordner, "embedding_model.onnx"))

    def test_alle_vier_weckwoerter_haben_eine_datei(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        for kennung in ("alexa", "hey_jarvis", "hey_mycroft", "hey_rhasspy"):
            pfade, _ = M.weckwort_modell_args(kennung)
            self.assertTrue(os.path.isfile(pfade[0]), kennung)
            self.assertTrue(pfade[0].startswith(ordner))

    def test_unbekannte_kennung_geht_an_den_cache(self):
        weckwort_attrappe_bauen(self.wurzel)
        self.assertEqual(M.weckwort_modell_args("mein_eigenes"), (None, {}))

    def test_linux_ohne_paketordner_nimmt_den_cache(self):
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]), \
                mock.patch.object(M, "ist_paket", return_value=False):
            self.assertEqual(M.weckwort_modell_args("alexa"), (None, {}))
            self.assertIsNone(M.weckwort_grundmodell("melspectrogram.onnx"))

    def test_im_paket_ohne_ordner_nie_ein_download(self):
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]), \
                mock.patch.object(M, "ist_paket", return_value=True):
            with self.assertRaises(M.ModellFehlt) as ctx:
                M.weckwort_modell_args("alexa")
        self.assertEqual(ctx.exception.ansage, WECKWORT_FEHLT)

    def test_grundmodell_kommt_aus_dem_paket(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        self.assertEqual(M.weckwort_grundmodell("embedding_model.onnx"),
                         os.path.join(ordner, "embedding_model.onnx"))


WECKWORT_FEHLT = "Ein Weckwort-Modell fehlt. Bitte Assistenz neu installieren."
WECKWORT_DEFEKT = ("Ein Weckwort-Modell ist beschädigt. "
                   "Bitte Assistenz neu installieren.")


class WeckwortPruefsummen(Grundlage):
    def test_ok(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        self.assertIsNone(M.weckwort_ordner_pruefen(ordner))
        self.assertEqual(M.weckwort_paket(), ordner)

    def test_datei_fehlt(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        os.remove(os.path.join(ordner, "hey_jarvis_v0.1.onnx"))
        with self.assertRaises(M.ModellFehlt) as ctx:
            M.weckwort_paket()
        self.assertEqual(ctx.exception.ansage, WECKWORT_FEHLT)
        self.assertIn("hey_jarvis_v0.1.onnx", ctx.exception.detail)

    def test_grundmodell_fehlt(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        os.remove(os.path.join(ordner, "melspectrogram.onnx"))
        with self.assertRaises(M.ModellFehlt) as ctx:
            M.weckwort_paket()
        self.assertEqual(ctx.exception.ansage, WECKWORT_FEHLT)

    def test_falsche_pruefsumme(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        pfad = os.path.join(ordner, "alexa_v0.1.onnx")
        groesse = os.path.getsize(pfad)
        with open(pfad, "wb") as f:
            f.write(b"X" * groesse)          # gleiche Groesse, anderer Inhalt
        with self.assertRaises(M.ModellFehlt) as ctx:
            M.weckwort_paket()
        self.assertEqual(ctx.exception.ansage, WECKWORT_DEFEKT)
        self.assertIn("Pruefsumme", ctx.exception.detail)

    def test_falsche_groesse(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        with open(os.path.join(ordner, "alexa_v0.1.onnx"), "ab") as f:
            f.write(b"mehr")
        with self.assertRaises(M.ModellFehlt) as ctx:
            M.weckwort_paket()
        self.assertEqual(ctx.exception.ansage, WECKWORT_DEFEKT)
        self.assertIn("Groesse", ctx.exception.detail)

    def test_ohne_pruefsummendatei_gilt_nicht_als_ok(self):
        ordner = weckwort_attrappe_bauen(self.wurzel, summen=False)
        with self.assertRaises(M.ModellFehlt) as ctx:
            M.weckwort_ordner_pruefen(ordner)
        self.assertEqual(ctx.exception.ansage, WECKWORT_DEFEKT)

    def test_whisper_und_weckwort_teilen_sich_die_summendatei(self):
        attrappe_bauen(self.wurzel)
        ordner = weckwort_attrappe_bauen(self.wurzel)
        self.assertIsNone(M.weckwort_ordner_pruefen(ordner))
        self.assertIsNone(M.whisper_ordner_pruefen(
            os.path.join(self.wurzel, "faster-whisper-small")))

    def test_fehler_steht_im_log(self):
        ordner = weckwort_attrappe_bauen(self.wurzel)
        os.remove(os.path.join(ordner, "alexa_v0.1.onnx"))
        # log() direkt abfangen: andere Tests schalten das Logging um.
        with mock.patch.object(M, "log") as protokoll:
            with self.assertRaises(M.ModellFehlt):
                M.weckwort_paket()
        self.assertTrue(any("alexa_v0.1.onnx" in str(a.args[0])
                            and a.args[1:] == ("error",)
                            for a in protokoll.call_args_list))

    def test_pruefung_von_aussen_main(self):
        attrappe_bauen(self.wurzel)
        with mock.patch("builtins.print"):
            self.assertEqual(M.main(["x", self.wurzel]), 0)
            self.assertEqual(M.main(["x", self.wurzel, "--weckwort"]), 1)
            ordner = weckwort_attrappe_bauen(self.wurzel)
            self.assertEqual(M.main(["x", self.wurzel, "--weckwort"]), 0)
            os.remove(os.path.join(ordner, "alexa_v0.1.onnx"))
            self.assertEqual(M.main(["x", self.wurzel]), 1)


class WeckwortAnsage(Grundlage):
    """Fehlendes oder defektes Weckwort-Modell wird gesprochen und
    steht im Log."""

    def setUp(self):
        super().setUp()
        self.gesagt = []

    def sagen(self, text):
        self.gesagt.append(text)

    def test_startschritt_sagt_den_klartext_satz(self):
        def wirft():
            raise M.ModellFehlt(WECKWORT_FEHLT, "Datei fehlt: x")
        attrappe = types.ModuleType("assi_oww")
        attrappe.modell_holen = wirft
        with mock.patch.dict(sys.modules, {"assi_oww": attrappe}):
            schritt = [s for s in S.standard_schritte()
                       if s.name == "Weckwort"][0]
            with mock.patch.object(S, "log") as protokoll:
                e = S.ausfuehren(schritt, self.sagen)
        self.assertEqual(e.status, "fehler")
        self.assertEqual(self.gesagt, [WECKWORT_FEHLT])
        self.assertTrue(any("Datei fehlt: x" in str(a.args[0])
                            and a.args[1:] == ("error",)
                            for a in protokoll.call_args_list))

    def test_echtes_paket_ohne_modell_wird_gesprochen(self):
        """Von der Suche bis zur Ansage, ohne Attrappe fuer das Modul."""
        import assi_oww as OWW
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]), \
                mock.patch.object(M, "ist_paket", return_value=True), \
                mock.patch.object(OWW.EINST, "weckwort_konfig",
                                  return_value={"art": "fest", "name": "Alexa"}), \
                mock.patch.object(OWW.EINST, "festes_weckwort_modell",
                                  return_value="alexa"), \
                mock.patch.dict(OWW._feste_modelle, clear=True):
            schritt = [s for s in S.standard_schritte()
                       if s.name == "Weckwort"][0]
            e = S.ausfuehren(schritt, self.sagen)
        self.assertEqual(e.status, "fehler")
        self.assertEqual(self.gesagt, [WECKWORT_FEHLT])

    def test_defektes_modell_sagt_beschaedigt(self):
        import assi_oww as OWW
        ordner = weckwort_attrappe_bauen(self.wurzel)
        with open(os.path.join(ordner, "alexa_v0.1.onnx"), "ab") as f:
            f.write(b"x")
        with mock.patch.object(OWW.EINST, "weckwort_konfig",
                               return_value={"art": "fest", "name": "Alexa"}), \
                mock.patch.object(OWW.EINST, "festes_weckwort_modell",
                                  return_value="alexa"), \
                mock.patch.dict(OWW._feste_modelle, clear=True):
            schritt = [s for s in S.standard_schritte()
                       if s.name == "Weckwort"][0]
            e = S.ausfuehren(schritt, self.sagen)
        self.assertEqual(e.status, "fehler")
        self.assertEqual(self.gesagt, [WECKWORT_DEFEKT])


class WeckwortLaden(Grundlage):
    """assi_oww und assi_anlernen geben dem Modell die Paketpfade."""

    def setUp(self):
        super().setUp()
        self.aufrufe = []
        aufrufe = self.aufrufe

        class Attrappe:
            def __init__(self, **kw):
                aufrufe.append(kw)

        modul = types.ModuleType("openwakeword.model")
        modul.Model = Attrappe
        patch = mock.patch.dict(sys.modules, {"openwakeword.model": modul})
        patch.start()
        self.addCleanup(patch.stop)

    def test_festes_modell_aus_dem_paketordner(self):
        import assi_oww as OWW
        ordner = weckwort_attrappe_bauen(self.wurzel)
        with mock.patch.dict(OWW._feste_modelle, clear=True), \
                mock.patch.object(OWW, "modelle_sichern") as sichern:
            OWW._festes_modell_holen("hey_jarvis")
        sichern.assert_not_called()          # kein Nachladen
        kw = self.aufrufe[0]
        self.assertEqual(kw["wakeword_models"],
                         [os.path.join(ordner, "hey_jarvis_v0.1.onnx")])
        self.assertEqual(kw["inference_framework"], "onnx")
        self.assertEqual(kw["melspec_model_path"],
                         os.path.join(ordner, "melspectrogram.onnx"))

    def test_linux_ohne_paketordner_wie_bisher(self):
        import assi_oww as OWW
        with mock.patch.object(M, "basisordner", return_value=[self.wurzel]), \
                mock.patch.object(M, "ist_paket", return_value=False), \
                mock.patch.dict(OWW._feste_modelle, clear=True), \
                mock.patch.object(OWW, "modelle_sichern") as sichern:
            OWW._festes_modell_holen("alexa")
        sichern.assert_called_once_with(["alexa"])
        self.assertEqual(self.aufrufe[0]["wakeword_models"], ["alexa"])
        self.assertNotIn("melspec_model_path", self.aufrufe[0])

    def test_defektes_paket_laedt_nichts(self):
        import assi_oww as OWW
        ordner = weckwort_attrappe_bauen(self.wurzel)
        os.remove(os.path.join(ordner, "embedding_model.onnx"))
        with mock.patch.dict(OWW._feste_modelle, clear=True), \
                mock.patch.object(OWW, "modelle_sichern") as sichern:
            with self.assertRaises(M.ModellFehlt):
                OWW._festes_modell_holen("alexa")
        sichern.assert_not_called()
        self.assertEqual(self.aufrufe, [])

    def test_anlernen_nimmt_den_paketordner(self):
        import assi_anlernen as A
        import assi_oww as OWW
        ordner = weckwort_attrappe_bauen(self.wurzel)
        with mock.patch.object(OWW, "_gewaehlt", return_value="alexa"), \
                mock.patch.object(OWW, "modelle_sichern") as sichern:
            A.OwwMerkmale()
        sichern.assert_not_called()
        self.assertEqual(self.aufrufe[0]["wakeword_models"],
                         [os.path.join(ordner, "alexa_v0.1.onnx")])

    def test_freies_weckwort_nimmt_die_grundmodelle_aus_dem_paket(self):
        import assi_weckwort_frei as F
        ordner = weckwort_attrappe_bauen(self.wurzel)
        pfade = []

        class Sitzung:
            def __init__(self, pfad, **kw):
                pfade.append(pfad)

        modul = types.ModuleType("onnxruntime")
        modul.SessionOptions = lambda: types.SimpleNamespace()
        modul.InferenceSession = Sitzung
        F._sitzungen.cache_clear()
        self.addCleanup(F._sitzungen.cache_clear)
        with mock.patch.dict(sys.modules, {"onnxruntime": modul}):
            F._sitzungen()
        self.assertEqual(pfade, [os.path.join(ordner, "melspectrogram.onnx"),
                                 os.path.join(ordner, "embedding_model.onnx")])


class WeckwortBau(Grundlage):
    """modell_laden.py: Sollwerte, PRUEFSUMMEN.txt, Quelle."""

    def test_sollwerte_decken_alle_pflichtdateien(self):
        import modell_laden as L
        self.assertEqual(sorted(L.WECKWORT_DATEIEN), sorted(M.weckwort_dateien()))
        for summe, groesse in L.WECKWORT_DATEIEN.values():
            self.assertRegex(summe, r"^[0-9a-f]{64}$")
            self.assertGreater(groesse, 0)

    def test_quelle_ist_die_feste_veroeffentlichung(self):
        import modell_laden as L
        self.assertIn("/releases/download/v0.5.1/", L.WECKWORT_QUELLE)

    def test_anhaengen_erhaelt_whisper_und_ersetzt_alte_zeilen(self):
        import modell_laden as L
        attrappe_bauen(self.wurzel)
        soll = {n: (_sha(n.encode()), len(n)) for n in M.weckwort_dateien()}
        L.weckwort_pruefsummen_anhaengen(self.wurzel, soll)
        L.weckwort_pruefsummen_anhaengen(self.wurzel, soll)    # zweimal
        summen = M.pruefsummen_lesen(self.wurzel)
        self.assertEqual(len([k for k in summen
                              if k.startswith("openwakeword/")]),
                         len(soll))
        self.assertTrue(any(k.startswith("faster-whisper-small/")
                            for k in summen))
        with open(os.path.join(self.wurzel, M.PRUEFSUMMEN),
                  encoding="utf-8") as f:
            self.assertEqual(f.read().count("# openWakeWord"), 1)

    def test_geschriebene_summen_passen_zur_laufzeitpruefung(self):
        import modell_laden as L
        ordner = os.path.join(self.wurzel, M.WECKWORT_UNTER)
        os.makedirs(ordner)
        soll = {}
        for n in M.weckwort_dateien():
            with open(os.path.join(ordner, n), "wb") as f:
                f.write(n.encode() * 3)
            soll[n] = (_sha(n.encode() * 3), len(n) * 3)
        self.assertEqual(L.dateien_pruefen(ordner, soll), [])
        L.weckwort_pruefsummen_anhaengen(self.wurzel, soll)
        self.assertIsNone(M.weckwort_ordner_pruefen(ordner))

    def test_abweichung_im_bau_wird_gefunden(self):
        import modell_laden as L
        ordner = os.path.join(self.wurzel, M.WECKWORT_UNTER)
        os.makedirs(ordner)
        with open(os.path.join(ordner, "alexa_v0.1.onnx"), "wb") as f:
            f.write(b"kaputt")
        fehler = L.dateien_pruefen(ordner, L.WECKWORT_DATEIEN)
        self.assertEqual(len(fehler), len(L.WECKWORT_DATEIEN))

    def test_sollwerte_stimmen_mit_dem_lokalen_cache(self):
        import modell_laden as L
        import openwakeword
        cache = os.path.join(os.path.dirname(openwakeword.__file__),
                             "resources", "models")
        vorhanden = {n: v for n, v in L.WECKWORT_DATEIEN.items()
                     if os.path.isfile(os.path.join(cache, n))}
        if not vorhanden:
            self.skipTest("Kein lokaler Cache der Weckwort-Modelle")
        self.assertEqual(L.dateien_pruefen(cache, vorhanden), [])


if __name__ == "__main__":
    unittest.main()
