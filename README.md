# Handy-Assistent
Eigenes Projekt (Start 08.12.2026): Android-APK mit Sprachassistenz, ausgelegt für blinde und sehbehinderte Nutzer (große Knöpfe, Sprachführung, TalkBack). Läuft auch auf Tablets ohne Telefon.

## Bauen
- Debug-APK: `./gradlew assembleDebug` (Android SDK nötig, kein Schlüssel nötig). Tests: `./gradlew test`.
- Release-Signatur ist optional: Pfad zu einer `keystore.properties` (mit `storeFile`, `storePassword`, `keyAlias`, `keyPassword`) über die Umgebungsvariable `HA_KEYSTORE_PROPERTIES` oder die Gradle-Property `haKeystoreProperties`. Ohne Angabe wird nicht signiert.
- Der Gleichlauftest `WeckwortGleichlaufTest` läuft nur, wenn die openWakeWord-Modelle vorhanden sind (Ordner über `WECKWORT_MODELLE` oder die Systemeigenschaft `weckwort.modelle`), sonst wird er übersprungen.

## Erster Start
- Name (Anrede) und Wetterort sind nicht vorbelegt: Sie werden in den Einstellungen eingetragen oder bei der Ersteinrichtung abgefragt.
- Für die KI-Antworten wird ein eigenes OpenRouter-Konto gebraucht (Anmeldung in der App).
- Die Weckwort-Modelle (zum Beispiel „Alexa“) sind nicht im Quelltext oder APK enthalten. Die App lädt sie nach Bestätigung nach (Lizenz CC BY-NC-SA 4.0, siehe `DRITTLIZENZEN.md`).

## 0.2.0: Assistenz im Hintergrund
- Vordergrunddienst mit Dauer-Meldung mit dem gewählten Weckwort (Knöpfe Pause, Einstellungen), kein Bildschirm nötig.
- Lokales Weckwort pro Gerät. Zur Auswahl stehen Alexa (Standard), Hey Jarvis und Hey Mycroft. Die App lädt die openWakeWord-Modelle unter CC BY-NC-SA 4.0 nach Bestätigung aus Release v0.5.1.
- Feste Befehle zuerst (Anrufen, Radio, Timer, Wecker, Uhrzeit, Datum, Stopp, leiser/lauter, Gespräch), alles andere an Mistral Small 4 über OpenRouter mit Werkzeugen (auch Wetter über Open-Meteo).
- Radio über radio-browser.info und Media3, Timer und Wecker über AlarmManager.setAlarmClock, Gesprächsmodus bis "Tschüss" oder 60 s Stille.
- Protokoll nur mit Ereignisnamen und Zahlen, nie Gesprächstext oder Nummern.

## Aufbau
- `logik/`: reine Kotlin-Logik (JVM-Tests): Befehle, Zeit, Radio, Weckwort-Kette, Modellaufrufe.
- `android/`: Dienst, Aufnahme, Stimme, Radio, Alarme.
- `ui/`: Compose-Oberfläche (Kacheln).

## 1.1.0: IP-Telefonie über die Fritzbox
- Eine App für alle Geräte: Auf einem Handy mit Telefonie und SIM wird wie bisher über das Telefon gewählt, SIP bleibt aus (in den Einstellungen zuschaltbar). Auf Geräten ohne Telefonie oder ohne SIM (zum Beispiel Tablet) telefoniert die App über das WLAN als IP-Telefon der Fritzbox.
- SIP und Ton kommen vom Linphone SDK (`org.linphone:linphone-sdk-android`, Version 5.4.62). Zugangsdaten stehen verschlüsselt (Android Keystore) und nie im Protokoll.
- Eingehende Anrufe werden angesagt, große Knöpfe Annehmen und Auflegen. Die Notrufkette läuft über SIP mit Ansage in die Leitung und Taste 1 der Gegenseite; im Testmodus nie an 110 oder 112.

## Lizenz
Diese App steht unter der GNU General Public License Version 3 (siehe `LICENSE`, Hinweise zu Drittsoftware in `DRITTLIZENZEN.md`).

Das Linphone SDK steht unter der GNU General Public License Version 3 (oder einer kommerziellen Lizenz von Belledonne Communications). Mit dem SDK im APK gilt für die ganze App die GPLv3: Wer die APK weitergibt, muss den vollständigen Quelltext dieser App auf Verlangen mitliefern und darf die GPLv3 nicht einschränken. Für den eigenen Gebrauch ohne Weitergabe entsteht keine Pflicht. Die übrigen Bibliotheken (Apache 2.0, MIT) sind mit der GPLv3 verträglich. Das Weckwort-Modell (CC BY-NC-SA 4.0) ist nicht im APK.

## PC-Fassung (Linux, Windows)

Die PC-Fassung liegt im Ordner `pc/` (Python, eigene README dort). Sie ist noch ein Quelltext-Paket zum Selbst-Einrichten, kein fertiges Installationspaket. Pakete für Linux und Windows folgen später.


## Neu in 1.3.11 (PC)

Wir haben die Tastaturbedienung überarbeitet. Wir halten uns an die Vorgaben der DIN EN 301 549, soweit es uns möglich ist. Nicht geprüft und nicht zertifiziert.
Mit Tab erreichen Sie auch Auswahlfelder. Die Eingabetaste aktiviert Knöpfe, Zurückpfeil und Kacheln.
Nach der Hilfe und nach Rückfragen kehrt der Fokus zum vorherigen Bedienelement zurück.
Mit Strg+M schalten Sie im Hauptfenster das Mikrofon aus oder ein.

Wir haben die Änderungen selbst mit KI-Unterstützung und automatischen Tests geprüft.
Unter Windows mit NVDA getestet. Tests mit Orca stehen noch aus. Rückmeldungen sind willkommen.

## Hinweis zum Weckwort

Das Weckwort-Modell „Alexa“ (openWakeWord) ist nicht Teil dieses Pakets. Nach Angabe seiner Quelle steht es unter CC BY-NC-SA, das heißt: nur nichtkommerzielle Nutzung. Bitte lies die Lizenz des Modells, bevor du es benutzt oder weitergibst.


## Windows testen: Tester gesucht

Unter Windows mit NVDA getestet ist das MSI-Paket 1.3.11, Download auf https://ki-stammtisch-cologne.de/programme.html. Das Paket `assistenz-windows-1.3.11-ungetestet.zip` hier auf GitHub ist ein früherer Bau und selbst nicht getestet. Wer das ZIP ausprobieren mag: Ordner entpacken, `Assistenz.exe` starten, dann bitte als Issue im Repository berichten, was geht und was nicht. Whisper small und die Weckwort-Modelle (nur nichtkommerziell, siehe „Hinweis zum Weckwort“) liegen im Paket, beim ersten Start wird nichts nachgeladen. Für NVDA und reine Tastaturbedienung gebaut, Rückmeldungen sind willkommen.
