"""Assistenz - Handy koppeln: ein Schritt, nur am PC.

Das Protokoll steht in docs/KOPPLUNG_PROTOKOLL.md (Version 2). Dieses
Modul ist die PC-Seite von Suche, Kopplung und verschluesselter
Sitzung, ohne Qt (pruefbar ohne Fenster). Was in der Sitzung
uebertragen wird (Einstellungen, Kontakte), steht in
assi_kopplung_abgleich.py, die Liste dazu in assi_kopplung_liste.py.

WIE ES GEHT

Der Benutzer loest die Kopplung nur am PC aus (Knopf oder "Handy koppeln").
Das ist die Zustimmung. Der PC sucht das Handy im Heimnetz, verbindet
sich, tauscht Schluessel (P-256) und uebertraegt alles verschluesselt
(AES-256-GCM). Am Handy ist nichts zu bedienen. Es gibt keinen
Vergleichscode mehr.

Die Kopplung ist optional: Ohne gekoppeltes Handy tut dieses Modul
nichts und stoert nichts.

WAS NIE GESCHIEHT

- Kennwoerter und Schluessel stehen nie im Log, nie in einer Ansage,
  nie im Klartext auf der Leitung. Im Log stehen nur Anzahlen.
- Adressen ausserhalb des Heimnetzes werden nie angesprochen und nie
  beantwortet.
"""

import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import select
import socket
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from assi_plattform import datenordner

LOG = logging.getLogger("assistenz.kopplung")

DIENST_PC = "assistenz-pc"
DIENST_HANDY = "assistenz-handy"
DIENST = DIENST_HANDY          # der Dienst, den der PC sucht
VERSION = 2
UDP_PORT = 47811               # am Handy: Suche
TCP_PORT = 47812               # am Handy: Sitzung
SUCHE_SEK = 10.0               # so lange sucht der PC das Handy
SUCHE_TAKT_SEK = 1.0           # so oft sendet er die Suche
VERBINDEN_SEK = 5.0
LESEN_SEK = 20.0               # je Nachricht
SPERRE_SEK = 30.0              # Warten auf eine laufende Sitzung
ZEILE_MAX = 4 * 1024 * 1024    # eine Zeile, auch fuer lange Kontaktlisten

_ETIKETT = b"assistenz-kopplung-v2"
_INFO_KOPPEL = b"assistenz-kopplung koppelschluessel"
_INFO_SITZUNG = b"assistenz-kopplung sitzung"

_NETZE_V4 = [ipaddress.ip_network(n) for n in
             ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
              "169.254.0.0/16")]
_NETZ_V6_LINK = ipaddress.ip_network("fe80::/10")

SATZ_START = "Handy wird verbunden."
SATZ_VERBUNDEN = "Handy verbunden."
SATZ_NICHT_GEFUNDEN = "Handy nicht gefunden."
# Reste der alten Ja/Nein-Abfrage; assi.py kennt sie noch.
SATZ_ABBRUCH = "Abgebrochen."
SATZ_NACHFRAGE = "Ich habe nichts gehört. Sage Ja oder Nein."

_GERAET = re.compile(r"[0-9a-f]{32}")

# Nur eine Sitzung zur selben Zeit (Kopplung oder Abgleich).
SITZUNG_SPERRE = threading.Lock()


# ------------------------------------------------------------ Adressen

def adresse_erlaubt(adresse):
    """Nur Heimnetz: 10.x, 172.16-31.x, 192.168.x, 169.254.x und
    IPv6-Link-local. Alles andere, auch 127.0.0.1, ist abgewiesen."""
    try:
        text = str(adresse or "").split("%", 1)[0].strip()
        ip = ipaddress.ip_address(text)
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.version == 4:
        return any(ip in netz for netz in _NETZE_V4)
    return ip in _NETZ_V6_LINK


# ------------------------------------------------------------ Kryptografie

def _b64(daten):
    return base64.b64encode(daten).decode("ascii")


