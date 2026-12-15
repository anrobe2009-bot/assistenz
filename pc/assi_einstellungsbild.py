"""Assistenz - die Einstellungen als Seitenleiste mit Inhalt.

VORBILD: DIE GNOME-SYSTEMEINSTELLUNGEN

Der Benutzer konnte auf der dunklen Menueseite (Block 349) die Eintraege
nicht voneinander abgrenzen: dunkel auf dunkel. Jetzt ist es hell und
geteilt: Links die Leiste mit den Kategorien, rechts sofort der Inhalt
der gewaehlten Kategorie. Keine Seite, die erst aufgeht.

DIE LEISTE

Jeder Eintrag ist eine eigene Flaeche mit Abstand zum naechsten,
abgerundeten Ecken, einer Randlinie (Pixel mal Faktor) und links einem
Balken in der Kategoriefarbe. Der gewaehlte Eintrag ist deutlich
anders: kraeftig in der Kategoriefarbe gefuellt, Name fett, weisse
Schrift. Der Fokusrahmen ist immer sichtbar (mindestens 3 Pixel mal
Faktor) und liegt ausserhalb der Flaeche, im Abstand zwischen den
Eintraegen. Farbe ist nie der einzige Traeger: Name, Fettdruck und
Rahmen bleiben.

BEDIENUNG

Pfeil hoch und runter waehlen die Kategorie, der Inhalt wechselt sofort
mit, der Name wird angesagt. Tab springt in den Inhalt, Umschalt+Tab
zurueck in die Leiste (nur der gewaehlte Eintrag ist ein Tabstopp).
Escape in der Leiste schliesst die Einstellungen. Beim Oeffnen ist die
zuletzt gewaehlte Kategorie gewaehlt.

SCHMALES FENSTER

Unter 720 mal Faktor Breite ist die Leiste die ganze Ansicht (eine
Liste mit Name und Satz); Eingabe oeffnet den Inhalt, Zurueck und Escape
gehen zur Liste. Die Auswahl bleibt beim Groesser- und Kleinerziehen
erhalten. (Die Fenster-Mindestbreite des Hauptfensters liegt darueber;
der schmale Modus greift, wenn die Flaeche schmaler als das ist, etwa in
einem schmalen Einbau oder im Test.)

KEINE BILDER, KEINE FESTEN FARBEN

Nur klare Flaechen. Alle Farben aus dem Schema der gewaehlten
Darstellung (assi_farben: Hell, Dunkel, Hoher Kontrast), alle Groessen
aus dem Faktor des Fensters (assi_masstab).
"""

import logging

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QLabel, QScrollArea,
                               QWidget)

import assi_bereiche as BEREICHE
import assi_farben as FARBEN
import assi_kategorien as KATEGORIEN
import assi_masstab as MASS
from assi_version import SCHILD

_log = logging.getLogger("assistenz.einstellungsbild")

# Farben und Kategorien kommen aus der Datenliste; der alte Name
# EFARBEN bleibt fuer Altcode (Farben der dunklen Darstellung).
EFARBEN = FARBEN.SCHEMEN["dunkel"]["kategorien"]
BEREICHE.FARBEN.update(EFARBEN)

# Fuer Altcode und Tests: Schluessel, Name, Beschreibung, bereit.
EPLAETZE = [(k["schluessel"], k["name"], k["satz"], k["bereit"])
            for k in KATEGORIEN.KATEGORIEN]

# Breite in Einheiten des Faktors, unter der die Leiste die ganze
# Ansicht wird.
SCHMAL_BASIS = 720.0
LEISTE_ANTEIL = 0.30

# Grundmasse bei Faktor 1,0, in Pixeln.
RAND = 24
LUECKE = 3
BALKEN = 10
INNEN = 9
ECKE = 8
NAME_PX = 22
SATZ_PX = 16


def sch():
    return FARBEN.schema()


