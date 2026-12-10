# PATCH-MARKE: telefonbuch-groesse-11-august
# PATCH-MARKE: telefonbuch-lage-11-august
# PATCH-MARKE: telefonbuch-zoom-11-august
# PATCH-MARKE: telefonbuch-umbruch-11-august
# PATCH-MARKE: telefonbuch-seiten-11-august
# PATCH-MARKE: telefonbuch-anteile-11-august
# PATCH-MARKE: telefonbuch-zoomweite-11-august
"""Telefonbuch als eigenes Fenster, im Kachelstil.

WARUM EIN EIGENES FENSTER

Im Einstellungsfenster war das Telefonbuch ein Reiter unter
sieben. Fuenfundvierzig Kontakte mit teils drei Nummern passen
dort nicht hinein - man sah je Kontakt genau eine Nummer, und
Hinzufuegen gab es gar nicht.

WIEVIEL FARBE

Der erste Entwurf hatte jede Kachel flaechig gefuellt. des Benutzers
Urteil: Kirmes. Er hatte recht, und der Fehler lag im
Uebertreiben einer richtigen Regel.

Farbe traegt die Bedeutung - aber sie muss knapp bleiben, sonst
traegt sie gar nichts mehr. Jetzt gilt: Ein Bereich zeigt seine
Farbe im Rand und im Merkwort, nicht in der Flaeche. Gefuellt
sind nur die Knoepfe, also das, was man anfasst. Fuenf
Farbflaechen statt fuenfzehn.

ZWEI FELDER STATT EINEM

netz  kommt aus der Vorwahl und wird nie von Hand gepflegt.
      015, 016, 017 sind mobil, alles andere festnetz.
art   traegt der Benutzer selbst ein: zuhause oder arbeit.

Der Grund fuer die Trennung: Immer mehr Leute haben nur noch
ein Handy. Bei drei Mobilnummern hilft mobil nicht weiter,
zuhause und arbeit schon.
"""

import json
import os
import sys

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QComboBox, QDialog, QFrame,
    QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QScrollArea, QVBoxLayout, QWidget)

ORDNER = os.path.dirname(os.path.abspath(__file__))
if ORDNER not in sys.path:
    sys.path.insert(0, ORDNER)

# Groesse und Ort der Fenster, damit sie dort wieder
# aufgehen, wo der Benutzer sie verlassen hat.
LAGE_DATEI = os.path.join(ORDNER, "fenster_lage.json")

import assi_farben as FARBE
import assi_telefonbuch as BUCH


# ---------------------------------------------------- Netz

# Werte, die frueher im Feld art standen und dorthin nicht
# gehoeren. Sie werden beim Anzeigen als leer behandelt.
NETZWOERTER = ("mobil", "festnetz", "dienst", "unbekannt",
               "mobile", "home", "work", "main", "privat")

ARTEN = ("", "zuhause", "arbeit")

# Die Breite, bei der alles seine gedachte Groesse hat. Das
# Fenster ist breiter als ein Einstellungsfenster, deshalb eine
# eigene Grundbreite - mit der aus assi_farben kam Faktor 1,5
# heraus und das Fenster passte nicht mehr auf den Bildschirm.
GRUNDBREITE = 1180.0


# Breite geteilt durch Hoehe. Daran haelt sich das Fenster in
# jeder Groesse fest - nur so bleibt die Anordnung erhalten.
SEITENVERHAELTNIS = 1180.0 / 720.0

# Schmaler geht es nicht. Darunter waeren Schrift und Knoepfe
# so klein, dass sie niemand mehr trifft - und der Benutzer braucht
# es nicht: Er stellt mehrere Fenster nebeneinander, statt eines
# auf Briefmarkengroesse zu ziehen.
MINDESTBREITE = 700.0


def faktor_fuer(breite, hoehe=None):
    """Ein einziger Faktor fuer alles.

    Die Hoehe zaehlt nicht mehr mit: Sie folgt der Breite
    ohnehin, und zweimal dieselbe Groesse zu messen brachte nur
    Rundungssprunge."""
    quer = float(breite or GRUNDBREITE) / GRUNDBREITE
    # Die Untergrenze muss zur kleinsten Fensterbreite passen.
    # Vorher war der Faktor bei 0,42 abgeriegelt, das Fenster
    # durfte aber auf 420 Pixel - unterhalb von rund 500 Pixeln
    # schrumpfte dadurch nichts mehr und der Inhalt lief unten
    # heraus. 700 geteilt durch 1180 sind 0,59.
    return max(MINDESTBREITE / GRUNDBREITE, min(quer, 1.60))


def netz_aus_nummer(nummer):
    """Mobil, Festnetz oder Dienst - aus der Vorwahl.

    Die Bezeichnungen aus dem Google-Export waren unbrauchbar:
    Dort stand eine Festnetznummer als Mobile und eine
    Handynummer als Home. Die Vorwahl luegt nicht."""
    ziffern = "".join(z for z in str(nummer or "") if z.isdigit())

    if ziffern.startswith("0049"):
        ziffern = "0" + ziffern[4:]
    elif ziffern.startswith("49") and len(ziffern) > 10:
        ziffern = "0" + ziffern[2:]

    if not ziffern:
        return "unbekannt"
    if not ziffern.startswith("0"):
        return "dienst"
    if len(ziffern) < 7:
        return "dienst"
    if ziffern[:3] in ("015", "016", "017"):
        return "mobil"
    if ziffern[:4] in ("0800", "0900", "0180", "0137"):
        return "dienst"
    return "festnetz"


def art_lesen(nummer):
    """Die gepflegte Art - Netzwoerter zaehlen nicht als Art."""
    wert = (nummer.get("art") or "").strip().lower()
    if wert in NETZWOERTER:
        return ""
    return wert


def nummer_sprechbar(nummer):
    """Ziffern in Gruppen, damit NVDA sie nicht als eine
    riesige Zahl vorliest."""
    ziffern = "".join(z for z in str(nummer or "") if z.isdigit())
    if not ziffern:
        return str(nummer or "")
    gruppen = []
    rest = ziffern
    if rest.startswith("0"):
        schnitt = 5 if rest[:3] in ("015", "016", "017") else 4
        gruppen.append(rest[:schnitt])
        rest = rest[schnitt:]
    while len(rest) > 3:
        gruppen.append(rest[:2])
        rest = rest[2:]
    if rest:
        gruppen.append(rest)
    return " ".join(gruppen)


