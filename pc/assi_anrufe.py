"""Assistenz - eingegangene Anrufe merken, anzeigen, zurueckrufen.

WARUM

Der Anrufmonitor erkennt jeden eingehenden Anruf zuverlaessig. Er
sagt ihn aber nur an, wenn der Assistent gerade wach ist - und das
ist er die wenigste Zeit. Im Log standen zwei erkannte Anrufe, von
denen der Benutzer keinen gehoert hat.

Was gesprochen verlorengeht, bleibt auf einer Kachel stehen. Sie
erscheint, sobald ein Anruf eingegangen ist, und zeigt die Anzahl
und den letzten Anrufer.

Am naechsten Tag ist sie zunaechst wieder weg: Wer morgens vor den
Rechner kommt, will nicht die Anrufe von gestern sehen. Kommt ein
neuer Anruf, ist sie sofort wieder da.

RUECKRUF

Beim Wecken wird nur gemeldet, nicht gefragt. Eine Rueckfrage
kostet eine Runde, bevor der Benutzer zu seinem eigenen Anliegen kommt.

Zurueckgerufen wird ueber die Kachel - anklicken zeigt die offenen
Anrufe, ein Klick waehlt - oder gesprochen mit ruf den ersten
zurueck. Der erste ist der neueste, wie bei den Timern: Wer hoert,
dass jemand angerufen hat, meint den, der gerade angerufen hat.

Erledigt ist ein Rueckruf erst, wenn wirklich verbunden wurde. Wer
im Freizeichen auflegt, hat noch nicht zurueckgerufen - der Anruf
bleibt offen.

DIE DREI MERKER AN EINEM EINTRAG

    angenommen   Der eingehende Anruf wurde entgegengenommen.
    gemeldet     Die Meldung beim Wecken ist erfolgt.
    erledigt     Es wurde zurueckgerufen und verbunden.

Alte Eintraege ohne diese Felder gelten als verpasst, ungemeldet
und offen - lieber einmal zu viel melden als einen Rueckruf
verschlucken.
"""

import datetime
import json
import os

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

from assi_ohr import basis, log

DATEI = os.path.join(basis(), "anrufe.json")

# So viele Anrufe werden aufgehoben. Mehr braucht niemand, und die
# Datei bleibt klein genug, um sie ganz zu lesen.
HOECHSTZAHL = 50

# Innerhalb dieser Zeitspanne gilt dieselbe Nummer als derselbe
# Anruf. Ein Telefon klingelt laenger als eine Minute nur selten,
# und wer sofort noch einmal anruft, meint dasselbe Anliegen.
SPERRE_SEKUNDEN = 90

ROT = "#ff9d5c"
HELL = "#e8eef4"
GRAU = "#9fb0c0"
FOKUS = "#7fd4ff"


def laden():
    try:
        with open(DATEI, "r", encoding="utf-8") as f:
            werte = json.load(f)
        return werte if isinstance(werte, list) else []
    except Exception:
        return []


def speichern(liste):
    try:
        with open(DATEI, "w", encoding="utf-8") as f:
            json.dump(liste[-HOECHSTZAHL:], f, indent=2,
                      ensure_ascii=False)
    except Exception as e:
        log("Anrufe speichern: %s" % e, "error")


def merken(nummer, name=None, angenommen=False):
    """Legt einen eingegangenen Anruf ab.

    PATCH-MARKE: anrufer-name-12-august
    Melden mehrere Wege denselben Anruf - der Anrufmonitor und der
    SIP-Dienst -, wird er nur einmal gemerkt. Sonst zeigt die
    Kachel zwei Anrufe, wo einer war."""
    liste = laden()
    nummer = nummer or ""
    if nummer and liste:
        letzter = liste[-1]
        if (letzter.get("nummer") or "") == nummer:
            try:
                vorhin = datetime.datetime.fromisoformat(
                    letzter["wann"])
                abstand = (datetime.datetime.now()
                           - vorhin).total_seconds()
            except Exception:
                abstand = 999
            if abstand < SPERRE_SEKUNDEN:
                # Derselbe Anrufer, gerade eben. Der Name kann
                # beim zweiten Mal besser sein - er wird
                # nachgetragen, aber kein neuer Eintrag angelegt.
                if name and not letzter.get("name"):
                    letzter["name"] = name
                    speichern(liste)
                return liste
    liste.append({
        "wann": datetime.datetime.now().isoformat(timespec="seconds"),
        "nummer": nummer or "",
        "name": name or "",
        "angenommen": bool(angenommen),
        "gemeldet": False,
        "erledigt": False,
    })
    speichern(liste)
    return liste


def _heute(eintrag):
    try:
        wann = datetime.datetime.fromisoformat(eintrag["wann"])
    except Exception:
        return False
    return wann.date() == datetime.date.today()


def heutige():
    """Nur die Anrufe von heute. Die Kachel zeigt nichts Aelteres."""
    return [e for e in laden() if _heute(e)]


def _uhrzeit(eintrag):
    try:
        return datetime.datetime.fromisoformat(
            eintrag["wann"]).strftime("%H:%M")
    except Exception:
        return ""


