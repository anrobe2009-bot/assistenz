"""das Farbschema - eine Quelle fuer alle Projekte.

WARUM FARBE UND NICHT FORM

Lange galt hier die Regel, Farbe sei fuer den Benutzer keine
Information und alles muesse ueber Form und Text laufen. Das war
nur zur Haelfte richtig und hat ihn eher behindert.

Richtig ist: Er erkennt Farben zuverlaessig und benennt sie
sicher. Was er nicht erkennt, sind Schrift, Formen, Gesichter
und Mimik. Farbe ist also nicht ein schwacher Zusatz, sondern
sein Hauptzugang zur Oberflaeche.

Daraus folgt umgekehrt zur bisherigen Bauweise: Die Farbe traegt
die Bedeutung. Der Text steht daneben, damit die Sprachausgabe
ihn vorlesen kann und damit Sehende dasselbe verstehen.

WAS SICH NICHT AENDERT

Dunkelgrau und Schwarz kommen nie nebeneinander vor - das ist
das einzige Paar, das fuer den Benutzer zusammenfaellt. Grau gibt es
hier deshalb nur hell.

PASTELL, KEINE VOLLTOENE

Ausdrueckliche Vorliebe. Damit blasse Toene trotzdem
auseinanderzuhalten sind, stehen sie weit im Farbkreis
auseinander und haben zusaetzlich verschiedene Helligkeit.
Liegen zwei einmal nebeneinander, trennt sie die Helligkeit.

DIE BEDEUTUNG HAENGT AN DER HANDLUNG, NICHT AM FENSTER

Speichern ist ueberall gruen, Loeschen ueberall rosa - im
Assistenten wie in jedem anderen Projekt. Sieben Farben lernen
sich einmal, zwanzig verschiedene Knoepfe nie.

ZWEI EBENEN, SEIT 23.08.2026

Der Benutzer hat am 23.08.2026 zu Recht beanstandet, dass Oberflaechen
aus lauter kraeftigen Flaechen plump aussehen - "70er Jahre
Neonfarben". Der Grund lag nicht an den Farben selbst, sondern
daran, dass alles dieselbe Staerke hatte. Wo alles laut ist,
sagt nichts mehr etwas.

Deshalb gibt es jetzt zwei Ebenen:

  FLAECHEN sind blass. Karten, Gruppen, Hintergruende. Sie
  gliedern nur und tragen keine Auskunft.

  HANDLUNGEN bleiben kraeftig. Knoepfe, Auswahl, Warnung. Das
  ist des Benutzers Kanal und der bleibt laut.

Damit sieht es ruhig aus und die Farbe behaelt trotzdem ihre
Aufgabe. Nichts an der alten Ebene wurde geaendert; wer sie
weiter benutzt, merkt von der neuen nichts.
"""

import json
import os


# Die sechs Farben plus Grau. grund ist die Flaeche, rand die
# Umrandung fuer den Fokus, schrift die Beschriftung darauf.
#
# GESTUFTE SAETTIGUNG
#
# Der Benutzer unterschied Tuerkis und Gruen nicht - beide hatten
# denselben Weissanteil und lagen im Farbkreis zu nah
# beieinander. Seine Erklaerung traf den Kern: Zwei Pastelltoene
# mit gleichem Weissanteil verschwimmen, zwei mit deutlich
# verschiedenem nicht.
#
# Deshalb hat jede Farbe hier ihre eigene Stufe. Nachbarn im
# Farbkreis stehen nie auf derselben - Gelb sehr hell neben
# Orange mittel trennt beide, obwohl sie benachbart sind.
#
# Kraeftiger heisst dabei etwa sechzig Prozent Farbanteil, nicht
# neunzig. Volltoene sind ausdruecklich unerwuenscht, und
# knallige Flaechen waeren auch kein Gewinn.
#
# Tuerkis ist entfallen. Neu und Anlegen sind ohnehin
# zustimmende Handlungen und gehoeren zu Gruen.
SCHRIFT = "#1A1A1A"

FARBEN = {
    "gruen": {
        "grund": "#72CA80",
        "rand": "#2F933E",
        "schrift": SCHRIFT,
        "stufe": "kraeftig",
        "bedeutung": "Zusagen: Speichern, Eintragen, Annehmen",
    },
    "blau": {
        "grund": "#7DAFE8",
        "rand": "#176FD4",
        "schrift": SCHRIFT,
        "stufe": "kraeftig",
        "bedeutung": "Aendern: Bearbeiten, Einstellungen",
    },
    "violett": {
        "grund": "#CCA8DC",
        "rand": "#9C49C0",
        "schrift": SCHRIFT,
        "stufe": "kraeftig",
        "bedeutung": "Sonstiges, Anzeigen, Oeffnen",
    },
    "orange": {
        "grund": "#EE9D63",
        "rand": "#CE5B09",
        "schrift": SCHRIFT,
        "stufe": "mittel",
        "bedeutung": "Holen: Suchen, Aktualisieren, Einlesen",
    },
    "rosa": {
        "grund": "#EF9FB7",
        "rand": "#EB2963",
        "schrift": SCHRIFT,
        "stufe": "mittel",
        "bedeutung": "Unwiderruflich: Loeschen, Abweisen, Auflegen",
    },
    "gelb": {
        "grund": "#EFEAC8",
        "rand": "#DBCB61",
        "schrift": SCHRIFT,
        "stufe": "hell",
        "bedeutung": "Achtung: Hinweis, laeuft noch, Warnung",
    },
    "grau": {
        "grund": "#DEDEDE",
        "rand": "#A1A1A1",
        "schrift": SCHRIFT,
        "stufe": "hell",
        "bedeutung": "Neutral: Abbrechen, Zurueck, Schliessen",
    },
}


