"""Aufnahmen, Trainingsablauf und lokale Speicherung für das freie Weckwort."""

import logging
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4
from zipfile import BadZipFile

import numpy as np

import assi_einstellungen as E
import assi_weckwort_frei as Frei
from assi_plattform import datenordner

_log = logging.getLogger("assistenz.weckwort_training")

ORDNER = "weckwort_training"
SPERRENDATEI = "mikrofon.lock"
RUFE_MIN = 2
RUFE_EMPFOHLEN = 4
HINTERGRUND_SEK = 20
TEST_RUFE = 10
TEST_RUF_SEK = 2.4
WARNUNG = "Kurze Namen lösen öfter versehentlich aus."


class Schritt(Enum):
    NAME = auto()
    RUFE = auto()
    GEGENBEISPIELE = auto()
    TRAINIEREN = auto()
    TESTEN = auto()
    ERGEBNIS = auto()


def trainingsordner():
    return Path(datenordner()) / ORDNER


def namen_hinweis(name):
    name = Frei._weckwort(name)
    return WARNUNG if sum(zeichen.isalpha() for zeichen in name) < 5 else ""


def _npz_speichern(pfad, **daten):
    datei = NamedTemporaryFile(dir=pfad.parent, delete=False)
    temp = Path(datei.name)
    try:
        with datei:
            np.savez_compressed(datei, **daten)
        temp.replace(pfad)
    finally:
        temp.unlink(missing_ok=True)


def _eigener_ordner(modell_pfad):
    if not isinstance(modell_pfad, str):
        return None
    pfad = Path(modell_pfad)
    if len(pfad.parts) != 3 or pfad.parts[0] != ORDNER or pfad.name != "modell.json":
        return None
    try:
        if UUID(pfad.parent.name).hex == pfad.parent.name:
            return trainingsordner() / pfad.parent.name
    except ValueError:
        pass
    return None


def _bundle_entfernen(ordner):
    if ordner is None or ordner.is_symlink():
        return
    try:
        for name in ("modell.json", "beispiele.npz"):
            (ordner / name).unlink(missing_ok=True)
        ordner.rmdir()
    except OSError:
        _log.warning("Trainingsordner ließ sich nicht aufräumen.", exc_info=True)


def ausloesung_merken(modell_pfad, audio):
    """Ersetzt den letzten bestätigten Treffer des laufenden freien Modells."""
    try:
        ordner = trainingsordner()
        ordner.mkdir(parents=True, exist_ok=True)
        _npz_speichern(ordner / "letzte_ausloesung.npz",
                       modell_pfad=str(modell_pfad), kennung=uuid4().hex,
                       audio=Frei._pcm(audio))
    except (OSError, ValueError):
        _log.warning("Letzte Weckwort-Auslösung ließ sich nicht merken.",
                     exc_info=True)


@dataclass(frozen=True)
class Testergebnis:
    treffer: int
    fehlalarme: int

    def text(self):
        urteil = "noch unsicher, bitte nachtrainieren"
        if self.treffer >= 9 and self.fehlalarme == 0:
            urteil = "sehr gut"
        elif self.treffer >= 7 and self.fehlalarme <= 1:
            urteil = "ordentlich"
        return (f"Erkannt {self.treffer} von {TEST_RUFE}. "
                f"Fehlalarme in {HINTERGRUND_SEK} Sekunden ohne Weckwort: "
                f"{self.fehlalarme}. Ergebnis: {urteil}.")


