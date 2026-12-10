"""Assistenz - das Postfach als Liste in der Fenstermitte.

Dieselbe Form wie die Rueckrufliste beim Telefon: eine Kachel je
Nachricht, Absender als Wort, Betreff als Zusatzzeile. Ein Klick
liest die Nachricht vor.

ZWEI FAELLE, ZWEI FORMEN

    Post da       Die Liste bleibt stehen, bis der Benutzer schliesst -
                  er will ja hineinklicken. Unten das Zurueck.
    nichts da     Ein Schild, das nach drei Sekunden von selbst
                  geht. Kein Zurueck: Ein Knopf fuer etwas, das
                  ohnehin verschwindet, ist ein Knopf zu viel.

WARUM DAS ZURUECK NICHT GANZ ENTFAELLT

Bei einer stehenden Liste braucht es einen sichtbaren Weg
hinaus. Escape allein waere ein Weg, der nur auf einer Taste
liegt - fuer den Benutzer nicht auffindbar. Escape bleibt daneben, wer
schneller weg will, kommt schneller weg.

WARUM DIE KACHEL WIEDERVERWENDET WIRD

assi_telefonbild.Kachel zeichnet schon genau das - Wort, Farbe,
Zusatzzeile, Fokusrahmen. Eine zweite, fast gleiche Kachel waere
eine zweite Wahrheit ueber das Aussehen, und die laufen
irgendwann auseinander.

GELESEN UND UNGELESEN

Ungelesene Nachrichten tragen Blau, gelesene Grau. Die Farbe ist
die Ordnung; im Namen fuer den Screenreader steht das Wort
ungelesen zusaetzlich, denn eine Farbe allein liest NVDA nicht
vor.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from assi_telefonbild import Kachel

try:
    from assi_timerbild import GRAU
except Exception:  # pragma: no cover
    GRAU = "#9aa7b6"

BLAU = "#5aa9e6"


class PostFeld(QWidget):
    """Die Nachrichten als Kacheln."""

    # Kennung und Absender der angeklickten Nachricht.
    gewaehlt = Signal(object, str)

    # Das Feld soll wieder zu.
    zurueck = Signal()

    # Hoechstens so viele Kacheln. Mehr passen nicht ins Feld,
    # und eine Liste, die man rollen muss, ist fuer einen
    # blinden Nutzer keine Liste mehr.
    HOECHSTENS = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding,
                           QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)

        self.spalte = QVBoxLayout(self)
        self.spalte.setContentsMargins(0, 0, 0, 0)
        self.spalte.setSpacing(10)

        self._kacheln = []
        self.erste = None

        # Steht immer im Aufbau, wird aber nur bei echter Post
        # gezeigt. Nie mitgeleert.
        self.knopf_zurueck = Kachel("Zurück", GRAU, False)
        self.knopf_zurueck.setAccessibleName("Zurück")
        self.knopf_zurueck.setAccessibleDescription(
            "Schließt das Postfach.")
        self.knopf_zurueck.clicked.connect(self.zurueck.emit)
        self.spalte.addWidget(self.knopf_zurueck, 0)
        self.knopf_zurueck.hide()

    def keyPressEvent(self, ereignis):
        """Escape schliesst, wie ueberall sonst auch."""
        if ereignis.key() == Qt.Key_Escape:
            self.zurueck.emit()
            return
        super().keyPressEvent(ereignis)

    def _leeren(self):
        """Nimmt die Nachrichtenkacheln weg, nicht das Zurueck."""
        for kachel in self._kacheln:
            self.spalte.removeWidget(kachel)
            kachel.setParent(None)
            kachel.deleteLater()
        self._kacheln = []
        self.erste = None

    def zeigen(self, zeilen):
        """Die Nachrichten als Kacheln.

        zeilen ist eine Liste aus Woerterbuechern mit kennung,
        von, betreff und ungelesen.
        """
        self._leeren()

        gezeigt = list(zeilen)[:self.HOECHSTENS]
        gross = len(gezeigt) == 1

        for stelle, eintrag in enumerate(gezeigt):
            wer = str(eintrag.get("von") or "Unbekannt")
            was = str(eintrag.get("betreff") or "ohne Betreff")
            neu = bool(eintrag.get("ungelesen", True))
            kennung = eintrag.get("kennung")

            kachel = Kachel(wer, BLAU if neu else GRAU, gross)
            kachel.setze_zusatz(was)

            kachel.setAccessibleName(
                "%s, %s%s" % (wer, was,
                              ", ungelesen" if neu else ""))
            kachel.setAccessibleDescription(
                "Liest die Nachricht vor.")

            kachel.clicked.connect(
                lambda _geklickt=False, k=kennung, w=wer:
                self.gewaehlt.emit(k, w))

            # Vor dem Zurueck einsetzen, damit es unten bleibt.
            self.spalte.insertWidget(stelle, kachel, 1)
            self._kacheln.append(kachel)

            if self.erste is None:
                self.erste = kachel

        # Eine stehende Liste braucht einen sichtbaren Ausgang.
        self.knopf_zurueck.show()

        return len(gezeigt)

    def leer_zeigen(self, satz="Keine Post"):
        """Ein Schild, das ohnehin nach drei Sekunden geht.

        Kein Zurueck dabei: ein Knopf fuer etwas, das von selbst
        verschwindet, ist ein Knopf zu viel. Ein leeres Feld
        waere fuer den Benutzer allerdings nicht von einem kaputten zu
        unterscheiden - deshalb ueberhaupt ein Schild.
        """
        self._leeren()
        self.knopf_zurueck.hide()

        kachel = Kachel(satz, GRAU, True)
        kachel.setAccessibleName(satz)
        kachel.setAccessibleDescription("")
        kachel.setFocusPolicy(Qt.NoFocus)

        self.spalte.insertWidget(0, kachel, 1)
        self._kacheln.append(kachel)
        self.erste = None

        return 0
