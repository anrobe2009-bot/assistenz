# Kopplung PC-Assistenz und Handy-Assistent, Protokoll Version 2

Zweck: Das Handy wird die Zweigstelle des PCs. Der Benutzer löst die Kopplung
**nur am PC** aus; das ist die Zustimmung. Am Handy ist nichts zu
bedienen: kein Vergleichscode, kein Ja, kein Tippen. Danach gleicht der
PC dauerhaft ab:

1. **Einstellungen und Zugangsdaten**, einseitig PC → Handy (OpenRouter,
   alle Postfächer, weitere Anbieterschlüssel).
2. **Kontakte** (Telefonbuch) in beide Richtungen.

PC-Seite: `assi_kopplung.py` (Suche, Kopplung, Sitzung),
`assi_kopplung_abgleich.py` (Einstellungspaket, Kontaktabgleich,
zeitgesteuerter Abgleich), `assi_kopplung_liste.py` (Datenliste, siehe
Abschnitt 8). Dieses Dokument ist die verbindliche Vorlage für die
Handy-Seite (Kotlin, nur Android-Bordmittel). Version 2 ist mit Version 1
nicht kompatibel (andere Rollen, anderer Ablauf); ein Handy mit Version 1
wird nicht gefunden.

Die Kopplung ist **optional**: Ohne gekoppeltes Handy tut der PC nichts
davon. Ohne PC läuft das Handy allein weiter.

## 1. Rollen

Der **PC** ist immer der Anfragende (TCP-Client, sendet die Suche). Das
**Handy** lauscht, solange die App läuft:

- UDP-Port **47811**: Suche beantworten
- TCP-Port **47812**: Sitzungen annehmen

Das Handy muss dafür im Heim-WLAN sein und die App laufen (Vordergrund
oder Dienst, das entscheidet die Handy-Seite). Ist das Handy nicht
erreichbar, sagt der PC „Handy nicht gefunden.“

## 2. Verfahren (alle auf Android ohne Zusatzbibliothek)

| Zweck | Verfahren | Android |
|---|---|---|
| Schlüsselaustausch | ECDH auf P-256 (secp256r1) | `KeyPairGenerator.getInstance("EC")` mit `ECGenParameterSpec("secp256r1")`, `KeyAgreement.getInstance("ECDH")` |
| Öffentlicher Schlüssel | X.509 SubjectPublicKeyInfo, DER | `publicKey.encoded`; Einlesen mit `KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(bytes))` |
| Hash | SHA-256 | `MessageDigest.getInstance("SHA-256")` |
| Schlüsselableitung | HMAC-SHA256 (HKDF mit einem Block) | `Mac.getInstance("HmacSHA256")` |
| Verschlüsselung | AES-256-GCM, 12 Byte Nonce, 128-Bit-Tag | `Cipher.getInstance("AES/GCM/NoPadding")`, `GCMParameterSpec(128, nonce)` |
| Base64 | Standard-Alphabet, mit Auffüllung `=`, ohne Zeilenumbruch | `android.util.Base64.NO_WRAP` |

Jede **neue Kopplung** erzeugt auf beiden Seiten ein neues Schlüsselpaar.
Die Schlüsselpaare werden nicht gespeichert. Gespeichert wird nur der
**Koppelschlüssel K** (Abschnitt 5), auf dem Handy im Android Keystore
bzw. verschlüsselt in den App-Daten, am PC in einer Datei nur für den
Besitzer lesbar.

## 3. Ablauf

### 3.1 Kopplung (einmalig, nur am PC ausgelöst)

1. Der Benutzer sagt am PC „Handy koppeln“ oder klickt „Handy koppeln“
   (Einstellungen, Postfach). Der PC sagt „Handy wird verbunden.“
2. Der PC sucht das Handy (Abschnitt 4), höchstens 10 Sekunden.
   Nichts gefunden: „Handy nicht gefunden.“, Ende.
3. Der PC verbindet sich per TCP und schickt `koppeln` (Abschnitt 5).
   **Das Handy nimmt automatisch an**, ohne Rückfrage, und antwortet mit
   `koppeln_ok`. (Die Handy-Seite darf dazu verlangen, dass die App im
   Vordergrund ist. Eine Bedienung des Nutzers darf nie nötig sein.)
