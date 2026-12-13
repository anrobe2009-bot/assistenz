"""Tests: Statusfeld, Tastenkollision (Leertaste/Escape/Eingabe),
Rueckfrage bei ungespeicherten Aenderungen, Hilfe, Tray-Tooltip,
Kontaktliste."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QLineEdit, QMessageBox,
                               QPushButton, QVBoxLayout, QWidget)

import assi_ansage as ANSAGE
import assi_einstellungsbild as BILD
import assi_einstellungsfeld as FELD
import assi_statusfeld as STATUS
import assi_tastenregel as REGEL

_APP = QApplication.instance() or QApplication([])


def feld_mit_zeile(text="a"):
    feld = FELD.Feld("e_test", "Test", "#ffffff")
    zeile = feld.text_feld(text)
    feld.zeile("Name", zeile)
    feld.resize(800, 600)
    feld.show()
    return feld, zeile


class Statusfeld(unittest.TestCase):
    def test_eigenschaften(self):
        s = STATUS.Statusfeld()
        self.assertTrue(s.isReadOnly())
        self.assertEqual(s.accessibleName(), "Status")
        self.assertTrue(s.focusPolicy() & Qt.TabFocus)
        s.setText("Hallo")
        self.assertEqual(s.text(), "Hallo")

    def test_feld_hat_statusfeld_und_meldung_steht_dort(self):
        feld, _ = feld_mit_zeile()
        self.assertEqual(feld.status.accessibleName(), "Status")
        feld.sagen.emit("Gespeichert.")
        self.assertEqual(feld.status.text(), "Gespeichert.")

    def test_speichern_meldung_kommt_ins_statusfeld(self):
        feld, _ = feld_mit_zeile()
        feld.sichern = lambda: "Name gesichert."
        feld._speichern()
        self.assertEqual(feld.status.text(), "Name gesichert.")

    def test_ansage_und_ausfall_kommen_ins_statusfeld(self):
        feld, _ = feld_mit_zeile()
        ANSAGE.bruecke().neu.emit("Eine Ansage")
        self.assertEqual(feld.status.text(), "Eine Ansage")
        ANSAGE.bruecke().fehler.emit("Die Sprachausgabe ist ausgefallen")
        self.assertIn("ausgefallen", feld.status.text())

    def test_statusfeld_ist_zuletzt_in_der_tab_folge(self):
        feld, _ = feld_mit_zeile()
        folge = BILD.Einstellungsflaeche._fokussierbare(feld)
        self.assertIs(folge[-1], feld.status)
        self.assertLess(folge.index(feld.knopf_speichern),
                        folge.index(feld.status))

    def test_label_zustandstexte_bleiben_nofocus(self):
        feld, _ = feld_mit_zeile()
        self.assertEqual(feld.titel.focusPolicy(), Qt.NoFocus)
        self.assertEqual(feld.hilfe.focusPolicy(), Qt.NoFocus)

    def test_training_dialog_hat_statusfeld(self):
        import test_weckwort_training as TW
        from assi_feld_weckwort_training import Trainingsdialog
        import assi_weckwort_training as T
        with TW.TemporaryDirectory(dir=".") as ordner, \
                mock.patch.object(T, "datenordner",
                                  return_value=TW.Path(ordner)), \
                mock.patch.object(TW.E, "EINSTELLUNGEN_DATEI",
                                  TW.Path(ordner) / "e.json"):
            stimme = TW.StimmeAttrappe()
            dialog = Trainingsdialog(training=T.Training(),
                                     mikrofon=T.Mikrofon(
                                         TW.MikrofonAttrappe().quelle),
                                     stimme=stimme)
            self.assertIsInstance(dialog.status, STATUS.Statusfeld)
            self.assertEqual(dialog.status.accessibleName(), "Status")
            dialog._sprich("Sprich jetzt.")
            self.assertEqual(dialog.status.text(), "Sprich jetzt.")
            self.assertEqual(stimme.saetze[-1], "Sprich jetzt.")
            self.assertNotIn("#f7f9fc", dialog.styleSheet())  # Farbschema
            # Die Attrappe meldet "gesprochen" erst im naechsten Takt;
            # sie muss dann noch leben.
            QApplication.processEvents()
            dialog.deleteLater()
            QApplication.processEvents()


class Tastenkollision(unittest.TestCase):
    def setUp(self):
        self.haupt = QWidget()
        lay = QVBoxLayout(self.haupt)
        self.knopf = QPushButton("Knopf")
        self.zeile = QLineEdit()
        self.mitte = QWidget()          # steht fuer das Dashboard
        self.mitte.setFocusPolicy(Qt.StrongFocus)
        for w in (self.knopf, self.zeile, self.mitte):
            lay.addWidget(w)
        self.flaeche = QWidget(self.haupt)
        self.ziel = QPushButton("In den Einstellungen", self.flaeche)
        self.gedrueckt = []
        self.knopf.clicked.connect(lambda: self.gedrueckt.append("knopf"))
        self.ziel.clicked.connect(lambda: self.gedrueckt.append("ziel"))
        self.kuerzel = []
        QShortcut(QKeySequence("Space"), self.haupt,
                  activated=lambda: self.kuerzel.append("space"))
        QShortcut(QKeySequence("Escape"), self.haupt,
                  activated=lambda: self.kuerzel.append("escape"))
        self.zustand = {"telefon": False, "spricht": False,
                        "offen": False}
        self.waechter = REGEL.Tastenwaechter(
            self.haupt, dashboard_fn=lambda: self.mitte,
            einstellungen_fn=lambda: (self.flaeche
                                      if self.zustand["offen"] else None),
            telefon_fn=lambda: self.zustand["telefon"],
            spricht_fn=lambda: self.zustand["spricht"])
        self.haupt.show()
        self.flaeche.hide()
        self.addCleanup(self.waechter.aushaengen)
        self.addCleanup(self.haupt.close)
        self.haupt.activateWindow()
        QTest.qWaitForWindowActive(self.haupt)

    def druecke(self, widget, taste):
        widget.setFocus()
        QApplication.processEvents()
        self.assertIs(QApplication.focusWidget(), widget)
        QTest.keyClick(widget, taste)

    def test_ohne_waechter_ueberstimmt_das_kuerzel_den_knopf(self):
        # Beleg, dass der Test die Kollision wirklich erzeugt.
        self.druecke(self.knopf, Qt.Key_Space)
        self.assertEqual(self.kuerzel, ["space"])
        self.assertEqual(self.gedrueckt, [])

    def test_leertaste_loest_fokussierten_knopf_aus(self):
        self.waechter.einhaengen()
        self.druecke(self.knopf, Qt.Key_Space)
        self.assertEqual(self.gedrueckt, ["knopf"])
        self.assertEqual(self.kuerzel, [])

    def test_leertaste_im_dashboard_weckt(self):
        self.waechter.einhaengen()
        self.druecke(self.mitte, Qt.Key_Space)
        self.assertEqual(self.kuerzel, ["space"])

    def test_leertaste_im_textfeld_schreibt_ein_leerzeichen(self):
        self.waechter.einhaengen()
        self.druecke(self.zeile, Qt.Key_Space)
        self.assertEqual(self.zeile.text(), " ")
        self.assertEqual(self.kuerzel, [])

    def test_telefon_hat_vorrang_vor_knopf(self):
        self.waechter.einhaengen()
        self.zustand["telefon"] = True
        self.druecke(self.knopf, Qt.Key_Space)
        self.assertEqual(self.kuerzel, ["space"])
        self.assertEqual(self.gedrueckt, [])

    def test_escape_in_offenen_einstellungen_geht_ans_element(self):
        self.waechter.einhaengen()
        self.zustand["offen"] = True
        self.flaeche.show()
        gesehen = []
        self.ziel.keyPressEvent = lambda e: (gesehen.append(e.key()),
                                             e.ignore())
        self.druecke(self.ziel, Qt.Key_Escape)
        self.assertEqual(gesehen, [Qt.Key_Escape])
        self.assertEqual(self.kuerzel, [])

    def test_escape_spricht_haelt_erst_die_ansage_an(self):
        self.waechter.einhaengen()
        self.zustand["offen"] = True
        self.zustand["spricht"] = True
        self.flaeche.show()
        self.druecke(self.ziel, Qt.Key_Escape)
        self.assertEqual(self.kuerzel, ["escape"])

    def test_escape_ausserhalb_der_einstellungen_bleibt_kuerzel(self):
        self.waechter.einhaengen()
        self.druecke(self.knopf, Qt.Key_Escape)
        self.assertEqual(self.kuerzel, ["escape"])

    def test_regel_ohne_fokus(self):
        self.assertFalse(REGEL.element_hat_taste(
            Qt.Key_Space, None, haupt=self.haupt))


class BuchfeldTasten(unittest.TestCase):
    def pruefen(self, w):
        self.addCleanup(w.deleteLater)
        ausgeloest = []
        w.clicked.connect(lambda *_: ausgeloest.append(1))
        w.show()
        w.setFocus()
        for taste in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            vorher = len(ausgeloest)
            QTest.keyClick(w, taste)
            self.assertEqual(len(ausgeloest), vorher + 1, taste)

    def test_eingabe_loest_zeile_aus(self):
        import assi_buchfeld as B
        self.pruefen(B.Zeile("Anna", "mobil"))

    def test_eingabe_loest_knopf_aus(self):
        import assi_buchfeld as B
        self.pruefen(B.Knopf("Schliessen", B.GRAU))


class Rueckfrage(unittest.TestCase):
    def setUp(self):
        self.feld, self.zeile = feld_mit_zeile("alt")
        self.feld.merken()
        self.zu = []
        self.feld.zurueck.connect(lambda: self.zu.append(1))

    def attrappe(self, ja):
        class Dialog:
            _ja, _nein = object(), object()

            def exec(_):
                return 0

            def clickedButton(_):
                return Dialog._ja if ja else Dialog._nein
        return mock.patch.object(self.feld, "_frage_bauen",
                                 return_value=Dialog())

    def test_ohne_aenderung_schliesst_esc_sofort(self):
        with mock.patch.object(self.feld, "_frage_bauen",
                               side_effect=AssertionError("Frage")):
            QTest.keyClick(self.feld, Qt.Key_Escape)
        self.assertEqual(self.zu, [1])

    def test_mit_aenderung_fragt_esc_nach_nein_bleibt(self):
        self.zeile.setText("neu")
        with self.attrappe(ja=False):
            QTest.keyClick(self.feld, Qt.Key_Escape)
        self.assertEqual(self.zu, [])
        self.assertIn("bleibt", self.feld.status.text())

    def test_mit_aenderung_ja_schliesst(self):
        self.zeile.setText("neu")
        with self.attrappe(ja=True):
            QTest.keyClick(self.feld, Qt.Key_Escape)
        self.assertEqual(self.zu, [1])

    def test_zurueck_knopf_fragt_ebenfalls(self):
        self.zeile.setText("neu")
        with self.attrappe(ja=False):
            self.feld.knopf_zurueck.click()
        self.assertEqual(self.zu, [])
        self.zeile.setText("alt")             # wieder wie gespeichert
        with mock.patch.object(self.feld, "_frage_bauen",
                               side_effect=AssertionError("Frage")):
            self.feld.knopf_zurueck.click()
        self.assertEqual(self.zu, [1])

    def test_nach_speichern_keine_frage_mehr(self):
        self.zeile.setText("neu")
        self.feld.sichern = lambda: "ok"
        self.feld._speichern()
        self.assertFalse(self.feld.geaendert())

    def test_frage_wird_gesprochen_und_steht_im_status(self):
        self.zeile.setText("neu")
        gesagt = []
        self.feld.sagen.connect(gesagt.append)
        with self.attrappe(ja=False), \
                mock.patch.object(ANSAGE, "nvda_aktiv", return_value=False):
            self.feld.zurueck_gewuenscht()
        self.assertIn(self.feld.FRAGE_VERWERFEN, gesagt)
        self.assertEqual(self.feld.status.text(), "Der Bereich bleibt offen.")

    def test_unter_nvda_spricht_die_eigene_stimme_die_frage_nicht(self):
        self.zeile.setText("neu")
        gesagt = []
        self.feld.sagen.connect(gesagt.append)
        with self.attrappe(ja=False), \
                mock.patch.object(ANSAGE, "nvda_aktiv", return_value=True):
            self.feld.zurueck_gewuenscht()
        self.assertNotIn(self.feld.FRAGE_VERWERFEN, gesagt)

    def test_dialog_fokus_auf_nein_mit_namen(self):
        self.zeile.setText("neu")
        dialog = self.feld._frage_bauen()
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.defaultButton().text(), "Nein")
        self.assertIs(dialog.escapeButton(), dialog._nein)
        self.assertEqual(dialog._ja.accessibleName(), "Ja")
        self.assertEqual(dialog._nein.accessibleName(), "Nein")
        self.assertTrue(dialog._nein.accessibleDescription())
        self.assertTrue(dialog.accessibleDescription())

    def test_echter_dialog_esc_heisst_nein(self):
        self.zeile.setText("neu")
        QTimer.singleShot(
            100, lambda: QTest.keyClick(
                QApplication.activeModalWidget(), Qt.Key_Escape))
        self.assertFalse(self.feld.verwerfen_fragen())

    def test_echter_dialog_eingabe_nimmt_nein(self):
        self.zeile.setText("neu")
        QTimer.singleShot(
            100, lambda: QTest.keyClick(
                QApplication.activeModalWidget(), Qt.Key_Return))
        self.assertFalse(self.feld.verwerfen_fragen())

    def test_seite_zurueck_fragt_bei_offenem_feld(self):
        import assi_einstellungsseite as SEITE
        seite = SEITE.Einstellungsseite()
        fertig = []
        seite.zurueck.connect(lambda: fertig.append(1))
        falsch = mock.Mock(verwerfen_fragen=mock.Mock(return_value=False))
        with mock.patch.object(seite.flaeche, "inhalt",
                               return_value=falsch):
            seite._zurueck()
        self.assertEqual(fertig, [])
        wahr = mock.Mock(verwerfen_fragen=mock.Mock(return_value=True))
        with mock.patch.object(seite.flaeche, "inhalt", return_value=wahr):
            seite._zurueck()
        self.assertEqual(fertig, [1])
        seite._zurueck()                  # kein offenes Feld
        self.assertEqual(fertig, [1, 1])

    def test_seite_merkt_stand_beim_oeffnen(self):
        import assi_einstellungsseite as SEITE
        seite = SEITE.Einstellungsseite()
        feld = mock.MagicMock()
        feld.wort = "X"
        with mock.patch.object(seite, "_feld", return_value=feld):
            seite._oeffnen("e_name", ansagen=False)
        feld.merken.assert_called_once()
        feld.laden.assert_called_once()


class ZweiterStart(unittest.TestCase):
    def test_zweiter_start_sagt_es_und_beendet_sich(self):
        import assi
        # Die Sperre wird nur vorgetaeuscht: Die echte Assistenz des
        # Nutzers laeuft moeglicherweise und haelt sie.
        with mock.patch.object(assi, "QApplication") as app, \
                mock.patch.object(assi.ANSAGE, "zweiter_start_ansagen",
                                  return_value="Die Assistenz läuft schon."
                                  ) as ansage, \
                mock.patch("PySide6.QtCore.QLockFile.tryLock",
                           return_value=False):
            with self.assertRaises(SystemExit) as ende:
                assi.main()
        self.assertEqual(ende.exception.code, 0)
        ansage.assert_called_once()


class Hilfe(unittest.TestCase):
    def test_text_und_fokus(self):
        import assi_hilfe as H
        dialog = H.Hilfedialog()
        self.addCleanup(dialog.deleteLater)
        self.assertTrue(dialog.text.isReadOnly())
        self.assertTrue(dialog.text.focusPolicy() & Qt.TabFocus)
        text = dialog.text.toPlainText()
        for teil in ("Leertaste", "Escape", "F vier", "Strg und Q",
                     "F zwei", "Tab"):
            self.assertIn(teil, text)
        self.assertTrue(dialog.text.accessibleName())


class Tray(unittest.TestCase):
    def test_tooltip_nennt_zustand_und_mikrofon(self):
        import assi_tray as TRAY
        symbol = TRAY.Symbol()
        symbol.zustand_text("Hört zu")
        self.assertIn("Hört zu", symbol.toolTip())
        symbol.mikrofon_beschriften(True)
        self.assertIn("Hört zu", symbol.toolTip())
        self.assertIn("Mikrofon aus", symbol.toolTip())
        symbol.zustand_faerben("#ff0000")
        self.assertIn("Hört zu", symbol.toolTip())


class Kontaktliste(unittest.TestCase):
    def test_skaliert_mit_dem_fensterfaktor(self):
        import assi_buchfeld as B
        import assi_masstab as M
        fenster = QWidget()
        feld = B.BuchFeld(fenster)
        zeile = B.Zeile("Anna", "mobil", fenster)
        fenster.resize(960, 720)
        feld.skalieren()
        klein_b, klein_z = feld.width(), zeile.sizeHint().height()
        fenster.resize(1920, 1440)
        feld.skalieren()
        self.assertGreater(feld.width(), klein_b)
        self.assertGreater(zeile.sizeHint().height(), klein_z)
        self.assertEqual(feld.width(), M.px(B.BREITE, 2.0))


if __name__ == "__main__":
    unittest.main()
