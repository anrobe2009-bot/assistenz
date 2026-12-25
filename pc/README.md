# Assistenz (PC-Fassung)

Assistenz ist eine Sprachassistentin für Blinde und stark Sehbehinderte. Sie läuft unsichtbar im Hintergrund, hört auf ein Weckwort und führt gesprochene Aufträge direkt aus: Wetter, Nachrichten, Timer und Erinnerungen, Kalender, Post, Telefonbuch und Anrufe, Radio und anderes. Antworten kommen per Sprachausgabe, Einstellungen erscheinen nur auf Zuruf oder über das Symbol im Infobereich der Taskleiste.

Lizenz: GNU General Public License Version 3, siehe [LICENSE](LICENSE). Drittsoftware: [DRITTLIZENZEN.md](DRITTLIZENZEN.md).

## Neu in 1.3.11 (PC)

Wir haben die Tastaturbedienung überarbeitet. Wir halten uns an die Vorgaben der DIN EN 301 549, soweit es uns möglich ist. Nicht geprüft und nicht zertifiziert.
Mit Tab erreichen Sie auch Auswahlfelder. Die Eingabetaste aktiviert Knöpfe, Zurückpfeil und Kacheln.
Nach der Hilfe und nach Rückfragen kehrt der Fokus zum vorherigen Bedienelement zurück.
Mit Strg+M schalten Sie im Hauptfenster das Mikrofon aus oder ein.

Wir haben die Änderungen selbst mit KI-Unterstützung und automatischen Tests geprüft.
Unter Windows mit NVDA getestet. Tests mit Orca stehen noch aus. Rückmeldungen sind willkommen.

## Voraussetzungen

- Python 3.12 (so steht es in `requirements.txt`).
- Ein Mikrofon und Lautsprecher.
- Ein eigenes OpenRouter-Konto samt Schlüssel für die Antworten des Sprachmodells. Der Schlüssel kommt in die Einstellungen der Assistenz, nicht in den Quelltext.
- Internetzugang. Für Wetter, Nachrichten und Sprachmodell wird das Netz gebraucht.

## Installation und Start (Linux)

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./assistenz.sh
```

Bei großen Paketen kann `pip` abbrechen, dann einzeln installieren. Die Hinweise zu `openwakeword` (ohne Abhängigkeiten installieren) und zu `pjsua2` stehen am Anfang von `requirements.txt`. Das SIP-Telefon (`pjsua2`) ist nicht enthalten und muss selbst gebaut werden; ohne es läuft die Assistenz, aber ohne Telefonfunktion.

Unter Windows legt man die `.venv` ebenso an und startet mit `assistenz.bat`. Die Windows-Fassung ist nicht von jeder Version an geprüft.

## Der erste Start

Beim ersten Start legt die Assistenz ihre Einstellungen mit Standardwerten selbst an. Name, Anrede, Wohnort, Ortsvorwahl und Notrufdaten sind zunächst leer und werden in den Einstellungen eingetragen. Persönliche Daten stehen nirgends im Quelltext; die Dateien mit Nutzerdaten (`einstellungen.json`, `gedaechtnis.json`, `telefonbuch.json` und weitere) liegen nur lokal und stehen in `.gitignore`.

- **Weckwort-Modelle** sind nicht Teil dieses Repositorys. Das Standard-Weckwort „Alexa“ stammt aus openWakeWord und steht unter CC BY-NC-SA 4.0 (nicht kommerziell). Im Windows-Paket liegen sie fest im Ordner `modelle/openwakeword/` neben der `Assistenz.exe` (Alexa, Hey Jarvis, Hey Mycroft, Hey Rhasspy und die zwei Hilfsmodelle). Größe und SHA-256 werden bei jedem Start gegen `modelle/PRUEFSUMMEN.txt` geprüft; fehlt ein Modell oder ist es beschädigt, sagt die Assistenz „Ein Weckwort-Modell fehlt. Bitte Assistenz neu installieren.“ (oder „…beschädigt…“) und schreibt es ins Log. Das Paket lädt nie nach. Beim Betrieb aus dem Quelltext (Linux) lädt das Programm die Modelle über openWakeWord beim Start herunter, wenn sie fehlen.
- **Whisper-Modell** für die Spracherkennung: Die Vorgabe ist `small`. Im Windows-Paket liegt es fest im Ordner `modelle/faster-whisper-small/` neben der `Assistenz.exe` (Größe und SHA-256 werden bei jedem Start gegen `modelle/PRUEFSUMMEN.txt` geprüft; fehlt es, sagt die Assistenz das laut an). Beim Betrieb aus dem Quelltext (Linux) lädt faster-whisper es beim ersten Start in den Cache `~/.cache/huggingface/hub`.

## Autostart (Linux)

`linux/Assistenz.desktop` und `linux/assistenz.service` enthalten den Platzhalter `@INSTALLVERZEICHNIS@`. Vor der Benutzung durch den Pfad des Ordners ersetzen, in dem die Assistenz liegt, zum Beispiel:

```sh
sed "s|@INSTALLVERZEICHNIS@|$PWD|g" linux/assistenz.service > ~/.config/systemd/user/assistenz.service
sed "s|@INSTALLVERZEICHNIS@|$PWD|g" linux/Assistenz.desktop > ~/.config/autostart/Assistenz.desktop
```

## Tests

```sh
.venv/bin/pip install pytest
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