4. Beide berechnen K und den Sitzungsschlüssel S und **speichern K** samt
   der Gegenstelle (Handy: Kennung und Name des PCs; PC: Kennung und Name
   des Handys). Eine frühere Kopplung wird ersetzt.
5. Gleich in derselben Sitzung sendet der PC das Einstellungspaket
   (Abschnitt 6) und gleicht die Kontakte ab (Abschnitt 7).
6. Sobald das Handy das erste gültige Paket zurückgeschickt hat, gilt die
   Kopplung. Der PC sagt „Handy verbunden.“ und zeigt „Verbunden mit
   <Handyname>.“ Bricht danach nur der Kontaktabgleich ab, bleibt die
   Kopplung bestehen; der nächste Abgleich holt es nach.

### 3.2 Abgleich (dauerhaft, vom PC angestoßen)

Der PC gleicht ab:

- **sofort nach der Kopplung** (3.1 Schritt 5),
- **bei jeder Änderung am PC** an den übertragenen Einstellungen, an den
  Postfächern oder am Telefonbuch (der PC prüft jede Minute),
- **zusätzlich alle 3 Stunden** (Konstante `ABGLEICH_INTERVALL_SEK` in
  `assi_kopplung_liste.py`), solange das Handy erreichbar ist.

Dazu sucht der PC das Handy (Abschnitt 4, mit der gespeicherten Kennung),
öffnet eine Sitzung (`sync`) und sendet bei Änderung oder fälligem
Intervall das Einstellungspaket, danach immer den Kontaktabgleich. Ist
das Handy nicht erreichbar, versucht es der PC **still** nach 5 Minuten
erneut (`WIEDERHOLUNG_SEK`), unbegrenzt oft, **ohne Ansage und ohne
Fehlermeldung**.

Änderungen am Handy (neue oder geänderte Kontakte) wandern spätestens mit
dem nächsten PC-Abgleich zum PC, also nach höchstens 3 Stunden oder
sobald der PC aus einem anderen Grund abgleicht. Das Handy meldet sich
nie von sich aus beim PC.

Am PC läuft nie mehr als eine Sitzung gleichzeitig. Das Handy sollte
ebenso höchstens eine Sitzung gleichzeitig annehmen.

## 4. Suche (UDP)

- Der PC sendet jede Sekunde, höchstens 10 Sekunden, an
  `255.255.255.255:47811` und an die Broadcast-Adresse seines /24-Netzes
  eine Zeile UTF-8-JSON:

  `{"typ":"suche","dienst":"assistenz-pc","v":2}`

- Das Handy antwortet per **Unicast** an Absenderadresse und -port des PCs:

  `{"typ":"hier","dienst":"assistenz-handy","v":2,"port":47812,"name":"<Handyname>","geraet":"<Kennung>"}`

  - `port`: TCP-Port der Sitzung (Zahl).
  - `name`: Anzeigename, höchstens 60 Zeichen, nur druckbare Zeichen.
  - `geraet`: die **Gerätekennung** des Handys: 32 Zeichen Kleinbuchstaben
    und Ziffern (`[0-9a-f]{32}`), vom Handy einmal erzeugt (z. B. 16
    Zufallsbytes als Hex) und dauerhaft gespeichert. Sie ändert sich nie.
- Bei der Kopplung nimmt der PC die erste gültige Antwort. Beim Abgleich
  zählt nur die Antwort mit der gespeicherten `geraet`-Kennung.
- Der PC wertet nur Absender aus dem Heimnetz aus (Abschnitt 9). Das
  Handy beantwortet nur Suchen von Absendern aus dem Heimnetz.
- Antworten mit anderem `dienst`, anderem `v` oder ungültigem `port`
  werden ignoriert, Suchen ebenso.

## 5. Nachrichten (TCP)

