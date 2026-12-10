"""Tests Block 408: automatische Termin-Alarme, Sprachwunsch mit mehreren
Terminen, stummer Abbruch nach Rueckfrage, Zwischenspeicher.

Ohne Netz, ohne echten Google-Zugriff: Kalender, Uhr, Sprachausgabe und
Einstellungen sind Attrappen mit erfundenen Terminen.
"""

import datetime
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock as _mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QCoreApplication  # noqa: E402

import assi  # noqa: E402
import assi_alarme as A  # noqa: E402
import assi_einstellungen as E  # noqa: E402
import assi_zeit as Z  # noqa: E402

JETZT = datetime.datetime(2026, 10, 17, 10, 0, 0)       # ein Samstag
GEHEIM = "Geheimer Titel Xyz"


def termin(tag, stunde, titel, kennung, minute=0, ganztag=False):
    return {"titel": titel,
            "beginn": datetime.datetime(2026, 10, tag, stunde, minute),
            "ende": None, "ganztag": ganztag, "kennung": kennung}


def abruf(liste, fehler="", vollstaendig=True, hinweise=()):
    return {"liste": list(liste), "fehler": fehler,
            "vollstaendig": vollstaendig, "hinweise": list(hinweise)}


def zwei_stammtische():
    return [termin(18, 15, "KI-Stammtisch Cologne", "w:s1"),
            termin(21, 15, "KI-Stammtisch Cologne", "w:s2")]


class Basis(unittest.TestCase):
    def setUp(self):
        QCoreApplication.instance() or QCoreApplication([])
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self._alt = (Z.ERINNERUNGEN_DATEI, Z._ALTE_DATEI, A.log,
                     E.lade_einstellungen, E.speichere_einstellungen)
        Z.ERINNERUNGEN_DATEI = os.path.join(self.ordner, "alarme.json")
        Z._ALTE_DATEI = os.path.join(self.ordner, "alt.json")
        self.logs = []
        A.log = lambda t, art="info": self.logs.append(t)
        self.einstellungen = {}
        E.lade_einstellungen = lambda: dict(self.einstellungen)
        E.speichere_einstellungen = self._speichern
        self.addCleanup(self._zurueck)

    def _speichern(self, daten):
        self.einstellungen = dict(daten)

    def _zurueck(self):
        (Z.ERINNERUNGEN_DATEI, Z._ALTE_DATEI, A.log,
         E.lade_einstellungen, E.speichere_einstellungen) = self._alt

    def auto(self):
        return [e for e in Z.lade_erinnerungen() if e.get("auto")]

    def abgleichen(self, liste, **kw):
        return A.auto_anwenden(abruf(liste, **kw), JETZT)


