"""Tests Block 378: Timer, Wecker, Erinnerungen, Alarme, Klingeln, Stille.

Uhr, Tonausgabe, Kalender und Sprachausgabe sind Attrappen: kein echter
Alarmton, kein Netz, kein Anruf. Die Speicherdatei liegt in einem
Zwischenordner. Terminnamen und Zeiten sind erfunden.
"""

import datetime
import logging
import os
import shutil
import tempfile
import types
import unittest

_LOGGER = logging.getLogger("assistenz")
_LOGGER.disabled = True
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QObject, Signal

import assi
import assi_alarme as A
import assi_zeit as Z

JETZT = datetime.datetime(2026, 10, 17, 10, 0, 0)


def _dt(stunde, minute=0, tage=0, sekunden=0):
    return (JETZT.replace(hour=stunde, minute=minute)
            + datetime.timedelta(days=tage, seconds=sekunden))


class Speicher(unittest.TestCase):
    """Eigene Speicherdatei je Test."""

    def setUp(self):
        QCoreApplication.instance() or QCoreApplication([])
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self._alt = (Z.ERINNERUNGEN_DATEI, Z._ALTE_DATEI)
        Z.ERINNERUNGEN_DATEI = os.path.join(self.ordner, "alarme.json")
        Z._ALTE_DATEI = os.path.join(self.ordner, "alt.json")
        self.addCleanup(self._zurueck)
        self.logs = []
        self._log = A.log
        A.log = lambda t, art="info": self.logs.append(t)
        self.addCleanup(setattr, A, "log", self._log)

    def _zurueck(self):
        Z.ERINNERUNGEN_DATEI, Z._ALTE_DATEI = self._alt


class ParserTest(unittest.TestCase):
    def a(self, text):
        return A.analysiere(text, JETZT)

    def test_timer(self):
        for text, sek, name in (
                ("Stell einen Timer auf zehn Minuten", 600, ""),
                ("Timer fünf Minuten", 300, ""),
                ("Timer eine halbe Stunde", 1800, ""),
                ("Timer 90 Sekunden", 90, ""),
                ("Timer Nudeln acht Minuten", 480, "Nudeln"),
                ("Mach mir einen Timer auf eine Stunde und zehn Minuten",
                 4200, ""),
                ("Timer eine Viertelstunde", 900, ""),
                ("Timer anderthalb Stunden", 5400, "")):
            auftrag = self.a(text)
            self.assertEqual(auftrag["art"], "timer", text)
            self.assertEqual(auftrag["sekunden"], sek, text)
            self.assertEqual(auftrag["name"], name, text)

    def test_wecker(self):
        for text, ziel in (
                ("Weck mich um sieben Uhr", _dt(7, 0, 1)),
                ("Wecker auf halb acht", _dt(7, 30, 1)),
                ("Wecker morgen um 6:45", _dt(6, 45, 1)),
                ("Wecker heute um 15 Uhr", _dt(15, 0)),
                ("Wecker heute abend um acht", _dt(20, 0)),
                ("Wecker übermorgen um sieben", _dt(7, 0, 2)),
                ("Wecker viertel vor sieben", _dt(6, 45, 1)),
                ("Alarm um sieben Uhr", _dt(7, 0, 1))):
            auftrag = self.a(text)
            self.assertEqual(auftrag["art"], "wecker", text)
            self.assertEqual(auftrag["zeit"], ziel, text)

    def test_erinnerung(self):
        auftrag = self.a("Erinnere mich in zwanzig Minuten an die Wäsche")
        self.assertEqual(auftrag["art"], "erinnerung")
        self.assertEqual(auftrag["zeit"], JETZT
                         + datetime.timedelta(minutes=20))
        self.assertEqual(auftrag["inhalt"], "die Wäsche")
        auftrag = self.a("Erinnere mich um 15 Uhr an den Anruf")
        self.assertEqual(auftrag["zeit"], _dt(15, 0))
        self.assertEqual(auftrag["inhalt"], "den Anruf")

    def test_termin_alarm(self):
        auftrag = self.a("Richte für meine beiden Termine einen Alarm ein")
        self.assertEqual(auftrag["art"], "termin_alarm")
        self.assertEqual(auftrag["anzahl"], 2)
        auftrag = self.a("Alarm für den Termin morgen um 10")
        self.assertEqual((auftrag["tag"], auftrag["uhrzeit"],
                          auftrag["anzahl"], auftrag["einzeln"]),
                         ("morgen", (10, 0), None, True))
        auftrag = self.a("Alarm für den nächsten Termin")
        self.assertEqual(auftrag["anzahl"], 1)
        auftrag = self.a("Alarm für den Termin zehn Minuten vorher")
        self.assertEqual(auftrag["vorlauf"], 10)

    def test_verwalten_und_stopp(self):
        self.assertEqual(self.a("Welche Alarme habe ich")["art"], "liste")
        self.assertEqual(self.a("Lösche alle Alarme")["art"], "loeschen")
        self.assertEqual(self.a("Stopp")["art"], "stopp")
        self.assertEqual(self.a("Alarm aus")["art"], "stopp")
        # Timer loeschen und fragen bleibt bei assi_zeit.
        self.assertIsNone(self.a("Lösche den Timer"))
        self.assertIsNone(self.a("Welche Timer laufen"))

    def test_fehlende_angaben_sind_fragen(self):
        self.assertEqual(self.a("Alarm einrichten"),
                         {"art": "frage", "was": "alarm"})
        self.assertEqual(self.a("Stell einen Timer"),
                         {"art": "frage", "was": "timer"})
        self.assertEqual(self.a("Wecker stellen")["art"], "frage")

    def test_kein_zeitbefehl(self):
        for text in ("Wie ist das Wetter", "Ruf mein Handy an",
                     "Was habe ich für Termine", "Danke"):
            self.assertIsNone(self.a(text), text)


