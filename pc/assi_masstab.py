"""Assistenz - der eine Massstab: die Groesse des Fensters.

Der Benutzer zieht das Fenster mit der Maus gross oder klein, und alles darin
waechst mit wie bei einem Foto: Schrift, Knoepfe, Zeilen, Abstaende,
Symbole. Es gibt dafuer genau eine Zahl, den Faktor, und genau eine
Quelle, aus der er kommt: die tatsaechliche Fenstergroesse.

    faktor = min(Breite / 960, Hoehe / 720), begrenzt auf 0,67 bis 3,0

960 mal 720 Pixel ist die normale, feine Darstellung (Faktor 1,0). Die
kleinere der beiden Seiten gewinnt, damit ein sehr breites, flaches
Fenster keine Knoepfe bekommt, die nicht mehr hineinpassen. Die
Untergrenze 0,67 (2/3) ist das Verhaeltnis von 640 mal 480, der kleinsten
Fenstergroesse (MIN_BREITE, MIN_HOEHE): Darunter wird nichts mehr
kleiner, das Fenster laesst sich aber auch nicht weiter verkleinern.

SCHRIFT IN PIXELN

Schrift wird hier in Pixeln angegeben, nicht in Punkten: Punkte
rechnet Qt ueber die Bildschirm-DPI (Textskalierung des Systems) in
Pixel um, und dann gaebe es zwei Massstaebe, die sich multiplizieren
(System und Fenster). Der Faktor soll die einzige Quelle sein.
Wer die Schrift groesser haben will, macht das Fenster groesser.
"""

import logging

_log = logging.getLogger("assistenz.masstab")

BASIS_BREITE = 960.0
BASIS_HOEHE = 720.0
MIN_FAKTOR = 640.0 / 960.0
MAX_FAKTOR = 3.0

# Kleinste Fenstergroesse. 640 mal 480 ergibt genau MIN_FAKTOR.
MIN_BREITE = 640
MIN_HOEHE = 480

# Grundmasse bei Faktor 1,0, in Pixeln.
TEXT_PX = 20
TITEL_PX = 34
UEBERSCHRIFT_PX = 24
NEBENTEXT_PX = 17


def faktor_fuer(breite, hoehe=None):
    """Der Faktor zu einer Fenstergroesse (Breite, Hoehe in Pixeln)."""
    try:
        quer = float(breite or BASIS_BREITE) / BASIS_BREITE
        if hoehe:
            quer = min(quer, float(hoehe) / BASIS_HOEHE)
    except Exception as fehler:
        _log.warning("Faktor: %s", fehler)
        return 1.0
    return max(MIN_FAKTOR, min(MAX_FAKTOR, quer))


def faktor_von(widget):
    """Der Faktor des Fensters, in dem das Widget sitzt."""
    try:
        fenster = widget.window()
        return faktor_fuer(fenster.width(), fenster.height())
    except Exception as fehler:
        _log.warning("Faktor vom Fenster: %s", fehler)
        return 1.0


def px(wert, faktor):
    """Ein Grundmass mal Faktor, mindestens ein Pixel."""
    return max(1, int(round(float(wert) * float(faktor))))
