"""Assistenz - die Agentenverwaltung.

Nach dem Vorbild von assi_kalenderbild.py: ein schwebendes Feld
ueber dem Dashboard, kein eigenes Fenster, damit der Tastaturweg
nicht abreisst und ein Blick auf den Bildschirm immer den ganzen
Assistenten zeigt, nicht nur ein Nebenfenster.

Anders als der Kalender gibt es hier keine wachsende Liste,
sondern genau vier feste Plaetze - Michael, Florian, Manfred,
Helga. Jeder zeigt drei Felder: Name, Hauptaufgabe und
Wissensbasis. Der Benutzer kann alle drei aendern, ohne Code
anzufassen; ein einziger Speichern-Knopf schreibt alle vier
Profile auf einmal zurueck.

Die Wissensbasis ist bewusst ein leeres Feld am Anfang. Was hier
steht, waechst erst mit der Zeit - und wird von assi_fuehrer.py
nur fuer den Agenten geladen, der zu einer Anfrage passt, nie fuer
alle vier auf einmal.
"""

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QTextEdit, QVBoxLayout,
                               QWidget)

from PySide6.QtCore import Signal

import assi_agenten as AGENTEN
import assi_einstellungsfeld as FELD

HELL = "#e8eef4"
GRAU = "#9fb0c0"
FOKUS = "#7fd4ff"
GOLD = "#d8b26a"
LINIE = "#25384c"
FELD_GRUND = "#12202f"
# Die Bereichsfarbe der Agentenverwaltung - Violett, dieselbe
# Familie wie andere "Aendern"-Bereiche in assi_farben.
FARBE = "#c7b6e6"

# Sprechende Ueberschrift je Fachbereich, nur fuer die Anzeige.
BEREICH_WORT = {
    "mail": "Mail",
    "termine": "Termine",
    "dateien": "Dateien",
    "telefon": "Telefon",
}


