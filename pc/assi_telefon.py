# Verbindung des Assistenten zum SIP-Dienst assi_sip.py, der als
# eigener Prozess mit dem Python der Assistenz laeuft (unter Windows
# weiter das eigene Python 3.12, siehe assi_plattform).
#
# Jeder Schritt wird in assi_telefon_log.txt protokolliert - nur
# Zustaende und Zahlen, nie Nummern oder Namen. Ohne eigenes Protokoll
# bleibt unklar, ob die Verbindung ueberhaupt zustande kam - das
# kostete bereits einen halben Vormittag.
#
# PATCH-MARKE: telefon-linux-17-oktober
# Bricht die Verbindung zum Dienst ab (Absturz), kommen hoechstens drei
# Wiederverbindungsversuche mit einem Neustart des Dienstes; danach
# genau eine Meldung (nicht_erreichbar). Ein laufendes Gespraech gilt
# dann als beendet, damit Weckwort und Aufnahme wieder arbeiten.

import json
import os
import socket
import subprocess
import threading
import time

from PySide6.QtCore import QObject, Signal

import assi_plattform as PLATTFORM

ORDNER = os.path.dirname(os.path.abspath(__file__))
DIENST = os.path.join(ORDNER, "assi_sip.py")
LOG = os.path.join(ORDNER, "assi_telefon_log.txt")

PORT = 8711
WIEDERVERBINDEN_VERSUCHE = 3
WIEDERVERBINDEN_PAUSEN = (1.0, 3.0, 6.0)   # Sekunden vor Versuch 1, 2, 3
# Unter Windows das eigene Python 3.12, sonst das der Assistenz selbst.
PYTHON312 = PLATTFORM.python_fuer_dienste()


def log(text):
    try:
        with open(LOG, "a", encoding="utf-8") as datei:
            datei.write("%s  %s\n" % (time.strftime("%H:%M:%S"), text))
    except Exception:
        pass