# Welche Handlung welche Farbe bekommt. Hier wird nachgesehen,
# nicht im Kopf entschieden - sonst ist Speichern in einem
# Fenster gruen und im naechsten blau.
ROLLEN = {
    # gruen - alles Zustimmende, auch das Anlegen
    "speichern": "gruen",
    "bestaetigen": "gruen",
    "annehmen": "gruen",
    "uebernehmen": "gruen",
    "ja": "gruen",
    "starten": "gruen",
    "neu": "gruen",
    "anlegen": "gruen",
    "eintragen": "gruen",
    "hinzufuegen": "gruen",

    # blau
    "bearbeiten": "blau",
    "aendern": "blau",
    "einstellungen": "blau",

    # violett
    "anzeigen": "violett",
    "oeffnen": "violett",
    "sonstiges": "violett",

    # orange
    "suchen": "orange",
    "holen": "orange",
    "einlesen": "orange",
    "aktualisieren": "orange",

    # rosa
    "loeschen": "rosa",
    "entfernen": "rosa",
    "abweisen": "rosa",
    "auflegen": "rosa",
    "ablehnen": "rosa",
    "beenden": "rosa",

    # gelb
    "achtung": "gelb",
    "warnung": "gelb",
    "hinweis": "gelb",
    "laeuft": "gelb",

    # grau
    "abbrechen": "grau",
    "zurueck": "grau",
    "schliessen": "grau",
    "nein": "grau",
}


def farbe(rolle):
    """Die Farbe zu einer Handlung.

    Unbekannte Rollen bekommen Grau. Lieber neutral als
    zufaellig bunt - eine falsche Farbe waere eine falsche
    Auskunft."""
    name = ROLLEN.get((rolle or "").lower(), "grau")
    return FARBEN[name]


def stil(rolle, faktor=1.0):
    """Ein Qt-Stil fuer eine Schaltflaeche.

    faktor skaliert Schrift, Polster und Rand mit der
    Fenstergroesse. Der Benutzer zieht das Fenster gross, wenn er
    genau hinsehen will, und klein, wenn es nur nebenher
    laeuft - dann soll alles mitwachsen und nicht nur der
    leere Platz drumherum."""
    f = farbe(rolle)
    faktor = max(0.5, min(float(faktor or 1.0), 2.5))

    schrift = max(9, int(round(18 * faktor)))
    hoch = max(5, int(round(14 * faktor)))
    quer = max(8, int(round(22 * faktor)))
    rand = max(2, int(round(3 * faktor)))
    ecke = max(4, int(round(10 * faktor)))

    return (
        "QPushButton {"
        " background-color: %(grund)s;"
        " color: %(schrift)s;"
        " border: %(rand)dpx solid %(randfarbe)s;"
        " border-radius: %(ecke)dpx;"
        " padding: %(hoch)dpx %(quer)dpx;"
        " font-size: %(groesse)dpt;"
        " font-weight: bold;"
        " }"
        "QPushButton:hover {"
        " border: %(rand)dpx solid %(schrift)s;"
        " }"
        "QPushButton:focus {"
        " border: %(fokus)dpx solid %(schrift)s;"
        " }"
        "QPushButton:disabled {"
        " background-color: %(blass)s;"
        " color: #7A7A7A;"
        " border: %(rand)dpx solid %(blassrand)s;"
        " }"
        % {"grund": f["grund"], "schrift": f["schrift"],
           "randfarbe": f["rand"], "rand": rand,
           "blass": _verblassen(f["grund"]),
           "blassrand": _verblassen(f["rand"], 0.55),
           "fokus": rand + 2, "ecke": ecke,
           "hoch": hoch, "quer": quer, "groesse": schrift})


# PATCH-MARKE gesperrtfarbe

def _verblassen(farbe, anteil=0.70):
    """Mischt eine Farbe mit dem dunklen Fenstergrund.

    Ein gesperrter Knopf war grau und sah aus wie ein Fehler.
    Jetzt behaelt er seinen Farbton, nur stumpf: Der Benutzer erkennt
    weiter, welcher Knopf es ist, und zugleich, dass er gerade
    nicht geht.

    Farbe bleibt damit auch im gesperrten Zustand eine Auskunft.
    Grau waere eine Auskunft weniger."""
    farbe = (farbe or "#808080").lstrip("#")
    try:
        r = int(farbe[0:2], 16)
        g = int(farbe[2:4], 16)
        b = int(farbe[4:6], 16)
    except Exception:
        return "#5A5A5A"

    # Der dunkle Grund, mit dem gemischt wird.
    gr, gg, gb = 0x1E, 0x28, 0x30

    def mische(wert, grund):
        return int(round(wert * (1 - anteil) + grund * anteil))

    return "#%02X%02X%02X" % (mische(r, gr), mische(g, gg),
                              mische(b, gb))


def faerben(knopf, rolle, faktor=1.0):
    """Faerbt eine Schaltflaeche und traegt die Farbe nach.

    Die Rolle wird am Knopf vermerkt. Dadurch kann skalieren()
    spaeter alle Knoepfe eines Fensters wiederfinden und neu
    einfaerben, ohne dass jedes Fenster eine eigene Liste
    fuehren muss.

    Der Farbname kommt in die Beschreibung fuer den
    Screenreader: So hoert der Benutzer, welche Farbe ein Knopf hat,
    wenn er ihn gerade nicht ansieht."""
    name = ROLLEN.get((rolle or "").lower(), "grau")
    knopf.setProperty("farbrolle", rolle)
    knopf.setStyleSheet(stil(rolle, faktor))

    vorhanden = knopf.accessibleDescription() or ""
    zusatz = "Farbe %s" % name
    if zusatz not in vorhanden:
        knopf.setAccessibleDescription(
            (vorhanden + " " + zusatz).strip())
    return knopf


