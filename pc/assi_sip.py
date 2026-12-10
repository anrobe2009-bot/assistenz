# SIP-Dienst. Laeuft als eigener Prozess unter Python 3.12, weil es
# fertige PJSIP-Pakete nur bis 3.12 gibt. Meldet sich als IP-Telefon
# an der Fritzbox an, bleibt angemeldet und nimmt Befehle ueber einen
# lokalen Socket entgegen.
#
# Alle PJSIP-Aufrufe laufen im Hauptthread. Ein Rueckruf aus einem
# fremden Thread reisst den Prozess ohne Meldung ab.
#
# Befehle, je eine JSON-Zeile:
#   {"befehl": "waehlen", "nummer": "**610", "ansage": "<wav>"}
#   {"befehl": "annehmen"}
#   {"befehl": "auflegen"}
#   {"befehl": "dtmf", "ziffern": "12"}
#   {"befehl": "status"}
#
# Ereignisse, je eine JSON-Zeile an alle verbundenen Clients:
#   {"ereignis": "angemeldet", "code": 200}
#   {"ereignis": "klingelt", "nummer": "030...", "name": "..."}
#   {"ereignis": "verbunden"}
#   {"ereignis": "beendet", "grund": "..."}
#   {"ereignis": "dtmf", "ziffer": "1"}

import json
import os
import queue
import re
import socket
import sys
import threading
import time

ORDNER = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(ORDNER, ".env.fritzbox")
LOG = os.path.join(ORDNER, "assi_sip_log.txt")

PORT = 8711
ECHO_MS = 200
# PATCH-MARKE: sip-geraete-13-august
# Die Namen kommen aus einstellungen.json unter geraete. Direkt
# aus der Datei gelesen, nicht ueber assi_einstellungen: Dieser
# Dienst laeuft unter einer eigenen Python-Fassung, in der nicht
# dieselben Pakete liegen.
def _geraet(schluessel, vorgabe):
    """Ein Geraetename aus den Einstellungen, sonst die Vorgabe."""
    try:
        import json as _json
        pfad = os.path.join(ORDNER, "einstellungen.json")
        with open(pfad, "r", encoding="utf-8") as datei:
            daten = _json.load(datei)
        wert = (daten.get("geraete") or {}).get(schluessel)
        if isinstance(wert, str) and wert.strip():
            return wert.strip()
    except Exception:
        pass
    return vorgabe


# Immer nur ein Namensbestandteil, nie eine Nummer: Die Nummern
# verschieben sich beim Ab- und Anstecken eines Geraets.
MIKROFON = _geraet("mikrofon", "Sennheiser")
KOPFHOERER = _geraet("kopfhoerer", "Sennheiser")
# PATCH-MARKE: notruf-ton-12-august
# Die Lautsprecher des Monitors. Ueber sie spricht auch der
# Assistent - im Notfall liegen die Kopfhoerer daneben.
LAUTSPRECHER = _geraet("lautsprecher", "S39C")

# PATCH-MARKE: telefon-linux-17-oktober
# Unter Linux laufen alle Tongeraete ueber den Tonserver (PulseAudio oder
# PipeWire). pjsua2 listet dafuer ALSA-Geraete, darunter "pulse" und
# "pipewire" (gemessen mit pjsua2 2.15.1). Der Systemstandard gilt, ein
# gewaehltes Mikrofon kommt ueber PULSE_SOURCE (der Assistent setzt die
# Variable, siehe assi_telefon).
LINUX_GERAETE = ("pulse", "pipewire", "default")


