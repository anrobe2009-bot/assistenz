"""Assistenz - die Bereichskacheln des Dashboards.

ZWEI FARBEBENEN

Die Bereichsfarbe sagt, WO man ist. Sie sitzt fest an der Kachel
und aendert sich nie.

Die Handlungsfarbe sagt, WAS ein Knopf tut - gruen zusagen, blau
aendern, rosa unwiderruflich. Sie gilt nur innerhalb eines
Bereichs, damit Speichern ueberall gruen bleibt.

Beide vermischen sich nicht. Aussen der Ort, innen die Handlung.

FESTE PLAETZE, MITWACHSENDE GROESSE

Jede Kachel hat ihren Platz und behaelt ihn bei jeder
Fenstergroesse. Groesser und kleiner wird alles zugleich - Rand,
Schrift und Flaeche im selben Verhaeltnis, wie ein Foto aus
groesserer Entfernung. Der Baum rutscht dabei nicht ueber das
Haus.

WAS ES NOCH NICHT GIBT

Kacheln fuer ungebaute Bereiche stehen sichtbar da, aber
gesperrt. NVDA sagt dann nicht verfuegbar. Eine Kachel, die
nichts tut und das nicht sagt, laesst einen blinden Nutzer ins
Leere laufen und am Programm zweifeln.
"""

from PySide6.QtCore import QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

# Grundmass bei Faktor eins.
BREITE = 176
HOEHE = 84

HELL = "#e8eef4"
GRAU = "#9fb0c0"
FOKUS = "#7fd4ff"
# Tuerkis traegt im neuen Aussehen nur Passives: Raender, Linien,
# Leiterbahnen, Beschriftungen. Nie eine Handlung.
TUERKIS = "#5ecfd6"

# Bereichsfarben. Ausschliesslich Pastelltoene - Volltoene sind
# keine Option. Benachbarte Plaetze bekommen bewusst weit
# auseinanderliegende Toene.
FARBEN = {
    "telefon": "#8fd9a8",
    # PATCH-MARKE: kalender-kachel-13-august
    # Lachs, wie im Einstellungsbereich Kalender.
    "kalender": "#f0b0b0",
    "telefonbuch": "#b39ddb",
    "nachrichten": "#90c8f0",
    "zeit": "#f0d98c",
    "ablage": "#f5b98a",
    "downloads": "#d8c6a8",
    "musik": "#e6a3c8",
    "fax": "#a8b8d0",
    "einstellungen": "#c4ccd6",
    # PATCH-MARKE: zuhoeren-kachel-12-august
    # Gruen wie Annehmen - beides oeffnet das Mikrofon.
    "zuhoeren": "#8fd9a8",
    # PATCH-MARKE: stop-kachel-12-august
    # Rosa wie Auflegen beim Telefon: Das hier haelt an.
    "stop": "#f0a0b8",
}


