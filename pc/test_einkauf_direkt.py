"""Direkte Einkaufsübergabe und offene lokale Artikel."""

import importlib
import json
import os
import tempfile
import time
import types
import unittest
from unittest import mock

import assi_einkauf as E


class DirekterEinkaufTest(unittest.TestCase):
    def setUp(self):
        import testhilfe
        testhilfe.logger_aktiv(self)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.daten = os.path.join(self.temp.name, "daten")
        self.eingang = os.path.join(self.temp.name, "einkauf_eingang")
        os.makedirs(self.daten)
        os.makedirs(self.eingang)
        self.liste = os.path.join(self.temp.name, "einkauf_liste.json")
        self.fehlende_liste = os.path.join(self.temp.name, "fehlt.json")
        einstellungen = mock.patch.object(
            E.EINSTELLUNGEN, "EINSTELLUNGEN_DATEI",
            os.path.join(self.temp.name, "einstellungen.json"))
        einstellungen.start()
        self.addCleanup(einstellungen.stop)
        # Bestehende Installation: Kopplung an HAUSGEMACHT ist zugestimmt.
        with open(E.EINSTELLUNGEN.EINSTELLUNGEN_DATEI, "w",
                  encoding="utf-8") as datei:
            json.dump({"einkauf": {"hausgemacht": "ja"}}, datei)
        datenordner = mock.patch.object(
            E.assi_plattform, "datenordner", return_value=self.daten)
        datenordner.start()
        self.addCleanup(datenordner.stop)

    def _offen(self):
        return E._offene_laden(E.offene_liste_pfad(self.daten))

    def _autostart_einschalten(self):
        E.EINSTELLUNGEN.speichere_einstellungen(
            {"freigaben": {"hausgemacht_autostart": True},
             "einkauf": {"hausgemacht": "ja"}})

    def test_autostart_wartet_auf_eingang_und_dateiantwort(self):
        self._autostart_einschalten()
        os.rmdir(self.eingang)
        ansage = mock.Mock()
        zeit = 0.0
        gesehen = []

        def warten(sekunden):
            nonlocal zeit
            zeit += sekunden
            if zeit == 2:
                os.mkdir(self.eingang)
            elif zeit == 4:
                anfrage, = os.listdir(self.eingang)
                with open(os.path.join(self.eingang, anfrage),
                          encoding="utf-8") as datei:
                    gesehen.append(json.load(datei)["artikel"])
                antwort = anfrage.replace("anfrage_", "antwort_", 1)
                with open(os.path.join(self.eingang, antwort), "w",
                          encoding="utf-8") as datei:
                    json.dump({"ok": True}, datei)

        with mock.patch.object(E.subprocess, "Popen") as start, \
                mock.patch.object(E, "_prozess_laeuft", side_effect=lambda: zeit >= 2), \
                mock.patch.object(E, "eingangsordner", side_effect=lambda: (
                    self.eingang if os.path.isdir(self.eingang) else None)), \
                mock.patch.object(E.time, "monotonic", side_effect=lambda: zeit), \
                mock.patch.object(E.time, "sleep", side_effect=warten) as pause:
            antwort = E.einkaufszettel_befehl(
                "Milch auf den Einkaufszettel", startansage=ansage)

        self.assertEqual(antwort, "Milch steht auf dem Einkaufszettel.")
        self.assertEqual(gesehen, ["Milch"])
        self.assertEqual(os.listdir(self.eingang), [])
        self.assertEqual(pause.call_args_list, [mock.call(2), mock.call(2)])
        ansage.assert_called_once_with("Ich starte HAUSGEMACHT, einen Moment.")
        start.assert_called_once_with(
            E.HAUSGEMACHT_STARTBEFEHL, start_new_session=True,
            stdin=E.subprocess.DEVNULL, stdout=E.subprocess.DEVNULL,
            stderr=E.subprocess.DEVNULL)

    def test_autostart_startfehler_speichert_lokal(self):
        self._autostart_einschalten()
        ansage = mock.Mock()
        with mock.patch.object(E, "_prozess_laeuft", return_value=False), \
                mock.patch.object(E.subprocess, "Popen",
                                  side_effect=FileNotFoundError) as start:
            antwort = E.eintragen([self._posten()],
                                  eingangsordner_pfad=self.eingang,
                                  startansage=ansage)
        start.assert_called_once()
        ansage.assert_called_once_with(E.TEXT_START)
        self.assertEqual(antwort, E.TEXT_NICHT_DA.format(artikel="Milch"))
        self.assertEqual(os.listdir(self.eingang), [])

    def test_autostart_ohne_antwort_endet_nach_20_sekunden(self):
        self._autostart_einschalten()
        zeit = 0.0

        def warten(sekunden):
            nonlocal zeit
            zeit += sekunden

        with mock.patch.object(E.subprocess, "Popen") as start, \
                mock.patch.object(E, "_prozess_laeuft",
                                  side_effect=lambda: zeit >= 4), \
                mock.patch.object(E.time, "monotonic", side_effect=lambda: zeit), \
                mock.patch.object(E.time, "sleep", side_effect=warten) as pause:
            antwort = E.eintragen([self._posten(), self._posten("Eier")],
                                  eingangsordner_pfad=self.eingang)
        start.assert_called_once()
        self.assertEqual(zeit, 20)
        self.assertEqual(pause.call_args_list, [mock.call(2)] * 10)
        for artikel in ("Milch", "Eier"):
            self.assertIn(E.TEXT_NICHT_DA.format(artikel=artikel), antwort)
        self.assertEqual(len(os.listdir(self.eingang)), 1)
        self.assertEqual([p["artikel"] for p in self._offen()], ["Milch", "Eier"])

    def test_autostart_standardmaessig_aus(self):
        ansage = mock.Mock()
        with mock.patch.object(E, "_prozess_laeuft", return_value=False), \
                mock.patch.object(E.subprocess, "Popen") as start:
            antwort = E.eintragen([self._posten()],
                                  eingangsordner_pfad=self.eingang,
                                  startansage=ansage)
        start.assert_not_called()
        ansage.assert_not_called()
        self.assertEqual(antwort, E.TEXT_NICHT_DA.format(artikel="Milch"))

    def _posten(self, artikel="Milch", menge="", markt="Rewe"):
        return {"artikel": artikel, "menge": menge, "markt": markt}

    def _liste_schreiben(self, posten):
        with open(self.liste, "w", encoding="utf-8") as datei:
            json.dump(posten, datei, ensure_ascii=False)

    def test_haus_aus_fehlender_ordner_speichert_sofort(self):
        fehlt = os.path.join(self.temp.name, "kein_eingang")
        start = time.monotonic()
        with mock.patch.object(E, "_prozess_laeuft") as prozess:
            antwort = E.einkaufszettel_befehl(
                "setz zwei Liter Milch auf den Einkaufszettel bei Rewe",
                ordner=self.daten, eingangsordner_pfad=fehlt)
        self.assertLess(time.monotonic() - start, 0.5)
        self.assertEqual(antwort, "Milch habe ich lokal gemerkt. "
                         "Er ist noch nicht in HAUSGEMACHT.")
        prozess.assert_not_called()
        self.assertFalse(os.path.exists(fehlt))
        posten, = self._offen()
        self.assertEqual(posten["artikel"], "Milch")
        self.assertEqual(posten["menge"], "2 Liter")
        self.assertEqual(posten["markt"], "Rewe")
        self.assertRegex(posten["vorgangs_id"], r"^pc_[a-f0-9]{32}$")
        self.assertTrue(posten["zeit"])

    def test_haus_aus_keine_antwort_laesst_anfrage_offen(self):
        with mock.patch.object(E, "hausgemacht_laeuft", return_value=True), \
                mock.patch.object(E, "FRIST", 0.03), \
                mock.patch.object(E, "TAKT", 0.005):
            antwort = E.einkaufszettel_befehl(
                "Milch auf den Einkaufszettel", ordner=self.daten,
                eingangsordner_pfad=self.eingang)
        self.assertEqual(antwort, E.TEXT_NICHT_DA.format(artikel="Milch"))
        posten, = self._offen()
        self.assertEqual(os.listdir(self.eingang),
                         ["anfrage_%s.json" % posten["vorgangs_id"]])

    def test_mehrere_artikel_teilen_sich_die_antwortfrist(self):
        with mock.patch.object(E, "hausgemacht_laeuft", return_value=True), \
                mock.patch.object(E, "FRIST", 0.03), \
                mock.patch.object(E, "hinzufuegen", wraps=E.hinzufuegen) as senden:
            antwort = E.einkaufszettel_befehl(
                "Milch, Brot und Käse auf den Einkaufszettel",
                eingangsordner_pfad=self.eingang)
        senden.assert_called_once()
        for artikel in ("Milch", "Brot", "Käse"):
            self.assertIn(E.TEXT_NICHT_DA.format(artikel=artikel), antwort)
        self.assertEqual(len(os.listdir(self.eingang)), 1)

    def test_haus_aus_prozesspruefung_sofort(self):
        start = time.monotonic()
        with mock.patch.object(E, "_prozess_laeuft", return_value=False):
            antwort = E.einkaufszettel_befehl(
                "Milch auf den Einkaufszettel", ordner=self.daten,
                eingangsordner_pfad=self.eingang)
        self.assertLess(time.monotonic() - start, 0.5)
        self.assertEqual(antwort, E.TEXT_NICHT_DA.format(artikel="Milch"))
        self.assertEqual(len(os.listdir(self.eingang)), 1)
        self.assertEqual([p["artikel"] for p in self._offen()], ["Milch"])

    def test_dateiantwort_ohne_erkannten_desktop_prozess(self):
        with mock.patch.object(E, "_prozess_laeuft", return_value=False), \
                mock.patch.object(E, "hinzufuegen", return_value={"ok": True}) as senden:
            antwort = E.eintragen([self._posten()],
                                  eingangsordner_pfad=self.eingang)
        senden.assert_called_once()
        self.assertEqual(antwort, "Milch steht auf dem Einkaufszettel bei Rewe.")
        self.assertEqual(self._offen(), [])

    def test_ok_true_erfolg_mit_markt(self):
        antwort = E.eintragen(
            [self._posten()], sender=lambda p: {"ok": True, "code": "ok"},
            ordner=self.daten)
        self.assertEqual(
            antwort, "Milch steht auf dem Einkaufszettel bei Rewe.")
        self.assertEqual(self._offen(), [])

    def test_nur_wirkliches_true_ist_erfolg(self):
        for wert in (1, "true", False, None):
            with self.subTest(wert=wert):
                antwort = E.eintragen(
                    [self._posten()],
                    sender=lambda p, wert=wert: {"ok": wert, "text": "Nein."},
                    ordner=self.daten)
                self.assertNotIn("steht auf dem Einkaufszettel", antwort)
                self.assertEqual(antwort, "Ich kann Milch nicht eintragen.")

    def test_mehrfachartikel_gemischt_einzelne_rueckmeldungen(self):
        gesehen = []

        def sender(posten):
            gesehen.append(posten)
            if posten["artikel"] == "Brot":
                return None
            return {"ok": True, "code": "ok"}

        antwort = E.einkaufszettel_befehl(
            "Milch, Brot und Käse auf den Einkaufszettel bei Rewe",
            sender=sender, ordner=self.daten)
        self.assertEqual([p["artikel"] for p in gesehen],
                         ["Milch", "Brot", "Käse"])
        self.assertEqual(len({p["vorgangs_id"] for p in gesehen}), 3)
        self.assertIn("Milch steht auf dem Einkaufszettel bei Rewe.", antwort)
        self.assertIn(E.TEXT_NICHT_DA.format(artikel="Brot"), antwort)
        self.assertIn("Käse steht auf dem Einkaufszettel bei Rewe.", antwort)
        self.assertLess(antwort.index("Milch"), antwort.index("Brot"))
        self.assertLess(antwort.index("Brot"), antwort.index("Käse"))
        self.assertEqual([p["artikel"] for p in self._offen()], ["Brot"])

    def test_vorlesen_wirklich_gelesen_und_leer(self):
        self._liste_schreiben([])
        with mock.patch.object(E, "hausgemacht_laeuft") as laeuft:
            antwort = E.einkaufszettel_befehl(
                "Alexa, lies mir den Einkaufszettel vor", ordner=self.daten,
                pfade=[self.liste])
        self.assertEqual(antwort, E.TEXT_LISTE_LEER)
        laeuft.assert_not_called()

    def test_vorlesen_haus_liste_nach_markt(self):
        self._liste_schreiben([
            {"artikel": "Milch", "menge": "2 Liter", "markt": "Rewe"},
            {"artikel": "Brot", "menge": "", "markt": "Rewe"},
            {"artikel": "Käse", "menge": "200 g", "markt": ""},
        ])
        antwort = E.vorlesen(ordner=self.daten, pfade=[self.liste])
        self.assertIn("bei Rewe: 2 Liter Milch und Brot", antwort)
        self.assertIn("ohne Markt: 200 g Käse", antwort)
        self.assertNotIn(E.TEXT_LISTE_LEER, antwort)
        self.assertNotIn("lokal", antwort.lower())

    def test_vorlesen_nicht_lesbar_haus_aus(self):
        antwort = E.vorlesen(ordner=self.daten, pfade=[self.fehlende_liste])
        self.assertEqual(antwort, E.TEXT_LISTE_FEHLER)
        self.assertNotIn("leer", antwort)

    def test_vorlesen_kaputt_haus_aus(self):
        with open(self.liste, "w", encoding="utf-8") as datei:
            datei.write("{kaputt")
        antwort = E.vorlesen(ordner=self.daten, pfade=[self.liste])
        self.assertEqual(antwort, E.TEXT_LISTE_FEHLER)
        self.assertNotIn(E.TEXT_LISTE_LEER, antwort)

    def test_vorlesen_kaputt_haus_an_ist_lesefehler(self):
        with open(self.liste, "w", encoding="utf-8") as datei:
            datei.write("{kaputt")
        with mock.patch.object(E, "hausgemacht_laeuft", return_value=True):
            antwort = E.vorlesen(ordner=self.daten, pfade=[self.liste])
        self.assertEqual(antwort, E.TEXT_LISTE_FEHLER)
        self.assertNotIn(E.TEXT_LISTE_LEER, antwort)

    def test_vorlesen_unbekanntes_json_ist_nicht_leer(self):
        for daten in (None, "leer", [None], {"eintraege": None}):
            with self.subTest(daten=daten):
                self._liste_schreiben(daten)
                self.assertEqual(E.vorlesen(pfade=[self.liste]),
                                 E.TEXT_LISTE_FEHLER)

    def test_listenpfad_hausgemacht_hat_vorrang(self):
        heim = os.path.join(self.temp.name, "heim")
        xdg = os.path.join(self.temp.name, "xdg")
        for basis, liste in ((heim, ["Milch"]), (xdg, ["Brot"])):
            ordner = os.path.join(basis, "HAUSGEMACHT")
            os.makedirs(ordner)
            with open(os.path.join(ordner, "einkauf_liste.json"),
                      "w", encoding="utf-8") as datei:
                json.dump(liste, datei)
        with mock.patch.dict(os.environ, {"HOME": heim, "XDG_DATA_HOME": xdg}):
            self.assertEqual(E.liste_lesen(),
                             ([self._posten(markt="")], ""))

    def test_hintergrund_uebergibt_und_der_naechste_befehl_erwaehnt_es(self):
        E.eintragen([self._posten()], sender=lambda _: None)
        posten, = self._offen()
        with mock.patch.object(E, "eingangsordner", return_value=self.eingang), \
                mock.patch.object(E, "_prozess_laeuft", return_value=False), \
                mock.patch.object(E, "hinzufuegen", return_value={"ok": True}) as senden, \
                self.assertLogs("assistenz", level="INFO") as log:
            E._hintergrundlauf()
        self.assertEqual(senden.call_args.args[0], posten)
        self.assertEqual(self._offen(), [])
        self.assertIn(posten["vorgangs_id"], " ".join(log.output))
        frage = "Was ist noch nicht übertragen?"
        self.assertEqual(E.einkaufszettel_befehl(frage),
                         "Alles ist übertragen. Vorhin habe ich Milch "
                         "an HAUSGEMACHT übergeben.")
        self.assertEqual(E.einkaufszettel_befehl(frage), "Alles ist übertragen.")

    def test_hintergrund_prueft_bei_leerer_liste_keinen_empfaenger(self):
        with mock.patch.object(E, "eingangsordner") as eingang:
            E._hintergrundlauf()
        eingang.assert_not_called()

    def test_vorlesen_mit_offener_liste_und_eigener_frage(self):
        self._liste_schreiben([self._posten("Brot", markt="")])
        E.eintragen([self._posten(menge="2 Liter")], sender=lambda _: None)
        aus = lambda _: None
        offen = "Noch nicht in HAUSGEMACHT übertragen: bei Rewe: 2 Liter Milch."
        self.assertEqual(E.vorlesen(sender=aus, pfade=[self.liste]),
                         "In HAUSGEMACHT, ohne Markt: Brot. " + offen)
        self._liste_schreiben([])
        self.assertEqual(E.vorlesen(sender=aus, pfade=[self.liste]), offen)
        with mock.patch.object(E, "liste_lesen") as haus_liste:
            self.assertEqual(E.einkaufszettel_befehl(
                "Alexa, was ist noch nicht übertragen?", sender=aus), offen)
        haus_liste.assert_not_called()

    def test_neustart_nach_erfolg_vor_loeschen_nutzt_dieselbe_dateiantwort(self):
        E.eintragen([self._posten(menge="2 Liter")], sender=lambda _: None)
        posten, = self._offen()
        kennung = posten["vorgangs_id"]
        anfrage = os.path.join(self.eingang, "anfrage_%s.json" % kennung)
        quittung = os.path.join(self.eingang, "antwort_%s.json" % kennung)
        mengen = []

        def empfangen(_):
            with open(anfrage, encoding="utf-8") as datei:
                empfangen = json.load(datei)
            mengen.append(empfangen["menge"])
            os.remove(anfrage)
            with open(quittung, "w", encoding="utf-8") as datei:
                json.dump({"ok": True, "code": "ok_zusammengefasst"}, datei)

        with mock.patch.object(E.time, "sleep", side_effect=empfangen), \
                mock.patch.object(E, "_offene_speichern", side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                E.abgleichen(eingangsordner_pfad=self.eingang)
        self.assertEqual(self._offen(), [posten])
        self.assertTrue(os.path.isfile(quittung))

        importlib.reload(E)
        with mock.patch.object(E.time, "sleep") as warten:
            E.abgleichen(eingangsordner_pfad=self.eingang)
        warten.assert_not_called()
        self.assertEqual(mengen, ["2 Liter"])
        self.assertEqual(self._offen(), [])
        self.assertEqual(os.listdir(self.eingang), [])
        self.assertIn("Vorhin habe ich Milch", E.einkaufszettel_befehl(
            "Was ist noch nicht übertragen?"))

    def test_fehlende_quittung_wiederholt_die_id_statt_der_menge(self):
        E.eintragen([self._posten(menge="2 Liter")], sender=lambda _: None)
        posten, = self._offen()
        gesehen = []
        verarbeitet = {}

        def empfangen(eintrag):
            kennung = eintrag["vorgangs_id"]
            gesehen.append(kennung)
            verarbeitet.setdefault(kennung, eintrag["menge"])
            return {"ok": True} if len(gesehen) > 1 else None

        E.abgleichen(sender=empfangen)
        self.assertEqual(self._offen(), [posten])
        antwort = E.einkaufszettel_befehl(
            "Was ist noch nicht übertragen?", sender=empfangen)
        self.assertEqual(gesehen, [posten["vorgangs_id"]] * 2)
        self.assertEqual(list(verarbeitet.values()), ["2 Liter"])
        self.assertIn("Vorhin habe ich Milch an HAUSGEMACHT übergeben.", antwort)
        self.assertEqual(self._offen(), [])

    def test_entfernen_geht_nicht_ans_modell_und_luegt_nicht(self):
        self.assertTrue(E.ist_einkaufsbefehl(
            "entferne Milch vom Einkaufszettel"))
        antwort = E.einkaufszettel_befehl(
            "entferne Milch vom Einkaufszettel", ordner=self.daten)
        self.assertEqual(antwort, E.TEXT_LOESCHEN)
        self.assertIn("nichts entfernt", antwort)

    def test_fuehrer_behandelt_einkauf_vor_dem_modell(self):
        import assi_fuehrer as F
        gesagt = []
        fuehrer = types.SimpleNamespace(
            text="Milch auf den Einkaufszettel",
            begleitung=types.SimpleNamespace(emit=mock.Mock()),
            antwort=types.SimpleNamespace(emit=gesagt.append))
        with mock.patch("assi_einkauf.einkaufszettel_befehl",
                        return_value="Milch steht auf dem Einkaufszettel.") \
                as befehl, mock.patch.object(F.DENKER, "frage") as frage:
            F.Fuehrer._run_innen(fuehrer)
        self.assertEqual(gesagt, ["Milch steht auf dem Einkaufszettel."])
        befehl.assert_called_once_with(
            "Milch auf den Einkaufszettel",
            startansage=fuehrer.begleitung.emit)
        frage.assert_not_called()

    def test_fuehrer_blockiert_einkaufsruf_des_modells(self):
        import assi_fuehrer as F
        gesagt = []
        fuehrer = types.SimpleNamespace(
            text="bitte erledigen", fachbereich="allgemein", quelle="pc",
            verlauf=[], zusatz="", antwort=types.SimpleNamespace(emit=gesagt.append))
        modell = {"text": "Ich habe alles erledigt.", "rufe": [{
            "name": "einkaufszettel", "kennung": "ruf1",
            "eingabe": {"eintraege": "Milch"}}]}
        with mock.patch.object(F.DENKER, "frage", return_value=modell) as frage, \
                mock.patch.object(F.WERKZEUGE, "ausfuehren") as ausfuehren:
            F.Fuehrer._run_innen(fuehrer)
        self.assertEqual(gesagt, [E.TEXT_FEHLER])
        ausfuehren.assert_not_called()
        self.assertEqual(frage.call_count, 1)
        self.assertNotIn("einkaufszettel",
                         [w["name"] for w in frage.call_args.kwargs["werkzeuge"]])


if __name__ == "__main__":
    unittest.main()