class AbgleichTest(Basis):
    def test_zwei_termine_aus_zwei_kalendern_vier_alarme(self):
        erg = self.abgleichen(zwei_stammtische())
        self.assertEqual(erg["neu_alarme"], 4)
        self.assertEqual(erg["neu_termine"], 2)
        zeiten = sorted(e["faellig"][:16] for e in self.auto())
        self.assertEqual(zeiten, ["2026-10-18T14:30", "2026-10-18T15:00",
                                  "2026-10-21T14:30", "2026-10-21T15:00"])
        self.assertTrue(all(e["art"] == "alarm" for e in self.auto()))

    def test_zweiter_lauf_unveraendert(self):
        self.abgleichen(zwei_stammtische())
        vorher = open(Z.ERINNERUNGEN_DATEI, encoding="utf-8").read()
        erg = self.abgleichen(zwei_stammtische())
        self.assertEqual((erg["neu_alarme"], erg["entfernt"]), (0, 0))
        self.assertEqual(open(Z.ERINNERUNGEN_DATEI, encoding="utf-8").read(),
                         vorher, "Datei nicht neu geschrieben")
        self.assertEqual(len(self.auto()), 4, "nie doppelte Alarme")

    def test_verschobener_termin_verschiebt_den_alarm(self):
        self.abgleichen(zwei_stammtische())
        liste = [termin(18, 15, "KI-Stammtisch Cologne", "w:s1"),
                 termin(21, 16, "KI-Stammtisch Cologne", "w:s2")]
        erg = self.abgleichen(liste)
        self.assertEqual((erg["neu_alarme"], erg["entfernt"]), (2, 2))
        zeiten = sorted(e["faellig"][:16] for e in self.auto())
        self.assertEqual(zeiten[2:], ["2026-10-21T15:30",
                                      "2026-10-21T16:00"])

    def test_geloeschter_termin_entfernt_seine_alarme(self):
        self.abgleichen(zwei_stammtische())
        erg = self.abgleichen(zwei_stammtische()[:1])
        self.assertEqual(erg["entfernt"], 2)
        self.assertEqual(len(self.auto()), 2)

    def test_neuer_termin_bekommt_alarme(self):
        self.abgleichen(zwei_stammtische())
        erg = self.abgleichen(zwei_stammtische()
                              + [termin(19, 9, "Zahnarzt", "z1")])
        self.assertEqual((erg["neu_alarme"], erg["neu_termine"]), (2, 1))

    def test_ganztaegig_ohne_alarm(self):
        erg = self.abgleichen([termin(19, 0, "Urlaub", "u1", ganztag=True)])
        self.assertEqual(erg["neu_alarme"], 0)
        self.assertEqual(self.auto(), [])

    def test_von_hand_angelegtes_bleibt(self):
        A.anlegen(JETZT + datetime.timedelta(hours=2), "wecker",
                  "Wecker.", "", JETZT)
        A.anlegen(JETZT + datetime.timedelta(hours=1), "erinnerung",
                  "Erinnerung: Wäsche.", "", JETZT)
        A.anlegen(JETZT + datetime.timedelta(minutes=9), "timer", "Timer",
                  "", JETZT)
        A.anlegen(JETZT + datetime.timedelta(hours=3), "alarm", "Von Hand",
                  "", JETZT, termin="fremd")
        self.abgleichen(zwei_stammtische())
        self.abgleichen([])                  # alle Termine verschwinden
        arten = sorted(e["art"] for e in Z.lade_erinnerungen())
        self.assertEqual(arten, ["alarm", "erinnerung", "timer", "wecker"])
        self.assertEqual(self.auto(), [])

    def test_hand_alarm_fuer_denselben_termin_verhindert_doppelte(self):
        satz = A.termin_alarme({"anzahl": 1, "titel": None},
                               lambda v, t: (zwei_stammtische(), ""), JETZT)
        self.assertIn("Alarme gestellt", satz)
        erg = self.abgleichen(zwei_stammtische())
        self.assertEqual(erg["neu_termine"], 1, "nur der zweite Termin")

    def test_schalter_aus_entfernt_nur_automatische(self):
        self.abgleichen(zwei_stammtische())
        A.anlegen(JETZT + datetime.timedelta(hours=3), "wecker", "Wecker.",
                  "", JETZT)
        erg = A.auto_anwenden(abruf(zwei_stammtische()), JETZT, an=False)
        self.assertEqual(erg["entfernt"], 4)
        self.assertEqual([e["art"] for e in Z.lade_erinnerungen()],
                         ["wecker"])

    def test_kalenderausfall_laesst_alles_stehen(self):
        self.abgleichen(zwei_stammtische())
        erg = self.abgleichen([], fehler="Der Kalender antwortet nicht")
        self.assertTrue(erg["fehler"])
        self.assertEqual(len(self.auto()), 4)

    def test_unvollstaendiger_abruf_entfernt_nichts(self):
        self.abgleichen(zwei_stammtische())
        erg = self.abgleichen([termin(19, 9, "Zahnarzt", "z1")],
                              vollstaendig=False)
        self.assertEqual(erg["entfernt"], 0)
        self.assertEqual(len(self.auto()), 6)

    def test_vergangene_alarme_werden_nicht_angelegt(self):
        erg = A.auto_anwenden(
            abruf([termin(17, 10, "Gleich", "g1", minute=20)]), JETZT)
        self.assertEqual(erg["neu_alarme"], 1, "nur zum Termin, nicht -30")

    def test_beginnt_ueber_14_tage_nicht(self):
        erg = A.auto_anwenden(abruf([termin(31, 15, "Spaeter", "x1")]),
                              JETZT)
        self.assertEqual(erg["neu_alarme"], 0)

    def test_ansage_nur_bei_neuem(self):
        erg = self.abgleichen(zwei_stammtische())
        self.assertEqual(A.auto_satz(erg),
                         "Ich habe Alarme für zwei Termine eingerichtet.")
        self.assertEqual(A.auto_satz(self.abgleichen(zwei_stammtische())),
                         "")
        eins = A.auto_satz({"neu_termine": 1})
        self.assertEqual(eins, "Ich habe Alarme für einen Termin "
                               "eingerichtet.")

    def test_keine_titel_im_log(self):
        self.abgleichen([termin(19, 9, GEHEIM, "z1")])
        self.abgleichen([])
        self.assertNotIn(GEHEIM, " ".join(self.logs))

    def test_hole_ohne_kalender_ist_none(self):
        import assi_kalender as K
        orig = (K.freigegeben, K.ical_adresse)
        K.freigegeben, K.ical_adresse = (lambda: False), (lambda: "")
        self.addCleanup(lambda: setattr(K, "freigegeben", orig[0]))
        self.addCleanup(lambda: setattr(K, "ical_adresse", orig[1]))
        self.assertIsNone(A.auto_termine_holen(jetzt=JETZT))

    def test_hole_mit_attrappe(self):
        erg = A.auto_termine_holen(lambda v, t: (zwei_stammtische(), ""),
                                   JETZT)
        self.assertEqual(len(erg["liste"]), 2)
        self.assertTrue(erg["vollstaendig"])