def _wer(eintrag):
    """Name, wenn bekannt - sonst die Nummer in Ziffern.

    Eine Nummer am Stueck vorgelesen ist nicht zu merken. Einzeln
    gesprochene Ziffern schon."""
    if eintrag.get("name"):
        return eintrag["name"]
    nummer = eintrag.get("nummer") or ""
    return " ".join(nummer) if nummer else "unbekannt"


def bericht():
    """Wer heute angerufen hat, als ganzer Satz."""
    liste = heutige()
    if not liste:
        return "Heute hat niemand angerufen."
    if len(liste) == 1:
        e = liste[0]
        return "Ein Anruf heute: %s um %s Uhr." % (_wer(e), _uhrzeit(e))
    teile = ["%s um %s Uhr" % (_wer(e), _uhrzeit(e)) for e in liste[-5:]]
    return "%d Anrufe heute. %s." % (len(liste), ". ".join(teile))


# ------------------------------------------------------ Rueckruf

def _offen(eintrag):
    """Offen ist, was weder angenommen noch zurueckgerufen wurde."""
    return not eintrag.get("angenommen", False) \
        and not eintrag.get("erledigt", False)


def offene():
    """Offene Anrufe von heute, der neueste zuerst.

    Jede Nummer nur einmal: Wer dreimal hintereinander anruft, ist
    trotzdem eine Person. Es gilt der spaeteste Eintrag, weil dessen
    Uhrzeit stimmt.

    Die Reihenfolge ist der Grund fuer ruf den ersten zurueck - der
    erste ist der neueste, wie Timer eins der naechste ist."""
    gesehen = {}
    for eintrag in heutige():
        if not _offen(eintrag):
            continue
        schluessel = (eintrag.get("nummer") or "").strip() or "_ohne"
        gesehen[schluessel] = eintrag
    return list(reversed(list(gesehen.values())))


def nach_nummer(platz):
    """Der Anruf an dieser Stelle, gezaehlt ab eins.

    Zurueck kommt None, wenn es die Stelle nicht gibt. Nicht raten -
    wer den zweiten meint und den ersten bekommt, ruft einen
    Fremden an."""
    liste = offene()
    if not isinstance(platz, int) or platz < 1 or platz > len(liste):
        return None
    return liste[platz - 1]


def erledigt_merken(nummer):
    """Vermerkt einen gelungenen Rueckruf.

    Gerufen wird das erst, wenn der Dienst verbunden meldet. Beim
    Waehlen waere es zu frueh: Wer im Freizeichen auflegt, hat
    niemanden erreicht."""
    nummer = (nummer or "").strip()
    if not nummer:
        return False
    liste = laden()
    geaendert = False
    for eintrag in liste:
        if _heute(eintrag) \
                and (eintrag.get("nummer") or "").strip() == nummer:
            eintrag["erledigt"] = True
            geaendert = True
    if geaendert:
        speichern(liste)
    return geaendert


def angenommen_merken(nummer=None):
    """Vermerkt, dass ein eingehender Anruf angenommen wurde.

    Ohne Nummer gilt der zuletzt abgelegte Anruf. Damit muss der
    Aufrufer nichts mitfuehren - er meldet nur, dass abgenommen
    wurde."""
    liste = laden()
    nummer = (nummer or "").strip()
    for eintrag in reversed(liste):
        if nummer and (eintrag.get("nummer") or "").strip() != nummer:
            continue
        eintrag["angenommen"] = True
        speichern(liste)
        return True
    return False


def gemeldet_merken():
    """Setzt den Merker fuer alle heute gemeldeten Anrufe.

    Gemeldet wird einmal. Wer bei jedem Wecken dieselbe Meldung
    hoert, schaltet das Programm ab."""
    liste = laden()
    geaendert = False
    for eintrag in liste:
        if _heute(eintrag) and _offen(eintrag) \
                and not eintrag.get("gemeldet", False):
            eintrag["gemeldet"] = True
            geaendert = True
    if geaendert:
        speichern(liste)
    return geaendert


def meldung():
    """Der Satz beim Wecken - oder None, wenn nichts anliegt.

    Eine Meldung, keine Frage. Der Benutzer kommt danach sofort zu seinem
    eigenen Anliegen; zurueckgerufen wird, wenn er es sagt."""
    neu = [e for e in offene() if not e.get("gemeldet", False)]
    if not neu:
        return None

    mit_nummer = [e for e in neu if (e.get("nummer") or "").strip()]
    ohne = len(neu) - len(mit_nummer)

    if not mit_nummer:
        if ohne == 1:
            return ("Es hat jemand angerufen, ohne seine Nummer zu "
                    "zeigen.")
        return ("Es haben %d Leute angerufen, ohne ihre Nummer zu "
                "zeigen." % ohne)

    juengster = mit_nummer[0]
    wer = _wer(juengster)
    zeit = _uhrzeit(juengster)

    if len(mit_nummer) == 1:
        satz = "%s hat um %s Uhr angerufen." % (wer, zeit)
    else:
        satz = ("Es haben %d Leute angerufen, zuletzt %s um %s Uhr."
                % (len(mit_nummer), wer, zeit))

    if ohne:
        satz += (" Dazu %s ohne gezeigte Nummer."
                 % ("noch einer" if ohne == 1 else "noch %d" % ohne))

    return satz


