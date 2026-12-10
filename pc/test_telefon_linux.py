"""Tests: Telefon unter Linux (Block 357) mit einem Attrappen-Dienst.

Kein echtes PJSIP, keine Fritzbox, kein echter Anruf: Ein kleiner
Dienst auf einem freien Testport spricht dasselbe Zeilenprotokoll wie
assi_sip.py. Nummern in diesen Tests sind erfunden.
"""

import json
import logging
import os
import re
import socket
import sys
import tempfile
import threading
import time
import types
import unittest

_LOGGER = logging.getLogger("assistenz")
_LOGGER.disabled = True
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import assi_anruf as ANRUF
import assi_sip as SIP
import assi_telefon as TELEFON

NUMMER = "0123456789"


def _frei():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Dienst:
    """Attrappe von assi_sip.py: lauscht, merkt Befehle, sendet Ereignisse."""

    def __init__(self, port):
        self.port = port
        self.befehle = []
        self.clients = []
        self.server = None
        self.laeuft = False
        self.starts = 0

    def starten(self):
        self.starts += 1
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", self.port))
        self.server.listen(5)
        self.laeuft = True
        threading.Thread(target=self._annehmen, args=(self.server,),
                         daemon=True).start()
        return types.SimpleNamespace(pid=1, wait=lambda timeout=None: 0,
                                     kill=lambda: None)

    def _annehmen(self, server):
        while self.laeuft:
            try:
                c, _ = server.accept()
            except Exception:
                return
            self.clients.append(c)
            threading.Thread(target=self._lesen, args=(c,),
                             daemon=True).start()

    def _lesen(self, c):
        puffer = b""
        while True:
            try:
                d = c.recv(4096)
            except Exception:
                return
            if not d:
                return
            puffer += d
            while b"\n" in puffer:
                zeile, puffer = puffer.split(b"\n", 1)
                if zeile.strip():
                    auftrag = json.loads(zeile)
                    self.befehle.append(auftrag)
                    if auftrag.get("befehl") == "status":
                        self.sende({"ereignis": "status",
                                    "angemeldet": True,
                                    "im_gespraech": False})
                    elif auftrag.get("befehl") == "auflegen":
                        # Wie der echte Dienst: beenden und weiterleben.
                        self.sende({"ereignis": "beendet", "code": 487,
                                    "ende": "aufgelegt",
                                    "verbunden": False,
                                    "richtung": "aus", "grund": "Cancel"})

    def sende(self, ereignis):
        zeile = (json.dumps(ereignis) + "\n").encode()
        for c in list(self.clients):
            try:
                c.sendall(zeile)
            except Exception:
                pass

    def ausfall(self):
        """Der Dienst ist weg: Verbindungen und Port werden geschlossen."""
        self.laeuft = False
        for c in self.clients:
            try:
                c.shutdown(socket.SHUT_RDWR)
                c.close()
            except Exception:
                pass
        self.clients = []
        try:
            # Das Abmelden des Sockets weckt das blockierende accept: Erst
            # dann ist der Port wirklich zu (sonst bleibt er kurz offen).
            self.server.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.server.close()
        except Exception:
            pass
        time.sleep(0.05)


def warte(bedingung, sek=3.0):
    """Wartet auf eine Bedingung und verarbeitet dabei die Qt-Ereignisse:
    Signale aus dem Lesefaden kommen als Queued-Aufrufe im Hauptfaden an."""
    from PySide6.QtCore import QCoreApplication
    ende = time.time() + sek
    while time.time() < ende:
        QCoreApplication.processEvents()
        if bedingung():
            return True
        time.sleep(0.01)
    QCoreApplication.processEvents()
    return bedingung()


