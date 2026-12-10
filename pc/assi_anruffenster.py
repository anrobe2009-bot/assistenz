"""Kompaktes, verschiebbares Fenster für Telefon und Notrufkette."""

from time import monotonic

from PySide6.QtCore import QPoint, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QLabel, QPushButton, QHBoxLayout, QVBoxLayout, QWidget

from assi_hoerer import ROT_AUFLEGEN, SCHRIFT_AUFLEGEN, hoerer_zeichnen


class AnrufFenster(QWidget):
    geklickt = Signal(str)

    def __init__(self, einstellungen=None):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint |
                         Qt.CustomizeWindowHint | Qt.WindowTitleHint)
        self._einstellungen = (einstellungen if einstellungen is not None
                               else QSettings("Assistenz", "Anruffenster"))
        self.setWindowTitle("Anruf")
        self.setAccessibleName("Anruf")
        self.setStyleSheet("QWidget { background: #11161d; color: white; }")
        self.setFixedWidth(360)

        layout = QVBoxLayout(self)
        self._notruf = QLabel("Notrufkette läuft")
        self._notruf.setStyleSheet(
            "background: #ffe050; color: #11161d; font: bold 20px; padding: 6px")
        self._notruf.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._notruf)
        self._name = QLabel()
        self._name.setTextFormat(Qt.PlainText)
        self._name.setWordWrap(True)
        self._name.setStyleSheet("font: bold 20px")
        layout.addWidget(self._name)
        self._status = QLabel()
        self._status.setTextFormat(Qt.PlainText)
        self._status.setStyleSheet("font: 16px")
        layout.addWidget(self._status)

        tasten = QHBoxLayout()
        layout.addLayout(tasten)
        self.annehmen = self._knopf("Annehmen", "annehmen", "#56dc82", "#11161d", 36)
        self.auflegen = self._knopf("Auflegen", "auflegen", ROT_AUFLEGEN,
                                    SCHRIFT_AUFLEGEN, 10)
        self.auflegen.setAccessibleDescription("Anruf beenden. Escape.")
        tasten.addWidget(self.annehmen)
        tasten.addWidget(self.auflegen)
        self.abbrechen = self._knopf("Abbrechen", "abbrechen", "#ffe050", "#11161d", 8)
        self.abbrechen.setMinimumHeight(44)
        layout.addWidget(self.abbrechen)

        self._beginn = None
        self._zustand = ""
        self._takt = QTimer(self, interval=500)
        self._takt.timeout.connect(self._dauer_anzeigen)

    def _knopf(self, text, aktion, hue, schrift, radius):
        knopf = QPushButton(text)
        knopf.setAccessibleName(text)
        knopf.setMinimumHeight(78)
        knopf.setStyleSheet(
            f"QPushButton {{ background: {hue}; color: {schrift}; "
            f"border: 3px solid {hue}; border-radius: {radius}px; font: bold 18px; }}"
            "QPushButton:focus { border-color: white; }"
            "QPushButton:pressed { border-color: #11161d; }")
        knopf.clicked.connect(lambda: self.geklickt.emit(aktion))
        if aktion != "abbrechen":
            bild = QPixmap(36, 36)
            bild.fill(Qt.transparent)
            with QPainter(bild) as maler:
                if aktion == "annehmen":
                    maler.translate(18, 18)
                    maler.rotate(135)
                    maler.translate(-18, -18)
                hoerer_zeichnen(maler, QRectF(0, 0, 36, 36), schrift)
            knopf.setIcon(QIcon(bild))
            knopf.setIconSize(QSize(36, 36))
        return knopf

    def anzeigen(self, daten, bildschirm=None):
        war_sichtbar = self.isVisible()
        annehmen_fokussiert = self.annehmen.hasFocus()
        eingehend = daten["art"] == "eingehend"
        notruf = daten.get("notruf", False)
        self._name.setText(daten["name"])
        if eingehend:
            self.annehmen.setAccessibleDescription(
                f"Anruf von {daten['name']} annehmen. Eingabetaste.")
        self._zustand = daten["zustand"]
        self._beginn = daten.get("beginn")
        self._dauer_anzeigen()
        if self._beginn is None:
            self._takt.stop()
        else:
            self._takt.start()
        self._notruf.setVisible(notruf)
        self.abbrechen.setVisible(notruf)
        self.annehmen.setVisible(eingehend)
        self.setFixedHeight(self.sizeHint().height())

        position = (self.pos() if war_sichtbar else
                    self._einstellungen.value("position", type=QPoint))
        schirm = QGuiApplication.screenAt(position) if position is not None else None
        flaeche = (schirm.availableGeometry() if schirm else bildschirm
                   or QGuiApplication.primaryScreen().availableGeometry())
        rechts = flaeche.right() - self.width() - 8
        unten = flaeche.bottom() - self.height() - 32
        if not war_sichtbar or not flaeche.contains(self.frameGeometry()):
            ziel = position if schirm else QPoint(rechts - 8, unten - 16)
            self.move(max(flaeche.left(), min(ziel.x(), rechts)),
                      max(flaeche.top(), min(ziel.y(), unten)))
        if not war_sichtbar:
            self.show()
            self.activateWindow()
            (self.annehmen if eingehend else self.auflegen).setFocus()
        elif annehmen_fokussiert and not eingehend:
            self.auflegen.setFocus()

    def _dauer_anzeigen(self):
        text = self._zustand
        if self._beginn is not None:
            sekunden = max(0, int(monotonic() - self._beginn))
            minuten, sekunden = divmod(sekunden, 60)
            text += f"  ·  {minuten:02d}:{sekunden:02d}"
        if self._status.text() != text:
            self._status.setText(text)
            self._status.setAccessibleName(text)

    def hideEvent(self, ereignis):
        self._takt.stop()
        if not ereignis.spontaneous():
            self._einstellungen.setValue("position", self.pos())
        super().hideEvent(ereignis)

    def closeEvent(self, ereignis):
        ereignis.ignore()
        self.geklickt.emit("auflegen")

    def keyPressEvent(self, ereignis):
        taste = ereignis.key()
        if taste in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
            if not ereignis.isAutoRepeat():
                if taste == Qt.Key_Escape:
                    self.geklickt.emit("auflegen")
                elif self.annehmen.isVisible():
                    self.geklickt.emit("annehmen")
            ereignis.accept()
            return
        super().keyPressEvent(ereignis)
