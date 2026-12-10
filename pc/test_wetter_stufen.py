"""Unit-Tests: Drei Stufen bei Wetterantworten.

Nur Temperatur, die ganze Fassung fuer heute und die gewohnte
Fassung dazwischen. Getestet werden die reinen Erkennungsfunktionen
(kein Netz noetig), die Regenzeitraum-Berechnung mit festen
Beispieldaten, und antwort() als Ganzes mit einer abgeschnittenen
_holen()-Funktion statt eines echten Netzabrufs.
"""

import datetime
import unittest

import assi_wetter as wetter


class NurTemperaturTest(unittest.TestCase):

    TRIFFT = [
        "wie warm ist es",
        "wie kalt ist es",
        "wie viel Grad sind es",
        "wieviel Grad hat es draußen",
        "Temperatur bitte",
        "wie warm ist es gerade im Moment",
        "Temperatur in Hamburg",
    ]

    TRIFFT_NICHT = [
        "wie warm wird es morgen",
        "wie ist das Wetter",
        "Wetterbericht bitte",
        "wie wird das Wetter",
        "wie viel Grad soll es morgen werden",
        "Temperatur für die Woche",
    ]

    def test_trifft(self):
        for satz in self.TRIFFT:
            with self.subTest(satz=satz):
                self.assertTrue(wetter.nur_temperatur_gewuenscht(satz),
                                "haette treffen muessen: %r" % satz)

    def test_trifft_nicht(self):
        for satz in self.TRIFFT_NICHT:
            with self.subTest(satz=satz):
                self.assertFalse(wetter.nur_temperatur_gewuenscht(satz),
                                 "haette NICHT treffen duerfen: %r" % satz)


class GanzGewuenschtTest(unittest.TestCase):

    TRIFFT = [
        "Wie wird das Wetter heute",
        "Wetter heute",
        "wie wird das Wetter",
        "Ich brauche den Wetterbericht fuer heute",
        "Gib mir die ausführliche Wettervorhersage für heute",
    ]

    TRIFFT_NICHT = [
        "Wie ist das Wetter",
        "Wetter",
        "wie wird das Wetter morgen",
        "wie warm wird es",
        "wie ist das Wetter draußen",
    ]

    def test_trifft(self):
        for satz in self.TRIFFT:
            with self.subTest(satz=satz):
                self.assertTrue(wetter.ganz_gewuenscht(satz),
                                "haette treffen muessen: %r" % satz)

    def test_trifft_nicht(self):
        for satz in self.TRIFFT_NICHT:
            with self.subTest(satz=satz):
                self.assertFalse(wetter.ganz_gewuenscht(satz),
                                 "haette NICHT treffen duerfen: %r" % satz)


class RegenZeitraumTest(unittest.TestCase):
    """Feste Beispieldaten, kein Netz. Jetzt ist 14 Uhr."""

    def _hourly(self, stunden_regen):
        zeiten = []
        wahrsch = []
        menge = []
        for stunde in range(24):
            zeiten.append("2026-10-14T%02d:00" % stunde)
            if stunde in stunden_regen:
                wahrsch.append(60)
                menge.append(0.5)
            else:
                wahrsch.append(5)
                menge.append(0.0)
        return {"time": zeiten, "precipitation_probability": wahrsch,
                "precipitation": menge}

    def test_ein_zeitraum(self):
        hourly = self._hourly({15, 16, 17})
        jetzt = datetime.datetime(2026, 10, 14, 14, 0)
        zeitraeume = wetter._regen_zeitraeume(hourly, jetzt)
        self.assertEqual(zeitraeume, [(15, 18)])
        self.assertEqual(wetter._regen_satz(zeitraeume),
                         "Regen ist von 15 bis 18 Uhr wahrscheinlich.")

    def test_trocken(self):
        hourly = self._hourly(set())
        jetzt = datetime.datetime(2026, 10, 14, 14, 0)
        zeitraeume = wetter._regen_zeitraeume(hourly, jetzt)
        self.assertEqual(zeitraeume, [])
        self.assertEqual(wetter._regen_satz(zeitraeume),
                         "Heute bleibt es trocken.")

    def test_vergangene_stunde_zaehlt_nicht(self):
        # Regen um 10 Uhr liegt schon hinter uns, zaehlt nicht mehr mit.
        hourly = self._hourly({10, 18})
        jetzt = datetime.datetime(2026, 10, 14, 14, 0)
        zeitraeume = wetter._regen_zeitraeume(hourly, jetzt)
        self.assertEqual(zeitraeume, [(18, 19)])

    def test_zwei_zeitraeume_nur_erste_zwei_genannt(self):
        hourly = self._hourly({9, 10, 15, 16, 20, 21, 22})
        jetzt = datetime.datetime(2026, 10, 14, 0, 0)
        zeitraeume = wetter._regen_zeitraeume(hourly, jetzt)
        self.assertEqual(zeitraeume, [(9, 11), (15, 17), (20, 23)])
        self.assertEqual(
            wetter._regen_satz(zeitraeume),
            "Regen ist von 9 bis 11 Uhr und von 15 bis 17 Uhr "
            "wahrscheinlich.")

    def test_hoechst_uhrzeit(self):
        zeiten = ["2026-10-14T%02d:00" % s for s in range(24)]
        temps = [10 + s if s < 15 else 30 - s for s in range(24)]
        hourly = {"time": zeiten, "temperature_2m": temps}
        heute = datetime.date(2026, 10, 14)
        stunde, grad = wetter._hoechst_uhrzeit(hourly, heute)
        self.assertEqual(stunde, 14)
        self.assertEqual(grad, 24)


