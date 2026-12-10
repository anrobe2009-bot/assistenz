"""Lisa - Mithoeren.

Ein Fenster, das zeigt, was Lisa hoert - und was sie daraus macht.

Der Anlass: Der Benutzer ruft ihren Namen, sie reagiert nicht, und niemand
weiss warum. Drei voellig verschiedene Ursachen sehen von aussen gleich
aus. Erstens: Der Ton kommt gar nicht an, weil er unter der Schwelle
liegt. Zweitens: Er kommt an, aber die Erkennung liefert nichts
zurueck. Drittens: Sie liefert etwas zurueck, nur eben nicht Lisa,
sondern Wiese oder Liebe.

Ohne diese Unterscheidung repariert man ins Blaue. Deshalb steht hier
jedes Haeppchen mit seinem Urteil: verstanden und geweckt, verstanden
und verworfen, oder gar nicht verstanden.

Geschrieben wird immer, auch wenn das Fenster zu ist. Angezeigt wird
nur auf Wunsch. So kann der Benutzer in Ruhe sprechen und sich hinterher
ansehen, was angekommen ist.

Die Rueckmeldungen kommen aus einem Hintergrundfaden. Qt duldet es
nicht, dass ein fremder Faden die Anzeige anfasst, deshalb der Umweg
ueber ein Signal - das ist der einzige Grund fuer die Melder-Klasse.
"""

import os
import datetime

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout, QWidget)

import assi_ohr as OHR

PROTOKOLL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "mithoeren.log")

# Wie viele Zeilen im Fenster stehen bleiben. Mehr braucht niemand -
# wer weiter zurueck will, liest die Datei.
ZEILEN_MAX = 300


class Melder(QObject):
    """Bringt die Meldung aus dem Horchfaden in den Anzeigefaden."""

    angekommen = Signal(str, str)


class Fenster(QWidget):
    """Die Anzeige. Bewusst ein eigenes Fenster und kein Teil des
    Hauptfensters: Es soll aufgehen und wieder verschwinden, ohne dass
    sich am gewohnten Aufbau etwas verschiebt."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Window)
        self.setWindowTitle("Mithoeren - was Lisa versteht")
        self.resize(720, 480)
        self.setAccessibleName("Mithoeren")

        haupt = QVBoxLayout(self)

        kopf = QLabel(
            "Jede Zeile ist ein Haeppchen, das die Erkennung geliefert "
            "hat. Mit den Pfeiltasten durchgehen. F drei schliesst "
            "dieses Fenster wieder.")
        kopf.setWordWrap(True)
        haupt.addWidget(kopf)

        self.liste = QListWidget()
        self.liste.setAccessibleName("Gehoerte Haeppchen")
        self.liste.setAccessibleDescription(
            "Was die Spracherkennung verstanden hat und wie Lisa es "
            "bewertet hat.")
        haupt.addWidget(self.liste, 1)

        self.btn_leeren = QPushButton("Liste leeren")
        self.btn_leeren.clicked.connect(self.liste.clear)
        haupt.addWidget(self.btn_leeren)

        self._melder = Melder()
        self._melder.angekommen.connect(self._eintragen)
        OHR.MITHOEREN.append(self._melder.angekommen.emit)

    # ----------------------------------------------------- Anzeigen
    def _eintragen(self, text, urteil):
        wann = datetime.datetime.now().strftime("%H:%M:%S")
        if text:
            zeile = "%s  %s  -  %s" % (wann, text, urteil)
        else:
            zeile = "%s  (nichts verstanden)" % wann
        eintrag = QListWidgetItem(zeile)
        # Der Screenreader liest den Namen, nicht den Text. Beides
        # gleich zu setzen erspart eine Ueberraschung.
        eintrag.setData(Qt.AccessibleTextRole, zeile)
        self.liste.addItem(eintrag)
        while self.liste.count() > ZEILEN_MAX:
            self.liste.takeItem(0)
        self.liste.scrollToBottom()

    def umschalten(self):
        """F drei. Auf und wieder zu."""
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()
            self.liste.setFocus()

    def closeEvent(self, ereignis):
        # Nur verstecken, nicht zerstoeren - sonst ist der Melder beim
        # naechsten F drei nicht mehr angemeldet und die Liste bleibt
        # stumm.
        ereignis.ignore()
        self.hide()


def protokollieren(text, urteil):
    """Schreibt jedes Haeppchen mit, unabhaengig vom Fenster.

    Absichtlich eine eigene Datei und nicht das allgemeine Log: Dort
    stuenden diese Zeilen zwischen hunderten anderer und waeren nicht
    mehr zu finden."""
    try:
        wann = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(PROTOKOLL, "a", encoding="utf-8") as datei:
            datei.write("%s\t%s\t%s\n" % (wann, text or "", urteil))
    except Exception:
        # Ein fehlgeschlagenes Protokoll darf niemals das Zuhoeren
        # anhalten. Lieber keine Zeile als ein stehendes Mikrofon.
        pass


# Das Protokoll haengt sich sofort ein, sobald dieses Modul geladen
# wird. Das Fenster kommt nur dazu, wenn der Benutzer F drei drueckt.
if protokollieren not in OHR.MITHOEREN:
    OHR.MITHOEREN.append(protokollieren)
