"""Tests: Mikrofontest fuer das Weckwort (Schwelle nach eigener Stimme).

Ohne Mikrofon, ohne Modell, ohne Netz: reine Zahlen und Attrappen
fuer Messfaden und Hauptfenster. Es wird kein Ton gespeichert.
"""

import logging
import types
import unittest

# Vor allen anderen Importen: Schon das Laden von assi_ohr und assi
# schreibt Startzeilen ins Log der Assistenz. Die Tests sollen die echte
# assi_fehler.log nicht beruehren.
_LOGGER = logging.getLogger("assistenz")
_LOGGER_WAR_AUS = _LOGGER.disabled
_LOGGER.disabled = True

import assi_einstellungen as E
import assi_oww as OWW
import assi_weckwort_test as T

_LOGZEILEN = []
_ORIGINAL_LOG = T.log


def setUpModule():
    """Die Tests schreiben nicht in die echte assi_fehler.log."""
    T.log = lambda text, art="info": _LOGZEILEN.append((art, text))


def tearDownModule():
    T.log = _ORIGINAL_LOG
    _LOGGER.disabled = _LOGGER_WAR_AUS


RUFE_GUT = [0.8, 0.9, 0.85, 0.95, 0.7, 0.88, 0.92, 0.79, 0.9, 1.0]


class AuswertungTest(unittest.TestCase):
    def test_klare_trennung(self):
        e = T.auswerten(RUFE_GUT, 0.2, 0.3)
        self.assertTrue(e["ok"])
        self.assertEqual(e["ruhe"], 0.5)       # Mitte aus 0.3 und 0.7
        self.assertEqual(e["sprechend"], 0.35)  # minus 0.15
        self.assertLessEqual(len(e["saetze"]), 4)

    def test_ueberschneidung_keine_aenderung(self):
        e = T.auswerten(RUFE_GUT, 0.2, 0.8)
        self.assertIsNone(e["ruhe"])
        self.assertIn("keine Änderung", " ".join(e["saetze"]))

    def test_untergrenze_04(self):
        e = T.auswerten([0.5] * 6, 0.0, 0.0)
        self.assertEqual(e["ruhe"], 0.4)
        self.assertEqual(e["sprechend"], 0.25)  # ruhe minus 0.15

    def test_obergrenze_085(self):
        e = T.auswerten([0.99] * 6, 0.9, 0.9)
        self.assertEqual(e["ruhe"], 0.85)
        self.assertEqual(e["sprechend"], 0.7)

    def test_zu_wenige_rufe(self):
        e = T.auswerten([0.9] * 2, 0.1, 0.1)
        self.assertFalse(e["ok"])
        self.assertEqual(e["saetze"], [T.ZU_WENIG.format(wort=E.weckwort())])
        self.assertNotIn("2", T.ZU_WENIG.replace("zwei", ""))  # keine Zahl
        self.assertTrue(T.auswerten([0.9] * 3, 0.1, 0.1)["ok"])


def _spielen(reihe, schritt=0.08):
    """Reihe von Werten im Blocktakt durch einen RufZaehler."""
    z = T.RufZaehler()
    for i, w in enumerate(reihe):
        z.block(w, i * schritt)
    z.ende()
    return z


def _ruf(spitze, breite=6):
    """Ein Ruf: Anstieg, Gipfel, Abfall (Blocks zu 80 ms)."""
    hoch = [spitze * 0.5, spitze, spitze * 0.8]
    return hoch + [spitze * 0.6] * (breite - 3)


