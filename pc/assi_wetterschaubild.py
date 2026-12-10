"""Assistenz - das Wetter-Schaubild fuer vierzehn Tage.

WARUM EIN EIGENES FENSTER

"Wetter fuer die naechsten vierzehn Tage" ist mehr, als sich in
einem Satz sagen laesst - der Benutzer soll es zusaetzlich sehen koennen:
bildschirmfuellend, in sehr grosser Schrift, mit kraeftigen Farben.
Die gesprochene Kurzfassung nennt nur die Tendenz und auffaellige
Tage; wer alle vierzehn im Einzelnen sehen will, sieht sie hier.

EIN BALKEN FUER HOECH UND TIEF

Ein einzelner Balken je Tag reicht von der Tiefst- bis zur
Hoechsttemperatur und ist entlang seiner Laenge von Blau nach Rot
eingefaerbt - warm oben, kalt unten. Zwei Zahlen daneben nennen
beide Werte noch einmal in Ziffern.

SCHLIESST SICH LEICHT

Ein Klick irgendwo, die Escape-Taste, die Worte schliessen, weg
oder danke, oder von selbst nach zwei Minuten - eine Vollbildanzeige
soll nie zur Falle werden, aus der man nicht mehr herausfindet.
"""

import datetime

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from assi_wetterbild import KALT, WARM, zeichne_symbol, _lage_pruefen

HG = "#050c15"
SCHRIFT = "#f6f9fc"
MATT = "#9fb0c0"
REGEN = "#4aa8ff"

DAUER_MS = 120000

WOCHENTAGE_KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONATE_KURZ = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun",
               "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]


def _datum_kurz(iso):
    try:
        wann = datetime.date.fromisoformat(iso)
    except Exception:
        return ""
    return "%d. %s" % (wann.day, MONATE_KURZ[wann.month - 1])


def _mischfarbe(anteil):
    """Zwischen Kalt und Warm, anteil 0 bis 1."""
    anteil = max(0.0, min(1.0, anteil))
    kalt = QColor(KALT)
    warm = QColor(WARM)
    r = kalt.red() + (warm.red() - kalt.red()) * anteil
    g = kalt.green() + (warm.green() - kalt.green()) * anteil
    b = kalt.blue() + (warm.blue() - kalt.blue()) * anteil
    return QColor(int(r), int(g), int(b))