def _lisa(ausfall_um=0.0):
    d = types.SimpleNamespace()
    d.gesagt = []
    d._auto_laeuft = True
    d._auto_fehler_um = ausfall_um
    d._auto_offene_ansage = ""
    d._telefon_laeuft = False
    d.stimme = types.SimpleNamespace(
        sprich=lambda t: d.gesagt.append(t), beschaeftigt=lambda: False)
    d.zustand = lambda *a, **k: None
    d.alarme = types.SimpleNamespace(klingelt_gerade=lambda: False)
    d._alarm_dialog = A.AlarmDialog(uhr=lambda: JETZT)
    d._anrufdialog = None
    d._ja_nein = None
    d._rueckfrage_offen = types.MethodType(assi.Lisa._rueckfrage_offen, d)
    d._auto_alarme_anwenden = types.MethodType(
        assi.Lisa._auto_alarme_anwenden, d)
    return d


class AnsageTest(Basis):
    def setUp(self):
        super().setUp()
        self._log = assi.log
        assi.log = lambda t, art="info": self.logs.append(t)
        self.addCleanup(setattr, assi, "log", self._log)
        # Die Termine der Tests liegen am JETZT-Samstag; die Assistenz
        # fragt aber die echte Uhr. Feste Uhr einsetzen, sonst sind die
        # Termine ab dem Tag danach "vergangen" und es gibt nichts
        # anzusagen.
        original = A.auto_anwenden
        A.auto_anwenden = lambda abruf, jetzt=None, an=True: original(
            abruf, jetzt or JETZT, an=an)
        self.addCleanup(setattr, A, "auto_anwenden", original)

    def test_neues_wird_einmal_pro_abgleich_angesagt(self):
        d = _lisa()
        d._auto_alarme_anwenden(abruf(zwei_stammtische()))
        self.assertEqual(d.gesagt,
                         ["Ich habe Alarme für zwei Termine eingerichtet."])
        d._auto_alarme_anwenden(abruf(zwei_stammtische()))
        self.assertEqual(len(d.gesagt), 1, "nichts Neues, nichts gesagt")

    def test_schalter_aus_legt_nichts_an(self):
        self.einstellungen = {"alarme": {"termine_automatisch": False}}
        d = _lisa()
        d._auto_alarme_anwenden(abruf(zwei_stammtische()))
        self.assertEqual(self.auto(), [])
        self.assertEqual(d.gesagt, [])

    def test_ausfall_hoechstens_einmal_pro_stunde(self):
        d = _lisa()
        zeit = [100000.0]
        import time
        original = time.time
        time.time = lambda: zeit[0]
        self.addCleanup(setattr, time, "time", original)
        ausfall = abruf([], fehler="Timeout")
        d._auto_alarme_anwenden(ausfall)
        d._auto_alarme_anwenden(ausfall)
        self.assertEqual(d.gesagt,
                         ["Der Kalender ist gerade nicht erreichbar."])
        zeit[0] += 3601
        d._auto_alarme_anwenden(ausfall)
        self.assertEqual(len(d.gesagt), 2)

    def test_abgelaufen_wird_beim_namen_genannt(self):
        import assi_kalender as K
        d = _lisa()
        d._auto_alarme_anwenden(abruf([], fehler=K.ABGELAUFEN_SATZ))
        self.assertEqual(d.gesagt, [K.ABGELAUFEN_SATZ])

    def test_waehrend_der_ausgabe_wird_nichts_dazwischen_gesagt(self):
        d = _lisa()
        d.stimme.beschaeftigt = lambda: True
        d._auto_alarme_anwenden(abruf(zwei_stammtische()))
        self.assertEqual(d.gesagt, [])
        d.stimme.beschaeftigt = lambda: False
        d._auto_alarme_anwenden(abruf(zwei_stammtische()))
        self.assertEqual(d.gesagt,
                         ["Ich habe Alarme für zwei Termine eingerichtet."])

    def test_hinweis_ausgefallener_kalender_wird_mitgesagt(self):
        d = _lisa()
        d._auto_alarme_anwenden(abruf(
            zwei_stammtische(),
            hinweise=["Der Webseitenkalender ist gerade nicht "
                      "erreichbar."]))
        self.assertIn("Webseitenkalender ist gerade nicht erreichbar",
                      d.gesagt[0])


