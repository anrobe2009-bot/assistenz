"""Tests Block 375: Rahmen versperrt nie etwas, Rueckfrage vor Anrufen aus,
Ja-Erkennung.

Ohne Mikrofon, ohne Netz, ohne Anruf. Der Rahmen wird mit Attrappen fuer
Bildschirm und Hilfsprozess geprueft; auf dem echten Bildschirm erscheint
dabei nichts (Plattform offscreen).
"""

import logging
import os
import types
import unittest

_LOGGER = logging.getLogger("assistenz")
_LOGGER.disabled = True
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication

import assi_randanzeige as R

BILDSCHIRME = [QRect(0, 0, w, h) for w, h in (
    (640, 480), (960, 720), (1280, 960), (1920, 1080), (2560, 1440),
    (2400, 600), (640, 1600))]


def _app():
    return QApplication.instance() or QApplication([])


class GeometrieTest(unittest.TestCase):
    def test_mitte_ist_frei_in_allen_groessen_und_stufen(self):
        for schirm in BILDSCHIRME:
            for stufe in R.BREITEN:
                breite = R.breite_in_pixel(schirm, stufe, 1.0)
                streifen = R.streifen_rechtecke(schirm, breite)
                self.assertEqual(len(streifen), 4)
                # innen: alles ausser dem Rand
                innen = schirm.adjusted(breite, breite, -breite, -breite)
                for r in streifen:
                    self.assertTrue(schirm.contains(r), (schirm, r))
                    self.assertFalse(r.intersects(innen),
                                     "Streifen ragt in die Mitte")
                # Der Mittelpunkt liegt in keinem Streifen.
                for r in streifen:
                    self.assertFalse(r.contains(schirm.center()))
                # Keine Ueberlappung der Streifen untereinander.
                for i, a in enumerate(streifen):
                    for b in streifen[i + 1:]:
                        self.assertFalse(a.intersects(b))
                # Flaeche: nur ein schmaler Rand.
                flaeche = sum(r.width() * r.height() for r in streifen)
                # Seit 09.12.2026 doppelt so dick (der Benutzer: zu unscheinbar).
                self.assertLess(flaeche / float(schirm.width()
                                                * schirm.height()), 0.15)

    def test_breite_mindestens_6_pixel_mal_massstab(self):
        klein = QRect(0, 0, 640, 480)
        self.assertGreaterEqual(R.breite_in_pixel(klein, "schmal", 1.0), 6)
        self.assertGreaterEqual(R.breite_in_pixel(klein, "schmal", 2.0), 12)
        gross = QRect(0, 0, 2560, 1440)
        self.assertEqual(R.breite_in_pixel(gross, "schmal", 1.0),
                         round(1440 * R.BREITEN["schmal"]))

    def test_quelltext_hat_kein_vollbildfenster_mehr(self):
        quelle = open(R.__file__, encoding="utf-8").read()
        # Der Code (nicht die Erklaerung im Kopf) nutzt es nicht mehr.
        code = quelle.split('"""', 2)[2]
        self.assertNotIn("virtualGeometry", code)
        self.assertIn("WindowTransparentForInput", code)
        self.assertIn("WindowDoesNotAcceptFocus", code)


