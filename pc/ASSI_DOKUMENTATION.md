# Assistenz — Dokumentation

Stand: 13. August 2026

---

## Was das Programm ist

Ein sprachgesteuerter Assistent für den Windows-Rechner. Er
telefoniert, führt den Kalender, liest Nachrichten und Post vor,
sucht im Internet, stellt Timer und setzt im Notfall einen
Notruf ab.

Er wurde für einen blinden Nutzer gebaut. Das ist keine
Eigenschaft, die nachträglich hinzugefügt wurde, sondern die
Bauweise: Jede Entscheidung im Programm wurde daran gemessen, ob
sie ohne Blick auf den Bildschirm funktioniert.

Genau deshalb ist er auch für Sehende brauchbar. Wer kocht, hat
keine freie Hand. Wer schlecht liest, kommt mit Bildschirmen
nicht zurecht. Wer älter wird, will nicht durch Apps klicken.

Technisch ist es eine native Windows-Anwendung auf Basis von
Python und Qt (PySide6). Sie läuft ohne Browser; für Sprache,
Wetter und Nachrichten braucht sie Internet, für Telefonie und
Weckwort nicht.

---

## Der Weg eines gesprochenen Satzes

```
Weckwort  →  Aufnahme  →  Spracherkennung  →  Vorfilter
                                                  │
                          ┌───────────────────────┴────────┐
                          │                                │
                   fester Ablauf                  Gesprächsführer
                   (Notruf, Telefon,              (Sprachmodell
                    Timer, Uhrzeit)                mit Werkzeugen)
                          │                                │
                          └───────────────┬────────────────┘
                                          │
                                       Stimme  →  Lautsprecher
```

**Weckwort** — `assi_oww.py` hört ortsfest über openWakeWord.
Kein Netz, kein Mitschnitt. Erst wenn das Wort fällt, geht das
Mikrofon auf.

**Aufnahme** — `assi_ohr.py`. Die Schwellenwerte stammen aus
einer Einmessung, die in `mikrofon.json` liegt.

**Spracherkennung** — `assi_whisper.py` mit faster-whisper,
Modell `small`, ortsfest. Ein Anfangstext mit häufigen
Befehlswörtern verbessert die Trefferquote spürbar.

**Vorfilter** — `assi.py`, Methode `_bearbeiten`. Hier bleibt
nur, wo Sekunden zählen oder wo ein Sprachmodell nicht raten
darf.

**Gesprächsführer** — `assi_fuehrer.py` und `assi_denker.py`.
Ein Sprachmodell führt das Gespräch und ruft Werkzeuge auf.

**Stimme** — `assi_stimme.py` über edge-tts, `assi_ton.py`
spielt ab.

---

## Der Vorfilter

Die Reihenfolge ist zugleich die Rangfolge:

| Rang | Was | Warum ortsfest |
|---|---|---|
| 1 | Notruf | Jede Sekunde zählt |
| 2 | Stopp | Hält einen laufenden Notruf an |
| 3 | Telefon | Annehmen, ablehnen, auflegen |
| 4 | Zurückrufen | Das Modell hat hier schon gelogen |
| 5 | Floskeln | Danke, hallo — kein Modellaufruf nötig |
| 6 | Zeit | Timer, Wecker, Erinnerungen |
| 7 | Anrufliste | Wer hat angerufen |
| 8 | Alles Übrige | Gesprächsführer mit Werkzeugen |

Die Regel dahinter: **Wo das Modell raten kann und der Nutzer
das Ergebnis nicht gegenprüfen kann, gehört die Entscheidung in
den Code.**

Auslöser war ein echter Fall — auf „Handy zurückrufen"
antwortete das Modell frei mit „Da kam heute kein Anruf", ohne
ein einziges Werkzeug zu rufen. Der Anruf lag vor.

---

## Die Werkzeuge des Gesprächsführers