class SprachwunschTest(Basis):
    def a(self, text):
        return A.analysiere(text, JETZT)

    def kal(self, liste=None):
        liste = zwei_stammtische() if liste is None else liste
        return lambda von, tage: (list(liste), "")

    def test_alarm_fuer_den_mittwoch(self):
        auftrag = self.a("Alarm für den Mittwoch")
        self.assertEqual(auftrag["art"], "termin_alarm")
        self.assertEqual(auftrag["datum"], datetime.date(2026, 10, 21))
        satz = A.termin_alarme(auftrag, self.kal(), JETZT)
        self.assertIn("Alarme gestellt", satz)
        zeiten = sorted(e["faellig"][:16] for e in Z.lade_erinnerungen())
        self.assertEqual(zeiten, ["2026-10-21T14:30", "2026-10-21T15:00"])

    def test_beide_alle_stammtisch_datum(self):
        self.assertEqual(self.a("Alarm für beide Termine")["anzahl"], 2)
        self.assertTrue(self.a("Alarm für alle Termine")["alle"])
        self.assertEqual(self.a("Alarm für den Stammtisch")["titel"],
                         "stammtisch")
        self.assertEqual(self.a("Alarm für den 21. Oktober")["datum"],
                         datetime.date(2026, 10, 21))
        self.assertEqual(self.a("Alarm für den 21.10.")["datum"],
                         datetime.date(2026, 10, 21))

    def test_beide_stellt_alarme_fuer_beide(self):
        satz = A.termin_alarme(self.a("Alarm für beide Termine"),
                               self.kal(), JETZT)
        self.assertIn("zwei Termine", satz)
        self.assertEqual(len(Z.lade_erinnerungen()), 4)

    def test_alle_termine_und_titel(self):
        A.termin_alarme(self.a("Alarm für alle Termine"), self.kal(), JETZT)
        self.assertEqual(len(Z.lade_erinnerungen()), 4)
        Z.speichere_erinnerungen([])
        satz = A.termin_alarme(self.a("Alarm für den Stammtisch"),
                               self.kal(), JETZT)
        self.assertIn("zwei Termine", satz)

    def test_wecker_mit_uhrzeit_bleibt_wecker(self):
        self.assertNotEqual(
            self.a("Alarm für Mittwoch um sieben Uhr")["art"],
            "termin_alarm")
        self.assertEqual(self.a("Wecker um sieben")["art"], "wecker")

    def test_mehrdeutig_eine_frage_in_einem_satz(self):
        auftrag = self.a("Ich möchte dass du mir dort einen Alarm machst "
                         "um 15 Uhr für den Termin")
        self.assertTrue(auftrag["einzeln"])
        satz, wahl = A.termin_alarme_voll(auftrag, self.kal(), JETZT)
        self.assertEqual(
            satz, "Für welchen Termin soll ich Alarme stellen: morgen "
            "um 15 Uhr oder am Mittwoch um 15 Uhr?")
        self.assertEqual(satz.count("?"), 1)
        self.assertEqual(len(wahl["kandidaten"]), 2)
        self.assertEqual(Z.lade_erinnerungen(), [], "noch nichts gestellt")

    def test_antwort_auf_die_wahl(self):
        auftrag = self.a("Alarm um 15 Uhr für den Termin")
        _satz, wahl = A.termin_alarme_voll(auftrag, self.kal(), JETZT)
        for antwort, anzahl in (("Mittwoch", 1), ("am Sonntag", 1),
                                ("beide", 2), ("der erste", 1),
                                ("der letzte", 1), ("alle", 2)):
            d = A.AlarmDialog(uhr=lambda: JETZT)
            d.wahl_setzen(wahl["auftrag"], wahl["kandidaten"])
            self.assertTrue(d.offen)
            ant = d.antwort(antwort)
            self.assertFalse(d.offen)
            Z.speichere_erinnerungen([])
            satz = A.termin_alarme(ant.termine, self.kal(), JETZT)
            self.assertIn("Alarme gestellt", satz, antwort)
            self.assertEqual(len(Z.lade_erinnerungen()), 2 * anzahl,
                             antwort)

    def test_rueckfrage_endet_immer_mit_einem_satz(self):
        auftrag = self.a("Alarm um 15 Uhr für den Termin")
        _s, wahl = A.termin_alarme_voll(auftrag, self.kal(), JETZT)
        for antwort, erwartet in (("", A.NICHTS_STILLE),
                                  ("   ", A.NICHTS_STILLE)):
            d = A.AlarmDialog(uhr=lambda: JETZT)
            d.wahl_setzen(wahl["auftrag"], wahl["kandidaten"])
            ant = d.antwort(antwort)
            self.assertEqual(ant.sprich, erwartet)
            self.assertFalse(d.offen)
        d = A.AlarmDialog(uhr=lambda: JETZT)
        d.wahl_setzen(wahl["auftrag"], wahl["kandidaten"])
        ant = d.antwort("Banane")
        self.assertIn("nicht verstanden", ant.sprich)
        self.assertIn("nichts eingerichtet", ant.sprich)
        # und die Rueckfragen nach der Uhrzeit
        for wort in ("alarm", "wecker", "timer", "erinnerung"):
            d = A.AlarmDialog(uhr=lambda: JETZT)
            d.zustand, d._frage = "frage", {"art": "frage", "was": wort}
            self.assertTrue(d.antwort("").sprich)
            d.zustand, d._frage = "frage", {"art": "frage", "was": wort}
            self.assertTrue(d.antwort("Banane").sprich)

    def test_schon_vorhanden_wird_gesagt(self):
        self.abgleichen_auto()
        satz = A.termin_alarme(self.a("Alarm für den Mittwoch"),
                               self.kal(), JETZT)
        self.assertEqual(
            satz, "Für den Termin am Mittwoch gibt es schon Alarme.")
        self.assertEqual(len(Z.lade_erinnerungen()), 4, "nicht doppelt")

    def test_teils_vorhanden_sagt_beides(self):
        A.auto_anwenden(abruf(zwei_stammtische()[:1]), JETZT)
        satz = A.termin_alarme(self.a("Alarm für beide Termine"),
                               self.kal(), JETZT)
        self.assertIn("Alarme gestellt", satz)
        self.assertIn("gab es schon Alarme", satz)

    def abgleichen_auto(self):
        A.auto_anwenden(abruf(zwei_stammtische()), JETZT)

    def test_kein_termin_am_tag_sagt_einen_satz(self):
        satz = A.termin_alarme(self.a("Alarm für den Freitag"),
                               self.kal(), JETZT)
        self.assertEqual(satz, "Ich finde dazu keinen Termin.")

    def test_schalter_per_sprache(self):
        d = A.AlarmDialog(uhr=lambda: JETZT)
        self.abgleichen_auto()
        ant = d.starten("Schalte die automatischen Alarme für Termine aus")
        self.assertIn("aus", ant.sprich)
        self.assertIn("entfernt", ant.sprich)
        self.assertFalse(E.auto_alarme_an())
        self.assertEqual(self.auto_liste(), [])
        ant = d.starten("Richte automatisch Alarme für meine Termine ein")
        self.assertTrue(ant.auto)
        self.assertTrue(E.auto_alarme_an())

    def auto_liste(self):
        return [e for e in Z.lade_erinnerungen() if e.get("auto")]

    def test_alte_saetze_laufen_weiter(self):
        auftrag = self.a("Richte für meine beiden Termine einen Alarm ein")
        self.assertEqual(auftrag["anzahl"], 2)
        auftrag = self.a("Alarm für den nächsten Termin")
        self.assertEqual(auftrag["anzahl"], 1)


