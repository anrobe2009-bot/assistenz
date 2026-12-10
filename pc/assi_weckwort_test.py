"""Assistenz - Mikrofontest fuer das Weckwort: die Schwelle nach
des Benutzers eigener Stimme einstellen statt zu schaetzen.

ABLAUF (alles gesprochen)
Phase 1  15 Sekunden lang immer wieder das aktive Weckwort mit etwa zwei Sekunden
         Pause; je Ruf wird der hoechste Sicherheitswert des
         Weckwortmodells festgehalten (Zaehlung mit Hysterese, siehe
         RufZaehler). Unter 3 Rufen: genau eine Wiederholung, dann
         Abbruch.
Phase 2  15 Sekunden still: hoechster Wert in der Stille.
Phase 3  15 Sekunden normal sprechen, ohne das Wort: hoechster Wert.
Danach   Auswertung, Empfehlung, Frage "Soll ich diese Schwelle
         einstellen?". Gespeichert wird nur nach klarem Ja.

Das Modell ist dasselbe wie im Weckwort-Faden (assi_oww.modell_holen),
kein zweites. Der Weckwort-Faden ist waehrend des Tests angehalten,
es wird nichts ausgeloest und nichts aufgenommen. Es werden nur Zahlen
gemerkt und ins Log geschrieben, nie Ton.

Die reine Rechnung (RufZaehler, auswerten) hat keine Abhaengigkeit von
Qt, Mikrofon oder Modell und ist ohne diese testbar.
"""

import logging
import time

import assi_einstellungen as E

_log = logging.getLogger("assistenz.weckwort_test")

try:
    from assi_ohr import log as _hauptlog
except Exception:  # pragma: no cover
    _hauptlog = None


def log(text, art="info"):
    """Ins Log der Assistenz, ersatzweise ueber logging."""
    try:
        if _hauptlog is not None:
            _hauptlog(text, art)
            return
    except Exception:
        pass
    _log.log(logging.ERROR if art == "error" else logging.INFO, text)


# ------------------------------------------------------ Zahlen

# Rufzaehlung mit Hysterese (Block 338): Ein Ruf beginnt, wenn der Wert
# ueber RUF_START steigt, nachdem er vorher unter RUF_UNTEN war (oder am
# Anfang). Er endet, wenn der Wert wieder unter RUF_UNTEN faellt oder
# RUF_MAX_SEK vergangen sind. Faellt der Wert im Ruf um mehr als
# NEU_ABFALL unter den Gipfel und steigt dann gegenueber dem Minimum um
# mehr als NEU_ANSTIEG auf ueber NEU_AB, ist es ein neuer Ruf. (Die
# Mindesttiefe NEU_ABFALL fuer "nach einem Abfall" ist eine Annahme,
# damit Rauschen im Anstieg nicht als neuer Ruf zaehlt.)
RUF_START = 0.3
RUF_UNTEN = 0.15
RUF_MAX_SEK = 2.0
NEU_ABFALL = 0.1
NEU_ANSTIEG = 0.2
NEU_AB = 0.4
RUFE_MINDEST = 3
VERLAUF_AB = 0.05        # nur Punkte darueber kommen in die Logzeile
PHASE_SEK = 15.0         # jede der drei Phasen dauert 15 Sekunden
# So lange wartet der Test hoechstens auf das Ende einer Ansage oder
# eines Tons, bevor er trotzdem weitermacht (die Ansagen dauern bis
# zu etwa zehn Sekunden).
STILLE_MAX_MS = 30000

SCHWELLE_MIN = 0.4
SCHWELLE_MAX = 0.85
SPRECH_ABZUG = 0.15
SPRECH_MIN = 0.2


