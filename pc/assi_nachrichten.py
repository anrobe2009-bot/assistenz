"""Lisa - Nachrichten.

Kein Vorlesen am Stueck, sondern ein Durchblaettern.

Der Ablauf:

1. Der Benutzer fragt nach Nachrichten, zu einem Land, einem Gebiet oder
   allgemein.
2. Lisa holt einmal eine ganze Ladung Meldungen und sortiert sie nach
   Gebieten.
3. Sie sagt, was da ist: Politik acht, Technik fuenf, Wissenschaft
   drei. Der Benutzer waehlt.
4. Danach liest sie Meldung fuer Meldung, jede in zwei Saetzen. Nach
   jeder haelt sie kurz an und hoert zu.

Waehrend des Vorlesens bleibt das Mikrofon offen. Der Benutzer kann
jederzeit weiter, mehr dazu oder Schluss sagen. Ohne diese Steuerung
waere ein Nachrichtenblock eine Wand aus fuenf Minuten Text, in die
man nicht hineinkommt.

Eine Einschraenkung, die sich nicht wegbauen laesst: Die
Spracherkennung arbeitet in Haeppchen, nicht fortlaufend. Zwischen
des Benutzers Zuruf und Lisas Reaktion liegen zwei bis drei Sekunden. Sie
faellt sich also nicht mitten im Wort selbst ins Wort, aber er muss
auch nicht bis zum Ende der Meldung warten.

Das Mikrofon hoert dabei vor allem Lisa selbst aus dem Lautsprecher.
Deshalb prueft ist_echo, ob das Gehoerte mit dem uebereinstimmt, was
sie gerade sagt, und wirft es dann weg.
"""

import re
import json
import urllib.request

from PySide6.QtCore import QThread, Signal

from assi_ohr import log
import assi_kopf as KOPF
import assi_gehoert as GEHOERT

GEBIETE = ["Politik", "Wirtschaft", "Technik", "Wissenschaft",
           "Gesundheit", "Kultur", "Sport", "Vermischtes"]

ZAHLWORT = {1: "eine", 2: "zwei", 3: "drei", 4: "vier", 5: "fuenf",
            6: "sechs", 7: "sieben", 8: "acht", 9: "neun", 10: "zehn",
            11: "elf", 12: "zwoelf"}

AUSLOESER = [
    "nachrichten", "schlagzeilen", "news", "meldungen",
    "was gibt es neues", "was ist passiert", "was gibt's neues",
    "aktuelle lage", "was tut sich",
]

# Steuerworte waehrend des Vorlesens. Kurz gehalten: Wer eine Meldung
# ueberspringen will, sagt weiter, nicht bitte gehe zur naechsten
# Meldung ueber.
WEITER = ["weiter", "naechste", "nächste", "naechster", "nächster",
          "ueberspring", "überspring", "skip", "uninteressant",
          "interessiert mich nicht", "nein"]

MEHR = ["mehr", "details", "genauer", "ausfuehrlich", "ausführlich",
        "erzaehl mir mehr", "erzähl mir mehr", "vertief", "dazu mehr",
        "mehr dazu", "das interessiert mich", "wie meinst du das"]

STOPP = ["stopp", "stop", "halt", "schluss", "ende", "aufhoeren",
         "aufhören", "das reicht", "reicht", "genug", "danke das reicht"]

NOCHMAL = ["nochmal", "noch mal", "wiederhol", "noch einmal"]

# Woerter, die in einem Zuruf stehen, aber nichts ueber das Thema
# sagen. Ohne diese Sperre gewinnt jede Meldung, in der zufaellig auch
# das Wort Meldung vorkommt.
STEUERWORTE = {
    "mehr", "ueber", "über", "erzaehl", "erzähl", "erzaehle", "erzähle",
    "sage", "sagen", "bitte", "nochmal", "meldung", "meldungen",
    "nachricht", "nachrichten", "artikel", "beitrag", "davon", "dazu",
    "welche", "welcher", "welches", "diese", "dieser", "dieses", "lisa",
    "hoeren", "hören", "wissen", "genauer", "details", "ausfuehrlich",
    "ausführlich", "interessiert", "mich", "will", "moechte", "möchte",
}