# Die Breite, bei der der Faktor eins gilt. Darunter wird alles
# kleiner, darueber groesser.
GRUNDBREITE = 720.0


def faktor_fuer(breite, hoehe=None):
    """Der Skalierungsfaktor fuer eine Fenstergroesse.

    Die Hoehe zaehlt mit, sonst wuerde ein breites, flaches
    Fenster riesige Knoepfe bekommen, die nicht mehr
    hineinpassen. Es gewinnt die kleinere der beiden Seiten."""
    # PATCH-MARKE: fenstermass-17-oktober
    # Eine Quelle fuer den Massstab: assi_masstab (Basis 960 mal 720).
    import assi_masstab
    return assi_masstab.faktor_fuer(breite, hoehe)


def skalieren(fenster, faktor=None):
    """Faerbt alle Knoepfe eines Fensters in neuer Groesse.

    Gefunden werden sie ueber die vermerkte Rolle - wer keine
    hat, bleibt unberuehrt. So laesst sich das an ein
    resizeEvent haengen, ohne irgendwo Listen zu pflegen.

    Knoepfe der hellen Ebene sind an der Eigenschaft farbstil
    erkennbar und bekommen den hellen Stil zurueck. Ohne diese
    Eigenschaft bleibt alles wie frueher."""
    from PySide6.QtWidgets import QPushButton

    if faktor is None:
        faktor = faktor_fuer(fenster.width(), fenster.height())

    anzahl = 0
    for knopf in fenster.findChildren(QPushButton):
        rolle = knopf.property("farbrolle")
        if not rolle:
            continue
        if knopf.property("farbstil") == "hell":
            knopf.setStyleSheet(stil_hell(rolle, faktor))
        else:
            knopf.setStyleSheet(stil(rolle, faktor))
        anzahl += 1
    return anzahl


# ================================================================
# DIE HELLE EBENE - seit 23.08.2026
# ================================================================
#
# Vorbild war eine Oberflaeche, die der Benutzer am 23.08.2026 gezeigt
# hat: heller Grund, blass getoente Karten, und genau ein
# kraeftiger Knopf mit Verlauf und dunklem Rand. Er wollte die
# Toene etwa fuenfzehn Prozent kraeftiger als dort - sonst
# traegt die Flaeche fuer ihn gar nichts mehr.
#
# Die Toene hier liegen deshalb bei rund zwanzig Prozent
# Farbanteil statt der zehn des Vorbilds. Sie sind Gliederung,
# keine Auskunft.

# Der Seitengrund. Warmweiss, nicht reinweiss - reinweiss neben
# blassen Toenen laesst diese schmutzig wirken.
GRUND_SEITE = "#FAF9F6"
GRUND_KARTE = "#FFFFFF"

# Schrift auf hellem Grund. LEISE ist fuer Beiwerk, das gelesen
# werden darf, aber nicht muss.
SCHRIFT_DUNKEL = "#1A1A1A"
SCHRIFT_LEISE = "#5C5C55"

# Je Farbe eine Flaeche, ihr Rand und die Farbe des Schildchens.
# schild ist bewusst dunkler als der Rand: Ein Schildchen ist
# Schrift und muss sich lesen lassen, WCAG 4.5 zu 1 gegen die
# Flaeche darunter.
FLAECHEN = {
    "gruen":   {"grund": "#CFE8D6", "rand": "#8FC69E", "schild": "#2A6B3D"},
    "blau":    {"grund": "#CFE0F5", "rand": "#93BCE6", "schild": "#1B5691"},
    "violett": {"grund": "#E0D2EE", "rand": "#BFA3D8", "schild": "#63398C"},
    "orange":  {"grund": "#F7DCC4", "rand": "#E3B183", "schild": "#8F480F"},
    "rosa":    {"grund": "#F6D5DF", "rand": "#E5A2B7", "schild": "#9C264C"},
    "gelb":    {"grund": "#F3E7B8", "rand": "#DCC876", "schild": "#6E5A10"},
    "grau":    {"grund": "#EAEAE5", "rand": "#C7C7C0", "schild": "#54544E"},
}


def _zahlen(wert):
    wert = (wert or "#808080").lstrip("#")
    try:
        return (int(wert[0:2], 16), int(wert[2:4], 16),
                int(wert[4:6], 16))
    except Exception:
        return (0x80, 0x80, 0x80)


def _mischen(farbe_a, farbe_b, anteil):
    """anteil 0 gibt farbe_a, anteil 1 gibt farbe_b."""
    ra, ga, ba = _zahlen(farbe_a)
    rb, gb, bb = _zahlen(farbe_b)
    anteil = max(0.0, min(float(anteil), 1.0))

    def eins(a, b):
        return int(round(a * (1 - anteil) + b * anteil))

    return "#%02X%02X%02X" % (eins(ra, rb), eins(ga, gb), eins(ba, bb))


def dunkler(wert, anteil=0.14):
    """Dieselbe Farbe, nur tiefer. Fuer Verlaeufe und Raender."""
    return _mischen(wert, "#000000", anteil)


def heller(wert, anteil=0.14):
    return _mischen(wert, "#FFFFFF", anteil)


def flaeche(name):
    """Die blasse Flaeche zu einem Farbnamen."""
    return FLAECHEN.get((name or "grau").lower(), FLAECHEN["grau"])


def flaeche_fuer_rolle(rolle):
    """Die blasse Flaeche zu einer Handlung."""
    return flaeche(ROLLEN.get((rolle or "").lower(), "grau"))