# ---------------------------------------------------- Farbe

class Schema:
    """Hell und Dunkel an einer Stelle.

    Die Bedeutung der Farben ist in beiden Modi dieselbe -
    sonst muesste der Benutzer zweimal lernen, welche Farbe was
    heisst. Was wechselt, ist nur der Grund dahinter."""

    def __init__(self, dunkel=True):
        self.dunkel = bool(dunkel)

    @property
    def grund(self):
        return "#141A20" if self.dunkel else "#F4F1EA"

    @property
    def kachel(self):
        """Die Flaeche einer Kachel - bewusst fast wie der
        Grund. Die Farbe sitzt im Rand, nicht hier."""
        return "#1A222A" if self.dunkel else "#FFFFFF"

    @property
    def schrift(self):
        return "#ECECEC" if self.dunkel else "#1A1A1A"

    @property
    def schrift_leise(self):
        return "#98A2AC" if self.dunkel else "#5C626B"

    @property
    def feld_grund(self):
        return "#222C36" if self.dunkel else "#FFFFFF"

    @property
    def feld_rand(self):
        return "#3C4854" if self.dunkel else "#CAC4B6"


# ---------------------------------------------------- Kachel

class Kachel(QFrame):
    """Ein Bereich mit farbigem Rand und Merkwort oben links.

    Das Merkwort ist die einzige Farbflaeche der Kachel. Es ist
    kurz und kraeftig, damit der Benutzer am Farbfeld erkennt, wo er
    steht, ohne dass der halbe Bildschirm bunt wird."""

    def __init__(self, merkwort, titel, farbname, schema,
                 eltern=None):
        super().__init__(eltern)
        self.farbname = farbname
        self.schema = schema
        self.setAccessibleName("%s, Bereich, Farbe %s"
                               % (titel, farbname))

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(16, 12, 16, 16)
        aussen.setSpacing(10)

        kopf = QHBoxLayout()
        kopf.setSpacing(10)

        self.marke = QLabel(merkwort.upper())
        self.marke.setAccessibleName("Bereich %s" % titel)
        kopf.addWidget(self.marke)

        self.titel = QLabel(titel)
        self.titel.setAccessibleName(titel)
        kopf.addWidget(self.titel)
        kopf.addStretch(1)
        aussen.addLayout(kopf)

        self.inhalt = QVBoxLayout()
        self.inhalt.setSpacing(10)
        aussen.addLayout(self.inhalt, 1)

        self.faerben()

    def faerben(self, faktor=1.0):
        rand = FARBE.FARBEN[self.farbname]["rand"]
        ecke = max(8, int(round(14 * faktor)))
        breite = max(2, int(round(2 * faktor)))

        self.setStyleSheet(
            "QFrame { background-color: %s;"
            " border: %dpx solid %s;"
            " border-radius: %dpx; }"
            "QLabel { background: transparent; border: none; }"
            % (self.schema.kachel, breite, rand, ecke))

        self.marke.setStyleSheet(
            "QLabel { background-color: %s; color: #1A1A1A;"
            " border: none; border-radius: %dpx;"
            " padding: %dpx %dpx;"
            " font-size: %dpt; font-weight: bold;"
            " letter-spacing: 1px; }"
            % (FARBE.FARBEN[self.farbname]["grund"],
               max(3, int(round(4 * faktor))),
               max(2, int(round(3 * faktor))),
               max(5, int(round(8 * faktor))),
               max(7, int(round(9 * faktor)))))

        self.titel.setStyleSheet(
            "QLabel { background: transparent; border: none;"
            " color: %s; font-size: %dpt;"
            " font-weight: bold; }"
            % (FARBE.FARBEN[self.farbname]["grund"]
               if self.schema.dunkel else rand,
               max(10, int(round(13 * faktor)))))


# ---------------------------------------------------- Zeile

class NummerZeile(QWidget):
    """Eine Rufnummer mit Netz und Art.

    Nummer und Netz stehen als Text da und wandern zugleich in
    die Beschreibung fuer die Sprachausgabe: Beim Durchtabben
    hoert der Benutzer, welche Nummer er gerade hat - nicht nur, dass
    dort eine steht."""

    def __init__(self, kontakt, nummer, schema, fenster,
                 eltern=None):
        super().__init__(eltern)
        self.kontakt = kontakt
        self.nummer = nummer
        self.schema = schema
        self.fenster = fenster

        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.setSpacing(10)

        roh = nummer.get("nummer") or ""
        netz = netz_aus_nummer(roh)

        self.text = QLabel(roh)
        self.text.setAccessibleName(
            "Rufnummer %s, %s" % (nummer_sprechbar(roh), netz))
        self.text.setMinimumWidth(150)
        reihe.addWidget(self.text, 3)

        self.netz = QLabel(netz)
        self.netz.setAccessibleName("Netz %s" % netz)
        self.netz.setMinimumWidth(70)
        reihe.addWidget(self.netz, 1)

        self.art = QComboBox()
        self.art.addItem("ohne Angabe")
        self.art.addItem("zuhause")
        self.art.addItem("arbeit")
        vorhanden = art_lesen(nummer)
        if vorhanden in ARTEN:
            self.art.setCurrentIndex(ARTEN.index(vorhanden))
        self.art.setAccessibleName(
            "Art der Nummer %s" % nummer_sprechbar(roh))
        self.art.setAccessibleDescription(
            "Waehlbar: ohne Angabe, zuhause, arbeit. Damit "
            "laesst sich sagen, ruf zuhause an.")
        self.art.currentIndexChanged.connect(self._art_geaendert)
        reihe.addWidget(self.art, 2)

        self.weg = QPushButton("Löschen")
        self.weg.setAccessibleName(
            "Nummer %s löschen" % nummer_sprechbar(roh))
        self.weg.clicked.connect(self._loeschen)
        reihe.addWidget(self.weg, 1)

        self.faerben()

    def faerben(self, faktor=1.0):
        gross = max(11, int(round(15 * faktor)))
        klein = max(9, int(round(12 * faktor)))

        self.setStyleSheet("QWidget { background: transparent; }")
        self.text.setStyleSheet(
            "QLabel { background: transparent; border: none;"
            " color: %s; font-size: %dpt; font-weight: bold; }"
            % (self.schema.schrift, gross))
        self.netz.setStyleSheet(
            "QLabel { background: transparent; border: none;"
            " color: %s; font-size: %dpt; }"
            % (self.schema.schrift_leise, klein))
        self.art.setStyleSheet(
            "QComboBox { background-color: %s; color: %s;"
            " border: 2px solid %s; border-radius: %dpx;"
            " padding: %dpx %dpx; font-size: %dpt; }"
            "QComboBox:focus { border: 3px solid %s; }"
            "QComboBox QAbstractItemView {"
            " background-color: %s; color: %s;"
            " selection-background-color: %s;"
            " selection-color: #1A1A1A; font-size: %dpt; }"
            % (self.schema.feld_grund, self.schema.schrift,
               self.schema.feld_rand,
               max(4, int(round(6 * faktor))),
               max(3, int(round(5 * faktor))),
               max(5, int(round(8 * faktor))), klein,
               FARBE.FARBEN["blau"]["rand"],
               self.schema.feld_grund, self.schema.schrift,
               FARBE.FARBEN["blau"]["grund"], klein))
        FARBE.faerben(self.weg, "loeschen", faktor * 0.62)

    def _art_geaendert(self, stelle):
        self.nummer["art"] = ARTEN[stelle] if stelle else ""
        self.fenster.merken()

    def _loeschen(self):
        self.fenster.nummer_loeschen(self.kontakt, self.nummer)


