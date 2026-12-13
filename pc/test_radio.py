"""Tests: Internetradio.

Ohne Netz, ohne Ton, ohne mpv: Prozess, Verzeichnis und Zeit sind
Attrappen.
"""

import json
import os
import tempfile
import types
import unittest
from unittest import mock

import assi_radio as R


class _Prozess:
    def __init__(self, ende=None):
        self.ende = ende
        self.beendet = False
        self.getoetet = False

    def poll(self):
        return self.ende

    def terminate(self):
        self.beendet = True
        self.ende = 0

    def wait(self, timeout=None):
        return self.ende

    def kill(self):
        self.getoetet = True
        self.ende = -9


class _Start:
    def __init__(self):
        self.aufrufe = []
        self.prozesse = []

    def __call__(self, befehl, **kw):
        self.aufrufe.append((befehl, kw))
        p = _Prozess()
        self.prozesse.append(p)
        return p


def _radio(**kw):
    ordner = tempfile.mkdtemp()
    start = _Start()
    senden = []
    radio = R.Radio(popen=start,
                    zustand_pfad=os.path.join(ordner, "z.json"),
                    ipc_senden=lambda b: senden.append(b) or True,
                    umgebung=lambda: {"PULSE_SINK": "hg_echo_senke"}, **kw)
    return radio, start, senden, ordner


class Befehle(unittest.TestCase):
    def setUp(self):
        import testhilfe
        testhilfe.isoliere(self)


    def test_spiel_sender(self):
        for satz, sender in (
                ("Spiel Radio Köln", "radio koeln"),
                ("spiel Radio Köln.", "radio koeln"),
                ("Alexa, spiel WDR 2", "wdr 2"),
                ("Spiel mir bitte Deutschlandfunk", "deutschlandfunk"),
                ("spiele Radio Köln", "radio koeln"),
                ("spiel mal 1Live", "1live"),
                ("Spiel den Sender Antenne Bayern", "antenne bayern")):
            self.assertEqual(R.befehl_erkennen(satz), ("spielen", sender),
                             satz)

    def test_hoer_und_mach_radio(self):
        self.assertEqual(R.befehl_erkennen("mach Radio Köln an"),
                         ("spielen", "radio koeln"))
        self.assertEqual(R.befehl_erkennen("ich möchte Radio Köln hören"),
                         ("spielen", "radio koeln"))

    def test_radio_an_ohne_sender(self):
        for satz in ("mach Radio an", "Radio an", "mach das Radio an",
                     "schalte das Radio ein", "spiel Radio"):
            self.assertEqual(R.befehl_erkennen(satz), ("an", ""), satz)

    def test_radio_aus_und_stopp(self):
        self.assertEqual(R.befehl_erkennen("Radio aus"), ("aus", ""))
        self.assertEqual(R.befehl_erkennen("mach das Radio aus"),
                         ("aus", ""))
        # Das kurze Stopp gilt nur, wenn das Radio laeuft.
        self.assertIsNone(R.befehl_erkennen("Stopp", laeuft=False))
        self.assertEqual(R.befehl_erkennen("Stopp", laeuft=True),
                         ("aus", ""))
        self.assertEqual(R.befehl_erkennen("Alexa, stopp", laeuft=True),
                         ("aus", ""))

    def test_leiser_lauter_nur_bei_laufendem_radio(self):
        self.assertIsNone(R.befehl_erkennen("leiser", laeuft=False))
        self.assertEqual(R.befehl_erkennen("leiser", laeuft=True),
                         ("leiser", ""))
        self.assertEqual(R.befehl_erkennen("Lauter!", laeuft=True),
                         ("lauter", ""))
        self.assertEqual(R.befehl_erkennen("Radio leiser", laeuft=False),
                         ("leiser", ""))

    def test_welcher_sender(self):
        self.assertEqual(R.befehl_erkennen("welcher Sender läuft"),
                         ("welcher", ""))
        self.assertEqual(R.befehl_erkennen("welcher Sender läuft gerade?"),
                         ("welcher", ""))

    def test_kein_radiobefehl(self):
        for satz in ("wie wird das Wetter", "spiel Musik", "stell einen "
                     "Timer auf fünf Minuten", "ruf Mama an", "",
                     "wie spät ist es", "spiel ein Lied", "mach das Licht an"):
            self.assertIsNone(R.befehl_erkennen(satz, laeuft=False), satz)