def _unb64(text, laenge=None):
    if not isinstance(text, str):
        raise ValueError("kein Text")
    daten = base64.b64decode(text.encode("ascii"), validate=True)
    if laenge is not None and len(daten) != laenge:
        raise ValueError("falsche Laenge")
    return daten


def _mit_laenge(*teile):
    return b"".join(len(t).to_bytes(2, "big") + t for t in teile)


def protokoll_hash(pk_pc, pk_handy, n_pc, n_handy):
    """T = SHA-256(Etikett || L(pk_pc) || L(pk_handy) || L(n_pc) || L(n_handy))."""
    return hashlib.sha256(
        _ETIKETT + _mit_laenge(pk_pc, pk_handy, n_pc, n_handy)).digest()


def koppelschluessel_ableiten(geteilt, protokoll):
    """K = HMAC(HMAC(T, Z), Info || 0x01). Der Koppelschluessel bleibt
    auf beiden Seiten gespeichert, solange die Kopplung gilt."""
    prk = hmac.new(protokoll, geteilt, hashlib.sha256).digest()
    return hmac.new(prk, _INFO_KOPPEL + b"\x01", hashlib.sha256).digest()


def sitzungsschluessel(koppel, n_pc, n_handy):
    """S = HMAC(K, Info || L(n_pc) || L(n_handy) || 0x01). Jede Sitzung,
    auch die erste, hat ihren eigenen Schluessel."""
    return hmac.new(koppel, _INFO_SITZUNG + _mit_laenge(n_pc, n_handy)
                    + b"\x01", hashlib.sha256).digest()


def paket_aad(richtung, zaehler, n_pc, n_handy):
    """Zusatzdaten eines Pakets: Richtung (1 = PC an Handy, 2 = Handy an
    PC), Zaehler (4 Byte), beide Zufallswerte."""
    return bytes([richtung]) + int(zaehler).to_bytes(4, "big") \
        + n_pc + n_handy


def schluesselpaar():
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec.generate_private_key(ec.SECP256R1())


def oeffentlich_der(privat):
    from cryptography.hazmat.primitives import serialization
    return privat.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo)


def oeffentlich_laden(der):
    """X.509-SubjectPublicKeyInfo, nur P-256."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    schluessel = serialization.load_der_public_key(der)
    if not isinstance(schluessel, ec.EllipticCurvePublicKey) or \
            not isinstance(schluessel.curve, ec.SECP256R1):
        raise ValueError("kein P-256-Schluessel")
    return schluessel


def gemeinsam(privat, fremd_der):
    from cryptography.hazmat.primitives.asymmetric import ec
    return privat.exchange(ec.ECDH(), oeffentlich_laden(fremd_der))


def verschluesseln(schluessel, klartext, aad, nonce=None):
    """AES-256-GCM, 12 Byte Nonce, 16 Byte Tag am Ende des Chiffrats."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = nonce or os.urandom(12)
    return nonce, AESGCM(schluessel).encrypt(nonce, klartext, aad)


def entschluesseln(schluessel, nonce, chiffrat, aad):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(schluessel).decrypt(nonce, chiffrat, aad)


# ------------------------------------------------------------ Postfaecher

def postfaecher_vom_pc():
    """Die eingerichteten Postfaecher mit Kennwort aus der .env.
    Konten ohne Kennwort fehlen - das Handy koennte sie nicht nutzen."""
    import assi_mail as POST
    liste = []
    for konto in POST.konten():
        kennwort = POST.kennwort_von(konto["name"])
        if not kennwort:
            continue
        try:
            smtp_server, smtp_port, _ = POST.smtp_zugang(konto["name"])
        except Exception:
            smtp_server, smtp_port = "", 0
        liste.append({
            "name": konto["name"],
            "adresse": konto["adresse"],
            "server": konto["server"],
            "port": int(konto["port"]),
            "kennwort": kennwort,
            "smtp_server": smtp_server or "",
            "smtp_port": int(smtp_port or 0),
            "aktiv": bool(konto.get("aktiv", True)),
        })
    return liste


# ------------------------------------------------------------ Speicher