class EinrichtenTest(Speicher):
    def _eintraege(self):
        return Z.lade_erinnerungen()

    def test_bestaetigung_sagt_genau_was_gespeichert_wurde(self):
        d = A.AlarmDialog(uhr=lambda: JETZT)
        self.assertEqual(d.starten("Stell einen Timer auf zehn Minuten"
                                   ).sprich, "Timer 10 Minuten. Ab jetzt.")
        self.assertEqual(d.starten("Timer Nudeln acht Minuten").sprich,
                         "Timer Nudeln, 8 Minuten. "
                         "Es laufen jetzt zwei Timer. Ab jetzt.")
        self.assertEqual(d.starten("Weck mich um sieben Uhr").sprich,
                         "Wecker auf 7 Uhr gestellt, morgen früh.")
        self.assertEqual(d.starten("Erinnere mich um 15 Uhr an den Anruf"
                                   ).sprich,
                         "Ich erinnere dich heute um 15 Uhr an den Anruf.")
        arten = sorted(e["art"] for e in self._eintraege())
        self.assertEqual(arten, ["erinnerung", "timer", "timer", "wecker"])
        timer = [e for e in self._eintraege() if e["art"] == "timer"]
        # vorlaeufig: Dauer plus 20 Sekunden Aufschlag, bis "Ab jetzt."
        # zu Ende gesprochen ist
        self.assertEqual(timer[0]["faellig"],
                         (JETZT + datetime.timedelta(minutes=10, seconds=20)
                          ).isoformat(timespec="seconds"))

    def test_alarm_einrichten_fragt_genau_einmal_nach(self):
        d = A.AlarmDialog(uhr=lambda: JETZT)
        a = d.starten("Alarm einrichten")
        self.assertTrue(a.offen)
        self.assertIn("Für wann", a.sprich)
        self.assertTrue(d.offen)
        a = d.antwort("um sieben Uhr")
        self.assertFalse(d.offen)
        self.assertEqual(a.sprich, "Alarm auf 7 Uhr gestellt, morgen früh.")
        self.assertEqual(len(self._eintraege()), 1)

    def test_unklar_oder_leer_heisst_nichts_eingerichtet(self):
        for antwort in ("", "   ", "Banane", "vielleicht"):
            d = A.AlarmDialog(uhr=lambda: JETZT)
            d.starten("Alarm einrichten")
            a = d.antwort(antwort)
            erwartet = (A.NICHTS_STILLE if not antwort.strip()
                        else A.NICHTS_UNKLAR)
            self.assertEqual(a.sprich, erwartet, antwort)
            self.assertIn("nichts eingerichtet", a.sprich)
            self.assertFalse(d.offen)
        self.assertEqual(self._eintraege(), [])

    def test_timer_ohne_dauer(self):
        d = A.AlarmDialog(uhr=lambda: JETZT)
        self.assertEqual(d.starten("Stell einen Timer").sprich,
                         "Wie lange soll der Timer laufen?")
        self.assertEqual(d.antwort("zwanzig Minuten").sprich,
                         "Timer 20 Minuten. Ab jetzt.")

    def test_verwalten(self):
        d = A.AlarmDialog(uhr=lambda: JETZT)
        self.assertEqual(d.starten("Welche Alarme habe ich").sprich,
                         "Du hast keinen Alarm gestellt.")
        d.starten("Weck mich um sieben Uhr")
        d.starten("Timer fünf Minuten")
        satz = d.starten("Welche Alarme habe ich").sprich
        self.assertIn("2 Einträge", satz)
        self.assertIn("Wecker um 7 Uhr", satz)
        self.assertEqual(d.starten("Lösche alle Alarme").sprich,
                         "Ein Alarm gelöscht.")
        self.assertEqual([e["art"] for e in self._eintraege()], ["timer"])
        self.assertEqual(d.starten("Lösche alle Alarme").sprich,
                         "Es ist kein Alarm gestellt.")

    def test_speichern_und_wiederladen_nach_neustart(self):
        d = A.AlarmDialog(uhr=lambda: JETZT)
        d.starten("Weck mich um sieben Uhr")
        # "Neustart": alles neu, nur die Datei bleibt.
        neu = A.AlarmDienst(uhr=lambda: JETZT)
        self.assertEqual(len(Z.lade_erinnerungen()), 1)
        self.assertEqual(neu.klingelt_gerade(), False)
        self.assertEqual(os.listdir(self.ordner), ["alarme.json"],
                         "keine Zwischendatei bleibt")

    def test_beschaedigte_datei_ist_leer_nicht_absturz(self):
        with open(Z.ERINNERUNGEN_DATEI, "w") as f:
            f.write("kaputt{")
        self.assertEqual(Z.lade_erinnerungen(), [])
        with open(Z.ERINNERUNGEN_DATEI, "w") as f:
            f.write('{"kein": "Liste"}')
        self.assertEqual(Z.lade_erinnerungen(), [])

    def test_alte_datei_wird_einmal_uebernommen(self):
        import json
        alt = [{"faellig": "2030-01-01T00:00:00", "text": "x",
                "art": "wecker"}]
        with open(Z._ALTE_DATEI, "w") as f:
            json.dump(alt, f)
        self.assertEqual(Z.lade_erinnerungen(), alt)
        self.assertTrue(os.path.isfile(Z.ERINNERUNGEN_DATEI))


def kalender(termine, fehler=""):
    return lambda von, tage: (list(termine), fehler)


def termin(stunde, minute, titel, tage=0, ganztag=False):
    return {"titel": titel, "beginn": _dt(stunde, minute, tage),
            "ende": None, "ganztag": ganztag, "kennung": titel}


