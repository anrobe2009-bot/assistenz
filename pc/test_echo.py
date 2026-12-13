"""Tests zur Echounterdrueckung und zum Unterbrechen (Schritt 5,
8.12.2026). Nur Attrappen: kein pactl, kein Mikrofon, kein Lautsprecher.
"""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ASSI_LOG_DATEI", os.path.join(
    tempfile.gettempdir(), "assi_test_echo.log"))

import assi_echo as E
import assi_einstellungen as EINST
import assi_mikrofone as M
import assi_oww as OWW

INFO = """Server Name: PulseAudio (on PipeWire 1.0)
Default Sink: alsa_output.pci.hdmi-stereo
Default Source: alsa_input.usb-Sennheiser.mono-fallback
"""
LEER = ""
MIT_ECHO_QUELLEN = "61\talsa_input.usb\tPipeWire\n9\thg_echo_quelle\tPipeWire\n"
MIT_ECHO_SENKEN = "5\talsa_output.hdmi\tPipeWire\n8\thg_echo_senke\tPipeWire\n"


class Pactl:
    """Attrappe fuer E.pactl: merkt die Aufrufe, antwortet nach Liste."""

    def __init__(self, vorhanden=False, laden_ok=True, standard_danach=None):
        self.aufrufe = []
        self.vorhanden = vorhanden
        self.laden_ok = laden_ok
        self.geladen = False
        self.standard_danach = standard_danach

    def __call__(self, argumente):
        self.aufrufe.append(list(argumente))
        if argumente[:3] == ["list", "short", "sources"]:
            da = self.vorhanden or self.geladen
            return MIT_ECHO_QUELLEN if da else "61\talsa_input.usb\tPipeWire\n"
        if argumente[:3] == ["list", "short", "sinks"]:
            da = self.vorhanden or self.geladen
            return MIT_ECHO_SENKEN if da else "5\talsa_output.hdmi\tPipeWire\n"
        if argumente == ["info"]:
            if self.geladen and self.standard_danach:
                return self.standard_danach
            return INFO
        if argumente and argumente[0] == "load-module":
            if not self.laden_ok:
                return None
            self.geladen = True
            return "42\n"
        return ""


def _zuruecksetzen():
    E._zustand.update(aktiv=False, eigenes_modul=None, grund="nicht gestartet")


class AuswertungTest(unittest.TestCase):

    def test_ladebefehl_wie_hausgemacht(self):
        self.assertEqual(
            E.lade_befehl("q", "s"),
            ["load-module", "module-echo-cancel", "aec_method=webrtc",
             "source_name=hg_echo_quelle", "sink_name=hg_echo_senke",
             "source_master=q", "sink_master=s"])

    def test_standard_aus_info(self):
        self.assertEqual(E.standard_aus_info(INFO),
                         ("alsa_input.usb-Sennheiser.mono-fallback",
                          "alsa_output.pci.hdmi-stereo"))

    def test_monitor_ist_keine_standardquelle(self):
        info = "Default Sink: s\nDefault Source: s.monitor\n"
        self.assertEqual(E.standard_aus_info(info), (None, "s"))

    def test_namen(self):
        self.assertEqual(E.namen_aus_kurzliste(MIT_ECHO_QUELLEN),
                         ["alsa_input.usb", "hg_echo_quelle"])