def geraetewahl(infos, linux, mikrofon_name, kopfhoerer_name,
                eigene_wahl=False):
    """Waehlt Eingang und Ausgang aus der Geraeteliste.

    infos: Liste von (Name, Eingaenge, Ausgaenge) in Reihenfolge der
    Geraetenummern. Gibt (ein, aus) als Nummern oder None zurueck.

    Unter Linux gilt der Systemstandard ueber das ALSA-Geraet pulse (ersatzweise
    pipewire, default); nur eine ausdrueckliche Wahl in den
    Einstellungen (eigene_wahl) sucht nach dem Namen. Sonst (Windows)
    der Namensbestandteil wie bisher."""
    ein = aus = None
    if linux and not eigene_wahl:
        for wunsch in LINUX_GERAETE:
            for i, (name, n_ein, n_aus) in enumerate(infos):
                if name.lower() == wunsch:
                    if ein is None and n_ein > 0:
                        ein = i
                    if aus is None and n_aus > 0:
                        aus = i
            if ein is not None and aus is not None:
                break
        return ein, aus
    for i, (name, n_ein, n_aus) in enumerate(infos):
        if ein is None and n_ein > 0 and mikrofon_name.lower() in name.lower():
            ein = i
        if aus is None and n_aus > 0 and kopfhoerer_name.lower() in name.lower():
            aus = i
    return ein, aus


def geraete_zusammenfassung(infos):
    """Eine Logzeile: Anzahl und Namen der Geraete, nichts Weiteres."""
    mit_ein = sum(1 for _n, e, _a in infos if e > 0)
    mit_aus = sum(1 for _n, _e, a in infos if a > 0)
    return ("Audiogeraete: %d, davon %d mit Eingang, %d mit Ausgang: %s"
            % (len(infos), mit_ein, mit_aus,
               ", ".join(n for n, _e, _a in infos)))


def hangup_code(bestaetigt, richtung):
    """SIP-Code fuers Auflegen: Steht das Gespraech noch nicht (der
    Ruf geht noch hinaus oder klingelt noch), bricht ein ausgehender
    Ruf mit 487 ab (CANCEL) und ein eingehender mit 603; im Gespraech
    gilt der Standard (BYE, 0)."""
    if bestaetigt:
        return 0
    return 487 if richtung == "aus" else 603


def grund_zu_ende(code, war_verbunden, richtung):
    """Das Ende eines Anrufs als Wort: aufgelegt, besetzt oder
    nicht_erreichbar (aus dem SIP-Code)."""
    if war_verbunden:
        return "aufgelegt"
    if code in (486, 600, 603):
        return "besetzt"
    if richtung == "aus":
        return "nicht_erreichbar"
    return "aufgelegt"


# PATCH-MARKE: notruf-kette-08-dezember
# Der Sicherheitsgurt des Testmodus. Steht hier, weil der Dienst die
# Nummer unmittelbar vor dem Waehlen prueft: Egal wer waehlen laesst,
# im Testmodus erreicht der Dienst nie 110 oder 112.
NOTRUFNUMMERN = ("110", "112")


def nummer_ist_notruf(nummer):
    """Ist das eine Notrufnummer? Fuehrende Nullen (Amtsholung) und die
    Landeskennzahl 49 zaehlen nicht als Unterschied."""
    ziffern = "".join(z for z in str(nummer or "") if z.isdigit())
    ziffern = ziffern.lstrip("0")
    if ziffern.startswith("49"):
        ziffern = ziffern[2:].lstrip("0")
    return ziffern in NOTRUFNUMMERN


def testmodus_an():
    """Steht der Notruf-Testmodus in den Einstellungen auf an?

    Direkt aus der Datei gelesen, bei jeder Frage neu: Ein Schalter,
    der erst nach einem Neustart wirkt, waere beim Sicherheitsgurt
    eine Falle. Ist die Datei nicht lesbar, gilt der Testmodus als an
    (lieber ein nicht gewaehlter Notruf im Test als ein echter)."""
    pfad = os.path.join(ORDNER, "einstellungen.json")
    if not os.path.exists(pfad):
        return False
    try:
        with open(pfad, "r", encoding="utf-8") as datei:
            daten = json.load(datei)
    except Exception:
        return True
    notruf = daten.get("notruf") if isinstance(daten, dict) else None
    return bool(isinstance(notruf, dict) and notruf.get("testmodus"))


def waehlen_erlaubt(nummer):
    """Zentrale Pruefung direkt vor dem Waehlen: (erlaubt, grund)."""
    if nummer_ist_notruf(nummer) and testmodus_an():
        return False, "Testmodus: 110 und 112 werden nicht gewaehlt"
    return True, ""