def stil_hell(rolle, faktor=1.0):
    """Ein Knopf fuer die helle Ebene.

    Gegenueber der alten Ebene drei Unterschiede: ein leichter
    Verlauf von oben nach unten, ein Rand, der aus derselben
    Farbe abgeleitet ist statt frei gewaehlt, und ein Druck, der
    den Knopf sichtbar eindrueckt. Das ist die Tiefe, die einem
    flachen Farbfeld fehlt.

    Gesperrt wird hier nach Weiss verblasst, nicht nach dem
    dunklen Grund - sonst saehe ein gesperrter Knopf auf hellem
    Grund aus wie ein Loch."""
    f = farbe(rolle)
    faktor = max(0.5, min(float(faktor or 1.0), 2.5))

    schrift = max(9, int(round(16 * faktor)))
    hoch = max(6, int(round(13 * faktor)))
    quer = max(8, int(round(20 * faktor)))
    rand = max(1, int(round(2 * faktor)))
    ecke = max(6, int(round(12 * faktor)))

    oben = heller(f["grund"], 0.10)
    unten = dunkler(f["grund"], 0.10)
    kante = dunkler(f["rand"], 0.10)

    return (
        "QPushButton {"
        " background: qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 %(oben)s, stop:1 %(unten)s);"
        " color: %(schrift)s;"
        " border: %(rand)dpx solid %(kante)s;"
        " border-radius: %(ecke)dpx;"
        " padding: %(hoch)dpx %(quer)dpx;"
        " font-size: %(groesse)dpt;"
        " font-weight: 600;"
        " }"
        "QPushButton:hover {"
        " background: qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 %(grund)s, stop:1 %(tiefer)s);"
        " }"
        "QPushButton:pressed {"
        " background: %(tiefer)s;"
        " padding-top: %(druck)dpx;"
        " }"
        "QPushButton:focus {"
        " border: %(fokus)dpx solid %(schrift)s;"
        " }"
        "QPushButton:disabled {"
        " background: %(blass)s;"
        " color: #8C8C86;"
        " border: %(rand)dpx solid %(blassrand)s;"
        " }"
        % {"oben": oben, "unten": unten, "grund": f["grund"],
           "tiefer": dunkler(f["grund"], 0.20),
           "kante": kante, "rand": rand, "ecke": ecke,
           "schrift": f["schrift"], "groesse": schrift,
           "hoch": hoch, "quer": quer,
           "druck": hoch + max(1, int(round(2 * faktor))),
           "fokus": rand + 2,
           "blass": _mischen(f["grund"], "#FFFFFF", 0.62),
           "blassrand": _mischen(f["rand"], "#FFFFFF", 0.55)})


def faerben_hell(knopf, rolle, faktor=1.0):
    """Wie faerben, nur mit der hellen Ebene."""
    name = ROLLEN.get((rolle or "").lower(), "grau")
    knopf.setProperty("farbrolle", rolle)
    knopf.setProperty("farbstil", "hell")
    knopf.setStyleSheet(stil_hell(rolle, faktor))

    vorhanden = knopf.accessibleDescription() or ""
    zusatz = "Farbe %s" % name
    if zusatz not in vorhanden:
        knopf.setAccessibleDescription(
            (vorhanden + " " + zusatz).strip())
    return knopf


def karte_stil(name="grau", faktor=1.0, kennung="karte"):
    """Eine getoente Karte als Gruppe.

    kennung ist der objectName des Rahmens. Ohne ihn wuerde der
    Stil auf alle Kindelemente durchschlagen und jeden Knopf
    darin mit einfaerben."""
    f = flaeche(name)
    faktor = max(0.5, min(float(faktor or 1.0), 2.5))
    ecke = max(8, int(round(16 * faktor)))
    polster = max(8, int(round(14 * faktor)))
    return (
        "#%(kennung)s {"
        " background-color: %(grund)s;"
        " border: 1px solid %(rand)s;"
        " border-radius: %(ecke)dpx;"
        " padding: %(polster)dpx;"
        " }"
        % {"kennung": kennung, "grund": f["grund"], "rand": f["rand"],
           "ecke": ecke, "polster": polster})


def schild_stil(name="grau", faktor=1.0):
    """Das kleine Schildchen ueber einer Karte.

    Grossbuchstaben, weit gesperrt, klein. Es benennt die
    Gruppe, ohne wie eine Ueberschrift zu droehnen. Fuer den
    Screenreader zaehlt ohnehin der accessibleName - das
    Schildchen ist fuer die Augen."""
    f = flaeche(name)
    faktor = max(0.5, min(float(faktor or 1.0), 2.5))
    schrift = max(7, int(round(9 * faktor)))
    hoch = max(2, int(round(4 * faktor)))
    quer = max(4, int(round(9 * faktor)))
    return (
        "QLabel {"
        " background-color: %(hell)s;"
        " color: %(schild)s;"
        " border: 1px solid %(rand)s;"
        " border-radius: %(ecke)dpx;"
        " padding: %(hoch)dpx %(quer)dpx;"
        " font-size: %(groesse)dpt;"
        " font-weight: bold;"
        " letter-spacing: %(sperr)dpx;"
        " }"
        % {"hell": heller(f["grund"], 0.55), "schild": f["schild"],
           "rand": f["rand"], "ecke": max(4, int(round(6 * faktor))),
           "hoch": hoch, "quer": quer, "groesse": schrift,
           "sperr": max(1, int(round(1 * faktor)))})


