# PATCH-MARKE: faden-freigabe-11-august
"""Lisa - Weckwort ueber openWakeWord.

Ersetzt die alte Weckworterkennung, die ueber Google lief.

Warum der Wechsel: Google bekam Zwei-Sekunden-Haeppchen und sollte
daraus ein einzelnes kurzes Wort herauslesen. Genau das kann diese
Erkennung am schlechtesten - sie ist fuer ganze Saetze gebaut. Im
Betrieb hiess das: Der Benutzer musste bruellen, und meist half auch das
nicht. Das Log zeigte dreizehnmal nicht verstanden bei Pegeln weit
ueber der Schwelle.

openWakeWord geht anders vor. Es liest keine Woerter, es vergleicht
Klangmuster. Es kennt kein Deutsch und keine Buchstaben, es kennt nur
die Form eines Klangs. Damit ist es genau fuer den Fall gebaut, an dem
Google scheitert. Der Test auf diesem Rechner ergab dreizehn Treffer
in dreissig Sekunden bei normaler Lautstaerke, mit Sicherheiten bis
0,98.

Dazu kommt: Es laeuft ortsfest, ohne Netz und ohne Wartezeit. Faellt
das Internet aus, hoert Lisa trotzdem ihren Namen.

Mehrere Modelle gleichzeitig sind vorgesehen und ausdruecklich
erwuenscht. Jedes bekommt seine eigene Schwelle: Ein langes Weckwort
wie Hey Lisa darf grosszuegig eingestellt sein, weil es kaum
zufaellig faellt. Ein kurzes wie Lisa allein braucht eine strengere
Schwelle, sonst weckt der Fernseher sie den ganzen Abend.
"""

import os
import threading
import time
from dataclasses import dataclass

import numpy as np
import sounddevice as sd
from PySide6.QtCore import QThread, Signal

import assi_einstellungen as EINST
from assi_ohr import log

try:
    from assi_ohr import _geraet
except Exception:      # Aeltere Fassung ohne feste Geraetewahl
    def _geraet():
        return None

# PATCH-MARKE: leise-woerter-14-oktober
# Die Kalibrierung aus assi_ohr kennt das gemessene Grundrauschen
# dieses Mikrofons (SCHWELLE["grund"]) - dieselbe Zahl, mit der auch
# die Aufnahme arbeitet. Hier wiederverwendet statt neu gemessen.
try:
    from assi_ohr import SCHWELLE as _AUFNAHME_SCHWELLE
except Exception:
    _AUFNAHME_SCHWELLE = {"grund": 0.00002}

RATE = 16000
# openWakeWord erwartet Bloecke von achtzig Millisekunden. Andere
# Groessen nimmt es an, rechnet dann aber ungenauer.
BLOCK = 1280

def _gewaehlt():
    konfig = EINST.weckwort_konfig()
    if konfig["art"] == "frei":
        return EINST.WECKWORT_STANDARD
    return EINST.festes_weckwort_modell(konfig["name"])


# Nach einem Treffer diese Zeit nicht erneut ausloesen. Ohne die
# Sperre zaehlt ein einziger Ruf zwanzigmal, weil das Modell alle
# achtzig Millisekunden erneut anschlaegt.
SPERRE_SEK = 2.0

# PATCH-MARKE: weckwort-regler-17-oktober
# Die Schwelle ist stufenlos (einstellungen.json, weckwort_schwelle,
# 0.20 bis 0.90, Regler im Einstellungsfenster). Sie gilt im
# Ruhezustand; waehrend Lisa spricht gilt sie minus 0.15, nie unter
# 0.20 - der eigene Lautsprecher beansprucht einen Teil des Pegels,
# den sonst des Benutzers Stimme ausnutzen koennte.
# Wie oft der laufende Faden die Einstellung neu liest.
SCHWELLE_NEU_LESEN_SEK = 0.5