class StummerAbbruchTest(Basis):
    """Nach "Für wann soll der Alarm sein?" kam kein Mikrofon mehr: Der
    Waechter startete den Weckwort-Faden mitten in der Ansage (zustand
    schlaeft), und _nach_dem_sprechen kehrte wegen des Zustands still um."""

    def host(self):
        d = types.SimpleNamespace()
        d.aufgerufen = []
        d._zustand = "spricht"
        d.gesagt = []
        d._mikrofon_aus = False
        d._wecker = None
        d._aufnahme = None
        d._horcher = None
        d._denker = None
        d._einstellungsseite = None
        d._telefon_laeuft = False
        d._notruf_laeuft = False
        d._hatte_gespraech = False
        d._messung_faellig = False
        d._messschritt = None
        d._weckwort_test = None
        d._vorleser = None
        d._im_nachlauf = False
        d.bild = None
        d.uhr = types.SimpleNamespace(merke=lambda t: None)
        d.stimme = types.SimpleNamespace(beschaeftigt=lambda: True)
        d._alarm_dialog = A.AlarmDialog(uhr=lambda: JETZT)
        d._anrufdialog = None
        d._ja_nein = None
        d._timer_verankern = lambda: None
        d._nachfrage_sekunden = lambda: 0
        d._klingel_frage = None
        d._aufnehmen = lambda nachlauf=False: d.aufgerufen.append(
            ("aufnehmen", nachlauf))
        d._lauschen_starten = lambda: (
            d.aufgerufen.append("lauschen"),
            setattr(d, "_zustand", "schlaeft"))
        d.zustand = lambda name, *a: setattr(d, "_zustand", name)
        for name in ("_nach_dem_sprechen", "_rueckfrage_offen",
                     "_wecker_waechter", "_ohne_alexa_erlaubt"):
            setattr(d, name, types.MethodType(getattr(assi.Lisa, name), d))
        return d

    def _schalter(self, an):
        """nachfrage_ohne_weckwort (Vorgabe seit 8.12.2026: aus)."""
        import assi_einstellungen as _E
        p = _mock.patch.object(
            _E, "nachfrage_ohne_weckwort", return_value=an)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        super().setUp()
        self._lg = assi.log
        assi.log = lambda t, art="info": self.logs.append(t)
        self.addCleanup(setattr, assi, "log", self._lg)
        self._qt = assi.QTimer.singleShot
        assi.QTimer.singleShot = staticmethod(lambda ms, f: f())
        self.addCleanup(setattr, assi.QTimer, "singleShot", self._qt)

    def test_waechter_wartet_waehrend_die_stimme_spricht(self):
        d = self.host()
        d._wecker_waechter()
        self.assertEqual(d.aufgerufen, [], "kein Neustart mitten in der "
                                           "Ansage")
        d.stimme.beschaeftigt = lambda: False
        d._zustand = "schlaeft"
        d._wecker_waechter()
        self.assertEqual(d.aufgerufen, ["lauschen"], "sonst wie bisher")

    def test_offene_rueckfrage_oeffnet_das_mikrofon_auch_bei_falschem_zustand(
            self):
        d = self.host()
        d._alarm_dialog.starten("Alarm einrichten")        # Rueckfrage
        self.assertTrue(d._alarm_dialog.offen)
        d._zustand = "schlaeft"      # Das hat der Waechter angerichtet.
        self._schalter(True)         # Mit Schalter: wie bisher.
        d._nach_dem_sprechen()
        self.assertEqual(d.aufgerufen, [("aufnehmen", True)])
        self.assertTrue(any("Rueckfrage offen" in z for z in self.logs))

    def test_rueckfrage_ohne_schalter_wartet_auf_alexa(self):
        d = self.host()
        d._alarm_dialog.starten("Alarm einrichten")
        d._zustand = "schlaeft"
        self._schalter(False)        # Vorgabe: nur nach "Alexa".
        d._nach_dem_sprechen()
        self.assertNotIn(("aufnehmen", True), d.aufgerufen)
        self.assertNotIn(("aufnehmen", False), d.aufgerufen)
        self.assertIn("lauschen", d.aufgerufen)

    def test_nachlauf_ohne_schalter_wartet_auf_alexa(self):
        d = self.host()
        d._hatte_gespraech = True
        d._nachfrage_sekunden = lambda: 5
        self._schalter(False)
        d._nach_dem_sprechen()
        self.assertNotIn(("aufnehmen", True), d.aufgerufen)
        self.assertIn("lauschen", d.aufgerufen)

    def test_telefon_frage_oeffnet_auch_ohne_schalter(self):
        d = self.host()
        d._hatte_gespraech = True
        d._nachfrage_sekunden = lambda: 5
        d._klingel_frage = lambda ja: ""
        self._schalter(False)
        d._nach_dem_sprechen()
        self.assertEqual(d.aufgerufen, [("aufnehmen", True)])

    def test_ohne_rueckfrage_bleibt_alles_wie_bisher(self):
        d = self.host()
        d._zustand = "schlaeft"
        d._nach_dem_sprechen()
        self.assertEqual(d.aufgerufen, [])

    def test_rueckfrage_ohne_nachlauffenster_wird_trotzdem_gehoert(self):
        d = self.host()
        d._alarm_dialog.starten("Alarm einrichten")
        d._hatte_gespraech = True
        self._schalter(True)         # Mit Schalter: wie bisher.
        d._nach_dem_sprechen()       # _nachfrage_sekunden() ist 0
        self.assertEqual(d.aufgerufen, [("aufnehmen", True)])