Alles, was nicht im Vorfilter steht, ist ein Werkzeug:

| Werkzeug | Datei |
|---|---|
| Wetter | `assi_werkzeuge.py` |
| Nachrichten | `assi_werkzeuge.py` |
| Internetsuche | `assi_werkzeug_suche.py` |
| Notizen und PDF ablegen | `assi_werkzeug_datei.py` |
| Anrufen, Telefonbuch | `assi_werkzeuge_telefon.py` |
| Gedächtnis | `assi_werkzeug_gedaechtnis.py` |
| Kalender | `assi_werkzeug_kalender.py` |

Ein Werkzeug meldet sich beim Laden seines Moduls an. Wird das
Modul nie importiert, gibt es das Werkzeug im Betrieb nicht —
und der Assistent behauptet dann, er könne etwas nicht. Genau so
ist einmal die Internetsuche verlorengegangen.

**Werkzeuge schalten die Anzeige selbst.** Ruft das Modell
`wetter` mit vierzehn Tagen, legt das Werkzeug die Kacheln hin
und gibt die Zahlen zurück, aus denen das Modell formuliert.
Anzeige und gesprochener Satz entstehen aus derselben Handlung
und können nicht auseinanderlaufen.

**Beschreibungen müssen die Zählweise nennen.** Ein Feld „Tage"
mit der Beschreibung „Anzahl der Tage ab heute" ließ ein Modell
zweimal rufen, einmal mit 1 und einmal mit 2 — es las die Zahl
als Tagesnummer. Mit Beispielen von „1 gleich nur heute" bis „14
gleich zwei Wochen" riefen alle Anbieter richtig.

---

## Die Oberfläche

### Das Dashboard

Das Bild `hintergrund.png` füllt das ganze Fenster. Es wird
gestreckt, nicht eingepasst und nicht beschnitten — bei jeder
Fenstergröße bleibt alles sichtbar.

Es zeigt zwölf goldene Rahmen um einen Prozessor. In jedem
Rahmen sitzt eine Anzeige, die ihn **ganz ausfüllt**:

```
A1 Wetter      B1 Anrufe     C1 Uhr       D1 Timer
A2 Kalender                               D2 Nachrichten
A3 Kontakte                               D3 Musik
A4 Ablage      B4 Downloads  C4 Börse     D4 Zuhören/Stop
```

Die Lage ändert sich nie. Wer sich an Farbflächen und ihrer Lage
orientiert, verliert die Orientierung, sobald sich etwas
umsortiert — ein Umbruch bei schmalem Fenster ist deshalb keine
Lösung, sondern der Fehler.

### Der Kern

Auf dem Prozessor in der Mitte liegt der Zustand als Farbe und
Bewegung:

| Zustand | Farbe | Form |
|---|---|---|
| Ruhe | Gold | Punkt, langsam atmend |
| Zuhören | Grün | Ringe wandern nach außen |
| Denken | Violett | Segmente kreisen |
| Arbeiten | Orange | Plasmawelle |
| Sprechen | Blau | Balken schlagen aus |

Nicht nur die Farbe, auch die Form unterscheidet sich. Wer nur
Flächen und Bewegung erkennt, soll trotzdem sehen, was gerade
geschieht.

**Ein Klick auf den Kern legt den Assistenten sofort schlafen.**
Alles hört auf, danach wartet er wieder auf das Weckwort.
Während der Notruffrist wirkt der Klick nicht.

### Overlays

Telefon, Kontakte, Timer, Wetter, Kalender und die Einstellungen
schweben über dem Bild, statt ihm Platz zu nehmen. Erscheint
eines, schiebt sich nichts.

### Die Einstellungen

Eine eigene Fläche mit zehn Rahmen und **ohne** Prozessor in der
Mitte — so ist auf einen Blick erkennbar, dass man woanders ist.

```
Name        Stimme      Anbieter    Telefon
Telefonbuch                         Postfach
Gedächtnis  Musik       Kalender    Freigaben
```

