"""Lisa - Sprachmodelle, die mit dem Paket kommen.

Das Windows-Paket bringt das Whisper-Modell small selbst mit, in
modelle/faster-whisper-small/ neben der Assistenz.exe. Beim ersten
Start wird nichts heruntergeladen. Dieses Modul sucht den Ordner,
prueft Groesse und SHA-256 gegen modelle/PRUEFSUMMEN.txt und sagt
in Klartext, was fehlt.

Reihenfolge der Suche: erst der Paketordner, danach der Cache von
huggingface (unter Linux ~/.cache/huggingface/hub). Gibt es keinen
Paketordner, aendert sich unter Linux nichts.

Die Weckwort-Modelle (openWakeWord, ONNX) liegen in
modelle/openwakeword/. Sie werden genauso geprueft. Im Paket wird nie
nachgeladen: Fehlt der Ordner oder ein Modell, kommt ModellFehlt mit
dem Satz "Ein Weckwort-Modell fehlt. Bitte Assistenz neu installieren."
Ohne Paketordner (Linux) bleibt es beim bisherigen Weg ueber den
Cache von openWakeWord.

Format von PRUEFSUMMEN.txt, eine Zeile je Datei:
    <sha256>  <Groesse in Bytes>  <Pfad relativ zu modelle/>
Zeilen mit # am Anfang sind Kommentar.
"""

import hashlib
import logging
import os
import sys
import threading

UNTERORDNER = "modelle"
PRUEFSUMMEN = "PRUEFSUMMEN.txt"

# Ohne diese Dateien laedt faster-whisper nicht. Das Vokabular heisst
# je nach Modell vocabulary.txt oder vocabulary.json.
PFLICHT_DATEIEN = ("model.bin", "config.json", "tokenizer.json")
VOKABULAR = ("vocabulary.txt", "vocabulary.json")

# Weckwort-Modelle im Paket: modelle/openwakeword/<Datei>. Die Namen
# sind die der openWakeWord-Veroeffentlichung v0.5.1.
WECKWORT_UNTER = "openwakeword"
WECKWORT_GRUNDMODELLE = ("melspectrogram.onnx", "embedding_model.onnx")
WECKWORT_MODELLE = {
    "alexa": "alexa_v0.1.onnx",
    "hey_jarvis": "hey_jarvis_v0.1.onnx",
    "hey_mycroft": "hey_mycroft_v0.1.onnx",
    "hey_rhasspy": "hey_rhasspy_v0.1.onnx",
}

LOG = logging.getLogger("assistenz")


def log(text, art="info"):
    """Ins gemeinsame Log; scheitert das, bleibt es still."""
    try:
        LOG.log(logging.ERROR if art == "error" else logging.INFO, text)
    except Exception:
        pass


class ModellFehlt(Exception):
    """Das Spracherkennungsmodell fehlt oder ist beschaedigt.

    ansage ist der Satz fuer die Sprachausgabe, im Klartext."""

    def __init__(self, ansage, detail=""):
        super().__init__(detail or ansage)
        self.ansage = ansage
        self.detail = detail or ansage


def ist_paket():
    """Laeuft das Programm als PyInstaller-Paket?"""
    return bool(getattr(sys, "frozen", False))


def basisordner():
    """Die Ordner, in denen modelle/ liegen darf, in dieser Reihenfolge:
    ASSI_MODELLE (zum Testen und fuer eigene Ablage), das Verzeichnis
    der exe, der Entpackordner von PyInstaller, der Ordner des
    Quelltextes."""
    ordner = []
    wunsch = os.environ.get("ASSI_MODELLE")
    if wunsch:
        ordner.append(wunsch)
    if ist_paket():
        ordner.append(os.path.join(os.path.dirname(sys.executable),
                                   UNTERORDNER))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            ordner.append(os.path.join(meipass, UNTERORDNER))
    ordner.append(os.path.join(
        os.path.dirname(os.path.abspath(__file__)), UNTERORDNER))
    gesehen = []
    for o in ordner:
        if o not in gesehen:
            gesehen.append(o)
    return gesehen


def whisper_ordner(name):
    """Der Paketordner des Whisper-Modells oder None."""
    for modelle in basisordner():
        pfad = os.path.join(modelle, "faster-whisper-%s" % name)
        if os.path.isdir(pfad):
            return pfad
    return None


def pruefsummen_lesen(modelle_ordner):
    """Liest PRUEFSUMMEN.txt. Zurueck kommt {relativer Pfad: (sha256,
    Groesse)}; fehlt die Datei, ist es ein leeres Woerterbuch."""
    pfad = os.path.join(modelle_ordner, PRUEFSUMMEN)
    ergebnis = {}
    try:
        with open(pfad, encoding="utf-8") as f:
            for zeile in f:
                zeile = zeile.strip()
                if not zeile or zeile.startswith("#"):
                    continue
                teile = zeile.split(None, 2)
                if len(teile) != 3:
                    continue
                try:
                    groesse = int(teile[1])
                except ValueError:
                    continue
                ergebnis[teile[2].replace("\\", "/")] = (teile[0].lower(),
                                                         groesse)
    except OSError:
        pass
    return ergebnis