Einige schwere Testdateien brauchen viel Zeit und Speicher. Die Tests sind mit Attrappen geschrieben; echte Hardware (Mikrofon, Telefon) prüfen sie nicht.

## Mithelfen

Mithilfe ist ausdrücklich erwünscht: Fehlermeldungen, Verbesserungen, Übersetzungen, Tests auf anderen Systemen. Bitte Barrierefreiheit zuerst bedenken: Alles muss ohne Bildschirm bedienbar bleiben.

## Android-App

Zur Assistenz gehört eine Android-Fassung. Sie liegt im selben Projekt: <https://github.com/anrobe2009-bot/assistenz>

## Einfacher: Installationsskript (Linux)

Statt der Handarbeit oben legt `./installieren.sh [Zielordner]` die Assistenz im Heimatordner an (Standard `~/assistenz`), erstellt die `.venv`, installiert die Pakete (mit `openwakeword` ohne Abhängigkeiten), trägt den Starter ins Anwendungsmenü ein und legt den Benutzerdienst an, ohne ihn zu aktivieren. Es braucht keine Administratorrechte. Mit `--ohne-pip` werden nur Dateien und Starter eingerichtet. Ein fertiges DEB-Paket gibt es noch nicht, weil die Assistenz ihre Daten neben dem Programm ablegt.


## Hinweis zum Weckwort

Die Weckwort-Modelle (openWakeWord: Alexa, Hey Jarvis, Hey Mycroft, Hey Rhasspy) stehen nach Angabe ihrer Quelle unter [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): nur nichtkommerziell, mit Namensnennung und unter gleichen Bedingungen. Sie sind nicht Teil des Quelltext-Repositorys, liegen aber im Windows-Paket. Die Assistenz wird kostenlos weitergegeben. **Eine kommerzielle Weiterverwendung der Modelle, auch als Teil dieses Pakets, ist nicht erlaubt.** Die GPLv3 der Assistenz gilt für den Programmcode, nicht für die Modelle. Einzelheiten stehen in [DRITTLIZENZEN.md](DRITTLIZENZEN.md).


## Windows testen: Tester gesucht

Unter Windows mit NVDA getestet ist das MSI-Paket 1.3.11, Download auf https://ki-stammtisch-cologne.de/programme.html. Das Paket `assistenz-windows-1.3.11-ungetestet.zip` hier auf GitHub ist ein früherer Bau und selbst nicht getestet. Wer das ZIP ausprobieren mag: Ordner entpacken, `Assistenz.exe` starten, dann bitte als Issue im Repository berichten, was geht und was nicht. Die Weckwort-Modelle (nur nichtkommerziell, siehe „Hinweis zum Weckwort“) liegen im Paket, beim ersten Start wird nichts nachgeladen. Für NVDA und reine Tastaturbedienung gebaut, Rückmeldungen sind willkommen.