class AntwortStufenTest(unittest.TestCase):
    """antwort() end-to-end, aber ohne Netz: _holen() wird ersetzt.

    PATCH-MARKE vorrat-immer-frisch
    antwort() fragt seit der Vorrat-Anbindung zuerst assi_vorrat.
    Diese Tests wollen aber den alten Live-Abruf pruefen, deshalb
    wird wetter_stufe_bereit() fuer die Dauer des Tests auf "nichts
    da" gestellt - sonst griffe, sobald der echte Vorrat einmal
    gefuellt wurde (zum Beispiel durch den laufenden Assistenten),
    stillschweigend dessen Antwort statt der hier vorbereiteten."""

    def setUp(self):
        wetter._cache.clear()
        self._original_holen = wetter._holen
        self._original_ort_suchen = wetter.ort_suchen
        # Ein Wohnort ist in den Einstellungen eingetragen (Attrappe).
        self._original_standardstelle = wetter._standardstelle
        wetter._standardstelle = lambda: {
            "name": "Musterstadt", "breite": 50.0, "laenge": 7.0}
        import assi_vorrat
        self._original_wetter_stufe_bereit = (
            assi_vorrat.VORRAT.wetter_stufe_bereit)
        assi_vorrat.VORRAT.wetter_stufe_bereit = lambda stufe: None

    def tearDown(self):
        wetter._holen = self._original_holen
        wetter.ort_suchen = self._original_ort_suchen
        wetter._standardstelle = self._original_standardstelle
        wetter._cache.clear()
        import assi_vorrat
        assi_vorrat.VORRAT.wetter_stufe_bereit = (
            self._original_wetter_stufe_bereit)

    def test_ohne_wohnort_und_ohne_ortsangabe_kommt_ein_hinweis(self):
        wetter._standardstelle = lambda: None
        self.assertIn("kein Wohnort",
                      wetter.wetter(ort=None))

    def _fake_holen(self, antwort_daten):
        def holen(url, felder):
            return antwort_daten
        wetter._holen = holen

    def _hourly_fixture(self):
        stunden = list(range(24))
        zeiten = ["%sT%02d:00" % (datetime.date.today().isoformat(), s)
                  for s in stunden]
        wahrsch = [10 if s < 15 or s > 18 else 60 for s in stunden]
        menge = [0.0 if s < 15 or s > 18 else 0.6 for s in stunden]
        # Peak von 19 Grad genau um 15 Uhr, passend zum Tages-Hoch.
        temps = [19 - abs(s - 15) for s in stunden]
        return {"time": zeiten, "precipitation_probability": wahrsch,
                "precipitation": menge, "temperature_2m": temps}

    def test_nur_temperatur(self):
        self._fake_holen({
            "current": {"temperature_2m": 14.0},
            "daily": {},
        })
        self.assertEqual(wetter.antwort("wie warm ist es draussen"),
                         "Im Moment sind es 14 Grad.")

    def test_nur_temperatur_ohne_wert(self):
        self._fake_holen({"current": {}, "daily": {}})
        self.assertEqual(wetter.antwort("wie warm ist es"),
                         "Ich habe keine Temperatur bekommen.")

    def test_dazwischen_bleibt_kurz_antwort(self):
        self._fake_holen({
            "current": {"temperature_2m": 14.0},
            "daily": {"temperature_2m_max": [16.0],
                     "precipitation_probability_max": [10]},
        })
        antwort = wetter.antwort("wie ist das Wetter")
        self.assertIn("14 Grad", antwort)
        self.assertNotIn("wärmsten", antwort)

    def test_ganz_fuer_heute(self):
        self._fake_holen({
            "current": {"temperature_2m": 14.0,
                        "weather_code": 1},
            "daily": {"temperature_2m_max": [19.0],
                     "temperature_2m_min": [10.0],
                     "precipitation_probability_max": [55]},
            "hourly": self._hourly_fixture(),
        })
        antwort = wetter.antwort("wie wird das Wetter heute")
        self.assertIn("14 Grad", antwort)
        self.assertIn("zwischen 10 und 19 Grad", antwort)
        self.assertIn("am wärmsten wird es gegen 15 Uhr mit 19 Grad",
                      antwort)
        # Die Regenwahrscheinlichkeit in Prozent darf nur einmal
        # vorkommen - nicht einmal aus der Spanne und einmal aus dem
        # Regenzeitraum.
        self.assertEqual(antwort.count("Prozent"), 0)
        self.assertIn("Regen ist von", antwort)

    def test_ort_bleibt_unveraendert(self):
        # "Hamburg" ist ein genannter Ort - die neuen Stufen gelten
        # dafuer nicht, das Verhalten bleibt wie vorher: kurz_antwort
        # auf Hamburgs Koordinaten, keine Stunden-Daten angefragt.
        angefragt = []
        wetter.ort_suchen = lambda name: (
            angefragt.append(name)
            or {"name": "Hamburg", "breite": 53.55, "laenge": 9.99})
        self._fake_holen({
            "current": {"temperature_2m": 12.0, "weather_code": 1},
            "daily": {"temperature_2m_max": [14.0],
                     "precipitation_probability_max": [10]},
        })
        antwort = wetter.antwort("wie wird das Wetter in Hamburg")
        self.assertEqual(angefragt, ["Hamburg"])
        self.assertEqual(antwort,
                         "Im Moment sind es 12 Grad. Den Schirm kannst du "
                         "zu Hause lassen, nur 10 Prozent "
                         "Regenwahrscheinlichkeit.")
        self.assertNotIn("wärmsten", antwort)


if __name__ == "__main__":
    unittest.main()
