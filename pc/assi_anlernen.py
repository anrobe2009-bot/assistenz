"""Assistenz - Weckwort anlernen: Aufnahme-Ablauf, Merkmale, Training.

ABLAUF "Person anlernen" (alles gesprochen, Starton und Endton wie im
Mikrofontest, siehe assi_weckwort_test; das Weckwort weckt dabei nicht
und wird am Ende immer wieder eingeschaltet)

  a) Name (Feld im Einstellungsabschnitt; leer: "Person 1", ...)
  b) bis 30 s oder 12 gueltige Rufe des Weckworts. Gueltig: Pegel ueber der
     Sprachschwelle des Mikrofonbereichs (assi_mikrofone.STILL_RMS),
     nicht der Basiswert des Modells - gerade verfehlte Rufe sollen
     gelernt werden. Mindestens 1,2 s Abstand. Je Ruf ein Ausschnitt
     von 1,5 s um das Wortende. Mindestens 6, sonst genau eine
     Wiederholung, dann Abbruch ohne Speichern.
  c) 15 s normal sprechen ohne das Wort (bis 12 Ausschnitte) und 8 s
     Ruhe (2 Ausschnitte) als Gegenbeispiele.
  d) Speichern (atomar) und Training im Hintergrund. Alle Personen
     zusammen ein gemeinsames Modell. Danach "Vorher x von y, jetzt z
     von y" aus einer Kreuzvalidierung (jeder Ruf der neuen Person wird
     beim Test weggelassen).

Die reine Rechnung (RufErkenner, Ausschnitte, lernen_ausfuehren) hat
keine Abhaengigkeit von Qt, Mikrofon oder Modell. Ins Log kommen nur
Zahlen, nie Ton oder Namen.
"""

import logging
import time

import numpy as np

import assi_stimmen as ST

_log = logging.getLogger("assistenz.anlernen")

RATE = ST.RATE
BLOCK = ST.BLOCK
RUF_PHASE_SEK = 30.0
NEGATIV_SEK = 15.0
UMGEBUNG_SEK = 8.0
ENDE_STILLE_BLOCKS = 4            # 320 ms Ruhe nach dem Wort
RUF_BLOCKS_MIN = 2
RUF_BLOCKS_MAX = 25               # laengere Ausbrueche sind kein Ruf
SPRACHFRAKTION = 0.5


def log(text, art="info"):
    ST.log(text, art)


def sprachschwelle():
    """Dieselbe Schwelle wie "Sprache" im Mikrofonbereich."""
    try:
        import assi_mikrofone as M
        return float(M.STILL_RMS)
    except Exception:
        return 0.003


def rms(block):
    daten = np.asarray(block, dtype=np.float32) / 32768.0
    if len(daten) == 0:
        return 0.0
    return float(np.sqrt(np.mean(daten * daten)))


# ------------------------------------------------------ Rufe erkennen

