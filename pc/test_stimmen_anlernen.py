"""Tests: Weckwort anlernen (Daten, Rufe, Ablauf, Training, Faden, Feld).

Ohne Mikrofon, ohne Modell, ohne Netz: Attrappen fuer Aufnahme und
Merkmale. Es wird kein echter Ton gespeichert, nur Zahlen und Stille.
"""

import logging
import os
import shutil
import tempfile
import time
import types
import unittest

_LOGGER = logging.getLogger("assistenz")
_LOGGER.disabled = True
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

import assi_anlernen as AN
import assi_stimmen as ST

B = ST.BLOCK


def clip(wert=0, laenge=ST.CLIP_BLOCKS * B):
    return np.full(laenge, wert, dtype=np.int16)


def laut(n):
    return [np.full(B, 4000, dtype=np.int16) for _ in range(n)]


def still(n):
    return [np.zeros(B, dtype=np.int16) for _ in range(n)]


class Ordner(unittest.TestCase):
    def setUp(self):
        self.wurzel = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.wurzel, True)


class DatenTest(Ordner):
    def test_speichern_liste_und_rechte(self):
        k = ST.person_speichern("Anna", [clip(1)] * 7, [clip(0)] * 3,
                                self.wurzel, jetzt=0)
        liste = ST.personen_liste(self.wurzel)
        self.assertEqual(len(liste), 1)
        self.assertEqual(liste[0]["name"], "Anna")
        self.assertEqual(liste[0]["aufnahmen"], 7)
        self.assertEqual(liste[0]["datum"], "1970-01-01")
        if os.name != "nt":
            pfad = os.path.join(self.wurzel, k)
            self.assertEqual(os.stat(pfad).st_mode & 0o777, 0o700)
            wav = os.path.join(pfad, "positiv", "000.wav")
            self.assertEqual(os.stat(wav).st_mode & 0o777, 0o600)
        p, n = ST.lade_alle_clips(self.wurzel)
        self.assertEqual((len(p), len(n)), (7, 3))
        self.assertEqual(len(p[0]), ST.CLIP_BLOCKS * B)

    def test_standardnamen_zaehlen_hoch(self):
        self.assertEqual(ST.naechster_standardname(self.wurzel), "Person 1")
        ST.person_speichern("", [clip()], [clip()], self.wurzel)
        self.assertEqual(ST.naechster_standardname(self.wurzel), "Person 2")
        self.assertEqual(ST.personen_liste(self.wurzel)[0]["name"],
                         "Person 1")

    def test_fehler_beim_speichern_hinterlaesst_nichts(self):
        original = ST.wav_schreiben

        def kaputt(pfad, daten):
            raise OSError("voll")
        ST.wav_schreiben = kaputt
        try:
            with self.assertRaises(OSError):
                ST.person_speichern("A", [clip()], [clip()], self.wurzel)
        finally:
            ST.wav_schreiben = original
        self.assertEqual(os.listdir(self.wurzel), [])

    def test_loeschen_entfernt_wirklich(self):
        k = ST.person_speichern("A", [clip()], [clip()], self.wurzel)
        self.assertTrue(ST.person_loeschen(k, self.wurzel))
        self.assertFalse(os.path.exists(os.path.join(self.wurzel, k)))
        self.assertEqual(ST.personen_liste(self.wurzel), [])
        with self.assertRaises(ValueError):
            ST.person_loeschen("../x", self.wurzel)

    def test_alles_loeschen_nimmt_auch_das_modell(self):
        ST.person_speichern("A", [clip()], [clip()], self.wurzel)
        ST.person_speichern("B", [clip()], [clip()], self.wurzel)
        open(os.path.join(self.wurzel, ST.MODELL_NAME), "wb").close()
        self.assertEqual(ST.alles_loeschen(self.wurzel), 2)
        self.assertEqual(os.listdir(self.wurzel), [])