class Training:
    def __init__(self):
        self.konfig = E.weckwort_konfig()
        self.wort_wechseln()
        pfad = self.konfig["modell_pfad"]
        archiv = _eigener_ordner(pfad)
        frei = self.konfig["art"] == "frei"
        if frei:
            try:
                self.name = Frei._weckwort(self.konfig["name"])
            except ValueError:
                self.ladehinweis = "Der gespeicherte Weckwortname ist ungültig."
        if (frei and self.name) or (not frei and archiv):
            try:
                modell = Frei.Modell.laden(E.freies_weckwort_pfad(self.konfig))
                if frei and Frei._woerter(self.name) != Frei._woerter(modell.wort):
                    raise ValueError("Anzeigename und Modellwort stimmen nicht überein.")
                self.name = self.name or modell.wort
                self.modell = modell
            except (OSError, ValueError, TypeError):
                self.ladehinweis = "Das gespeicherte Modell ließ sich nicht laden."
        if archiv and self.name:
            try:
                self._beispiele_laden(archiv / "beispiele.npz")
            except (OSError, ValueError, KeyError, BadZipFile):
                self.ladehinweis += (" Die bisherigen Aufnahmen ließen sich nicht laden. "
                                     "Für neues Training sind neue Aufnahmen nötig.")
                self.ladehinweis = self.ladehinweis.strip()

    def _beispiele_laden(self, pfad):
        with np.load(pfad, allow_pickle=False) as daten:
            rufe = daten["rufe"]
            negativ = Frei._pcm(daten["negativ"])
            if rufe.dtype != np.int16 or rufe.ndim != 2 or rufe.shape[1] != Frei.FENSTER:
                raise ValueError("Ungültige Weckwort-Aufnahmen.")
            self.rufe = list(rufe)
            self.negativ = negativ

    def wort_wechseln(self):
        self.name = ""
        self.rufe = []
        self.negativ = np.empty(0, dtype=np.int16)
        self.modell = None
        self.ergebnis = None
        self.ladehinweis = ""
        self.geaendert = False
        self._falschalarm = None

    @property
    def schritt(self):
        if not self.name:
            return Schritt.NAME
        if self.modell is not None:
            return Schritt.TESTEN if self.ergebnis is None else Schritt.ERGEBNIS
        if len(self.rufe) < RUFE_MIN:
            return Schritt.RUFE
        if not self.trainierbar:
            return Schritt.GEGENBEISPIELE
        return Schritt.TRAINIEREN

    @property
    def trainierbar(self):
        return (bool(self.name) and len(self.rufe) >= RUFE_MIN
                and self.negativ.size >= Frei.MIN_NEGATIV_SEK * Frei.RATE)

    def name_setzen(self, name):
        hinweis = namen_hinweis(name)
        self.name = name.strip()
        return hinweis

    def _daten_geaendert(self):
        self.modell = None
        self.ergebnis = None
        self.geaendert = True

    def ruf_hinzufuegen(self, ton, nummer=None):
        ton = Frei._pcm(ton)
        if len(ton) != Frei.FENSTER or not np.any(ton):
            raise ValueError("Ich habe keinen vollständigen Ruf aufgenommen. Bitte nochmal.")
        if nummer is None:
            self.rufe.append(ton)
        else:
            self.rufe[nummer] = ton
        self._daten_geaendert()

    def hintergrund_hinzufuegen(self, ton):
        ton = Frei._pcm(ton)
        if len(ton) < Frei.MIN_NEGATIV_SEK * Frei.RATE or not np.any(ton):
            raise ValueError("Ich habe zu wenig Hintergrund aufgenommen. Bitte nochmal.")
        self._negativ_hinzufuegen(ton)

    def _negativ_hinzufuegen(self, ton):
        self.negativ = np.concatenate((self.negativ, ton))
        self._daten_geaendert()

    def falschalarm_moeglich(self):
        name = self.konfig["name"]
        return (self.konfig["art"] == "frei" and bool(self.name)
                and isinstance(name, str) and self.name == name.strip())

    def falschalarm_hinzufuegen(self):
        if not self.falschalarm_moeglich():
            raise ValueError("Für dieses Wort ist noch keine Auslösung gespeichert.")
        try:
            with np.load(trainingsordner() / "letzte_ausloesung.npz", allow_pickle=False) as daten:
                modell_pfad = daten["modell_pfad"].item()
                kennung = daten["kennung"].item()
                audio = Frei._pcm(daten["audio"])
        except FileNotFoundError as fehler:
            raise ValueError("Für dieses Wort ist noch keine Auslösung gespeichert.") from fehler
        except (OSError, ValueError, KeyError, BadZipFile) as fehler:
            raise ValueError("Die letzte Auslösung ließ sich nicht lesen.") from fehler
        if modell_pfad != self.konfig["modell_pfad"]:
            raise ValueError("Für dieses Modell ist noch keine Auslösung gespeichert.")
        if kennung == self._falschalarm:
            raise ValueError("Diese Auslösung ist schon in den Gegenbeispielen.")
        if len(audio) != Frei.FENSTER:
            raise ValueError("Die gespeicherte Auslösung ist unvollständig.")
        self._negativ_hinzufuegen(audio)
        self._falschalarm = kennung

    def modell_berechnen(self):
        if not self.trainierbar:
            raise ValueError("Nimm mindestens zwei Rufe und etwa zwanzig Sekunden Hintergrund auf.")
        return Frei.trainieren(self.rufe, self.negativ, self.name)

    def gelernt(self, modell):
        self.modell = modell
        self.ergebnis = None
        self.geaendert = True

    def speichern(self):
        if self.modell is None:
            raise ValueError("Bitte trainiere dein Wort zuerst.")
        daten = E.lade_einstellungen()
        konfig = E.weckwort_konfig(daten)
        alt = _eigener_ordner(konfig["modell_pfad"])
        neu = None
        try:
            if self.geaendert:
                ordner = trainingsordner() / uuid4().hex
                ordner.mkdir(parents=True)
                neu = ordner
                self.modell.speichern(neu / "modell.json")
                _npz_speichern(neu / "beispiele.npz",
                               rufe=np.stack(self.rufe), negativ=self.negativ)
            pfad = self.konfig["modell_pfad"]
            if neu is not None:
                pfad = (Path(ORDNER) / neu.name / "modell.json").as_posix()
            konfig.update(art="frei", name=self.name, modell_pfad=pfad)
            daten["weckwort"] = konfig
            E.speichere_einstellungen(daten)
        except Exception:
            _bundle_entfernen(neu)
            raise
        self.konfig = konfig
        self.geaendert = False
        if neu is not None:
            # Die Einstellungen-Sicherung verweist auf das vorherige Modell.
            for datei in neu.parent.glob("*/modell.json"):
                rel = datei.relative_to(neu.parent.parent).as_posix()
                ordner = _eigener_ordner(rel)
                if ordner not in (neu, alt):
                    _bundle_entfernen(ordner)

    def alexa_zurueckstellen(self):
        daten = E.lade_einstellungen()
        konfig = E.weckwort_konfig(daten)
        konfig.update(art="fest", name=E.FESTE_WECKWOERTER[E.WECKWORT_STANDARD])
        daten["weckwort"] = konfig
        E.speichere_einstellungen(daten)
        self.konfig = konfig