class RufErkenner:
    """Bekommt Bloecke (int16, 1280) und liefert fertige Ausschnitte.

    Ein Ruf ist ein Ausbruch ueber der Sprachschwelle; er endet nach
    ENDE_STILLE_BLOCKS ruhigen Bloecken. Der Ausschnitt reicht
    CLIP_VOR_SEK vor das Wortende und CLIP_NACH_SEK dahinter."""

    def __init__(self, schwelle=None, abstand_sek=ST.RUF_ABSTAND_SEK,
                 hoechstens=ST.RUFE_HOECHST):
        self.schwelle = sprachschwelle() if schwelle is None else schwelle
        self.abstand_bloecke = int(round(abstand_sek * RATE / BLOCK))
        self.hoechstens = hoechstens
        self.clips = []
        self._bloecke = []            # (index, daten, sprache)
        self._nr = 0
        self._start = None
        self._ende = None             # Index des letzten Sprachblocks
        self._ruhig = 0
        self._letztes_ende = -10 ** 9

    @property
    def voll(self):
        return len(self.clips) >= self.hoechstens

    def block(self, daten):
        """Gibt True zurueck, wenn dabei ein Ruf abgeschlossen wurde."""
        daten = np.asarray(daten, dtype=np.int16)
        sprache = rms(daten) >= self.schwelle
        self._bloecke.append((self._nr, daten, sprache))
        # Nur so viel behalten, wie ein Ausschnitt plus Ruf braucht.
        if len(self._bloecke) > ST.CLIP_BLOCKS + RUF_BLOCKS_MAX + 8:
            del self._bloecke[0]
        fertig = False
        if sprache:
            if self._start is None:
                self._start = self._nr
            self._ende = self._nr
            self._ruhig = 0
        elif self._start is not None:
            self._ruhig += 1
            if self._ruhig >= ENDE_STILLE_BLOCKS:
                fertig = self._abschliessen()
        self._nr += 1
        return fertig

    def _abschliessen(self):
        start, ende = self._start, self._ende
        self._start = self._ende = None
        self._ruhig = 0
        laenge = ende - start + 1
        if laenge < RUF_BLOCKS_MIN or laenge > RUF_BLOCKS_MAX:
            return False
        if start - self._letztes_ende < self.abstand_bloecke:
            return False
        if self.voll:
            return False
        # Ausschnitt: 15 Bloecke bis einschliesslich Wortende, 4 danach.
        vor = ST.CLIP_BLOCKS - 4
        erster = ende + 1 - vor
        letzter = ende + 4
        nach_index = {i: d for i, d, _s in self._bloecke}
        teile = []
        for i in range(erster, letzter + 1):
            teile.append(nach_index.get(i, np.zeros(BLOCK, dtype=np.int16)))
        self.clips.append(np.concatenate(teile))
        self._letztes_ende = ende
        return True


def _segmente(audio):
    laenge = ST.CLIP_BLOCKS * BLOCK
    n = len(audio) // laenge
    return [audio[i * laenge:(i + 1) * laenge] for i in range(n)]


def _sprachanteil(segment, schwelle):
    bloecke = [segment[i:i + BLOCK]
               for i in range(0, len(segment) - BLOCK + 1, BLOCK)]
    if not bloecke:
        return 0.0
    return sum(1 for b in bloecke if rms(b) >= schwelle) / len(bloecke)


def negativ_ausschnitte(audio, hoechstens=ST.NEGATIV_MAX, schwelle=None):
    """Bis zu 12 Ausschnitte von 1,5 s aus normalem Sprechen (mindestens
    die Haelfte der Bloecke ist Sprache), gleichmaessig verteilt."""
    schwelle = sprachschwelle() if schwelle is None else schwelle
    audio = np.asarray(audio, dtype=np.int16)
    gut = [s for s in _segmente(audio)
           if _sprachanteil(s, schwelle) >= SPRACHFRAKTION]
    if len(gut) <= hoechstens:
        return gut
    schritte = np.linspace(0, len(gut) - 1, hoechstens).round().astype(int)
    return [gut[i] for i in schritte]


def umgebung_ausschnitte(audio, anzahl=ST.UMGEBUNG_CLIPS, schwelle=None):
    """Zwei Ausschnitte aus der Ruhe: die ruhigsten Stuecke, an
    verschiedenen Stellen."""
    schwelle = sprachschwelle() if schwelle is None else schwelle
    audio = np.asarray(audio, dtype=np.int16)
    segmente = _segmente(audio)
    ruhig = [s for s in segmente if _sprachanteil(s, schwelle) <= 0.1]
    wahl = ruhig if len(ruhig) >= anzahl else sorted(
        segmente, key=lambda s: rms(s))
    if len(wahl) <= anzahl:
        return list(wahl)
    schritte = np.linspace(0, len(wahl) - 1, anzahl).round().astype(int)
    return [wahl[i] for i in schritte]


# ------------------------------------------------------ Merkmale