class StreifenFensterTest(unittest.TestCase):
    """X11 und Windows: vier eigene Fenster."""

    @classmethod
    def setUpClass(cls):
        _app()

    def _rahmen(self, schirm):
        r = R.Randanzeige(bildschirm=lambda: schirm, wayland=False)
        r.setze("hoert")
        return r

    def test_vier_fenster_nehmen_nichts_an_und_bedecken_die_mitte_nicht(self):
        for schirm in BILDSCHIRME:
            r = self._rahmen(schirm)
            fenster = r.fenster()
            self.assertEqual(len(fenster), 4)
            breite = R.breite_in_pixel(schirm, "mittel", r._faktor(schirm))
            innen = schirm.adjusted(breite, breite, -breite, -breite)
            for f in fenster:
                flags = f.windowFlags()
                for fl in (Qt.WindowTransparentForInput,
                           Qt.WindowDoesNotAcceptFocus, Qt.Tool,
                           Qt.FramelessWindowHint):
                    self.assertTrue(flags & fl, fl)
                self.assertTrue(f.testAttribute(
                    Qt.WA_TransparentForMouseEvents))
                self.assertTrue(f.testAttribute(Qt.WA_ShowWithoutActivating))
                self.assertEqual(f.focusPolicy(), Qt.NoFocus)
                self.assertFalse(f.geometry().intersects(innen),
                                 "Fenster ragt in die Mitte")
                self.assertFalse(f.geometry().contains(schirm.center()))
                self.assertTrue(f.isVisible())
            r.setze("schlaeft")
            self.assertFalse(any(f.isVisible() for f in fenster))
            r.beenden()

    def test_rahmen_aus_zeigt_nichts_und_an_zeigt_wieder(self):
        r = self._rahmen(BILDSCHIRME[1])
        r.freigeben(False)
        self.assertFalse(any(f.isVisible() for f in r.fenster()))
        r.freigeben(True)
        self.assertTrue(all(f.isVisible() for f in r.fenster()))
        r.beenden()

    def test_schlaeft_zeigt_keinen_rahmen(self):
        r = R.Randanzeige(bildschirm=lambda: BILDSCHIRME[1], wayland=False)
        r.setze("schlaeft")
        self.assertEqual(r.fenster(), [])

    def test_breitenstufe_aendert_die_streifen(self):
        r = self._rahmen(BILDSCHIRME[3])
        schmal = r.fenster()[0].height()
        r.breite_setzen("breit")
        self.assertGreater(r.fenster()[0].height(), schmal)
        r.beenden()


class _Pipe:
    def __init__(self):
        self.zeilen = []
        self.zu = False

    def write(self, daten):
        self.zeilen.append(daten.decode("utf-8").strip())

    def flush(self):
        pass

    def close(self):
        self.zu = True


class _Prozess:
    def __init__(self):
        self.stdin = _Pipe()
        self.beendet = False

    def wait(self, timeout=None):
        self.beendet = True

    def terminate(self):
        self.beendet = True


class WaylandTest(unittest.TestCase):
    """Wayland: kein eigenes Fenster im Prozess der Assistenz; ein
    Hilfsprozess (XWayland) zeichnet. Faellt er aus, bleibt der Rahmen
    aus und nichts bricht."""

    @classmethod
    def setUpClass(cls):
        _app()

    def test_wayland_zweig_oeffnet_kein_eigenes_fenster(self):
        p = _Prozess()
        r = R.Randanzeige(bildschirm=lambda: BILDSCHIRME[1], wayland=True,
                          starter=lambda: p)
        self.assertEqual(r.modus, "prozess")
        r.setze("spricht")
        self.assertEqual(r.fenster(), [])
        self.assertEqual(p.stdin.zeilen, ["an #ffcc33 mittel"])
        r.breite_setzen("breit")
        self.assertEqual(p.stdin.zeilen[-1], "an #ffcc33 breit")
        r.setze("schlaeft")
        self.assertEqual(p.stdin.zeilen[-1], "aus")
        r.freigeben(False)
        r.setze("hoert")
        self.assertEqual(p.stdin.zeilen[-1], "aus", "Schalter aus")
        r.beenden()
        self.assertEqual(p.stdin.zeilen[-1], "ende")
        self.assertTrue(p.stdin.zu)

    def test_ohne_farbe_wird_der_hilfsprozess_nicht_gestartet(self):
        gestartet = []
        r = R.Randanzeige(wayland=True,
                          starter=lambda: gestartet.append(1) or _Prozess())
        r.setze("schlaeft")
        r.freigeben(False)
        self.assertEqual(gestartet, [])

    def test_start_scheitert_rahmen_bleibt_aus_einmal_im_log(self):
        zeilen = []
        original = R.log
        R.log = lambda t, art="info": zeilen.append(t)

        def kaputt():
            raise OSError("kein X-Server")
        try:
            r = R.Randanzeige(wayland=True, starter=kaputt)
            r.setze("hoert")
            r.setze("denkt")
            r.setze("spricht")
        finally:
            R.log = original
        self.assertEqual(r.modus, "aus")
        self.assertEqual(r.fenster(), [])
        self.assertEqual(len(zeilen), 1, zeilen)
        self.assertNotIn("kein X-Server", zeilen[0])   # nur der Typ

    def test_hilfsprozess_befehle(self):
        import assi_rand_prozess as H
        self.assertEqual(H.befehl_auswerten("an #ff4fd8 mittel\n"),
                         ("an", "#ff4fd8", "mittel"))
        self.assertEqual(H.befehl_auswerten("an #ff4fd8"),
                         ("an", "#ff4fd8", "mittel"))
        self.assertEqual(H.befehl_auswerten("aus")[0], "aus")
        self.assertEqual(H.befehl_auswerten("ende")[0], "ende")
        self.assertEqual(H.befehl_auswerten("quatsch"), (None, None, None))
        self.assertEqual(H.befehl_auswerten("")[0], None)

    def test_der_hilfsprozess_laeuft_unter_xcb(self):
        import inspect
        quelle = inspect.getsource(R.HilfsProzess._standard_starten)
        self.assertIn('"xcb"', quelle)
        self.assertIn("assi_rand_prozess", open(R.__file__,
                                                encoding="utf-8").read())


class TraySymbolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _app()

    def test_zustandsfarbe_im_symbol(self):
        import assi_tray as T
        farbe = R.FARBEN["hoert"]
        bild = T.symbol(farbe).pixmap(256, 256).toImage()
        pixel = bild.pixelColor(20, 128).name()
        self.assertEqual(pixel, farbe)
        gold = T.symbol().pixmap(256, 256).toImage().pixelColor(20, 128)
        self.assertEqual(gold.name(), T.RING)


# ------------------------------------------------------ Rueckfrage

class EinstellungTest(unittest.TestCase):
    def setUp(self):
        import assi_einstellungen as E
        self.E = E
        self._alt = (E.lade_einstellungen, E.speichere_einstellungen)
        self.daten = {}
        self.gespeichert = []
        E.lade_einstellungen = lambda: dict(self.daten)
        E.speichere_einstellungen = lambda d: (
            self.gespeichert.append(dict(d)), self.daten.update(d))

    def tearDown(self):
        self.E.lade_einstellungen, self.E.speichere_einstellungen = self._alt

    def test_standard_ist_aus(self):
        self.assertFalse(self.E.anruf_nachfragen())
        import assi_anruf as A
        self.assertFalse(A.nachfragen_standard())

    def test_migration_schaltet_an_einmalig_aus(self):
        self.daten = {"telefon": {"aktiv": True, "nachfragen": True}}
        self.assertTrue(self.E.anruf_nachfragen())
        self.assertTrue(self.E.anruf_nachfragen_abschalten_einmalig())
        self.assertFalse(self.E.anruf_nachfragen())
        self.assertEqual(self.daten["telefon"]["aktiv"], True)
        self.assertTrue(self.daten["telefon"]["nachfragen_migriert"])

    def test_spaetere_bewusste_einschaltung_bleibt(self):
        self.daten = {"telefon": {"nachfragen": True}}
        self.E.anruf_nachfragen_abschalten_einmalig()
        self.daten["telefon"]["nachfragen"] = True     # Der Benutzer schaltet an
        self.assertFalse(self.E.anruf_nachfragen_abschalten_einmalig())
        self.assertTrue(self.E.anruf_nachfragen())
        self.assertEqual(len(self.gespeichert), 1, "nur einmal geschrieben")

    def test_migration_ohne_wert(self):
        self.assertTrue(self.E.anruf_nachfragen_abschalten_einmalig())
        self.assertFalse(self.E.anruf_nachfragen())
        self.assertFalse(self.E.anruf_nachfragen_abschalten_einmalig())


class SofortAnrufTest(unittest.TestCase):
    def test_ohne_rueckfrage_waehlt_ruf_mein_handy_an_sofort(self):
        import test_anruf_antwort as T
        d = T._lisa(nachfragen=False)
        d._bearbeiten("Ruf mein Handy an")
        self.assertEqual(d.gesagt, ["Ich rufe an."])
        self.assertEqual(len(d.telefon.gewaehlt), 1)
        self.assertFalse(d._anruf_dialog().offen)

    def test_mit_rueckfrage_ja_varianten_und_leer(self):
        import test_anruf_antwort as T
        for antwort in ("Ja", "Ja.", "ja bitte", "mach das", "klar"):
            d = T._lisa(nachfragen=True)
            d._bearbeiten("Ruf mein Handy an")
            self.assertEqual(d.telefon.gewaehlt, [])
            d._bearbeiten(antwort)
            self.assertEqual(len(d.telefon.gewaehlt), 1, antwort)
        d = T._lisa(nachfragen=True)
        d._bearbeiten("Ruf mein Handy an")
        d._bearbeiten("Hallo")
        self.assertEqual(d.gesagt[-1], "Bitte sag ja oder nein.")
        self.assertEqual(d.telefon.gewaehlt, [])
        d._bearbeiten("Ja")
        self.assertEqual(len(d.telefon.gewaehlt), 1)