class Aufloesung(unittest.TestCase):

    def test_besten_treffer_nehmen(self):
        eintraege = [
            {"name": "Radio Köln Classics", "url_resolved": "http://a",
             "countrycode": "DE", "votes": 900, "bitrate": 128},
            {"name": "Radio Köln", "url_resolved": "http://b",
             "countrycode": "DE", "votes": 50, "bitrate": 192},
            {"name": "Radio Köln", "url_resolved": "http://c",
             "countrycode": "AT", "votes": 500, "bitrate": 320},
            {"name": "Radio Wuppertal", "url_resolved": "http://d",
             "countrycode": "DE", "votes": 9999, "bitrate": 128},
        ]
        treffer = R.treffer_waehlen("Radio Köln", eintraege)
        self.assertEqual(treffer["name"], "Radio Köln")
        self.assertEqual(treffer["url"], "http://b")
        self.assertEqual(treffer["bitrate"], 192)

    def test_defekte_und_fremde_fliegen_raus(self):
        eintraege = [
            {"name": "Radio Köln", "url_resolved": "http://a",
             "lastcheckok": 0},
            {"name": "Radio Köln", "url_resolved": ""},
            {"name": "Etwas anderes", "url_resolved": "http://b"},
        ]
        self.assertIsNone(R.treffer_waehlen("Radio Köln", eintraege))

    def test_zwischenspeicher_vor_dem_netz(self):
        ordner = tempfile.mkdtemp()
        pfad = os.path.join(ordner, "senderliste.json")
        R.cache_merken("Radio Köln", {"name": "Radio Köln",
                                      "url": "http://x", "bitrate": 192},
                       pfad)
        netz = mock.Mock(side_effect=AssertionError("kein Netz erwartet"))
        treffer = R.aufloesen("radio koeln", lieblinge=[],
                              cache_pfad=pfad, suche=netz)
        self.assertEqual(treffer["url"], "http://x")
        self.assertEqual(treffer["quelle"], "speicher")
        netz.assert_not_called()

    def test_netztreffer_wird_gemerkt(self):
        ordner = tempfile.mkdtemp()
        pfad = os.path.join(ordner, "senderliste.json")
        netz = mock.Mock(return_value={"name": "Radio Köln",
                                       "url": "http://n", "bitrate": 192})
        treffer = R.aufloesen("Radio Köln", lieblinge=[], cache_pfad=pfad,
                              suche=netz)
        self.assertEqual(treffer["quelle"], "netz")
        self.assertEqual(R.cache_holen("Radio Köln", pfad)["url"],
                         "http://n")
        R.aufloesen("Radio Köln", lieblinge=[], cache_pfad=pfad, suche=netz)
        self.assertEqual(netz.call_count, 1)

    def test_kein_treffer(self):
        ordner = tempfile.mkdtemp()
        pfad = os.path.join(ordner, "s.json")
        self.assertIsNone(R.aufloesen("Quatschsender", lieblinge=[],
                                      cache_pfad=pfad,
                                      suche=lambda a: None))
        self.assertIsNone(R.cache_holen("Quatschsender", pfad))

    def test_lieblinge_vor_der_suche(self):
        lieblinge = [{"name": "Mein Sender", "url": "http://mein"}]
        netz = mock.Mock(side_effect=AssertionError("kein Netz erwartet"))
        treffer = R.aufloesen("mein sender", lieblinge=lieblinge,
                              cache_pfad=os.path.join(
                                  tempfile.mkdtemp(), "s.json"), suche=netz)
        self.assertEqual(treffer["quelle"], "liebling")
        self.assertEqual(treffer["url"], "http://mein")

    def test_liebling_ohne_adresse_sucht_unter_seinem_namen(self):
        lieblinge = [{"name": "Radio Köln", "url": ""}]
        gesucht = []
        R.aufloesen("koeln", lieblinge=lieblinge,
                    cache_pfad=os.path.join(tempfile.mkdtemp(), "s.json"),
                    suche=lambda a: gesucht.append(a) or None)
        self.assertEqual(gesucht, ["Radio Köln"])

    def test_lieblingsnamen_ohne_satzzeichen(self):
        fake = types.SimpleNamespace(lade_einstellungen=lambda: {
            "radio": {"lieblinge": [{"name": "Radio Köln.", "url": ""},
                                    {"name": "WDR 2..", "url": ""},
                                    {"name": "  ", "url": ""}, "kaputt"]}})
        with mock.patch.dict("sys.modules", {"assi_einstellungen": fake}):
            lieblinge = R.lieblinge_laden()
        self.assertEqual([l["name"] for l in lieblinge],
                         ["Radio Köln", "WDR 2"])

    def test_cache_vergessen(self):
        pfad = os.path.join(tempfile.mkdtemp(), "s.json")
        R.cache_merken("x", {"name": "X", "url": "http://x"}, pfad)
        R.cache_vergessen("X", pfad)
        self.assertIsNone(R.cache_holen("x", pfad))

    def test_netzsuche_ohne_erreichbaren_server_wirft(self):
        def kaputt(url):
            raise OSError("weg")
        with self.assertRaises(OSError):
            R.netz_suche("Radio Köln", abruf=kaputt, server=["a", "b"])

    def test_netzsuche_deutschland_zuerst(self):
        urls = []

        def abruf(url):
            urls.append(url)
            if "countrycode=DE" in url:
                return [{"name": "Radio Köln", "url_resolved": "http://de",
                         "bitrate": 192}]
            return []
        treffer = R.netz_suche("Radio Köln", abruf=abruf, server=["h"])
        self.assertEqual(treffer["url"], "http://de")
        self.assertEqual(len(urls), 1)

    def test_netzsuche_ohne_land_wenn_de_leer(self):
        def abruf(url):
            if "countrycode" in url:
                return []
            return [{"name": "Radio Wien", "url_resolved": "http://at"}]
        self.assertEqual(
            R.netz_suche("Radio Wien", abruf=abruf, server=["h"])["url"],
            "http://at")