class ZwischenspeicherTest(unittest.TestCase):
    """Der Schluessel der Sprachausgabe ist Stimme, voller Text und
    Lautstaerke: Ein anderer Inhalt kommt nie aus dem Zwischenspeicher."""

    def test_anderer_text_anderer_schluessel(self):
        import assi_stimme as S
        sonntag = ("Für deinen Termin morgen habe ich Alarme gestellt: "
                   "15 Uhr, Stammtisch.")
        mittwoch = ("Für deinen Termin am 21.10. habe ich Alarme gestellt: "
                    "15 Uhr, Stammtisch.")
        a = S._dateiname(sonntag, "stimme", "")
        b = S._dateiname(mittwoch, "stimme", "")
        self.assertNotEqual(a, b)
        self.assertEqual(a, S._dateiname(sonntag, "stimme", ""))
        self.assertNotEqual(a, S._dateiname(sonntag, "stimme", "laut"))
        self.assertNotEqual(a, S._dateiname(sonntag, "andere", ""))

    def test_der_satz_zum_termin_nennt_den_tag(self):
        text1 = A._schon_gesagt([termin(21, 15, "x", "w:1")], JETZT)
        text2 = A._schon_gesagt([termin(18, 15, "x", "w:1")], JETZT)
        self.assertNotEqual(text1, text2)


class LogUmleitungTest(unittest.TestCase):
    def test_tests_schreiben_nicht_in_die_echte_log(self):
        import assi_ohr as OHR
        pfade = [getattr(h, "baseFilename", "") for h in OHR.LOG.handlers]
        echt = os.path.join(OHR.basis(), "assi_fehler.log")
        self.assertNotIn(echt, pfade)
        self.assertTrue(any("assi_test_fehler.log" in p for p in pfade))
        self.assertNotEqual(OHR._log_pfad(), echt)


if __name__ == "__main__":
    unittest.main()