# Gesprochene Zahlen. Google liefert mal Ziffern, mal Worte - beides
# muss ankommen, wenn der Benutzer Nummer sieben sagt.
ZAHLEN = {
    "eins": 1, "ein": 1, "erste": 1, "zwei": 2, "zweite": 2,
    "drei": 3, "dritte": 3, "vier": 4, "vierte": 4, "fuenf": 5,
    "fünf": 5, "fuenfte": 5, "fünfte": 5, "sechs": 6, "sechste": 6,
    "sieben": 7, "siebte": 7, "siebente": 7, "acht": 8, "achte": 8,
    "neun": 9, "neunte": 9, "zehn": 10, "zehnte": 10, "elf": 11,
    "elfte": 11, "zwoelf": 12, "zwölf": 12, "zwoelfte": 12,
    "dreizehn": 13, "vierzehn": 14, "fuenfzehn": 15, "fünfzehn": 15,
    "sechzehn": 16, "siebzehn": 17, "achtzehn": 18, "neunzehn": 19,
    "zwanzig": 20, "einundzwanzig": 21, "zweiundzwanzig": 22,
    "dreiundzwanzig": 23, "vierundzwanzig": 24, "fuenfundzwanzig": 25,
    "fünfundzwanzig": 25, "sechsundzwanzig": 26, "siebenundzwanzig": 27,
    "achtundzwanzig": 28, "neunundzwanzig": 29, "dreissig": 30,
    "dreißig": 30,
}


def nummer_aus(text):
    """Findet die genannte Meldungsnummer.

    Verlangt wird ein Hinweiswort davor - Nummer, Meldung, Artikel
    oder die. Sonst wuerde jede Jahreszahl und jede Menge in einem
    Zuruf als Sprungbefehl gelten."""
    klein = re.sub(r"\s+", " ", (text or "").lower()).strip()
    treffer = re.search(
        r"(?:nummer|meldung|artikel|beitrag|die|der|das)\s+(\d{1,2})\b",
        klein)
    if treffer:
        return int(treffer.group(1))
    treffer = re.search(
        r"(?:nummer|meldung|artikel|beitrag|die|der|das)\s+([a-zäöüß]+)",
        klein)
    if treffer and treffer.group(1) in ZAHLEN:
        return ZAHLEN[treffer.group(1)]
    return None


# Uebergaenge zwischen zwei Meldungen. Ohne sie klingt eine
# Nachrichtenlage wie eine abgelesene Liste: erstens, zweitens,
# drittens. Mit ihnen wie jemand, der erzaehlt, was er gehoert hat.
UEBERGAENGE = [
    "Dann", "Ausserdem", "Weiter", "Dann habe ich noch das",
    "Und dann noch", "Und ausserdem", "Weiter geht es mit",
    "Dann waere da noch", "Und noch etwas",
]

EINLEITUNG = {
    "Welt": "Jetzt aus der Welt.",
    "KI": "Und zum Schluss zur kuenstlichen Intelligenz.",
}


# PATCH-MARKE vorrat-immer-frisch
# Die Kurzfassung im Tagesschau-Stil: nur Schlagzeilen mit je einem
# knappen Satz, kein Ausschmuecken, kein Sprachmodell - die
# Meldungen liegen im Vorrat schon fertig da, hier wird nur
# aufgesagt. Ersetzt fuer die allgemeine Frage ("was gibt es
# Neues") den alten Umweg ueber Suche und Zusammenfassung durch das
# Sprachmodell; eine themenbezogene Nachfrage ("was ist mit
# Koeln", "mehr dazu") bleibt unveraendert auf dem alten Weg.
KURZFASSUNG_REIHENFOLGE = ["Welt", "Künstliche Intelligenz",
                          "Wissenschaft"]
KURZFASSUNG_HOECHSTENS = 5


def kurzfassung(nach_thema, uhrzeit):
    """Baut die Kurzfassung aus schon vorliegenden Meldungen.

    nach_thema: {Thema -> Liste von Artikeln (titel, abriss, ...)}.
    Eine Schlagzeile je Thema, in fester Reihenfolge, hoechstens
    KURZFASSUNG_HOECHSTENS insgesamt. uhrzeit ist der Zeitpunkt der
    Aktualisierung als Wort, zum Beispiel 9 Uhr."""
    saetze = ["Das sind die Nachrichten von %s." % uhrzeit]
    gezaehlt = 0
    for thema in KURZFASSUNG_REIHENFOLGE:
        if gezaehlt >= KURZFASSUNG_HOECHSTENS:
            break
        artikel = (nach_thema or {}).get(thema) or []
        if not artikel:
            continue
        erster = artikel[0]
        titel = (erster.get("titel") or "").rstrip(". ")
        if not titel:
            continue
        satz = titel + "."
        abriss = (erster.get("abriss") or "").strip()
        if abriss:
            satz += " " + (abriss if abriss.endswith((".", "!", "?"))
                           else abriss + ".")
        saetze.append(satz)
        gezaehlt += 1
    if gezaehlt == 0:
        return "Ich habe gerade keine Nachrichten vorliegen."
    return " ".join(saetze)