class _DienstBasis(unittest.TestCase):
    def setUp(self):
        from PySide6.QtCore import QCoreApplication
        QCoreApplication.instance() or QCoreApplication([])
        self.port = _frei()
        self.dienst = Dienst(self.port)
        self._alt = (TELEFON.PORT, TELEFON.LOG, ANRUF.pjsua2_da)
        TELEFON.PORT = self.port
        self.log = tempfile.mktemp(suffix=".txt")
        TELEFON.LOG = self.log
        ANRUF.pjsua2_da = lambda: True
        self.t = TELEFON.Telefon()
        self.t._starter = self.dienst.starten
        self.t._schlafen = lambda s: None
        self.ereignisse = []
        t = self.t
        t.ruft.connect(lambda: self.ereignisse.append("ruft"))
        t.verbunden.connect(lambda w: self.ereignisse.append("verbunden"))
        t.ende.connect(lambda i: self.ereignisse.append(i["ende"]))
        t.beendet.connect(lambda g: self.ereignisse.append("beendet"))
        t.nicht_erreichbar.connect(
            lambda: self.ereignisse.append("nicht_erreichbar"))
        t.klingelt.connect(lambda n, m: self.ereignisse.append("klingelt"))

    def tearDown(self):
        self.t.beenden()
        self.dienst.ausfall()
        TELEFON.PORT, TELEFON.LOG, ANRUF.pjsua2_da = self._alt
        if os.path.exists(self.log):
            os.remove(self.log)

    def _hochfahren(self):
        self.t._starten_wirklich()
        self.assertTrue(warte(self.t.ist_bereit), "Dienst angemeldet")

class DienstTest(_DienstBasis):
    def test_start_startet_den_dienst_und_meldet_bereit(self):
        self.assertFalse(self.t.ist_bereit())
        self._hochfahren()
        self.assertEqual(self.dienst.starts, 1)
        self.assertEqual(self.dienst.befehle[0]["befehl"], "status")

    def test_stopp_ohne_wiederverbindung(self):
        self._hochfahren()
        self.t.dienst_beenden(frist=0.1)
        self.dienst.ausfall()
        time.sleep(0.2)
        self.assertEqual(self.dienst.starts, 1)
        self.assertNotIn("nicht_erreichbar", self.ereignisse)

    def test_wahl_und_ereignisse(self):
        self._hochfahren()
        self.assertTrue(self.t.waehlen(NUMMER, "Anna"))
        self.assertTrue(warte(lambda: any(
            b.get("befehl") == "waehlen" for b in self.dienst.befehle)))
        self.dienst.sende({"ereignis": "ruft"})
        self.dienst.sende({"ereignis": "verbunden"})
        self.dienst.sende({"ereignis": "beendet", "code": 200,
                           "ende": "aufgelegt", "verbunden": True,
                           "richtung": "aus", "grund": "Normal"})
        self.assertTrue(warte(lambda: "beendet" in self.ereignisse))
        self.assertEqual(self.ereignisse[:4],
                         ["ruft", "verbunden", "aufgelegt", "beendet"])

    def test_besetzt(self):
        self._hochfahren()
        self.dienst.sende({"ereignis": "beendet", "code": 486,
                           "ende": "besetzt", "verbunden": False,
                           "richtung": "aus", "grund": "Busy"})
        self.assertTrue(warte(lambda: "beendet" in self.ereignisse))
        self.assertIn("besetzt", self.ereignisse)

    def test_waehlfehler_gilt_als_ende(self):
        self._hochfahren()
        self.t.waehlen(NUMMER)
        self.dienst.sende({"ereignis": "fehler", "text": "x"})
        self.assertTrue(warte(lambda: "beendet" in self.ereignisse))
        self.assertIn("nicht_erreichbar", self.ereignisse)

    def test_klingelt(self):
        self._hochfahren()
        self.dienst.sende({"ereignis": "klingelt", "nummer": NUMMER,
                           "name": ""})
        self.assertTrue(warte(lambda: "klingelt" in self.ereignisse))
        self.assertTrue(self.t.es_klingelt)

    def test_ausfall_wiederverbindung_klappt(self):
        self._hochfahren()
        self.dienst.ausfall()
        self.assertTrue(warte(lambda: self.dienst.starts >= 2))
        self.assertTrue(warte(self.t.ist_bereit), "wieder angemeldet")
        self.assertNotIn("nicht_erreichbar", self.ereignisse)

    def test_ausfall_im_gespraech_beendet_es(self):
        self._hochfahren()
        self.dienst.sende({"ereignis": "verbunden"})
        self.assertTrue(warte(lambda: self.t.im_gespraech))
        self.dienst.ausfall()
        self.assertTrue(warte(lambda: "beendet" in self.ereignisse))
        self.assertFalse(self.t.im_gespraech)

    def test_hoechstens_drei_versuche_dann_einmal_ansage(self):
        self._hochfahren()
        self.t._starter = lambda: (_ for _ in ()).throw(OSError("tot"))
        self.dienst.ausfall()
        self.assertTrue(warte(
            lambda: self.ereignisse.count("nicht_erreichbar") == 1))
        time.sleep(0.1)
        text = open(self.log, encoding="utf-8").read()
        self.assertEqual(len(re.findall(r"Versuch \d von 3", text)), 3)
        self.assertEqual(self.ereignisse.count("nicht_erreichbar"), 1)
        self.assertFalse(self.t.ist_bereit())

    def test_log_ohne_nummern(self):
        self._hochfahren()
        self.t.waehlen(NUMMER, "Anna Beispiel")
        self.dienst.sende({"ereignis": "klingelt", "nummer": "0987654321",
                           "name": "Max Muster"})
        self.t.ziffern("1234")
        self.dienst.sende({"ereignis": "beendet", "code": 200,
                           "ende": "aufgelegt", "verbunden": True,
                           "richtung": "aus", "grund": "Normal"})
        self.assertTrue(warte(lambda: "beendet" in self.ereignisse))
        text = open(self.log, encoding="utf-8").read()
        for geheim in (NUMMER, "0987654321", "Anna", "Max Muster", "1234"):
            self.assertNotIn(geheim, text)
        self.assertIn("Gesendet: waehlen", text)

    def test_ohne_pjsua2_wird_nichts_gestartet(self):
        ANRUF.pjsua2_da = lambda: False
        self.t._starten_wirklich()
        self.assertEqual(self.dienst.starts, 0)


