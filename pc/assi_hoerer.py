"""Assistenz - das Hoerer-Symbol und die Farben des Auflegen-Knopfes.

WARUM

Der Auflegen-Knopf ist der wichtigste Knopf im ganzen Programm: Wer
gewaehlt hat und wieder auflegen will, muss ihn sofort sehen. Deshalb
hat er eine eigene Farbe - dunkles Rot mit weisser Schrift, Kontrast
mehr als 7 zu 1 - und ein Symbol, das ohne Lesen verstanden wird: ein
aufgelegter Hoerer.

Diese Datei hat nur Qt-Grafik und keine weiteren Abhaengigkeiten: Sie
laeuft auch im Hilfsprozess (assi_rand_prozess).

Fehler beim Zeichnen werden mit dem Modul logging protokolliert und
lassen den Knopf ohne Symbol zurueck - nie ohne Knopf.
"""

import logging

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen

_log = logging.getLogger("assistenz.hoerer")

ROT_AUFLEGEN = "#a8201a"
SCHRIFT_AUFLEGEN = "#ffffff"


def hoerer_zeichnen(maler, feld, farbe=SCHRIFT_AUFLEGEN):
    """Zeichnet einen aufgelegten Hoerer in das Rechteck feld (QRectF):
    ein flacher, nach oben gewoelbter Koerper, dessen beide Enden
    schraeg nach unten zeigen - wie das Zeichen fuer Auflegen."""
    try:
        feld = QRectF(feld)
        seite = min(feld.width(), feld.height())
        if seite < 8:
            return
        mitte = feld.center()
        maler.save()
        try:
            maler.setRenderHint(maler.RenderHint.Antialiasing, True)
            farbe = QColor(farbe)
            maler.setPen(Qt.NoPen)
            maler.setBrush(farbe)

            def punkt(x, y):
                return QPointF(mitte.x() + x * seite,
                               mitte.y() + (y - 0.06) * seite)

            # Koerper: ein gewoelbtes Band, aussen und innen als Kurve.
            band = QPainterPath()
            band.moveTo(punkt(-0.46, 0.08))
            band.quadTo(punkt(0.0, -0.42), punkt(0.46, 0.08))
            band.lineTo(punkt(0.34, 0.20))
            band.quadTo(punkt(0.0, -0.14), punkt(-0.34, 0.20))
            band.closeSubpath()
            maler.drawPath(band)
            # Die beiden Enden: breite Muscheln, schraeg nach unten.
            for vorzeichen in (-1, 1):
                maler.save()
                maler.translate(punkt(vorzeichen * 0.38, 0.18))
                maler.rotate(vorzeichen * -28)
                maler.drawRoundedRect(
                    QRectF(-0.17 * seite, -0.11 * seite,
                           0.34 * seite, 0.30 * seite),
                    0.08 * seite, 0.08 * seite)
                maler.restore()
        finally:
            maler.restore()
    except Exception as fehler:
        _log.warning("Hoerer-Symbol: %s", type(fehler).__name__)
