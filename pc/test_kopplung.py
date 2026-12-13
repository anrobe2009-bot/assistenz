"""Handy koppeln, Version 2: ein Schritt nur am PC, kein Vergleichscode,
Einstellungspaket, Kontaktabgleich in beide Richtungen, keine Geheimnisse
im Log. Das Handy spielt hier ein kleiner Python-Nachbau
(HandyAttrappe) nach docs/KOPPLUNG_PROTOKOLL.md.

Alles laeuft ohne Netz ausserhalb von 127.0.0.1 und ohne echtes Handy:

    QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest test_kopplung
"""

import base64
import copy
import hashlib
import hmac
import json
import logging
import os
import re
import socket
import threading
import time
import unittest
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import assi_kopplung as K
import assi_kopplung_abgleich as AB
import assi_kopplung_liste as LISTE
import assi_telefonbuch as BUCH

_VORWAHL_PATCH = patch.object(BUCH, "ortsvorwahl", lambda: "0221")


def setUpModule():
    # Die Tests rechnen mit einer eingestellten Ortsvorwahl.
    _VORWAHL_PATCH.start()


def tearDownModule():
    _VORWAHL_PATCH.stop()

KENNWORT = "Geh31m!Kennwort-xyz"
OR_KEY = "sk-or-v1-geheimer-schluessel-0815"
GEMINI_KEY = "AIza-gemini-geheim-4711"
FRITZ_PW = "fritz-passwort-streng-geheim"
POSTFACH = {"name": "webseite", "adresse": "info@example.org",
            "server": "imap.example.org", "port": 993,
            "kennwort": KENNWORT, "smtp_server": "smtp.example.org",
            "smtp_port": 465, "aktiv": True}

# Alles, was in einstellungen.json stehen kann. Von den Bloecken
# denker, openrouter und post darf etwas mit, der Rest nie.
EINSTELLUNGEN = {
    "denker": {"anbieter": "OpenRouter Mistral", "ausweich": "Gemini Flash"},
    "openrouter": {"stimme_an": True, "tempo": 1.2,
                   "stimme_modell": "microsoft/mai-voice-2.1-flash",
                   "stimme": "de-DE-Harper:MAI-Voice-2.1-Flash"},
    "post": {"adresse": "info@example.org", "server": "imap.example.org",
             "port": 993, "aktiv": True,
             "konten": [{"name": "webseite"}]},
    "mikrofon": {"name": "PC-Mikrofon", "kennung": "alsa_input.usb"},
    "weckwort": {"art": "frei", "name": "computer"},
    "weckwort_schwelle": 0.65,
    "stimme": {"name": "de-DE-KatjaNeural", "lautstaerke": 85},
    "telefon": {"nachfragen": False},
    "freigaben": {"email": True},
    "fenster": {"x": 3},
    "notruf": {"testnummer": "0123"},
    "audio": {"ausgabegeraet": "hdmi"},
    "name": "Alexa",
}
ENV = {"OPENROUTER_API_KEY": OR_KEY, "GEMINI_API_KEY": GEMINI_KEY,
       "FRITZ_PASSWORT": FRITZ_PW, "SIP_KENNWORT": "sip-geheim",
       "MAIL_KENNWORT_WEBSEITE": KENNWORT, "ZUFALL": "egal"}
ANBIETER = [{"name": "DeepSeek", "schema": "openai",
             "adresse": "https://api.deepseek.com/v1/chat/completions",
             "modell": "deepseek-chat", "schluessel": "DEEPSEEK_API_KEY"}]


class Mitschrift(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.DEBUG)
        self.zeilen = []

    def emit(self, eintrag):
        self.zeilen.append(self.format(eintrag))


def _b64d(text):
    return base64.b64decode(text.encode("ascii"), validate=True)


def _b64e(daten):
    return base64.b64encode(daten).decode("ascii")


class _Zeilen:
    def __init__(self, sock, roh):
        self.sock = sock
        self.puffer = b""
        self.roh = roh

    def lesen(self):
        while b"\n" not in self.puffer:
            try:
                stueck = self.sock.recv(65536)
            except OSError:
                return None
            if not stueck:
                return None
            self.puffer += stueck
            self.roh.append(stueck)
        zeile, _, self.puffer = self.puffer.partition(b"\n")
        return json.loads(zeile)

    def senden(self, nachricht):
        self.sock.sendall(json.dumps(nachricht).encode() + b"\n")


class HandyAttrappe:
    """Die Handy-Seite, so knapp wie moeglich: Suche beantworten,
    Kopplung und Sitzung annehmen, Pakete lesen und beantworten."""

    def __init__(self, kontakte=None, name="Max Handy", geraet=None, *,
                 antwortet=True, abbruch_bei_koppeln=False,
                 trennen_nach_einstellungen=False):
        self.geraet = geraet or uuid.uuid4().hex
        self.name = name
        self.kontakte = [copy.deepcopy(k) for k in (kontakte or [])]
        self.antwortet = antwortet
        self.abbruch_bei_koppeln = abbruch_bei_koppeln
        self.trennen_nach_einstellungen = trennen_nach_einstellungen
        self.koppel = None
        self.pc_name = None
        self.einstellungen = None
        self.empfangen = []
        self.roh = []
        self.fehler = []
        self.sitzungen = 0
        self.stopp = threading.Event()
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind(("127.0.0.1", 0))
        self.udp.settimeout(0.2)
        self.tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.tcp.bind(("127.0.0.1", 0))
        self.tcp.listen(5)
        self.tcp.settimeout(0.2)
        self.udp_port = self.udp.getsockname()[1]
        self.tcp_port = self.tcp.getsockname()[1]
        for ziel in (self._udp_schleife, self._tcp_schleife):
            threading.Thread(target=ziel, daemon=True).start()

    def ziele(self):
        return [("127.0.0.1", self.udp_port)]

    def roh_bytes(self):
        return b"".join(self.roh)

    def schliessen(self):
        self.stopp.set()
        for sock in (self.udp, self.tcp):
            try:
                sock.close()
            except OSError:
                pass

    # ---------------------------------------------- UDP

    def _udp_schleife(self):
        while not self.stopp.is_set():
            try:
                daten, absender = self.udp.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                return
            try:
                frage = json.loads(daten)
            except ValueError:
                continue
            if (not self.antwortet or frage.get("typ") != "suche"
                    or frage.get("dienst") != "assistenz-pc"
                    or frage.get("v") != 2):
                continue
            antwort = {"typ": "hier", "dienst": "assistenz-handy", "v": 2,
                       "port": self.tcp_port, "name": self.name,
                       "geraet": self.geraet}
            try:
                self.udp.sendto(json.dumps(antwort).encode(), absender)
            except OSError:
                pass

    # ---------------------------------------------- TCP

    def _tcp_schleife(self):
        while not self.stopp.is_set():
            try:
                verbindung, _ = self.tcp.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self._bedienen, args=(verbindung,),
                             daemon=True).start()

    def _bedienen(self, verbindung):
        verbindung.settimeout(10)
        zeilen = _Zeilen(verbindung, self.roh)
        try:
            self._sitzung(zeilen)
        except Exception as fehler:      # im Test sichtbar machen
            self.fehler.append("%s: %s" % (type(fehler).__name__, fehler))
        finally:
            try:
                verbindung.close()
            except OSError:
                pass

    def _sitzung(self, zeilen):
        nachricht = zeilen.lesen()
        if nachricht is None:
            return
        if nachricht["typ"] == "koppeln":
            if self.abbruch_bei_koppeln:
                zeilen.senden({"typ": "abbruch", "grund": "fehler"})
                return
            privat = K.schluesselpaar()
            pk_h = K.oeffentlich_der(privat)
            n_h = os.urandom(16)
            pk_pc = _b64d(nachricht["pk"])
            n_pc = _b64d(nachricht["n"])
            geteilt = K.gemeinsam(privat, pk_pc)
            zeilen.senden({"typ": "koppeln_ok", "v": 2, "pk": _b64e(pk_h),
                           "n": _b64e(n_h), "name": self.name,
                           "geraet": self.geraet})
            self.koppel = K.koppelschluessel_ableiten(
                geteilt, K.protokoll_hash(pk_pc, pk_h, n_pc, n_h))
            self.pc_name = nachricht.get("name")
        elif nachricht["typ"] == "sync":
            if self.koppel is None or nachricht["geraet"] != self.geraet:
                zeilen.senden({"typ": "abbruch", "grund": "unbekannt"})
                return
            n_pc = _b64d(nachricht["n"])
            n_h = os.urandom(16)
            zeilen.senden({"typ": "sync_ok", "v": 2, "n": _b64e(n_h)})
        else:
            return
        schluessel = K.sitzungsschluessel(self.koppel, n_pc, n_h)
        self.sitzungen += 1
        z_ein = z_aus = 0
        while True:
            paket = zeilen.lesen()
            if paket is None:
                return
            z_ein += 1
            assert paket["typ"] == "paket" and paket["z"] == z_ein
            klar = K.entschluesseln(
                schluessel, _b64d(paket["nonce"]), _b64d(paket["inhalt"]),
                K.paket_aad(1, z_ein, n_pc, n_h))
            objekt = json.loads(klar)
            self.empfangen.append(objekt)
            antwort = self._antwort(objekt)
            z_aus += 1
            nonce, chiffrat = K.verschluesseln(
                schluessel, json.dumps(antwort).encode(),
                K.paket_aad(2, z_aus, n_pc, n_h))
            zeilen.senden({"typ": "paket", "z": z_aus,
                           "nonce": _b64e(nonce), "inhalt": _b64e(chiffrat)})
            if (self.trennen_nach_einstellungen
                    and objekt["art"] == "einstellungen"):
                return

    def _antwort(self, objekt):
        art = objekt["art"]
        if art == "einstellungen":
            self.einstellungen = objekt
            return {"art": "quittung", "bezug": "einstellungen", "anzahl": 1}
        if art == "kontakte_anfrage":
            return {"art": "kontakte", "v": 2,
                    "kontakte": copy.deepcopy(self.kontakte)}
        if art == "kontakte_ergebnis":
            geaendert = 0
            self.kontakte = [k for k in self.kontakte
                             if isinstance(k, dict) and "id" in k
                             and "nummern" in k]
            for m in objekt["kontakte"]:
                normal = {AB.nummer_normal(n["nummer"],
                                           objekt["ortsvorwahl"])
                          for n in m["nummern"]}
                ziel = None
                for k in self.kontakte:
                    if k["id"] == m["id"]:
                        ziel = k
                        break
                if ziel is None:
                    for k in self.kontakte:
                        if normal & {AB.nummer_normal(
                                n["nummer"], objekt["ortsvorwahl"])
                                for n in k["nummern"]}:
                            ziel = k
                            break
                if ziel is None:
                    self.kontakte.append(copy.deepcopy(m))
                    geaendert += 1
                elif ziel != m:
                    ziel.clear()
                    ziel.update(copy.deepcopy(m))
                    geaendert += 1
            return {"art": "quittung", "bezug": "kontakte_ergebnis",
                    "anzahl": geaendert}
        if art == "hallo":
            return {"art": "quittung", "bezug": "hallo", "anzahl": 0}
        return {"art": "fehler"}