class RufeTest(unittest.TestCase):
    def _lauf(self, muster):
        e = AN.RufErkenner(schwelle=0.01)
        for stueck in muster:
            for b in stueck:
                e.block(b)
        return e

    def test_ein_ruf_wird_als_ausschnitt_von_1_5_s_gespeichert(self):
        e = self._lauf([still(20), laut(6), still(6)])
        self.assertEqual(len(e.clips), 1)
        self.assertEqual(len(e.clips[0]), ST.CLIP_BLOCKS * B)
        # Wortende bei Block 15 des Ausschnitts: dahinter 4 Bloecke Stille.
        self.assertEqual(int(np.abs(e.clips[0][-4 * B:]).max()), 0)
        self.assertGreater(int(np.abs(e.clips[0][10 * B:15 * B]).max()), 0)

    def test_zu_kurzer_abstand_zaehlt_nicht(self):
        # zwei Rufe mit 0,5 s Pause: nur der erste ist gueltig
        e = self._lauf([still(20), laut(4), still(6), laut(4), still(6)])
        self.assertEqual(len(e.clips), 1)

    def test_abstand_ab_1_2_s_zaehlt(self):
        e = self._lauf([still(20), laut(4), still(20), laut(4), still(6)])
        self.assertEqual(len(e.clips), 2)

    def test_hoechstens_zwoelf(self):
        muster = [still(20)]
        for _ in range(15):
            muster += [laut(4), still(20)]
        e = self._lauf(muster)
        self.assertEqual(len(e.clips), 12)
        self.assertTrue(e.voll)

    def test_stille_gibt_keinen_ruf(self):
        self.assertEqual(self._lauf([still(200)]).clips, [])

    def test_negativ_und_umgebung(self):
        sprache = np.concatenate(laut(19 * 5))
        ruhe = np.concatenate(still(19 * 4))
        self.assertEqual(len(AN.negativ_ausschnitte(sprache, schwelle=0.01)), 5)
        viel = np.concatenate(laut(19 * 30))
        self.assertEqual(len(AN.negativ_ausschnitte(viel, 12, 0.01)), 12)
        self.assertEqual(AN.negativ_ausschnitte(ruhe, 12, 0.01), [])
        self.assertEqual(len(AN.umgebung_ausschnitte(ruhe, 2, 0.01)), 2)


class _Faden:
    ergebnisse = []

    def __init__(self, modus, dauer, eltern):
        self.modus = modus
        self.fertig = types.SimpleNamespace(
            connect=lambda f: setattr(self, "_f", f))

    def start(self):
        self._f(_Faden.ergebnisse.pop(0))

    def stoppen(self):
        pass


def _host():
    h = types.SimpleNamespace()
    h.gesagt, h.ereignisse, h.gelernt = [], [], []
    h.stimme = types.SimpleNamespace(
        sprich=lambda t: h.gesagt.append(t),
        abbrechen=lambda: h.ereignisse.append("abbrechen"))
    h.zustand = lambda *a, **k: None
    h._nachlauf = types.SimpleNamespace(stop=lambda: None)
    h._im_nachlauf = True
    h._hatte_gespraech = True
    h._lauschen_stoppen = lambda: h.ereignisse.append("aus")
    h._lauschen_starten = lambda: h.ereignisse.append("an")
    h._warte_auf_stille_dann = lambda f, hoechstens_ms=None: f()
    h._lernen_starten = lambda k, n: h.gelernt.append((k, n))
    h._weckwort_test = None
    h._mikrofontest = None
    return h