Jede Nachricht ist **ein JSON-Objekt in einer Zeile**, UTF-8, ohne BOM,
abgeschlossen mit `\n` (0x0A). Höchstens **4 194 304 Byte** je Zeile.
Jede Nachricht hat das Feld `typ`. Unbekannte zusätzliche Felder werden
ignoriert. Byte-Felder sind Base64 (Abschnitt 2). `P` = PC, `H` = Handy.

### 5.1 Eröffnung einer neuen Kopplung

| Richtung | Nachricht |
|---|---|
| P → H | `{"typ":"koppeln","v":2,"pk":"<B64 DER P-256 des PC>","n":"<B64 16 Byte>","name":"<PC-Name>"}` |
| H → P | `{"typ":"koppeln_ok","v":2,"pk":"<B64 DER P-256 des Handys>","n":"<B64 16 Byte>","name":"<Handyname>","geraet":"<Kennung>"}` |

`n` sind je 16 Zufallsbytes (`n_pc`, `n_h`), frisch für diese Sitzung.
Das Handy erzeugt für `koppeln_ok` ein neues Schlüsselpaar. Es nimmt jede
gültige `koppeln`-Nachricht aus dem Heimnetz an und ersetzt dabei eine
frühere Kopplung. (Das Handy darf das auf Zeiten beschränken, in denen
die App offen ist; ein Nein des Nutzers gibt es nicht.)

### 5.2 Eröffnung einer späteren Sitzung

| Richtung | Nachricht |
|---|---|
| P → H | `{"typ":"sync","v":2,"geraet":"<Kennung des Handys>","n":"<B64 16 Byte>"}` |
| H → P | `{"typ":"sync_ok","v":2,"n":"<B64 16 Byte>"}` |

Kennt das Handy die Kennung nicht oder ist nicht gekoppelt, antwortet es
`{"typ":"abbruch","grund":"unbekannt"}` und schließt.

### 5.3 Schlüssel

Bezeichnungen: `||` = Aneinanderhängen; `L(x)` = Länge von x als **2 Byte
big-endian**, gefolgt von x; `pk_pc`, `pk_h` = DER-Bytes.

Nur bei der Kopplung (5.1):

1. `Z` = ECDH-Ergebnis, 32 Byte (x-Koordinate, genau das, was
   `KeyAgreement.generateSecret()` liefert).
2. `T = SHA-256( "assistenz-kopplung-v2" || L(pk_pc) || L(pk_h) || L(n_pc) || L(n_h) )`
   (Text als ASCII-Bytes, ohne Nullbyte).
3. `PRK = HMAC-SHA256(Schlüssel = T, Daten = Z)`
4. **Koppelschlüssel** `K = HMAC-SHA256(PRK, "assistenz-kopplung koppelschluessel" || 0x01)`,
   32 Byte. K wird gespeichert (Abschnitt 2).

Bei **jeder** Sitzung (Kopplung und `sync`), mit den Werten `n_pc`, `n_h`
dieser Sitzung:

5. **Sitzungsschlüssel** `S = HMAC-SHA256(K, "assistenz-kopplung sitzung" || L(n_pc) || L(n_h) || 0x01)`,
   32 Byte, AES-Schlüssel dieser Sitzung.

Wer K nicht kennt, kann kein gültiges Paket erzeugen. Beim `sync`
beweist das Handy seinen Besitz von K, indem es sein erstes Paket
gültig verschlüsselt.

### 5.4 Pakete

Ab der Eröffnung läuft alles in Paketen, abwechselnd (der PC fragt, das
Handy antwortet):

`{"typ":"paket","z":<Zähler>,"nonce":"<B64 12 Byte>","inhalt":"<B64 Chiffrat mit 16-Byte-Tag>"}`

- `inhalt` = AES-256-GCM(S, nonce, Klartext, AAD). Das Chiffrat enthält den
  Tag am Ende (wie `Cipher.doFinal` ihn liefert); die AAD setzt man mit
  `cipher.updateAAD(...)`.
- AAD = `richtung || z || n_pc || n_h`, mit `richtung` = 1 Byte
  (`0x01` PC → Handy, `0x02` Handy → PC), `z` = Zähler als 4 Byte
  big-endian, `n_pc` und `n_h` je 16 Byte.
