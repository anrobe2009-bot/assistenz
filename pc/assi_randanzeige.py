"""Assistenz - die Zustandsanzeige als Bildschirmrand.

WARUM

Der Ring aus dem Dashboard ist seit dem Taskleistensymbol nicht
mehr zu sehen - das Fenster bleibt im Alltag verborgen. Der Benutzer
erkennt Farben und Farbwechsel grosser Flaechen gut, und Farbe war
sein wichtigster Rueckmeldekanal fuer den Zustand: hoert sie zu,
denkt sie nach, spricht sie, oder ist etwas schiefgegangen.

DER RAHMEN VERSPERRT NIE ETWAS (Block 375)

Die erste Fassung war ein einziges Fenster ueber den ganzen
Bildschirm (virtualGeometry). Unter Wayland nahm es trotz
WA_TransparentForMouseEvents Mausklicks an: Dieses Attribut gilt nur
innerhalb von Qt. Der Compositor sieht die Eingaberegion der
Fensterflaeche, und die war der ganze Bildschirm. Darunter kam der Benutzer an
nichts mehr heran.

Jetzt gilt:

  * Ausserhalb von Wayland (X11, Windows): vier schmale Streifen als
    vier eigene Fenster, je am Rand des Hauptbildschirms. Die Mitte
    bedeckt kein Fenster der Assistenz.
  * Unter Wayland kann ein Programm die Lage eines Fensters nicht
    setzen, und ein Wayland-Fenster bekommt vom Compositor (Mutter)
    beim Erscheinen den Tastaturfokus: gemessen, das Fenster war
    Qt.focusWindow, obwohl WindowDoesNotAcceptFocus gesetzt war (die
    Eingaberegion war dank WindowTransparentForInput leer, der Fokus
    ging trotzdem hin). Darum zeichnet dort ein Hilfsprozess
    (assi_rand_prozess.py) die vier Streifen ueber XWayland, ohne
    Fensterverwaltung (X11BypassWindowManagerHint): gemessen kein
    Fokus, Lage frei setzbar, kein Eintrag in der Fensterliste.
  * Alle Fenster: Qt.Tool, WindowDoesNotAcceptFocus, kein Fokus, kein
    Aktivieren beim Zeigen, WA_TransparentForMouseEvents.

Ob ein Compositor einem neu erscheinenden Fenster trotzdem den
Tastaturfokus gibt, entscheidet er selbst; das laesst sich nur am
laufenden Bildschirm sehen (siehe Bericht).

IM RUHEZUSTAND KEIN RAHMEN

Schlaeft der Assistent, ist der Bildschirm frei von ihm. Ein
Rahmen, der immer da ist, waere keine Meldung mehr, sondern nur
noch Bildschirmrand.
"""

import logging
import os
import subprocess
import sys
import threading

from PySide6.QtCore import QObject, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

_log = logging.getLogger("assistenz.randanzeige")


def log(text, art="info"):
    """Ins Log der Assistenz (assi_ohr wird erst hier geladen: Der
    Hilfsprozess des Rahmens soll keine Audio-Module anfassen)."""
    try:
        from assi_ohr import log as _hauptlog
        _hauptlog(text, art)
    except Exception:
        _log.log(logging.WARNING if art != "info" else logging.INFO, text)


ORDNER = os.path.dirname(os.path.abspath(__file__))
HILFSPROZESS = os.path.join(ORDNER, "assi_rand_prozess.py")

# PATCH-MARKE: cwb-farben-30-september
# Dieselben Farben wie die Zustandsanzeige von CWB
# (CWB/stil.qss, #balken[zustand=...]), sinngemaess zugeordnet:
# zuhoeren entspricht CWB wartet, das Nachlauf-Fenster CWB bereit,
# nachdenken CWB denkt, eine Netzabfrage CWB netz, sprechen CWB
# schreibt, ein Fehler CWB fehler. Schlaeft zeigt weiterhin keinen
# Rahmen - siehe Block 6.
FARBEN = {
    "schlaeft": None,
    "offen": "#3fa9f5",     # CWB bereit (helles Blau)
    "hoert": "#ff4fd8",     # CWB wartet (Magenta)
    "denkt": "#00c2b2",     # CWB denkt (Tuerkis)
    "netz": "#00d0ff",      # CWB netz (Cyan)
    "spricht": "#ffcc33",   # CWB schreibt (Gold)
    "fehler": "#ff2d2d",    # CWB fehler (Rot)
    "gespraech": "#7bff3f", # Gespraechsmodus (Gruen)
}

# Breite als Anteil der kuerzeren Bildschirmseite (schmal etwa 0,6
# Prozent); mindestens MIN_PIXEL mal Massstab (assi_masstab).
# Der Benutzer 09.12.2026: der Rahmen war zu unscheinbar, jetzt etwa doppelt
# so dick wie vorher.
BREITEN = {
    "schmal": 0.012,
    "mittel": 0.024,
    "breit": 0.040,
}
MIN_PIXEL = 12


