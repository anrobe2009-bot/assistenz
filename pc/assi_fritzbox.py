"""Assistenz - Fritzbox ueber TR-064.

Nur im Heimnetz, ohne Umweg ueber das Internet.

WAS DAS MODUL KANN

  Telefonbuch      wird einmal geholt und im Speicher gehalten
  Waehlhilfe       die Fritzbox baut die Verbindung auf, das
                   Telefon klingelt - der Rechner loest nur aus
  Anrufmonitor     eingehende Nummern werden im Telefonbuch
                   gesucht und der Name angesagt

WAS ES NICHT KANN, UND WARUM

Telefonieren ueber den Rechner. Das braucht SIP-Registrierung,
Echoausgleich und eine Bibliothek, die uebersetzt werden muss - ein
eigenes Vorhaben, siehe die Klasse Telefonie ganz unten.

ANMELDUNG

Die Fritzbox laeuft im Kennwort-Modus ohne eigene Benutzerkonten.
FRITZ_BENUTZER ist deshalb leer, und das ist kein Fehler, sondern
der Normalfall. TR-064 akzeptiert eine Anmeldung mit leerem
Benutzernamen und dem Kennwort. Ist ein Benutzername eingetragen,
wird er verwendet - beide Wege funktionieren ohne Codeaenderung.

Die Dienstpfade werden aus tr64desc.xml gelesen, nicht fest
verdrahtet: Sie unterscheiden sich je nach FritzOS.

Das Kennwort wird nie ins Log geschrieben, auch nicht bei einem
Fehler.

FEHLERBILDER

  keine Antwort auf Port 49000   TR-064 ist nicht freigeschaltet.
                                 Heimnetz, Netzwerk,
                                 Netzwerkeinstellungen, Haken bei
                                 Zugriff fuer Anwendungen.
  Antwort 401                    Kennwort stimmt nicht.
  Port 1012 geschlossen          Anrufmonitor am Telefon
                                 freischalten mit Raute 96 Stern 5
                                 Stern. Das geht nur ueber ein
                                 Telefon, das an der Fritzbox haengt,
                                 nicht in der Weboberflaeche.
"""

import hashlib
import re
import socket
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET

from PySide6.QtCore import QObject, QThread, Signal

from assi_ohr import basis, log
import assi_einstellungen as EINST

# Wie lange auf die Fritzbox gewartet wird. Im Heimnetz antwortet
# sie in Millisekunden; wer laenger braucht, ist nicht da.
ZEITGRENZE = 6.0

# Nach so vielen Sekunden wird das Telefonbuch neu geholt.
TELEFONBUCH_ALTER = 12 * 3600

_RAUM = "urn:dslforum-org:service:"


def _zugang():
    """Adresse, Benutzername und Kennwort aus .env.fritzbox."""
    werte = EINST.lade_env_fritzbox()
    adresse = (werte.get("FRITZ_ADRESSE")
               or "http://fritz.box:49000").rstrip("/")
    return (adresse,
            werte.get("FRITZ_BENUTZER", "") or "",
            werte.get("FRITZ_PASSWORT", "") or "")


def eingerichtet():
    """Wahr, wenn ein Kennwort hinterlegt ist.

    Ohne Kennwort meldet das Modul das einmal im Klartext und haelt
    sich danach still. Kein Abbruch des Programms."""
    return bool(_zugang()[2])


# -- Anmeldung -------------------------------------------------------