def feld_stil(faktor=1.0):
    """Eingabefelder, Listen und Textkaesten auf hellem Grund."""
    faktor = max(0.5, min(float(faktor or 1.0), 2.5))
    schrift = max(9, int(round(13 * faktor)))
    ecke = max(5, int(round(9 * faktor)))
    polster = max(4, int(round(8 * faktor)))
    return (
        "QLineEdit, QPlainTextEdit, QTextEdit, QListWidget,"
        " QSpinBox, QComboBox {"
        " background-color: %(weiss)s;"
        " color: %(schrift)s;"
        " border: 1px solid %(rand)s;"
        " border-radius: %(ecke)dpx;"
        " padding: %(polster)dpx;"
        " font-size: %(groesse)dpt;"
        " selection-background-color: %(wahl)s;"
        " selection-color: %(schrift)s;"
        " }"
        "QLineEdit:focus, QPlainTextEdit:focus, QListWidget:focus {"
        " border: 2px solid %(fokus)s;"
        " }"
        "QListWidget::item { padding: %(polster)dpx; }"
        "QListWidget::item:selected {"
        " background-color: %(wahl)s; color: %(schrift)s; }"
        % {"weiss": GRUND_KARTE, "schrift": SCHRIFT_DUNKEL,
           "rand": FLAECHEN["grau"]["rand"], "ecke": ecke,
           "polster": polster, "groesse": schrift,
           "wahl": FLAECHEN["blau"]["grund"],
           "fokus": FARBEN["blau"]["rand"]})


def reiter_stil(faktor=1.0):
    """Reiterleiste auf hellem Grund."""
    faktor = max(0.5, min(float(faktor or 1.0), 2.5))
    schrift = max(9, int(round(13 * faktor)))
    hoch = max(6, int(round(10 * faktor)))
    quer = max(10, int(round(18 * faktor)))
    return (
        "QTabWidget::pane {"
        " background-color: %(karte)s;"
        " border: 1px solid %(rand)s;"
        " border-radius: %(ecke)dpx;"
        " top: -1px;"
        " }"
        "QTabBar::tab {"
        " background: %(still)s;"
        " color: %(leise)s;"
        " border: 1px solid %(rand)s;"
        " border-bottom: none;"
        " border-top-left-radius: %(ecke)dpx;"
        " border-top-right-radius: %(ecke)dpx;"
        " padding: %(hoch)dpx %(quer)dpx;"
        " margin-right: 3px;"
        " font-size: %(groesse)dpt;"
        " }"
        "QTabBar::tab:selected {"
        " background: %(karte)s;"
        " color: %(dunkel)s;"
        " font-weight: bold;"
        " border-bottom: 3px solid %(strich)s;"
        " }"
        "QTabBar::tab:hover { color: %(dunkel)s; }"
        % {"karte": GRUND_KARTE, "still": FLAECHEN["grau"]["grund"],
           "rand": FLAECHEN["grau"]["rand"], "leise": SCHRIFT_LEISE,
           "dunkel": SCHRIFT_DUNKEL, "strich": FARBEN["blau"]["rand"],
           "ecke": max(6, int(round(10 * faktor))),
           "hoch": hoch, "quer": quer, "groesse": schrift})


# ------------------------------------------------ Ausgabe

# ======================================================================
# Darstellung der Einstellungen: Hell, Dunkel, Hoher Kontrast
# ======================================================================
#
# PATCH-MARKE: darstellung-17-oktober
# der Benutzer konnte auf der dunklen Startseite die Eintraege nicht
# voneinander abgrenzen (dunkel auf dunkel). Vorbild sind die GNOME-
# Systemeinstellungen: hell, links die Kategorien als eigene Flaechen,
# rechts der Inhalt. Hell ist die Vorgabe; Dunkel und Hoher Kontrast
# sind waehlbar ("Darstellung" in der Kategorie Name und Anzeige).
#
# Das Schema liegt hier zentral, damit auch das Hauptfenster es spaeter
# uebernehmen kann. Jede Darstellung ist ein Woerterbuch mit denselben
# Schluesseln (SCHEMA_SCHLUESSEL); wer Farben braucht, fragt schema()
# und schreibt nie eine Farbe selbst.
#
# KONTRAST (geprueft in test_layout.KontrastTest):
#   Text zu Grund      mindestens 4,5:1 (Hoher Kontrast 7:1)
#   Balken, Rahmen,
#   Schalter, Fokus    mindestens 3:1 zum Grund
# Die Kategoriefarben sind je Darstellung eigens gewaehlt: kraeftig und
# dunkel auf Hell (weisser Text auf der Flaeche des gewaehlten Eintrags
# hat mehr als 4,5:1), blass auf Dunkel, noch dunkler auf Hoher Kontrast.

DARSTELLUNGEN = [
    ("hell", "Hell"),
    ("dunkel", "Dunkel"),
    ("kontrast", "Hoher Kontrast"),
]
STANDARD_DARSTELLUNG = "hell"

_KATEGORIEN_HELL = {
    "e_name": "#1a7a38", "e_stimmeton": "#6a3fb5",
    "e_anbieter": "#1c5fb4", "e_telefon": "#8a5a00",
    "e_telefonbuch": "#b24a0a", "e_nachrichten": "#4d6485",
    "e_gedaechtnis": "#b02a6e", "e_musik": "#5a7510",
    "e_kalender": "#b8302c", "e_freigaben": "#5b6470",
}
_KATEGORIEN_DUNKEL = {
    "e_name": "#8fd9a8", "e_stimmeton": "#b39ddb",
    "e_anbieter": "#90c8f0", "e_telefon": "#f0d98c",
    "e_telefonbuch": "#f5b98a", "e_nachrichten": "#a8b8d0",
    "e_gedaechtnis": "#e6a3c8", "e_musik": "#c9e08a",
    "e_kalender": "#f0b0b0", "e_freigaben": "#c4ccd6",
}
_KATEGORIEN_KONTRAST = {
    "e_name": "#0f5a26", "e_stimmeton": "#4a2590",
    "e_anbieter": "#0d428a", "e_telefon": "#5a4c00",
    "e_telefonbuch": "#a03200", "e_nachrichten": "#34475f",
    "e_gedaechtnis": "#8a1650", "e_musik": "#405a08",
    "e_kalender": "#8f1d1a", "e_freigaben": "#3d444d",
}