class Wiedergabe(unittest.TestCase):

    def test_kein_autostart(self):
        radio, start, senden, _ = _radio()
        self.assertFalse(radio.laeuft())
        self.assertEqual(start.aufrufe, [])

    def test_kein_autostart_nach_neustart_mit_letztem_sender(self):
        radio, start, senden, ordner = _radio()
        radio.starten("Radio Köln", "http://x", "radio koeln")
        # Neue Instanz, wie nach einem Neustart der Assistenz.
        neu = R.Radio(popen=start,
                      zustand_pfad=os.path.join(ordner, "z.json"),
                      ipc_senden=lambda b: True,
                      umgebung=lambda: {})
        self.assertFalse(neu.laeuft())
        self.assertEqual(len(start.aufrufe), 1)
        self.assertEqual(neu.letzter["name"], "Radio Köln")

    def test_start_ueber_die_echo_senke(self):
        radio, start, senden, _ = _radio()
        radio.starten("Radio Köln", "http://x")
        befehl, kw = start.aufrufe[0]
        self.assertEqual(befehl[0], "mpv")
        self.assertEqual(befehl[-1], "http://x")
        self.assertIn("--no-video", befehl)
        self.assertEqual(kw["env"]["PULSE_SINK"], "hg_echo_senke")

    def test_stoppen_beendet_den_prozess_und_merkt_den_sender(self):
        radio, start, senden, _ = _radio()
        radio.starten("Radio Köln", "http://x")
        self.assertTrue(radio.laeuft())
        self.assertTrue(radio.stoppen("test"))
        self.assertTrue(start.prozesse[0].beendet)
        self.assertFalse(radio.laeuft())
        self.assertEqual(radio.letzter["name"], "Radio Köln")
        self.assertFalse(radio.stoppen("nochmal"))

    def test_neuer_sender_beendet_den_alten(self):
        radio, start, senden, _ = _radio()
        radio.starten("A", "http://a")
        radio.starten("B", "http://b")
        self.assertTrue(start.prozesse[0].beendet)
        self.assertEqual(radio.sender["name"], "B")

    def test_ducking_auf_zwanzig_prozent_und_zurueck(self):
        radio, start, senden, _ = _radio()
        radio.lautstaerke = 60
        radio.starten("A", "http://a")
        radio.duecken(True)
        self.assertEqual(senden[-1], ["set_property", "volume", 12])
        radio.duecken(True)               # nichts doppelt
        self.assertEqual(len(senden), 1)
        radio.duecken(False)
        self.assertEqual(senden[-1], ["set_property", "volume", 60])

    def test_ducking_ohne_radio_tut_nichts(self):
        radio, start, senden, _ = _radio()
        radio.duecken(True)
        radio.duecken(False)
        self.assertEqual(senden, [])

    def test_start_waehrend_alexa_spricht_beginnt_leise(self):
        radio, start, senden, _ = _radio()
        radio.lautstaerke = 50
        radio.geduckt = True
        radio.starten("A", "http://a")
        # stoppen() setzt zurueck: Radio startet danach in voller Lautstaerke,
        # bis zustand() es erneut duckt.
        self.assertIn("--volume=50", start.aufrufe[0][0])

    def test_lautstaerke_wird_gemerkt(self):
        radio, start, senden, ordner = _radio()
        radio.lautstaerke = 60
        radio.starten("A", "http://a")
        self.assertEqual(radio.leiser(), 50)
        self.assertEqual(senden[-1], ["set_property", "volume", 50])
        self.assertEqual(radio.lauter(), 60)
        radio.leiser()
        neu = R.Radio(popen=start, zustand_pfad=os.path.join(ordner, "z.json"),
                      ipc_senden=lambda b: True, umgebung=lambda: {})
        self.assertEqual(neu.lautstaerke, 50)

    def test_lautstaerke_grenzen(self):
        radio, start, senden, _ = _radio()
        radio.lautstaerke = 95
        radio.lauter()
        radio.lauter()
        self.assertEqual(radio.lautstaerke, R.LAUTSTAERKE_MAX)
        radio.lautstaerke = 15
        radio.leiser()
        radio.leiser()
        self.assertEqual(radio.lautstaerke, R.LAUTSTAERKE_MIN)

    def test_fruehes_ende_wird_erkannt(self):
        zeit = [100.0]
        radio, start, senden, _ = _radio(uhr=lambda: zeit[0])
        radio.starten("A", "http://a")
        self.assertFalse(radio.fruehes_ende())
        start.prozesse[0].ende = 1
        zeit[0] = 102.0
        self.assertTrue(radio.fruehes_ende())
        zeit[0] = 200.0
        self.assertFalse(radio.fruehes_ende())

    def test_mpv_startet_nicht(self):
        def kaputt(*a, **k):
            raise OSError("kein mpv")
        radio = R.Radio(popen=kaputt,
                        zustand_pfad=os.path.join(tempfile.mkdtemp(), "z"),
                        ipc_senden=lambda b: True, umgebung=lambda: {})
        self.assertFalse(radio.starten("A", "http://a"))
        self.assertFalse(radio.laeuft())