class RufZaehlerTest(unittest.TestCase):
    def test_zwei_rufe_im_abstand_von_einer_sekunde(self):
        # 1,0 s Abstand = 12 Bloecke dazwischen unter 0,15. Der alte
        # feste Abstand von 1,5 s haette beide zu einem gemacht.
        reihe = (_ruf(0.8) + [0.02] * 12 + _ruf(0.9) + [0.02] * 5)
        z = _spielen(reihe)
        self.assertEqual(len(z.rufe), 2)
        self.assertEqual(z.rufe, [0.8, 0.9])
        self.assertLess(z.zeiten[0], z.zeiten[1])

    def test_schleichender_abfall_endet_erst_unter_015(self):
        # Der Wert sinkt langsam, bleibt lange ueber 0,15: ein Ruf,
        # er endet nach hoechstens 2,0 s; danach kein zweiter Ruf aus
        # demselben Abfall.
        reihe = [0.9, 0.8, 0.7, 0.6, 0.5, 0.45, 0.4, 0.35, 0.3, 0.28,
                 0.26, 0.24, 0.22, 0.2, 0.19, 0.18, 0.17, 0.16]
        reihe = reihe + [0.16] * 40
        z = _spielen(reihe)
        self.assertEqual(z.rufe, [0.9])

    def test_dauerrauschen_ueber_015_zaehlt_nur_einen_ruf(self):
        # Dauerhaft ueber 0,15, mit Schwankungen unter 0,2: nur der
        # erste Anstieg ist ein Ruf, nach 2,0 s beginnt kein neuer.
        reihe = [0.4, 0.35, 0.45, 0.4, 0.5, 0.35, 0.3, 0.4] * 40
        z = _spielen(reihe)
        self.assertEqual(len(z.rufe), 1)
        # Dauerhaft zwischen 0,15 und 0,3: nie ein Ruf.
        z = _spielen([0.2, 0.28, 0.17, 0.25, 0.29] * 60)
        self.assertEqual(z.rufe, [])

    def test_rauschen_unter_schwelle_zaehlt_nicht(self):
        z = _spielen([0.12, 0.2, 0.25, 0.29, 0.1] * 20)
        self.assertEqual(z.rufe, [])

    def test_ein_einziger_langer_ruf(self):
        reihe = [0.2, 0.6, 0.9, 0.95, 0.9, 0.85, 0.8, 0.75, 0.7, 0.65,
                 0.6, 0.55, 0.5, 0.45, 0.4, 0.35, 0.3, 0.1]
        z = _spielen(reihe)
        self.assertEqual(z.rufe, [0.95])

    def test_neuer_ruf_im_ruf_nach_abfall(self):
        # Gipfel 0,9, Abfall auf 0,3 (unter dem Gipfel um mehr als
        # 0,1, ueber 0,15), erneuter Anstieg auf 0,7 (> 0,4 und mehr
        # als 0,2 ueber dem Minimum): zweiter Ruf.
        reihe = [0.5, 0.9, 0.6, 0.3, 0.3, 0.7, 0.8, 0.5, 0.05]
        z = _spielen(reihe)
        self.assertEqual(z.rufe, [0.9, 0.8])

    def test_leichtes_zittern_im_anstieg_ist_kein_neuer_ruf(self):
        z = _spielen([0.4, 0.38, 0.5, 0.49, 0.8, 0.7, 0.1])
        self.assertEqual(z.rufe, [0.8])

    def test_leerer_verlauf(self):
        z = _spielen([])
        self.assertEqual(z.rufe, [])
        self.assertEqual(T.rufe_text(z.rufe, z.zeiten), "keine")
        self.assertEqual(T.verlauf_text([]), "leer")

    def test_zwei_phasen_mit_je_wenig_rufen_aber_hysterese_zaehlt_drei(self):
        reihe = (_ruf(0.8) + [0.02] * 15 + _ruf(0.9) + [0.02] * 15
                 + _ruf(0.7) + [0.02] * 5)
        self.assertEqual(len(_spielen(reihe).rufe), T.RUFE_MINDEST)


class VerlaufLogTest(unittest.TestCase):
    def test_nur_punkte_ueber_005_eine_dezimale(self):
        text = T.verlauf_text([(0.0, 0.01), (1.04, 0.05), (1.16, 0.27),
                               (1.5, 0.83)])
        self.assertEqual(text, "1.2:0.3 1.5:0.8")

    def test_rufe_mit_zeitpunkt(self):
        self.assertEqual(T.rufe_text([0.83, 0.5], [2.12, 5.0]),
                         "2.1 s 0.83, 5.0 s 0.50")


class SpeichernTest(unittest.TestCase):
    def test_nur_nach_ja(self):
        gespeichert = []
        T.speichern_nach_ja(False, 0.5, 0.35,
                            lambda r, s: gespeichert.append((r, s)))
        self.assertEqual(gespeichert, [])
        T.speichern_nach_ja(True, 0.5, 0.35,
                            lambda r, s: gespeichert.append((r, s)))
        self.assertEqual(gespeichert, [(0.5, 0.35)])


class SchwelleSpeichernTest(unittest.TestCase):
    def test_speichern_setzt_nur_die_schwelle(self):
        daten = {"weckwort_empfindlichkeit": "angepasst",
                 "weckwort_schwelle_angepasst": [0.55, 0.4]}
        gespeichert = []
        lade, speichere = E.lade_einstellungen, E.speichere_einstellungen
        E.lade_einstellungen = lambda: dict(daten)
        E.speichere_einstellungen = lambda d: gespeichert.append(dict(d))
        try:
            T.speichern_nach_ja(True, 0.55, 0.4)
        finally:
            E.lade_einstellungen, E.speichere_einstellungen = lade, speichere
        self.assertEqual(gespeichert[0]["weckwort_schwelle"], 0.55)
        self.assertNotIn("weckwort_empfindlichkeit", gespeichert[0])
        self.assertNotIn("weckwort_schwelle_angepasst", gespeichert[0])


