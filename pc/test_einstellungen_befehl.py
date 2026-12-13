"""Unit-Tests: Welche Saetze oeffnen die eigenen Einstellungen.

Block 46. Gepruefte Formulierungen, jede mit und ohne "Alexa"
davor: "Einstellungen", "zeig mir deine Einstellungen", "zeig die
Einstellungen", "oeffne die Einstellungen", "mach die
Einstellungen auf", "ich will etwas einstellen".

Dazu die Abgrenzung aus Block 5: "Windows-Einstellungen" und
"Systemsteuerung" duerfen weiterhin NICHT die eigenen
Einstellungen treffen - sie gehoeren dem Handgriff zur echten
Windows-Systemsteuerung (assi_hand.PROGRAMME).

Getestet wird assi.meint_eigene_einstellungen() direkt, ohne ein
Lisa-Fenster aufzubauen - die Funktion ist reine Textpruefung und
hat keine Qt-Abhaengigkeit.
"""

import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from assi import (Lisa, meint_eigene_einstellungen, meint_handy_koppeln,
                  meint_handy_verbindungsstatus)


def _verbindung_speichern(name):
    """Merkt eine Kopplung wie die V2-Kopplung nach Erfolg (Status ohne
    Geheimnis plus Koppelschluessel). Nur der Datenordner wird
    umgeleitet (die Tests patchen assi_kopplung.datenordner)."""
    import os
    from assi_kopplung import kopplung_speichern
    kopplung_speichern("ab" * 16, os.urandom(32), name)


TRIFFT = [
    "Einstellungen",
    "zeig mir deine Einstellungen",
    "zeig die Einstellungen",
    "öffne die Einstellungen",
    "mach die Einstellungen auf",
    "ich will etwas einstellen",
]

TRIFFT_NICHT = [
    "Windows-Einstellungen",
    "öffne die Windows-Einstellungen",
    "Systemsteuerung",
    "öffne die Systemsteuerung",
]


class EigeneEinstellungenTest(unittest.TestCase):

    def test_trifft_ohne_alexa(self):
        for satz in TRIFFT:
            with self.subTest(satz=satz):
                self.assertTrue(meint_eigene_einstellungen(satz.lower()),
                                "haette treffen muessen: %r" % satz)

    def test_trifft_mit_alexa(self):
        for satz in TRIFFT:
            mit_alexa = "alexa, " + satz
            with self.subTest(satz=mit_alexa):
                self.assertTrue(
                    meint_eigene_einstellungen(mit_alexa.lower()),
                    "haette treffen muessen: %r" % mit_alexa)

    def test_windows_trifft_nicht_ohne_alexa(self):
        for satz in TRIFFT_NICHT:
            with self.subTest(satz=satz):
                self.assertFalse(meint_eigene_einstellungen(satz.lower()),
                                 "haette NICHT treffen duerfen: %r" % satz)

    def test_windows_trifft_nicht_mit_alexa(self):
        for satz in TRIFFT_NICHT:
            mit_alexa = "alexa, " + satz
            with self.subTest(satz=mit_alexa):
                self.assertFalse(
                    meint_eigene_einstellungen(mit_alexa.lower()),
                    "haette NICHT treffen duerfen: %r" % mit_alexa)

    def test_leerer_text(self):
        self.assertFalse(meint_eigene_einstellungen(""))
        self.assertFalse(meint_eigene_einstellungen(None))


class HandyKoppelnBefehlTest(unittest.TestCase):

    def test_beide_befehle_starten_ohne_einstellungsseite(self):
        lisa = SimpleNamespace(
            _einstellungsseite=None,
            _alarm_bearbeiten=Mock(return_value=False),
            _notruf_erkannt=Mock(return_value=None),
            _handy_koppeln=Mock(),
        )
        with patch("assi_einstellungen.weckwort_muster", return_value="alexa"):
            for satz in ("Handy koppeln", "Koppeln", "Alexa, koppeln!"):
                with self.subTest(satz=satz):
                    lisa._handy_koppeln.reset_mock()
                    Lisa._bearbeiten(lisa, satz)
                    lisa._handy_koppeln.assert_called_once_with()

    def test_andere_befehle_und_saetze_treffen_nicht(self):
        for satz in ("Ruf mein Handy an", "Verbinde mit OpenRouter",
                     "Postfach öffnen", "Bluetooth koppeln",
                     "Wie kann ich koppeln?"):
            with self.subTest(satz=satz):
                self.assertFalse(meint_handy_koppeln(satz))

    def test_offene_ja_nein_frage_hat_vorrang(self):
        lisa = SimpleNamespace(_ja_nein=Mock(), _ja_nein_auswerten=Mock(),
                               _handy_koppeln=Mock())
        Lisa._bearbeiten(lisa, "Koppeln")
        lisa._ja_nein_auswerten.assert_called_once_with("Koppeln")
        lisa._handy_koppeln.assert_not_called()