class TerminAlarmTest(Speicher):
    def test_zwei_termine_standard_30_minuten_und_zum_termin(self):
        liste = [termin(14, 0, "Zahnarzt Dr. Müller"),
                 termin(16, 30, "Besprechung mit Frau Meier")]
        satz = A.termin_alarme(A.analysiere(
            "Richte für meine beiden Termine einen Alarm ein", JETZT),
            kalender(liste), JETZT)
        self.assertEqual(
            satz, "Für deine zwei Termine heute habe ich Alarme gestellt: "
            "14 Uhr, Zahnarzt Dr. Müller. 16 Uhr 30, Besprechung mit Frau "
            "Meier. Jeweils 30 Minuten vorher und zum Termin.")
        eintraege = sorted(Z.lade_erinnerungen(),
                           key=lambda e: e["faellig"])
        self.assertEqual([e["faellig"][11:16] for e in eintraege],
                         ["13:30", "14:00", "16:00", "16:30"])
        self.assertEqual(eintraege[0]["text"],
                         "In 30 Minuten: Zahnarzt Dr. Müller")
        self.assertEqual(eintraege[1]["text"],
                         "Termin jetzt: Zahnarzt Dr. Müller")
        self.assertTrue(all(e["art"] == "alarm" for e in eintraege))

    # ---- Block 390: Termine mit Zeitzone (Google, iCal) -----------

    def _zone(self, stunde, minute, titel, tage=0, stunden=2):
        zone = datetime.timezone(datetime.timedelta(hours=stunden))
        t = termin(stunde, minute, titel, tage)
        t["beginn"] = t["beginn"].replace(tzinfo=zone)
        return t

    def test_zwei_termine_mit_zeitzone_einer_wiederkehrend(self):
        # Sonntag und Mittwoch 15 Uhr (Winter-/Sommerzeit egal): beide
        # kommen mit Zone; vorher TypeError beim Vergleich mit der Uhr.
        liste = [self._zone(15, 0, "Stammtisch", tage=1),
                 self._zone(15, 0, "Stammtisch", tage=4)]
        satz = A.termin_alarme(A.analysiere(
            "Kannst du für beide Termine einen Alarm einstellen", JETZT),
            kalender(liste), JETZT)
        self.assertIn("Alarme gestellt", satz)
        self.assertNotIn("Fehler im Programm", satz)
        self.assertEqual(len(Z.lade_erinnerungen()), 4)

    def test_alarm_nur_fuer_den_naechsten_termin_mit_zeitzone(self):
        liste = [self._zone(15, 0, "Stammtisch", tage=4),
                 self._zone(15, 0, "Stammtisch", tage=1)]
        satz = A.termin_alarme(A.analysiere(
            "Richte mir einen Alarm für den nächsten Termin ein", JETZT),
            kalender(liste), JETZT)
        self.assertIn("Für deinen Termin", satz)
        faellig = sorted(e["faellig"] for e in Z.lade_erinnerungen())
        self.assertEqual([f[:16] for f in faellig],
                         ["2026-10-18T14:30", "2026-10-18T15:00"])

    def test_zone_wird_nach_ortszeit_umgerechnet(self):
        utc = datetime.timezone.utc
        t = termin(0, 0, "Stammtisch", tage=1)
        t["beginn"] = datetime.datetime(2026, 10, 18, 13, 0, tzinfo=utc)
        A.termin_alarme(A.analysiere("Alarm für den nächsten Termin", JETZT),
                        kalender([t]), JETZT)
        faellig = sorted(e["faellig"] for e in Z.lade_erinnerungen())
        self.assertEqual(faellig[-1][:16], "2026-10-18T15:00")

    def test_programmfehler_sagt_den_satz_und_loggt_ort_ohne_titel(self):
        def kaputt(von, tage):
            return [{"titel": "Geheimer Titel", "beginn": "kein Datum",
                     "ganztag": False}], ""
        satz = A.termin_alarme({}, kaputt, JETZT)
        self.assertEqual(
            satz, "Der Alarm hat nicht geklappt. Das ist ein Fehler im "
            "Programm, nicht in deiner Anmeldung.")
        zeile = [z for z in self.logs if z.startswith("Termin-Alarme")][0]
        self.assertRegex(zeile, r"assi_alarme\.py:\d+ _termine_waehlen")
        self.assertIn("TypeError", zeile)
        self.assertNotIn("Geheimer Titel", zeile)
        self.assertNotIn("kein Datum", zeile)

    def test_verbindungsfehler_und_abgelaufen_je_ein_satz(self):
        self.assertEqual(A.termin_alarme({}, kalender([], "Timeout"), JETZT),
                         "Der Kalender ist gerade nicht erreichbar.")
        import assi_kalender as KAL
        satz = A.termin_alarme(
            {}, kalender([], KAL.ABGELAUFEN_SATZ), JETZT)
        self.assertTrue(satz.startswith(KAL.ABGELAUFEN_SATZ))

    def test_vorlauf_nach_angabe(self):
        satz = A.termin_alarme(A.analysiere(
            "Alarm für den Termin zehn Minuten vorher", JETZT),
            kalender([termin(14, 0, "Zahnarzt")]), JETZT)
        self.assertIn("Jeweils 10 Minuten vorher", satz)
        zeiten = sorted(e["faellig"][11:16]
                        for e in Z.lade_erinnerungen())
        self.assertEqual(zeiten, ["13:50", "14:00"])

    def test_termin_morgen_um_zehn(self):
        liste = [termin(9, 0, "Frueh", 1), termin(10, 0, "Zehn Uhr", 1)]
        satz = A.termin_alarme(A.analysiere(
            "Alarm für den Termin morgen um 10", JETZT),
            kalender(liste), JETZT)
        self.assertIn("Für deinen Termin morgen", satz)
        self.assertIn("Zehn Uhr", satz)
        self.assertNotIn("Frueh", satz)
        self.assertEqual(len(Z.lade_erinnerungen()), 2)
        satz = A.termin_alarme(A.analysiere(
            "Alarm für den Termin morgen um 11", JETZT),
            kalender(liste), JETZT)
        self.assertEqual(satz, "Ich finde keinen Termin zu dieser "
                               "Uhrzeit.")

    def test_lange_titel_nur_sechs_woerter(self):
        satz = A.termin_alarme(A.analysiere(
            "Alarm für den Termin", JETZT),
            kalender([termin(14, 0, "eins zwei drei vier fuenf sechs "
                                    "sieben acht")]), JETZT)
        self.assertIn("eins zwei drei vier fuenf sechs ...", satz)
        self.assertNotIn("sieben", satz)

    def test_ganztag_und_vergangene_werden_uebersprungen(self):
        liste = [termin(0, 0, "Ganztag", ganztag=True),
                 termin(8, 0, "Vorbei"), termin(14, 0, "Kommt")]
        satz = A.termin_alarme(A.analysiere("Alarm für den Termin", JETZT),
                               kalender(liste), JETZT)
        self.assertIn("Kommt", satz)
        self.assertNotIn("Vorbei", satz)
        self.assertNotIn("Ganztag", satz)

    def test_doppelt_gestellt_ersetzt_statt_zu_verdoppeln(self):
        k = kalender([termin(14, 0, "Zahnarzt")])
        auftrag = A.analysiere("Alarm für den Termin", JETZT)
        A.termin_alarme(auftrag, k, JETZT)
        A.termin_alarme(auftrag, k, JETZT)
        self.assertEqual(len(Z.lade_erinnerungen()), 2)

    def test_fehler_und_leere_werden_gesprochen(self):
        auftrag = A.analysiere("Alarm für den Termin", JETZT)
        self.assertIn("nicht erreichbar", A.termin_alarme(
            auftrag, kalender([], "Der Kalender antwortet nicht"), JETZT))
        self.assertEqual(A.termin_alarme(auftrag, kalender([]), JETZT),
                         "Ich finde keinen kommenden Termin.")

        def kaputt(von, tage):
            raise RuntimeError("Netz weg")
        satz = A.termin_alarme(auftrag, kaputt, JETZT)
        self.assertIn("nicht geklappt", satz)
        self.assertEqual(Z.lade_erinnerungen(), [])

    def test_logs_ohne_terminbeschreibungen(self):
        A.termin_alarme(A.analysiere("Alarm für den Termin", JETZT),
                        kalender([termin(14, 0, "Geheimer Termin XYZ")]),
                        JETZT)

        def kaputt(von, tage):
            raise RuntimeError("Geheimer Termin XYZ")
        A.termin_alarme(A.analysiere("Alarm für den Termin", JETZT),
                        kaputt, JETZT)
        self.assertNotIn("Geheimer", " ".join(self.logs))


