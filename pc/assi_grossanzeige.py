"""Assistenz - die grosse Anzeige fuer Timer und Anruf.

WARUM

Seit dem Taskleistensymbol bleibt das Hauptfenster im Alltag
verborgen. Ein laufender Timer oder ein eingehender Anruf ist aber
eine Information, die auffallen muss, nicht eine, die man suchen muss.

BEDIENBAR

Die Tafel laesst sich mit der Maus verschieben (an beliebiger Stelle
ziehen), die Position wird gemerkt. Drei Bedienwege, alle gleich
wirksam, nie ein Weg, der den Timer beendet:
  - "Kleiner" / "Groesser" (Knopf oder Strg+Minus / Strg+Plus):
    klein ist etwa ein Viertel der Flaeche, bevorzugt in einer Ecke.
  - "Ausblenden" (Knopf X oder Escape): die Tafel verschwindet, der
    Timer laeuft weiter.
Ausgeblendet bleibt sie fuer dieses Ereignis, bis sie "dringend"
gezeigt wird (letzte Minute, Ablauf/Alarm) oder per Sprache
("zeig den Timer") zurueckgeholt wird.

VORDERGRUND

Nur dringend (letzte Minute, Alarm) liegt die Tafel ueber fremden
Fenstern; sonst ist sie ein normales Fenster.

VERSCHWINDET VON SELBST

Ist kein Timer mehr faellig und kein Anruf mehr aktiv, verbirgt
sich die Tafel spaetestens einen Takt spaeter von selbst. Faellt der
Takt aus, verbirgt sie eine Sicherheitsfrist von fuenf Sekunden nach
dem letzten Zeigen.
"""

import logging

from PySide6.QtCore import QPoint, QTimer, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QGuiApplication,
                           QPainter)
from PySide6.QtWidgets import QPushButton, QWidget

LOG = logging.getLogger("assi.grossanzeige")

HINTERGRUND = QColor(10, 15, 20, 225)
SCHRIFT = "#f2f6fa"
SICHERHEITSFRIST = 5000     # Millisekunden nach dem letzten Zeigen
KOPF = 0.26                 # Anteil der Hoehe fuer die Knopfleiste

KNOPF_STIL = (
    "QPushButton { background: #2b3a4a; color: #ffffff; "
    "border: 0.15em solid #8fb8e0; border-radius: 0.4em; "
    "font-weight: bold; padding: 0.1em 0.6em; }"
    "QPushButton:hover { background: #3d5873; }"
    "QPushButton:focus { border-color: #ffd166; }")