# Ab diesem Wert wird waehrend des Sprechens mitgeschrieben, auch
# wenn er die Schwelle nicht erreicht - Grundlage, um die Schwelle
# spaeter an echten Versuchen nachzuziehen statt zu raten.
SPRECH_LOG_AB = 0.15
SPRECH_LOG_ABSTAND_SEK = 1.0

# PATCH-MARKE: unterbrechen-echo-08-dezember
# Warum waehrend der Ausgabe Ruhe minus 0,15 (bei Ruhe 0,50 also 0,35):
# Im Log (117 Eintraege "Weckwort-Wert beim Sprechen", Edge-Katja,
# ohne Echounterdrueckung) liegt die eigene Stimme als Einzelblock
# zwischen 0,15 und 0,39 und hat nie ausgeloest (Entprellung: zwei
# Bloecke in Folge). Echte Rufe ueber der Ausgabe lagen bei 0,46 bis
# 1,00. 0,35 liegt also knapp ueber dem Stoerbereich und unter den
# echten Rufen. Die Echounterdrueckung senkt den Stoerbereich; ob sich
# die Schwelle danach sicher senken laesst, zeigt erst das Log nach
# einigen echten Gespraechen (Zeile "Weckwort-Wert beim Sprechen").
# Bis dahin bleibt der Wert, ein Absenken waere geraten.

# Zwei aufeinanderfolgende Bloecke ueber der Schwelle, nicht nur
# einer - sonst loest ein einzelnes kurzes Geraeusch schon aus.
ENTPRELLUNG_BLOECKE = 2

# Pegelanpassung vor dem Modell: Ziel-RMS (bezogen auf den
# int16-Vollausschlag) und die hoechstzulaessige Verstaerkung.
PEGEL_ZIEL = 0.1
PEGEL_VERSTAERKUNG_MAX = 8.0


def schwellen():
    """Die beiden Schwellen (Ruhezustand, waehrend sie spricht) aus
    der eingestellten weckwort_schwelle. Bei jedem Aufruf neu gelesen."""
    import assi_einstellungen as EINST
    try:
        ruhe = EINST.weckwort_schwelle()
    except Exception as fehler:
        log("Weckwort-Schwelle nicht lesbar: %s"
            % type(fehler).__name__, "error")
        ruhe = EINST.SCHWELLE_VORGABE
    return ruhe, EINST.sprech_schwelle(ruhe)


def pegel_anpassen(block, ziel=PEGEL_ZIEL, maximal=PEGEL_VERSTAERKUNG_MAX):
    """Hebt einen Block auf den Zielpegel an - Block fuer Block, nicht
    einmal fuer die ganze Aufnahme, denn ein leiser Satzanfang und ein
    lauteres Satzende brauchen unterschiedliche Verstaerkung.

    Zwei Sicherungen: Die Verstaerkung ist auf das Achtfache
    begrenzt, sonst wuerde aus einem sehr leisen Rest Rauschen ein
    lauter werden koennte als Sprache. Und unterhalb des gemessenen
    Grundrauschens wird gar nicht erst verstaerkt (Rauschtor) - sonst
    macht die Anpassung aus Stille ein lautes Zischen, in dem das
    Modell beliebige Muster zu erkennen glaubt.

    Erwartet und liefert int16-PCM, wie es vom Mikrofon hereinkommt
    und wie openWakeWord es will."""
    if len(block) == 0:
        return block
    werte = block.astype(np.float32) / 32768.0
    pegel = float(np.sqrt(np.mean(werte ** 2)))
    rauschen = float(_AUFNAHME_SCHWELLE.get("grund", 0.00002))
    if pegel <= rauschen or pegel <= 0.0:
        return block
    faktor = min(ziel / pegel, maximal)
    if faktor <= 1.0:
        return block
    angehoben = np.clip(werte * faktor, -1.0, 1.0)
    return (angehoben * 32768.0).astype(np.int16)