def _digest(benutzer, passwort, kopf, methode, pfad):
    """Baut den Digest-Kopf fuer eine SOAP-Anfrage.

    TR-064 verlangt Digest-Authentifizierung. Das Kennwort geht dabei
    nie im Klartext ueber die Leitung, sondern als Pruefsumme."""
    teile = dict(re.findall(r'(\w+)="([^"]*)"', kopf))
    bereich = teile.get("realm", "")
    zufall = teile.get("nonce", "")
    qop = teile.get("qop", "")
    opaque = teile.get("opaque")

    ha1 = hashlib.md5(
        ("%s:%s:%s" % (benutzer, bereich, passwort)).encode()).hexdigest()
    ha2 = hashlib.md5(("%s:%s" % (methode, pfad)).encode()).hexdigest()

    if qop:
        zaehler = "00000001"
        eigen = hashlib.md5(str(time.time()).encode()).hexdigest()[:16]
        antwort = hashlib.md5(
            ("%s:%s:%s:%s:%s:%s" % (ha1, zufall, zaehler, eigen,
                                    "auth", ha2)).encode()).hexdigest()
        kopfzeile = ('Digest username="%s", realm="%s", nonce="%s", '
                     'uri="%s", qop=auth, nc=%s, cnonce="%s", '
                     'response="%s"'
                     % (benutzer, bereich, zufall, pfad, zaehler,
                        eigen, antwort))
    else:
        antwort = hashlib.md5(
            ("%s:%s:%s" % (ha1, zufall, ha2)).encode()).hexdigest()
        kopfzeile = ('Digest username="%s", realm="%s", nonce="%s", '
                     'uri="%s", response="%s"'
                     % (benutzer, bereich, zufall, pfad, antwort))

    if opaque:
        kopfzeile += ', opaque="%s"' % opaque
    return kopfzeile


def _soap(adresse, benutzer, passwort, pfad, dienst, aktion, felder=None):
    """Ruft eine TR-064-Aktion auf und liefert die Antwort als XML.

    Zwei Anlaeufe: Der erste holt sich die 401 mit den Digest-Daten
    ab, der zweite meldet sich damit an. Anders sieht TR-064 das
    nicht vor."""
    hoehle = "".join("<%s>%s</%s>" % (k, v, k)
                     for k, v in (felder or {}).items())
    koerper = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        '<s:Body><u:%s xmlns:u="%s">%s</u:%s></s:Body></s:Envelope>'
        % (aktion, dienst, hoehle, aktion)).encode("utf-8")

    ziel = adresse + pfad
    kopf = {"Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": "%s#%s" % (dienst, aktion)}

    anfrage = urllib.request.Request(ziel, data=koerper, headers=kopf)
    try:
        with urllib.request.urlopen(anfrage, timeout=ZEITGRENZE) as a:
            return ET.fromstring(a.read())
    except urllib.error.HTTPError as e:
        if e.code != 401:
            raise
        herausforderung = e.headers.get("WWW-Authenticate", "")

    kopf["Authorization"] = _digest(benutzer, passwort, herausforderung,
                                    "POST", pfad)
    anfrage = urllib.request.Request(ziel, data=koerper, headers=kopf)
    with urllib.request.urlopen(anfrage, timeout=ZEITGRENZE) as a:
        return ET.fromstring(a.read())


_dienste = {}


def dienste_lesen(adresse=None):
    """Liest die Dienstpfade aus tr64desc.xml.

    Nicht fest verdrahten: Die Pfade unterscheiden sich je nach
    FritzOS-Stand."""
    global _dienste
    if _dienste:
        return _dienste
    adresse = adresse or _zugang()[0]
    try:
        with urllib.request.urlopen(adresse + "/tr64desc.xml",
                                    timeout=ZEITGRENZE) as a:
            baum = ET.fromstring(a.read())
    except Exception as e:
        log("Fritzbox tr64desc: %s" % e, "error")
        return {}
    raum = "{urn:dslforum-org:device-1-0}"
    gefunden = {}
    for dienst in baum.iter(raum + "service"):
        art = dienst.findtext(raum + "serviceType") or ""
        pfad = dienst.findtext(raum + "controlURL") or ""
        if art and pfad:
            gefunden[art] = pfad
    _dienste = gefunden
    return gefunden


def _pfad_fuer(name):
    """Der Steuerpfad eines Dienstes, etwa X_AVM-DE_OnTel."""
    for art, pfad in dienste_lesen().items():
        if name in art:
            return art, pfad
    return None, None


# -- Pruefung --------------------------------------------------------