class GrossAnzeige(QWidget):
    """Halbtransparente Tafel, verschiebbar, verkleinerbar,
    ausblendbar."""

    ausgeblendet_signal = Signal()

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Grosse Anzeige")
        self.setCursor(Qt.SizeAllCursor)

        self._text = ""
        self._schluessel = ""
        self._weggeklickt = ""
        self._freigegeben = True
        self._dringend = False
        self._klein = False
        self._pos = {False: None, True: None}
        self._zug = None
        self._merken = False

        self.knopf_groesse = self._knopf(
            "Kleiner", "Anzeige kleiner machen", self.groesse_umschalten)
        self.knopf_aus = self._knopf(
            "X  Ausblenden",
            "Anzeige ausblenden. Der Timer laeuft weiter.",
            self.schliessen)

        self._frist = QTimer(self)
        self._frist.setSingleShot(True)
        self._frist.setInterval(SICHERHEITSFRIST)
        self._frist.timeout.connect(self.verbergen)
        self._speicher = QTimer(self)
        self._speicher.setSingleShot(True)
        self._speicher.setInterval(600)
        self._speicher.timeout.connect(self._position_speichern)
        self._gemerktes_laden()
        self.hide()

    # ------------------------------------------------ Aufbau

    def _knopf(self, text, beschreibung, aktion):
        knopf = QPushButton(text, self)
        knopf.setAccessibleName(text.replace("X  ", ""))
        knopf.setAccessibleDescription(beschreibung)
        knopf.setToolTip(beschreibung)
        knopf.setStyleSheet(KNOPF_STIL)
        knopf.setFocusPolicy(Qt.StrongFocus)
        knopf.setCursor(Qt.PointingHandCursor)
        knopf.clicked.connect(aktion)
        return knopf

    def _gemerktes_laden(self):
        try:
            import assi_einstellungen as E
            klein, gross, kleinpos = E.grossanzeige_gemerkt()
            self._klein = klein
            self._pos = {False: gross, True: kleinpos}
        except Exception as fehler:
            LOG.error("Gemerktes laden: %s", fehler)
        self._knopftext()

    def _position_speichern(self):
        try:
            import assi_einstellungen as E
            p = self._pos[self._klein]
            E.setze_rueckmeldung(**{
                "grossanzeige_pos_klein" if self._klein
                else "grossanzeige_pos_gross":
                    list(p) if p else None})
        except Exception as fehler:
            LOG.error("Position speichern: %s", fehler)

    def _groesse_speichern(self):
        try:
            import assi_einstellungen as E
            E.setze_rueckmeldung(grossanzeige_klein=self._klein)
        except Exception as fehler:
            LOG.error("Groesse speichern: %s", fehler)

    def _knopftext(self):
        text = "Groesser" if self._klein else "Kleiner"
        self.knopf_groesse.setText(text)
        self.knopf_groesse.setAccessibleName(text)
        beschr = ("Anzeige groesser machen" if self._klein
                  else "Anzeige kleiner machen")
        self.knopf_groesse.setAccessibleDescription(beschr)
        self.knopf_groesse.setToolTip(beschr)

    # ------------------------------------------------ Zeigen

    def freigeben(self, an):
        self._freigegeben = bool(an)
        if not self._freigegeben:
            self.verbergen()

    def ist_klein(self):
        return self._klein

    def ist_dringend(self):
        return self._dringend

    def zeigen(self, text, schluessel="", dringend=False):
        if not self._freigegeben:
            return
        if schluessel and schluessel == self._weggeklickt:
            if not dringend:
                return
            # Letzte Minute / Alarm: kommt trotz Ausblenden zurueck.
            self._weggeklickt = ""
        self._text = text or ""
        self._schluessel = schluessel
        self._vordergrund(bool(dringend))
        self._geometrie_setzen()
        self.update()
        self._frist.start()
        if not self.isVisible():
            self.show()

    def einblenden(self):
        """Holt eine ausgeblendete Tafel zurueck ("zeig den Timer").
        Sie erscheint beim naechsten Takt."""
        self._weggeklickt = ""

    def _vordergrund(self, dringend):
        if dringend == self._dringend:
            return
        self._dringend = dringend
        sichtbar = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, dringend)
        if sichtbar:
            self.show()

    def verbergen(self):
        self._frist.stop()
        self._text = ""
        if not self._schluessel or not self.isVisible():
            self._weggeklickt = ""
        self._schluessel = ""
        self.hide()

    def schliessen(self):
        """Ausblenden (Knopf, Escape). True, wenn die Tafel stand.
        Der Timer laeuft weiter."""
        if not self.isVisible():
            return False
        self._weggeklickt = self._schluessel
        self._frist.stop()
        self._text = ""
        self.hide()
        self.ausgeblendet_signal.emit()
        return True

    def groesse_umschalten(self):
        self.groesse_setzen(not self._klein)

    def groesse_setzen(self, klein):
        klein = bool(klein)
        if klein == self._klein:
            return
        self._klein = klein
        self._knopftext()
        self._geometrie_setzen()
        self.update()
        self._groesse_speichern()

    # ------------------------------------------------ Geometrie

    def _bildschirm(self):
        try:
            return QGuiApplication.primaryScreen().availableGeometry()
        except Exception:
            return None

    def _geometrie_setzen(self):
        feld = self._bildschirm()
        if feld is None:
            return
        breite = max(420, int(feld.width() * 0.36))
        if self._klein:
            breite = max(280, breite // 2)
        hoehe = int(breite * 0.40)
        pos = self._pos[self._klein]
        if pos is None:
            if self._klein:
                x = feld.x() + feld.width() - breite - 20
                y = feld.y() + feld.height() - hoehe - 20
            else:
                x = feld.x() + (feld.width() - breite) // 2
                y = feld.y() + (feld.height() - hoehe) // 2
        else:
            x, y = pos
        # Immer ganz auf dem Bildschirm.
        x = max(feld.x(), min(x, feld.x() + feld.width() - breite))
        y = max(feld.y(), min(y, feld.y() + feld.height() - hoehe))
        self.setGeometry(x, y, breite, hoehe)
        self._knoepfe_anordnen()

    def _knoepfe_anordnen(self):
        kopf = int(self.height() * KOPF)
        rand = max(4, int(kopf * 0.12))
        hoehe = kopf - rand
        schrift = QFont("Segoe UI")
        schrift.setBold(True)
        schrift.setPixelSize(max(10, int(hoehe * 0.5)))
        for knopf in (self.knopf_groesse, self.knopf_aus):
            knopf.setFont(schrift)
        breite_a = int(self.width() * 0.46)
        breite_g = int(self.width() * 0.34)
        self.knopf_aus.setGeometry(
            self.width() - breite_a - rand, rand, breite_a, hoehe)
        self.knopf_groesse.setGeometry(
            self.width() - breite_a - 2 * rand - breite_g, rand,
            breite_g, hoehe)
        # Einheit "em" im Stil richtet sich nach der Schrift.

    # ------------------------------------------------ Maus, Tastatur

    def mousePressEvent(self, ereignis):
        if ereignis.button() == Qt.LeftButton:
            self._zug = (ereignis.globalPosition().toPoint()
                         - self.frameGeometry().topLeft())
            self._system_zug = False
            try:
                handle = self.windowHandle()
                if handle is not None and QGuiApplication.platformName() \
                        in ("wayland", "wayland-egl"):
                    self._system_zug = bool(handle.startSystemMove())
            except Exception:
                self._system_zug = False
        self.setFocus()

    def mouseMoveEvent(self, ereignis):
        if self._zug is not None and not getattr(self, "_system_zug", False):
            self.move(ereignis.globalPosition().toPoint() - self._zug)

    def mouseReleaseEvent(self, ereignis):
        if self._zug is not None:
            self._zug = None
            self._merke_position()

    def moveEvent(self, ereignis):
        super().moveEvent(ereignis)
        if getattr(self, "_system_zug", False) and self.isVisible():
            self._merke_position()

    def _merke_position(self):
        if not self.isVisible():
            return
        p = self.pos()
        self._pos[self._klein] = (p.x(), p.y())
        self._speicher.start()

    def keyPressEvent(self, ereignis):
        taste = ereignis.key()
        strg = bool(ereignis.modifiers() & Qt.ControlModifier)
        if taste == Qt.Key_Escape:
            self.schliessen()
        elif strg and taste in (Qt.Key_Minus, Qt.Key_Underscore):
            self.groesse_setzen(True)
        elif strg and taste in (Qt.Key_Plus, Qt.Key_Equal):
            self.groesse_setzen(False)
        else:
            super().keyPressEvent(ereignis)

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        self._knoepfe_anordnen()

    # ------------------------------------------------ Zeichnen

    def paintEvent(self, _):
        if not self._text:
            return
        maler = QPainter(self)
        maler.setRenderHint(QPainter.Antialiasing, True)
        maler.setPen(Qt.NoPen)
        maler.setBrush(HINTERGRUND)
        radius = min(self.width(), self.height()) * 0.12
        maler.drawRoundedRect(self.rect(), radius, radius)

        maler.setPen(QColor(SCHRIFT))
        kopf = int(self.height() * KOPF)
        flaeche = self.rect().adjusted(0, kopf, 0, -int(kopf * 0.2))
        zeilen = self._text.split("\n")
        schrift = max(10, int(flaeche.height() * 0.42
                              / max(1.0, len(zeilen) / 2.0)))
        font = QFont("Segoe UI")
        font.setBold(True)
        font.setPixelSize(schrift)
        erlaubt = self.width() * 0.88
        while schrift > 10 and max(
                QFontMetrics(font).horizontalAdvance(z) for z in zeilen
        ) > erlaubt:
            schrift -= 1
            font.setPixelSize(schrift)
        maler.setFont(font)
        maler.drawText(flaeche, Qt.AlignCenter, self._text)