class AudioTest(unittest.TestCase):
    GERAETE = [("lavrate", 0, 0), ("pipewire", 1, 1), ("pulse", 1, 1),
               ("default", 1, 1), ("hw:CARD=X,DEV=0", 0, 1)]

    def test_linux_waehlt_pulse(self):
        self.assertEqual(SIP.geraetewahl(self.GERAETE, True,
                                         "Sennheiser", "Sennheiser"),
                         (2, 2))

    def test_linux_ersatz_pipewire_dann_default(self):
        ohne_pulse = [g for g in self.GERAETE if g[0] != "pulse"]
        self.assertEqual(SIP.geraetewahl(ohne_pulse, True, "x", "x"),
                         (1, 1))
        nur_default = [("lavrate", 0, 0), ("default", 1, 1)]
        self.assertEqual(SIP.geraetewahl(nur_default, True, "x", "x"),
                         (1, 1))

    def test_nichts_passendes_heisst_systemstandard(self):
        self.assertEqual(SIP.geraetewahl([("lavrate", 0, 0)], True,
                                         "x", "x"), (None, None))

    def test_windows_sucht_den_namen(self):
        geraete = [("Mikrofon (Sennheiser USB)", 1, 0),
                   ("Kopfhoerer (Sennheiser USB)", 0, 2)]
        self.assertEqual(SIP.geraetewahl(geraete, False, "Sennheiser",
                                         "Sennheiser"), (0, 1))

    def test_zusammenfassung_nur_namen_und_zahlen(self):
        zeile = SIP.geraete_zusammenfassung(self.GERAETE)
        self.assertIn("Audiogeraete: 5, davon 3 mit Eingang, 4 mit Ausgang",
                      zeile)

    def test_ende_woerter(self):
        self.assertEqual(SIP.grund_zu_ende(200, True, "aus"), "aufgelegt")
        self.assertEqual(SIP.grund_zu_ende(486, False, "aus"), "besetzt")
        self.assertEqual(SIP.grund_zu_ende(603, False, "aus"), "besetzt")
        self.assertEqual(SIP.grund_zu_ende(480, False, "aus"),
                         "nicht_erreichbar")
        self.assertEqual(SIP.grund_zu_ende(487, False, "ein"), "aufgelegt")

    def test_dienst_logt_keine_nummern(self):
        quelle = open(SIP.__file__, encoding="utf-8").read()
        for zeile in quelle.splitlines():
            if "log(" in zeile and "nummer" in zeile.lower():
                self.fail("Nummer im Log: %s" % zeile.strip())
        self.assertNotIn("Mikrofon [%s], Kopfhoerer", quelle)