def h_kontakt(kennung, name, nummer, geaendert, art="mobil", notiz=""):
    return {"id": kennung, "name": name,
            "nummern": [{"art": art, "nummer": nummer,
                         "vergleich": AB.nummer_normal(nummer)}],
            "notiz": notiz, "geaendert": geaendert}


# ------------------------------------------------------------ Grundlagen

class SprachantwortTest(unittest.TestCase):
    """Die alte Ja/Nein-Auswertung gibt es noch (assi.py kennt sie),
    sie wird nur nicht mehr gebraucht. Das Verhalten ist unveraendert."""

    def test_antworten(self):
        for text, erwartet in (
            ("Ja.", "ja"),
            ("Nein!", "nein"),
            ("Abbrechen", "nein"),
            ("Stopp.", "nein"),
            ("Code noch mal!", "wiederholen"),
            ("", "unklar"),
            ("0472", "unklar"),
            ("Ja oder Nein", "unklar"),
        ):
            with self.subTest(text=text):
                self.assertEqual(K.sprachantwort(text), erwartet)


class Adressen(unittest.TestCase):

    def test_heimnetz_erlaubt(self):
        for adresse in ("10.0.0.5", "10.255.255.255", "172.16.0.1",
                        "172.31.255.254", "192.168.178.20",
                        "169.254.10.1", "fe80::1", "fe80::1%wlan0",
                        "::ffff:192.168.1.2"):
            self.assertTrue(K.adresse_erlaubt(adresse), adresse)

    def test_alles_andere_abgelehnt(self):
        for adresse in ("127.0.0.1", "8.8.8.8", "172.15.255.255",
                        "172.32.0.1", "192.169.0.1", "100.64.0.1",
                        "0.0.0.0", "255.255.255.255", "::1",
                        "2001:db8::1", "fd00::1", "::ffff:8.8.8.8",
                        "", "kein.rechner", None):
            self.assertFalse(K.adresse_erlaubt(adresse), adresse)


class Verschluesselung(unittest.TestCase):

    def test_ableitung_nach_protokoll(self):
        """Eine zweite Rechnung nur mit hashlib/hmac, genau nach
        Abschnitt 5.3 des Protokolls."""
        z = b"\x01" * 32
        pk_pc, pk_h = b"\x0a" * 91, b"\x0b" * 91
        n_pc, n_h = b"\x03" * 16, b"\x04" * 16

        def laenge(x):
            return len(x).to_bytes(2, "big") + x

        t = hashlib.sha256(b"assistenz-kopplung-v2" + laenge(pk_pc)
                           + laenge(pk_h) + laenge(n_pc)
                           + laenge(n_h)).digest()
        prk = hmac.new(t, z, hashlib.sha256).digest()
        k = hmac.new(prk, b"assistenz-kopplung koppelschluessel\x01",
                     hashlib.sha256).digest()
        s = hmac.new(k, b"assistenz-kopplung sitzung" + laenge(n_pc)
                     + laenge(n_h) + b"\x01", hashlib.sha256).digest()
        self.assertEqual(K.protokoll_hash(pk_pc, pk_h, n_pc, n_h), t)
        self.assertEqual(K.koppelschluessel_ableiten(z, t), k)
        self.assertEqual(K.sitzungsschluessel(k, n_pc, n_h), s)
        self.assertEqual(K.paket_aad(2, 7, n_pc, n_h),
                         b"\x02\x00\x00\x00\x07" + n_pc + n_h)

    def test_beide_seiten_gleicher_schluessel(self):
        a, b = K.schluesselpaar(), K.schluesselpaar()
        pa, pb = K.oeffentlich_der(a), K.oeffentlich_der(b)
        n_pc, n_h = os.urandom(16), os.urandom(16)
        t = K.protokoll_hash(pa, pb, n_pc, n_h)
        ka = K.koppelschluessel_ableiten(K.gemeinsam(a, pb), t)
        kb = K.koppelschluessel_ableiten(K.gemeinsam(b, pa), t)
        self.assertEqual(ka, kb)
        self.assertEqual(len(ka), 32)

    def test_rundlauf_und_falsche_aad(self):
        schluessel = bytes(range(32))
        aad = b"\x02" * 32
        klar = json.dumps({"kennwort": KENNWORT}).encode()
        nonce, chiffrat = K.verschluesseln(schluessel, klar, aad)
        self.assertEqual(len(nonce), 12)
        self.assertNotIn(KENNWORT.encode(), chiffrat)
        self.assertEqual(K.entschluesseln(schluessel, nonce, chiffrat, aad),
                         klar)
        with self.assertRaises(Exception):
            K.entschluesseln(schluessel, nonce, chiffrat, b"b")

    def test_kein_vergleichscode_mehr(self):
        self.assertFalse(hasattr(K, "schluessel_ableiten"))
        self.assertEqual(K.ansage("vergleich", {"code": "0472"}), "")
        self.assertFalse(K.Kopplung(lambda *a: None).entscheiden(True))