class Zurueck(QAbstractButton):
    """Der Weg aus den Einstellungen zurueck zum Dashboard: ein Pfeil
    nach links oben rechts (eine Silhouette ist bei wenig Sehkraft
    erkennbar, ein Wort in dieser Groesse nicht). Seine Groesse folgt
    dem Faktor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Zurück")
        self.setAccessibleDescription(
            "Schließt die Einstellungen und zeigt wieder das "
            "Dashboard.")
        self.faktor = 1.0
        self.setze_faktor(1.0)

    def keyPressEvent(self, ereignis):
        """Eingabe loest wie die Leertaste aus (Tastaturbedienung)."""
        if (ereignis.key() in (Qt.Key_Return, Qt.Key_Enter)
                and self.isEnabled()):
            self.click()
            return
        super().keyPressEvent(ereignis)

    def setze_faktor(self, faktor):
        self.faktor = max(0.5, float(faktor))
        seite = MASS.px(48, self.faktor)
        self.setFixedSize(seite, seite)
        self.update()

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        farben = sch()
        seite = min(self.width(), self.height())
        mitte_y = self.height() / 2.0

        stift = QPen(QColor(farben["text"]))
        stift.setWidthF(max(2.0, seite * 0.09))
        stift.setCapStyle(Qt.RoundCap)
        stift.setJoinStyle(Qt.RoundJoin)
        m.setPen(stift)
        m.setBrush(Qt.NoBrush)
        links = seite * 0.26
        rechts = seite * 0.78
        weite = seite * 0.22
        m.drawLine(rechts, mitte_y, links, mitte_y)
        m.drawLine(links, mitte_y, links + weite, mitte_y - weite)
        m.drawLine(links, mitte_y, links + weite, mitte_y + weite)

        if self.hasFocus():
            fokus = QPen(QColor(farben["fokus"]))
            fokus.setWidth(max(3, int(farben["fokus_dicke"] * self.faktor)))
            m.setPen(fokus)
            halb = fokus.width() / 2.0
            m.drawRect(QRectF(halb, halb, self.width() - fokus.width(),
                              self.height() - fokus.width()))


class Eintrag(BEREICHE.Bereich):
    """Ein Eintrag der Leiste: eigene Flaeche mit Randlinie, Balken in
    der Kategoriefarbe, Name und (wenn Platz ist) ein kurzer Satz.

    Erbt von Bereich das Halten-zum-Vorlesen, die Freigabe und die
    Namen fuer die Sprachausgabe. Gezeichnet wird selbst; die Hoehe kommt
    aus Schrift und Umbruch (hoehe_fuer), nie aus einer Zahl."""

    # Pfeiltasten: Schluessel, dx, dy
    taste = Signal(str, int, int)

    def __init__(self, schluessel, wort, beschreibung, bereit=True,
                 parent=None):
        super().__init__(schluessel, wort, beschreibung, bereit, parent)
        self.satz = beschreibung
        self.grund = ""
        self.aktiv = False
        self.mit_satz = False
        # Nur der gewaehlte Eintrag ist ein Tabstopp (gleitender
        # Tabindex); die Regie setzt es je nach Auswahl.
        self.setFocusPolicy(Qt.NoFocus)
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)

    # --- Farben

    def kategorie_farbe(self):
        return FARBEN.kategoriefarbe(self.schluessel)

    # --- Masse

    def _schriften(self):
        f = max(0.5, float(self.faktor))
        name = QFont("Segoe UI")
        name.setPixelSize(MASS.px(NAME_PX, f))
        name.setBold(True)       # Breite des fetten Namens ist die noetige
        satz = QFont("Segoe UI")
        satz.setPixelSize(MASS.px(SATZ_PX, f))
        return name, satz

    def _rand(self):
        """Dicke des Fokusrahmens: der Eintrag haelt diesen Rand frei,
        damit der Rahmen im Zwischenraum Platz hat."""
        f = max(0.5, float(self.faktor))
        return max(3, int(sch()["fokus_dicke"] * f))

    def _text_breite(self, breite):
        f = max(0.5, float(self.faktor))
        return max(1, int(breite) - 2 * self._rand() - MASS.px(BALKEN, f)
                   - 2 * MASS.px(INNEN, f))

    def _satz_text(self):
        if self.bereit or not self.grund:
            return self.satz
        return "%s %s" % (self.satz, self.grund)

    def hoehe_fuer(self, breite):
        """Noetige Hoehe bei dieser Breite: Name plus (falls sichtbar)
        Satz, jeweils umbrochen, Polster und Fokusrand."""
        f = max(0.5, float(self.faktor))
        name_f, satz_f = self._schriften()
        tb = self._text_breite(breite)
        fm_n, fm_s = QFontMetrics(name_f), QFontMetrics(satz_f)
        name_h = fm_n.boundingRect(
            QRect(0, 0, tb, 100000),
            Qt.TextWordWrap | Qt.AlignLeft, self.wort).height()
        satz_h = 0
        if self.mit_satz:
            satz_h = MASS.px(4, f) + fm_s.boundingRect(
                QRect(0, 0, tb, 100000),
                Qt.TextWordWrap | Qt.AlignLeft,
                self._satz_text()).height()
        return (name_h + satz_h + 2 * MASS.px(INNEN, f)
                + 2 * self._rand())

    def breite_fuer_name(self):
        """Breite, die der Name ohne Umbruch braucht, samt Polster."""
        f = max(0.5, float(self.faktor))
        name_f, _s = self._schriften()
        return (QFontMetrics(name_f).horizontalAdvance(self.wort)
                + 2 * self._rand() + MASS.px(BALKEN, f)
                + 2 * MASS.px(INNEN, f))

    def text_passt(self):
        """(ok, Grund) fuer den Layout-Pruefer: Der Text muss in der
        tatsaechlichen Hoehe Platz haben, und kein Wort darf breiter sein
        als die Textspalte."""
        name_f, satz_f = self._schriften()
        tb = self._text_breite(self.width())
        texte = [(self.wort, name_f)]
        if self.mit_satz:
            texte.append((self._satz_text(), satz_f))
        for text, schrift in texte:
            fm = QFontMetrics(schrift)
            laengstes = max([fm.horizontalAdvance(w)
                             for w in text.split()] or [0])
            if laengstes > tb:
                return False, ("ein Wort ist breiter als der Eintrag "
                               "(%d von %d)" % (laengstes, tb))
        noetig = self.hoehe_fuer(self.width())
        if self.height() < noetig - 1:
            return False, ("Eintrag zu niedrig: %d, noetig %d"
                           % (self.height(), noetig))
        return True, ""

    # --- Zeichnen

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.Antialiasing)
        farben = sch()
        f = max(0.5, float(self.faktor))
        rand = self._rand()
        feld = QRectF(rand, rand, self.width() - 2 * rand,
                      self.height() - 2 * rand)
        radius = MASS.px(ECKE, f)
        kategorie = QColor(self.kategorie_farbe())
        if not self.bereit:
            kategorie.setAlpha(120)

        # Flaeche: gewaehlt kraeftig in der Kategoriefarbe, sonst die
        # Eintragsflaeche.
        flaeche = kategorie if self.aktiv else QColor(farben["eintrag"])
        linie = QPen(QColor(farben["rand"]))
        linie.setWidth(max(1, int(farben["linie"] * f)))
        m.setPen(linie)
        m.setBrush(flaeche)
        halb = linie.width() / 2.0
        m.drawRoundedRect(feld.adjusted(halb, halb, -halb, -halb),
                          radius, radius)

        # Balken links in der Kategoriefarbe (gewaehlt: in der
        # Schriftfarbe, damit er sich von der gleichfarbigen Flaeche
        # abhebt).
        balken = MASS.px(BALKEN, f)
        m.save()
        pfad_clip = QRectF(feld)
        m.setClipRect(pfad_clip)
        m.setPen(Qt.NoPen)
        m.setBrush(QColor(farben["gewaehlt_text"]) if self.aktiv
                   else kategorie)
        m.drawRect(QRectF(feld.x(), feld.y(), balken, feld.height()))
        m.restore()

        # Text
        name_f, satz_f = self._schriften()
        # Der gewaehlte Eintrag hat den fetten Namen; gemessen wird
        # immer mit der fetten Schrift, damit nichts umbricht, wenn die
        # Auswahl wandert.
        name_f.setBold(bool(self.aktiv))
        innen = MASS.px(INNEN, f)
        tb = self._text_breite(self.width())
        links = int(feld.x()) + balken + innen
        oben = int(feld.y()) + innen
        name_h = QFontMetrics(self._schriften()[0]).boundingRect(
            QRect(0, 0, tb, 100000),
            Qt.TextWordWrap | Qt.AlignLeft, self.wort).height()
        name_farbe = (farben["gewaehlt_text"] if self.aktiv
                      else (farben["text"] if self.bereit
                            else farben["aus"]))
        m.setFont(name_f)
        m.setPen(QColor(name_farbe))
        m.drawText(QRect(links, oben, tb, name_h),
                   Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop,
                   self.wort)
        if self.mit_satz:
            m.setFont(satz_f)
            m.setPen(QColor(farben["gewaehlt_text"] if self.aktiv
                            else (farben["text_leise"] if self.bereit
                                  else farben["aus"])))
            y2 = oben + name_h + MASS.px(4, f)
            m.drawText(QRect(links, y2, tb,
                             max(1, int(feld.bottom()) - y2)),
                       Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop,
                       self._satz_text())

        # Fokus: immer sichtbar, ausserhalb der Flaeche im Freiraum.
        if self.hasFocus():
            fokus = QPen(QColor(farben["fokus"]))
            fokus.setWidth(rand)
            m.setPen(fokus)
            m.setBrush(Qt.NoBrush)
            h2 = rand / 2.0
            m.drawRoundedRect(
                QRectF(h2, h2, self.width() - rand,
                       self.height() - rand), radius + h2, radius + h2)

    # --- Bedienung

    def keyPressEvent(self, ereignis):
        taste = ereignis.key()
        if taste in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if self.isEnabled():
                self.click()
            return
        bewegung = {Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1),
                    Qt.Key_Home: (0, -1000), Qt.Key_End: (0, 1000)}
        if taste in bewegung:
            dx, dy = bewegung[taste]
            self.taste.emit(self.schluessel, dx, dy)
            return
        ereignis.ignore()


# Altcode und Tests sagen weiter Kategorie.
Kategorie = Eintrag


class Einstellungsflaeche(QWidget):
    """Leiste links, Inhalt rechts. Bei schmalem Fenster ist die Leiste
    die ganze Ansicht und der Inhalt kommt nach einem Druck."""

    # Der Nutzer hat eine Kategorie gewaehlt (Pfeil, Klick, Eingabe).
    gewaehlt = Signal(str)
    zurueck = Signal()
    vorlesen = Signal(str)

    # Ruhezeit, bevor nach einer Groessenaenderung die teuren Teile
    # (Inhalt neu skalieren) gerechnet werden.
    ENTPRELL_MS = 60

    def __init__(self, parent=None):
        super().__init__(parent)
        # Keine eigene Mindestgroesse: Das Hauptfenster haelt sie ein.
        # Waere die Flaeche groesser als ihr Fenster, ragte sie heraus
        # und der schmale Modus griffe nie.
        self.setAutoFillBackground(False)
        self.setAccessibleName("Einstellungen")

        self.titel = QLabel(f"Einstellungen - {SCHILD}", self)
        self.titel.setAccessibleName(self.titel.text())
        self.titel.setFocusPolicy(Qt.NoFocus)
        self.titel.setWordWrap(True)

        self.knopf_koppeln = Eintrag(
            "e_nachrichten", "Handy koppeln",
            "Startet die Kopplung mit dem Handy.", parent=self)
        self.knopf_koppeln.setFocusPolicy(Qt.StrongFocus)
        self.knopf_koppeln.vorlesen.connect(self.vorlesen.emit)

        self.lbl_handy_status = QLabel(self)
        self.lbl_handy_status.setTextFormat(Qt.PlainText)
        self.lbl_handy_status.setWordWrap(True)

        self.rollen = QScrollArea(self)
        self.rollen.setWidgetResizable(False)
        self.rollen.setFrameShape(QFrame.NoFrame)
        self.rollen.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rollen.setAccessibleName("Kategorien der Einstellungen")
        self.rollen.viewport().setObjectName("rollflaeche")
        self.rollen.setFocusPolicy(Qt.NoFocus)
        self._liste = QWidget()
        self._liste.setObjectName("liste")
        self.rollen.setWidget(self._liste)

        self.kacheln = {}
        self._reihenfolge = []
        for k in KATEGORIEN.KATEGORIEN:
            e = Eintrag(k["schluessel"], k["name"], k["satz"],
                        k["bereit"], self._liste)
            e.grund = k.get("grund", "")
            e.clicked.connect(
                lambda _=False, s=k["schluessel"]: self._angeklickt(s))
            e.vorlesen.connect(self.vorlesen.emit)
            e.taste.connect(self._taste)
            if not k["bereit"] and e.grund:
                e.setAccessibleDescription("%s %s" % (k["satz"], e.grund))
            self.kacheln[k["schluessel"]] = e
            self._reihenfolge.append(k["schluessel"])

        self.knopf_zurueck = Zurueck(self)
        self.knopf_zurueck.clicked.connect(self.zurueck.emit)

        self._aktiv = None
        self._inhalt = None          # das gezeigte Feld
        self._schmal = False
        self._inhalt_offen = False   # nur im schmalen Modus: Inhalt statt Liste
        self._schweber = []
        self._stand = None

        self._takt_teuer = QTimer(self)
        self._takt_teuer.setSingleShot(True)
        self._takt_teuer.setInterval(self.ENTPRELL_MS)
        self._takt_teuer.timeout.connect(self._inhalt_legen)

        self._schrift_setzen(1.0)
        erste = self._reihenfolge[0]
        self.waehle(erste, melden=False)

    # ------------------------------------------------ Faktor, Farben

    def faktor(self):
        """Der Faktor des Fensters (assi_masstab): die einzige Quelle
        der Groesse."""
        return MASS.faktor_von(self)

    def schema_neu(self):
        """Nach einem Wechsel der Darstellung alles neu einfaerben."""
        self._stand = None
        self._schrift_setzen(self.faktor())
        self.knopf_koppeln.update()
        for e in self.kacheln.values():
            e.update()
        for feld in self._schweber:
            if hasattr(feld, "skalieren"):
                feld.skalieren(self.faktor())
        self._legen()
        self.update()

    def _schrift_setzen(self, faktor):
        farben = sch()
        # Alles Unbenannte in den Einstellungen durchsichtig und in der
        # Textfarbe des Schemas, damit der dunkle Stil des Hauptfensters
        # (QWidget { background: dunkel }) nirgends durchschlaegt. Nur
        # neu setzen, wenn sich etwas geaendert hat (Umpolieren ist
        # teuer und flackert).
        stand = (round(faktor, 3), FARBEN.aktuelle_darstellung())
        if stand != getattr(self, "_grundstil_stand", None):
            self._grundstil_stand = stand
            self.setStyleSheet(
                "QWidget { background: transparent; color: %s; }"
                % farben["text"])
        f = QFont("Segoe UI")
        f.setPixelSize(MASS.px(MASS.TITEL_PX, faktor))
        f.setBold(True)
        self.titel.setFont(f)
        self.titel.setStyleSheet(
            "QLabel { color: %s; background: transparent; }"
            % farben["text"])
        status_font = QFont("Segoe UI")
        status_font.setPixelSize(MASS.px(NAME_PX, faktor))
        self.lbl_handy_status.setFont(status_font)
        breit = MASS.px(16, faktor)
        self.rollen.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QWidget#rollflaeche, QWidget#liste "
            "{ background: transparent; }"
            "QScrollBar:vertical { background: %s; width: %dpx; }"
            "QScrollBar::handle:vertical { background: %s;"
            " min-height: %dpx; border-radius: 0px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical"
            " { height: 0px; }" % (farben["scroll_grund"], breit,
                                   farben["scroll_griff"], breit * 2))
        self.knopf_zurueck.setze_faktor(faktor)

    # ------------------------------------------------ Inhalt

    def ueberlagern(self, widget):
        """Nimmt ein Bereichsfeld auf, ohne es zu zeigen."""
        widget.setParent(self)
        widget.hide()
        if widget not in self._schweber:
            self._schweber.append(widget)
        return True

    def oeffnen(self, widget):
        """Zeigt ein Bereichsfeld als Inhalt rechts (bzw. als ganze
        Ansicht im schmalen Modus). Das alte verschwindet, der Inhalt
        scrollt nach oben."""
        if widget not in self._schweber:
            self.ueberlagern(widget)
        if self._inhalt is not None and self._inhalt is not widget:
            self._inhalt.hide()
        self._inhalt = widget
        self._stand = None
        if self._schmal:
            self._inhalt_offen = True
        try:
            widget.rollen.verticalScrollBar().setValue(0)
        except Exception:
            pass
        self._legen()
        widget.show()
        widget.raise_()
        self._tab_folge()

    def schliessen(self):
        """Nimmt den Inhalt weg (Einstellungen werden verborgen). Die
        Auswahl bleibt erhalten."""
        if self._inhalt is not None:
            self._inhalt.hide()
        self._inhalt_offen = False
        self.update()

    def ist_offen(self):
        """Ist ein Inhalt sichtbar? (Im breiten Modus immer, solange
        etwas gezeigt wird.)"""
        return self._inhalt is not None and self._inhalt.isVisible()

    @property
    def _offen(self):
        """Das gezeigte Feld, fuer Regie und Pruefer."""
        return self._inhalt

    def zur_liste(self):
        """Schmaler Modus: zurueck zur Liste (Auswahl bleibt)."""
        self._inhalt_offen = False
        self._legen()
        e = self.kacheln.get(self._aktiv)
        if e is not None:
            e.setFocus(Qt.OtherFocusReason)

    def ist_schmal(self):
        return self._schmal

    # ------------------------------------------------ Auswahl

    def aktive(self):
        return self._aktiv

    def waehle(self, schluessel, melden=True, fokus=False):
        """Waehlt eine Kategorie in der Leiste. melden: gewaehlt
        aussenden (Regie zeigt den Inhalt und sagt den Namen an)."""
        if schluessel not in self.kacheln:
            return
        alt = self._aktiv
        self._aktiv = schluessel
        for k, e in self.kacheln.items():
            ist = (k == schluessel)
            e.aktiv = ist
            e.setFocusPolicy(Qt.StrongFocus if ist and e.isEnabled()
                             else Qt.NoFocus)
            e.setAccessibleName(
                "%s, ausgewählt" % e.wort if ist else e.wort)
            e.update()
        e = self.kacheln[schluessel]
        if fokus:
            e.setFocus(Qt.TabFocusReason)
        elif alt and alt != schluessel and self.kacheln[alt].hasFocus():
            # Die Auswahl wurde von aussen gewechselt (Sprachbefehl):
            # Der Fokusrahmen geht mit, sonst zeigt er auf den alten.
            e.setFocus(Qt.OtherFocusReason)
        try:
            self.rollen.ensureWidgetVisible(
                e, 0, MASS.px(20, self.faktor()))
        except Exception:
            pass
        self._tab_folge()
        if melden and (alt != schluessel or self._schmal):
            self.gewaehlt.emit(schluessel)

    def _angeklickt(self, schluessel):
        """Klick oder Eingabe auf einen Eintrag."""
        self.waehle(schluessel, melden=True, fokus=True)
        if self._schmal:
            self._inhalt_offen = True
            self._legen()
        elif self._inhalt is not None:
            self._inhalt.focusNextChild()

    def _taste(self, schluessel, dx, dy):
        """Pfeil hoch und runter: Auswahl und Fokus wandern. Im breiten
        Modus wechselt der Inhalt sofort mit; im schmalen Modus waehlt
        der Pfeil nur aus, geoeffnet wird mit Eingabe."""
        if schluessel not in self._reihenfolge:
            return
        i = self._reihenfolge.index(schluessel)
        n = len(self._reihenfolge)
        if abs(dy) >= 1000:
            ziel = 0 if dy < 0 else n - 1
            schritt = 1 if dy < 0 else -1
        else:
            ziel = i + dy
            schritt = 1 if dy > 0 else -1
        ziel = max(0, min(n - 1, ziel))
        while 0 <= ziel < n and not self.kacheln[
                self._reihenfolge[ziel]].isEnabled():
            ziel += schritt
        if 0 <= ziel < n and ziel != i:
            self.waehle(self._reihenfolge[ziel],
                        melden=not self._schmal, fokus=True)

    def _tab_folge(self):
        """Tab: Kopplung, gewaehlter Eintrag, Inhalt, Pfeil zurueck."""
        aktiv = self.kacheln.get(self._aktiv)
        if aktiv is None:
            return
        kette = [self.knopf_koppeln, aktiv]
        if self._inhalt is not None and self._inhalt.isVisibleTo(self):
            kette += self._fokussierbare(self._inhalt)
        kette.append(self.knopf_zurueck)
        for a, b in zip(kette, kette[1:]):
            QWidget.setTabOrder(a, b)

    @staticmethod
    def _fokussierbare(feld):
        liste = []
        for w in feld.findChildren(QWidget):
            # Bit-Test: Auswahlfelder haben WheelFocus (enthaelt Tab),
            # das ein Vergleich mit Strong/TabFocus uebersah.
            if (bool(w.focusPolicy() & Qt.TabFocus)
                    and w.isVisibleTo(feld) and w.isEnabled()):
                p = w.mapTo(feld, QPoint(0, 0))
                liste.append((p.y(), p.x(), w))
        liste.sort(key=lambda t: (t[0], t[1]))
        ergebnis = [w for _y, _x, w in liste]
        # Das Statusfeld steht ausdruecklich zuletzt im Feld, nach
        # Zurueck und Speichern.
        status = getattr(feld, "status", None)
        if status in ergebnis:
            ergebnis.remove(status)
            ergebnis.append(status)
        return ergebnis

    def inhalt(self):
        """Das gerade offene Bereichsfeld (oder None)."""
        feld = self._inhalt
        if feld is not None and feld.isVisibleTo(self):
            return feld
        return None

    # ------------------------------------------------ Legen

    def handy_status_setzen(self, text):
        self.lbl_handy_status.setText(text)
        self.lbl_handy_status.setAccessibleName(text)
        self._legen()

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        self._legen(skaliere=False)
        # Den Inhalt nach kurzer Ruhe neu skalieren, nicht bei jedem
        # Pixel des Ziehens.
        self._takt_teuer.start()

    def _leiste_breite(self, f, gesamt):
        """Breite der Leiste: etwa 30 Prozent, mindestens so breit wie
        der laengste Name samt Rand (aus der Schrift)."""
        namen = max(self.knopf_koppeln.breite_fuer_name(),
                    *(e.breite_fuer_name() for e in self.kacheln.values()))
        scrollbreite = self.rollen.verticalScrollBar().sizeHint().width()
        return max(int(gesamt * LEISTE_ANTEIL), namen + scrollbreite)

    def _legen(self, skaliere=True):
        """Titel, Pfeil, Leiste und Inhalt setzen."""
        if self.width() <= 0 or self.height() <= 0:
            return
        f = self.faktor()
        self._schrift_setzen(f)
        breite, hoehe = self.width(), self.height()
        rand = MASS.px(RAND, f)
        luecke = MASS.px(LUECKE, f)

        pfeil = self.knopf_zurueck.width()
        self.knopf_zurueck.move(breite - pfeil - rand // 2,
                                MASS.px(10, f))
        self.knopf_zurueck.raise_()

        titel_breit = max(1, breite - 2 * rand - pfeil - luecke)
        fm = QFontMetrics(self.titel.font())
        titel_h = fm.boundingRect(
            QRect(0, 0, titel_breit, 100000),
            Qt.TextWordWrap | Qt.AlignLeft, self.titel.text()).height()
        self.titel.setGeometry(rand, MASS.px(10, f), titel_breit,
                               titel_h + MASS.px(6, f))
        kopf = max(MASS.px(10, f) + titel_h + MASS.px(6, f),
                   pfeil + MASS.px(10, f)) + luecke

        koerper_x = rand
        koerper_y = kopf
        koerper_b = breite - 2 * rand
        koerper_h = max(1, hoehe - kopf - rand // 2)

        self._schmal = koerper_b < SCHMAL_BASIS * f
        zeige_liste = (not self._schmal) or (not self._inhalt_offen)
        zeige_inhalt = ((not self._schmal) or self._inhalt_offen) \
            and self._inhalt is not None

        # --- Leiste
        self.rollen.setVisible(zeige_liste)
        self.knopf_koppeln.setVisible(zeige_liste)
        status = self.lbl_handy_status
        status.setVisible(zeige_liste and bool(status.text()))
        if zeige_liste:
            sb = (koerper_b if self._schmal
                  else self._leiste_breite(f, koerper_b))
            balken_breit = self.rollen.verticalScrollBar().sizeHint().width()
            inhalt_b = max(1, sb - balken_breit)
            self.knopf_koppeln.faktor = f
            self.knopf_koppeln.mit_satz = self._schmal
            koppel_h = self.knopf_koppeln.hoehe_fuer(inhalt_b)
            self.knopf_koppeln.setGeometry(
                koerper_x, koerper_y, inhalt_b, koppel_h)
            listenabstand = koppel_h + luecke
            if status.text():
                status_h = status.heightForWidth(inhalt_b)
                status.setGeometry(koerper_x, koerper_y + listenabstand,
                                   inhalt_b, status_h)
                listenabstand += status_h + luecke
            self.rollen.setGeometry(koerper_x, koerper_y + listenabstand,
                                    sb, max(1, koerper_h - listenabstand))
            for e in self.kacheln.values():
                e.faktor = f
                e.mit_satz = self._schmal
            y = 0
            for k in self._reihenfolge:
                e = self.kacheln[k]
                hoch = e.hoehe_fuer(inhalt_b)
                e.setGeometry(0, y, inhalt_b, hoch)
                y += hoch + luecke
            self._liste.resize(inhalt_b, max(1, y - luecke))
            self.rollen.ensureWidgetVisible(
                self.kacheln[self._aktiv], 0, MASS.px(20, f))
        else:
            sb = 0

        # --- Inhalt
        if self._inhalt is not None:
            self._inhalt.setVisible(zeige_inhalt)
        if zeige_inhalt:
            if self._schmal:
                cx, cb = koerper_x, koerper_b
            else:
                cx = koerper_x + sb + luecke * 2
                cb = max(1, koerper_b - sb - luecke * 2)
            self._inhalt_ziel = QRect(cx, koerper_y, cb, koerper_h)
            if self._inhalt.geometry() != self._inhalt_ziel:
                self._inhalt.setFixedSize(cb, koerper_h)
                self._inhalt.move(cx, koerper_y)
            # Zurueck-Knopf des Feldes nur, wo er etwas tut: im
            # schmalen Modus fuehrt er zur Liste.
            knopf = getattr(self._inhalt, "knopf_zurueck", None)
            if knopf is not None:
                knopf.setVisible(self._schmal)
            self._inhalt.raise_()
            self.knopf_zurueck.raise_()
            if skaliere:
                self._inhalt_legen()
        self._tab_folge()

    def _inhalt_legen(self):
        """Skaliert den Inhalt, wenn sich Groesse oder Faktor geaendert
        haben (nicht im Takt, damit nichts flackert)."""
        feld = self._inhalt
        if feld is None or not feld.isVisibleTo(self):
            return
        f = self.faktor()
        stand = (self.width(), self.height(), round(f, 3), id(feld),
                 FARBEN.aktuelle_darstellung())
        if stand == self._stand:
            return
        self._stand = stand
        if hasattr(feld, "skalieren"):
            feld.skalieren(f)

    # ------------------------------------------------ Zeichnen

    def paintEvent(self, _):
        m = QPainter(self)
        m.fillRect(self.rect(), QColor(sch()["fenster"]))

    def keyPressEvent(self, ereignis):
        """Escape in der Leiste schliesst die Einstellungen (die
        Eintraege geben es nach oben)."""
        if ereignis.key() == Qt.Key_Escape:
            self.zurueck.emit()
            return
        super().keyPressEvent(ereignis)

    # ------------------------------------------------ Kacheln

    def kachel(self, schluessel):
        return self.kacheln.get(schluessel)

    def zusatz_setzen(self, schluessel, text):
        kachel = self.kacheln.get(schluessel)
        if kachel is not None:
            kachel.setze_zusatz(text)

    def freigeben(self, schluessel, bereit=True, beschreibung=None):
        kachel = self.kacheln.get(schluessel)
        if kachel is not None:
            kachel.freigeben(bereit, beschreibung)
            if schluessel == self._aktiv:
                kachel.setFocusPolicy(Qt.StrongFocus if bereit
                                      else Qt.NoFocus)
            self._legen()


if __name__ == "__main__":
    # Zum Ansehen ohne den Assistenten.
    import sys

    from PySide6.QtWidgets import QApplication, QMainWindow

    anwendung = QApplication(sys.argv)
    fenster = QMainWindow()
    fenster.setWindowTitle("Einstellungen - Probe")
    flaeche = Einstellungsflaeche()
    flaeche.gewaehlt.connect(lambda s: print("gewaehlt:", s))
    flaeche.zurueck.connect(lambda: print("zurueck"))
    flaeche.vorlesen.connect(lambda t: print("vorlesen:", t))
    fenster.setCentralWidget(flaeche)
    fenster.resize(960, 720)
    fenster.show()
    sys.exit(anwendung.exec())