class _Phase:
    """Messfaden-Attrappe: liefert sofort ein vorbereitetes Ergebnis."""
    ergebnisse = []

    def __init__(self, modus, dauer, eltern):
        self.fertig = types.SimpleNamespace(
            connect=lambda f: setattr(self, "_f", f))

    def start(self):
        self._f(_Phase.ergebnisse.pop(0))

    def stoppen(self):
        pass


def _host():
    h = types.SimpleNamespace()
    h.gesagt = []
    h.ereignisse = []
    h.stimme = types.SimpleNamespace(
        sprich=lambda t: h.gesagt.append(t),
        abbrechen=lambda: h.ereignisse.append("abbrechen"))
    h.zustand = lambda *a, **k: None
    h._nachlauf = types.SimpleNamespace(stop=lambda: None)
    h._im_nachlauf = True
    h._hatte_gespraech = True
    h._lauschen_stoppen = lambda: h.ereignisse.append("lauschen_aus")
    h._lauschen_starten = lambda: h.ereignisse.append("lauschen_an")
    h._warte_auf_stille_dann = lambda f, hoechstens_ms=None: f()
    h._ja_nein = []
    h._ja_nein_erwarten = lambda cb: h._ja_nein.append(cb)
    h._weckwort_test = None
    h._mikrofontest = None
    return h


def _test(h, **kw):
    folge = h.ereignisse
    return T.WeckwortTest(
        h, faden_klasse=_Phase,
        ton_start=lambda: folge.append("starton"),
        ton_ende=lambda: folge.append("endton"), **kw)