class AblaufTest(unittest.TestCase):
    def setUp(self):
        # Des Benutzers echtes Weckwort ist ein freies; der Dialog lernt nur
        # feste (Alexa) an. Der Test darf nicht davon abhaengen.
        import testhilfe
        testhilfe.isoliere(self)

    def _ablauf(self, h, gespeichert, name=""):
        Klasse = AN.ablauf_klasse()
        return Klasse(h, name=name, faden_klasse=_Faden,
                      ton_start=lambda: h.ereignisse.append("start"),
                      ton_ende=lambda: h.ereignisse.append("ende"),
                      speichern=lambda n, p, g: gespeichert.append(
                          (n, len(p), len(g))) or "k1")

    def test_freies_weckwort_wird_nicht_angelernt(self):
        # Seit dem Weckwort-Umbau lernt der Dialog nur feste Weckwoerter.
        import testhilfe
        testhilfe.isoliere(self, {"weckwort": {"art": "frei",
                                               "name": "Computer"}})
        h = _host()
        gespeichert = []
        a = self._ablauf(h, gespeichert)
        self.assertFalse(a.starten())
        self.assertEqual(h.gesagt, [
            "Dieser Dialog lernt Stimmen für feste Weckwörter an."])
        self.assertEqual(gespeichert, [])
        self.assertIsNone(h._weckwort_test)

    def test_vollstaendiger_ablauf(self):
        h = _host()
        gespeichert = []
        _Faden.ergebnisse = [
            {"clips": [clip()] * 8}, {"clips": [clip()] * 12},
            {"clips": [clip()] * 2}]
        a = self._ablauf(h, gespeichert, "Anna")
        self.assertTrue(a.starten())
        self.assertEqual(gespeichert, [("Anna", 8, 14)])
        self.assertEqual(h.gelernt, [("k1", "Anna")])
        self.assertIn(AN.ANSAGE_RUFE.format(wort=a._wort), h.gesagt)
        self.assertIn(AN.ANSAGE_NEGATIV.format(wort=a._wort), h.gesagt)
        self.assertEqual(h.gesagt[-1], AN.LERNEN)
        self.assertIsNone(h._weckwort_test)       # Testmodus zurueck
        self.assertEqual(h.ereignisse[-1], "an")  # Weckwort wieder an

    def test_zu_wenige_rufe_eine_wiederholung_dann_abbruch(self):
        h = _host()
        gespeichert = []
        _Faden.ergebnisse = [{"clips": [clip()] * 3},
                             {"clips": [clip()] * 5}]
        a = self._ablauf(h, gespeichert)
        a.starten()
        self.assertEqual(gespeichert, [])
        self.assertEqual(h.gelernt, [])
        self.assertTrue(any(AN.ZU_WENIG in t for t in h.gesagt))
        self.assertEqual(h.gesagt[-1], AN.ABBRUCH)
        self.assertIsNone(h._weckwort_test)
        self.assertEqual(h.ereignisse[-1], "an")

    def test_zweiter_versuch_genuegt(self):
        h = _host()
        gespeichert = []
        _Faden.ergebnisse = [{"clips": [clip()] * 3},
                             {"clips": [clip()] * 6},
                             {"clips": [clip()] * 4}, {"clips": [clip()]}]
        self._ablauf(h, gespeichert, "B").starten()
        self.assertEqual(gespeichert, [("B", 6, 5)])

    def test_fehler_der_aufnahme_speichert_nichts(self):
        h = _host()
        gespeichert = []
        _Faden.ergebnisse = [{"clips": [], "fehler": "OSError"}]
        self._ablauf(h, gespeichert).starten()
        self.assertEqual(gespeichert, [])
        self.assertEqual(h.gesagt[-1], AN.FEHLER)
        self.assertIsNone(h._weckwort_test)

    def test_abbruch_mitten_im_ablauf(self):
        h = _host()
        gespeichert = []
        a = self._ablauf(h, gespeichert)
        a.laeuft = True
        h._weckwort_test = a
        a.abbrechen()
        self.assertEqual(gespeichert, [])
        self.assertIsNone(h._weckwort_test)
        self.assertEqual(h.ereignisse[-1], "an")


class _Extraktor:
    """Attrappe: Ausschnitt mit Wert 1 = Ruf (letzte Fenster anders),
    Wert 0 = Gegenbeispiel. Basiswerte bleiben niedrig (verfehlt)."""

    def fenster(self, c):
        k = ST.VORLAUF_BLOCKS + ST.CLIP_BLOCKS
        zufall = np.random.RandomState(int(c[1]) if len(c) > 1 else 0)
        fen = zufall.normal(0, 1, (k, ST.FENSTER, 96)).astype(np.float32)
        if int(c[0]) == 1:
            fen[-ST.POSITIV_FENSTER_ENDEN:] += 1.5
        return fen, np.full(k, 0.02, dtype=np.float32)


def _clip_mit(art, nr):
    c = clip(art)
    c[1] = nr
    return c