class HandyVerbindungsstatusTest(unittest.TestCase):

    def test_sprachfragen_mit_und_ohne_kopplung(self):
        lisa = SimpleNamespace(
            _alarm_bearbeiten=Mock(return_value=False),
            _notruf_erkannt=Mock(return_value=None),
            _handy_koppeln=Mock(),
            stimme=Mock(),
        )
        with (
            TemporaryDirectory() as ordner,
            patch("assi_kopplung.datenordner", return_value=ordner),
            patch("assi_einstellungen.weckwort_muster", return_value="alexa"),
        ):
            for erwartet in ("Nicht verbunden.", "Verbunden mit Jörgs Handy."):
                for frage in ("Mit wem bin ich verbunden", "Bin ich verbunden",
                              "Ist das Handy verbunden"):
                    for satz in (frage, f"Alexa, {frage}?"):
                        with self.subTest(satz=satz, erwartet=erwartet):
                            lisa.stimme.reset_mock()
                            Lisa._bearbeiten(lisa, satz)
                            lisa.stimme.sprich.assert_called_once_with(erwartet)
                if erwartet == "Nicht verbunden.":
                    _verbindung_speichern("Jörgs Handy")
        lisa._handy_koppeln.assert_not_called()

    def test_andere_befehle_treffen_nicht(self):
        for satz in ("Verbinde mit OpenRouter", "Handy koppeln",
                     "Öffne die Einstellungen", "Bin ich mit WLAN verbunden?"):
            with self.subTest(satz=satz):
                self.assertFalse(meint_handy_verbindungsstatus(satz))


class HandyKoppelnHoerfensterTest(unittest.TestCase):
    """Kopplung V2: Am Handy ist nichts zu bedienen, es gibt weder einen
    Vergleichscode noch eine Ja/Nein-Frage und darum kein Hoerfenster.
    Die Tests pruefen, dass davon nichts uebrig ist und dass die
    kurzen Ansagen stimmen (Protokoll: docs/KOPPLUNG_PROTOKOLL.md)."""

    def setUp(self):
        self.lisa = SimpleNamespace(
            _kopplung=Mock(), _aufnahme=None, _nachlauf=Mock(),
            _koppel_anzeige=Mock(), _lauschen_stoppen=Mock(),
            _ausgabe_stoppen=Mock(), _timer_verankern=Mock(),
            _nachfrage_sekunden=Mock(return_value=0),
            _audioquelle="pc", _welle=Mock(), uhr=Mock(), stimme=Mock(),
            _ohne_alexa_erlaubt=Mock(return_value=False),
            _stoerung=Mock(), _ja_nein=None, _im_nachlauf=False,
        )
        self.lisa.zustand = lambda name: setattr(self.lisa, "_zustand", name)
        self.lisa.stimme.beschaeftigt.return_value = False
        for methode in (
            "_koppel_ereignis", "_koppel_hoeren", "_koppel_ansagen",
            "_koppel_aufnahme_stoppen", "_koppel_sprachantwort",
            "_koppel_klick", "_koppel_antwort", "_ja_nein_auswerten",
            "_ja_nein_erwarten", "_ja_nein_beantworten", "_aufnehmen",
            "_nach_dem_sprechen", "_nichts_gehoert", "_verstanden",
        ):
            setattr(self.lisa, methode, getattr(Lisa, methode).__get__(self.lisa))
        self.lisa._koppel_ereignis("start", {})

    def test_start_sagt_nur_den_kurzen_satz_und_fragt_nichts(self):
        lisa = self.lisa
        self.assertEqual(lisa._zustand, "spricht")
        lisa.stimme.sprich.assert_called_once_with(
            "Handy wird verbunden.", vertraulich=False)
        self.assertIsNone(lisa._ja_nein)
        self.assertIsNone(lisa._aufnahme)
        self.assertFalse(Lisa._koppel_frage_offen(lisa))
        # Auch nach der Ansage geht kein Hoerfenster auf.
        with patch("assi.QTimer") as timer, patch("assi.Aufnahme") as aufnahme:
            lisa._koppel_hoeren(lisa._kopplung)
            aufnahme.assert_not_called()
            timer.singleShot.assert_not_called()

    def test_ein_code_wird_nie_gesprochen(self):
        lisa = self.lisa
        lisa.stimme.sprich.reset_mock()
        lisa._koppel_ereignis("vergleich", {"code": "0472"})
        lisa.stimme.sprich.assert_not_called()
        self.assertIsNone(lisa._ja_nein)

    def test_stopp_oder_ja_wird_nicht_als_kopplungsantwort_behandelt(self):
        lisa = self.lisa
        lisa.stimme.sprich.reset_mock()
        # Ohne offene Frage greift die Ja/Nein-Auswertung der Kopplung nie.
        self.assertFalse(Lisa._koppel_frage_offen(lisa))
        lisa._koppel_klick(True)
        lisa._koppel_klick(False)
        lisa._kopplung.entscheiden.assert_not_called()
        lisa.stimme.sprich.assert_not_called()

    def test_kopplung_spricht_die_festen_saetze_mit_ausgabe_stopp(self):
        lisa = self.lisa
        for grund, satz in (("verbunden", "Handy verbunden."),
                            ("nicht_gefunden", "Handy nicht gefunden."),
                            ("fehler", "Handy nicht gefunden.")):
            with self.subTest(grund=grund):
                lisa._ausgabe_stoppen.reset_mock()
                lisa._koppel_ereignis("ende", {"grund": grund})
                lisa._ausgabe_stoppen.assert_called_once_with()
                lisa.stimme.sprich.assert_called_with(satz, vertraulich=False)
                self.assertIsNone(lisa._kopplung)
        # Ein Abbruch ist still.
        lisa.stimme.sprich.reset_mock()
        lisa._koppel_ereignis("ende", {"grund": "abbruch"})
        lisa.stimme.sprich.assert_not_called()

    def test_erfolgreiche_kopplung_sagt_verbunden_der_name_steht_im_status(self):
        # Der Name wird angezeigt (Verbunden mit ...), nicht gesprochen.
        self.lisa._koppel_ereignis("ende", {"grund": "verbunden",
                                           "name": "Jörgs Handy"})
        self.lisa.stimme.sprich.assert_called_with(
            "Handy verbunden.", vertraulich=False)