class WetterSchaubild(QWidget):
    """Vierzehn Tage nebeneinander, bildschirmfuellend."""

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_ShowWithoutActivating, False)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Wetter, vierzehn Tage")

        self._ort = ""
        self._tage = []
        self._freigegeben = True

        self._takt = QTimer(self)
        self._takt.setSingleShot(True)
        self._takt.timeout.connect(self.schliessen)

        self.hide()

    def freigeben(self, an):
        self._freigegeben = bool(an)
        if not self._freigegeben:
            self.hide()

    def ist_offen(self):
        return self.isVisible()

    def zeigen(self, ort, tage):
        if not self._freigegeben:
            return
        self._ort = ort or ""
        self._tage = list(tage or [])[:14]
        if not self._tage:
            return
        try:
            geometrie = QGuiApplication.primaryScreen().geometry()
        except Exception:
            geometrie = self.screen().geometry() if self.screen() else None
        if geometrie is not None:
            self.setGeometry(geometrie)
        self.update()
        self.showFullScreen()
        self.raise_()
        self.setFocus(Qt.OtherFocusReason)
        self._takt.start(DAUER_MS)

    def schliessen(self):
        self._takt.stop()
        self.hide()

    # ------------------------------------------------ Bedienung

    def mousePressEvent(self, _):
        self.schliessen()

    def keyPressEvent(self, ereignis):
        if ereignis.key() == Qt.Key_Escape:
            self.schliessen()
            return
        super().keyPressEvent(ereignis)

    # ------------------------------------------------ Malen

    def paintEvent(self, _):
        if not self._tage:
            return
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing, True)
        breite, hoehe = self.width(), self.height()

        m.setPen(Qt.NoPen)
        m.setBrush(QColor(HG))
        m.drawRect(0, 0, breite, hoehe)

        m.setPen(QColor(SCHRIFT))
        m.setFont(QFont("Segoe UI", max(18, int(hoehe * 0.032)), QFont.Bold))
        titel = "Wetter für die nächsten %d Tage" % len(self._tage)
        if self._ort:
            titel += " in %s" % self._ort
        m.drawText(QRectF(0, hoehe * 0.01, breite, hoehe * 0.06),
                   Qt.AlignCenter, titel)

        hoch_werte = [t["hoch"] for t in self._tage
                     if t.get("hoch") is not None]
        tief_werte = [t["tief"] for t in self._tage
                     if t.get("tief") is not None]
        alle = hoch_werte + tief_werte
        gmin = min(alle) if alle else 0
        gmax = max(alle) if alle else 1
        spanne = max(1, gmax - gmin)

        n = len(self._tage)
        spalte_b = breite / n
        oben = hoehe * 0.10
        balken_oben = hoehe * 0.20
        balken_unten = hoehe * 0.66
        balken_hoehe = balken_unten - balken_oben

        for i, tag in enumerate(self._tage):
            x = i * spalte_b
            mitte = x + spalte_b / 2

            # Wochentag und Datum
            m.setPen(QColor(SCHRIFT))
            m.setFont(QFont("Segoe UI", max(12, int(spalte_b * 0.16)),
                            QFont.Bold))
            m.drawText(QRectF(x, oben, spalte_b, hoehe * 0.035),
                       Qt.AlignCenter, tag.get("kurz") or "")
            m.setFont(QFont("Segoe UI", max(9, int(spalte_b * 0.11))))
            m.setPen(QColor(MATT))
            m.drawText(QRectF(x, oben + hoehe * 0.035, spalte_b,
                              hoehe * 0.03),
                       Qt.AlignCenter, _datum_kurz(tag.get("datum")))

            # Wettersymbol
            zeichne_symbol(m, mitte, oben + hoehe * 0.10,
                          min(spalte_b, hoehe * 0.05) * 0.8,
                          _lage_pruefen(tag.get("lage"), tag.get("regen")))

            hoch = tag.get("hoch")
            tief = tag.get("tief")
            if hoch is not None and tief is not None:
                y_hoch = balken_unten - (hoch - gmin) / spanne * balken_hoehe
                y_tief = balken_unten - (tief - gmin) / spanne * balken_hoehe
                y_hoch = min(y_hoch, y_tief - 4)

                balken_breite = max(10, spalte_b * 0.32)
                bx = mitte - balken_breite / 2
                gradient = QLinearGradient(0, y_hoch, 0, y_tief)
                gradient.setColorAt(0, _mischfarbe(
                    (hoch - gmin) / spanne))
                gradient.setColorAt(1, _mischfarbe(
                    (tief - gmin) / spanne))
                m.setPen(Qt.NoPen)
                m.setBrush(gradient)
                m.drawRoundedRect(
                    QRectF(bx, y_hoch, balken_breite, y_tief - y_hoch),
                    balken_breite * 0.3, balken_breite * 0.3)

                m.setFont(QFont("Segoe UI", max(14, int(spalte_b * 0.20)),
                                QFont.Bold))
                m.setPen(QColor(_mischfarbe((hoch - gmin) / spanne)))
                m.drawText(QRectF(x, y_hoch - hoehe * 0.045, spalte_b,
                                  hoehe * 0.04),
                           Qt.AlignCenter, "%d°" % hoch)
                m.setPen(QColor(_mischfarbe((tief - gmin) / spanne)))
                m.drawText(QRectF(x, y_tief + hoehe * 0.006, spalte_b,
                                  hoehe * 0.04),
                           Qt.AlignCenter, "%d°" % tief)

            # Regenwahrscheinlichkeit als eigener blauer Balken
            regen = tag.get("regen") or 0
            regen_oben = hoehe * 0.80
            regen_hoehe_voll = hoehe * 0.12
            regen_hoehe = regen_hoehe_voll * (regen / 100.0)
            balken_breite = max(10, spalte_b * 0.32)
            bx = mitte - balken_breite / 2
            m.setPen(Qt.NoPen)
            m.setBrush(QColor(30, 44, 60))
            m.drawRect(QRectF(bx, regen_oben, balken_breite,
                              regen_hoehe_voll))
            m.setBrush(QColor(REGEN))
            m.drawRect(QRectF(bx, regen_oben + regen_hoehe_voll - regen_hoehe,
                              balken_breite, regen_hoehe))
            m.setPen(QColor(REGEN))
            m.setFont(QFont("Segoe UI", max(10, int(spalte_b * 0.13)),
                            QFont.Bold))
            m.drawText(QRectF(x, regen_oben + regen_hoehe_voll + 4,
                              spalte_b, hoehe * 0.03),
                       Qt.AlignCenter, "%d %%" % regen)

        m.setPen(QColor(MATT))
        m.setFont(QFont("Segoe UI", max(11, int(hoehe * 0.018))))
        m.drawText(QRectF(0, hoehe * 0.94, breite, hoehe * 0.05),
                   Qt.AlignCenter,
                   "Ein Klick, Escape, »schließen« oder "
                   "»weg« beendet die Anzeige.")
