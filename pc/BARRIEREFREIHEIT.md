# Barrierefreiheit: Tastaturbedienung (Stand 14.12.2026, Version 1.3.11)

## Technik
Qt (PySide6). Oberfläche: Hauptfenster, darüber die Einstellungsfläche
(Leiste mit Kategorien, Inhaltsfelder), Hilfedialog (F1), Rückfrage bei
ungespeicherten Änderungen, Weckwort-Trainingsdialog, Tray-Symbol mit Menü.

## Tasten
Tab / Umschalt+Tab, Pfeile in Leiste und Auswahlfeldern, Leertaste und
Eingabe lösen Knöpfe aus (Schalter nur Leertaste, wie üblich), Esc
schließt Bereich, Dialog oder hält die Ansage an, F1 Hilfe, F2 Einmessen,
F4 Einstellungen, F6 Agentenverwaltung, F7 Pause beenden, Strg+M Mikrofon
aus/an, Strg+Q Beenden, Rollen-Taste Auflegen. Keine Einfügen-, Num-Block-
oder Feststelltaste.

## Geprüft (Offscreen, `test_tastatur.py`, Hilfsskripte)
- Alle Bedienelemente aller offenen Einstellungsbereiche sind per Tab
  erreichbar und haben einen accessibleName.
- Keine Tastaturfalle gefunden; Esc schließt Hilfe und Rückfrage.
- Eingabe und Leertaste lösen Knopf, Zurück-Pfeil und Kachel aus.
- Fokus kehrt nach Hilfe und Rückfrage auf das vorherige Element zurück.

## Behoben
- Tab-Reihenfolge: Auswahlfelder (WheelFocus) fehlten in der festgelegten
  Folge, "Zurück" und Auswahlfelder standen an falscher Stelle.
- Eingabetaste löste Knöpfe, Zurück-Pfeil und Kacheln nicht aus.
- Fokus nach Hilfe und nach "Nein" in der Rückfrage ging verloren bzw. auf
  das ganze Feld statt auf das vorherige Element.
- Kein Tastenweg zu "Mikrofon aus/an" (bisher nur Tray-Menü): Strg+M.

## Nicht geprüft
- Keine Tests mit NVDA oder Orca. Nichts ist als screenreader-getestet
  anzusehen.
- Tray-Symbol und -Menü: Das Menü ist ein Qt-Menü (Pfeile, Eingabe, Esc),
  die Erreichbarkeit des Symbols selbst hängt vom Desktop ab, nicht
  getestet. Strg+M und die F-Tasten gelten nur bei fokussiertem
  Hauptfenster (kein globales Kürzel unter Wayland).
- Kontextmenü per Umschalt+F10/Menütaste: nur Qt-Standard der Textfelder,
  eigene Kontextmenüs gibt es nicht; nicht eigens getestet.
- Alt+Buchstabe (Zugriffstasten) gibt es nicht.
- Weckwort-Trainingsdialog und `test_layout` wurden nicht neu geprüft.
- Sichtbarer Fokus: Rahmen sind im Code gezeichnet, nur nicht per
  Bildschirmfoto neu kontrolliert.