class Hauptfenster(unittest.TestCase):
    """Die Anbindung in assi.py mit Attrappen."""

    def _lisa(self, im_gespraech=False, laeuft_radio=False):
        import assi
        from test_unterbrechen import _dummy
        d = _dummy()
        gesagt = []
        d.stimme.sprich = lambda t: gesagt.append(t)
        d.zustand = lambda *a, **k: None
        d.telefon = types.SimpleNamespace(
            im_gespraech=im_gespraech, es_klingelt=False)
        d._notruf_laeuft = False
        radio, start, senden, _ = _radio()
        d._radio = radio
        d._radio_wache = types.SimpleNamespace(start=lambda ms: None)
        d._radio_fertig = types.SimpleNamespace(emit=lambda *a: None)
        for name in ("_radio_befehl", "_radio_suchen", "_radio_ergebnis",
                     "_radio_abspielen", "_radio_sagen", "_radio_stumm",
                     "_radio_pruefen", "_kette_aktiv"):
            setattr(d, name, types.MethodType(getattr(assi.Lisa, name), d))
        if laeuft_radio:
            radio.starten("Radio Köln", "http://x", "radio koeln")
        return d, radio, gesagt, start

    def test_spiel_aus_dem_zwischenspeicher(self):
        d, radio, gesagt, start = self._lisa()
        pfad = os.path.join(tempfile.mkdtemp(), "s.json")
        R.cache_merken("Radio Köln", {"name": "Radio Köln",
                                      "url": "http://x", "bitrate": 192}, pfad)
        with mock.patch.object(R, "SENDERLISTE", pfad), \
                mock.patch.object(R, "lieblinge_laden", lambda: []):
            self.assertTrue(d._radio_befehl("Spiel Radio Köln"))
        self.assertTrue(radio.laeuft())
        self.assertIn("Ich spiele Radio Köln.", gesagt)

    def test_kein_treffer_sagt_es(self):
        d, radio, gesagt, start = self._lisa()
        d._radio_ergebnis(None, "xyz", "")
        self.assertEqual(gesagt, ["Den Sender habe ich nicht gefunden."])
        d._radio_ergebnis(None, "xyz", "netz")
        self.assertIn("keine Verbindung", gesagt[-1])
        self.assertFalse(radio.laeuft())

    def test_aus_und_stopp(self):
        d, radio, gesagt, start = self._lisa(laeuft_radio=True)
        self.assertTrue(d._radio_befehl("Stopp"))
        self.assertFalse(radio.laeuft())
        self.assertEqual(gesagt[-1], "Radio aus.")

    def test_stopp_ohne_radio_ist_kein_radiobefehl(self):
        d, radio, gesagt, start = self._lisa()
        self.assertFalse(d._radio_befehl("Stopp"))
        self.assertEqual(gesagt, [])

    def test_welcher_sender(self):
        d, radio, gesagt, start = self._lisa(laeuft_radio=True)
        d._radio_befehl("welcher Sender läuft")
        self.assertEqual(gesagt[-1], "Es läuft Radio Köln.")

    def test_radio_an_spielt_den_letzten(self):
        d, radio, gesagt, start = self._lisa(laeuft_radio=True)
        radio.stoppen("test")
        self.assertTrue(d._radio_befehl("mach Radio an"))
        self.assertTrue(radio.laeuft())
        self.assertEqual(radio.sender["name"], "Radio Köln")

    def test_radio_an_ohne_letzten(self):
        d, radio, gesagt, start = self._lisa()
        d._radio_befehl("mach Radio an")
        self.assertEqual(gesagt, ["Welchen Sender soll ich spielen?"])
        self.assertFalse(radio.laeuft())

    def test_anruf_stoppt_das_radio_und_es_bleibt_aus(self):
        d, radio, gesagt, start = self._lisa(laeuft_radio=True)
        d._radio_stumm("Anruf kommt")
        self.assertFalse(radio.laeuft())
        self.assertEqual(len(start.aufrufe), 1)        # kein Neustart
        # Erst auf Zuruf wieder an.
        d._radio_befehl("mach Radio an")
        self.assertTrue(radio.laeuft())

    def test_im_gespraech_kein_radio(self):
        d, radio, gesagt, start = self._lisa(im_gespraech=True)
        d._radio_befehl("spiel Radio Köln")
        self.assertFalse(radio.laeuft())
        self.assertIn("Im Gespräch geht das Radio nicht.", gesagt)

    def test_leiser_lauter_ueber_befehl(self):
        d, radio, gesagt, start = self._lisa(laeuft_radio=True)
        vorher = radio.lautstaerke
        d._radio_befehl("leiser")
        self.assertEqual(radio.lautstaerke, vorher - 10)

    def test_wache_wirft_toten_sender_aus_dem_speicher(self):
        d, radio, gesagt, start = self._lisa(laeuft_radio=True)
        pfad = os.path.join(tempfile.mkdtemp(), "s.json")
        R.cache_merken("radio koeln", {"name": "Radio Köln",
                                       "url": "http://x"}, pfad)
        start.prozesse[0].ende = 1
        with mock.patch.object(R, "SENDERLISTE", pfad):
            d._radio_pruefen()
            self.assertIsNone(R.cache_holen("radio koeln", pfad))
        self.assertIn("lässt sich nicht abspielen", gesagt[-1])

    def test_ducken_ueber_zustand(self):
        import assi
        d, radio, gesagt, start = self._lisa(laeuft_radio=True)
        radio.duecken(True)
        self.assertTrue(radio.geduckt)
        radio.duecken(False)
        self.assertFalse(radio.geduckt)

    def test_notruf_stoppt_das_radio(self):
        import assi
        d, radio, gesagt, start = self._lisa(laeuft_radio=True)
        d.telefon = None
        d._notruf_waehlen = types.MethodType(assi.Lisa._notruf_waehlen, d)
        d._notruf_waehlen("112", "den Notruf", satz="")
        self.assertFalse(radio.laeuft())


class Quelltext(unittest.TestCase):
    """Zusagen, die sich am Quelltext pruefen lassen."""

    def test_zustand_duckt_und_schlaeft_hebt_auf(self):
        import assi
        import inspect
        quelle = inspect.getsource(assi.Lisa.zustand)
        self.assertIn('duecken(name != "schlaeft")', quelle)

    def test_nur_ein_start_von_mpv_in_assi(self):
        import assi
        import inspect
        self.assertNotIn("mpv", inspect.getsource(assi.Lisa._radio_befehl))

    def test_telefon_signal_stoppt_radio(self):
        import inspect
        import assi_telefon
        self.assertIn("wahl_beginnt.emit",
                      inspect.getsource(assi_telefon.Telefon.waehlen))


if __name__ == "__main__":
    unittest.main()