class Bereich(QAbstractButton):
    """Eine Kachel des Dashboards.

    Traegt ihre Bereichsfarbe im Rand und im Wort. Gefuellt ist
    nichts: Neun gefuellte Farbflaechen nebeneinander tragen keine
    Bedeutung mehr, sondern sind Kirmes.
    """

    gewaehlt = Signal(str)
    # Beim Halten: der Text, der vorgelesen werden soll.
    vorlesen = Signal(str)

    def __init__(self, schluessel, wort, beschreibung,
                 bereit=True, parent=None):
        super().__init__(parent)
        self.schluessel = schluessel
        self.wort = wort
        self.farbe = FARBEN.get(schluessel, GRAU)
        self.bereit = bereit
        self.zusatz = ""
        self.faktor = 1.0
        # Kacheln ohne Rahmen im Hintergrundbild zeichnen ihren eigenen.
        self.eigener_rahmen = False

        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(BREITE, HOEHE)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setEnabled(bereit)

        self.setAccessibleName(wort)
        if bereit:
            self.setAccessibleDescription(beschreibung)
        else:
            # Gesperrt sagt NVDA von selbst an. Der Grund gehoert
            # trotzdem dazu, sonst klingt es nach einem Fehler.
            self.setAccessibleDescription(
                "%s Noch nicht gebaut." % beschreibung)

        self.clicked.connect(self._geklickt)

        # Halten liest vor, statt auszuloesen. So laesst sich die
        # Oberflaeche erkunden, ohne versehentlich zu telefonieren.
        self._gelesen = False
        self._halten = QTimer(self)
        self._halten.setSingleShot(True)
        self._halten.setInterval(500)
        self._halten.timeout.connect(self._vorlesen)

    def _geklickt(self):
        """Ein gewoehnlicher Klick. Nach dem Vorlesen nicht."""
        if self._gelesen:
            self._gelesen = False
            return
        self.gewaehlt.emit(self.schluessel)

    def _vorlesen(self):
        self._gelesen = True
        text = self.accessibleName() or self.wort
        beschreibung = self.accessibleDescription()
        if beschreibung:
            text = "%s. %s" % (text, beschreibung)
        self.vorlesen.emit(text)

    def keyPressEvent(self, ereignis):
        """Eingabe loest wie die Leertaste aus (Tastaturbedienung)."""
        if (ereignis.key() in (Qt.Key_Return, Qt.Key_Enter)
                and self.isEnabled()):
            self.click()
            return
        super().keyPressEvent(ereignis)

    def mousePressEvent(self, ereignis):
        self._gelesen = False
        self._halten.start()
        super().mousePressEvent(ereignis)

    def mouseReleaseEvent(self, ereignis):
        self._halten.stop()
        super().mouseReleaseEvent(ereignis)

    def skalieren(self, faktor):
        """Groesse und Schrift im selben Verhaeltnis."""
        self.faktor = max(0.5, float(faktor))
        self.setFixedSize(int(BREITE * self.faktor),
                          int(HOEHE * self.faktor))
        self.update()

    def setze_zusatz(self, text):
        """Eine zweite Zeile, etwa eine Anzahl."""
        self.zusatz = text or ""
        if self.zusatz:
            self.setAccessibleName("%s, %s" % (self.wort, self.zusatz))
        else:
            self.setAccessibleName(self.wort)
        self.update()

    def freigeben(self, bereit=True, beschreibung=None):
        """Schaltet eine Kachel frei, sobald ihr Bereich steht."""
        self.bereit = bereit
        self.setEnabled(bereit)
        if beschreibung:
            self.setAccessibleDescription(beschreibung)
        self.update()

    def _schrift(self, punkte, fett=False):
        groesse = max(8, int(punkte * self.faktor))
        return QFont("Segoe UI", groesse,
                     QFont.Bold if fett else QFont.Normal)

    # PATCH-MARKE: layout-regel-17-oktober
    # Der Kachelname bricht um und schrumpft bei Bedarf, statt
    # abgeschnitten zu werden ("Name und Anzeig"). Die Flaeche ist durch
    # den Rahmen im Bild vorgegeben; bei grosser Systemschrift passt der
    # Text nur, wenn die Schrift sich der Flaeche anpasst.
    MIN_PUNKTE = 6

    def _passende_schrift(self, text, breite, hoehe, punkte, fett=False):
        """(Schrift, passt): die groesste Schrift bis `punkte`, in der
        der umbrochene Text in breite mal hoehe passt."""
        pt = max(self.MIN_PUNKTE, int(punkte * self.faktor))
        while True:
            schrift = QFont("Segoe UI", pt,
                            QFont.Bold if fett else QFont.Normal)
            fm = QFontMetrics(schrift)
            rect = fm.boundingRect(
                QRect(0, 0, max(1, int(breite)), 100000),
                Qt.TextWordWrap | Qt.AlignCenter, text)
            wort_max = max([fm.horizontalAdvance(w)
                            for w in text.split()] or [0])
            if rect.height() <= hoehe and wort_max <= breite:
                return schrift, True
            if pt <= self.MIN_PUNKTE:
                return schrift, False
            pt -= 1

    def _flaechen(self):
        """Die Rechtecke fuer Wort und (falls vorhanden) Zusatz."""
        polster = max(3, int(0.05 * min(self.width(), self.height())))
        breite = self.width() - 2 * polster
        hoehe = self.height() - 2 * polster
        if self.zusatz:
            wort = QRectF(polster, polster, breite, hoehe * 0.62)
            zusatz = QRectF(polster, polster + hoehe * 0.62, breite,
                            hoehe * 0.38)
            return wort, zusatz
        return QRectF(polster, polster, breite, hoehe), None

    def text_passt(self):
        """(ok, Grund): passt der Text in die Kachel? (Fuer den
        Layout-Pruefer.)"""
        wort, zusatz = self._flaechen()
        _s, ok = self._passende_schrift(self.wort, wort.width(),
                                        wort.height(), 22, True)
        if not ok:
            return False, ("Name passt auch in der kleinsten Schrift "
                           "nicht (%d mal %d)"
                           % (wort.width(), wort.height()))
        if zusatz is not None:
            _s, ok = self._passende_schrift(self.zusatz, zusatz.width(),
                                            zusatz.height(), 14)
            if not ok:
                return False, "Zusatz passt nicht"
        return True, ""

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        rand = max(1, int(2 * self.faktor))
        # PATCH-MARKE: kanten-zwei-12-august
        # Keine runden Ecken mehr: Die Kachel soll wie ein
        # Teil des Bildes wirken, nicht wie etwas, das
        # darauf liegt.
        ecke = 0

        farbe = QColor(self.farbe)
        if not self.bereit:
            # Gesperrt: derselbe Ton, nur blass. Die Lage bleibt
            # erkennbar, der Zustand auch.
            farbe.setAlpha(90)

        # Die Flaeche wird leicht abgedunkelt, damit die Schrift
        # auch ueber einer gezeichneten Leiterbahn lesbar bleibt.
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(6, 12, 22, 60))
        m.drawRect(
            QRectF(rand, rand, breite - 2 * rand,
                   hoehe - 2 * rand))

        if self.eigener_rahmen:
            # Eine Kachel mitten im Bild, wo keiner der gemalten
            # Rahmen sitzt: Sie bekommt ihre Bereichsfarbe als Rand.
            stift = QPen(QColor(farbe))
            stift.setWidth(max(2, int(2.5 * self.faktor)))
            m.setPen(stift)
            m.setBrush(Qt.NoBrush)
            halb = stift.width() / 2.0
            m.drawRect(QRectF(halb, halb, breite - stift.width(),
                              hoehe - stift.width()))

        # PATCH-MARKE: vorlesen-halten-12-august
        # Kein eigener Rand: Die goldenen Rahmen stehen
        # schon im Bild, ein zweiter daneben ergab einen
        # Doppelstrich. Die Bereichsfarbe traegt jetzt das
        # Wort - fuer den Benutzer ist das gleichwertig, er
        # erkennt Farben zuverlaessig.

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(max(2, int(3 * self.faktor)))
            m.setPen(stift)
            m.drawRect(QRectF(1, 1, breite - 2, hoehe - 2))

        wort_f, zusatz_f = self._flaechen()
        m.setPen(farbe)
        schrift, _ok = self._passende_schrift(
            self.wort, wort_f.width(), wort_f.height(), 22, True)
        m.setFont(schrift)
        m.drawText(wort_f, Qt.AlignCenter | Qt.TextWordWrap, self.wort)
        if zusatz_f is not None:
            m.setPen(QColor(HELL if self.bereit else GRAU))
            schrift, _ok = self._passende_schrift(
                self.zusatz, zusatz_f.width(), zusatz_f.height(), 14)
            m.setFont(schrift)
            m.drawText(zusatz_f, Qt.AlignCenter | Qt.TextWordWrap,
                       self.zusatz)