def breite_in_pixel(bildschirm, stufe, faktor=1.0):
    """Die Breite eines Streifens in Pixeln fuer einen Bildschirm
    (QRect) und eine Stufe."""
    kurz = min(bildschirm.width(), bildschirm.height())
    anteil = BREITEN.get(stufe, BREITEN["mittel"])
    return max(int(round(MIN_PIXEL * max(0.5, faktor))),
               int(round(kurz * anteil)))


def streifen_rechtecke(bildschirm, breite):
    """Die vier Streifen als Rechtecke in Bildschirmkoordinaten: oben
    und unten ueber die ganze Breite, links und rechts dazwischen. Die
    Mitte (alles ausser dem Rand) bleibt frei."""
    x, y, b, h = bildschirm.x(), bildschirm.y(), bildschirm.width(), \
        bildschirm.height()
    breite = max(1, min(breite, b // 2, h // 2))
    return [QRect(x, y, b, breite),                       # oben
            QRect(x, y + h - breite, b, breite),          # unten
            QRect(x, y + breite, breite, h - 2 * breite),  # links
            QRect(x + b - breite, y + breite, breite,
                  h - 2 * breite)]                        # rechts


def auf_wayland():
    try:
        return QGuiApplication.platformName().lower().startswith("wayland")
    except Exception:
        return False


def _durchlaessig(fenster):
    """Flags und Attribute: kein Fokus, keine Eingabe, kein Aktivieren.
    Unter X11 (auch XWayland) zusaetzlich ohne Fensterverwaltung: Ein
    solches Fenster bekommt nie den Fokus."""
    flags = (Qt.FramelessWindowHint
             | Qt.WindowStaysOnTopHint
             | Qt.Tool
             | Qt.WindowDoesNotAcceptFocus
             | Qt.WindowTransparentForInput)
    try:
        if QGuiApplication.platformName().lower() == "xcb":
            flags |= Qt.X11BypassWindowManagerHint
    except Exception:
        pass
    fenster.setWindowFlags(flags)
    fenster.setAttribute(Qt.WA_TranslucentBackground, True)
    fenster.setAttribute(Qt.WA_TransparentForMouseEvents, True)
    fenster.setAttribute(Qt.WA_ShowWithoutActivating, True)
    fenster.setFocusPolicy(Qt.NoFocus)


class _Flaeche(QWidget):
    """Ein Fenster, das nur seine Streifen zeichnet. Hat das Fenster
    Bildschirmgroesse (Wayland), liegen die Streifen in seinem Innern;
    bei einem eigenen Streifenfenster fuellt es dessen ganze Flaeche."""

    def __init__(self, streifen_lokal):
        super().__init__(None)
        _durchlaessig(self)
        self._farbe = None
        self._lokal = list(streifen_lokal)

    def setze_streifen(self, streifen_lokal):
        self._lokal = list(streifen_lokal)

    def setze_farbe(self, farbe):
        self._farbe = farbe
        self.update()

    def paintEvent(self, _):
        if not self._farbe:
            return
        maler = QPainter(self)
        maler.setRenderHint(QPainter.Antialiasing, False)
        maler.setPen(Qt.NoPen)
        maler.setBrush(QColor(self._farbe))
        for r in self._lokal:
            maler.drawRect(r)


class HilfsProzess(QObject):
    """Der Hilfsprozess (assi_rand_prozess, XWayland): ein Prozess fuer
    den Rahmen UND den grossen Anruf-Knopf. Befehle gehen als Zeilen
    hinein; Meldungen (geklickt:...) kommen als Signal zeile(str) im
    Hauptfaden an. Scheitert der Start, bleibt er aus (einmal im Log)."""

    zeile = Signal(str)

    def __init__(self, starter=None):
        super().__init__()
        self._starter = starter or self._standard_starten
        self._prozess = None
        self.ausgefallen = False
        self._gemeldet = False

    @staticmethod
    def _standard_starten():
        umgebung = dict(os.environ)
        umgebung["QT_QPA_PLATFORM"] = "xcb"
        if not umgebung.get("DISPLAY"):
            raise OSError("kein X-Server (XWayland) da")
        return subprocess.Popen(
            [sys.executable, HILFSPROZESS], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=umgebung)

    def laeuft(self):
        return self._prozess is not None

    def _lesen(self, prozess):
        """Liest die Standardausgabe des Hilfsprozesses (eigener Faden)."""
        try:
            for roh in prozess.stdout:
                text = roh.decode("utf-8", "replace").strip()
                if text:
                    self.zeile.emit(text)
        except Exception:
            pass

    def senden(self, zeile, starten=True):
        """Eine Zeile an den Hilfsprozess; startet ihn beim ersten Mal
        (wenn starten). Gibt False zurueck, wenn es nicht geht."""
        if self.ausgefallen:
            return False
        try:
            if self._prozess is None:
                if not starten:
                    return True
                self._prozess = self._starter()
                if getattr(self._prozess, "stdout", None) is not None:
                    threading.Thread(target=self._lesen,
                                     args=(self._prozess,),
                                     daemon=True).start()
            self._prozess.stdin.write((zeile + "\n").encode("utf-8"))
            self._prozess.stdin.flush()
            return True
        except Exception as fehler:
            self._prozess = None
            self.ausgefallen = True
            if not self._gemeldet:
                self._gemeldet = True
                log("Hilfsprozess unter Wayland nicht moeglich (%s); "
                    "das Taskleistensymbol zeigt die Zustandsfarbe."
                    % type(fehler).__name__, "info")
            return False

    def beenden(self):
        prozess, self._prozess = self._prozess, None
        if prozess is None:
            return
        try:
            prozess.stdin.write(b"ende\n")
            prozess.stdin.flush()
            prozess.stdin.close()
        except Exception:
            pass
        try:
            prozess.wait(timeout=0.5)
        except Exception:
            try:
                prozess.terminate()
            except Exception:
                pass


class Randanzeige:
    """Der Rahmen entlang der Kanten des Hauptbildschirms. Faengt nie
    Eingaben ab und bedeckt nie die Mitte.

    Drei Arten (modus):
      streifen  vier Streifenfenster im eigenen Prozess (X11, Windows)
      prozess   Wayland: Ein Hilfsprozess zeichnet die Streifen ueber
                XWayland (assi_rand_prozess); ein Wayland-Fenster
                bekaeme vom Compositor den Tastaturfokus (gemessen)
      aus       nichts moeglich (kein XWayland, Hilfsprozess startet
                nicht): kein Rahmen, einmal im Log; Tray-Farbe bleibt
    """

    def __init__(self, bildschirm=None, wayland=None, starter=None,
                 prozess=None):
        # bildschirm: Funktion, die das QRect des Hauptbildschirms gibt
        # (Tests); wayland: True/False/None (erkennen); starter: Funktion,
        # die den Hilfsprozess startet (Tests); prozess: ein schon
        # vorhandener HilfsProzess (er wird mit dem Anruf-Knopf geteilt).
        self._bildschirm_fkt = bildschirm or self._hauptbildschirm
        self._wayland = auf_wayland() if wayland is None else bool(wayland)
        self._hilfe = prozess or HilfsProzess(starter)
        self._farbe = None
        self._stufe = "mittel"
        self._freigegeben = True
        self._fenster = []

    @property
    def prozess(self):
        """Der Hilfsprozess (auch fuer den Anruf-Knopf)."""
        return self._hilfe

    @staticmethod
    def _hauptbildschirm():
        return QGuiApplication.primaryScreen().geometry()

    @property
    def modus(self):
        if not self._wayland:
            return "streifen"
        return "aus" if self._hilfe.ausgefallen else "prozess"

    def fenster(self):
        return list(self._fenster)

    def _senden(self, zeile):
        """Eine Zeile an den Hilfsprozess (Rahmen: "aus" startet ihn
        nicht, ohne dass etwas zu loeschen ist)."""
        return self._hilfe.senden(zeile, starten=(zeile != "aus"))

    def beenden(self):
        """Beim Beenden der Assistenz: Fenster zu, Hilfsprozess zu."""
        for f in self._fenster:
            f.hide()
        self._hilfe.beenden()

    # ------------------------------------------------ Streifenfenster

    def _faktor(self, bildschirm):
        try:
            import assi_masstab as M
            return M.faktor_fuer(bildschirm.width(), bildschirm.height())
        except Exception:
            return 1.0

    def _aufbauen(self):
        """Legt die vier Streifenfenster an und stellt Lage und Groesse
        ein (X11, Windows und der Hilfsprozess)."""
        bildschirm = self._bildschirm_fkt()
        breite = breite_in_pixel(bildschirm, self._stufe,
                                 self._faktor(bildschirm))
        rechtecke = streifen_rechtecke(bildschirm, breite)
        if not self._fenster:
            self._fenster = [_Flaeche([]) for _ in rechtecke]
        for f, r in zip(self._fenster, rechtecke):
            f.setze_streifen([QRect(0, 0, r.width(), r.height())])
            f.setGeometry(r)

    # ------------------------------------------------ Steuerung

    def freigeben(self, an):
        """Schaltet den Rahmen grundsaetzlich ein oder aus - die
        Einstellung, nicht der Zustand."""
        self._freigegeben = bool(an)
        self._auswerten()

    def breite_setzen(self, stufe):
        self._stufe = stufe if stufe in BREITEN else "mittel"
        if self._farbe and self._freigegeben:
            self._auswerten()

    def setze(self, zustand):
        """Farbe nach Zustand. schlaeft zeigt keinen Rahmen - der
        Ruhezustand bleibt frei vom Assistenten."""
        self._farbe = FARBEN.get(zustand)
        self._auswerten()

    def _auswerten(self):
        try:
            an = bool(self._freigegeben and self._farbe)
            if self._wayland:
                if an:
                    self._senden("an %s %s" % (self._farbe, self._stufe))
                else:
                    self._senden("aus")
                return
            if an:
                self._aufbauen()
                for f in self._fenster:
                    f.setze_farbe(self._farbe)
                    f.show()
            else:
                for f in self._fenster:
                    f.hide()
        except Exception as fehler:
            log("Randanzeige: %s" % type(fehler).__name__, "warning")