# ---------------------------------------------------- Modellvorrat
#
# Das Laden der ONNX-Dateien dauert auf diesem Rechner rund zwanzig
# Sekunden. Wuerde es bei jedem Lauschbeginn geschehen, waere Lisa
# nach jeder Antwort erneut zwanzig Sekunden taub - und der Nutzer
# merkt davon nichts ausser dass sie manchmal nicht reagiert.
#
# Deshalb wird genau einmal geladen und danach gehalten. Der
# Weckwort-Faden greift auf das fertige Modell zu.
#
# Ein Modell ist zustandsbehaftet: Es merkt sich die letzten Sekunden
# Ton, um Muster ueber Blockgrenzen hinweg zu finden. Beim
# Wiederverwenden muss dieser Zustand geleert werden, sonst schlaegt
# es beim ersten Block erneut auf einen alten Ruf an.
_feste_modelle = {}
_freier_stand = None
_freie_auswahl = None
_rueckfall_gemeldet = False
_modell_sperre = threading.Lock()


def modelle_sichern(namen):
    """Sorgt dafuer, dass die ONNX-Dateien da sind, und laedt fehlende
    einmal aus dem Netz nach.

    openWakeWord bringt die Modelle nicht mit. Auf einem frisch
    eingerichteten Rechner fehlen sie, und das Weckwort bliebe stumm.
    Nach dem Herunterladen laeuft alles ohne Netz. Scheitert der
    Abruf, steht der Grund im Log, und der Aufrufer bekommt die
    ohnehin kommende Fehlermeldung des Modells."""
    try:
        import openwakeword
        from openwakeword.utils import download_models
    except Exception as e:
        log("openwakeword nicht ladbar: %s" % e, "error")
        return
    ordner = os.path.join(os.path.dirname(openwakeword.__file__),
                          "resources", "models")
    grundlagen = ("melspectrogram.onnx", "embedding_model.onnx")
    if not all(os.path.exists(os.path.join(ordner, d)) for d in grundlagen):
        log("Weckwort: Grundmodelle fehlen, lade sie herunter.")
        try:
            # Leere Liste hiesse: alle Modelle laden. Darum nur die
            # gewuenschten; sie ziehen die Grundmodelle mit.
            bekannt = [n for n in namen
                       if n in getattr(openwakeword, "MODELS", {})]
            download_models(model_names=bekannt or [EINST.WECKWORT_STANDARD])
        except Exception as e:
            log("Weckwort: Grundmodelle nicht ladbar: %s" % e, "error")
    for name in namen:
        info = getattr(openwakeword, "MODELS", {}).get(name)
        if not info:
            continue                    # eigene Datei, nicht zu laden
        ziel = info["model_path"].replace(".tflite", ".onnx")
        if os.path.exists(ziel):
            continue
        adresse = info["download_url"].replace(".tflite", ".onnx")
        log("Weckwort: Modell %s fehlt, lade es herunter." % name)
        try:
            import urllib.request
            vorlaeufig = ziel + ".teil"
            # Mit Zeitgrenze: urlretrieve wartet sonst ohne Ende, wenn
            # das Netz haengt, und der Start bliebe stumm stehen.
            with urllib.request.urlopen(adresse, timeout=15) as antwort, \
                    open(vorlaeufig, "wb") as datei:
                while True:
                    stueck = antwort.read(1024 * 256)
                    if not stueck:
                        break
                    datei.write(stueck)
            os.replace(vorlaeufig, ziel)
        except Exception as e:
            log("Weckwort: Modell %s nicht ladbar: %s" % (name, e),
                "error")


class FreieErkennung:
    """Wertet wie beim Training rohes PCM in Zwei-Sekunden-Fenstern aus."""

    def __init__(self, modell):
        self.modell = modell
        self.reset()

    def reset(self):
        from assi_weckwort_frei import FENSTER

        self.ton = np.zeros(FENSTER, dtype=np.int16)

    def predict(self, block):
        laenge = len(block)
        self.ton[:-laenge] = self.ton[laenge:]
        self.ton[-laenge:] = block
        return {self.modell.wort: self.modell.erkennen(self.ton)}

    def bestaetigen(self, wert, schwelle):
        from assi_weckwort_frei import whisper_pruefen
        from assi_whisper import modell_holen as whisper_holen

        return whisper_pruefen(self.modell, wert, self.ton, aktiv=True,
                               whisper_modell=whisper_holen(), schwelle=schwelle)