class OwwMerkmale:
    """Merkmale und Basiswerte aus einem Ausschnitt mit einer eigenen
    Modellinstanz (nie dem Modell des Weckwort-Fadens)."""

    def __init__(self):
        import assi_oww as OWW
        from openwakeword.model import Model
        import assi_modelle as MODELLE
        namen = [OWW._gewaehlt()]
        pfade, extra = MODELLE.weckwort_modell_args(namen[0])
        if pfade is None:
            OWW.modelle_sichern(namen)
            pfade, extra = namen, {}
        self._modell = Model(wakeword_models=pfade,
                             inference_framework="onnx", **extra)

    def fenster(self, clip):
        """(Fenster (k, FENSTER, 96), Basiswerte (k,)); die ersten
        VORLAUF_BLOCKS Eintraege gehoeren zum Vorlauf aus Stille."""
        m = self._modell
        m.reset()
        daten = np.concatenate([
            np.zeros(ST.VORLAUF_BLOCKS * BLOCK, dtype=np.int16),
            np.asarray(clip, dtype=np.int16)])
        n = len(daten) // BLOCK
        fenster, basis = [], []
        for i in range(n):
            vorhersage = m.predict(daten[i * BLOCK:(i + 1) * BLOCK])
            basis.append(max(vorhersage.values()) if vorhersage else 0.0)
            fenster.append(
                m.preprocessor.get_features(ST.FENSTER)[0].copy())
        return (np.asarray(fenster, dtype=np.float32),
                np.asarray(basis, dtype=np.float32))


# ------------------------------------------------------ Training

def _merkmale_aller(positive, negative, extraktor):
    pos = [extraktor.fenster(c) for c in positive]
    neg = [extraktor.fenster(c) for c in negative]
    return pos, neg


def _trainingsmatrizen(pos, neg, ohne_pos=None, ohne_neg=()):
    """Positive: die letzten Fenster jedes Rufs (am Wortende);
    Negative: jedes zweite Fenster ab dem Vorlauf."""
    p, n = [], []
    for i, (fen, _basis) in enumerate(pos):
        if i == ohne_pos:
            continue
        p.extend(fen[-ST.POSITIV_FENSTER_ENDEN:])
    for i, (fen, _basis) in enumerate(neg):
        if i in ohne_neg:
            continue
        n.extend(fen[ST.VORLAUF_BLOCKS::2])
    return p, n


def _erkannt(klf, eintrag, schwelle):
    """(Basis erkannt, mit Klassifikator erkannt) fuer einen Ausschnitt."""
    fen, basis = eintrag
    k = ST.VORLAUF_BLOCKS
    b = bool(len(basis) > k and float(np.max(basis[k:])) >= schwelle)
    if klf is None or len(fen) <= k:
        return b, b
    p = klf.p_viele(fen[k:])
    return b, b or bool(float(np.max(p)) >= schwelle)