def kurzfassung_aus_vorrat():
    """Die Kurzfassung direkt aus dem Vorrat, ohne Suche und ohne
    Sprachmodell - deshalb sofort da.

    None, wenn noch zu keinem der vier Themen je etwas im Vorrat
    lag (ganz am Anfang, bevor der erste Durchgang fertig ist) -
    dann bleibt es beim alten Weg mit Suche und Wartesatz."""
    try:
        from assi_vorrat import VORRAT
    except Exception as e:
        log("Kurzfassung, Vorrat: %s" % e, "error")
        return None

    nach_thema = {}
    aeltester = None
    for thema in KURZFASSUNG_REIHENFOLGE:
        eintrag = VORRAT.nachrichten_bereit(thema)
        if not eintrag:
            continue
        zeitpunkt, meldungen = eintrag
        if not meldungen:
            continue
        nach_thema[thema] = meldungen
        if aeltester is None or zeitpunkt < aeltester:
            aeltester = zeitpunkt

    if not nach_thema:
        return None

    # PATCH-MARKE vorrat-immer-frisch
    # Die Einleitung nennt die Uhrzeit der Aktualisierung ohnehin
    # schon - das ist die Ehrlichkeit, die bei altem Wetter einen
    # eigenen Zusatzsatz braucht. Hier waere er nur dieselbe
    # Uhrzeit ein zweites Mal.
    import datetime
    uhrzeit = ("%d Uhr" % datetime.datetime.fromtimestamp(aeltester).hour
              if aeltester else "unbekannter Zeit")
    return kurzfassung(nach_thema, uhrzeit)


def schlagzeilen(artikel):
    """Alle Schlagzeilen am Stueck, im Plauderton.

    Bewusst ohne Nummern. Erste Meldung, zweite Meldung, dritte
    Meldung klingt vorgelesen wie ein Inhaltsverzeichnis und man hoert
    nach der vierten weg. Stattdessen sagt Lisa, aus welcher Ecke die
    naechsten Meldungen kommen, und haengt sie mit wechselnden
    Uebergaengen aneinander.

    Ausgewaehlt wird danach ueber das Thema statt ueber die Nummer -
    mehr ueber die Rolltreppen statt Nummer sieben. Die Nummern stehen
    weiter in der Liste im Fenster, fuer wen sie dort nuetzen."""
    teile = []
    letztes_gebiet = None
    seit_wechsel = 0

    for eintrag in artikel:
        gebiet = eintrag.get("gebiet", "")
        if gebiet != letztes_gebiet:
            teile.append(EINLEITUNG.get(
                gebiet, "Jetzt zum Thema %s." % gebiet))
            letztes_gebiet = gebiet
            seit_wechsel = 0

        titel = eintrag["titel"].rstrip(". ")
        abriss = (eintrag.get("abriss") or "").strip()
        if seit_wechsel == 0:
            satz = titel + "."
        else:
            wort = UEBERGAENGE[(seit_wechsel - 1) % len(UEBERGAENGE)]
            satz = "%s: %s." % (wort, titel)
        # Schlagzeile allein sagt zu wenig. Zwei Saetze dazu reichen,
        # um zu entscheiden, ob einen die Meldung interessiert - und
        # das ist der Zweck des Durchgangs.
        if abriss:
            satz += " " + (abriss if abriss.endswith((".", "!", "?"))
                           else abriss + ".")
        teile.append(satz)
        seit_wechsel += 1

    return " ".join(teile)


def _staemme(text, ausser=frozenset()):
    """Wortstaemme statt ganzer Woerter.

    Verglichen werden die ersten sechs Buchstaben. Sonst findet
    Geldautomaten den Geldautomat nicht, Rolltreppen nicht die
    Rolltreppe und Erdbeben nicht das Erdbebens. Deutsche Endungen
    sind zu beweglich, um auf ganze Woerter zu setzen."""
    fertig = set()
    for wort in re.findall(r"\w{4,}", (text or "").lower()):
        if wort in ausser:
            continue
        fertig.add(wort[:6])
    return fertig


def treffer_aus(text, artikel):
    """Findet die gemeinte Meldung ueber ihr Thema.

    Der Benutzer sagt mehr ueber die Rolltreppen, nicht Nummer sieben.
    Verglichen werden die bedeutungstragenden Woerter; das Wort mit
    der besten Deckung gewinnt. Bleibt die Deckung duenn, wird nichts
    zurueckgegeben - lieber nachfragen als die falsche Meldung
    vorlesen."""
    gesucht = _staemme((text or ""), STEUERWORTE)
    if not gesucht:
        return None
    bester, bestwert = None, 0
    for i, eintrag in enumerate(artikel):
        worte = _staemme(eintrag["titel"] + " " + eintrag.get("abriss", ""))
        if not worte:
            continue
        deckung = len(gesucht & worte)
        if deckung > bestwert:
            bester, bestwert = i, deckung
    return bester if bestwert >= 1 else None