@dataclass(frozen=True)
class Modellauswahl:
    modell: object
    name: str
    frei: bool = False
    pruefung: bool = False
    hinweis: str = ""
    modell_pfad: str = ""


def _festes_modell_holen(kennung):
    if kennung not in _feste_modelle:
        from openwakeword.model import Model
        import assi_modelle as MODELLE

        # Erst der Paketordner (geprueft, nie ein Download), dann der
        # Cache von openWakeWord wie bisher. Im Paket ohne Modell wirft
        # das ModellFehlt mit Klartext-Ansage.
        pfade, extra = MODELLE.weckwort_modell_args(kennung)
        if pfade is None:
            modelle_sichern([kennung])
            pfade, extra = [kennung], {}
        _feste_modelle[kennung] = Model(wakeword_models=pfade,
                                        inference_framework="onnx", **extra)
        log("Weckwort-Modell geladen: %s" % kennung)
    return _feste_modelle[kennung]


def _rueckfall(konfig, fehler):
    global _rueckfall_gemeldet

    kennung = EINST.WECKWORT_STANDARD
    name = EINST.FESTE_WECKWOERTER[kennung]
    log("Freies Weckwort unbrauchbar (%s). Rückfall auf %s."
        % (fehler, name), "error")
    modell = _festes_modell_holen(kennung)
    EINST.weckwort_rueckfall_setzen(konfig)
    _rueckfall_gemeldet = False
    return Modellauswahl(
        modell, name, hinweis=f"Das freie Weckwort ist nicht verfügbar. "
        f"Ich höre stattdessen auf {name}.")


def modellauswahl_holen():
    """Lädt ein freies Modell bei einer Dateiänderung erneut."""
    global _freier_stand, _freie_auswahl

    with _modell_sperre:
        konfig = EINST.weckwort_konfig()
        if konfig["art"] == "fest":
            EINST.weckwort_rueckfall_setzen(None)
            _freier_stand = _freie_auswahl = None
            return Modellauswahl(
                _festes_modell_holen(EINST.festes_weckwort_modell(konfig["name"])),
                konfig["name"])

        dateifehler = None
        try:
            pfad = EINST.freies_weckwort_pfad(konfig)
            stat = pfad.stat()
            stand = (konfig, pfad, stat.st_ino, stat.st_mtime_ns, stat.st_size)
        except (OSError, TypeError, ValueError) as fehler:
            dateifehler = fehler
            stand = (konfig, type(fehler), str(fehler))
        if stand == _freier_stand:
            return _freie_auswahl

        try:
            if dateifehler is not None:
                raise dateifehler
            from assi_weckwort_frei import Modell, _woerter

            modell = Modell.laden(pfad)
            if _woerter(konfig["name"]) != _woerter(modell.wort):
                raise ValueError("Anzeigename und Modellwort stimmen nicht überein")
            erkennung = FreieErkennung(modell)
            # Prüft auch die lokalen ONNX-Grundmodelle vor der Aktivierung.
            erkennung.predict(np.zeros(BLOCK, dtype=np.int16))
            auswahl = Modellauswahl(erkennung, konfig["name"].strip(), frei=True,
                                    pruefung=konfig["pruefung"] is True,
                                    modell_pfad=konfig["modell_pfad"])
            EINST.weckwort_rueckfall_setzen(None)
            log("Freies Weckwort geladen: %s" % auswahl.name)
        except Exception as fehler:
            auswahl = _rueckfall(konfig, fehler)
        _freier_stand, _freie_auswahl = stand, auswahl
        return auswahl


def _freies_modell_ausgefallen(auswahl, fehler):
    global _freie_auswahl

    with _modell_sperre:
        if auswahl is _freie_auswahl:
            _freie_auswahl = _rueckfall(_freier_stand[0], fehler)
            return _freie_auswahl
    return modellauswahl_holen()