def lernen_ausfuehren(extraktor, schwelle, neue_kennung=None, ordner=None,
                      speichern=True, schritte=400):
    """Trainiert aus allen gespeicherten Personen und bewertet.

    Gibt ein Woerterbuch zurueck: ok, fehler, y (Rufe der neuen
    Person), vorher, nachher, fa_vorher, fa_nachher (falsche Treffer in
    Gegenbeispielen), nutzen (wird das Modell benutzt), gespeichert.
    Ohne Daten wird das Modell entfernt. Eine Bewertung gibt es nur mit
    neue_kennung; ohne sie wird ohne Pruefung gespeichert."""
    ergebnis = {"ok": False, "fehler": "", "y": 0, "vorher": 0,
                "nachher": 0, "fa_vorher": 0, "fa_nachher": 0,
                "nutzen": False, "gespeichert": False, "keine_daten": False}
    t0 = time.time()
    try:
        positive, negative, wer_p, _wer_n = ST.lade_alle_clips(
            ordner, mit_besitzer=True)
        if not positive or not negative:
            ST.modell_entfernen(ordner)
            ergebnis.update(ok=True, keine_daten=True)
            return ergebnis
        pos, neg = _merkmale_aller(positive, negative, extraktor)
        p, n = _trainingsmatrizen(pos, neg)
        klf = ST.trainieren(p, n, schritte=schritte)
        if neue_kennung is None:
            if speichern:
                klf.speichern(_pfad(ordner))
                ergebnis["gespeichert"] = True
            ergebnis.update(ok=True, nutzen=True)
            return ergebnis

        # Die Rufe der neuen Person, einer nach dem anderen weggelassen.
        neue = [i for i, w in enumerate(wer_p) if w == neue_kennung]
        ergebnis["y"] = len(neue)
        vorher = nachher = 0
        for index in neue:
            p_j, n_j = _trainingsmatrizen(pos, neg, ohne_pos=index)
            k_j = ST.trainieren(p_j, n_j, schritte=schritte)
            b, mit = _erkannt(k_j, pos[index], schwelle)
            vorher += int(b)
            nachher += int(mit)
        # Falsche Treffer: dreifache Kreuzvalidierung ueber die
        # Gegenbeispiele.
        fa_v = fa_n = 0
        for falte in range(3):
            raus = {i for i in range(len(neg)) if i % 3 == falte}
            if not raus:
                continue
            p_f, n_f = _trainingsmatrizen(pos, neg, ohne_neg=raus)
            if not n_f:
                continue
            k_f = ST.trainieren(p_f, n_f, schritte=schritte)
            for i in raus:
                b, mit = _erkannt(k_f, neg[i], schwelle)
                fa_v += int(b)
                fa_n += int(mit)
        ergebnis.update(vorher=vorher, nachher=nachher, fa_vorher=fa_v,
                        fa_nachher=fa_n)
        nutzen = nachher >= vorher and fa_n <= fa_v + 1
        ergebnis["nutzen"] = bool(nutzen)
        if nutzen and speichern:
            klf.speichern(_pfad(ordner))
            ergebnis["gespeichert"] = True
        ergebnis["ok"] = True
    except Exception as fehler:
        ergebnis["fehler"] = type(fehler).__name__
        log("Stimme lernen: %s" % type(fehler).__name__, "error")
    finally:
        log("Stimme lernen: %d Rufe, vorher %d, nachher %d, falsche "
            "Treffer %d -> %d, %.1f s"
            % (ergebnis["y"], ergebnis["vorher"], ergebnis["nachher"],
               ergebnis["fa_vorher"], ergebnis["fa_nachher"],
               time.time() - t0))
    return ergebnis


def _pfad(ordner):
    import os
    return os.path.join(ordner, ST.MODELL_NAME) if ordner \
        else ST.modell_pfad()


def ergebnis_satz(name, erg):
    """Der Satz nach dem Training."""
    if erg.get("fehler"):
        return "Das Lernen ist fehlgeschlagen."
    if erg.get("keine_daten"):
        return "Es sind keine Aufnahmen mehr da. Ich benutze wieder das Standardmodell."
    if "y" not in erg or not erg.get("y"):
        return "Fertig. Ich habe neu gelernt."
    satz = ("Fertig. Ich habe %s gelernt. Vorher habe ich %d von %d Rufen "
            "erkannt, jetzt %d von %d."
            % (name, erg["vorher"], erg["y"], erg["nachher"], erg["y"]))
    if not erg.get("nutzen"):
        satz += " Das war nicht besser, ich benutze es nicht."
    elif erg["nachher"] <= erg["vorher"]:
        satz += " Es hat nichts verbessert."
    return satz


# ------------------------------------------------------ Faeden (Qt)