# Das Morgenbriefing. Drei Bloecke nacheinander, jeder mit eigener
# Suche: Koeln, dann die Welt, dann kuenstliche Intelligenz. Auf
# Zuruf, nicht nach der Uhr - wer um acht ungefragt losredet, stoert
# irgendwann.
BRIEFING_AUSLOESER = [
    "briefing", "morgenbriefing", "morgen briefing", "briefings",
    "tagesueberblick", "tagesüberblick", "ueberblick", "überblick",
    "lagebericht", "was ist los in der welt",
]

def _briefing_bloecke():
    """Die Bloecke des Briefings. Steht ein Wohnort in den
    Einstellungen, kommen zuerst die Nachrichten von dort."""
    try:
        from assi_einstellungen import wohnort
        ort = wohnort()
    except Exception:
        ort = ""
    if not ort:
        return list(BRIEFING_BLOECKE)
    return [(ort, "die wichtigsten Nachrichten aus %s und dem Umland"
                  % ort)] + list(BRIEFING_BLOECKE)


# Die Reihenfolge ist des Benutzers Reihenfolge: erst vor der Haustuer,
# dann die beiden Weltgegenden, die ihn wirklich interessieren, und
# zum Schluss die kuenstliche Intelligenz. Wer abbricht, hat das
# Wichtigste bereits gehoert.
BRIEFING_BLOECKE = [
    ("Amerika", "die wichtigsten Nachrichten aus den Vereinigten "
                "Staaten von Amerika"),
    ("Ukraine", "die wichtigsten Nachrichten aus der Ukraine und zum "
                "Krieg dort"),
    ("KI", "Neuigkeiten zu kuenstlicher Intelligenz"),
]


def ist_briefing(text):
    klein = (text or "").lower()
    return any(wort in klein for wort in BRIEFING_AUSLOESER)


def ist_nachrichtenfrage(text):
    klein = (text or "").lower()
    return any(wort in klein for wort in AUSLOESER)


def befehl(text):
    """Erkennt ein Steuerwort. Reihenfolge zaehlt: Schluss schlaegt
    weiter, damit danke das reicht nicht als naechste Meldung gilt."""
    klein = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if not klein:
        return None
    for wort in STOPP:
        if wort in klein:
            return "stopp"
    for wort in MEHR:
        if wort in klein:
            return "mehr"
    for wort in NOCHMAL:
        if wort in klein:
            return "nochmal"
    for wort in WEITER:
        if wort in klein:
            return "weiter"
    return None


def ist_echo(gehoert, gesagt):
    """Wahr, wenn das Mikrofon nur Lisas eigene Stimme aufgefangen hat.

    Verglichen werden die Woerter. Liegt mehr als die Haelfte des
    Gehoerten auch im gerade Gesprochenen, war es der Lautsprecher.
    Ein Zuruf von dem Benutzer besteht aus anderen Woertern - weiter, mehr,
    Schluss - die in einer Nachrichtenmeldung praktisch nie stehen."""
    a = set(re.findall(r"\w+", (gehoert or "").lower()))
    b = set(re.findall(r"\w+", (gesagt or "").lower()))
    if not a or not b:
        return False
    treffer = len(a & b) / float(len(a))
    return treffer > 0.5


def _zahl(n):
    return ZAHLWORT.get(n, str(n))