class Pakete(unittest.TestCase):
    """Zaehler und Richtung der Pakete (Wiedereinspielung)."""

    def setUp(self):
        self.a, self.b = socket.socketpair()
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.s = bytes(range(32))
        self.n_pc, self.n_h = b"\x03" * 16, b"\x04" * 16
        self.sitzung = K.Sitzung(K._Leitung(self.a, time.monotonic),
                                 self.s, self.n_pc, self.n_h,
                                 time.monotonic, lesen_sek=2)

    def schicken(self, zaehler, richtung=2, objekt=None, z_feld=None):
        nonce, chiffrat = K.verschluesseln(
            self.s, json.dumps(objekt or {"art": "x"}).encode(),
            K.paket_aad(richtung, zaehler, self.n_pc, self.n_h))
        self.b.sendall(json.dumps({
            "typ": "paket", "z": zaehler if z_feld is None else z_feld,
            "nonce": _b64e(nonce), "inhalt": _b64e(chiffrat)}).encode()
            + b"\n")

    def test_gueltiges_paket(self):
        self.assertFalse(self.sitzung.bestaetigt)
        self.schicken(1)
        self.assertEqual(self.sitzung.lesen(), {"art": "x"})
        self.assertTrue(self.sitzung.bestaetigt)
        self.schicken(2)
        self.assertEqual(self.sitzung.lesen(), {"art": "x"})

    def test_falscher_zaehler(self):
        self.schicken(2)
        with self.assertRaises(K.Abbruch):
            self.sitzung.lesen()
        self.assertFalse(self.sitzung.bestaetigt)

    def test_wiedereinspielung(self):
        self.schicken(1)
        self.sitzung.lesen()
        self.schicken(1)
        with self.assertRaises(K.Abbruch):
            self.sitzung.lesen()

    def test_falsche_richtung(self):
        self.schicken(1, richtung=1)
        with self.assertRaises(K.Abbruch):
            self.sitzung.lesen()

    def test_zaehler_im_feld_ohne_passende_aad(self):
        self.schicken(1, z_feld=1)
        self.sitzung.lesen()
        self.schicken(2, z_feld=3)
        with self.assertRaises(K.Abbruch):
            self.sitzung.lesen()


# ------------------------------------------------------------ Einstellungspaket

class Einstellungspaket(unittest.TestCase):

    def paket(self, **kw):
        werte = dict(einstellungen=EINSTELLUNGEN, env=ENV,
                     postfaecher=[POSTFACH], anbieter=ANBIETER,
                     openrouter_schluessel=OR_KEY)
        werte.update(kw)
        return AB.einstellungspaket(**werte)

    def test_enthaelt_openrouter_und_postfaecher(self):
        paket = self.paket()
        self.assertEqual(paket["art"], "einstellungen")
        self.assertEqual(paket["v"], 2)
        self.assertEqual(paket["einstellungen"]["openrouter"],
                         EINSTELLUNGEN["openrouter"])
        self.assertEqual(paket["einstellungen"]["denker"],
                         EINSTELLUNGEN["denker"])
        self.assertEqual(paket["schluessel"]["OPENROUTER_API_KEY"], OR_KEY)
        self.assertEqual(paket["schluessel"]["GEMINI_API_KEY"], GEMINI_KEY)
        self.assertEqual(paket["postfaecher"], [POSTFACH])
        self.assertEqual(paket["postfaecher"][0]["kennwort"], KENNWORT)
        self.assertEqual(paket["anbieter_liste"], ANBIETER)

    def test_post_nur_die_genannten_unterschluessel(self):
        post = self.paket()["einstellungen"]["post"]
        self.assertEqual(set(post), {"adresse", "server", "port", "aktiv"})

    def test_nur_pc_einstellungen_fehlen(self):
        paket = self.paket()
        for name in LISTE.NIE_UEBERTRAGEN_EINSTELLUNGEN:
            self.assertNotIn(name, paket["einstellungen"], name)
        self.assertLessEqual(set(paket["einstellungen"]),
                             set(LISTE.UEBERTRAGEN_EINSTELLUNGEN))
        for name in ("FRITZ_PASSWORT", "SIP_KENNWORT", "ZUFALL",
                     "MAIL_KENNWORT_WEBSEITE"):
            self.assertNotIn(name, paket["schluessel"], name)
        text = json.dumps(paket)
        self.assertNotIn(FRITZ_PW, text)
        self.assertNotIn("PC-Mikrofon", text)
        self.assertNotIn("computer", text)

    def test_nur_eigene_schluessel_bleiben_aussen(self):
        # Nur-Handy-Einstellungen kennt der PC nicht und schickt sie nie.
        for name in LISTE.NUR_HANDY:
            self.assertNotIn(name, LISTE.UEBERTRAGEN_EINSTELLUNGEN)

    def test_anbieter_schluessel_aus_der_anbieterliste(self):
        env = dict(ENV, DEEPSEEK_API_KEY="ds-geheim")
        paket = self.paket(env=env)
        self.assertEqual(paket["schluessel"]["DEEPSEEK_API_KEY"],
                         "ds-geheim")
        # Ohne Eintrag in der Liste kein Schluessel dieses Namens.
        paket = self.paket(env=dict(ENV, ANDERER_API_KEY="x"))
        self.assertNotIn("ANDERER_API_KEY", paket["schluessel"])

    def test_leere_schluessel_fehlen(self):
        paket = self.paket(env={"GEMINI_API_KEY": "  "},
                           openrouter_schluessel="")
        self.assertEqual(paket["schluessel"], {})

    def test_ohne_postfaecher_ist_das_paket_trotzdem_gueltig(self):
        paket = self.paket(postfaecher=[])
        self.assertEqual(paket["postfaecher"], [])

    def test_aenderung_am_paket_laesst_die_quelle_unberuehrt(self):
        paket = self.paket()
        paket["einstellungen"]["denker"]["anbieter"] = "X"
        self.assertEqual(EINSTELLUNGEN["denker"]["anbieter"],
                         "OpenRouter Mistral")


# ------------------------------------------------------------ Kontakte

class Nummern(unittest.TestCase):

    def test_beispiele_aus_dem_protokoll(self):
        for roh, erwartet in (
            ("+49 2238 1407593", "022381407593"),
            ("0049 2238 1407593", "022381407593"),
            ("02238 1407593", "022381407593"),
            ("+49 (0)221 5433300", "02215433300"),
            ("5433300", "02215433300"),
            ("0221/5433300", "02215433300"),
            ("+43 1 2345", "+4312345"),
            ("0043 1 2345", "+4312345"),
            ("610", "610"),
            ("**620", "**620"),
            ("", ""),
            ("abc", ""),
        ):
            with self.subTest(roh=roh):
                self.assertEqual(AB.nummer_normal(roh, "0221"), erwartet)

    def test_ortsvorwahl_kommt_aus_der_nachricht(self):
        self.assertEqual(AB.nummer_normal("123456", "030"), "030123456")

    def test_kontakt_wird_bereinigt(self):
        k = AB.kontakt_pruefen({
            "id": "h-1", "name": "  Anna   Maier ",
            "nummern": [{"art": "mobil", "nummer": "0171 / 111 11 11"},
                        {"art": "x" * 50, "nummer": "+49 171 1111111"},
                        "kein objekt", {"nummer": ""}],
            "geaendert": 5})
        self.assertEqual(k["name"], "Anna Maier")
        self.assertEqual(len(k["nummern"]), 1)       # gleiche Nummer
        self.assertEqual(k["nummern"][0]["nummer"], "01711111111")
        self.assertEqual(k["nummern"][0]["vergleich"], "01711111111")
        self.assertEqual(k["geaendert"], 5)

    def test_unbrauchbares_faellt_weg(self):
        for roh in (None, "x", {}, {"name": "A"},
                    {"name": "A", "nummern": []},
                    {"name": "A", "nummern": [{"nummer": "abc"}]}):
            self.assertIsNone(AB.kontakt_pruefen(roh), roh)
        k = AB.kontakt_pruefen({"id": "böse id", "name": "",
                                "nummern": [{"nummer": "0171 111"}],
                                "geaendert": "morgen"})
        self.assertEqual(k["id"], "")
        self.assertEqual(k["name"], "0171111")
        self.assertEqual(k["geaendert"], 0)
        self.assertEqual(AB.kontakte_pruefen("keine liste"), [])


