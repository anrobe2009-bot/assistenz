"""Tests Block 377: der grosse Anruf-Knopf als eigenes Fenster.

Ohne echten Anruf, ohne PJSIP, ohne Hilfsprozess (Attrappen). Es
erscheint nichts auf dem echten Bildschirm (Plattform offscreen). Namen
und Nummern sind erfunden.
"""

import logging
import os
import re
import types
from time import monotonic
from unittest.mock import patch
import unittest

_LOGGER = logging.getLogger("assistenz")
_LOGGER.disabled = True
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QPoint, QRect, Qt, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from assi_anruffenster import AnrufFenster
import assi_anrufknopf as AK
import assi_farben as FARBEN
import assi_knopffenster as K
import assi_randanzeige as R

NUMMER = "0123456789"
BILDSCHIRME = [QRect(0, 0, w, h) for w, h in (
    (640, 480), (960, 720), (1280, 960), (1920, 1080), (2560, 1440),
    (2400, 600), (640, 1600))]


def _app():
    return QApplication.instance() or QApplication([])


class FakeProzess(QObject):
    """Attrappe des Hilfsprozesses: merkt die Zeilen, meldet Klicks."""
    zeile = Signal(str)

    def __init__(self, gelingt=True):
        super().__init__()
        self.zeilen = []
        self.gelingt = gelingt

    def senden(self, text, starten=True):
        if not self.gelingt:
            return False
        self.zeilen.append(text)
        return True