def verbindung_pruefen(adresse=None, benutzer=None, passwort=None):
    """Prueft die Verbindung. Liefert wahr und einen Satz dazu.

    Wird vom Einstellungsfenster aufgerufen. Die Meldungen nennen
    beim Fehlschlag, was zu tun ist - eine Fehlernummer allein hilft
    niemandem weiter."""
    voreinstellung = _zugang()
    adresse = adresse or voreinstellung[0]
    benutzer = voreinstellung[1] if benutzer is None else benutzer
    passwort = voreinstellung[2] if passwort is None else passwort

    if not passwort:
        return False, ("Es ist kein Kennwort hinterlegt. "
                       "Trage es im Reiter Fritzbox ein.")
    art, pfad = _pfad_fuer("DeviceInfo")
    if not pfad:
        return False, ("Die Fritzbox antwortet nicht auf Port 49000. "
                       "Schalte TR-064 frei: Heimnetz, Netzwerk, "
                       "Netzwerkeinstellungen, Haken bei Zugriff "
                       "für Anwendungen.")
    try:
        antwort = _soap(adresse, benutzer, passwort, pfad, art,
                        "GetInfo")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return False, "Das Kennwort stimmt nicht."
        return False, "Die Fritzbox meldet einen Fehler: %s" % e.code
    except Exception as e:
        return False, "Keine Verbindung zur Fritzbox: %s" % e

    modell = "unbekannt"
    stand = ""
    for feld in antwort.iter():
        if feld.tag.endswith("NewModelName"):
            modell = feld.text or modell
        elif feld.tag.endswith("NewSoftwareVersion"):
            stand = feld.text or ""
    return True, "Verbunden mit %s%s." % (
        modell, ", FritzOS %s" % stand if stand else "")


# -- Telefonbuch -----------------------------------------------------

_buch = {"eintraege": {}, "intern": set(), "geholt": 0}


def _nummer_vereinheitlichen(nummer):
    """Macht Nummern vergleichbar.

    Leerzeichen, Bindestriche und Klammern raus, fuehrende Null durch
    die Landesvorwahl ersetzt. Ohne das findet 030 4567 nie die
    gespeicherte 49221 4567."""
    ziffern = re.sub(r"[^\d+]", "", nummer or "")
    if not ziffern:
        return ""
    land = EINST.lade_env_fritzbox().get("FRITZ_LAND", "49")
    if ziffern.startswith("+"):
        return ziffern[1:]
    if ziffern.startswith("00"):
        return ziffern[2:]
    if ziffern.startswith("0"):
        return land + ziffern[1:]
    return ziffern


# PATCH-MARKE telefonbuch-vorwahl
# Nummern der Fritzbox selbst. Sie rufen nie an und werden
# nie angerufen - in der Namenssuche stoeren sie nur.
INTERNE_NUMMERN = ("9", "50", "500", "600", "601", "602",
                   "603", "604", "605", "**9")


def _ist_intern(nummer, name):
    """Wahr bei Rundruf, Anrufbeantworter und AVM-Ansagen."""
    if nummer in INTERNE_NUMMERN:
        return True
    klein = (name or "").lower()
    return any(w in klein for w in
               ("rundruf", "anrufbeantworter", "avm ansage",
                "avm-ansage", "ansage (hd)"))


def _mit_vorwahl(nummer):
    """Eine Ortsnummer zusaetzlich mit Vorwahl.

    Wer in Koeln wohnt, speichert Koelner Nummern ohne
    Vorwahl. Die Fritzbox meldet eingehende Anrufe aber immer
    vollstaendig - ohne diese Ergaenzung wuerde der Anrufer
    nicht erkannt."""
    werte = EINST.lade_env_fritzbox()
    land = werte.get("FRITZ_LAND", "49")
    ort = werte.get("FRITZ_VORWAHL", "")
    if not ort or not nummer or not nummer.isdigit():
        return None
    # Beginnt sie schon mit der Landesvorwahl, ist sie
    # vollstaendig. Sehr kurze Nummern sind Kurzwahlen.
    if nummer.startswith(land) or len(nummer) < 4:
        return None
    if nummer.startswith(ort):
        return land + nummer
    return land + ort + nummer