class TrainingTest(Ordner):
    def test_klassifikator_trennt_und_speichert_atomar(self):
        r = np.random.RandomState(1)
        pos = r.normal(0, 1, (40, 16, 96)) + 1.5
        neg = r.normal(0, 1, (80, 16, 96))
        klf = ST.trainieren(pos, neg, schritte=80)
        self.assertGreater(float(np.mean(klf.p_viele(pos))), 0.8)
        self.assertLess(float(np.mean(klf.p_viele(neg))), 0.2)
        pfad = os.path.join(self.wurzel, ST.MODELL_NAME)
        klf.speichern(pfad)
        klf.speichern(pfad)                      # Ersetzen
        self.assertEqual(os.listdir(self.wurzel), [ST.MODELL_NAME])
        geladen = ST.modell_laden(pfad)
        self.assertAlmostEqual(geladen.p(pos[0]), klf.p(pos[0]), places=5)

    def test_beschaedigtes_modell_wirft_modelldefekt(self):
        pfad = os.path.join(self.wurzel, ST.MODELL_NAME)
        with open(pfad, "wb") as f:
            f.write(b"kaputt")
        with self.assertRaises(ST.ModellDefekt):
            ST.modell_laden(pfad)
        self.assertIsNone(ST.modell_laden(pfad + ".fehlt"))

    def test_rechenzeit_je_block_ist_winzig(self):
        klf = ST.Klassifikator(np.zeros(1536), np.ones(1536),
                               np.random.randn(1536) * 0.01, 0.0)
        x = np.random.randn(1, 16, 96).astype(np.float32)
        t = time.perf_counter()
        for _ in range(200):
            klf.p(x)
        je = (time.perf_counter() - t) / 200
        self.assertLess(je, 0.005)

    def _personen(self, anzahl_rufe=6):
        pos = [_clip_mit(1, i) for i in range(anzahl_rufe)]
        neg = [_clip_mit(0, 100 + i) for i in range(9)]
        return ST.person_speichern("Anna", pos, neg, self.wurzel)

    def test_vorher_nachher_rechnung(self):
        k = self._personen(6)
        erg = AN.lernen_ausfuehren(_Extraktor(), 0.5, k, self.wurzel,
                                   schritte=60)
        self.assertTrue(erg["ok"], erg)
        self.assertEqual(erg["y"], 6)
        self.assertEqual(erg["vorher"], 0)         # Basis liegt bei 0.02
        self.assertGreaterEqual(erg["nachher"], 5)
        self.assertTrue(erg["nutzen"])
        self.assertTrue(erg["gespeichert"])
        self.assertTrue(os.path.isfile(os.path.join(self.wurzel,
                                                    ST.MODELL_NAME)))
        satz = AN.ergebnis_satz("Anna", erg)
        self.assertIn("Vorher habe ich 0 von 6 Rufen erkannt", satz)

    def test_nicht_besser_wird_nicht_benutzt(self):
        class Gleich(_Extraktor):
            def fenster(self, c):
                fen, basis = super().fenster(c)
                zufall = np.random.RandomState(int(c[1]))
                fen = zufall.normal(0, 1, fen.shape).astype(np.float32)
                return fen, basis                  # kein Unterschied
        k = self._personen(6)
        erg = AN.lernen_ausfuehren(Gleich(), 0.5, k, self.wurzel,
                                   schritte=60)
        self.assertTrue(erg["ok"])
        self.assertFalse(erg["nutzen"])
        self.assertFalse(erg["gespeichert"])
        self.assertFalse(os.path.exists(os.path.join(self.wurzel,
                                                     ST.MODELL_NAME)))
        self.assertIn("ich benutze es nicht",
                      AN.ergebnis_satz("Anna", erg))

    def test_neutraining_nach_loeschen_und_ende_ohne_daten(self):
        a = self._personen(6)
        ST.person_speichern("Ben", [_clip_mit(1, 50 + i) for i in range(6)],
                            [_clip_mit(0, 200 + i) for i in range(9)],
                            self.wurzel)
        erg = AN.lernen_ausfuehren(_Extraktor(), 0.5, None, self.wurzel,
                                   schritte=40)
        self.assertTrue(erg["gespeichert"])
        stempel = os.stat(os.path.join(self.wurzel, ST.MODELL_NAME)).st_mtime_ns
        ST.person_loeschen(a, self.wurzel)
        erg = AN.lernen_ausfuehren(_Extraktor(), 0.5, None, self.wurzel,
                                   schritte=40)
        self.assertTrue(erg["gespeichert"])
        self.assertNotEqual(os.stat(os.path.join(
            self.wurzel, ST.MODELL_NAME)).st_mtime_ns, stempel)
        ST.person_loeschen(ST.personen_liste(self.wurzel)[0]["kennung"],
                           self.wurzel)
        erg = AN.lernen_ausfuehren(_Extraktor(), 0.5, None, self.wurzel)
        self.assertTrue(erg["keine_daten"])
        self.assertFalse(os.path.exists(os.path.join(self.wurzel,
                                                     ST.MODELL_NAME)))
        self.assertIn("Standardmodell", AN.ergebnis_satz("", erg))


