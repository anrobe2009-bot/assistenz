# Änderungen

## Neu in 1.3.11 (PC)

Wir haben die Tastaturbedienung überarbeitet. Wir halten uns an die Vorgaben der DIN EN 301 549, soweit es uns möglich ist. Nicht geprüft und nicht zertifiziert.
Mit Tab erreichen Sie auch Auswahlfelder. Die Eingabetaste aktiviert Knöpfe, Zurückpfeil und Kacheln.
Nach der Hilfe und nach Rückfragen kehrt der Fokus zum vorherigen Bedienelement zurück.
Mit Strg+M schalten Sie im Hauptfenster das Mikrofon aus oder ein.

Wir haben die Änderungen selbst mit KI-Unterstützung und automatischen Tests geprüft.
Tests mit NVDA oder Orca stehen noch aus. Rückmeldungen sind willkommen.

## 1.3.10 (13.12.2026)

- Startwächter (`assi_start.py`): Der Start hat Zeitgrenzen. Hängt ein Schritt, wird er gemeldet, statt dass das Programm stumm stehen bleibt.
- Windows-Paket: Whisper small liegt fest im Paket (`modelle/faster-whisper-small`, feste Revision, SHA-256 geprüft). Beim Start wird nichts nachgeladen.
- Windows-Paket: Die Weckwort-Modelle liegen fest im Paket (`modelle/openwakeword`, Lizenz CC BY-NC-SA 4.0, nur nichtkommerziell). Im Workflow abwählbar.
- NVDA und reine Tastaturbedienung: Ansagen für Bildschirmleser (`assi_ansage.py`), Statusfeld (`assi_statusfeld.py`), Tastenregeln (`assi_tastenregel.py`).
- F1 öffnet eine Hilfe mit allen Tasten (`assi_hilfe.py`).
- Esc fragt zurück, bevor ungespeicherte Änderungen verworfen werden.
- Das Windows-Paket ist weiter nicht auf echtem Windows und nicht mit NVDA getestet.

## 1.3.9 (12.12.2026)

Umlaute in gesprochenen Texten, Kopplung V2.
