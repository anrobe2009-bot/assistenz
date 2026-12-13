"""Lisa - Modelle fuers Windows-Paket beim Bau holen und pruefen.

Wird vom Workflow (windows-paket.yml) vor PyInstaller aufgerufen:

    python modell_laden.py modelle            # Whisper small -> modelle/
    python modell_laden.py weckwort modelle   # openWakeWord-Modelle -> modelle/openwakeword

Whisper: laedt Systran/faster-whisper-small in der festgelegten
Revision, vergleicht Groesse und SHA-256 jeder Datei mit den hier
eingetragenen Werten und schreibt modelle/PRUEFSUMMEN.txt. Stimmt
etwas nicht, bricht der Bau mit Fehlercode ab - ein Paket ohne
ganzes Modell soll gar nicht erst entstehen.

Weckwort: laedt die ONNX-Modelle aus der Veroeffentlichung v0.5.1 von
openWakeWord (Alexa, Hey Jarvis, Hey Mycroft, Hey Rhasspy sowie die
Hilfsmodelle melspectrogram und embedding_model), vergleicht Groesse
und SHA-256 mit den hier eingetragenen Werten und haengt sie an
modelle/PRUEFSUMMEN.txt an.

Lizenz des Whisper-Modells: MIT (Systran/faster-whisper-small, OpenAI
Whisper). Lizenz der Weckwort-Modelle: CC BY-NC-SA 4.0, nur
nichtkommerziell (Angabe im README von openWakeWord, Abschnitt License).
"""

import logging
import os
import shutil
import sys

import assi_modelle as M

LOG = logging.getLogger("modell_laden")

REPO = "Systran/faster-whisper-small"
# Festgelegter Stand des Modells auf Hugging Face. Die Werte darunter
# sind an genau diesem Stand gemessen.
REVISION = "536b0662742c02347bc0e980a01041f333bce120"
ZIELORDNER = "faster-whisper-small"
DATEIEN = {
    "config.json": ("b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828", 2370),
    "model.bin": ("3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671", 483546902),
    "tokenizer.json": ("fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab", 2203239),
    "vocabulary.txt": ("34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913", 459861),
}

WECKWORT_QUELLE = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"
# Gemessen an den Dateien dieser Veroeffentlichung (13.12.2026).
WECKWORT_DATEIEN = {
    "alexa_v0.1.onnx": ("6ff566a01d12670e8d9e3c59da32651db1575d17272a601b7f8a39283dfbae3e", 854246),
    "embedding_model.onnx": ("70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f", 1326578),
    "hey_jarvis_v0.1.onnx": ("94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb", 1271370),
    "hey_mycroft_v0.1.onnx": ("c2a311e8fa1338de89c31b3b46dc4dffd4af2f9a8d6ddead48893c2d301b1f18", 857691),
    "hey_rhasspy_v0.1.onnx": ("5a9b3ed3be2910e35780e097905aa9f35a9c10038df47914cf2b3ec4d670f6ea", 204081),
    "melspectrogram.onnx": ("ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f", 1087958),
}


def dateien_pruefen(ordner, soll=None):
    """Vergleicht die Dateien im Ordner mit den Sollwerten. Gibt die
    Liste der Abweichungen zurueck (leer = alles in Ordnung)."""
    soll = DATEIEN if soll is None else soll
    fehler = []
    for name, (summe, groesse) in sorted(soll.items()):
        pfad = os.path.join(ordner, name)
        if not os.path.isfile(pfad):
            fehler.append("fehlt: %s" % name)
        elif os.path.getsize(pfad) != groesse:
            fehler.append("falsche Groesse: %s (%d statt %d)"
                          % (name, os.path.getsize(pfad), groesse))
        elif M.sha256_datei(pfad) != summe:
            fehler.append("falsche Pruefsumme: %s" % name)
    return fehler


def pruefsummen_schreiben(modelle_ordner, unterordner=ZIELORDNER, soll=None):
    soll = DATEIEN if soll is None else soll
    zeilen = ["# SHA-256, Groesse in Bytes, Pfad. Quelle: %s, Revision %s"
              % (REPO, REVISION)]
    for name, (summe, groesse) in sorted(soll.items()):
        zeilen.append("%s  %d  %s/%s" % (summe, groesse, unterordner, name))
    pfad = os.path.join(modelle_ordner, M.PRUEFSUMMEN)
    with open(pfad, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(zeilen) + "\n")
    return pfad