class Agentenverwaltung(QWidget):
    """Ansicht und Bearbeitung der vier Agentenprofile."""

    zurueck = Signal()
    sagen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.faktor = 1.0
        self._eingaben = {}

        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Agentenverwaltung")

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(22, 22, 22, 22)
        aussen.setSpacing(10)

        self.titel = QLabel("Agentenverwaltung", self)
        self.titel.setFocusPolicy(Qt.NoFocus)
        aussen.addWidget(self.titel)

        self.linie = QFrame(self)
        self.linie.setFrameShape(QFrame.NoFrame)
        self.linie.setObjectName("goldlinie")
        self.linie.setFocusPolicy(Qt.NoFocus)
        aussen.addWidget(self.linie)

        self.rollen = QScrollArea(self)
        self.rollen.setWidgetResizable(True)
        self.rollen.setFrameShape(QFrame.NoFrame)
        self.rollen.viewport().setAutoFillBackground(False)
        traeger = QWidget()
        traeger.setObjectName("traeger")
        self.inhalt = QVBoxLayout(traeger)
        self.inhalt.setContentsMargins(0, 0, 0, 0)
        self.inhalt.setSpacing(16)
        self.inhalt.setAlignment(Qt.AlignTop)

        for bereich in AGENTEN.REIHENFOLGE:
            self.inhalt.addWidget(self._panel(bereich, traeger))

        self.rollen.setWidget(traeger)
        aussen.addWidget(self.rollen, 1)

        leiste = QHBoxLayout()
        leiste.setSpacing(12)

        self.knopf_zu = FELD.Knopf("Zurück", "zurueck", self)
        self.knopf_zu.beschriften(
            "Schliesst die Agentenverwaltung, ohne zu speichern.")
        self.knopf_zu.clicked.connect(self._zurueck)
        leiste.addWidget(self.knopf_zu)

        leiste.addStretch(1)

        self.knopf_speichern = FELD.Knopf("Speichern", "speichern", self)
        self.knopf_speichern.beschriften(
            "Schreibt alle vier Profile zurück.")
        self.knopf_speichern.clicked.connect(self._speichern)
        leiste.addWidget(self.knopf_speichern)

        aussen.addLayout(leiste)

        self.skalieren(1.0)
        self.laden()

    # ------------------------------------------------ Aufbau

    def _panel(self, bereich, eltern):
        panel = QWidget(eltern)
        panel.setObjectName("panel")
        bau = QVBoxLayout(panel)
        bau.setContentsMargins(0, 0, 0, 0)
        bau.setSpacing(6)

        kopf = QLabel(BEREICH_WORT.get(bereich, bereich), panel)
        kopf.setObjectName("panelkopf")
        kopf.setFocusPolicy(Qt.NoFocus)
        bau.addWidget(kopf)

        zeile_name = QHBoxLayout()
        zeile_name.setSpacing(10)
        zeile_name.addWidget(QLabel("Name", panel))
        feld_name = QLineEdit(panel)
        feld_name.setAccessibleName(
            "Name des Agenten für %s" % BEREICH_WORT.get(bereich, bereich))
        zeile_name.addWidget(feld_name, 1)
        bau.addLayout(zeile_name)

        bau.addWidget(QLabel("Hauptaufgabe", panel))
        feld_aufgabe = QTextEdit(panel)
        feld_aufgabe.setAccessibleName(
            "Hauptaufgabe des Agenten für %s"
            % BEREICH_WORT.get(bereich, bereich))
        feld_aufgabe.setTabChangesFocus(True)
        feld_aufgabe.setFixedHeight(int(52 * self.faktor))
        bau.addWidget(feld_aufgabe)

        bau.addWidget(QLabel("Wissensbasis", panel))
        feld_wissen = QTextEdit(panel)
        feld_wissen.setAccessibleName(
            "Wissensbasis des Agenten für %s"
            % BEREICH_WORT.get(bereich, bereich))
        feld_wissen.setAccessibleDescription(
            "Freier Text, waechst mit der Zeit. Wird nur geladen, "
            "wenn eine Anfrage zu diesem Fachbereich passt.")
        feld_wissen.setTabChangesFocus(True)
        feld_wissen.setFixedHeight(int(96 * self.faktor))
        bau.addWidget(feld_wissen)

        trenner = QFrame(panel)
        trenner.setObjectName("trenner")
        trenner.setFrameShape(QFrame.NoFrame)
        bau.addWidget(trenner)

        self._eingaben[bereich] = {
            "name": feld_name,
            "hauptaufgabe": feld_aufgabe,
            "wissensbasis": feld_wissen,
        }
        return panel

    # ------------------------------------------------ Laden/Speichern

    def laden(self):
        """Holt die vier Profile und fuellt die Felder."""
        daten = AGENTEN.laden()
        for bereich, felder in self._eingaben.items():
            eintrag = daten.get(bereich) or {}
            felder["name"].setText(eintrag.get("name") or "")
            felder["hauptaufgabe"].setPlainText(
                eintrag.get("hauptaufgabe") or "")
            felder["wissensbasis"].setPlainText(
                eintrag.get("wissensbasis") or "")

    def _speichern(self):
        daten = AGENTEN.laden()
        for bereich, felder in self._eingaben.items():
            if bereich not in daten:
                continue
            name = felder["name"].text().strip()
            if name:
                daten[bereich]["name"] = name
            daten[bereich]["hauptaufgabe"] = (
                felder["hauptaufgabe"].toPlainText().strip())
            daten[bereich]["wissensbasis"] = (
                felder["wissensbasis"].toPlainText().strip())
        AGENTEN.speichern(daten)
        self.sagen.emit("Die Agentenprofile sind gespeichert.")

    def _zurueck(self):
        self.zurueck.emit()

    # ------------------------------------------------ Groesse

    def skalieren(self, faktor):
        self.faktor = max(0.55, float(faktor))
        f = self.faktor

        rand = int(22 * f)
        self.layout().setContentsMargins(rand, rand, rand, rand)
        self.layout().setSpacing(int(10 * f))

        self.titel.setFont(QFont("Segoe UI", max(12, int(23 * f)),
                                 QFont.Bold))
        self.linie.setFixedHeight(max(1, int(1.5 * f)))

        for stueck in self.findChildren(FELD.Knopf):
            stueck.skalieren(f)
        for name, felder in self._eingaben.items():
            felder["hauptaufgabe"].setFixedHeight(int(52 * f))
            felder["wissensbasis"].setFixedHeight(int(96 * f))

        text = max(9, int(14 * f))
        kopf_text = max(10, int(17 * f))
        self.setStyleSheet(
            "QLabel { color: %s; background: transparent;"
            " font-size: %dpt; }"
            "QLabel#panelkopf { color: %s; font-weight: bold;"
            " font-size: %dpt; }"
            "QFrame#goldlinie { background: %s; border: none; }"
            "QFrame#trenner { background: %s; max-height: 1px; }"
            "QWidget#traeger { background: transparent; }"
            "QScrollArea { background: transparent; border: none; }"
            "QLineEdit, QTextEdit { background: %s; color: %s;"
            " border: 1px solid #2a3a4a; border-radius: 0px;"
            " padding: %dpx; font-size: %dpt; }"
            "QLineEdit:focus, QTextEdit:focus {"
            " border: 2px solid %s; }"
            % (HELL, text, FARBE, kopf_text, GOLD, LINIE,
               FELD_GRUND, HELL, int(5 * f), text, FOKUS))
        self.update()

    # ------------------------------------------------ Zeichnen

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        breite, hoehe = self.width(), self.height()
        f = self.faktor

        m.setPen(Qt.NoPen)
        m.setBrush(QColor(6, 14, 24, 224))
        m.drawRect(0, 0, breite, hoehe)

        stift = QPen(QColor(FARBE))
        stift.setWidth(max(2, int(2.5 * f)))
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        halb = stift.width() / 2.0
        m.drawRect(int(halb), int(halb),
                   int(breite - stift.width()),
                   int(hoehe - stift.width()))

        gold = QPen(QColor(GOLD))
        gold.setWidth(max(2, int(3 * f)))
        gold.setCapStyle(Qt.FlatCap)
        m.setPen(gold)
        laenge = max(16, int(min(breite, hoehe) * 0.055))
        versatz = max(3, int(5 * f))
        for x, y, rx, ry in (
                (versatz, versatz, 1, 1),
                (breite - versatz, versatz, -1, 1),
                (versatz, hoehe - versatz, 1, -1),
                (breite - versatz, hoehe - versatz, -1, -1)):
            m.drawLine(x, y, x + laenge * rx, y)
            m.drawLine(x, y, x, y + laenge * ry)

    def keyPressEvent(self, ereignis):
        if ereignis.key() == Qt.Key_Escape:
            self._zurueck()
            return
        super().keyPressEvent(ereignis)
