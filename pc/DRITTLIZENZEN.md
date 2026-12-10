# Drittsoftware und Modelle

Die Assistenz steht unter der GNU General Public License Version 3 (siehe [LICENSE](LICENSE)). Die folgenden Lizenzen gelten für die jeweiligen Komponenten.

Die Angaben zu den Python-Paketen stammen aus dem Gedächtnis des Autors und sind **nicht** gegen die Pakete geprüft. Zeilen mit „bitte prüfen“ sind unsicher. Vor einer Weitergabe bitte die Lizenzangaben der installierten Versionen (`pip show <Paket>`) prüfen.

## Modelle

| Komponente | Verwendung | Lizenz |
| --- | --- | --- |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | Weckwort-Erkennung (Python-Paket `openwakeword`) | Apache-2.0 |
| [openWakeWord, Alexa v0.1](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) | Weckwort-Modell, **nicht** im Repository enthalten, wird von openWakeWord geladen | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (nicht kommerziell) |
| [openWakeWord, Hey Jarvis / Hey Mycroft / Hey Rhasspy](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) | weitere wählbare Weckwort-Modelle, ebenfalls nicht enthalten | CC BY-NC-SA 4.0, bitte prüfen |
| [Whisper](https://github.com/openai/whisper) über faster-whisper | Spracherkennung, Modell wird beim ersten Start geladen | MIT (Modellgewichte laut OpenAI ebenfalls MIT), bitte prüfen |

## Python-Pakete (requirements.txt)

| Paket | Lizenz |
| --- | --- |
| PySide6 | LGPL-3.0 / GPL-3.0 / kommerziell (Qt für Python), bitte prüfen |
| numpy | BSD-3-Clause |
| sounddevice | MIT |
| SpeechRecognition | BSD-3-Clause, bitte prüfen |
| edge-tts | LGPL-3.0, bitte prüfen |
| requests | Apache-2.0 |
| psutil | BSD-3-Clause |
| python-dotenv | BSD-3-Clause |
| reportlab | BSD-artig, bitte prüfen |
| icalendar | BSD-2-Clause, bitte prüfen |
| recurring-ical-events | LGPL-3.0, bitte prüfen |
| google-api-python-client | Apache-2.0 |
| google-auth | Apache-2.0 |
| google-auth-oauthlib | Apache-2.0 |
| onnxruntime | MIT |
| faster-whisper | MIT |
| ctranslate2 | MIT |
| av (PyAV) | BSD-3-Clause, bitte prüfen (bindet FFmpeg ein, dessen Lizenz LGPL/GPL je nach Bau ist) |
| tokenizers | Apache-2.0 |
| huggingface_hub | Apache-2.0 |
| PyYAML | MIT |
| tqdm | MPL-2.0 und MIT, bitte prüfen |
| scipy | BSD-3-Clause |
| scikit-learn | BSD-3-Clause |
| joblib | BSD-3-Clause |
| threadpoolctl | BSD-3-Clause |
| narwhals | MIT, bitte prüfen |

Nicht in requirements.txt, aber vom Programm benutzt, wenn vorhanden: `pjsua2` (SIP-Telefon, PJSIP, GPL-2.0 oder kommerziell, bitte prüfen) und unter Windows `pywin32` (PSF-Lizenz, bitte prüfen).

Die Versionen der Pakete stehen in [requirements.txt](requirements.txt).