- `z` zählt je Richtung getrennt, **beginnt bei 1** und steigt bei jedem
  Paket um genau 1. Ein Paket mit falschem Zähler ist ein Fehler
  (Wiedereinspielung). Jede Nonce ist 12 neue Zufallsbytes.
- Der Klartext ist ein **JSON-Objekt** mit dem Feld `art` (Abschnitte 6, 7).
- Ist die GCM-Prüfung nicht gültig, wird nichts gespeichert, die Sitzung
  wird mit `{"typ":"abbruch","grund":"fehler"}` beendet.

### 5.5 Abbruch und Ende

- Jederzeit, danach schließt die Verbindung:
  `{"typ":"abbruch","grund":"<Grund>"}`. Gründe: `fehler`, `unbekannt`,
  `zeit`, `belegt`, `adresse`.
- Das Ende einer Sitzung ist das Schließen der TCP-Verbindung durch den
  PC. Eine eigene Nachricht gibt es nicht.

## 6. Einstellungspaket (PC → Handy, einseitig)

Der PC sendet nach der Eröffnung ein Paket mit `art` = `einstellungen`:

```json
{"art":"einstellungen","v":2,"zeit":1796000000000,
 "einstellungen":{
   "denker":{"anbieter":"OpenRouter Mistral","ausweich":"Gemini Flash"},
   "openrouter":{"stimme_an":true,"tempo":1.0,
                 "stimme_modell":"microsoft/mai-voice-2.1-flash",
                 "stimme":"de-DE-Harper:MAI-Voice-2.1-Flash"},
   "post":{"adresse":"info@beispiel.de","server":"imap.beispiel.de",
           "port":993,"aktiv":true}},
 "schluessel":{"OPENROUTER_API_KEY":"…","GEMINI_API_KEY":"…"},
 "postfaecher":[
   {"name":"webseite","adresse":"info@beispiel.de",
    "server":"imap.beispiel.de","port":993,"kennwort":"…",
    "smtp_server":"smtp.beispiel.de","smtp_port":465,"aktiv":true}],
 "anbieter_liste":[{"name":"DeepSeek","schema":"openai",
                    "adresse":"https://…","modell":"deepseek-chat",
                    "schluessel":"DEEPSEEK_API_KEY"}]}
```

| Feld | Bedeutung |
|---|---|
| `zeit` | Zeitpunkt des Pakets, Millisekunden seit 1970 UTC |
| `einstellungen` | Einstellungsblöcke wie am PC, Schlüsselnamen siehe Abschnitt 8. Es kommen nur Blöcke und Unterschlüssel der Übertragen-Liste vor. Ein Block, den der PC nicht hat, fehlt. |
| `schluessel` | Umgebungsvariablen-Namen der Anbieterschlüssel mit ihrem Wert (siehe Abschnitt 8) |
| `postfaecher` | Alle Postfächer, für die am PC ein Kennwort hinterlegt ist |
| `anbieter_liste` | Anbieter mit Adresse und Modell, ohne Schlüssel |

Postfach-Felder: `name` (Rufname, klein, ohne Leerzeichen), `adresse`
(zugleich IMAP-Benutzername), `server` (IMAP, immer SSL/TLS), `port`
(meist 993), `kennwort`, `smtp_server` (leer, wenn unbekannt), `smtp_port`
(465 = SSL von Anfang an, 587 = STARTTLS, 0 wenn unbekannt), `aktiv`.
Pflichtfelder: `name`, `adresse`, `server`, `port`, `kennwort`.

**Wirkung am Handy:**

- Jeder Block in `einstellungen` ersetzt am Handy den Block gleichen
  Namens. Bei `post` ersetzt er nur die genannten Unterschlüssel.
- `schluessel`: Der Wert ersetzt den am Handy gespeicherten Schlüssel
  gleichen Namens. Schlüssel, die im Paket fehlen, bleiben unverändert.
- `postfaecher`: gleichnamige Postfächer werden ersetzt. Postfächer, die
  das Paket nicht nennt, werden **nicht** gelöscht.