def ansage_loeschen(pfad):
    """Loescht eine Notrufansage-Datei. Nur Dateien, die so heissen -
    der Dienst loescht nichts anderes, was ihm jemand schickt."""
    try:
        name = os.path.basename(pfad or "")
        if name.startswith("notrufansage") and name.endswith(".wav") \
                and os.path.isfile(pfad):
            os.remove(pfad)
            return True
    except Exception:
        pass
    return False


class AnrufAnsage:
    """Die Ansage, die zu genau einem Anruf gehoert.

    Sie wird erst freigegeben, wenn der Anruf CONFIRMED ist - vorher
    (Freizeichen, Fruehton, Anrufbeantworter-Ansage der Gegenseite)
    hoert sie niemand. Sie laeuft hoechstens einmal und wird am Ende
    des Anrufs geloescht, damit sie im naechsten Gespraech nicht
    wieder auftaucht."""

    def __init__(self, datei=""):
        self.datei = datei or ""
        self.gespielt = False

    def freigeben(self, bestaetigt):
        """Der Pfad, wenn er jetzt gespielt werden darf, sonst ''."""
        if not bestaetigt or self.gespielt or not self.datei:
            return ""
        if not os.path.exists(self.datei):
            return ""
        self.gespielt = True
        return self.datei

    def loeschen(self):
        ansage_loeschen(self.datei)
        self.datei = ""


class DtmfSammler:
    """Merkt sich Tastendruecke und verwirft Doppelmeldungen.

    PJSIP kann dieselbe Taste ueber zwei Rueckrufe melden."""

    def __init__(self, uhr=time.time, frist=0.3):
        self._uhr = uhr
        self._frist = frist
        self._zuletzt = ("", 0.0)

    def neu(self, ziffer):
        ziffer = str(ziffer or "")[:1]
        if not ziffer:
            return ""
        jetzt = self._uhr()
        if ziffer == self._zuletzt[0] and \
                jetzt - self._zuletzt[1] < self._frist:
            return ""
        self._zuletzt = (ziffer, jetzt)
        return ziffer


# Wird von aussen gefuellt, damit der Hauptthread allein arbeitet
EINGANG = queue.Queue()

# Verbundene Clients, nur der Hauptthread schreibt hinein
CLIENTS = []
CLIENTS_SPERRE = threading.Lock()