def _aufnehmer_klasse():
    from PySide6.QtCore import QThread, Signal

    class Aufnehmer(QThread):
        """Nimmt auf und gibt Ausschnitte zurueck. modus: rufe, negativ,
        umgebung. Emittiert fertig(dict) mit clips und fehler."""

        fertig = Signal(object)

        def __init__(self, modus, dauer, parent=None):
            super().__init__(parent)
            self.modus = modus
            self.dauer = float(dauer)
            self._abbruch = False

        def stoppen(self):
            self._abbruch = True

        def run(self):
            ergebnis = {"clips": [], "fehler": ""}
            strom = None
            try:
                import sounddevice as sd
                import assi_oww as OWW
                strom = sd.InputStream(
                    samplerate=RATE, channels=1, dtype="int16",
                    blocksize=BLOCK, device=OWW._geraet())
                strom.start()
                erkenner = RufErkenner() if self.modus == "rufe" else None
                alles = []
                start = time.time()
                while not self._abbruch:
                    if time.time() - start >= self.dauer:
                        break
                    roh, _ = strom.read(BLOCK)
                    daten = np.asarray(roh, dtype=np.int16).reshape(-1)
                    if erkenner is not None:
                        erkenner.block(daten)
                        if erkenner.voll:
                            break
                    else:
                        alles.append(daten)
                if erkenner is not None:
                    ergebnis["clips"] = list(erkenner.clips)
                elif alles:
                    audio = np.concatenate(alles)
                    ergebnis["clips"] = (
                        negativ_ausschnitte(audio)
                        if self.modus == "negativ"
                        else umgebung_ausschnitte(audio))
            except Exception as fehler:
                log("Anlernen, Aufnahme: %s" % type(fehler).__name__,
                    "error")
                ergebnis["fehler"] = type(fehler).__name__
            finally:
                try:
                    if strom is not None:
                        strom.stop()
                        strom.close()
                except Exception:
                    pass
                self.fertig.emit(ergebnis)

    return Aufnehmer


def _lerner_klasse():
    from PySide6.QtCore import QThread, Signal

    class Lerner(QThread):
        """Trainiert im Hintergrund; die Oberflaeche bleibt bedienbar."""

        fertig = Signal(object)

        def __init__(self, schwelle, neue_kennung=None, name="",
                     parent=None):
            super().__init__(parent)
            self.schwelle = schwelle
            self.neue_kennung = neue_kennung
            self.name = name

        def run(self):
            erg = {"fehler": "Abbruch"}
            try:
                erg = lernen_ausfuehren(OwwMerkmale(), self.schwelle,
                                        self.neue_kennung)
            except Exception as fehler:
                log("Lerner: %s" % type(fehler).__name__, "error")
                erg = {"fehler": type(fehler).__name__}
            erg["name"] = self.name
            self.fertig.emit(erg)

    return Lerner


# ------------------------------------------------------ Ablauf

ANSAGE_RUFE = ("Gleich sagst du immer wieder {wort}, mit etwa zwei "
               "Sekunden Pause. Los geht es nach dem Ton.")
ANSAGE_NEGATIV = ("Jetzt sprich 15 Sekunden normal, aber ohne {wort}.")
ANSAGE_RUHE = "Jetzt bitte 8 Sekunden Ruhe."
ZU_WENIG = "Ich habe zu wenig gehört, bitte noch einmal."
ABBRUCH = ("Ich habe wieder zu wenig gehört. Ich breche ab. Es wurde "
           "nichts gespeichert.")
FEHLER = "Das Anlernen ist fehlgeschlagen. Es wurde nichts gespeichert."
LERNEN = "Ich lerne. Das dauert einen Moment."


