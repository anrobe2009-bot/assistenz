"""Assistenz - "Mit OpenRouter verbinden" (OAuth mit PKCE).

Der Ablauf ohne Abtippen: Ein kurzlebiger Server auf 127.0.0.1 (freier
Port) nimmt den Rueckruf von OpenRouter an, der Browser geht zur
Zustimmungsseite, aus code und code_verifier wird ein Schluessel, der
in der Projekt-.env landet (Rechte 600).

Sicherheit: PKCE S256, dazu ein zufaelliger state, der im Rueckruf
stimmen muss. Der Server lauscht nur auf 127.0.0.1 und endet nach
Erfolg, Abbruch oder fuenf Minuten. Der Schluessel wird nie ausgegeben
und nie geloggt; Meldungen nennen nur Statuscodes und Fehlerarten.
"""

import base64
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

LOG = logging.getLogger("assistenz.openrouter_anmeldung")

BASIS = "https://openrouter.ai/api/v1"
ADRESSE_ZUSTIMMUNG = "https://openrouter.ai/auth"
ADRESSE_TAUSCH = BASIS + "/auth/keys"
ADRESSE_GUTHABEN = BASIS + "/credits"
ADRESSE_KONTO = BASIS + "/key"
ADRESSE_AUFLADEN = "https://openrouter.ai/settings/credits"

FRIST_SEK = 300.0
FRIST_NETZ_SEK = 10.0

ANSAGE_START = ("Ich öffne jetzt OpenRouter. Wenn du angemeldet "
                "bist, tippe auf Zustimmen oder Authorize.")

SEITE_OK = ("<!DOCTYPE html><html lang=\"de\"><head><meta charset=\"utf-8\">"
            "<title>Verbunden</title></head><body><main>"
            "<h1>Verbunden</h1><p>Du kannst dieses Fenster schließen."
            "</p></main></body></html>")
SEITE_FEHLER = ("<!DOCTYPE html><html lang=\"de\"><head><meta "
                "charset=\"utf-8\"><title>Nicht verbunden</title></head>"
                "<body><main><h1>Nicht verbunden</h1><p>Das hat nicht "
                "geklappt. Du kannst dieses Fenster schließen.</p>"
                "</main></body></html>")


def _b64url(roh):
    return base64.urlsafe_b64encode(roh).rstrip(b"=").decode("ascii")


def pkce_paar():
    """(code_verifier, code_challenge) nach S256."""
    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def neuer_state():
    return _b64url(secrets.token_bytes(24))


def zustimmungs_adresse(port, challenge, state):
    rueck = "http://localhost:%d/callback?state=%s" % (port, state)
    return ADRESSE_ZUSTIMMUNG + "?" + urllib.parse.urlencode(
        {"callback_url": rueck, "code_challenge": challenge,
         "code_challenge_method": "S256"})


def rueckruf_lesen(pfad):
    """(code, state) aus dem Pfad des Rueckrufs, oder None, wenn es
    nicht /callback ist. Duldet ein zweites ? statt & (OpenRouter
    haengt code unter Umstaenden ungeschickt an die Adresse an)."""
    teile = urllib.parse.urlsplit(pfad)
    if teile.path != "/callback":
        return None
    roh = teile.query.replace("?", "&")
    werte = urllib.parse.parse_qs(roh)
    code = (werte.get("code") or [""])[0]
    state = (werte.get("state") or [""])[0]
    return code, state


def _senden_standard(anfrage, frist):
    with urllib.request.urlopen(anfrage, timeout=frist) as antwort:
        return antwort.status, antwort.read()


def _fehler_aus(fehler):
    if isinstance(fehler, urllib.error.HTTPError):
        return "HTTP %s" % fehler.code
    return type(fehler).__name__


def tauschen(code, verifier, sender=None, frist=FRIST_NETZ_SEK):
    """code + code_verifier -> Schluessel. Wirft RuntimeError ohne den
    Schluessel oder den Code in der Meldung."""
    koerper = json.dumps({"code": code, "code_verifier": verifier,
                          "code_challenge_method": "S256"}).encode("utf-8")
    anfrage = urllib.request.Request(
        ADRESSE_TAUSCH, data=koerper, method="POST",
        headers={"Content-Type": "application/json"})
    try:
        status, roh = (sender or _senden_standard)(anfrage, frist)
    except Exception as fehler:
        raise RuntimeError(_fehler_aus(fehler))
    if status != 200:
        raise RuntimeError("HTTP %s" % status)
    try:
        key = json.loads(roh.decode("utf-8", errors="replace")).get("key")
    except Exception:
        raise RuntimeError("Antwort nicht lesbar")
    if (not isinstance(key, str)
            or not re.fullmatch(r"[A-Za-z0-9._~-]+", key.strip())):
        raise RuntimeError("kein brauchbarer Schluessel in der Antwort")
    return key.strip()


