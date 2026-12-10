"""Tests: die Rufkette des Notrufs.

Ohne Netz, ohne SIP, ohne echten Anruf. Telefon, Stimme und Zeit sind
Attrappen; Namen, Nummern und Adressen sind erfunden.
"""

import json
import os
import tempfile
import types
import unittest
from unittest import mock

import assi_notruf as NOTRUF
import assi_notrufkette as K
import assi_sip as SIP


def _schreibe(pfad, inhalt):
    with open(pfad, "wb") as datei:
        datei.write(inhalt)


class _Handle:
    def __init__(self, uhr, faellig, funktion):
        self.uhr, self.faellig, self.funktion = uhr, faellig, funktion
        self.aktiv = True

    def stop(self):
        self.aktiv = False


class _Uhr:
    """Eine Uhr, die man von Hand vorstellt."""

    def __init__(self):
        self.jetzt = 0
        self.handles = []

    def plane(self, ms, funktion):
        h = _Handle(self, self.jetzt + ms, funktion)
        self.handles.append(h)
        return h

    def vor(self, ms):
        ziel = self.jetzt + ms
        while True:
            faellig = sorted((h for h in self.handles
                              if h.aktiv and h.faellig <= ziel),
                             key=lambda h: h.faellig)
            if not faellig:
                break
            h = faellig[0]
            h.aktiv = False
            self.jetzt = max(self.jetzt, h.faellig)
            h.funktion()
        self.jetzt = ziel


class _Aussen:
    def __init__(self, uhr, wahl_klappt=True):
        self.uhr = uhr
        self.ereignisse = []
        self.wahl_klappt = wahl_klappt
        self.ende = []

    def schritt_beginnt(self, i, schritt):
        self.ereignisse.append(("beginnt", i, schritt["art"]))

    def waehlen(self, schritt, i):
        self.ereignisse.append(("waehlt", schritt["nummer"]))
        return self.wahl_klappt

    def auflegen(self):
        self.ereignisse.append(("auflegen",))
        return True

    def plane(self, ms, funktion):
        return self.uhr.plane(ms, funktion)

    def kontakt_hilft(self, schritt):
        self.ereignisse.append(("hilft", schritt["nummer"]))

    def kette_ende(self, ergebnis):
        self.ende.append(ergebnis)

    def gewaehlt(self):
        return [e[1] for e in self.ereignisse if e[0] == "waehlt"]


KONFIG = {
    "kontakte": [
        {"name": "Anna", "nummer": "0001", "klingelzeit": 30},
        {"name": "Bernd", "nummer": "0002", "klingelzeit": 20},
    ],
    "testmodus": False, "testnummer": "", "hinweise": "",
}


def _kette(konfig=KONFIG, dienst="112", **kw):
    uhr = _Uhr()
    aussen = _Aussen(uhr, **kw)
    schritte = K.schritte_planen(dienst, "den Rettungsdienst", konfig)
    return K.Kette(schritte, aussen), aussen, uhr