def ablauf_klasse():
    """Der Ablauf, aufgebaut auf WeckwortTest (Testmodus, Toene, Warten
    auf Stille, try/finally-Ersatz)."""
    import assi_weckwort_test as WT

    class Anlernen(WT.WeckwortTest):

        def __init__(self, host, name="", faden_klasse=None,
                     ton_start=None, ton_ende=None, speichern=None,
                     lerner_klasse=None, schwelle=None):
            super().__init__(host, faden_klasse=None, ton_start=ton_start,
                             ton_ende=ton_ende)
            self._aufnehmer = faden_klasse
            self._name = (name or "").strip()
            self._speichern_fkt = speichern or ST.person_speichern
            self._lerner = lerner_klasse
            self._schwelle = schwelle
            self.positive = []
            self.negative = []
            self.kennung = None

        def starten(self):
            h = self.host
            if self.laeuft or getattr(h, "_telefon_laeuft", False):
                return False
            import assi_einstellungen as E

            if E.weckwort_konfig()["art"] == "frei":
                h.zustand("spricht")
                h.stimme.sprich(
                    "Dieser Dialog lernt Stimmen für feste Weckwörter an.")
                return False
            self._wort = E.weckwort()
            self.laeuft = True
            try:
                h._nachlauf.stop()
                h._im_nachlauf = False
                h._hatte_gespraech = False
                h._lauschen_stoppen()
                h.stimme.abbrechen()
                h._weckwort_test = self
                h._mikrofontest = self
                self._rufe_ansagen(ANSAGE_RUFE.format(wort=self._wort))
            except Exception as fehler:
                log("Anlernen, Start: %s" % type(fehler).__name__, "error")
                self._beenden("Das Anlernen lässt sich nicht starten.")
            return True

        def abbrechen(self):
            if self._faden is not None:
                self._faden.stoppen()
            self._beenden("Anlernen abgebrochen. Es wurde nichts "
                          "gespeichert.")

        def _messen(self, modus, nach):
            Aufnehmer = self._aufnehmer or _aufnehmer_klasse()
            dauer = {"rufe": RUF_PHASE_SEK, "negativ": NEGATIV_SEK,
                     "umgebung": UMGEBUNG_SEK}[modus]
            self._faden = Aufnehmer(modus, dauer, None)
            self._danach = self._geschuetzt(
                lambda ergebnis: self._endton(ergebnis, nach))
            slot = getattr(self.host, "_wt_phase_fertig", None)
            self._faden.fertig.connect(slot or self.phase_fertig)
            self.host.zustand("hoert")
            self._faden.start()

        def _endton(self, ergebnis, nach):
            if ergebnis.get("fehler"):
                self._beenden(FEHLER)
                return
            self._ton_ende()
            self.host._warte_auf_stille_dann(
                self._geschuetzt(lambda: nach(ergebnis)),
                hoechstens_ms=WT.STILLE_MAX_MS)

        # --- Phasen

        def _rufe_ansagen(self, text):
            self._ansage_dann_messen(text, "rufe", self._nach_rufe)

        def _nach_rufe(self, ergebnis):
            clips = list(ergebnis.get("clips") or [])
            log("Anlernen: %d gueltige Rufe, Versuch %d"
                % (len(clips), self._versuch + 1))
            if len(clips) < ST.RUFE_MINDEST:
                if self._versuch == 0:
                    self._versuch = 1
                    self._rufe_ansagen(ZU_WENIG + " " + ANSAGE_RUFE.format(wort=self._wort))
                else:
                    self._beenden(ABBRUCH)
                return
            self.positive = clips
            self._ansage_dann_messen(ANSAGE_NEGATIV.format(wort=self._wort),
                                     "negativ",
                                     self._nach_negativ)

        def _nach_negativ(self, ergebnis):
            self.negative = list(ergebnis.get("clips") or [])
            self._ansage_dann_messen(ANSAGE_RUHE, "umgebung",
                                     self._nach_ruhe)

        def _nach_ruhe(self, ergebnis):
            self.negative += list(ergebnis.get("clips") or [])
            if not self.negative:
                self._beenden(ABBRUCH)
                return
            # Erst jetzt wird gespeichert: davor bricht alles ohne Spur ab.
            self.kennung = self._speichern_fkt(self._name, self.positive,
                                               self.negative)
            name = self._name
            if not name:
                for p in ST.personen_liste():
                    if p["kennung"] == self.kennung:
                        name = p["name"]
            self._name = name
            self._beenden(LERNEN)
            starter = getattr(self.host, "_lernen_starten", None)
            if starter is not None:
                starter(self.kennung, name)

    return Anlernen
