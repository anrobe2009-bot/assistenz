# Assistenz (PC-Fassung)

Assistenz ist eine Sprachassistentin für Blinde und stark Sehbehinderte. Sie läuft unsichtbar im Hintergrund, hört auf ein Weckwort und führt gesprochene Aufträge direkt aus: Wetter, Nachrichten, Timer und Erinnerungen, Kalender, Post, Telefonbuch und Anrufe, Radio und anderes. Antworten kommen per Sprachausgabe, Einstellungen erscheinen nur auf Zuruf oder über das Symbol im Infobereich der Taskleiste.

Lizenz: GNU General Public License Version 3, siehe [LICENSE](LICENSE). Drittsoftware: [DRITTLIZENZEN.md](DRITTLIZENZEN.md).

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

- **Weckwort-Modelle** sind nicht Teil dieses Repositorys. Das Standard-Weckwort „Alexa“ stammt aus openWakeWord und steht unter CC BY-NC-SA 4.0 (nicht kommerziell). Das Programm lädt die Modelle über openWakeWord beim Start herunter, wenn sie fehlen.
- **Whisper-Modell** für die Spracherkennung: Die Vorgabe ist `small`; es wird von faster-whisper beim ersten Start aus dem Netz geladen.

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

Das Weckwort-Modell „Alexa“ (openWakeWord) ist nicht Teil dieses Pakets. Nach Angabe seiner Quelle steht es unter CC BY-NC-SA, das heißt: nur nichtkommerzielle Nutzung. Bitte lies die Lizenz des Modells, bevor du es benutzt oder weitergibst.


## Windows testen: Tester gesucht

Es gibt ein Windows-Paket (`assistenz-windows-1.3.0-ungetestet.zip` im Release v1.3.0). Es wurde automatisch bei GitHub gebaut und ist auf einem echten Windows-Rechner noch nicht ausprobiert. Wer Windows hat und testen mag: Ordner entpacken, `Assistenz.exe` starten, dann bitte als Issue im Repository berichten, was geht und was nicht. Das Weckwort-Modell ist nicht enthalten. Wir suchen ausdrücklich jemanden, der die Windows-Fassung testet.