class StartenTest(unittest.TestCase):

    def setUp(self):
        _zuruecksetzen()
        self.addCleanup(_zuruecksetzen)
        self.zeilen = []
        p = mock.patch.object(E, "_melden",
                              lambda t, s="info": self.zeilen.append(t))
        p.start()
        self.addCleanup(p.stop)
        for ziel, wert in (("schalter_an", True),
                           ("einsatz_moeglich", True)):
            q = mock.patch.object(E, ziel, return_value=wert)
            q.start()
            self.addCleanup(q.stop)
        q = mock.patch.object(E.sys, "platform", "linux")
        q.start()
        self.addCleanup(q.stop)

    def _laufen(self, pactl):
        with mock.patch.object(E, "pactl", pactl):
            return E.starten()

    def test_laedt_wenn_nicht_vorhanden(self):
        pactl = Pactl()
        self.assertTrue(self._laufen(pactl))
        laden = [a for a in pactl.aufrufe if a[0] == "load-module"]
        self.assertEqual(len(laden), 1)
        self.assertIn("source_master=alsa_input.usb-Sennheiser.mono-fallback",
                      laden[0])
        self.assertIn("sink_master=alsa_output.pci.hdmi-stereo", laden[0])
        self.assertTrue(E.aktiv())

    def test_bestehende_instanz_wird_nur_benutzt(self):
        pactl = Pactl(vorhanden=True)
        self.assertTrue(self._laufen(pactl))
        self.assertFalse([a for a in pactl.aufrufe
                          if a[0] == "load-module"])
        self.assertTrue(E.aktiv())
        self.assertEqual(E.grund(), "bestehende Instanz")

    def test_entlaedt_nie(self):
        for pactl in (Pactl(), Pactl(vorhanden=True),
                      Pactl(laden_ok=False)):
            _zuruecksetzen()
            self._laufen(pactl)
            self.assertFalse([a for a in pactl.aufrufe
                              if a[0] == "unload-module"])

    def test_ladefehler_gibt_rueckfall_und_logzeile(self):
        pactl = Pactl(laden_ok=False)
        self.assertFalse(self._laufen(pactl))
        self.assertFalse(E.aktiv())
        self.assertTrue([z for z in self.zeilen
                         if "nicht aktiv" in z
                         and "bisherigen Geraete" in z])

    def test_schalter_aus_ruft_pactl_nie(self):
        pactl = Pactl()
        with mock.patch.object(E, "schalter_an", return_value=False):
            self.assertFalse(self._laufen(pactl))
        self.assertEqual(pactl.aufrufe, [])
        self.assertFalse(E.aktiv())

    def test_ohne_pactl_rueckfall(self):
        with mock.patch.object(E, "einsatz_moeglich", return_value=False):
            self.assertFalse(self._laufen(Pactl()))
        self.assertFalse(E.aktiv())

    def test_nicht_linux_bleibt_aus(self):
        pactl = Pactl()
        with mock.patch.object(E.sys, "platform", "win32"):
            self.assertFalse(self._laufen(pactl))
        self.assertEqual(pactl.aufrufe, [])

    def test_pactl_nicht_lesbar_rueckfall(self):
        self.assertFalse(self._laufen(lambda a: None))

    def test_ausnahme_wirft_nie(self):
        def kaputt(a):
            raise RuntimeError("x")
        self.assertFalse(self._laufen(kaputt))

    def test_verschobener_standard_wird_zurueckgesetzt(self):
        verschoben = INFO.replace("alsa_output.pci.hdmi-stereo",
                                  "hg_echo_senke")
        pactl = Pactl(standard_danach=verschoben)
        self.assertTrue(self._laufen(pactl))
        self.assertIn(["set-default-sink", "alsa_output.pci.hdmi-stereo"],
                      pactl.aufrufe)

    def test_unverschobener_standard_bleibt_unangetastet(self):
        pactl = Pactl()
        self._laufen(pactl)
        self.assertFalse([a for a in pactl.aufrufe
                          if a[0].startswith("set-default")])

    def test_gewaehltes_mikrofon_wird_master(self):
        pactl = Pactl()
        with mock.patch.object(E, "pactl", pactl):
            E.starten("alsa_input.eigenes")
        laden = [a for a in pactl.aufrufe if a[0] == "load-module"][0]
        self.assertIn("source_master=alsa_input.eigenes", laden)


