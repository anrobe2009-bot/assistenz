"""Tests Block 385: Einstellungsseite Kalender, Ablauf der Anmeldung.

Ohne Netz, ohne echten Google-Zugriff: Kalender und Freigabedatei sind
Attrappen mit erfundenen Werten.
"""

import datetime
import json
import logging
import os
import re
import sys
import tempfile
import time
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

import assi_alarme as ALARME  # noqa: E402
import assi_farben as FARBEN  # noqa: E402
import assi_feld_kalender as FK  # noqa: E402
import assi_kalender as K  # noqa: E402
import assi_werkzeug_kalender as WK  # noqa: E402

APP = QApplication.instance() or QApplication([])

KONTO = "beispiel@example.org"
FARBE = "#b8302c"


def warten(bedingung, sek=2.0):
    ende = time.time() + sek
    while time.time() < ende:
        APP.processEvents()
        if bedingung():
            return True
        time.sleep(0.01)
    return bool(bedingung())


class Sammler(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.zeilen = []

    def emit(self, satz):
        self.zeilen.append(satz.getMessage())


class Basis(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.mkdtemp()
        self._orig = (K.FREIGABE, K.ical_adresse, K._DIENST, K._dienst,
                      K.anmelden, K.status, K.freigegeben)
        K.FREIGABE = os.path.join(self.ordner, "freigabe.json")
        K.ical_adresse = lambda: ""
        K._DIENST = None
        self.log = Sammler()
        logging.getLogger().addHandler(self.log)
        logging.getLogger().setLevel(logging.DEBUG)
        self.addCleanup(logging.getLogger().removeHandler, self.log)
        self.addCleanup(self._zurueck)
        FARBEN.waehle_darstellung("hell")

    def _zurueck(self):
        (K.FREIGABE, K.ical_adresse, K._DIENST, K._dienst, K.anmelden,
         K.status, K.freigegeben) = self._orig

    def freigabe_schreiben(self):
        with open(K.FREIGABE, "w", encoding="utf-8") as datei:
            json.dump({"account": KONTO, "token": "erfunden",
                       "refresh_token": "erfunden"}, datei)

    def feld(self, zustand, konto=""):
        feld = FK.FeldKalender(FARBE, pruefer=lambda: {
            "zustand": zustand, "konto": konto})
        self.addCleanup(feld.deleteLater)
        return feld

    def fertig(self, feld):
        self.assertTrue(warten(lambda: feld._zustand != "pruefe"))


class StatusAnzeigeTest(Basis):
    def test_waehrend_der_pruefung_steht_dort_ich_pruefe(self):
        feld = self.feld("angemeldet", KONTO)
        self.assertEqual(feld.stand.text(), "Ich prüfe die Anmeldung.")
        self.assertEqual(feld.stand.property("zustand"), "pruefe")

    def test_angemeldet(self):
        self.freigabe_schreiben()
        feld = self.feld("angemeldet", KONTO)
        self.fertig(feld)
        self.assertEqual(
            feld.stand.text(),
            "Angemeldet. Termine lesen und eintragen funktioniert.")
        self.assertEqual(feld.stand.property("zustand"), "angemeldet")
        self.assertTrue(feld.knopf_abmelden.isVisibleTo(feld))
        self.assertFalse(feld.knopf_anmelden.isVisibleTo(feld))
        self.assertEqual(feld.konto_zeile.text(), "Konto: " + KONTO)
        self.assertTrue(feld.konto_zeile.isVisibleTo(feld))

    def test_nicht_angemeldet(self):
        feld = self.feld("nicht")
        self.fertig(feld)
        self.assertEqual(
            feld.stand.text(),
            "Nicht angemeldet. Die Assistenz kennt deine Termine "
            "noch nicht.")
        self.assertTrue(feld.knopf_anmelden.isVisibleTo(feld))
        self.assertFalse(feld.knopf_abmelden.isVisibleTo(feld))
        self.assertEqual(feld.knopf_anmelden.text(), "Mit Google anmelden")
        self.assertFalse(feld.konto_zeile.isVisibleTo(feld))

    def test_abgelaufen_und_fehler(self):
        feld = self.feld("abgelaufen")
        self.fertig(feld)
        self.assertEqual(
            feld.stand.text(),
            "Die Anmeldung ist abgelaufen. Bitte neu anmelden.")
        self.assertTrue(feld.knopf_anmelden.isVisibleTo(feld))
        self.assertFalse(feld.knopf_abmelden.isVisibleTo(feld))
        fehler = self.feld("fehler")
        self.fertig(fehler)
        self.assertIn("Verbindung fehlgeschlagen", fehler.stand.text())

    def test_ein_pruefer_der_scheitert_zeigt_einen_fehler(self):
        def kaputt():
            raise RuntimeError("erfunden")
        feld = FK.FeldKalender(FARBE, pruefer=kaputt)
        self.addCleanup(feld.deleteLater)
        self.fertig(feld)
        self.assertEqual(feld.stand.property("zustand"), "fehler")

    def test_ein_veraltetes_ergebnis_wird_verworfen(self):
        feld = self.feld("nicht")
        self.fertig(feld)
        feld._status_zeigen(feld._lauf - 1,
                            {"zustand": "abgelaufen", "konto": ""})
        self.assertEqual(feld.stand.property("zustand"), "nicht")

    def test_status_in_worten_nie_nur_farbe(self):
        feld = self.feld("nicht")
        for zustand, satz in FK.STATUS_TEXTE.items():
            self.assertGreater(len(satz.split()), 2, zustand)


class KalenderZeilenTest(Basis):
    def feld_mit(self, webseite, kandidaten=()):
        feld = FK.FeldKalender(FARBE, pruefer=lambda: {
            "zustand": "angemeldet", "konto": KONTO, "webseite": webseite,
            "kandidaten": list(kandidaten)})
        self.addCleanup(feld.deleteLater)
        self.fertig(feld)
        return feld

    def test_beide_gefunden(self):
        feld = self.feld_mit("gefunden")
        self.assertEqual(feld.zeile_familie.text(),
                         "Familienkalender: gefunden")
        self.assertEqual(feld.zeile_webseite.text(),
                         "Webseitenkalender: gefunden")
        self.assertTrue(feld.zeile_webseite.isVisibleTo(feld))
        self.assertFalse(feld.knopf_wahl.isVisibleTo(feld))

    def test_nicht_gefunden_ist_kein_fehler(self):
        feld = self.feld_mit("nicht")
        self.assertEqual(feld.zeile_webseite.text(),
                         "Webseitenkalender: nicht gefunden")
        self.assertEqual(feld.zeile_webseite.property("art"), "ok")

    def test_mehrere_zeigt_die_nummerierte_auswahl(self):
        feld = self.feld_mit("mehrere", [("id1", "Max Muster"),
                                         ("id2", "Max Muster")])
        self.assertTrue(feld.knopf_wahl.isVisibleTo(feld))
        self.assertEqual(feld.wahl_webseite.count(), 2)
        self.assertNotEqual(feld.wahl_webseite.itemText(0),
                            feld.wahl_webseite.itemText(1))
        gemerkt = []
        original = FK.KAL.webseite_auswaehlen
        FK.KAL.webseite_auswaehlen = lambda k: gemerkt.append(k) or True
        self.addCleanup(setattr, FK.KAL, "webseite_auswaehlen", original)
        feld.wahl_webseite.setCurrentIndex(1)
        feld.knopf_wahl.click()
        self.assertEqual(gemerkt, ["id2"])

    def test_fehler_und_neu_anmelden_sind_rot_markiert(self):
        for zustand in ("fehler", "scope"):
            feld = self.feld_mit(zustand)
            self.assertEqual(feld.zeile_webseite.property("art"), "fehler")
        self.assertIn("Für den zweiten Kalender bitte neu anmelden.",
                      self.feld_mit("scope").zeile_webseite.text())

    def test_ohne_anmeldung_keine_kalenderzeilen(self):
        feld = self.feld("nicht")
        self.fertig(feld)
        self.assertFalse(feld.zeile_familie.isVisibleTo(feld))
        self.assertFalse(feld.zeile_webseite.isVisibleTo(feld))


class FarbenTest(Basis):
    def _stand_regeln(self, feld):
        return re.findall(r"(QLabel#stand[^{]*)\{([^}]*)\}",
                          feld._stil())

    def test_rot_nur_bei_abgelaufen_und_fehler(self):
        feld = self.feld("nicht")
        rot = FARBEN.loeschfarbe("loeschen")
        mit_rot = [sel for sel, text in self._stand_regeln(feld)
                   if rot in text]
        self.assertTrue(mit_rot)
        for sel in mit_rot:
            self.assertTrue("abgelaufen" in sel or "fehler" in sel, sel)
        gruen = FARBEN.rollenfarbe("speichern")
        mit_gruen = [sel for sel, text in self._stand_regeln(feld)
                     if gruen in text]
        for sel in mit_gruen:
            self.assertIn("angemeldet", sel)

    def test_titel_und_ueberschriften_nicht_in_der_kategoriefarbe_rot(self):
        feld = self.feld("nicht")
        stil = feld._stil()
        self.assertIn("QLabel#titel, QLabel#zwischen { color: %s; }"
                      % FARBEN.schema()["text"], stil)

    def test_nicht_hinterlegt_ist_kein_fehler_und_nicht_rot(self):
        feld = self.feld("nicht")
        self.assertEqual(feld.feld_ical.placeholderText(),
                         "nicht hinterlegt")
        rot = FARBEN.loeschfarbe("loeschen")
        self.assertNotIn("placeholder-text-color: %s" % rot, feld._stil())

    def test_kontrast_der_statusfarben_in_allen_darstellungen(self):
        for name in ("hell", "dunkel", "kontrast"):
            s = FARBEN.schema(name)
            ziel = 7.0 if name == "kontrast" else 4.5
            for rolle, wert in (
                    ("gruen", FARBEN.rollenfarbe("speichern", name)),
                    ("rot", FARBEN.loeschfarbe("loeschen", name))):
                self.assertGreaterEqual(
                    FARBEN.kontrast(wert, s["flaeche"]), ziel,
                    "%s %s" % (name, rolle))


class ReihenfolgeTest(Basis):
    def test_reihenfolge_der_bereiche(self):
        feld = self.feld("angemeldet", KONTO)
        self.fertig(feld)
        lage = feld.inhalt

        def stelle(widget):
            ebene = widget
            while ebene is not None and lage.indexOf(ebene) < 0:
                ebene = ebene.parentWidget()
            return lage.indexOf(ebene)

        reihe = [feld.erklaerung, feld.stand, feld.haupt_satz,
                 feld.knopf_abmelden, feld._nebenweg[0], feld._nebenweg[1],
                 feld.feld_ical, feld.knopf_hinweis]
        stellen = [stelle(w) for w in reihe]
        self.assertEqual(stellen, sorted(stellen), stellen)
        self.assertNotIn(-1, stellen)

    def test_nebenweg_ist_beschriftet_und_grau_wenn_angemeldet(self):
        feld = self.feld("angemeldet", KONTO)
        self.fertig(feld)
        self.assertEqual(feld._nebenweg[0].text(),
                         "Einfacher, aber nur lesen")
        self.assertIn("nicht eintragen", feld._nebenweg[1].text())
        self.assertEqual(feld._nebenweg[1].property("gedaempft"), "true")
        offen = self.feld("nicht")
        self.fertig(offen)
        self.assertEqual(offen._nebenweg[1].property("gedaempft"), "false")

    def test_erklaerung_und_hauptweg_saetze(self):
        feld = self.feld("nicht")
        self.fertig(feld)
        self.assertEqual(
            feld.erklaerung.text(),
            "Hier meldest du die Assistenz bei deinem Google-Kalender "
            "an. Dann liest sie deine Termine und trägt neue ein.")
        self.assertEqual(
            feld.haupt_satz.text(),
            "Es öffnet sich eine Google-Seite im Browser. "
            "Dort stimmst du zu.")

    def test_alle_knoepfe_haben_namen_fuer_die_sprachausgabe(self):
        feld = self.feld("nicht")
        for knopf in (feld.knopf_anmelden, feld.knopf_abmelden,
                      feld.knopf_hinweis, feld.knopf_weg):
            self.assertTrue(knopf.accessibleName())
            self.assertTrue(knopf.accessibleDescription())
        self.assertTrue(feld.stand.accessibleName())


class BedienungTest(Basis):
    def test_anmelden_laeuft_im_hintergrund_und_meldet_sich(self):
        gesagt = []
        feld = self.feld("nicht")
        self.fertig(feld)
        feld.sagen.connect(gesagt.append)
        faden = []
        K.anmelden = lambda: (faden.append(
            __import__("threading").current_thread().name) or
            (True, "Der Kalender ist freigegeben."))
        feld.knopf_anmelden.click()
        self.assertFalse(feld.knopf_anmelden.isEnabled(), "gesperrt")
        self.assertTrue(warten(lambda: len(gesagt) >= 2))
        self.assertIn("Der Kalender ist freigegeben.", gesagt)
        self.assertNotEqual(faden[0], "MainThread")
        self.assertTrue(feld.knopf_anmelden.isEnabled())

    def test_abmelden_entfernt_die_freigabe(self):
        self.freigabe_schreiben()
        feld = self.feld("angemeldet", KONTO)
        self.fertig(feld)
        gesagt = []
        feld.sagen.connect(gesagt.append)
        feld.knopf_abmelden.click()
        self.assertFalse(os.path.exists(K.FREIGABE))
        self.assertTrue(any(s.startswith("Abgemeldet") for s in gesagt))

    def test_wo_finde_ich_sie_liest_den_hinweis(self):
        gesagt = []
        feld = self.feld("nicht")
        feld.sagen.connect(gesagt.append)
        feld.knopf_hinweis.click()
        self.assertEqual(gesagt, [FK.HINWEIS])


class AblaufTest(Basis):
    def test_ist_abgelaufen_erkennt_invalid_grant(self):
        self.assertTrue(K.ist_abgelaufen(
            Exception("invalid_grant: Token has been expired or revoked.")))
        self.assertTrue(K.ist_abgelaufen(K.ABGELAUFEN_SATZ))
        self.assertFalse(K.ist_abgelaufen(Exception("Timeout")))
        self.assertFalse(K.ist_abgelaufen(""))

    def test_status_ohne_freigabe_und_mit_freigabe(self):
        self.assertEqual(K.status()["zustand"], "nicht")
        self.freigabe_schreiben()
        K._dienst = lambda anmelden_erlaubt=False: (object(), "")
        erg = K.status()
        self.assertEqual(erg["zustand"], "angemeldet")
        self.assertEqual(erg["konto"], KONTO)

    def test_status_abgelaufen_und_fehler(self):
        self.freigabe_schreiben()
        K._dienst = lambda anmelden_erlaubt=False: (
            None, K.ABGELAUFEN_SATZ)
        self.assertEqual(K.status()["zustand"], "abgelaufen")
        K._dienst = lambda anmelden_erlaubt=False: (
            None, "Der Kalender antwortet nicht: Timeout")
        self.assertEqual(K.status()["zustand"], "fehler")

    def test_zugriff_scheitert_mit_invalid_grant_sagt_den_satz(self):
        class Anfrage:
            def execute(self):
                raise Exception("invalid_grant: Token has been expired "
                                "or revoked. erfundenes-token-123")

        class Ereignisse:
            def list(self, **_):
                return Anfrage()

        dienst = types.SimpleNamespace(events=lambda: Ereignisse())
        K._dienst = lambda anmelden_erlaubt=False: (dienst, "")
        liste, fehler = K.termine(tage=1)
        self.assertEqual(liste, [])
        self.assertEqual(fehler, K.ABGELAUFEN_SATZ)
        alles = " ".join(self.log.zeilen)
        self.assertIn("invalid_grant", alles)
        self.assertNotIn("erfundenes-token", alles)
        self.assertNotIn(KONTO, alles)

    def test_anderer_fehler_wird_nicht_als_abgelaufen_gesagt(self):
        satz = K._zugriff_fehler(Exception("Timeout"), "Der Kalender "
                                 "antwortet nicht")
        self.assertIn("antwortet nicht", satz)
        self.assertNotEqual(satz, K.ABGELAUFEN_SATZ)

    def test_ausstellungsdatum_ist_unbekannt_fehlerweg_gilt(self):
        """Die Freigabedatei hat kein Ausstellungsdatum (nur das Ende des
        kurzen Zugriffsschluessels); darum gibt es keine Vorwarnung,
        sondern die klare Ansage beim ersten gescheiterten Zugriff."""
        self.assertFalse(hasattr(K, "ablauf_datum"))


class TerminAlarmeFehlerTest(Basis):
    JETZT = datetime.datetime(2026, 10, 17, 9, 0, 0)

    def lauf(self, antworten):
        aufrufe = []

        def kalender(von, tage):
            aufrufe.append(tage)
            return antworten[min(len(aufrufe), len(antworten)) - 1]

        satz = ALARME.termin_alarme({}, kalender=kalender, jetzt=self.JETZT)
        return satz

    def test_abgelaufen_wird_klar_gesagt(self):
        satz = self.lauf([([], K.ABGELAUFEN_SATZ)])
        self.assertIn("Die Google-Anmeldung ist abgelaufen. "
                      "Bitte neu anmelden.", satz)
        self.assertIn("nichts eingerichtet", satz)

    def test_anderer_fehler_sagt_einen_satz(self):
        satz = self.lauf([([], "Der Kalender antwortet nicht: Timeout")])
        self.assertEqual(satz, "Der Kalender ist gerade nicht erreichbar.")

    def test_fehler_erst_beim_zweiten_zugriff_wird_nicht_verschwiegen(self):
        satz = self.lauf([([], ""), ([], K.ABGELAUFEN_SATZ)])
        self.assertIn("abgelaufen", satz)

    def test_ausnahme_im_kalender_endet_mit_einem_satz(self):
        def kaputt(von, tage):
            raise RuntimeError("erfunden")
        satz = ALARME.termin_alarme({}, kalender=kaputt, jetzt=self.JETZT)
        self.assertTrue(satz.strip())

    def test_nie_stille(self):
        for antwort in ([([], "x")], [([], K.ABGELAUFEN_SATZ)],
                        [([], ""), ([], "")]):
            self.assertTrue(self.lauf(antwort).strip())

    def test_werkzeug_gibt_den_satz_zum_sagen_mit(self):
        original = WK.KALENDER.termine
        self.addCleanup(setattr, WK.KALENDER, "termine", original)
        WK.KALENDER.termine = lambda **_: ([], K.ABGELAUFEN_SATZ)
        ergebnis = WK._nachsehen({})
        self.assertEqual(ergebnis["daten"]["sage"], K.ABGELAUFEN_SATZ)
        WK.KALENDER.termine = lambda **_: ([], "Timeout")
        self.assertNotIn("sage", WK._nachsehen({})["daten"])


class KeinVagabundTest(Basis):
    """Kein Widget ohne Eltern, das bei geoeffneter Kalenderseite
    sichtbar waere (der Benutzer sah ein gruenes Quadrat neben Musik)."""

    def test_keine_zusaetzlichen_fenster_bei_offener_kalenderseite(self):
        import assi_einstellungsseite as S
        K.status = lambda: {"zustand": "angemeldet", "konto": KONTO}
        K.freigegeben = lambda: True
        eltern = QWidget()
        eltern.resize(960, 720)
        seite = S.Einstellungsseite()
        seite.einhaengen(eltern)
        eltern.show()
        seite.zeigen()
        warten(lambda: False, 0.1)
        vorher = {id(w) for w in QApplication.topLevelWidgets()}
        seite.oeffne_bereich("e_kalender")
        feld = seite._gebaut["e_kalender"]
        self.assertTrue(warten(lambda: feld._zustand == "angemeldet"))
        warten(lambda: False, 0.1)
        neu = [w for w in QApplication.topLevelWidgets()
               if id(w) not in vorher and w.isVisible()]
        self.assertEqual(
            [(type(w).__name__, w.objectName(), w.width(), w.height())
             for w in neu], [])
        stray = [(type(w).__name__, w.objectName()) for w in
                 QApplication.allWidgets()
                 if w.isWindow() and w is not eltern and w.isVisible()]
        self.assertEqual(stray, [])
        # Auch im Fenster selbst: Alles, was sichtbar ist, liegt im
        # Layout (kein Kind ohne Platz in der Leiste ueber Musik).
        from PySide6.QtCore import QPoint
        leiste_rechts = seite.flaeche.width() * 0.3
        for w in seite.flaeche.findChildren(QWidget):
            if not w.isVisible() or w.width() > 120 or w.height() > 60:
                continue
            ecke = w.mapTo(eltern, QPoint(0, 0))
            if ecke.x() < leiste_rechts:
                self.assertTrue(
                    type(w).__name__ in ("Eintrag", "Kachel", "Bereich")
                    or w.parentWidget() is not None,
                    (type(w).__name__, w.objectName()))
        seite.verbergen()
        eltern.close()

    def test_logs_enthalten_keine_kontodaten(self):
        self.freigabe_schreiben()
        feld = self.feld("angemeldet", KONTO)
        self.fertig(feld)
        K.status()
        alles = " ".join(self.log.zeilen)
        self.assertNotIn(KONTO, alles)
        self.assertNotIn("erfunden", alles)


if __name__ == "__main__":
    unittest.main()