In jedem Bereich dieselbe Form: oben der Name in seiner Farbe,
darunter eine Goldlinie, in der Mitte der Rollbereich, unten
links Zurück in Grau, unten rechts Speichern in Grün.

---

## Wiederkehrende Regeln der Oberfläche

**Farbe trägt Bedeutung, Text steht daneben.** Der Nutzer
erkennt Farben zuverlässig, aber keine Schrift und keine Formen.
Ausschließlich Pastelltöne; benachbarte Plätze bekommen weit
auseinanderliegende Töne.

Zwei getrennte Farbebenen: Die **Bereichsfarbe** sagt, wo man
ist. Die **Handlungsfarbe** sagt, was ein Knopf tut — grün
zusagen, blau ändern, violett anzeigen, orange holen, rosa
unwiderruflich, gelb Achtung, grau abbrechen. Speichern ist
überall grün.

**Alles skaliert über einen Faktor.** Kein fester Pixelwert.
Schrift, Polster, Abstände und Höhen wachsen gemeinsam — wie ein
Foto aus größerer Entfernung. Der Baum rutscht dabei nicht über
das Haus.

**Rückfragen erscheinen in der Zeile selbst**, nie in einem
eigenen Fenster. „Nein" steht links und hat den Fokus. Vor dem
Löschen wird der ganze Eintrag vorgelesen.

**Kennwörter und Schlüssel werden nie angezeigt** — nur ob etwas
hinterlegt ist. Ein leeres Feld ändert nichts; zum Löschen gibt
es „Entfernen".

**Wo nichts zu speichern ist, verschwindet der Speichern-Knopf.**
Ein Knopf, der nichts tut, ist schlimmer als kein Knopf.

**Ein Bildzeichen steht nie allein.** Symbol für Sehende, Wort
für den Screenreader.

**Stille ist die schlechteste Rückmeldung.** Jede Wartezeit über
zwei Sekunden wird angesagt.

---

## Telefonie

Der Rechner ist an der FRITZ!Box als IP-Telefon angemeldet,
interne Nummer `**620`. Der SIP-Dienst läuft als **eigener
Prozess** unter Python 3.12 und lauscht auf `127.0.0.1:8711`.

Befehle als JSON-Zeilen: `waehlen`, `annehmen`, `ablehnen`,
`auflegen`, `umleiten`, `dtmf`, `ton`, `ansage`, `status`,
`ende`.

**Gestartet wird immer `assistenz.bat`**, das den Dienst selbst
hochzieht. Wer nur den Dienst neu startet, hängt den Assistenten
an eine tote Verbindung, ohne dass er es meldet.

### Zwei harte Einschränkungen

**PJSIP darf keinen eigenen Arbeitsthread bekommen.** Ruft die
Bibliothek aus einem Worker-Thread nach Python zurück, stirbt
der Prozess ohne Meldung. Richtig ist `threadCnt=0` und
`mainThreadOnly=True`, dazu `libHandleEvents` in eigener
Schleife.

**Die FRITZ!Box kann kein Vermitteln.** AVM unterstützt das für
IP-Telefone nicht und antwortet auf REFER mit 501. Eine
Umleitung per 302 wird ebenso ignoriert.

### Der Notruf

Ganz vorn im Vorfilter. Krankenwagen, Notarzt, Rettungswagen,
Feuerwehr und Sanitäter wählen 112; Polizei wählt 110.

Gewählt wird nur, wenn zusätzlich ein Wählwort im Satz steht —
wer über die Feuerwehr redet, löst keinen Einsatz aus.

Danach fünf Sekunden Bedenkzeit. „Stopp" oder die rote Kachel
halten alles an. **Kein Code als Freigabe:** Wer unter Druck
steht, spricht keine vierstellige Zahl fehlerfrei. Ein Fehlalarm
kostet eine Entschuldigung, ein verhinderter Notruf kann ein
Leben kosten.