def pc_k(kennung, name, nummer, geaendert, art="mobil"):
    return h_kontakt(kennung, name, nummer, geaendert, art)


class Zusammenfuehren(unittest.TestCase):

    def test_jede_seite_uebernimmt_was_ihr_fehlt(self):
        pc = [pc_k("a" * 32, "Anna", "0171 1111111", 1000)]
        handy = [h_kontakt("h-2", "Berta", "0172 2222222", 1000)]
        ergebnis, bericht = AB.zusammenfuehren(pc, handy)
        self.assertEqual({k["name"] for k in ergebnis}, {"Anna", "Berta"})
        self.assertEqual(bericht["neu"], 1)
        # Die PC-Kennung bleibt, die des Handys bleibt, wenn sie frei ist.
        self.assertEqual({k["id"] for k in ergebnis}, {"a" * 32, "h-2"})

    def test_gleiche_nummer_ist_derselbe_kontakt(self):
        pc = [pc_k("a" * 32, "Anna", "0171 1111111", 1000)]
        handy = [h_kontakt("h-1", "Anna", "+49 171 1111111", 1000)]
        ergebnis, bericht = AB.zusammenfuehren(pc, handy)
        self.assertEqual(len(ergebnis), 1)
        self.assertEqual(bericht["gleich"], 1)
        self.assertEqual(ergebnis[0]["id"], "a" * 32)

    def test_gleiche_kennung_ist_derselbe_kontakt(self):
        pc = [pc_k("k" * 32, "Anna", "0171 1111111", 1000)]
        handy = [h_kontakt("k" * 32, "Anna Maier", "0173 3333333", 2000)]
        ergebnis, _ = AB.zusammenfuehren(pc, handy)
        self.assertEqual(len(ergebnis), 1)
        self.assertEqual(ergebnis[0]["name"], "Anna Maier")
        # Ganz uebernommen, keine Mischung der Nummern.
        self.assertEqual([n["vergleich"] for n in ergebnis[0]["nummern"]],
                         ["01733333333"])

    def test_konflikt_neuere_aenderung_gewinnt(self):
        for pc_zeit, handy_zeit, sieger in (
                (1000, 2000, "vom Handy"),
                (3000, 2000, "vom PC"),
                (2000, 2000, "vom PC")):          # Gleichstand: PC
            with self.subTest(pc=pc_zeit, handy=handy_zeit):
                pc = [pc_k("a" * 32, "vom PC", "0171 1111111", pc_zeit)]
                handy = [h_kontakt("h-1", "vom Handy", "0171 1111111",
                                   handy_zeit)]
                ergebnis, _ = AB.zusammenfuehren(pc, handy)
                self.assertEqual(len(ergebnis), 1)
                self.assertEqual(ergebnis[0]["name"], sieger)
                self.assertEqual(ergebnis[0]["id"], "a" * 32)

    def test_nie_still_loeschen(self):
        pc = [pc_k("a" * 32, "Anna", "0171 1111111", 1000),
              pc_k("b" * 32, "Berta", "0172 2222222", 1000)]
        ergebnis, _ = AB.zusammenfuehren(pc, [])
        self.assertEqual(len(ergebnis), 2)
        handy = [h_kontakt("h-3", "Carla", "0173 3333333", 1000)]
        ergebnis, _ = AB.zusammenfuehren(pc, handy)
        self.assertEqual({k["name"] for k in ergebnis},
                         {"Anna", "Berta", "Carla"})
        ergebnis, _ = AB.zusammenfuehren([], handy)
        self.assertEqual([k["name"] for k in ergebnis], ["Carla"])

    def test_zweimal_zusammenfuehren_aendert_nichts(self):
        pc = [pc_k("a" * 32, "Anna", "0171 1111111", 1000)]
        handy = [h_kontakt("h-2", "Berta", "0172 2222222", 1500),
                 h_kontakt("h-1", "Anna M", "0171 1111111", 2000)]
        erstes, _ = AB.zusammenfuehren(pc, handy)
        zweites, bericht = AB.zusammenfuehren(erstes, handy)
        self.assertEqual(erstes, zweites)
        self.assertEqual(bericht["neu"], 0)

    def test_handy_kennung_schon_vergeben(self):
        pc = [pc_k("h-1", "Anna", "0171 1111111", 1000)]
        handy = [h_kontakt("h-1", "Berta", "0172 2222222", 1000)]
        # Gleiche Kennung gilt als dieselbe Person (7.3) und der
        # Konflikt wird nach Zeit entschieden.
        ergebnis, _ = AB.zusammenfuehren(pc, handy)
        self.assertEqual(len(ergebnis), 1)


class Grundlage(unittest.TestCase):

    def setUp(self):
        ordner = self.enterContext(TemporaryDirectory())
        self.ordner = Path(ordner)
        self.enterContext(patch.object(K, "datenordner",
                                       return_value=ordner))
        self.buchpfad = self.ordner / "telefonbuch.json"
        self.enterContext(patch.object(BUCH, "DATEI", str(self.buchpfad)))
        self.statuspfad = self.ordner / "handy_kopplung.json"
        self.schluesselpfad = self.ordner / "handy_schluessel.json"
        self.ereignisse = []
        self.ende = threading.Event()
        self.log = Mitschrift()
        wurzel = logging.getLogger()
        self.addCleanup(wurzel.setLevel, wurzel.level)
        wurzel.addHandler(self.log)
        wurzel.setLevel(logging.DEBUG)
        self.addCleanup(wurzel.removeHandler, self.log)
        # Das Paket kommt aus festen Werten statt aus dem PC.
        self.paket = AB.einstellungspaket(
            einstellungen=EINSTELLUNGEN, env=ENV, postfaecher=[POSTFACH],
            anbieter=ANBIETER, openrouter_schluessel=OR_KEY)
        self.enterContext(patch.object(
            AB, "einstellungspaket",
            side_effect=lambda *a, **k: copy.deepcopy(self.paket)))

    # ---- Hilfen

    def melden(self, art, daten):
        self.ereignisse.append((art, dict(daten)))
        if art == "ende":
            self.ende.set()

    def handy(self, **kw):
        handy = HandyAttrappe(**kw)
        self.addCleanup(handy.schliessen)
        return handy

    def kopplung(self, handy, **kw):
        werte = dict(ziele=handy.ziele(), suche_sek=5, lesen_sek=5,
                     erlaubt=lambda adresse: True, rechnername="Test-PC")
        werte.update(kw)
        k = K.Kopplung(self.melden, AB.sitzung_abgleichen, **werte)
        self.addCleanup(k.stoppen)
        return k

    def koppeln(self, handy, **kw):
        """Koppelt und gibt den Endegrund zurueck."""
        self.ende.clear()
        self.ereignisse.clear()
        k = self.kopplung(handy, **kw)
        self.assertTrue(k.starten())
        self.assertTrue(self.ende.wait(20), "kein Ende gemeldet")
        enden = [d for a, d in self.ereignisse if a == "ende"]
        self.assertEqual(len(enden), 1, "Ende nicht genau einmal")
        return enden[0]

    def buch_schreiben(self, eintraege):
        daten = {"eintraege": [], "stand": "2026-01-01T00:00:00"}
        for e in eintraege:
            eintrag = {"name": e["name"], "quelle": "test",
                       "notiz": e.get("notiz", ""),
                       "id": e.get("id") or uuid.uuid4().hex,
                       "geaendert": e.get("geaendert", 1000),
                       "nummern": [
                           {"art": n.get("art", "mobil"),
                            "nummer": n["nummer"],
                            "vergleich": BUCH.vergleichsform(n["nummer"])}
                           for n in e["nummern"]]}
            eintrag["sig"] = BUCH._signatur(eintrag)
            daten["eintraege"].append(eintrag)
        self.buchpfad.write_text(json.dumps(daten), encoding="utf-8")

    def buch_lesen(self):
        return json.loads(self.buchpfad.read_text(encoding="utf-8"))[
            "eintraege"]


