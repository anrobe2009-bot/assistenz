"""Tests zu "Mit OpenRouter verbinden" (OAuth PKCE, Attrappen, kein Netz)."""

import base64
import hashlib
import json
import logging
import os
import stat
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ASSI_LOG_DATEI", os.path.join(
    tempfile.gettempdir(), "assi_test_anmeldung.log"))

from PySide6.QtWidgets import QApplication

import assi_einstellungen as E
import assi_openrouter_anmeldung as A
import assi_feld_anbieter as FA

_APP = QApplication.instance() or QApplication(sys.argv)
KEY = "sk-or-v1-geheim0123456789"


class Sender:
    def __init__(self, tausch=None, credits=None):
        self.anfragen = []
        self.tausch = tausch if tausch is not None else (
            200, json.dumps({"key": KEY}).encode())
        self.credits = credits if credits is not None else (
            200, json.dumps({"data": {"total_credits": 5.0,
                                      "total_usage": 1.5}}).encode())

    def __call__(self, anfrage, frist):
        self.anfragen.append(anfrage)
        if anfrage.full_url.endswith("/auth/keys"):
            return self.tausch
        if anfrage.full_url.endswith("/credits"):
            return self.credits
        return 404, b"{}"


def abrufen(adresse):
    try:
        with urllib.request.urlopen(adresse, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as f:
        return f.code, f.read().decode()


class Grundlagen(unittest.TestCase):

    def test_pkce_s256(self):
        v, c = A.pkce_paar()
        erwartet = base64.urlsafe_b64encode(
            hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(c, erwartet)
        self.assertGreaterEqual(len(v), 43)
        self.assertNotEqual(A.pkce_paar()[0], v)

    def test_adresse(self):
        u = urllib.parse.urlsplit(A.zustimmungs_adresse(4711, "CH", "ST"))
        q = urllib.parse.parse_qs(u.query)
        self.assertEqual(u.netloc, "openrouter.ai")
        self.assertEqual(q["code_challenge"], ["CH"])
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertEqual(q["callback_url"],
                         ["http://localhost:4711/callback?state=ST"])

    def test_rueckruf_lesen(self):
        self.assertEqual(A.rueckruf_lesen("/callback?state=S&code=C"),
                         ("C", "S"))
        self.assertEqual(A.rueckruf_lesen("/callback?state=S?code=C"),
                         ("C", "S"))
        self.assertIsNone(A.rueckruf_lesen("/favicon.ico"))

    def test_tausch_ok_und_fehler(self):
        s = Sender()
        self.assertEqual(A.tauschen("C", "V", s), KEY)
        d = json.loads(s.anfragen[0].data)
        self.assertEqual(d["code"], "C")
        self.assertEqual(d["code_verifier"], "V")
        self.assertEqual(d["code_challenge_method"], "S256")
        for antwort in ((403, b"{}"), (200, b"kaputt"),
                        (200, b'{"key": "mit leerzeichen"}')):
            with self.assertRaises(RuntimeError):
                A.tauschen("C", "V", Sender(tausch=antwort))

        def netz(anfrage, frist):
            raise OSError("kein Netz")
        with self.assertRaises(RuntimeError):
            A.tauschen("C", "V", netz)

    def test_guthaben(self):
        self.assertAlmostEqual(A.guthaben(KEY, Sender()), 3.5)
        self.assertIsNone(A.guthaben(KEY, Sender(credits=(500, b""))))
        self.assertFalse(A.guthaben_satz(3.5)[1])
        self.assertTrue(A.guthaben_satz(0.0)[1])
        self.assertIn("3,50", A.guthaben_satz(3.5)[0])


class Ablauf(unittest.TestCase):

    def lauf(self, sender, rufe, **kw):
        """Startet eine Anmeldung, ruft rufe(anmeldung), wartet auf
        fertig."""
        erg, fertig = [], threading.Event()
        gespeichert = []

        def zu(ok, satz, leer):
            erg.append((ok, satz, leer))
            fertig.set()
        a = A.Anmeldung(zu, sender=sender, speichern=gespeichert.append,
                        **kw)
        a.start()
        rufe(a)
        self.assertTrue(fertig.wait(10))
        return erg[0], gespeichert, a

    def test_erfolg(self):
        s = Sender()

        def rufe(a):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(
                a.adresse).query)["callback_url"][0]
            self.assertEqual(abrufen(q + "&code=ABC")[0], 200)
        (ok, satz, leer), gespeichert, a = self.lauf(s, rufe)
        self.assertTrue(ok)
        self.assertEqual(gespeichert, [KEY])
        self.assertIn("Verbunden, Schl", satz)
        self.assertIn("3,50", satz)
        self.assertFalse(leer)
        self.assertNotIn(KEY, satz)
        # Server ist zu
        with self.assertRaises(Exception):
            abrufen("http://127.0.0.1:%d/callback" % a.port)

    def test_seite_ohne_inline(self):
        s = Sender()
        seite = []

        def rufe(a):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(
                a.adresse).query)["callback_url"][0]
            seite.append(abrufen(q + "&code=ABC")[1])
        self.lauf(s, rufe)
        self.assertIn("schlie", seite[0])
        for verboten in ("<script", "style=", "onclick", "<style"):
            self.assertNotIn(verboten, seite[0])

    def test_falscher_state_wird_ignoriert(self):
        s = Sender()

        def rufe(a):
            base = "http://127.0.0.1:%d/callback" % a.port
            self.assertEqual(abrufen(base + "?state=falsch&code=X")[0], 400)
            self.assertEqual(abrufen(base + "?code=X")[0], 400)
            self.assertEqual(abrufen(base + "/x")[0], 404)
            self.assertEqual(abrufen(base + "?state=%s&code=X"
                                     % a._state)[0], 200)
        (ok, _, _), gespeichert, _ = self.lauf(s, rufe)
        self.assertTrue(ok)
        # genau ein Tausch, nur mit dem richtigen state
        self.assertEqual(len(
            [x for x in s.anfragen if x.full_url.endswith("/auth/keys")]), 1)

    def test_tausch_scheitert(self):
        s = Sender(tausch=(403, b"{}"))

        def rufe(a):
            abrufen("http://127.0.0.1:%d/callback?state=%s&code=X"
                    % (a.port, a._state))
        (ok, satz, _), gespeichert, _ = self.lauf(s, rufe)
        self.assertFalse(ok)
        self.assertEqual(gespeichert, [])
        self.assertIn("nichts gespeichert", satz)

    def test_guthaben_null(self):
        s = Sender(credits=(200, json.dumps(
            {"data": {"total_credits": 2, "total_usage": 2}}).encode()))

        def rufe(a):
            abrufen("http://127.0.0.1:%d/callback?state=%s&code=X"
                    % (a.port, a._state))
        (ok, satz, leer), _, _ = self.lauf(s, rufe)
        self.assertTrue(ok)
        self.assertTrue(leer)
        self.assertIn("leer", satz)

    def test_abbruch(self):
        (ok, satz, _), g, _ = self.lauf(Sender(), lambda a: a.abbrechen())
        self.assertFalse(ok)
        self.assertEqual(g, [])
        self.assertIn("abgebrochen", satz)

    def test_frist(self):
        (ok, satz, _), g, _ = self.lauf(Sender(), lambda a: None,
                                        frist=0.6)
        self.assertFalse(ok)
        self.assertIn("zu lange", satz)

    def test_nur_lokal(self):
        a = A.Anmeldung(lambda *x: None)
        self.assertEqual(a._server.server_address[0], "127.0.0.1")
        a._server.server_close()

    def test_wert_nie_im_log(self):
        puffer = []

        class H(logging.Handler):
            def emit(self, rec):
                puffer.append(rec.getMessage())
        h = H()
        logging.getLogger().addHandler(h)
        logging.getLogger().setLevel(logging.DEBUG)
        try:
            def rufe(a):
                abrufen("http://127.0.0.1:%d/callback?state=%s&code=GEHEIMCODE"
                        % (a.port, a._state))
            self.lauf(Sender(), rufe)
            self.lauf(Sender(tausch=(403, b"{}")), rufe)
        finally:
            logging.getLogger().removeHandler(h)
        for zeile in puffer:
            self.assertNotIn(KEY, zeile)
            self.assertNotIn("GEHEIMCODE", zeile)