def _host():
    import assi
    d = types.SimpleNamespace()
    d.gesagt, d.logs = [], []
    d.stimme = types.SimpleNamespace(sprich=lambda t: d.gesagt.append(t))
    d.zustand = lambda *a, **k: None
    d._nachlauf = types.SimpleNamespace(stop=lambda: None)
    d._im_nachlauf = False
    d._hatte_gespraech = False
    d._ja_nein_nachgehakt = False
    d.antworten = []
    d._ja_nein = lambda ja: d.antworten.append(ja) or "ok"
    d.sprechen = []
    for name in ("_ja_nein_auswerten", "_ja_nein_beantworten"):
        setattr(d, name, types.MethodType(getattr(assi.Lisa, name), d))
    return d


class JaNeinTest(unittest.TestCase):
    def setUp(self):
        import assi
        self.assi = assi
        self._log = assi.log
        self.logs = []
        assi.log = lambda t, art="info": self.logs.append(t)

    def tearDown(self):
        self.assi.log = self._log

    def test_ja_und_nein(self):
        for text, soll in (("Ja.", True), ("jawohl", True), ("los", True),
                           ("Nein", False), ("nee", False)):
            d = _host()
            d._ja_nein_auswerten(text)
            self.assertEqual(d.antworten, [soll], text)

    def test_leer_fragt_einmal_nach_dann_nein_nie_ja(self):
        d = _host()
        d._ja_nein_auswerten("")
        self.assertEqual(d.antworten, [])
        self.assertEqual(d.gesagt, ["Bitte sag ja oder nein."])
        self.assertTrue(d._hatte_gespraech)
        d._ja_nein_auswerten("")
        self.assertEqual(d.antworten, [False])

    def test_unklar_dann_ja_gilt(self):
        d = _host()
        d._ja_nein_auswerten("Banane")
        d._ja_nein_auswerten("Ja")
        self.assertEqual(d.antworten, [True])

    def test_log_nur_ergebnis_kein_text(self):
        d = _host()
        d._ja_nein_auswerten("Ja bitte Erika")
        d._ja_nein_auswerten("Banane")
        text = " ".join(self.logs)
        self.assertIn("ja", text)
        self.assertIn("unklar", text)
        self.assertNotIn("Erika", text)
        self.assertNotIn("Banane", text)


class ErkennungTest(unittest.TestCase):
    """Warum "Ja" als Nein galt: Eine kurze Antwort (0,03 bis 0,23 s ueber
    der Schwelle) kam nie zur Erkennung."""

    def setUp(self):
        import assi_whisper as W
        self.W = W
        self._alt = (W._quelle, W._lokal_erkennen)
        W._quelle = lambda: "google"
        self.lokal = []
        W._lokal_erkennen = lambda ton, vad=True: (
            self.lokal.append(vad) or "")

    def tearDown(self):
        self.W._quelle, self.W._lokal_erkennen = self._alt

    def test_kurze_antwort_geht_zur_erkennung(self):
        aufrufe = []
        text = self.W.erkennen([0.0], google=lambda t: aufrufe.append(1)
                               or "Ja", sprache_sek=0.03, kurz=True)
        self.assertEqual(text, "Ja")
        self.assertEqual(aufrufe, [1])

    def test_ohne_kurz_bleibt_die_mindestdauer(self):
        aufrufe = []
        self.W.erkennen([0.0], google=lambda t: aufrufe.append(1) or "Ja",
                        sprache_sek=0.03)
        self.assertEqual(aufrufe, [])
        self.assertEqual(self.lokal, [True])

    def test_lokal_bei_kurzer_antwort_ohne_pausenfilter(self):
        self.W._quelle = lambda: "lokal"
        self.W.erkennen([0.0], sprache_sek=0.03, kurz=True)
        self.assertEqual(self.lokal, [False])

    def test_aufnahme_kennt_kurz(self):
        import inspect
        import assi_ohr
        quelle = inspect.getsource(assi_ohr.Aufnahme)
        self.assertIn("kurz=self.kurz", quelle)
        self.assertIn("2.0 if self.kurz", quelle)


if __name__ == "__main__":
    unittest.main()