class Mikrofon:
    """Liest das gewählte Mikrofon in Blöcken, auch mit einer Testquelle."""

    def __init__(self, quelle=None):
        self.quelle = quelle

    @staticmethod
    def _standardquelle():
        import sounddevice as sd
        from assi_ohr import _geraet

        return sd.InputStream(samplerate=Frei.RATE, channels=1, dtype="int16",
                              blocksize=Frei.SCHRITT, device=_geraet())

    def aufnehmen(self, sekunden, fortschritt, abgebrochen):
        gesamt = rest = round(sekunden * Frei.RATE)
        teile = []
        with (self.quelle or self._standardquelle)() as strom:
            while rest and not abgebrochen():
                groesse = min(rest, Frei.SCHRITT)
                roh, ueberlauf = strom.read(groesse)
                if ueberlauf:
                    raise ValueError("Die Aufnahme hatte Aussetzer. Bitte nochmal.")
                block = np.frombuffer(roh, dtype=np.int16).copy()
                if len(block) != groesse:
                    raise ValueError("Die Aufnahme war unvollständig. Bitte nochmal.")
                teile.append(block)
                rest -= groesse
                pegel = int(round(100 * np.max(np.abs(block.astype(np.int32))) / 32768))
                fortschritt(pegel, 1 - rest / gesamt)
        return None if rest else np.concatenate(teile)


def test_auswerten(modell, rufe, hintergrund, pruefung=False, abgebrochen=lambda: False):
    """Wertet neue Aufnahmen mit der Schwelle und Entprellung aus dem Betrieb aus."""
    from assi_oww import RufEntprellung

    if len(rufe) != TEST_RUFE:
        raise ValueError(f"Bitte {TEST_RUFE} getrennte Testrufe aufnehmen.")
    schwelle = E.weckwort_schwelle()

    def ausloesungen(ton, maximal_eine):
        # Auch die Erkennung im Betrieb startet mit einem Fenster aus Stille.
        ton = np.pad(Frei._pcm(ton), (Frei.FENSTER - Frei.SCHRITT, 0))
        folge = RufEntprellung()
        anzahl = index = 0
        for reihe in Frei._fensterreihen(ton):
            if abgebrochen():
                break
            for wert in modell._werte(reihe):
                start = index * Frei.SCHRITT
                index += 1
                if not folge.block(modell.wort, wert, schwelle, start / Frei.RATE):
                    continue
                if pruefung:
                    from assi_whisper import modell_holen

                    if not Frei.whisper_pruefen(
                            modell, wert, ton[start:start + Frei.FENSTER],
                            aktiv=True, whisper_modell=modell_holen(), schwelle=schwelle):
                        continue
                anzahl += 1
                if maximal_eine:
                    return anzahl
        return anzahl

    treffer = sum(ausloesungen(ruf, True) for ruf in rufe if not abgebrochen())
    fehlalarme = ausloesungen(hintergrund, False) if not abgebrochen() else 0
    return Testergebnis(treffer, fehlalarme)