def telefonbuch_holen(erzwingen=False):
    """Holt das Telefonbuch und haelt es im Speicher.

    Neu geholt nach zwoelf Stunden oder auf Zuruf."""
    if (not erzwingen and _buch["eintraege"]
            and time.time() - _buch["geholt"] < TELEFONBUCH_ALTER):
        return _buch["eintraege"]

    adresse, benutzer, passwort = _zugang()
    if not passwort:
        return {}
    art, pfad = _pfad_fuer("X_AVM-DE_OnTel")
    if not pfad:
        return {}

    try:
        antwort = _soap(adresse, benutzer, passwort, pfad, art,
                        "GetPhonebook", {"NewPhonebookID": "0"})
        verweis = None
        for feld in antwort.iter():
            if feld.tag.endswith("NewPhonebookURL"):
                verweis = feld.text
        if not verweis:
            return {}
        with urllib.request.urlopen(verweis, timeout=ZEITGRENZE) as a:
            baum = ET.fromstring(a.read())
    except Exception as e:
        log("Telefonbuch: %s" % e, "error")
        return _buch["eintraege"]

    gefunden = {}
    intern = set()
    for eintrag in baum.iter("contact"):
        name = eintrag.findtext("person/realName") or ""
        if not name:
            continue
        for nummer in eintrag.iter("number"):
            sauber = _nummer_vereinheitlichen(nummer.text)
            if not sauber:
                continue
            klar = name.strip()
            if _ist_intern(sauber, klar):
                # Bleibt im Buch, damit ein interner Ruf
                # trotzdem benannt wird - aber gekennzeichnet.
                intern.add(sauber)
            gefunden[sauber] = klar
            # Ortsnummern zusaetzlich mit Vorwahl, sonst
            # findet ein eingehender Anruf sie nicht.
            lang = _mit_vorwahl(sauber)
            if lang and lang not in gefunden:
                gefunden[lang] = klar

    _buch["eintraege"] = gefunden
    _buch["intern"] = intern
    _buch["geholt"] = time.time()
    log("Telefonbuch geholt: %d Nummern" % len(gefunden))
    return gefunden


def name_zu_nummer(nummer):
    """Wer ruft an. Liefert den Namen oder None."""
    buch = telefonbuch_holen()
    return buch.get(_nummer_vereinheitlichen(nummer))


def nummern_zu_name(gesucht):
    """Alle Nummern, deren Name passt. Liefert Paare aus Name und
    Nummer.

    Bei mehreren Treffern wird nachgefragt statt geraten - die
    falsche Person anzurufen faellt erst auf, wenn sie abnimmt."""
    gesucht = (gesucht or "").strip().lower()
    if not gesucht:
        return []
    treffer = []
    buch = telefonbuch_holen()
    intern = _buch.get("intern") or set()
    gesehen = set()
    for nummer, name in buch.items():
        if nummer in intern:
            continue
        if gesucht not in name.lower():
            continue
        # Dieselbe Person steht mit und ohne Vorwahl im Buch.
        # Zweimal nachzufragen waere unsinnig.
        if name in gesehen:
            continue
        gesehen.add(name)
        treffer.append((name, nummer))
    return treffer


# -- Waehlhilfe ------------------------------------------------------

def anrufen(nummer):
    """Laesst die Fritzbox die Verbindung aufbauen.

    Es wird nicht ueber den Rechner telefoniert. Der Rechner loest
    nur aus, danach klingelt das eigene Telefon und man nimmt ab."""
    adresse, benutzer, passwort = _zugang()
    if not passwort:
        return False, "Die Fritzbox ist noch nicht eingerichtet."
    art, pfad = _pfad_fuer("X_VoIP")
    if not pfad:
        return False, "Die Wählhilfe ist nicht erreichbar."
    try:
        _soap(adresse, benutzer, passwort, pfad, art,
              "X_AVM-DE_DialNumber", {"NewX_AVM-DE_PhoneNumber": nummer})
    except Exception as e:
        log("Waehlhilfe: %s" % e, "error")
        return False, "Der Anruf ließ sich nicht aufbauen."
    return True, "Dein Telefon klingelt gleich."


# -- Anrufmonitor ----------------------------------------------------

