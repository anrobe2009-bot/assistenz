"""Tests: Gespraechsmodus und Pause per Sprache (reine Logik)."""
import datetime
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import assi_gespraech as G
import testhilfe


class Erkennung(unittest.TestCase):
    def setUp(self):
        testhilfe.isoliere(self)

    def test_start(self):
        for t in ("Gespräch", "Gespräch starten.", "Alexa, lass uns reden", "Gesprächsmodus an"):
            self.assertTrue(G.ist_start(t), t)
        for t in ("Gespräch beenden", "Wie wird das Wetter", "Gesprächsmodus aus"):
            self.assertFalse(G.ist_start(t), t)

    def test_ende(self):
        for t in ("Ende", "Danke, das war's.", "Tschüss", "danke, das war es", "Gespräch beenden"):
            self.assertTrue(G.ist_ende(t), t)
        for t in ("Wie spät ist es", "Das Ende der Welt ist nah"):
            self.assertFalse(G.ist_ende(t), t)

    def test_pause(self):
        for t in ("Pause", "Alexa, Pause", "Hör auf zuzuhören", "hör auf zuzuhören."):
            self.assertTrue(G.ist_pause(t), t)
        self.assertFalse(G.ist_pause("Mach eine Pause im Radio an"))


class ZeitPause(unittest.TestCase):
    J = datetime.datetime(2026, 12, 9, 8, 30)

    def setUp(self):
        testhilfe.isoliere(self)

    def test_dauer(self):
        self.assertEqual(G.pause_befehl("Alexa, Pause 10 Minuten", self.J), ("zeit", 600))
        self.assertEqual(G.pause_befehl("Pause für eine halbe Stunde", self.J), ("zeit", 1800))
        self.assertEqual(G.pause_befehl("Hör mir zwei Stunden nicht zu", self.J), ("zeit", 7200))

    def test_gemessener_text_vom_09_12(self):
        # So kam der Befehl live an (assi_fehler.log 08:35:19).
        self.assertEqual(G.pause_befehl("10 Minuten Pause.", self.J),
                         ("zeit", 600))

    def test_pause_wort_ueberall_und_verhoert(self):
        for text, soll in (("Pause 10 Minuten.", 600),
                           ("Pause zehn Minuten", 600),
                           ("Pausen 10 Minuten", 600),
                           ("Bause 5 Minuten", 300),
                           ("Paul 10 Minuten", 600),
                           ("eine viertel Stunde Pause", 900),
                           ("Pause eine Dreiviertelstunde", 2700),
                           ("Pause für eine halbe Stunde", 1800),
                           ("zwei Stunden Pause", 7200),
                           ("Mach in zehn Minuten Pause", 600)):
            self.assertEqual(G.pause_befehl(text, self.J), ("zeit", soll), text)

    def test_zahlwoerter_eins_bis_sechzig(self):
        einer = ["eins", "zwei", "drei", "vier", "fuenf", "sechs", "sieben",
                 "acht", "neun", "zehn", "elf", "zwoelf", "dreizehn",
                 "vierzehn", "fuenfzehn", "sechzehn", "siebzehn",
                 "achtzehn", "neunzehn", "zwanzig"]
        for i, w in enumerate(einer, 1):
            self.assertEqual(G.pause_befehl("Pause %s Minuten" % w, self.J),
                             ("zeit", i * 60), w)
        for w, n in (("dreissig", 30), ("fünfundvierzig", 45),
                     ("fuenfunddreissig", 35), ("sechzig", 60),
                     ("einundzwanzig", 21)):
            self.assertEqual(G.pause_befehl("Pause %s Minuten" % w, self.J),
                             ("zeit", n * 60), w)

    def test_saetze_mit_ich_und_minuetige(self):
        for text in ("Ich mache jetzt 20 Minuten Pause",
                     "Ich möchte 20 Minuten Pause",
                     "Ich brauche 20 Minuten Pause",
                     "Ich möchte gerne 20 Minuten Pause",
                     "20-minütige Pause",
                     "Eine 20 minütige Pause"):
            self.assertEqual(G.pause_befehl(text, self.J), ("zeit", 1200), text)

    def test_ich_saetze_ohne_befehl(self):
        for text in ("Ich esse jetzt mein Pausenbrot",
                     "Ich brauche eine Pause von der Arbeit und muss noch "
                     "einkaufen gehen",
                     "Ich mache jetzt in der Pause 20 Minuten Sport"):
            self.assertIsNone(G.pause_befehl(text, self.J), text)

    def test_kein_falscher_alarm(self):
        for text in ("Wie wird das Wetter in 10 Minuten",
                     "Ich brauche eine Pause von der Arbeit", "Paul",
                     "Paul kommt in zehn Minuten", "Pause bis",
                     "Die Pause beginnt in zehn Minuten"):
            self.assertIsNone(G.pause_befehl(text, self.J), text)

    def test_bis(self):
        self.assertEqual(G.pause_befehl("Pause bis 9 Uhr", self.J), ("zeit", 1800))
        self.assertEqual(G.pause_befehl("Pause bis 8 Uhr", self.J),
                         ("zeit", 23.5 * 3600))

    def test_morgen_frueh_und_mitternacht(self):
        spaet = datetime.datetime(2026, 12, 31, 23, 55)
        faelle = (
            ("Pause bis 0 Uhr", spaet, 300),
            ("Pause bis 00:05", spaet, 600),
            ("Pause bis morgen früh 7 Uhr", spaet, 7 * 3600 + 300),
            ("Pause bis morgen früh um 7 Uhr", spaet, 7 * 3600 + 300),
            ("Pause bis morgen früh", spaet, 7 * 3600 + 300),
            ("Pause bis morgen früh sieben Uhr", self.J, 22.5 * 3600),
            ("Pause bis 9 Uhr", self.J.replace(hour=9, minute=0), 86400),
        )
        for text, jetzt, sekunden in faelle:
            with self.subTest(text=text, jetzt=jetzt):
                self.assertEqual(G.pause_befehl(text, jetzt), ("zeit", sekunden))

    def test_offen_und_unlesbar(self):
        self.assertEqual(G.pause_befehl("Pause", self.J), ("offen", None))
        self.assertIsNone(G.pause_befehl("Pause quatsch", self.J))
        self.assertIsNone(G.pause_befehl("Pause bis", self.J))
        self.assertIsNone(G.pause_befehl("Wie wird das Wetter", self.J))

    def test_texte(self):
        self.assertEqual(G.dauer_sagen(5400), "1 Stunde 30 Minuten")
        self.assertEqual(G.rest_text(540), "noch 9 Minuten")
        self.assertEqual(G.rest_text(541), "noch 10 Minuten")
        self.assertEqual(G.rest_text(30), "noch weniger als eine Minute")