# Reihenfolge im Raster und beim Tabben. Sie aendert sich nicht,
# wenn ein Bereich dazukommt - Neues geht ans Ende.
PLAETZE = [
    # PATCH-MARKE: kalender-kachel-13-august
    ("kalender", "Kalender",
     "Zeigt den Monat mit allen Terminen.", True),
    ("telefonbuch", "Kontakte",
     "Zeigt die Kontakte zum Antippen und Anrufen.", True),
    # PATCH-MARKE postfachkachel
    ("nachrichten", "Postfach",
     "Zeigt die Post als Liste. Ein Klick auf einen Absender "
     "liest die Nachricht vor.", True),
    ("zeit", "Timer",
     "Zeigt laufende Timer, Wecker und Erinnerungen.", False),
    ("ablage", "Ablage",
     "Oeffnet den Ordner mit den abgelegten Notizen und PDFs.", True),
    ("downloads", "Downloads",
     "Oeffnet den Download-Ordner.", True),
    ("musik", "Musik",
     "Radio und Spotify.", False),
    # PATCH-MARKE: boerse-12-august
    # Fax entfaellt - der Benutzer hat keins und braucht keins. Der
    # Platz gehoert jetzt den Kursen, die sich selbst zeichnen.
    ("zuhoeren", "Zuh\u00f6ren",
     "Startet die Aufnahme sofort, ohne das Weckwort zu sagen.", True),
    ("stop", "Stop",
     "H\u00e4lt die Sprachausgabe sofort an.", True),
    ("einstellungen", "Einstellungen",
     "Oeffnet die Einstellungen.", True),
]
