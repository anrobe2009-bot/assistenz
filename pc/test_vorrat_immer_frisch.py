"""Unit-Tests: Vorrat immer frisch, Antworten sofort.

Ohne Netz, mit festen Daten und einer Zeit-Attrappe statt echter
Wartezeit. Jede Vorrat-Instanz wird sofort nach dem Bauen geleert
und ihr _sichern() auf ein Nichtstun gesetzt, damit kein Test die
echte vorrat.json oder nachrichten_vorrat.json anfasst.

Deckt die fuenf im Auftrag genannten Faelle ab:

a) Takt-Planung (Zeit-Attrappe, kein echtes Warten).
b) Alt-Erkennung.
c) Antwort aus dem Vorrat ohne Vorab-Meldung.
d) Kurzfassung hat hoechstens fuenf Meldungen.
e) Wiederaufnahme nach Fehlschlag.
"""

import time
import unittest

import assi_nachrichten as NEWS
import assi_vorrat
import assi_wetter


def _frische_vorrat(jetzt_liste):
    """Eine Vorrat-Instanz mit Zeit-Attrappe, geleert und ohne
    Plattenzugriff - unabhaengig davon, was in den echten Dateien
    steht.

    Postfach und Sprachbaustein-Vorsynthese werden stillgelegt:
    beides wuerde sonst echtes Netz anfassen (IMAP beziehungsweise
    edge-tts), obwohl dieser Test nur den Takt von Wetter und
    Nachrichten prueft."""
    vorrat = assi_vorrat.Vorrat(zeit_funktion=lambda: jetzt_liste[0])
    vorrat._wetter = {}
    vorrat._nachrichten = {}
    vorrat._sichern = lambda: None
    vorrat._laeuft = True
    vorrat._post_zuletzt = jetzt_liste[0] + 10 ** 9
    vorrat._vorab_sprechen = lambda texte: None
    return vorrat


class TaktPlanungTest(unittest.TestCase):
    """Fall a)."""

    def setUp(self):
        self.jetzt = [1_000_000.0]
        self.vorrat = _frische_vorrat(self.jetzt)
        self.wetter_aufrufe = []
        self.nachrichten_aufrufe = []

        def fake_wetter_holen(ort):
            self.wetter_aufrufe.append(self.jetzt[0])
            daten = {"ort": "Köln", "tage": [{"hoch": 10}]}
            self.vorrat._wetter["_heimat"] = (self.jetzt[0], daten)
            return daten

        def fake_nachrichten_holen(thema):
            self.nachrichten_aufrufe.append((thema, self.jetzt[0]))
            meldungen = [{"titel": thema, "abriss": "Kurz.",
                         "gebiet": thema}]
            self.vorrat._nachrichten[assi_vorrat._schluessel(thema)] = (
                self.jetzt[0], meldungen)
            return meldungen

        self.vorrat._wetter_holen = fake_wetter_holen
        self.vorrat._nachrichten_holen = fake_nachrichten_holen
        self._anzahl_themen = len(assi_vorrat.themen())

    def test_erster_durchgang_holt_sofort(self):
        self.vorrat._durchgang()
        self.assertEqual(len(self.wetter_aufrufe), 1)
        self.assertEqual(len(self.nachrichten_aufrufe), self._anzahl_themen)

    def test_kein_erneutes_holen_innerhalb_der_frist(self):
        self.vorrat._durchgang()
        self.jetzt[0] += 300.0  # fuenf Minuten spaeter
        self.vorrat._durchgang()
        self.assertEqual(len(self.wetter_aufrufe), 1,
                         "fuenfzehn Minuten sind noch nicht um")
        self.assertEqual(len(self.nachrichten_aufrufe), self._anzahl_themen,
                         "dreissig Minuten sind noch nicht um")

    def test_wetter_erneuert_nach_fuenfzehn_minuten(self):
        self.vorrat._durchgang()
        self.jetzt[0] += assi_vorrat.FRISCHE_WETTER + 1.0
        self.vorrat._durchgang()
        self.assertEqual(len(self.wetter_aufrufe), 2)

    def test_nachrichten_erneuern_auch_wenn_zeit_fuer_nacht_steht(self):
        """Fruehre lief das nur zweimal am Tag, sechs und dreizehn
        Uhr - jetzt zaehlt nur die Frist, unabhaengig von der
        Uhrzeit. Die Systemzeit hier ist absichtlich beliebig."""
        self.vorrat._durchgang()
        self.jetzt[0] += assi_vorrat.FRISCHE_NACHRICHTEN + 1.0
        self.vorrat._durchgang()
        self.assertEqual(len(self.nachrichten_aufrufe),
                         2 * self._anzahl_themen)