class Sammeln(QThread):
    """Holt einmal einen ganzen Schwung Meldungen.

    Bewusst in einem Zug und nicht Meldung fuer Meldung: Jede Suche
    kostet zwei bis drei Sekunden, und zwanzig einzelne Suchen waeren
    eine Minute Wartezeit vor dem ersten Wort."""

    fertig = Signal(list)
    stoerung = Signal(str)

    def __init__(self, thema, parent=None):
        super().__init__(parent)
        self.thema = thema
        self._ergebnis = []

    def run(self):
        schluessel = KOPF._wert_aus_env("GEMINI_API_KEY")
        if not schluessel:
            self.stoerung.emit("Mir fehlt der Zugang zum Sprachmodell.")
            return

        auftrag = (
            "Suche echte Nachrichtenmeldungen der letzten zwei Tage zu "
            "diesem Wunsch: %s. Sammle zwanzig bis dreissig einzelne "
            "Meldungen und verteile sie auf die Themengebiete.\n\n"
            "Entscheidend: Jede Meldung ist ein einzelnes, konkretes "
            "Ereignis mit Beteiligten, Ort und Zeitpunkt. Etwas, das "
            "wirklich geschehen ist und worueber berichtet wurde. "
            "Keine allgemeinen Betrachtungen, keine Trendbeschreibungen, "
            "keine Zusammenfassungen mehrerer Ereignisse, keine "
            "Einschaetzungen. Ein Titel wie Kuenstliche Intelligenz "
            "praegt die Politik ist falsch, weil er kein Ereignis "
            "benennt. Richtig waere die Meldung, dass eine bestimmte "
            "Behoerde an einem bestimmten Tag eine bestimmte "
            "Entscheidung getroffen hat. Findest du weniger echte "
            "Meldungen als gefordert, gib nur die echten zurueck.\n\n"
            "Antworte ausschliesslich mit einem JSON-Array, ohne "
            "Einleitung, ohne Codezaun. Jedes Element hat genau drei "
            "Felder: gebiet, titel, abriss. Fuer gebiet waehlst du eines "
            "aus dieser Liste: %s. titel ist die Schlagzeile in einer "
            "Zeile.\n\n"
            "Zum Feld abriss: Ein einziger Satz. Er nennt Ort, "
            "Sache und Stand und sonst nichts. Zwei Saetze nur dann, "
            "wenn ohne den zweiten etwas Wesentliches fehlt.\n\n"
            "ein eigenes Beispiel, an dem du dich ausrichtest: "
            "Niedrigwasser im Rhein, Weltkriegsbombe in einem Vorort "
            "gefunden, wird heute entschaerft. Genau so viel. Welcher "
            "Sender berichtet hat, was Anwohner sagen und wie es dazu "
            "kam, gehoert nicht hinein.\n\n"
            "Zum Ton. Entscheide bei jeder Meldung zuerst, ob sie "
            "den Benutzer vor Ort tatsaechlich betrifft. Nicht die "
            "Entfernung zaehlt, sondern die Folge fuer ihn: Eine "
            "Sperrung im Wohnviertel betrifft ihn. Die Strasse von Hormus "
            "liegt weit weg und betrifft ihn ueber den Spritpreis "
            "sehr wohl. Zwei Verunglueckte in Thailand betreffen ihn "
            "nicht.\n\n"
            "Betrifft es ihn, schreibst du nuechtern und brauchbar: "
            "Was ist wo geschehen, was folgt daraus fuer ihn. Kein "
            "Scherz, keine Bemerkung.\n\n"
            "Betrifft es ihn nicht, darf der Satz trocken ausfallen. "
            "Eine kurze, beilaeufige Wendung, wie man sie unter "
            "Bekannten fallen laesst. Hoechstens eine, nie erklaerend, "
            "nie auf Kosten von Verletzten oder Toten.\n\n"
            "Eine Ausnahme: Bei Politik, Wahlen, Regierungen und "
            "Amtstraegern bleibt der Ton immer sachlich, auch wenn es "
            "der Benutzer nicht betrifft. Eine Bemerkung ueber einen "
            "Politiker waere Meinung, und die soll er sich selbst "
            "bilden.\n\n"
            "Verboten sind: Vorgeschichte, Hintergrund, Einordnung, "
            "Zitate, Reaktionen, Ausblick, Wiederholung der "
            "Schlagzeile. Wer mehr wissen will, fragt nach - dafuer "
            "gibt es einen eigenen Weg. Lieber ein Satz zu wenig als "
            "einer zu viel.\n\n"
            "Schreibe in gesprochenem Deutsch, ohne Quellenangaben, "
            "ohne Zahlen in eckigen Klammern und ohne Sonderzeichen."
            % (self.thema, ", ".join(GEBIETE)))

        daten = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": auftrag}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {
                "maxOutputTokens": 8000,
                "temperature": 0.6,   # Spielraum fuer den trockenen Zusatz
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }).encode("utf-8")

        anfrage = urllib.request.Request(
            KOPF.GEMINI_URL, data=daten,
            headers={"Content-Type": "application/json",
                     "x-goog-api-key": schluessel},
            method="POST")
        try:
            with urllib.request.urlopen(anfrage, timeout=90) as roh:
                ergebnis = json.loads(roh.read().decode("utf-8",
                                                        errors="replace"))
        except Exception as e:
            log("Nachrichten holen: %s" % e, "error")
            self.stoerung.emit("Ich komme gerade nicht an die Nachrichten.")
            return

        text = KOPF.Gespraech._text_aus(ergebnis)
        artikel = _artikel_aus(text)
        if not artikel:
            log("Nachrichten unlesbar: %s" % text[:400], "warning")
            self.stoerung.emit("Ich habe keine Meldungen gefunden.")
            return
        log("Nachrichten: %d Meldungen geholt." % len(artikel))
        # Auch als Feld ablegen: Das Briefing ruft run() direkt auf und
        # kommt dann ohne den Umweg ueber das Signal an die Meldungen.
        self._ergebnis = artikel
        self.fertig.emit(artikel)


