"""Wirklichkeitstest fuer openWakeWord.

Bevor Wochen in ein eigenes Modell fuer Lisa fliessen, muss eine
einfachere Frage beantwortet sein: Laeuft openWakeWord auf diesem
Rechner, mit diesem Mikrofon, ueberhaupt zuverlaessig?

Deshalb hier ein fertiges Modell, hey jarvis. Springt es sauber an,
lohnt der Aufwand fuer Lisa. Springt es nicht an, liegt das Problem
tiefer und ein eigenes Modell wuerde es nicht loesen.

Der Test laeuft dreissig Sekunden. In dieser Zeit mehrfach hey jarvis
sagen, in normaler Lautstaerke, so wie man mit Lisa spricht. Jede
Erkennung wird mit Zeitpunkt und Sicherheit ausgegeben, dazu am Ende
der hoechste ueberhaupt erreichte Wert - auch wenn er unter der
Schwelle blieb. Genau dieser Wert sagt, ob es knapp war oder ob
ueberhaupt nichts ankam.
"""

import time

import numpy as np
import sounddevice as sd
from openwakeword.model import Model

DAUER_SEK = 30
RATE = 16000
BLOCK = 1280          # 80 Millisekunden, so erwartet es das Modell
SCHWELLE = 0.5


def main():
    print("Lade Modell hey jarvis ...")
    modell = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    print("Bereit.")
    print()
    print("Sag jetzt mehrfach: hey jarvis")
    print("Normale Lautstaerke. Der Test laeuft %d Sekunden."
          % DAUER_SEK)
    print()

    hoechster = 0.0
    treffer = 0
    start = time.time()

    with sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                        blocksize=BLOCK) as strom:
        while time.time() - start < DAUER_SEK:
            roh, _ = strom.read(BLOCK)
            werte = np.frombuffer(roh, dtype=np.int16)
            ergebnis = modell.predict(werte)
            for name, wert in ergebnis.items():
                if wert > hoechster:
                    hoechster = wert
                if wert >= SCHWELLE:
                    treffer += 1
                    print("  Treffer nach %4.1f Sekunden, Sicherheit %.3f"
                          % (time.time() - start, wert))
                    # Kurz aussetzen, sonst zaehlt ein einziger Ruf
                    # zwanzigmal.
                    time.sleep(1.0)

    print()
    print("Vorbei.")
    print("Treffer gesamt: %d" % treffer)
    print("Hoechster erreichter Wert: %.4f  (Schwelle %.2f)"
          % (hoechster, SCHWELLE))
    print()
    if treffer:
        print("Bewertung: openWakeWord arbeitet hier. Ein eigenes "
              "Modell fuer Lisa ist sinnvoll.")
    elif hoechster > 0.1:
        print("Bewertung: Es kam etwas an, blieb aber unter der "
              "Schwelle. Die Schwelle laesst sich senken.")
    else:
        print("Bewertung: Nichts angekommen. Erst pruefen, ob das "
              "richtige Mikrofon benutzt wird.")


if __name__ == "__main__":
    main()