# ------------------------------------------------------------ Kopplung

class Kopplungsablauf(Grundlage):

    def test_ein_schritt_ohne_code_und_ohne_ja(self):
        handy = self.handy()
        grund = self.koppeln(handy)
        self.assertEqual(grund, {"grund": "verbunden",
                                 "name": "Max Handy"})
        arten = [a for a, _ in self.ereignisse]
        self.assertEqual(arten, ["start", "ende"])      # nichts dazwischen
        # Das Handy hat nichts bedient: Es hat die Pakete einfach gelesen.
        self.assertEqual(handy.pc_name, "Test-PC")
        self.assertEqual(handy.fehler, [])
        self.assertEqual(handy.einstellungen["art"], "einstellungen")

    def test_ansagen_sind_kurz(self):
        self.assertEqual(K.ansage("start"), "Handy wird verbunden.")
        self.assertEqual(K.ansage("ende", {"grund": "verbunden"}),
                         "Handy verbunden.")
        for grund in ("nicht_gefunden", "fehler"):
            self.assertEqual(K.ansage("ende", {"grund": grund}),
                             "Handy nicht gefunden.")
        self.assertEqual(K.ansage("ende", {"grund": "abbruch"}), "")

    def test_beide_seiten_haben_denselben_koppelschluessel(self):
        handy = self.handy()
        self.koppeln(handy)
        gespeichert = K.kopplung_laden()
        self.assertEqual(gespeichert, (handy.geraet, handy.koppel))

    def test_status_und_anzeige(self):
        handy = self.handy(name="  Max   Handy ")
        self.koppeln(handy)
        daten = json.loads(self.statuspfad.read_text(encoding="utf-8"))
        self.assertEqual(set(daten), {"name", "geraet", "zeitpunkt"})
        self.assertEqual(daten["name"], "Max Handy")
        self.assertEqual(daten["geraet"], handy.geraet)
        self.assertNotIn("schluessel", daten)
        self.assertEqual(K.verbindungstext(), "Verbunden mit Max Handy.")
        if os.name == "posix":
            modus = os.stat(self.schluesselpfad).st_mode & 0o777
            self.assertEqual(modus & 0o077, 0, "Schluesseldatei offen")

    def test_einstellungspaket_kommt_vollstaendig_an(self):
        handy = self.handy()
        self.koppeln(handy)
        paket = handy.einstellungen
        self.assertEqual(paket["einstellungen"]["openrouter"],
                         EINSTELLUNGEN["openrouter"])
        self.assertEqual(paket["schluessel"]["OPENROUTER_API_KEY"], OR_KEY)
        self.assertEqual(paket["postfaecher"], [POSTFACH])
        for name in LISTE.NIE_UEBERTRAGEN_EINSTELLUNGEN:
            self.assertNotIn(name, paket["einstellungen"])
        self.assertNotIn("FRITZ_PASSWORT", paket["schluessel"])

    def test_ohne_postfach_geht_es_auch(self):
        self.paket["postfaecher"] = []
        handy = self.handy()
        self.assertEqual(self.koppeln(handy)["grund"], "verbunden")
        self.assertEqual(handy.einstellungen["postfaecher"], [])

    def test_handy_nicht_gefunden(self):
        handy = self.handy(antwortet=False)
        grund = self.koppeln(handy, suche_sek=1.0)
        self.assertEqual(grund, {"grund": "nicht_gefunden"})
        self.assertFalse(self.statuspfad.exists())
        self.assertFalse(self.schluesselpfad.exists())
        self.assertEqual(K.verbindungstext(), "")
        self.assertEqual(handy.sitzungen, 0)

    def test_antwort_von_fremder_adresse_zaehlt_nicht(self):
        handy = self.handy()
        # Ohne Test-Ausnahme: 127.0.0.1 ist kein Heimnetz.
        grund = self.koppeln(handy, suche_sek=1.0,
                             erlaubt=K.adresse_erlaubt)
        self.assertEqual(grund["grund"], "nicht_gefunden")
        self.assertEqual(handy.sitzungen, 0)
        self.assertFalse(self.schluesselpfad.exists())

    def test_handy_bricht_beim_koppeln_ab(self):
        handy = self.handy(abbruch_bei_koppeln=True)
        self.assertEqual(self.koppeln(handy)["grund"], "nicht_gefunden")
        self.assertFalse(self.schluesselpfad.exists())
        self.assertEqual(K.verbindungstext(), "")

    def test_abbruch_nach_dem_ersten_paket_laesst_die_kopplung_gelten(self):
        handy = self.handy(trennen_nach_einstellungen=True)
        self.assertEqual(self.koppeln(handy)["grund"], "verbunden")
        self.assertEqual(K.kopplung_laden()[0], handy.geraet)

    def test_zweite_kopplung_ersetzt_die_erste(self):
        erstes, zweites = self.handy(), self.handy(name="Neues Handy")
        self.koppeln(erstes)
        self.koppeln(zweites)
        self.assertEqual(K.kopplung_laden()[0], zweites.geraet)
        self.assertEqual(K.verbindungstext(), "Verbunden mit Neues Handy.")

    def test_stoppen_beendet_still(self):
        handy = self.handy(antwortet=False)
        self.ende.clear()
        k = self.kopplung(handy, suche_sek=30)
        k.starten()
        k.stoppen()
        self.assertTrue(self.ende.wait(5))
        self.assertEqual(k.ende(), "abbruch")
        self.assertEqual(K.ansage("ende", {"grund": k.ende()}), "")

    def test_zweiter_start_derselben_kopplung_gilt_nicht(self):
        handy = self.handy(antwortet=False)
        k = self.kopplung(handy, suche_sek=1.0)
        self.assertTrue(k.starten())
        self.assertFalse(k.starten())
        self.assertTrue(self.ende.wait(10))

    def test_ohne_handy_stoert_nichts(self):
        # Die Kopplung ist optional: ohne Kopplung kein Zustand, keine
        # Dateien, kein Netz, kein Faden.
        self.assertIsNone(K.kopplung_laden())
        self.assertEqual(K.verbindungstext(), "")
        ab = AB.Abgleich(ziele=[("127.0.0.1", 9)], suche_sek=0.2)
        self.assertFalse(ab.takt())
        self.assertEqual(ab.lauf(), "kein_handy")
        self.assertFalse(ab.laeuft())
        self.assertEqual(list(self.ordner.iterdir()), [])

    def test_vergessen(self):
        self.koppeln(self.handy())
        K.kopplung_loeschen()
        self.assertIsNone(K.kopplung_laden())
        self.assertEqual(K.verbindungstext(), "")