SCHEMA_SCHLUESSEL = (
    "fenster", "flaeche", "eintrag", "rand", "text", "text_leise",
    "fokus", "feld", "feld_rand", "trenner", "knopf_flaeche",
    "schalter_flaeche",
    "schalter_ring", "schalter_punkt", "scroll_grund", "scroll_griff",
    "gewaehlt_text", "warn", "aus", "pegel_grund", "pegel_rand",
    "pegel", "kategorien", "hover", "gedrueckt", "linie", "fokus_dicke",
    "rollen_ziel")

SCHEMEN = {
    "hell": {
        "name": "hell", "wort": "Hell",
        "fenster": "#eceff3", "flaeche": "#ffffff", "eintrag": "#ffffff",
        "rand": "#5f6b78", "text": "#13202e", "text_leise": "#3a4755",
        "fokus": "#0a2a6b", "feld": "#ffffff", "feld_rand": "#5f6b78",
        "trenner": "#c4ccd5", "knopf_flaeche": "#ffffff",
        "schalter_flaeche": "#ffffff", "schalter_ring": "#2a3644",
        "schalter_punkt": "#13202e",
        "scroll_grund": "#e3e7ec", "scroll_griff": "#5f6b78",
        "gewaehlt_text": "#ffffff", "warn": "#7a4a00", "aus": "#6b7683",
        "pegel_grund": "#e6eaef", "pegel_rand": "#5f6b78",
        "pegel": {"grau": "#5f6b78", "gruen": "#1c7c43",
                  "orange": "#b85400"},
        "kategorien": _KATEGORIEN_HELL,
        "hover": "rgba(0,0,0,24)", "gedrueckt": "rgba(0,0,0,48)",
        "linie": 1.5, "fokus_dicke": 3.0, "rollen_ziel": 4.5,
    },
    "dunkel": {
        "name": "dunkel", "wort": "Dunkel",
        "fenster": "#070e17", "flaeche": "#0f1c2b", "eintrag": "#16283a",
        "rand": "#7f93a8", "text": "#e8eef4", "text_leise": "#c4d0dc",
        "fokus": "#7fd4ff", "feld": "#12202f", "feld_rand": "#7f93a8",
        "trenner": "#2a3d52", "knopf_flaeche": "#16283a",
        "schalter_flaeche": "#ffffff", "schalter_ring": "#33475c",
        "schalter_punkt": "#12202f",
        "scroll_grund": "#0b1826", "scroll_griff": "#5b7791",
        "gewaehlt_text": "#0b1826", "warn": "#f0d98c", "aus": "#8d9aa8",
        "pegel_grund": "#12202f", "pegel_rand": "#9fb0c0",
        "pegel": {"grau": "#9fb0c0", "gruen": "#7fd99a",
                  "orange": "#ffb066"},
        "kategorien": _KATEGORIEN_DUNKEL,
        "hover": "rgba(255,255,255,26)", "gedrueckt": "rgba(255,255,255,46)",
        "linie": 1.5, "fokus_dicke": 3.0, "rollen_ziel": 0.0,
    },
    "kontrast": {
        "name": "kontrast", "wort": "Hoher Kontrast",
        "fenster": "#ffffff", "flaeche": "#ffffff", "eintrag": "#ffffff",
        "rand": "#000000", "text": "#000000", "text_leise": "#1a1a1a",
        "fokus": "#0000cc", "feld": "#ffffff", "feld_rand": "#000000",
        "trenner": "#000000", "knopf_flaeche": "#ffffff",
        "schalter_flaeche": "#ffffff", "schalter_ring": "#000000",
        "schalter_punkt": "#000000",
        "scroll_grund": "#ffffff", "scroll_griff": "#000000",
        "gewaehlt_text": "#ffffff", "warn": "#5c3a00", "aus": "#4d4d4d",
        "pegel_grund": "#ffffff", "pegel_rand": "#000000",
        "pegel": {"grau": "#404040", "gruen": "#0b5a26",
                  "orange": "#8f3300"},
        "kategorien": _KATEGORIEN_KONTRAST,
        "hover": "rgba(0,0,0,30)", "gedrueckt": "rgba(0,0,0,60)",
        "linie": 3.0, "fokus_dicke": 4.5, "rollen_ziel": 7.0,
    },
}

_AKTUELL = {"name": None}


def waehle_darstellung(name):
    """Setzt die Darstellung fuer diesen Prozess (ohne zu speichern).
    Unbekannte Namen gelten als Hell."""
    _AKTUELL["name"] = name if name in SCHEMEN else STANDARD_DARSTELLUNG
    return _AKTUELL["name"]


def aktuelle_darstellung():
    """Name der gewaehlten Darstellung. Beim ersten Mal aus
    einstellungen.json gelesen, danach gemerkt (das Schema wird bei
    jedem Zeichnen gefragt - nicht jedes Mal die Datei lesen)."""
    if _AKTUELL["name"] is None:
        name = STANDARD_DARSTELLUNG
        try:
            import assi_einstellungen as E
            name = str((E.lade_einstellungen() or {})
                       .get("darstellung") or STANDARD_DARSTELLUNG)
        except Exception:
            pass
        waehle_darstellung(name)
    return _AKTUELL["name"]