class Anrufmonitor(QThread):
    """Horcht auf Port 1012 und meldet eingehende Anrufe.

    Die Fritzbox schickt Zeilen mit Feldern, getrennt durch
    Strichpunkt. Ereignisse sind RING fuer eingehend, CALL fuer
    ausgehend, CONNECT und DISCONNECT.

    Bricht die Verbindung ab, wird nach dreissig Sekunden neu
    verbunden. Der Fehlschlag wird nur beim ersten Mal gemeldet -
    eine Fritzbox, die neu startet, soll nicht im Minutentakt ins Log
    schreiben."""

    anruf = Signal(str)
    # PATCH-MARKE anrufkachel
    # Zusaetzlich zur fertigen Ansage die Rohdaten: Die
    # Kachel braucht Nummer und Name einzeln, nicht den Satz.
    anruf_roh = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._laeuft = True
        self._gemeldet = False

    def stoppen(self):
        self._laeuft = False

    def run(self):
        werte = EINST.lade_env_fritzbox()
        if werte.get("FRITZ_MONITOR_AKTIV", "1") != "1":
            return
        rechner = re.sub(r"^https?://", "",
                         werte.get("FRITZ_ADRESSE", "fritz.box:49000"))
        rechner = rechner.split(":")[0]
        port = int(werte.get("FRITZ_MONITOR_PORT", "1012"))

        while self._laeuft:
            try:
                with socket.create_connection((rechner, port),
                                              timeout=10) as draht:
                    log("Anrufmonitor verbunden.")
                    self._gemeldet = False
                    draht.settimeout(1.0)
                    rest = ""
                    while self._laeuft:
                        try:
                            roh = draht.recv(4096)
                        except socket.timeout:
                            continue
                        if not roh:
                            break
                        rest += roh.decode("latin-1", "ignore")
                        while "\n" in rest:
                            zeile, rest = rest.split("\n", 1)
                            self._zeile(zeile.strip())
            except Exception as e:
                if not self._gemeldet:
                    log("Anrufmonitor nicht erreichbar: %s. "
                        "Port mit Raute 96 Stern 5 Stern freischalten."
                        % e, "warning")
                    self._gemeldet = True
            for _ in range(30):
                if not self._laeuft:
                    return
                time.sleep(1)

    def _zeile(self, zeile):
        if not zeile:
            return
        felder = zeile.split(";")
        if len(felder) < 4 or felder[1] != "RING":
            return
        nummer = felder[3] if len(felder) > 3 else ""
        self.anruf_roh.emit(nummer, name_zu_nummer(nummer) or "")
        self.anruf.emit(self._ansage(nummer))

    def _ansage(self, nummer):
        """Wer anruft, als Satz.

        Steht ein Name im Telefonbuch, wird der genannt. Sonst die
        Nummer in Ziffern - und ohne die eigene Vorwahl, die man bei
        jedem zweiten Anruf ohnehin nicht hoeren will."""
        if not nummer:
            return "Da ruft jemand an, die Nummer wird nicht übertragen."
        name = name_zu_nummer(nummer)
        if name:
            return "%s ruft an." % name
        eigene = EINST.lade_env_fritzbox().get("FRITZ_VORWAHL", "")
        anzeige = nummer
        if eigene and anzeige.startswith("0" + eigene):
            anzeige = anzeige[len(eigene) + 1:]
        return "Anruf von %s." % " ".join(anzeige)


# -- Noch nicht gebaut -----------------------------------------------

class Telefonie:
    """Telefonieren ueber den Rechner - bewusst nicht gebaut.

    WAS SIE KOENNEN SOLLTE

    Anrufe am Rechner annehmen und fuehren, ueber Mikrofon und
    Lautsprecher, ohne dass ein Telefon in die Hand genommen wird.

    WELCHER WEG GEPRUEFT WURDE

    SIP-Registrierung an der Fritzbox als eigenes Nebenstellengeraet.
    Technisch moeglich, aber es braucht eine SIP-Bibliothek, die auf
    diesem Rechner uebersetzt werden muesste, dazu Echoausgleich -
    ohne den hoert der Anrufer sich selbst - und eine Behandlung von
    Aussetzern in der Tonuebertragung.

    WARUM SIE NOCH NICHT GEBAUT IST

    Das ist ein eigenes Vorhaben von mehreren Tagen und beruehrt den
    Rest des Programms kaum. Solange die Waehlhilfe funktioniert und
    das eigene Telefon klingelt, ist der Gewinn klein.

    Nummern sperren und auf Mailbox umleiten gehoert ebenfalls
    hierher - dafuer gibt es in TR-064 den Dienst
    X_AVM-DE_OnTel mit SetCallBarring.
    """
    pass