# ------------------------------------------------------------ Kontakte im Ablauf

class KontaktabgleichImAblauf(Grundlage):

    def test_beim_koppeln_in_beide_richtungen(self):
        self.buch_schreiben([
            {"name": "Anna", "id": "a" * 32,
             "nummern": [{"nummer": "0171 1111111"}]},
            {"name": "Nur am PC", "id": "b" * 32,
             "nummern": [{"nummer": "0221 5433300", "art": "festnetz"}]}])
        handy = self.handy(kontakte=[
            h_kontakt("h-1", "Anna", "+49 171 1111111", 1000),
            h_kontakt("h-9", "Nur am Handy", "0176 9999999", 5000),
            h_kontakt("h-8", "Noch einer", "0176 8888888", 5000)])
        self.assertEqual(self.koppeln(handy)["grund"], "verbunden")
        # PC hat uebernommen, was ihm fehlte.
        namen = {e["name"] for e in self.buch_lesen()}
        self.assertEqual(namen, {"Anna", "Nur am PC", "Nur am Handy",
                                 "Noch einer"})
        neu = [e for e in self.buch_lesen() if e["name"] == "Nur am Handy"]
        self.assertEqual(neu[0]["quelle"], "handy")
        self.assertEqual(neu[0]["geaendert"], 5000)
        self.assertEqual(neu[0]["nummern"][0]["nummer"], "01769999999")
        self.assertEqual(neu[0]["nummern"][0]["vergleich"], "01769999999")
        # Das Handy hat uebernommen, was ihm fehlte, mit PC-Kennung.
        namen_handy = {k["name"] for k in handy.kontakte}
        self.assertEqual(namen_handy, {"Anna", "Nur am PC", "Nur am Handy",
                                       "Noch einer"})
        pc_kontakt = [k for k in handy.kontakte if k["name"] == "Nur am PC"]
        self.assertEqual(pc_kontakt[0]["id"], "b" * 32)
        # Anna ist ein Kontakt geblieben (gleiche Nummer), nicht zwei.
        self.assertEqual(
            len([k for k in handy.kontakte if k["name"] == "Anna"]), 1)
        arten = [p["art"] for p in handy.empfangen]
        self.assertEqual(arten, ["einstellungen", "kontakte_anfrage",
                                 "kontakte_ergebnis"])

    def test_konflikt_neuere_aenderung_gewinnt_im_ablauf(self):
        self.buch_schreiben([
            {"name": "Alt am PC", "id": "a" * 32, "geaendert": 1000,
             "nummern": [{"nummer": "0171 1111111"}]},
            {"name": "Neu am PC", "id": "b" * 32, "geaendert": 9000,
             "nummern": [{"nummer": "0172 2222222"}]}])
        handy = self.handy(kontakte=[
            h_kontakt("h-1", "Neu am Handy", "0171 1111111", 4000),
            h_kontakt("h-2", "Alt am Handy", "0172 2222222", 2000)])
        self.koppeln(handy)
        am_pc = {e["id"]: e["name"] for e in self.buch_lesen()}
        self.assertEqual(am_pc["a" * 32], "Neu am Handy")   # Handy neuer
        self.assertEqual(am_pc["b" * 32], "Neu am PC")      # PC neuer
        am_handy = {k["id"]: k["name"] for k in handy.kontakte}
        self.assertEqual(am_handy["a" * 32], "Neu am Handy")
        self.assertEqual(am_handy["b" * 32], "Neu am PC")
        self.assertEqual(len(handy.kontakte), 2)
        self.assertEqual(len(am_pc), 2)

    def test_nichts_geht_verloren(self):
        self.buch_schreiben([
            {"name": "Nur PC", "nummern": [{"nummer": "0171 1111111"}]}])
        handy = self.handy(kontakte=[
            h_kontakt("h-1", "Nur Handy", "0172 2222222", 1000)])
        self.koppeln(handy)
        # Ein Kontakt verschwindet am Handy: Er kommt beim naechsten
        # Abgleich zurueck, statt am PC zu verschwinden.
        handy.kontakte = [k for k in handy.kontakte
                          if k["name"] != "Nur PC"]
        ab = AB.Abgleich(ziele=handy.ziele(), suche_sek=3, intervall=0,
                         erlaubt=lambda a: True)
        self.assertEqual(ab.lauf(), "fertig")
        self.assertEqual(
            {e["name"] for e in self.buch_lesen()}, {"Nur PC", "Nur Handy"})
        self.assertEqual({k["name"] for k in handy.kontakte},
                         {"Nur PC", "Nur Handy"})

    def test_ohne_kontakte_am_handy(self):
        self.buch_schreiben([
            {"name": "Anna", "nummern": [{"nummer": "0171 1111111"}]}])
        handy = self.handy()
        self.assertEqual(self.koppeln(handy)["grund"], "verbunden")
        self.assertEqual([k["name"] for k in handy.kontakte], ["Anna"])

    def test_handy_ohne_berechtigung_ist_kein_fehler(self):
        # Antwortet das Handy mit Unsinn statt einer Kontaktliste, bleibt
        # die Kopplung bestehen und der PC-Bestand unberuehrt.
        self.buch_schreiben([
            {"name": "Anna", "nummern": [{"nummer": "0171 1111111"}]}])
        handy = self.handy(kontakte=[{"kaputt": True}, "x", None])
        self.assertEqual(self.koppeln(handy)["grund"], "verbunden")
        self.assertEqual([e["name"] for e in self.buch_lesen()], ["Anna"])

    def test_schreiben_ist_idempotent(self):
        self.buch_schreiben([
            {"name": "Anna", "nummern": [{"nummer": "0171 1111111"}]}])
        handy = [h_kontakt("h-1", "Berta", "0172 2222222", 3000)]
        pc = AB.kontakte_lesen()
        zusammen, _ = AB.zusammenfuehren(pc, handy)
        self.assertEqual(AB.kontakte_schreiben(zusammen), 1)
        self.assertEqual(AB.kontakte_schreiben(zusammen), 0)
        pc = AB.kontakte_lesen()
        zusammen, bericht = AB.zusammenfuehren(pc, handy)
        self.assertEqual(bericht["neu"], 0)
        self.assertEqual(AB.kontakte_schreiben(zusammen), 0)

    def test_format_der_telefonbuchdatei_bleibt(self):
        self.buch_schreiben([
            {"name": "Anna", "nummern": [{"nummer": "0171 1111111"}]}])
        zusammen, _ = AB.zusammenfuehren(
            AB.kontakte_lesen(),
            [h_kontakt("h-1", "Berta", "0172 2222222", 3000)])
        AB.kontakte_schreiben(zusammen)
        daten = json.loads(self.buchpfad.read_text(encoding="utf-8"))
        self.assertIn("eintraege", daten)
        for e in daten["eintraege"]:
            self.assertLessEqual({"name", "nummern", "quelle", "notiz"},
                                 set(e))
            for n in e["nummern"]:
                self.assertEqual(set(n), {"art", "nummer", "vergleich"})
        # Der Rest des Programms findet Berta wie sonst auch.
        self.assertEqual(BUCH.name_zu_nummer("0172 2222222"), "Berta")


# ------------------------------------------------------------ Abgleich