def modell_holen():
    return modellauswahl_holen().modell


def rueckfall_hinweis(auswahl):
    """Gibt die Rückfallansage einmal je fehlgeschlagenem Modellstand aus."""
    global _rueckfall_gemeldet

    with _modell_sperre:
        if auswahl.hinweis and not _rueckfall_gemeldet:
            _rueckfall_gemeldet = True
            return auswahl.hinweis
    return ""


def vorwaermen():
    """Laedt die Modelle beim Programmstart im Hintergrund.

    Laeuft nebenher, waehrend das Fenster aufgeht. Wer Lisa gleich in
    der ersten halben Minute anspricht, wartet dann hoechstens noch
    Bruchteile davon."""
    def arbeiten():
        try:
            modell_holen()
        except Exception as e:
            log("Weckwort-Modelle vorwaermen: %s" % e, "error")

    faden = threading.Thread(target=arbeiten, daemon=True)
    faden.start()
    return faden


_treffer_sperre = threading.Lock()
_treffer_global = [float("-inf")]


class RufEntprellung:
    """Gemeinsame Entscheidung für laufende Erkennung und Trainingstest."""

    def __init__(self, modulweit=False):
        self.folge = {}
        self._letzter_treffer = float("-inf")
        # Modulweit: Der Zeitpunkt des letzten Treffers gilt ueber neue
        # Faeden hinweg (ein neuer WeckWort-Faden sonst ohne Sperre).
        self._modulweit = bool(modulweit)

    @property
    def letzter_treffer(self):
        if self._modulweit:
            with _treffer_sperre:
                return _treffer_global[0]
        return self._letzter_treffer

    @letzter_treffer.setter
    def letzter_treffer(self, wert):
        if self._modulweit:
            with _treffer_sperre:
                _treffer_global[0] = wert
        else:
            self._letzter_treffer = wert

    def block(self, name, wert, schwelle, jetzt):
        if wert < schwelle:
            self.folge[name] = 0
            return False
        self.folge[name] = self.folge.get(name, 0) + 1
        if self.folge[name] < ENTPRELLUNG_BLOECKE:
            return False
        if self._modulweit:
            with _treffer_sperre:
                if jetzt - _treffer_global[0] < SPERRE_SEK:
                    return False
                _treffer_global[0] = jetzt
                return True
        if jetzt - self._letzter_treffer < SPERRE_SEK:
            return False
        self._letzter_treffer = jetzt
        return True


