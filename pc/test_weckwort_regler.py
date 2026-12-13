"""Tests: stufenloser Weckwort-Regler (Schwelle, Migration, Anzeige).

Ohne Mikrofon, ohne Modell, ohne Netz; die echte einstellungen.json
wird nie angefasst (alle Zugriffe laufen ueber Attrappen). Es wird kein
Ton gespeichert, nur Zahlen.
"""

import logging
import os
import unittest

_LOGGER = logging.getLogger("assistenz")
_LOGGER.disabled = True

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import assi_einstellungen as E
import assi_feld_weckwort as W


class SchwelleTest(unittest.TestCase):
    def test_migration_alte_stufen(self):
        self.assertEqual(E.weckwort_schwelle({"weckwort_empfindlichkeit": "niedrig"}), 0.5)
        self.assertEqual(E.weckwort_schwelle({"weckwort_empfindlichkeit": "mittel"}), 0.5)
        self.assertEqual(E.weckwort_schwelle({"weckwort_empfindlichkeit": "hoch"}), 0.3)
        self.assertEqual(E.weckwort_schwelle({"weckwort_empfindlichkeit": "angepasst"}), 0.5)

    def test_standard_neuer_installationen(self):
        self.assertEqual(E.weckwort_schwelle({}), 0.5)
        self.assertEqual(E.weckwort_schwelle({"weckwort_schwelle": "unsinn"}), 0.5)

    def test_grenzen_und_rundung(self):
        self.assertEqual(E.weckwort_schwelle({"weckwort_schwelle": 0.05}), 0.2)
        self.assertEqual(E.weckwort_schwelle({"weckwort_schwelle": 0.99}), 0.9)
        self.assertEqual(E.weckwort_schwelle({"weckwort_schwelle": 0.4449}), 0.44)

    def test_sprechschwelle(self):
        self.assertEqual(E.sprech_schwelle(0.7), 0.65)
        self.assertEqual(E.sprech_schwelle(0.3), 0.25)
        self.assertEqual(E.sprech_schwelle(0.2), 0.2)

    def test_prozent(self):
        self.assertEqual(E.schwelle_prozent(0.5), 50)
        self.assertEqual(E.schwelle_prozent(0.9), 10)
        self.assertEqual(E.schwelle_prozent(0.2), 80)
        self.assertEqual(E.schwelle_aus_prozent(60), 0.4)
        self.assertEqual(E.schwelle_aus_prozent(100), 0.2)   # begrenzt

    def test_uebernehmen_schreibt_einmal_und_raeumt_auf(self):
        daten = {"weckwort_empfindlichkeit": "niedrig",
                 "weckwort_schwelle_angepasst": [0.6, 0.4], "name": "x"}
        geschrieben = []
        lade, speichere = E.lade_einstellungen, E.speichere_einstellungen
        E.lade_einstellungen = lambda: dict(daten)
        E.speichere_einstellungen = lambda d: geschrieben.append(dict(d))
        try:
            erg = E.weckwort_schwelle_uebernehmen()
            daten.update(geschrieben[0])
            zweites = E.weckwort_schwelle_uebernehmen()
        finally:
            E.lade_einstellungen, E.speichere_einstellungen = lade, speichere
        self.assertEqual(erg, (0.5, "niedrig"))
        self.assertEqual(geschrieben[0]["weckwort_schwelle"], 0.5)
        self.assertNotIn("weckwort_empfindlichkeit", geschrieben[0])
        self.assertNotIn("weckwort_schwelle_angepasst", geschrieben[0])
        self.assertEqual(geschrieben[0]["name"], "x")
        self.assertIsNone(zweites)
        self.assertEqual(len(geschrieben), 1)


class RechnungTest(unittest.TestCase):
    def test_unter_und_ueber_schwelle(self):
        r = W.AnzeigeRechnung()
        r.meldung(0.2, 0.5, False, 0.0)
        s = r.tick(0.1)
        self.assertEqual((s.prozent, s.marke, s.ueber), (20, 50, False))
        r.meldung(0.83, 0.5, True, 0.2)
        s = r.tick(0.2)
        self.assertEqual((s.prozent, s.ueber, s.erkannt, s.zaehler),
                         (83, True, True, 1))
        self.assertTrue(s.neu_erkannt)
        self.assertFalse(r.tick(0.3).neu_erkannt)

    def test_gipfel_wird_kurz_gehalten(self):
        r = W.AnzeigeRechnung()
        r.meldung(0.9, 0.5, False, 0.0)
        r.tick(0.0)
        r.meldung(0.1, 0.5, False, 0.1)
        self.assertEqual(r.tick(0.2).prozent, 90)
        r.meldung(0.1, 0.5, False, 0.9)
        self.assertEqual(r.tick(1.0).prozent, 10)

    def test_erkannt_klingt_ab(self):
        r = W.AnzeigeRechnung()
        r.meldung(0.9, 0.5, True, 0.0)
        r.tick(0.0)
        self.assertFalse(r.tick(2.0).erkannt)

    def test_letzter_ruf(self):
        r = W.AnzeigeRechnung()
        for t, w in enumerate([0.1, 0.5, 0.83, 0.6, 0.05]):
            r.meldung(w, 0.5, False, t * 0.1)
        self.assertEqual(r.tick(1.0).letzter, 83)