def sha256_datei(pfad, block=1024 * 1024):
    summe = hashlib.sha256()
    with open(pfad, "rb") as f:
        while True:
            stueck = f.read(block)
            if not stueck:
                break
            summe.update(stueck)
    return summe.hexdigest()


_FEHLT = ("Das Spracherkennungsmodell fehlt. "
          "Bitte Assistenz neu installieren.")
_DEFEKT = ("Das Spracherkennungsmodell ist beschädigt. "
           "Bitte Assistenz neu installieren.")


def whisper_ordner_pruefen(ordner):
    """Prueft den Modellordner. Wirft ModellFehlt mit Klartext, wenn
    eine Datei fehlt, die Groesse oder die Pruefsumme nicht passt oder
    keine Pruefsumme vorliegt. Gibt sonst None zurueck."""
    fehlend = [d for d in PFLICHT_DATEIEN
               if not os.path.isfile(os.path.join(ordner, d))]
    if not any(os.path.isfile(os.path.join(ordner, v)) for v in VOKABULAR):
        fehlend.append("vocabulary.txt")
    if fehlend:
        raise ModellFehlt(_FEHLT, "Modellordner %s: es fehlt %s"
                          % (ordner, ", ".join(fehlend)))
    modelle = os.path.dirname(ordner.rstrip("/\\"))
    unter = os.path.basename(ordner.rstrip("/\\"))
    summen = pruefsummen_lesen(modelle)
    erwartet = {k: v for k, v in summen.items()
                if k.startswith(unter + "/")}
    if not erwartet:
        raise ModellFehlt(_DEFEKT, "Keine Pruefsummen fuer %s in %s"
                          % (unter, os.path.join(modelle, PRUEFSUMMEN)))
    for rel, (soll_summe, soll_groesse) in sorted(erwartet.items()):
        datei = os.path.join(modelle, *rel.split("/"))
        if not os.path.isfile(datei):
            raise ModellFehlt(_FEHLT, "Datei fehlt: %s" % datei)
        if os.path.getsize(datei) != soll_groesse:
            raise ModellFehlt(_DEFEKT, "Falsche Groesse: %s (%d statt %d)"
                              % (datei, os.path.getsize(datei),
                                 soll_groesse))
        if sha256_datei(datei) != soll_summe:
            raise ModellFehlt(_DEFEKT, "Falsche Pruefsumme: %s" % datei)
    return None


_geprueft = {}
_sperre = threading.Lock()


def whisper_quelle(name):
    """Was an WhisperModel() uebergeben wird, und ob nur lokal gesucht
    werden darf: (pfad_oder_name, nur_lokal).

    Paketordner vorhanden: geprueft, dann dieser Pfad. Faellt die
    Pruefung durch, kommt ModellFehlt - es wird nicht still auf den
    Cache oder das Netz ausgewichen, ein beschaedigtes Modell soll
    gehoert werden.
    Kein Paketordner: der Name, damit faster-whisper den Cache nimmt.
    Im Paket (frozen) nur lokal, nie ein Download; unter Linux aus dem
    Quelltext darf es wie bisher nachladen."""
    ordner = whisper_ordner(name)
    if ordner is not None:
        with _sperre:
            if ordner not in _geprueft:
                whisper_ordner_pruefen(ordner)
                _geprueft[ordner] = True
                log("Whisper-Modell im Paket geprueft: %s" % ordner)
        return ordner, True
    return name, ist_paket()


# ------------------------------------------------ Weckwort-Modelle

_WW_FEHLT = ("Ein Weckwort-Modell fehlt. "
             "Bitte Assistenz neu installieren.")
_WW_DEFEKT = ("Ein Weckwort-Modell ist beschädigt. "
              "Bitte Assistenz neu installieren.")


def weckwort_dateien():
    """Alle Dateien, die der Paketordner openwakeword/ enthalten muss."""
    return list(WECKWORT_GRUNDMODELLE) + sorted(WECKWORT_MODELLE.values())


def weckwort_ordner():
    """Der Paketordner modelle/openwakeword oder None."""
    for modelle in basisordner():
        pfad = os.path.join(modelle, WECKWORT_UNTER)
        if os.path.isdir(pfad):
            return pfad
    return None


