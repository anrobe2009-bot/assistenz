# Drittsoftware und Modelle

Die Assistenz steht unter der GNU General Public License Version 3 (siehe [LICENSE](LICENSE)). Die folgenden Lizenzen gelten für die jeweiligen Komponenten.

Die Angaben zu den Python-Paketen stammen aus dem Gedächtnis des Autors und sind **nicht** gegen die Pakete geprüft. Zeilen mit „bitte prüfen“ sind unsicher. Vor einer Weitergabe bitte die Lizenzangaben der installierten Versionen (`pip show <Paket>`) prüfen.

## Modelle

| Komponente | Verwendung | Lizenz |
| --- | --- | --- |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | Weckwort-Erkennung (Python-Paket `openwakeword`) | Apache-2.0 |
| [openWakeWord, Weckwort-Modelle v0.1: Alexa, Hey Jarvis, Hey Mycroft, Hey Rhasspy](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) | Weckwörter. Im Windows-Paket enthalten, unverändert in der Form der Veröffentlichung v0.5.1 (ONNX, Ordner `modelle/openwakeword/`, Größe und SHA-256 in `modelle/PRUEFSUMMEN.txt`). **Nicht** im Quelltext-Repository; beim Linux-Betrieb aus dem Quelltext lädt openWakeWord sie beim ersten Start | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): **nur nichtkommerziell**, Namensnennung, Weitergabe unter gleichen Bedingungen |
| openWakeWord, Hilfsmodelle `melspectrogram.onnx` und `embedding_model.onnx` | Merkmalsberechnung, von jedem Weckwort-Modell gebraucht. Im Windows-Paket enthalten (`modelle/openwakeword/`) | Das README von openWakeWord nennt für alle „included pre-trained models“ CC BY-NC-SA 4.0. Das Einbettungsmodell geht auf ein Google-Modell (TFHub, Apache-2.0) zurück, das openWakeWord neu umgesetzt hat; eine eigene Lizenzangabe für diese beiden Dateien gibt es nicht. Hier vorsichtshalber wie die Weckwort-Modelle behandelt |
| [Whisper small](https://huggingface.co/Systran/faster-whisper-small) (CTranslate2-Umwandlung von OpenAI Whisper, über faster-whisper) | Spracherkennung. Im Windows-Paket enthalten (Ordner `modelle/faster-whisper-small/`, Revision `536b0662742c02347bc0e980a01041f333bce120`, Prüfsummen in `modelle/PRUEFSUMMEN.txt`); beim Linux-Betrieb aus dem Quelltext wird es beim ersten Start geladen | MIT (OpenAI Whisper und Systran faster-whisper-small, Lizenzangabe der Modellseite), bitte vor der Veröffentlichung prüfen |

### Weckwort-Modelle im Windows-Paket

Die Weckwort-Modelle liegen im Windows-Paket fest bei, damit beim ersten Start nichts nachgeladen werden muss. Belegt ist dazu nur, was die Quelle sagt: Das README von openWakeWord (Abschnitt „License“) schreibt, der Code stehe unter Apache-2.0 und alle enthaltenen vortrainierten Modelle unter CC BY-NC-SA 4.0, weil in den Trainingsdaten Datensätze mit unbekannter oder einschränkender Lizenz stecken. Eine abweichende Lizenz für einzelne Weckwort-Modelle (Alexa, Hey Jarvis, Hey Mycroft, Hey Rhasspy) steht in der Dokumentation der Modelle nicht.

- **Nur nichtkommerziell.** Die Modelle dürfen nicht kommerziell weiterverwendet werden, auch nicht als Teil dieses Pakets. Die Assistenz wird kostenlos weitergegeben.
- **Namensnennung:** Weckwort-Modelle aus [openWakeWord](https://github.com/dscripka/openWakeWord) (dscripka), Veröffentlichung v0.5.1, CC BY-NC-SA 4.0.
- **Gleiche Bedingungen:** Wer die Modelle verändert oder weitergibt, muss dies wieder unter CC BY-NC-SA 4.0 tun. Die Modelle im Paket sind nicht verändert.
- Die GPLv3 der Assistenz gilt für den Programmcode, nicht für diese Modelle.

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