- Das Handy nimmt **nur** Schlüssel der Übertragen-Liste (Abschnitt 8)
  an und ignoriert alles andere. So kann der PC Handy-eigene
  Einstellungen nie überschreiben, auch durch einen Fehler nicht.
- Das Handy speichert Kennwörter und Schlüssel nur verschlüsselt
  (Android Keystore, z. B. AES-Schlüssel im Keystore, Werte damit
  verschlüsselt in SharedPreferences).

**Antwort des Handys** (Paket, `art` = `quittung`):

`{"art":"quittung","bezug":"einstellungen","anzahl":<Zahl der übernommenen Werte>}`

`anzahl` dient nur dem Log. Fehlt die Quittung oder ist `bezug` falsch,
gilt die Sitzung als gescheitert.

**Wann der PC es sendet:** nach der Kopplung; danach bei jeder Änderung
der übertragenen Daten am PC; außerdem bei jedem fälligen
3-Stunden-Abgleich. Das Handy darf es jederzeit erneut erhalten und muss
das ohne Nebenwirkung können (idempotent).

## 7. Kontaktabgleich (beide Richtungen)

Der PC führt zusammen und ist die maßgebliche Stelle. Ablauf in einer
Sitzung, direkt nach dem Einstellungspaket (oder allein, wenn nur
Kontakte fällig sind):

| # | Richtung | Paket |
|---|---|---|
| 1 | P → H | `{"art":"kontakte_anfrage","v":2,"ortsvorwahl":"0221"}` |
| 2 | H → P | `{"art":"kontakte","v":2,"kontakte":[ … ]}` – **alle** Kontakte des Handys mit mindestens einer Nummer |
| 3 | P → H | `{"art":"kontakte_ergebnis","v":2,"ortsvorwahl":"0221","kontakte":[ … ]}` – das zusammengeführte Ergebnis |
| 4 | H → P | `{"art":"quittung","bezug":"kontakte_ergebnis","anzahl":<Zahl der geänderten oder neuen Kontakte am Handy>}` |

### 7.1 Kontakt

```json
{"id":"7f3a…","name":"Brunhilde Meier",
 "nummern":[{"art":"mobil","nummer":"+49 2238 1407593","vergleich":"022381407593"}],
 "notiz":"","geaendert":1796000000000}
```

| Feld | Typ | Bedeutung |
|---|---|---|
| `id` | Text | Kennung, 1 bis 64 Zeichen aus `A-Za-z0-9._-`, eindeutig und dauerhaft **je Kontakt**. Das Handy soll sie weltweit eindeutig wählen (UUID ohne Bindestriche, oder `h` + eigene Kennung). Fehlt sie oder ist sie ungültig, vergibt der PC eine. |
| `name` | Text | Anzeigename. Leer erlaubt: der PC nimmt dann die erste Nummer als Namen. Höchstens 200 Zeichen. |
| `nummern` | Liste | 1 bis 20 Einträge. Kontakte ohne Nummer werden nicht übertragen. |
| `nummern[].art` | Text | `mobil`, `festnetz`, `arbeit`, `zuhause`, `dienst` oder leer; höchstens 20 Zeichen |
| `nummern[].nummer` | Text | die Nummer, wie am Gerät gespeichert; höchstens 40 Zeichen. Der PC behält nur Ziffern, `+`, `*` und `#`. |
| `nummern[].vergleich` | Text | die normalisierte Nummer (7.2). Der PC rechnet sie **selbst neu aus** und verlässt sich nicht auf dieses Feld; das Handy soll sie trotzdem mitsenden. |
| `notiz` | Text | frei, höchstens 500 Zeichen, darf leer sein |
| `geaendert` | Zahl | Zeitpunkt der **letzten Änderung** dieses Kontakts, Millisekunden seit 1970 UTC. Am Handy z. B. `CONTACT_LAST_UPDATED_TIMESTAMP`. Unbekannt = 0. |

Höchstens 20 000 Kontakte je Liste. Das Format entspricht dem PC-Telefonbuch
(`telefonbuch.json`: `name`, `nummern` mit `art`, `nummer`, `vergleich`,
`notiz`), ergänzt um `id` und `geaendert`. Der PC speichert dort zusätzlich
`sig` (einen Fingerabdruck) und `quelle`; beides kommt nie auf die Leitung.

