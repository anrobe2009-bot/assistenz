"""Assistenz - die Telefonbuchkachel im Hauptfenster.

WARUM

Das Telefonbuchfenster stand fertig da und hing an nichts. Wer den
Bildschirm nicht sieht, findet ein Fenster nicht, das sich nur ueber
einen getrennten Aufruf oeffnen laesst.

FARBE

Violett, weil Violett in des Benutzers Schema das Holen und Anzeigen
traegt. Gefuellt ist nur das Symbol, der Rest traegt die Farbe im
Rand - fuenf gefuellte Farbflaechen nebeneinander tragen keine
Bedeutung mehr, sondern sind Kirmes.

Das Symbol steht nie allein. Neben dem Buch steht das Wort, fuer
den Screenreader und fuer den, der Formen nicht erkennt.
"""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy

VIOLETT = "#b39ddb"
HELL = "#e8eef4"
GRAU = "#9fb0c0"
FOKUS = "#7fd4ff"


def anzahl_kontakte():
    """Wie viele Kontakte im Telefonbuch stehen.

    Zurueck kommt None, wenn es sich nicht ermitteln laesst - dann
    steht auf der Kachel keine Zahl. Eine geratene Zahl waere
    schlimmer als keine."""
    try:
        import assi_telefonbuch as BUCH
    except Exception:
        return None
    for name in ("alle", "laden", "eintraege"):
        holen = getattr(BUCH, name, None)
        if not callable(holen):
            continue
        try:
            werte = holen()
        except Exception:
            continue
        if isinstance(werte, list):
            return len(werte)
        if isinstance(werte, dict):
            for schluessel in ("kontakte", "eintraege"):
                if isinstance(werte.get(schluessel), list):
                    return len(werte[schluessel])
    try:
        treffer = BUCH.suchen("")
        if isinstance(treffer, list):
            return len(treffer)
    except Exception:
        pass
    return None


class BuchKachel(QAbstractButton):
    """Oeffnet das Telefonbuch. Steht dauerhaft in der Kopfzeile."""

    oeffnen = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(260, 110)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._anzahl = None
        self.auffrischen()
        self.clicked.connect(self.oeffnen.emit)

    def auffrischen(self):
        self._anzahl = anzahl_kontakte()
        if self._anzahl is None:
            self.setAccessibleName("Telefonbuch")
        else:
            self.setAccessibleName("Telefonbuch, %d Kontakte"
                                   % self._anzahl)
        self.setAccessibleDescription(
            "Öffnet das Telefonbuch in einem eigenen Fenster. "
            "Dort lässt sich suchen, anrufen, ändern und anlegen.")
        self.update()

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)

        # Der Rand traegt die Farbe, nicht die Flaeche.
        stift = QPen(QColor(VIOLETT))
        stift.setWidth(3)
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        m.drawRoundedRect(
            QRectF(6, 6, self.width() - 12, self.height() - 12), 12, 12)

        if self.hasFocus():
            stift = QPen(QColor(FOKUS))
            stift.setWidth(4)
            m.setPen(stift)
            m.drawRoundedRect(
                QRectF(2, 2, self.width() - 4, self.height() - 4), 14, 14)

        # Ein aufgeschlagenes Buch: zwei Seiten mit Ruecken.
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(VIOLETT))
        m.drawRoundedRect(QRectF(18, 34, 21, 42), 4, 4)
        m.drawRoundedRect(QRectF(43, 34, 21, 42), 4, 4)
        m.setPen(QPen(QColor("#101820"), 2))
        m.drawLine(41, 36, 41, 74)

        m.setPen(QColor(VIOLETT))
        m.setFont(QFont("Segoe UI", 19, QFont.Bold))
        m.drawText(QRectF(76, 26, self.width() - 84, 30),
                   Qt.AlignLeft | Qt.AlignVCenter, "Telefonbuch")

        m.setPen(QColor(HELL if self._anzahl else GRAU))
        m.setFont(QFont("Segoe UI", 14))
        if self._anzahl is None:
            zeile = "öffnen"
        elif self._anzahl == 1:
            zeile = "1 Kontakt"
        else:
            zeile = "%d Kontakte" % self._anzahl
        m.drawText(QRectF(76, 56, self.width() - 84, 26),
                   Qt.AlignLeft | Qt.AlignVCenter, zeile)

        # PATCH-MARKE: buchfeld-bearbeiten-12-august
        # Kein Hinweis auf eine Funktionstaste. Der Benutzer benutzt sie
        # nicht, und ein Hinweis auf einen Weg, den es fuer ihn
        # nicht gibt, ist nur Platzverbrauch.
        m.setPen(QColor(GRAU))
        m.setFont(QFont("Segoe UI", 12))
        m.drawText(QRectF(76, 78, self.width() - 84, 22),
                   Qt.AlignLeft | Qt.AlignVCenter, "antippen zum Anrufen")