class AnrufTest(unittest.TestCase):
    def test_nicht_erreichbar_ist_die_einzige_meldung(self):
        ANRUF.BEREITSCHAFT = lambda: False
        try:
            d = ANRUF.AnrufDialog(eintraege=lambda: [], rollen=lambda: {})
            a = d.starten("Ruf mein Handy an")
            self.assertEqual(a.sprich,
                             "Das Telefon ist gerade nicht erreichbar.")
            self.assertNotIn("geht noch nicht", a.sprich)
        finally:
            ANRUF.BEREITSCHAFT = None


# ------------------------------------------------------ Hauptfenster

class _Tel:
    def __init__(self):
        self.befehle = []
        self.im_gespraech = False
        self.auflegen_ok = True

    def auflegen(self):
        self.befehle.append("auflegen")
        return self.auflegen_ok

    def annehmen(self):
        self.befehle.append("annehmen")
        return True

    def ablehnen(self):
        self.befehle.append("ablehnen")
        return True


def _lisa(lage="gespraech", spricht=False):
    import assi
    d = types.SimpleNamespace()
    d.gesagt, d.ereignisse = [], []
    d.telefon = _Tel()
    d.telefonfeld = types.SimpleNamespace(
        lage=lage, vorbei=lambda: d.ereignisse.append("vorbei"),
        gespraech_laeuft=lambda w: None, es_klingelt=lambda w: None)
    d._klingeltakt = types.SimpleNamespace(stop=lambda: None,
                                           start=lambda: None)
    d._spricht = spricht
    d.stimme = types.SimpleNamespace(
        beschaeftigt=lambda: d._spricht,
        sprich=lambda t: d.gesagt.append(t),
        abbrechen=lambda: setattr(d, "_spricht", False) or 0)
    d._zustand = "schlaeft"
    d.zustand = lambda *a, **k: None
    d._horcher = None
    d._vorleser = None
    d._einstellungsseite = None
    d._letzte_abbruch_stuecke = 0
    d._telefon_laeuft = True
    d._telefon_ende_satz = ""
    d._klingel_frage = None
    d._ja_nein = None
    d._gewaehlte_nummer = ""
    d._lauschen_stoppen = lambda: d.ereignisse.append("lauschen_aus")
    d._lauschen_starten = lambda: d.ereignisse.append("lauschen_an")
    d._ja_nein_erwarten = lambda cb: setattr(d, "_ja_nein", cb)
    d._anruf_merken = lambda n, m: None
    d._klingelton = lambda: None
    d.alarme = types.SimpleNamespace(klingelt_gerade=lambda: False,
                                     stopp=lambda: 0)
    d._anruf_fenster_zeigen = lambda: d.ereignisse.append("fenster")
    d.lagen = []
    d._anrufknopf = types.SimpleNamespace(
        setze_lage=lambda lage, name="": d.lagen.append(lage),
        verfuegbar=True)
    d._knopf_hinweis_gesagt = False
    d._knopf_hinweis = types.MethodType(assi.Lisa._knopf_hinweis, d)
    d.anruf_kachel = types.SimpleNamespace(auffrischen=lambda: None)
    for name in ("_telefon_verbunden", "_telefon_beendet",
                 "_telefon_ende_merken", "_telefon_auflegen",
                 "_telefon_annehmen", "_telefon_ablehnen", "_abbrechen",
                 "_im_anruf", "_ausgabe_stoppen", "_telefon_klingelt",
                 "_klingel_antwort", "_telefon_ruft",
                 "_telefon_nicht_erreichbar"):
        setattr(d, name, types.MethodType(getattr(assi.Lisa, name), d))
    d._ENDE_SAETZE = assi.Lisa._ENDE_SAETZE
    return d