class WiedergabeUmgebungTest(unittest.TestCase):

    def tearDown(self):
        _zuruecksetzen()

    def test_aktiv_setzt_echo_senke(self):
        E._zustand["aktiv"] = True
        umgebung = E.fuer_wiedergabe({})
        self.assertEqual(umgebung["PULSE_SINK"], "hg_echo_senke")
        self.assertEqual(umgebung["PIPEWIRE_NODE"], "hg_echo_senke")

    def test_inaktiv_aendert_nichts(self):
        self.assertEqual(E.fuer_wiedergabe({"A": "b"}), {"A": "b"})

    def test_tondienst_nutzt_die_umgebung(self):
        import assi_ton
        E._zustand["aktiv"] = True
        self.assertEqual(assi_ton._wiedergabe_umgebung()["PULSE_SINK"],
                         "hg_echo_senke")

    def test_espeak_nutzt_die_umgebung(self):
        import assi_stimme
        E._zustand["aktiv"] = True
        self.assertEqual(assi_stimme._wiedergabe_umgebung()["PULSE_SINK"],
                         "hg_echo_senke")


class MikrofonEchoTest(unittest.TestCase):

    def setUp(self):
        self.alt = os.environ.get("PULSE_SOURCE")
        self.addCleanup(self._zurueck)
        _zuruecksetzen()

    def _zurueck(self):
        if self.alt is None:
            os.environ.pop("PULSE_SOURCE", None)
        else:
            os.environ["PULSE_SOURCE"] = self.alt
        _zuruecksetzen()
        M._AKTUELL.update(fertig=False, mikrofon=None, wirkt=False)

    def test_aufnahme_liest_von_der_echo_quelle(self):
        E._zustand["aktiv"] = True
        with mock.patch.object(M, "LINUX", True), \
                mock.patch.object(M, "aktuell_aufloesen",
                                  return_value=(None, "")):
            M.neu_aufloesen()
            self.assertEqual(os.environ["PULSE_SOURCE"], "hg_echo_quelle")
            self.assertEqual(M.sd_geraet(), (True, "pulse"))

    def test_ohne_echo_wie_bisher(self):
        os.environ.pop("PULSE_SOURCE", None)
        with mock.patch.object(M, "LINUX", True), \
                mock.patch.object(M, "aktuell_aufloesen",
                                  return_value=(None, "")):
            M.neu_aufloesen()
            self.assertNotIn("PULSE_SOURCE", os.environ)
            self.assertEqual(M.sd_geraet(), (False, None))

    def test_echo_vorbereiten_faellt_leise_zurueck(self):
        with mock.patch.object(M, "aktuell_aufloesen",
                               side_effect=RuntimeError("x")), \
                mock.patch.object(M, "neu_aufloesen",
                                  return_value=None) as neu:
            M.echo_vorbereiten()
        neu.assert_called_once()


class UnterbrechenTest(unittest.TestCase):
    """Schwelle waehrend der Ausgabe (Begruendung in assi_oww)."""

    def test_sprechschwelle_ist_ruhe_minus_005(self):
        # Seit dem 10.12.2026 (Selbstausloesung beim Sprechen) gilt
        # SPRECH_ABZUG = 0.05; test_weckwort_regler prueft denselben Wert.
        self.assertEqual(EINST.sprech_schwelle(0.50), 0.45)
        self.assertEqual(EINST.sprech_schwelle(0.20), 0.20)

    def _faden(self):
        with mock.patch.object(OWW, "schwellen",
                               return_value=(0.50, 0.35)):
            faden = OWW.WeckWort(spricht=True)
        faden._schwelle_gelesen = 1e12   # nicht neu lesen
        return faden

    def test_eigene_stimme_im_stoerbereich_loest_nicht_aus(self):
        faden = self._faden()
        t = 100.0
        # Werte aus dem Log: 0,15 bis 0,39, nie zwei Bloecke ueber 0,35.
        for wert in (0.16, 0.28, 0.39, 0.12, 0.31, 0.33, 0.39, 0.20):
            name, _ = faden._pruefe_block({"alexa": wert}, t)
            self.assertIsNone(name)
            t += 0.08

    def test_echter_ruf_loest_waehrend_der_ausgabe_aus(self):
        faden = self._faden()
        self.assertIsNone(faden._pruefe_block({"alexa": 0.46}, 100.0)[0])
        self.assertEqual(faden._pruefe_block({"alexa": 0.62}, 100.08)[0],
                         "alexa")

    def test_ruhezustand_strenger_als_sprechen(self):
        with mock.patch.object(OWW, "schwellen",
                               return_value=(0.50, 0.35)):
            faden = OWW.WeckWort(spricht=False)
        faden._schwelle_gelesen = 1e12
        faden._pruefe_block({"alexa": 0.40}, 100.0)
        self.assertIsNone(faden._pruefe_block({"alexa": 0.40}, 100.08)[0])