class KlingelnTest(Speicher):
    def _dienst(self):
        self.jetzt = [JETZT]
        d = A.AlarmDienst(uhr=lambda: self.jetzt[0])
        self.klingeln, self.gestoppt, self.unbest, self.nachgemeldet = \
            [], [], [], []
        d.klingelt.connect(self.klingeln.append)
        d.gestoppt.connect(lambda: self.gestoppt.append(1))
        d.unbestaetigt.connect(lambda: self.unbest.append(1))
        d.nachgemeldet.connect(self.nachgemeldet.append)
        return d

    def _faellig_um(self, sekunden, art="wecker", text="Wecker."):
        A.anlegen(JETZT + datetime.timedelta(seconds=sekunden), art, text,
                  jetzt=JETZT)

    def test_klingelt_und_wiederholt_alle_20_sekunden(self):
        d = self._dienst()
        self._faellig_um(5)
        d.pruefen(JETZT)
        self.assertEqual(self.klingeln, [])
        for sek, soll in ((5, 1), (14, 1), (24, 1), (25, 2), (30, 2),
                          (45, 3), (65, 4)):
            d.pruefen(JETZT + datetime.timedelta(seconds=sek))
            self.assertEqual(len(self.klingeln), soll, sek)
        self.assertEqual(set(self.klingeln), {"Wecker."})
        self.assertTrue(d.klingelt_gerade())

    def test_text_von_timer_und_termin(self):
        d = self._dienst()
        A.anlegen(JETZT, "timer", "Timer", jetzt=JETZT)
        A.anlegen(JETZT, "alarm", "In 30 Minuten: Zahnarzt", jetzt=JETZT)
        d.pruefen(JETZT)
        self.assertEqual(self.klingeln,
                         ["Timer abgelaufen. In 30 Minuten: Zahnarzt"])

    def test_stopp_beendet_und_raeumt_auf(self):
        d = self._dienst()
        self._faellig_um(0)
        d.pruefen(JETZT)
        self.assertEqual(d.stopp(), 1)
        self.assertEqual(self.gestoppt, [1])
        self.assertFalse(d.klingelt_gerade())
        self.assertEqual(Z.lade_erinnerungen(), [])
        d.pruefen(JETZT + datetime.timedelta(seconds=40))
        self.assertEqual(len(self.klingeln), 1, "klingelt nicht weiter")
        self.assertEqual(d.stopp(), 0)

    def test_hoechstens_fuenf_minuten(self):
        d = self._dienst()
        self._faellig_um(0)
        d.pruefen(JETZT)
        for sek in range(20, 300, 20):
            d.pruefen(JETZT + datetime.timedelta(seconds=sek))
        anzahl = len(self.klingeln)
        self.assertEqual(anzahl, 15)
        d.pruefen(JETZT + datetime.timedelta(seconds=300))
        self.assertEqual(self.unbest, [1])
        self.assertFalse(d.klingelt_gerade())
        self.assertEqual(Z.lade_erinnerungen(), [])
        d.pruefen(JETZT + datetime.timedelta(seconds=320))
        self.assertEqual(len(self.klingeln), anzahl, "danach Ruhe")
        self.assertEqual(self.unbest, [1], "nur einmal gemeldet")

    def test_klingelnder_timer_steht_nicht_mehr_in_der_anzeige(self):
        d = self._dienst()
        A.anlegen(JETZT, "timer", "Timer", jetzt=JETZT)
        self.assertEqual(len(Z.laufende_timer()), 1)
        d.pruefen(JETZT)
        self.assertEqual(Z.laufende_timer(), [])

    def test_verpasster_alarm_wird_einmal_nachgemeldet(self):
        d = self._dienst()
        A.anlegen(_dt(8, 0), "wecker", "Wecker.", jetzt=_dt(7, 0))
        A.anlegen(_dt(9, 30), "alarm", "In 30 Minuten: X", jetzt=_dt(7, 0))
        A.anlegen(_dt(23, 0), "wecker", "Wecker.", jetzt=_dt(7, 0))
        d.beim_start(JETZT)
        self.assertEqual(self.nachgemeldet,
                         ["Du hattest einen Wecker um 8 Uhr. "
                          "Du hattest einen Alarm um 9 Uhr 30."])
        self.assertEqual(len(Z.lade_erinnerungen()), 1, "Zukuenftiges bleibt")
        d.beim_start(JETZT)
        self.assertEqual(len(self.nachgemeldet), 1, "nicht endlos")

    def test_absturz_beim_klingeln_wird_nachgemeldet_nicht_neu_geklingelt(
            self):
        d = self._dienst()
        self._faellig_um(0)
        d.pruefen(JETZT)                   # klingelt, Datei hat klingelt
        neu = A.AlarmDienst(uhr=lambda: JETZT)   # "Neustart"
        meldungen = []
        neu.nachgemeldet.connect(meldungen.append)
        neu.beim_start(JETZT + datetime.timedelta(seconds=90))
        self.assertEqual(len(meldungen), 1)
        self.assertEqual(Z.lade_erinnerungen(), [])

    def test_viele_verpasste_werden_gekuerzt(self):
        d = self._dienst()
        for i in range(5):
            A.anlegen(_dt(6 + i, 0), "wecker", "Wecker.", jetzt=_dt(5, 0))
        d.beim_start(JETZT)
        self.assertIn("Und 2 weitere.", self.nachgemeldet[0])