Name und Adresse kommen aus einem Eintrag im Gedächtnis, der mit
`NOTRUFDATEN` beginnt — **keine Textsuche**. Die fand beim
ersten Versuch den Namen der Mutter.

Der Anlass wird **wortwörtlich** übernommen. Gegenüber einer
Leitstelle darf nichts stehen, was niemand geprüft hat.

Der Ton geht während des Notrufs über die Monitorlautsprecher,
nicht über die Kopfhörer.

### Die Sperrliste

`assi_sperrliste.py` über TR-064, Dienst `X_AVM-DE_OnTel`. Nur
die Sperrliste der Box hält einen Anruf ganz ab — wer im
Assistenten abweist, lässt Mobilteil und Festnetzapparat
weiterklingeln.

In der Anrufliste steht neben jedem Anruf ein roter Knopf
„Sperren". Steht die Nummer in einem Telefonbuch, wird der Name
genannt und ein zweiter Druck binnen zehn Sekunden verlangt.

---

## Der Kalender

Zwei Wege, in `assi_kalender.py`:

| Weg | Kann | Braucht |
|---|---|---|
| iCal-Adresse | nur lesen | Adresse aus den Kalendereinstellungen |
| OAuth | lesen, eintragen, absagen | einmalige Anmeldung im Browser |

Der iCal-Weg funktioniert mit Google, Outlook.com, Apple,
Nextcloud und jedem Vereinskalender. Er ist damit nicht der
Notbehelf, sondern der breitere Weg.

**Eine leere Uhrzeit bedeutet ganztägig, nie Mitternacht.** Wer
das verwechselt, trägt die Zahnarztsitzung um null Uhr ein.

**Das Datum rechnet das Programm, nicht das Modell.** Ein
Sprachmodell weiß nicht, welcher Tag heute ist, und verrechnet
sich bei „nächsten Dienstag". Es gibt deshalb nur eine Anzahl
Tage ab heute an.

**Abgesagt wird nie auf Verdacht.** Passen mehrere Termine, wird
nichts gelöscht, sondern nachgefragt.

Das Monatsblatt zeigt in jedem Tag die Zahl und darunter Uhrzeit
und Titel der ersten zwei Termine. Ein Antippen öffnet den Tag
mit Vorlesen, Bearbeiten, Löschen und „Neuer Termin".

---

## Das Postfach

`assi_mail.py` mit `assi_mailkern.py` und `assi_mailhilfen.py`.

Zugang über **IMAP**, nicht POP3 und nicht OAuth:

- POP3 löscht Nachrichten meist vom Server — was auf dem Handy
  gelesen wurde, wüsste der Assistent nicht.
- OAuth für Postfächer verlangt eine Sicherheitsüberprüfung
  durch Google und funktioniert danach nur bei Google.
- IMAP kann jeder Anbieter. Gmail ist kein eigener Weg, nur mit
  App-Kennwort statt gewöhnlichem Kennwort.

Der Server wird aus der Adresse vorgeschlagen; zehn Anbieter
sind hinterlegt.

Versenden kann der Kern, der Assistent noch nicht — eine
abgeschickte Nachricht holt niemand zurück.

---

## Das Gedächtnis über den Nutzer

`assi_gedaechtnis.py` mit der Ablage `gedaechtnis.json`. Der
Assistent legt von selbst ab, was in einem Jahr noch gilt, und
sagt in einem Halbsatz dazu, was er sich gemerkt hat — der
Nutzer kann nicht nachsehen, was über ihn gespeichert wird.

Arten: `grundlage`, `gesundheit`, `vorliebe`, `abneigung`,
`person`, `gewohnheit`, `ort`, `fakt`.

`grundlage` und `gesundheit` stehen über `kerntext()` **immer**
im Systemtext und kosten dauerhaft. Alles Übrige wird über das
Werkzeug `nachschlagen` gesucht.