class AltErkennungTest(unittest.TestCase):
    """Fall b)."""

    def test_frisch_kein_zusatz(self):
        zeitpunkt = time.time() - 10.0
        self.assertEqual(assi_vorrat._alt_zusatz(zeitpunkt, 3600.0), "")

    def test_alt_bekommt_ehrlichen_zusatz(self):
        zeitpunkt = time.time() - 3700.0
        zusatz = assi_vorrat._alt_zusatz(zeitpunkt, 3600.0)
        self.assertIn("Stand von", zusatz)
        self.assertIn("Uhr", zusatz)

    def test_ohne_zeitpunkt_kein_zusatz(self):
        self.assertEqual(assi_vorrat._alt_zusatz(0, 3600.0), "")

    def test_wetter_und_nachrichten_haben_eigene_schwellen(self):
        self.assertEqual(assi_vorrat.ALT_WETTER_SEK, 3600.0)
        self.assertEqual(assi_vorrat.ALT_NACHRICHTEN_SEK, 3 * 3600.0)


class AntwortAusVorratTest(unittest.TestCase):
    """Fall c)."""

    def setUp(self):
        self._original = assi_vorrat.VORRAT.wetter_stufe_bereit

    def tearDown(self):
        assi_vorrat.VORRAT.wetter_stufe_bereit = self._original

    def test_antwort_kommt_direkt_aus_dem_vorrat_ohne_netz(self):
        assi_vorrat.VORRAT.wetter_stufe_bereit = (
            lambda stufe: ("Im Moment sind es 14 Grad.", time.time()))
        antwort = assi_wetter.antwort("wie warm ist es draussen")
        self.assertEqual(antwort, "Im Moment sind es 14 Grad.")

    def test_liegt_bereit_meldet_sofort_bereit(self):
        """Das ist das Signal, mit dem assi.py die Vorab-Meldung
        (Moment, ich hole die Wetterdaten) unterdrueckt."""
        assi_vorrat.VORRAT.wetter_stufe_bereit = (
            lambda stufe: ("Im Moment sind es 14 Grad.", time.time()))
        self.assertTrue(assi_wetter.liegt_bereit("wie warm ist es"))

    def test_alte_vorratsantwort_nennt_ehrlich_ihren_stand(self):
        alt = time.time() - assi_vorrat.ALT_WETTER_SEK - 100.0
        assi_vorrat.VORRAT.wetter_stufe_bereit = (
            lambda stufe: ("Im Moment sind es 14 Grad.", alt))
        antwort = assi_wetter.antwort("wie warm ist es")
        self.assertIn("Im Moment sind es 14 Grad.", antwort)
        self.assertIn("Stand von", antwort)

    def test_kurzfassung_kommt_ohne_suche_aus_vorrat(self):
        """Nachrichten: dieselbe Zusicherung - liegen die vier
        Themen im Vorrat, wird nicht gesucht."""
        aufgerufen = []
        original = assi_vorrat.VORRAT.nachrichten_bereit

        def fake_bereit(thema):
            aufgerufen.append(thema)
            return (time.time(), [{"titel": "Schlagzeile zu %s" % thema,
                                   "abriss": "Kurz."}])

        assi_vorrat.VORRAT.nachrichten_bereit = fake_bereit
        try:
            text = NEWS.kurzfassung_aus_vorrat()
        finally:
            assi_vorrat.VORRAT.nachrichten_bereit = original

        self.assertIsNotNone(text)
        self.assertTrue(text.startswith("Das sind die Nachrichten von"))
        self.assertEqual(set(aufgerufen),
                         set(NEWS.KURZFASSUNG_REIHENFOLGE))