class HilfeTest(unittest.TestCase):
    def test_ohne_rufe_kein_satz(self):
        self.assertEqual(W.hilfe_satz([], 0.5), "")

    def test_leisester_ruf_und_schwelle(self):
        satz = W.hilfe_satz([0.9, 0.62, 0.8], 0.5)
        # leisester Ruf 62 % liegt ueber der Schwelle 50 %: erkannt.
        satz = W.hilfe_satz([0.9, 0.62, 0.8], 0.5)
        self.assertEqual(satz, "Dein leisester Ruf wäre erkannt.")
        # Keine Zahlen und keine ungefragte Schwelle mehr.
        self.assertNotIn("Schwelle", satz)
        self.assertFalse(any(z.isdigit() for z in satz))

    def test_schwelle_ueber_leisestem_ruf(self):
        satz = W.hilfe_satz([0.9, 0.45, 0.8], 0.5)
        self.assertEqual(satz, "Dein leisester Ruf wäre nicht erkannt.")

    def test_nur_die_letzten_fuenf(self):
        # Der leise erste Ruf (0.1) zaehlt nicht mehr: erkannt.
        satz = W.hilfe_satz([0.1] + [0.8] * 5, 0.5)
        self.assertEqual(satz, "Dein leisester Ruf wäre erkannt.")
        # Ist er unter den letzten fuenf, zaehlt er: nicht erkannt.
        satz = W.hilfe_satz([0.1] + [0.8] * 4, 0.5)
        self.assertEqual(satz, "Dein leisester Ruf wäre nicht erkannt.")

    def test_ansage(self):
        self.assertEqual(W.ansage_text(60), "Empfindlichkeit 60 Prozent")


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class FeldTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()
        cls._lade = E.lade_einstellungen
        E.lade_einstellungen = lambda: {"weckwort_schwelle": 0.5}

    @classmethod
    def tearDownClass(cls):
        E.lade_einstellungen = cls._lade

    def _feld(self):
        self.gespeichert = []
        self.gesagt = []
        self.toene = []
        self.t = [100.0]
        f = W.FeldWeckwort("#8fd9a8", speichern=self.gespeichert.append,
                           ton=lambda: self.toene.append(1),
                           zeit=lambda: self.t[0])
        f.sagen.connect(self.gesagt.append)
        return f

    def test_start_50_prozent(self):
        f = self._feld()
        self.assertEqual(f.regler.value(), 50)
        self.assertEqual((f.regler.minimum(), f.regler.maximum()), (10, 80))

    def test_ansage_nur_bei_loslassen_oder_pause(self):
        f = self._feld()
        for p in (51, 52, 53, 54):
            f.regler.setValue(p)
        self.assertEqual(self.gesagt, [], "kein Zwischenschritt wird angesagt")
        self.assertTrue(f._ansage.isActive())
        self.assertEqual(f._ansage.interval(), 1500)
        f._ansage.timeout.emit()                 # Pause
        self.assertEqual(self.gesagt, ["Empfindlichkeit 54 Prozent"])
        self.assertEqual(self.gespeichert, [0.46])
        f.regler.setValue(60)
        f.regler.sliderReleased.emit()           # Loslassen
        self.assertEqual(self.gesagt[-1], "Empfindlichkeit 60 Prozent")
        self.assertFalse(f._ansage.isActive())

    def test_hilfesatz_in_der_ansage(self):
        f = self._feld()
        for t, w in enumerate([0.1, 0.45, 0.05]):
            f.melden(w, 0.5, False)
            self.t[0] += 0.1
        f.regler.setValue(50)
        f.regler.setValue(49)
        f._ansagen()
        self.assertEqual(self.gesagt[-1],
                         "Empfindlichkeit 49 Prozent. "
                         "Dein leisester Ruf wäre nicht erkannt.")

    def test_anzeige_unter_und_ueber(self):
        f = self._feld()
        f.melden(0.2, 0.5, False)
        f._aktualisieren()
        self.assertEqual(f.balken_wert.text(), "20 Prozent, unter der Schwelle")
        self.assertEqual(f.zaehler.text(), "Erkannt: 0")
        self.t[0] += 1.0
        f.melden(0.83, 0.5, True)
        f._aktualisieren()
        self.assertEqual(f.balken_wert.text(), "83 Prozent, erkannt")
        self.assertEqual(f.zaehler.text(), "Erkannt: 1")
        self.assertEqual(self.toene, [1])

    def test_ton_abschaltbar(self):
        f = self._feld()
        f.schalter_ton.setChecked(False)
        f.melden(0.9, 0.5, True)
        f._aktualisieren()
        self.assertEqual(self.toene, [])

    def test_testmodus_wird_gemeldet_und_zurueckgenommen(self):
        f = self._feld()
        ereignisse = []
        f.anzeige_offen.connect(ereignisse.append)
        f.seite_oeffnen()
        f.seite_oeffnen()                        # doppelt: nur einmal
        f.seite_schliessen()
        f.seite_schliessen()
        self.assertEqual(ereignisse, [True, False])
        self.assertFalse(f._takt.isActive())

    def test_schliessen_nimmt_zurueck_auch_bei_fehler(self):
        f = self._feld()
        ereignisse = []
        f.anzeige_offen.connect(ereignisse.append)
        f.seite_oeffnen()
        f._sichern_zeit.start()

        def kaputt(_w):
            raise RuntimeError("x")
        f._speichern_fkt = kaputt                # wird abgefangen
        f.seite_schliessen()
        self.assertEqual(ereignisse, [True, False])

    def test_regler_folgt_dem_faden_nach_sperrzeit(self):
        f = self._feld()
        f.melden(0.0, 0.4, False)
        f._aktualisieren()
        self.assertEqual(f.regler.value(), 60)


