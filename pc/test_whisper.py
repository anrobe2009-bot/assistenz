"""Wie schnell ist faster-whisper auf diesem Rechner.

Der Anlass: Die Spracherkennung ueber Google schwankte an einem
Nachmittag zwischen 0,6 und 30 Sekunden fuer denselben kurzen Satz.
Nicht die Rechenlast war die Ursache, sondern das Netz. Eine
Wartezeit, die man nicht vorhersagen kann, ist schlimmer als eine
lange, die man kennt.

faster-whisper laeuft ortsfest. Die Frage ist nur, ob die CPU dieses
Rechners schnell genug dafuer ist - eine eigene Grafikkarte gibt es
hier nicht.

Der Test nimmt fuenf Sekunden auf und laesst beide vorhandenen
Modelle darueber laufen. Gemessen wird zweimal: Das erste Mal
enthaelt das Laden des Modells, das zweite Mal nur noch die
eigentliche Arbeit. Im Betrieb zaehlt der zweite Wert, weil das
Modell dann bereits im Speicher liegt.
"""

import time

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

RATE = 16000
DAUER = 5


def aufnehmen():
    print("Gleich wird fuenf Sekunden aufgenommen.")
    print("Sag zum Beispiel: Wie ist das Wetter, brauche ich einen "
          "Regenschirm")
    print()
    for rest in (3, 2, 1):
        print("  ... %d" % rest)
        time.sleep(1.0)
    print("  Jetzt sprechen.")
    daten = sd.rec(int(DAUER * RATE), samplerate=RATE, channels=1,
                   dtype="float32", blocking=True)
    ton = daten.flatten()

    # Ohne diese Pruefung sieht ein leerer Test aus wie ein sehr
    # schneller: Whisper braucht fuer Stille kaum Zeit und liefert
    # nichts zurueck - beides sieht nach Erfolg aus.
    pegel = float(np.sqrt(np.mean(ton ** 2)))
    print("Aufnahme fertig. Pegel %.6f" % pegel)
    if pegel < 0.001:
        print("ACHTUNG: Das war praktisch Stille. Der Test misst so "
              "nichts Sinnvolles.")
    print()
    return ton


def messen(name, ton):
    print("--- Modell %s ---" % name)
    start = time.time()
    modell = WhisperModel(name, device="cpu", compute_type="int8")
    geladen = time.time() - start
    print("  Laden: %.1f s" % geladen)

    for durchgang in (1, 2):
        start = time.time()
        stuecke, _ = modell.transcribe(ton, language="de",
                                       beam_size=1, vad_filter=True)
        text = " ".join(s.text for s in stuecke).strip()
        dauer = time.time() - start
        print("  Durchgang %d: %.2f s" % (durchgang, dauer))
        if durchgang == 2:
            print("  Verstanden: %s" % (text or "(nichts)"))
    print()


def main():
    ton = aufnehmen()
    for name in ("base", "small"):
        try:
            messen(name, ton)
        except Exception as e:
            print("  Fehler bei %s: %s" % (name, e))
            print()
    print("Zum Vergleich: Google schwankte zwischen 0,6 und 30 "
          "Sekunden.")


if __name__ == "__main__":
    main()