class KurzfassungTest(unittest.TestCase):
    """Fall d)."""

    def test_hoechstens_fuenf_meldungen(self):
        original = NEWS.KURZFASSUNG_REIHENFOLGE
        try:
            NEWS.KURZFASSUNG_REIHENFOLGE = [
                "T1", "T2", "T3", "T4", "T5", "T6", "T7"]
            nach_thema = {
                t: [{"titel": "Schlagzeile %s" % t, "abriss": "Kurz."}]
                for t in NEWS.KURZFASSUNG_REIHENFOLGE
            }
            text = NEWS.kurzfassung(nach_thema, "9 Uhr")
            anzahl = sum(1 for t in NEWS.KURZFASSUNG_REIHENFOLGE
                        if ("Schlagzeile %s" % t) in text)
            self.assertEqual(anzahl, NEWS.KURZFASSUNG_HOECHSTENS)
        finally:
            NEWS.KURZFASSUNG_REIHENFOLGE = original

    def test_einleitung_nennt_die_uhrzeit(self):
        nach_thema = {"Welt": [{"titel": "A", "abriss": "B"}]}
        text = NEWS.kurzfassung(nach_thema, "9 Uhr")
        self.assertTrue(text.startswith(
            "Das sind die Nachrichten von 9 Uhr."))

    def test_je_thema_nur_die_erste_meldung(self):
        nach_thema = {"Welt": [{"titel": "Erste", "abriss": ""},
                              {"titel": "Zweite", "abriss": ""}]}
        text = NEWS.kurzfassung(nach_thema, "9 Uhr")
        self.assertIn("Erste", text)
        self.assertNotIn("Zweite", text)

    def test_ohne_meldungen(self):
        text = NEWS.kurzfassung({}, "9 Uhr")
        self.assertIn("keine Nachrichten", text)


class WiederaufnahmeTest(unittest.TestCase):
    """Fall e)."""

    def test_wetter_fehlschlag_wird_beim_naechsten_takt_wiederholt(self):
        jetzt = [1000.0]
        vorrat = _frische_vorrat(jetzt)

        versuche = []

        def fake_wetter_holen(ort):
            versuche.append(jetzt[0])
            if len(versuche) == 1:
                return None   # Fehlschlag
            daten = {"ort": "Köln", "tage": [{"hoch": 10}]}
            vorrat._wetter["_heimat"] = (jetzt[0], daten)
            return daten

        vorrat._wetter_holen = fake_wetter_holen
        vorrat._nachrichten_holen = lambda thema: None

        vorrat._durchgang()
        self.assertIsNone(vorrat._wetter.get("_heimat"),
                          "nach einem Fehlschlag bleibt kein Eintrag")
        self.assertEqual(len(versuche), 1)

        jetzt[0] += assi_vorrat.FRISCHE_WETTER + 1.0
        vorrat._durchgang()
        self.assertEqual(len(versuche), 2,
                         "beim naechsten Takt wird erneut versucht")
        self.assertIsNotNone(vorrat._wetter.get("_heimat"))

    def test_bestehender_bestand_bleibt_bei_fehlschlag_erhalten(self):
        """wetter() liefert bei einem Fehlschlag lieber den alten
        Bestand als gar nichts."""
        jetzt = [1000.0]
        vorrat = _frische_vorrat(jetzt)
        vorrat._wetter["_heimat"] = (
            jetzt[0], {"ort": "Köln", "tage": [{"hoch": 5}]})

        jetzt[0] += assi_vorrat.FRISCHE_WETTER + 1.0
        vorrat._wetter_holen = lambda ort: None   # Fehlschlag beim Neuholen

        ergebnis = vorrat.wetter()
        self.assertEqual(ergebnis["tage"][0]["hoch"], 5)


if __name__ == "__main__":
    unittest.main()