def _pfad(name):
    return Path(datenordner()) / name


def _atomar_schreiben(pfad, daten, geheim=False):
    """JSON schreiben, ueber eine Zwischendatei. Geheimes nur fuer den
    Besitzer lesbar."""
    ordner = pfad.parent
    ordner.mkdir(parents=True, exist_ok=True)
    handle, zwischen = tempfile.mkstemp(dir=ordner, prefix=pfad.name)
    zwischen = Path(zwischen)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as datei:
            json.dump(daten, datei, ensure_ascii=False)
        if geheim:
            try:
                os.chmod(zwischen, 0o600)
            except OSError:
                pass
        zwischen.replace(pfad)
    finally:
        zwischen.unlink(missing_ok=True)


def _handyname(wert):
    if not isinstance(wert, str):
        return ""
    return "".join(zeichen for zeichen in " ".join(wert.split())
                   if zeichen.isprintable()).strip()[:60]


def _statuspfad():
    return _pfad("handy_kopplung.json")


def _schluesselpfad():
    return _pfad("handy_schluessel.json")


def kopplung_speichern(geraet, koppel, name):
    """Merkt das gekoppelte Handy: Status (ohne Geheimnis) und
    Koppelschluessel (nur fuer den Besitzer lesbar). Eine neue Kopplung
    ersetzt die alte."""
    _atomar_schreiben(_schluesselpfad(),
                      {"geraet": geraet, "schluessel": _b64(koppel)},
                      geheim=True)
    _atomar_schreiben(_statuspfad(), {
        "name": name or "Handy",
        "geraet": geraet,
        "zeitpunkt": datetime.now(timezone.utc).isoformat()})


def kopplung_laden():
    """(geraet, koppelschluessel) oder None, wenn kein Handy gekoppelt
    ist."""
    try:
        daten = json.loads(_schluesselpfad().read_text(encoding="utf-8"))
        geraet = daten["geraet"]
        koppel = _unb64(daten["schluessel"], 32)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(geraet, str) or not _GERAET.fullmatch(geraet):
        return None
    return geraet, koppel


def kopplung_loeschen():
    for pfad in (_schluesselpfad(), _statuspfad()):
        pfad.unlink(missing_ok=True)