class WeckWort(QThread):
    """Lauscht ortsfest und meldet das Weckwort.

    Dieselbe Schnittstelle wie die alte Klasse: dasselbe Signal,
    dieselbe Stoppmethode, derselbe Aufruf. So bleibt der Umbau in
    lisa.py auf eine Zeile beschraenkt."""

    erkannt = Signal(str)
    stoerung = Signal(str)
    # Nur im Anzeigebetrieb (Seite Weckwort): hoechster Wert des
    # Blocks, gerade gueltige Schwelle, ueber der Schwelle (Treffer).
    wert = Signal(float, float, bool)
    # Einmalig, wenn ein gelerntes Modell da, aber unbrauchbar ist.
    hinweis = Signal(str)

    def __init__(self, weckwort="lisa", spricht=False, parent=None):
        super().__init__(parent)
        self.weckwort = weckwort
        self._auswahl = None
        self._modell_geprueft = 0.0
        # PATCH-MARKE: leise-woerter-14-oktober
        # Waehrend sie spricht, gilt die niedrigere der beiden
        # Schwellen - siehe oben. Beide werden im Lauf alle halbe
        # Sekunde neu gelesen, damit der Regler sofort wirkt.
        self.spricht = bool(spricht)
        self.anzeige = False        # True: nur Werte melden, nie wecken
        self._schwelle_ruhe, self._schwelle_sprechend = schwellen()
        self._schwelle_gelesen = 0.0
        self.letzte_schwelle = self._schwelle_ruhe
        # PATCH-MARKE: ereignis-waechter-17-oktober
        # Von Anfang an wahr, nicht erst in run(): Sonst hob run() ein
        # stoppen() auf, das vor dem Start des Fadens kam, und der Faden
        # lief weiter - jedes Stoppen wartete dann die volle Geduld.
        self._laeuft = True
        # PATCH-MARKE: stimmen-anlernen-17-oktober
        # Gelernter Klassifikator (assi_stimmen); wird zusammen mit der
        # Schwelle alle halbe Sekunde neu geprueft, ohne Neustart.
        self._klf = None
        self._klf_stand = "unbekannt"
        self._klf_geprueft = 0.0
        self._klf_gemeldet = False
        self._bloecke = 0
        self._modell = None
        self._entprellung = RufEntprellung(modulweit=True)
        self._letzter_sprech_log = 0.0

    def stoppen(self, geduld=3000):
        """Haelt den Faden an und meldet, ob er wirklich steht.

        Frueher stand hier nur wait(3000) ohne Pruefung des
        Rueckgabewerts. Wartet der Faden gerade auf einen Block
        vom Mikrofon, reichen drei Sekunden nicht immer - und
        wer das Objekt danach freigibt, bekommt von Qt
        QThread: Destroyed while thread is still running und
        einen Prozess, der ohne Meldung stirbt."""
        self._laeuft = False
        return bool(self.wait(geduld))

    def _klf_pruefen(self, jetzt):
        """Laedt den gelernten Klassifikator neu, wenn die Datei oder
        der Schalter sich geaendert hat. Ein fehlendes Modell ist
        normal; ein beschaedigtes meldet sich einmal und faellt auf das
        Basismodell zurueck. Wirft nie."""
        if jetzt - self._klf_geprueft < SCHWELLE_NEU_LESEN_SEK:
            return
        self._klf_geprueft = jetzt
        try:
            import assi_einstellungen as EINST
            import assi_stimmen as ST
            pfad = ST.modell_pfad()
            an = EINST.weckwort_gelernt_an()
            try:
                stempel = os.stat(pfad).st_mtime_ns if an else None
            except OSError:
                stempel = None
            if stempel == self._klf_stand:
                return
            self._klf_stand = stempel
            self._klf = None
            if stempel is None:
                return
            try:
                self._klf = ST.modell_laden(pfad)
                if self._klf is not None:
                    log("Gelerntes Weckwort geladen.")
            except ST.ModellDefekt as fehler:
                log("Gelerntes Weckwort unbrauchbar (%s), Basismodell "
                    "gilt." % fehler, "error")
                if not self._klf_gemeldet:
                    self._klf_gemeldet = True
                    self.hinweis.emit(
                        "Das gelernte Weckwort ist beschädigt. Ich "
                        "benutze das Standardmodell.")
        except Exception as fehler:
            self._klf = None
            log("Gelerntes Weckwort: %s" % type(fehler).__name__, "error")

    def _mit_klassifikator(self, ergebnis):
        """Der Wert jedes Modells ist mindestens so hoch wie der des
        gelernten Klassifikators (max). Fehler schalten ihn ab."""
        klf = self._klf
        if klf is None:
            return ergebnis
        self._bloecke += 1
        # Erst wenn das Fenster nur aus verarbeiteten Rahmen besteht.
        if self._bloecke < klf.fenster + 6:
            return ergebnis
        try:
            p = klf.p(self._modell.preprocessor.get_features(klf.fenster))
        except Exception as fehler:
            self._klf = None
            log("Gelerntes Weckwort ausgefallen: %s"
                % type(fehler).__name__, "error")
            return ergebnis
        return {name: max(float(w), p) for name, w in ergebnis.items()}

    def _modell_setzen(self, auswahl):
        self._auswahl = auswahl
        self._modell = auswahl.modell
        self.weckwort = auswahl.name
        self._entprellung.folge.clear()
        self._bloecke = 0
        self._modell.reset()
        if self._laeuft:
            hinweis = rueckfall_hinweis(auswahl)
            if hinweis:
                self.hinweis.emit(hinweis)

    def _modell_laden(self):
        self._modell_setzen(modellauswahl_holen())

    def _modell_pruefen(self, jetzt):
        if jetzt - self._modell_geprueft < SCHWELLE_NEU_LESEN_SEK:
            return
        self._modell_geprueft = jetzt
        auswahl = modellauswahl_holen()
        if auswahl != self._auswahl:
            self._modell_setzen(auswahl)

    # PATCH-MARKE: leise-woerter-14-oktober
    def _pruefe_block(self, ergebnis, jetzt):
        """Wertet die Vorhersage eines einzelnen Blocks aus.

        Rein auf Zahlen - ohne Mikrofon und ohne Modell testbar. Drei
        Regeln: die Schwelle richtet sich danach, ob sie gerade
        spricht; ausgeloest wird erst, wenn zwei Bloecke in Folge
        darueber liegen (Entprellung); und selbst dann erst, wenn die
        Sperrzeit seit dem letzten Treffer abgelaufen ist.

        Gibt (Name des Treffers oder None, hoechster Wert in diesem
        Block) zurueck."""
        if jetzt - self._schwelle_gelesen >= SCHWELLE_NEU_LESEN_SEK:
            self._schwelle_gelesen = jetzt
            self._schwelle_ruhe, self._schwelle_sprechend = schwellen()
        schwelle = (self._schwelle_sprechend if self.spricht
                   else self._schwelle_ruhe)
        self.letzte_schwelle = schwelle
        hoechster_block = 0.0
        for name, wert in ergebnis.items():
            if wert > hoechster_block:
                hoechster_block = wert
            if self.spricht and wert >= SPRECH_LOG_AB:
                if jetzt - self._letzter_sprech_log >= SPRECH_LOG_ABSTAND_SEK:
                    log("Weckwort-Wert beim Sprechen: %.2f" % wert)
                    self._letzter_sprech_log = jetzt
            if self._entprellung.block(name, wert, schwelle, jetzt):
                return name, hoechster_block
        return None, hoechster_block

    def run(self):
        try:
            self._modell_laden()
        except Exception as e:
            log("Weckwort-Modell laedt nicht: %s" % e, "error")
            self.stoerung.emit(getattr(e, "ansage", None)
                               or "Die Weckworterkennung ist nicht bereit.")
            return
        if not self._laeuft:
            return

        hoechster = 0.0
        letzter_bericht = time.time()

        try:
            strom = sd.InputStream(samplerate=RATE, channels=1,
                                   dtype="int16", blocksize=BLOCK,
                                   device=_geraet())
            strom.start()
        except Exception as e:
            log("Mikrofon fuer Weckwort: %s" % e, "error")
            self.stoerung.emit("Ich komme nicht an das Mikrofon.")
            return

        try:
            import assi_echo as _ECHO
            _echo = "Echounterdrueckung %s" % (
                "an" if _ECHO.aktiv() else "aus (%s)" % _ECHO.grund())
        except Exception:
            _echo = "Echounterdrueckung unbekannt"
        log("Weckwort-Faden laeuft, ortsfest ohne Netz. %s, Schwelle "
            "Ruhe %.2f, beim Sprechen %.2f."
            % (_echo, self._schwelle_ruhe, self._schwelle_sprechend))

        try:
            while self._laeuft:
                try:
                    roh, ueberlauf = strom.read(BLOCK)
                except Exception as e:
                    log("Weckwort-Lesen: %s" % e, "warning")
                    time.sleep(0.2)
                    continue
                if ueberlauf:
                    # Kommt vor, wenn der Rechner kurz beschaeftigt
                    # war. Kein Grund aufzuhoeren.
                    log("Weckwort: Tonpuffer uebergelaufen.", "warning")

                werte = np.frombuffer(roh, dtype=np.int16)  # Pegelanpassung aus, 14.10.: senkte die Modellwerte um rund 40 Prozent
                jetzt = time.time()
                try:
                    self._modell_pruefen(jetzt)
                except Exception as fehler:
                    log("Weckwort-Modellwechsel fehlgeschlagen: %s"
                        % fehler, "error")
                    self.stoerung.emit("Die Weckworterkennung ist nicht bereit.")
                    return
                try:
                    ergebnis = self._modell.predict(werte)
                except Exception as fehler:
                    if self._auswahl.frei:
                        try:
                            self._modell_setzen(
                                _freies_modell_ausgefallen(self._auswahl, fehler))
                        except Exception as ersatzfehler:
                            log("Weckwort-Rückfall fehlgeschlagen: %s"
                                % ersatzfehler, "error")
                            self.stoerung.emit("Die Weckworterkennung ist nicht bereit.")
                            return
                    else:
                        log("Weckwort-Vorhersage: %s" % fehler, "error")
                        time.sleep(0.2)
                    continue

                if not (self._auswahl.frei or self._auswahl.hinweis):
                    self._klf_pruefen(jetzt)
                    ergebnis = self._mit_klassifikator(ergebnis)
                name, wert_block = self._pruefe_block(ergebnis, jetzt)
                if wert_block > hoechster:
                    hoechster = wert_block
                if self.anzeige:
                    # Anzeigebetrieb: nur melden, nichts ausloesen.
                    self.wert.emit(float(wert_block),
                                   float(self.letzte_schwelle),
                                   name is not None)
                    continue
                if name is not None and self._auswahl.pruefung:
                    try:
                        if not self._modell.bestaetigen(ergebnis[name],
                                                       self.letzte_schwelle):
                            continue
                    except Exception as fehler:
                        log("Weckwort: Whisper-Prüfung fehlgeschlagen: %s"
                            % fehler, "error")
                        continue
                if name is not None and self._laeuft:
                    if self._auswahl.frei:
                        from assi_weckwort_training import ausloesung_merken

                        ausloesung_merken(self._auswahl.modell_pfad, self._modell.ton)
                    log("Weckwort erkannt: %s, Sicherheit %.3f"
                        % (name, ergebnis.get(name, 0.0)))
                    self._laeuft = False
                    self.erkannt.emit(self.weckwort)
                    return

                # Alle fuenfzehn Sekunden eine Zeile ins Log. Ohne sie
                # sieht man bei ausbleibender Reaktion nicht, ob das
                # Modell knapp danebenlag oder ob gar nichts ankam -
                # zwei Ursachen mit zwei verschiedenen Loesungen.
                if jetzt - letzter_bericht > 15.0:
                    log("Weckwort-Bilanz: hoechster Wert %.3f seit dem "
                        "letzten Bericht." % hoechster)
                    hoechster = 0.0
                    letzter_bericht = jetzt
        finally:
            try:
                strom.stop()
                strom.close()
            except Exception:
                pass


def probelauf(sekunden=30):
    """Zeigt die Werte des aktiven Modells zum Einstellen der Schwelle."""
    auswahl = modellauswahl_holen()
    modell = auswahl.modell
    modell.reset()
    hinweis = rueckfall_hinweis(auswahl)
    if hinweis:
        print(hinweis)
    schwelle, _ = schwellen()
    print("Probelauf ueber %d Sekunden. Sprich das Weckwort."
          % sekunden)
    start = time.time()
    hoechster = {}
    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                        blocksize=BLOCK, device=_geraet()) as strom:
        while time.time() - start < sekunden:
            roh, _ = strom.read(BLOCK)
            werte = np.frombuffer(roh, dtype=np.int16)
            for name, wert in modell.predict(werte).items():
                if wert > hoechster.get(name, 0.0):
                    hoechster[name] = wert
                if wert >= schwelle:
                    print("  %5.1f s  %s  %.3f"
                          % (time.time() - start, name, wert))
                    time.sleep(1.0)
    print()
    for name, wert in hoechster.items():
        print("Hoechster Wert fuer %s: %.4f (Schwelle %.2f)"
              % (name, wert, schwelle))


if __name__ == "__main__":
    probelauf()
