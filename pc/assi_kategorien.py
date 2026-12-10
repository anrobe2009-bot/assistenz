"""Assistenz - die Kategorien der Einstellungen als Datenliste.

Eine neue Kategorie (zum Beispiel "Stimme anlernen") ist ein Eintrag in
KATEGORIEN, mehr nicht: Name, ein kurzer Satz, Farbe und die Seite
(Modul und Klasse). Das Menue (assi_einstellungsbild), die Regie
(assi_einstellungsseite) und die Farben lesen alle hier.

DIE FARBE TRAEGT DEN ORT

Fuer der Benutzer ist die Kategorienfarbe ein tragender Kanal: Er erkennt sie
am Balken am Rand jeder Zeile. Sie bleibt je Kategorie fest.

ALTE SCHLUESSEL

Stimme, Audio und Mikrofon sind eine Kategorie "Stimme und Ton" mit
vier Abschnitten. Die alten Schluessel e_stimme, e_audio und e_mikrofon
fuehren ueber ALIASE in den passenden Abschnitt - die Sprachbefehle
"Mikrofon einstellen", "Mikrofon finden" und "Audio einstellen" landen
so direkt dort.
"""

import logging

_log = logging.getLogger("assistenz.kategorien")

# Name, Satz, Farbe, Seite (Modul, Klasse), bereit. Reihenfolge = Reihenfolge
# im Menue und beim Tabben; Neues geht ans Ende.
KATEGORIEN = [
    {"schluessel": "e_name", "name": "Name und Anzeige",
     "satz": "Name, Weckwort, Anrede, Notrufdaten und die R\u00fcckmeldung.",
     "farbe": "#8fd9a8", "seite": ("assi_feld_name", "FeldName"),
     "bereit": True},
    {"schluessel": "e_stimmeton", "name": "Stimme und Ton",
     "satz": "Stimme, Mikrofon, Lautst\u00e4rke und Spracherkennung.",
     "farbe": "#b39ddb",
     "seite": ("assi_feld_stimmeton", "FeldStimmeTon"), "bereit": True},
    {"schluessel": "e_anbieter", "name": "Anbieter",
     "satz": "Gespr\u00e4chsf\u00fchrer, Ausweich und Zugangsschl\u00fcssel.",
     "farbe": "#90c8f0", "seite": ("assi_feld_anbieter", "FeldAnbieter"),
     "bereit": True},
    {"schluessel": "e_telefon", "name": "Telefon",
     "satz": "Fritzbox, SIP-Zugang, R\u00fcckfrage vor dem Anrufen.",
     "farbe": "#f0d98c", "seite": ("assi_feld_telefon", "FeldTelefon"),
     "bereit": True},
    {"schluessel": "e_telefonbuch", "name": "Telefonbuch",
     "satz": "Kontakte ansehen, \u00e4ndern, l\u00f6schen und einlesen.",
     "farbe": "#f5b98a",
     "seite": ("assi_feld_telefonbuch", "FeldTelefonbuch"),
     "bereit": True},
    {"schluessel": "e_nachrichten", "name": "Postfach",
     "satz": "Adresse, Server und Kennwort des E-Mail-Postfachs.",
     "farbe": "#a8b8d0", "seite": ("assi_feld_post", "FeldPost"),
     "bereit": True},
    {"schluessel": "e_gedaechtnis", "name": "Gedächtnis",
     "satz": "Was der Assistent \u00fcber dich gespeichert hat.",
     "farbe": "#e6a3c8",
     "seite": ("assi_feld_gedaechtnis", "FeldGedaechtnis"),
     "bereit": True},
    {"schluessel": "e_musik", "name": "Musik",
     "satz": "Radiosender und Spotify.",
     "farbe": "#c9e08a", "seite": None, "bereit": False,
     "grund": "Radio und Spotify sind noch nicht gebaut."},
    {"schluessel": "e_kalender", "name": "Kalender",
     "satz": "Der gemeinsame Google-Kalender.",
     "farbe": "#f0b0b0", "seite": ("assi_feld_kalender", "FeldKalender"),
     "bereit": True},
    {"schluessel": "e_freigaben", "name": "Freigaben",
     "satz": "Notruf, Kamera, Mikrofon und was der Assistent tun darf.",
     "farbe": "#c4ccd6",
     "seite": ("assi_feld_freigaben", "FeldFreigaben"), "bereit": True},
]

# Alte Schluessel -> (Kategorie, Abschnitt). Der Abschnitt ist der
# Schluessel in FeldStimmeTon.ABSCHNITTE.
ALIASE = {
    "e_stimme": ("e_stimmeton", "stimme"),
    "e_mikrofon": ("e_stimmeton", "mikrofon"),
    "e_audio": ("e_stimmeton", "lautstaerke"),
    "e_weckwort": ("e_stimmeton", "weckwort"),
    "e_anlernen": ("e_stimmeton", "anlernen"),
}


def finde(schluessel):
    for k in KATEGORIEN:
        if k["schluessel"] == schluessel:
            return k
    return None


def aufloesen(schluessel):
    """(Kategorie-Schluessel, Abschnitt oder None) zu einem Schluessel,
    auch einem alten."""
    if schluessel in ALIASE:
        return ALIASE[schluessel]
    return schluessel, None


def farben():
    return {k["schluessel"]: k["farbe"] for k in KATEGORIEN}


def seiten():
    """Schluessel -> (Modul, Klasse) der Seiten, die es gibt."""
    return {k["schluessel"]: k["seite"] for k in KATEGORIEN
            if k.get("seite")}