def log(text):
    zeile = "%s  %s" % (time.strftime("%H:%M:%S"), text)
    print(zeile, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as datei:
            datei.write(zeile + "\n")
    except Exception:
        pass


def lies_env():
    werte = {}
    if not os.path.exists(ENV):
        return werte
    with open(ENV, "r", encoding="utf-8", errors="replace") as datei:
        for zeile in datei:
            zeile = zeile.strip()
            if not zeile or zeile.startswith("#") or "=" not in zeile:
                continue
            schluessel, wert = zeile.split("=", 1)
            werte[schluessel.strip()] = wert.strip()
    return werte


def melde(daten):
    """Ereignis an alle verbundenen Clients schicken."""
    zeile = (json.dumps(daten, ensure_ascii=False) + "\n").encode("utf-8")
    with CLIENTS_SPERRE:
        tot = []
        for verbindung in CLIENTS:
            try:
                verbindung.sendall(zeile)
            except Exception:
                tot.append(verbindung)
        for verbindung in tot:
            CLIENTS.remove(verbindung)
            try:
                verbindung.close()
            except Exception:
                pass


def zerlege_uri(uri):
    """Nummer und Anzeigename aus einer SIP-Adresse holen."""
    name = ""
    nummer = ""
    treffer = re.match(r'^\s*"?([^"<]*)"?\s*<', uri or "")
    if treffer:
        name = treffer.group(1).strip()
    treffer = re.search(r'sip:([^@;>]+)', uri or "")
    if treffer:
        nummer = treffer.group(1).strip()
    return nummer, name


def lauscher():
    """Nimmt Verbindungen an und legt Befehle in die Warteschlange."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", PORT))
    server.listen(5)
    log("Lausche auf 127.0.0.1:%d" % PORT)

    while True:
        try:
            verbindung, _ = server.accept()
        except Exception:
            break
        with CLIENTS_SPERRE:
            CLIENTS.append(verbindung)
        threading.Thread(target=leser, args=(verbindung,),
                         daemon=True).start()


def leser(verbindung):
    puffer = b""
    try:
        while True:
            stueck = verbindung.recv(4096)
            if not stueck:
                break
            puffer += stueck
            while b"\n" in puffer:
                zeile, puffer = puffer.split(b"\n", 1)
                zeile = zeile.strip()
                if not zeile:
                    continue
                try:
                    EINGANG.put(json.loads(zeile.decode("utf-8")))
                except Exception as fehler:
                    log("Unlesbarer Befehl: %s" % fehler)
    except Exception:
        pass
    finally:
        with CLIENTS_SPERRE:
            if verbindung in CLIENTS:
                CLIENTS.remove(verbindung)
        try:
            verbindung.close()
        except Exception:
            pass


# Der Leser-Faden kommt an die Umschaltung nur ueber eine
# Ablage heran - sie entsteht erst beim Start der Bibliothek.
geraete = {}


def main():
    werte = lies_env()
    registrar = werte.get("SIP_REGISTRAR", "")
    benutzer = werte.get("SIP_BENUTZER", "")
    kennwort = werte.get("SIP_KENNWORT", "")

    if not (registrar and benutzer and kennwort):
        log("FEHLER: SIP-Angaben unvollstaendig in .env.fritzbox")
        return

    import pjsua2 as pj

    lage = {
        "angemeldet": False,
        "anruf": None,
        "richtung": "",
        "nummer": "",
        "name": "",
        "verbunden_seit": 0.0,
        # PATCH-MARKE: ansage-12-august
        # Die Datei, die beim Verbinden in die Leitung geht.
        "ansage": "",
    }

    # Der Spieler muss am Leben bleiben, solange er laeuft -
    # eine oertliche Variable wuerde eingesammelt und die
    # Wiedergabe braeche mitten im Satz ab.
    spieler = {}
    dtmf_sammler = DtmfSammler()

    def ansage_spielen(anruf, ton):
        """Spielt die Ansage dieses Anrufs - nur nach CONFIRMED."""
        try:
            bestaetigt = (anruf.getInfo().state
                          == pj.PJSIP_INV_STATE_CONFIRMED)
        except Exception:
            bestaetigt = False
        gebunden = getattr(anruf, "ansage", None)
        datei = gebunden.freigeben(bestaetigt) if gebunden else ""
        if not datei:
            return
        try:
            abspieler = pj.AudioMediaPlayer()
            abspieler.createPlayer(datei, pj.PJMEDIA_FILE_NO_LOOP)
            abspieler.startTransmit(ton)
            spieler["laeuft"] = abspieler
            log("Ansage laeuft")
        except Exception as fehler:
            log("Ansage fehlgeschlagen: %s" % type(fehler).__name__)

    def ton_verbinden(anruf):
        if lage.get("stumm"):
            # Wird nur zum Weiterverbinden angenommen -
            # der Anrufer soll nicht in den Raum hoeren.
            return
        try:
            info = anruf.getInfo()
            for i, medium in enumerate(info.media):
                if medium.type != pj.PJMEDIA_TYPE_AUDIO:
                    continue
                if medium.status != pj.PJSUA_CALL_MEDIA_ACTIVE:
                    continue
                ton = anruf.getAudioMedia(i)
                verwaltung = ep.audDevManager()
                ton.startTransmit(verwaltung.getPlaybackDevMedia())
                # Die Ansage laeuft zusaetzlich zum Mikrofon, nicht
                # statt seiner: Der Benutzer soll mitreden koennen. Sie
                # wird erst nach CONFIRMED freigegeben.
                ansage_spielen(anruf, ton)
                verwaltung.getCaptureDevMedia().startTransmit(ton)
                log("Ton verbunden")
        except Exception as fehler:
            log("Ton-Fehler: %s" % fehler)

    class Anruf(pj.Call):
        # Die Ansage dieses einen Anrufs (AnrufAnsage) und der
        # Sammler fuer Tastendruecke der Gegenseite.
        ansage = None

        def onDtmfDigit(self, prm):
            self._taste(getattr(prm, "digit", ""))

        def onDtmfEvent(self, prm):
            # Neuere PJSIP-Fassungen melden hier; Doppelmeldungen
            # fangen wir ab. Gezaehlt wird nur der Tastenbeginn.
            self._taste(getattr(prm, "digit", ""))

        def _taste(self, ziffer):
            ziffer = dtmf_sammler.neu(ziffer)
            if not ziffer:
                return
            # Nur die Ziffer, nie eine Nummer oder ein Name.
            log("Taste empfangen")
            melde({"ereignis": "dtmf", "ziffer": ziffer})

        def onCallState(self, prm):
            try:
                info = self.getInfo()
            except Exception:
                return
            zustand = info.state
            log("Anrufzustand: %s" % info.stateText)

            if zustand == pj.PJSIP_INV_STATE_EARLY:
                # Bei der Gegenseite klingelt es.
                if lage["richtung"] == "aus" and not lage.get("ruft"):
                    lage["ruft"] = True
                    melde({"ereignis": "ruft"})

            if zustand == pj.PJSIP_INV_STATE_CONFIRMED:
                if lage.get("umleitziel"):
                    ziel = lage.pop("umleitziel")
                    # Die Box braucht einen Moment, bis der Ruf
                    # fertig aufgebaut ist. Sofortiges Weiter-
                    # verbinden verwirft sie stillschweigend.
                    time.sleep(0.6)
                    try:
                        self.xfer("sip:%s@%s"
                                  % (ziel, registrar),
                                  pj.CallOpParam())
                        log("Weiterverbunden")
                    except Exception as fehler:
                        log("Weiterverbinden fehlgeschlagen: %s" % fehler)
                    return
                lage["verbunden_seit"] = time.time()
                # Erst jetzt gibt es eine Leitung: Die Ansage wird
                # freigegeben, falls der Ton schon vorher stand.
                try:
                    ton_verbinden(self)
                except Exception as fehler:
                    log("Ton nach CONFIRMED: %s" % type(fehler).__name__)
                melde({"ereignis": "verbunden",
                       "nummer": lage["nummer"],
                       "name": lage["name"]})

            elif zustand == pj.PJSIP_INV_STATE_DISCONNECTED:
                # PATCH-MARKE sipgrund
                grund = info.lastReason or ""
                # Ohne diese Zeile sahen besetzt, abgelehnt und
                # selbst aufgelegt im Log alle gleich aus.
                log("Beendet mit %s %s" % (info.lastStatusCode,
                                           grund))
                war = bool(lage["verbunden_seit"])
                melde({"ereignis": "beendet", "grund": grund,
                       "code": info.lastStatusCode,
                       "ende": grund_zu_ende(info.lastStatusCode, war,
                                             lage["richtung"]),
                       "verbunden": war,
                       "richtung": lage["richtung"]})
                lage.pop("ruft", None)
                # Die Ansage gehoert zu diesem Anruf und endet mit ihm.
                if self.ansage is not None:
                    self.ansage.loeschen()
                spieler.pop("laeuft", None)
                lage["anruf"] = None
                lage["stumm"] = False
                lage.pop("umleitziel", None)
                lage["richtung"] = ""
                lage["nummer"] = ""
                lage["name"] = ""
                lage["verbunden_seit"] = 0.0

        def onCallMediaState(self, prm):
            ton_verbinden(self)

    class Konto(pj.Account):
        def onRegState(self, prm):
            lage["angemeldet"] = (prm.code == 200)
            log("Anmeldung: %s" % prm.code)
            melde({"ereignis": "angemeldet", "code": prm.code})

        def onIncomingCall(self, prm):
            if lage["anruf"] is not None:
                # Schon im Gespraech - abweisen
                abweiser = Anruf(self, prm.callId)
                param = pj.CallOpParam()
                param.statusCode = pj.PJSIP_SC_BUSY_HERE
                try:
                    abweiser.hangup(param)
                except Exception:
                    pass
                return

            anruf = Anruf(self, prm.callId)
            lage["anruf"] = anruf
            lage["richtung"] = "ein"

            try:
                info = anruf.getInfo()
                nummer, name = zerlege_uri(info.remoteUri)
            except Exception:
                nummer, name = "", ""
            lage["nummer"] = nummer
            lage["name"] = name

            log("Eingehender Anruf")

            # Der Gegenseite melden, dass es klingelt
            try:
                param = pj.CallOpParam()
                param.statusCode = pj.PJSIP_SC_RINGING
                anruf.answer(param)
            except Exception as fehler:
                log("Klingelmeldung fehlgeschlagen: %s" % fehler)

            melde({"ereignis": "klingelt", "nummer": nummer,
                   "name": name})

    ep = pj.Endpoint()
    konto = None

    try:
        ep.libCreate()

        cfg = pj.EpConfig()
        # Stufe 3: keine SIP-Nachrichten im Log (sie enthalten Nummern).
        cfg.logConfig.level = 3
        cfg.logConfig.consoleLevel = 0
        cfg.logConfig.filename = os.path.join(ORDNER, "sip_log.txt")
        cfg.uaConfig.userAgent = "Assistenz"
        cfg.medConfig.ecTailLen = ECHO_MS
        cfg.uaConfig.threadCnt = 0
        cfg.uaConfig.mainThreadOnly = True
        ep.libInit(cfg)

        tcfg = pj.TransportConfig()
        tcfg.port = 0
        ep.transportCreate(pj.PJSIP_TRANSPORT_UDP, tcfg)
        ep.libStart()

        # Tongeraete: Linux ueber pulse/pipewire (Systemstandard),
        # sonst ueber den Namen, nie ueber die Nummer.
        verwaltung = ep.audDevManager()
        infos = []
        for i in range(verwaltung.getDevCount()):
            info = verwaltung.getDevInfo(i)
            infos.append((info.name, info.inputCount, info.outputCount))
        log(geraete_zusammenfassung(infos))
        linux = sys.platform.startswith("linux")
        ein, aus = geraetewahl(
            infos, linux, MIKROFON, KOPFHOERER,
            eigene_wahl=bool(os.environ.get("PULSE_SOURCE")))
        if ein is not None:
            verwaltung.setCaptureDev(ein)
        if aus is not None:
            verwaltung.setPlaybackDev(aus)
        # Echo-Unterdrueckung an (Laenge des Echos in Millisekunden).
        try:
            verwaltung.setEcOptions(ECHO_MS, 0)
        except Exception as fehler:
            log("Echo-Unterdrueckung: %s" % type(fehler).__name__)
        log("Audio: Eingang %s, Ausgang %s, Echo %d ms, eigene "
            "Mikrofonwahl %s"
            % (("[%d]" % ein) if ein is not None else "Systemstandard",
               ("[%d]" % aus) if aus is not None else "Systemstandard",
               ECHO_MS,
               "ja" if os.environ.get("PULSE_SOURCE") else "nein"))

        def ton_umschalten(wohin):
            """Waehlt das Ausgabegeraet neu.

            Immer ueber einen Namensbestandteil, nie ueber
            die Nummer: Die Nummern verschieben sich beim
            Ab- und Anstecken eines Geraets."""
            suche = (LAUTSPRECHER if wohin == "lautsprecher"
                     else KOPFHOERER)
            for index in range(verwaltung.getDevCount()):
                info = verwaltung.getDevInfo(index)
                if info.outputCount > 0 and \
                        suche.lower() in info.name.lower():
                    verwaltung.setPlaybackDev(index)
                    log("Ton auf %s [%d]" % (wohin, index))
                    return True
            log("Kein Geraet fuer %s gefunden" % wohin)
            return False

        geraete["umschalten"] = ton_umschalten

        acfg = pj.AccountConfig()
        acfg.idUri = "sip:%s@%s" % (benutzer, registrar)
        acfg.regConfig.registrarUri = "sip:%s" % registrar
        acfg.regConfig.timeoutSec = 300
        acfg.sipConfig.authCreds.append(
            pj.AuthCredInfo("digest", "*", benutzer, 0, kennwort))

        konto = Konto()
        konto.create(acfg)
        log("Dienst laeuft")

        threading.Thread(target=lauscher, daemon=True).start()

        while True:
            ep.libHandleEvents(50)

            try:
                auftrag = EINGANG.get_nowait()
            except queue.Empty:
                continue

            befehl = (auftrag.get("befehl") or "").lower()

            if befehl == "waehlen":
                nummer = (auftrag.get("nummer") or "").strip()
                if not nummer:
                    melde({"ereignis": "fehler",
                           "text": "keine Nummer"})
                elif lage["anruf"] is not None:
                    melde({"ereignis": "fehler",
                           "text": "schon im Gespraech"})
                else:
                    erlaubt, grund = waehlen_erlaubt(nummer)
                    if not erlaubt:
                        # Sicherheitsgurt: Im Testmodus wird nie 110
                        # oder 112 gewaehlt, von wem auch immer.
                        log("Waehlen verweigert: %s" % grund)
                        ansage_loeschen(auftrag.get("ansage") or "")
                        melde({"ereignis": "fehler", "text": grund})
                        continue
                    try:
                        anruf = Anruf(konto)
                        # Die Ansage dieses Anrufs: aus dem Befehl,
                        # sonst die vorgemerkte (alter Weg).
                        anruf.ansage = AnrufAnsage(
                            (auftrag.get("ansage") or "").strip()
                            or lage.get("ansage") or "")
                        lage["ansage"] = ""
                        lage["anruf"] = anruf
                        lage["richtung"] = "aus"
                        lage["nummer"] = nummer
                        lage["name"] = auftrag.get("name") or ""
                        anruf.makeCall("sip:%s@%s" % (nummer, registrar),
                                       pj.CallOpParam(True))
                        log("Waehle")
                    except Exception as fehler:
                        try:
                            anruf.ansage.loeschen()
                        except Exception:
                            pass
                        lage["anruf"] = None
                        log("Waehlen fehlgeschlagen: %s" % fehler)
                        melde({"ereignis": "fehler",
                               "text": str(fehler)})

            elif befehl == "ansage":
                # PATCH-MARKE: ansage-12-august
                # Nur vormerken. Abgespielt wird beim
                # Verbinden - vorher gibt es keine Leitung.
                datei = (auftrag.get("datei") or "").strip()
                lage["ansage"] = datei
                melde({"ereignis": "status",
                       "ansage": bool(datei)})

            elif befehl == "ton":
                # PATCH-MARKE: ton-befehl-12-august
                # Beim Notruf auf die Lautsprecher, danach
                # zurueck auf die Kopfhoerer.
                wohin = (auftrag.get("wohin")
                         or "kopfhoerer").lower()
                schalten = geraete.get("umschalten")
                if schalten is None:
                    melde({"ereignis": "fehler",
                           "text": "Ton nicht umschaltbar"})
                else:
                    gelungen = schalten(wohin)
                    melde({"ereignis": "status",
                           "ton": wohin,
                           "gelungen": bool(gelungen)})

            elif befehl == "annehmen":
                if lage["anruf"] is None:
                    melde({"ereignis": "fehler", "text": "kein Anruf"})
                else:
                    try:
                        param = pj.CallOpParam()
                        param.statusCode = pj.PJSIP_SC_OK
                        lage["anruf"].answer(param)
                        log("Angenommen")
                    except Exception as fehler:
                        log("Annehmen fehlgeschlagen: %s" % fehler)

            elif befehl == "ablehnen":
                # EINBAU-KENNUNG ablehnen-mit-besetzt
                # Besetzt statt auflegen: die uebrigen
                # Telefone im Haus klingeln weiter.
                if lage["anruf"] is None:
                    melde({"ereignis": "fehler",
                           "text": "kein Anruf"})
                else:
                    try:
                        param = pj.CallOpParam()
                        param.statusCode = pj.PJSIP_SC_DECLINE
                        lage["anruf"].hangup(param)
                        log("Abgewiesen")
                    except Exception as fehler:
                        log("Ablehnen fehlgeschlagen: %s"
                            % fehler)

            elif befehl == "umleiten":
                # EINBAU-KENNUNG umleiten-per-refer
                # Die Box folgt keinem 302. Also annehmen
                # und sofort weiterverbinden, wie mit der
                # Rueckfragetaste an einem Telefon.
                ziel = (auftrag.get("ziel") or "**601")
                if lage["anruf"] is None:
                    melde({"ereignis": "fehler",
                           "text": "kein Anruf"})
                else:
                    try:
                        lage["stumm"] = True
                        param = pj.CallOpParam()
                        param.statusCode = pj.PJSIP_SC_OK
                        lage["anruf"].answer(param)
                        lage["umleitziel"] = ziel
                        log("Angenommen zum Umleiten")
                    except Exception as fehler:
                        lage["stumm"] = False
                        log("Umleiten fehlgeschlagen: %s"
                            % fehler)
                        melde({"ereignis": "fehler",
                               "text": str(fehler)})

            elif befehl == "auflegen":
                # Kein Rest fuer das naechste Gespraech.
                ansage_loeschen(lage.get("ansage") or "")
                lage["ansage"] = ""
                spieler.pop("laeuft", None)
                if lage["anruf"] is not None and \
                        getattr(lage["anruf"], "ansage", None):
                    lage["anruf"].ansage.loeschen()
                if lage["anruf"] is None:
                    melde({"ereignis": "fehler", "text": "kein Anruf"})
                else:
                    try:
                        param = pj.CallOpParam(True)
                        try:
                            bestaetigt = (lage["anruf"].getInfo().state
                                          >= pj.PJSIP_INV_STATE_CONFIRMED)
                        except Exception:
                            bestaetigt = True
                        code = hangup_code(bestaetigt, lage["richtung"])
                        if code:
                            param.statusCode = code
                        lage["anruf"].hangup(param)
                        # Diese Zeile steht im Auflegen-Befehl:
                        # Sie bedeutet, dass hier aufgelegt wurde,
                        # nicht am anderen Ende.
                        log("Auflegen von hier aus")
                    except Exception as fehler:
                        # Der Anruf laesst sich nicht sauber beenden (zum
                        # Beispiel schon weg): Zustand aufraeumen und das
                        # Ende melden, damit die Oberflaeche nicht in
                        # "Gespraech" haengen bleibt. Der Dienst lebt weiter.
                        log("Auflegen fehlgeschlagen: %s"
                            % type(fehler).__name__)
                        war = bool(lage["verbunden_seit"])
                        richtung = lage["richtung"]
                        lage["anruf"] = None
                        lage["verbunden_seit"] = 0.0
                        lage["richtung"] = ""
                        lage["nummer"] = ""
                        lage["name"] = ""
                        lage.pop("ruft", None)
                        melde({"ereignis": "beendet", "grund": "aufgelegt",
                               "code": 0, "ende": "aufgelegt",
                               "verbunden": war, "richtung": richtung})

            elif befehl == "dtmf":
                ziffern = (auftrag.get("ziffern") or "").strip()
                if lage["anruf"] is None:
                    melde({"ereignis": "fehler", "text": "kein Anruf"})
                elif ziffern:
                    try:
                        lage["anruf"].dialDtmf(ziffern)
                        log("Ziffern gesendet: %d" % len(ziffern))
                    except Exception as fehler:
                        log("Ziffern fehlgeschlagen: %s" % fehler)

            elif befehl == "status":
                dauer = 0
                if lage["verbunden_seit"]:
                    dauer = int(time.time() - lage["verbunden_seit"])
                melde({"ereignis": "status",
                       "angemeldet": lage["angemeldet"],
                       "im_gespraech": lage["anruf"] is not None,
                       "richtung": lage["richtung"],
                       "nummer": lage["nummer"],
                       "name": lage["name"],
                       "dauer": dauer})

            elif befehl == "ende":
                log("Beende auf Befehl")
                break

            else:
                melde({"ereignis": "fehler",
                       "text": "unbekannter Befehl %s" % befehl})

    except KeyboardInterrupt:
        log("Abbruch durch Tastatur")
    except Exception as fehler:
        log("FEHLER: %s" % fehler)
    finally:
        try:
            if lage.get("anruf") is not None:
                try:
                    lage["anruf"].hangup(pj.CallOpParam(True))
                except Exception:
                    pass
                for _ in range(20):
                    ep.libHandleEvents(50)
            if konto is not None:
                konto.setRegistration(False)
                for _ in range(20):
                    ep.libHandleEvents(50)
            ep.libDestroy()
        except Exception:
            pass
        log("Dienst beendet")


if __name__ == "__main__":
    main()