class Abgleichlauf(Grundlage):

    def gekoppelt(self, **kw):
        handy = self.handy(**kw)
        self.assertEqual(self.koppeln(handy)["grund"], "verbunden")
        handy.empfangen.clear()
        return handy

    def abgleich(self, handy, **kw):
        werte = dict(ziele=handy.ziele(), suche_sek=2,
                     erlaubt=lambda adresse: True, intervall=10 ** 9)
        werte.update(kw)
        return AB.Abgleich(**werte)

    def test_ohne_aenderung_nichts_zu_tun_und_kein_netz(self):
        handy = self.gekoppelt()
        sitzungen = handy.sitzungen
        ab = self.abgleich(handy)
        self.assertEqual(ab.lauf(), "nichts_zu_tun")
        self.assertEqual(handy.sitzungen, sitzungen)
        self.assertEqual(handy.empfangen, [])

    def test_aenderung_einstellungen_wird_gesendet(self):
        handy = self.gekoppelt()
        self.paket["einstellungen"]["denker"]["anbieter"] = "DeepSeek"
        self.assertEqual(self.abgleich(handy).lauf(), "fertig")
        arten = [p["art"] for p in handy.empfangen]
        self.assertEqual(arten, ["einstellungen", "kontakte_anfrage",
                                 "kontakte_ergebnis"])
        self.assertEqual(
            handy.einstellungen["einstellungen"]["denker"]["anbieter"],
            "DeepSeek")
        # Danach ist wieder Ruhe.
        sitzungen = handy.sitzungen
        self.assertEqual(self.abgleich(handy).lauf(), "nichts_zu_tun")
        self.assertEqual(handy.sitzungen, sitzungen)

    def test_neuer_schluessel_wird_gesendet(self):
        handy = self.gekoppelt()
        self.paket["schluessel"]["OPENROUTER_API_KEY"] = "sk-or-neu-4242"
        self.assertEqual(self.abgleich(handy).lauf(), "fertig")
        self.assertEqual(
            handy.einstellungen["schluessel"]["OPENROUTER_API_KEY"],
            "sk-or-neu-4242")

    def test_neues_postfach_wird_gesendet(self):
        handy = self.gekoppelt()
        zweites = dict(POSTFACH, name="privat", adresse="ich@example.org")
        self.paket["postfaecher"].append(zweites)
        self.assertEqual(self.abgleich(handy).lauf(), "fertig")
        self.assertEqual(
            [p["name"] for p in handy.einstellungen["postfaecher"]],
            ["webseite", "privat"])

    def test_aenderung_am_telefonbuch_sendet_nur_kontakte(self):
        handy = self.gekoppelt()
        self.buch_schreiben([
            {"name": "Neu", "nummern": [{"nummer": "0171 1111111"}]}])
        self.assertEqual(self.abgleich(handy).lauf(), "fertig")
        arten = [p["art"] for p in handy.empfangen]
        self.assertEqual(arten, ["kontakte_anfrage", "kontakte_ergebnis"])
        self.assertEqual([k["name"] for k in handy.kontakte], ["Neu"])

    def test_kontakt_vom_handy_kommt_beim_naechsten_abgleich(self):
        handy = self.gekoppelt()
        handy.kontakte.append(
            h_kontakt("h-7", "Spaet am Handy", "0175 5555555", 7000))
        # Am PC hat sich nichts geaendert: erst das Intervall holt es.
        self.assertEqual(self.abgleich(handy).lauf(), "nichts_zu_tun")
        ab = self.abgleich(handy, intervall=0)
        self.assertEqual(ab.lauf(), "fertig")
        self.assertIn("Spaet am Handy",
                      {e["name"] for e in self.buch_lesen()})

    def test_intervall_loest_auch_ohne_aenderung_aus(self):
        handy = self.gekoppelt()
        ab = self.abgleich(handy, intervall=0)
        self.assertEqual(ab.lauf(), "fertig")
        arten = [p["art"] for p in handy.empfangen]
        self.assertEqual(arten[0], "einstellungen")

    def test_intervall_ist_drei_stunden(self):
        self.assertEqual(LISTE.ABGLEICH_INTERVALL_SEK, 3 * 60 * 60)
        self.assertEqual(AB.INTERVALL_SEK, 3 * 60 * 60)

    def test_nicht_erreichbar_ist_still(self):
        handy = self.gekoppelt()
        self.paket["einstellungen"]["denker"]["anbieter"] = "DeepSeek"
        handy.schliessen()
        ab = self.abgleich(handy, suche_sek=0.5)
        vorher = list(self.ereignisse)
        self.assertEqual(ab.lauf(), "nicht_erreichbar")
        self.assertEqual(self.ereignisse, vorher)      # keine Ansage
        self.assertIsNotNone(K.kopplung_laden())        # bleibt gekoppelt

    def test_fremdes_handy_zaehlt_nicht(self):
        gekoppelt = self.gekoppelt()
        fremd = self.handy()                  # andere Kennung, gleiche Port-Welt
        self.paket["einstellungen"]["denker"]["anbieter"] = "DeepSeek"
        gekoppelt.schliessen()
        ab = self.abgleich(fremd, suche_sek=0.8)
        self.assertEqual(ab.lauf(), "nicht_erreichbar")
        self.assertEqual(fremd.sitzungen, 0)

    def test_takt_startet_faden_nur_bei_bedarf(self):
        handy = self.gekoppelt()
        stand = {"wert": 1}
        ab = self.abgleich(handy, stand_pruefen=lambda: stand["wert"])
        # Der erste Takt prueft einmal (Start des Programms), ohne Netz.
        self.assertTrue(ab.takt())
        ab._faden.join(10)
        self.assertEqual(ab.letztes, "nichts_zu_tun")
        self.assertFalse(ab.takt())               # nichts geaendert
        # Eine Aenderung am PC stoesst den Abgleich an.
        self.paket["einstellungen"]["denker"]["anbieter"] = "DeepSeek"
        stand["wert"] = 2
        self.assertTrue(ab.takt())
        ab._faden.join(10)
        self.assertEqual(ab.letztes, "fertig")
        self.assertEqual(
            handy.einstellungen["einstellungen"]["denker"]["anbieter"],
            "DeepSeek")

    def test_takt_wiederholt_still_nach_misserfolg(self):
        handy = self.gekoppelt()
        handy.schliessen()
        self.paket["einstellungen"]["denker"]["anbieter"] = "DeepSeek"
        ab = self.abgleich(handy, suche_sek=0.3, wiederholung=300)
        self.assertTrue(ab.takt())
        ab._faden.join(10)
        self.assertEqual(ab.letztes, "nicht_erreichbar")
        self.assertFalse(ab.takt(), "zu frueh wieder versucht")
        ab.anstossen()
        self.assertTrue(ab.takt())
        ab._faden.join(10)

    def test_takt_wirft_nie(self):
        ab = AB.Abgleich(stand_pruefen=lambda: 1 / 0)
        self.koppeln(self.handy())
        self.assertFalse(ab.takt())

    def test_nie_zwei_sitzungen_gleichzeitig(self):
        handy = self.gekoppelt()
        self.paket["einstellungen"]["denker"]["anbieter"] = "DeepSeek"
        self.assertTrue(K.SITZUNG_SPERRE.acquire(blocking=False))
        try:
            self.assertEqual(self.abgleich(handy).lauf(), "belegt")
        finally:
            K.SITZUNG_SPERRE.release()


# ------------------------------------------------------------ Geheimnisse

