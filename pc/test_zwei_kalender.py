"""Tests Block 405: Familienkalender und Webseitenkalender.

Ohne Netz, ohne echten Google-Zugriff: Der Dienst ist eine Attrappe mit
erfundenen Kalendern, Terminen und Kennungen.
"""

import datetime
import logging
import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QCoreApplication  # noqa: E402

import assi_alarme as A  # noqa: E402
import assi_einstellungen as E  # noqa: E402
import assi_kalender as K  # noqa: E402
import assi_werkzeug_kalender as WK  # noqa: E402
import assi_zeit as Z  # noqa: E402

JETZT = datetime.datetime(2026, 10, 17, 10, 0, 0)
MESZ = datetime.timezone(datetime.timedelta(hours=2))
UTC = datetime.timezone.utc

WEB_ID = "web-erfunden-id"
ZWEITER_ID = "zweiter-erfunden-id"
GEHEIMER_TITEL = "Geheimer Titel Xyz"


def kal(kennung, rolle, primaer=False, name="Max Muster"):
    eintrag = {"id": kennung, "accessRole": rolle, "summary": name}
    if primaer:
        eintrag["primary"] = True
    return eintrag


STANDARD_LISTE = [
    kal("familie-erfunden", "owner", primaer=True),
    kal(WEB_ID, "writer"),
    kal("de.german#holiday@group.v.calendar.google.com", "reader",
        name="Feiertage"),
    kal("addressbook#contacts@group.v.calendar.google.com", "reader",
        name="Geburtstage"),
]


def ereignis(kennung, titel, jahr_tag, stunde, minute=0, zone=MESZ,
             uid="", ganztag=False):
    beginn = datetime.datetime(2026, 10, jahr_tag, stunde, minute,
                               tzinfo=zone)
    eintrag = {"id": kennung, "summary": titel, "iCalUID": uid or kennung}
    if ganztag:
        eintrag["start"] = {"date": "2026-10-%02d" % jahr_tag}
        eintrag["end"] = {"date": "2026-10-%02d" % (jahr_tag + 1)}
    else:
        eintrag["start"] = {"dateTime": beginn.isoformat()}
        eintrag["end"] = {"dateTime": (beginn + datetime.timedelta(
            hours=1)).isoformat()}
    return eintrag


class Anfrage:
    def __init__(self, f):
        self._f = f

    def execute(self):
        return self._f()


class AttrappenDienst:
    """Ein Google-Dienst mit zwei Kalendern."""

    def __init__(self, liste=None, ereignisse=None, ausfall=()):
        self.liste = STANDARD_LISTE if liste is None else liste
        self.ereignisse = ereignisse if ereignisse is not None else {
            "primary": [], WEB_ID: []}
        self.ausfall = set(ausfall)
        self.aufrufe = []         # (aktion, kalender)
        self.eingefuegt = []      # (kalender, summary)

    def calendarList(self):
        dienst = self
        return types_ns(list=lambda: Anfrage(
            lambda: {"items": dienst.liste}))

    def events(self):
        d = self

        def liste(calendarId, **_):
            d.aufrufe.append(("list", calendarId))

            def lauf():
                if calendarId in d.ausfall:
                    raise RuntimeError("erfundener Netzfehler")
                return {"items": d.ereignisse.get(calendarId, [])}
            return Anfrage(lauf)

        def einfuegen(calendarId, body):
            d.aufrufe.append(("insert", calendarId))
            d.eingefuegt.append((calendarId, body["summary"]))
            return Anfrage(lambda: {})

        def holen(calendarId, eventId):
            d.aufrufe.append(("get", calendarId))
            return Anfrage(lambda: {
                "summary": "Alt", "start": {"dateTime": "2026-10-18T15:00:00"
                                            "+02:00"},
                "end": {"dateTime": "2026-10-18T16:00:00+02:00"}})

        def aendern(calendarId, eventId, body):
            d.aufrufe.append(("update", calendarId))
            return Anfrage(lambda: {})

        def loeschen(calendarId, eventId):
            d.aufrufe.append(("delete", calendarId))
            return Anfrage(lambda: {})

        return types_ns(list=liste, insert=einfuegen, get=holen,
                        update=aendern, delete=loeschen)


