"""Tests: bei einem Anrufwunsch genau EINE Antwort, nie eine Luege.

Ohne echte Anrufe, ohne Netz, ohne Whisper. Telefon, Stimme und
Dialog sind Attrappen; Namen und Nummern sind erfunden.
"""

import types
import unittest

import assi
import assi_anruf as A

from test_unterbrechen import _dummy

BUCH = [{"name": "Handy", "nummern": [{"nummer": "0000001"}]}]


class _Telefon:
    def __init__(self):
        self.gewaehlt = []
        self.im_gespraech = False
        self.es_klingelt = False

    def waehlen(self, nummer, name=""):
        self.gewaehlt.append((nummer, name))
        return True


def _lisa(bereit=True, nachfragen=True):
    d = _dummy()
    d.telefon = _Telefon()
    d.telefonfeld = types.SimpleNamespace(
        lage="", waehlt=lambda *a: None)
    d.gesagt = []
    d.stimme.sprich = lambda t: d.gesagt.append(t)
    d.zustand = lambda *a, **k: None
    d._hatte_gespraech = False
    d._ja_nein = None
    d._anrufdialog = A.AnrufDialog(
        bereit=lambda: bereit, nachfragen=lambda: nachfragen,
        eintraege=lambda: BUCH, rollen=lambda: {},
        bezeichnungen_datei="/nonexistent/x.json")
    d._telefon_an = lambda: True
    d._telefon_bereit = lambda: bereit
    d._telefon_laeuft = False
    d._lauschen_stoppen = lambda: None
    d._lauschen_starten = lambda: None
    d._anruf_fenster_zeigen = lambda: None
    d._anrufknopf = types.SimpleNamespace(
        setze_lage=lambda *a: None, verfuegbar=True)
    d._telefon_startbar = lambda: True
    d._anruf_wartet = None
    d._telefon_aus_sagen = lambda: None
    d._gewaehlte_nummer = ""
    d._notruf_laeuft = False
    d._notruf_erkannt = lambda k: None
    d._im_nachlauf = False
    d.lbl_antwort = types.SimpleNamespace(setText=lambda t: None)
    d._zwischenruf_stoppen = lambda: None
    d._denker = None
    d._verlauf = []
    d._verlauf_vom_fuehrer = True
    d._wetter_wartet = None
    d._alarm_bearbeiten = lambda text: False     # kein Zeitbefehl
    for name in ("_bearbeiten", "_anruf_dialog", "_anruf_antwort",
                 "_anruf_dialog_starten", "_anruf_nummer_dialog",
                 "_anzeige_wunsch", "_verstanden_satz", "_begleitet",
                 "_geantwortet", "_klingt_wie_frage"):
        setattr(d, name, types.MethodType(getattr(assi.Lisa, name), d))
    d._FRAGEWOERTER = assi.Lisa._FRAGEWOERTER
    d._fuehrer_starten = lambda text: d.gesagt.append("FUEHRER")
    return d


class EineAntwortTest(unittest.TestCase):
    def test_keine_quittung_fuer_anrufwunsch(self):
        d = _lisa()
        for fuehrer in (True, False):
            self.assertIsNone(
                d._verstanden_satz("Ruf mein Handy an", False, fuehrer))

    def test_nicht_bereit_genau_eine_antwort(self):
        d = _lisa(bereit=False)
        d._bearbeiten("Ruf mein Handy an")
        self.assertEqual(d.gesagt, ["Das Telefon ist gerade nicht erreichbar."])
        self.assertEqual(d.telefon.gewaehlt, [])

    def test_bereit_fragt_und_waehlt_erst_nach_ja(self):
        d = _lisa()
        d._bearbeiten("Ruf mein Handy an")
        self.assertEqual(d.gesagt, ["Handy anrufen?"])
        self.assertEqual(d.telefon.gewaehlt, [])
        d._bearbeiten("Nein")
        self.assertEqual(d.telefon.gewaehlt, [])
        self.assertNotIn("Ich rufe an.", d.gesagt)

        d = _lisa()
        d._bearbeiten("Ruf mein Handy an")
        d._bearbeiten("Ja")
        self.assertEqual(len(d.telefon.gewaehlt), 1)
        self.assertEqual(d.gesagt[-1], "Ich rufe an.")

    def test_sprachmodell_sagt_nichts_bei_uebernommenem_wunsch(self):
        d = _lisa(bereit=False)
        d._anzeige_wunsch(("anruf_wunsch", "mein Handy"))
        self.assertEqual(d.gesagt, ["Das Telefon ist gerade nicht erreichbar."])
        d._begleitet("Okay, ich rufe mein Handy an.")
        d._geantwortet("Ruf mein Handy an",
                       "Okay, ich rufe mein Handy an.")
        self.assertEqual(d.gesagt, ["Das Telefon ist gerade nicht erreichbar."])

    def test_behauptung_wird_nie_gesprochen(self):
        d = _lisa()
        d._begleitet("Okay, ich rufe mein Handy an.")
        self.assertEqual(d.gesagt, [])
        d._geantwortet("irgendwas", "Gut, ich rufe Erika an.")
        self.assertEqual(d.gesagt, ["Dazu habe ich nichts gewählt. Sag zum Beispiel: Ruf mein Handy an."])
        d = _lisa()
        d._begleitet("Einen Moment, ich rufe die Nachrichten ab.")
        self.assertEqual(len(d.gesagt), 1)

    def test_antippen_und_rueckruf_nie_direkt(self):
        d = _lisa(bereit=False)
        d._anruf_nummer_dialog("Handy", "0000001")
        self.assertEqual(d.gesagt, ["Das Telefon ist gerade nicht erreichbar."])
        self.assertEqual(d.telefon.gewaehlt, [])
        d = _lisa()
        d._anruf_nummer_dialog("Handy", "0000001")
        self.assertEqual(d.gesagt, ["Handy anrufen?"])
        self.assertEqual(d.telefon.gewaehlt, [])

    def test_rueckruf_werkzeug_geht_ueber_den_dialog(self):
        d = _lisa(bereit=False)
        d._anzeige_wunsch(("anruf_nummer", "0000001", "Handy"))
        self.assertEqual(d.gesagt, ["Das Telefon ist gerade nicht erreichbar."])
        self.assertEqual(d.telefon.gewaehlt, [])

    def test_wunschformen(self):
        for satz in ("Ruf mein Handy an", "ruf bitte mein Handy an",
                     "Ich möchte, dass du mein Handy anrufst",
                     "Kannst du mein Handy anrufen",
                     "mein Handy anrufen"):
            self.assertEqual(A.ziel_aus_satz(satz), "mein handy", satz)
            self.assertTrue(A.ist_anrufwunsch(satz), satz)
        self.assertFalse(A.ist_anrufwunsch("Wer hat angerufen"))


if __name__ == "__main__":
    unittest.main()