# ---------------------------------------------------- Dialog

class EingabeFenster(QDialog):
    """Ein kleines Fenster fuer Name und Nummer.

    Bewusst nur zwei Felder. Wer diktiert, verliert bei fuenf
    Feldern den Faden - die Art laesst sich hinterher in der
    Liste nachtragen."""

    def __init__(self, titel, schema, name="", nur_nummer=False,
                 eltern=None):
        super().__init__(eltern)
        self.schema = schema
        self.setWindowTitle(titel)
        self.setModal(True)

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(22, 22, 22, 22)
        aussen.setSpacing(12)

        self.ueber = QLabel(titel)
        self.ueber.setAccessibleName(titel)
        aussen.addWidget(self.ueber)

        self.name_schild = QLabel("Name")
        aussen.addWidget(self.name_schild)
        self.name = QLineEdit(name)
        self.name.setAccessibleName("Name des Kontakts")
        self.name.setReadOnly(bool(nur_nummer))
        if nur_nummer:
            self.name.setAccessibleDescription(
                "Steht fest, weil eine Nummer zu diesem Kontakt "
                "hinzukommt.")
        aussen.addWidget(self.name)

        self.nummer_schild = QLabel("Rufnummer")
        aussen.addWidget(self.nummer_schild)
        self.nummer = QLineEdit()
        self.nummer.setAccessibleName("Rufnummer")
        self.nummer.setAccessibleDescription(
            "Ziffern ohne Leerzeichen. Mobil oder Festnetz "
            "erkennt das Programm an der Vorwahl selbst.")
        aussen.addWidget(self.nummer)

        self.hinweis = QLabel("")
        self.hinweis.setAccessibleName("Hinweis")
        self.hinweis.setWordWrap(True)
        aussen.addWidget(self.hinweis)

        reihe = QHBoxLayout()
        reihe.setSpacing(12)
        self.ok = QPushButton("Eintragen")
        self.ok.setAccessibleName("Eintragen und schließen")
        self.ok.clicked.connect(self._pruefen)
        reihe.addWidget(self.ok)

        self.weg = QPushButton("Abbrechen")
        self.weg.setAccessibleName("Abbrechen, nichts eintragen")
        self.weg.clicked.connect(self.reject)
        reihe.addWidget(self.weg)
        aussen.addLayout(reihe)

        if nur_nummer:
            self.nummer.setFocus()
        else:
            self.name.setFocus()
        self._faerben()
        self.resize(500, 320)

    def _faerben(self):
        self.setStyleSheet(
            "QDialog { background-color: %s; }" % self.schema.grund)
        for schild in (self.name_schild, self.nummer_schild):
            schild.setStyleSheet(
                "QLabel { color: %s; font-size: 12pt; }"
                % self.schema.schrift_leise)
        self.ueber.setStyleSheet(
            "QLabel { color: %s; font-size: 16pt;"
            " font-weight: bold; }" % self.schema.schrift)
        self.hinweis.setStyleSheet(
            "QLabel { color: %s; font-size: 12pt; }"
            % FARBE.FARBEN["gelb"]["rand"])
        for feld in (self.name, self.nummer):
            feld.setStyleSheet(
                "QLineEdit { background-color: %s; color: %s;"
                " border: 2px solid %s; border-radius: 8px;"
                " padding: 9px; font-size: 14pt; }"
                "QLineEdit:focus { border: 3px solid %s; }"
                % (self.schema.feld_grund, self.schema.schrift,
                   self.schema.feld_rand,
                   FARBE.FARBEN["blau"]["rand"]))
        FARBE.faerben(self.ok, "eintragen", 0.85)
        FARBE.faerben(self.weg, "abbrechen", 0.85)

    def _pruefen(self):
        name = self.name.text().strip()
        nummer = "".join(z for z in self.nummer.text()
                         if z.isdigit() or z in "+*#")
        if not name:
            self.hinweis.setText("Der Name fehlt.")
            self.name.setFocus()
            return
        if len(nummer) < 3:
            self.hinweis.setText("Die Rufnummer fehlt oder ist zu kurz.")
            self.nummer.setFocus()
            return
        self.accept()

    def werte(self):
        return (self.name.text().strip(),
                "".join(z for z in self.nummer.text()
                        if z.isdigit() or z in "+*#"))


# ---------------------------------------------------- Fenster