class HauptfensterTest(unittest.TestCase):
    def setUp(self):
        import assi
        import assi_telefonbuch as BUCH
        self.assi = assi
        self._log = assi.log
        self.logs = []
        assi.log = lambda text, art="info": self.logs.append(text)
        self._buch = BUCH.name_zu_nummer
        BUCH.name_zu_nummer = lambda n: "Anna" if n == NUMMER else ""
        self._fritz = sys.modules.get("assi_fritzbox")
        sys.modules["assi_fritzbox"] = types.SimpleNamespace(
            name_zu_nummer=lambda n: "")

    def tearDown(self):
        import assi_telefonbuch as BUCH
        self.assi.log = self._log
        BUCH.name_zu_nummer = self._buch
        if self._fritz is None:
            sys.modules.pop("assi_fritzbox", None)
        else:
            sys.modules["assi_fritzbox"] = self._fritz

    def test_gespraech_pausiert_weckwort_und_nimmt_es_wieder_auf(self):
        d = _lisa()
        d._telefon_laeuft = False
        d._telefon_verbunden("Anna")
        self.assertTrue(d._telefon_laeuft)
        self.assertIn("lauschen_aus", d.ereignisse)
        self.assertEqual(d.gesagt, ["Verbunden."])
        d._telefon_ende_merken({"ende": "aufgelegt"})
        d._telefon_beendet("Normal")
        self.assertFalse(d._telefon_laeuft)
        self.assertEqual(d.ereignisse[-1], "lauschen_an")
        self.assertEqual(d.gesagt[-1], "Aufgelegt.")

    def test_wiederaufnahme_auch_bei_fehler(self):
        d = _lisa()
        d.telefonfeld.vorbei = lambda: 1 / 0
        with self.assertRaises(ZeroDivisionError):
            d._telefon_beendet("x")
        self.assertFalse(d._telefon_laeuft)
        self.assertIn("lauschen_an", d.ereignisse)

    def test_ende_saetze(self):
        for ende, satz in (("besetzt", "Besetzt."),
                           ("nicht_erreichbar", "Nicht erreichbar."),
                           ("aufgelegt", "Aufgelegt.")):
            d = _lisa()
            d._telefon_ende_merken({"ende": ende})
            d._telefon_beendet("x")
            self.assertEqual(d.gesagt[-1], satz)

    def test_ruft_und_nicht_erreichbar_ansage(self):
        d = _lisa()
        d._telefon_ruft()
        d._telefon_nicht_erreichbar()
        self.assertEqual(d.gesagt, ["Es klingelt.",
                                    "Das Telefon ist gerade nicht "
                                    "erreichbar."])

    def test_escape_erst_ansage_dann_auflegen(self):
        # PATCH-MARKE: auflegen-knopf-08-dezember
        # Neues Soll (der Benutzer 14:49): Escape legt auf, solange ein Anruf
        # laeuft - auch wenn die Assistenz gerade spricht. Das eine
        # Escape beendet die Ansage UND das Gespraech.
        d = _lisa("gespraech", spricht=True)
        d._abbrechen()
        self.assertEqual(d.telefon.befehle, ["auflegen"])
        self.assertFalse(d._spricht)

    def test_escape_legt_beim_waehlen_auf_aber_nicht_beim_klingeln(self):
        d = _lisa("waehlt")
        d._abbrechen()
        self.assertEqual(d.telefon.befehle, ["auflegen"])
        d = _lisa("klingelt")
        d._abbrechen()
        self.assertEqual(d.telefon.befehle, [])

    def test_auflegen_ohne_dienst_beendet_trotzdem(self):
        d = _lisa()
        d.telefon.auflegen_ok = False
        d._telefon_auflegen()
        self.assertFalse(d._telefon_laeuft)
        self.assertIn("lauschen_an", d.ereignisse)

    def test_eingehender_anruf_mit_namen_ja_nimmt_an(self):
        d = _lisa("klingelt")
        d._telefon_klingelt(NUMMER, "")
        self.assertEqual(d.gesagt, ["Anruf von Anna. Annehmen?"])
        self.assertIsNotNone(d._ja_nein)
        antwort = d._ja_nein(True)
        self.assertEqual(d.telefon.befehle, ["annehmen"])
        self.assertEqual(antwort, "Ich nehme an.")

    def test_eingehender_anruf_nein_laesst_klingeln(self):
        d = _lisa("klingelt")
        d._telefon_klingelt(NUMMER, "")
        antwort = d._ja_nein(False)
        self.assertEqual(d.telefon.befehle, [])
        self.assertEqual(antwort, "Gut, es klingelt weiter.")

    def test_unbekannter_anrufer_nur_letzte_vier_ziffern(self):
        d = _lisa("klingelt")
        d._telefon_klingelt("030555123456", "")
        satz = d.gesagt[0]
        self.assertIn("unbekannten Nummer", satz)
        self.assertIn("3 4 5 6", satz)
        self.assertNotIn("030", satz.replace(" ", ""))
        self.assertTrue(satz.endswith("Annehmen?"))
        text = " ".join(self.logs)
        self.assertNotIn("030", text)
        self.assertNotIn("123456", text)

    def test_logs_ohne_nummern_und_namen(self):
        d = _lisa("klingelt")
        d._telefon_klingelt(NUMMER, "")
        d._telefon_verbunden("Anna")
        d._telefon_beendet("Normal")
        text = " ".join(self.logs)
        self.assertNotIn(NUMMER, text)
        self.assertNotIn("Anna", text)

    def test_klingel_frage_nach_auflegen_der_gegenseite_ungueltig(self):
        d = _lisa("klingelt")
        d._telefon_klingelt(NUMMER, "")
        d._telefon_beendet("Anrufer legt auf")
        self.assertIsNone(d._ja_nein)
        self.assertEqual(d._klingel_antwort(True), "")