def types_ns(**kw):
    import types
    return types.SimpleNamespace(**kw)


class Sammler(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.zeilen = []

    def emit(self, satz):
        self.zeilen.append(satz.getMessage())


class Basis(unittest.TestCase):
    def setUp(self):
        QCoreApplication.instance() or QCoreApplication([])
        self.ordner = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self._alt = (K._dienst, K._DIENST, K.freigegeben,
                     K.ical_adresse, E.lade_einstellungen,
                     E.speichere_einstellungen, Z.ERINNERUNGEN_DATEI,
                     Z._ALTE_DATEI, A.log)
        self.einstellungen = {}
        E.lade_einstellungen = lambda: dict(self.einstellungen)
        E.speichere_einstellungen = self._speichern
        K.freigegeben = lambda: True
        K.ical_adresse = lambda: ""
        K._DIENST = None
        Z.ERINNERUNGEN_DATEI = os.path.join(self.ordner, "alarme.json")
        Z._ALTE_DATEI = os.path.join(self.ordner, "alt.json")
        self.logs = []
        A.log = lambda t, art="info": self.logs.append(t)
        self.sammler = Sammler()
        logging.getLogger().addHandler(self.sammler)
        logging.getLogger().setLevel(logging.DEBUG)
        K.kalender_vergessen()
        K.hinweise_holen()
        K._GEMELDET.clear()
        self.addCleanup(self._zurueck)

    def _speichern(self, daten):
        self.einstellungen = dict(daten)

    def _zurueck(self):
        (K._dienst, K._DIENST, K.freigegeben, K.ical_adresse,
         E.lade_einstellungen, E.speichere_einstellungen,
         Z.ERINNERUNGEN_DATEI, Z._ALTE_DATEI, A.log) = self._alt
        logging.getLogger().removeHandler(self.sammler)
        K.kalender_vergessen()
        K.hinweise_holen()
        K._GEMELDET.clear()

    def dienst(self, **kw):
        d = AttrappenDienst(**kw)
        K._dienst = lambda anmelden_erlaubt=False: (d, "")
        return d

    def alles_im_log(self):
        return " ".join(self.sammler.zeilen + self.logs)


class ErkennungTest(Basis):
    def test_genau_ein_schreibbarer_kalender_wird_automatisch_genommen(self):
        d = self.dienst()
        z = K.kalender_zustand(d)
        self.assertEqual(z["zustand"], "gefunden")
        self.assertEqual(z["id"], WEB_ID)
        self.assertEqual(self.einstellungen["kalender"]["webseite"], WEB_ID)

    def test_keiner_gefunden_familie_wie_bisher(self):
        d = self.dienst(liste=[STANDARD_LISTE[0], STANDARD_LISTE[2],
                               STANDARD_LISTE[3]])
        self.assertEqual(K.kalender_zustand(d)["zustand"], "nicht")
        self.assertNotIn("kalender", self.einstellungen)
        d.ereignisse = {"primary": [ereignis("a", "Zahnarzt", 18, 9)]}
        liste, fehler = K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(fehler, "")
        self.assertEqual([t["kalender"] for t in liste], [K.FAMILIE])

    def test_mehrere_nichts_geraten_rueckfrage_einmal(self):
        d = self.dienst(liste=STANDARD_LISTE + [kal(ZWEITER_ID, "owner")])
        z = K.kalender_zustand(d)
        self.assertEqual(z["zustand"], "mehrere")
        self.assertEqual(len(z["kandidaten"]), 2)
        self.assertNotIn("kalender", self.einstellungen)
        K.termine(datetime.date(2026, 10, 17), 7)
        K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(K.hinweise_holen(), [K.RUECKFRAGE_SATZ])

    def test_auswahl_wird_gemerkt_und_gilt(self):
        d = self.dienst(liste=STANDARD_LISTE + [kal(ZWEITER_ID, "owner")])
        K.kalender_zustand(d)
        K.webseite_auswaehlen(ZWEITER_ID)
        z = K.kalender_zustand(d)
        self.assertEqual((z["zustand"], z["id"]), ("gefunden", ZWEITER_ID))

    def test_nur_lesender_kalender_zaehlt_nicht(self):
        d = self.dienst(liste=[STANDARD_LISTE[0],
                               kal("lesen", "reader")])
        self.assertEqual(K.kalender_zustand(d)["zustand"], "nicht")

    def test_rechte_fehlen_sagt_neu_anmelden(self):
        class Kaputt:
            def calendarList(self):
                def f():
                    raise RuntimeError("Request had insufficient scope")
                return types_ns(list=lambda: Anfrage(f))
        z = K.kalender_zustand(Kaputt())
        self.assertEqual(z["zustand"], "scope")
        self.assertEqual(K.NEU_ANMELDEN_SATZ,
                         "Für den zweiten Kalender bitte neu anmelden.")

    def test_scope_der_freigabe_reicht(self):
        self.assertEqual(K.RECHTE, ["https://www.googleapis.com/auth/"
                                    "calendar"])


class LesenTest(Basis):
    def test_mischen_nach_beginn_mit_zeitzonen(self):
        d = self.dienst(ereignisse={
            "primary": [ereignis("f1", "Zahnarzt", 18, 16),
                        ereignis("f2", "Werkstatt", 19, 8)],
            WEB_ID: [ereignis("w1", "Stammtisch", 18, 13, zone=UTC),
                     ereignis("w2", "Planung", 19, 7, zone=UTC)]})
        liste, fehler = K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(fehler, "")
        # 13:00 UTC = 15:00 MESZ, 7:00 UTC = 9:00 MESZ
        self.assertEqual([t["titel"] for t in liste],
                         ["Stammtisch", "Zahnarzt", "Werkstatt",
                          "Planung"])
        self.assertEqual([t["kalender"] for t in liste],
                         [K.WEBSEITE, K.FAMILIE, K.FAMILIE, K.WEBSEITE])
        self.assertTrue(liste[0]["kennung"].startswith("w:"))
        self.assertFalse(liste[1]["kennung"].startswith("w:"))
        self.assertIn(("list", WEB_ID), d.aufrufe)

    def test_wiederkehrender_termin_einzeln_aufgeloest(self):
        self.dienst(ereignisse={"primary": [], WEB_ID: [
            ereignis("serie_20261018T130000Z", "Stammtisch", 18, 15,
                     uid="serie"),
            ereignis("serie_20261021T130000Z", "Stammtisch", 21, 15,
                     uid="serie")]})
        liste, _ = K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(len(liste), 2, "beide Vorkommen bleiben")
        self.assertEqual(len({t["kennung"] for t in liste}), 2)

    def test_derselbe_termin_in_beiden_nur_einmal(self):
        self.dienst(ereignisse={
            "primary": [ereignis("f", "Treffen", 18, 15, uid="gleich")],
            WEB_ID: [ereignis("w", "Treffen", 18, 15, uid="gleich")]})
        liste, _ = K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(len(liste), 1)

    def test_gleicher_titel_verschiedene_termine_bleiben_beide(self):
        self.dienst(ereignisse={
            "primary": [ereignis("f", "Treffen", 18, 15, uid="u1")],
            WEB_ID: [ereignis("w", "Treffen", 18, 15, uid="u2")]})
        liste, _ = K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(len(liste), 2)

    def test_ein_kalender_faellt_aus_der_andere_wird_gesagt(self):
        self.dienst(
            ereignisse={"primary": [ereignis("f", "Zahnarzt", 18, 9)],
                        WEB_ID: []},
            ausfall=(WEB_ID,))
        liste, fehler = K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(fehler, "")
        self.assertEqual([t["titel"] for t in liste], ["Zahnarzt"])
        self.assertEqual(K.hinweise_holen(),
                         ["Der Webseitenkalender ist gerade nicht "
                          "erreichbar."])
        K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(K.hinweise_holen(), [], "nur einmal")

    def test_beide_fallen_aus_ein_fehlersatz(self):
        self.dienst(ausfall=("primary", WEB_ID))
        liste, fehler = K.termine(datetime.date(2026, 10, 17), 7)
        self.assertEqual(liste, [])
        self.assertTrue(fehler)

    def test_abgelaufen_gilt_fuer_beide(self):
        class Abgelaufen(AttrappenDienst):
            def events(self):
                def f(**_):
                    def lauf():
                        raise RuntimeError("invalid_grant")
                    return Anfrage(lauf)
                return types_ns(list=f)
        d = Abgelaufen()
        K._dienst = lambda anmelden_erlaubt=False: (d, "")
        self.assertEqual(K.termine(datetime.date(2026, 10, 17), 7),
                         ([], K.ABGELAUFEN_SATZ))


class EintragenTest(Basis):
    def eintragen(self, titel, **kw):
        d = self.dienst()
        beginn = datetime.datetime(2026, 10, 20, 19, 0)
        ok, meldung = K.eintragen(titel, beginn, 60, "", False, **kw)
        return d, ok, meldung

    def test_stammtisch_im_titel_kommt_in_den_webseitenkalender(self):
        d, ok, meldung = self.eintragen("KI-Stammtisch Cologne")
        self.assertTrue(ok)
        self.assertEqual(d.eingefuegt[0][0], WEB_ID)
        self.assertTrue(meldung.endswith("Eingetragen im "
                                         "Webseitenkalender."))

    def test_grossschreibung_egal(self):
        d, _, _ = self.eintragen("STAMMTISCH heute")
        self.assertEqual(d.eingefuegt[0][0], WEB_ID)

    def test_sonst_familienkalender(self):
        d, ok, meldung = self.eintragen("Zahnarzt")
        self.assertEqual(d.eingefuegt[0][0], "primary")
        self.assertTrue(meldung.endswith("Eingetragen im "
                                         "Familienkalender."))

    def test_im_webseitenkalender_gehoert_nicht_in_den_titel(self):
        d, _, meldung = self.eintragen("Planung im Webseitenkalender")
        self.assertEqual(d.eingefuegt[0], (WEB_ID, "Planung"))
        d2, _, _ = self.eintragen("Planung in den Webseitenkalender")
        self.assertEqual(d2.eingefuegt[0], (WEB_ID, "Planung"))

    def test_ausdruecklich_familie_gilt_auch_bei_stammtisch(self):
        d, _, _ = self.eintragen("Stammtisch", kalender=K.FAMILIE)
        self.assertEqual(d.eingefuegt[0][0], "primary")

    def test_ohne_webseitenkalender_gilt_familie_und_wird_gesagt(self):
        d = self.dienst(liste=[STANDARD_LISTE[0]])
        ok, meldung = K.eintragen(
            "Stammtisch", datetime.datetime(2026, 10, 20, 19), 60, "",
            False)
        self.assertEqual(d.eingefuegt[0][0], "primary")
        self.assertIn("Eingetragen im Familienkalender.", meldung)
        self.assertIn("Einen Webseitenkalender habe ich nicht gefunden.",
                      meldung)

    def test_bei_mehreren_unentschieden_familie_und_rueckfrage(self):
        d = self.dienst(liste=STANDARD_LISTE + [kal(ZWEITER_ID, "owner")])
        ok, meldung = K.eintragen(
            "Stammtisch", datetime.datetime(2026, 10, 20, 19), 60, "",
            False)
        self.assertEqual(d.eingefuegt[0][0], "primary")
        self.assertIn(K.RUECKFRAGE_SATZ, meldung)

    def test_werkzeug_reicht_den_wunsch_durch(self):
        d = self.dienst()
        WK._eintragen({"titel": "Planung", "in_tagen": 3, "stunde": 19,
                       "kalender": "webseite"})
        self.assertEqual(d.eingefuegt[0], (WEB_ID, "Planung"))


class AendernLoeschenTest(Basis):
    def test_loeschen_trifft_den_richtigen_kalender(self):
        d = self.dienst()
        K.loeschen("w:ereignis1")
        K.loeschen("ereignis2")
        self.assertEqual([a for a in d.aufrufe if a[0] == "delete"],
                         [("delete", WEB_ID), ("delete", "primary")])

    def test_aendern_trifft_den_richtigen_kalender(self):
        d = self.dienst()
        ok, _ = K.aendern("w:ereignis1", titel="Neu")
        self.assertTrue(ok)
        K.aendern("ereignis2", titel="Neu")
        kalender = [a[1] for a in d.aufrufe if a[0] in ("get", "update")]
        self.assertEqual(kalender, [WEB_ID, WEB_ID, "primary", "primary"])

    def test_ohne_webseitenkalender_sagt_loeschen_einen_satz(self):
        self.dienst(liste=[STANDARD_LISTE[0]])
        ok, meldung = K.loeschen("w:x")
        self.assertFalse(ok)
        self.assertEqual(meldung, "Der Webseitenkalender ist gerade nicht "
                                  "erreichbar.")


class AlarmeTest(Basis):
    def test_alarme_fuer_termine_beider_kalender(self):
        self.dienst(ereignisse={
            "primary": [ereignis("f", "Zahnarzt", 18, 9, uid="u1")],
            WEB_ID: [ereignis("w", "Stammtisch", 18, 15, uid="u2")]})
        satz = A.termin_alarme({"tag": None}, jetzt=JETZT)
        self.assertIn("zwei Termine", satz)
        self.assertEqual(len(Z.lade_erinnerungen()), 4)

    def test_gleicher_beginn_und_titel_in_beiden_wird_nicht_verwechselt(self):
        self.dienst(ereignisse={
            "primary": [ereignis("f", "Treffen", 18, 15, uid="u1")],
            WEB_ID: [ereignis("w", "Treffen", 18, 15, uid="u2")]})
        A.termin_alarme({}, jetzt=JETZT)
        marken = {e["termin"] for e in Z.lade_erinnerungen()}
        self.assertEqual(len(marken), 2, "zwei Termine, zwei Kennungen")
        A.termin_alarme({}, jetzt=JETZT)       # erneut: ersetzt, nicht mehr
        self.assertEqual(len(Z.lade_erinnerungen()), 4)

    def test_ein_kalender_aus_wird_dazugesagt(self):
        self.dienst(ereignisse={
            "primary": [ereignis("f", "Zahnarzt", 18, 9)], WEB_ID: []},
            ausfall=(WEB_ID,))
        satz = A.termin_alarme({}, jetzt=JETZT)
        self.assertIn("Alarme gestellt", satz)
        self.assertTrue(satz.endswith("Der Webseitenkalender ist gerade "
                                      "nicht erreichbar."))

    def test_fehlerweg_bleibt_ein_satz(self):
        self.dienst(ausfall=("primary", WEB_ID))
        satz = A.termin_alarme({}, jetzt=JETZT)
        self.assertEqual(satz, "Der Kalender ist gerade nicht erreichbar.")


class LogTest(Basis):
    def test_keine_ids_titel_oder_adressen_im_log(self):
        d = self.dienst(
            liste=STANDARD_LISTE + [kal(ZWEITER_ID, "owner")],
            ereignisse={"primary": [ereignis("f", GEHEIMER_TITEL, 18, 9)],
                        WEB_ID: []},
            ausfall=(WEB_ID,))
        K.termine(datetime.date(2026, 10, 17), 7)
        K.webseite_auswaehlen(ZWEITER_ID)
        K.eintragen(GEHEIMER_TITEL + " Stammtisch",
                    datetime.datetime(2026, 10, 20, 19), 60, "", False)
        A.termin_alarme({}, jetzt=JETZT)
        alles = self.alles_im_log()
        for geheim in (WEB_ID, ZWEITER_ID, "familie-erfunden",
                       GEHEIMER_TITEL, "erfundener Netzfehler"):
            self.assertNotIn(geheim, alles)


if __name__ == "__main__":
    unittest.main()