### 7.2 Normalisierung der Nummer

Wird für den Vergleich gebraucht. Genau diese Schritte, in dieser
Reihenfolge, mit `ortsvorwahl` aus der Nachricht (Vorgabe `0221`):

1. Enthält die Nummer `*` oder `#`: nur Ziffern, `+`, `*`, `#` behalten,
   fertig (keine weitere Regel).
2. Alle Zeichen außer Ziffern und `+` entfernen. Ein `+` zählt nur am
   Anfang; alle anderen `+` entfallen. Bleiben keine Ziffern: leer.
3. Beginnt die Nummer mit `00` (ohne `+`): die zwei Nullen durch `+`
   ersetzen.
4. Beginnt sie mit `+490`: ersetzen durch `0` (also `+49 (0)221…` →
   `0221…`). Beginnt sie mit `+49`: ersetzen durch `0`.
5. Beginnt sie jetzt mit `+` (anderes Land) oder mit `0`: fertig.
6. Hat sie höchstens 4 Ziffern (Kurzwahl): fertig.
7. Sonst ist es eine Ortsnummer: `ortsvorwahl` davorsetzen.

Beispiele (`ortsvorwahl` = `0221`): `+49 2238 1407593` → `022381407593`;
`0049 2238 1407593` → `022381407593`; `5433300` → `02215433300`;
`+43 1 2345` → `+4312345`; `610` → `610`; `**620` → `**620`.

### 7.3 Dieselbe Person

Zwei Kontakte sind **derselbe Kontakt**, wenn sie dieselbe `id` haben
**oder** mindestens eine gemeinsame normalisierte Nummer.

### 7.4 Konfliktregel (Zusammenführen, am PC)

Der PC bildet aus seiner Liste `A` und der Liste des Handys `B` das
Ergebnis `M`:

1. Jeder Kontakt aus `A` kommt nach `M`. Nichts geht verloren.
2. Für jeden Kontakt `b` aus `B`, der **keinem** Kontakt aus `M` gleicht
   (7.3): `b` kommt neu nach `M`. (Hat `b` keine oder eine schon
   vergebene `id`, vergibt der PC eine neue.)
3. Gleicht `b` einem Kontakt `a` aus `M`:
   - sind Name, Notiz und die Menge der Nummern (normalisierte Nummer und
     `art`) **gleich**: nichts zu tun;
   - sonst gewinnt **die neuere Änderung**: ist `b.geaendert` **größer** als
     `a.geaendert`, übernimmt `a` von `b` Name, Notiz und alle Nummern
     (als Ganzes, keine Mischung der Nummern) und den Zeitpunkt. Bei
     **Gleichstand oder wenn `a` neuer ist, gewinnt der PC**.
   - Die `id` von `a` bleibt in jedem Fall.
4. **Kontakte werden nie gelöscht.** Ein am Handy oder am PC gelöschter
   Kontakt kommt beim nächsten Abgleich von der anderen Seite zurück.
   Löschen geht nur mit Löschen auf beiden Seiten.

Am PC wird bei jeder Änderung an einem Kontakt `geaendert` auf die
aktuelle Zeit gesetzt. Kontakte, die der PC aus der Zeit vor dem Abgleich
kennt (ohne Zeitpunkt), bekommen beim ersten Abgleich den früheren Stand
der Telefonbuch-Datei als Zeitpunkt.

### 7.5 Wirkung am Handy (Paket 3)

Für jeden Kontakt `m` aus `kontakte_ergebnis`:

1. Gibt es am Handy einen Kontakt mit derselben `id`, ersetzt `m` ihn.
   Sonst: gibt es einen mit einer gemeinsamen normalisierten Nummer
   (7.2, mit der `ortsvorwahl` aus dem Paket), ersetzt `m` den ersten
   solchen Kontakt (inklusive `id`; das Handy merkt sich die neue `id`).