class EinKnopfTest(unittest.TestCase):
    """Genau ein Auflegen-Knopf: die rote Kachel der Telefonkacheln."""

    def test_die_alten_knoepfe_sind_weg(self):
        ordner = os.path.dirname(os.path.abspath(__file__))
        for datei in ("assi_anrufleiste.py", "assi_anrufknoepfe.py"):
            self.assertFalse(os.path.exists(os.path.join(ordner, datei)),
                             datei)
        quelle = open(os.path.join(ordner, "assi.py"),
                      encoding="utf-8").read()
        for wort in ("import assi_anrufknoepfe", "import assi_anrufleiste",
                     "AnrufKnoepfe(", "AnrufLeiste("):
            self.assertNotIn(wort, quelle)

    def test_anrufmodus_blendet_nur_bekannte_widgets_aus(self):
        ordner = os.path.dirname(os.path.abspath(__file__))
        quelle = open(os.path.join(ordner, "assi.py"),
                      encoding="utf-8").read()
        import re
        block = re.search(r'namen = \((.*?)\)\n', quelle, re.S).group(1)
        for name in re.findall(r'"(\w+)"', block):
            self.assertRegex(quelle, r"self\.%s = " % name, name)

    def test_anrufmodus_stellt_den_alten_zustand_wieder_her(self):
        from PySide6.QtWidgets import QApplication, QWidget
        import assi_anrufmodus as AM
        QApplication.instance() or QApplication([])
        sichtbar, versteckt = QWidget(), QWidget()
        sichtbar.show()
        versteckt.hide()
        m = AM.Anrufmodus([sichtbar, versteckt, None])
        m.an()
        m.an()                                   # zweimal: nichts Neues
        self.assertTrue(sichtbar.isHidden())
        m.aus()
        m.aus()
        self.assertFalse(sichtbar.isHidden())
        self.assertTrue(versteckt.isHidden(), "war schon versteckt")
        sichtbar.close()

    def test_hangup_code(self):
        self.assertEqual(SIP.hangup_code(False, "aus"), 487)
        self.assertEqual(SIP.hangup_code(False, "ein"), 603)
        self.assertEqual(SIP.hangup_code(True, "aus"), 0)