class TimerAbJetztTest(Speicher):
    """Block 379: Der Timer laeuft genau ab dem Ende von "Ab jetzt."."""

    def _timer(self, text="Timer eine Minute", jetzt=JETZT):
        d = A.AlarmDialog(uhr=lambda: jetzt)
        antwort = d.starten(text)
        return antwort

    def test_saetze_mit_und_ohne_namen_und_mehreren_timern(self):
        self.assertEqual(self._timer("Timer eine Minute").sprich,
                         "Timer eine Minute. Ab jetzt.")
        self.assertEqual(self._timer("Timer Nudeln acht Minuten").sprich,
                         "Timer Nudeln, 8 Minuten. Es laufen jetzt zwei "
                         "Timer. Ab jetzt.")
        self.assertEqual(self._timer("Timer Eier fünf Minuten").sprich,
                         "Timer Eier, 5 Minuten. Es laufen jetzt drei "
                         "Timer. Ab jetzt.")
        for text in ("Timer eine Minute", "Timer Nudeln acht Minuten"):
            satz = self._timer(text).sprich
            self.assertEqual(satz.split()[-1], "jetzt.")
            self.assertNotIn(" auf ", satz)

    def test_vorlaeufig_dauer_plus_20_sekunden_mit_markierung(self):
        a = self._timer("Timer eine Minute")
        self.assertTrue(a.anker)
        e = Z.lade_erinnerungen()[0]
        self.assertTrue(e["ankern"])
        self.assertEqual(e["kennung"], a.anker)
        self.assertEqual(e["dauer"], 60)
        self.assertEqual(e["faellig"], (JETZT + datetime.timedelta(
            seconds=80)).isoformat(timespec="seconds"))

    def test_verankern_setzt_die_dauer_ab_jetzt_exakt(self):
        a = self._timer("Timer eine Minute")
        spaeter = JETZT + datetime.timedelta(seconds=7)
        self.assertTrue(A.verankern(a.anker, spaeter))
        e = Z.lade_erinnerungen()[0]
        self.assertNotIn("ankern", e)
        self.assertEqual(e["angelegt"], spaeter.isoformat(
            timespec="seconds"))
        self.assertEqual(e["faellig"], (spaeter + datetime.timedelta(
            seconds=60)).isoformat(timespec="seconds"))
        self.assertFalse(A.verankern(a.anker, spaeter), "nur einmal")
        self.assertFalse(A.verankern("gibt-es-nicht", spaeter))
        self.assertEqual(os.listdir(self.ordner), ["alarme.json"])

    def test_zwei_timer_kurz_hintereinander_werden_nicht_vermischt(self):
        a1 = self._timer("Timer Nudeln acht Minuten")
        a2 = self._timer("Timer Eier fünf Minuten")
        self.assertNotEqual(a1.anker, a2.anker)
        t1 = JETZT + datetime.timedelta(seconds=6)
        A.verankern(a1.anker, t1)
        liste = {e["kennung"]: e for e in Z.lade_erinnerungen()}
        self.assertNotIn("ankern", liste[a1.anker])
        self.assertTrue(liste[a2.anker]["ankern"], "der zweite wartet")
        self.assertEqual(liste[a1.anker]["faellig"], (
            t1 + datetime.timedelta(minutes=8)).isoformat(
                timespec="seconds"))
        self.assertEqual(liste[a2.anker]["faellig"], (
            JETZT + datetime.timedelta(minutes=5, seconds=20)).isoformat(
                timespec="seconds"))
        t2 = JETZT + datetime.timedelta(seconds=11)
        A.verankern(a2.anker, t2)
        liste = {e["kennung"]: e for e in Z.lade_erinnerungen()}
        self.assertEqual(liste[a2.anker]["faellig"], (
            t2 + datetime.timedelta(minutes=5)).isoformat(
                timespec="seconds"))
        self.assertEqual(liste[a1.anker]["faellig"], (
            t1 + datetime.timedelta(minutes=8)).isoformat(
                timespec="seconds"), "der erste blieb unberuehrt")

    def test_ohne_signal_bleibt_der_vorlaeufige_wert(self):
        a = self._timer("Timer eine Minute")
        vorher = Z.lade_erinnerungen()[0]["faellig"]
        self.assertTrue(A.anker_entfernen(a.anker))
        e = Z.lade_erinnerungen()[0]
        self.assertNotIn("ankern", e)
        self.assertEqual(e["faellig"], vorher)
        self.assertFalse(A.anker_entfernen(a.anker))

    def test_neustart_verliert_den_timer_nicht(self):
        a = self._timer("Timer eine Minute")
        vorher = Z.lade_erinnerungen()[0]["faellig"]
        dienst = A.AlarmDienst(uhr=lambda: JETZT)   # "Neustart"
        dienst.beim_start(JETZT)
        e = Z.lade_erinnerungen()[0]
        self.assertNotIn("ankern", e)
        self.assertEqual(e["faellig"], vorher)
        self.assertEqual(e["kennung"], a.anker)
        self.assertTrue(any("nicht neu verankert" in z for z in self.logs))

    def test_anzeige_zeigt_keinen_unverankerten_timer(self):
        a = self._timer("Timer eine Minute")
        self.assertEqual(Z.laufende_timer(), [], "nichts statt falscher Zeit")
        A.verankern(a.anker, JETZT)
        self.assertEqual(len(Z.laufende_timer()), 1)

    def test_vorlaeufiger_timer_klingelt_nie_zu_frueh(self):
        a = self._timer("Timer eine Minute")
        dienst = A.AlarmDienst(uhr=lambda: JETZT)
        klingeln = []
        dienst.klingelt.connect(klingeln.append)
        dienst.pruefen(JETZT + datetime.timedelta(seconds=60))
        self.assertEqual(klingeln, [])
        dienst.pruefen(JETZT + datetime.timedelta(seconds=80))
        self.assertEqual(klingeln, ["Timer abgelaufen."])

    def test_wecker_erinnerung_und_termin_behalten_ihre_saetze(self):
        d = A.AlarmDialog(uhr=lambda: JETZT)
        self.assertEqual(d.starten("Weck mich um sieben Uhr").sprich,
                         "Wecker auf 7 Uhr gestellt, morgen früh.")
        self.assertIsNone(d.starten("Weck mich um sieben Uhr").anker)
        self.assertEqual(
            d.starten("Erinnere mich in zwanzig Minuten an die Wäsche"
                      ).sprich,
            "Ich erinnere dich heute um 10 Uhr 20 an die Wäsche.")
        self.assertFalse([e for e in Z.lade_erinnerungen()
                          if e["art"] != "timer" and e.get("ankern")])