class Geheimnisse(Grundlage):

    def test_nie_im_log_in_ansagen_oder_klartext_auf_der_leitung(self):
        self.buch_schreiben([
            {"name": "Geheimperson Anna",
             "nummern": [{"nummer": "0171 4711815"}]}])
        handy = self.handy(kontakte=[
            h_kontakt("h-1", "Heimlicher Bernd", "0172 8150815", 1000)])
        self.koppeln(handy)
        self.paket["einstellungen"]["denker"]["anbieter"] = "DeepSeek"
        ab = AB.Abgleich(ziele=handy.ziele(), suche_sek=2, intervall=0,
                         erlaubt=lambda a: True)
        self.assertEqual(ab.lauf(), "fertig")
        # Auch ein Fehlerpfad: Handy weg.
        handy.schliessen()
        AB.Abgleich(ziele=handy.ziele(), suche_sek=0.3, intervall=0,
                    erlaubt=lambda a: True).lauf()

        sprache = " ".join(K.ansage(a, d) for a, d in self.ereignisse)
        text = ("\n".join(self.log.zeilen) + repr(self.ereignisse)
                + sprache)
        self.assertIn("Kopplung beendet", text)
        self.assertIn("Abgleich", text)
        for geheim in (KENNWORT, OR_KEY, GEMINI_KEY, FRITZ_PW,
                       "Geheimperson", "Heimlicher", "4711815", "8150815",
                       "info@example.org"):
            self.assertNotIn(geheim, text, geheim)
        # Im Log stehen Anzahlen.
        self.assertTrue(any("postfaecher" in z and "1" in z
                            for z in self.log.zeilen))
        # Auf der Leitung steht nichts im Klartext.
        roh = handy.roh_bytes()
        self.assertGreater(len(roh), 100)
        for geheim in (KENNWORT, OR_KEY, GEMINI_KEY, "Geheimperson",
                       "4711815", "example.org"):
            self.assertNotIn(geheim.encode(), roh, geheim)
        # Auch nicht base64-kodiert im Klartext (nur verschluesselt).
        for geheim in (KENNWORT, OR_KEY):
            self.assertNotIn(_b64e(geheim.encode()).encode(), roh)

    def test_schluesseldatei_nur_fuer_den_besitzer(self):
        self.koppeln(self.handy())
        if os.name != "posix":
            self.skipTest("Dateirechte nur unter POSIX")
        modus = os.stat(self.schluesselpfad).st_mode & 0o777
        self.assertEqual(modus, 0o600)

    def test_status_enthaelt_keinen_schluessel(self):
        handy = self.handy()
        self.koppeln(handy)
        text = self.statuspfad.read_text(encoding="utf-8")
        self.assertNotIn(_b64e(handy.koppel), text)


# ------------------------------------------------------------ Telefonbuch

class Stempel(unittest.TestCase):
    """Das PC-Telefonbuch fuehrt je Kontakt Kennung und Zeitpunkt der
    letzten Aenderung (Grundlage der Konfliktregel)."""

    def setUp(self):
        ordner = self.enterContext(TemporaryDirectory())
        self.pfad = Path(ordner) / "telefonbuch.json"
        self.enterContext(patch.object(BUCH, "DATEI", str(self.pfad)))

    def eintraege(self):
        return json.loads(self.pfad.read_text(encoding="utf-8"))["eintraege"]

    def test_neuer_eintrag_hat_kennung_und_zeit(self):
        vorher = int(time.time() * 1000)
        BUCH.eintragen("Anna", "0171 1111111", art="mobil")
        e = self.eintraege()[0]
        self.assertRegex(e["id"], r"^[0-9a-f]{32}$")
        self.assertGreaterEqual(e["geaendert"], vorher)
        self.assertLessEqual(e["geaendert"], int(time.time() * 1000))
        self.assertTrue(e["sig"])

    def test_unveraenderter_eintrag_behaelt_seine_zeit(self):
        BUCH.eintragen("Anna", "0171 1111111")
        daten = json.loads(self.pfad.read_text(encoding="utf-8"))
        daten["eintraege"][0]["geaendert"] = 1234
        self.pfad.write_text(json.dumps(daten), encoding="utf-8")
        BUCH.eintragen("Berta", "0172 2222222")
        stand = {e["name"]: e for e in self.eintraege()}
        self.assertEqual(stand["Anna"]["geaendert"], 1234)
        self.assertGreater(stand["Berta"]["geaendert"], 1234)

    def test_aenderung_setzt_die_zeit_neu(self):
        BUCH.eintragen("Anna", "0171 1111111")
        daten = json.loads(self.pfad.read_text(encoding="utf-8"))
        daten["eintraege"][0]["geaendert"] = 1234
        self.pfad.write_text(json.dumps(daten), encoding="utf-8")
        daten = BUCH.laden()
        daten["eintraege"][0]["name"] = "Anna Maier"
        BUCH.speichern(daten)
        e = self.eintraege()[0]
        self.assertGreater(e["geaendert"], 1234)
        self.assertEqual(e["name"], "Anna Maier")
        kennung = e["id"]
        BUCH.eintragen("Anna Maier", "0173 3333333")     # Nummer dazu
        e = self.eintraege()[0]
        self.assertEqual(e["id"], kennung)

    def test_alter_eintrag_bekommt_den_stand_der_datei(self):
        alt = {"eintraege": [{"name": "Alt", "quelle": "fritzbox",
                              "notiz": "",
                              "nummern": [{"art": "", "nummer": "0171111",
                                           "vergleich": "0171111"}]}],
               "stand": "2026-01-02T03:04:05"}
        self.pfad.write_text(json.dumps(alt), encoding="utf-8")
        BUCH.eintragen("Neu", "0172 2222222")
        stand = {e["name"]: e for e in self.eintraege()}
        self.assertEqual(stand["Alt"]["geaendert"],
                         BUCH._stand_ms("2026-01-02T03:04:05"))
        self.assertGreater(stand["Neu"]["geaendert"],
                           stand["Alt"]["geaendert"])
        self.assertTrue(stand["Alt"]["id"])

    def test_kontakte_lesen_stempelt_alte_eintraege_einmal(self):
        alt = {"eintraege": [{"name": "Alt", "quelle": "x", "notiz": "",
                              "nummern": [{"art": "", "nummer": "0171111",
                                           "vergleich": "0171111"}]}],
               "stand": "2026-01-02T03:04:05"}
        self.pfad.write_text(json.dumps(alt), encoding="utf-8")
        erst = AB.kontakte_lesen()
        zweit = AB.kontakte_lesen()
        self.assertEqual(erst, zweit)
        self.assertEqual(erst[0]["geaendert"],
                         BUCH._stand_ms("2026-01-02T03:04:05"))
        self.assertRegex(erst[0]["id"], r"^[0-9a-f]{32}$")


# ------------------------------------------------------------ Befehl

class Befehl(unittest.TestCase):

    def test_erkennt(self):
        for satz in ("Handy koppeln", "Alexa, koppel das Handy.",
                     "Kopplung mit dem Handy", "Smartphone koppeln"):
            self.assertTrue(K.ist_koppelbefehl(satz), satz)

    def test_nicht(self):
        for satz in ("Ruf mein Handy an", "koppeln", "Postfach öffnen", ""):
            self.assertFalse(K.ist_koppelbefehl(satz), satz)


class Liste(unittest.TestCase):
    """Die Datenliste ist in sich stimmig und steht im Protokoll."""

    def test_uebertragen_und_nie_ueberschneiden_sich_nicht(self):
        self.assertFalse(set(LISTE.UEBERTRAGEN_EINSTELLUNGEN)
                         & set(LISTE.NIE_UEBERTRAGEN_EINSTELLUNGEN))
        for name in LISTE.UEBERTRAGEN_ENV_NAMEN:
            self.assertFalse(name.startswith(
                tuple(LISTE.NIE_UEBERTRAGEN_ENV_PRAEFIXE)), name)

    def test_liste_steht_im_protokoll(self):
        text = (Path(__file__).parent / "docs"
                / "KOPPLUNG_PROTOKOLL.md").read_text(encoding="utf-8")
        for name in list(LISTE.UEBERTRAGEN_EINSTELLUNGEN) + \
                list(LISTE.NIE_UEBERTRAGEN_EINSTELLUNGEN) + \
                list(LISTE.UEBERTRAGEN_ENV_NAMEN):
            self.assertIn(name, text, name)
        self.assertIn("assi_kopplung_liste.py", text)
        self.assertIn("3 Stunden", text)

    def test_protokoll_nennt_keinen_vergleichscode_mehr(self):
        text = (Path(__file__).parent / "docs"
                / "KOPPLUNG_PROTOKOLL.md").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"vierstellig")
        self.assertIsNone(re.search(r"Sage Ja oder Nein", text))


if __name__ == "__main__":
    unittest.main()