class AblaufTest(unittest.TestCase):
    def test_vollstaendiger_ablauf_und_speichern_nur_nach_ja(self):
        h = _host()
        _Phase.ergebnisse = [
            {"rufe": RUFE_GUT, "hoechster": 1.0, "fehler": ""},
            {"rufe": [], "hoechster": 0.2, "fehler": ""},
            {"rufe": [], "hoechster": 0.3, "fehler": ""}]
        t = _test(h)
        self.assertTrue(t.starten())
        self.assertEqual(h.ereignisse[:2], ["lauschen_aus", "abbrechen"])
        self.assertIs(h._weckwort_test, None)   # nach der Auswertung aus
        self.assertEqual(h.gesagt[:3], [T.ANSAGE_1.format(wort=E.weckwort()), T.ANSAGE_2,
                                        T.ANSAGE_3.format(wort=E.weckwort())])
        self.assertIn("Soll ich diese Schwelle einstellen?", h.gesagt[-1])
        self.assertEqual(len(h._ja_nein), 1)
        gespeichert = []
        original = E.setze_weckwort_schwelle
        E.setze_weckwort_schwelle = (
            lambda r: gespeichert.append(r))
        try:
            h._ja_nein[0](False)
            self.assertEqual(gespeichert, [])
            h._ja_nein[0](True)
            self.assertEqual(gespeichert, [0.5])
        finally:
            E.setze_weckwort_schwelle = original

    def test_ansage_dann_starton_dann_messung_dann_endton(self):
        h = _host()
        _Phase.ergebnisse = [
            {"rufe": RUFE_GUT, "hoechster": 1.0, "fehler": ""},
            {"rufe": [], "hoechster": 0.2, "fehler": ""},
            {"rufe": [], "hoechster": 0.3, "fehler": ""}]
        # Ansagen und Toene in einer gemeinsamen Reihenfolge festhalten.
        folge = []
        h.stimme.sprich = lambda t: folge.append("ansage")
        t = T.WeckwortTest(
            h, faden_klasse=_Phase,
            ton_start=lambda: folge.append("starton"),
            ton_ende=lambda: folge.append("endton"))
        original = _Phase.start
        _Phase.start = lambda self: (folge.append("messung"),
                                     original(self))[1]
        try:
            t.starten()
        finally:
            _Phase.start = original
        phase = ["ansage", "starton", "messung", "endton"]
        self.assertEqual(folge[:12], phase * 3)

    def test_zu_wenige_rufe_einmal_wiederholen_dann_abbruch(self):
        h = _host()
        wenig = {"rufe": [0.9, 0.9], "hoechster": 0.9, "fehler": ""}
        _Phase.ergebnisse = [dict(wenig), dict(wenig)]
        t = _test(h)
        t.starten()
        self.assertEqual(len(h.gesagt), 3)
        self.assertEqual(h.gesagt[0], T.ANSAGE_1.format(wort=E.weckwort()))
        self.assertTrue(h.gesagt[1].startswith(T.ZU_WENIG.format(wort=E.weckwort())))
        self.assertNotIn("0", T.ZU_WENIG)
        self.assertTrue(h.gesagt[1].endswith(T.ANSAGE_1.format(wort=E.weckwort())))
        self.assertEqual(h.gesagt[2], T.ABBRUCH_ZU_WENIG)
        self.assertEqual(h.ereignisse[-1], "lauschen_an")
        self.assertIsNone(h._weckwort_test)
        self.assertIsNone(h._mikrofontest)
        self.assertEqual(h._ja_nein, [])

    def test_zweiter_versuch_kann_gelingen(self):
        h = _host()
        _Phase.ergebnisse = [
            {"rufe": [0.9], "hoechster": 0.9, "fehler": ""},
            {"rufe": RUFE_GUT, "hoechster": 1.0, "fehler": ""},
            {"rufe": [], "hoechster": 0.2, "fehler": ""},
            {"rufe": [], "hoechster": 0.3, "fehler": ""}]
        _test(h).starten()
        self.assertEqual(len(h._ja_nein), 1)

    def test_fehler_im_messfaden_stellt_wieder_her(self):
        h = _host()
        _Phase.ergebnisse = [{"rufe": [], "hoechster": 0.0,
                              "fehler": "OSError"}]
        t = _test(h)
        t.starten()
        self.assertEqual(h.ereignisse[-1], "lauschen_an")
        self.assertIsNone(h._weckwort_test)
        self.assertFalse(t.laeuft)

    def test_ausnahme_im_ablauf_stellt_wieder_her(self):
        h = _host()
        h._warte_auf_stille_dann = (
            lambda f, hoechstens_ms=None: (_ for _ in ()).throw(
                RuntimeError("kaputt")))
        t = _test(h)
        t.starten()
        self.assertEqual(h.ereignisse[-1], "lauschen_an")
        self.assertIsNone(h._weckwort_test)

    def test_waehrend_des_tests_sind_nachlauf_und_weckwort_aus(self):
        h = _host()
        zustand = {}

        def stille(f, hoechstens_ms=None):
            zustand["testet"] = h._weckwort_test is not None
            zustand["nachlauf"] = (h._im_nachlauf, h._hatte_gespraech)
            raise RuntimeError("Abbruch nach der Pruefung")
        h._warte_auf_stille_dann = stille
        _test(h).starten()
        self.assertTrue(zustand["testet"])
        self.assertEqual(zustand["nachlauf"], (False, False))


class StilleWartenTest(unittest.TestCase):
    def test_laengere_grenze_wird_beachtet(self):
        import assi
        from test_unterbrechen import _dummy
        d = _dummy()
        d.stimme.beschaeftigt = lambda: True
        gerufen = []
        original = assi.DIENST.beschaeftigt
        assi.DIENST.beschaeftigt = lambda: False
        try:
            # Ohne Angabe gilt die kurze Notbremse, mit Angabe nicht.
            d._warte_auf_stille_dann(lambda: gerufen.append("kurz"),
                                     assi.Lisa.STILLE_HOECHSTENS_MS)
            d._warte_auf_stille_dann(lambda: gerufen.append("lang"),
                                     assi.Lisa.STILLE_HOECHSTENS_MS,
                                     hoechstens_ms=30000)
        finally:
            assi.DIENST.beschaeftigt = original
        self.assertEqual(gerufen, ["kurz"])


class SprachbefehlTest(unittest.TestCase):
    def test_mikrofontest_ruft_den_weckwort_test(self):
        import assi
        from test_tempo import SchnellwegTest
        d = SchnellwegTest("test_wetterfrage_mit_vorrat_bereit_geht_"
                           "ohne_fuehrer")._dummy_mit_bearbeiten()
        d._ja_nein = None
        d._anrufdialog = None
        d._weckwort_aufrufe = []
        d._weckwort_testen = lambda: d._weckwort_aufrufe.append(1)
        for satz in ("Mikrofontest", "starte den Mikrofon-Test",
                     "mach einen Mikrofon Test"):
            d._bearbeiten(satz)
        self.assertEqual(len(d._weckwort_aufrufe), 3)


if __name__ == "__main__":
    unittest.main()