Sehr ähnliche Sätze ersetzen den alten Eintrag, statt sich zu
stapeln.

Im Einstellungsbereich Gedächtnis lässt sich jeder Eintrag
vorlesen, von Hand anlegen und einzeln löschen.

---

## Der Vorrat

`assi_vorrat.py` hält Wetter und Nachrichten laufend frisch,
damit Werkzeuge nur hineingreifen und nie ins Netz gehen.

- Wetter alle zehn Minuten, als rohe Zahlen für sechzehn Tage in
  einem Stück — darin steckt jede kürzere Frage.
- Nachrichten alle dreißig Minuten je Thema; ein Abruf dauert
  rund sechzehn Sekunden und wird zusätzlich in
  `nachrichten_vorrat.json` gesichert.

**Ablageschlüssel sind umlautunabhängig.** Das Modell fragte
einmal mit „Koeln", während der Bestand unter „köln" lag — der
Vorrat griff nie, und jede Frage kostete wieder vierundzwanzig
Sekunden.

---

## Dateien

| Datei | Aufgabe |
|---|---|
| `assi.py` | Fenster, Zustände, Vorfilter |
| `assi_dashboard.py` | Bild, Rahmen, Kern |
| `assi_bereiche.py` | Bereichskacheln und Farben |
| `assi_ohr.py` | Aufnahme, Einmessung |
| `assi_oww.py` | Weckwort, ortsfest |
| `assi_whisper.py` | Spracherkennung, ortsfest |
| `assi_fuehrer.py` | Gesprächsführer als QThread |
| `assi_denker.py` | Werkzeugschleife für alle Anbieter |
| `assi_haltung.py` | Systemtext samt Gedächtniskern |
| `assi_werkzeuge.py` | Anmeldung aller Werkzeuge |
| `assi_stimme.py` | Sprachdateien erzeugen |
| `assi_ton.py` | Abspielen und Töne |
| `assi_hand.py` | Kurzbefehle, Programme, Floskeln |
| `assi_zeit.py` | Uhrzeit, Wecker, Timer |
| `assi_vorrat.py` | Wetter und Nachrichten frisch halten |
| `assi_wetter.py` | Wetterdaten |
| `assi_heutekachel.py` | Wetterkachel |
| `assi_wetterbild.py` | Wetteranzeige als Overlay |
| `assi_boerse.py` | DAX und Dow als Kurve |
| `assi_uhr.py` | Uhrzeit und Datum |
| `assi_anrufe.py` | Anrufe merken und anzeigen |
| `assi_telefon.py` | Verbindung zum SIP-Dienst |
| `assi_sip.py` | SIP unter Python 3.12 |
| `assi_telefonbild.py` | Telefonkacheln, Rückrufliste |
| `assi_telefonbuch.py` | Eigenes Telefonbuch |
| `assi_fritzbox.py` | TR-064 |
| `assi_sperrliste.py` | Sperrliste der Box |
| `assi_notruf.py` | Notrufansage |
| `assi_kalender.py` | Kalender, beide Wege |
| `assi_kalenderbild.py` | Monatsblatt, Tagesansicht |
| `assi_mail.py` | Postfach |
| `assi_farben.py` | Farbschema, eine Quelle |
| `assi_einstellungen.py` | Lädt `einstellungen.json`, `.env` |
| `assi_einstellungsbild.py` | Einstellungsfläche |
| `assi_einstellungsfeld.py` | Grundgerüst eines Bereichs |
| `assi_einstellungsseite.py` | Regie |
| `assi_feld_*.py` | Die neun gebauten Bereiche |

---

## Ablagen