def _kachel_host(lage):
    """Die echten Telefonkacheln, verbunden wie in assi.Lisa."""
    from PySide6.QtWidgets import QApplication
    import assi_telefonbild as TB
    QApplication.instance() or QApplication([])
    d = _lisa(lage)
    feld = TB.TelefonFeld()
    d.telefonfeld = feld
    feld.auflegen.connect(lambda: d._telefon_auflegen())
    feld.ablehnen.connect(lambda: d._telefon_ablehnen())
    feld.annehmen.connect(lambda: d._telefon_annehmen())
    if lage == "waehlt":
        feld.waehlt("Anna")
    elif lage == "gespraech":
        feld.gespraech_laeuft("Anna")
    else:
        feld.es_klingelt("Anna")
    feld.show()
    return d, feld


class AuflegenTest(unittest.TestCase):
    def _alle_wege(self, lage):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        wege = {
            "klick": lambda k: QTest.mouseClick(k, Qt.LeftButton),
            "enter": lambda k: QTest.keyClick(k, Qt.Key_Return),
            "leertaste": lambda k: QTest.keyClick(k, Qt.Key_Space),
        }
        for name, ausloesen in wege.items():
            d, feld = _kachel_host(lage)
            self.assertTrue(feld.knopf_auflegen.hasFocus()
                            or feld.knopf_auflegen.isVisible())
            ausloesen(feld.knopf_auflegen)
            self.assertEqual(d.telefon.befehle, ["auflegen"],
                             "%s in %s" % (name, lage))
            feld.close()
        d, feld = _kachel_host(lage)
        d._abbrechen()
        self.assertEqual(d.telefon.befehle, ["auflegen"],
                         "Escape in %s" % lage)
        feld.close()

    def test_waehlend_es_klingelt_bei_der_gegenseite(self):
        self._alle_wege("waehlt")

    def test_im_gespraech(self):
        self._alle_wege("gespraech")

    def test_es_wird_nie_ende_gesendet(self):
        quelle = open(TELEFON.__file__, encoding="utf-8").read()
        import re
        # "ende" wird nur in dienst_beenden gesendet.
        stellen = [m.start() for m in re.finditer(r'"befehl": "ende"',
                                                  quelle)]
        self.assertEqual(len(stellen), 1)
        kopf = quelle.rfind("def ", 0, stellen[0])
        self.assertIn("def dienst_beenden", quelle[kopf:kopf + 40])