class RufZaehler:
    """Zaehlt Rufe aus einer Reihe von (Zeit, Wert) mit Hysterese, siehe
    die Konstanten oben. Der Wert eines Rufs ist sein Gipfel; zu jedem
    Ruf wird auch der Zeitpunkt des Gipfels gemerkt."""

    def __init__(self):
        self.rufe = []          # Gipfelwerte
        self.zeiten = []        # Zeitpunkt der Gipfel
        self._aktiv = False
        self._unten = True      # am Anfang gilt: vorher unten
        self._start = 0.0
        self._gipfel = 0.0
        self._gipfel_t = 0.0
        self._minimum = 0.0

    def _beginnen(self, wert, t):
        self._aktiv = True
        self._start = t
        self._gipfel = wert
        self._gipfel_t = t
        self._minimum = wert

    def _schliessen(self):
        if self._aktiv:
            self.rufe.append(self._gipfel)
            self.zeiten.append(self._gipfel_t)
            self._aktiv = False

    def block(self, wert, t):
        """Gibt True zurueck, wenn dabei ein Ruf abgeschlossen wurde."""
        vorher = len(self.rufe)
        if not self._aktiv:
            if wert < RUF_UNTEN:
                self._unten = True
            elif wert > RUF_START and self._unten:
                self._unten = False
                self._beginnen(wert, t)
        else:
            if wert < RUF_UNTEN:
                self._schliessen()
                self._unten = True
            elif t - self._start >= RUF_MAX_SEK:
                # Zeit um; der Wert ist noch oben, ein neuer Ruf
                # braucht erst wieder ein Absinken unter RUF_UNTEN.
                self._schliessen()
                self._unten = False
            elif (self._gipfel - self._minimum > NEU_ABFALL
                    and wert > NEU_AB
                    and wert - self._minimum > NEU_ANSTIEG):
                self._schliessen()
                self._beginnen(wert, t)
            elif wert > self._gipfel:
                self._gipfel = wert
                self._gipfel_t = t
                self._minimum = wert
            else:
                self._minimum = min(self._minimum, wert)
        return len(self.rufe) > vorher

    def ende(self):
        """Schliesst einen noch offenen Ruf (Ende der Phase)."""
        self._schliessen()


def verlauf_text(verlauf):
    """Eine Logzeile aus (Sekunden, Wert): nur Werte ueber VERLAUF_AB,
    Zeit und Wert auf eine Dezimalstelle gerundet. Nur Zahlen."""
    punkte = ["%.1f:%.1f" % (t, w) for t, w in verlauf if w > VERLAUF_AB]
    return " ".join(punkte) if punkte else "leer"


def rufe_text(rufe, zeiten):
    """Die gezaehlten Rufe mit Zeitpunkt des Gipfels, nur Zahlen."""
    if not rufe:
        return "keine"
    return ", ".join("%.1f s %.2f" % (t, w) for t, w in zip(zeiten, rufe))


ZU_WENIG = ("Ich habe zu wenig geh\u00f6rt. Warte nach jedem Ruf von {wort} etwa "
            "zwei Sekunden.")


def _zahl(x):
    """Deutsch gesprochen: 0,62."""
    return ("%.2f" % x).replace(".", ",")


def auswerten(rufe, stoer_ruhe, stoer_sprechen, wort=None):
    """Reine Auswertung mit Zahlen.

    Gibt ein Woerterbuch zurueck:
      ok         False bei zu wenigen Rufen (dann nur 'saetze')
      saetze     hoechstens vier kurze Saetze zum Sprechen
      ruhe       empfohlene Schwelle im Ruhezustand, oder None
      sprechend  empfohlene Schwelle waehrend sie spricht, oder None
    """
    rufe = [float(r) for r in rufe]
    if len(rufe) < RUFE_MINDEST:
        return {"ok": False, "ruhe": None, "sprechend": None,
                "saetze": [ZU_WENIG.format(wort=wort or E.weckwort())]}
    klein, gross = min(rufe), max(rufe)
    stoer = max(float(stoer_ruhe), float(stoer_sprechen))
    saetze = ["Deine Rufe lagen zwischen %s und %s."
              % (_zahl(klein), _zahl(gross)),
              "Der höchste Störwert war %s." % _zahl(stoer)]
    if stoer >= klein:
        saetze.append("Störung und dein Ruf liegen zu dicht "
                      "beieinander, ich empfehle keine Änderung.")
        return {"ok": True, "ruhe": None, "sprechend": None,
                "saetze": saetze}
    ruhe = (stoer + klein) / 2.0
    ruhe = max(SCHWELLE_MIN, min(SCHWELLE_MAX, ruhe))
    ruhe = round(ruhe, 2)
    sprechend = round(max(SPRECH_MIN, ruhe - SPRECH_ABZUG), 2)
    satz = ("Ich empfehle %s in Ruhe und %s, während ich spreche."
            % (_zahl(ruhe), _zahl(sprechend)))
    if ruhe > klein:
        satz += " Dein leisester Ruf liegt allerdings darunter."
    saetze.append(satz)
    return {"ok": True, "ruhe": ruhe, "sprechend": sprechend,
            "saetze": saetze}


