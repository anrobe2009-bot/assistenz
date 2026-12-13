"""Assistenz - was die Kopplung zwischen PC und Handy uebertraegt.

Eine Datenliste an einer Stelle. Wer etwas aufs Handy mitgeben oder
dort lassen will, aendert nur diese Datei. Die Liste steht auch in
docs/KOPPLUNG_PROTOKOLL.md (Abschnitt 8); beide muessen zusammenpassen.

REGEL: Es wandert nur, was hier ausdruecklich steht (Positivliste).
Alles andere bleibt am PC - auch Einstellungen, die man hier vergessen
hat. Die Liste NIE_UEBERTRAGEN ist keine Sperre, sondern eine
Gedaechtnisstuetze und die Grundlage der Tests: Sie nennt, was
bewusst nicht wandert und warum.
"""

# ------------------------------------------------------------ Zeiten

# Wie oft der PC auch ohne Aenderung abgleicht, solange das Handy
# erreichbar ist (Sekunden).
ABGLEICH_INTERVALL_SEK = 3 * 60 * 60

# Wartezeit nach einem Versuch, bei dem das Handy nicht antwortete.
WIEDERHOLUNG_SEK = 5 * 60

# Wie oft der PC nachsieht, ob ein Abgleich faellig ist (Millisekunden).
TAKT_MS = 60 * 1000

# ------------------------------------------------ PC -> Handy: Einstellungen

# Bloecke aus einstellungen.json. None = der ganze Block, eine Liste
# = nur diese Unterschluessel.
UEBERTRAGEN_EINSTELLUNGEN = {
    # Kategorie Anbieter: Gespraechsfuehrer und Ausweich.
    "denker": None,
    # OpenRouter komplett: Stimme an/aus, Tempo, Stimmenmodell, Stimme.
    "openrouter": None,
    # Postfach-Einstellungen. Die Konten selbst (mit Kennwort) stehen
    # im Feld "postfaecher" des Pakets, nicht hier.
    "post": ["adresse", "server", "port", "aktiv"],
}

# Dateien im Projektordner, die als Liste mitgehen (Feldname -> Datei).
# Sie enthalten keine Schluessel: Anbieter, Adresse, Modell.
UEBERTRAGEN_DATEIEN = {
    "anbieter_liste": "anbieter.json",
}

# Schluessel aus der .env (und beim OpenRouter-Schluessel auch aus der
# Schluesseldatei). Dazu kommen die Schluesselnamen aus anbieter.json.
UEBERTRAGEN_ENV_NAMEN = [
    "OPENROUTER_API_KEY",
    "DEEPSEEK_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
]
UEBERTRAGEN_ENV_PRAEFIXE = ["OPENROUTER_"]

# Alle E-Mail-Postfaecher mit Zugang (Kennwort aus der .env) und
# Einstellungen je Postfach: Name, Adresse, IMAP, SMTP, aktiv.
UEBERTRAGEN_POSTFAECHER = True

# ------------------------------------------------ bleibt am PC

# Einstellungsbloecke, die NIE wandern, mit dem Grund.
NIE_UEBERTRAGEN_EINSTELLUNGEN = {
    "mikrofon": "PC-Mikrofon",
    "weckwort": "PC-Weckwort und Modell",
    "weckwort_schwelle": "PC-Empfindlichkeit",
    "weckwort_gelernt": "PC-Weckwort",
    "weckwort_anzeige_ton": "PC-Anzeige",
    "echo_unterdrueckung": "PC-Tonserver",
    "stimme": "PC-Stimme und PC-Lautstaerke",
    "audio": "PC-Ausgabegeraet",
    "spracherkennung": "Whisper-Modell am PC",
    "rueckmeldung": "Rahmen, Welle, Grossanzeige am PC",
    "telefon": "Fritzbox und SIP am PC",
    "notruf": "Notrufkette haengt an der PC-Telefonie",
    "radio": "PC-Radio",
    "freigaben": "Freigaben des PCs",
    "kalender": "Google-Kalender des PCs",
    "einkauf": "HAUSGEMACHT am PC",
    "alarme": "Alarme des PCs",
    "fenster": "Fensterlage am PC",
    "darstellung": "Darstellung am PC",
    "einstellungen_letzte": "Merker der PC-Oberflaeche",
    "ereignis_waechter": "PC-Waechter",
    "vorlesen": "PC-Oberflaeche",
    "name": "nicht beauftragt, leicht nachruestbar",
    "nutzer": "nicht beauftragt, leicht nachruestbar",
    "nachrichten": "nicht beauftragt, leicht nachruestbar",
}

# Nie aus der .env und .env.fritzbox uebertragen.
NIE_UEBERTRAGEN_ENV_PRAEFIXE = ["FRITZ_", "SIP_", "ELEVENLABS_",
                                "GOOGLE_"]

# Einstellungen, die es nur am Handy gibt. Der PC schickt sie nie und
# das Handy nimmt aus dem Paket nur Schluessel dieser Liste an,
# deshalb kann der PC sie nie ueberschreiben. Beispiele, die Liste
# fuehrt die Handy-Seite.
NUR_HANDY = [
    "weckwort_empfindlichkeit",
    "weckwort_name",
    "mikrofon",
    "lautstaerke",
    "ausgabegeraet",
]

# ------------------------------------------------ Grenzen der Kontakte

MAX_KONTAKTE = 20000
MAX_NUMMERN = 20
MAX_NAME = 200
MAX_NOTIZ = 500
MAX_NUMMER = 40