def verbindungstext():
    """Liest den gespeicherten Status. Ohne Kopplung bleibt der Text leer."""
    try:
        daten = json.loads(_statuspfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(daten, dict) or not daten.get("zeitpunkt"):
        return ""
    name = _handyname(daten.get("name"))
    return _verbunden_satz(name) if name else ""


def _verbunden_satz(name):
    return f"Verbunden mit {name or 'Handy'}."


# ------------------------------------------------------------ Ansagen

def ansage(art, daten=None):
    """Der Satz zu einem Ereignis. Leer heisst: nichts sagen."""
    daten = daten or {}
    if art == "start":
        return SATZ_START
    if art == "ende":
        grund = daten.get("grund")
        if grund == "verbunden":
            return SATZ_VERBUNDEN
        if grund == "abbruch":
            return ""
        return SATZ_NICHT_GEFUNDEN
    return ""


def sprachantwort(text):
    """Rest der alten Abfrage mit Vergleichscode (Ja, Nein, Code noch
    mal). Wird nicht mehr gebraucht, bleibt fuer assi.py."""
    from assi_anruf import antwort_art, normal

    wortlaut = normal(text)
    if wortlaut in ("code noch mal", "code nochmal"):
        return "wiederholen"
    if wortlaut == "ja":
        return "ja"
    if len(wortlaut.split()) == 1 and antwort_art(wortlaut) == "nein":
        return "nein"
    return "unklar"


_KOPPELWOERTER = ("koppel", "koppl", "kopplung")
_GERAETWOERTER = ("handy", "smartphone", "telefon", "mobiltelefon")


def ist_koppelbefehl(text):
    """'Handy koppeln', 'koppel das Handy', 'Kopplung mit dem Handy'."""
    klein = str(text or "").lower()
    woerter = [w.strip(".,!?;:") for w in klein.split()]
    hat_koppel = any(w.startswith(_KOPPELWOERTER) for w in woerter)
    hat_geraet = any(w in _GERAETWOERTER for w in woerter)
    return hat_koppel and hat_geraet


# ------------------------------------------------------------ Leitung

class Abbruch(Exception):
    """Die Sitzung endet; grund geht ins Log und an das Handy."""

    def __init__(self, grund):
        super().__init__(grund)
        self.grund = grund


class _Leitung:
    """JSON-Zeilen ueber TCP: UTF-8, ein Objekt je Zeile, \\n am Ende."""

    def __init__(self, sock, uhr):
        self.sock = sock
        self.uhr = uhr
        self.puffer = b""

    def senden(self, nachricht):
        daten = json.dumps(nachricht, separators=(",", ":")).encode("utf-8")
        try:
            self.sock.sendall(daten + b"\n")
        except OSError:
            raise Abbruch("getrennt")

    def bereit(self, sekunden):
        if b"\n" in self.puffer:
            return True
        lesbar, _, _ = select.select([self.sock], [], [], sekunden)
        return bool(lesbar)

    def lesen(self, frist):
        while b"\n" not in self.puffer:
            rest = frist - self.uhr()
            if rest <= 0:
                raise Abbruch("zeit")
            self.sock.settimeout(min(rest, 1.0))
            try:
                stueck = self.sock.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                raise Abbruch("getrennt")
            if not stueck:
                raise Abbruch("getrennt")
            self.puffer += stueck
            if len(self.puffer) > ZEILE_MAX:
                raise Abbruch("fehler")
        zeile, _, self.puffer = self.puffer.partition(b"\n")
        try:
            nachricht = json.loads(zeile.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise Abbruch("fehler")
        if not isinstance(nachricht, dict) or \
                not isinstance(nachricht.get("typ"), str):
            raise Abbruch("fehler")
        if nachricht["typ"] == "abbruch":
            raise Abbruch("handy")
        return nachricht

    def schliessen(self):
        try:
            self.sock.close()
        except OSError:
            pass


class Sitzung:
    """Eine verschluesselte Sitzung mit dem Handy. Alles, was gesendet
    oder gelesen wird, ist ein Paket (AES-256-GCM, Zaehler je Richtung).

    bestaetigt wird wahr, sobald das Handy ein erstes gueltiges Paket
    geschickt hat: Dann hat es den Schluessel."""

    def __init__(self, leitung, schluessel, n_pc, n_handy, uhr,
                 lesen_sek=LESEN_SEK):
        self.leitung = leitung
        self._schluessel = schluessel
        self._n_pc = n_pc
        self._n_handy = n_handy
        self._uhr = uhr
        self._lesen_sek = lesen_sek
        self._zaehler_aus = 0
        self._zaehler_ein = 0
        self.bestaetigt = False

    def senden(self, objekt):
        self._zaehler_aus += 1
        aad = paket_aad(1, self._zaehler_aus, self._n_pc, self._n_handy)
        klar = json.dumps(objekt, ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8")
        nonce, chiffrat = verschluesseln(self._schluessel, klar, aad)
        self.leitung.senden({"typ": "paket", "z": self._zaehler_aus,
                             "nonce": _b64(nonce),
                             "inhalt": _b64(chiffrat)})

    def lesen(self):
        nachricht = self.leitung.lesen(self._uhr() + self._lesen_sek)
        if nachricht.get("typ") != "paket":
            raise Abbruch("fehler")
        erwartet = self._zaehler_ein + 1
        if nachricht.get("z") != erwartet:
            raise Abbruch("fehler")
        try:
            aad = paket_aad(2, erwartet, self._n_pc, self._n_handy)
            klar = entschluesseln(self._schluessel,
                                  _unb64(nachricht.get("nonce"), 12),
                                  _unb64(nachricht.get("inhalt")), aad)
            objekt = json.loads(klar.decode("utf-8"))
        except Exception:
            raise Abbruch("fehler")
        if not isinstance(objekt, dict):
            raise Abbruch("fehler")
        self._zaehler_ein = erwartet
        self.bestaetigt = True
        return objekt

    def anfrage(self, objekt):
        self.senden(objekt)
        return self.lesen()

    def schliessen(self):
        self.leitung.schliessen()


# ------------------------------------------------------------ Suche

def broadcast_ziele(udp_port=UDP_PORT):
    """Wohin die Suche geht: der allgemeine Broadcast und das /24-Netz
    der eigenen Heimnetz-Adresse."""
    ziele = [("255.255.255.255", udp_port)]
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("192.0.2.1", 9))      # sendet nichts
            ich = probe.getsockname()[0]
        finally:
            probe.close()
        teile = ich.split(".")
        if len(teile) == 4 and adresse_erlaubt(ich):
            ziele.append((".".join(teile[:3] + ["255"]), udp_port))
    except OSError:
        pass
    return ziele


def handy_suchen(ziele=None, *, udp_port=UDP_PORT, sekunden=SUCHE_SEK,
                 erlaubt=adresse_erlaubt, geraet=None, uhr=time.monotonic,
                 halt=None, takt=SUCHE_TAKT_SEK):
    """Sucht das Handy per UDP. Rueckgabe: {"adresse", "port", "name",
    "geraet"} oder None. Mit geraet zaehlt nur das Handy mit dieser
    Kennung."""
    ziele = ziele or broadcast_ziele(udp_port)
    frage = json.dumps({"typ": "suche", "dienst": DIENST_PC,
                        "v": VERSION},
                       separators=(",", ":")).encode("utf-8")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind(("", 0))
        sock.settimeout(0.25)
        ende = uhr() + float(sekunden)
        naechste = 0.0
        while uhr() < ende:
            if halt is not None and halt.is_set():
                return None
            if uhr() >= naechste:
                for ziel in ziele:
                    try:
                        sock.sendto(frage, ziel)
                    except OSError:
                        continue
                naechste = uhr() + takt
            try:
                daten, absender = sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            if not erlaubt(absender[0]):
                LOG.warning("Kopplung: Antwort von fremder Adresse "
                            "abgewiesen")
                continue
            try:
                antwort = json.loads(daten.decode("utf-8"))
                port = antwort.get("port")
                gueltig = (antwort.get("typ") == "hier"
                           and antwort.get("dienst") == DIENST_HANDY
                           and antwort.get("v") == VERSION
                           and isinstance(port, int)
                           and not isinstance(port, bool)
                           and 0 < port < 65536)
            except (ValueError, AttributeError, UnicodeDecodeError):
                gueltig = False
            if not gueltig:
                continue
            kennung = antwort.get("geraet")
            kennung = kennung if isinstance(kennung, str) else ""
            if geraet and kennung != geraet:
                continue
            return {"adresse": absender[0], "port": port,
                    "name": _handyname(antwort.get("name")),
                    "geraet": kennung}
    finally:
        sock.close()
    return None


# ------------------------------------------------------------ Aufbau

def _verbinden(treffer, erlaubt, uhr, verbinden_sek):
    if not erlaubt(treffer["adresse"]):
        raise Abbruch("adresse")
    try:
        sock = socket.create_connection(
            (treffer["adresse"], treffer["port"]), timeout=verbinden_sek)
    except OSError:
        raise Abbruch("getrennt")
    return _Leitung(sock, uhr)


def koppeln_aufbauen(treffer, *, name, erlaubt=adresse_erlaubt,
                     uhr=time.monotonic, verbinden_sek=VERBINDEN_SEK,
                     lesen_sek=LESEN_SEK):
    """Neue Kopplung: Schluesselaustausch, Rueckgabe (Sitzung,
    Koppelschluessel, Handyname, Geraetekennung)."""
    leitung = _verbinden(treffer, erlaubt, uhr, verbinden_sek)
    try:
        privat = schluesselpaar()
        pk_pc = oeffentlich_der(privat)
        n_pc = os.urandom(16)
        leitung.senden({"typ": "koppeln", "v": VERSION, "pk": _b64(pk_pc),
                        "n": _b64(n_pc), "name": name})
        antwort = leitung.lesen(uhr() + lesen_sek)
        if antwort.get("typ") != "koppeln_ok" \
                or antwort.get("v") != VERSION:
            raise Abbruch("fehler")
        try:
            pk_handy = _unb64(antwort.get("pk"))
            n_handy = _unb64(antwort.get("n"), 16)
            if len(pk_handy) > 512:
                raise ValueError("zu lang")
            geteilt = gemeinsam(privat, pk_handy)
        except Exception:
            raise Abbruch("fehler")
        geraet = antwort.get("geraet")
        if not isinstance(geraet, str) or not _GERAET.fullmatch(geraet):
            raise Abbruch("fehler")
        koppel = koppelschluessel_ableiten(
            geteilt, protokoll_hash(pk_pc, pk_handy, n_pc, n_handy))
        sitzung = Sitzung(leitung,
                          sitzungsschluessel(koppel, n_pc, n_handy),
                          n_pc, n_handy, uhr, lesen_sek)
        return (sitzung, koppel, _handyname(antwort.get("name")), geraet)
    except BaseException:
        leitung.schliessen()
        raise


def sync_aufbauen(treffer, geraet, koppel, *, erlaubt=adresse_erlaubt,
                  uhr=time.monotonic, verbinden_sek=VERBINDEN_SEK,
                  lesen_sek=LESEN_SEK):
    """Spaetere Sitzung mit dem gekoppelten Handy."""
    leitung = _verbinden(treffer, erlaubt, uhr, verbinden_sek)
    try:
        n_pc = os.urandom(16)
        leitung.senden({"typ": "sync", "v": VERSION, "geraet": geraet,
                        "n": _b64(n_pc)})
        antwort = leitung.lesen(uhr() + lesen_sek)
        if antwort.get("typ") != "sync_ok" or antwort.get("v") != VERSION:
            raise Abbruch("fehler")
        try:
            n_handy = _unb64(antwort.get("n"), 16)
        except Exception:
            raise Abbruch("fehler")
        return Sitzung(leitung, sitzungsschluessel(koppel, n_pc, n_handy),
                       n_pc, n_handy, uhr, lesen_sek)
    except BaseException:
        leitung.schliessen()
        raise


# ------------------------------------------------------------ Kopplung

class Kopplung:
    """Eine Kopplung, ausgeloest am PC.

    melden(art, daten) wird aus einem Hintergrundfaden gerufen:
      "start"  {}
      "ende"   {"grund": ..., "name": ...}   genau einmal
    Gruende: verbunden, nicht_gefunden, fehler, abbruch.

    inhalt(sitzung, koppelschluessel) uebertraegt, was uebertragen
    werden soll (assi_kopplung_abgleich.sitzung_abgleichen). Ohne
    inhalt wird nur die Kopplung selbst geprueft.

    erlaubt, ziele und uhr sind nur fuer Tests austauschbar."""

    def __init__(self, melden, inhalt=None, *, ziele=None,
                 udp_port=UDP_PORT, suche_sek=SUCHE_SEK,
                 verbinden_sek=VERBINDEN_SEK, lesen_sek=LESEN_SEK,
                 uhr=time.monotonic, erlaubt=adresse_erlaubt,
                 rechnername=None):
        self._melden = melden
        self._inhalt = inhalt
        self._ziele = ziele
        self._udp_port = udp_port
        self._suche_sek = suche_sek
        self._verbinden_sek = verbinden_sek
        self._lesen_sek = lesen_sek
        self._uhr = uhr
        self._erlaubt = erlaubt
        self._name = (rechnername or socket.gethostname() or "PC")[:40]
        self._sperre = threading.Lock()
        self._halt = threading.Event()
        self._ende = None
        self._faden = None
        self._sitzung = None

    # ---------------------------------------------- von aussen

    def laeuft(self):
        return self._ende is None and self._faden is not None

    def ende(self):
        return self._ende

    def starten(self):
        """Startet die Kopplung. False, wenn sie schon laeuft."""
        with self._sperre:
            if self._faden is not None:
                return False
            self._faden = threading.Thread(target=self._lauf, daemon=True,
                                           name="kopplung")
        LOG.info("Kopplung gestartet")
        self._melde("start", {})
        self._faden.start()
        return True

    def stoppen(self):
        self._halt.set()
        sitzung = self._sitzung
        if sitzung is not None:
            sitzung.schliessen()

    def entscheiden(self, ja):
        """Rest der alten Ja/Nein-Abfrage: Es gibt nichts mehr zu
        entscheiden."""
        return False

    # ---------------------------------------------- innen

    def _melde(self, art, daten):
        try:
            self._melden(art, daten)
        except Exception as fehler:
            LOG.error("Kopplung melden: %s", type(fehler).__name__)

    def _beenden(self, grund, name=""):
        with self._sperre:
            if self._ende is not None:
                return
            self._ende = grund
        LOG.info("Kopplung beendet: %s", grund)
        daten = {"grund": grund}
        if grund == "verbunden" and name:
            daten["name"] = name
        self._melde("ende", daten)

    def _lauf(self):
        grund = "fehler"
        name = ""
        belegt = False
        try:
            if not SITZUNG_SPERRE.acquire(timeout=SPERRE_SEK):
                raise Abbruch("belegt")
            belegt = True
            treffer = handy_suchen(
                self._ziele, udp_port=self._udp_port,
                sekunden=self._suche_sek, erlaubt=self._erlaubt,
                uhr=self._uhr, halt=self._halt)
            if self._halt.is_set():
                grund = "abbruch"
            elif treffer is None:
                grund = "nicht_gefunden"
            else:
                name = self._koppeln(treffer)
                grund = "verbunden"
        except Abbruch as abbruch:
            LOG.warning("Kopplung gescheitert: %s", abbruch.grund)
            grund = "abbruch" if self._halt.is_set() else "nicht_gefunden"
        except Exception as fehler:
            # Nur der Typ ins Log: Meldungen fremder Bibliotheken
            # koennten Daten der Gegenseite enthalten.
            LOG.error("Kopplung: %s", type(fehler).__name__)
            grund = "fehler"
        finally:
            if belegt:
                SITZUNG_SPERRE.release()
            self._beenden(grund, name)

    def _koppeln(self, treffer):
        sitzung, koppel, hname, geraet = koppeln_aufbauen(
            treffer, name=self._name, erlaubt=self._erlaubt,
            uhr=self._uhr, verbinden_sek=self._verbinden_sek,
            lesen_sek=self._lesen_sek)
        self._sitzung = sitzung
        try:
            try:
                if self._inhalt is not None:
                    self._inhalt(sitzung, koppel)
                else:
                    sitzung.anfrage({"art": "hallo"})
            except Abbruch as abbruch:
                if not sitzung.bestaetigt:
                    raise
                # Das Handy hat den Schluessel; ein spaeterer Abbruch
                # (etwa bei den Kontakten) macht die Kopplung nicht
                # ungueltig. Der naechste Abgleich holt es nach.
                LOG.warning("Kopplung: Abgleich unvollstaendig (%s)",
                            abbruch.grund)
            if not sitzung.bestaetigt:
                raise Abbruch("fehler")
            name = hname or treffer.get("name") or ""
            kopplung_speichern(geraet, koppel, name)
            return name
        finally:
            sitzung.schliessen()
            self._sitzung = None


# ------------------------------------------------------------ Qt

def qt_bruecke(eltern=None):
    """Ein QObject mit Signal ereignis(str, object). melden() darf aus
    jedem Faden gerufen werden; das Signal kommt im Faden der Bruecke an."""
    from PySide6.QtCore import QObject, Signal

    class _Bruecke(QObject):
        ereignis = Signal(str, object)

        def melden(self, art, daten):
            self.ereignis.emit(art, dict(daten or {}))

    return _Bruecke(eltern)
