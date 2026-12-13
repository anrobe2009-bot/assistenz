"""Assistenz - die zentrale Ansage.

Jede gesprochene Meldung der Oberflaeche laeuft durch sage().

Unter Windows zuerst NVDA: Der Screenreader liest den Satz in seiner
eigenen Stimme, mit seinem Tempo, und der Benutzer hoert keine zweite
Stimme daneben. Dafuer wird der NVDA-Controller-Client geladen
(nvdaControllerClient64.dll bzw. nvdaControllerClient32.dll). Die DLL
wird NICHT mitgeliefert (ihre Lizenz ist nicht geprueft). Gesucht
wird nur neben dem Programm, im Programmordner und im Suchpfad. Fehlt
sie, oder laeuft NVDA nicht, faellt die Ansage leise auf die eigene
Stimme (assi_stimme) zurueck.

Spricht NVDA, schweigt die eigene Stimme fuer diesen Text. Eine
Ansage wird nie doppelt gesprochen.

Unter Linux aendert sich nichts: Es spricht die eigene Stimme.

Jede Ansage steht im Log. Faellt die Stimme aus, steht der Fehler im
Log und wird ueber die Bruecke an die Statusfelder gemeldet
(Bruecke().fehler), damit er auch ohne Ton sichtbar und lesbar bleibt.
"""

import ctypes
import logging
import os
import sys

from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal

_log = logging.getLogger("assistenz.ansage")

DLL_NAMEN = ("nvdaControllerClient64.dll", "nvdaControllerClient32.dll")

# Geschaetzte Lesezeit, wenn NVDA spricht: Der Controller meldet kein
# Ende. Der Ablauf, der auf "gesprochen" wartet, laeuft danach weiter.
LESEZEIT_GRUND_MS = 400
LESEZEIT_JE_ZEICHEN_MS = 65
LESEZEIT_MAX_MS = 20000


class Bruecke(QObject):
    """Verteilt Ansagen an die Statusfelder (auch aus anderen Faeden)."""

    neu = Signal(str)       # Text, der gerade angesagt wird
    fehler = Signal(str)    # Die Stimme ist ausgefallen


_bruecke = None


def bruecke():
    global _bruecke
    if _bruecke is None:
        _bruecke = Bruecke()
    return _bruecke


def _windows():
    return sys.platform == "win32"


# ------------------------------------------------------------ NVDA

class _Nvda:
    """Der NVDA-Controller-Client. Nichts davon wirft nach aussen."""

    def __init__(self):
        self._dll = None
        self._versucht = False

    def zuruecksetzen(self):
        self._dll = None
        self._versucht = False

    @staticmethod
    def kandidaten():
        """Die Orte, an denen die DLL gesucht wird: neben der exe, im
        Programmordner (dieses Moduls), dann der Suchpfad."""
        ordner = []
        for stelle in (getattr(sys, "executable", ""),
                       getattr(sys, "argv", [""])[0] if sys.argv else "",
                       os.path.abspath(__file__)):
            if stelle:
                ordner.append(os.path.dirname(os.path.abspath(stelle)))
        for teil in os.environ.get("PATH", "").split(os.pathsep):
            if teil:
                ordner.append(teil)
        gesehen = []
        for eintrag in ordner:
            if eintrag not in gesehen:
                gesehen.append(eintrag)
        return [os.path.join(o, n) for o in gesehen for n in DLL_NAMEN]

    def _laden(self):
        if self._versucht:
            return self._dll
        self._versucht = True
        if not _windows():
            return None
        for pfad in self.kandidaten():
            if not os.path.isfile(pfad):
                continue
            try:
                dll = ctypes.WinDLL(pfad)
                dll.nvdaController_speakText.argtypes = [ctypes.c_wchar_p]
                dll.nvdaController_speakText.restype = ctypes.c_ulong
                dll.nvdaController_testIfRunning.restype = ctypes.c_ulong
                self._dll = dll
                _log.info("NVDA-Controller geladen: %s", pfad)
                return dll
            except Exception as fehler:
                _log.warning("NVDA-Controller %s: %s", pfad, fehler)
        _log.info("NVDA-Controller nicht gefunden, eigene Stimme.")
        return None

    def laeuft(self):
        dll = self._laden()
        if dll is None:
            return False
        try:
            return dll.nvdaController_testIfRunning() == 0
        except Exception as fehler:
            _log.warning("NVDA testIfRunning: %s", fehler)
            return False

    def sprechen(self, text):
        """True, wenn NVDA den Text angenommen hat."""
        dll = self._laden()
        if dll is None:
            return False
        try:
            return dll.nvdaController_speakText(text) == 0
        except Exception as fehler:
            _log.warning("NVDA speakText: %s", fehler)
            return False

    def abbrechen(self):
        dll = self._laden()
        if dll is None:
            return
        try:
            dll.nvdaController_cancelSpeech()
        except Exception as fehler:
            _log.warning("NVDA cancelSpeech: %s", fehler)


NVDA = _Nvda()


# ------------------------------------------------------------ Ansage

letzte = ""          # der zuletzt angesagte Text
letzter_weg = ""     # "nvda", "eigene", "fehler" oder "leer"