class GeometrieTest(unittest.TestCase):
    def test_unten_mitte_halbe_breite_nie_ausserhalb(self):
        for schirm in BILDSCHIRME:
            faktor = 1.0
            r = K.knopf_rechteck(schirm, faktor)
            self.assertTrue(schirm.contains(r), (schirm, r))
            soll = max(240, round(schirm.width() * 0.5))
            self.assertEqual(r.width(), min(soll, schirm.width()))
            self.assertLessEqual(abs(r.center().x()
                                     - schirm.center().x()), 1)
            self.assertGreater(r.y(), schirm.height() / 2.0, "unten")
            # Abstand zum unteren Rand
            self.assertGreater(schirm.height() - (r.y() + r.height()), 0)
            self.assertGreaterEqual(r.height(), 120)
            erwartet = max(120, round(schirm.height() * 0.22))
            # Hoechstens halb so hoch wie breit (hohe, schmale Schirme).
            erwartet = min(erwartet, max(120, r.width() // 2))
            self.assertAlmostEqual(r.height(), erwartet, delta=1)

    def test_mindestgroesse_mal_massstab(self):
        klein = QRect(0, 0, 640, 480)
        r = K.knopf_rechteck(klein, 2.0)
        self.assertGreaterEqual(r.width(), 480)
        self.assertGreaterEqual(r.height(), 240)
        self.assertTrue(klein.contains(K.knopf_rechteck(klein, 3.0)))

    def test_kontrast_der_schrift(self):
        self.assertGreaterEqual(FARBEN.kontrast(K.TEXT, K.ROT), 4.5)
        self.assertGreaterEqual(FARBEN.kontrast(K.TEXT, K.GRUEN), 4.5)

    def test_rot_ist_die_farbe_der_kachel(self):
        import assi_telefonbild as TB
        self.assertEqual(K.ROT, TB.ROT)
        self.assertEqual(K.GRUEN, TB.GRUEN)


class TextTest(unittest.TestCase):
    def test_keine_nummer_im_text(self):
        for t in (NUMMER, "030 555 123", "+49 1 23 45 6", "Nr 12345"):
            self.assertEqual(K.text_sicher(t), "unbekannt", t)
        self.assertEqual(K.text_sicher("Handy"), "Handy")
        self.assertEqual(K.text_sicher("Anna Beispiel"), "Anna Beispiel")
        self.assertEqual(K.text_sicher("Nina 2"), "Nina 2")
        self.assertEqual(K.text_sicher(None), "")


class SteuerungTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()

    def _knopf(self, aktiv=False, gelingt=True):
        self.p = FakeProzess(gelingt)
        self.aktiv = [aktiv]
        self.logs = []
        self._log = AK.log
        AK.log = lambda t, art="info": self.logs.append(t)
        self.addCleanup(setattr, AK, "log", self._log)
        k = AK.AnrufKnopf(prozess=self.p, wayland=True)
        self.addCleanup(k.beenden)
        return k

    def _befehl(self, zeile):
        import json
        self.assertTrue(zeile.startswith("knopf "), zeile)
        return json.loads(zeile[len("knopf "):])

    def test_erscheint_bei_allen_anrufereignissen(self):
        k = self._knopf()
        erwartet = (("waehlt", "auflegen", "Wird gewählt"),
                    ("ruft", "auflegen", "Es klingelt"),
                    ("gespraech", "auflegen", "Gespräch läuft"),
                    ("eingehend", "eingehend", "Es klingelt"))
        for lage, art, zustand in erwartet:
            k.setze_lage(lage, "Handy")
            letzter = self._befehl(self.p.zeilen[-1])
            self.assertEqual(letzter["art"], art, lage)
            self.assertEqual(letzter["zustand"], zustand, lage)
            self.assertEqual(letzter["name"], "Handy")

    def test_verschwindet_bei_ende_und_dienstausfall(self):
        k = self._knopf()
        k.setze_lage("gespraech", "Handy")
        k.setze_lage("")                       # beendet / Ausfall
        self.assertEqual(self.p.zeilen[-1], "knopf aus")
        k.setze_lage("waehlt")
        k.setze_lage("")
        self.assertEqual(self.p.zeilen[-1], "knopf aus")

    def test_fenster_bleibt_zwischen_notrufschritten(self):
        k = self._knopf()
        k.setze_notruf(True)
        k.setze_lage("waehlt", "Handy")
        k.setze_lage("")
        inhalt = self._befehl(self.p.zeilen[-1])
        self.assertTrue(inhalt["notruf"])
        self.assertIsNone(inhalt["beginn"])
        k.setze_notruf(False)
        self.assertEqual(self.p.zeilen[-1], "knopf aus")

    def test_gleicher_inhalt_wird_nicht_mehrfach_gesendet(self):
        k = self._knopf()
        k.setze_lage("waehlt", "Handy")
        k._auswerten()
        k._auswerten()
        self.assertEqual(len(self.p.zeilen), 1)

    def test_klicks_kommen_als_signal(self):
        k = self._knopf()
        klicks = []
        k.geklickt.connect(klicks.append)
        for zeile in ("geklickt:auflegen", "geklickt:annehmen",
                      "geklickt:ablehnen", "geklickt:ende",
                      "geklickt:", "Quatsch"):
            self.p.zeile.emit(zeile)
        self.assertEqual(klicks, ["auflegen", "annehmen", "ablehnen"])

    def test_nummer_darf_im_fenster_stehen_und_bleibt_aus_dem_log(self):
        k = self._knopf()
        k.setze_lage("waehlt", NUMMER)
        k.setze_lage("ruft")
        self.assertEqual(self._befehl(self.p.zeilen[-1])["name"], NUMMER)
        self.assertNotIn(NUMMER, " ".join(self.logs))

    def test_lokaler_rueckfall_wenn_der_hilfsprozess_nicht_startet(self):
        p = FakeProzess(gelingt=False)
        k = AK.AnrufKnopf(prozess=p, wayland=True,
                          fenster_fabrik=lambda: AnrufFenster(Merkposition()))
        self.addCleanup(k.beenden)
        k.setze_lage("waehlt", "Handy")
        self.assertTrue(k.verfuegbar)
        self.assertTrue(k._fenster.isVisible())

    def test_nur_ein_log_beim_start_des_hilfsprozesses(self):
        zeilen = []
        original = R.log
        R.log = lambda t, art="info": zeilen.append((art, t))

        def kaputt():
            raise OSError("kein X-Server")
        try:
            h = R.HilfsProzess(starter=kaputt)
            k = AK.AnrufKnopf(prozess=h, wayland=True,
                              fenster_fabrik=lambda: AnrufFenster(Merkposition()))
            k.setze_lage("waehlt", "Handy")
            k.setze_lage("gespraech", "Handy")
            k.setze_lage("")
            k.setze_lage("eingehend", "Anna")
            k.beenden()
        finally:
            R.log = original
        self.assertEqual(len(zeilen), 1, zeilen)
        self.assertEqual(zeilen[0][0], "info")
        self.assertTrue(k.verfuegbar)

    def test_ohne_wayland_ein_eigenes_fenster(self):
        gebaut = []

        class Fenster(QObject):
            geklickt = Signal(str)

            def __init__(self):
                super().__init__()
                self.sichtbar = False
                self.daten = None
                gebaut.append(self)

            def anzeigen(self, daten, schirm):
                self.daten = (daten["art"], daten["zustand"], daten["name"])
                self.show()

            def isVisible(self):
                return self.sichtbar

            def show(self):
                self.sichtbar = True

            def hide(self):
                self.sichtbar = False
        k = AK.AnrufKnopf(prozess=None, wayland=False,
                          bildschirm=lambda: BILDSCHIRME[1],
                          fenster_fabrik=Fenster)
        k.setze_lage("waehlt", "Handy")
        self.assertTrue(gebaut[0].sichtbar)
        self.assertEqual(gebaut[0].daten, ("auflegen", "Wird gewählt",
                                           "Handy"))
        klicks = []
        k.geklickt.connect(klicks.append)
        gebaut[0].geklickt.emit("auflegen")
        self.assertEqual(klicks, ["auflegen"])
        k.setze_lage("")
        self.assertFalse(gebaut[0].sichtbar)
        k.beenden()


class StoppKnopfTest(unittest.TestCase):
    """Block 378: der gelbe Stopp-Knopf beim Klingeln eines Alarms."""

    @classmethod
    def setUpClass(cls):
        _app()

    def _knopf(self, aktiv=False):
        import json
        self.json = json
        self.p = FakeProzess()
        self.aktiv = [aktiv]
        k = AK.AnrufKnopf(prozess=self.p, wayland=True)
        self.addCleanup(k.beenden)
        return k

    def test_erscheint_nur_beim_klingeln(self):
        k = self._knopf()
        self.assertEqual(self.p.zeilen, [])
        k.setze_alarm("")
        self.assertEqual(self.p.zeilen, [])
        k.setze_alarm("Wecker.")
        befehl = self.json.loads(self.p.zeilen[-1][len("knopf "):])
        self.assertEqual(befehl, {"art": "stopp", "zustand": "Wecker.",
                                  "name": ""})
        k.setze_alarm("")
        self.assertEqual(self.p.zeilen[-1], "knopf aus")

    def test_auch_bei_aktivem_hauptfenster(self):
        k = self._knopf(aktiv=True)
        k.setze_alarm("Timer abgelaufen.")
        self.assertEqual(len(self.p.zeilen), 1)

    def test_text_wird_bei_jeder_wiederholung_aktualisiert(self):
        k = self._knopf()
        k.setze_alarm("Wecker.")
        k.setze_alarm("Wecker.")
        self.assertEqual(len(self.p.zeilen), 1, "gleicher Inhalt: nichts neu")
        k.setze_alarm("Timer abgelaufen. Wecker.")
        self.assertEqual(len(self.p.zeilen), 2)

    def test_klick_stopp_kommt_als_signal(self):
        k = self._knopf()
        klicks = []
        k.geklickt.connect(klicks.append)
        self.p.zeile.emit("geklickt:stopp")
        self.assertEqual(klicks, ["stopp"])

    def test_ein_anruf_geht_vor(self):
        k = self._knopf()
        k.setze_alarm("Wecker.")
        k.setze_lage("waehlt", "Handy")
        befehl = self.json.loads(self.p.zeilen[-1][len("knopf "):])
        self.assertEqual(befehl["art"], "auflegen")
        k.setze_lage("")                  # Anruf vorbei, Alarm klingelt
        befehl = self.json.loads(self.p.zeilen[-1][len("knopf "):])
        self.assertEqual(befehl["art"], "stopp")

    def test_kein_rufnummer_im_stopp_text(self):
        k = self._knopf()
        k.setze_alarm("In 30 Minuten: Anruf 0123456789")
        self.assertNotIn("0123456789", self.p.zeilen[-1])

    def test_fenster_stopp_gelb_klick_und_lage(self):
        f = K.KnopfFenster()
        f.setze("stopp", "Wecker.", "", BILDSCHIRME[3], 1.0)
        f.show()
        klicks = []
        f.geklickt.connect(klicks.append)
        QTest.mouseClick(f, Qt.LeftButton, Qt.NoModifier, f.rect().center())
        QTest.mouseClick(f, Qt.LeftButton, Qt.NoModifier, QPoint(3, 3))
        self.assertEqual(klicks, ["stopp", "stopp"])
        self.assertEqual(f.geometry(),
                         K.knopf_rechteck(BILDSCHIRME[3], 1.0, "stopp"))
        f.close()

    def test_gelb_kommt_aus_assi_farben_und_hat_kontrast(self):
        self.assertEqual(K.GELB, FARBEN.farbe("achtung")["rand"])
        self.assertGreaterEqual(FARBEN.kontrast(K.TEXT, K.GELB), 4.5)

    def test_hilfsprozess_kennt_stopp(self):
        import assi_rand_prozess as H
        art, daten, _ = H.befehl_auswerten(
            'knopf {"art": "stopp", "zustand": "Wecker.", "name": ""}')
        self.assertEqual((art, daten["art"]), ("knopf", "stopp"))


class Merkposition:
    def __init__(self):
        self.punkt = None

    def value(self, schluessel, type):
        return self.punkt

    def setValue(self, schluessel, punkt):
        self.punkt = punkt


class KompaktfensterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()

    def setUp(self):
        self.position = Merkposition()
        self.steuerung = AK.AnrufKnopf(
            fenster_fabrik=lambda: AnrufFenster(self.position))
        self.addCleanup(self.steuerung.beenden)

    def test_eingehend_enter_annimmt_und_escape_auflegt(self):
        self.steuerung.setze_lage("eingehend", "Anna")
        fenster = self.steuerung._fenster
        aktionen = []
        self.steuerung.geklickt.connect(aktionen.append)
        self.assertEqual(fenster.annehmen.accessibleName(), "Annehmen")
        self.assertIn("Anna", fenster.annehmen.accessibleDescription())
        self.assertEqual(fenster.auflegen.accessibleName(), "Auflegen")
        self.assertTrue(fenster.windowFlags() & Qt.WindowStaysOnTopHint)
        QTest.keyClick(fenster.auflegen, Qt.Key_Return)
        QTest.keyClick(fenster.annehmen, Qt.Key_Escape)
        self.assertEqual(aktionen, ["annehmen", "auflegen"])
        self.steuerung.setze_lage("gespraech")
        self.assertFalse(fenster.annehmen.isVisible())
        QTest.keyClick(fenster.auflegen, Qt.Key_Return)
        self.assertEqual(aktionen, ["annehmen", "auflegen"])
        self.steuerung.setze_lage("")
        self.assertFalse(fenster.isVisible())

    def test_position_und_gespraechsdauer(self):
        self.steuerung.setze_lage("waehlt", NUMMER)
        fenster = self.steuerung._fenster
        self.assertEqual(fenster._name.text(), NUMMER)
        self.assertLessEqual(fenster.width(), 360)
        self.assertNotIn("00:00", fenster._status.text())
        fenster.move(100, 120)
        position = fenster.pos()
        with patch("assi_anrufknopf.monotonic", return_value=monotonic() - 69):
            self.steuerung.setze_lage("gespraech")
        self.assertIn("01:09", fenster._status.text())
        self.assertEqual(fenster.pos(), position)
        self.steuerung.setze_lage("")
        self.steuerung.setze_lage("waehlt", "Anna")
        self.assertEqual(fenster.pos(), position)

    def test_notruf_abbrechen_und_anzeige(self):
        self.steuerung.setze_notruf(True)
        fenster = self.steuerung._fenster
        aktionen = []
        self.steuerung.geklickt.connect(aktionen.append)
        self.assertTrue(fenster._notruf.isVisible())
        self.assertEqual(fenster._notruf.text(), "Notrufkette läuft")
        QTest.mouseClick(fenster.abbrechen, Qt.LeftButton)
        self.assertEqual(aktionen, ["abbrechen"])
        self.steuerung.setze_notruf(False)
        self.assertFalse(fenster.isVisible())


class FensterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()

    def test_flags_kein_fokus_aber_klickbar(self):
        f = K.KnopfFenster()
        flags = f.windowFlags()
        for fl in (Qt.WindowDoesNotAcceptFocus, Qt.WindowStaysOnTopHint,
                   Qt.Tool, Qt.FramelessWindowHint):
            self.assertTrue(flags & fl, fl)
        self.assertFalse(flags & Qt.WindowTransparentForInput,
                         "der Knopf muss Klicks annehmen")
        self.assertEqual(f.focusPolicy(), Qt.NoFocus)
        self.assertTrue(f.testAttribute(Qt.WA_ShowWithoutActivating))

    def test_klick_irgendwo_loest_aus(self):
        f = K.KnopfFenster()
        f.setze("auflegen", "Gespräch läuft", "Handy", BILDSCHIRME[3], 1.0)
        f.show()
        klicks = []
        f.geklickt.connect(klicks.append)
        for punkt in (QPoint(5, 5), f.rect().center(),
                      QPoint(f.width() - 5, f.height() - 5)):
            QTest.mouseClick(f, Qt.LeftButton, Qt.NoModifier, punkt)
        self.assertEqual(klicks, ["auflegen"] * 3)
        f.close()

    def test_eingehend_zwei_haelften(self):
        f = K.KnopfFenster()
        f.setze("eingehend", "Es klingelt", "Anna", BILDSCHIRME[3], 1.0)
        f.show()
        klicks = []
        f.geklickt.connect(klicks.append)
        QTest.mouseClick(f, Qt.LeftButton, Qt.NoModifier,
                         QPoint(f.width() // 4, f.height() // 2))
        QTest.mouseClick(f, Qt.LeftButton, Qt.NoModifier,
                         QPoint(f.width() * 3 // 4, f.height() // 2))
        self.assertEqual(klicks, ["annehmen", "ablehnen"])
        f.close()

    def test_fenster_liegt_unten_in_der_mitte(self):
        for schirm in BILDSCHIRME:
            f = K.KnopfFenster()
            f.setze("auflegen", "Es klingelt", "Handy", schirm, 1.0)
            self.assertEqual(f.geometry(), K.knopf_rechteck(schirm, 1.0))
            f.close()


class HilfsprozessBefehlTest(unittest.TestCase):
    def test_befehle_des_knopfes(self):
        import assi_rand_prozess as H
        art, daten, _ = H.befehl_auswerten(
            'knopf {"art": "auflegen", "zustand": "Es klingelt", '
            '"name": "Handy"}')
        self.assertEqual(art, "knopf")
        self.assertEqual(daten["art"], "auflegen")
        self.assertEqual(H.befehl_auswerten("knopf aus"),
                         ("knopf", "aus", None))
        self.assertEqual(H.befehl_auswerten("knopf kaputt{"),
                         (None, None, None))
        # Der Rahmen bleibt unbeeintraechtigt.
        self.assertEqual(H.befehl_auswerten("an #ff4fd8 mittel"),
                         ("an", "#ff4fd8", "mittel"))
        self.assertEqual(H.befehl_auswerten("aus")[0], "aus")

    def test_rahmen_und_knopf_teilen_einen_prozess(self):
        p = FakeProzess()
        r = R.Randanzeige(wayland=True, prozess=p)
        self.assertIs(r.prozess, p)


class HostTest(unittest.TestCase):
    """Die Haupt-Anwendung: Lagen und Klicks wie bei der Kachel."""

    def setUp(self):
        import testhilfe
        testhilfe.isoliere(self)

    def _host(self):
        import assi
        import test_telefon_linux as T
        d = T._lisa("gespraech")
        d.lagen = []
        d._anrufknopf = types.SimpleNamespace(
            setze_lage=lambda lage, name="": d.lagen.append(lage),
            verfuegbar=True)
        d._knopf_hinweis_gesagt = False
        for name in ("_knopf_geklickt", "_knopf_hinweis"):
            setattr(d, name, types.MethodType(getattr(assi.Lisa, name), d))
        return d

    def test_klick_sendet_auflegen_nie_ende(self):
        d = self._host()
        d._knopf_geklickt("auflegen")
        self.assertEqual(d.telefon.befehle, ["auflegen"])
        self.assertEqual(d.lagen, [])
        d = self._host()
        d._knopf_geklickt("annehmen")
        self.assertEqual(d.telefon.befehle, ["annehmen"])
        d = self._host()
        d._knopf_geklickt("ablehnen")
        self.assertEqual(d.telefon.befehle, ["ablehnen"])
        self.assertNotIn("ende", d.telefon.befehle)

    def test_ereignisse_setzen_die_lage(self):
        d = self._host()
        d._telefon_laeuft = False
        d._telefon_verbunden("Anna")
        d._telefon_ruft()
        d._telefon_beendet("Normal")
        self.assertEqual(d.lagen, ["gespraech", "ruft", ""])
        self.assertNotIn("fenster", d.ereignisse)

    def test_hinweis_nur_ohne_knopf_und_einmal_pro_anruf(self):
        d = self._host()
        self.assertEqual(d._knopf_hinweis(), "")
        d._anrufknopf.verfuegbar = False
        self.assertEqual(d._knopf_hinweis(),
                         " Auflegen mit Escape im Fenster der Assistenz.")
        self.assertEqual(d._knopf_hinweis(), "")
        d._telefon_beendet("Normal")           # naechster Anruf
        self.assertEqual(d._knopf_hinweis(),
                         " Auflegen mit Escape im Fenster der Assistenz.")

    def test_verbunden_sagt_den_hinweis_ohne_knopf(self):
        d = self._host()
        d._telefon_laeuft = False
        d._anrufknopf.verfuegbar = False
        d._telefon_verbunden("Anna")
        self.assertEqual(d.gesagt, ["Verbunden. Auflegen mit Escape im "
                                    "Fenster der Assistenz."])

    def test_dashboard_zeigt_keine_zweite_anrufkachel(self):
        from assi import Lisa
        d = self._host()
        d.telefonfeld.hide = lambda: d.ereignisse.append("kachel_aus")
        d._grossanzeige = types.SimpleNamespace(
            verbergen=lambda: d.ereignisse.append("grossanzeige_aus"))
        Lisa._telefon_da(d)
        self.assertEqual(d.ereignisse, ["kachel_aus", "grossanzeige_aus"])

    def test_sprachbefehle_mit_weckwort(self):
        from assi import Lisa
        d = self._host()
        d.telefon.es_klingelt = True
        self.assertTrue(Lisa._anruf_sprachbefehl(d, "Alexa, annehmen"))
        d.telefon.es_klingelt = False
        d.telefon.im_gespraech = True
        self.assertTrue(Lisa._anruf_sprachbefehl(d, "Alexa, leg auf."))
        self.assertEqual(d.telefon.befehle, ["annehmen", "auflegen"])

    def test_hauptfenster_aktiv(self):
        import assi
        fenster = types.SimpleNamespace(
            isVisible=lambda: True, isActiveWindow=lambda: True,
            isMinimized=lambda: False)
        self.assertTrue(assi.Lisa._hauptfenster_aktiv(fenster))
        fenster.isActiveWindow = lambda: False
        self.assertFalse(assi.Lisa._hauptfenster_aktiv(fenster))
        fenster.isActiveWindow = lambda: True
        fenster.isMinimized = lambda: True
        self.assertFalse(assi.Lisa._hauptfenster_aktiv(fenster))
        fenster.isMinimized = lambda: False
        fenster.isVisible = lambda: False
        self.assertFalse(assi.Lisa._hauptfenster_aktiv(fenster))


if __name__ == "__main__":
    unittest.main()