def weckwort_ordner_pruefen(ordner):
    """Prueft alle Weckwort-Dateien gegen PRUEFSUMMEN.txt. Wirft
    ModellFehlt mit Klartext; gibt sonst None zurueck."""
    modelle = os.path.dirname(ordner.rstrip("/\\"))
    summen = pruefsummen_lesen(modelle)
    for name in weckwort_dateien():
        datei = os.path.join(ordner, name)
        if not os.path.isfile(datei):
            raise ModellFehlt(_WW_FEHLT, "Weckwort-Datei fehlt: %s" % datei)
        soll = summen.get("%s/%s" % (WECKWORT_UNTER, name))
        if soll is None:
            raise ModellFehlt(_WW_DEFEKT, "Keine Pruefsumme fuer %s in %s"
                              % (name, os.path.join(modelle, PRUEFSUMMEN)))
        if os.path.getsize(datei) != soll[1]:
            raise ModellFehlt(_WW_DEFEKT, "Falsche Groesse: %s (%d statt %d)"
                              % (datei, os.path.getsize(datei), soll[1]))
        if sha256_datei(datei) != soll[0]:
            raise ModellFehlt(_WW_DEFEKT, "Falsche Pruefsumme: %s" % datei)
    return None


_ww_geprueft = {}


def weckwort_paket():
    """Der geprüfte Paketordner der Weckwort-Modelle, oder None, wenn
    es keinen gibt und das nur unter Linux (aus dem Quelltext) zulaessig
    ist. Im Paket ohne Ordner und bei jedem Mangel: ModellFehlt. Es wird
    nie still auf den Cache oder das Netz ausgewichen."""
    ordner = weckwort_ordner()
    if ordner is None:
        if ist_paket():
            log("Weckwort-Modelle fehlen im Paket (kein Ordner %s)"
                % WECKWORT_UNTER, "error")
            raise ModellFehlt(_WW_FEHLT, "Kein Ordner %s in %s"
                              % (WECKWORT_UNTER, basisordner()))
        return None
    with _sperre:
        if ordner not in _ww_geprueft:
            try:
                weckwort_ordner_pruefen(ordner)
            except ModellFehlt as fehler:
                log("Weckwort-Modelle: %s" % fehler.detail, "error")
                raise
            _ww_geprueft[ordner] = True
            log("Weckwort-Modelle im Paket geprueft: %s" % ordner)
    return ordner


def weckwort_modell_args(kennung):
    """Was an openwakeword.model.Model uebergeben wird:
    (wakeword_models, zusaetzliche Argumente). Ist die Kennung ein
    Paketmodell, sind es die Pfade im Paketordner samt Grundmodellen.
    Sonst (None, {}) - der Aufrufer nimmt dann den Cache wie bisher."""
    datei = WECKWORT_MODELLE.get(kennung)
    ordner = weckwort_paket()
    if ordner is None or datei is None:
        return None, {}
    return ([os.path.join(ordner, datei)],
            {"melspec_model_path": os.path.join(ordner, WECKWORT_GRUNDMODELLE[0]),
             "embedding_model_path": os.path.join(ordner, WECKWORT_GRUNDMODELLE[1])})


def weckwort_grundmodell(name):
    """Pfad eines Grundmodells (melspectrogram.onnx, embedding_model.onnx)
    aus dem Paket, oder None ausserhalb des Pakets."""
    ordner = weckwort_paket()
    return None if ordner is None else os.path.join(ordner, name)


def vergessen():
    """Fuer Tests: das Pruefergebnis verwerfen."""
    with _sperre:
        _geprueft.clear()
        _ww_geprueft.clear()


def main(argv):
    """Pruefung von aussen, fuer den Bau: python assi_modelle.py <modelle>
    [--weckwort] prueft modelle/faster-whisper-small samt
    PRUEFSUMMEN.txt. Mit --weckwort muss auch modelle/openwakeword
    vollstaendig und stimmig sein; ohne den Schalter wird der Ordner
    nur geprueft, wenn er da ist."""
    args = [a for a in argv[1:] if a != "--weckwort"]
    verlangt = len(args) != len(argv) - 1
    if len(args) != 1:
        print("Aufruf: assi_modelle.py <Ordner modelle> [--weckwort]")
        return 2
    ordner = os.path.join(args[0], "faster-whisper-small")
    try:
        whisper_ordner_pruefen(ordner)
    except ModellFehlt as fehler:
        print("FEHLER: %s" % fehler.detail)
        return 1
    print("Whisper-Modell in Ordnung: %s" % ordner)
    ww = os.path.join(args[0], WECKWORT_UNTER)
    if verlangt or os.path.isdir(ww):
        try:
            weckwort_ordner_pruefen(ww)
        except ModellFehlt as fehler:
            print("FEHLER: %s" % fehler.detail)
            return 1
        print("Weckwort-Modelle in Ordnung: %s" % ww)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
