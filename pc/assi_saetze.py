"""Assistenz - feste Saetze.

Alles hier wird beim Start einmal erzeugt und liegt danach im
Zwischenspeicher. Diese Saetze kommen deshalb ohne Wartezeit.

VIER REGELN

Erstens Ich-Form. Frueher stand hier Assistent ist bereit - das
Programm sprach von sich in der dritten Person, wie ein Schaffner
ueber den Zug. Wer mit jemandem redet, sagt ich.

Zweitens keine Bedienungsanleitung. Der Satz Sage meinen Namen war
ueberfluessig: Wer das Programm benutzt, weiss wie er es ruft.

Drittens - und das ist der Grund fuer diesen Umbau - eine Quittung
ist kein Gespraech. Auf die Frage wer das Staatsoberhaupt von
Bolivien ist mit Gut zu antworten und dann zu suchen, ist die
Sprechweise eines Automaten. So redet kein Mensch.

Ein Mensch fuellt die Wartezeit, statt den Auftrag abzuhaken:
Moment, ich schau nach. Dafuer sind die Wartesaetze da. Die kurzen
Quittungen bleiben, aber nur wo wirklich nichts folgt ausser der Tat
- beim Fenster zumachen etwa.

Viertens nicht zu viele Woerter. Was die Wartezeit fuellt, darf
laenger sein; was nur quittiert, bleibt kurz. Eine Ansage, die
laenger dauert als die Sache selbst, aergert beim zweiten Mal.

WAS DIESE SAETZE NICHT LEISTEN KOENNEN

edge-tts spricht jeden Satz mit demselben Tempo und derselben
Betonung. Kein Zoegern, keine Denkpause, kein Atemholen. Mehr
Auswahl und bessere Formulierungen bringen das Gespraech ein Stueck
naeher an einen Menschen heran, aber die Grenze liegt in der Stimme,
nicht in den Woertern. Wer es wirklich lebendig will, braucht eine
andere Sprachausgabe.
"""

import random


def _bereit():
    """Die Begruessung beim Start, mit Anrede wenn eine hinterlegt ist.

    Frueher stand hier fest Hallo der Benutzer. Das passte fuer ein
    persoenliches Programm und fuer sonst niemanden."""
    try:
        import assi_einstellungen as EINST
        return "Hallo%s." % EINST.anrede(" ")
    except Exception:
        return "Hallo."


BEREIT = _bereit()

# Kurze Quittung. NUR wo nichts weiter folgt ausser der Tat selbst -
# ein Programm oeffnen, ein Fenster schliessen. Auf eine Frage ist
# eine Quittung falsch: Dort gehoert ein Wartesatz hin.
VERSTANDEN = [
    "Alles klar.",
    "Mach ich.",
    "Geht klar.",
    "Erledige ich.",
]

# Fuellt die Wartezeit bei einer Frage, die nachgeschlagen werden
# muss. Der Satz soll klingen wie jemand, der schon losgeht - nicht
# wie jemand, der den Auftrag abhakt.
WARTEN = [
    "Moment, ich schau nach.",
    "Warte kurz, ich such das raus.",
    "Sekunde, ich hab es gleich.",
    "Moment, das schau ich eben nach.",
    "Warte, ich seh mal nach.",
    "Einen Moment, ich hol das raus.",
]

# Zweiter Zwischenruf, wenn es laenger dauert als erwartet. Stille
# ist die schlechteste Rueckmeldung: Wer den Bildschirm nicht sieht,
# kann nicht unterscheiden, ob das Programm arbeitet oder haengt.
NOCH_DRAN = [
    "Bin gleich soweit.",
    "Dauert noch einen Moment.",
    "Gleich hab ich es.",
    "Noch kurz, ich bin dran.",
]

# Fuer Auftraege, die im Hintergrund weiterlaufen und deren Ergebnis
# spaeter kommt.
ANGEFANGEN = [
    "Ich fang an.",
    "Bin dran, ich sag Bescheid.",
    "Mach ich, ich melde mich.",
]

NICHT_VERSTANDEN = [
    "Das hab ich nicht verstanden.",
    "Das hab ich nicht mitbekommen.",
    "Noch mal bitte.",
    "Sag das noch mal.",
]

FERTIG = [
    "Fertig.",
    "Das w\u00e4re erledigt.",
    "Bin durch.",
]

STOERUNG = [
    "Da ist etwas schiefgegangen.",
]

# Beim Wetter weiss der Nutzer, worauf er wartet - der Satz darf
# sagen, woran gearbeitet wird.
#
# Ich sehe nach draussen war frueher falsch: Das Programm hat kein
# Fenster, es fragt einen Wetterdienst. Wer so tut, als schaue er
# hinaus, wird beim ersten Nachdenken unglaubwuerdig.
WETTER_KOMMT = [
    "Moment, ich hol die Wetterdaten.",
    "Warte kurz, ich schau nach dem Wetter.",
    "Sekunde, ich frag mal nach.",
]

# Wissensfragen und Recherche. Dasselbe wie WARTEN, als eigener Name
# behalten, weil assi.py an dieser Stelle darauf zugreift.
SUCHE_LAEUFT = WARTEN

# Fuer laengere Auftraege am Rechner.
AUFTRAG_LAEUFT = [
    "Ich k\u00fcmmer mich drum und melde mich.",
    "Alles klar, das dauert kurz. Ich sag Bescheid.",
    "Bin dran, ich geb Bescheid wenn es steht.",
]


def zufall(liste):
    """Ein Satz aus der Liste, zufaellig gewaehlt.

    Der Zufall ist der Grund, warum ueberhaupt mehrere Fassungen
    dastehen: Ein Programm, das immer denselben Satz sagt, klingt
    beim dritten Mal wie ein Automat."""
    return random.choice(liste)


_zuletzt = {}


def zufall_ohne_wiederholung(liste, schluessel=None):
    """Wie zufall, vermeidet aber den zuletzt gewaehlten Satz.

    Reiner Zufall wiederholt sich gern: Bei vier Saetzen kommt
    statistisch jedes vierte Mal derselbe zweimal hintereinander.
    Genau das faellt beim Zuhoeren als Automat auf."""
    if len(liste) < 2:
        return liste[0] if liste else ""
    kennung = schluessel or id(liste)
    vorher = _zuletzt.get(kennung)
    moeglich = [s for s in liste if s != vorher] or list(liste)
    gewaehlt = random.choice(moeglich)
    _zuletzt[kennung] = gewaehlt
    return gewaehlt


def alle():
    """Saetze, die beim Start vorbereitet werden.

    Sie liegen danach als fertige Sprachdateien im Zwischenspeicher
    und kommen ohne jede Wartezeit."""
    saetze = [BEREIT]
    for liste in (VERSTANDEN, WARTEN, NOCH_DRAN, ANGEFANGEN,
                  NICHT_VERSTANDEN, FERTIG, STOERUNG, AUFTRAG_LAEUFT,
                  WETTER_KOMMT):
        saetze.extend(liste)
    # Doppelte raus: SUCHE_LAEUFT ist dieselbe Liste wie WARTEN.
    return list(dict.fromkeys(saetze))