class Speichern(unittest.TestCase):

    def test_env_600_und_sofort(self):
        ordner = tempfile.mkdtemp()
        env = os.path.join(ordner, ".env")
        with open(env, "w") as f:
            f.write("DEEPSEEK_API_KEY=alt\n")
        with mock.patch.object(E, "ENV_DATEI", env), \
                mock.patch.dict(os.environ, {}, clear=False):
            A.schluessel_speichern(KEY)
            self.assertEqual(E.lade_env()["OPENROUTER_API_KEY"], KEY)
            self.assertEqual(E.lade_env()["DEEPSEEK_API_KEY"], "alt")
            self.assertEqual(stat.S_IMODE(os.stat(env).st_mode), 0o600)
            import assi_openrouter as O
            self.assertEqual(O.schluessel(), KEY)


class FeldTest(unittest.TestCase):

    def test_knopf_und_ablauf(self):
        ordner = tempfile.mkdtemp()
        env = os.path.join(ordner, ".env")
        with open(env, "w") as f:
            f.write("")
        with mock.patch.object(E, "ENV_DATEI", env), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OPENROUTER_API_KEY", None)
            feld = FA.FeldAnbieter("#90c8f0")
            gesagt = []
            feld.sagen.connect(gesagt.append)
            self.assertEqual(feld.knopf_verbinden.text(),
                             "Mit OpenRouter verbinden")
            self.assertTrue(feld.knopf_aufladen.isHidden())
            with mock.patch.object(FA.QDesktopServices, "openUrl",
                                   return_value=True) as ou:
                feld.verbinden()
                self.assertIn("Zustimmen", gesagt[0])
                self.assertIn("openrouter.ai/auth", ou.call_args[0][0].toString())
                feld.verbinden()
                self.assertIn("läuft schon", gesagt[-1])
            feld._anmeldung.abbrechen()
            feld._anmeldung_fertig.emit(True, "Verbunden, ok", True)
            self.assertIn("Verbunden, ok", gesagt[-1])
            self.assertFalse(feld.knopf_aufladen.isHidden())
            self.assertIsNone(feld._anmeldung)


if __name__ == "__main__":
    unittest.main()