class HandyKoppelnKnopfTest(unittest.TestCase):

    def test_status_erscheint_unter_dem_knopf_sobald_gekoppelt(self):
        from PySide6.QtWidgets import QApplication
        from assi_einstellungsseite import Einstellungsseite
        app = QApplication.instance() or QApplication([])
        seite = Einstellungsseite()
        flaeche = seite.flaeche
        self.addCleanup(flaeche.close)
        flaeche.resize(600, 720)
        status = flaeche.lbl_handy_status
        with (
            TemporaryDirectory() as ordner,
            patch("assi_kopplung.datenordner", return_value=ordner),
            patch.object(seite, "_letzte_kategorie", return_value="e_nachrichten"),
            patch("assi_feld_post.POST.konten", return_value=[]),
            patch("assi_feld_post.FeldPost.laden"),
        ):
            seite.zeigen()
            app.processEvents()
            self.assertFalse(status.isVisible())
            self.assertEqual(status.text(), "")

            _verbindung_speichern("Jörgs Handy")
            seite.koppeln_frage(None)
            self.assertTrue(status.isVisible())
            self.assertEqual(status.text(), "Verbunden mit Jörgs Handy.")
            self.assertGreater(status.y(), flaeche.knopf_koppeln.geometry().bottom())
            self.assertLess(status.geometry().bottom(), flaeche.rollen.y())

            flaeche.close()
            seite.zeigen()
            self.assertTrue(status.isVisible())
            self.assertEqual(status.text(), "Verbunden mit Jörgs Handy.")

    def test_erster_knopf_und_gemeinsamer_kopplungsaufruf(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from assi_einstellungsseite import Einstellungsseite

        app = QApplication.instance() or QApplication([])
        seite = Einstellungsseite()
        flaeche = seite.flaeche
        self.addCleanup(flaeche.close)
        knopf = flaeche.knopf_koppeln
        start = Mock()
        seite.koppeln_angefordert.connect(start)
        with (
            patch.object(seite, "_letzte_kategorie",
                         return_value="e_nachrichten"),
            patch("assi_feld_post.POST.konten", return_value=[]),
            patch("assi_feld_post.FeldPost.laden"),
        ):
            for breite in (600, 1200):
                with self.subTest(breite=breite):
                    flaeche.resize(breite, 720)
                    seite.zeigen()
                    app.processEvents()
                    post = flaeche.kachel("e_nachrichten")
                    self.assertTrue(knopf.isVisible())
                    self.assertEqual(knopf.accessibleName(), "Handy koppeln")
                    self.assertLess(knopf.geometry().bottom(), flaeche.rollen.y())
                    self.assertEqual(knopf.width(), post.width())
                    self.assertIs(app.focusWidget(), knopf)
                    QTest.keyClick(knopf, Qt.Key_Tab)
                    self.assertIs(app.focusWidget(), post)
                    QTest.keyClick(post, Qt.Key_Tab, Qt.ShiftModifier)
                    self.assertIs(app.focusWidget(), knopf)

            QTest.keyClick(knopf, Qt.Key_Return)
            start.assert_called_once_with()
            seite.feld("e_nachrichten").knopf_koppeln.click()
            self.assertEqual(start.call_count, 2)


if __name__ == "__main__":
    unittest.main()