# ------------------------------------------------------ Hauptfenster

class _Knopf:
    def __init__(self):
        self.alarme = []

    def setze_alarm(self, text):
        self.alarme.append(text)


class _Dienst:
    def __init__(self, klingelt=True):
        self.klingelt = klingelt
        self.gestoppt = 0

    def klingelt_gerade(self):
        return self.klingelt

    def stopp(self):
        self.gestoppt += 1
        self.klingelt = False
        return 1


def _host(klingelt=False):
    d = types.SimpleNamespace()
    d.gesagt, d.toene = [], []
    d.stimme = types.SimpleNamespace(
        sprich=lambda t: d.gesagt.append(t),
        beschaeftigt=lambda: False)
    d.zustand = lambda *a, **k: None
    d.alarme = _Dienst(klingelt)
    d._alarm_dialog = A.AlarmDialog(uhr=lambda: JETZT)
    d._anrufknopf = _Knopf()
    d._hatte_gespraech = False
    d._aufnahme = None
    d._ja_nein = None
    d._anrufdialog = None
    d._im_nachlauf = False
    d._nachlauf = types.SimpleNamespace(stop=lambda: None)
    d.lbl_antwort = types.SimpleNamespace(setText=lambda t: None)
    d._nachfrage_ton_an = lambda: True
    d._lauschen_starten = lambda: d.toene.append("lauschen")
    d._stille_nach_weckwort = 0
    d._horcher = None
    d._vorleser = None
    d._einstellungsseite = None
    d._telefon_laeuft = False
    d.telefonfeld = types.SimpleNamespace(lage="")
    d.telefon = types.SimpleNamespace(im_gespraech=False)
    d._letzte_abbruch_stuecke = 0
    d._ausgabe_stoppen = lambda grund="": d.toene.append("stoppen")
    d._alarm_ergebnis = types.SimpleNamespace(
        emit=lambda satz: d.gesagt.append(satz))
    d._anker_offen = []
    for name in ("_timer_anker_merken", "_timer_verankern",
                 "_timer_startton", "_timer_anker_ablauf",
                 "_alarm_bearbeiten", "_alarm_antwort", "_alarm_sagen",
                 "_alarm_toene", "_alarm_klingelt", "_alarm_gestoppt",
                 "_alarm_unbestaetigt", "_alarm_nachgemeldet",
                 "_nichts_gehoert", "_abbrechen", "_knopf_geklickt",
                 "_alarm_termine_lauf", "_im_anruf"):
        setattr(d, name, types.MethodType(getattr(assi.Lisa, name), d))
    return d