2. Sonst legt das Handy `m` neu an.
3. Hat der Kontakt am Handy seit dem Senden von Paket 2 einen **größeren**
   `geaendert` als `m.geaendert`, bleibt der Handy-Kontakt unverändert
   (er geht beim nächsten Abgleich ein).
4. Das Handy **löscht nichts**. Kontakte, die in `kontakte_ergebnis`
   fehlen, bleiben stehen.
5. Der Zeitpunkt `geaendert` des übernommenen Kontakts ist der aus
   `m` (nicht „jetzt“), damit der nächste Abgleich keinen Unterschied
   sieht.

Ein Handy, das Kontakte nicht ändern darf (Berechtigung fehlt), antwortet
mit `anzahl` 0 und ändert nichts.

## 8. Übertragen und nie übertragen

Die **Datenliste** steht an einer Stelle: `assi_kopplung_liste.py` (leicht
änderbar, nur dort). Diese Tabelle gibt ihren Stand wieder.

**PC → Handy (wandert):**

| Was | Wo am PC | Im Paket |
|---|---|---|
| Gesprächsführer und Ausweich (Kategorie Anbieter) | `einstellungen.json` Block `denker` | `einstellungen.denker` |
| OpenRouter komplett (Stimme an/aus, Tempo, Stimmenmodell, Stimme) | Block `openrouter` | `einstellungen.openrouter` |
| OpenRouter-Schlüssel | `OPENROUTER_API_KEY` (Umgebung, `.env`, Schlüsseldatei), weitere `OPENROUTER_…` | `schluessel` |
| Weitere Anbieterschlüssel | `DEEPSEEK_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` und jeder in `anbieter.json` genannte Schlüsselname | `schluessel` |
| Anbieterliste (Adresse, Modell, Name; ohne Schlüssel) | `anbieter.json` | `anbieter_liste` |
| Alle E-Mail-Postfächer mit Zugang und Einstellungen je Postfach | Block `post` `konten`, Kennwort aus `MAIL_KENNWORT_<NAME>` | `postfaecher` |
| Allgemeine Postfach-Einstellungen | Block `post`, nur `adresse`, `server`, `port`, `aktiv` | `einstellungen.post` |
| Kontakte | `telefonbuch.json` | Abschnitt 7 |

**Nie übertragen (bleibt am PC), mit Grund:** `mikrofon` (PC-Mikrofon),
`weckwort`, `weckwort_schwelle`, `weckwort_gelernt`,
`weckwort_anzeige_ton` (PC-Weckwort), `echo_unterdrueckung`, `stimme`
(PC-Stimme und PC-Lautstärke), `audio`, `spracherkennung` (Whisper am PC),
`rueckmeldung`, `telefon` und alles aus `.env.fritzbox` (Fritzbox/SIP am
PC), `notruf`, `radio`, `freigaben`, `kalender`, `einkauf`, `alarme`,
`fenster`, `darstellung`, `einstellungen_letzte`, `ereignis_waechter`,
`vorlesen`, sowie die Schlüssel mit den Anfängen `FRITZ_`, `SIP_`,
`ELEVENLABS_`, `GOOGLE_`. `name`, `nutzer` und `nachrichten` wandern
derzeit auch nicht (nicht beauftragt, leicht nachzurüsten).

**Nur Handy (der PC überschreibt sie nie):** zum Beispiel
Weckwort-Empfindlichkeit am Handy, Weckwort-Name am Handy, Mikrofon- und
Ausgabewahl am Handy, Lautstärke am Handy. Die Handy-Seite führt die
Liste ihrer eigenen Schlüssel. Weil sie nur Schlüssel der
Übertragen-Liste aus dem Paket annimmt (Abschnitt 6), kann der PC sie
nicht berühren.

Wer die Liste ändert, ändert sie in `assi_kopplung_liste.py` und hier.

## 9. Adressen

Erlaubt sind nur:

- IPv4 `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`
- IPv6 `fe80::/10` (Link-local); IPv4-gemappte IPv6-Adressen werden als
  IPv4 geprüft.