def messwerte_loggen(rufe, stoer_ruhe, stoer_sprechen, ergebnis):
    """Ein Block 'Mikrofontest' im Log, nur Zahlen."""
    log("Mikrofontest: Rufe %s; Stoerwert Ruhe %.3f, Sprechen %.3f; "
        "Empfehlung %s"
        % (", ".join("%.3f" % r for r in rufe),
           stoer_ruhe, stoer_sprechen,
           ("%.2f / %.2f" % (ergebnis["ruhe"], ergebnis["sprechend"]))
           if ergebnis.get("ruhe") else "keine"))


def speichern_nach_ja(ja, ruhe, sprechend, speichern=None):
    """Speichert die Schwelle nur bei klarem Ja. Gibt den Satz zum
    Sprechen zurueck. speichern ist fuer Tests austauschbar."""
    if not ja:
        return "Gut, ich lasse alles, wie es ist."
    if speichern is None:
        speichern = lambda r, _s: E.setze_weckwort_schwelle(r)
    speichern(ruhe, sprechend)
    return "Gespeichert. Die neue Schwelle gilt sofort."


# ------------------------------------------------------ Messfaden

def _faden_klasse():
    from PySide6.QtCore import QThread, Signal

    class Phase(QThread):
        """Eine Messphase. modus 'rufe' zaehlt Rufe, 'max' merkt nur
        den hoechsten Wert. Dauert immer die volle Zeit. Emittiert
        fertig(dict) mit rufe, hoechster und fehler."""

        fertig = Signal(object)

        def __init__(self, modus, dauer, parent=None):
            super().__init__(parent)
            self.modus = modus
            self.dauer = float(dauer)
            self._abbruch = False

        def stoppen(self):
            self._abbruch = True

        def run(self):
            ergebnis = {"rufe": [], "zeiten": [], "verlauf": [],
                        "hoechster": 0.0, "fehler": ""}
            strom = None
            try:
                import numpy as np
                import sounddevice as sd
                import assi_oww as OWW
                modell = OWW.modell_holen()
                modell.reset()
                strom = sd.InputStream(
                    samplerate=OWW.RATE, channels=1, dtype="int16",
                    blocksize=OWW.BLOCK, device=OWW._geraet())
                strom.start()
                zaehler = RufZaehler()
                start = time.time()
                while not self._abbruch:
                    jetzt = time.time()
                    if jetzt - start >= self.dauer:
                        break
                    roh, _ = strom.read(OWW.BLOCK)
                    werte = np.frombuffer(roh, dtype=np.int16)
                    vorhersage = modell.predict(werte)
                    wert = max(vorhersage.values()) if vorhersage else 0.0
                    ergebnis["hoechster"] = max(ergebnis["hoechster"],
                                                float(wert))
                    if self.modus == "rufe":
                        zaehler.block(float(wert), jetzt - start)
                        ergebnis["verlauf"].append(
                            (jetzt - start, float(wert)))
                zaehler.ende()
                ergebnis["rufe"] = list(zaehler.rufe)
                ergebnis["zeiten"] = list(zaehler.zeiten)
            except Exception as fehler:
                log("Mikrofontest, Messung: %s" % fehler, "error")
                ergebnis["fehler"] = type(fehler).__name__
            finally:
                try:
                    if strom is not None:
                        strom.stop()
                        strom.close()
                except Exception:
                    pass
                self.fertig.emit(ergebnis)

    return Phase


# ------------------------------------------------------ Ablauf

ANSAGE_1 = ("Gleich sagst du 15 Sekunden lang immer wieder {wort}. "
            "Lass nach jedem Ruf von {wort} etwa zwei Sekunden Pause. Los geht "
            "es nach dem Ton.")