class Uhr(unittest.TestCase):
    def test_stille(self):
        t = [0.0]
        g = G.Gespraech(stille_sek=60, uhr=lambda: t[0])
        self.assertFalse(g.abgelaufen())
        g.starten()
        t[0] = 59
        self.assertFalse(g.abgelaufen())
        g.aktivitaet()
        t[0] = 118
        self.assertFalse(g.abgelaufen())
        t[0] = 120
        self.assertTrue(g.abgelaufen())
        g.beenden()
        self.assertFalse(g.aktiv)


class PauseAblauf(unittest.TestCase):
    """Ablauf der zeitbegrenzten Pause mit einer Attrappe statt Fenster."""

    def setUp(self):
        testhilfe.isoliere(self)
        import types
        from unittest.mock import Mock, patch
        from PySide6.QtCore import QObject
        from PySide6.QtWidgets import QApplication
        import assi
        from assi_welle import Welle
        self.enterContext(patch.object(assi.DIENST, "pausiert", False))
        self.app = QApplication.instance() or QApplication([])
        sprueche = self.sprueche = []

        class Fake(QObject):
            pass
        f = Fake()
        f._mikrofon_aus = False
        from assi_pause import Pausenspeicher
        f._pause_bis = None
        f._pause_timer = Mock()
        ordner = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"XDG_STATE_HOME": ordner,
                                                   "LOCALAPPDATA": ordner}))
        f._pausenspeicher = Pausenspeicher()
        f._aufnahme = f._horcher = None
        f._gespraech = G.Gespraech()
        f._tray = types.SimpleNamespace(
            mikrofon_beschriften=lambda aus: None,
            setToolTip=lambda t: sprueche.append(("tip", t)))
        f.lbl_zustand = types.SimpleNamespace(
            setText=lambda t: sprueche.append(("lbl", t)))
        f.stimme = Mock()
        f.stimme.sprich.side_effect = lambda t, **kw: sprueche.append(("sag", t))
        self.hilfe = Mock()
        f._welle = Welle(hilfe=self.hilfe, wayland=True)
        self.addCleanup(f._welle.beenden)
        f.ring = Mock()
        f._mithoeren_starten = Mock()
        f._nachlauf = Mock()
        f._wetterschaubild = Mock()
        f.uhr = Mock()
        f._vorleser = f._denker = f._messschritt = None
        f._notruf_erkannt = Mock(return_value=None)
        f._alarm_bearbeiten = Mock(return_value=False)
        f._ohne_alexa_erlaubt = Mock(return_value=True)
        f._timer_verankern = Mock()
        klang_patch = patch.object(assi, "klang")
        klang_patch.start()
        self.addCleanup(klang_patch.stop)
        f._lauschen_stoppen = lambda: sprueche.append(("stopp", ""))
        f._lauschen_starten = lambda: f.zustand("schlaeft")
        for n in ("_pause_sprache", "_pause_sicher", "_pause_anzeigen",
                  "_pause_ablauf", "_mikrofon_umschalten",
                  "_pause_beenden", "_tray_links_geklickt", "_gespraech_satz",
                  "_bearbeiten", "_nach_dem_sprechen", "_rueckfrage_offen",
                  "_wecken", "_aufnehmen", "_verstanden", "_geweckt",
                  "_alarm_klingelt", "_erinnerung_faellig", "_klingelton",
                  "_weckwort_testen", "_mikrofon_test_aufnehmen", "_einmessen",
                  "_mikrofon_pegel_sperren", "_mikrofon_finden", "_stimme_anlernen",
                  "zustand"):
            setattr(f, n, types.MethodType(getattr(assi.Lisa, n), f))
        alt = assi._ton
        self.addCleanup(setattr, assi, "_ton", alt)
        assi._ton = lambda *a: sprueche.append(("ton", a))
        self.f = f

    def test_zeit_pause_und_fruehes_ende(self):
        f = self.f
        f._pause_sprache(600)
        self.assertTrue(f._mikrofon_aus)
        import time
        f.stimme.sprich.assert_called_once_with("Pause.", pause_bestaetigen=True)
        self.assertIn(("tip", time.strftime("Pause bis %H:%M",
                                           time.localtime(f._pause_bis))),
                      self.sprueche)
        f._pause_beenden()
        self.assertFalse(f._mikrofon_aus)
        f._pause_timer.stop.assert_called_once()
        f.stimme.sprich.assert_called_once()
        self.assertFalse(any(s[0] == "ton" for s in self.sprueche))

    def test_ablauf(self):
        f = self.f
        f._pause_sprache(600)
        f._pause_ablauf()
        self.assertTrue(f._mikrofon_aus)
        with patch("assi.time.time", return_value=f._pause_bis):
            f._pause_ablauf()
            self.assertIsNone(f._pausenspeicher.laden())
        self.assertFalse(f._mikrofon_aus)
        f.stimme.sprich.assert_called_once()

    def test_neue_instanz_startet_ohne_mikrofon_und_ansage(self):
        import assi
        self.f._pause_sprache(600)
        def aufbau(lisa):
            lisa._welle = Mock()
            lisa.lbl_zustand = Mock()

        with (patch.object(assi.Lisa, "_aufbau", autospec=True, side_effect=aufbau),
              patch.object(assi, "_Eichung") as eichung,
              patch.object(assi.TRAY, "Symbol") as tray,
              patch.object(assi, "Stimme") as stimme):
            lisa = assi.Lisa()
            self.addCleanup(lisa._pause_timer.stop)
            self.assertEqual(lisa._pause_bis, self.f._pause_bis)
            self.assertTrue(lisa._mikrofon_aus)
            self.assertTrue(lisa._pause_timer.isActive())
            self.assertTrue(stimme.return_value.pausiert)
            stimme.return_value.sprich.assert_not_called()
            eichung.assert_not_called()
            lisa._welle.sperren.assert_called_once_with(True)
            tray.return_value.setToolTip.assert_called_once()

    def test_beim_start_bereits_abgelaufene_pause(self):
        from assi_pause import Pausenspeicher
        self.f._pause_sprache(600)
        with patch("assi.time.time", return_value=self.f._pause_bis + 1):
            self.assertIsNone(Pausenspeicher().laden())

    def test_welle_waehrend_pause_aus_nachher_wieder_an(self):
        f = self.f
        for ende in (f._pause_beenden, f._tray_links_geklickt, f._pause_ablauf):
            with self.subTest(ende=ende.__name__):
                f.zustand("hoert")
                self.hilfe.senden.assert_called_with("welle hoert")
                self.hilfe.senden.reset_mock()
                self.assertTrue(f._gespraech_satz("Alexa, Pause 10 Minuten"))
                f._welle.setze("hoert")
                f._welle.freigeben(True)
                self.assertTrue(self.hilfe.senden.call_args_list)
                for aufruf in self.hilfe.senden.call_args_list:
                    self.assertEqual(aufruf.args, ("welle aus",))
                self.assertFalse(f._welle._pegeltakt.isActive())
                with patch("assi.time.time", return_value=f._pause_bis):
                    ende()
                self.hilfe.senden.assert_called_with("welle aus", starten=False)
                f.zustand("hoert")
                self.hilfe.senden.assert_called_with("welle hoert")

    def test_mikrofon_aus_respektiert_welleneinstellung_beim_einschalten(self):
        f = self.f
        f.zustand("hoert")
        f._mikrofon_umschalten()
        self.hilfe.senden.assert_called_with("welle aus", starten=False)
        f._welle.freigeben(False)
        f._mikrofon_umschalten()
        f.zustand("hoert")
        self.hilfe.senden.assert_called_with("welle aus", starten=False)

    def test_keine_reaktion_in_pause(self):
        f = self.f
        f._pause_sprache(600)
        self.sprueche.clear()
        with (patch("assi.Aufnahme") as aufnahme,
              patch("assi.DIENST") as ton,
              patch("assi_ohr.MikrofonTest") as mikrofontest):
            f._wecken()
            f._aufnehmen(nachlauf=True)
            f._aufnehmen(manuell=True)
            f._geweckt("Alexa")
            f._verstanden("Alexa, hör wieder zu.")
            f._gespraech_satz("Pause 20 Minuten")
            f._bearbeiten("Wie spät ist es?")
            f._alarm_klingelt("Wecker")
            f._erinnerung_faellig("TIMER")
            f._klingelton()
            f._weckwort_testen()
            f._mikrofon_test_aufnehmen()
            f._mikrofon_finden()
            f._stimme_anlernen()
            f._einmessen()
            aufnahme.assert_not_called()
            mikrofontest.assert_not_called()
            self.assertEqual(ton.mock_calls, [])
        self.assertTrue(f._mikrofon_aus)
        self.assertEqual(self.sprueche, [])
        f.stimme.sprich.assert_called_once()

    def test_tondienst_verwirft_signaltoene(self):
        from assi_ton import DIENST
        self.f._pause_sprache(600)
        with patch.object(DIENST, "einreihen") as einreihen:
            DIENST.beep(660, 90)
            einreihen.assert_not_called()

    def test_stimme_verwirft_auch_verspaetete_ansagen(self):
        from assi_stimme import Stimme
        stimme = Stimme()
        stimme.pausiert = True
        gesprochen = Mock()
        stimme.gesprochen.connect(gesprochen)
        with patch("assi_stimme._Sprecher") as sprecher:
            stimme.sprich("Ein Ergebnis aus dem Hintergrund")
            stimme.sprich("")
            sprecher.assert_not_called()
            gesprochen.assert_not_called()

    def test_nicht_gemeint_beendet_zuhoeren(self):
        f = self.f
        f._gespraech.starten()
        f.zustand("hoert")
        self.assertTrue(f._gespraech_satz("Du warst nicht gemeint."))
        self.assertFalse(f._gespraech.aktiv)
        self.hilfe.senden.assert_called_with("welle aus", starten=False)

    def test_stopp_blendet_welle_nach_ansage_aus(self):
        from unittest.mock import patch
        f = self.f
        f._gespraech.starten()
        f.zustand("spricht")
        f._bearbeiten("Stopp")
        self.assertFalse(f._gespraech.aktiv)
        with patch("assi.QTimer.singleShot", side_effect=lambda _, ruf: ruf()):
            f._nach_dem_sprechen()
        self.hilfe.senden.assert_called_with("welle aus", starten=False)


if __name__ == "__main__":
    unittest.main()