class Telefon(QObject):
    klingelt = Signal(str, str)      # Nummer, Name
    verbunden = Signal(str)          # Anzeigename
    beendet = Signal(str)            # Grund
    angemeldet = Signal(bool)
    stoerung = Signal(str)
    # PATCH-MARKE: telefon-linux-17-oktober
    ruft = Signal()                  # bei der Gegenseite klingelt es
    ende = Signal(object)            # {"ende", "verbunden", "richtung"}
    nicht_erreichbar = Signal()      # einmal je Ausfall
    # Vor einem Anruf: der Dienst war weg und wird neu gestartet.
    neustart = Signal()
    bereit_ergebnis = Signal(bool)
    # PATCH-MARKE: notruf-kette-08-dezember
    taste = Signal(str)              # Taste der Gegenseite (DTMF)
    # PATCH-MARKE: radio-08-dezember
    wahl_beginnt = Signal()          # es wird gleich gewaehlt
    ton_ergebnis = Signal(str, bool) # wohin, gelungen

    def __init__(self, parent=None):
        super().__init__(parent)
        self._verbindung = None
        self._laeuft = False
        self._prozess = None
        self.bereit = False
        self.dienst_verbunden = False
        self._generation = 0
        self._waehlt = False
        self._gewollt_zu = False
        self._erreichbar_gemeldet = False
        self.versuche = WIEDERVERBINDEN_VERSUCHE
        self._start_sperre = threading.RLock()
        self._schlafen = time.sleep
        self._starter = None          # Ersatz fuer den Dienststart (Tests)
        self.im_gespraech = False
        self.es_klingelt = False
        self.letzte_nummer = ""
        self.letzter_name = ""

    # ---------- Start und Verbindung ----------

    def starten(self):
        """Dienst starten, falls er nicht laeuft, und verbinden.
        Laeuft in einem eigenen Faden, damit das Fenster waehrend der
        bis zu zehn Sekunden Wartezeit nicht einfriert."""
        threading.Thread(target=self._starten_wirklich,
                         daemon=True).start()
        return True

    def _starten_wirklich(self):
        log("Start angefordert")
        self._gewollt_zu = False
        # Unter Linux ohne pjsua2 gibt es nichts zu starten. Keine
        # Meldung beim Start: Gesagt wird es erst, wenn der Benutzer
        # wirklich telefonieren will (assi_anruf.MELDUNG_NICHT_BEREIT).
        import assi_anruf as _ANRUF
        if not _ANRUF.pjsua2_da():
            log("pjsua2 fehlt, Telefondienst wird nicht gestartet")
            return
        if not self._dienst_hochfahren():
            return
        self._verbinden()

    def _dienst_hochfahren(self):
        """Dienst starten, falls er nicht laeuft, und warten, bis er
        antwortet. Wahr, wenn er antwortet."""
        if not self._erreichbar():
            log("Dienst laeuft nicht, wird gestartet")
            self._dienst_starten()
            for _ in range(40):
                self._schlafen(0.25)
                if self._erreichbar():
                    break
        else:
            log("Dienst laeuft bereits")
        if not self._erreichbar():
            log("Dienst antwortet nicht")
            return False
        return True

    def _erreichbar(self):
        try:
            pruefung = socket.create_connection(("127.0.0.1", PORT), 0.4)
            pruefung.close()
            return True
        except Exception:
            return False

    def _dienst_starten(self):
        if self._starter is not None:
            try:
                self._prozess = self._starter()
                log("Dienst gestartet (Ersatzstarter)")
            except Exception as fehler:
                log("Dienst startet nicht: %s" % type(fehler).__name__)
            return
        if not os.path.exists(PYTHON312):
            log("Python fuer den Dienst fehlt")
            return
        if not os.path.exists(DIENST):
            log("Dienstdatei fehlt")
            return
        try:
            if self._starter is not None:
                self._prozess = self._starter()
                log("Dienst gestartet (Ersatzstarter)")
                return
            self._prozess = subprocess.Popen(
                [PYTHON312, "-u", DIENST],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=self._dienst_umgebung())
            log("Dienst gestartet, Prozess %s" % self._prozess.pid)
        except Exception as fehler:
            log("Dienst startet nicht: %s" % type(fehler).__name__)

    def _dienst_umgebung(self):
        """Die Umgebung des Dienstes: Unter Linux zeigt PULSE_SOURCE auf
        das in den Einstellungen gewaehlte Mikrofon (sonst gilt der
        Systemstandard)."""
        umgebung = dict(os.environ)
        try:
            if PLATTFORM.laeuft_unter_linux():
                import assi_mikrofone as _M
                mikrofon = _M.aktuelles_mikrofon()
                if mikrofon is not None:
                    umgebung["PULSE_SOURCE"] = mikrofon.kennung
                else:
                    umgebung.pop("PULSE_SOURCE", None)
        except Exception as fehler:
            log("Mikrofonwahl fuer den Dienst: %s" % type(fehler).__name__)
        return umgebung

    def ist_bereit(self):
        """Dienst verbunden und bei der Fritzbox angemeldet."""
        return bool(self.dienst_verbunden and self.bereit)

    def _verbinden(self):
        try:
            self._verbindung = socket.create_connection(
                ("127.0.0.1", PORT), 3)
        except Exception as fehler:
            log("Verbindung fehlgeschlagen: %s" % type(fehler).__name__)
            return False
        self._verbindung.settimeout(None)
        self._laeuft = True
        self.dienst_verbunden = True
        log("Verbunden mit dem Dienst")
        # Jede Verbindung hat ihren Leser und eine Nummer: Ein alter
        # Leser, der spaet endet, darf keine Wiederverbindung ausloesen.
        self._generation += 1
        threading.Thread(target=self._lesen,
                         args=(self._verbindung, self._generation),
                         daemon=True).start()
        self._senden({"befehl": "status"})
        return True

    # ---------- Befehle ----------

    def _senden(self, auftrag):
        if not self._verbindung:
            log("Senden ohne Verbindung: %s" % auftrag.get("befehl"))
            return False
        try:
            zeile = json.dumps(auftrag, ensure_ascii=False) + "\n"
            self._verbindung.sendall(zeile.encode("utf-8"))
            log("Gesendet: %s" % auftrag.get("befehl"))
            return True
        except Exception as fehler:
            log("Senden fehlgeschlagen: %s" % type(fehler).__name__)
            self.dienst_verbunden = False
            if not self._erreichbar_gemeldet:
                self._erreichbar_gemeldet = True
                self.nicht_erreichbar.emit()
            return False

    def ansage(self, datei):
        """Merkt eine Ansage fuer den naechsten Anruf vor.

        PATCH-MARKE: ansage-12-august
        Sie laeuft, sobald die Gegenseite abnimmt."""
        return self._senden({"befehl": "ansage",
                             "datei": datei or ""})

    def ton(self, wohin="kopfhoerer"):
        """Schaltet das Ausgabegeraet des Telefons um.

        PATCH-MARKE: ton-befehl-12-august
        lautsprecher fuer den Notruf, kopfhoerer fuer alles
        Uebrige."""
        return self._senden({"befehl": "ton", "wohin": wohin})

    def waehlen(self, nummer, name="", ansage=""):
        """Waehlt. ansage ist eine WAV-Datei, die zu genau diesem
        Anruf gehoert und erst nach dem Abheben gespielt wird."""
        nummer = "".join(z for z in str(nummer)
                         if z.isdigit() or z in "*#+")
        if not nummer:
            self.stoerung.emit("Keine gültige Rufnummer.")
            return False
        # PATCH-MARKE: notruf-kette-08-dezember
        # Sicherheitsgurt, erste Stufe (der Dienst prueft ein zweites
        # Mal): Im Testmodus wird nie 110 oder 112 gewaehlt.
        import assi_sip as _SIP
        erlaubt, grund = _SIP.waehlen_erlaubt(nummer)
        if not erlaubt:
            log("Waehlen verweigert (Testmodus)")
            try:
                _SIP.ansage_loeschen(ansage)
            except Exception:
                pass
            self.stoerung.emit("Im Testmodus wird kein Notruf gewählt.")
            return False
        self.letzte_nummer = nummer
        self.letzter_name = name
        self._waehlt = True
        # Das Telefon hat Vorrang vor dem Radio: Es wird sofort still.
        try:
            self.wahl_beginnt.emit()
        except Exception:
            pass
        auftrag = {"befehl": "waehlen", "nummer": nummer, "name": name}
        if ansage:
            auftrag["ansage"] = ansage
        if not self._senden(auftrag):
            self._waehlt = False
            return False
        return True

    def annehmen(self):
        return self._senden({"befehl": "annehmen"})

    # EINBAU-KENNUNG ab-knopf
    def umleiten(self, ziel="**601"):
        """Den Anruf auf den Anrufbeantworter der Fritzbox
        leiten. Dadurch gilt er als versorgt, und die
        uebrigen Telefone hoeren auf zu klingeln."""
        return self._senden({"befehl": "umleiten",
                             "ziel": ziel})

    def ablehnen(self):
        """Besetzt melden. Nur dieser Rechner hoert auf zu
        klingeln, die uebrigen Telefone laeuten weiter."""
        return self._senden({"befehl": "ablehnen"})

    def auflegen(self):
        return self._senden({"befehl": "auflegen"})

    def ziffern(self, folge):
        folge = "".join(z for z in str(folge) if z.isdigit() or z in "*#")
        if not folge:
            return False
        return self._senden({"befehl": "dtmf", "ziffern": folge})

    def status(self):
        return self._senden({"befehl": "status"})

    def beenden(self):
        self._generation += 1           # alte Leser enden still
        self._gewollt_zu = True
        self._laeuft = False
        self.dienst_verbunden = False
        try:
            if self._verbindung:
                self._verbindung.close()
        except Exception:
            pass
        self._verbindung = None
        log("Verbindung beendet")

    # PATCH-MARKE dienst-beenden-15-august
    def dienst_beenden(self, frist=3.0):
        """Faehrt den SIP-Dienst herunter, nicht nur die Leitung.

        beenden() kappt den Socket - der Prozess unter Python
        3.12 lebt danach weiter. Beim naechsten Start haengt der
        Assistent dann an einem Dienst, der ihn nicht mehr
        kennt, und meldet keine Anrufe, ohne dass es auffaellt.

        Drei Stufen: Erst der Befehl ende, damit PJSIP sich bei
        der Fritzbox abmeldet und die Tongeraete freigibt. Dann
        die Frist. Wer sie verstreichen laesst, wird beendet."""
        try:
            self._senden({"befehl": "ende"})
        except Exception as fehler:
            log("Ende-Befehl nicht zugestellt: %s" % fehler)

        self.beenden()

        prozess = getattr(self, "_prozess", None)
        if prozess is None:
            log("Kein eigener Dienstprozess vermerkt.")
            return

        try:
            prozess.wait(timeout=frist)
            log("Dienst hat sich selbst beendet.")
            self._prozess = None
            return
        except Exception:
            pass

        try:
            log("Dienst antwortet nicht, wird beendet.")
            prozess.kill()
            prozess.wait(timeout=2.0)
        except Exception as fehler:
            log("Dienst liess sich nicht beenden: %s" % fehler)
        self._prozess = None

    # ---------- Ereignisse ----------

    def _lesen(self, verbindung, generation):
        puffer = b""
        while self._laeuft and generation == self._generation:
            try:
                stueck = verbindung.recv(4096)
            except socket.timeout:
                continue
            except Exception as fehler:
                log("Lesen abgebrochen: %s" % fehler)
                break
            if not stueck:
                log("Dienst hat die Verbindung geschlossen")
                break
            puffer += stueck
            while b"\n" in puffer:
                roh, puffer = puffer.split(b"\n", 1)
                roh = roh.strip()
                if not roh:
                    continue
                try:
                    daten = json.loads(roh.decode("utf-8"))
                except Exception as fehler:
                    log("Unlesbar: %s (%s)" % (roh[:80], fehler))
                    continue
                log("Empfangen: %s %s" % (daten.get("ereignis"),
                                          daten.get("code", "")))
                self._auswerten(daten)
        if generation != self._generation:
            return                      # abgeloest oder beendet
        self._laeuft = False
        if not self._gewollt_zu:
            self._verbindung_verloren()

    # ---------- Vor einem Anruf bereit machen ----------

    def bereit_machen(self):
        """Stellt vor einem Anruf sicher, dass der Dienst laeuft und
        angemeldet ist, und meldet das Ergebnis ueber bereit_ergebnis.
        Kehrt sofort zurueck (eigener Faden, nie der Hauptthread). Ist
        der Dienst weg, kommt einmal neustart ("Das Telefon startet
        neu.") und es gibt hoechstens drei Versuche."""
        threading.Thread(target=self._bereit_machen_lauf,
                         daemon=True).start()

    def _bereit_machen_lauf(self):
        with self._start_sperre:
            if self.ist_bereit():
                self.bereit_ergebnis.emit(True)
                return
            self._gewollt_zu = False
            self.neustart.emit()
            erfolg = False
            for versuch in range(1, self.versuche + 1):
                log("Neustart vor dem Anruf, Versuch %d von %d"
                    % (versuch, self.versuche))
                try:
                    if self.dienst_verbunden:
                        self._senden({"befehl": "status"})
                    elif self._dienst_hochfahren():
                        self._verbinden()
                    for _ in range(20):
                        if self.ist_bereit():
                            break
                        self._schlafen(0.25)
                    if self.ist_bereit():
                        erfolg = True
                        break
                except Exception as fehler:
                    log("Neustart vor dem Anruf: %s"
                        % type(fehler).__name__)
            self._erreichbar_gemeldet = not erfolg
            self.bereit_ergebnis.emit(erfolg)

    # ---------- Ausfall und Wiederverbindung ----------

    def _verbindung_verloren(self):
        """Der Dienst ist weg, ohne dass wir ihn beendet haben. Ein
        laufendes Gespraech gilt als beendet (Weckwort und Aufnahme
        duerfen wieder arbeiten), dann hoechstens drei Versuche."""
        log("Verbindung zum Dienst verloren")
        self.dienst_verbunden = False
        self.bereit = False
        self._verbindung = None
        if self.im_gespraech or self.es_klingelt or self._waehlt:
            self._waehlt = False
            self.es_klingelt = False
            self.im_gespraech = False
            self.ende.emit({"ende": "nicht_erreichbar",
                            "verbunden": False, "richtung": ""})
            self.beendet.emit("Dienst verloren")
        threading.Thread(target=self._wiederverbinden,
                         daemon=True).start()

    def _wiederverbinden(self):
        with self._start_sperre:
            self._wiederverbinden_lauf()

    def _wiederverbinden_lauf(self):
        for versuch in range(1, self.versuche + 1):
            pause = WIEDERVERBINDEN_PAUSEN[
                min(versuch - 1, len(WIEDERVERBINDEN_PAUSEN) - 1)]
            self._schlafen(pause)
            if self._gewollt_zu:
                return
            log("Wiederverbindung, Versuch %d von %d"
                % (versuch, self.versuche))
            try:
                if self._dienst_hochfahren() and self._verbinden():
                    log("Wiederverbunden nach Versuch %d" % versuch)
                    self._erreichbar_gemeldet = False
                    return
            except Exception as fehler:
                log("Wiederverbindung: %s" % type(fehler).__name__)
        log("Wiederverbindung gescheitert")
        if not self._erreichbar_gemeldet:
            self._erreichbar_gemeldet = True
            self.nicht_erreichbar.emit()

    def _auswerten(self, daten):
        art = daten.get("ereignis") or ""

        if art == "angemeldet":
            self.bereit = (daten.get("code") == 200)
            self.angemeldet.emit(self.bereit)

        elif art == "klingelt":
            nummer = daten.get("nummer") or ""
            name = daten.get("name") or ""
            self.es_klingelt = True
            self.letzte_nummer = nummer
            self.letzter_name = name
            self.klingelt.emit(nummer, name)

        elif art == "ruft":
            self.ruft.emit()

        elif art == "dtmf":
            self.taste.emit(str(daten.get("ziffer") or ""))

        elif art == "verbunden":
            self._waehlt = False
            self.es_klingelt = False
            self.im_gespraech = True
            self.verbunden.emit(self.letzter_name or self.letzte_nummer)

        elif art == "beendet":
            self._waehlt = False
            self.es_klingelt = False
            self.im_gespraech = False
            self.ende.emit({"ende": daten.get("ende") or "aufgelegt",
                            "verbunden": bool(daten.get("verbunden")),
                            "richtung": daten.get("richtung") or ""})
            self.beendet.emit(daten.get("grund") or "")

        elif art == "status":
            if "ton" in daten:
                self.ton_ergebnis.emit(str(daten.get("ton") or ""),
                                       bool(daten.get("gelungen")))
                return
            if "angemeldet" in daten:
                self.bereit = bool(daten.get("angemeldet"))
                self.im_gespraech = bool(daten.get("im_gespraech"))

        elif art == "fehler":
            log("Dienstfehler gemeldet")
            if self._waehlt and not self.im_gespraech:
                # Das Waehlen ist gescheitert: wie ein Ende behandeln,
                # damit Weckwort und Aufnahme wieder arbeiten.
                self._waehlt = False
                self.ende.emit({"ende": "nicht_erreichbar",
                                "verbunden": False, "richtung": "aus"})
                self.beendet.emit("Waehlen fehlgeschlagen")
                return
            self.stoerung.emit(daten.get("text") or "Telefonfehler")