def guthaben(key, sender=None, frist=FRIST_NETZ_SEK):
    """Restguthaben in Dollar (float) oder None, wenn es sich nicht
    ermitteln laesst."""
    sende = sender or _senden_standard
    kopf = {"Authorization": "Bearer " + key}
    try:
        status, roh = sende(urllib.request.Request(
            ADRESSE_GUTHABEN, method="GET", headers=kopf), frist)
        if status == 200:
            daten = (json.loads(roh.decode("utf-8")).get("data") or {})
            return (float(daten["total_credits"])
                    - float(daten["total_usage"]))
    except Exception as fehler:
        LOG.info("Guthaben (credits): %s", _fehler_aus(fehler))
    try:
        status, roh = sende(urllib.request.Request(
            ADRESSE_KONTO, method="GET", headers=kopf), frist)
        if status == 200:
            rest = (json.loads(roh.decode("utf-8")).get("data")
                    or {}).get("limit_remaining")
            if rest is not None:
                return float(rest)
    except Exception as fehler:
        LOG.info("Guthaben (key): %s", _fehler_aus(fehler))
    return None


def guthaben_satz(betrag):
    """(Satz, leer) fuer die Ansage."""
    if betrag is None:
        return "Das Guthaben konnte ich nicht abfragen.", False
    if betrag <= 0.005:
        return ("Das Guthaben ist leer. Ohne Guthaben antwortet "
                "OpenRouter nicht. Du kannst es aufladen.", True)
    return ("Das Guthaben beträgt %s Dollar."
            % ("%.2f" % betrag).replace(".", ","), False)


def schluessel_speichern(key):
    """Schreibt den Schluessel in die Projekt-.env (Rechte 600) und
    macht ihn im laufenden Prozess sofort wirksam."""
    import assi_einstellungen as E
    E.speichere_env({"OPENROUTER_API_KEY": key})
    os.environ["OPENROUTER_API_KEY"] = key


class Anmeldung:
    """Ein Anmeldeversuch. start() liefert die Adresse fuer den
    Browser; der Rest laeuft in einem Faden. fertig(ok, satz, leer)
    wird genau einmal gerufen (aus dem Faden)."""

    def __init__(self, fertig, sender=None, speichern=None,
                 frist=FRIST_SEK):
        self._fertig = fertig
        self._sender = sender
        self._speichern = speichern or schluessel_speichern
        self._frist = frist
        self._verifier, challenge = pkce_paar()
        self._state = neuer_state()
        self._server = HTTPServer(("127.0.0.1", 0), self._handler())
        self._server.timeout = 0.5
        self.port = self._server.server_address[1]
        self.adresse = zustimmungs_adresse(self.port, challenge,
                                           self._state)
        self._ergebnis = None   # (code, state) oder "abbruch"
        self._abbruch = threading.Event()
        self._faden = None

    def _handler(self):
        anmeldung = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return  # nie Adressen mit code protokollieren

            def do_GET(self):
                gelesen = rueckruf_lesen(self.path)
                if gelesen is None:
                    self._antwort(404, SEITE_FEHLER)
                    return
                code, state = gelesen
                ok = (bool(code) and secrets.compare_digest(
                    state.encode("utf-8"),
                    anmeldung._state.encode("utf-8")))
                self._antwort(200 if ok else 400,
                              SEITE_OK if ok else SEITE_FEHLER)
                if ok:
                    anmeldung._ergebnis = (code, state)

            def _antwort(self, status, seite):
                roh = seite.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(roh)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(roh)

        return Handler

    def start(self):
        self._faden = threading.Thread(target=self._lauf, daemon=True)
        self._faden.start()
        return self.adresse

    def abbrechen(self):
        self._abbruch.set()

    def _lauf(self):
        ende = time.time() + self._frist
        satz, leer, ok = "", False, False
        try:
            while (self._ergebnis is None and not self._abbruch.is_set()
                   and time.time() < ende):
                self._server.handle_request()
        except Exception as fehler:
            LOG.warning("Rueckrufserver: %s", type(fehler).__name__)
        finally:
            try:
                self._server.server_close()
            except Exception:
                pass
        try:
            ok, satz, leer = self._abschliessen()
        except Exception as fehler:
            LOG.warning("Anmeldung: %s", type(fehler).__name__)
            ok, satz, leer = False, "Die Anmeldung ist gescheitert.", False
        self._fertig(ok, satz, leer)

    def _abschliessen(self):
        if self._abbruch.is_set():
            return False, "Die Anmeldung bei OpenRouter ist abgebrochen.", False
        if self._ergebnis is None:
            return (False, "Die Anmeldung bei OpenRouter hat zu lange "
                           "gedauert und wurde beendet.", False)
        code, state = self._ergebnis
        if not code or not secrets.compare_digest(
                state.encode("utf-8"), self._state.encode("utf-8")):
            LOG.warning("Anmeldung: Rueckruf ohne passenden state/code")
            return (False, "Der Rückruf von OpenRouter war nicht "
                           "gültig. Es wurde nichts gespeichert.", False)
        try:
            key = tauschen(code, self._verifier, self._sender)
        except RuntimeError as fehler:
            LOG.warning("Anmeldung Tausch: %s", fehler)
            return (False, "OpenRouter hat keinen Schlüssel "
                           "herausgegeben. Es wurde nichts gespeichert.",
                    False)
        try:
            self._speichern(key)
        except Exception as fehler:
            LOG.warning("Anmeldung speichern: %s", type(fehler).__name__)
            return (False, "Der Schlüssel ließ sich nicht "
                           "speichern.", False)
        rest = guthaben(key, self._sender)
        zusatz, leer = guthaben_satz(rest)
        return True, "Verbunden, Schlüssel gespeichert. " + zusatz, leer