class FadenTest(Ordner):
    def setUp(self):
        super().setUp()
        import assi_oww as OWW
        import assi_einstellungen as E
        self.OWW, self.E, self.ST = OWW, E, ST
        self._modell_pfad = ST.modell_pfad
        self._gelernt = E.weckwort_gelernt_an
        ST.modell_pfad = lambda: os.path.join(self.wurzel, ST.MODELL_NAME)
        self.an = [True]
        E.weckwort_gelernt_an = lambda: self.an[0]
        self.w = OWW.WeckWort("alexa", spricht=False)
        self.hinweise = []
        self.w.hinweis = types.SimpleNamespace(
            emit=self.hinweise.append)

    def tearDown(self):
        self.ST.modell_pfad = self._modell_pfad
        self.E.weckwort_gelernt_an = self._gelernt

    def _modell(self, gewicht=0.0, achsenabschnitt=5.0):
        ST.Klassifikator(np.zeros(1536), np.ones(1536),
                         np.full(1536, gewicht), achsenabschnitt
                         ).speichern(ST.modell_pfad())

    def test_neues_modell_ohne_neustart_geladen_und_wieder_entfernt(self):
        self.w._klf_pruefen(100.0)
        self.assertIsNone(self.w._klf)
        self._modell()
        self.w._klf_pruefen(101.0)
        self.assertIsNotNone(self.w._klf)
        os.remove(ST.modell_pfad())
        self.w._klf_pruefen(102.0)
        self.assertIsNone(self.w._klf)

    def test_schalter_aus_schaltet_ab(self):
        self._modell()
        self.w._klf_pruefen(100.0)
        self.assertIsNotNone(self.w._klf)
        self.an[0] = False
        self.w._klf_pruefen(101.0)
        self.assertIsNone(self.w._klf)

    def test_beschaedigtes_modell_ruckfall_einmalige_ansage(self):
        with open(ST.modell_pfad(), "wb") as f:
            f.write(b"kaputt")
        self.w._klf_pruefen(100.0)
        self.assertIsNone(self.w._klf)
        self.assertEqual(len(self.hinweise), 1)
        # nochmal kaputt schreiben: keine zweite Ansage
        with open(ST.modell_pfad(), "wb") as f:
            f.write(b"kaputt2")
        self.w._klf_pruefen(101.0)
        self.assertEqual(len(self.hinweise), 1)
        ergebnis = {"alexa": 0.03}
        self.assertEqual(self.w._mit_klassifikator(ergebnis), ergebnis)

    def test_wert_ist_maximum_aus_basis_und_klassifikator(self):
        self._modell(0.0, 5.0)                    # p ~ 0.993
        self.w._klf_pruefen(100.0)
        self.w._modell = types.SimpleNamespace(
            preprocessor=types.SimpleNamespace(
                get_features=lambda n: np.zeros((1, n, 96))))
        for _ in range(30):
            erg = self.w._mit_klassifikator({"alexa": 0.03})
        self.assertGreater(erg["alexa"], 0.99)
        erg = self.w._mit_klassifikator({"alexa": 0.9995})
        self.assertEqual(erg["alexa"], 0.9995)

    def test_fehler_im_klassifikator_schaltet_ihn_ab(self):
        self._modell()
        self.w._klf_pruefen(100.0)
        self.w._modell = types.SimpleNamespace(
            preprocessor=types.SimpleNamespace(
                get_features=lambda n: 1 / 0))
        self.w._bloecke = 100
        erg = self.w._mit_klassifikator({"alexa": 0.03})
        self.assertEqual(erg, {"alexa": 0.03})
        self.assertIsNone(self.w._klf)


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class FeldTest(Ordner):
    @classmethod
    def setUpClass(cls):
        _app()

    def setUp(self):
        super().setUp()
        import assi_einstellungen as E
        import assi_feld_anlernen as FA
        self.E, self.FA = E, FA
        self._alt = (E.lade_einstellungen, E.speichere_einstellungen)
        self.daten = {}
        E.lade_einstellungen = lambda: dict(self.daten)
        E.speichere_einstellungen = lambda d: self.daten.update(d)
        self.k1 = ST.person_speichern("Anna", [clip()] * 7, [clip()] * 2,
                                      self.wurzel, jetzt=0)
        self.feld = FA.FeldAnlernen("#8fd9a8", ordner=lambda: self.wurzel,
                                    personen=lambda: ST.personen_liste(
                                        self.wurzel))
        self.gesagt, self.fragen, self.neu = [], [], []
        self.feld.sagen.connect(self.gesagt.append)
        self.feld.ja_nein_erwartet.connect(self.fragen.append)
        self.feld.neu_lernen_angefordert.connect(
            lambda: self.neu.append(1))

    def tearDown(self):
        self.E.lade_einstellungen, self.E.speichere_einstellungen = self._alt

    def test_liste_zeigt_name_datum_anzahl_und_ordner(self):
        texte = [z["widget"].findChild(type(self.feld.datenschutz)).text()
                 for z in self.feld._zeilen]
        self.assertEqual(texte, ["Anna, 01.01.1970, 7 Aufnahmen"])
        self.assertIn(self.wurzel, self.feld.ordner_zeile.text())
        self.assertIn("bleiben auf diesem Rechner", self.feld.datenschutz.text())

    def test_loeschen_nur_nach_klarem_ja(self):
        knopf = self.feld._zeilen[0]["knopf"]
        knopf.click()
        self.assertEqual(self.gesagt[-1], "Alle Aufnahmen von Anna löschen?")
        antwort = self.fragen[-1]
        self.assertIn("lasse alles", antwort(False))
        self.assertEqual(len(ST.personen_liste(self.wurzel)), 1)
        self.assertEqual(self.neu, [])
        self.assertIn("gelöscht", antwort(True))
        self.assertEqual(ST.personen_liste(self.wurzel), [])
        self.assertEqual(self.neu, [1])
        self.assertFalse(self.feld.schalter_gelernt.isEnabled())
        self.assertFalse(self.feld.knopf_alles.isEnabled())

    def test_alles_loeschen_mit_rueckfrage(self):
        self.feld.knopf_alles.click()
        self.assertEqual(self.gesagt[-1], "Alle Aufnahmen löschen?")
        self.fragen[-1](False)
        self.assertEqual(len(ST.personen_liste(self.wurzel)), 1)
        self.fragen[-1](True)
        self.assertEqual(ST.personen_liste(self.wurzel), [])

    def test_schalter_standard_an_und_speichert(self):
        self.assertTrue(self.feld.schalter_gelernt.isChecked())
        self.assertTrue(self.feld.schalter_gelernt.isEnabled())
        self.feld.schalter_gelernt.setChecked(False)
        self.assertEqual(self.daten["weckwort_gelernt"], False)
        self.assertEqual(self.gesagt[-1], "Gelerntes Weckwort aus.")

    def test_anlernen_meldet_den_namen(self):
        namen = []
        self.feld.anlernen_angefordert.connect(namen.append)
        self.feld.feld_name.setText(" Ben ")
        self.feld.knopf_anlernen.click()
        self.assertEqual(namen, ["Ben"])


if __name__ == "__main__":
    unittest.main()