def nvda_aktiv():
    """Spricht gerade ein NVDA, das Ansagen annimmt? Dann liest es
    Dialoge selbst, und die eigene Stimme muss sie nicht wiederholen."""
    return _windows() and NVDA.laeuft()


def lesezeit_ms(text):
    return min(LESEZEIT_MAX_MS,
               LESEZEIT_GRUND_MS + LESEZEIT_JE_ZEICHEN_MS * len(text))


def _fertig_melden(stimme, text):
    """Hat NVDA gesprochen, muss der Ablauf trotzdem weiterlaufen, der
    auf stimme.gesprochen wartet. Ein leerer Satz tut genau das, ohne
    selbst etwas zu sagen."""
    def melden():
        try:
            stimme.sprich("")
        except Exception as fehler:
            _log.warning("Fertigmeldung: %s", fehler)

    if QCoreApplication.instance() is None:
        melden()
    else:
        QTimer.singleShot(lesezeit_ms(text), melden)


def sage(text, stimme=None, *, vertraulich=False,
         pause_bestaetigen=False):
    """Sagt text an. Gibt den Weg zurueck: "nvda", "eigene", "fehler"
    oder "leer"."""
    global letzte, letzter_weg
    text = (text or "").strip()
    if not text:
        letzter_weg = "leer"
        return "leer"
    letzte = text
    if vertraulich:
        _log.info("Ansage (vertraulich, %d Zeichen)", len(text))
    else:
        _log.info("Ansage: %s", text)
    if not vertraulich:
        bruecke().neu.emit(text)

    # NVDA zuerst. Spricht es, schweigt die eigene Stimme.
    if _windows() and NVDA.laeuft() and NVDA.sprechen(text):
        letzter_weg = "nvda"
        if stimme is not None:
            _fertig_melden(stimme, text)
        return "nvda"

    if stimme is None:
        meldung = "Keine Stimme verfügbar."
        _log.error("Ansage: %s Text: %s", meldung,
                   "(vertraulich)" if vertraulich else text)
        bruecke().fehler.emit(meldung)
        letzter_weg = "fehler"
        return "fehler"
    try:
        # Nur ausdrueckliche Wuensche weiterreichen: einfache
        # Sprecher (und Attrappen) kennen nur sprich(text).
        zusatz = {}
        if pause_bestaetigen:
            zusatz["pause_bestaetigen"] = True
        if vertraulich:
            zusatz["vertraulich"] = True
        stimme.sprich(text, **zusatz)
    except Exception as fehler:
        meldung = "Die Sprachausgabe ist ausgefallen: %s" % fehler
        _log.error("Ansage: %s", meldung)
        bruecke().fehler.emit(meldung)
        letzter_weg = "fehler"
        return "fehler"
    letzter_weg = "eigene"
    return "eigene"


def abbrechen(stimme=None):
    """Haelt eine laufende Ansage an (NVDA und eigene Stimme)."""
    if _windows():
        NVDA.abbrechen()
    if stimme is not None:
        try:
            stimme.abbrechen()
        except Exception as fehler:
            _log.error("Ansage abbrechen: %s", fehler)


# ------------------------------------------------------------ Startsaetze

SATZ_ZWEITER_START = "Die Assistenz läuft schon."
SATZ_KEIN_SCHLUESSEL = ("Es ist noch kein Schlüssel für ein Sprachmodell "
                        "eingetragen. Öffne mit F vier die Einstellungen, "
                        "wähle Anbieter und trage dort den Schlüssel ein.")
SATZ_KEIN_MIKROFON = ("Ich finde kein Mikrofon. Schließe eines an oder "
                      "wähle es in den Einstellungen unter Mikrofon.")


def zweiter_start_ansagen(stimme=None, warte_ms=6000):
    """Der zweite Start schweigt nicht mehr: Er sagt, dass die
    Assistenz schon laeuft, und wartet, bis es gesprochen ist.
    Gibt den Satz zurueck."""
    weg = "fehler"
    try:
        if stimme is None:
            from assi_stimme import Stimme
            stimme = Stimme()
        weg = sage(SATZ_ZWEITER_START, stimme)
        if weg == "nvda":
            import time
            time.sleep(min(warte_ms, lesezeit_ms(SATZ_ZWEITER_START)) / 1000)
        else:
            stimme.warten(warte_ms)
    except Exception as fehler:
        _log.error("Zweiter Start: Ansage fehlgeschlagen: %s", fehler)
        bruecke().fehler.emit("Zweiter Start: %s" % fehler)
    return SATZ_ZWEITER_START


def schluessel_hinweis():
    """Der Satz, wenn kein einziger Anbieter einen Schluessel hat,
    sonst None."""
    try:
        import assi_denker
        if assi_denker.anbieter_mit_schluessel():
            return None
    except Exception as fehler:
        _log.error("Schluesselpruefung: %s", fehler)
        return None
    return SATZ_KEIN_SCHLUESSEL


def mikrofon_hinweis(hinweis=""):
    """Der Satz bei fehlendem Mikrofon: der gemeldete Hinweis, sonst
    ein fester Klartext (nie leer)."""
    return (hinweis or "").strip() or SATZ_KEIN_MIKROFON