class Briefing(QThread):
    """Holt alle drei Bloecke des Morgenbriefings.

    Nacheinander statt in einem Zug: Eine einzige Suche nach Koeln,
    Welt und KI zusammen liefert einen Brei, in dem jedes Gebiet zu
    kurz kommt. Drei getrennte Suchen dauern zusammen etwa zehn
    Sekunden - der Benutzer hoert waehrenddessen schon den ersten Block.

    Jeder Block wird einzeln gemeldet, damit Lisa nicht schweigend
    dasteht, bis alles fertig ist."""

    block = Signal(str, list)
    fertig = Signal()
    stoerung = Signal(str)

    def run(self):
        gefunden = False
        for name, auftrag in _briefing_bloecke():
            sammler = Sammeln(auftrag)
            sammler.run()          # gleicher Faden, kein neuer noetig
            artikel = getattr(sammler, "_ergebnis", None) or []
            # Alles wegwerfen, was der Benutzer schon gehoert hat. Sonst
            # erzaehlt Lisa jeden Morgen dieselbe Meldung noch einmal,
            # und das Briefing wird laenger statt kuerzer.
            artikel = GEHOERT.filtern(artikel)
            if artikel:
                gefunden = True
                self.block.emit(name, artikel)
        if not gefunden:
            self.stoerung.emit("Ich habe keine Meldungen gefunden.")
            return
        self.fertig.emit()


class Volltext(QThread):
    """Holt eine einzelne Meldung ausfuehrlich nach, wenn der Benutzer
    mehr dazu sagt."""

    fertig = Signal(str)
    stoerung = Signal(str)

    def __init__(self, titel, parent=None):
        super().__init__(parent)
        self.titel = titel

    def run(self):
        schluessel = KOPF._wert_aus_env("GEMINI_API_KEY")
        if not schluessel:
            self.stoerung.emit("Mir fehlt der Zugang zum Sprachmodell.")
            return

        auftrag = (
            "Suche nach dieser Meldung und erzaehle sie ausfuehrlich: "
            "%s. Nenne Hintergrund, Beteiligte und was daraus folgt. "
            "Sprich in ganzen Saetzen, gesprochenes Deutsch, keine "
            "Aufzaehlungszeichen, keine Quellenangaben, keine Zahlen in "
            "eckigen Klammern. Kein Nachfragen am Ende." % self.titel)

        daten = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": auftrag}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {
                "maxOutputTokens": 3000,
                "temperature": 0.5,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }).encode("utf-8")

        anfrage = urllib.request.Request(
            KOPF.GEMINI_URL, data=daten,
            headers={"Content-Type": "application/json",
                     "x-goog-api-key": schluessel},
            method="POST")
        try:
            with urllib.request.urlopen(anfrage, timeout=90) as roh:
                ergebnis = json.loads(roh.read().decode("utf-8",
                                                        errors="replace"))
        except Exception as e:
            log("Volltext: %s" % e, "error")
            self.stoerung.emit("Dazu finde ich gerade nichts mehr.")
            return

        text = KOPF.fuer_sprachausgabe(KOPF.Gespraech._text_aus(ergebnis))
        if not text:
            self.stoerung.emit("Dazu finde ich gerade nichts mehr.")
            return
        self.fertig.emit(text)


# PATCH-MARKE: nachrichten-json-reparatur-14-oktober
def _json_reparieren(ausschnitt):
    """Versucht ein abgeschnittenes oder leicht kaputtes JSON-Array
    lesbar zu machen, bevor die ganze Ladung verworfen wird.

    Gemini liefert gelegentlich ein Komma zu wenig zwischen zwei
    Meldungen ("Expecting ',' delimiter", assi_fehler.log vom
    14.10.2026) oder bricht die Antwort mitten in einem Objekt ab.
    Statt alles wegzuwerfen, wird erst das fehlende Komma ergaenzt
    und sonst beim letzten vollstaendigen Objekt gekappt - lieber
    die ersten zehn Meldungen eines Themas als gar keine."""
    geflickt = re.sub(r"\}\s*\{", "}, {", ausschnitt)
    try:
        return json.loads(geflickt)
    except Exception:
        pass
    stelle = geflickt.rfind("}")
    while stelle > 0:
        versuch = geflickt[:stelle + 1].rstrip()
        if not versuch.endswith("]"):
            versuch += "]"
        try:
            return json.loads(versuch)
        except Exception:
            stelle = geflickt.rfind("}", 0, stelle)
    return None