ANSAGE_2 = "Jetzt Klappe halten, 15 Sekunden."
ANSAGE_3 = ("Jetzt 15 Sekunden normal reden, aber ohne das Wort "
            "{wort}.")
ABBRUCH_ZU_WENIG = ("Ich habe wieder zu wenig geh\u00f6rt. Ich "
                    "breche den Mikrofontest ab.")
FEHLER = "Der Mikrofontest ist fehlgeschlagen."


class WeckwortTest:
    """Fuehrt den Test fuer das Hauptfenster (host) aus. Der Host stellt
    bereit: stimme.sprich/abbrechen, zustand, _nachlauf, _im_nachlauf,
    _hatte_gespraech, _lauschen_stoppen/_starten,
    _warte_auf_stille_dann, _ja_nein_erwarten.

    Jede Phase: Ansage zu Ende sprechen, auf Stille warten, Starton,
    auf das Ende des Tons warten, 15 Sekunden messen, Endton. So hoert
    das Modell nie die eigene Stimme oder die eigenen Toene."""

    def __init__(self, host, faden_klasse=None, ton_start=None,
                 ton_ende=None):
        self.host = host
        self._Phase = faden_klasse
        self._ton_start = ton_start or _ton_start_standard
        self._ton_ende = ton_ende or _ton_ende_standard
        self.laeuft = False
        self._faden = None
        self._danach = None
        self._versuch = 0
        self._wort = E.weckwort()
        self.rufe = []
        self.stoer_ruhe = 0.0
        self.stoer_sprechen = 0.0

    # --- Start und Ende (try/finally-Ersatz fuer asynchronen Ablauf)

    def starten(self):
        h = self.host
        if self.laeuft or getattr(h, "_telefon_laeuft", False):
            return False
        self.laeuft = True
        try:
            # Weckwort-Ausloesung und Nachfrage-Fenster sauber aus.
            h._nachlauf.stop()
            h._im_nachlauf = False
            h._hatte_gespraech = False
            h._lauschen_stoppen()
            h.stimme.abbrechen()
            h._weckwort_test = self
            h._mikrofontest = self
            hinweis = ""
            if self._Phase is None and E.weckwort_konfig()["art"] == "frei":
                import assi_oww as OWW

                auswahl = OWW.modellauswahl_holen()
                hinweis = OWW.rueckfall_hinweis(auswahl)
            self._wort = E.weckwort()
            ansage = ANSAGE_1.format(wort=self._wort)
            self._phase1_ansagen(f"{hinweis} {ansage}".strip())
        except Exception as fehler:
            log("Mikrofontest, Start: %s" % fehler, "error")
            self._beenden("Der Mikrofontest l\u00e4sst sich nicht "
                          "starten.")
        return True

    def _beenden(self, satz=None, lauschen=True):
        """Immer am Ende: Weckwort und Nachfrage-Fenster wieder an,
        auch nach Abbruch oder Fehler."""
        h = self.host
        self.laeuft = False
        self._faden = None
        self._danach = None
        h._weckwort_test = None
        h._mikrofontest = None
        if satz:
            try:
                h.zustand("spricht")
                h.stimme.sprich(satz)
            except Exception as fehler:
                log("Mikrofontest, Ansage: %s" % fehler, "error")
        if lauschen:
            try:
                h._lauschen_starten()
            except Exception as fehler:
                log("Mikrofontest, Weckwort wieder an: %s" % fehler,
                    "error")

    def abbrechen(self):
        if self._faden is not None:
            self._faden.stoppen()
        self._beenden("Mikrofontest abgebrochen.")

    # --- Bausteine

    def _geschuetzt(self, funktion):
        def lauf(*args):
            if not self.laeuft:
                return
            try:
                funktion(*args)
            except Exception as fehler:
                log("Mikrofontest: %s" % fehler, "error")
                self._beenden(FEHLER)
        return lauf

    def _ansage_dann_messen(self, text, modus, nach):
        """Ansage sprechen; erst wenn sie verklungen ist, Starton;
        erst wenn der Ton verklungen ist, messen; danach Endton."""
        h = self.host
        h.zustand("spricht")
        h.stimme.sprich(text)
        h._warte_auf_stille_dann(
            self._geschuetzt(lambda: self._starton(modus, nach)),
            hoechstens_ms=STILLE_MAX_MS)

    def _starton(self, modus, nach):
        self._ton_start()
        self.host._warte_auf_stille_dann(
            self._geschuetzt(lambda: self._messen(modus, nach)),
            hoechstens_ms=STILLE_MAX_MS)

    def _messen(self, modus, nach):
        Phase = self._Phase or _faden_klasse()
        dauer = PHASE_SEK
        self._faden = Phase("rufe" if modus == "rufe" else "max",
                            dauer, None)
        self._danach = self._geschuetzt(
            lambda ergebnis: self._endton(ergebnis, nach))
        # Das Signal kommt aus dem Messfaden. Ein Slot des Hauptfensters
        # (Qt-Objekt) wird im Hauptfaden ausgefuehrt; ohne ihn (Tests)
        # wird die Funktion direkt gerufen.
        slot = getattr(self.host, "_wt_phase_fertig", None)
        self._faden.fertig.connect(slot or self.phase_fertig)
        self.host.zustand("hoert")
        self._faden.start()

    def phase_fertig(self, ergebnis):
        danach, self._danach = self._danach, None
        if danach is not None:
            danach(ergebnis)

    def _endton(self, ergebnis, nach):
        if ergebnis.get("fehler"):
            self._beenden(FEHLER)
            return
        self._ton_ende()
        self.host._warte_auf_stille_dann(
            self._geschuetzt(lambda: nach(ergebnis)),
            hoechstens_ms=STILLE_MAX_MS)

    # --- Phasen

    def _phase1_ansagen(self, text):
        self._ansage_dann_messen(text, "rufe", self._nach1)

    def _nach1(self, ergebnis):
        self.rufe = list(ergebnis.get("rufe") or [])
        log("Mikrofontest Phase 1 Verlauf (Sekunde:Wert): %s"
            % verlauf_text(ergebnis.get("verlauf") or []))
        log("Mikrofontest Phase 1 Rufe: %s"
            % rufe_text(self.rufe, ergebnis.get("zeiten") or []))
        if len(self.rufe) < RUFE_MINDEST:
            log("Mikrofontest: nur %d Rufe gezaehlt, Versuch %d"
                % (len(self.rufe), self._versuch + 1))
            if self._versuch == 0:
                # Genau einmal wiederholen.
                self._versuch = 1
                self._phase1_ansagen((ZU_WENIG + " " + ANSAGE_1).format(
                    wort=self._wort))
            else:
                self._beenden(ABBRUCH_ZU_WENIG)
            return
        self._ansage_dann_messen(ANSAGE_2, "max", self._nach2)

    def _nach2(self, ergebnis):
        self.stoer_ruhe = float(ergebnis.get("hoechster") or 0.0)
        self._ansage_dann_messen(ANSAGE_3.format(wort=self._wort), "max",
                                 self._nach3)

    def _nach3(self, ergebnis):
        self.stoer_sprechen = float(ergebnis.get("hoechster") or 0.0)
        erg = auswerten(self.rufe, self.stoer_ruhe, self.stoer_sprechen, self._wort)
        messwerte_loggen(self.rufe, self.stoer_ruhe,
                         self.stoer_sprechen, erg)
        text = " ".join(erg["saetze"])
        if not erg["ruhe"]:
            self._beenden(text)
            return
        # Test zu Ende: Weckwort-Faden und Nachfrage-Fenster duerfen
        # wieder arbeiten; die Antwort auf die Frage nimmt das
        # Nachfrage-Fenster (oder das Weckwort gefolgt von „ja“) entgegen.
        ruhe, sprechend = erg["ruhe"], erg["sprechend"]
        self._beenden(text + " Soll ich diese Schwelle einstellen?",
                      lauschen=False)
        self.host._ja_nein_erwarten(
            lambda ja: speichern_nach_ja(ja, ruhe, sprechend))


def _ton_start_standard():
    try:
        from assi_ton import DIENST
        DIENST.beep(880, 120)
    except Exception as fehler:
        log("Mikrofontest, Starton: %s" % fehler, "warning")


def _ton_ende_standard():
    try:
        from assi_ton import DIENST
        DIENST.beep(520, 160)
    except Exception as fehler:
        log("Mikrofontest, Endton: %s" % fehler, "warning")