class TelefonbuchFenster(QWidget):

    def __init__(self):
        super().__init__()
        self.schema = Schema(dunkel=True)
        self._im_anpassen = False
        self.daten = BUCH.laden()
        self.offen = None
        self.sichtbar = []
        self.ungespeichert = False

        self.setWindowTitle("Telefonbuch")
        self.setAccessibleName("Telefonbuch")

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(16, 16, 16, 16)
        aussen.setSpacing(12)

        self._bau_kopf(aussen)

        self.mitte = QBoxLayout(QBoxLayout.LeftToRight)
        self.mitte.setSpacing(12)
        self._bau_liste(self.mitte)
        self._bau_einzel(self.mitte)
        aussen.addLayout(self.mitte, 1)

        self._bau_fuss(aussen)

        QShortcut(QKeySequence("Escape"), self, self._schliessen)
        QShortcut(QKeySequence("Ctrl+S"), self, self._speichern)
        QShortcut(QKeySequence("F5"), self, self._modus_wechseln)

        # Groesse ueber die Tastatur. Verlaesslicher als das Rad,
        # weil dafuer kein Zeiger an eine Stelle muss.
        for taste in ("Ctrl++", "Ctrl+=", "Ctrl+Shift++"):
            QShortcut(QKeySequence(taste), self,
                      lambda: self._zoomen(1))
        for taste in ("Ctrl+-", "Ctrl+_"):
            QShortcut(QKeySequence(taste), self,
                      lambda: self._zoomen(-1))
        QShortcut(QKeySequence("Ctrl+0"), self,
                  self._zoom_zuruecksetzen)

        programm = QApplication.instance()
        if programm is not None:
            programm.installEventFilter(self)

        self._groesse_setzen()
        self._alles_faerben()
        self._liste_fuellen()

    def _groesse_setzen(self):
        """Die Lage von letztem Mal, sonst mittig.

        Der erste Entwurf setzte feste Werte und schrieb den
        Listen Mindesthoehen vor. Qt rechnet die zusammen und
        macht das Fenster notfalls groesser als den Bildschirm -
        eine Angabe per resize wird davon ueberstimmt, und die
        Sichern-Kachel verschwand unten.

        Die Untergrenze von 360 auf 240 bleibt bewusst stehen.
        Bei echter Null laesst sich das Fenster auf nichts
        zusammenziehen und ist danach nur noch ueber die
        Taskleiste zu finden."""
        # Die Hoehe folgt der Breite, deshalb passt die
        # Untergrenze zum Seitenverhaeltnis.
        self.setMinimumSize(
            int(MINDESTBREITE),
            int(round(MINDESTBREITE / SEITENVERHAELTNIS)))

        schirm = QApplication.primaryScreen()
        if schirm is None:
            self.resize(1100, 700)
            return
        frei = schirm.availableGeometry()

        lage = self._lage_laden()
        if lage:
            breite = max(360, int(lage.get("breite") or 0))
            hoehe = max(240, int(lage.get("hoehe") or 0))
            x = int(lage.get("x") or 0)
            y = int(lage.get("y") or 0)
            # Nur uebernehmen, wenn die Stelle heute noch
            # erreichbar ist. Ein zweiter Bildschirm kann
            # abgezogen worden sein, und ein Fenster im Nichts
            # findet der Benutzer nicht wieder.
            if self._lage_erreichbar(x, y, breite, hoehe):
                self.resize(breite, hoehe)
                self.move(x, y)
                return

        breite = min(1180, frei.width() - 60)
        hoehe = int(round(breite / SEITENVERHAELTNIS))
        if hoehe > frei.height() - 90:
            hoehe = frei.height() - 90
            breite = int(round(hoehe * SEITENVERHAELTNIS))
        self.resize(breite, hoehe)
        self.move(frei.x() + (frei.width() - breite) // 2,
                  frei.y() + (frei.height() - hoehe) // 2)

    @staticmethod
    def _lage_erreichbar(x, y, breite, hoehe):
        """Liegt die Titelzeile auf einem vorhandenen Schirm?"""
        for schirm in QApplication.screens():
            flaeche = schirm.availableGeometry()
            if (flaeche.left() <= x + breite // 2 <= flaeche.right()
                    and flaeche.top() <= y + 20 <= flaeche.bottom()):
                return True
        return False

    def _lage_laden(self):
        try:
            with open(LAGE_DATEI, "r", encoding="utf-8") as datei:
                return (json.load(datei) or {}).get("telefonbuch")
        except Exception:
            return None

    def _lage_sichern(self):
        daten = {}
        try:
            with open(LAGE_DATEI, "r", encoding="utf-8") as datei:
                daten = json.load(datei) or {}
        except Exception:
            daten = {}
        daten["telefonbuch"] = {"x": self.x(), "y": self.y(),
                                "breite": self.width(),
                                "hoehe": self.height(),
                                "dunkel": self.schema.dunkel}
        try:
            with open(LAGE_DATEI, "w", encoding="utf-8") as datei:
                json.dump(daten, datei, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def closeEvent(self, ereignis):
        self._lage_sichern()
        programm = QApplication.instance()
        if programm is not None:
            programm.removeEventFilter(self)
        super().closeEvent(ereignis)

    # -------------------------------------------- Groesse

    def eventFilter(self, ziel, ereignis):
        """Faengt Strg und Mausrad ab, bevor die Liste es frisst.

        Ohne diesen Filter bekaeme das Element unter dem Zeiger
        das Ereignis und wuerde blaettern statt zu zoomen."""
        if ereignis.type() == QEvent.Wheel:
            if ereignis.modifiers() & Qt.ControlModifier:
                if self.isAncestorOf(ziel) or ziel is self:
                    hoch = ereignis.angleDelta().y()
                    if hoch:
                        self._zoomen(1 if hoch > 0 else -1)
                    return True
        return super().eventFilter(ziel, ereignis)

    def _zoomen(self, richtung):
        """Ein Schritt sind zehn Prozent.

        Die obere linke Ecke bleibt stehen, damit das Fenster
        nicht unter dem Zeiger wegwandert. Passt es danach nicht
        mehr auf den Schirm, rutscht es so weit zurueck wie
        noetig."""
        anteil = 1.10 if richtung > 0 else 1 / 1.10
        breite = int(round(self.width() * anteil))
        hoehe = int(round(breite / SEITENVERHAELTNIS))

        schirm = self.screen() or QApplication.primaryScreen()
        if schirm is not None:
            frei = schirm.availableGeometry()
            breite = min(breite, frei.width() - 20)
        breite = max(int(MINDESTBREITE), breite)
        hoehe = int(round(breite / SEITENVERHAELTNIS))

        if breite == self.width() and hoehe == self.height():
            return

        self.resize(breite, hoehe)

        if schirm is not None:
            frei = schirm.availableGeometry()
            x = min(self.x(), frei.right() - breite)
            y = min(self.y(), frei.bottom() - hoehe)
            self.move(max(frei.left(), x), max(frei.top(), y))

        self.stand.setText("Fenstergröße %d auf %d."
                           % (self.width(), self.height()))
        self.stand.setAccessibleName(
            "Fenster ist jetzt %d Pixel breit und %d hoch."
            % (self.width(), self.height()))

    def _zoom_zuruecksetzen(self):
        """Zurueck auf die Groesse, mit der das Fenster aufgeht."""
        schirm = self.screen() or QApplication.primaryScreen()
        if schirm is None:
            self.resize(1100, 700)
            return
        frei = schirm.availableGeometry()
        breite = min(1180, frei.width() - 60)
        hoehe = int(round(breite / SEITENVERHAELTNIS))
        if hoehe > frei.height() - 90:
            hoehe = frei.height() - 90
            breite = int(round(hoehe * SEITENVERHAELTNIS))
        self.resize(breite, hoehe)
        self.move(frei.x() + (frei.width() - breite) // 2,
                  frei.y() + (frei.height() - hoehe) // 2)
        self.stand.setText("Fenstergröße zurückgesetzt.")
        self.stand.setAccessibleName(
            "Fenstergröße zurückgesetzt auf %d auf %d."
            % (breite, hoehe))

    # -------------------------------------------- Aufbau

    def _bau_kopf(self, aussen):
        reihe = QHBoxLayout()
        reihe.setSpacing(14)

        self.ueberschrift = QLabel("Telefonbuch")
        self.ueberschrift.setAccessibleName("Telefonbuch")
        reihe.addWidget(self.ueberschrift)

        self.bilanz = QLabel("")
        self.bilanz.setAccessibleName("Anzahl der Kontakte")
        reihe.addWidget(self.bilanz)
        reihe.addStretch(1)

        self.modus = QPushButton("Heller Modus")
        self.modus.setAccessibleName(
            "Zwischen hellem und dunklem Modus wechseln, Taste F5")
        self.modus.clicked.connect(self._modus_wechseln)
        reihe.addWidget(self.modus)

        aussen.addLayout(reihe)

    def _bau_liste(self, mitte):
        self.kachel_liste = Kachel("KONTAKTE", "Alle Kontakte",
                                   "violett", self.schema)

        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen")
        self.suche.setAccessibleName("Kontakte durchsuchen")
        self.suche.setAccessibleDescription(
            "Tippen filtert die Liste darunter.")
        self.suche.textChanged.connect(self._liste_fuellen)
        self.kachel_liste.inhalt.addWidget(self.suche)

        self.liste = QListWidget()
        self.liste.setAccessibleName("Liste der Kontakte")
        self.liste.setMinimumHeight(0)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.liste.currentRowChanged.connect(self._auswahl)
        self.kachel_liste.inhalt.addWidget(self.liste, 1)

        self.neu = QPushButton("Neuer Kontakt")
        self.neu.setAccessibleName("Neuen Kontakt mit Nummer anlegen")
        self.neu.clicked.connect(self._kontakt_neu)
        self.kachel_liste.inhalt.addWidget(self.neu)

        mitte.addWidget(self.kachel_liste, 2)

    def _bau_einzel(self, mitte):
        self.kachel_einzel = Kachel("EINTRAG", "Nummern des Kontakts",
                                    "blau", self.schema)

        self.name_gross = QLabel("Kein Kontakt gewählt")
        self.name_gross.setAccessibleName("Gewählter Kontakt")
        self.name_gross.setWordWrap(True)
        self.kachel_einzel.inhalt.addWidget(self.name_gross)

        self.rollbar = QScrollArea()
        self.rollbar.setWidgetResizable(True)
        self.rollbar.setFrameShape(QFrame.NoFrame)
        self.rollbar.setMinimumHeight(0)
        self.rollbar.setAccessibleName("Nummern des Kontakts")
        self.rollbar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.zeilen_halter = QWidget()
        self.zeilen = QVBoxLayout(self.zeilen_halter)
        self.zeilen.setContentsMargins(0, 0, 0, 0)
        self.zeilen.setSpacing(12)
        self.zeilen.addStretch(1)
        self.rollbar.setWidget(self.zeilen_halter)
        self.kachel_einzel.inhalt.addWidget(self.rollbar, 1)

        reihe = QBoxLayout(QBoxLayout.LeftToRight)
        reihe.setSpacing(10)
        self.knopfreihe = reihe

        self.nummer_neu = QPushButton("Nummer hinzufügen")
        self.nummer_neu.setAccessibleName(
            "Diesem Kontakt eine weitere Nummer hinzufügen")
        self.nummer_neu.clicked.connect(self._nummer_neu)
        reihe.addWidget(self.nummer_neu)

        self.umbenennen = QPushButton("Umbenennen")
        self.umbenennen.setAccessibleName(
            "Namen dieses Kontakts ändern")
        self.umbenennen.clicked.connect(self._umbenennen)
        reihe.addWidget(self.umbenennen)

        self.kontakt_weg = QPushButton("Kontakt löschen")
        self.kontakt_weg.setAccessibleName(
            "Diesen Kontakt mit allen Nummern löschen")
        self.kontakt_weg.clicked.connect(self._kontakt_loeschen)
        reihe.addWidget(self.kontakt_weg)

        self.kachel_einzel.inhalt.addLayout(reihe)
        mitte.addWidget(self.kachel_einzel, 3)

    def _bau_fuss(self, aussen):
        self.kachel_fuss = Kachel("SICHERN", "Änderungen",
                                  "gruen", self.schema)

        reihe = QBoxLayout(QBoxLayout.LeftToRight)
        reihe.setSpacing(12)
        self.fussreihe = reihe

        self.stand = QLabel("Nichts geändert.")
        self.stand.setAccessibleName("Stand der Änderungen")
        reihe.addWidget(self.stand, 1)

        self.speichern = QPushButton("Speichern")
        self.speichern.setAccessibleName(
            "Änderungen speichern, Steuerung und S")
        self.speichern.clicked.connect(self._speichern)
        reihe.addWidget(self.speichern)

        self.zu = QPushButton("Schließen")
        self.zu.setAccessibleName("Fenster schließen, Escape")
        self.zu.clicked.connect(self._schliessen)
        reihe.addWidget(self.zu)

        self.kachel_fuss.inhalt.addLayout(reihe)
        aussen.addWidget(self.kachel_fuss)

    # -------------------------------------------- Farbe

    def _umbruch_setzen(self):
        """Die Anordnung bleibt in jeder Groesse dieselbe.

        Der Umbruch von vorhin war ein Irrweg. Der Benutzer hat es an
        einem Foto erklaert: Aus einem Meter Entfernung wird es
        kleiner, aber der Baum rutscht nicht ueber das Haus. Wer
        nur Farbflaechen und Lagen erkennt, lernt eine
        Anordnung - und verliert sie, wenn sie sich beim
        Verkleinern umsortiert.

        Moeglich ist das nur, weil das Seitenverhaeltnis fest
        ist. Sonst muesste bei schmal und hoch doch etwas
        weichen."""
        self.mitte.setDirection(QBoxLayout.LeftToRight)
        self.knopfreihe.setDirection(QBoxLayout.LeftToRight)
        self.fussreihe.setDirection(QBoxLayout.LeftToRight)

    def _alles_faerben(self):
        faktor = faktor_fuer(self.width(), self.height())
        self._umbruch_setzen()
        self.setStyleSheet(
            "QWidget { background-color: %s; }" % self.schema.grund)

        self.ueberschrift.setStyleSheet(
            "QLabel { background: transparent; border: none;"
            " color: %s; font-size: %dpt; font-weight: bold; }"
            % (self.schema.schrift, max(15, int(round(20 * faktor)))))
        for schild in (self.bilanz, self.stand):
            schild.setStyleSheet(
                "QLabel { background: transparent; border: none;"
                " color: %s; font-size: %dpt; }"
                % (self.schema.schrift_leise,
                   max(10, int(round(12 * faktor)))))
        self.name_gross.setStyleSheet(
            "QLabel { background: transparent; border: none;"
            " color: %s; font-size: %dpt; font-weight: bold; }"
            % (self.schema.schrift, max(12, int(round(16 * faktor)))))

        for kachel in (self.kachel_liste, self.kachel_einzel,
                       self.kachel_fuss):
            kachel.schema = self.schema
            kachel.faerben(faktor)

        self.suche.setStyleSheet(
            "QLineEdit { background-color: %s; color: %s;"
            " border: 2px solid %s; border-radius: 8px;"
            " padding: %dpx; font-size: %dpt; }"
            "QLineEdit:focus { border: 3px solid %s; }"
            % (self.schema.feld_grund, self.schema.schrift,
               self.schema.feld_rand,
               max(5, int(round(8 * faktor))),
               max(10, int(round(13 * faktor))),
               FARBE.FARBEN["orange"]["rand"]))

        self.liste.setStyleSheet(
            "QListWidget { background-color: %s; color: %s;"
            " border: 2px solid %s; border-radius: 8px;"
            " font-size: %dpt; padding: %dpx;"
            " outline: none; }"
            "QListWidget::item { padding: %dpx %dpx;"
            " border-radius: 5px; }"
            "QListWidget::item:selected {"
            " background-color: %s; color: #1A1A1A;"
            " font-weight: bold; }"
            % (self.schema.feld_grund, self.schema.schrift,
               self.schema.feld_rand,
               max(10, int(round(13 * faktor))),
               max(3, int(round(5 * faktor))),
               max(4, int(round(6 * faktor))),
               max(5, int(round(8 * faktor))),
               FARBE.FARBEN["violett"]["grund"]))

        self.rollbar.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QWidget { background: transparent; }")

        FARBE.faerben(self.modus, "zurueck", faktor * 0.7)
        FARBE.faerben(self.neu, "anlegen", faktor * 0.78)
        FARBE.faerben(self.nummer_neu, "hinzufuegen", faktor * 0.7)
        FARBE.faerben(self.umbenennen, "bearbeiten", faktor * 0.7)
        FARBE.faerben(self.kontakt_weg, "loeschen", faktor * 0.7)
        FARBE.faerben(self.speichern, "speichern", faktor * 0.8)
        FARBE.faerben(self.zu, "schliessen", faktor * 0.75)

        for i in range(self.zeilen.count()):
            teil = self.zeilen.itemAt(i).widget()
            if isinstance(teil, NummerZeile):
                teil.schema = self.schema
                teil.faerben(faktor)

        self._hoehen_setzen(faktor)

    def _hoehen_setzen(self, faktor):
        """Bedienelemente bekommen feste, mitskalierte Groessen.

        Vorher richteten sie ihre Hoehe nach der Schrift und die
        Liste nahm den Rest - bei kleinem Fenster blieb davon
        fast nichts uebrig. Wer eine Liste mit fuenfundvierzig
        Namen hat und einen davon sieht, kann nichts damit
        anfangen.

        Die Breite der drei Knoepfe nebeneinander wird ebenfalls
        gedeckelt, sonst schneidet Qt die Beschriftung ab."""
        hoch = max(24, int(round(44 * faktor)))

        for teil in (self.suche, self.neu, self.nummer_neu,
                     self.umbenennen, self.kontakt_weg,
                     self.speichern, self.zu, self.modus):
            teil.setFixedHeight(hoch)
            teil.setMinimumWidth(0)

        # Drei Knoepfe teilen sich die Breite der rechten
        # Kachel. Passt der Text nicht, wird die Schrift kleiner
        # statt die Beschriftung abgeschnitten.
        platz = max(60, (self.kachel_einzel.width() - 60) // 3)
        for knopf in (self.nummer_neu, self.umbenennen,
                      self.kontakt_weg):
            knopf.setMaximumWidth(platz)
            self._schrift_einpassen(knopf, platz, faktor)

        for knopf in (self.neu,):
            self._schrift_einpassen(
                knopf, max(60, self.kachel_liste.width() - 44),
                faktor)

    @staticmethod
    def _schrift_einpassen(knopf, platz, faktor):
        """Verkleinert die Schrift, bis die Beschriftung passt."""
        from PySide6.QtGui import QFontMetrics

        groesse = max(7, int(round(18 * faktor * 0.7)))
        schrift = knopf.font()
        while groesse > 6:
            schrift.setPointSize(groesse)
            breite = QFontMetrics(schrift).horizontalAdvance(
                knopf.text())
            if breite + 20 <= platz:
                break
            groesse -= 1
        schrift.setPointSize(groesse)
        schrift.setBold(True)
        knopf.setFont(schrift)

    def _modus_wechseln(self):
        self.schema = Schema(dunkel=not self.schema.dunkel)
        self.modus.setText("Heller Modus" if self.schema.dunkel
                           else "Dunkler Modus")
        self._alles_faerben()

    def resizeEvent(self, ereignis):
        """Haelt das Seitenverhaeltnis und faerbt neu.

        Zieht der Benutzer an der Breite, folgt die Hoehe von selbst.
        Der Merker verhindert, dass die eigene Anpassung wieder
        ein Ereignis ausloest und sich das Fenster aufschaukelt."""
        super().resizeEvent(ereignis)
        if not self._im_anpassen:
            self._im_anpassen = True
            try:
                soll = int(round(self.width() / SEITENVERHAELTNIS))
                if abs(soll - self.height()) > 2:
                    self.resize(self.width(), soll)
            finally:
                self._im_anpassen = False
        QTimer.singleShot(0, self._alles_faerben)

    # -------------------------------------------- Daten

    def _eintraege(self):
        return self.daten.get("eintraege") or []

    def _liste_fuellen(self):
        filter_text = (self.suche.text() or "").strip().lower()
        merk = self.offen.get("name") if self.offen else None

        self.liste.blockSignals(True)
        self.liste.clear()

        sortiert = sorted(self._eintraege(),
                          key=lambda e: (e.get("name") or "").lower())
        self.sichtbar = []
        for eintrag in sortiert:
            name = eintrag.get("name") or ""
            if filter_text and filter_text not in name.lower():
                continue
            anzahl = len(eintrag.get("nummern") or [])
            stueck = QListWidgetItem("%s  (%d)" % (name, anzahl))
            stueck.setData(
                Qt.AccessibleTextRole,
                "%s, %d Nummer%s"
                % (name, anzahl, "n" if anzahl != 1 else ""))
            self.liste.addItem(stueck)
            self.sichtbar.append(eintrag)

        self.liste.blockSignals(False)

        gesamt = len(self._eintraege())
        nummern = sum(len(e.get("nummern") or [])
                      for e in self._eintraege())
        self.bilanz.setText("%d Kontakte, %d Nummern"
                            % (gesamt, nummern))

        if merk:
            for i, eintrag in enumerate(self.sichtbar):
                if (eintrag.get("name") or "") == merk:
                    self.liste.setCurrentRow(i)
                    return
        if self.sichtbar:
            self.liste.setCurrentRow(0)
        else:
            self.offen = None
            self._einzel_fuellen()

    def _auswahl(self, zeile):
        if 0 <= zeile < len(self.sichtbar):
            self.offen = self.sichtbar[zeile]
        else:
            self.offen = None
        self._einzel_fuellen()

    def _einzel_fuellen(self):
        while self.zeilen.count():
            stueck = self.zeilen.takeAt(0)
            if stueck.widget():
                stueck.widget().deleteLater()

        if not self.offen:
            self.name_gross.setText("Kein Kontakt gewählt")
            for knopf in (self.nummer_neu, self.umbenennen,
                          self.kontakt_weg):
                knopf.setEnabled(False)
            self.zeilen.addStretch(1)
            return

        for knopf in (self.nummer_neu, self.umbenennen,
                      self.kontakt_weg):
            knopf.setEnabled(True)

        nummern = self.offen.get("nummern") or []
        self.name_gross.setText(
            "%s — %d Nummer%s"
            % (self.offen.get("name") or "?", len(nummern),
               "n" if len(nummern) != 1 else ""))

        faktor = faktor_fuer(self.width(), self.height())
        for nummer in nummern:
            zeile = NummerZeile(self.offen, nummer, self.schema, self)
            zeile.faerben(faktor)
            self.zeilen.addWidget(zeile)
        self.zeilen.addStretch(1)

    # -------------------------------------------- Handlungen

    def merken(self):
        self.ungespeichert = True
        self.stand.setText("Geändert, noch nicht gespeichert.")
        self.stand.setAccessibleName(
            "Es gibt ungespeicherte Änderungen.")

    def _kontakt_neu(self):
        fenster = EingabeFenster("Neuer Kontakt", self.schema,
                                 eltern=self)
        if fenster.exec() != QDialog.Accepted:
            return
        name, nummer = fenster.werte()

        for eintrag in self._eintraege():
            if (eintrag.get("name") or "").lower() == name.lower():
                eintrag.setdefault("nummern", []).append(
                    {"art": "", "nummer": nummer,
                     "vergleich": BUCH.vergleichsform(nummer)})
                self.offen = eintrag
                self.merken()
                self._liste_fuellen()
                self._sagen("Es gab schon einen Kontakt namens %s. "
                            "Die Nummer steht jetzt dort." % name)
                return

        neu = {"name": name, "quelle": "fenster", "notiz": "",
               "nummern": [{"art": "", "nummer": nummer,
                            "vergleich": BUCH.vergleichsform(nummer)}]}
        self.daten.setdefault("eintraege", []).append(neu)
        self.offen = neu
        self.merken()
        self._liste_fuellen()

    def _nummer_neu(self):
        if not self.offen:
            return
        fenster = EingabeFenster(
            "Nummer hinzufügen", self.schema,
            name=self.offen.get("name") or "", nur_nummer=True,
            eltern=self)
        if fenster.exec() != QDialog.Accepted:
            return
        _, nummer = fenster.werte()

        vergleich = BUCH.vergleichsform(nummer)
        for vorhanden in self.offen.get("nummern") or []:
            if vorhanden.get("vergleich") == vergleich:
                self._sagen("Diese Nummer steht dort schon.")
                return

        self.offen.setdefault("nummern", []).append(
            {"art": "", "nummer": nummer, "vergleich": vergleich})
        self.merken()
        self._einzel_fuellen()
        self._liste_fuellen()

    def _umbenennen(self):
        if not self.offen:
            return
        fenster = EingabeFenster("Kontakt umbenennen", self.schema,
                                 name=self.offen.get("name") or "",
                                 eltern=self)
        fenster.nummer_schild.setText(
            "Rufnummer — bleibt unverändert")
        vorhanden = (self.offen.get("nummern") or [{}])[0]
        fenster.nummer.setText(vorhanden.get("nummer") or "")
        fenster.nummer.setReadOnly(True)
        fenster.name.setFocus()
        if fenster.exec() != QDialog.Accepted:
            return
        name, _ = fenster.werte()
        self.offen["name"] = name
        self.merken()
        self._liste_fuellen()

    def nummer_loeschen(self, kontakt, nummer):
        if len(kontakt.get("nummern") or []) <= 1:
            self._fragen(
                "Das ist die letzte Nummer von %s. Soll der ganze "
                "Kontakt weg?" % (kontakt.get("name") or "?"),
                lambda: self._kontakt_wirklich_loeschen(kontakt))
            return

        self._fragen(
            "Nummer %s bei %s löschen?"
            % (nummer_sprechbar(nummer.get("nummer")),
               kontakt.get("name") or "?"),
            lambda: self._nummer_wirklich_loeschen(kontakt, nummer))

    def _nummer_wirklich_loeschen(self, kontakt, nummer):
        try:
            kontakt["nummern"].remove(nummer)
        except ValueError:
            return
        self.merken()
        self._einzel_fuellen()
        self._liste_fuellen()

    def _kontakt_loeschen(self):
        if not self.offen:
            return
        self._fragen(
            "Kontakt %s mit allen Nummern löschen?"
            % (self.offen.get("name") or "?"),
            lambda: self._kontakt_wirklich_loeschen(self.offen))

    def _kontakt_wirklich_loeschen(self, kontakt):
        try:
            self.daten["eintraege"].remove(kontakt)
        except ValueError:
            return
        self.offen = None
        self.merken()
        self._liste_fuellen()

    # -------------------------------------------- Rueckfrage

    def _fragen(self, text, dann):
        """Rueckfrage mit Nein als Vorbelegung.

        Wer nicht sehen kann, was verschwindet, darf nicht aus
        Versehen die Eingabetaste druecken und danach raten,
        was weg ist."""
        frage = QMessageBox(self)
        frage.setWindowTitle("Löschen")
        frage.setText(text)
        frage.setIcon(QMessageBox.Warning)
        ja = frage.addButton("Ja, löschen", QMessageBox.YesRole)
        nein = frage.addButton("Nein, behalten", QMessageBox.NoRole)
        frage.setDefaultButton(nein)
        frage.setEscapeButton(nein)
        ja.setAccessibleName("Ja, endgültig löschen")
        nein.setAccessibleName("Nein, nichts löschen")
        FARBE.faerben(ja, "loeschen", 0.8)
        FARBE.faerben(nein, "abbrechen", 0.8)
        frage.setStyleSheet(
            "QMessageBox { background-color: %s; }"
            "QLabel { color: %s; font-size: 13pt; }"
            % (self.schema.grund, self.schema.schrift))
        frage.exec()
        if frage.clickedButton() is ja:
            dann()

    def _sagen(self, text):
        hinweis = QMessageBox(self)
        hinweis.setWindowTitle("Hinweis")
        hinweis.setText(text)
        hinweis.setIcon(QMessageBox.Information)
        knopf = hinweis.addButton("Verstanden", QMessageBox.AcceptRole)
        FARBE.faerben(knopf, "bestaetigen", 0.8)
        hinweis.setStyleSheet(
            "QMessageBox { background-color: %s; }"
            "QLabel { color: %s; font-size: 13pt; }"
            % (self.schema.grund, self.schema.schrift))
        hinweis.exec()

    # -------------------------------------------- Sichern

    def _speichern(self):
        try:
            BUCH.speichern(self.daten)
        except Exception as fehler:
            self._sagen("Das Speichern ist fehlgeschlagen: %s" % fehler)
            return
        self.ungespeichert = False
        self.stand.setText("Gespeichert.")
        self.stand.setAccessibleName("Alles gespeichert.")

    def _schliessen(self):
        if not self.ungespeichert:
            self.close()
            return
        frage = QMessageBox(self)
        frage.setWindowTitle("Schließen")
        frage.setText("Es gibt ungespeicherte Änderungen.")
        sichern = frage.addButton("Speichern und schließen",
                                  QMessageBox.YesRole)
        weg = frage.addButton("Verwerfen", QMessageBox.DestructiveRole)
        bleiben = frage.addButton("Zurück", QMessageBox.NoRole)
        frage.setDefaultButton(sichern)
        frage.setEscapeButton(bleiben)
        FARBE.faerben(sichern, "speichern", 0.8)
        FARBE.faerben(weg, "loeschen", 0.8)
        FARBE.faerben(bleiben, "zurueck", 0.8)
        frage.setStyleSheet(
            "QMessageBox { background-color: %s; }"
            "QLabel { color: %s; font-size: 13pt; }"
            % (self.schema.grund, self.schema.schrift))
        frage.exec()
        if frage.clickedButton() is sichern:
            self._speichern()
            self.close()
        elif frage.clickedButton() is weg:
            self.close()


def main():
    programm = QApplication(sys.argv)
    programm.setFont(QFont("Segoe UI", 10))
    fenster = TelefonbuchFenster()
    fenster.show()
    sys.exit(programm.exec())


if __name__ == "__main__":
    main()