def _artikel_aus(text):
    """Schneidet das JSON aus der Antwort.

    Gemini haelt sich meistens an die Vorgabe, packt aber gelegentlich
    einen Codezaun oder einen Einleitungssatz davor. Deshalb wird von
    der ersten eckigen Klammer bis zur letzten geschnitten, statt auf
    Wohlverhalten zu hoffen. Fehlt die schliessende Klammer oder
    stimmt mittendrin ein Komma nicht, versucht _json_reparieren()
    wenigstens die vollstaendigen Meldungen zu retten, bevor
    aufgegeben wird - reiner Fliesstext ohne jede eckige Klammer
    bleibt weiterhin eine leere Liste."""
    if not text:
        return []
    text = text.replace("```json", " ").replace("```", " ")
    anfang = text.find("[")
    if anfang < 0:
        log("Nachrichten: kein JSON-Array in der Antwort, "
            "Fliesstext uebersprungen.", "warning")
        return []
    ende = text.rfind("]")
    ausschnitt = text[anfang:ende + 1] if ende > anfang else text[anfang:]
    try:
        roh = json.loads(ausschnitt)
    except Exception as e:
        log("JSON der Nachrichten: %s, Reparaturversuch." % e, "warning")
        roh = _json_reparieren(ausschnitt)
        if roh is None:
            log("Nachrichten: auch nach Reparatur unlesbar.", "warning")
            return []
    if not isinstance(roh, list):
        return []

    artikel = []
    for eintrag in roh:
        if not isinstance(eintrag, dict):
            continue
        titel = str(eintrag.get("titel", "")).strip()
        abriss = str(eintrag.get("abriss", "")).strip()
        gebiet = str(eintrag.get("gebiet", "")).strip() or "Vermischtes"
        if not titel:
            continue
        artikel.append({
            "gebiet": gebiet.capitalize(),
            "titel": KOPF.fuer_sprachausgabe(titel),
            "abriss": KOPF.fuer_sprachausgabe(abriss),
        })
    return artikel


class Vorleser:
    """Haelt den Stand des Durchblaetterns.

    Kein Faden, keine Signale - nur Buchhaltung. Wer wo steht, welche
    Gebiete gewaehlt sind, was als naechstes kommt."""

    def __init__(self, artikel):
        self.artikel = artikel
        self.auswahl = []
        self.stelle = -1
        self.modus = "auswahl"

    # ------------------------------------------------------- Auswahl
    def uebersicht(self):
        """Der Satz, mit dem Lisa die Lage meldet."""
        zaehler = {}
        for eintrag in self.artikel:
            zaehler[eintrag["gebiet"]] = zaehler.get(eintrag["gebiet"], 0) + 1
        teile = ["%s %s" % (gebiet, _zahl(anzahl))
                 for gebiet, anzahl in sorted(zaehler.items(),
                                              key=lambda p: -p[1])]
        return ("Ich habe %s Meldungen. %s. Was davon?"
                % (_zahl(len(self.artikel)), ", ".join(teile)))

    def waehlen(self, text):
        """Filtert nach den genannten Gebieten. Gibt zurueck, ob etwas
        uebrig bleibt."""
        klein = (text or "").lower()
        if any(w in klein for w in ("alle", "alles", "komplett",
                                    "rundum", "rund um")):
            self.auswahl = list(self.artikel)
        else:
            gewaehlt = [g for g in GEBIETE if g.lower() in klein]
            if not gewaehlt:
                return False
            self.auswahl = [a for a in self.artikel
                            if a["gebiet"] in gewaehlt]
        self.stelle = -1
        self.modus = "lesen"
        return bool(self.auswahl)

    # -------------------------------------------------------- Lesen
    def naechster(self):
        self.stelle += 1
        if self.stelle >= len(self.auswahl):
            return None
        return self.auswahl[self.stelle]

    def aktueller(self):
        if 0 <= self.stelle < len(self.auswahl):
            return self.auswahl[self.stelle]
        return None

    def uebrig(self):
        return max(0, len(self.auswahl) - self.stelle - 1)

    @staticmethod
    def ansage(eintrag):
        return "%s. %s" % (eintrag["titel"], eintrag["abriss"])