class NacharbeitenTest(unittest.TestCase):

    def test_ansage_nennt_nicht_mehr_google(self):
        import assi
        gesagt = []
        ich = mock.Mock()
        ich.stimme.sprich = gesagt.append
        assi.Lisa._google_rueckfall_sagen(ich)
        self.assertEqual(len(gesagt), 1)
        self.assertNotIn("Google", gesagt[0])
        self.assertIn("nicht erreichbar", gesagt[0])

    def test_ffmpeg_fehlt_wird_einmal_gemeldet(self):
        import assi_stimme as S
        zeilen = []
        S._ffmpeg_gemeldet = False
        with mock.patch.object(S.shutil, "which", return_value=None), \
                mock.patch.object(EINST, "stimme_lautstaerke",
                                  return_value=70), \
                mock.patch.object(S, "log",
                                  lambda t, a="info": zeilen.append(t)):
            for _ in range(3):
                self.assertEqual(S._lautstaerke_anwenden(b"x"), b"x")
        self.assertEqual(len([z for z in zeilen if "ffmpeg fehlt" in z]),
                         1)
        self.assertTrue([z for z in zeilen if "70 %" in z])

    def test_katja_satz_nie_unter_harper_schluessel(self):
        import assi_stimme as S
        import assi_openrouter as O
        ordner = tempfile.mkdtemp(prefix="echo_cache_")
        S._or_gesperrt_bis = 0.0
        try:
            with mock.patch.object(S, "SPEICHER", ordner), \
                    mock.patch.object(O, "stimme_an", return_value=True), \
                    mock.patch.object(O, "tempo", return_value=1.0), \
                    mock.patch.object(O, "sprechen",
                                      side_effect=O.OpenRouterFehler("x")):
                angefragt = S._dateiname("Hallo", "katja", "+0%")

                def edge(text, stimme, pfad):
                    with open(pfad, "wb") as f:
                        f.write(b"K" * 300)
                    return True
                with mock.patch.object(S, "_erzeugen_edge", edge):
                    self.assertTrue(S._erzeugen("Hallo", "katja",
                                                angefragt))
                self.assertFalse(os.path.exists(angefragt),
                                 "Katja darf nicht unter dem Harper-"
                                 "Namen liegen")
                tatsaechlich = S.abspielpfad(angefragt)
                self.assertNotEqual(tatsaechlich, angefragt)
                self.assertTrue(os.path.isfile(tatsaechlich))
                # Der Rueckfall-Name ist der normale edge-Name.
                S._or_gesperrt_bis = 0.0
                with mock.patch.object(S, "_or_aktiv",
                                       return_value=False):
                    self.assertEqual(
                        tatsaechlich,
                        S._dateiname("Hallo", "katja", "+0%"))
                # Keine Umleitung bleibt zurueck.
                self.assertEqual(S.abspielpfad(angefragt), angefragt)
        finally:
            S._or_gesperrt_bis = 0.0
            for name in os.listdir(ordner):
                os.remove(os.path.join(ordner, name))
            os.rmdir(ordner)

    def test_schluessel_enthaelt_den_sprecher(self):
        import assi_stimme as S
        with mock.patch.object(S, "_or_aktiv", return_value=False):
            katja = S._dateiname("Hallo", "katja", "+0%")
            andere = S._dateiname("Hallo", "andere", "+0%")
        self.assertNotEqual(katja, andere)


if __name__ == "__main__":
    unittest.main()
