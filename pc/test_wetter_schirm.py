"""Tests: Schirm-Rat aus einer Regel, ohne Widerspruch (Fehler vom 09.12.2026).

Am 09.12. hiess es "Draussen regnet es, du koenntest den Schirm aber zu
Hause lassen": Lage aus dem Wettercode von jetzt, Schirm-Satz aus dem
Tagesmaximum der Regenwahrscheinlichkeit."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import assi_wetter as W

JETZT_ZEIT = "2026-12-09T08:35"


def stunden(werte, ab=8):
    return {"time": ["2026-12-09T%02d:00" % (ab + i)
                     for i in range(len(werte))],
            "precipitation_probability": list(werte)}


def tag(max_regen=10):
    return {"precipitation_probability_max": [max_regen],
            "temperature_2m_max": [6], "temperature_2m_min": [3]}


def jetzt(code=3, niederschlag=0.0):
    return {"time": JETZT_ZEIT, "weather_code": code,
            "temperature_2m": 5, "precipitation": niederschlag,
            "relative_humidity_2m": 90}


class Regel(unittest.TestCase):
    def test_regen_jetzt_heisst_schirm_mit_auch_bei_niedrigem_tagesmaximum(self):
        for code in W.REGEN_CODES:
            r = W.schirm_rat(jetzt(code), stunden([5] * 8), tag(10))
            self.assertTrue(r["mitnehmen"], code)
            self.assertNotIn("zu Hause lassen", r["satz"])
            self.assertIn("Schirm", r["satz"])

    def test_gemessener_niederschlag_zaehlt(self):
        r = W.schirm_rat(jetzt(3, 0.4), stunden([0] * 8), tag(0))
        self.assertTrue(r["mitnehmen"])

    def test_vierzig_prozent_in_den_naechsten_stunden(self):
        r = W.schirm_rat(jetzt(3), stunden([10, 10, 40, 10]), tag(10))
        self.assertTrue(r["mitnehmen"])
        r = W.schirm_rat(jetzt(3), stunden([10, 10, 39, 10]), tag(10))
        self.assertFalse(r["mitnehmen"])

    def test_spaeter_als_sechs_stunden_zaehlt_nicht(self):
        r = W.schirm_rat(jetzt(3), stunden([0] * 7 + [90], ab=8), tag(90))
        self.assertFalse(r["mitnehmen"])
        self.assertEqual(r["prozent"], 0)

    def test_vergangene_stunden_zaehlen_nicht(self):
        h = stunden([90, 0, 0, 0, 0], ab=6)     # 6 und 7 Uhr schon vorbei
        r = W.schirm_rat(jetzt(3), h, tag(90))
        self.assertFalse(r["mitnehmen"])

    def test_stufen(self):
        for wert, soll in ((0, "kein Thema"), (10, "zu Hause lassen"),
                           (30, "Bleibt wohl trocken"),
                           (50, "Nimm den Schirm mit"),
                           (80, "Ohne Schirm")):
            r = W.schirm_rat(jetzt(3), stunden([wert] * 6), tag(wert))
            self.assertIn(soll, r["satz"], wert)

    def test_ohne_stundenwerte_gilt_das_tagesmaximum(self):
        r = W.schirm_rat(jetzt(3), {}, tag(55))
        self.assertTrue(r["mitnehmen"])
        self.assertEqual(r["prozent"], 55)

    def test_nie_regen_und_zu_hause_lassen_zugleich(self):
        # Alle Kombinationen aus Lage, Stunden und Tagesmaximum.
        for code in (0, 3, 61, 63, 80, 95):
            for h in (0, 20, 45, 90):
                for t in (0, 10, 60):
                    for n in (0.0, 0.5):
                        r = W.schirm_rat(jetzt(code, n), stunden([h] * 8),
                                         tag(t))
                        nass = code in W.REGEN_CODES or n >= 0.1
                        if nass or h >= 40:
                            self.assertTrue(r["mitnehmen"])
                            self.assertNotIn("zu Hause", r["satz"])
                            self.assertNotIn("trocken", r["satz"])


class Ausgaben(unittest.TestCase):
    STELLE = {"name": "Köln"}

    def test_kurz_antwort_widerspricht_sich_nicht(self):
        text = W.kurz_antwort(self.STELLE, jetzt(63), tag(10),
                              stunden([5] * 8))
        self.assertIn("Es regnet", text)
        self.assertNotIn("zu Hause lassen", text)

    def test_ganz_antwort_regnet_jetzt_nicht_trocken(self):
        h = dict(stunden([5] * 8), precipitation=[0.0] * 8,
                 temperature_2m=[5] * 8)
        text = W._ganz_antwort(self.STELLE, jetzt(63), tag(10), h)
        self.assertNotIn("bleibt es trocken", text)
        self.assertIn("Schirm", text)

    def test_vorhersage_gibt_dem_modell_den_rat(self):
        daten = {"current": jetzt(63),
                 "daily": {"time": ["2026-12-09"],
                           "temperature_2m_max": [6],
                           "temperature_2m_min": [3],
                           "precipitation_probability_max": [10],
                           "weather_code": [3]},
                 "hourly": stunden([5] * 8)}
        W._cache.clear()
        with mock.patch.object(W, "_holen", return_value=daten), \
                mock.patch.object(W, "_stelle",
                                  return_value={"name": "Köln",
                                                "breite": 50.9,
                                                "laenge": 6.9}):
            name, tage = W.vorhersage(None, 1)
        self.assertTrue(tage[0]["regen_jetzt"])
        self.assertIn("nimm den schirm mit", tage[0]["schirm_rat"].lower())
        self.assertIn("regen", tage[0]["lage"].lower())

    def test_werkzeug_nennt_rat_als_feste_vorgabe(self):
        import assi_werkzeuge as WZ
        tage = [{"tag": "Mittwoch", "hoch": 6, "tief": 3, "regen": 10,
                 "lage": "Regen", "schirm_rat": "Es regnet gerade, nimm den "
                                                "Schirm mit."}]
        with mock.patch.object(WZ.VORRAT, "wetter",
                               return_value={"ort": "Köln", "tage": tage}):
            ergebnis = WZ._wetter({"anzahl_tage": 1})
        self.assertEqual(ergebnis["daten"]["schirm_rat"],
                         "Es regnet gerade, nimm den Schirm mit.")
        self.assertIn("FESTE VORGABE", ergebnis["daten"]["hinweis"])

    def test_system_text_verbietet_widerspruch(self):
        import assi_haltung
        quelle = open(assi_haltung.__file__, encoding="utf-8-sig").read()
        self.assertIn("schirm_rat", quelle)


if __name__ == "__main__":
    unittest.main()