class Zusammenfassung(QThread):
    """Macht aus vielen Einzelmeldungen einen zusammenhaengenden Text.

    Die Meldungen liegen bereits vor - dieser Schritt holt nichts
    Neues, er formuliert nur. Deshalb braucht er keine Suche und ist
    in wenigen Sekunden fertig.

    Der Auftrag ist streng auf des Benutzers Vorgaben zugeschnitten: keine
    Aufzaehlung, keine Nummern, keine Themenansagen. Stattdessen ein
    Text, wie man ihn einem Bekannten erzaehlt. Der Ton richtet sich
    danach, ob eine Meldung ihn vor Ort betrifft."""

    fertig = Signal(str)
    stoerung = Signal(str)

    def __init__(self, artikel, parent=None):
        super().__init__(parent)
        self.artikel = list(artikel or [])

    def run(self):
        if not self.artikel:
            self.stoerung.emit("Ich habe nichts gefunden.")
            return

        schluessel = KOPF._wert_aus_env("GEMINI_API_KEY")
        if not schluessel:
            self.stoerung.emit("Mir fehlt der Zugang zum Sprachmodell.")
            return

        roh = []
        for eintrag in self.artikel:
            roh.append("%s | %s | %s" % (
                eintrag.get("gebiet", ""), eintrag.get("titel", ""),
                eintrag.get("abriss", "")))

        auftrag = (
            "Hier sind Nachrichtenmeldungen von heute, je Zeile eine, "
            "mit Gebiet, Schlagzeile und Kurzfassung:\n\n%s\n\n"
            "Fasse das fuer den Benutzer zusammen. Er ist blind, hoert dir "
            "zu und sieht keinen Bildschirm.\n\n"
            "So soll es klingen: wie wenn ein Bekannter am "
            "Kuechentisch erzaehlt, was heute los war. Zusammenhaengende "
            "Saetze, ein Gedanke geht in den naechsten ueber.\n\n"
            "Streng verboten: Nummern, Aufzaehlungen, Ansagen wie ich "
            "habe zwanzig Meldungen oder jetzt zum Thema Wirtschaft. "
            "Auch keine Zwischenueberschriften. Wer so redet, klingt "
            "wie ein Automat.\n\n"
            "Gliedere nach Gebieten, aber ohne sie anzukuendigen - der "
            "Uebergang ergibt sich aus dem Satz. Je Gebiet zwei bis "
            "vier Saetze. Nimm nur, was wirklich wichtig ist, und lass "
            "den Rest weg. Lieber sechs gute Saetze als zwanzig "
            "belanglose.\n\n"
            "ein eigenes Beispiel fuer die Knappheit: Trump hat "
            "unterschrieben, dass ein Kind, das in Amerika geboren "
            "wird, nicht mehr automatisch Amerikaner ist. Genau so "
            "viel. Welcher Sender berichtet hat und was Anwohner sagen, "
            "gehoert nicht hinein.\n\n"
            "Zum Ton: Entscheide bei jeder Meldung, ob sie den Benutzer vor "
            "Ort tatsaechlich betrifft. Nicht die Entfernung zaehlt, "
            "sondern die Folge fuer ihn. Was ihn betrifft, kommt "
            "nuechtern und brauchbar. Was ihn nicht betrifft, darf "
            "trocken ausfallen - eine kurze beilaeufige Wendung, nie "
            "auf Kosten von Verletzten. Bei Politik und Amtstraegern "
            "bleibt der Ton immer sachlich, das ist des Benutzers eigene "
            "Meinung und nicht deine.\n\n"
            "Faengt einfach an, ohne Begruessung und ohne "
            "Einleitungssatz. Gesprochenes Deutsch, keine Quellen, "
            "keine Klammern, keine Sonderzeichen. Antworte nur mit dem "
            "Text selbst."
            % "\n".join(roh))

        daten = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": auftrag}]}],
            "generationConfig": {
                "maxOutputTokens": 2000,
                "temperature": 0.7,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }).encode("utf-8")

        anfrage = urllib.request.Request(
            KOPF.GEMINI_URL, data=daten,
            headers={"Content-Type": "application/json",
                     "x-goog-api-key": schluessel},
            method="POST")
        try:
            with urllib.request.urlopen(anfrage, timeout=60) as antwort:
                ergebnis = json.loads(
                    antwort.read().decode("utf-8", errors="replace"))
        except Exception as e:
            log("Zusammenfassung: %s" % e, "error")
            self.stoerung.emit("Ich konnte die Meldungen nicht "
                               "zusammenfassen.")
            return

        text = (KOPF.Gespraech._text_aus(ergebnis) or "").strip()
        if not text:
            self.stoerung.emit("Ich konnte die Meldungen nicht "
                               "zusammenfassen.")
            return
        log("Zusammenfassung: %d Zeichen aus %d Meldungen."
            % (len(text), len(self.artikel)))
        self.fertig.emit(text)