def setze_darstellung(name):
    """Waehlt und speichert die Darstellung in einstellungen.json."""
    gewaehlt = waehle_darstellung(name)
    import assi_einstellungen as E
    daten = E.lade_einstellungen()
    daten["darstellung"] = gewaehlt
    E.speichere_einstellungen(daten)
    return gewaehlt


def schema(name=None):
    """Das Farbschema (Woerterbuch) einer Darstellung; ohne Name die
    gerade gewaehlte."""
    return SCHEMEN[name if name in SCHEMEN else aktuelle_darstellung()]


def kategoriefarbe(schluessel, name=None):
    s = schema(name)
    return s["kategorien"].get(schluessel, s["rand"])


def _rgb(wert):
    h = wert.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def _leucht(wert):
    kanaele = []
    for c in _rgb(wert):
        c = c / 255.0
        kanaele.append(c / 12.92 if c <= 0.03928
                       else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * kanaele[0] + 0.7152 * kanaele[1] + 0.0722 * kanaele[2]


def kontrast(farbe_a, farbe_b):
    """Kontrastverhaeltnis nach WCAG, ab 1 aufwaerts."""
    a, b = _leucht(farbe_a), _leucht(farbe_b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def abdunkeln_bis(farbe_hex, grund_hex, ziel):
    """Dunkelt eine Farbe in kleinen Schritten ab, bis sie zum Grund
    mindestens das Kontrastziel hat (Farbton bleibt). Gibt sie
    unveraendert zurueck, wenn sie schon reicht."""
    import colorsys
    r, g, b = [c / 255.0 for c in _rgb(farbe_hex)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    aktuell = farbe_hex
    schritt = 0
    while kontrast(aktuell, grund_hex) < ziel and l > 0.02 and schritt < 80:
        l = max(0.0, l - 0.015)
        r2, g2, b2 = colorsys.hls_to_rgb(h, l, min(1.0, s * 1.02))
        aktuell = "#%02x%02x%02x" % (int(r2 * 255), int(g2 * 255),
                                     int(b2 * 255))
        schritt += 1
    return aktuell


def rollenfarbe(rolle, name=None):
    """Die Farbe einer Handlung in der gewaehlten Darstellung. Auf Hell
    und Hoher Kontrast wird die blasse Handlungsfarbe soweit abgedunkelt,
    dass sie als Text und Rahmen auf der weissen Flaeche lesbar ist."""
    s = schema(name)
    basis = farbe(rolle)["grund"]
    ziel = s["rollen_ziel"]
    if not ziel:
        return basis
    return abdunkeln_bis(basis, s["flaeche"], ziel)


# Wie stark Hover und Druck die Knopffläche zur Textfarbe tönen.
KNOPF_HOVER = 0.06
KNOPF_GEDRUECKT = 0.12


def loeschfarbe(rolle, name=None):
    """Dunkles Rot fuer Loeschaktionen: etwas dunkler als die anderen
    Handlungsfarben, damit der Text auch auf der getoenten Flaeche
    beim Ueberfahren und Druecken noch den Kontrast haelt."""
    s = schema(name)
    ziel = s["rollen_ziel"]
    basis = farbe(rolle)["grund"]
    if not ziel:
        return basis
    return abdunkeln_bis(basis, s["flaeche"], ziel + 2.5)


def knopf_farben(rolle, kategorie_farbe=None, name=None):
    """Die Farben eines Knopfes in der gewaehlten Darstellung.

    Flaeche: knopf_flaeche (Hell weiss, Dunkel dunkelblau, Hoher
    Kontrast weiss). Rand: die Kategoriefarbe (kraeftig auf Hell, blass
    auf Dunkel). Text: die Textfarbe des Schemas. Loeschaktionen
    (Rolle rosa: Entfernen, Loeschen, Abweisen ...) tragen Text und
    Rand in dunklem Rot (Hell, Hoher Kontrast) bzw. blassem Rosa
    (Dunkel). Hover und gedrueckt sind leichte Toenungen der Flaeche."""
    s = schema(name)
    loeschen = ROLLEN.get((rolle or "").lower()) == "rosa"
    flaeche = s["knopf_flaeche"]
    if loeschen:
        rot = loeschfarbe(rolle, name)
        text, rand = rot, rot
    else:
        text = s["text"]
        rand = kategorie_farbe or s["rand"]
    return {"flaeche": flaeche, "text": text, "rand": rand,
            "hover": _mischen(flaeche, s["text"], KNOPF_HOVER),
            "gedrueckt": _mischen(flaeche, s["text"], KNOPF_GEDRUECKT),
            "loeschen": loeschen}


def kontrast_paare(name):
    """Alle Farbpaare einer Darstellung, die geprueft werden: Liste von
    (Beschreibung, Vordergrund, Grund, Mindestkontrast). Textpaare 4,5
    (Hoher Kontrast 7), Nicht-Text 3."""
    s = SCHEMEN[name]
    text_min = 7.0 if name == "kontrast" else 4.5
    paare = [
        ("Text auf Flaeche", s["text"], s["flaeche"], text_min),
        ("Leiser Text auf Flaeche", s["text_leise"], s["flaeche"],
         text_min),
        ("Text auf Eintrag", s["text"], s["eintrag"], text_min),
        ("Leiser Text auf Eintrag", s["text_leise"], s["eintrag"],
         text_min),
        ("Text auf Fenster", s["text"], s["fenster"], text_min),
        ("Text im Feld", s["text"], s["feld"], text_min),
        ("Text auf Knopf", s["text"], s["knopf_flaeche"], text_min),
        ("Text auf gedruecktem Knopf",
         s["text"], _mischen(s["knopf_flaeche"], s["text"],
                             KNOPF_GEDRUECKT), text_min),
        ("Loeschen auf Knopf",
         loeschfarbe("loeschen", name), s["knopf_flaeche"], text_min),
        ("Loeschen auf gedruecktem Knopf",
         loeschfarbe("loeschen", name),
         _mischen(s["knopf_flaeche"], s["text"], KNOPF_GEDRUECKT),
         text_min),
        ("Warnung auf Flaeche", s["warn"], s["flaeche"], text_min),
        ("Rand der Eintraege zum Fenster", s["rand"], s["fenster"], 3.0),
        ("Rand der Felder zur Flaeche", s["feld_rand"], s["flaeche"], 3.0),
        ("Fokus zum Fenster", s["fokus"], s["fenster"], 3.0),
        ("Fokus zur Flaeche", s["fokus"], s["flaeche"], 3.0),
        ("Schalterring auf Flaeche", s["schalter_ring"],
         s["schalter_flaeche"], 3.0),
        ("Schalterpunkt auf Schalter", s["schalter_punkt"],
         s["schalter_flaeche"], 3.0),
        ("Rollgriff zum Rollgrund", s["scroll_griff"], s["scroll_grund"],
         3.0),
        ("Pegelrand zum Pegelgrund", s["pegel_rand"], s["pegel_grund"],
         3.0),
    ]
    for wort, f in s["pegel"].items():
        paare.append(("Pegel %s zum Pegelgrund" % wort, f,
                      s["pegel_grund"], 3.0))
    for key, f in s["kategorien"].items():
        # Knopfrand in der Kategoriefarbe zur Knopffl\u00e4che.
        paare.append(("Knopfrand %s" % key, f, s["knopf_flaeche"], 3.0))
        # Balken am Eintrag zum Eintragsgrund, Text auf der Flaeche des
        # gewaehlten Eintrags, und diese Flaeche zum Fenster.
        paare.append(("Balken %s" % key, f, s["eintrag"], 3.0))
        paare.append(("Text auf gewaehltem %s" % key, s["gewaehlt_text"],
                      f, text_min))
        paare.append(("Gewaehlter %s zum Fenster" % key, f, s["fenster"],
                      3.0))
    return paare


def als_css():
    """Das Schema als CSS, fuer die Web-Projekte.

    Damit gilt in HAUSGEMACHT dasselbe Gruen wie hier. Eine
    zweite, von Hand gepflegte Farbliste waere binnen eines
    Monats auseinandergelaufen."""
    zeilen = [":root {"]
    for name, f in FARBEN.items():
        zeilen.append("  --farbe-%s: %s;" % (name, f["grund"]))
        zeilen.append("  --farbe-%s-rand: %s;" % (name, f["rand"]))
    for name, f in FLAECHEN.items():
        zeilen.append("  --flaeche-%s: %s;" % (name, f["grund"]))
        zeilen.append("  --flaeche-%s-rand: %s;" % (name, f["rand"]))
        zeilen.append("  --flaeche-%s-schild: %s;" % (name, f["schild"]))
    zeilen.append("  --farbe-schrift: %s;" % SCHRIFT)
    zeilen.append("  --grund-seite: %s;" % GRUND_SEITE)
    zeilen.append("  --grund-karte: %s;" % GRUND_KARTE)
    zeilen.append("  --schrift-leise: %s;" % SCHRIFT_LEISE)
    zeilen.append("}")
    zeilen.append("")

    for rolle, name in sorted(ROLLEN.items()):
        zeilen.append(".knopf-%s {" % rolle)
        zeilen.append("  background: var(--farbe-%s);" % name)
        zeilen.append("  border: 3px solid var(--farbe-%s-rand);"
                      % name)
        zeilen.append("  color: var(--farbe-schrift);")
        zeilen.append("  border-radius: 10px;")
        zeilen.append("  padding: 14px 22px;")
        zeilen.append("  font-size: 18px;")
        zeilen.append("  font-weight: bold;")
        zeilen.append("}")

    for name in FLAECHEN:
        zeilen.append(".karte-%s {" % name)
        zeilen.append("  background: var(--flaeche-%s);" % name)
        zeilen.append("  border: 1px solid var(--flaeche-%s-rand);" % name)
        zeilen.append("  border-radius: 16px;")
        zeilen.append("  padding: 16px;")
        zeilen.append("}")
    return "\n".join(zeilen)


def css_schreiben(pfad):
    """Schreibt die CSS-Datei an einen beliebigen Ort."""
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(als_css())
    return pfad


def als_json():
    """Das Schema als JSON, fuer alles Weitere."""
    return json.dumps({"farben": FARBEN, "flaechen": FLAECHEN,
                       "rollen": ROLLEN, "schrift": SCHRIFT,
                       "grund_seite": GRUND_SEITE,
                       "grund_karte": GRUND_KARTE},
                      ensure_ascii=False, indent=2)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "css":
        ziel = (sys.argv[2] if len(sys.argv) > 2
                else os.path.join(os.path.dirname(
                    os.path.abspath(__file__)), "farben.css"))
        print("geschrieben:", css_schreiben(ziel))
    else:
        print("das Farbschema")
        print()
        print("Kraeftig - Handlungen:")
        for name, f in FARBEN.items():
            print("  %-9s %-8s %s" % (name, f["grund"],
                                      f["bedeutung"]))
        print()
        print("Blass - Flaechen:")
        for name, f in FLAECHEN.items():
            print("  %-9s %-8s Rand %-8s Schild %s"
                  % (name, f["grund"], f["rand"], f["schild"]))
        print()
        print("Rollen:")
        for name in FARBEN:
            passend = [r for r, n in sorted(ROLLEN.items())
                       if n == name]
            print("  %-9s %s" % (name, ", ".join(passend)))
        print()
        print("CSS schreiben:  assi_farben.py css [pfad]")