class FadenTest(unittest.TestCase):
    def setUp(self):
        import testhilfe
        testhilfe.treffersperre_zuruecksetzen(self)

    def test_schwelle_wirkt_live_ohne_neustart(self):
        import assi_oww as OWW
        original = E.weckwort_schwelle
        wert = [0.5]
        E.weckwort_schwelle = lambda daten=None: wert[0]
        try:
            w = OWW.WeckWort("alexa", spricht=False)
            ergebnis = {"alexa": 0.45}
            self.assertEqual(w._pruefe_block(ergebnis, 1000.0)[0], None)
            wert[0] = 0.4                       # Regler nach rechts
            # innerhalb der halben Sekunde noch die alte Schwelle
            w._pruefe_block(ergebnis, 1000.1)
            self.assertEqual(w.letzte_schwelle, 0.5)
            w._pruefe_block(ergebnis, 1001.0)
            self.assertEqual(w.letzte_schwelle, 0.4)
            treffer, _ = w._pruefe_block(ergebnis, 1001.1)
            self.assertEqual(treffer, "alexa")
            w.spricht = True
            w._pruefe_block(ergebnis, 1002.0)
            self.assertEqual(w.letzte_schwelle, 0.35)
        finally:
            E.weckwort_schwelle = original

    def test_anzeigebetrieb_loest_nie_aus(self):
        # Die Faden-Schleife meldet im Anzeigebetrieb nur und macht
        # weiter; geprueft am Quelltext, weil run() ein Mikrofon braucht.
        import inspect
        import assi_oww as OWW
        quelle = inspect.getsource(OWW.WeckWort.run)
        stelle = quelle.index("if self.anzeige:")
        self.assertIn("continue", quelle[stelle:stelle + 300])
        self.assertLess(stelle, quelle.index("self.erkannt.emit"))


class HostTest(unittest.TestCase):
    def test_anzeige_verbinden(self):
        import types
        import assi
        melde = []
        faden = types.SimpleNamespace(
            anzeige=False,
            wert=types.SimpleNamespace(
                connect=lambda f: melde.append(f)))
        feld = types.SimpleNamespace(melden=lambda *a: None)
        seite = types.SimpleNamespace(feld=lambda s: feld)
        host = types.SimpleNamespace(_weckwort_anzeige_offen=True,
                                     _einstellungsseite=seite)
        self.assertTrue(assi.Lisa._anzeige_verbinden(host, faden))
        self.assertTrue(faden.anzeige)
        self.assertEqual(len(melde), 1)
        faden2 = types.SimpleNamespace(anzeige=False, wert=None)
        host._weckwort_anzeige_offen = False
        self.assertFalse(assi.Lisa._anzeige_verbinden(host, faden2))
        self.assertFalse(faden2.anzeige)
        # Fehler beim Verbinden: lieber nichts ausloesen.
        host._weckwort_anzeige_offen = True
        self.assertTrue(assi.Lisa._anzeige_verbinden(host, faden2))
        self.assertTrue(faden2.anzeige)

    def test_anzeige_nimmt_zurueck(self):
        import types
        import assi
        ereignisse = []
        host = types.SimpleNamespace(
            _mikrofon_aus=False, _weckwort_test=None,
            _lauschen_stoppen=lambda: ereignisse.append("aus"),
            _lauschen_starten=lambda: ereignisse.append("an"))
        assi.Lisa._weckwort_anzeige(host, True)
        self.assertTrue(host._weckwort_anzeige_offen)
        assi.Lisa._weckwort_anzeige(host, False)
        self.assertFalse(host._weckwort_anzeige_offen)
        self.assertEqual(ereignisse, ["aus", "an", "aus", "an"])

        def kaputt():
            raise RuntimeError("x")
        host._lauschen_stoppen = kaputt
        with self.assertRaises(RuntimeError):
            assi.Lisa._weckwort_anzeige(host, False)
        self.assertEqual(ereignisse[-1], "an",
                         "Weckwort wird auch nach Fehler wieder gestartet")


if __name__ == "__main__":
    unittest.main()
