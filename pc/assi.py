# PATCH-MARKE: waehlt-11-august
# PATCH-MARKE: faden-freigabe-11-august
# PATCH-MARKE: echofilter-frist-11-august
# PATCH-MARKE: zustand-zurueck-11-august
"""Lisa - Baustein eins.

Sie lauscht auf ihren Namen, gibt einen Ton, hoert einen Satz an und
liest vor, was sie verstanden hat.

Vier Zustaende, jeder mit eigenem Klang, weil der Ring nur Zierde ist:

    schlaeft   wartet auf den Namen
    hoert      nimmt den Satz auf
    denkt      arbeitet
    spricht    antwortet

Wer antwortet, entscheidet sich in _bearbeiten. Die Reihenfolge ist
nach Geschwindigkeit sortiert: erst was sofort geht, zuletzt was
achtzehn Sekunden kostet.
"""

import os
import sys
import math
import re
import threading
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import Qt, QThread, QTimer, QSize, Signal
from PySide6.QtGui import (QAccessible, QAccessibleEvent, QColor, QFont,
                           QKeySequence, QPainter, QPen, QShortcut)
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow,
                               QPushButton, QVBoxLayout, QWidget)

from assi_ohr import (WeckWort, Aufnahme, Messung, kalibrieren,
                      messwerte_setzen, satz_nach_weckwort, log, basis,
                      ist_weckwort)
from assi_stimme import Stimme, klang as _ton
from assi_ton import DIENST
import assi_saetze as SAETZE
import assi_oww as OWW
import assi_whisper as WHISPER
from assi_kopf import (Gespraech, Auftrag, Wetterauskunft,
                       ist_auftrag)
import assi_hand as HAND
import assi_nachrichten as NEWS
from assi_wetterbild import Wetterbild, zeilen as wetterzeilen
import assi_wetter as WETTER
# EINBAU-KENNUNG gespraechsfuehrer
from assi_fuehrer import Fuehrer
from assi_vorrat import VORRAT
# PATCH-MARKE erinnerungen-anbinden
import assi_zeit as ZEIT
import assi_tray as TRAY
import assi_ansage as ANSAGE
import assi_hilfe as HILFE
import assi_tastenregel as TASTENREGEL
import assi_version as VERSION
import assi_randanzeige as RANDANZEIGE
import assi_grossanzeige as GROSSANZEIGE
import assi_wetterschaubild as WETTERSCHAUBILD
import assi_anruf_hotkey as ANRUF_HOTKEY
import assi_gespraech as GESPRAECH
from assi_pause import Pausenspeicher
import assi_welle as WELLE
import assi_pegel as PEGEL


_EINGABEAUFFORDERUNG = re.compile(
    r"(?:^|[.!?]\s+)(?:bitte\s+)?"
    r"(?:sag(?:e|en sie)?|nenn(?:e|en sie)?|gib|geben sie|"
    r"buchstabiere(?:n sie)?|wähl(?:e|en sie)?|wähl|"
    r"antworte(?:n sie)?|bestätig(?:e|en sie)?|teile(?:n sie)?)\b",
    re.IGNORECASE,
)


def _wartet_auf_eingabe(antwort):
    return (antwort.rstrip().endswith("?")
            or bool(_EINGABEAUFFORDERUNG.search(antwort)))


def _pause_aktiv(lisa):
    return getattr(lisa, "_pause_bis", None) is not None


def _gespraech_an(lisa):
    """Laeuft der Gespraechsmodus? (Attrappen ohne Modus: nein.)"""
    return bool(getattr(getattr(lisa, "_gespraech", None), "aktiv", False))

# PATCH-MARKE taufe-zwei
# Das Weckwort steht nicht mehr im Quelltext. Es kommt aus
# einstellungen.json und wird bei jedem Faden frisch geholt,
# damit eine Aenderung ohne Neustart des Moduls greift.
def WECKWORT():
    import assi_einstellungen as _E
    return _E.weckwort()

HG = "#0a0f14"
RING = "#00e5c8"
TEXT = "#f2f6fa"
MATT = "#a9c0d4"
FOKUS = "#ffd166"

FARBEN = {
    "schlaeft": "#2e4d66",
    "offen": "#7fd4c8",
    "hoert": "#00e5c8",
    "denkt": "#ffd166",
    "spricht": "#a8e6cf",
    "fehler": "#eb2963",
}

# Kurz gehalten. Diese Texte stehen im Fenster, damit sehende
# Zuschauer den Zustand sehen. Vorgelesen werden sie nicht mehr - der
# Screenreader las frueher bei jedem Wechsel einen ganzen Satz vor,
# etwa Lisa hoert zu, sprich jetzt. Wer den Ton kennt, braucht das
# nicht, und wer gerade eine Frage stellen will, wird davon nur
# unterbrochen.
WORTE = {
    "schlaeft": "Bereit",
    "offen": "Noch offen",
    "hoert": "Hört zu",
    "denkt": "Arbeitet",
    "netz": "Sieht im Netz nach",
    "spricht": "Antwortet",
    "fehler": "Fehler",
}

# PATCH-MARKE zustandarbeit
# Was in der Mitte steht, waehrend ein Werkzeug laeuft. Frueher
# stand dort Antwortet - falsch, und ausgerechnet an der Stelle,
# die der Benutzer sehen kann.
TAETIGKEITEN = {
    "suchen": "Sucht im Netz",
    "wetter": "Holt das Wetter",
    "nachrichten": "Holt Nachrichten",
    "artikel": "Holt den Artikel",
    "jetzt": "Sieht auf die Uhr",
    "anrufen": "Wählt",
    "annehmen": "Nimmt an",
    "auflegen": "Legt auf",
    "anrufliste": "Sieht die Anrufe durch",
    "telefonbuch_suchen": "Sieht ins Telefonbuch",
    "telefonbuch_eintragen": "Trägt ein",
    "telefonbuch_loeschen": "Löscht",
    "notiz_ablegen": "Legt die Notiz ab",
    "pdf_ablegen": "Macht das PDF",
    "ablage": "Sieht in die Ablage",
    "webseite_oeffnen": "Öffnet die Seite",
    "datei_herunterladen": "Lädt herunter",
    "seite_schliessen": "Schließt die Seite",
}

# Toene nur dort, wo ein gesprochener Satz im Weg waere: beim
# Einschlafen und beim Beginn des Zuhoerens. Alles andere sagt Lisa.
# Keine Zustandstoene mehr. Sie waren gedacht als Ersatz fuer den
# Ring, den der Benutzer nicht sieht. In der Praxis fielen sie Lisa ins
# Wort: Sie piepte, waehrend sie sprach, und zwei Signale
# gleichzeitig sind eines zu viel. Was wichtig ist, sagt sie.
KLAENGE = {
    "schlaeft": [],
    "offen": [],
    "hoert": [],
    "denkt": [],
    "spricht": [],
}


def klang(zustand):
    """Akustische Rueckmeldung. Der Ring ist Zierde, dies hier ist die
    eigentliche Information."""
    for hoehe, dauer in KLAENGE.get(zustand, []):
        _ton(hoehe, dauer)


def melde(widget, text):
    try:
        ereignis = getattr(QAccessible, "Alert", None)
        if ereignis is None:
            ereignis = QAccessible.Event.Alert
        QAccessible.updateAccessibility(QAccessibleEvent(widget, ereignis))
    except Exception:
        pass


def _nummer_gesprochen(nummer):
    """Eine Rufnummer so, dass man sie hoerend mitbekommt.
    Vorwahl am Stueck, der Rest in Zweiergruppen. Elf einzelne
    Ziffern dauern laenger, als der Anrufer wartet."""
    ziffern = "".join(z for z in str(nummer or "")
                     if z.isdigit())
    if not ziffern:
        return "einer unterdrückten Nummer"

    # Handyvorwahlen sind vierstellig, Ortsvorwahlen kuerzer.
    if ziffern.startswith("01"):
        vorwahl, rest = ziffern[:4], ziffern[4:]
    elif ziffern.startswith("0"):
        vorwahl, rest = ziffern[:4], ziffern[4:]
    else:
        vorwahl, rest = "", ziffern

    teile = []
    if vorwahl:
        teile.append(" ".join(vorwahl))
    gruppen = [rest[i:i + 2] for i in range(0, len(rest), 2)]
    # Bleibt am Ende eine einzelne Ziffer uebrig, kommt sie zur
    # vorherigen Gruppe. Sonst endet die Ansage auf einem Bruchstueck.
    if len(gruppen) > 1 and len(gruppen[-1]) == 1:
        gruppen[-2] = gruppen[-2] + gruppen[-1]
        gruppen.pop()
    teile.extend(gruppen)
    return ", ".join(teile)