class HauptfensterTest(Speicher):
    def setUp(self):
        super().setUp()
        self._ton = assi._ton
        assi._ton = lambda hoehe, dauer: self.toene.append(
            ("ton", hoehe, dauer))
        self.toene = []
        self.addCleanup(setattr, assi, "_ton", self._ton)
        self._dienst_weiter = assi.DIENST.weiter
        assi.DIENST.weiter = lambda: None
        self.addCleanup(setattr, assi.DIENST, "weiter",
                        self._dienst_weiter)
        import assi_einstellungen as _E
        self._qt = _E.quittungston_an
        _E.quittungston_an = lambda: True
        self.addCleanup(setattr, _E, "quittungston_an", self._qt)
        self._alog = assi.log
        self.hlogs = []
        assi.log = lambda t, art="info": self.hlogs.append(t)
        self.addCleanup(setattr, assi, "log", self._alog)

    def test_alarm_einrichten_ohne_zeit_fragt_und_schweigt_nicht(self):
        d = _host()
        self.assertTrue(d._alarm_bearbeiten("Alarm einrichten"))
        self.assertEqual(len(d.gesagt), 1)
        self.assertIn("Für wann", d.gesagt[0])
        self.assertTrue(d._alarm_dialog.offen)
        self.assertTrue(d._hatte_gespraech, "Antwort ohne Weckwort")
        # der Benutzer antwortet nicht: Stille -> nichts eingerichtet, gesagt.
        d._nichts_gehoert()
        self.assertEqual(d.gesagt[-1], A.NICHTS_STILLE)
        self.assertFalse(d._alarm_dialog.offen)

    def test_zeitbefehl_wird_ohne_sprachmodell_bestaetigt(self):
        d = _host()
        self.assertTrue(d._alarm_bearbeiten("Stell einen Timer auf "
                                            "zehn Minuten"))
        self.assertEqual(d.gesagt, ["Timer 10 Minuten. Ab jetzt."])
        self.assertFalse(d._alarm_bearbeiten("Wie ist das Wetter"))

    def test_fehler_im_alarm_wird_gesprochen(self):
        d = _host()
        original = A.fuehre_aus
        A.fuehre_aus = lambda *a, **k: 1 / 0
        try:
            self.assertTrue(d._alarm_bearbeiten("Timer fünf Minuten"))
        finally:
            A.fuehre_aus = original
        self.assertEqual(d.gesagt, [A.PROGRAMMFEHLER_SATZ])

    def test_termin_thread_sagt_auch_fehler(self):
        d = _host()
        original = A.termin_alarme_voll
        A.termin_alarme_voll = lambda *a, **k: 1 / 0
        try:
            d._alarm_termine_lauf({"art": "termin_alarm"})
        finally:
            A.termin_alarme_voll = original
        self.assertEqual(d.gesagt, [A.PROGRAMMFEHLER_SATZ])
        d._alarm_sagen("")
        self.assertEqual(d.gesagt[-1], A.PROGRAMMFEHLER_SATZ)

    def test_termin_befehl_startet_hintergrundfaden(self):
        d = _host()
        gestartet = []
        original = assi.threading.Thread
        assi.threading.Thread = lambda target=None, args=(), daemon=None: \
            types.SimpleNamespace(
                start=lambda: gestartet.append((target, args)))
        try:
            self.assertTrue(d._alarm_bearbeiten(
                "Richte für meine beiden Termine einen Alarm ein"))
        finally:
            assi.threading.Thread = original
        self.assertEqual(len(gestartet), 1, "nicht im Hauptthread")
        self.assertEqual(d.gesagt,
                         ["Einen Moment, ich sehe im Kalender nach."])

    def _geplant(self):
        """Faengt QTimer.singleShot ab (kein echtes Warten)."""
        geplant = []
        original = assi.QTimer.singleShot
        assi.QTimer.singleShot = staticmethod(
            lambda ms, f: geplant.append((ms, f)))
        self.addCleanup(setattr, assi.QTimer, "singleShot", original)
        return geplant

    def test_timer_wird_am_ende_der_ansage_verankert_mit_einem_ton(self):
        geplant = self._geplant()
        d = _host()
        d._alarm_bearbeiten("Timer eine Minute")
        self.assertEqual(d.gesagt, ["Timer eine Minute. Ab jetzt."])
        e = Z.lade_erinnerungen()[0]
        self.assertTrue(e["ankern"])
        self.assertEqual(geplant[0][0], 25000)
        self.assertEqual([t for t in self.toene if t[0] == "ton"], [],
                         "vor dem Ende der Ansage kein Ton")
        d._timer_verankern()               # das Signal gesprochen
        e = Z.lade_erinnerungen()[0]
        self.assertNotIn("ankern", e)
        toene = [t for t in self.toene if t[0] == "ton"]
        self.assertEqual(len(toene), 1, "Startton genau einmal")
        self.assertLess(toene[0][2], 500, "kuerzer als eine halbe Sekunde")
        d._timer_verankern()               # ein spaeteres Ende: nichts mehr
        self.assertEqual(len([t for t in self.toene if t[0] == "ton"]), 1)

    def test_zwei_timer_ein_signal_ein_ton_beide_verankert(self):
        self._geplant()
        d = _host()
        d._alarm_bearbeiten("Timer Nudeln acht Minuten")
        d._alarm_bearbeiten("Timer Eier fünf Minuten")
        d._timer_verankern()
        self.assertFalse([e for e in Z.lade_erinnerungen()
                          if e.get("ankern")])
        self.assertEqual(len([t for t in self.toene if t[0] == "ton"]), 1)

    def test_ohne_signal_nach_25_sekunden_bleibt_der_vorlaeufige_wert(self):
        geplant = self._geplant()
        d = _host()
        d._alarm_bearbeiten("Timer eine Minute")
        vorher = Z.lade_erinnerungen()[0]["faellig"]
        geplant[0][1]()                    # nach 25 Sekunden
        e = Z.lade_erinnerungen()[0]
        self.assertNotIn("ankern", e)
        self.assertEqual(e["faellig"], vorher)
        self.assertIn("Timer nicht neu verankert", self.hlogs)
        d._timer_verankern()               # ein spaetes Signal: kein Ton
        self.assertEqual([t for t in self.toene if t[0] == "ton"], [])

    def test_kein_startton_wenn_toene_abgeschaltet(self):
        self._geplant()
        import assi_einstellungen as E
        E.quittungston_an = lambda: False
        d = _host()
        d._alarm_bearbeiten("Timer eine Minute")
        d._timer_verankern()
        self.assertEqual([t for t in self.toene if t[0] == "ton"], [])
        self.assertNotIn("ankern", Z.lade_erinnerungen()[0],
                         "verankert wird trotzdem")

    def test_das_ende_der_ansage_verankert_wirklich(self):
        import inspect
        quelle = inspect.getsource(assi.Lisa._nach_dem_sprechen)
        self.assertIn("_timer_verankern()", quelle)
        self.assertLess(quelle.index("_timer_verankern()"),
                        quelle.index("echo-zeitfenster"))

    def test_klingeln_ton_ansage_und_knopf(self):
        d = _host()
        d._alarm_klingelt("Wecker.")
        toene = [t for t in self.toene if t[0] == "ton"]
        self.assertEqual(len(toene), 3)
        self.assertEqual(d.gesagt, ["Wecker."])
        self.assertEqual(d._anrufknopf.alarme, ["Wecker."])

    def test_beenden_per_sprache(self):
        d = _host(klingelt=True)
        self.assertTrue(d._alarm_bearbeiten("Stopp"))
        self.assertEqual(d.alarme.gestoppt, 1)
        self.assertEqual(d.gesagt, ["Alarm beendet."])
        # Ohne klingelnden Alarm bleibt "Stopp" bei den uebrigen Wegen.
        d2 = _host(klingelt=False)
        self.assertFalse(d2._alarm_bearbeiten("Stopp"))
        self.assertEqual(d2.alarme.gestoppt, 0)

    def test_beenden_per_escape(self):
        d = _host(klingelt=True)
        d._abbrechen()
        self.assertEqual(d.alarme.gestoppt, 1)

    def test_beenden_per_knopf(self):
        d = _host(klingelt=True)
        d._knopf_geklickt("stopp")
        self.assertEqual(d.alarme.gestoppt, 1)

    def test_gestoppt_blendet_den_knopf_aus_und_stoppt_die_ansage(self):
        d = _host()
        d._alarm_gestoppt()
        self.assertEqual(d._anrufknopf.alarme, [""])
        self.assertIn("stoppen", d.toene)

    def test_nach_fuenf_minuten_wird_es_gesagt(self):
        d = _host()
        d._alarm_unbestaetigt()
        self.assertEqual(d.gesagt, ["Alarm beendet, nicht bestätigt."])
        self.assertEqual(d._anrufknopf.alarme, [""])

    def test_nachgemeldetes_wird_gesagt(self):
        d = _host()
        d._alarm_nachgemeldet("Du hattest einen Alarm um 14 Uhr.")
        self.assertEqual(d.gesagt, ["Du hattest einen Alarm um 14 Uhr."])

    def test_stille_nach_weckwort_sagt_nichts_nur_ton(self):
        d = _host()
        d._nichts_gehoert()
        d._nichts_gehoert()
        self.assertEqual(d.gesagt, [], "kein gesprochener Satz")
        toene = [t for t in self.toene if t[0] == "ton"]
        self.assertEqual(len(toene), 2, "der leise Ton")
        self.assertEqual(d._stille_nach_weckwort, 2)
        zeilen = [z for z in self.hlogs if "Stille nach Weckwort" in z]
        self.assertEqual(zeilen, ["Stille nach Weckwort, nichts gesagt (1)",
                                  "Stille nach Weckwort, nichts gesagt (2)"])

    def test_stille_ohne_ton_wenn_abgeschaltet(self):
        d = _host()
        d._nachfrage_ton_an = lambda: False
        d._nichts_gehoert()
        self.assertEqual(d.gesagt, [])
        self.assertEqual([t for t in self.toene if t[0] == "ton"], [])

    def test_offene_ja_nein_frage_darf_nachfragen(self):
        d = _host()
        d._ja_nein = lambda ja: ""
        d._ja_nein_nachgehakt = False
        d._ja_nein_auswerten = types.MethodType(
            assi.Lisa._ja_nein_auswerten, d)
        d._ja_nein_beantworten = lambda ja: None
        d._nichts_gehoert()
        self.assertEqual(d.gesagt, ["Bitte sag ja oder nein."])

    def test_der_zufallssatz_ist_weg(self):
        import inspect
        quelle = inspect.getsource(assi.Lisa._nichts_gehoert)
        self.assertNotIn("SAETZE.zufall(SAETZE.NICHT_VERSTANDEN", quelle)


if __name__ == "__main__":
    unittest.main()