class AuflegenDienstTest(_DienstBasis):
    """Mit dem Attrappen-Dienst: auflegen, weiterleben, zweiter Anruf."""

    def test_auflegen_dienst_lebt_zweiter_anruf_geht(self):
        self._hochfahren()
        for runde in range(2):
            self.assertTrue(self.t.waehlen(NUMMER, "Anna"))
            self.dienst.sende({"ereignis": "ruft"})
            self.assertTrue(self.t.auflegen())
            self.assertTrue(warte(lambda: self.ereignisse.count("beendet")
                                  == runde + 1))
            self.assertTrue(self.t.ist_bereit(), "bereit fuer den naechsten")
        befehle = [b["befehl"] for b in self.dienst.befehle]
        self.assertEqual(befehle.count("waehlen"), 2)
        self.assertEqual(befehle.count("auflegen"), 2)
        self.assertNotIn("ende", befehle)
        self.assertEqual(self.dienst.starts, 1, "nie neu gestartet")

    def test_toter_dienst_wird_vor_dem_anruf_neu_gestartet(self):
        self._hochfahren()
        self.t.dienst_beenden(frist=0.1)          # wie nach einem "ende"
        self.dienst.ausfall()
        self.dienst.starts = 0
        self.assertFalse(self.t.ist_bereit())
        ergebnis = []
        self.t.bereit_ergebnis.connect(ergebnis.append)
        self.t.bereit_machen()
        self.assertTrue(warte(lambda: ergebnis))
        self.assertEqual(ergebnis, [True])
        self.assertEqual(self.dienst.starts, 1)
        self.assertEqual(self.ereignisse.count("nicht_erreichbar"), 0)
        self.assertTrue(self.t.waehlen(NUMMER, "Anna"), "Anruf klappt danach")

    def test_neustart_hoechstens_dreimal_einmalige_ansage(self):
        self._hochfahren()
        self.t.dienst_beenden(frist=0.1)
        self.dienst.ausfall()
        versuche = []
        self.t._starter = lambda: versuche.append(1) or (_ for _ in ()
                                                          ).throw(OSError())
        sagen = []
        ergebnis = []
        self.t.neustart.connect(lambda: sagen.append(1))
        self.t.bereit_ergebnis.connect(ergebnis.append)
        self.t.bereit_machen()
        self.assertTrue(warte(lambda: ergebnis))
        self.assertEqual(ergebnis, [False])
        self.assertEqual(len(sagen), 1, "einmalige Ansage")
        self.assertEqual(len(versuche), 3, "hoechstens drei Versuche")

    def test_bereit_machen_ohne_noetigen_neustart_meldet_gleich_ja(self):
        self._hochfahren()
        ergebnis = []
        sagen = []
        self.t.bereit_ergebnis.connect(ergebnis.append)
        self.t.neustart.connect(lambda: sagen.append(1))
        self.t.bereit_machen()
        self.assertTrue(warte(lambda: ergebnis))
        self.assertEqual((ergebnis, sagen), ([True], []))


class WunschTest(unittest.TestCase):
    """_anzeige_wunsch("anrufen"): erst bereit machen, dann waehlen."""

    def _host(self, bereit):
        import assi
        d = _lisa("")
        d.gesagt = []
        d._telefon_laeuft = False
        d._telefon_an = lambda: True
        d._telefon_bereit = lambda: bereit[0]
        d._telefon_startbar = lambda: True
        d._anruf_wartet = None
        d.telefon.gewaehlt = []
        d.telefon.waehlen = lambda n, m="": d.telefon.gewaehlt.append(1) \
            or True
        d.telefon.bereit_machen = lambda: d.ereignisse.append("bereit?")
        d.telefonfeld = types.SimpleNamespace(
            lage="", waehlt=lambda w: d.ereignisse.append("kachel"))
        for name in ("_anzeige_wunsch", "_telefon_bereit_ergebnis",
                     "_telefon_neustart_sagen"):
            setattr(d, name, types.MethodType(getattr(assi.Lisa, name), d))
        return d

    def test_nicht_bereit_startet_neu_und_waehlt_danach(self):
        bereit = [False]
        d = self._host(bereit)
        d._anzeige_wunsch(("anrufen", NUMMER, "Anna"))
        self.assertIn("bereit?", d.ereignisse)
        self.assertEqual(d.telefon.gewaehlt, [], "noch nicht gewaehlt")
        bereit[0] = True
        d._telefon_bereit_ergebnis(True)
        self.assertEqual(d.telefon.gewaehlt, [1])
        self.assertIn("kachel", d.ereignisse)
        self.assertTrue(d._telefon_laeuft)

    def test_neustart_misslingt_dann_nur_der_eine_satz(self):
        d = self._host([False])
        d._anzeige_wunsch(("anrufen", NUMMER, "Anna"))
        d._telefon_bereit_ergebnis(False)
        self.assertEqual(d.gesagt[-1],
                         "Das Telefon ist gerade nicht erreichbar.")
        self.assertEqual(d.telefon.gewaehlt, [])
        self.assertFalse(d._telefon_laeuft)

    def test_die_ansage_beim_neustart(self):
        d = self._host([False])
        d._telefon_neustart_sagen()
        self.assertEqual(d.gesagt, ["Das Telefon startet neu."])


if __name__ == "__main__":
    unittest.main()