class Ring(QWidget):
    """Reine Zierde. Traegt keine Information, die nicht auch gesprochen
    oder geschrieben wird."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(QSize(160, 160))
        self.setAccessibleName("Zierelement")
        self.setAccessibleDescription(
            "Farbiger Ring ohne Informationsgehalt. Der Zustand wird "
            "gesprochen und steht im Text darunter.")
        self._phase = 0.0
        self._zustand = "schlaeft"
        self._takt = QTimer(self)
        self._takt.timeout.connect(self._tick)
        self._takt.start(40)

    def setze(self, zustand):
        self._zustand = zustand
        self.update()

    def _tick(self):
        self._phase += 0.08
        if self._phase > 2 * math.pi:
            self._phase -= 2 * math.pi
        self.update()

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        b, h = self.width(), self.height()
        mitte_x, mitte_y = b / 2, h / 2
        grund = min(b, h) * 0.32
        farbe = QColor(FARBEN.get(self._zustand, RING))
        for i in range(3):
            schwung = math.sin(self._phase - i * 0.7)
            radius = grund + schwung * (grund * 0.12) + i * (grund * 0.16)
            deckkraft = 200 - i * 60
            stift = QPen(QColor(farbe.red(), farbe.green(), farbe.blue(),
                                max(30, deckkraft)))
            stift.setWidth(max(2, int(grund * 0.06) - i))
            m.setPen(stift)
            m.drawEllipse(int(mitte_x - radius), int(mitte_y - radius),
                          int(radius * 2), int(radius * 2))


class _Eichung(QThread):
    """Misst den Grundpegel des Mikrofons, bevor Lisa loslegt."""

    fertig = Signal(float)

    def run(self):
        self.fertig.emit(float(kalibrieren(1.5)))


class Uhr:
    """Misst die Abschnitte einer Runde und schreibt sie ins Log.
    Ohne diese Zahlen ist jede Verbesserung geraten."""

    def __init__(self):
        self.start = None
        self.letzte = None

    def beginn(self, was):
        self.start = time.perf_counter()
        self.letzte = self.start
        log("ZEIT --- %s" % was)

    def merke(self, was):
        if self.start is None:
            self.beginn(was)
            return
        jetzt = time.perf_counter()
        log("ZEIT %6.2f s seit letztem, %6.2f s gesamt : %s"
            % (jetzt - self.letzte, jetzt - self.start, was))
        self.letzte = jetzt


# PATCH-MARKE einstellungen-erreichbar
def _telefonbuch_starten():
    """Startet ui_telefonbuch als eigenen Prozess.

    PATCH-MARKE: buchfeld-12-august
    Fuer das Aendern am Bestand, nicht fuer den Anruf. Wie beim
    Einstellungsfenster bewusst getrennt: Ein Fenster im
    Hauptprozess kann den Assistenten samt laufendem Telefon
    mitreissen.

    Zurueck kommt None bei Erfolg oder ein Fehlertext."""
    import subprocess
    try:
        ordner = os.path.dirname(os.path.abspath(__file__))
        skript = os.path.join(ordner, "ui_telefonbuch.py")
        if not os.path.isfile(skript):
            return "Die Datei ui_telefonbuch.py fehlt."
        kennzeichen = 0
        if hasattr(subprocess, "CREATE_NEW_CONSOLE"):
            kennzeichen = subprocess.CREATE_NO_WINDOW
        subprocess.Popen([sys.executable, skript],
                         cwd=ordner, creationflags=kennzeichen)
        return None
    except Exception as fehler:
        return str(fehler)


def _einstellungen_starten():
    """Startet ui_einstellungen als eigenen Prozess.

    Bewusst getrennt und nicht im laufenden Fenster geoeffnet:
    ui_einstellungen ruft beim Neustart-Knopf QApplication.quit().
    Im selben Prozess wuerde das den Assistenten mitreissen, samt
    laufendem Telefon. Ein eigener Prozess kann abstuerzen, ohne
    dass hier etwas passiert.

    Zurueck kommt None bei Erfolg oder ein Fehlertext."""
    import subprocess
    try:
        ordner = os.path.dirname(os.path.abspath(__file__))
        skript = os.path.join(ordner, "ui_einstellungen.py")
        if not os.path.isfile(skript):
            return "Die Datei ui_einstellungen.py fehlt."
        kennzeichen = 0
        if hasattr(subprocess, "CREATE_NEW_CONSOLE"):
            # Ohne eigenes Fenster fuer die Konsole - das
            # Einstellungsfenster bringt seines selbst mit.
            kennzeichen = subprocess.CREATE_NO_WINDOW
        subprocess.Popen([sys.executable, skript],
                         cwd=ordner, creationflags=kennzeichen)
        return None
    except Exception as e:
        return str(e)


# PATCH-MARKE: einstellungen-formulierungen-30-september
# Eigene Funktion statt einer Bedingung mitten in _bearbeiten -
# so laesst sich die Abgrenzung eigene Einstellungen gegen
# Windows-Systemsteuerung ohne ein ganzes Lisa-Fenster testen.
def meint_eigene_einstellungen(klein_text):
    """Wahr, wenn der Satz die eigenen Einstellungen der Assistenz
    meint, und nicht Windows.

    "einstellungen" faengt das Hauptwort (Einstellungen, zeig mir
    deine Einstellungen, mach die Einstellungen auf), "einstellen"
    zusaetzlich das Verb (ich will etwas einstellen). Wer
    ausdruecklich Windows-Einstellungen oder Systemsteuerung
    sagt, meint die echte Windows-Systemsteuerung - siehe
    assi_hand.PROGRAMME."""
    klein_text = klein_text or ""
    return (("einstellungen" in klein_text or "einstellen" in klein_text)
            and "windows" not in klein_text
            and "systemsteuerung" not in klein_text)


def meint_handy_koppeln(text):
    from assi_einstellungen import ohne_weckwort
    from assi_kopplung import ist_koppelbefehl

    return (ist_koppelbefehl(text)
            or ohne_weckwort(text, anrede=True).lower().strip(" .,!?;:")
            == "koppeln")


def meint_handy_verbindungsstatus(text):
    from assi_einstellungen import ohne_weckwort

    satz = ohne_weckwort(text, anrede=True).lower().strip(" .,!?;:")
    return " ".join(satz.split()) in (
        "mit wem bin ich verbunden",
        "bin ich verbunden",
        "ist das handy verbunden",
    )


def _kette_laeuft(lisa):
    """Laeuft gerade die Rufkette des Notrufs? Funktioniert auch an
    Attrappen ohne die Methoden der Klasse."""
    kette = getattr(lisa, "_kette", None)
    return bool(kette is not None and getattr(kette, "aktiv", False))


class Lisa(QMainWindow):

    # PATCH-MARKE postfach-signale
    # Aus dem Abruffaden in den Hauptfaden.
    # PATCH-MARKE: alarme-17-oktober
    _alarm_ergebnis = Signal(str)
    # PATCH-MARKE: radio-08-dezember
    # Ergebnis der Sendersuche aus dem Netzfaden: (Treffer, Anfrage, Fehler).
    _radio_fertig = Signal(object, str, str)
    _einkauf_fertig = Signal(str)
    # PATCH-MARKE: auto-alarme-17-oktober
    # Rueckfrage, welcher Termin gemeint ist (Auftrag, Beginne, Satz), und
    # das Ergebnis des Kalenderabrufs fuer die automatischen Alarme.
    _alarm_wahl = Signal(object, object, str)
    _auto_fertig = Signal(object)
    _post_fertig = Signal(object, str)
    _post_text = Signal(str, str, str)
    # PATCH-MARKE: google-erkennung-17-oktober
    # Aus dem Aufnahmefaden in den Hauptfaden: Google ging nicht,
    # die Erkennung lief lokal weiter.
    _google_rueckfall = Signal()
    # PATCH-MARKE: startwaechter-13-dezember
    # Ansagen des Startwaechters (assi_start) aus seinem Faden in den
    # Hauptfaden, wo die Stimme sitzt.
    _start_ansage = Signal(str)

    # PATCH-MARKE: wecker-waechter-14-oktober
    WAECHTER_INTERVALL_MS = 5000
    # PATCH-MARKE: einstellungen-sichtbar-14-oktober
    EINSTELLUNGEN_ANSAGE_ABSTAND = 10.0

    def __init__(self):
        super().__init__()
        import assi_einstellungen as _EINST
        self.setWindowTitle(f"{_EINST.name()} - {VERSION.SCHILD}")
        # PATCH-MARKE: fenstermass-17-oktober
        # Die Groesse des Fensters ist der eine Massstab (assi_masstab);
        # Groesse, Lage und maximiert werden gemerkt und wieder
        # hergestellt (assi_fenster). Kleinste Groesse 640 mal 480.
        import assi_masstab as _MASS
        import assi_fenster as _FENSTER
        self.setMinimumSize(_MASS.MIN_BREITE, _MASS.MIN_HOEHE)
        self._fenster_merker = _FENSTER.FensterMerker(self)
        self._fenster_merker.wiederherstellen()
        self.setStyleSheet(self._stil())
        self._wecker = None
        self._aufnahme = None
        self._zustand = "schlaeft"
        # Woher ein Satz kam. Heute immer pc - der einzige Weg,
        # den es gibt. Vorbereitung dafuer, dass spaeter weitere
        # Quellen (Satelliten) dazukommen, ohne den Ablauf von der
        # Aufnahme bis zur Antwort umbauen zu muessen.
        self._audioquelle = "pc"
        self._quelle = "pc"
        self._hatte_gespraech = False
        self._im_nachlauf = False
        self._letzte_war_wetter = False
        self.uhr = Uhr()
        # Wecker und Erinnerungen. Die Verwaltung prueft im
        # Hintergrund was faellig ist und meldet es ueber ein
        # Signal. Ohne diese Zeilen lag assi_zeit tot im Regal.
        # PATCH-MARKE: alarme-17-oktober
        # Timer, Wecker, Erinnerungen und Alarme: assi_alarme (klingelt
        # mit Wiederholung bis Stopp, merkt Verpasstes, Stopp-Knopf).
        # Die alte ErinnerungsVerwaltung ist abgeloest.
        import assi_alarme as ALARME
        self.alarme = ALARME.AlarmDienst(self)
        self.alarme.klingelt.connect(self._alarm_klingelt)
        self.alarme.gestoppt.connect(self._alarm_gestoppt)
        self.alarme.unbestaetigt.connect(self._alarm_unbestaetigt)
        self.alarme.nachgemeldet.connect(self._alarm_nachgemeldet)
        self._alarm_dialog = ALARME.AlarmDialog()
        self._alarm_ergebnis.connect(self._alarm_sagen)
        self._alarm_wahl.connect(self._alarm_wahl_sagen)
        self._auto_fertig.connect(self._auto_alarme_anwenden)
        self._auto_laeuft = False
        self._auto_fehler_um = 0.0
        self._auto_offene_ansage = ""
        self._auto_takt = QTimer(self)
        self._auto_takt.setInterval(ALARME.AUTO_ABGLEICH_SEK * 1000)
        self._auto_takt.timeout.connect(self._auto_alarme_anstossen)
        # Erster Abgleich kurz nach dem Start, danach alle fuenf Minuten.
        QTimer.singleShot(20000, self._auto_takt.start)
        QTimer.singleShot(20000, self._auto_alarme_anstossen)
        self._stille_nach_weckwort = 0
        # Erst nach dem Aufbau: Verpasstes wird einmal nachgemeldet.
        QTimer.singleShot(6000, self.alarme.starten)
        self._denker = None        # Referenz halten, sonst raeumt Qt auf
        self._verlauf = []         # kurzes Gedaechtnis im Gespraech
        # Nachrichten werden nicht am Stueck vorgelesen, sondern
        # durchgeblaettert. Der Vorleser haelt den Stand: welche
        # Gebiete gewaehlt sind und bei welcher Meldung Lisa steht.
        self._vorleser = None
        self._horcher = None
        # Einmessen laeuft in zwei Schritten: erst Stille, dann Stimme.
        # Dazwischen muss Lisa sprechen, und waehrend sie spricht darf
        # nicht gemessen werden. Deshalb ein Schritt-Merker statt eines
        # durchlaufenden Ablaufs.
        self._messschritt = None
        self._messung = None
        self._ruhe = None
        # Das Briefing sammelt drei Bloecke ein, bevor es vorliest.
        self._briefing_bloecke = []
        # Nach einer Antwort bleibt Lisa eine Weile offen. Ein
        # Gespraech besteht aus mehreren Saetzen; jedes Mal den Namen
        # zu rufen waere laestig.
        self._nachlauf = QTimer(self)
        self._nachlauf.setSingleShot(True)
        self._nachlauf.timeout.connect(self._nachlauf_endet)
        self._pausenspeicher = Pausenspeicher()
        try:
            self._pause_bis = self._pausenspeicher.laden()
        except (OSError, ValueError) as fehler:
            log("Pause konnte nicht geladen werden: %s" % fehler, "error")
            self._pause_bis = math.inf
        self._mikrofon_aus = _pause_aktiv(self)
        self._pause_timer = QTimer(self)
        self._pause_timer.setInterval(1000)
        self._pause_timer.timeout.connect(self._pause_ablauf)
        self.stimme = Stimme(parent=self)
        self.stimme.pausiert = self._mikrofon_aus
        DIENST.pausiert = self._mikrofon_aus
        self.stimme.gesprochen.connect(self._nach_dem_sprechen)
        # PATCH-MARKE: mithoeren-an-ausgabe-gekoppelt-14-oktober
        # Direkt an den Beginn der Ausgabe gekoppelt, nicht an einen
        # bestimmten Namen des Anzeigezustands - der kann durch eine
        # Werkzeug-Taetigkeit ueberschrieben sein, ohne dass das
        # Mithoeren je gestartet wurde.
        self.stimme.begonnen.connect(
            lambda: QTimer.singleShot(300, self._mithoeren_starten))
        self._aufbau()
        # PATCH-MARKE: taskleistensymbol-30-september
        # Im Alltag gibt es kein sichtbares Fenster mehr - das
        # Symbol im Infobereich ist von hier an der einzige
        # staendig sichtbare Zugang.
        # PATCH-MARKE: gespraechsmodus-09-dezember
        self._gespraech = GESPRAECH.Gespraech()
        # PATCH-MARKE: wecker-waechter-14-oktober
        # Sicherheitsnetz gegen einen Weckwort-Faden, der nach einem
        # Einstellungen-Test oder einem noch nicht bedachten Pfad
        # stehen bleibt - siehe _wecker_waechter(). Nach dem Vorbild
        # von _zustand_wache (derselbe Gedanke fuer den Rahmen).
        self._wecker_waechter_timer = QTimer(self)
        self._wecker_waechter_timer.timeout.connect(self._wecker_waechter)
        self._wecker_waechter_timer.start(self.WAECHTER_INTERVALL_MS)
        from assi_weckwort_training import SPERRENDATEI, trainingsordner
        self._weckwort_training_pfad = trainingsordner() / SPERRENDATEI
        self._weckwort_training_offen = False
        self._weckwort_training_timer = QTimer(self)
        self._weckwort_training_timer.timeout.connect(self._weckwort_training_pruefen)
        self._weckwort_training_timer.start(200)
        self._tray = TRAY.Symbol()
        self._tray.version_gewuenscht.connect(self._version_ansagen)
        self._tray.einstellungen_gewuenscht.connect(
            self._tray_einstellungen)
        self._tray.symbol_geklickt.connect(self._tray_links_geklickt)
        self._tray.mikrofon_umschalten_gewuenscht.connect(
            self._mikrofon_umschalten)
        self._tray.sprachausgabe_stoppen_gewuenscht.connect(
            lambda: self._ausgabe_stoppen(
                "Sprachausgabe ueber das Taskleistenmenue gestoppt."))
        self._tray.beenden_gewuenscht.connect(self.herunterfahren)
        self._tray.show()
        self._kuerzel()
        if _pause_aktiv(self):
            self._welle.sperren(True)
            self._pause_anzeigen()
            getattr(self, "_start_geeicht", threading.Event()).set()
            return
        # Haeufige Saetze vorab erzeugen, damit die erste Antwort
        # nicht auf edge-tts warten muss.
        self.stimme.vorbereiten(SAETZE.alle())
        # Erst den Grundpegel messen, dann begruessen. Ohne das weiss
        # Lisa nicht, wann du aufgehoert hast zu sprechen.
        self._eichung = _Eichung(self)
        self._eichung.fertig.connect(self._geeicht)
        self._eichung.start()

    # PATCH-MARKE hauptfenster-zoom

    def _zoomfaktor(self):
        """Wie stark alles im Fenster skaliert wird.

        Frueher standen hier fuenf feste Pixelgroessen. Wurde
        das Fenster klein gezogen, wurde nichts kleiner -
        es wurde nur abgeschnitten. Die Uhrzeit endete mitten
        in der Zahl."""
        try:
            import assi_masstab as MASS
            return MASS.faktor_fuer(self.width(), self.height())
        except Exception:
            return 1.0

    def _stil(self, faktor=None):
        if faktor is None:
            faktor = self._zoomfaktor()
        # PATCH-MARKE: fenstermass-17-oktober
        # Die Grundmasse unten sind fuer die alte Basis (720 breit)
        # gewaehlt; die neue Basis ist 960 breit, daher der Ausgleich
        # 4/3. So sieht das Fenster bei seiner Standardgroesse aus wie
        # zuvor und waechst von dort proportional.
        faktor = max(0.55, min(float(faktor), 3.0)) * (960.0 / 720.0)

        def px(wert):
            return max(6, int(round(wert * faktor)))

        # Die Knopffarben kommen aus dem gemeinsamen Schema:
        # Zuhoeren sagt zu, Einstellungen aendert, Beenden ist
        # unwiderruflich. Dasselbe Gruen wie ueberall sonst.
        try:
            import assi_farben as FARBEN
            gruen = FARBEN.FARBEN["gruen"]["grund"]
            gruen_rand = FARBEN.FARBEN["gruen"]["rand"]
            blau = FARBEN.FARBEN["blau"]["grund"]
            rosa = FARBEN.FARBEN["rosa"]["grund"]
            dunkel = FARBEN.SCHRIFT
        except Exception:
            gruen, gruen_rand = "#72CA80", "#2F933E"
            blau, rosa, dunkel = "#7DAFE8", "#EF9FB7", "#1A1A1A"

        return f"""
        QWidget {{ background: {HG}; color: {TEXT}; }}
        QPushButton#Versionsschild {{ background: {RING}; color: {HG};
            font-size: {max(16, px(16))}px; font-weight: 700;
            border: 2px solid {RING}; border-radius: 6px;
            padding: 5px 12px; }}
        QPushButton#Versionsschild:focus {{ border-color: {HG}; }}
        QLabel#Zustand {{ font-size: {px(30)}px; font-weight: 700;
                          color: {RING}; padding: {px(8)}px; }}
        QLabel#Antwort {{ font-size: {px(22)}px; color: {TEXT};
                          background: #12202b;
                          border-radius: {px(12)}px;
                          padding: {px(20)}px; }}
        QLabel#Hinweis {{ font-size: {px(15)}px; color: {MATT}; }}
        QListWidget#Meldungen {{ font-size: {px(19)}px;
                                 background: #12202b;
                                 border: {px(2)}px solid #1d3546;
                                 border-radius: {px(12)}px;
                                 padding: {px(8)}px; }}
        QListWidget#Meldungen::item {{ padding: {px(10)}px; }}
        QListWidget#Meldungen::item:selected {{ background: {FOKUS};
                                                color: #0b1a24; }}
        QPushButton {{ background: {gruen}; color: {dunkel};
                       font-size: {px(17)}px; font-weight: 700;
                       border: {px(3)}px solid {gruen_rand};
                       border-radius: {px(10)}px;
                       padding: {px(14)}px {px(18)}px;
                       min-width: {px(60)}px; }}
        QPushButton#Einstellungen {{ background: {blau}; }}
        QPushButton#Aus {{ background: {rosa}; }}
        QPushButton:focus {{ border: {px(5)}px solid {dunkel}; }}
        QPushButton:disabled {{ background: #6E6E6E; color: #B4B4B4; }}
        """

    def resizeEvent(self, ereignis):
        """Beim Ziehen wird alles groesser oder kleiner.

        Nicht nur der leere Platz: Schrift, Kacheln, Knoepfe und
        Polster gehen mit. Fuer der Benutzer ist die Flaeche die
        Information - waechst nur der Rand, ist nichts
        gewonnen."""
        super().resizeEvent(ereignis)
        try:
            self._fenster_merker.geaendert()
        except Exception:
            pass
        try:
            neu = self._zoomfaktor()
            if abs(neu - getattr(self, "_letzter_zoom", 0.0)) < 0.03:
                return
            self._letzter_zoom = neu
            self.setStyleSheet(self._stil(neu))
        except Exception:
            # Aussehen darf das Fenster nie mitreissen.
            pass

    def moveEvent(self, ereignis):
        super().moveEvent(ereignis)
        try:
            self._fenster_merker.geaendert()
        except Exception:
            pass

    def changeEvent(self, ereignis):
        super().changeEvent(ereignis)
        try:
            from PySide6.QtCore import QEvent
            if ereignis.type() == QEvent.WindowStateChange:
                self._fenster_merker.geaendert()
        except Exception:
            pass

    def _aufbau(self):
        mitte = QWidget()
        self.setCentralWidget(mitte)
        haupt = QVBoxLayout(mitte)
        haupt.setContentsMargins(28, 24, 28, 24)
        haupt.setSpacing(18)

        versionsschild = QPushButton(VERSION.SCHILD)
        versionsschild.setObjectName("Versionsschild")
        versionsschild.clicked.connect(self._version_ansagen)
        haupt.addWidget(versionsschild, alignment=Qt.AlignRight)

        # Uhr und Datum oben rechts. Fuer der Benutzer mit vier Prozent
        # Sehkraft ist die grosse gelbe Zahl eine der wenigen
        # Angaben, die er wirklich sehen statt hoeren kann.
        import assi_uhr as UHR
        from PySide6.QtWidgets import QHBoxLayout as _QHBox
        kopfzeile = _QHBox()
        # PATCH-MARKE heutekachel
        # Links das Wetter fuer heute, rechts die Uhr. Beides
        # laeuft still mit und muss nie erfragt werden.
        import assi_heutekachel as HEUTE
        self.heute_kachel = HEUTE.HeuteKachel()
        self.heute_kachel.vorlesen.connect(self._kachel_vorlesen)
        kopfzeile.addWidget(self.heute_kachel)
        # PATCH-MARKE anrufkachel
        # Verpasste Anrufe. Steht nur da, wenn heute wirklich
        # jemand angerufen hat - eine Kachel, die dauernd
        # kein Anruf meldet, waere nur Platzverbrauch.
        import assi_anrufe as ANRUFE
        self.anruf_kachel = ANRUFE.AnrufKachel()
        self.anruf_kachel.vorlesen.connect(self._kachel_vorlesen)
        self.anruf_kachel.setVisible(bool(ANRUFE.heutige()))
        self.anruf_kachel.sichtbarkeit.connect(
            self.anruf_kachel.setVisible)
        kopfzeile.addSpacing(24)
        kopfzeile.addWidget(self.anruf_kachel)
        # PATCH-MARKE: buchfeld-12-august
        # Violett traegt im Farbschema das Holen und Anzeigen.
        import assi_buchkachel as BUCHKACHEL
        self.buch_kachel = BUCHKACHEL.BuchKachel()
        self.buch_kachel.oeffnen.connect(self._kontakte_zeigen)
        kopfzeile.addSpacing(24)
        kopfzeile.addWidget(self.buch_kachel)
        kopfzeile.addStretch(1)
        self.uhr_anzeige = UHR.Uhr()
        self.uhr_anzeige.vorlesen.connect(self._kachel_vorlesen)
        kopfzeile.addWidget(self.uhr_anzeige)
        haupt.addLayout(kopfzeile)

        # PATCH-MARKE: randanzeige-30-september
        # Der Ring ist seit dem Taskleistensymbol nicht mehr zu
        # sehen - das Fenster bleibt verborgen. Der Rahmen am
        # Bildschirmrand uebernimmt dieselbe Farbmeldung, aber
        # unabhaengig davon, ob ein Fenster offen ist.
        self._randanzeige = RANDANZEIGE.Randanzeige()
        # PATCH-MARKE: sprachwelle-09-dezember
        # Grosse Welle in der Bildschirmmitte (siehe assi_welle).
        self._welle = WELLE.Welle(
            hilfe=self._randanzeige.prozess,
            wayland=self._randanzeige._wayland,
            mikro=self._welle_mikro, ausgabe=self._welle_ausgabe)
        import assi_anrufknopf as ANRUFKNOPF
        self._anrufknopf = ANRUFKNOPF.AnrufKnopf(
            prozess=self._randanzeige.prozess,
            wayland=self._randanzeige._wayland)
        self._anrufknopf.geklickt.connect(self._knopf_geklickt)
        self._knopf_hinweis_gesagt = False
        self._grossanzeige = GROSSANZEIGE.GrossAnzeige()
        self._wetterschaubild = WETTERSCHAUBILD.WetterSchaubild()
        ANRUF_HOTKEY.einrichten(self, self._auflegen_hotkey_ausgeloest)
        self._grossanzeige_takt = QTimer(self)
        self._grossanzeige_takt.setInterval(1000)
        self._grossanzeige_takt.timeout.connect(
            self._grossanzeige_aktualisieren)
        self._grossanzeige_takt.start()
        self._rueckmeldung_anwenden()

        # PATCH-MARKE: zustandswache-30-september
        # Letzte Sicherung: Steht denkt oder netz laenger als eine
        # Minute ohne dass sich der Zustand geruehrt hat, war
        # irgendwo ein Weg ohne Rueckmeldung - der Rahmen soll
        # trotzdem nicht fuer immer haengen bleiben.
        import time as _zeit
        self._zustand_seit = _zeit.time()
        self._zustand_wache_takt = QTimer(self)
        self._zustand_wache_takt.setInterval(10000)
        self._zustand_wache_takt.timeout.connect(self._zustand_wache)
        self._zustand_wache_takt.start()

        self.ring = Ring(mitte)
        # Der Kern des Dashboards steht an der Stelle des Rings
        # und traegt den Zustand als Farbe. Der Ring selbst bleibt
        # als Objekt bestehen, nur unsichtbar - er wird an
        # mehreren Stellen angesprochen.
        self.ring.hide()
        import assi_dashboard as DASHBOARD
        self.dashboard = DASHBOARD.Dashboard()
        self.dashboard.gewaehlt.connect(self._bereich_gewaehlt)
        # PATCH-MARKE: schlafen-legen-13-august
        self.dashboard.kern_geklickt.connect(
            self._schlafen_legen)
        # PATCH-MARKE postfach-verbinden
        # Aus dem Abruffaden zurueck in den Hauptfaden.
        self._post_fertig.connect(self._post_gekommen)
        # PATCH-MARKE: google-erkennung-17-oktober
        self._google_rueckfall.connect(self._google_rueckfall_sagen)
        self._ja_nein = None
        try:
            import assi_whisper as _W
            _W.rueckfall_melder = self._google_rueckfall.emit
        except Exception as fehler:
            log("Google-Rueckfall-Meldung: %s" % fehler, "warning")
        self._post_text.connect(self._post_text_da)
        self.bereichskacheln = self.dashboard.kacheln
        haupt.addWidget(self.dashboard, 5)
        # PATCH-MARKE timerbild
        # Laufende Timer stehen gross in der Mitte und
        # verdraengen den Ring. Der ist Dekoration, ein
        # laufender Timer ist eine Information.
        import assi_timerbild as TIMERBILD
        self.timerfeld = TIMERBILD.TimerFeld()
        self.timerfeld.vorlesen.connect(self._kachel_vorlesen)
        self.timerfeld.belegt.connect(self._timer_da)
        self.timerfeld.leer.connect(self._timer_weg)
        self.timerfeld.hide()
        haupt.addWidget(self.timerfeld, 3, Qt.AlignHCenter)

        # EINBAU-KENNUNG telefonanbindung
        # Die Telefonkacheln stehen an derselben Stelle
        # wie die Timer und verdraengen dort den Ring.
        import assi_telefonbild as TELEFONBILD
        self.telefonfeld = TELEFONBILD.TelefonFeld()
        self.telefonfeld.annehmen.connect(self._telefon_annehmen)
        # PATCH-MARKE: rueckruf-klick-12-august
        self.telefonfeld.rueckruf.connect(self._rueckruf_waehlen)
        self.telefonfeld.rueckruf_ab.connect(self._rueckruf_abbrechen)
        # PATCH-MARKE: sperren-anbinden-13-august
        self.telefonfeld.sperren.connect(self._nummer_sperren)
        self._sperrwunsch = None
        self.anruf_kachel.rueckruf_liste.connect(self._rueckruf_zeigen)
        self.telefonfeld.ablehnen.connect(self._telefon_ablehnen)
        self.telefonfeld.umleiten.connect(self._telefon_umleiten)
        self.telefonfeld.auflegen.connect(self._telefon_auflegen)
        self.telefonfeld.belegt.connect(self._telefon_da)
        self.telefonfeld.leer.connect(self._telefon_weg)
        self.telefonfeld.hide()
        haupt.addWidget(self.telefonfeld, 3, Qt.AlignHCenter)

        # Die Kontakte stehen an derselben Stelle wie die
        # Telefonkacheln - immer nur eines von beidem.
        import assi_buchfeld as BUCHFELD
        self.buchfeld = BUCHFELD.BuchFeld()
        self.buchfeld.anrufen.connect(self._kontakt_waehlen)
        self.buchfeld.zu.connect(self._kontakte_schliessen)
        self.buchfeld.bearbeiten.connect(self._buch_bearbeiten)
        haupt.addWidget(self.buchfeld, 3, Qt.AlignHCenter)

        import assi_telefon as TELEFON
        self.telefon = TELEFON.Telefon(self)
        self.telefon.klingelt.connect(self._telefon_klingelt)
        self.telefon.verbunden.connect(self._telefon_verbunden)
        self.telefon.beendet.connect(self._telefon_beendet)
        self.telefon.stoerung.connect(self._stoerung)
        # PATCH-MARKE: telefon-linux-17-oktober
        self.telefon.ruft.connect(self._telefon_ruft)
        self.telefon.ende.connect(self._telefon_ende_merken)
        # PATCH-MARKE: notruf-kette-08-dezember
        self.telefon.taste.connect(self._telefon_taste)
        self.telefon.ton_ergebnis.connect(self._ton_ergebnis)
        self.telefon.nicht_erreichbar.connect(
            self._telefon_nicht_erreichbar)
        # PATCH-MARKE: radio-08-dezember
        # Das Radio startet nie von selbst. Ein Anruf (eingehend oder
        # ausgehend) beendet es sofort; danach geht es nur auf Zuruf an.
        import assi_radio as _RADIO
        self._radio = _RADIO.Radio()
        self._radio_fertig.connect(self._radio_ergebnis)
        self._einkauf_fertig.connect(self._radio_sagen)
        import assi_einkauf as EINKAUF
        self._einkauf_takt = QTimer(self)
        self._einkauf_takt.timeout.connect(EINKAUF.hintergrund_anstossen)
        self._einkauf_takt.start(EINKAUF.HINTERGRUND_TAKT_MS)
        EINKAUF.hintergrund_anstossen()
        # PATCH-MARKE: handy-abgleich-12-dezember
        # Abgleich mit dem gekoppelten Handy: Einstellungen und Kontakte,
        # bei Aenderung und alle paar Stunden. Ohne gekoppeltes Handy
        # kostet jeder Takt einen Blick auf eine Datei, nichts weiter.
        try:
            import assi_kopplung_abgleich as _HANDY_ABGLEICH
            self._handy_abgleich = _HANDY_ABGLEICH.Abgleich()
            self._handy_abgleich_takt = QTimer(self)
            self._handy_abgleich_takt.timeout.connect(
                self._handy_abgleich.takt)
            self._handy_abgleich_takt.start(_HANDY_ABGLEICH.TAKT_MS)
        except Exception as _fehler:
            log("Handy-Abgleich: %s" % type(_fehler).__name__, "error")
        # Die frühere Enter-Bedienung greift nur bei der Ersatzkachel.
        import assi_anruftasten as ANRUFTASTEN
        self._anruftasten = ANRUFTASTEN.AnrufTasten(
            anruf_laeuft=self._im_anruf,
            fenster_aktiv=lambda: (not self._anrufknopf.verfuegbar
                                   and self._hauptfenster_aktiv()),
            auflegen=self._telefon_auflegen, parent=self)
        QApplication.instance().installEventFilter(self._anruftasten)
        self.telefon.klingelt.connect(
            lambda *a: self._radio_stumm("Anruf kommt"))
        self.telefon.wahl_beginnt.connect(
            lambda: self._radio_stumm("Anruf geht hinaus"))
        self._radio_wache = QTimer(self)
        self._radio_wache.setSingleShot(True)
        self._radio_wache.timeout.connect(self._radio_pruefen)
        self._telefon_laeuft = False
        self._telefon_ende_satz = ""
        self._klingel_frage = None
        import assi_anruf as _ANRUFMOD
        # Der Anrufdialog fragt, ob ein Dienst gestartet werden KANN; ob er
        # gerade angemeldet ist, klaert _anzeige_wunsch (mit Neustart).
        _ANRUFMOD.BEREITSCHAFT = self._telefon_startbar
        self._anruf_wartet = None
        self.telefon.neustart.connect(self._telefon_neustart_sagen)
        self.telefon.bereit_ergebnis.connect(self._telefon_bereit_ergebnis)
        self._anrufmodus = None
        self._klingeltakt = QTimer(self)
        self._klingeltakt.setInterval(2400)
        self._klingeltakt.timeout.connect(self._klingelton)
        # PATCH-MARKE: telefon-abschaltbar-13-august
        # Ohne Fritzbox und ohne SIP-Nummer scheitert jeder
        # Verbindungsversuch. Der Dienst wird dann gar nicht
        # erst gestartet.
        if self._telefon_an():
            QTimer.singleShot(2500, self.telefon.starten)
        else:
            log("Telefonie ist abgeschaltet, "
                "der SIP-Dienst wird nicht gestartet.")


        self.lbl_zustand = QLabel(WORTE["schlaeft"])
        self.lbl_zustand.setObjectName("Zustand")
        self.lbl_zustand.setWordWrap(True)
        self.lbl_zustand.setAlignment(Qt.AlignCenter)
        self.lbl_zustand.setAccessibleName("Zustand")
        # PATCH-MARKE: dashboard-groesse-12-august
        # Schmal: Den Zustand traegt jetzt der Kern des Bildes in
        # Farbe und Bewegung. Der Text bleibt fuer NVDA stehen.
        self.lbl_zustand.setMaximumHeight(46)
        # PATCH-MARKE: ein-auflegen-knopf-17-oktober
        # Reine Anzeige: faengt nie einen Mausklick ab, der einem Knopf
        # darunter gilt.
        self.lbl_zustand.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_zustand.setStyleSheet(
            "font-size: 26px; font-weight: bold;")
        haupt.addWidget(self.lbl_zustand, 0)

        self.lbl_antwort = QLabel("Noch nichts gehört.")
        self.lbl_antwort.setObjectName("Antwort")
        self.lbl_antwort.setWordWrap(True)
        self.lbl_antwort.setMinimumHeight(120)
        self.lbl_antwort.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_antwort.setAccessibleName("Zuletzt verstandener Satz")
        # Ausgeblendet. Das Feld zeigte den erkannten Satz und die
        # Antwort - beides hat der Benutzer gerade gehoert, und lesen kann er
        # es nicht. Es nahm nur Platz weg, den die Kurve besser nutzt.
        # Der Inhalt wird weiter gesetzt, damit er im Log auftaucht und
        # das Feld sich mit einer Zeile wieder einschalten laesst.
        self.lbl_antwort.hide()
        # Eine lange Antwort darf das Bild nicht nach unten
        # schieben. Vorgelesen wird sie ohnehin.
        self.lbl_antwort.setMaximumHeight(90)
        haupt.addWidget(self.lbl_antwort, 0)

        self.lbl_kontakt = QLabel()
        self.lbl_kontakt.setTextFormat(Qt.PlainText)
        self.lbl_kontakt.setWordWrap(True)
        self.lbl_kontakt.setTextInteractionFlags(
            Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.lbl_kontakt.setFocusPolicy(Qt.StrongFocus)
        self.lbl_kontakt.hide()
        haupt.addWidget(self.lbl_kontakt, 0)

        # PATCH-MARKE: kachelraster-12-august
        # Neun feste Plaetze in drei Reihen. Die Reihenfolge ist
        # zugleich die Reihenfolge beim Tabben.
        # PATCH-MARKE: dashboard-12-august
        # Das Raster ist entfallen. In einem senkrechten Layout
        # konnte es seine Hoehe nicht durchsetzen und schob die
        # Reihen uebereinander. Die Kacheln sitzen jetzt im
        # Dashboard auf festen Plaetzen.

        # Die Meldungsliste. Sie steht normalerweise leer und
        # unsichtbar da. Kommen Nachrichten, wandern die Schlagzeilen
        # hier hinein: Der Screenreader liest jede Zeile beim
        # Durchgehen mit Pfeiltasten, die Eingabetaste holt die
        # Langfassung. Wer nicht zuhoeren will, blaettert eben.
        # Waehrend das Fenster aufgeht, holt ein Hintergrundfaden schon
        # das Wetter. Fragt der Benutzer danach, liegt es bereits da.
        WETTER.vorwaermen()
        # Haelt Wetter und Nachrichten laufend frisch,
        # damit die Werkzeuge nur hineingreifen muessen.
        VORRAT.starten()
        # Der Anrufmonitor laeuft durchgehend mit. Er soll
        # nicht erst verbinden muessen, wenn es schon
        # klingelt.
        self._anrufmonitor = None
        try:
            import assi_fritzbox as FRITZ
            if FRITZ.eingerichtet():
                self._anrufmonitor = FRITZ.Anrufmonitor(self)
                # Ansage entfaellt: das macht jetzt die SIP-Anbindung
                self._anrufmonitor.anruf_roh.connect(
                    self._anruf_merken)
                self._anrufmonitor.start()
        except Exception as e:
            log("Anrufmonitor: %s" % e, "warning")
        # Die Weckwortmodelle brauchen rund zwanzig Sekunden.
        # Ohne diese Zeile faellt die Wartezeit bei jedem
        # Lauschbeginn erneut an und Lisa scheint taub.
        # Weckwort- und Whisper-Modell vorladen, damit die erste Frage
        # des Tages nicht wartet. PATCH-MARKE: startwaechter-13-dezember
        # Der Startwaechter macht das mit Zeitgrenze je Schritt und
        # sagt jeden Fehler und jedes Haengen an.
        import assi_start as START
        self._start_geeicht = threading.Event()
        self._start_ansage.connect(self.stimme.sprich)
        START.starten(self._start_ansage.emit, self._start_geeicht)
        # F drei oeffnet das Mithoerfenster. Es zeigt, was die
        # Spracherkennung liefert und wie Lisa es bewertet - die
        # einzige Moeglichkeit zu sehen, warum ein Ruf nicht ankam.
        import assi_mithoeren as MITHOER
        from PySide6.QtGui import QKeySequence, QShortcut
        self._mithoerfenster = MITHOER.Fenster(self)
        self._kurz_f3 = QShortcut(QKeySequence("F3"), self)
        self._kurz_f3.activated.connect(self._mithoerfenster.umschalten)
        self.bild = Wetterbild()
        self.bild.vorlesen.connect(self._kachel_vorlesen)
        self.bild.hide()
        # PATCH-MARKE: wetterbild-overlay-13-august
        # Nicht mehr ins Layout: Sie nahm dem Dashboard
        # Platz weg. Eltern bekommt sie trotzdem sofort -
        # ein Widget ohne Eltern ist ein eigenes Fenster.
        self.bild.setParent(self)

        self.liste = QListWidget()
        self.liste.setObjectName("Meldungen")
        self.liste.setAccessibleName("Meldungen")
        self.liste.setAccessibleDescription(
            "Liste der Schlagzeilen. Mit den Pfeiltasten durchgehen, "
            "mit der Eingabetaste die vollständige Meldung hören.")
        self.liste.setMinimumHeight(140)
        self.liste.setMaximumHeight(240)
        self.liste.hide()
        self.liste.itemActivated.connect(self._meldung_gewaehlt)
        haupt.addWidget(self.liste, 3)

        # PATCH-MARKE einstellungen-erreichbar
        hinweis = QLabel("")
        _alt_hinweis = ("Leertaste weckt das Programm. Escape haelt es an. "
                         "F zwei misst das Mikrofon ein. "
                         "F vier oeffnet die Einstellungen. "
                         "Strg und Q beendet das Programm.")
        hinweis.setObjectName("Hinweis")
        hinweis.setAlignment(Qt.AlignCenter)
        hinweis.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        haupt.addWidget(hinweis)

        leiste = QHBoxLayout()
        leiste.setSpacing(12)
        self.btn_wecken = QPushButton("Jetzt zuhören  (Leertaste)")
        self.btn_wecken.setMinimumHeight(58)
        self.btn_wecken.setAccessibleName("Jetzt zuhören")
        self.btn_wecken.setAccessibleDescription(
            "Startet die Aufnahme sofort, ohne das Weckwort zu sagen.")
        self.btn_wecken.clicked.connect(self._wecken)
        leiste.addWidget(self.btn_wecken)

        # PATCH-MARKE einstellungen-erreichbar
        # Ohne diesen Knopf war das Einstellungsfenster nur ueber
        # einen getrennten Aufruf zu erreichen. Wer den Bildschirm
        # nicht sieht, kommt so gar nicht hin.
        self.btn_einst = QPushButton("Einstellungen  (F4)")
        self.btn_einst.setMinimumHeight(58)
        self.btn_einst.setAccessibleName("Einstellungen")
        self.btn_einst.setAccessibleDescription(
            "Öffnet das Einstellungsfenster in einem eigenen "
            "Fenster. Der Assistent läuft dabei weiter.")
        self.btn_einst.clicked.connect(self._einstellungen_oeffnen)
        leiste.addWidget(self.btn_einst)

        self.btn_ende = QPushButton("Beenden  (Strg+Q)")
        self.btn_ende.setObjectName("Aus")
        self.btn_ende.setMinimumHeight(58)
        self.btn_ende.setAccessibleName("Beenden")
        self.btn_ende.setAccessibleDescription("Schließt das Programm.")
        self.btn_ende.clicked.connect(self.close)
        leiste.addWidget(self.btn_ende)
        haupt.addLayout(leiste)

        # PATCH-MARKE: vollbild-12-august
        # Wetter, Anrufe und Uhr wandern aus der Kopfzeile in
        # ihre Rahmen im Bild.
        # PATCH-MARKE: boerse-12-august
        # DAX und Dow als Kurve, an der Stelle des Fax.
        try:
            import assi_boerse as BOERSE
            self.boersen_kachel = BOERSE.BoersenKachel()
            self.boersen_kachel.vorlesen.connect(
                self._kachel_vorlesen)
        except Exception as _fehler:
            log("Boersenkachel fehlt: %s" % _fehler, "error")
            self.boersen_kachel = None

        for _name, _widget in (("wetter", self.heute_kachel),
                               ("boerse", self.boersen_kachel),
                               ("anrufe", self.anruf_kachel),
                               ("uhr", self.uhr_anzeige)):
            try:
                self.dashboard.einsetzen(_name, _widget)
            except Exception as _fehler:
                log("Dashboard %s: %s" % (_name, _fehler), "error")

        # PATCH-MARKE: schweben-12-august
        # Ueber das Bild statt darunter. Sonst schiebt ein
        # laufendes Telefonat das halbe Dashboard weg.
        # PATCH-MARKE: auflegen-knopf-08-dezember
        # Das Telefonfeld schwebt NICHT mehr im Dashboard: Der Anrufmodus
        # blendet das Dashboard waehrend eines Anrufs aus, und mit ihm
        # war die rote Kachel (ihr Kind) unsichtbar - der Auflegen-Knopf
        # fehlte genau dann, wenn er gebraucht wurde. Es bleibt im
        # Layout des Fensters (siehe haupt.addWidget oben).
        for _feld in (getattr(self, 'buchfeld', None),
                      getattr(self, 'timerfeld', None)):
            if _feld is not None:
                try:
                    self.dashboard.ueberlagern(_feld)
                except Exception as _fehler:
                    log('Ueberlagern: %s' % _fehler, 'error')

        # PATCH-MARKE: vorlesen-anbinden-12-august
        self.dashboard.vorlesen.connect(self._kachel_lesen)

        self.dashboard.einstellungen.connect(
            self._einstellungen_oeffnen)
        # PATCH-MARKE ausschalter-15-august
        self.dashboard.ausschalten.connect(
            self._ausschalten_gedrueckt)
        # PATCH-MARKE: einstellungen-im-dashboard-13-august
        # Wird beim ersten Oeffnen gebaut und danach behalten.
        self._einstellungsseite = None
        # PATCH-MARKE: einstellungen-sichtbar-14-oktober
        # Wann zuletzt "Die Einstellungen sind offen" gesprochen
        # wurde - siehe _einstellungen_oeffnen().
        self._einstellungen_angesagt_um = 0.0
        # PATCH-MARKE: wetterbild-overlay-13-august
        # Jetzt gibt es das Dashboard - die Wetteranzeige
        # zieht dorthin um und schwebt kuenftig darueber.
        self.dashboard.ueberlagern(self.bild)

        # Die Knoepfe werden versteckt, nicht entfernt: Sie werden
        # an mehreren Stellen angesprochen. Ihre Aufgaben gibt es
        # weiter - Leertaste weckt, Zahnrad oeffnet die
        # Einstellungen, das Fensterkreuz beendet.
        for _knopf in (self.btn_wecken, self.btn_einst,
                       self.btn_ende):
            _knopf.hide()
        self.lbl_zustand.hide()

        # PATCH-MARKE: randlos-12-august
        self.buch_kachel.hide()
        # Die letzten Reste des alten Aufbaus. Sie bleiben
        # als Objekte bestehen, weil sie an mehreren
        # Stellen angesprochen werden.
        self.lbl_antwort.hide()
        # Kein Rand um das Bild - es soll wirken, als sehe
        # man durch das Fenster in einen anderen Raum.
        _mitte = self.centralWidget()
        if _mitte is not None and _mitte.layout() is not None:
            _mitte.layout().setContentsMargins(0, 0, 0, 0)
            _mitte.layout().setSpacing(0)
        # PATCH-MARKE: zuhoeren-kachel-12-august
        # Die leere Knopfleiste und die leere Hinweiszeile
        # belegten unten noch ihre Hoehe.
        hinweis.hide()
        leiste.setContentsMargins(0, 0, 0, 0)
        leiste.setSpacing(0)
        self.dashboard.setFocus()

    def _kuerzel(self):
        QShortcut(QKeySequence("Space"), self, activated=self._leertaste)
        QShortcut(QKeySequence("Ctrl+Q"), self, activated=self.close)
        # Escape haelt an. Der Zuruf per Stimme funktioniert ueber
        # Lautsprecher nicht zuverlaessig: Das Mikrofon hoert dabei
        # ueberwiegend Lisa selbst, und die Spracherkennung bekommt ein
        # Gemisch aus beiden Stimmen. Eine Taste hat dieses Problem
        # nicht - kein Echo, keine Verzoegerung, kein Missverstaendnis.
        QShortcut(QKeySequence("Escape"), self, activated=self._abbrechen)
        QShortcut(QKeySequence("F2"), self, activated=self._einmessen)
        # Tastaturweg zum Tray-Menuepunkt "Mikrofon aus/an".
        QShortcut(QKeySequence("Ctrl+M"), self,
                  activated=self._mikrofon_umschalten)
        # PATCH-MARKE: f1-hilfe-13-dezember
        QShortcut(QKeySequence("F1"), self, activated=self._hilfe_zeigen)
        # PATCH-MARKE: tastenregel-13-dezember
        # Leertaste und Escape duerfen ein fokussiertes Bedienelement
        # nicht uebersteuern (siehe assi_tastenregel).
        self._tastenwaechter = TASTENREGEL.Tastenwaechter(
            self, dashboard_fn=lambda: getattr(self, "dashboard", None),
            einstellungen_fn=self._flaeche_wenn_offen,
            telefon_fn=self._telefon_aktiv,
            spricht_fn=lambda: self.stimme.beschaeftigt())
        self._tastenwaechter.einhaengen()
        QShortcut(QKeySequence("F7"), self, self._pause_beenden,
                  context=Qt.ApplicationShortcut)
        # PATCH-MARKE einstellungen-f4
        QShortcut(QKeySequence("F4"), self,
                  activated=self._einstellungen_oeffnen)
        # EINBAU-KENNUNG agentenverwaltung
        QShortcut(QKeySequence("F6"), self,
                  activated=self._agenten_zeigen)

    # ------------------------------------------------------- Zustaende
    def zustand(self, name, zusatz=""):
        if _pause_aktiv(self):
            return
        self._zustand = name
        # PATCH-MARKE: radio-08-dezember
        # Radio leiser, solange die Assistenz zuhoert, denkt oder spricht.
        try:
            _radio = getattr(self, "_radio", None)
            if _radio is not None:
                _radio.duecken(name != "schlaeft")
        except Exception as _fehler:
            log("Radio ducken: %s" % type(_fehler).__name__, "error")
        # PATCH-MARKE: zustandswache-30-september
        # Zeitpunkt jedes Zustandswechsels, fuer die Wache unten -
        # sie merkt so, ob denkt oder netz seit einer Minute steht,
        # ohne dass sich etwas ruehrt.
        import time as _zeit
        self._zustand_seit = _zeit.time()
        # Waehrend sie spricht, laeuft die Weckworterkennung weiter.
        # Nur so kann der Benutzer ihr ins Wort fallen. Der kurze Vorlauf
        # gibt der Sprachausgabe Zeit, ueberhaupt anzulaufen. Eine
        # Fehlermeldung wird ebenfalls gesprochen, also gilt das hier
        # genauso.
        if name in ("spricht", "fehler"):
            QTimer.singleShot(300, self._mithoeren_starten)
        text = WORTE.get(name, name)
        if zusatz:
            text += "  " + zusatz
        self.lbl_zustand.setText(text)
        self.ring.setze(name)
        # Derselbe Zustand am Kern des Dashboards. Er atmet dabei,
        # damit am Rhythmus erkennbar bleibt, dass das Programm
        # noch da ist.
        try:
            self.dashboard.zustand_setzen(name)
        except Exception:
            pass
        # PATCH-MARKE: randanzeige-30-september
        # Derselbe Zustand am Bildschirmrand - er bleibt sichtbar,
        # auch wenn kein Fenster offen ist.
        # Im Gespraechsmodus zeigt der Rahmen zwischen den Saetzen
        # seine eigene Farbe.
        rand_name = name
        if _gespraech_an(self) and name in ("offen", "schlaeft"):
            rand_name = "gespraech"
        try:
            self._randanzeige.setze(rand_name)
        except Exception:
            pass
        # PATCH-MARKE: sprachwelle-09-dezember
        try:
            self._welle.setze(WELLE.modus_fuer_zustand(name))
        except Exception as _fehler:
            log("Welle: %s" % type(_fehler).__name__, "warning")
        # PATCH-MARKE: rand-nie-versperren-17-oktober
        # Dieselbe Farbe auch am Taskleistensymbol.
        try:
            self._tray.zustand_text(WORTE.get(name, name))
            self._tray.zustand_faerben(RANDANZEIGE.FARBEN.get(rand_name))
        except Exception as fehler:
            log("Tray-Zustand: %s" % type(fehler).__name__, "warning")
        # Nur der Ton meldet den Zustand. Kein melde() hier: der
        # Screenreader wuerde sonst bei jedem Wechsel dazwischenreden.
        klang(name)

    def _geeicht(self, schwelle):
        log("Lisa startet mit Schwelle %.6f" % schwelle)
        getattr(self, "_start_geeicht", threading.Event()).set()
        self._begruessung()

    def _begruessung(self):
        if _pause_aktiv(self):
            return
        self.zustand("spricht")
        # PATCH-MARKE einmessen-automatisch
        # Ist das Mikrofon ein anderes als beim letzten Mal,
        # sind die gespeicherten Schwellen wertlos. Dann wird
        # nicht stillschweigend weitergearbeitet, sondern
        # gesagt was ansteht und durch die Messung gefuehrt.
        import assi_ohr as _OHR
        # PATCH-MARKE: mikrofon-pflicht-16-oktober
        # Ohne Mikrofon nicht still weiterlaufen: Der Benutzer muss es
        # hoeren, sonst wartet er auf eine Assistenz, die ihn nie
        # hoeren kann.
        _mikrofon_ok, _mikrofon_hinweis = _OHR.mikrofon_pruefen()
        if not _mikrofon_ok:
            log("Kein Mikrofon: %s" % _mikrofon_hinweis, "error")
            self.zustand("fehler")
            # Immer ein hoerbarer Klartext, nie ein leerer Hinweis.
            ANSAGE.sage(ANSAGE.mikrofon_hinweis(_mikrofon_hinweis),
                        self.stimme)
            return
        noetig, grund = _OHR.einmessung_noetig()
        if noetig:
            self._messung_faellig = True
            self.stimme.sprich(
                "%s Dein Mikrofon hat gewechselt, wir müssen kurz neu einpegeln."
                % self._bereit_satz())
            return
        # PATCH-MARKE: rueckruf-anbindung-12-august
        # Wer angerufen hat, waehrend der Assistent nicht lief.
        # Eine Meldung, keine Frage: Der Benutzer soll danach sofort zu
        # seinem eigenen Anliegen kommen koennen. Zurueckgerufen
        # wird ueber die Kachel oder auf Zuruf.
        try:
            import assi_anrufe as _ANRUFE
            _meldung = _ANRUFE.meldung()
        except Exception as _fehler:
            log("Anrufmeldung: %s" % _fehler, "error")
            _meldung = None
        if _meldung:
            _ANRUFE.gemeldet_merken()
            self.stimme.sprich(("%s %s" % (self._bereit_satz(), _meldung)).strip())
            return
        # PATCH-MARKE: audio-bereich-14-oktober
        # Fehlt das gespeicherte Mikrofon, sagt es genau einmal pro
        # Lage - ein Merker in den Einstellungen verhindert, dass
        # derselbe Satz bei jedem weiteren Start wiederkommt.
        try:
            import assi_feld_audio as _AUDIO
            _mikrofon_meldung = _AUDIO.mikrofon_lage_pruefen()
        except Exception as _fehler:
            log("Mikrofon-Lage: %s" % _fehler, "error")
            _mikrofon_meldung = None
        if _mikrofon_meldung:
            self.stimme.sprich(("%s %s" % (self._bereit_satz(),
                                           _mikrofon_meldung)).strip())
            return
        # PATCH-MARKE: schluessel-ansage-13-dezember
        # Ohne Schluessel kann die Assistenz nicht antworten: Das wird
        # gesagt, samt dem Ort, an dem man ihn einträgt.
        _schluessel_satz = ANSAGE.schluessel_hinweis()
        if _schluessel_satz:
            log("Kein Schluessel eingetragen.", "error")
            self.zustand("fehler")
            ANSAGE.sage(_schluessel_satz, self.stimme)
            return
        # Umbau OpenRouter, 8.12.2026: Keine Startbegruessung. Sie
        # redet nicht von selbst los, sie wartet auf das Weckwort.
        if not self._bereit_satz():
            self.zustand("schlaeft")
            self._lauschen_starten()
            return
        self.stimme.sprich(SAETZE.BEREIT)

    def _bereit_satz(self):
        """Der Bereit-Satz, nur wenn die Startbegruessung eingeschaltet
        ist (Vorgabe aus), sonst leer."""
        try:
            import assi_einstellungen as _E
            return SAETZE.BEREIT if _E.startbegruessung_an() else ""
        except Exception:
            return ""

    def _ohne_alexa_erlaubt(self):
        """Darf das Mikrofon nach einer Ansage ohne neues Weckwort
        aufgehen? Nur mit dem Schalter nachfrage_ohne_weckwort - und
        immer bei Telefon (Annehmen?), Notruf und direkten Fragen."""
        if (getattr(self, "_klingel_frage", None) is not None
                or getattr(self, "_notruf_laeuft", False)
                or getattr(self, "_kontakt_rueckfrage", None)
                or getattr(self, "_antwort_rueckfrage", False)):
            return True
        # PATCH-MARKE: gespraechsmodus-09-dezember
        if _gespraech_an(self):
            return True
        try:
            import assi_einstellungen as _E
            return _E.nachfrage_ohne_weckwort()
        except Exception:
            return False

    # Wie lange Lisa nach einer Antwort offen bleibt. Zwanzig Sekunden
    # waren zu knapp: Der Benutzer musste fuer jede Nachfrage erneut ihren
    # Namen rufen. Eine Minute deckt ein normales Gespraech ab.
    # PATCH-MARKE nachlauf-zehn
    # Zehn Sekunden, um anzufangen - nicht, um fertig zu werden.
    # Sobald der Benutzer redet, laeuft die Frist nicht mehr weiter;
    # darum kuemmert sich die Aufnahme selbst.
    NACHLAUF_MS = 10000

    def _nach_dem_sprechen(self):
        """Wird nach jeder Sprachausgabe aufgerufen. Erst danach darf das
        Mikrofon wieder belegt werden, sonst hoert Lisa sich selbst.

        Statt sofort einzuschlafen bleibt sie zwanzig Sekunden offen
        und nimmt einen weiteren Satz ohne Weckwort an."""
        if _pause_aktiv(self):
            return
        self.uhr.merke("Sprachausgabe verklungen")
        if _gespraech_an(self):
            if self._gespraech.abgelaufen():
                self._gespraech.beenden("Stille")
            else:
                self._gespraech.aktivitaet()
        # PATCH-MARKE: timer-ab-jetzt-17-oktober
        # Das Ende von "... Ab jetzt." ist der Startpunkt des Timers.
        try:
            self._timer_verankern()
        except Exception as fehler:
            log("Timer-Start: %s" % type(fehler).__name__, "error")
        # PATCH-MARKE echo-zeitfenster
        # Wann die eigene Stimme verklungen ist. Was
        # unmittelbar danach hereinkommt, ist meist ihr
        # Nachhall aus dem Lautsprecher.
        import time as _t
        self._verklungen_um = _t.time()
        if Lisa._koppel_frage_offen(self):
            if self.stimme.beschaeftigt():
                return
            self.zustand("offen")
            kopplung = self._kopplung
            QTimer.singleShot(400, lambda: self._koppel_hoeren(kopplung))
            return
        # PATCH-MARKE: wetter-weg-nach-ansage-13-august
        # Die Ansage ist zu Ende - die Wetteranzeige hat
        # ihren Zweck erfuellt und gibt das Dashboard
        # wieder frei. In eigenem Versuch: Faellt das aus,
        # darf es die Rueckkehr in den Ruhezustand nicht
        # mitreissen.
        try:
            _bild = getattr(self, "bild", None)
            if _bild is not None and _bild.isVisible():
                _bild.leeren()
                _bild.hide()
        except Exception as _fehler:
            log("Wetteranzeige wegnehmen: %s" % _fehler,
                "error")
        # Erst wenn die Ansage verklungen ist, sonst misst die
        # Ruhemessung die eigene Stimme aus dem Lautsprecher.
        if getattr(self, "_messung_faellig", False):
            self._messung_faellig = False
            self._einmessen()
            return
        # PATCH-MARKE: stummer-abbruch-17-oktober
        # Eine offene Rueckfrage (Alarm, Anruf, Ja/Nein) wartet auf die
        # Antwort, auch wenn der Anzeigezustand zwischendurch wechselte.
        rueckfrage_offen = self._rueckfrage_offen()
        if rueckfrage_offen and self._zustand != "spricht":
            log("Ansage verklungen, Zustand %s, Rueckfrage offen: "
                "Mikrofon geht auf." % self._zustand)
            self._hatte_gespraech = True
            self.zustand("spricht")
        if self._zustand != "spricht":
            # PATCH-MARKE: zustand-zurueck-13-august
            # Der Kern darf keine Farbe behalten, die nicht mehr
            # gilt. Ist keine Antwort mehr unterwegs, gehoert er
            # zurueck in die Ruhe - egal warum diese Methode
            # gleich umkehrt.
            # PATCH-MARKE nachlauf-zehn
            # Lief ein Gespraech, gehoert der Kern nicht ins
            # Schlafen, sondern in den Nachlauf: Wer eben noch
            # gefragt wurde, muss ohne Weckwort antworten
            # koennen. Die Notbremse bleibt fuer den Fall, fuer
            # den sie gedacht war - ein haengender Zustand ohne
            # vorheriges Gespraech.
            # PATCH-MARKE: netz-fehler-zuruecksetzen-30-september
            # netz (seit Block 19) und fehler (seit Block 10) fehlten
            # hier - der Rahmen blieb in genau diesen beiden Farben
            # haengen, obwohl die Ansage laengst verklungen war.
            if self._denker is None and self._zustand in (
                    "denkt", "arbeitet", "netz", "fehler"):
                if self._hatte_gespraech and self._ohne_alexa_erlaubt():
                    log("Zustand stand noch auf %s, weiter im "
                        "Nachlauf." % self._zustand)
                    self.zustand("offen")
                    QTimer.singleShot(
                        400,
                        lambda: self._aufnehmen(nachlauf=True))
                    return
                log("Zustand stand noch auf %s, zurueck in die "
                    "Ruhe." % self._zustand)
                self._lauschen_starten()
            return
        if self._messschritt is not None:
            self._messschritt_weiter()
            return
        # PATCH-MARKE: weckwort-test-17-oktober
        # Im Mikrofontest oeffnet nicht das Ende der Ansage das
        # Mikrofon, sondern der Test selbst.
        if getattr(self, "_weckwort_test", None) is not None:
            return
        if getattr(self, "_telefon_laeuft", False):
            self._lauschen_starten()
            return
        # Solange noch eine Antwort unterwegs ist, bleibt das Mikrofon
        # zu. Sonst passiert Folgendes: Die kurze Bestaetigung ist nach
        # zwei Sekunden durch, das Mikrofon geht auf, und die eigentliche
        # Antwort wird hineingesprochen. Lisa hoert sich selbst, haelt es
        # fuer den Benutzer und antwortet darauf - ein Gespraech mit sich
        # selbst. Mit DeepSeek fiel das nie auf, weil die Antwort
        # schneller da war als die Bestaetigung. Mit Gemini und Suche
        # dauert sie drei bis sechs Sekunden.
        if self._denker is not None:
            log("Antwort noch unterwegs, Mikrofon bleibt zu.")
            return
        # Beim Vorlesen treibt der Horcher den Ablauf, nicht dieses
        # Signal. Sonst wuerde jede fertige Meldung zusaetzlich einen
        # Sprung zur naechsten ausloesen und Lisa saegte zwei Meldungen
        # auf einmal durch.
        if self._vorleser is not None and self._vorleser.modus == "lesen":
            return
        # PATCH-MARKE: nachfrage-fenster-30-september
        # Stufe null heisst: kein Nachfrage-Fenster, sofort zurueck
        # zum Weckwort - unabhaengig davon, ob ein Gespraech lief.
        if (self._hatte_gespraech and self._ohne_alexa_erlaubt()
                and (self._nachfrage_sekunden() > 0 or rueckfrage_offen)):
            self.zustand("offen")
            # Kurze Pause, damit der Lautsprecher ausklingt, bevor das
            # Mikrofon aufgeht.
            QTimer.singleShot(400, lambda: self._aufnehmen(nachlauf=True))
        else:
            QTimer.singleShot(400, self._lauschen_starten)

    def _rueckfrage_offen(self):
        """Wartet eine gesprochene Rueckfrage auf des Benutzers Antwort?"""
        if (getattr(self, "_kontakt_rueckfrage", None)
                or getattr(self, "_antwort_rueckfrage", False)):
            return True
        try:
            if self._alarm_dialog.offen:
                return True
            dialog = getattr(self, "_anrufdialog", None)
            if dialog is not None and dialog.offen:
                return True
            return getattr(self, "_ja_nein", None) is not None
        except Exception:
            return False

    def _nachlauf_endet(self):
        """Niemand hat weitergesprochen. Zurueck ins Mithoeren."""
        if self._zustand == "offen":
            self._lauschen_starten()

    # -------------------------------------------------------- Lauschen
    def _aufraeumen(self):
        """Liste und Kurve weg, Ring zurueck. Wird gerufen, wenn ein
        neues Thema beginnt."""
        self.bild.leeren()
        self.liste.hide()
        self.liste.clear()
        self.ring.show()

    def _lauschen_starten(self):
        if Lisa._koppel_frage_offen(self):
            return
        if getattr(self, "_weckwort_training_offen", False):
            return
        self._kontakt_rueckfrage = None
        self._kontakt_entwurf = None
        self._antwort_rueckfrage = False
        # PATCH-MARKE: mikrofon-aus-30-september
        # Steht das Mikrofon auf aus, bleibt es aus. Ohne diese
        # Zeile haette jeder der vielen Aufrufe hier - nach dem
        # Sprechen, nach einem Telefonat - die Weckworterkennung
        # wieder scharf gemacht.
        if getattr(self, "_mikrofon_aus", False):
            return
        # PATCH-MARKE: weckwort-test-17-oktober
        # Waehrend des Mikrofontests bleibt das Weckwort aus.
        if getattr(self, "_weckwort_test", None) is not None:
            return
        if getattr(self, "_mikrofon_seite", None):
            return
        # Der Zustand gehoert zuerst zurueckgesetzt, nicht erst
        # nach den Abbruchbedingungen. Laeuft der Weckwort-Faden
        # schon - nach dem Sprechen ist das immer so, weil
        # _mithoeren_starten ihn gestartet hat -, kehrte die
        # Methode frueher hier um, und im Fenster blieb stehen,
        # woran zuletzt gearbeitet wurde.
        # PATCH-MARKE: ruhezustand-12-august
        # Bedingungslos. An mehreren Stellen wird _zustand direkt
        # zugewiesen; steht dort schon schlaeft, waehrend der Kern
        # noch violett leuchtet, verhinderte die alte Bedingung
        # gerade die Korrektur.
        # PATCH-MARKE: wetterbild-overlay-13-august
        # Zurueck im Ruhezustand heisst: Die Wetteranzeige
        # hat ihren Zweck erfuellt und geht weg. Sie soll
        # das Dashboard ueberlagern, nicht besetzen.
        # Das Wegnehmen der Wetteranzeige sitzt jetzt beim
        # Verklingen der Sprachausgabe. Hier war es
        # wirkungslos: Laeuft der Weckwort-Faden schon,
        # kommt diese Methode gar nicht so weit.
        self.zustand("schlaeft")
        if self._wecker is not None and self._wecker.isRunning():
            return
        # Solange eine Aufnahme laeuft, gehoert ihr das Mikrofon.
        # Beide gleichzeitig geht nicht; wer es doch versucht, bekommt
        # ein belegtes Geraet und hoert danach gar nichts mehr.
        if self._aufnahme is not None or self._horcher is not None:
            log("Mikrofon noch belegt, Weckwort-Faden wartet.")
            QTimer.singleShot(500, self._lauschen_starten)
            return
        # Ortsfest ueber openWakeWord. Die alte Klasse WeckWort
        # bleibt eingebunden, falls der Weg zurueck noetig wird.
        self._wecker = OWW.WeckWort(WECKWORT(), spricht=False, parent=self)
        # PATCH-MARKE: weckwort-regler-17-oktober
        # Ist der Abschnitt Weckwort offen, meldet der Faden nur Zahlen
        # und weckt nie.
        if not self._anzeige_verbinden(self._wecker):
            self._wecker.erkannt.connect(self._geweckt)
        self._wecker.stoerung.connect(self._stoerung)
        if hasattr(self._wecker, "hinweis"):
            self._wecker.hinweis.connect(self._stimmen_hinweis)
        self._wecker.start()
        self._wecker_mikrofon_loggen()

    def _mithoeren_starten(self):
        """Weckwort-Faden waehrend der Sprachausgabe.

        Anders als _lauschen_starten setzt diese Methode den Zustand
        nicht um: Lisa spricht ja gerade, und im Fenster soll auch
        weiter Antwortet stehen.

        Sie haelt sich zurueck, wenn ein Horcher oder eine Aufnahme
        das Mikrofon bereits belegt. Beim Vorlesen von Nachrichten ist
        das der Fall - dort gibt es die Zurufsteuerung ohnehin.

        PATCH-MARKE: unterbrechen-in-jedem-zustand-14-oktober
        Geprueft wird die tatsaechliche Ausgabe (self.stimme.
        beschaeftigt()), nicht mehr der angezeigte Zustand. Eine
        Werkzeug-Taetigkeit (Zustand netz oder denkt) kann die
        Anzeige ueberschreiben, waehrend edge-tts noch mitten in
        einer langen Antwort steckt - genau dieser Unterschied liess
        das Mithoeren am 14.10.2026 fast eine Minute stillstehen,
        waehrend die Ausgabe weiterlief.

        PATCH-MARKE: mithoeren-an-ausgabe-gekoppelt-14-oktober
        Ausgeloest wird sie jetzt direkt vom Beginn der Ausgabe
        (Stimme.begonnen), nicht mehr nur vom Namen des Anzeige-
        zustands - der kann durch eine Werkzeug-Taetigkeit laengst
        ueberschrieben sein, ohne dass das Mithoeren je anlief. Jeder
        Verzicht und jeder Start steht im Log, damit sich das naechste
        Mal belegen laesst, woran es lag."""
        if Lisa._koppel_frage_offen(self):
            return
        if getattr(self, "_weckwort_training_offen", False):
            return
        if getattr(self, "_mikrofon_aus", False):
            log("Mithoeren uebersprungen: Mikrofon ist aus.")
            return
        if getattr(self, "_weckwort_anzeige_offen", False):
            return
        if getattr(self, "_telefon_laeuft", False):
            return
        if not self.stimme.beschaeftigt():
            log("Mithoeren uebersprungen: keine Ausgabe im Gange.")
            return
        if self._wecker is not None and self._wecker.isRunning():
            # Kein Uebersprungen-Logeintrag: Das ist der Normalfall,
            # wenn begonnen() und der 300-ms-Zustandsweg kurz
            # hintereinander denselben Start versuchen.
            return
        if self._horcher is not None:
            log("Mithoeren uebersprungen: Horcher haelt das Mikrofon.")
            return
        # Beim Vorlesen von Nachrichten lauscht der Horcher bereits.
        # Ein zweites Ohr auf demselben Mikrofon fuehrt dazu, dass
        # beide denselben Ton bekommen und der falsche entscheidet.
        if self._vorleser is not None:
            log("Mithoeren uebersprungen: Vorleser laeuft schon mit "
                "eigenem Zuruf.")
            return
        if self._aufnahme is not None and self._aufnahme.isRunning():
            log("Mithoeren uebersprungen: Aufnahme haelt das Mikrofon.")
            return
        self._wecker = OWW.WeckWort(WECKWORT(), spricht=True, parent=self)
        self._wecker.erkannt.connect(self._geweckt)
        self._wecker.stoerung.connect(self._stoerung)
        if hasattr(self._wecker, "hinweis"):
            self._wecker.hinweis.connect(self._stimmen_hinweis)
        self._wecker.start()
        self._wecker_mikrofon_loggen()
        log("Mithoeren gestartet (Zustand %s)" % self._zustand)

    # PATCH-MARKE: ereignis-waechter-17-oktober
    WECKER_STOPP_WARTE_MS = 200
    ALTE_AUFNAHME_WARTE_MS = 200

    # PATCH-MARKE: unterbrechen-in-jedem-zustand-14-oktober
    STILLE_POLL_MS = 50
    STILLE_HOECHSTENS_MS = 1500

    def _ausgabe_stoppen(self, grund=""):
        """Bricht jede laufende oder anstehende Ausgabe sofort ab:
        Wiedergabe, Synthese und die gesamte Warteschlange - in JEDEM
        Zustand, nicht nur wenn das Dashboard spricht anzeigt.

        Der Grund: Eine parallele Werkzeug-Taetigkeit kann die
        Anzeige auf netz oder denkt stellen, waehrend die Ausgabe von
        vorhin noch laeuft. Am 14.10.2026 fehlte deshalb die
        Abbruch-Zeile im Log, obwohl Lisa weitersprach und sogar die
        folgende Aufnahme damit vollsprach.

        Gibt zurueck, ob ueberhaupt etwas zu unterbrechen war. Wie
        viele Stuecke dabei verworfen wurden, steht danach in
        self._letzte_abbruch_stuecke - die Notbremse-Taste
        protokolliert damit auch die Null-Stuecke-Faelle."""
        lief = self.stimme.beschaeftigt()
        if self._vorleser is not None and self._vorleser.modus == "lesen":
            lief = True
        self._letzte_abbruch_stuecke = 0
        if lief:
            self._kontakt_rueckfrage = None
            self._kontakt_entwurf = None
            self._antwort_rueckfrage = False
            if grund:
                log(grund)
            self._letzte_abbruch_stuecke = self.stimme.abbrechen()
        if self._vorleser is not None:
            self._vorleser.modus = "liste"
        return lief

    def _warte_auf_stille_dann(self, funktion, verstrichen_ms=0,
                               hoechstens_ms=None):
        """Oeffnet das Mikrofon erst, wenn die Ausgabe nachweislich
        still ist - nicht blind nach einer festen Zeit.

        Ohne das nimmt die naechste Aufnahme Lisas eigenes, noch
        nachklingendes Wort mit auf: Sie haelt den Nachhall fuer
        Sprache, und das Satzende wird nie erkannt. Genau das stand
        am 14.10.2026 um 10:16:55 im Log - volle 30 Sekunden
        Hoechstdauer statt der ueblichen 1,4 Sekunden Stille.

        Eine Notbremse bleibt: Nach STILLE_HOECHSTENS_MS wird so oder
        so aufgenommen, auch wenn sich der Tondienst nicht meldet."""
        if _pause_aktiv(self):
            return
        if not self.stimme.beschaeftigt() and not DIENST.beschaeftigt():
            funktion()
            return
        # hoechstens_ms: Der Mikrofontest wartet auf eine mehrere
        # Sekunden lange Ansage, da reichen die 1,5 Sekunden der
        # Notbremse nicht.
        grenze = (hoechstens_ms if hoechstens_ms is not None
                  else self.STILLE_HOECHSTENS_MS)
        if verstrichen_ms >= grenze:
            log("Ausgabe nach %d ms nicht als still erkannt, nehme "
                "trotzdem auf." % verstrichen_ms, "warning")
            funktion()
            return
        QTimer.singleShot(
            self.STILLE_POLL_MS,
            lambda: self._warte_auf_stille_dann(
                funktion, verstrichen_ms + self.STILLE_POLL_MS,
                hoechstens_ms))

    def _lauschen_stoppen(self):
        if self._wecker is None:
            return
        self.uhr.merke("Weckwort-Faden wird gestoppt")
        # PATCH-MARKE: ereignis-waechter-17-oktober
        # Hoechstens kurz warten: Der Hauptthread darf nie drei
        # Sekunden stehen, weil ein Faden noch auf einen Mikrofonblock
        # wartet. Steht er danach nicht, wird er festgehalten (unten).
        steht = self._wecker.stoppen(self.WECKER_STOPP_WARTE_MS)
        if not steht:
            # Nicht freigeben. Ein QThread-Objekt, dessen Faden
            # noch laeuft, reisst beim Aufraeumen den ganzen
            # Prozess mit - lautlos, mitten im Betrieb. Lieber
            # haelt der Assistent das Objekt fest, bis der Faden
            # von selbst fertig ist.
            log("Weckwort-Faden steht noch nicht, "
                "wird nicht freigegeben.")
            self._wecker_alt = getattr(self, "_wecker_alt", [])
            self._wecker_alt.append(self._wecker)
            self._wecker = None
            self._alte_faeden_aufraeumen()
            return
        self.uhr.merke("Weckwort-Faden steht, Mikrofon frei")
        self._wecker = None
        self._alte_faeden_aufraeumen()

    def _alte_faeden_aufraeumen(self):
        """Gibt festgehaltene Faeden frei, sobald sie stehen.

        Sie liegen nur so lange herum, bis sie von selbst
        fertig sind. Ohne dieses Aufraeumen wuechse die Liste
        ueber einen langen Tag hinweg."""
        uebrig = []
        for faden in getattr(self, "_wecker_alt", []):
            try:
                if faden.isRunning():
                    uebrig.append(faden)
            except Exception:
                continue
        self._wecker_alt = uebrig

    def _wecker_mikrofon_loggen(self):
        """Welches Geraet der eben gestartete Weckwort-Faden
        tatsaechlich oeffnet - siehe assi_ohr._geraet(). Das ist
        dasselbe Geraet wie die Audio-Wahl in den Einstellungen,
        sofern seit deren Speichern einmal neu gestartet wurde; das
        sagt die Audio-Seite beim Speichern auch ausdruecklich
        (assi_feld_audio.sichern)."""
        try:
            import sounddevice as sd
            import assi_ohr as OHR
            index = OHR._geraet()
            if index is None:
                index = sd.default.device[0]
            name = sd.query_devices(index)["name"]
            log("Weckwort-Faden laeuft, Mikrofon: %s (Index %s)"
                % (name, index))
        except Exception as fehler:
            log("Weckwort-Faden, Mikrofon-Log: %s" % fehler, "warning")

    def _zeit(self):
        """Eigener Zeitpunkt statt eines nackten time.time() im
        Methodenkoerper - so laesst er sich in Tests durch eine
        Attrappe ersetzen (siehe _einstellungen_oeffnen)."""
        import time as _t
        return _t.time()

    def _wecker_waechter(self):
        """Alle WAECHTER_INTERVALL_MS Millisekunden (Takt in
        __init__): findet einen stillstehenden Weckwort-Faden, den
        kein eigener Pfad mehr neu startet - zum Beispiel, wenn ein
        Mikrofontest ohne fertig-Signal endet. Steht das Mikrofon
        ausdruecklich auf aus (Tray-Menue), bleibt es aus."""
        if getattr(self, "_weckwort_training_offen", False):
            return
        if getattr(self, "_mikrofon_aus", False):
            return
        if self._wecker is not None and self._wecker.isRunning():
            return
        # PATCH-MARKE: stummer-abbruch-17-oktober
        # Waehrend die Assistenz spricht, startet nur Mithoeren den
        # Weckwort-Faden. Der Waechter setzte den Zustand sonst auf
        # schlaeft, und das Ende der Ansage ging ins Leere (offene
        # Rueckfrage ohne Mikrofon).
        try:
            if self.stimme.beschaeftigt():
                return
        except Exception:
            pass
        beschaeftigt = (
            self._aufnahme is not None
            or self._horcher is not None
            or getattr(self, "_mikrofontest", None) is not None
            or getattr(self, "_messschritt", None) is not None
            or self._denker is not None
            or getattr(self, "_notruf_laeuft", False)
            or getattr(self, "_kontakt_rueckfrage", None)
            or getattr(self, "_antwort_rueckfrage", False)
        )
        if beschaeftigt:
            return
        if self._einstellungsseite is not None \
                and self._einstellungsseite.ist_offen():
            grund = "Einstellungen offen"
        else:
            grund = "unbekannt"
        log("Waechter: Weckwort-Faden war aus, starte neu (Grund %s)"
            % grund)
        self._lauschen_starten()

    def _wecken(self):
        """Von Hand geweckt, ohne Weckwort."""
        if getattr(self, "_weckwort_training_offen", False):
            return
        if _pause_aktiv(self):
            return
        mikrofon_aus = getattr(self, "_mikrofon_aus", False)
        if self._zustand == "hoert" or (
                self._zustand == "denkt" and not mikrofon_aus):
            return
        self._nachlauf.stop()
        self._lauschen_stoppen()
        if mikrofon_aus:
            self._warte_auf_stille_dann(lambda: self._aufnehmen(manuell=True))
        else:
            self._aufnehmen()

    def _geweckt(self, text):
        if Lisa._koppel_frage_offen(self):
            return
        if getattr(self, "_weckwort_training_offen", False):
            return
        if getattr(self, "_mikrofon_aus", False):
            return
        self.uhr.beginn("Weckwort erkannt")
        # Faellt das Weckwort mitten in einer Ausgabe, hat der Benutzer
        # etwas Wichtigeres zu sagen als Lisa. Sie hoert sofort auf -
        # in JEDEM Zustand, nicht nur wenn das Dashboard spricht
        # anzeigt. Siehe _ausgabe_stoppen.
        unterbrochen = self._ausgabe_stoppen(
            "Weckwort waehrend der Ausgabe, Lisa bricht ab.")
        self._nachlauf.stop()
        self._wecker = None
        if unterbrochen:
            # Nach dem Abbruch steckt noch ein Rest im Lautsprecher.
            # Wer sofort aufnimmt, zeichnet Lisas letzte Worte mit auf
            # und Whisper haengt sie vor des Benutzers Satz. Erst wenn die
            # Ausgabe nachweislich still ist, geht das Mikrofon auf.
            self._warte_auf_stille_dann(self._aufnehmen)
            return

        # Wer den Satz gleich mitspricht, soll nicht noch einmal
        # anfangen muessen.
        gleich_mit = satz_nach_weckwort(text)
        if gleich_mit:
            log("Satz stand schon dabei: %s" % gleich_mit)
            self.uhr.merke("Satz kam zusammen mit dem Weckwort")
            self._verstanden(gleich_mit)
            return
        # Auch ohne Unterbrechung erst aufnehmen, wenn Ton und
        # Ausgabe still sind: Der Umgebungspegel wird gleich zu
        # Beginn der Aufnahme gemessen, ein Nachklang hebt die
        # Schwelle ueber des Benutzers Stimme. Ist schon alles still,
        # laeuft die Aufnahme sofort an.
        self._warte_auf_stille_dann(self._aufnehmen)

    # -------------------------------------------------------- Aufnahme
    def _aufnehmen(self, nachlauf=False, manuell=False):
        if getattr(self, "_weckwort_training_offen", False):
            return
        if _pause_aktiv(self) or (getattr(self, "_mikrofon_aus", False) and not manuell):
            return
        # PATCH-MARKE keine-zweite-aufnahme
        # Eine zweite Aufnahme auf demselben Mikrofon zerreisst
        # den Satz: Jede bekommt eine Haelfte, und es laufen
        # zwei vollstaendige Durchlaeufe mit zwei Antworten.
        alt = self._aufnahme
        koppelfrage = Lisa._koppel_frage_offen(self)
        if koppelfrage and (not nachlauf or self.stimme.beschaeftigt()
                             or alt is not None):
            return
        if alt is not None and alt.isRunning():
            if not self._im_nachlauf:
                log("Aufnahme laeuft bereits, Ausloeser verworfen.")
                return
            # Eine wartende Nachlauf-Aufnahme darf abgeloest
            # werden - aber sauber gestoppt, nicht vergessen.
            log("Nachlauf-Aufnahme wird fuer eine richtige beendet.")
            try:
                alt.fertig.disconnect()
                alt.leer.disconnect()
                alt.stoerung.disconnect()
            except Exception:
                pass
            if hasattr(alt, "stoppen"):
                alt.stoppen()
            # Nur kurz warten, der Rest laeuft von selbst aus; die
            # Referenz bleibt, damit Qt den Faden nicht zu frueh
            # freigibt.
            if not alt.wait(self.ALTE_AUFNAHME_WARTE_MS):
                self._wecker_alt = getattr(self, "_wecker_alt", [])
                self._wecker_alt.append(alt)
        # PATCH-MARKE: nachfrage-fenster-30-september
        # Der Weckwort-Faden laeuft nach dem Sprechen fast immer
        # schon, weil _mithoeren_starten ihn waehrend der Ausgabe
        # scharf gemacht hat. Ohne diese Zeile liefen er und die
        # Aufnahme gleichzeitig auf demselben Mikrofon - genau der
        # Fall, vor dem der Kommentar in _lauschen_starten warnt.
        self._lauschen_stoppen()
        self.uhr.merke("Aufnahme wird gestartet")
        self._im_nachlauf = nachlauf
        if not nachlauf:
            self.zustand("hoert")
            self.uhr.merke("Zustand hoert gesetzt, Ton ab")
        # Im Nachfrage-Fenster wartet sie, ob noch etwas kommt - wie
        # lange, steht in den Einstellungen.
        if koppelfrage:
            from assi_kopplung import NACHFRAGE_SEK
            geduld = NACHFRAGE_SEK
        else:
            geduld = float(self._nachfrage_sekunden()) if nachlauf else 7.0
        kontaktfrage = nachlauf and not koppelfrage and bool(
            getattr(self, "_kontakt_rueckfrage", None))
        if kontaktfrage:
            import assi_einstellungen as _E
            geduld = max(20.0, _E.nachfrage_sekunden())
        antwortfrage = (nachlauf and not koppelfrage
                        and getattr(self, "_antwort_rueckfrage", False))
        if antwortfrage and not geduld:
            import assi_einstellungen as _E
            geduld = _E.VORGABE["rueckmeldung"]["nachfrage_sekunden"]
        namensfrage = kontaktfrage and self._kontakt_rueckfrage == "name"
        # PATCH-MARKE: rueckfrage-ja-17-oktober
        # Wartet eine Rueckfrage auf Ja oder Nein, ist die Antwort kurz:
        # niedrigere Schwelle, keine Mindestsprechdauer.
        _dialog_offen = getattr(getattr(self, "_anrufdialog", None),
                                "offen", False)
        _kurz = bool(getattr(self, "_ja_nein", None) is not None
                     or _dialog_offen or getattr(self, "_telefon_laeuft", False)
                     or kontaktfrage or antwortfrage)
        optionen = {"volle_geduld": True} if (
            kontaktfrage or antwortfrage or koppelfrage) else {}
        if koppelfrage:
            optionen["vertraulich"] = True
        if kontaktfrage:
            optionen["kontaktfrage"] = True
        if namensfrage:
            optionen["freier_name"] = True
        self._aufnahme = Aufnahme(self, geduld_sek=geduld,
                                  quelle=self._audioquelle, kurz=_kurz,
                                  **optionen)
        self._aufnahme.fertig.connect(self._verstanden)
        self._aufnahme.leer.connect(self._nichts_gehoert)
        self._aufnahme.stoerung.connect(self._stoerung)
        self._aufnahme.start()
        if nachlauf:
            # Im Nachlauf bleibt der Zustand "offen"; die Welle zeigt
            # trotzdem, dass jetzt zugehoert wird.
            try:
                self._welle.setze("hoert")
            except Exception as _fehler:
                log("Welle: %s" % type(_fehler).__name__, "warning")

    def _welle_mikro(self):
        """Mikrofonpegel fuer die Welle (0..1); ohne Aufnahme 0."""
        a = getattr(self, "_aufnahme", None)
        if a is None:
            return 0.0
        return PEGEL.mikrofon_zu_welle(getattr(a, "pegel_jetzt", 0.0))

    def _welle_ausgabe(self):
        """Pegel der laufenden Ausgabe (0..1) oder None, wenn unbekannt."""
        return PEGEL.AUSGABE.jetzt()

    def _verstanden(self, text):
        """Zweistufige Antwort: erst die Bestaetigung, die aus dem
        Zwischenspeicher kommt und deshalb sofort da ist. Das
        eigentliche Ergebnis folgt, sobald es vorliegt.

        Bei Wetter und bei Handgriffen entfaellt die Bestaetigung: die
        Antwort ist ohnehin sofort da, ein vorgeschaltetes Moment mal
        wuerde sie nur ausbremsen."""
        if Lisa._koppel_aufnahme_veraltet(self):
            return
        # Die Quelle steht an der Aufnahme, bevor sie hier
        # weggenommen wird. Heute immer pc - mitgefuehrt fuer
        # spaetere Quellen, die dieselbe Strecke nutzen.
        self._quelle = getattr(self._aufnahme, "quelle", "pc") \
            if self._aufnahme is not None else "pc"
        self._aufnahme = None
        if _pause_aktiv(self):
            return
        if getattr(self, "_mikrofon_aus", False):
            if GESPRAECH.ist_fortsetzen(text):
                self._pause_beenden()
            else:
                self.zustand("schlaeft")
            return
        if Lisa._koppel_frage_offen(self):
            self._ja_nein_auswerten(text)
            return
        if getattr(self, "_telefon_laeuft", False):
            if not Lisa._anruf_sprachbefehl(self, text):
                self._lauschen_starten()
            return
        kontaktfrage = getattr(self, "_kontakt_rueckfrage", None)
        if not kontaktfrage:
            kontaktanzeige = getattr(self, "lbl_kontakt", None)
            if kontaktanzeige is not None:
                kontaktanzeige.hide()
        self.lbl_antwort.setText(text)
        if not kontaktfrage or getattr(self, "_kontakt_entwurf", None) is None:
            melde(self.lbl_antwort, text)
        self.uhr.merke("Text erkannt, Aufnahme und Google fertig")
        self._nachlauf.stop()
        # PATCH-MARKE nicht-gemeint-15-august
        # Nur hier ist noch bekannt, ob der Satz ohne Weckwort
        # hereinkam. Zwei Zeilen weiter ist die Angabe geloescht.
        antwortfrage = self._im_nachlauf and getattr(self, "_antwort_rueckfrage", False)
        self._antwort_rueckfrage = False
        self._ohne_weckwort = self._im_nachlauf and not antwortfrage
        self._im_nachlauf = False
        self._hatte_gespraech = True
        if kontaktfrage == "name":
            from assi_kontakte import namensantwort_abbruch

            self._kontakt_name_nachfragen = 0
            if namensantwort_abbruch(text):
                log("Kontaktanlegen auf ausdruecklichen Wunsch abgebrochen.")
                self._lauschen_starten()
                return
            if getattr(self, "_kontakt_entwurf", None) is not None:
                self._kontakt_entwurf = text
                Lisa._kontakt_anzeigen(self, text)
                self._geantwortet(text, "Und die Nummer?",
                                  kontakt_rueckfrage="nummer", kontakt_lokal=True)
                return
            self._geantwortet(
                text, f"Ich habe {text} verstanden. Welche Nummer soll ich eintragen?",
                kontakt_rueckfrage="nummer", kontakt_lokal=True)
            return
        if (kontaktfrage == "nummer"
                and getattr(self, "_kontakt_entwurf", None) is not None):
            from assi_kontakte import namensantwort_abbruch, nummer_speichern

            if namensantwort_abbruch(text):
                self._lauschen_starten()
                return
            antwort, schritt, nummer = nummer_speichern(self._kontakt_entwurf, text)
            if nummer is not None:
                Lisa._kontakt_anzeigen(self, self._kontakt_entwurf, nummer)
            if schritt is None:
                self._kontakt_entwurf = None
            self._geantwortet(text, antwort, kontakt_rueckfrage=schritt,
                              kontakt_lokal=True)
            return
        # Steht eine Meldungsliste, darf der Benutzer jederzeit eine
        # Nummer nennen, auch lange nach dem Vorlesen.
        if (self._vorleser is not None
                and not getattr(self, "_kontakt_rueckfrage", None)
                and GESPRAECH.pause_befehl(text) is None):
            nummer = NEWS.nummer_aus(text)
            if nummer is not None:
                self._volltext_holen(nummer - 1)
                return
            stelle = NEWS.treffer_aus(text, self._vorleser.artikel)
            if stelle is not None:
                self._volltext_holen(stelle)
                return
        # Zuerst pruefen, ob das Mikrofon nur Lisas eigene Stimme
        # aufgefangen hat. Ohne diese Pruefung antwortet sie auf ihre
        # eigene Wetterauskunft, findet darin wieder das Wort Wetter
        # und dreht sich im Kreis.
        # Zwei gleichzeitig laufende Aufnahmen koennen denselben
        # Ton verarbeiten. Im Log stand derselbe Satz zweimal im
        # Abstand einer Sechstelsekunde, und die Antwort kam zweimal.
        # Wer wirklich zweimal dasselbe sagen will, wartet drei
        # Sekunden.
        import time as _zeit
        jetzt = _zeit.time()
        vorher, wann = getattr(self, "_letzter_satz", ("", 0.0))
        if text.strip() == vorher and jetzt - wann < 3.0:
            log("Derselbe Satz binnen drei Sekunden, verworfen: %s"
                % text[:50])
            return
        self._letzter_satz = (text.strip(), jetzt)

        # Der Textvergleich unten greift nur, wenn Whisper
        # das Echo halbwegs richtig verstanden hat. Aus
        # Freut mich wurde Was freut ich - fuer ein Ohr
        # dasselbe, fuer einen Textvergleich nicht. Deshalb
        # zuerst die Umstaende pruefen statt des Wortlauts.
        if self._klingt_nach_nachhall(text):
            log("Nachhall aus dem Lautsprecher, verworfen: %s"
                % text[:60])
            self._lauschen_starten()
            return

        gesagt = " ".join(getattr(self.stimme, "zuletzt_gesagt", []))
        if gesagt and self._echo_moeglich() and NEWS.ist_echo(text, gesagt):
            log("Eigene Stimme erkannt, verworfen: %s" % text[:60])
            self._lauschen_starten()
            return

        # PATCH-MARKE: gespraechsmodus-09-dezember
        if self._gespraech_satz(text):
            return

        # PATCH-MARKE: wortfetzen-nachfrage-30-september
        # Im Nachfrage-Fenster hoert sie ohne Weckwort zu. Ein
        # Wortfetzen aus dem Zimmer - halbe Saetze, ein einzelnes
        # Wort im Vorbeigehen - ist dort kein Auftrag an sie.
        # Abschiedsworte und klare Kurzbefehle bleiben ausgenommen,
        # sonst koennte niemand mehr Stopp oder Ja sagen.
        if Lisa._anruf_sprachbefehl(self, text):
            return
        kontaktfrage = getattr(self, "_kontakt_rueckfrage", None)
        if kontaktfrage:
            self._kontakt_rueckfrage = None
            self._fuehrer_starten(text, kontaktantwort=kontaktfrage)
            return
        koppelbefehl = meint_handy_koppeln(text)
        handy_statusfrage = meint_handy_verbindungsstatus(text)
        if (self._ohne_weckwort and not (koppelbefehl or handy_statusfrage)
                and self._ist_wortfetzen(text)):
            log("Wortfetzen im Nachfrage-Fenster verworfen: %s"
                % text[:60])
            self._lauschen_starten()
            return
        self.zustand("spricht")
        # PATCH-MARKE ton-warten
        # Eine Quittung ist richtig, wo nichts folgt ausser der
        # Tat - Fenster zumachen, Programm starten. Wo eine
        # Antwort kommt, gehoert ein Wartesatz hin. Gut zu
        # sagen und dann zu suchen ist die Sprechweise eines
        # Automaten.
        # PATCH-MARKE timer-und-toleranz
        # Wecker, Timer und Erinnerungen sind sofort erledigt.
        # Ein Moment ich schau nach waere dort irrefuehrend.
        # Wetter laeuft jetzt ueber den Gespraechsfuehrer
        # und dauert zwei bis fuenf Sekunden. Ohne
        # Wartesatz waere das stumme Zeit.
        # PATCH-MARKE: einzige-anrufantwort-17-oktober
        # Anrufwuensche und die Antworten auf ihre Rueckfragen
        # bekommen keine Quittung ("Okay, ich rufe ... an") und keinen
        # Wartesatz: Es antwortet allein assi_anruf.
        import assi_anruf as _ANRUF_Q
        import assi_kontakte
        _dlg = getattr(self, "_anrufdialog", None)
        import assi_alarme as _ALARM_Q
        if (_ANRUF_Q.ist_anrufwunsch(text)
                or koppelbefehl
                or handy_statusfrage
                or assi_kontakte.ist_anlegewunsch(text)
                or _ALARM_Q.ist_alarmbefehl(text)
                or self._alarm_dialog.offen
                or (_dlg is not None and _dlg.offen)
                or getattr(self, "_ja_nein", None) is not None):
            self.uhr.merke("Anruf: keine Quittung")
            self._bearbeiten(text)
            self.uhr.merke("Antwort abgeschickt")
            return
        sofort = (HAND.ist_handgriff(text)
                  # PATCH-MARKE pruefung-ohne-wirkung
                  # Nicht bearbeite: Das legt den Timer an,
                  # und die Bearbeitung darunter legte ihn
                  # gleich noch einmal an.
                  or ZEIT.ist_zeitbefehl(text)
                  or HAND.ist_floskel(text))
        # PATCH-MARKE begleitung
        # Alles, was an den Gespraechsfuehrer geht, bringt
        # seinen eigenen Begleitsatz mit. Ein Wartesatz
        # aus der Liste stuende davor und machte daraus
        # eine Doppelung - erst die Huelse, dann der
        # richtige Satz.
        geht_an_fuehrer = (not HAND.ist_handgriff(text)
                           and not ist_auftrag(text))
        if not sofort and not geht_an_fuehrer:
            self.stimme.sprich(
                SAETZE.zufall_ohne_wiederholung(SAETZE.WARTEN,
                                                "warten"))
        else:
            # PATCH-MARKE: verstanden-signal-30-september
            # Fuer alles andere, was wirklich ein Auftrag ist
            # (Handgriff, Zeitbefehl, oder ein Auftrag an den
            # Gespraechsfuehrer mit einem Fachbereich, der auf
            # Handeln statt Fragen hindeutet), kommt sofort ein
            # kurzes, vorbereitetes Wort - lange bevor Whisper
            # und der Gespraechsfuehrer selbst etwas sagen
            # koennten.
            satz = self._verstanden_satz(text, sofort, geht_an_fuehrer)
            if satz:
                self.stimme.sprich(satz)
        self.uhr.merke("Bestaetigung abgeschickt")
        self._bearbeiten(text)
        self.uhr.merke("Antwort abgeschickt")

    def _kontakt_anzeigen(self, name, nummer=None):
        text = f"Name: {name}"
        if nummer is not None:
            from assi_kontakte import nummerngruppen

            ziffern = "   ".join(" ".join(gruppe) for gruppe in nummerngruppen(nummer))
            text += f"\nNummer: {ziffern}"
        self.lbl_kontakt.setText(text)
        self.lbl_kontakt.setAccessibleName(text)
        self.lbl_kontakt.show()
        melde(self.lbl_kontakt, text)

    # PATCH-MARKE echo-zeitfenster
    # Wie lange nach dem Verklingen ein kurzer Satz als
    # Nachhall gilt. Anderthalb Sekunden: Der Puffer des
    # Lautsprechers laeuft in dieser Zeit leer.
    NACHHALL_FENSTER = 1.5

    # PATCH-MARKE: eigene-stimme-verwerfen-14-oktober
    # Fuer den groben Wortvergleich (ist_echo) gilt ein weiteres
    # Fenster als fuer den kurzen Nachhall-Test oben: Eine Aufnahme
    # kann waehrend einer langen, mehrteiligen Antwort gestartet
    # worden sein und bis zu fuenf Sekunden ueber deren Ende oder
    # Abbruch hinausreichen. Am 14.10.2026 nahm eine Aufnahme Katjas
    # eigenen Nachrichtentext als Auftrag entgegen, weil sie noch
    # sprach, als Whisper fertig wurde.
    ECHO_FENSTER_SEK = 5.0

    # Bis zu wie vielen Woertern ein Satz als Bruchstueck
    # gilt. Was freut ich hat drei, Ruf Erika an auch -
    # deshalb reicht die Laenge allein nicht, es kommt die
    # Pruefung auf Kommandowoerter dazu.
    NACHHALL_WOERTER = 4

    # Woerter, bei denen ein kurzer Satz nie verworfen wird.
    # Lieber einmal zu viel zugehoert als einen Befehl
    # verschluckt.
    NACHHALL_AUSNAHMEN = (
        "annehmen", "auflegen", "ablehnen", "anrufen", "ruf",
        "stopp", "stop", "halt", "schluss", "weiter", "mehr",
        "timer", "wecker", "wetter", "nachrichten", "uhrzeit",
        "abbrechen", "loeschen", "löschen", "nein", "ja",
    )

    # PATCH-MARKE: wortfetzen-nachfrage-30-september
    # Wie viele Woerter ein Satz im Nachfrage-Fenster mindestens
    # braucht, um als Auftrag zu gelten. Darunter faengt eher ein
    # Gespraechsfetzen aus dem Zimmer als ein Auftrag an sie.
    NACHFRAGE_MINDESTWOERTER = 3

    # Kurzbefehle, die auch unter der Mindestwortzahl gelten -
    # sonst koennte niemand im Nachfrage-Fenster mehr Ja, Nein
    # oder Weiter sagen.
    NACHFRAGE_KURZBEFEHLE = ("ja", "nein", "stopp", "stop",
                             "weiter", "nochmal", "noch mal")

    def _ist_wortfetzen(self, text):
        """Wahr, wenn ein im Nachfrage-Fenster gehoerter Satz zu
        kurz ist, um ein Auftrag zu sein.

        Abschiedsworte (HAND.ist_abschied) und die kurzen
        Kommandos in NACHFRAGE_KURZBEFEHLE bleiben ausgenommen -
        die duerfen auch als einzelnes Wort gelten."""
        klein = (text or "").strip().lower()
        if not klein:
            return True
        if len(klein.split()) >= self.NACHFRAGE_MINDESTWOERTER:
            return False
        if HAND.ist_abschied(text):
            return False
        if klein in self.NACHFRAGE_KURZBEFEHLE:
            return False
        return True

    def _echo_moeglich(self):
        """Kann das ueberhaupt noch der Lautsprecher sein?

        Der Wortvergleich in ist_echo ist grob: Er schlaegt an,
        sobald mehr als die Haelfte der gehoerten Woerter auch
        in der letzten Antwort vorkamen. Nach einer langen
        Nachrichtenantwort trifft das fast jeden deutschen Satz.

        Deshalb darf er nur greifen, waehrend Katja wirklich noch
        spricht oder bis zu ECHO_FENSTER_SEK danach - egal, was das
        Dashboard gerade anzeigt (siehe _ausgabe_stoppen: die Anzeige
        kann waehrend einer Werkzeug-Taetigkeit falsch stehen,
        waehrend die Ausgabe selbst noch laeuft oder gerade erst
        verklungen ist).

        Nach einem frisch erkannten Weckwort liegt das
        Verklingen weit zurueck - dieser Fall faellt damit von
        selbst heraus."""
        if self.stimme.beschaeftigt():
            return True
        import time as _t

        verklungen = getattr(self, "_verklungen_um", 0.0)
        if not verklungen:
            return False
        return (_t.time() - verklungen) <= self.ECHO_FENSTER_SEK

    def _klingt_nach_nachhall(self, text):
        """Ist das die eigene Stimme aus dem Lautsprecher?

        Geprueft werden die Umstaende, nicht der Wortlaut:
        unmittelbar nach dem eigenen Sprechen, kurz, und
        ohne erkennbaren Befehl."""
        import time as _t

        verklungen = getattr(self, "_verklungen_um", 0.0)
        if not verklungen:
            return False
        if _t.time() - verklungen > self.NACHHALL_FENSTER:
            return False

        worte = (text or "").strip().split()
        if not worte or len(worte) > self.NACHHALL_WOERTER:
            return False

        klein = (text or "").lower()
        if any(w in klein for w in self.NACHHALL_AUSNAHMEN):
            return False

        return True

    def _anruf_sprachbefehl(self, text):
        telefon = getattr(self, "telefon", None)
        if telefon is None:
            return False
        from assi_einstellungen import ohne_weckwort

        befehl = ohne_weckwort(text, anrede=True).lower().strip(" .,!?")
        klingelt = getattr(telefon, "es_klingelt", False)
        if befehl in ("annehmen", "bitte annehmen", "geh ran") and klingelt:
            self._telefon_annehmen()
            return True
        if befehl in ("leg auf", "lege auf", "auflegen", "bitte auflegen"):
            if getattr(self, "_notruf_laeuft", False):
                return self._notruf_abbrechen()
            if klingelt:
                self._telefon_ablehnen()
                return True
            if Lisa._im_anruf(self) or _kette_laeuft(self):
                self._telefon_auflegen()
                return True
        if befehl in ("stopp", "stop", "abbrechen") and _kette_laeuft(self):
            return self._notruf_abbrechen()
        return False

    def _bearbeiten(self, text):
        """Hier entscheidet sich, wer antwortet. Sortiert nach Tempo.

        Hand      sofort, ohne Netz und ohne Modell
        Wetter    ein bis zwei Sekunden
        DeepSeek  rund eine Sekunde, fuer Fragen und Gespraech
        Hermes    rund achtzehn Sekunden, nur fuer echte Dateiarbeit
        """
        if _pause_aktiv(self):
            return
        # PATCH-MARKE floskeln
        # Hoeflichkeit zuerst und ohne Umweg. Danke ging
        # frueher an das Sprachmodell, das erst nachschlug und
        # dann erklaerte, was danke bedeutet.
        # EINBAU-KENNUNG sprachbefehle-telefon
        # Telefon zuerst. Klingelt es oder laeuft ein
        # Gespraech, ist jedes andere Anliegen nachrangig.
        if Lisa._anruf_sprachbefehl(self, text):
            return
        klein_tel = (text or '').lower()
        # PATCH-MARKE: google-erkennung-17-oktober
        if getattr(self, "_ja_nein", None) is not None:
            self._ja_nein_auswerten(text)
            return
        # PATCH-MARKE: anruf-dialog-17-oktober
        # Eine offene Rueckfrage (Wer ist das? / Name anrufen?)
        # bekommt die naechste Aeusserung, bevor irgendetwas anderes
        # sie deuten kann.
        _dialog = getattr(self, "_anrufdialog", None)
        if _dialog is not None and _dialog.offen:
            try:
                self._anruf_antwort(_dialog.antwort(text))
            except Exception as fehler:
                log("Anrufdialog: %s" % fehler, "error")
                _dialog.abbrechen(sprechen=False)
                self.zustand("spricht")
                self.stimme.sprich("Das hat nicht geklappt. "
                                   "Ich rufe nicht an.")
            if _dialog.offen:
                self._hatte_gespraech = True
            return
        # PATCH-MARKE: alarme-17-oktober
        # Timer, Wecker, Erinnerungen und Alarme: deterministisch, ohne
        # Sprachmodell, mit einer gesprochenen Antwort in jedem Fall.
        if self._alarm_bearbeiten(text):
            return
        # Anrufwunsch: ohne Sprachmodell, exakte Namenssuche.
        import assi_anruf as _ANRUFMOD
        if _ANRUFMOD.ist_anrufwunsch(text):
            self._anruf_dialog_starten(text)
            return
        telefon = getattr(self, 'telefon', None)
        if telefon is not None:
            if any(w in klein_tel for w in
                   ('annehmen', 'rangehen', 'abnehmen',
                    'geh ran', 'dran gehen')):
                if telefon.es_klingelt:
                    self._telefon_annehmen()
                    return
            if any(w in klein_tel for w in
                   ('auflegen', 'aufhaengen', 'aufhängen',
                    'leg auf', 'gespraech beenden',
                    'gespräch beenden')):
                if telefon.im_gespraech:
                    self._telefon_auflegen()
                    self.stimme.sprich('Aufgelegt.')
                    return
                if telefon.es_klingelt:
                    self._telefon_ablehnen()
                    return

        # PATCH-MARKE: notruf-frist-12-august
        # Stopp waehrend der Notruffrist. Steht vor der
        # Erkennung selbst, sonst loeste ein zweiter Satz
        # mit einem Notrufwort einen neuen Notruf aus.
        if getattr(self, "_notruf_laeuft", False) \
                or _kette_laeuft(self):
            if any(wort in klein_tel for wort in
                   ("stopp", "stop", "abbrechen", "halt",
                    "nein", "doch nicht", "versehen")):
                self._notruf_abbrechen()
                return

        # EINBAU-KENNUNG notruf
        # PATCH-MARKE: notruf-12-august
        # Ganz vorn: Ein Notruf hat Vorrang vor jedem anderen
        # Anliegen, und er darf nicht davon abhaengen, ob ein
        # Sprachmodell heute das richtige Werkzeug waehlt.
        _notruf = self._notruf_erkannt(klein_tel)
        if _notruf:
            # PATCH-MARKE: notruf-ansage-12-august
            # Der urspruengliche Satz geht mit - aus ihm
            # entsteht die Meldung an die Leitstelle.
            self._notruf_waehlen(*_notruf, satz=text)
            return

        if VERSION.ist_versionsfrage(text):
            self._version_ansagen()
            return

        # PATCH-MARKE: einkauf-09-dezember
        # Einkaufszettel und "Welche Quelle?": feste Wege vor dem
        # Sprachmodell.
        if Lisa._einkauf_quelle_befehl(self, text):
            return

        # PATCH-MARKE: radio-08-dezember
        # Radio: fester Pfad vor dem Sprachmodell. Nach dem Notruf und
        # seinem Stopp, damit nichts davon ein Radio-Wort verschluckt.
        if getattr(self, "_radio", None) is not None \
                and self._radio_befehl(text):
            return

        # EINBAU-KENNUNG rueckruf-ortsfest
        # PATCH-MARKE: rueckruf-zuruf-12-august
        # Vor den Floskeln, weil ein Rueckruf keine Hoeflichkeit
        # ist, und vor dem Modell, weil das Modell hier geraten
        # hat statt nachzusehen.
        if ("zur\u00fcckruf" in klein_tel
                or "zurueckruf" in klein_tel
                or "zur\u00fcck ruf" in klein_tel
                or "ruf zur\u00fcck" in klein_tel
                or "rufe zur\u00fcck" in klein_tel
                or "ruf ihn zur\u00fcck" in klein_tel):
            self._rueckruf_auf_zuruf(klein_tel)
            return

        # PATCH-MARKE: anzeige-einstellen-30-september
        # Vor der allgemeinen Einstellungen-Weiche, damit "Anzeige
        # einstellen" direkt im richtigen Bereich landet statt bei
        # der Kacheluebersicht.
        if "anzeige" in klein_tel and "einstellen" in klein_tel:
            self._anzeige_einstellen()
            return

        # PATCH-MARKE: handy-koppeln-11-dezember
        if meint_handy_koppeln(text):
            self._handy_koppeln()
            return

        if meint_handy_verbindungsstatus(text):
            from assi_kopplung import verbindungstext

            self.stimme.sprich(verbindungstext() or "Nicht verbunden.")
            return

        # PATCH-MARKE: openrouter-verbinden-08-dezember
        if ("openrouter" in klein_tel.replace(" ", "")
                and ("verbind" in klein_tel or "anmeld" in klein_tel)):
            self._openrouter_verbinden()
            return

        # PATCH-MARKE: weckwort-test-17-oktober
        if ("mikrofontest" in klein_tel
                or "mikrofon test" in klein_tel
                or "mikrofon-test" in klein_tel):
            self._weckwort_testen()
            return

        # PATCH-MARKE: stimmen-anlernen-17-oktober
        if "anlernen" in klein_tel and ("stimme" in klein_tel
                                        or "weckwort" in klein_tel):
            self._anlernen_zeigen()
            return

        # PATCH-MARKE: weckwort-regler-17-oktober
        if "weckwort" in klein_tel and "einstellen" in klein_tel:
            self._weckwort_einstellen()
            return

        # PATCH-MARKE: mikrofonbereich-17-oktober
        if "mikrofon" in klein_tel and "finden" in klein_tel:
            self._mikrofon_finden(vom_befehl=True)
            return
        if "mikrofon" in klein_tel and "einstellen" in klein_tel:
            self._mikrofon_einstellen()
            return

        # PATCH-MARKE: audio-bereich-14-oktober
        if "audio" in klein_tel and "einstellen" in klein_tel:
            self._audio_einstellen()
            return

        # PATCH-MARKE: einstellungen-eigene-30-september
        # "Einstellungen" meint die eigenen Einstellungen der Assistenz.
        # Wer ausdruecklich "Windows-Einstellungen" oder
        # "Systemsteuerung" sagt, bekommt weiterhin den Handgriff
        # zur echten Windows-Systemsteuerung. Die eigentliche
        # Abgrenzung steht in meint_eigene_einstellungen().
        if meint_eigene_einstellungen(klein_tel):
            self._tray_einstellungen()
            return

        # PATCH-MARKE: timeranzeige-08-dezember
        if "timer" in klein_tel and "zeig" in klein_tel:
            self._timer_zeigen_sprachbefehl()
            return

        # PATCH-MARKE: wetterschaubild-schliessen-30-september
        # Nur wirksam, solange das Schaubild wirklich offen ist -
        # sonst wuerde das haeufige Wort weg jeden Satz stoeren,
        # in dem es zufaellig vorkommt.
        if self._wetterschaubild.ist_offen() and any(
                w in klein_tel for w in
                ("schliessen", "schließen", "weg")):
            self._wetterschaubild.schliessen()
            self.stimme.sprich("Zu.")
            return

        # PATCH-MARKE: rueckmeldung-sprachbefehl-30-september
        # Jede Funktion, die sich bemerkbar macht, ist auch per
        # Sprache abschaltbar - siehe CLAUDE.md.
        if "rahmen" in klein_tel and (
                "an" in klein_tel or "aus" in klein_tel):
            self._rahmen_sprachbefehl(klein_tel)
            return
        if "welle" in klein_tel and (
                "an" in klein_tel or "aus" in klein_tel):
            self._welle_sprachbefehl(klein_tel)
            return
        if ("grosse anzeige" in klein_tel
                or "große anzeige" in klein_tel) and (
                "an" in klein_tel or "aus" in klein_tel):
            self._grossanzeige_sprachbefehl(klein_tel)
            return
        if "schaubild" in klein_tel and (
                "an" in klein_tel or "aus" in klein_tel):
            self._schaubilder_sprachbefehl(klein_tel)
            return
        if "nachfrage" in klein_tel and (
                "an" in klein_tel or "aus" in klein_tel):
            self._nachfragen_sprachbefehl(klein_tel)
            return
        if "quittungston" in klein_tel and (
                "an" in klein_tel or "aus" in klein_tel):
            self._quittungston_sprachbefehl(klein_tel)
            return
        if "verstanden" in klein_tel and "signal" in klein_tel and (
                "an" in klein_tel or "aus" in klein_tel):
            self._verstanden_signal_sprachbefehl(klein_tel)
            return

        floskel = HAND.floskel_antwort(text)
        if floskel:
            self._letzte_war_wetter = False
            if HAND.ist_abschied(text):
                # PATCH-MARKE: abschied-30-september
                # Danke, Tschuess, Gute Nacht, Stopp, Halt,
                # Abbrechen, Ruhe und Das war's beenden das
                # Zuhoeren sofort - kein Nachlauf, der Rahmen
                # erlischt mit der Rueckkehr in den Ruhezustand.
                try:
                    self._nachlauf.stop()
                except Exception:
                    pass
                self._im_nachlauf = False
                self._hatte_gespraech = False
                if _gespraech_an(self):
                    self._gespraech.beenden("Abschied")
                if self._wetterschaubild.ist_offen():
                    self._wetterschaubild.schliessen()
            self.stimme.sprich(floskel)
            return
        # PATCH-MARKE fritzbox-anbinden
        # Anrufe: Die Fritzbox baut die Verbindung auf, das
        # eigene Telefon klingelt. Der Name wird vorher laut
        # genannt - wer nicht sehen kann wen er anruft, soll
        # es hoeren.
        # PATCH-MARKE anrufzweig-raus
        # Frueher stand hier ein Muster fuer ruf X an. Es
        # schnitt das Ziel selbst heraus und nahm dabei
        # mein handy an. samt Woertchen und Punkt mit -
        # gefunden wurde nichts. Derselbe Wunsch als
        # Mein Handy anrufen traf das Muster nicht, ging an
        # den Gespraechsfuehrer und war in einer Sekunde
        # gewaehlt. Ein Muster, das fast passt, ist
        # schlimmer als keines.
        # Anrufen ist jetzt ein Werkzeug.
        # Wer hat angerufen - ortsfest, ohne Modell.
        klein = (text or "").lower()
        if ("angerufen" in klein
                or ("anruf" in klein and
                    any(w in klein for w in
                        ("wer", "welche", "gab", "waren",
                         "verpasst", "liste")))):
            import assi_anrufe as ANRUFE
            self._letzte_war_wetter = False
            self.stimme.sprich(ANRUFE.bericht())
            return
        # PATCH-MARKE vorrat-immer-frisch
        # Wie aktuell bist du / dein Stand - ortsfest, ohne Modell.
        # "stand" allein als Wortgrenze, sonst griffe es schon bei
        # verstanden (enthaelt dieselben Buchstaben als Teilstring).
        if ("wie aktuell bist" in klein
                or "wie aktuell sind deine" in klein
                or "dein stand" in klein
                or "was ist dein stand" in klein
                or "wie ist dein stand" in klein
                or klein.strip().rstrip("?.!") == "stand"):
            import time as _schnellzeit
            _vor = _schnellzeit.time()
            self._letzte_war_wetter = False
            self.stimme.sprich(VORRAT.stand_satz())
            log("Schnellweg: Stand, Antwort in %.2f s"
                % (_schnellzeit.time() - _vor))
            return
        # Wecker und Erinnerungen zuerst: Das geht ortsfest und
        # ohne Modell, die Antwort steht sofort. Uhrzeit und
        # Datum bleiben bei HAND, deshalb wird hier nur
        # geantwortet wenn wirklich ein Wecker oder eine
        # Erinnerung gemeint ist.
        merker = ZEIT.bearbeite(text)
        if merker and not HAND.ist_handgriff(text):
            self._letzte_war_wetter = False
            self._aufraeumen()
            self.stimme.sprich(merker)
            return
        # PATCH-MARKE: schnellweg-vorrat-14-oktober
        # Wetter- und Nachrichtenfragen sind reine Fragen - weder
        # Handgriff noch Auftrag - und liefen deshalb bisher immer
        # in den Gespraechsfuehrer-Zweig gleich darunter, auch wenn
        # die Antwort im Vorrat (Block 64) laengst fertig lag. Am
        # 14.10.2026 dauerte "Wie ist das Wetter draussen" dadurch
        # ueber zwanzig Sekunden samt Vorab-Satz, statt wie hier
        # sofort und ohne Ansage zu kommen. Liegt der Vorrat noch
        # nicht bereit (ganz am Anfang), wird nicht gewartet -
        # dann faellt der Satz unveraendert durch zum Fuehrer.
        if NEWS.ist_nachrichtenfrage(text):
            import time as _schnellzeit
            _vor = _schnellzeit.time()
            kurz = NEWS.kurzfassung_aus_vorrat()
            if kurz is not None:
                self._letzte_war_wetter = False
                self._aufraeumen()
                self.stimme.sprich(kurz)
                log("Schnellweg: Nachrichten, Antwort in %.2f s"
                    % (_schnellzeit.time() - _vor))
                return
        elif (WETTER.ist_wetterfrage(text, self._letzte_war_wetter)
                and WETTER.liegt_bereit(text)):
            import time as _schnellzeit
            _vor = _schnellzeit.time()
            antwort = WETTER.antwort(text)
            self._letzte_war_wetter = True
            self._aufraeumen()
            self.stimme.sprich(antwort)
            log("Schnellweg: Wetter, Antwort in %.2f s"
                % (_schnellzeit.time() - _vor))
            return
        # Alles Gefragte geht an den Gespraechsfuehrer. Er
        # entscheidet selbst, welche Werkzeuge er braucht,
        # statt dass eine Musterkette es fuer ihn tut.
        if not HAND.ist_handgriff(text) and not ist_auftrag(text):
            self._letzte_war_wetter = False
            self._aufraeumen()
            self._fuehrer_starten(text)
            return

        if NEWS.ist_briefing(text):
            self._letzte_war_wetter = False
            self._aufraeumen()
            self._briefing_bloecke = []
            self.stimme.sprich("Ich hole dir den Überblick.")
            self._denker = NEWS.Briefing(self)
            self._denker.block.connect(self._briefing_block)
            self._denker.fertig.connect(self._briefing_fertig)
            self._denker.stoerung.connect(self._denkfehler)
            self._denker.start()
            return
        if NEWS.ist_nachrichtenfrage(text):
            self._letzte_war_wetter = False
            # PATCH-MARKE vorrat-immer-frisch
            # Die Kurzfassung liegt im Vorrat schon fertig da -
            # sofort antworten, kein Wartesatz, keine Suche. Nur
            # wenn dort noch gar nichts liegt (ganz am Anfang),
            # zaehlt der alte Weg mit Suche und Zusammenfassung
            # ueber das Sprachmodell.
            kurz = NEWS.kurzfassung_aus_vorrat()
            if kurz is not None:
                self._aufraeumen()
                self.stimme.sprich(kurz)
                return
            self.stimme.sprich(SAETZE.zufall(SAETZE.SUCHE_LAEUFT))
            self._denker = NEWS.Sammeln(text, self)
            self._denker.fertig.connect(self._nachrichten_da)
            self._denker.stoerung.connect(self._denkfehler)
            self._denker.start()
            return
        # Das Wettermodul kann fremde Orte selbst. Die falsche Antwort
        # auf New York kam nicht daher, dass es nur Koeln kennt,
        # sondern aus der Ortssuche, die den erstbesten Treffer nahm.
        # Das ist behoben, deshalb bleibt das Wetter hier - nur so gibt
        # es Daten fuer die Kurve.
        if WETTER.ist_wetterfrage(text, self._letzte_war_wetter):
            # Statt der allgemeinen Bestaetigung eine, die sagt woran
            # sie arbeitet. Sonst weiss der Benutzer nicht, ob sie die Frage
            # richtig eingeordnet hat.
            self._letzte_war_wetter = True
            # Nur ankuendigen, wenn es wirklich dauert. Liegen die
            # Daten auf Vorrat, ist die Antwort schneller da als der
            # Ankuendigungssatz - dann klingt er wie eine Ausrede.
            if not WETTER.liegt_bereit(text):
                self.stimme.sprich(SAETZE.zufall(SAETZE.WETTER_KOMMT))
            # Der heutige Tag steht dauerhaft auf der Kachel
            # oben links. Geht die Frage ueber mehrere Tage,
            # faellt er aus der gesprochenen Antwort heraus -
            # er wurde heute schon einmal erzaehlt und aendert
            # sich nicht mehr. Wer ausdruecklich nach heute
            # fragt, bekommt ihn weiter.
            self._denker = Wetterauskunft(text, self)
            self._denker.bild.connect(self._wetter_merken)
        elif HAND.ist_handgriff(text):
            self._letzte_war_wetter = False
            self._aufraeumen()
            self._denker = HAND.Handgriff(text, self)
        elif ist_auftrag(text):
            self._letzte_war_wetter = False
            self.stimme.sprich(SAETZE.zufall(SAETZE.AUFTRAG_LAEUFT))
            self._denker = Auftrag(text, self)
        else:
            self._letzte_war_wetter = False
            self._aufraeumen()
            # PATCH-MARKE absicht
            # Kein Muster hat gegriffen. Bevor daraus ein
            # Gespraech wird, einmal nachfragen was gemeint
            # war: Faellt bei der Spracherkennung ein Wort
            # aus, sieht ein Befehl wie eine Wissensfrage aus.
            if not getattr(self, "_schon_eingeordnet", False):
                self._einordnen_lassen(text)
                return
            self._schon_eingeordnet = False
            self._denker = Gespraech(text, list(self._verlauf), self)
        self._denker.antwort.connect(lambda a, f=text: self._geantwortet(f, a))
        self._denker.stoerung.connect(self._denkfehler)
        self._denker.start()
        self._zwischenruf_planen()

    def _fuehrer_starten(self, text, kontaktantwort=None):
        """Uebergibt an das Sprachmodell mit seinen Werkzeugen.

        Der Verlauf wird mitgegeben und danach uebernommen,
        damit ein Nachfassen wie erzaehl mir mehr zu der
        dritten weiss, wovon die Rede war."""
        # EINBAU-KENNUNG fachbereich
        # Welcher Fachbereich gemeint ist, wird rein ueber Muster
        # entschieden - kein Modell, kein Netz, damit dieser
        # Schritt den Auftrag nicht spuerbar verzoegert. self.uhr
        # schreibt die tatsaechliche Dauer ins Log.
        import assi_absicht as ABSICHT
        self.uhr.merke("Fachbereich wird erkannt")
        fachbereich = ABSICHT.fachbereich_erkennen(text)
        if kontaktantwort:
            fachbereich = "telefon"
        self.uhr.merke("Fachbereich erkannt: %s" % fachbereich)

        import assi_kontakte
        if (fachbereich == "telefon" and not kontaktantwort
                and assi_kontakte.ist_anlegewunsch(text)):
            self._kontakt_entwurf = ""
            self._kontakt_name_nachfragen = 0
            self._geantwortet(text, assi_kontakte.NAMENSFRAGE,
                              kontakt_rueckfrage="name", kontakt_lokal=True)
            return

        # Jede neue Frage vergisst die Quellen der letzten Suche;
        # eine Suche in dieser Runde setzt sie neu.
        try:
            import assi_werkzeug_suche as _SUCHE
            _SUCHE.quellen_leeren()
        except Exception:
            pass
        # EINBAU-KENNUNG telefonwerkzeug
        # Die Telefonwerkzeuge brauchen das Fenster, das es
        # erst zur Laufzeit gibt. Deshalb hier und nicht
        # beim Laden des Moduls.
        try:
            import assi_werkzeuge_telefon as TELWERK
            TELWERK.anmelden(self)
        except Exception as fehler:
            log('Telefonwerkzeuge fehlen: %s' % fehler)

        # EINBAU-KENNUNG suchwerkzeug
        # Das Modul meldet sein Werkzeug beim Laden an. Ohne
        # diesen Import gaebe es die Suche nicht - genau wie
        # assi_zeit am 8. August fertig gebaut im Regal lag und
        # von niemandem importiert wurde.
        try:
            import assi_werkzeug_suche  # noqa: F401
        except Exception as fehler:
            log('Suchwerkzeug fehlt: %s' % fehler)

        # EINBAU-KENNUNG dateiwerkzeug
        # Notizen und PDF ablegen. Ohne diesen Import gaebe es
        # die Werkzeuge nicht, und der Assistent muesste weiter
        # sagen, er koenne keine Dateien schreiben.
        try:
            import assi_werkzeug_datei  # noqa: F401
        except Exception as fehler:
            log('Dateiwerkzeug fehlt: %s' % fehler)
        # EINBAU-KENNUNG browserwerkzeug
        # Webseite oeffnen, suchen und oeffnen, herunterladen,
        # schliessen. Ohne diesen Import gaebe es keines davon,
        # egal was in den Freigaben steht.
        try:
            import assi_werkzeug_browser  # noqa: F401
        except Exception as fehler:
            log('Browserwerkzeug fehlt: %s' % fehler)
        # EINBAU-KENNUNG notizwerkzeug
        # Notizen und Ideen fuer andere Projekte, die CWB fuehrt.
        try:
            import assi_werkzeug_notizen  # noqa: F401
        except Exception as fehler:
            log('Notizwerkzeug fehlt: %s' % fehler)
        # PATCH-MARKE: gedaechtnis-12-august
        # Merken, nachschlagen, vergessen. Ohne diesen
        # Import bliebe das Gedaechtnis leer, egal was im
        # Gespraech gesagt wird.
        # PATCH-MARKE: kalender-laden-13-august
        # Nachsehen, eintragen, absagen. Ohne diesen Import
        # gibt es die Werkzeuge nicht, und der Assistent
        # sagt weiter, er habe keinen Kalender.
        try:
            import assi_werkzeug_kalender  # noqa: F401
        except Exception as fehler:
            log('Kalenderwerkzeug fehlt: %s' % fehler)
        try:
            import assi_werkzeug_gedaechtnis  # noqa: F401
        except Exception as fehler:
            log('Gedaechtniswerkzeug fehlt: %s' % fehler)
        # PATCH-MARKE postwerkzeuge
        try:
            import assi_werkzeug_post  # noqa: F401
        except Exception as fehler:
            log('Postfachwerkzeug fehlt: %s' % fehler)
        # EINBAU-KENNUNG kontaktwerkzeug
        # PATCH-MARKE nicht-gemeint-15-august
        # Kam der Satz ohne Weckwort herein, entscheidet das
        # Modell selbst, ob es gemeint war. Eine Wortliste waere
        # der Rueckfall in die Bedienung, die abgeschafft wurde:
        # Sie zwingt den Nutzer, kurz und passend zu sprechen.
        zusatz = ""
        if kontaktantwort:
            zusatz = (
                "Der aktuelle Nutzersatz beantwortet deine offene Frage "
                "beim Kontaktanlegen (Schritt: %s). Bei fehlenden Angaben "
                "frage mit kontakt_rueckfrage nach." % kontaktantwort)
        elif getattr(self, "_ohne_weckwort", False):
            zusatz = (
                "\n\nWICHTIG - dieser Satz wurde ohne Weckwort "
                "aufgefangen. Das Mikrofon steht nach deiner "
                "letzten Antwort noch offen. In dieser Zeit "
                "spricht er oft mit anderen Menschen oder "
                "diktiert an einem anderen Programm.\n\n"
                "Entscheide zuerst, ob der Satz an dich "
                "gerichtet war. War er es nicht, antworte "
                "ausschliesslich mit dem Wort NICHT_GEMEINT - "
                "ohne Erklaerung, ohne Begruessung, ohne "
                "Werkzeug. Im Zweifel gilt: nicht gemeint. "
                "Lieber einmal zu oft geschwiegen als einmal "
                "dazwischengeredet.\n\n"
                "War er an dich gerichtet - eine Frage, ein "
                "Auftrag, oder eine Antwort auf deine eigene "
                "Rueckfrage -, antworte ganz normal.")
        self._denker = Fuehrer(text, list(self._verlauf),
                               zusatz=zusatz, fachbereich=fachbereich,
                               quelle=getattr(self, "_quelle", "pc"),
                               parent=self)
        # PATCH-MARKE begleitung
        self._denker.begleitung.connect(self._begleitet)
        self._denker.taetigkeit.connect(self._taetigkeit)
        self._denker.anzeige.connect(self._anzeige_wunsch)
        self._denker.antwort.connect(self._fuehrer_geantwortet)
        self._denker.stoerung.connect(self._denkfehler)
        self._denker.finished.connect(self._verlauf_uebernehmen)
        self._denker.start()
        self._zwischenruf_planen()

    # PATCH-MARKE: verstanden-signal-30-september
    # Wortanfaenge, an denen ein Satz nach einer Frage klingt statt
    # nach einem Auftrag. Grob, mit Absicht: Im Zweifel lieber
    # schweigen als vor einer Antwort erst Mach ich zu sagen.
    _FRAGEWOERTER = ("wer ", "was ", "wann ", "wie ", "wo ", "welche",
                     "wieviel", "wie viel", "warum ", "wieso ",
                     "weshalb ", "hat ", "ist ", "sind ", "kannst du",
                     "kann ich", "gibt es")

    def _klingt_wie_frage(self, text):
        klein = (text or "").strip().lower()
        if not klein:
            return False
        if klein.endswith("?"):
            return True
        return any(klein.startswith(wort) for wort in self._FRAGEWOERTER)

    def _verstanden_satz(self, text, sofort, geht_an_fuehrer):
        """Das kurze Wort, das einen erkannten Auftrag sofort
        quittiert - oder None, wenn keins passt. Notruf hat seine
        eigene sofortige Ansage und wird hier ausgelassen, sonst
        kaemen zwei Saetze kurz hintereinander."""
        try:
            import assi_einstellungen as _EINST
            if not _EINST.verstanden_signal_an():
                return None
        except Exception:
            pass

        klein = (text or "").lower()
        if self._notruf_erkannt(klein):
            return None
        # Kein "Okay, ich rufe ... an" vor der Rueckfrage - und nie,
        # wenn gar nicht gewaehlt wird (assi_anruf antwortet allein).
        import assi_anruf as _ANRUF_S
        if _ANRUF_S.ist_anrufwunsch(text):
            return None
        if HAND.ist_floskel(text):
            # Floskeln antworten mit ihrer eigenen Erwiderung -
            # ein zusaetzliches Mach ich waere eine zweite Antwort
            # auf dieselbe Hoeflichkeit.
            return None

        if HAND.ist_handgriff(text) or ZEIT.ist_zeitbefehl(text):
            return SAETZE.zufall_ohne_wiederholung(
                SAETZE.VERSTANDEN, "verstanden")

        if geht_an_fuehrer:
            try:
                import assi_absicht as ABSICHT
                fachbereich = ABSICHT.fachbereich_erkennen(text)
            except Exception:
                fachbereich = "allgemein"
            if fachbereich not in ("telefon", "mail", "termine",
                                   "dateien"):
                return None
            if self._klingt_wie_frage(text):
                return None
            if fachbereich == "telefon":
                # PATCH-MARKE: verstanden-signal-anruf-ziel-30-september
                # Satzzeichen zuerst weg - sonst greift das optionale
                # "an" am Ende des Musters nicht (es haengt am
                # Zeilenende, nicht an einem Wort), und aus "Melanie"
                # wuerde "Melanie an" samt doppeltem "an" im Satz.
                sauber = text.strip().rstrip(".,!?")
                try:
                    treffer = HAND._MUSTER_ANRUF.match(sauber)
                except Exception:
                    treffer = None
                if treffer:
                    ziel = treffer.group("ziel").strip().rstrip(".,!?")
                    if ziel and 1 <= len(ziel.split()) <= 3:
                        return "Okay, ich rufe %s an." % ziel
            return SAETZE.zufall_ohne_wiederholung(
                SAETZE.VERSTANDEN, "verstanden")

        return None

    def _begleitet(self, satz):
        """Das Modell sagt etwas, waehrend es arbeitet.

        Kein Wartesatz aus einer Liste, sondern ein Satz
        zur Frage - das Modell hat ihn neben den
        Werkzeugruf gestellt. Waehrend er gesprochen wird,
        laeuft die Suche schon.

        Der Zustand bleibt auf spricht: Es folgt ja noch
        die eigentliche Antwort."""
        if _pause_aktiv(self) or not satz:
            return
        import assi_anruf as _ANRUF_B
        if (getattr(self, "_anruf_fuehrer_stumm", False)
                or _ANRUF_B.behauptet_anruf(satz)):
            log("Begleitsatz zum Anruf unterdrueckt.")
            return
        log('Begleitung: %s' % satz[:70])
        self.lbl_antwort.setText(satz)
        melde(self.lbl_antwort, satz)
        self.stimme.sprich(satz)

    # PATCH-MARKE: netz-zustand-30-september
    # Diese Werkzeuge holen etwas aus dem Netz. Der Rahmen zeigt
    # dafuer die eigene CWB-Farbe netz statt der allgemeinen Farbe
    # fuer denkt - ein Netzabruf dauert laenger, und der Benutzer soll
    # den Unterschied sehen.
    NETZ_TAETIGKEITEN = ("suchen", "wetter", "nachrichten", "artikel",
                        "webseite_oeffnen", "datei_herunterladen")

    def _taetigkeit(self, werkzeug):
        """Zeigt in der Mitte, woran gerade gearbeitet wird.

        Der Zustand denkt heisst Arbeitet, dazu
        kommt das Werkzeug als Zusatz. Gesprochen
        wird hier nichts - das macht der
        Begleitsatz."""
        wort = TAETIGKEITEN.get(werkzeug, "")
        name = "netz" if werkzeug in self.NETZ_TAETIGKEITEN else "denkt"
        try:
            self.zustand(name, wort)
        except Exception as fehler:
            log("Taetigkeit nicht angezeigt: %s"
                % fehler)

    def _verlauf_uebernehmen(self):
        """Den Verlauf des Fuehrers uebernehmen.

        PATCH-MARKE verlauf-uebernahme
        Frueher stand hier self._denker. Genau die Stelle
        setzt _geantwortet aber vorher auf None, und die
        Uebernahme lief ins Leere - nach jeder Antwort war
        das Gedaechtnis wieder leer. Wer auf ein Angebot
        ja sagte, sagte ja ins Nichts.

        sender() ist der Absender des Signals und bleibt
        richtig, auch wenn daneben schon aufgeraeumt
        wurde."""
        faden = self.sender()
        # PATCH-MARKE nicht-gemeint-15-august
        # Ein Satz, der nicht an sie ging, gehoert nicht in den
        # Verlauf. Sonst steht beim naechsten Gespraech fremde
        # Rede darin, und sie bezieht sich darauf.
        if getattr(self, "_verlauf_verwerfen", False):
            self._verlauf_verwerfen = False
            log("Verlauf verworfen: Satz war nicht gemeint.")
            return
        if isinstance(faden, Fuehrer):
            self._verlauf = list(faden.verlauf)
            self._verlauf_vom_fuehrer = True
            log('Verlauf uebernommen: %d Zuege'
                % len(self._verlauf))

    # PATCH-MARKE: google-erkennung-17-oktober
    def _google_rueckfall_sagen(self):
        self.zustand("spricht")
        self.stimme.sprich("Der Dienst ist gerade nicht erreichbar, ich "
                           "nutze die Erkennung auf dem Rechner.")

    def _ja_nein_erwarten(self, rueckruf):
        """Eine Einstellung wartet auf ein gesprochenes Ja. Die
        naechste Aeusserung entscheidet; Schweigen gilt als Nein."""
        self._ja_nein = rueckruf
        self._ja_nein_nachgehakt = False
        self._hatte_gespraech = True

    def _ja_nein_auswerten(self, text):
        """Die Antwort auf eine Rueckfrage: ja, nein oder unklar (leer
        eingeschlossen). Unklar fragt genau einmal nach ("Bitte sag ja
        oder nein."), dann gilt es als Nein - nie als Ja. Ins Log kommt
        nur das Ergebnis, nie der erkannte Text."""
        if Lisa._koppel_frage_offen(self):
            self._koppel_sprachantwort(text)
            return
        import assi_anruf as _ANRUF_JA
        art = _ANRUF_JA.antwort_art(text)
        log("Antwort auf die Rueckfrage: %s" % art)
        if art == "unklar" and not getattr(self, "_ja_nein_nachgehakt",
                                           False):
            self._ja_nein_nachgehakt = True
            self._im_nachlauf = False
            self._nachlauf.stop()
            self.zustand("spricht")
            self.stimme.sprich("Bitte sag ja oder nein.")
            # Die Antwort soll wieder ohne Weckwort angenommen werden.
            self._hatte_gespraech = True
            return
        self._ja_nein_nachgehakt = False
        self._ja_nein_beantworten(art == "ja")

    def _ja_nein_beantworten(self, ja):
        rueckruf, self._ja_nein = self._ja_nein, None
        try:
            satz = rueckruf(bool(ja))
        except Exception as fehler:
            log("Ja-Nein-Rueckruf: %s" % fehler, "error")
            satz = "Das hat nicht geklappt. Es bleibt, wie es war."
        self.zustand("spricht")
        self.stimme.sprich(satz)

    # PATCH-MARKE: anruf-dialog-17-oktober
    def _anruf_dialog(self):
        if getattr(self, "_anrufdialog", None) is None:
            import assi_anruf as _ANRUF
            self._anrufdialog = _ANRUF.AnrufDialog()
        return self._anrufdialog

    def _anruf_antwort(self, antwort):
        """Spricht, was der Anrufdialog sagt, und waehlt erst, wenn
        er einen Wahlauftrag liefert (nach klarem Ja oder bei
        abgeschalteter Nachfrage)."""
        if antwort.sprich:
            self.zustand("spricht")
            self.stimme.sprich(antwort.sprich)
        if antwort.waehlen:
            name, nummer = antwort.waehlen
            # Erst nach klarem Ja (oder abgeschalteter Nachfrage)
            # und bei bereitem Telefon - jetzt darf es stimmen.
            self.zustand("spricht")
            self.stimme.sprich("Ich rufe an.")
            try:
                self._anzeige_wunsch(("anrufen", nummer, name))
            except Exception as fehler:
                log("Anruf starten: %s" % type(fehler).__name__, "error")
                self.zustand("spricht")
                self.stimme.sprich("Der Anruf hat nicht geklappt.")

    def _anruf_nummer_dialog(self, name, nummer):
        """Antippen, Rueckrufkachel, Rueckruf-Werkzeug: nie direkt
        waehlen, sondern ueber denselben Dialog wie der Sprachbefehl."""
        try:
            antwort = self._anruf_dialog().starten_mit_nummer(
                name, nummer)
        except Exception as fehler:
            log("Anrufdialog: %s" % fehler, "error")
            self.zustand("spricht")
            self.stimme.sprich("Das hat nicht geklappt. "
                               "Ich rufe nicht an.")
            return
        self._anruf_antwort(antwort)
        if self._anruf_dialog().offen:
            self._hatte_gespraech = True

    def _anruf_dialog_starten(self, satz, ist_ziel=False, art=""):
        # Kommt der Wunsch ueber das Sprachmodell, soll es selbst
        # nichts mehr sagen: Die Antwort des Dialogs ist die einzige.
        self._anruf_fuehrer_stumm = bool(ist_ziel)
        try:
            antwort = self._anruf_dialog().starten(
                satz, ist_ziel=ist_ziel, art=art)
        except Exception as fehler:
            log("Anrufdialog: %s" % type(fehler).__name__, "error")
            self.zustand("spricht")
            self.stimme.sprich("Der Anruf hat nicht geklappt.")
            return
        # PATCH-MARKE: anruf-nie-still-17-oktober
        # Nie still: Ohne Satz und ohne Wahl wird trotzdem gesprochen.
        if not antwort.sprich and not antwort.waehlen:
            antwort.sprich = "Der Anruf hat nicht geklappt."
        self._anruf_antwort(antwort)
        if self._anruf_dialog().offen:
            # Auf die Rueckfrage soll ohne Weckwort geantwortet
            # werden koennen.
            self._hatte_gespraech = True

    def _anzeige_wunsch(self, wunsch):
        """Ein Werkzeug moechte etwas anzeigen.

        Laeuft im Hauptfaden, deshalb darf hier die
        Oberflaeche angefasst werden. Gezeigt wird trotzdem
        erst beim Sprechen - sonst steht die Kachel da,
        waehrend noch gar nichts gesagt wurde."""
        if _pause_aktiv(self):
            return
        try:
            art = wunsch[0]
        except Exception:
            return
        if art == "wetter":
            _, ort, tage, modus = wunsch
            self._wetter_merken(ort, tage, modus)
            return

        # PATCH-MARKE: anruf-dialog-17-oktober
        # Anrufwunsch vom Gespraechsfuehrer: kein Waehlen, sondern
        # derselbe Dialog wie beim direkten Sprachbefehl.
        if art == "anruf_wunsch":
            self._anruf_dialog_starten(
                wunsch[1], ist_ziel=True,
                art=wunsch[2] if len(wunsch) > 2 else "")
            return
        if art == "anruf_fehler":
            # Das Werkzeug ist gescheitert: Der Fehler wird gesprochen,
            # nicht verschwiegen und nicht vom Sprachmodell erklaert.
            self._anruf_fuehrer_stumm = True
            self.zustand("spricht")
            self.stimme.sprich("Der Anruf hat nicht geklappt.")
            return
        if art == "anruf_nummer":
            self._anruf_fuehrer_stumm = True
            self._anruf_nummer_dialog(wunsch[2], wunsch[1])
            return

        # Telefon. Gewaehlt wird sofort, nicht erst beim
        # Sprechen: Ein Anruf, der auf den Satz wartet,
        # kaeme zwei Sekunden zu spaet.
        if art == "anrufen":
            # PATCH-MARKE waehlkachel
            _, nummer, name = wunsch
            try:
                log('Waehle')
                # Fuer den Erledigt-Vermerk beim Verbinden.
                self._gewaehlte_nummer = nummer
                # PATCH-MARKE: telefon-abschaltbar-13-august
                if not self._telefon_an():
                    self._telefon_aus_sagen()
                    return
                # PATCH-MARKE: telefon-linux-17-oktober
                if not self._telefon_bereit():
                    # Der Dienst war weg oder nicht angemeldet: vor dem
                    # Anruf neu starten (hoechstens drei Versuche, im
                    # Hintergrund), dann geht der Anruf weiter.
                    if self._telefon_startbar():
                        self._anruf_wartet = (nummer, name)
                        self.telefon.bereit_machen()
                        return
                    self.zustand("spricht")
                    self.stimme.sprich(
                        "Das Telefon ist gerade nicht erreichbar.")
                    return
                # Vor der Wahl eine eventuell laufende Aufnahme beenden.
                # Das Weckwort lauscht danach auf Telefonbefehle.
                self._telefon_laeuft = True
                try:
                    self._lauschen_stoppen()
                except Exception as fehler:
                    log("Lauschen stoppen vor dem Waehlen: %s"
                        % type(fehler).__name__, "error")
                if not self.telefon.waehlen(nummer, name):
                    self._telefon_laeuft = False
                    self._lauschen_starten()
                    self.zustand("spricht")
                    self.stimme.sprich(
                        "Das Telefon ist gerade nicht erreichbar.")
                    return
                self._anrufknopf.setze_lage("waehlt", name or nummer)
                self.telefonfeld.waehlt(name or nummer)
                self._lauschen_starten()
            except Exception as fehler:
                log('Waehlen fehlgeschlagen: %s' % type(fehler).__name__,
                    "error")
                self._telefon_laeuft = False
                # Nie still: Der Fehler wird gesagt.
                self.zustand("spricht")
                self.stimme.sprich("Der Anruf hat nicht geklappt.")
            return

        if art == "annehmen":
            self._telefon_annehmen()
            return

        if art == "ablehnen":
            self._telefon_ablehnen()
            return

        if art == "auflegen":
            self._telefon_auflegen()
            return

    def _erinnerung_faellig(self, text):
        """Eine Erinnerung oder ein Wecker ist faellig.

        Spricht auch aus dem Schlaf. Eine Erinnerung, die
        schweigt weil gerade niemand geweckt hat, ist wertlos.
        Spricht das Programm gerade selbst, wird die Meldung
        angehaengt statt hineingesprochen - zwei Stimmen
        gleichzeitig versteht niemand.

        Danach uebernimmt _nach_dem_sprechen wie immer: Der
        Nachlauf laeuft, ein Zuruf geht ohne Weckwort."""
        if _pause_aktiv(self):
            return
        log("Erinnerung faellig: %s" % text[:60])
        if text == "TIMER":
            # Klingeln wie eine analoge Eieruhr: schnelle
            # Wechsel zwischen zwei Toenen. Ein Ton holt
            # schneller als ein Satz - die einzige Ausnahme
            # von der Regel, dass keine Zustandstoene kommen.
            DIENST.weiter()
            for _ in range(6):
                _ton(2100, 70)
                _ton(1750, 70)
            offen = ZEIT.laufende_timer()
            if len(offen) > 1:
                text = "Timer eins ist fertig."
            else:
                text = "Timer ist fertig."
        if self._zustand != "spricht":
            self.zustand("spricht")
        self.stimme.sprich(text)

    # Nach so vielen Millisekunden ohne Antwort wird einmal
    # nachgelegt. Sechs Sekunden: Darunter kaeme der Zuruf
    # noch waehrend des ersten Satzes und faele ins Wort.
    ZWISCHENRUF_MS = 6000

    def _zwischenruf_planen(self):
        """Meldet sich noch einmal, wenn die Antwort lange braucht.

        Stille ist die schlechteste Rueckmeldung. Wer den
        Bildschirm nicht sieht, kann nicht unterscheiden, ob
        gearbeitet wird oder etwas haengt."""
        from PySide6.QtCore import QTimer as _QTimer
        if getattr(self, "_zwischenruf", None) is not None:
            self._zwischenruf.stop()
        self._zwischenruf = _QTimer(self)
        self._zwischenruf.setSingleShot(True)
        self._zwischenruf.timeout.connect(self._zwischenruf_sagen)
        self._zwischenruf.start(self.ZWISCHENRUF_MS)

    def _zwischenruf_sagen(self):
        """Nur, wenn wirklich noch gearbeitet wird."""
        if self._denker is None:
            return
        if not self._denker.isRunning():
            return
        self.stimme.sprich(
            SAETZE.zufall_ohne_wiederholung(SAETZE.NOCH_DRAN,
                                            "nochdran"))

    def _zwischenruf_stoppen(self):
        if getattr(self, "_zwischenruf", None) is not None:
            self._zwischenruf.stop()
            self._zwischenruf = None

    def _einordnen_lassen(self, text):
        """Fragt das Sprachmodell, was gemeint war.

        Nur die Absicht, nicht die Antwort. Kommt etwas
        Verwertbares zurueck, wird daraus ein sauberer Satz
        gebaut und noch einmal verteilt - diesmal greift ein
        Muster."""
        import assi_absicht as ABSICHT
        self._einordner = ABSICHT.Einordner(text, self)
        self._einordner.fertig.connect(self._absicht_da)
        self._einordner.nichts.connect(self._absicht_nichts)
        self._einordner.start()

    def _absicht_da(self, urspruenglich, gebaut):
        """Der Satz wurde eingeordnet. Noch einmal verteilen."""
        log("Eingeordnet: %s -> %s" % (urspruenglich, gebaut))
        self._schon_eingeordnet = True
        self._bearbeiten(gebaut)

    def _absicht_nichts(self, text):
        """Nichts Verwertbares. Dann eben als Gespraech."""
        self._schon_eingeordnet = True
        self._bearbeiten(text)

    def _namen_finden(self, nummer, name=""):
        """Wer gehoert zu dieser Nummer.

        PATCH-MARKE: name-merken-12-august
        Erst das eigene Telefonbuch, dann die Fritzbox. Unbekannt
        ist ein Anrufer erst, wenn beide ihn nicht kennen - und
        das entscheidet nicht die Box, sondern des Benutzers eigene
        gepflegte Liste."""
        if name or not nummer:
            return name or ""
        try:
            import assi_telefonbuch as _BUCH
            name = _BUCH.name_zu_nummer(nummer) or ""
        except Exception as fehler:
            log("Eigenes Telefonbuch: %s" % fehler, "error")
        if name:
            return name
        try:
            import assi_fritzbox as _FRITZ
            name = _FRITZ.name_zu_nummer(nummer) or ""
        except Exception as fehler:
            log("Telefonbuch der Box nicht erreichbar: %s" % fehler)
        return name or ""

    def _anruf_merken(self, nummer, name):
        """Jeden Anruf ablegen, egal ob gesprochen wird.

        Die Ansage kommt nur im wachen Zustand - und wach ist
        der Assistent selten. Was gesprochen verlorengeht,
        bleibt auf der Kachel stehen."""
        import assi_anrufe as ANRUFE
        # Der Name gehoert in die Datei, nicht erst in die
        # Ansage: Kachel und Rueckrufliste lesen aus der Datei.
        name = self._namen_finden(nummer, name)
        ANRUFE.merken(nummer, name)
        self.anruf_kachel.auffrischen()
        self.anruf_kachel.setVisible(True)

    def _anruf_kommt(self, satz):
        """Jemand ruft an.

        Nur angesagt, wenn der Assistent ohnehin wach ist oder
        im Nachlauf steht. Das Telefon klingelt sowieso - eine
        zweite Meldung waere Laerm. Der Nutzen liegt darin, am
        Rechner zu erfahren wer anruft."""
        log("Anruf: %s" % satz)
        if self._zustand == "schlaeft" and not self._im_nachlauf:
            log("Assistent schlaeft, Anruf wird nicht angesagt.")
            return
        if self._zustand != "spricht":
            self.zustand("spricht")
        self.stimme.sprich(satz)

    def _flaeche_wenn_offen(self):
        """Die Einstellungsflaeche, solange sie offen ist, sonst None."""
        seite = getattr(self, "_einstellungsseite", None)
        if seite is not None and seite.ist_offen():
            return seite.flaeche
        return None

    def _telefon_aktiv(self):
        """Klingelt, waehlt oder laeuft ein Anruf?"""
        feld = getattr(self, "telefonfeld", None)
        lage = getattr(feld, "lage", "")
        return bool(lage in ("klingelt", "waehlt", "gespraech")
                    or self._im_anruf())

    def _hilfe_zeigen(self):
        """F1: Tastenkuerzel und Bedienhinweise in einem kleinen
        Dialog."""
        if _pause_aktiv(self):
            return
        if not ANSAGE.nvda_aktiv():
            ANSAGE.sage("Hilfe. Tastenkürzel und Bedienhinweise.",
                        self.stimme)
        if not HILFE.zeigen(self):
            ANSAGE.sage("Die Hilfe lässt sich gerade nicht öffnen.",
                        self.stimme)

    def _leertaste(self):
        """Die Leertaste bedient das Telefon, wenn eines
        klingelt oder laeuft. Sonst weckt sie wie bisher.
        Der Benutzer erkennt sie blind an ihrer Groesse."""
        if _pause_aktiv(self):
            return
        # Das Telefonfeld hält die Lage auch bei verborgenem Dashboard.
        feld = getattr(self, 'telefonfeld', None)
        if feld is not None:
            if feld.lage == 'klingelt':
                self._telefon_annehmen()
                return
            if feld.lage in ('waehlt', 'gespraech'):
                self._telefon_auflegen()
                return
        self._wecken()

    def _telefon_klingelt(self, nummer, name):
        """Jemand ruft an: kurze Ansage mit Rueckfrage, Leiste mit
        Annehmen und Ablehnen, ein Klingelton. Unbeantwortet bleibt es
        beim Klingeln (der Anruf wird nicht angefasst).

        Gesagt wird der Name aus dem Telefonbuch; ohne Namen "unbekannter
        Anrufer" mit den letzten vier Ziffern. Nie eine Nummer im Log."""
        # EINBAU-KENNUNG namensaufloesung
        if not name and nummer:
            try:
                # PATCH-MARKE: anrufer-name-12-august
                # Zuerst das eigene Telefonbuch: Es ist die
                # gepflegte Quelle und kennt Nummern, die in der
                # Box nie standen.
                import assi_telefonbuch as _BUCH
                name = _BUCH.name_zu_nummer(nummer) or ''
            except Exception as _fehler:
                log('Eigenes Telefonbuch: %s' % type(_fehler).__name__)
            try:
                import assi_fritzbox as FRITZ
                # Ein Fund im eigenen Buch wird nicht ueberschrieben.
                if not name:
                    name = FRITZ.name_zu_nummer(nummer) or ''
            except Exception as fehler:
                log('Telefonbuch nicht erreichbar: %s'
                    % type(fehler).__name__)
        wer = name or nummer or 'Unbekannt'
        ziffern = "".join(z for z in str(nummer or "") if z.isdigit())
        if name:
            gesagt = "Anruf von %s." % name
        elif ziffern:
            gesagt = ("Anruf von einer unbekannten Nummer, die auf %s "
                      "endet." % " ".join(ziffern[-4:]))
        else:
            gesagt = "Anruf von einer unbekannten Nummer."
        log('Telefon klingelt')
        try:
            self._anruf_merken(nummer, name)
        except Exception as fehler:
            log('Anruf nicht gemerkt: %s' % type(fehler).__name__)
        if _pause_aktiv(self):
            return
        self._anrufknopf.setze_lage("eingehend", wer)
        self.telefonfeld.es_klingelt(wer)
        self._klingelton()
        if self._zustand != 'spricht':
            self.zustand('spricht')
        self.stimme.sprich('%s Annehmen?' % gesagt)
        # Die Antwort kommt ohne Weckwort; Nein oder Schweigen laesst
        # es einfach weiterklingeln.
        self._klingel_frage = self._klingel_antwort
        self._ja_nein_erwarten(self._klingel_antwort)

    def _klingel_antwort(self, ja):
        if self._klingel_frage is None:
            return ""          # der Anruf ist schon vorbei
        self._klingel_frage = None
        if ja:
            self._telefon_annehmen()
            return "Ich nehme an."
        return "Gut, es klingelt weiter."

    def _klingelton(self):
        """Doppelter Ton wie bei einem Telefon."""
        if _pause_aktiv(self):
            return
        try:
            DIENST.beep(880, 300)
            DIENST.beep(1100, 300)
        except Exception as fehler:
            log('Klingelton fehlt: %s' % fehler)

    def _telefon_annehmen(self):
        if _pause_aktiv(self):
            return
        self._klingeltakt.stop()
        self._klingel_frage = None
        self._ja_nein = None
        self._ausgabe_stoppen("Anruf angenommen.")
        self.telefon.annehmen()

    def _anruf_starten(self, text):
        """Frueher suchte und waehlte diese Methode selbst und sagte
        'Ich rufe ... an'. Jetzt nur noch der Anrufdialog."""
        if _pause_aktiv(self):
            return
        self._anruf_dialog_starten(text)

    def _telefon_umleiten(self):
        """Auf den Anrufbeantworter der Fritzbox."""
        self._klingeltakt.stop()
        self._abbrechen()
        self.telefon.umleiten()
        self.zustand('spricht')
        self.stimme.sprich('Geht auf den Anrufbeantworter.')

    def _telefon_ablehnen(self):
        """Besetzt melden statt auflegen."""
        self._klingeltakt.stop()
        self._klingel_frage = None
        self._ja_nein = None
        self._ausgabe_stoppen("Anruf abgewiesen.")
        self.telefon.ablehnen()
        self.zustand('spricht')
        self.stimme.sprich('Abgewiesen.')

    def _telefon_auflegen(self):
        self._klingeltakt.stop()
        # PATCH-MARKE: notruf-kette-08-dezember
        # Waehrend der Rufkette beendet Auflegen die ganze Kette,
        # nicht nur den einen Anruf - sonst wuerde gleich der
        # naechste Kontakt gewaehlt.
        if _kette_laeuft(self):
            self._kette.abbrechen("auflegen")
            return
        if not self.telefon.auflegen():
            # PATCH-MARKE: telefon-linux-17-oktober
            # Der Dienst ist nicht zu erreichen: Das Gespraech gilt als
            # vorbei, sonst bliebe das Weckwort fuer immer aus.
            self._telefon_ende_merken({"ende": "aufgelegt"})
            self._telefon_beendet("Dienst nicht erreichbar")
        # PATCH-MARKE: ton-befehl-12-august
        # Nach einem Notruf zurueck auf die Kopfhoerer, sonst
        # liefe das naechste Gespraech durchs Zimmer.
        if getattr(self, '_ton_zurueck', False):
            self._ton_zurueck = False
            try:
                self.telefon.ton('kopfhoerer')
            except Exception as fehler:
                log('Ton zurueck: %s' % fehler, 'error')

    def _auflegen_hotkey_ausgeloest(self):
        """Die systemweite Rollen-Taste (Scroll Lock).

        Laeuft ein Anruf, legt sie auf wie bisher. Sonst ist sie die
        Notbremse: Das Escape-Kuerzel ist ein QShortcut und wirkt
        nicht, solange kein Fenster von Lisa den Fokus hat - diese
        Taste wirkt systemweit und stoppt die Sprachausgabe sofort,
        ohne etwas dazu zu sagen."""
        if getattr(self.telefonfeld, "lage", ""):
            log("Anruf per Rollen-Taste beendet.")
            self._telefon_auflegen()
            log("Notbremse-Taste: Telefonat beendet")
            return
        if self._ausgabe_stoppen("Notbremse per Rollen-Taste."):
            log("Notbremse-Taste: Ausgabe gestoppt (%d Stuecke verworfen)"
                % self._letzte_abbruch_stuecke)
        else:
            log("Notbremse-Taste: nichts zu stoppen")

    def _rueckruf_zeigen(self):
        """Die Anrufkachel wurde ausgeloest: offene Anrufe zeigen."""
        import assi_anrufe as ANRUFE
        # PATCH-MARKE: anrufe-alle-13-august
        # Alle von heute, der neueste zuerst.
        offen = list(reversed(ANRUFE.heutige()))

        zeilen = []
        for platz, eintrag in enumerate(offen, start=1):
            nummer = (eintrag.get("nummer") or "").strip()
            if not nummer:
                # Unterdrueckte Nummer. Eine Kachel, die nicht
                # waehlen kann, waere eine Falle.
                continue
            name = eintrag.get("name") or ""
            zeit = ANRUFE._uhrzeit(eintrag)
            zeilen.append((
                "%d  %s" % (platz, name or nummer),
                "%s Uhr" % zeit,
                nummer,
                # Ohne Namen die Ziffern einzeln - eine Nummer am
                # Stueck vorgelesen ist nicht zu merken.
                ("Erledigt. " if eintrag.get("erledigt")
                 or eintrag.get("angenommen") else "")
                + "Ruft %s zurück, hat um %s Uhr angerufen."
                % (ANRUFE._wer(eintrag), zeit)))

        if not zeilen:
            self.zustand("spricht")
            if offen:
                self.stimme.sprich("Die haben ihre Nummer nicht "
                                   "gezeigt. Zur\u00fcckrufen geht "
                                   "da nicht.")
            else:
                self.stimme.sprich("Es liegt kein Anruf zum "
                                   "Zur\u00fcckrufen vor.")
            return

        self.telefonfeld.rueckruf_zeigen(zeilen)

        if len(zeilen) > self.telefonfeld.HOECHSTENS:
            self.zustand("spricht")
            self.stimme.sprich(
                "%d Anrufe. Die ersten drei stehen da, die "
                "\u00fcbrigen auf Zuruf." % len(zeilen))

    def _rueckruf_waehlen(self, nummer, wer):
        """Eine Rueckrufkachel wurde angeklickt.

        Gewaehlt wird sofort. Die rote Kachel zum Auflegen ist die
        Notbremse, falls es der falsche war."""
        telefon = getattr(self, "telefon", None)
        if telefon is None:
            self.zustand("spricht")
            self.stimme.sprich("Das Telefon ist nicht bereit.")
            return
        if telefon.im_gespraech:
            self.zustand("spricht")
            self.stimme.sprich("Es l\u00e4uft schon ein Gespr\u00e4ch.")
            return

        # Die Nummer steht auf der Kachel mit ihrer Platzziffer
        # davor - gesprochen wird nur der Name.
        name = wer.split("  ", 1)[-1] if "  " in wer else wer
        log("Rueckruf angefordert")
        self._gewaehlte_nummer = nummer
        self._anruf_nummer_dialog(name, nummer)

    # Zahlwoerter fuer die Stelle in der Liste. Der erste ist der
    # neueste - wie bei den Timern, wo Timer eins der naechste ist.
    RUECKRUF_STELLEN = (
        (("ersten", "erste", "letzten", "letzte"), 1),
        (("zweiten", "zweite"), 2),
        (("dritten", "dritte"), 3),
        (("vierten", "vierte"), 4),
        (("f\u00fcnften", "f\u00fcnfte"), 5),
    )

    # PATCH-MARKE: notruf-12-august
    # 112 ist Rettungsdienst und Feuerwehr, 110 die Polizei. Im
    # Zweifel gilt 112 - dort wird auch die Polizei verstaendigt,
    # umgekehrt geht nicht jeder Rettungsdienst ueber 110.
    NOTRUF_112 = ("krankenwagen", "notarzt", "rettungswagen",
                  "rettungsdienst", "feuerwehr", "sanitaeter",
                  "sanit\u00e4ter", "erste hilfe")
    NOTRUF_110 = ("polizei", "streifenwagen")

    # Ohne eines dieser Woerter wird nicht gewaehlt. Wer ueber die
    # Feuerwehr redet, loest keinen Einsatz aus.
    WAEHLWOERTER = ("ruf", "rufe", "rufst", "anrufen", "w\u00e4hl",
                    "waehl", "hol", "hole", "brauche", "schnell",
                    "sofort", "verbinde", "verbinden")

    def _notruf_erkannt(self, klein):
        """Zurueck kommt Nummer und Wort - oder None.

        Das Wort Notruf steht fuer sich allein. Alles andere
        braucht zusaetzlich ein Waehlwort."""
        if not klein:
            return None

        if "notruf" in klein:
            # Ohne genannten Dienst gilt 112.
            if any(wort in klein for wort in self.NOTRUF_110):
                return ("110", "die Polizei")
            return ("112", "den Notruf")

        hat_waehlwort = any(wort in klein
                            for wort in self.WAEHLWOERTER)
        if not hat_waehlwort:
            return None

        if any(wort in klein for wort in self.NOTRUF_112):
            return ("112", "den Rettungsdienst")
        if any(wort in klein for wort in self.NOTRUF_110):
            return ("110", "die Polizei")
        return None

    def _notruf_waehlen(self, nummer, wer, satz=""):
        """Sofort die Rufkette vorbereiten, ohne Rueckfrage.

        Im Notfall zaehlt jede Sekunde. Gesagt wird trotzdem, wer
        gerufen wird - und die Auflegen-Kachel steht sofort da,
        falls es ein Versehen war.

        PATCH-MARKE: notruf-kette-08-dezember
        Erst die eingetragenen Notfallkontakte, zum Schluss 112 oder
        110. Im Testmodus geht jeder Schritt an die Testnummer."""
        log("NOTRUF")
        # PATCH-MARKE: radio-08-dezember
        # Ein Notruf hat Vorrang: das Radio ist sofort aus.
        _radio = getattr(self, "_radio", None)
        if _radio is not None:
            _radio.stoppen("Notruf")

        telefon = getattr(self, "telefon", None)
        if telefon is None:
            self.zustand("spricht")
            self.stimme.sprich(
                "Das Telefon geht nicht. W\u00e4hle %s selbst am "
                "Apparat." % nummer)
            return

        import assi_notrufkette as KETTE
        konfig = KETTE.lade_konfig()
        test = bool(konfig["testmodus"])
        if test and not KETTE.testnummer_gueltig(konfig["testnummer"]):
            # Vor der Wahl, noch bevor irgendetwas klingelt.
            log("Testnotruf ohne gueltige Testnummer abgebrochen")
            self.zustand("spricht")
            self.stimme.sprich(
                "Testnotruf abgebrochen. Es ist keine g\u00fcltige "
                "Testnummer eingetragen.")
            return

        if telefon.im_gespraech:
            # Ein laufendes Gespraech wird beendet - der Notruf
            # geht vor.
            try:
                telefon.auflegen()
            except Exception as fehler:
                log("Notruf, Auflegen: %s" % fehler, "error")

        import assi_anruf as _ANRUF_N
        if not _ANRUF_N.telefon_bereit_standard():
            self.zustand("spricht")
            self.stimme.sprich(
                "Das Telefon ist gerade nicht erreichbar. W\u00e4hle %s "
                "selbst am Apparat." % nummer)
            return

        schritte = KETTE.schritte_planen(nummer, wer, konfig)
        self._notruf_schritte = schritte
        self.zustand("spricht")
        if test:
            self.stimme.sprich(
                "Dies ist ein Testnotruf. Es wird nur die Testnummer "
                "angerufen.")
        if len(schritte) > 1:
            self.stimme.sprich("Ich rufe zuerst %s." % schritte[0]["name"])
        else:
            self.stimme.sprich("Ich rufe %s." % wer)

        # PATCH-MARKE: ton-befehl-12-august
        # Ueber die Lautsprecher. Im Notfall liegen die
        # Kopfhoerer daneben, und wer erst danach sucht,
        # verliert die Sekunden, auf die es ankommt.
        # PATCH-MARKE: notruf-kette-08-dezember
        # Der Erfolg der Umschaltung wird ausgewertet (ton_ergebnis).
        self._lautsprecher_erwartet = True
        try:
            if telefon.ton("lautsprecher"):
                self._ton_zurueck = True
            else:
                self._lautsprecher_fehlt()
        except Exception as fehler:
            log("Notruf, Ton: %s" % fehler, "error")
            self._lautsprecher_fehlt()

        # PATCH-MARKE: notruf-ansage-12-august
        # Name, Adresse und der genannte Anlass gehen in die
        # Leitung, sobald abgenommen wird (nach CONFIRMED). Scheitert
        # das, wird trotzdem gewaehlt - der Benutzer spricht dann selbst,
        # und ein misslungener Tonschnitt darf einen Notruf nie
        # aufhalten.
        ansagen = {}
        try:
            import assi_notruf as NOTRUF
            NOTRUF.aufraeumen()
            _anlass = NOTRUF.anlass_aus_satz(satz)
            arten = {s_["art"] for s_ in schritte}
            for art in arten:
                datei, _text = NOTRUF.ansage_erzeugen(
                    _anlass, art=art, test=test)
                ansagen[art] = datei
                if not datei:
                    log("Notruf ohne Ansage (%s)" % art, "error")
        except Exception as fehler:
            log("Notrufansage: %s" % fehler, "error")
        self._notruf_ansagen = ansagen

        self._gewaehlte_nummer = nummer

        # PATCH-MARKE: notruf-frist-12-august
        # Fuenf Sekunden, in denen Stopp oder die rote Kachel
        # alles anhalten. Kein Code als Freigabe: Wer unter Druck
        # steht, spricht keine vierstellige Zahl fehlerfrei, und
        # ein verhinderter Notruf waere schlimmer als ein
        # Fehlalarm.
        self._notruf_laeuft = True
        knopf = getattr(self, "_anrufknopf", None)
        if knopf is not None:
            knopf.setze_notruf(True)
        self.stimme.sprich("Sag Stopp, wenn das ein Versehen war.")
        QTimer.singleShot(5000, self._notruf_ausfuehren)

    def _lautsprecher_fehlt(self):
        """Die Umschaltung auf den Lautsprecher ist gescheitert: laut
        sagen, nicht still weitermachen - dann hoert der Benutzer die
        Leitstelle nur ueber die Kopfhoerer."""
        log("Notruf: Lautsprecher nicht umgeschaltet", "error")
        self.zustand("spricht")
        self.stimme.sprich(
            "Der Lautsprecher l\u00e4sst sich nicht umschalten. Ich rufe "
            "trotzdem. Setz die Kopfh\u00f6rer auf.")

    def _ton_ergebnis(self, wohin, gelungen):
        """Antwort des Dienstes auf die Umschaltung."""
        if wohin != "lautsprecher":
            return
        if not getattr(self, "_lautsprecher_erwartet", False):
            return
        self._lautsprecher_erwartet = False
        if not gelungen:
            self._lautsprecher_fehlt()

    def _kette_aktiv(self):
        return _kette_laeuft(self)

    def _notruf_abbrechen(self):
        """Innerhalb der Frist oder waehrend der Kette zurueckgenommen."""
        if _kette_laeuft(self):
            # Stopp oder Escape waehrend der Rufkette: alles beenden.
            self._kette.abbrechen("stopp")
            return True
        if not getattr(self, "_notruf_laeuft", False):
            return False
        self._notruf_laeuft = False
        knopf = getattr(self, "_anrufknopf", None)
        if knopf is not None:
            knopf.setze_notruf(False)
        self._gewaehlte_nummer = ""
        log("Notruf abgebrochen")
        # Nichts bleibt liegen: weder Ansagedateien noch der Lautsprecher.
        try:
            import assi_notruf as NOTRUF
            NOTRUF.aufraeumen()
        except Exception:
            pass
        if getattr(self, "_ton_zurueck", False):
            self._ton_zurueck = False
            try:
                self.telefon.ton("kopfhoerer")
            except Exception as fehler:
                log("Ton zurueck: %s" % fehler, "error")
        self.zustand("spricht")
        self.stimme.sprich("Notruf abgebrochen.")
        return True

    def _notruf_ausfuehren(self):
        """Nach der Frist. Jetzt wird wirklich gewaehlt: die Kette startet."""
        if not getattr(self, "_notruf_laeuft", False):
            return
        self._notruf_laeuft = False

        knopf = getattr(self, "_anrufknopf", None)
        if getattr(self, "telefon", None) is None:
            if knopf is not None:
                knopf.setze_notruf(False)
            return

        import assi_notrufkette as KETTE
        anbindung = KETTE.KetteAnbindung(
            self, getattr(self, "_notruf_ansagen", {}))
        self._kette = KETTE.Kette(
            getattr(self, "_notruf_schritte", []), anbindung)
        try:
            self._kette.start()
        except Exception as fehler:
            if knopf is not None:
                knopf.setze_notruf(False)
            log("Notruf waehlt nicht: %s" % fehler, "error")
            self.stimme.sprich(
                "Es geht nicht. W\u00e4hle %s selbst am Apparat."
                % getattr(self, "_gewaehlte_nummer", ""))

    # PATCH-MARKE: radio-08-dezember
    def _radio_sagen(self, text):
        self.zustand("spricht")
        self.stimme.sprich(text)

    def _radio_stumm(self, grund):
        """Telefon und Notruf haben Vorrang: Radio sofort aus, nicht
        wieder an. Nur auf Zuruf geht es weiter."""
        radio = getattr(self, "_radio", None)
        if radio is not None and radio.stoppen(grund):
            log("Radio wegen Telefon gestoppt")

    def _radio_befehl(self, text):
        """Radiobefehle. Wahr, wenn der Satz einer war."""
        radio = getattr(self, "_radio", None)
        if radio is None:
            return False
        import assi_radio as RADIO
        befehl = RADIO.befehl_erkennen(text, laeuft=radio.laeuft())
        if not befehl:
            return False
        art, sender = befehl
        log("Radiobefehl: %s" % art)

        if art == "aus":
            if radio.stoppen("Befehl"):
                self._radio_sagen("Radio aus.")
            else:
                self._radio_sagen("Es l\u00e4uft kein Radio.")
            return True
        if art == "welcher":
            if radio.laeuft() and radio.sender:
                self._radio_sagen("Es l\u00e4uft %s." % radio.sender["name"])
            else:
                self._radio_sagen("Es l\u00e4uft kein Radio.")
            return True
        if art in ("leiser", "lauter"):
            if not radio.laeuft():
                self._radio_sagen("Es l\u00e4uft kein Radio.")
                return True
            if art == "leiser":
                radio.leiser()
            else:
                radio.lauter()
            return True

        # Ab hier soll gespielt werden. Im Gespraech geht das nicht.
        telefon = getattr(self, "telefon", None)
        if telefon is not None and (telefon.im_gespraech
                                    or telefon.es_klingelt
                                    or _kette_laeuft(self)
                                    or getattr(self, "_notruf_laeuft",
                                               False)):
            self._radio_sagen("Im Gespr\u00e4ch geht das Radio nicht.")
            return True
        if art == "an":
            letzter = radio.letzter
            if not letzter:
                self._radio_sagen("Welchen Sender soll ich spielen?")
                return True
            self._radio_abspielen(letzter["name"], letzter["url"],
                                  letzter.get("anfrage", ""))
            return True
        self._radio_suchen(sender)
        return True

    # PATCH-MARKE: einkauf-09-dezember
    def _einkauf_quelle_befehl(self, text):
        """Einkaufszettel eintragen und nach der Quelle fragen.
        Wahr, wenn der Satz einer davon war. Artikel kommen nie ins
        Log."""
        try:
            import assi_einkauf as EINKAUF
        except Exception as fehler:
            log("Einkauf fehlt: %s" % type(fehler).__name__,
                "error")
            return False
        if EINKAUF.ist_einkaufsbefehl(text):
            log("Einkaufsbefehl")
            self._letzte_war_wetter = False
            import threading

            def lauf():
                try:
                    antwort = EINKAUF.einkaufszettel_befehl(
                        text, startansage=self._einkauf_fertig.emit)
                except Exception as e:
                    log("Einkauf: %s" % type(e).__name__, "error")
                    antwort = EINKAUF.TEXT_FEHLER
                self._einkauf_fertig.emit(antwort)
            threading.Thread(target=lauf, daemon=True).start()
            return True
        try:
            import assi_werkzeug_suche as SUCHE
        except Exception as fehler:
            log("Quellensuche fehlt: %s" % type(fehler).__name__, "error")
            return False
        if SUCHE.ist_quellenfrage(text):
            log("Quellenfrage")
            self._letzte_war_wetter = False
            self._radio_sagen(SUCHE.quelle_sagen())
            return True
        return False

    def _radio_suchen(self, anfrage):
        """Sender aus Lieblingen und Zwischenspeicher sofort, sonst
        im Netzfaden aus dem Verzeichnis."""
        import assi_radio as RADIO
        lieblinge = RADIO.lieblinge_laden()
        liebling = RADIO.liebling_finden(anfrage, lieblinge)
        if liebling and liebling.get("url"):
            self._radio_abspielen(liebling["name"], liebling["url"], anfrage)
            return
        such = liebling["name"] if liebling else anfrage
        gemerkt = RADIO.cache_holen(such)
        if gemerkt:
            self._radio_abspielen(gemerkt["name"], gemerkt["url"], such)
            return
        self._radio_sagen("Ich suche %s." % anfrage)

        import threading

        def lauf():
            try:
                treffer = RADIO.aufloesen(such, lieblinge=[])
                self._radio_fertig.emit(treffer, such, "")
            except OSError:
                self._radio_fertig.emit(None, such, "netz")
            except Exception as fehler:
                log("Radiosuche: %s" % type(fehler).__name__, "error")
                self._radio_fertig.emit(None, such, "fehler")
        threading.Thread(target=lauf, daemon=True).start()

    def _radio_ergebnis(self, treffer, anfrage, fehler):
        if treffer:
            self._radio_abspielen(treffer["name"], treffer["url"], anfrage)
        elif fehler == "netz":
            self._radio_sagen("Das Radio hat gerade keine Verbindung.")
        else:
            self._radio_sagen("Den Sender habe ich nicht gefunden.")

    def _radio_abspielen(self, name, url, anfrage=""):
        if _pause_aktiv(self):
            return
        telefon = getattr(self, "telefon", None)
        if telefon is not None and (telefon.im_gespraech
                                    or telefon.es_klingelt):
            self._radio_sagen("Im Gespr\u00e4ch geht das Radio nicht.")
            return
        self._radio_sagen("Ich spiele %s." % name)
        if self._radio.starten(name, url, anfrage):
            # Springt der Sender nicht an, merkt es die Wache.
            self._radio_wache.start(6500)
        else:
            self._radio_sagen("Das Radio startet nicht.")

    def _radio_pruefen(self):
        radio = getattr(self, "_radio", None)
        if radio is None or not radio.fruehes_ende():
            return
        anfrage = (radio.sender or {}).get("anfrage", "")
        radio.stoppen("Sender ging nicht")
        if anfrage:
            import assi_radio as RADIO
            RADIO.cache_vergessen(anfrage)
        self._radio_sagen("Der Sender l\u00e4sst sich nicht abspielen.")

    def _rueckruf_auf_zuruf(self, klein):
        """Zurueckrufen auf Zuruf, ohne Modell.

        Gefunden wird ueber die Stelle in der Liste oder ueber den
        Namen. Passt nichts, wird gefragt und nicht geraten - wer
        den falschen zurueckruft, ruft einen Fremden an."""
        import assi_anrufe as ANRUFE

        # Ohne Nummer kein Rueckweg. Solche Anrufe stehen hier
        # gar nicht erst zur Wahl.
        offen = [e for e in ANRUFE.offene()
                 if (e.get("nummer") or "").strip()]

        self.zustand("spricht")

        if not offen:
            alle = ANRUFE.offene()
            if alle:
                self.stimme.sprich("Der Anrufer hat seine Nummer "
                                   "nicht gezeigt. Zur\u00fcckrufen "
                                   "geht da nicht.")
            else:
                self.stimme.sprich("Es liegt kein Anruf zum "
                                   "Zur\u00fcckrufen vor.")
            return

        eintrag = None

        # Erstens die Stelle in der Liste.
        for woerter, platz in self.RUECKRUF_STELLEN:
            if not any(w in klein for w in woerter):
                continue
            if platz > len(offen):
                self.stimme.sprich(
                    "So viele Anrufe liegen nicht vor. Es %s."
                    % ("ist einer" if len(offen) == 1
                       else "sind %d" % len(offen)))
                return
            eintrag = offen[platz - 1]
            break

        # Zweitens der Name, wenn er im Satz vorkommt.
        if eintrag is None:
            for e in offen:
                name = (e.get("name") or "").lower()
                if name and name in klein:
                    eintrag = e
                    break

        # Drittens: Gibt es nur einen, ist er gemeint.
        if eintrag is None and len(offen) == 1:
            eintrag = offen[0]

        if eintrag is None:
            namen = ", ".join(ANRUFE._wer(e) for e in offen)
            self.stimme.sprich("Wen davon? Angerufen haben %s."
                               % namen)
            return

        self._rueckruf_waehlen(
            (eintrag.get("nummer") or "").strip(),
            eintrag.get("name") or ANRUFE._wer(eintrag))

    def _nummer_sperren(self, nummer, wort):
        """Eine Nummer auf die Sperrliste der Fritzbox.

        PATCH-MARKE: sperren-anbinden-13-august
        Steht sie in einem der Telefonbuecher, wird zuerst
        gefragt - eine Sperre gilt fuer alle Telefone im Haus,
        auch fuer den Rueckruf einer Praxis. Ein zweiter Druck
        binnen zehn Sekunden gilt als Ja."""
        import time as _t

        nummer = str(nummer or "").strip()
        if not nummer:
            self.stimme.sprich("Zu diesem Anruf gibt es keine "
                               "Nummer.")
            return

        bekannt = ""
        try:
            import assi_telefonbuch as _BUCH
            bekannt = _BUCH.name_zu_nummer(nummer) or ""
        except Exception:
            bekannt = ""
        if not bekannt:
            try:
                import assi_fritzbox as _FRITZ
                bekannt = _FRITZ.name_zu_nummer(nummer) or ""
            except Exception:
                bekannt = ""

        wunsch = getattr(self, "_sperrwunsch", None)
        bestaetigt = (
            wunsch is not None
            and wunsch[0] == nummer
            and (_t.time() - wunsch[1]) <= 10.0)

        if bekannt and not bestaetigt:
            self._sperrwunsch = (nummer, _t.time())
            self.stimme.sprich(
                "Diese Nummer gehört zu %s und steht im "
                "Telefonbuch. Wenn du sie wirklich sperren "
                "willst, drücke Sperren noch einmal." % bekannt)
            return

        self._sperrwunsch = None
        try:
            import assi_sperrliste as _SPERRE
            geklappt, meldung = _SPERRE.sperren(
                nummer, bekannt or wort or "Gesperrt")
        except Exception as fehler:
            log("Sperren: %s" % fehler, "error")
            self.stimme.sprich("Die Nummer lässt sich gerade "
                               "nicht sperren.")
            return

        if not geklappt:
            log("Sperren fehlgeschlagen: %s" % meldung, "error")
            self.stimme.sprich("Das hat nicht geklappt. %s"
                               % meldung)
            return

        log("Gesperrt: %s (%s)" % (nummer, bekannt or wort))
        self.stimme.sprich("%s %s" % (bekannt or wort or
                                      "Die Nummer", meldung))
        # Die Liste schliessen: Der Anruf ist erledigt, und ein
        # gruener Rueckrufknopf daneben waere jetzt widersinnig.
        try:
            self._rueckruf_abbrechen()
        except Exception:
            pass

    def _rueckruf_abbrechen(self):
        """Liste zu, ohne jemanden anzurufen."""
        self.telefonfeld.vorbei()

    def _telefon_verbunden(self, wer):
        """Gespräch steht. Die Bedienung bleibt im kleinen Anruffenster."""
        self._klingeltakt.stop()
        self._klingel_frage = None
        # PATCH-MARKE: telefon-linux-17-oktober
        self._telefon_laeuft = True
        # PATCH-MARKE: rueckruf-anbindung-12-august
        # Erst jetzt gilt ein Rueckruf als erledigt. Beim Waehlen
        # waere es zu frueh - wer im Freizeichen auflegt, hat
        # niemanden erreicht, und der Anruf bleibt offen.
        _gewaehlt = getattr(self, "_gewaehlte_nummer", "")
        if _gewaehlt:
            try:
                import assi_anrufe as _ANRUFE
                if _ANRUFE.erledigt_merken(_gewaehlt):
                    self.anruf_kachel.auffrischen()
            except Exception as _fehler:
                log("Rueckruf vermerken: %s" % type(_fehler).__name__,
                    "error")
            self._gewaehlte_nummer = ""
        log('Telefon verbunden')
        try:
            self._lauschen_stoppen()
        except Exception as fehler:
            log('Lauschen laeuft weiter: %s' % type(fehler).__name__)
        name = getattr(self._anrufknopf, "name", "") or wer
        self._anrufknopf.setze_lage("gespraech", name)
        self.telefonfeld.gespraech_laeuft(name)
        # PATCH-MARKE: notruf-kette-08-dezember
        # In der Rufkette sagt die Assistenz nichts in die Leitung
        # hinein: Die Ansage des Notrufs laeuft, das Weitere meldet
        # die Kette.
        if _kette_laeuft(self):
            self._kette.verbunden()
            self._lauschen_starten()
            return
        self.zustand('spricht')
        self.stimme.sprich('Verbunden.' + self._knopf_hinweis())

    def _telefon_taste(self, ziffer):
        """Eine Taste der Gegenseite (DTMF). Nur die Rufkette wertet sie aus."""
        if _kette_laeuft(self):
            self._kette.taste(ziffer)

    def _telefon_beendet(self, grund):
        """Aufgelegt. Kacheln weg, Assistent hoert wieder
        auf sein Weckwort. Immer, auch bei einem Fehler (try/finally):
        ein Gespraech darf das Weckwort nie dauerhaft abschalten."""
        self._klingeltakt.stop()
        log('Telefon beendet: %s' % (grund or "ohne Grund"))
        satz, self._telefon_ende_satz = self._telefon_ende_satz, ""
        # PATCH-MARKE: notruf-kette-08-dezember
        # Zwischen zwei Schritten der Rufkette keine Ansage "Nicht
        # erreichbar": Die Kette meldet den naechsten Schritt selbst.
        zwischen = _kette_laeuft(self)
        if zwischen:
            satz = ""
        try:
            self._anrufknopf.setze_lage("")
            self._knopf_hinweis_gesagt = False
            self.telefonfeld.vorbei()
            if self._klingel_frage is not None:
                self._klingel_frage = None
                self._ja_nein = None
        finally:
            self._telefon_laeuft = False
            try:
                self._lauschen_starten()
            except Exception as fehler:
                log('Lauschen startet nicht: %s' % type(fehler).__name__)
        if zwischen:
            self._kette.beendet()
        if satz:
            self.zustand("spricht")
            self.stimme.sprich(satz)

    # PATCH-MARKE: telefon-linux-17-oktober
    _ENDE_SAETZE = {"aufgelegt": "Aufgelegt.", "besetzt": "Besetzt.",
                    "nicht_erreichbar": "Nicht erreichbar."}

    def _telefon_ende_merken(self, info):
        """Das Ende als kurzer Satz; gesprochen wird er in
        _telefon_beendet, nachdem das Weckwort wieder bereit ist."""
        self._telefon_ende_satz = self._ENDE_SAETZE.get(
            (info or {}).get("ende"), "Aufgelegt.")

    def _telefon_ruft(self):
        """Bei der Gegenseite klingelt es."""
        self._anrufknopf.setze_lage("ruft")
        self.zustand("spricht")
        self.stimme.sprich("Es klingelt.")

    def _telefon_nicht_erreichbar(self):
        """Der Dienst ist nach drei Versuchen nicht wieder da: einmal
        sagen, nichts mehr."""
        self.zustand("spricht")
        self.stimme.sprich("Das Telefon ist gerade nicht erreichbar.")

    def _telefon_bereit(self):
        """Eine Entscheidung fuer alle Wege: Telefonie an, pjsua2 da,
        Dienst verbunden und bei der Fritzbox angemeldet."""
        try:
            import assi_anruf as _A
            return bool(self._telefon_an() and _A.pjsua2_da()
                        and self.telefon.ist_bereit())
        except Exception:
            return False

    # PATCH-MARKE: alarme-17-oktober
    def _alarm_bearbeiten(self, text):
        """Ein Zeitbefehl. Gibt True zurueck, wenn er behandelt wurde.
        Jede Behandlung endet mit einem gesprochenen Satz."""
        import assi_alarme as ALARME
        try:
            if self._alarm_dialog.offen:
                self._alarm_antwort(self._alarm_dialog.antwort(text))
                return True
            auftrag = ALARME.analysiere(text)
            if auftrag is None:
                return False
            if auftrag["art"] == "stopp":
                if self.alarme.klingelt_gerade():
                    self.alarme.stopp()
                    self.zustand("spricht")
                    self.stimme.sprich("Alarm beendet.")
                    return True
                return False         # kein Alarm: die uebrigen Wege
            self._alarm_antwort(self._alarm_dialog.starten(text))
        except Exception as fehler:
            import assi_alarme as ALARME
            log("Alarm: %s" % ALARME.fehler_ort(fehler), "error")
            self.zustand("spricht")
            self.stimme.sprich(ALARME.PROGRAMMFEHLER_SATZ)
        return True

    def _alarm_antwort(self, antwort):
        if antwort.termine:
            self.zustand("spricht")
            self.stimme.sprich("Einen Moment, ich sehe im Kalender nach.")
            threading.Thread(target=self._alarm_termine_lauf,
                             args=(antwort.termine,), daemon=True).start()
            return
        if getattr(antwort, "auto", False):
            self._auto_alarme_anstossen()
        if antwort.anker:
            # Ein Timer: Er laeuft erst ab dem Ende der Ansage "Ab jetzt."
            self._timer_anker_merken(antwort.anker)
        if antwort.sprich:
            self.zustand("spricht")
            self.stimme.sprich(antwort.sprich)
        if self._alarm_dialog.offen:
            # Die Antwort auf die Rueckfrage kommt ohne Weckwort.
            self._hatte_gespraech = True

    # PATCH-MARKE: timer-ab-jetzt-17-oktober
    def _timer_anker_merken(self, kennung):
        """Der Timer ist vorlaeufig gespeichert; verankert wird er beim
        naechsten Ende der Sprachausgabe (gesprochen), spaetestens nach
        25 Sekunden bleibt der vorlaeufige Wert (Dauer plus 20 s)."""
        if not hasattr(self, "_anker_offen"):
            self._anker_offen = []
        self._anker_offen.append(kennung)
        QTimer.singleShot(25000,
                          lambda k=kennung: self._timer_anker_ablauf(k))

    def _timer_verankern(self):
        """Am Ende der Ansage: jeder offene Timer laeuft ab jetzt genau,
        dazu ein kurzer Startton (einmal)."""
        offen = getattr(self, "_anker_offen", None)
        if not offen:
            return
        self._anker_offen = []
        import assi_alarme as ALARME
        geklappt = False
        for kennung in offen:
            try:
                if ALARME.verankern(kennung):
                    geklappt = True
            except Exception as fehler:
                log("Timer verankern: %s" % type(fehler).__name__, "error")
        if geklappt:
            self._timer_startton()

    def _timer_startton(self):
        """Ein kurzer, angenehmer Ton ueber die Ausgabe der Assistenz; der
        Mikrofonstart wartet auf die Stille danach (Schutzzeit)."""
        if _pause_aktiv(self):
            return
        try:
            import assi_einstellungen as _E
            if not _E.quittungston_an():
                return
            DIENST.weiter()
            _ton(784, 180)
        except Exception as fehler:
            log("Startton: %s" % type(fehler).__name__, "warning")

    def _timer_anker_ablauf(self, kennung):
        """25 Sekunden ohne Ende der Ansage: Der vorlaeufige Wert bleibt."""
        offen = getattr(self, "_anker_offen", [])
        if kennung not in offen:
            return
        offen.remove(kennung)
        import assi_alarme as ALARME
        try:
            if ALARME.anker_entfernen(kennung):
                log("Timer nicht neu verankert")
        except Exception as fehler:
            log("Timer-Anker: %s" % type(fehler).__name__, "error")

    def _alarm_termine_lauf(self, auftrag):
        """Im Hintergrundfaden (der Kalender braucht das Netz): Der
        Satz kommt per Signal in den Hauptfaden."""
        import assi_alarme as ALARME
        wahl = None
        try:
            satz, wahl = ALARME.termin_alarme_voll(auftrag)
        except Exception as fehler:
            log("Termin-Alarme: %s" % ALARME.fehler_ort(fehler), "error")
            satz = ALARME.PROGRAMMFEHLER_SATZ
        if wahl:
            self._alarm_wahl.emit(wahl["auftrag"], wahl["kandidaten"], satz)
        else:
            self._alarm_ergebnis.emit(satz)

    def _alarm_wahl_sagen(self, auftrag, kandidaten, satz):
        """Welcher Termin? Ein Satz Rueckfrage; die Antwort kommt ohne
        Weckwort und geht an den Alarm-Dialog."""
        self._alarm_dialog.wahl_setzen(auftrag, kandidaten)
        self._hatte_gespraech = True
        self.zustand("spricht")
        self.stimme.sprich(satz)

    # PATCH-MARKE: auto-alarme-17-oktober
    def _auto_alarme_anstossen(self):
        """Gleicht die automatischen Alarme ab: Der Kalender wird im
        Hintergrund geholt, nie im Hauptfaden."""
        import assi_einstellungen as _E
        if self._auto_laeuft:
            return
        try:
            if not _E.auto_alarme_an():
                return
        except Exception:
            return
        self._auto_laeuft = True
        threading.Thread(target=self._auto_alarme_lauf,
                         daemon=True).start()

    def _auto_alarme_lauf(self):
        import assi_alarme as ALARME
        try:
            abruf = ALARME.auto_termine_holen()
        except Exception as fehler:
            log("Auto-Alarme: %s" % ALARME.fehler_ort(fehler), "error")
            abruf = {"liste": [], "fehler": "Fehler", "vollstaendig": False,
                     "hinweise": [], "programmfehler": True}
        self._auto_fertig.emit(abruf)

    def _auto_alarme_anwenden(self, abruf):
        """Im Hauptfaden: nur Dateizugriff, dazu die Ansage (einmal je
        Abgleich, nur bei Neuem; ein Ausfall hoechstens einmal pro
        Stunde)."""
        import time as _t
        import assi_alarme as ALARME
        import assi_einstellungen as _E
        self._auto_laeuft = False
        try:
            an = _E.auto_alarme_an()
            ergebnis = ALARME.auto_anwenden(abruf, an=an)
            saetze = []
            if self._auto_offene_ansage:
                saetze.append(self._auto_offene_ansage)
                self._auto_offene_ansage = ""
            neu = ALARME.auto_satz(ergebnis)
            if neu:
                saetze.append(neu)
            if ergebnis.get("fehler"):
                jetzt = _t.time()
                if jetzt - self._auto_fehler_um >= \
                        ALARME.AUTO_FEHLER_PAUSE_SEK:
                    self._auto_fehler_um = jetzt
                    if abruf and abruf.get("programmfehler"):
                        saetze.append(ALARME.PROGRAMMFEHLER_SATZ)
                    else:
                        saetze.append(ALARME.auto_fehler_satz(
                            ergebnis["fehler"]))
            elif abruf:
                self._auto_fehler_um = 0.0
            if abruf:
                saetze += [h for h in abruf.get("hinweise", [])
                           if h not in saetze]
            if not saetze:
                return
            satz = " ".join(saetze)
            if (getattr(self, "_telefon_laeuft", False)
                    or self.stimme.beschaeftigt()
                    or self._rueckfrage_offen()
                    or self.alarme.klingelt_gerade()):
                # Nicht dazwischenreden: beim naechsten Abgleich sagen.
                self._auto_offene_ansage = satz
                return
            self.zustand("spricht")
            self.stimme.sprich(satz)
        except Exception as fehler:
            log("Auto-Alarme: %s" % ALARME.fehler_ort(fehler), "error")

    def _alarm_sagen(self, satz):
        self.zustand("spricht")
        import assi_alarme as ALARME
        self.stimme.sprich(satz or ALARME.PROGRAMMFEHLER_SATZ)

    def _alarm_toene(self):
        """Drei laute Toene vor der Ansage."""
        if _pause_aktiv(self):
            return
        try:
            DIENST.weiter()
            for hoehe in (880, 1100, 880):
                _ton(hoehe, 220)
        except Exception as fehler:
            log("Alarmton: %s" % type(fehler).__name__, "warning")

    def _alarm_klingelt(self, text):
        """Ein Alarm klingelt (und alle 20 Sekunden wieder): Ton,
        Ansage und der gelbe Stopp-Knopf."""
        if _pause_aktiv(self):
            return
        self._alarm_toene()
        self.zustand("spricht")
        self.stimme.sprich(text)
        try:
            self._anrufknopf.setze_alarm(text)
        except Exception as fehler:
            log("Stopp-Knopf: %s" % type(fehler).__name__, "warning")

    def _alarm_gestoppt(self):
        if _pause_aktiv(self):
            return
        try:
            self._anrufknopf.setze_alarm("")
        except Exception:
            pass
        self._ausgabe_stoppen("Alarm gestoppt.")

    def _alarm_unbestaetigt(self):
        try:
            self._anrufknopf.setze_alarm("")
        except Exception:
            pass
        self.zustand("spricht")
        self.stimme.sprich("Alarm beendet, nicht bestätigt.")

    def _alarm_nachgemeldet(self, text):
        self.zustand("spricht")
        self.stimme.sprich(text)

    def _anruf_kachel_sichtbar(self):
        """Steht der Auflegen- oder Annehmen-Knopf wirklich sichtbar im
        vorderen Hauptfenster? Genau dann braucht es den schwebenden
        Knopf und die Tafel nicht."""
        try:
            feld = getattr(self, "telefonfeld", None)
            if feld is None or not feld.lage:
                return False
            if not (self.isVisible() and self.isActiveWindow()
                    and not self.isMinimized()):
                return False
            knopf = (feld.knopf_annehmen if feld.lage == "klingelt"
                     else feld.knopf_auflegen)
            return bool(knopf.isVisible() and knopf.width() >= 120
                        and knopf.height() >= 120)
        except Exception:
            return False

    def _hauptfenster_aktiv(self):
        """Steht der Knopf der Anrufkachel sichtbar im vorderen
        Hauptfenster? Dann reicht die rote Kachel, der grosse Anruf-Knopf
        bleibt weg.

        PATCH-MARKE: auflegen-knopf-08-dezember
        Vorher genuegte ein aktives Fenster - auch wenn die Kachel
        darin unsichtbar war. Jetzt zaehlt, dass der Knopf wirklich da
        ist; sonst erscheint der schwebende."""
        try:
            feld = getattr(self, "telefonfeld", None)
            if feld is not None and feld.lage:
                return self._anruf_kachel_sichtbar()
            return bool(self.isVisible() and self.isActiveWindow()
                        and not self.isMinimized())
        except Exception:
            return False

    def _knopf_geklickt(self, aktion):
        """Bedienung aus dem Anruffenster oder vom Alarm-Stopp."""
        log("Anruf-Knopf geklickt: %s" % aktion)
        if aktion == "auflegen":
            if (getattr(self, "_notruf_laeuft", False) or _kette_laeuft(self)):
                self._notruf_abbrechen()
            elif getattr(self.telefon, "es_klingelt", False):
                self._telefon_ablehnen()
            else:
                self._telefon_auflegen()
        elif aktion == "abbrechen":
            self._notruf_abbrechen()
        elif aktion == "ablehnen":
            self._telefon_ablehnen()
        elif aktion == "annehmen":
            self._telefon_annehmen()
        elif aktion == "stopp":
            self.alarme.stopp()

    def _knopf_hinweis(self):
        """Faellt der grosse Anruf-Knopf weg (Hilfsprozess startet nicht),
        sagt die Assistenz einmal pro Anruf, wie aufgelegt wird."""
        if getattr(self._anrufknopf, "verfuegbar", True) \
                or self._knopf_hinweis_gesagt:
            return ""
        self._knopf_hinweis_gesagt = True
        return " Auflegen mit Escape im Fenster der Assistenz."

    def _telefon_startbar(self):
        """Kann der Dienst (neu) gestartet werden: Telefonie an und
        pjsua2 da. Das ist die Frage des Anrufdialogs; ob er jetzt
        angemeldet ist, klaert _anzeige_wunsch."""
        try:
            import assi_anruf as _A
            return bool(self._telefon_an() and _A.pjsua2_da())
        except Exception:
            return False

    def _telefon_neustart_sagen(self):
        self.zustand("spricht")
        self.stimme.sprich("Das Telefon startet neu.")

    def _telefon_bereit_ergebnis(self, ok):
        """Der Neustart vor dem Anruf ist durch: weiterwaehlen oder
        sagen, dass es nicht geht."""
        wartet, self._anruf_wartet = self._anruf_wartet, None
        if not ok or wartet is None:
            if wartet is not None:
                self.zustand("spricht")
                self.stimme.sprich(
                    "Das Telefon ist gerade nicht erreichbar.")
            return
        nummer, name = wartet
        self._anzeige_wunsch(("anrufen", nummer, name))

    def _anruf_modus(self):
        """Der Anrufmodus (assi_anrufmodus): beim ersten Gebrauch aus
        den Widgets des Fensters gebaut."""
        if self._anrufmodus is None:
            import assi_anrufmodus as _AM
            namen = ("dashboard", "heute_kachel", "anruf_kachel",
                     "buch_kachel", "uhr_anzeige", "liste", "lbl_antwort",
                     "btn_wecken", "btn_einst", "btn_ende")
            self._anrufmodus = _AM.Anrufmodus(
                [getattr(self, n, None) for n in namen])
        return self._anrufmodus

    def _telefon_da(self):
        """Telefonkacheln zeigen, Ring und Timer weg."""
        knopf = self._anrufknopf
        if (self.telefonfeld.lage in ("waehlt", "gespraech", "klingelt")
                and knopf.verfuegbar):
            self.telefonfeld.hide()
            self._grossanzeige.verbergen()
            return
        log("Telefonkacheln sichtbar")
        self.ring.hide()
        self.timerfeld.hide()
        self.telefonfeld.show()
        # PATCH-MARKE: ein-auflegen-knopf-17-oktober
        # Waehrend eines Anrufs nur die Telefonkacheln und die
        # Zustandszeile: Kein Dashboard, das sich ueberlappt.
        try:
            self._anruf_modus().an()
            self.telefonfeld.raise_()
        except Exception as fehler:
            log("Anrufmodus an: %s" % type(fehler).__name__, "error")

    def _telefon_weg(self):
        """Zurueck zu dem, was vorher in der Mitte war."""
        log("Telefonkacheln weg")
        self.telefonfeld.hide()
        try:
            self._anruf_modus().aus()
        except Exception as fehler:
            log("Anrufmodus aus: %s" % type(fehler).__name__, "error")
        if self.timerfeld.findChildren(object) and \
                self.timerfeld.layout() is not None and \
                self.timerfeld.layout().count() > 0:
            self.timerfeld.show()
        else:
            self.ring.show()

    def _timer_da(self):
        """Timer laufen: Feld zeigen, Ring weg."""
        self.ring.hide()
        self.timerfeld.show()

    def _timer_weg(self):
        """Kein Timer mehr: Feld weg, Ring zurueck."""
        self.timerfeld.hide()
        self.ring.show()

    # ------------------------------------------------ Rueckmeldung

    def _rueckmeldung_anwenden(self):
        """Liest Rahmen und grosse Anzeige aus den Einstellungen und
        wendet sie sofort an - beim Start und nach jedem Speichern."""
        try:
            import assi_einstellungen as _EINST
            self._randanzeige.freigeben(_EINST.rahmen_an())
            self._randanzeige.breite_setzen(_EINST.rahmen_breite())
            self._welle.freigeben(_EINST.welle_an())
            self._grossanzeige.freigeben(_EINST.grossanzeige_an())
            self._wetterschaubild.freigeben(_EINST.schaubilder_an())
            # PATCH-MARKE: ereignis-waechter-17-oktober
            if getattr(self, "_waechter_frei", False):
                import assi_waechter as _WAECHTER
                _WAECHTER.anwenden(_EINST.ereignis_waechter_an())
        except Exception as fehler:
            log("Rueckmeldung anwenden: %s" % fehler, "error")

    def _zustand_wache(self):
        """Letzte Sicherung gegen einen haengenden Rahmen.

        Steht denkt oder netz seit einer Minute ohne Aenderung,
        ist irgendwo ein Weg ohne Rueckmeldung geblieben - der
        eigentliche Fehler gehoert dort behoben, aber der Benutzer soll
        auch dann nicht auf einen fuer immer gefaerbten Rand
        starren."""
        if self._zustand not in ("denkt", "netz"):
            return
        import time as _zeit
        seit = _zeit.time() - getattr(self, "_zustand_seit", 0.0)
        if seit < 60:
            return
        log("Zustandswache: '%s' stand %.0f Sekunden ohne "
            "Fortschritt, Rahmen wird zurueckgesetzt."
            % (self._zustand, seit), "warning")
        self._denker = None
        self.zustand("schlaeft")
        self._lauschen_starten()

    def _nachfrage_sekunden(self):
        """Wie lange das Nachfrage-Fenster nach einer Antwort
        offenbleibt. Null heisst: gar nicht, sofort zurueck zum
        Weckwort. Wird bei jedem Gebrauch frisch gelesen, damit eine
        Aenderung in den Einstellungen sofort gilt."""
        if _gespraech_an(self):
            return int(self._gespraech.stille_sek)
        try:
            import assi_einstellungen as _EINST
            return _EINST.nachfrage_sekunden()
        except Exception:
            return 20

    def _nachfrage_ton_an(self):
        try:
            import assi_einstellungen as _EINST
            return _EINST.nachfrage_ton_an()
        except Exception:
            return True

    def _nachfragen_sprachbefehl(self, klein_tel):
        soll_an = "aus" not in klein_tel
        import assi_einstellungen as _EINST
        sekunden = _EINST.nachfrage_sekunden() or _EINST.nachfrage_sekunden({})
        _EINST.setze_rueckmeldung(nachfrage_sekunden=sekunden if soll_an else 0)
        self.stimme.sprich(
            "Nachfragen sind %s." % ("an" if soll_an else "aus"))

    def _quittungston_sprachbefehl(self, klein_tel):
        soll_an = "aus" not in klein_tel
        import assi_einstellungen as _EINST
        _EINST.setze_rueckmeldung(quittungston=soll_an)
        self.stimme.sprich(
            "Quittungston ist %s." % ("an" if soll_an else "aus"))

    def _verstanden_signal_sprachbefehl(self, klein_tel):
        soll_an = "aus" not in klein_tel
        import assi_einstellungen as _EINST
        _EINST.setze_rueckmeldung(verstanden_signal=soll_an)
        self.stimme.sprich(
            "Verstanden-Signal ist %s." % ("an" if soll_an else "aus"))

    def _grossanzeige_aktualisieren(self):
        """Einmal je Sekunde: zeigt Anruf vor Timer vor gar nichts."""
        feld = getattr(self, "telefonfeld", None)
        # PATCH-MARKE: grossanzeige-08-dezember
        # Anrufe erscheinen nur noch gross, wenn der Schalter "Grosse
        # Anzeige bei Anrufen" an ist (Vorgabe aus).
        knopf = getattr(self, "_anrufknopf", None)
        if (knopf is not None and knopf.verfuegbar
                and (knopf.lage or knopf.notruf)):
            self._grossanzeige.verbergen()
            return
        if feld is not None and feld.lage and self._grossanzeige_anrufe():
            # PATCH-MARKE: auflegen-knopf-08-dezember
            # Die Tafel in der Bildschirmmitte darf den Auflegen-Knopf
            # nie verdecken: Steht das Telefonfeld im vorderen Fenster,
            # zeigt es Name und Zustand selbst.
            if self._anruf_kachel_sichtbar():
                self._grossanzeige.verbergen()
                return
            self._grossanzeige.zeigen(self._telefon_anzeige_text(feld),
                                      "anruf")
            return
        offen = sorted(ZEIT.laufende_timer(),
                       key=lambda e: e.get("faellig", ""))
        # PATCH-MARKE: timeranzeige-08-dezember
        # Klingelt ein Timer, zeigt die Tafel "Timer abgelaufen" ganz
        # vorn, solange der Alarm laeuft. In der letzten Minute kommt
        # sie auch zurueck, wenn sie ausgeblendet wurde.
        try:
            if self.alarme.klingelt_gerade():
                self._grossanzeige.zeigen("Timer abgelaufen", "timer",
                                          dringend=True)
                return
        except Exception:
            pass
        if offen:
            rest = self._timer_rest(offen[0])
            self._grossanzeige.zeigen(self._timer_anzeige_text(offen),
                                      "timer", dringend=rest <= 60)
            return
        self._grossanzeige.verbergen()

    def _timer_rest(self, eintrag):
        import datetime
        try:
            faellig = datetime.datetime.fromisoformat(eintrag["faellig"])
            return max(0, int((faellig - datetime.datetime.now())
                              .total_seconds()))
        except Exception:
            return 10 ** 6

    def _timer_zeigen_sprachbefehl(self):
        offen = ZEIT.laufende_timer()
        if not offen:
            self.stimme.sprich("Es läuft kein Timer.")
            return
        self._grossanzeige.einblenden()
        self._grossanzeige_aktualisieren()

    def _grossanzeige_anrufe(self):
        try:
            import assi_einstellungen as _EINST
            return _EINST.grossanzeige_anrufe_an()
        except Exception:
            return False

    def _telefon_anzeige_text(self, feld):
        if feld.lage == "klingelt":
            return "Anruf von\n%s" % feld.wer
        if feld.lage == "waehlt":
            return "Wählt\n%s" % feld.wer
        if feld.lage == "gespraech":
            return "Gespräch mit\n%s" % feld.wer
        return feld.wer or "Telefon"

    def _timer_anzeige_text(self, offen):
        import datetime
        # PATCH-MARKE: auflegen-knopf-08-dezember
        # TIMERBILD stand hier nie im Namensraum (nur lokal in __init__):
        # Jede Sekunde ein NameError, solange ein Timer lief.
        import assi_timerbild as TIMERBILD
        naechster = offen[0]
        try:
            faellig = datetime.datetime.fromisoformat(naechster["faellig"])
            rest = max(0, int((faellig - datetime.datetime.now())
                              .total_seconds()))
        except Exception:
            rest = 0
        text = TIMERBILD._zeittext(rest)
        if len(offen) > 1:
            return "Timer: noch %s\n(+%d weitere)" % (text, len(offen) - 1)
        return "Timer: noch %s" % text

    @staticmethod
    def _art_mit(art, rahmen=None, welle=None):
        """Die neue Anzeige-Art, wenn Rahmen oder Welle ein- oder
        ausgeschaltet wird (None = unveraendert)."""
        r = art in ("welle_rahmen", "nur_rahmen") if rahmen is None \
            else rahmen
        w = art in ("welle_rahmen", "nur_welle") if welle is None else welle
        return {(True, True): "welle_rahmen", (False, True): "nur_welle",
                (True, False): "nur_rahmen", (False, False): "aus"}[(r, w)]

    def _anzeige_setzen(self, art):
        import assi_einstellungen as _EINST
        _EINST.setze_rueckmeldung(anzeige_art=art,
                                  rahmen=art in ("welle_rahmen",
                                                 "nur_rahmen"))
        self._rueckmeldung_anwenden()

    def _rahmen_sprachbefehl(self, klein_tel):
        soll_an = "aus" not in klein_tel
        import assi_einstellungen as _EINST
        self._anzeige_setzen(Lisa._art_mit(_EINST.anzeige_art(),
                                           rahmen=soll_an))
        self.stimme.sprich("Rahmen ist %s." % ("an" if soll_an else "aus"))

    def _welle_sprachbefehl(self, klein_tel):
        soll_an = "aus" not in klein_tel
        import assi_einstellungen as _EINST
        self._anzeige_setzen(Lisa._art_mit(_EINST.anzeige_art(),
                                           welle=soll_an))
        self.stimme.sprich("Welle ist %s." % ("an" if soll_an else "aus"))

    def _grossanzeige_sprachbefehl(self, klein_tel):
        soll_an = "aus" not in klein_tel
        import assi_einstellungen as _EINST
        _EINST.setze_rueckmeldung(grossanzeige=soll_an)
        self._grossanzeige.freigeben(soll_an)
        self.stimme.sprich(
            "Große Anzeige ist %s." % ("an" if soll_an else "aus"))

    def _schaubilder_sprachbefehl(self, klein_tel):
        soll_an = "aus" not in klein_tel
        import assi_einstellungen as _EINST
        _EINST.setze_rueckmeldung(schaubilder=soll_an)
        self._wetterschaubild.freigeben(soll_an)
        self.stimme.sprich(
            "Schaubilder sind %s." % ("an" if soll_an else "aus"))

    def _fuehrer_geantwortet(self, antwort):
        denker = self.sender()
        self._geantwortet(denker.text, antwort, denker.kontakt_rueckfrage)

    def _geantwortet(self, frage, antwort, kontakt_rueckfrage=None,
                     *, kontakt_lokal=False):
        self._zwischenruf_stoppen()
        self._denker = None
        if _pause_aktiv(self):
            return
        # PATCH-MARKE nicht-gemeint-15-august
        # Der Satz ging nicht an sie. Kein Wort, kein Eintrag im
        # Verlauf, zurueck ans Weckwort. Wer weiter mithoerte,
        # koennte beim naechsten Satz erneut falsch entscheiden -
        # genau die Schleife, die stoert.
        if not kontakt_lokal and "NICHT_GEMEINT" in (antwort or "").upper():
            log("Satz war nicht an sie gerichtet, sie schweigt.")
            self._ohne_weckwort = False
            self._hatte_gespraech = False
            self._verlauf_verwerfen = True
            try:
                self._nachlauf.stop()
            except Exception:
                pass
            self._im_nachlauf = False
            self.zustand("schlaeft")
            QTimer.singleShot(200, self._lauschen_starten)
            return
        # PATCH-MARKE: einzige-anrufantwort-17-oktober
        # Hat assi_anruf den Wunsch uebernommen, sagt das Sprachmodell
        # nichts mehr; und ein Satz, der einen Anruf nur behauptet,
        # wird nie gesprochen.
        import assi_anruf as _ANRUF_A
        if getattr(self, "_anruf_fuehrer_stumm", False):
            self._anruf_fuehrer_stumm = False
            log("Antwort des Sprachmodells zum Anruf unterdrueckt.")
            return
        if not kontakt_lokal and _ANRUF_A.behauptet_anruf(antwort):
            # Aussagen ueber Anrufe kommen nur vom System, nie frei vom
            # Sprachmodell (weder "ich rufe an" noch "ich habe nicht
            # angerufen").
            log("Antwort zum Anruf vom Sprachmodell ersetzt.")
            antwort = ("Dazu habe ich nichts gewählt. Sag zum Beispiel: "
                       "Ruf mein Handy an.")
        self.lbl_antwort.setText(antwort)
        melde(self.lbl_antwort, antwort)
        # Grosszuegig mitschreiben. Bei zweihundert Zeichen war die
        # Antwort im Log abgeschnitten, sobald es interessant wurde -
        # und wer eine merkwuerdige Zahl nachpruefen will, findet sie
        # dann nicht mehr.
        log("Antwort: %s" % antwort[:1200])
        self.uhr.merke("Antwort vom Kopf erhalten")
        # Der Gespraechsfuehrer fuehrt seinen Verlauf
        # selbst, im neuen Format und mit den
        # Werkzeugergebnissen darin. Hier im alten Format
        # anzuhaengen wuerde ihn nur verunreinigen -
        # Eintraege ohne rolle werden beim Bauen der
        # Anfrage stillschweigend uebersprungen.
        if kontakt_lokal:
            from assi_denker import zug_modell, zug_nutzer

            if frage:
                self._verlauf.append(zug_nutzer(frage))
            self._verlauf.append(zug_modell(antwort))
            self._verlauf = self._verlauf[-24:]
        elif isinstance(self._denker, Fuehrer) or getattr(
                self, "_verlauf_vom_fuehrer", False):
            pass
        else:
            self._verlauf.append({"role": "user",
                                  "content": frage})
            self._verlauf.append({"role": "assistant",
                                  "content": antwort})
            self._verlauf = self._verlauf[-24:]
        # Jetzt erst das Bild, gleichzeitig mit dem Wort.
        wartet = getattr(self, "_wetter_wartet", None)
        if wartet is not None:
            self._wetter_wartet = None
            self._wetter_zeigen(*wartet)
        # PATCH-MARKE: anzeige-spricht-14-oktober
        # Fehlte hier: Nach einem Werkzeugruf (nachrichten, wetter,
        # suchen) stand die Anzeige auf netz, und blieb es auch
        # waehrend der ganzen - womoeglich mehrteiligen - Antwort.
        # Am 14.10.2026 stand sie deshalb 67 Sekunden auf netz,
        # waehrend Katja laengst sprach.
        self.zustand("spricht")
        self._kontakt_rueckfrage = kontakt_rueckfrage
        if kontakt_rueckfrage == "name" and not kontakt_lokal:
            self._kontakt_name_nachfragen = 0
        # Der Alarmdialog steuert sein eigenes Nachfrageverhalten.
        self._antwort_rueckfrage = (
            not kontakt_rueckfrage
            and not getattr(getattr(self, "_alarm_dialog", None), "offen", False)
            and _wartet_auf_eingabe(antwort))
        if kontakt_rueckfrage or self._antwort_rueckfrage:
            self._hatte_gespraech = True
        self.stimme.sprich(antwort)

    def _denkfehler(self, text):
        self._zwischenruf_stoppen()
        self._denker = None
        if _pause_aktiv(self):
            return
        self.lbl_antwort.setText(text)
        melde(self.lbl_antwort, text)
        log("Kopf: %s" % text, "error")
        self.zustand("fehler")
        self.stimme.sprich(text)

    # ------------------------------------------------------ Einmessen
    # PATCH-MARKE einstellungen-f4
    def _kachel_lesen(self, text):
        """Eine Kachel wurde gehalten und soll vorgelesen werden.

        PATCH-MARKE: vorlesen-anbinden-12-august
        Abschaltbar in den Einstellungen unter vorlesen - auch ein
        Sehender kann es brauchen, und dann muss es auch
        abzustellen sein."""
        try:
            import assi_einstellungen as EINST
            if not EINST.vorlesen():
                return
        except Exception:
            # Im Zweifel vorlesen. Wer darauf angewiesen ist,
            # steht sonst vor einer stummen Oberflaeche.
            pass
        if not text:
            return
        self.zustand("spricht")
        self.stimme.sprich(text)

    def _kalender_zeigen(self):
        """Das Monatsblatt ueber das Dashboard legen.

        PATCH-MARKE: kalender-oeffnen-13-august
        Beim ersten Mal gebaut, danach behalten. Jedes Oeffnen
        holt die Termine frisch - wer nebenbei am Handy etwas
        eintraegt, soll es hier sehen."""
        if getattr(self, "_kalenderblatt", None) is None:
            try:
                import assi_kalenderbild as KALENDERBILD
                blatt = KALENDERBILD.Monatsblatt()
                blatt.zurueck.connect(self._kalender_zu)
                blatt.sagen.connect(self._seite_sagt)
                if hasattr(blatt, "sagen_stopp"):
                    blatt.sagen_stopp.connect(self._seite_sagt_stopp)
                self.dashboard.ueberlagern(blatt)
                self._kalenderblatt = blatt
            except Exception as fehler:
                log("Kalenderblatt: %s" % fehler, "error")
                self.stimme.sprich("Der Kalender lässt sich "
                                   "gerade nicht öffnen.")
                return
        else:
            try:
                self._kalenderblatt.laden()
            except Exception as fehler:
                log("Kalender laden: %s" % fehler, "error")

        blatt = self._kalenderblatt
        # In Anteilen der Flaeche, nicht in Pixeln: bei kleinem
        # Fenster klein, bei grossem gross.
        blatt.setFixedSize(
            max(360, int(self.dashboard.width() * 0.82)),
            max(260, int(self.dashboard.height() * 0.86)))
        blatt.skalieren(
            max(0.6, min(2.6, self.dashboard.width() / 1180.0)))
        blatt.show()
        blatt.raise_()
        blatt.setFocus(Qt.OtherFocusReason)
        self.stimme.sprich("Der Kalender ist offen.")

    def _postfach_zeigen(self):
        """Die Post als Liste ueber das Dashboard legen.

        Beim ersten Mal gebaut, danach behalten. Jedes Oeffnen
        holt frisch - wer nebenbei am Handy etwas liest, soll
        es hier sehen."""
        if getattr(self, "_postfeld", None) is None:
            try:
                import assi_postfeld as POSTFELD
                feld = POSTFELD.PostFeld(self.dashboard)
                feld.gewaehlt.connect(self._post_vorlesen)
                # PATCH-MARKE postfach-zurueck
                feld.zurueck.connect(self._postfach_zu)
                self.dashboard.ueberlagern(feld)
                self._postfeld = feld
            except Exception as fehler:
                log("Postfeld: %s" % fehler, "error")
                self.stimme.sprich("Das Postfach lässt sich "
                                   "gerade nicht öffnen.")
                return

        feld = self._postfeld
        feld.setFixedSize(
            max(360, int(self.dashboard.width() * 0.82)),
            max(260, int(self.dashboard.height() * 0.86)))
        feld.leer_zeigen("Hole die Post")
        feld.show()
        feld.raise_()

        self.stimme.sprich("Ich sehe im Postfach nach.")
        self._post_holen()

    def _agenten_zeigen(self):
        """Die Agentenverwaltung ueber das Dashboard legen.

        EINBAU-KENNUNG agentenverwaltung
        Beim ersten Mal gebaut, danach behalten und bei jedem
        Oeffnen neu aus agenten.json geladen - wer nebenbei per
        Hand in der Datei nachgesehen hat, soll den Stand sehen."""
        if getattr(self, "_agentenfeld", None) is None:
            try:
                import assi_agentenbild as AGENTENBILD
                feld = AGENTENBILD.Agentenverwaltung()
                feld.zurueck.connect(self._agenten_zu)
                feld.sagen.connect(self._seite_sagt)
                if hasattr(feld, "sagen_stopp"):
                    feld.sagen_stopp.connect(self._seite_sagt_stopp)
                self.dashboard.ueberlagern(feld)
                self._agentenfeld = feld
            except Exception as fehler:
                log("Agentenverwaltung: %s" % fehler, "error")
                self.stimme.sprich("Die Agentenverwaltung lässt "
                                   "sich gerade nicht öffnen.")
                return
        else:
            try:
                self._agentenfeld.laden()
            except Exception as fehler:
                log("Agentenprofile laden: %s" % fehler, "error")

        feld = self._agentenfeld
        feld.setFixedSize(
            max(360, int(self.dashboard.width() * 0.82)),
            max(260, int(self.dashboard.height() * 0.86)))
        feld.skalieren(
            max(0.6, min(2.6, self.dashboard.width() / 1180.0)))
        feld.show()
        feld.raise_()
        feld.setFocus(Qt.OtherFocusReason)
        self.stimme.sprich("Die Agentenverwaltung ist offen.")

    def _agenten_zu(self):
        """Die Agentenverwaltung wieder wegnehmen."""
        feld = getattr(self, "_agentenfeld", None)
        if feld is not None:
            feld.hide()
        self.dashboard.setFocus(Qt.OtherFocusReason)

    def _post_holen(self):
        """Die Nachrichten nebenher holen.

        Ein IMAP-Abgleich dauert Sekunden. Im Hauptfaden stuende
        das Fenster so lange still."""
        import threading

        def arbeit():
            try:
                import assi_mail as POST
                if not POST.eingerichtet():
                    self._post_fertig.emit([], "kein Konto")
                    return
                POST.abgleichen()
                zeilen, fehler = POST.liste(nur_ungelesen=False,
                                            hoechstens=8)
                self._post_fertig.emit(list(zeilen or []),
                                       str(fehler or ""))
            except Exception as fehler:
                log("Postfach holen: %s" % fehler, "error")
                self._post_fertig.emit([], str(fehler))

        threading.Thread(target=arbeit, daemon=True).start()

    def _post_gekommen(self, zeilen, fehler):
        """Im Hauptfaden: die geholten Nachrichten anzeigen."""
        feld = getattr(self, "_postfeld", None)
        if feld is None or not feld.isVisible():
            return

        # PATCH-MARKE postfach-kurz
        if fehler == "kein Konto":
            feld.leer_zeigen("Kein Postfach")
            self._post_kurz_zeigen()
            self.stimme.sprich("Es ist kein Postfach hinterlegt. "
                               "Du kannst es in den Einstellungen "
                               "eintragen.")
            return

        if fehler:
            feld.leer_zeigen("Geht gerade nicht")
            self._post_kurz_zeigen()
            self.stimme.sprich("Ich komme gerade nicht an das "
                               "Postfach heran.")
            return

        self._postliste = list(zeilen)

        if not zeilen:
            feld.leer_zeigen("Keine Post")
            self._post_kurz_zeigen()
            self.stimme.sprich("Es liegt nichts im Postfach.")
            return

        # Echte Post: Ein noch laufender Zeitgeber darf das Feld
        # jetzt nicht mehr zuklappen.
        self._post_schild = None

        anzahl = feld.zeigen(zeilen)
        neue = sum(1 for z in zeilen if z.get("ungelesen", True))

        if feld.erste is not None:
            feld.erste.setFocus(Qt.OtherFocusReason)

        if neue:
            self.stimme.sprich("%d Nachrichten, davon %d ungelesen."
                               % (anzahl, neue))
        else:
            self.stimme.sprich("%d Nachrichten, alle gelesen."
                               % anzahl)

    def _post_vorlesen(self, kennung, wer):
        """Eine angeklickte Nachricht vorlesen."""
        import threading

        self.stimme.sprich("Ich hole die Nachricht von %s." % wer)

        def arbeit():
            try:
                import assi_mail as POST
                inhalt, fehler = POST.text(kennung)
                self._post_text.emit(str(inhalt or ""),
                                     str(fehler or ""), wer)
            except Exception as fehler:
                log("Post vorlesen: %s" % fehler, "error")
                self._post_text.emit("", str(fehler), wer)

        threading.Thread(target=arbeit, daemon=True).start()

    def _post_text_da(self, inhalt, fehler, wer):
        """Im Hauptfaden: den Text der Nachricht vorlesen."""
        if fehler or not inhalt.strip():
            self.stimme.sprich("Die Nachricht von %s lässt sich "
                               "nicht öffnen." % wer)
            return

        # Sehr lange Mails werden nicht am Stueck vorgelesen.
        # Wer zwoelf Minuten Newsletter hoert, kann nicht
        # dazwischenfragen.
        text = inhalt.strip()
        if len(text) > 2000:
            text = text[:2000].rstrip() + " ... Der Rest ist lang. "\
                   "Sag Bescheid, wenn du ihn hören willst."

        self.stimme.sprich("Von %s: %s" % (wer, text))

    def _post_kurz_zeigen(self, sekunden=3):
        """Ein Meldungsschild, das von selbst wieder geht.

        Die Marke haelt fest, wofuer der Zeitgeber gestellt
        wurde. Kommt in der Zwischenzeit echte Post herein, wird
        sie geloescht und der Zeitgeber laeuft ins Leere - sonst
        klappte er die frische Liste wieder zu."""
        import time

        marke = time.time()
        self._post_schild = marke

        def wegnehmen():
            if getattr(self, "_post_schild", None) != marke:
                return
            self._post_schild = None
            self._postfach_zu()

        QTimer.singleShot(int(sekunden * 1000), wegnehmen)

    def _postfach_zu(self):
        """Die Liste wieder wegnehmen."""
        feld = getattr(self, "_postfeld", None)
        if feld is not None:
            feld.hide()
        kachel = self.dashboard.kachel("nachrichten")
        if kachel is not None:
            kachel.setFocus(Qt.OtherFocusReason)

    def _kalender_zu(self):
        """Das Monatsblatt wieder wegnehmen."""
        blatt = getattr(self, "_kalenderblatt", None)
        if blatt is not None:
            blatt.hide()
        kachel = self.dashboard.kachel("kalender")
        if kachel is not None:
            kachel.setFocus(Qt.OtherFocusReason)

    def _telefon_an(self):
        """Ist die Telefonie eingeschaltet?

        PATCH-MARKE: telefon-abschaltbar-13-august
        Steht in einstellungen.json unter telefon, Schluessel
        aktiv. Fehlt der Wert, gilt an - wer nichts einstellt,
        soll nicht ploetzlich ohne Telefon dastehen."""
        try:
            import assi_einstellungen as _E
            wert = ((_E.lade_einstellungen() or {}).get("telefon")
                    or {}).get("aktiv")
            if wert is None:
                return True
            return bool(wert)
        except Exception:
            return True

    def _telefon_aus_sagen(self):
        """Sagt, warum gerade nicht telefoniert wird.

        Ein Wahlversuch, der nichts tut und nichts sagt, ist fuer
        einen blinden Nutzer das Schlimmste."""
        self.stimme.sprich(
            "Die Telefonie ist in den Einstellungen "
            "abgeschaltet.")

    def _schlafen_legen(self):
        """Der Kern wurde angeklickt: sofort schlafen.

        PATCH-MARKE: schlafen-legen-13-august
        Alles hoert auf - Sprachausgabe, Nachlauf, offenes
        Mikrofon. Danach wartet sie wieder auf das Weckwort."""
        # Waehrend der Notruffrist nicht. Ein Klick in die Mitte
        # darf keinen Notruf abbrechen, den jemand gerade
        # absichtlich ausgeloest hat - dafuer gibt es Stopp und
        # die rote Kachel.
        if getattr(self, "_notruf_laeuft", False):
            return

        try:
            self._nachlauf.stop()
        except Exception:
            pass
        self._im_nachlauf = False
        self._hatte_gespraech = False

        try:
            self.stimme.abbrechen()
        except Exception:
            pass

        try:
            self._lauschen_starten()
        except Exception as fehler:
            log("Schlafen legen: %s" % fehler, "error")
            self.zustand("schlaeft")

        # Kurz. Wer nicht sieht, dass der Kern golden geworden
        # ist, muss es hoeren - aber ein langer Satz waere hier
        # selbst wieder Laerm.
        try:
            self.stimme.sprich("Bin still.")
        except Exception:
            pass

    def _bereich_gewaehlt(self, schluessel):
        """Eine Kachel des Rasters wurde ausgeloest."""
        if schluessel == "stop":
            # Dasselbe wie Escape - nur sichtbar. Waehrend
            # der Notruffrist haelt er den Notruf an.
            if not self._notruf_abbrechen():
                self._abbrechen()
            return
        if schluessel == "zuhoeren":
            self._wecken()
            return
        if schluessel == "telefonbuch":
            self._kontakte_zeigen()
            return
        # PATCH-MARKE: kalender-oeffnen-13-august
        if schluessel == "kalender":
            self._kalender_zeigen()
            return
        # PATCH-MARKE postfach-oeffnen
        if schluessel == "nachrichten":
            self._postfach_zeigen()
            return
        if schluessel == "einstellungen":
            self._einstellungen_oeffnen()
            return
        if schluessel == "ablage":
            self._ordner_oeffnen(self._ablage_pfad(), "Die Ablage")
            return
        if schluessel == "downloads":
            self._ordner_oeffnen(
                os.path.join(os.path.expanduser("~"), "Downloads"),
                "Die Downloads")
            return
        # Gesperrte Kacheln kommen hier gar nicht erst an. Bleibt
        # trotzdem etwas uebrig, wird es gesagt statt verschluckt.
        self.zustand("spricht")
        self.stimme.sprich("Das ist noch nicht gebaut.")

    def _ablage_pfad(self):
        """Wohin der Assistent seine Notizen und PDFs legt."""
        try:
            import assi_werkzeug_datei as DATEI
        except Exception:
            DATEI = None
        for name in ("ablage_pfad", "ordner", "ablageordner"):
            holen = getattr(DATEI, name, None)
            if callable(holen):
                try:
                    pfad = holen()
                    if pfad:
                        return pfad
                except Exception:
                    continue
            elif isinstance(holen, str) and holen:
                return holen
        # Rueckfall auf den dokumentierten Ort: Dokumente unter dem
        # Namen des Assistenten.
        try:
            import assi_einstellungen as EINST
            name = EINST.name()
        except Exception:
            name = "Assistenz"
        return os.path.join(os.path.expanduser("~"), "Documents", name)

    def _ordner_oeffnen(self, pfad, wie):
        """Oeffnet einen Ordner im Explorer.

        Gesprochen quittiert: Ein Fenster, das hinter dem
        Hauptfenster aufgeht, bleibt sonst unbemerkt."""
        self.zustand("spricht")
        if not pfad or not os.path.isdir(pfad):
            log("Ordner fehlt: %s" % pfad, "error")
            self.stimme.sprich("%s gibt es noch nicht." % wie)
            return
        try:
            os.startfile(pfad)
        except Exception as fehler:
            log("Ordner oeffnen: %s" % fehler, "error")
            self.stimme.sprich("%s geht nicht auf." % wie)
            return
        self.stimme.sprich("%s ist offen." % wie)

    def _kontakte_zeigen(self):
        """Die Kachel wurde ausgeloest: Kontakte in die Mitte."""
        # Klingelt es gerade, gehoert die Mitte dem Telefon.
        feld = getattr(self, "telefonfeld", None)
        if feld is not None and feld.isVisible():
            self.zustand("spricht")
            self.stimme.sprich("Erst das Telefonat.")
            return

        anzahl = self.buchfeld.zeigen()
        self.ring.setVisible(False)
        if not anzahl:
            self.buchfeld.verbergen()
            self.ring.setVisible(True)
            self.zustand("spricht")
            self.stimme.sprich("Das Telefonbuch ist leer.")
            return
        self.zustand("spricht")
        self.stimme.sprich("Die Kontakte stehen da. "
                           "Tippe an, wen du anrufen willst.")

    def _kontakte_schliessen(self):
        self.buchfeld.verbergen()
        self.ring.setVisible(True)

    def _kontakt_waehlen(self, nummer, name):
        """Ein Kontakt wurde angetippt. Es wird sofort gewaehlt.

        Die rote Kachel zum Auflegen ist die Notbremse, falls es
        der falsche war."""
        self._kontakte_schliessen()

        telefon = getattr(self, "telefon", None)
        if telefon is None:
            self.zustand("spricht")
            self.stimme.sprich("Das Telefon ist nicht bereit.")
            return
        if telefon.im_gespraech:
            self.zustand("spricht")
            self.stimme.sprich("Es l\u00e4uft schon ein Gespr\u00e4ch.")
            return

        log("Anruf aus den Kontakten angefordert")
        self._gewaehlte_nummer = nummer
        self._anruf_nummer_dialog(name, nummer)

    def _buch_bearbeiten(self):
        """Aus dem Overlay heraus ins Telefonbuchfenster."""
        self._kontakte_schliessen()
        self._telefonbuch_oeffnen()

    def _telefonbuch_oeffnen(self):
        """F5: das Telefonbuchfenster zum Aendern.

        Gesprochen quittiert, nicht nur angezeigt: Ein Fenster,
        das sich hinter dem Hauptfenster oeffnet, bleibt ohne
        Blick auf den Bildschirm sonst unbemerkt."""
        fehler = _telefonbuch_starten()
        self.zustand("spricht")
        if fehler:
            log("Telefonbuchfenster: %s" % fehler, "error")
            self.stimme.sprich("Das Telefonbuch geht nicht auf.")
            return
        self.stimme.sprich("Das Telefonbuch ist offen.")

    def _einstellungen_oeffnen(self, *, ansagen=True):
        """F4 und der Knopf. Oeffnet die Einstellungen.

        Das Fenster laeuft als eigener Prozess. Der Assistent
        bleibt dabei wach und hoert weiter auf das Weckwort -
        wer die Einstellungen aendert, will nicht nebenbei sein
        Telefon verlieren.

        Gesprochen wird die Rueckmeldung, nicht nur angezeigt:
        Ein Fenster, das sich hinter dem Hauptfenster oeffnet,
        ist ohne Blick auf den Bildschirm sonst nicht zu
        bemerken."""
        # PATCH-MARKE: einstellungen-im-dashboard-13-august
        # Kein zweites Fenster mehr. Die Flaeche legt sich ueber
        # das Dashboard - dasselbe Bild, dieselben Rahmen, nur
        # ohne Prozessor in der Mitte.
        if self._einstellungsseite is None:
            try:
                import assi_einstellungsseite as SEITE
                seite = SEITE.Einstellungsseite(self)
                seite.einhaengen(self.dashboard)
                seite.sagen.connect(self._seite_sagt)
                if hasattr(seite, "sagen_stopp"):
                    seite.sagen_stopp.connect(self._seite_sagt_stopp)
                seite.probe.connect(self._seite_probe)
                seite.ja_nein_erwartet.connect(self._ja_nein_erwarten)
                seite.zurueck.connect(self._einstellungen_zu)
                # PATCH-MARKE: audio-bereich-14-oktober
                seite.mikrofon_test_angefordert.connect(
                    self._mikrofon_testen)
                seite.testsatz_angefordert.connect(self._audio_testsatz)
                # PATCH-MARKE: weckwort-test-17-oktober
                seite.weckwort_test_angefordert.connect(
                    self._weckwort_testen)
                # PATCH-MARKE: mikrofonbereich-17-oktober
                seite.mikrofon_finden_angefordert.connect(
                    self._mikrofon_finden)
                seite.mikrofon_gewechselt.connect(
                    self._mikrofon_gewechselt)
                seite.mikrofon_seite_offen.connect(
                    self._mikrofon_seite_offen)
                # PATCH-MARKE: weckwort-regler-17-oktober
                seite.weckwort_anzeige.connect(self._weckwort_anzeige)
                # PATCH-MARKE: stimmen-anlernen-17-oktober
                seite.anlernen_angefordert.connect(self._stimme_anlernen)
                seite.neu_lernen_angefordert.connect(
                    self._stimmen_neu_trainieren)
                # PATCH-MARKE: handy-koppeln-11-dezember
                seite.koppeln_angefordert.connect(self._handy_koppeln)
                seite.koppeln_antwort.connect(self._koppel_klick)
                # PATCH-MARKE: rueckmeldung-live-30-september
                # Rahmen und grosse Anzeige gelten sofort, nicht
                # erst nach einem Neustart.
                seite.gespeichert.connect(
                    lambda _schluessel: self._rueckmeldung_anwenden())
                # PATCH-MARKE: auto-alarme-17-oktober
                seite.gespeichert.connect(
                    lambda schluessel: self._auto_alarme_anstossen()
                    if schluessel == "e_kalender" else None)
                self._einstellungsseite = seite
            except Exception as fehler:
                log("Einstellungen: %s" % fehler, "error")
                self.stimme.sprich("Die Einstellungen lassen "
                                   "sich gerade nicht öffnen.")
                return

        # PATCH-MARKE: einstellungen-sichtbar-14-oktober
        # F4 und der Knopf riefen bisher nur noch die Flaeche ueber
        # das Dashboard, ohne das Hauptfenster selbst zu zeigen - im
        # Alltag ist das eine reine Tray-App ohne sichtbares Fenster.
        # Lisa sagte "offen", obwohl nichts zu sehen war. Jetzt
        # bringt diese Methode das Fenster selbst nach vorn, statt
        # sich auf den Aufrufer zu verlassen.
        schon_offen = self._einstellungsseite.ist_offen()
        self._fenster_zeigen()
        self._einstellungsseite.zeigen()

        sichtbar = self.isVisible() and not self.isMinimized()
        if not sichtbar:
            log("Einstellungen: Fenster bleibt unsichtbar "
                "(isVisible=%s, isMinimized=%s)."
                % (self.isVisible(), self.isMinimized()), "error")
            self.stimme.sprich(
                "Die Einstellungen konnten nicht angezeigt werden.")
            return

        # Nicht doppelt ansagen: weder innerhalb von zehn Sekunden
        # noch erneut, waehrend das Fenster ohnehin schon offen war.
        jetzt = self._zeit()
        zuletzt = self._einstellungen_angesagt_um
        if (not ansagen or schon_offen
                or (jetzt - zuletzt) < self.EINSTELLUNGEN_ANSAGE_ABSTAND):
            return
        self._einstellungen_angesagt_um = jetzt
        self.stimme.sprich("Die Einstellungen sind offen. "
                           "Zurück geht oben rechts.")

    def _seite_sagt_stopp(self):
        """Eine Einstellungsseite bewegt etwas (zum Beispiel den
        Weckwort-Regler): eine laufende Ansage bricht ab, damit sich
        nichts staut."""
        ANSAGE.abbrechen(self.stimme)

    def _fenster_zeigen(self):
        """Holt das (im Alltag versteckte) Hauptfenster sichtbar
        nach vorn.

        showMinimized() hinterlaesst unter Windows ein Fenster, das
        isVisible() zwar noch meldet, aber nur als Symbol in der
        Taskleiste liegt - show()/raise_() allein holt es von dort
        nicht zurueck, erst showNormal() hebt die Minimierung auf."""
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def _tray_einstellungen(self):
        """Taskleistensymbol (Linksklick oder Menuepunkt) und der
        Sprachbefehl "Einstellungen": das Fenster zeigen und die
        Einstellungen darin oeffnen.

        Das Fenster ist bis hierher verborgen - im Alltag gibt es
        kein sichtbares Fenster, nur das Taskleistensymbol."""
        self.show()
        self.activateWindow()
        self.raise_()
        self._einstellungen_oeffnen()

    # PATCH-MARKE: tray-linksklick-notbremse-14-oktober
    def _tray_links_geklickt(self):
        """Linksklick auf das Taskleistensymbol.

        Spricht Lisa gerade oder steht eine Ausgabe noch an, stoppt
        der Klick sie - wie die Notbremse - und oeffnet NICHT die
        Einstellungen. Der Benutzer klickte sonst am 14.10.2026 genau in
        eine laufende Antwort hinein und bekam beides zugleich: die
        Einstellungen und eine weiterredende Lisa. Ist sie still,
        bleibt es beim gewohnten Ziel."""
        if getattr(self, "_mikrofon_aus", False):
            Lisa._mikrofon_umschalten(self)
            return
        if self._ausgabe_stoppen(
                "Sprachausgabe per Linksklick auf das Taskleistensymbol "
                "gestoppt."):
            return
        self._tray_einstellungen()

    def _anzeige_einstellen(self):
        """Sprachbefehl "Anzeige einstellen": Fenster zeigen und
        direkt im Bereich Name und Anzeige landen, statt erst
        durch die Kacheln zu tabben."""
        self.show()
        self.activateWindow()
        self.raise_()
        self._einstellungen_oeffnen()
        if self._einstellungsseite is not None:
            self._einstellungsseite.oeffne_bereich("e_name")

    # PATCH-MARKE: mikrofonbereich-17-oktober
    def _openrouter_verbinden(self):
        """Sprachbefehl "verbinde mit OpenRouter": derselbe Ablauf
        wie der Knopf in den Einstellungen, Seite Anbieter."""
        self.show()
        self.activateWindow()
        self.raise_()
        self._einstellungen_oeffnen()
        if self._einstellungsseite is not None:
            self._einstellungsseite.openrouter_verbinden()

    # PATCH-MARKE: handy-koppeln-11-dezember
    def _handy_koppeln(self):
        """Sprachbefehl und Knopf "Handy koppeln": Das Ausloesen am PC
        ist die Zustimmung. Der PC sucht das Handy im Heimnetz und
        koppelt es ohne Rueckfrage (assi_kopplung, Protokoll Version 2).
        Alles Gesprochene kommt ueber _koppel_ereignis."""
        if _pause_aktiv(self):
            return
        import assi_kopplung as _KOPPLUNG
        import assi_kopplung_abgleich as _ABGLEICH
        laufend = getattr(self, "_kopplung", None)
        if laufend is not None and laufend.laeuft():
            self._koppel_ansagen(_KOPPLUNG.SATZ_START)
            return
        try:
            if getattr(self, "_koppel_bruecke", None) is None:
                self._koppel_bruecke = _KOPPLUNG.qt_bruecke(self)
                self._koppel_bruecke.ereignis.connect(self._koppel_ereignis)
            self._kopplung = _KOPPLUNG.Kopplung(
                self._koppel_bruecke.melden,
                _ABGLEICH.sitzung_abgleichen)
            self._kopplung.starten()
        except Exception as fehler:
            self._kopplung = None
            log("Handy koppeln: %s" % type(fehler).__name__, "error")
            self.zustand("spricht")
            self.stimme.sprich(_KOPPLUNG.SATZ_ABBRUCH)

    def _koppel_frage_offen(self):
        rueckruf = getattr(self, "_koppel_rueckruf", None)
        return bool(getattr(self, "_koppel_code", None)
                    and rueckruf is not None
                    and getattr(self, "_ja_nein", None) is rueckruf)

    def _koppel_hoeren(self, kopplung):
        if (kopplung is self._kopplung and kopplung.laeuft()
                and Lisa._koppel_frage_offen(self)
                and not self.stimme.beschaeftigt()):
            self._aufnehmen(nachlauf=True)

    def _koppel_anzeige(self, code):
        if code:
            self._einstellungen_oeffnen(ansagen=False)
        seite = getattr(self, "_einstellungsseite", None)
        if seite is not None:
            seite.koppeln_frage(code)

    def _koppel_ansagen(self, satz, *, vertraulich=False):
        self._nachlauf.stop()
        self._im_nachlauf = False
        self.zustand("spricht")
        self.stimme.sprich(satz, vertraulich=vertraulich)

    def _koppel_ereignis(self, art, daten):
        """Im Hauptfaden: was der Kopplungsdienst meldet."""
        import assi_kopplung as _KOPPLUNG
        if art == "ende":
            self._kopplung = None
            # Die Anzeige "Verbunden mit Handy" auffrischen.
            try:
                seite = getattr(self, "_einstellungsseite", None)
                if seite is not None:
                    seite._handy_status_anzeigen()
            except Exception as fehler:
                log("Kopplung anzeigen: %s" % type(fehler).__name__, "error")
        satz = _KOPPLUNG.ansage(art, daten)
        if satz:
            if art == "ende":
                self._ausgabe_stoppen()
            self._koppel_ansagen(satz)

    def _koppel_aufnahme_veraltet(self):
        sender = getattr(self, "sender", None)
        aufnahme = sender() if sender is not None else None
        return (getattr(aufnahme, "vertraulich", False) is True
                and aufnahme is not self._aufnahme)

    def _koppel_aufnahme_stoppen(self):
        aufnahme = self._aufnahme
        if aufnahme is not None:
            aufnahme.stoppen()
            aufnahme.blockSignals(True)
            self._aufnahme = None

    def _koppel_sprachantwort(self, text):
        import assi_kopplung as _KOPPLUNG
        if not self._kopplung.laeuft():
            return
        art = _KOPPLUNG.sprachantwort(text)
        if art in ("ja", "nein"):
            self._koppel_klick(art == "ja")
        elif art == "wiederholen":
            self._koppel_ansagen(
                _KOPPLUNG.ansage("vergleich", {"code": self._koppel_code}),
                vertraulich=True)
        else:
            self._koppel_ansagen(_KOPPLUNG.SATZ_NACHFRAGE if not text.strip()
                                  else "Bitte sage Ja oder Nein.")

    def _koppel_antwort(self, ja):
        """Rueckruf fuer die gemeinsame Ja/Nein-Auswertung."""
        import assi_kopplung as _KOPPLUNG
        self._koppel_code = None
        try:
            self._koppel_anzeige(None)
        except Exception as fehler:
            log("Kopplung anzeigen: %s" % type(fehler).__name__, "error")
        return "Ich übertrage." if ja else _KOPPLUNG.SATZ_ABBRUCH

    def _koppel_klick(self, ja):
        """Klick und Sprachentscheidung nutzen denselben Rueckruf."""
        if (Lisa._koppel_frage_offen(self)
                and self._kopplung.entscheiden(bool(ja))):
            self._koppel_aufnahme_stoppen()
            self._nachlauf.stop()
            self._im_nachlauf = False
            self._ausgabe_stoppen()
            self._ja_nein_beantworten(bool(ja))

    def _mikrofon_einstellen(self):
        """Sprachbefehl "Mikrofon einstellen": der Bereich Mikrofon
        mit allen Pegeln."""
        self.show()
        self.activateWindow()
        self.raise_()
        self._einstellungen_oeffnen()
        if self._einstellungsseite is not None:
            self._einstellungsseite.oeffne_bereich("e_mikrofon")

    def _mikrofon_finden(self, vom_befehl=False):
        """Knopf und Sprachbefehl "Mikrofon finden"."""
        if _pause_aktiv(self):
            return
        if getattr(self, "_weckwort_test", None) is not None:
            return
        if vom_befehl or self._einstellungsseite is None:
            self._mikrofon_einstellen()
        try:
            feld = self._einstellungsseite.feld("e_mikrofon")
            if feld is None or feld.gruppe is None:
                raise RuntimeError("Bereich Mikrofon nicht offen")
            import assi_mikrofone as _M
            finden = _M.Finden(
                self, feld.gruppe, feld.mikrofone,
                zeit=lambda sek, f: QTimer.singleShot(
                    int(sek * 1000), f))
            self._mikrofon_finden_lauf = finden
            finden.starten()
        except Exception as fehler:
            log("Mikrofon finden: %s" % fehler, "error")
            self.zustand("spricht")
            self.stimme.sprich("Das hat nicht geklappt.")

    def _mikrofon_gewechselt(self):
        """Ein anderes Mikrofon wurde gewaehlt: Der Weckwort-Faden
        oeffnet es neu."""
        if getattr(self, "_mikrofon_aus", False):
            return
        if getattr(self, "_weckwort_test", None) is not None:
            return
        self._lauschen_stoppen()
        self._lauschen_starten()

    def _mikrofon_seite_offen(self, offen):
        """Die Seite Mikrofon geht auf oder zu. Unter Windows kann ein
        Geraet exklusiv sein: Fuer die Dauer der Seite ruht dann der
        Weckwort-Faden. Unter Linux teilen sich alle den Tonserver."""
        if offen:
            self._mikrofon_pegel_sperren(_pause_aktiv(self))
        if sys.platform.startswith("linux"):
            return
        if offen:
            self._mikrofon_seite = True
            self._lauschen_stoppen()
        else:
            self._mikrofon_seite = None
            self._lauschen_starten()

    def _mikrofon_pegel_sperren(self, gesperrt):
        seite = getattr(self, "_einstellungsseite", None)
        feld = seite.feld("e_mikrofon") if seite is not None else None
        if feld is not None:
            feld.messen_sperren(
                gesperrt or getattr(self, "_weckwort_training_offen", False))

    # PATCH-MARKE: stimmen-anlernen-17-oktober
    def _anlernen_zeigen(self):
        """Sprachbefehle "Stimme anlernen" und "Weckwort anlernen": der
        Abschnitt Weckwort anlernen, angesagt."""
        self.show()
        self.activateWindow()
        self.raise_()
        self._einstellungen_oeffnen()
        if self._einstellungsseite is not None:
            self._einstellungsseite.oeffne_bereich("e_anlernen")

    def _stimme_anlernen(self, name=""):
        """Knopf Person anlernen: der gesprochene Ablauf (assi_anlernen)."""
        if _pause_aktiv(self):
            return
        if getattr(self, "_weckwort_test", None) is not None:
            return
        if getattr(self, "_mikrofontest", None) is not None:
            return
        try:
            import assi_anlernen as _AN
            ablauf = _AN.ablauf_klasse()(self, name=name)
            if not ablauf.starten():
                return
        except Exception as fehler:
            log("Anlernen: %s" % type(fehler).__name__, "error")
            self._weckwort_test = None
            self._mikrofontest = None
            self.zustand("spricht")
            self.stimme.sprich("Das Anlernen lässt sich nicht starten.")
            self._lauschen_starten()

    def _lernen_starten(self, kennung=None, name=""):
        """Training im Hintergrund-Thread; die Oberflaeche bleibt frei.
        Laeuft schon eins, wird danach noch einmal neu gelernt."""
        laufend = getattr(self, "_lerner", None)
        if laufend is not None and laufend.isRunning():
            self._lernen_nochmal = True
            return
        import assi_anlernen as _AN
        import assi_einstellungen as _EINST
        self._lerner = _AN._lerner_klasse()(
            _EINST.weckwort_schwelle(), kennung, name, self)
        self._lerner.fertig.connect(self._lernen_fertig)
        self._lerner.start()

    def _stimmen_neu_trainieren(self):
        """Nach dem Loeschen einer Person: ohne sie neu lernen (ohne
        Daten wird das Modell entfernt)."""
        self._lernen_starten(None, "")

    def _lernen_fertig(self, erg):
        import assi_anlernen as _AN
        self.zustand("spricht")
        self.stimme.sprich(_AN.ergebnis_satz(erg.get("name", ""), erg))
        if getattr(self, "_lernen_nochmal", False):
            self._lernen_nochmal = False
            self._lernen_starten(None, "")
        try:
            feld = self._einstellungsseite.feld("e_anlernen")
            if feld is not None:
                feld.laden()
        except Exception:
            pass

    def _stimmen_hinweis(self, text):
        """Einmalige Ansage des Weckwort-Fadens (zum Beispiel: gelerntes
        Modell beschaedigt)."""
        self.zustand("spricht")
        self.stimme.sprich(text)

    # PATCH-MARKE: weckwort-regler-17-oktober
    def _weckwort_einstellen(self):
        """Sprachbefehl "Weckwort einstellen": der Abschnitt Weckwort
        mit Regler und Live-Anzeige."""
        self.show()
        self.activateWindow()
        self.raise_()
        self._einstellungen_oeffnen()
        if self._einstellungsseite is not None:
            self._einstellungsseite.oeffne_bereich("e_weckwort")

    def _anzeige_verbinden(self, faden):
        """Steht der Abschnitt Weckwort offen, laeuft der Faden im
        Anzeigebetrieb: er meldet Zahlen an die Seite und loest nie
        eine Aufnahme aus. Gibt True zurueck, wenn so verbunden."""
        if not getattr(self, "_weckwort_anzeige_offen", False):
            return False
        try:
            feld = self._einstellungsseite.feld("e_weckwort")
            faden.anzeige = True
            faden.wert.connect(feld.melden)
            return True
        except Exception as fehler:
            log("Weckwort-Anzeige nicht verbunden: %s"
                % type(fehler).__name__, "error")
            faden.anzeige = True      # lieber nichts ausloesen
            return True

    def _weckwort_training_pruefen(self):
        # Auch die eigenständigen PC-Einstellungen können das Mikrofon reservieren.
        pfad = self._weckwort_training_pfad
        laeuft = False
        if pfad.exists():
            from assi_feld_weckwort_training import training_laueft

            laeuft = training_laueft(pfad)
        if laeuft == self._weckwort_training_offen:
            return
        self._weckwort_training_offen = laeuft
        self._mikrofon_pegel_sperren(_pause_aktiv(self))
        if laeuft:
            self._lauschen_stoppen()
        elif not getattr(self, "_telefon_laeuft", False):
            self._lauschen_starten()

    def _weckwort_anzeige(self, offen):
        """Der Abschnitt Weckwort wird sichtbar oder verlassen. Solange
        er sichtbar ist, weckt das Weckwort nicht (Testmodus wie im
        Mikrofontest); danach laeuft alles wie vorher."""
        self._weckwort_anzeige_offen = bool(offen)
        if getattr(self, "_mikrofon_aus", False):
            return
        if getattr(self, "_weckwort_test", None) is not None:
            return
        try:
            self._lauschen_stoppen()
        finally:
            self._lauschen_starten()

    # PATCH-MARKE: weckwort-test-17-oktober
    def _weckwort_testen(self):
        """Sprachbefehl und Knopf "Mikrofontest": die Weckwort-Schwelle
        nach des Benutzers Stimme einstellen (assi_weckwort_test)."""
        if _pause_aktiv(self):
            return
        if getattr(self, "_weckwort_test", None) is not None:
            return
        if getattr(self, "_mikrofontest", None) is not None:
            return
        try:
            import assi_weckwort_test as _WT
            test = _WT.WeckwortTest(self)
            if not test.starten():
                return
        except Exception as fehler:
            log("Mikrofontest: %s" % fehler, "error")
            self._weckwort_test = None
            self._mikrofontest = None
            self.zustand("spricht")
            self.stimme.sprich("Der Mikrofontest l\u00e4sst sich nicht "
                               "starten.")
            self._lauschen_starten()

    def _wt_phase_fertig(self, ergebnis):
        """Slot im Hauptfaden: eine Messphase des Mikrofontests ist
        fertig."""
        test = getattr(self, "_weckwort_test", None)
        if test is not None:
            test.phase_fertig(ergebnis)

    # PATCH-MARKE: audio-bereich-14-oktober
    def _audio_einstellen(self):
        """Sprachbefehl "Audio einstellen": wie _anzeige_einstellen,
        nur fuer den Bereich Audio. Er hat keinen eigenen Rahmen auf
        der Flaeche - alle zehn Plaetze sind belegt - und ist
        deshalb nur so und per Tastatur innerhalb des Bereichs
        erreichbar, nicht ueber eine Kachel zum Antippen."""
        self.show()
        self.activateWindow()
        self.raise_()
        self._einstellungen_oeffnen()
        if self._einstellungsseite is not None:
            self._einstellungsseite.oeffne_bereich("e_audio")

    def _gespraech_satz(self, text):
        """Gespraechsmodus und Pause per Sprache. True = erledigt."""
        if _pause_aktiv(self):
            return
        try:
            if GESPRAECH.ist_nicht_gemeint(text):
                self._gespraech.beenden("Nicht gemeint")
                self._nachlauf.stop()
                self._im_nachlauf = False
                self._hatte_gespraech = False
                self._lauschen_starten()
                return True
            if _gespraech_an(self):
                self._gespraech.aktivitaet()
                if GESPRAECH.ist_ende(text):
                    self._gespraech_ende("Ende gesagt", "Gespräch beendet.")
                    return True
            _pb = GESPRAECH.pause_befehl(text)
            if _pb is not None:
                self._pause_sicher(_pb[1])
                return True
            if GESPRAECH.ist_pause(text):
                self._pause_sicher()
                return True
            if GESPRAECH.ist_start(text) and not _gespraech_an(self):
                self._gespraech.starten()
                self._hatte_gespraech = True
                self.zustand("spricht")
                self.stimme.sprich("Ich höre zu. Sag Ende, wenn wir fertig sind.")
                return True
        except Exception as fehler:
            log("Gespraechsmodus: %s" % type(fehler).__name__, "error")
        return False

    def _gespraech_ende(self, grund, satz):
        self._gespraech.beenden(grund)
        self._im_nachlauf = False
        self._nachlauf.stop()
        self._hatte_gespraech = False
        self.zustand("spricht")
        self.stimme.sprich(satz)

    def _pause_sicher(self, sekunden=None):
        """Setzt die Pause; bei einer Ausnahme wird sie genau geloggt und
        der Satz bleibt beim Pausenbefehl (nicht ans Sprachmodell)."""
        try:
            self._pause_sprache(sekunden)
        except Exception as fehler:
            import traceback
            log("Pause setzen fehlgeschlagen: %s: %s\n%s"
                % (type(fehler).__name__, fehler, traceback.format_exc()),
                "error")
            try:
                self.stimme.sprich("Die Pause konnte ich nicht setzen.")
            except Exception as zweiter:
                log("Pause-Ansage fehlgeschlagen: %s: %s"
                    % (type(zweiter).__name__, zweiter), "error")

    def _pause_sprache(self, sekunden=None):
        """Schaltet Aufnahme und Ausgabe bis zum Ende der Pause aus."""
        if self._mikrofon_aus:
            return
        ende = math.inf if sekunden is None else time.time() + sekunden
        try:
            self._pausenspeicher.speichern(ende)
        except OSError as fehler:
            log("Pause konnte nicht gespeichert werden: %s" % fehler, "error")
            self.stimme.sprich("Ich konnte die Pause nicht speichern.")
            return

        self.zustand("schlaeft")
        self._pause_bis = ende
        self._mikrofon_aus = True
        self.stimme.pausiert = True
        DIENST.pausiert = True
        self._gespraech.beenden("Pause")
        self._kontakt_rueckfrage = None
        self._kontakt_entwurf = None
        self._antwort_rueckfrage = False
        self._vorleser = None
        self._nachlauf.stop()
        self._hatte_gespraech = self._im_nachlauf = False
        self._welle.sperren(True)
        self._lauschen_stoppen()
        self._mikrofon_pegel_sperren(True)
        test = getattr(self, "_weckwort_test", None)
        if test is not None:
            test.abbrechen()
        elif (getattr(self, "_mikrofontest", None) is not None
              or getattr(self, "_messung", None) is not None):
            import sounddevice as sd
            sd.stop()
        radio = getattr(self, "_radio", None)
        if radio is not None:
            radio.stoppen("Pause")
        self._anruf_wartet = None
        self._ja_nein = None
        for name in ("_aufnahme", "_horcher"):
            aufnahme = getattr(self, name)
            if aufnahme is not None:
                aufnahme.stoppen()
                setattr(self, name, None)
        for stimme in getattr(self, "_probestimmen", {}).values():
            stimme.abbrechen()
        self.stimme.abbrechen()
        self._pause_anzeigen()
        self.stimme.sprich("Pause.", pause_bestaetigen=True)

    def _pause_anzeigen(self):
        self._tray.mikrofon_beschriften(True)
        text = "Pause"
        if math.isfinite(self._pause_bis):
            text = time.strftime("Pause bis %H:%M", time.localtime(self._pause_bis))
            self._pause_timer.start()
        self._tray.setToolTip(text)
        self.lbl_zustand.setText(text)

    def _pause_ablauf(self):
        if _pause_aktiv(self) and self._pause_bis <= time.time():
            self._pause_beenden()

    def _pause_beenden(self):
        """F7, Tray oder Zeitablauf beendet die Pause still."""
        if not _pause_aktiv(self):
            if self._mikrofon_aus:
                self._mikrofon_umschalten()
            return
        try:
            self._pausenspeicher.speichern(None)
        except OSError as fehler:
            log("Pause-Ende konnte nicht gespeichert werden: %s" % fehler, "error")
            if self._pause_bis > time.time():
                return
        self._pause_timer.stop()
        self.stimme.abbrechen()
        self._pause_bis = None
        self._mikrofon_aus = False
        self.stimme.pausiert = False
        DIENST.pausiert = False
        self._mikrofon_pegel_sperren(False)
        self._tray.mikrofon_beschriften(False)
        self._welle.setze(None)
        self._welle.sperren(False)
        self._lauschen_starten()

    def _mikrofon_umschalten(self):
        """Manueller Mikrofon-Schalter im Tray."""
        if _pause_aktiv(self):
            self._pause_beenden()
            return
        self._mikrofon_aus = not self._mikrofon_aus
        if self._mikrofon_aus:
            self._welle.sperren(True)
            self._gespraech.beenden("Mikrofon aus")
            self._lauschen_stoppen()
            self.zustand("schlaeft")
            text = "Mikrofon ist aus."
        else:
            self._welle.setze(None)
            self._welle.sperren(False)
            self._lauschen_starten()
            text = "Mikrofon ist wieder an."
        self._tray.mikrofon_beschriften(self._mikrofon_aus)
        self.stimme.sprich(text)

    def _fenster_verbergen(self, text="Zurück."):
        """Verbirgt das Fenster wieder. Im Alltag gibt es kein
        sichtbares Fenster, nur das Taskleistensymbol. Die Assistenz
        laeuft weiter.

        PATCH-MARKE: wecker-nach-einstellungen-14-oktober
        Startet dabei den Weckwort-Faden neu: Ohne diese Zeile blieb
        er nach dem Schliessen der Einstellungen (ueber den Pfeil
        oder das Fensterkreuz) manchmal aus, weil kein anderer Pfad
        mehr dafuer zustaendig war. _lauschen_starten() ist dafuer
        gefahrlos - sie kehrt von selbst um, wenn das Mikrofon
        ausdruecklich aus ist oder der Faden schon laeuft."""
        if self._einstellungsseite is not None:
            self._einstellungsseite.verbergen()
        self.stimme.sprich(text)
        # PATCH-MARKE: fenstermass-17-oktober
        merker = getattr(self, "_fenster_merker", None)
        if merker is not None:
            merker.speichern()
        self.hide()
        self._lauschen_starten()

    def _einstellungen_zu(self):
        """Der Pfeil oben rechts in den Einstellungen."""
        self._fenster_verbergen("Einstellungen geschlossen.")

    def _version_ansagen(self):
        self._seite_sagt(VERSION.ANSAGE)

    def _seite_sagt(self, text):
        """Was die Einstellungen sagen wollen.

        Waehrend es klingelt oder telefoniert wird, bleibt es
        still: Das Mikrofon gehoert dann dem Telefon, und
        dazwischenreden ist das Letzte, was jemand braucht."""
        if getattr(self, "_telefon_laeuft", False):
            return
        # Zentral: NVDA zuerst (Windows), sonst die eigene Stimme.
        ANSAGE.sage(text, self.stimme)

    def _seite_probe(self, name, tempo, satz):
        """Die Hoerprobe im Bereich Stimme.

        Ein eigener Sprecher je Stimme, damit die laufende
        Stimme des Assistenten unberuehrt bleibt. Sie wird
        behalten - fuer jeden Knopfdruck einen neuen zu bauen
        waere Verschwendung."""
        if _pause_aktiv(self):
            return
        if getattr(self, "_telefon_laeuft", False):
            return
        try:
            import assi_stimme as STIMME
            if not hasattr(self, "_probestimmen"):
                self._probestimmen = {}
            if name not in self._probestimmen:
                self._probestimmen[name] = STIMME.Stimme(name)
            self._probestimmen[name].sprich(satz)
        except Exception as fehler:
            log("Hoerprobe: %s" % fehler, "error")
            self.stimme.sprich("Die Hörprobe lässt sich nicht "
                               "abspielen.")

    # PATCH-MARKE: audio-bereich-14-oktober
    def _audio_testsatz(self):
        """Knopf Testsatz sprechen im Bereich Audio: spricht den
        gespeicherten Probesatz mit der gespeicherten Lautstaerke -
        derselbe Weg wie jede andere Ausgabe, kein eigener
        Sprechdienst daneben."""
        if getattr(self, "_telefon_laeuft", False):
            return
        try:
            import assi_einstellungen as _EINST
            satz = ((_EINST.lade_einstellungen().get("stimme") or {})
                   .get("testsatz") or "So klingt meine Stimme.")
            self.zustand("spricht")
            self.stimme.sprich(satz)
        except Exception as fehler:
            log("Audio-Testsatz: %s" % fehler, "error")

    def _mikrofon_testen(self):
        """Knopf Mikrofon testen im Bereich Audio.

        Haelt den Weckwort-Faden sauber an, bevor das Mikrofon fuer
        die Messung geoeffnet wird - zwei Faeden am selben Geraet
        bekommen sonst beide ein belegtes Geraet und hoeren danach
        nichts mehr. Erst wenn die Anweisung nachweislich verklungen
        ist, geht das Mikrofon auf - sonst zeichnet die Messung
        Lisas eigene Worte mit auf."""
        if _pause_aktiv(self):
            return
        if getattr(self, "_telefon_laeuft", False):
            return
        if getattr(self, "_mikrofontest", None) is not None:
            return
        self._lauschen_stoppen()
        self.stimme.abbrechen()
        self.zustand("spricht")
        self.stimme.sprich(
            f"Sag jetzt {WECKWORT()}, einmal normal und einmal leise.")
        self._warte_auf_stille_dann(self._mikrofon_test_aufnehmen)

    def _mikrofon_test_aufnehmen(self):
        if _pause_aktiv(self):
            return
        try:
            import assi_ohr as OHR
            self._mikrofontest = OHR.MikrofonTest(8.0, self)
            self._mikrofontest.fertig.connect(self._mikrofon_test_fertig)
            self._mikrofontest.start()
        except Exception as fehler:
            log("Mikrofontest: %s" % fehler, "error")
            self._mikrofontest = None
            self.zustand("spricht")
            self.stimme.sprich("Der Mikrofontest lässt sich nicht "
                               "starten.")
            self._lauschen_starten()

    def _mikrofon_test_fertig(self, pegel, hoechster_weckwert):
        self._mikrofontest = None
        try:
            import assi_feld_audio as AUDIO
            text = AUDIO.mikrofontest_auswertung(pegel, hoechster_weckwert)
        except Exception as fehler:
            log("Mikrofontest, Auswertung: %s" % fehler, "error")
            text = "Die Auswertung ist gerade nicht möglich."
        self.zustand("spricht")
        self.stimme.sprich(text)
        try:
            if self._einstellungsseite is not None:
                feld = self._einstellungsseite.feld("e_audio")
                if feld is not None:
                    feld.ergebnis_zeigen(text)
        except Exception as fehler:
            log("Mikrofontest, Anzeige: %s" % fehler, "error")
        self._lauschen_starten()

    def _einmessen(self):
        """F2. Misst das Mikrofon richtig ein.

        Die automatische Messung beim Start kennt nur die Ruhe im
        Raum und muss raten, wie laut der Benutzer spricht. Geraten wurde
        dabei zu hoch, und Lisa war taub. Hier wird beides gemessen,
        die Schwelle liegt danach nachweislich dazwischen, und der
        Wert bleibt gespeichert."""
        if _pause_aktiv(self):
            return
        if self._messschritt is not None:
            return
        self._nachlauf.stop()
        self._lauschen_stoppen()
        self._vorleser = None
        self._messschritt = "ansage_ruhe"
        self.lbl_antwort.setText("Einmessen läuft.")
        self.zustand("spricht")
        self.stimme.sprich(
            "Drei Sekunden Ruhe bitte, nach dem Ton geht es los.")

    def _messschritt_weiter(self):
        """Wird aus _nach_dem_sprechen aufgerufen, sobald Lisa
        ausgesprochen hat."""
        if _pause_aktiv(self):
            return
        if self._messschritt == "ansage_ruhe":
            self._messschritt = "ruhe"
            _ton(900, 80)
            self._messung = Messung(3.0, 0.25, self)
            self._messung.fertig.connect(self._ruhe_gemessen)
            self._messung.start()
        elif self._messschritt == "ansage_sprache":
            self._messschritt = "sprache"
            _ton(1300, 80)
            self._messung = Messung(5.0, 0.75, self)
            self._messung.fertig.connect(self._sprache_gemessen)
            self._messung.start()

    def _ruhe_gemessen(self, wert):
        self._messung = None
        if _pause_aktiv(self):
            self._messschritt = None
            return
        self._ruhe = wert
        log("Einmessen, Ruhe: %.6f" % wert)
        _ton(600, 60)
        self._messschritt = "ansage_sprache"
        self.zustand("spricht")
        self.stimme.sprich(
            "Und jetzt fünf Sekunden reden wie ein Wasserfall.")

    def _sprache_gemessen(self, wert):
        self._messung = None
        if _pause_aktiv(self):
            self._messschritt = None
            return
        self._messschritt = None
        log("Einmessen, Sprache: %.6f" % wert)
        _ton(600, 60)
        self.zustand("spricht")
        if not self._ruhe or wert <= self._ruhe * 2:
            self.stimme.sprich(
                "Das hat nicht geklappt. Deine Stimme war kaum lauter "
                "als die Ruhe. Rücke näher an das Mikrofon oder dreh "
                "es auf und versuche es noch einmal mit F zwei.")
            return
        wach, _ = messwerte_setzen(self._ruhe, wert)
        self.stimme.sprich(
            "Eingemessen. Deine Stimme war %d mal lauter als die Ruhe. "
            "Der Wert ist gespeichert und gilt auch nach einem Neustart."
            % int(round(wert / max(self._ruhe, 1e-9))))

    def _im_anruf(self):
        """Laeuft ein Gespraech oder wird gewaehlt (nicht: klingelt)?"""
        lage = getattr(getattr(self, "telefonfeld", None), "lage", "")
        telefon = getattr(self, "telefon", None)
        return bool(lage in ("waehlt", "gespraech")
                    or (telefon is not None
                        and getattr(telefon, "im_gespraech", False)))

    def _abbrechen(self):
        """Escape. Haelt die Sprachausgabe sofort an.

        Was danach passiert, haengt davon ab, was gerade lief: Steht
        eine Meldungsliste, bleibt sie stehen und bleibt bedienbar.
        Sonst geht Lisa zurueck ins Mithoeren.

        PATCH-MARKE: einstellungen-escape-schliesst-14-oktober
        Stehen die Einstellungen offen, schliesst Escape zuerst sie -
        davor tat die Taste in den Einstellungen gar nichts, weil
        nichts sprach und kein Horcher lief."""
        if _pause_aktiv(self):
            return
        # PATCH-MARKE: ereignis-waechter-17-oktober
        # Laeuft eine Ansage, bricht das erste Escape sie ab und tut
        # sonst nichts; erst das naechste schliesst die Einstellungen.
        # PATCH-MARKE: alarme-17-oktober
        # Klingelt ein Alarm, beendet Escape ihn (und die Ansage).
        if self.alarme.klingelt_gerade():
            self.alarme.stopp()
            return
        # PATCH-MARKE: grossanzeige-08-dezember
        # Escape schliesst zuerst eine stehende grosse Tafel.
        try:
            if self._grossanzeige.schliessen():
                return
        except Exception:
            pass
        spricht = self.stimme.beschaeftigt()
        # PATCH-MARKE: telefon-linux-17-oktober
        # Reihenfolge: erst eine laufende Ansage, dann ein Anruf, den
        # wir gewaehlt haben oder der laeuft (auflegen), dann erst die
        # Einstellungen. Ein klingelnder Anruf wird durch Escape nicht
        # abgewiesen.
        # PATCH-MARKE: auflegen-knopf-08-dezember
        # Escape legt auf, solange ein Anruf laeuft - auch wenn die
        # Assistenz gerade spricht (sie meldete sonst "Verbunden", und
        # das erste Escape ging an die Sprachausgabe).
        if self._im_anruf():
            log("Anruf per Escape beendet.")
            self._ausgabe_stoppen()
            self._telefon_auflegen()
            return
        if not spricht and self._einstellungsseite is not None \
                and self._einstellungsseite.ist_offen():
            # Ueber die Seite: Bei ungespeicherten Aenderungen
            # kommt zuerst die Rueckfrage.
            _erlaubt = getattr(self._einstellungsseite,
                               "schliessen_erlaubt", None)
            if _erlaubt is None or _erlaubt():
                self._einstellungen_zu()
            return
        if not spricht and self._horcher is None:
            return
        self._ausgabe_stoppen("Abbruch per Escape.")
        if self._horcher is None:
            self.zustand("schlaeft")
        if self._horcher is not None:
            # Der Horcher haelt das Mikrofon. Wuerde jetzt der
            # Weckwort-Faden starten, faende er das Geraet belegt und
            # scheiterte lautlos in einer Endlosschleife - Lisa waere
            # danach taub. Er meldet sich selbst, sobald er fertig ist.
            return
        QTimer.singleShot(400, self._lauschen_starten)

    def _wetter_merken(self, ort, tage, modus="kacheln"):
        """Die Wetterdaten sind da - angezeigt werden sie noch nicht.

        Sie treffen frueher ein als die fertig formulierte Antwort.
        Wuerde die Kachel sofort erscheinen, stuende sie da, waehrend
        das Programm noch sagt, es hole gerade die Daten. Deshalb
        liegen sie hier, bis gesprochen wird."""
        self._wetter_wartet = (ort, tage, modus)

    def _wetter_zeigen(self, ort, tage, modus="kacheln"):
        """Kurve und Liste fuellen. Beides zusammen, nie nur eines:
        Die Kurve ist fuer die Augen, die Liste fuer den Screenreader
        und fuer jeden, der lieber liest als hoert."""
        self._vorleser = None
        # Der Ring ist Zierde und traegt keine Information. Sobald es
        # etwas Echtes zu zeigen gibt, macht er Platz - sonst wird die
        # Kurve unten abgeschnitten und die Wochentage verschwinden.
        self.ring.hide()
        # PATCH-MARKE: wetterbild-overlay-13-august
        # Die Groesse in Anteilen des Dashboards, nicht in
        # Pixeln: bei kleinem Fenster klein, bei grossem
        # gross, immer an derselben Stelle.
        # PATCH-MARKE: wetter-hoehe-13-august
        # Die Hoehe richtet sich nach der Anzahl der Reihen. Bei
        # zwei Reihen reichten 62 Prozent nicht - die zweite
        # schob sich ueber die erste und wurde abgeschnitten.
        _folgetage = max(0, len(list(tage or [])) - 1)
        _anteil = 0.62 if _folgetage <= 7 else 0.86
        self.bild.setFixedSize(
            max(320, int(self.dashboard.width() * 0.86)),
            max(200, int(self.dashboard.height() * _anteil)))
        self.bild.setze(ort, tage, modus)
        # Beim Wetter bleibt die Liste weg. Sie stand frueher unter der
        # Kurve und wiederholte, was Lisa ohnehin gerade vorgelesen
        # hatte - doppelt gesagt und deshalb nur verwirrend. Bei den
        # Nachrichten bleibt sie, dort dient sie zum Auswaehlen.
        self.liste.hide()
        self.liste.clear()

        # PATCH-MARKE: wetterschaubild-30-september
        # Vierzehn oder mehr Tage sind mehr als ein beilaeufiger
        # Blick - zusaetzlich zur gesprochenen Kurzfassung das
        # grosse, bildschirmfuellende Schaubild.
        if len(list(tage or [])) >= 14:
            try:
                self._wetterschaubild.zeigen(ort, tage)
            except Exception as fehler:
                log("Wetterschaubild: %s" % fehler, "error")

    # ------------------------------------------------------ Briefing
    def _briefing_block(self, name, artikel):
        """Ein Block ist da. Gesammelt wird still, gelesen wird erst
        am Ende - sonst redet Lisa in die naechste Suche hinein."""
        log("Briefing: Block %s mit %d Meldungen." % (name, len(artikel)))
        self._briefing_bloecke.append((name, artikel))

    def _briefing_fertig(self):
        """Alle drei Bloecke zusammenfuegen und wie Nachrichten
        behandeln: Schlagzeilen am Stueck, Liste zum Auswaehlen,
        Nummer nennen fuer die Langfassung."""
        self._denker = None
        alle = []
        ansage = []
        for name, artikel in self._briefing_bloecke:
            for eintrag in artikel:
                eintrag = dict(eintrag)
                eintrag["gebiet"] = name
                alle.append(eintrag)
            ansage.append("%s %d" % (name, len(artikel)))
        self._briefing_bloecke = []
        if not alle:
            self.zustand("spricht")
            self.stimme.sprich("Ich habe nichts gefunden.")
            return
        log("Briefing: %d Meldungen gesamt." % len(alle))
        self._nachrichten_da(alle)

    # ------------------------------------------------------ Vorlesen
    def _nachrichten_da(self, artikel):
        """Die Meldungen sind da.

        Zwei Wege gleichzeitig, weil beide ihre Staerke haben:

        Gehoert wird alles am Stueck - nur die Schlagzeilen, sonst
        dauert es vier Minuten statt einer. Wer etwas Bestimmtes
        hoeren will, ruft Nummer sieben oder sagt Stopp.

        Gesehen wird dasselbe als Liste. Mit den Pfeiltasten
        durchgehen, Eingabetaste fuer die Langfassung. Das ist der
        schnellere Weg, wenn man nicht auf das Vorlesen warten will."""
        self._denker = None
        self._vorleser = NEWS.Vorleser(artikel)
        self._vorleser.modus = "lesen"

        self.ring.hide()
        self.bild.leeren()
        self.liste.clear()
        for i, eintrag in enumerate(artikel, 1):
            zeile = QListWidgetItem(
                "%d. %s: %s" % (i, eintrag["gebiet"], eintrag["titel"]))
            zeile.setData(Qt.UserRole, i - 1)
            self.liste.addItem(zeile)
        self.liste.show()
        if self.liste.count():
            self.liste.setCurrentRow(0)

        # Statt der Aufzaehlung eine Zusammenfassung. Sie kostet
        # ein paar Sekunden mehr, spart aber das Vorlesen von
        # zwanzig Schlagzeilen - und den Vorleser, dessen eigene
        # Warteschlange sich mit jeder neuen Antwort in die Quere kam.
        self.lbl_antwort.setText("%d Meldungen." % len(artikel))
        self._denker = NEWS.Zusammenfassung(artikel, self)
        self._denker.fertig.connect(self._zusammenfassung_da)
        self._denker.stoerung.connect(self._denkfehler)
        self._denker.start()

    def _zusammenfassung_da(self, text):
        """Der zusammenhaengende Text ist fertig und wird gesprochen.

        Kein Horcher danach: Es gibt nichts mehr durchzublaettern.
        Wer mehr wissen will, fragt einfach nach - die Frage geht
        dann den gewoehnlichen Weg."""
        self._denker = None
        self._vorleser = None
        self.zustand("spricht")
        self.stimme.sprich(text)

    def _kachel_vorlesen(self, satz):
        """Eine Wetterkachel wurde angeklickt oder mit der Eingabetaste
        ausgeloest.

        Derselbe Weg wie bei jeder anderen Ausgabe: erst das Lauschen
        stoppen, dann eine noch laufende Ausgabe abbrechen, dann den
        Zustand setzen. Wird das uebersprungen, hoert Lisa sich selbst
        vorlesen und antwortet auf den eigenen Satz."""
        self._lauschen_stoppen()
        self.stimme.abbrechen()
        self.zustand("spricht")
        self.stimme.sprich(satz)

    def _meldung_gewaehlt(self, zeile):
        """Aus der Liste per Eingabetaste oder Mausklick."""
        nummer = zeile.data(Qt.UserRole)
        if self._vorleser is None or nummer is None:
            # Keine Meldungsliste, sondern die Wettertage: Dann liest
            # Lisa einfach die gewaehlte Zeile vor.
            self.zustand("spricht")
            self.stimme.sprich(zeile.text())
            return
        self.stimme.abbrechen()
        self._volltext_holen(nummer)

    def _volltext_holen(self, nummer):
        if self._vorleser is None:
            return
        if not (0 <= nummer < len(self._vorleser.artikel)):
            self.zustand("spricht")
            self.stimme.sprich("Die Nummer habe ich nicht.")
            return
        eintrag = self._vorleser.artikel[nummer]
        self._vorleser.stelle = nummer
        self.liste.setCurrentRow(nummer)
        self.zustand("spricht")
        self._denker = NEWS.Volltext(eintrag["titel"], self)
        self._denker.fertig.connect(self._volltext_da)
        self._denker.stoerung.connect(self._denkfehler)
        self._denker.start()

    def _volltext_da(self, text):
        self._denker = None
        self.lbl_antwort.setText(text)
        self.zustand("spricht")
        self.stimme.sprich(text)
        self._horchen()

    def _horchen(self):
        """Waehrend des Vorlesens bleibt das Mikrofon offen.

        Es hoert dabei ueberwiegend Lisa selbst aus dem Lautsprecher.
        Das ist gewollt: Anders kaeme des Benutzers Zuruf gar nicht an. Was
        sie selbst gesagt hat, sortiert _zuruf wieder aus."""
        if _pause_aktiv(self):
            return
        if self._vorleser is None:
            return
        self._horcher = Aufnahme(self, geduld_sek=2.5)
        self._horcher.fertig.connect(self._zuruf)
        self._horcher.leer.connect(self._nichts_gerufen)
        self._horcher.stoerung.connect(lambda _: self._nichts_gerufen())
        self._horcher.start()

    def _nichts_gerufen(self):
        """Niemand hat dazwischengerufen. Redet Lisa noch, wird weiter
        gelauscht; ist sie fertig, geht Lisa zurueck ins Mithoeren.
        Die Liste bleibt stehen, sie ist ja weiter brauchbar."""
        self._horcher = None
        if self._vorleser is None:
            return
        if self.stimme.beschaeftigt():
            self._horchen()
            return
        self._vorleser.modus = "liste"
        self._lauschen_starten()

    def _zuruf(self, text):
        self._horcher = None
        if _pause_aktiv(self):
            return
        # Faellt das Weckwort mitten im Vorlesen, will der Benutzer etwas
        # anderes. Das schlaegt jeden Steuerbefehl und jede
        # Themensuche - deshalb steht die Pruefung ganz vorn.
        if ist_weckwort(text):
            self._ausgabe_stoppen("Weckwort beim Vorlesen, Lisa hoert auf.")
            self._vorleser = None
            # Stand der Satz gleich mit dabei, gilt er sofort. Sonst
            # erst aufnehmen, wenn die Ausgabe nachweislich still ist.
            gleich_mit = satz_nach_weckwort(text)
            if gleich_mit:
                log("Satz stand schon dabei: %s" % gleich_mit)
                self._verstanden(gleich_mit)
            else:
                self._warte_auf_stille_dann(self._aufnehmen)
            return
        if self._vorleser is None:
            return
        if NEWS.ist_echo(text, self.stimme.gerade()):
            self._nichts_gerufen()
            return

        nummer = NEWS.nummer_aus(text)
        was = NEWS.befehl(text)
        log("Zuruf beim Vorlesen: %s -> Nummer %s, Befehl %s"
            % (text, nummer, was))

        if nummer is not None:
            self.stimme.abbrechen()
            self._volltext_holen(nummer - 1)
            return
        # Kein Nummernzuruf, aber vielleicht ein Thema: mehr ueber die
        # Rolltreppen. Seit die Schlagzeilen ohne Nummern vorgelesen
        # werden, ist das der uebliche Weg.
        stelle = NEWS.treffer_aus(text, self._vorleser.artikel)
        if stelle is not None:
            self.stimme.abbrechen()
            self._volltext_holen(stelle)
            return
        if was == "stopp":
            self.stimme.abbrechen()
            self._vorleser.modus = "liste"
            self.zustand("spricht")
            self.stimme.sprich("Gut.")
            return
        if was == "nochmal":
            self.stimme.abbrechen()
            eintrag = self._vorleser.aktueller()
            if eintrag is not None:
                self.zustand("spricht")
                self.stimme.sprich(NEWS.Vorleser.ansage(eintrag))
                self._horchen()
            return
        self._nichts_gerufen()

    def _nichts_gehoert(self):
        if Lisa._koppel_aufnahme_veraltet(self):
            return
        self._aufnahme = None
        if Lisa._koppel_frage_offen(self) and not _pause_aktiv(self):
            self._ja_nein_auswerten("")
            return
        if (getattr(self, "_kontakt_rueckfrage", None) == "name"
                and not _pause_aktiv(self)
                and not getattr(self, "_mikrofon_aus", False)
                and not getattr(self, "_telefon_laeuft", False)):
            self._im_nachlauf = False
            self._nachlauf.stop()
            nachfragen = getattr(self, "_kontakt_name_nachfragen", 0)
            if nachfragen < 2:
                self._kontakt_name_nachfragen = nachfragen + 1
                self._geantwortet("", "Wie ist der Name?",
                                  kontakt_rueckfrage="name", kontakt_lokal=True)
            else:
                self._aufnehmen(nachlauf=True)
            return
        self._kontakt_rueckfrage = None
        self._kontakt_entwurf = None
        self._antwort_rueckfrage = False
        if getattr(self, "_mikrofon_aus", False):
            self.zustand("schlaeft")
            return
        if getattr(self, "_telefon_laeuft", False):
            self._lauschen_starten()
            return
        if getattr(self, "_ja_nein", None) is not None:
            # Leere Antwort: einmal nachfragen, dann Nein.
            self._ja_nein_auswerten("")
            return
        if self._alarm_dialog.offen:
            # Keine brauchbare Antwort auf die Rueckfrage: nichts
            # eingerichtet, und das wird gesagt.
            self._im_nachlauf = False
            self._nachlauf.stop()
            self._alarm_antwort(self._alarm_dialog.antwort(""))
            return
        _dialog = getattr(self, "_anrufdialog", None)
        if _dialog is not None and _dialog.offen:
            # PATCH-MARKE: rueckfrage-ja-17-oktober
            # Stille oder nichts Erkanntes ist unklar, nicht Nein: Der
            # Dialog fragt einmal nach ("Bitte sag ja oder nein."), erst
            # die zweite leere Antwort bricht ab.
            self._im_nachlauf = False
            self._nachlauf.stop()
            try:
                self._anruf_antwort(_dialog.antwort(""))
            except Exception as fehler:
                log("Anrufdialog: %s" % type(fehler).__name__, "error")
                _dialog.abbrechen(sprechen=False)
            if _dialog.offen:
                self._hatte_gespraech = True
            return
        if _gespraech_an(self) and self._im_nachlauf:
            self._im_nachlauf = False
            self._nachlauf.stop()
            if not self._gespraech.abgelaufen():
                QTimer.singleShot(
                    400, lambda: self._aufnehmen(nachlauf=True))
                return
            self._gespraech_ende("Stille", "Ich höre nicht mehr zu.")
            return
        if self._im_nachlauf:
            # Im Nachfrage-Fenster hat schlicht niemand
            # weitergesprochen. Das ist kein Missverstaendnis und
            # braucht keine Ansage - nur den leisen, abschaltbaren
            # Ton statt eines gesprochenen Satzes.
            self._im_nachlauf = False
            self._nachlauf.stop()
            if self._nachfrage_ton_an():
                try:
                    _ton(600, 70)
                except Exception as fehler:
                    log("Nachfrage-Ton: %s" % fehler, "warning")
            self._lauschen_starten()
            return
        # PATCH-MARKE: stille-nach-weckwort-17-oktober
        # Weckwort, aber keine erkannte Sprache (Fehlausloesung, zu leise,
        # nur Rauschen): kein gesprochener Satz. Frueher kam hier ein
        # Zufallssatz aus NICHT_VERSTANDEN ("Noch mal bitte.", "Sag das
        # noch mal."), obwohl niemand etwas gesagt hatte. Es bleibt der
        # leise, abschaltbare Ton am Ende des Nachfrage-Fensters.
        self._stille_nach_weckwort += 1
        log("Stille nach Weckwort, nichts gesagt (%d)"
            % self._stille_nach_weckwort)
        self.lbl_antwort.setText("Nichts verstanden.")
        if self._nachfrage_ton_an():
            try:
                _ton(600, 70)
            except Exception as fehler:
                log("Nachfrage-Ton: %s" % type(fehler).__name__, "warning")
        self.zustand("schlaeft")
        self._lauschen_starten()

    def _stoerung(self, text):
        if Lisa._koppel_aufnahme_veraltet(self):
            return
        self._aufnahme = None
        self._kontakt_rueckfrage = None
        self._kontakt_entwurf = None
        self._antwort_rueckfrage = False
        self._wecker = None
        if _pause_aktiv(self):
            return
        self.lbl_antwort.setText(text)
        melde(self.lbl_antwort, text)
        log("Stoerung: %s" % text, "error")
        self.zustand("fehler")
        self.stimme.sprich(text)

    # PATCH-MARKE ausschalter-15-august
    AUSSCHALT_FRIST_MS = 10000

    def _ausschalten_gedrueckt(self):
        """Zwei Druecke, wie beim Sperren einer Nummer.

        Ein Knopf an der Fensterkante wird irgendwann versehen
        getroffen, und danach waere alles weg - auch der
        Notruf. Der erste Druck sagt deshalb nur an, der zweite
        faehrt herunter. Kein eigenes Fenster: Es naehme den
        Fokus und bliebe hinter dem Hauptfenster unbemerkt."""
        schalter = getattr(self.dashboard, "ausschalter", None)

        if getattr(self, "_ausschalt_frist", None) is not None:
            try:
                self._ausschalt_frist.stop()
            except Exception:
                pass
            self._ausschalt_frist = None
            if schalter is not None:
                schalter.frist_laeuft(False)
            self.herunterfahren()
            return

        log("Ausschalten angefragt, wartet auf zweiten Druck.")
        if schalter is not None:
            schalter.frist_laeuft(True)
        self.stimme.sprich(
            "Assistent beenden? Dann noch einmal drücken.")

        self._ausschalt_frist = QTimer(self)
        self._ausschalt_frist.setSingleShot(True)
        self._ausschalt_frist.timeout.connect(
            self._ausschalten_verfallen)
        self._ausschalt_frist.start(self.AUSSCHALT_FRIST_MS)

    def _ausschalten_verfallen(self):
        """Niemand hat bestaetigt. Es bleibt alles an."""
        log("Ausschalten verfallen, nichts geschieht.")
        self._ausschalt_frist = None
        schalter = getattr(self.dashboard, "ausschalter", None)
        if schalter is not None:
            schalter.frist_laeuft(False)

    def herunterfahren(self):
        """Faehrt alles herunter, was zum Assistenten gehoert.

        Der SIP-Dienst ist ein eigener Prozess unter Python
        3.12 und endet nicht von selbst. Blieb er stehen, hing
        der naechste Assistent an einer toten Verbindung und
        meldete keine Anrufe, ohne es zu sagen."""
        log("Herunterfahren.")
        try:
            self._radio_stumm("Herunterfahren")
        except Exception:
            pass
        try:
            ANRUF_HOTKEY.abbauen(self)
        except Exception:
            pass
        try:
            self.stimme.sprich("Bis dann.")
        except Exception:
            pass
        try:
            self._nachlauf.stop()
        except Exception:
            pass
        self._im_nachlauf = False
        self._hatte_gespraech = False
        # Der Abschiedssatz soll noch herauskommen. Eine halbe
        # Sekunde reicht fuer den Anfang; das Fenster geht zu,
        # waehrend er laeuft.
        QTimer.singleShot(700, self.close)

    def closeEvent(self, ereignis):
        # PATCH-MARKE: taskleiste-30-september
        # Ein spontanes Ereignis kommt vom Betriebssystem - das
        # Fensterkreuz oder Alt+F4. Es soll das Fenster nur
        # verbergen, denn im Alltag gibt es kein sichtbares
        # Fenster, nur das Taskleistensymbol. Ruft der eigene
        # Code close() auf (Beenden-Knopf, Strg+Q, herunterfahren),
        # ist das Ereignis nicht spontan, und die Assistenz faehrt
        # wirklich herunter.
        if ereignis.spontaneous():
            ereignis.ignore()
            self._fenster_verbergen()
            return
        # PATCH-MARKE: fenstermass-17-oktober
        try:
            self._fenster_merker.speichern()
        except Exception as fehler:
            log("Fenster merken beim Beenden: %s" % fehler, "warning")
        self._nachlauf.stop()
        self._lauschen_stoppen()
        if self._aufnahme is not None:
            self._aufnahme.wait(3000)
        if self._denker is not None:
            self._denker.wait(3000)
        DIENST.beenden()
        # PATCH-MARKE ausschalter-15-august
        # DIENST ist der Tondienst. Der SIP-Prozess haengt am
        # Telefonmodul und wurde bisher nie beendet - egal ob
        # ueber den Knopf oder ueber das Fensterkreuz.
        try:
            if getattr(self, "telefon", None) is not None:
                self.telefon.dienst_beenden()
        except Exception as fehler:
            log("SIP-Dienst nicht beendet: %s" % fehler)
        try:
            self.alarme.beenden()
        except Exception:
            pass
        try:
            self._anrufknopf.beenden()
        except Exception as fehler:
            log("Anruf-Knopf beenden: %s" % type(fehler).__name__,
                "warning")
        try:
            self._randanzeige.beenden()
            self._welle.beenden()
        except Exception as fehler:
            log("Rahmen beenden: %s" % type(fehler).__name__, "warning")
        try:
            self._tastenwaechter.aushaengen()
        except Exception as fehler:
            log("Tastenwaechter: %s" % type(fehler).__name__, "warning")
        try:
            self._tray.hide()
        except Exception:
            pass
        ereignis.accept()
        QApplication.quit()


def main():
    startzeit = datetime.now().astimezone().isoformat(timespec="seconds")
    app = QApplication(sys.argv)
    app.setApplicationName("Lisa")
    app.setApplicationVersion(VERSION.VERSIONSNUMMER)
    # PATCH-MARKE: einzelinstanz-14-oktober
    # Nur eine Assistenz zugleich: Ein zweiter Start beendet sich still.
    import tempfile
    from PySide6.QtCore import QLockFile
    sperre = QLockFile(os.path.join(tempfile.gettempdir(), "assistenz_start.lock"))
    if not sperre.tryLock(200):
        log("Assistenz laeuft schon, zweiter Start beendet sich.")
        # PATCH-MARKE: zweiter-start-hoerbar-13-dezember
        # Nicht mehr stumm: Wer die Assistenz ein zweites Mal startet,
        # soll hoeren, warum nichts passiert.
        print(ANSAGE.zweiter_start_ansagen(), flush=True)
        sys.exit(0)
    app._sperre = sperre
    startmeldung = f"Assistenz gestartet mit {VERSION.SCHILD} um {startzeit}"
    log(startmeldung)
    print(startmeldung, flush=True)
    app.setFont(QFont("Segoe UI", 12))
    # PATCH-MARKE: taskleistensymbol-30-september
    # Kein Fenster beim Start - nur das Taskleistensymbol. Ohne
    # diese Zeile wuerde Qt die Anwendung beenden, sobald das
    # Fenster einmal verborgen statt geschlossen wird.
    app.setQuitOnLastWindowClosed(False)
    # Echounterdrueckung vor dem ersten Mikrofongebrauch pruefen/laden.
    try:
        import assi_mikrofone as _MIK_E
        _MIK_E.echo_vorbereiten()
    except Exception as fehler:
        log("Echounterdrueckung: %s" % type(fehler).__name__, "warning")
    # PATCH-MARKE: rueckfrage-ja-17-oktober
    # Einmal: "Vor dem Anrufen nachfragen" wird auf aus gesetzt.
    try:
        import assi_einstellungen as _EINST_N
        if _EINST_N.anruf_nachfragen_abschalten_einmalig():
            log("Vor dem Anrufen nachfragen: einmalig auf aus gesetzt.")
    except Exception as fehler:
        log("Nachfragen-Migration: %s" % type(fehler).__name__, "error")
    # PATCH-MARKE: weckwort-regler-17-oktober
    # Einmal: die alte Empfindlichkeitsstufe wird zur Schwelle.
    try:
        import assi_einstellungen as _EINST
        uebernommen = _EINST.weckwort_schwelle_uebernehmen()
        if uebernommen:
            log("Weckwort-Schwelle uebernommen: alte Stufe '%s' -> %.2f"
                % (uebernommen[1] or "keine", uebernommen[0]))
    except Exception as fehler:
        log("Weckwort-Schwelle nicht uebernommen: %s"
            % type(fehler).__name__, "error")
    fenster = Lisa()
    # PATCH-MARKE: ereignis-waechter-17-oktober
    # Erst nach dem Aufbau: Der Start selbst darf laenger dauern.
    fenster._waechter_frei = True
    fenster._rueckmeldung_anwenden()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