Alles andere (auch `127.0.0.1`) lehnt jede Seite sofort ab: der PC
spricht kein Handy an, dessen Antwort von dort kommt; das Handy
beantwortet keine Suche und nimmt keine TCP-Verbindung von dort an. Der
PC verbindet sich nur mit einer erlaubten Adresse.

## 10. Zeitgrenzen

| Was | Wert |
|---|---|
| PC sucht das Handy | höchstens 10 s, Suche jede Sekunde |
| PC verbindet per TCP | 5 s |
| PC wartet auf eine Nachricht des Handys | 20 s je Nachricht |
| Wiederholung, wenn das Handy nicht erreichbar war | nach 5 min, still |
| Abgleich auch ohne Änderung | alle 3 h |
| Prüfung auf Änderung am PC | jede Minute |

Das Handy darf nach 30 Sekunden Stille in einer Sitzung schließen.

## 11. Fehlerfälle

| Fall | PC | Handy |
|---|---|---|
| Keine Antwort auf die Suche | Kopplung: „Handy nicht gefunden.“ Abgleich: still, später wieder | – |
| Antwort von fremder Adresse | ignoriert | – |
| TCP-Verbindung scheitert | wie nicht gefunden | – |
| Falsches JSON, falscher `typ`, falsches `v`, falscher Zähler | Sitzung zu, Kopplung: „Handy nicht gefunden.“ | Sitzung zu |
| GCM-Prüfung scheitert | Sitzung zu, nichts gespeichert | `abbruch` `fehler`, nichts speichern |
| `sync` mit unbekannter Kennung | – | `abbruch` `unbekannt` |
| Quittung fehlt | Sitzung gescheitert | – |
| Verbindung bricht nach dem ersten gültigen Paket ab | Kopplung gilt, „Handy verbunden.“ | – |
| Kontaktteil scheitert, Einstellungen sind durch | Einstellungen gelten als übertragen, Kontakte beim nächsten Abgleich | – |
| Handy schaltet das WLAN ab | still, Wiederholung nach 5 min | – |

Ansagen am PC: „Handy wird verbunden.“ (Start), „Handy verbunden.“ (Erfolg),
„Handy nicht gefunden.“ (alles andere, was schiefgeht). Der Abgleich im
Hintergrund spricht nie.

**Geheimnisse:** Kennwörter und Schlüssel erscheinen auf keiner Seite in
Logs, Fehlertexten oder Ansagen und nie im Klartext auf der Leitung. Im
Log stehen nur Anzahlen (Blöcke, Schlüssel, Postfächer, Kontakte).

## 12. Sicherheit und Grenzen

- Die Zustimmung ist das Auslösen am PC, nicht eine Bestätigung am
  Handy. Wer in der kurzen Zeit der Suche im Heim-WLAN als Erster auf die
  Suche des PCs antwortet, wird gekoppelt. Das ist die Wahl des Benutzers
  („einfach vor Sicherheit“). Gegenmittel am Handy: nur in der App offen
  und nur aus dem Heimnetz annehmen.
- Ein schon gekoppeltes Handy darf neue Kopplungen ablehnen, solange es
  das PC-Gerät nicht vergessen hat; die Regel dafür liegt bei der
  Handy-Seite. Der Standard ist: **annehmen** (Abschnitt 3.1).
- Verschlüsselung und Echtheit der Sitzungen stützen sich auf K. Ohne K
  gibt es kein gültiges Paket. Geht K verloren (neues Handy, App neu
  installiert), muss neu gekoppelt werden.

## 13. Prüfwerte für das Handy

Zum Selbsttest der Handy-Implementierung dienen die PC-Funktionen in
`assi_kopplung.py`: `protokoll_hash`, `koppelschluessel_ableiten`,
`sitzungsschluessel`, `paket_aad`. Mit festen Eingaben (alle Bytes 0x01
für `Z`, 0x02 für `T`, `n_pc` = 16 × 0x03, `n_h` = 16 × 0x04) lassen
sich K und S am PC berechnen und am Handy vergleichen. Der Rundlauf mit
dem echten PC ist der eigentliche Test: Kopplung, danach ein Abgleich
mit einem geänderten Kontakt auf jeder Seite.