class AnrufKachel(QAbstractButton):
    """Zeigt die Anrufe des heutigen Tages.

    Steht nur da, wenn heute wirklich jemand angerufen hat. Eine
    Kachel, die dauernd kein Anruf meldet, waere nur Platzverbrauch.

    Ein Klick oeffnet die Liste der offenen Anrufe zum Zurueckrufen.
    Liegt nichts Offenes an, wird nur vorgelesen, wer angerufen hat.
    """

    vorlesen = Signal(str)
    sichtbarkeit = Signal(bool)
    rueckruf_liste = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        # PATCH-MARKE: mitwachsen-zwei-12-august
        self.faktor = 1.0
        self.setFixedSize(260, 110)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAccessibleName("Anrufe")
        self.setAccessibleDescription(
            "Eingabetaste zeigt die Anrufe zum Zurückrufen.")
        self.clicked.connect(self._ausloesen)

        self._anzahl = 0
        self._letzter = ""
        self._zeit = ""

        # Jede Minute nachsehen. Der Tageswechsel um Mitternacht soll
        # die Kachel verschwinden lassen, ohne dass jemand das
        # Programm neu startet.
        self._takt = QTimer(self)
        self._takt.timeout.connect(self.auffrischen)
        self._takt.start(60000)
        self.auffrischen()

    def skalieren(self, faktor):
        """Groesse und Schrift im selben Verhaeltnis."""
        self.faktor = max(0.45, float(faktor))
        self.setFixedSize(int(260 * self.faktor),
                          int(110 * self.faktor))
        self.update()

    def _schrift(self, punkte, fett=False):
        groesse = max(7, int(punkte * max(self.height(), 1) / 110.0))
        return QFont("Segoe UI", groesse,
                     QFont.Bold if fett else QFont.Normal)

    def auffrischen(self):
        liste = heutige()
        vorher = self._anzahl
        self._anzahl = len(liste)
        if liste:
            self._letzter = _wer(liste[-1])
            self._zeit = _uhrzeit(liste[-1])
            wieviel_offen = len(offene())
            zusatz = (", %d zum Zurückrufen" % wieviel_offen
                      if wieviel_offen else "")
            self.setAccessibleName(
                "%d Anrufe heute, zuletzt %s um %s Uhr%s"
                % (self._anzahl, self._letzter, self._zeit, zusatz))
        if (vorher > 0) != (self._anzahl > 0):
            self.sichtbarkeit.emit(self._anzahl > 0)
        self.update()

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(4)
            m.setPen(stift)
            m.setBrush(Qt.NoBrush)
            m.drawRoundedRect(
                QRectF(2, 2, self.width() - 4, self.height() - 4), 10, 10)

        if not self._anzahl:
            return

        # Hoerersymbol links. Es steht nie allein - die Zahl daneben
        # sagt dasselbe noch einmal in anderer Form.
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(ROT))
        m.drawEllipse(QRectF(self.width() * 0.05,
                             self.height() * 0.27,
                             self.height() * 0.40,
                             self.height() * 0.40))
        m.setPen(QColor("#101820"))
        m.setFont(self._schrift(22, True))
        m.drawText(QRectF(self.width() * 0.05,
                          self.height() * 0.27,
                          self.height() * 0.40,
                          self.height() * 0.40), Qt.AlignCenter,
                   str(min(self._anzahl, 99)))

        m.setPen(QColor(ROT))
        m.setFont(self._schrift(19, True))
        wort = "Anruf" if self._anzahl == 1 else "Anrufe"
        _x = self.height() * 0.65
        m.drawText(QRectF(_x, self.height() * 0.20,
                          self.width() - _x,
                          self.height() * 0.27),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   "%d %s" % (self._anzahl, wort))

        m.setPen(QColor(HELL))
        m.setFont(self._schrift(14))
        m.drawText(QRectF(_x, self.height() * 0.45,
                          self.width() - _x,
                          self.height() * 0.24),
                   Qt.AlignLeft | Qt.AlignVCenter, self._letzter[:22])

        m.setPen(QColor(GRAU))
        m.setFont(self._schrift(12))
        m.drawText(QRectF(_x, self.height() * 0.67,
                          self.width() - _x,
                          self.height() * 0.22),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   "zuletzt %s Uhr" % self._zeit)

    def _ausloesen(self):
        # PATCH-MARKE: anrufe-alle-13-august
        # Alle Anrufe von heute, nicht nur die offenen. Wer eine
        # Werbenummer nie zurueckruft, kaeme sonst nie an den
        # Knopf zum Sperren.
        if heutige():
            self.rueckruf_liste.emit()
        else:
            self.vorlesen.emit(bericht())