class Reihenfolge(unittest.TestCase):

    def test_reihenfolge_a_b_dann_112(self):
        kette, aussen, uhr = _kette()
        kette.start()
        self.assertEqual(aussen.gewaehlt(), ["0001"])
        kette.verbunden()
        kette.beendet()          # legt ohne Taste 1 auf
        uhr.vor(1000)
        self.assertEqual(aussen.gewaehlt(), ["0001", "0002"])
        kette.beendet()          # besetzt
        uhr.vor(1000)
        self.assertEqual(aussen.gewaehlt(), ["0001", "0002", "112"])

    def test_ohne_kontakte_direkt_112(self):
        konfig = dict(KONFIG, kontakte=[])
        kette, aussen, uhr = _kette(konfig)
        kette.start()
        self.assertEqual(aussen.gewaehlt(), ["112"])

    def test_polizei_zum_schluss_110(self):
        kette, aussen, uhr = _kette(dienst="110")
        kette.start()
        kette.beendet(); uhr.vor(1000)
        kette.beendet(); uhr.vor(1000)
        self.assertEqual(aussen.gewaehlt()[-1], "110")

    def test_keine_antwort_nach_klingelzeit_naechster(self):
        kette, aussen, uhr = _kette()
        kette.start()
        uhr.vor(29000)
        self.assertNotIn(("auflegen",), aussen.ereignisse)
        uhr.vor(2000)
        self.assertIn(("auflegen",), aussen.ereignisse)
        kette.beendet()
        uhr.vor(1000)
        self.assertEqual(aussen.gewaehlt(), ["0001", "0002"])

    def test_besetzt_sofort_weiter(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.beendet()
        uhr.vor(1000)
        self.assertEqual(aussen.gewaehlt(), ["0001", "0002"])

    def test_wahl_scheitert_naechster_schritt(self):
        kette, aussen, uhr = _kette(wahl_klappt=False)
        kette.start()
        uhr.vor(5000)
        self.assertEqual(aussen.gewaehlt(), ["0001", "0002", "112"])
        self.assertEqual(aussen.ende, ["erschoepft"])

    def test_112_unerreichbar_erschoepft(self):
        kette, aussen, uhr = _kette(dict(KONFIG, kontakte=[]))
        kette.start()
        kette.beendet()
        uhr.vor(1000)
        self.assertEqual(aussen.ende, ["erschoepft"])


class Taste(unittest.TestCase):

    def test_taste_1_stoppt_die_kette(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.verbunden()
        kette.taste("1")
        self.assertEqual(aussen.ende, ["kontakt"])
        self.assertEqual(aussen.ereignisse[-1], ("hilft", "0001"))
        uhr.vor(60000)
        self.assertEqual(aussen.gewaehlt(), ["0001"])
        self.assertNotIn(("auflegen",), aussen.ereignisse)

    def test_andere_taste_stoppt_nicht(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.verbunden()
        for z in "23456789*#0":
            kette.taste(z)
        self.assertEqual(aussen.ende, [])

    def test_taste_vor_dem_abheben_zaehlt_nicht(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.taste("1")
        self.assertEqual(aussen.ende, [])
        kette.verbunden()
        uhr.vor(21000)
        self.assertIn(("auflegen",), aussen.ereignisse)

    def test_anrufbeantworter_ohne_taste_geht_weiter(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.verbunden()              # Anrufbeantworter hebt ab
        uhr.vor(19000)
        self.assertNotIn(("auflegen",), aussen.ereignisse)
        uhr.vor(2000)                  # 20 Sekunden ohne Taste 1
        self.assertIn(("auflegen",), aussen.ereignisse)
        kette.beendet()
        uhr.vor(1000)
        self.assertEqual(aussen.gewaehlt(), ["0001", "0002"])

    def test_taste_nach_der_frist_zaehlt_nicht(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.verbunden()
        uhr.vor(21000)
        kette.taste("1")
        self.assertEqual(aussen.ende, [])

    def test_leitstelle_keine_taste_gespraech_offen(self):
        kette, aussen, uhr = _kette(dict(KONFIG, kontakte=[]))
        kette.start()
        kette.verbunden()
        self.assertEqual(aussen.ende, ["leitstelle"])
        uhr.vor(60000)
        self.assertNotIn(("auflegen",), aussen.ereignisse)


class Abbruch(unittest.TestCase):

    def test_abbrechen_waehrend_klingeln(self):
        kette, aussen, uhr = _kette()
        kette.start()
        self.assertTrue(kette.aktiv)
        self.assertTrue(kette.abbrechen())
        self.assertEqual(aussen.ende, ["abgebrochen"])
        self.assertIn(("auflegen",), aussen.ereignisse)
        kette.beendet()
        uhr.vor(60000)
        self.assertEqual(aussen.gewaehlt(), ["0001"])

    def test_abbrechen_im_gespraech_mit_kontakt(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.verbunden()
        self.assertTrue(kette.abbrechen())
        kette.beendet()
        uhr.vor(60000)
        self.assertEqual(aussen.gewaehlt(), ["0001"])

    def test_abbrechen_zwischen_den_schritten(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.beendet()
        self.assertTrue(kette.abbrechen())
        uhr.vor(60000)
        self.assertEqual(aussen.gewaehlt(), ["0001"])

    def test_nach_taste_1_nichts_mehr_abzubrechen(self):
        kette, aussen, uhr = _kette()
        kette.start()
        kette.verbunden()
        kette.taste("1")
        self.assertFalse(kette.abbrechen())
        self.assertFalse(kette.aktiv)


class Testmodus(unittest.TestCase):

    TEST = dict(KONFIG, testmodus=True, testnummer="0999")

    def test_alle_schritte_gehen_an_die_testnummer(self):
        kette, aussen, uhr = _kette(self.TEST)
        kette.start()
        kette.beendet(); uhr.vor(1000)
        kette.beendet(); uhr.vor(1000)
        self.assertEqual(aussen.gewaehlt(), ["0999", "0999", "0999"])
        self.assertNotIn("112", aussen.gewaehlt())
        self.assertNotIn("110", aussen.gewaehlt())

    def test_polizei_im_testmodus_auch_umgeleitet(self):
        schritte = K.schritte_planen("110", "die Polizei", self.TEST)
        self.assertEqual({s["nummer"] for s in schritte}, {"0999"})
        self.assertTrue(all(s["test"] for s in schritte))

    def test_testnummer_gueltigkeit(self):
        self.assertTrue(K.testnummer_gueltig("0171 555 0100"))
        self.assertFalse(K.testnummer_gueltig(""))
        self.assertFalse(K.testnummer_gueltig("112"))
        self.assertFalse(K.testnummer_gueltig("110"))
        self.assertFalse(K.testnummer_gueltig("0112"))
        self.assertFalse(K.testnummer_gueltig("+49112"))
        self.assertFalse(K.testnummer_gueltig("12"))

    def test_konfig_wird_bereinigt(self):
        konfig = K.lade_konfig({"notruf": {
            "kontakte": [{"name": " Anna ", "nummer": "0 1 2-3",
                          "klingelzeit": "x"},
                         {"name": "ohne", "nummer": ""},
                         "kaputt"],
            "testmodus": 1, "testnummer": "0999", "hinweise": " "}})
        self.assertEqual(len(konfig["kontakte"]), 1)
        self.assertEqual(konfig["kontakte"][0]["nummer"], "0123")
        self.assertEqual(konfig["kontakte"][0]["klingelzeit"],
                         K.KLINGELZEIT_STANDARD)
        self.assertTrue(konfig["testmodus"])
        self.assertEqual(konfig["hinweise"], "")


class Gurt(unittest.TestCase):
    """Der Sicherheitsgurt: Testmodus an heisst nie 110 oder 112."""

    def _mit(self, notruf):
        ordner = tempfile.mkdtemp()
        with open(os.path.join(ordner, "einstellungen.json"), "w",
                  encoding="utf-8") as datei:
            json.dump({"notruf": notruf}, datei)
        return mock.patch.object(SIP, "ORDNER", ordner)

    def test_testmodus_an_sperrt_110_und_112(self):
        with self._mit({"testmodus": True}):
            for nummer in ("112", "110", "0112", "00110", "+49 112",
                           "0049110", "1 1 2"):
                erlaubt, _ = SIP.waehlen_erlaubt(nummer)
                self.assertFalse(erlaubt, nummer)

    def test_testmodus_an_andere_nummern_gehen(self):
        with self._mit({"testmodus": True}):
            for nummer in ("0171555", "**610", "1120", "2112"):
                self.assertTrue(SIP.waehlen_erlaubt(nummer)[0], nummer)

    def test_testmodus_aus_112_erlaubt(self):
        with self._mit({"testmodus": False}):
            self.assertTrue(SIP.waehlen_erlaubt("112")[0])
            self.assertTrue(SIP.waehlen_erlaubt("110")[0])

    def test_kaputte_datei_gilt_als_testmodus(self):
        ordner = tempfile.mkdtemp()
        with open(os.path.join(ordner, "einstellungen.json"), "w") as f:
            f.write("{kaputt")
        with mock.patch.object(SIP, "ORDNER", ordner):
            self.assertFalse(SIP.waehlen_erlaubt("112")[0])

    def test_telefon_waehlen_wird_vor_dem_senden_gesperrt(self):
        import assi_telefon
        gesendet = []
        with self._mit({"testmodus": True}):
            telefon = assi_telefon.Telefon()
            telefon._senden = lambda a: gesendet.append(a) or True
            self.assertFalse(telefon.waehlen("112", "x"))
            self.assertFalse(telefon.waehlen("110", "x"))
            self.assertEqual(gesendet, [])
            self.assertTrue(telefon.waehlen("0171555", "x"))
            self.assertEqual(len(gesendet), 1)

    def test_gurt_loescht_ansage_der_verweigerten_wahl(self):
        import assi_telefon
        ordner = tempfile.mkdtemp()
        wav = os.path.join(ordner, "notrufansage_x.wav")
        _schreibe(wav, b"x")
        with self._mit({"testmodus": True}):
            telefon = assi_telefon.Telefon()
            telefon._senden = lambda a: True
            telefon.waehlen("112", "x", ansage=wav)
        self.assertFalse(os.path.exists(wav))


class AnsageAmAnruf(unittest.TestCase):

    def _wav(self, name="notrufansage_schritt1.wav"):
        ordner = tempfile.mkdtemp()
        pfad = os.path.join(ordner, name)
        _schreibe(pfad, b"RIFF")
        return pfad

    def test_keine_ansage_vor_confirmed(self):
        a = SIP.AnrufAnsage(self._wav())
        self.assertEqual(a.freigeben(False), "")
        self.assertEqual(a.freigeben(False), "")
        self.assertTrue(a.freigeben(True))

    def test_ansage_hoechstens_einmal(self):
        a = SIP.AnrufAnsage(self._wav())
        self.assertTrue(a.freigeben(True))
        self.assertEqual(a.freigeben(True), "")

    def test_wav_wird_nach_abbruch_geloescht(self):
        pfad = self._wav()
        a = SIP.AnrufAnsage(pfad)
        a.loeschen()             # Anruf endete, bevor jemand abhob
        self.assertFalse(os.path.exists(pfad))
        self.assertEqual(a.freigeben(True), "")

    def test_ohne_datei_nichts(self):
        self.assertEqual(SIP.AnrufAnsage("").freigeben(True), "")
        self.assertEqual(
            SIP.AnrufAnsage("/nicht/da.wav").freigeben(True), "")

    def test_nur_notrufansagen_werden_geloescht(self):
        fremd = self._wav("musik.wav")
        self.assertFalse(SIP.ansage_loeschen(fremd))
        self.assertTrue(os.path.exists(fremd))
        mp3 = self._wav("notrufansage_roh.mp3")
        self.assertFalse(SIP.ansage_loeschen(mp3))

    def test_zwei_anrufe_zwei_ansagen(self):
        a1 = SIP.AnrufAnsage(self._wav())
        a2 = SIP.AnrufAnsage("")
        self.assertTrue(a1.freigeben(True))
        a1.loeschen()
        self.assertEqual(a2.freigeben(True), "")

    def test_dtmf_doppelmeldung_wird_verworfen(self):
        zeit = [0.0]
        s = SIP.DtmfSammler(uhr=lambda: zeit[0])
        self.assertEqual(s.neu("1"), "1")
        zeit[0] = 0.1
        self.assertEqual(s.neu("1"), "")
        zeit[0] = 1.0
        self.assertEqual(s.neu("1"), "1")
        self.assertEqual(s.neu("2"), "2")
        self.assertEqual(s.neu(""), "")


class Wortlaut(unittest.TestCase):

    def setUp(self):
        p = mock.patch.object(
            NOTRUF, "person",
            lambda: ("Max Muster", "Musterweg 1, 50000 Musterstadt"))
        p.start()
        self.addCleanup(p.stop)

    def test_text_nach_vorgabe(self):
        text = NOTRUF.text_bauen("meine Frau ist gestuerzt")
        self.assertIn("Hier spricht die Assistenz von Max Muster, ein "
                      "automatisches Notrufsystem.", text)
        self.assertIn("Adresse: Musterweg 1, 50000 Musterstadt.", text)
        self.assertIn("Anlass: meine Frau ist gestuerzt.", text)
        self.assertIn("Max Muster hört über Lautsprecher mit und "
                      "kann sprechen.", text)

    def test_kein_blindheitshinweis_ohne_feld(self):
        text = NOTRUF.text_bauen("Sturz")
        self.assertNotIn("blind", text.lower())
        self.assertNotIn("Hinweis", text)

    def test_hinweis_nur_wenn_gesetzt(self):
        text = NOTRUF.text_bauen("Sturz", hinweis="Ich bin blind.")
        self.assertIn("Hinweis: Ich bin blind.", text)

    def test_taste_1_nur_beim_kontakt(self):
        self.assertNotIn("Taste 1", NOTRUF.text_bauen("x", art="leitstelle"))
        self.assertIn("Taste 1", NOTRUF.text_bauen("x", art="kontakt"))

    def test_testnotruf_am_anfang(self):
        text = NOTRUF.text_bauen("x", test=True)
        self.assertTrue(text.startswith("Dies ist ein Testnotruf."))
        self.assertFalse(NOTRUF.text_bauen("x").startswith("Dies ist"))

    def test_ohne_anlass_nichts_erfunden(self):
        self.assertIn("Anlass: nicht genannt.", NOTRUF.text_bauen(""))

    def test_keine_werte_im_log(self):
        zeilen = []
        with mock.patch.object(NOTRUF, "log",
                               lambda t, *a: zeilen.append(t)), \
                mock.patch.dict("sys.modules",
                                {"assi_stimme": types.SimpleNamespace(
                                    _erzeugen=lambda *a: False,
                                    _stimme_aus_einstellungen=lambda: "")}):
            NOTRUF.ansage_erzeugen("Sturz im Bad", art="kontakt")
        gesamt = " ".join(zeilen)
        for geheim in ("Max Muster", "Musterweg", "Sturz"):
            self.assertNotIn(geheim, gesamt)


class Anbindung(unittest.TestCase):

    def _lisa(self, im_gespraech=False):
        gesagt = []
        telefon = types.SimpleNamespace(
            gewaehlt=[], im_gespraech=im_gespraech,
            tone=[], aufgelegt=[])

        def waehlen(nummer, name="", ansage=""):
            telefon.gewaehlt.append((nummer, ansage))
            return True
        telefon.waehlen = waehlen
        telefon.auflegen = lambda: telefon.aufgelegt.append(1) or True
        telefon.ton = lambda w: telefon.tone.append(w) or True
        lisa = types.SimpleNamespace(
            telefon=telefon,
            stimme=types.SimpleNamespace(
                sprich=lambda t: gesagt.append(t)),
            telefonfeld=types.SimpleNamespace(waehlt=lambda w: None),
            zustand=lambda *a: None, _ton_zurueck=True)
        return lisa, gesagt

    def test_je_anruf_eine_eigene_kopie(self):
        ordner = tempfile.mkdtemp()
        vorlage = os.path.join(ordner, "notrufansage_vorlage_kontakt.wav")
        _schreibe(vorlage, b"RIFF")
        lisa, gesagt = self._lisa()
        anb = K.KetteAnbindung(lisa, {"kontakt": vorlage,
                                      "leitstelle": None},
                               planer=_Uhr().plane)
        schritt = {"art": "kontakt", "name": "Anna", "nummer": "0001"}
        anb.waehlen(schritt, 0)
        anb.waehlen(schritt, 1)
        (n1, d1), (n2, d2) = lisa.telefon.gewaehlt
        self.assertNotEqual(d1, d2)
        self.assertTrue(os.path.basename(d1).startswith("notrufansage"))
        self.assertTrue(os.path.exists(d1) and os.path.exists(d2))

    def test_ende_erschoepft_sagt_es_laut(self):
        lisa, gesagt = self._lisa()
        anb = K.KetteAnbindung(lisa, {}, planer=_Uhr().plane)
        anb.kette_ende("erschoepft")
        self.assertTrue(any("Niemand ist erreichbar" in g for g in gesagt))
        self.assertEqual(lisa.telefon.tone, ["kopfhoerer"])

    def test_ende_leitstelle_sagt_nichts(self):
        lisa, gesagt = self._lisa()
        anb = K.KetteAnbindung(lisa, {}, planer=_Uhr().plane)
        anb.kette_ende("leitstelle")
        self.assertEqual(gesagt, [])

    def test_testschritt_wird_als_test_angesagt(self):
        lisa, gesagt = self._lisa()
        anb = K.KetteAnbindung(lisa, {}, planer=_Uhr().plane)
        anb.schritt_beginnt(0, {"art": "kontakt", "name": "Anna",
                                "test": True})
        self.assertTrue(gesagt[0].startswith("Testnotruf."))


class HauptfensterAblauf(unittest.TestCase):
    """Der Ablauf in assi.py mit Attrappen: Testmodus ohne Testnummer
    bricht vor der Wahl ab, mit Testnummer laeuft die Frist an."""

    def _lisa(self, konfig):
        from test_unterbrechen import _dummy
        import assi
        d = _dummy()
        gesagt = []
        telefon = types.SimpleNamespace(
            im_gespraech=False, es_klingelt=False, gewaehlt=[],
            tone=[], waehlen=lambda *a, **k: True,
            auflegen=lambda: True)
        telefon.ton = lambda w: telefon.tone.append(w) or True
        d.telefon = telefon
        d.stimme.sprich = lambda t: gesagt.append(t)
        d.zustand = lambda *a, **k: None
        d._notruf_laeuft = False
        d._ton_zurueck = False
        d.telefonfeld = types.SimpleNamespace(
            lage="", waehlt=lambda *a: None)
        # Methoden der echten Klasse an die Attrappe binden.
        for name in ("_notruf_waehlen", "_lautsprecher_fehlt",
                     "_ton_ergebnis", "_kette_aktiv", "_notruf_abbrechen",
                     "_notruf_ausfuehren"):
            setattr(d, name, types.MethodType(
                getattr(assi.Lisa, name), d))
        return d, gesagt, telefon

    def _patches(self, konfig):
        import assi_anruf
        return [
            mock.patch.object(K, "lade_konfig", lambda *a: konfig),
            mock.patch.object(assi_anruf, "telefon_bereit_standard",
                              lambda: True),
            mock.patch.object(NOTRUF, "ansage_erzeugen",
                              lambda *a, **k: (None, "")),
            mock.patch.object(NOTRUF, "aufraeumen", lambda: None),
        ]

    def test_testmodus_ohne_testnummer_bricht_vor_der_wahl_ab(self):
        konfig = dict(KONFIG, testmodus=True, testnummer="")
        d, gesagt, telefon = self._lisa(konfig)
        gestartet = []
        with mock.patch("assi.QTimer.singleShot",
                        lambda *a: gestartet.append(a)):
            ps = self._patches(konfig)
            for p in ps:
                p.start()
            try:
                d._notruf_waehlen("112", "den Notruf", satz="Sturz")
            finally:
                for p in ps:
                    p.stop()
        self.assertEqual(gestartet, [])
        self.assertFalse(d._notruf_laeuft)
        self.assertEqual(telefon.tone, [])
        self.assertTrue(any("keine gültige Testnummer" in g
                            for g in gesagt))

    def test_testmodus_mit_112_als_testnummer_bricht_ab(self):
        konfig = dict(KONFIG, testmodus=True, testnummer="112")
        d, gesagt, telefon = self._lisa(konfig)
        ps = self._patches(konfig)
        for p in ps:
            p.start()
        try:
            d._notruf_waehlen("112", "den Notruf", satz="x")
        finally:
            for p in ps:
                p.stop()
        self.assertFalse(d._notruf_laeuft)

    def test_testmodus_mit_nummer_sagt_testnotruf_und_startet_frist(self):
        konfig = dict(KONFIG, testmodus=True, testnummer="0999")
        d, gesagt, telefon = self._lisa(konfig)
        gestartet = []
        with mock.patch("assi.QTimer.singleShot",
                        lambda *a: gestartet.append(a)):
            ps = self._patches(konfig)
            for p in ps:
                p.start()
            try:
                d._notruf_waehlen("112", "den Notruf", satz="Sturz")
            finally:
                for p in ps:
                    p.stop()
        self.assertEqual(len(gestartet), 1)
        self.assertTrue(d._notruf_laeuft)
        self.assertTrue(any("Dies ist ein Testnotruf" in g for g in gesagt))
        self.assertEqual(d._notruf_schritte[-1]["nummer"], "0999")
        self.assertEqual(telefon.tone, ["lautsprecher"])

    def test_lautsprecher_fehlschlag_wird_laut_gesagt(self):
        konfig = dict(KONFIG, kontakte=[])
        d, gesagt, telefon = self._lisa(konfig)
        d._lautsprecher_erwartet = True
        d._ton_ergebnis("lautsprecher", False)
        self.assertTrue(any("Lautsprecher lässt sich nicht umschalten"
                            in g for g in gesagt))
        gesagt.clear()
        d._lautsprecher_erwartet = True
        d._ton_ergebnis("lautsprecher", True)
        self.assertEqual(gesagt, [])

    def test_stopp_in_der_frist_raeumt_auf(self):
        konfig = dict(KONFIG, kontakte=[])
        d, gesagt, telefon = self._lisa(konfig)
        d._notruf_laeuft = True
        d._ton_zurueck = True
        d._gewaehlte_nummer = "112"
        with mock.patch.object(NOTRUF, "aufraeumen", lambda: None):
            self.assertTrue(d._notruf_abbrechen())
        self.assertFalse(d._notruf_laeuft)
        self.assertEqual(telefon.tone, ["kopfhoerer"])

    def test_stopp_waehrend_der_kette_beendet_alles(self):
        konfig = KONFIG
        d, gesagt, telefon = self._lisa(konfig)
        kette, aussen, uhr = _kette()
        kette.start()
        d._kette = kette
        self.assertTrue(d._kette_aktiv())
        self.assertTrue(d._notruf_abbrechen())
        self.assertEqual(aussen.ende, ["abgebrochen"])


if __name__ == "__main__":
    unittest.main()