| Datei | Inhalt |
|---|---|
| `einstellungen.json` | Name, Weckwort, Stimme, Anbieter, Freigaben, Kalender, Post |
| `.env` | API-Schlüssel, Mailkennwort |
| `.env.fritzbox` | Fritzbox- und SIP-Zugang |
| `gedaechtnis.json` | Was der Assistent über den Nutzer weiß |
| `telefonbuch.json` | Eigene Kontakte |
| `anrufe.json` | Anrufe des Tages |
| `mikrofon.json` | Einmessung samt Gerätename |
| `mail_vorrat.db` | Zwischenspeicher des Postfachs |
| `google_zugang.json` | OAuth-Zugangsdaten |
| `google_freigabe.json` | Erteilte Erlaubnis |
| `anbieter.json` | Die verfügbaren Sprachmodelle |
| `assi_fehler.log` | Erste Anlaufstelle bei jedem Problem |

**Die `.env` wird mit `utf-8-sig` gelesen.** Ein Schlüssel mit
unsichtbarer Byte-Order-Marke am Zeilenanfang ist für Python ein
anderer Name und gilt als nicht vorhanden, obwohl er dasteht.

---

## Beim Ändern beachten

**Nach jedem Deploy prüfen, ob die Datei angekommen ist**, bevor
darauf aufgebaut wird. Bei Patches über die Patch-Marke, bei
neuen Dateien über das Änderungsdatum.

**Jede Änderung ist ein Patch-Skript**, nie eine
PowerShell-Ersetzung. Sonderzeichen brechen dort zuverlässig,
teils lautlos.

Ein Patch **zählt jede Fundstelle** und bricht ab, wenn der
Anker nicht genau einmal passt. Anker klein und einzeilig
halten — mehrzeilige brechen an Leerzeilen, die man in der
Anzeige nicht sieht.

**Zu jeder Änderung an einer Oberfläche gehört ein Fensterbau**
mit `QT_QPA_PLATFORM=offscreen`. Ein Syntaxtest genügt nicht.

**Ein Widget ohne Eltern ist in Qt ein eigenes Fenster** und
trägt den Anwendungsnamen. Taucht ein unerklärliches zweites
Fenster auf, zuerst dort nachsehen.

**Ein gesetzter Pinsel wirkt weiter**, bis ihn jemand ändert.
Wer eine Fläche füllt und danach etwas umrandet, setzt ihn
selbst zurück.

**Ein Knopf ohne Beschriftung verlangt keinen Platz.** Selbst
gezeichnete Bedienelemente brauchen `setMinimumSize`, das Raster
braucht `setRowStretch`.

**Sieht eine Oberfläche nach einem Patch unverändert aus**,
zuerst die Prozessliste prüfen — nicht den Code. Zwei
Assistenten nebeneinander sind schon zweimal vorgekommen.

**Umschriebene Umlaute** gehören in Kommentare und
Erkennungslisten, niemals in gesprochene Sätze.

---

## Was für eine Weitergabe fehlt

Feste Pfade und Gerätenamen sind seit dem 13. August heraus.
Telefonie ist abschaltbar.

Es fehlen:

1. Ein **gesprochener Einrichtungsdurchlauf** beim ersten Start.
   Lesen kann ein blinder Nutzer dabei nichts, und ein
   Screenreader läuft womöglich noch nicht.
2. Ein **Installationspaket**. Das Programm ist bereits eine
   native Windows-Anwendung — es fehlt nur die Verpackung.
3. Ein **abgesichertes Notrufverfahren**: gesperrt, bis Name und
   Adresse vollständig sind, laut vorgelesen und zweimal
   bestätigt, mit Datum und jährlicher Nachfrage.

Zum letzten Punkt gehört eine Einsicht, die im Projekt
ausdrücklich festgehalten wurde: Man kann **Sorgfalt** schulden,
nicht **Gewissheit**. Wer die Adresse einträgt, trägt sie ein.
Ein Programm kann nicht klüger sein als der Mensch, der es
füttert — es kann nur dafür sorgen, dass ein Fehler auffällt,
bevor er zählt.