def whisper_laden(modelle_ordner):
    from huggingface_hub import snapshot_download
    ziel = os.path.join(modelle_ordner, ZIELORDNER)
    os.makedirs(ziel, exist_ok=True)
    snapshot_download(repo_id=REPO, revision=REVISION, local_dir=ziel,
                      allow_patterns=list(DATEIEN))
    # Hugging Face legt im Zielordner einen Merkordner an; er gehoert
    # nicht ins Paket.
    shutil.rmtree(os.path.join(ziel, ".cache"), ignore_errors=True)
    fehler = dateien_pruefen(ziel)
    if fehler:
        raise SystemExit("Whisper-Modell fehlerhaft: " + "; ".join(fehler))
    pfad = pruefsummen_schreiben(modelle_ordner)
    gesamt = sum(g for _, g in DATEIEN.values())
    print("Whisper small geprueft (%d Dateien, %.1f MB). %s"
          % (len(DATEIEN), gesamt / 1e6, pfad))


def weckwort_pruefsummen_anhaengen(modelle_ordner, soll=None):
    """Haengt die Weckwort-Zeilen an PRUEFSUMMEN.txt an; vorhandene
    openwakeword/-Zeilen werden ersetzt, die Whisper-Zeilen bleiben."""
    soll = WECKWORT_DATEIEN if soll is None else soll
    pfad = os.path.join(modelle_ordner, M.PRUEFSUMMEN)
    zeilen = []
    try:
        with open(pfad, encoding="utf-8") as f:
            zeilen = [z.rstrip("\n") for z in f
                      if "  %s/" % M.WECKWORT_UNTER not in z
                      and not z.startswith("# openWakeWord")]
    except OSError:
        pass
    zeilen.append("# openWakeWord v0.5.1 (CC BY-NC-SA 4.0, nur nichtkommerziell): "
                  "SHA-256, Groesse in Bytes, Pfad")
    for name, (summe, groesse) in sorted(soll.items()):
        zeilen.append("%s  %d  %s/%s" % (summe, groesse, M.WECKWORT_UNTER, name))
    with open(pfad, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(zeilen) + "\n")
    return pfad


def _herunterladen(adresse, ziel, versuche=3):
    import time
    import urllib.request
    letzter = None
    for versuch in range(1, versuche + 1):
        try:
            with urllib.request.urlopen(adresse, timeout=60) as antwort, \
                    open(ziel, "wb") as datei:
                shutil.copyfileobj(antwort, datei)
            return
        except Exception as fehler:        # Netz: es gibt mehrere Versuche
            letzter = fehler
            LOG.warning("Download %s, Versuch %d: %s", adresse, versuch, fehler)
            time.sleep(2 * versuch)
    raise SystemExit("Download gescheitert: %s (%s)" % (adresse, letzter))


def weckwort_laden(modelle_ordner):
    """Holt die openWakeWord-Modelle in modelle/openwakeword, prueft
    Groesse und SHA-256 und traegt sie in PRUEFSUMMEN.txt ein. Das Paket
    laedt beim ersten Start nichts nach."""
    ziel = os.path.join(modelle_ordner, M.WECKWORT_UNTER)
    os.makedirs(ziel, exist_ok=True)
    for name in sorted(WECKWORT_DATEIEN):
        _herunterladen(WECKWORT_QUELLE + name, os.path.join(ziel, name))
    fehler = dateien_pruefen(ziel, WECKWORT_DATEIEN)
    if fehler:
        raise SystemExit("Weckwort-Modelle fehlerhaft: " + "; ".join(fehler))
    fehlt = [n for n in M.weckwort_dateien() if n not in WECKWORT_DATEIEN]
    if fehlt:
        raise SystemExit("Weckwort-Liste unvollstaendig: " + ", ".join(fehlt))
    pfad = weckwort_pruefsummen_anhaengen(modelle_ordner)
    gesamt = sum(g for _, g in WECKWORT_DATEIEN.values())
    print("Weckwort-Modelle geprueft (%d Dateien, %.1f MB). %s"
          % (len(WECKWORT_DATEIEN), gesamt / 1e6, pfad))


def main(argv):
    logging.basicConfig(level=logging.INFO)
    try:
        if len(argv) >= 3 and argv[1] == "modelle":
            whisper_laden(argv[2])
        elif len(argv) >= 3 and argv[1] == "weckwort":
            weckwort_laden(argv[2])
        else:
            raise SystemExit("Aufruf: modell_laden.py modelle <Ordner> | weckwort <Ordner>")
    except SystemExit:
        raise
    except Exception:
        LOG.exception("Modell laden gescheitert")
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv)
