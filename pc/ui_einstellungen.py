# FILE: ui_einstellungen.py
"""Lisa - Einstellungsfenster.

Eigenstaendig startbar: python ui_einstellungen.py

Vier Reiter, jeder per Tastatur erreichbar (Strg+Tab wechselt den
Reiter, Tab wechselt innerhalb):

  Freigaben  Kontrollkaestchen, was Lisa darf
  Schluessel API-Schluessel mit Sichtbarkeitsschalter und Pruefen
  Stimme     Auswahl, Geschwindigkeit, Testsatz
  Fritzbox   Adresse, Benutzername, Passwort, Verbinden

Unten durchgehend: Speichern, Verwerfen, Neustart.

Farben: Flaechen pastell, Schrift und Rahmen dunkel, damit der
Kontrast auch bei kraeftigen Flaechen wie der Aktionsschaltflaeche
ueber 4.5 zu 1 bleibt. Kein Element wird allein durch Farbe
unterschieden - jede Kontrollkaestchen-Aenderung meldet sich zusaetzlich
als Text und als Accessible-Ereignis.
"""

import os
import sys

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget, QVBoxLayout,
    QHBoxLayout, QFormLayout, QCheckBox, QLineEdit, QPushButton,
    QLabel, QComboBox, QSlider, QMessageBox, QGroupBox,
)

import assi_einstellungen as EINST
from assi_version import SCHILD

# Dunkler Grund, heller Text - derselbe Stil wie im Hauptfenster.
#
# Die erste Fassung war knallgelb mit roten Schaltflaechen. Der
# Kontrast war rechnerisch einwandfrei, aber die Flaeche blendete, und
# Rot liess Speichern wie eine Gefahr aussehen. Hoher Kontrast heisst
# nicht schreiende Farben.
#
# Weiss auf diesem Grund erreicht etwa 16 zu 1, das Gelb der Aktionen
# etwa 11 zu 1 - beides weit ueber den geforderten 4,5 zu 1.
FARBE_HINTERGRUND = "#0a0f14"
FARBE_SCHRIFT = "#f2f6fa"
FARBE_KONTROLLKAESTCHEN = "#1b3049"
FARBE_AKTION = "#ffd24d"
FARBE_RAHMEN = "#2c4c6e"
FARBE_FOKUS = "#7fd4ff"

# Der Haken im Kontrollkaestchen liegt neben dieser Datei.
HAKEN_BILD = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "haken.svg").replace("\\", "/")

STIL = f"""
QWidget {{
    background-color: {FARBE_HINTERGRUND};
    color: {FARBE_SCHRIFT};
    font-size: 13pt;
}}
QTabWidget::pane {{
    border: 2px solid {FARBE_RAHMEN};
}}
QTabBar::tab {{
    background: {FARBE_HINTERGRUND};
    color: {FARBE_SCHRIFT};
    border: 2px solid {FARBE_RAHMEN};
    padding: 8px 16px;
    min-height: 32px;
}}
QTabBar::tab:selected {{
    background: {FARBE_KONTROLLKAESTCHEN};
    color: {FARBE_AKTION};
    font-weight: bold;
}}
QLineEdit, QComboBox {{
    background: {FARBE_KONTROLLKAESTCHEN};
    color: {FARBE_SCHRIFT};
    border: 2px solid {FARBE_RAHMEN};
    padding: 4px;
    min-height: 32px;
}}
QGroupBox {{
    border: 1px solid {FARBE_RAHMEN};
    margin-top: 12px;
    padding-top: 10px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    color: {FARBE_AKTION};
}}
QCheckBox::indicator {{
    width: 28px;
    height: 28px;
    border: 3px solid {FARBE_SCHRIFT};
    background: #ffffff;
}}
QCheckBox::indicator:checked {{
    background: #ffffff;
    border: 3px solid {FARBE_SCHRIFT};
    image: url("{HAKEN_BILD}");
}}
QCheckBox::indicator:focus {{
    border: 3px solid {FARBE_FOKUS};
}}
QPushButton {{
    background: {FARBE_KONTROLLKAESTCHEN};
    color: {FARBE_SCHRIFT};
    border: 2px solid {FARBE_RAHMEN};
    min-height: 48px;
    padding: 4px 14px;
}}
QPushButton:hover {{
    background: {FARBE_RAHMEN};
}}
QPushButton#aktion {{
    background: {FARBE_HINTERGRUND};
    color: {FARBE_AKTION};
    border: 2px solid {FARBE_AKTION};
    font-weight: bold;
}}
QPushButton#aktion:hover {{
    background: {FARBE_KONTROLLKAESTCHEN};
}}
*:focus {{
    border: 3px solid {FARBE_FOKUS};
}}
"""

FREIGABEN_FELDER = [
    ("pc_zugriff", "PC-Zugriff"),
    ("email", "E-Mail"),
    ("kalender", "Kalender"),
    ("kontakte", "Kontakte"),
    ("drucker", "Drucker"),
    ("smart_home", "Smart Home"),
    ("fritzbox", "Fritzbox"),
    ("handy", "Handy"),
    ("hintergrundarbeit", "Hintergrundarbeit"),
]

SCHLUESSEL_FELDER = [
    ("GEMINI_API_KEY", "Gemini"),
    ("OPENAI_API_KEY", "OpenAI"),
    ("ANTHROPIC_API_KEY", "Claude"),
    ("DEEPSEEK_API_KEY", "DeepSeek"),
]

# Wo sich der Schluessel des jeweiligen Anbieters erneuern laesst.
# Eine Adresse abzutippen, die man nicht sieht, ist eine
# Fehlerquelle - ein Knopf ist eindeutig.
ANBIETER_SEITEN = {
    "Gemini": "https://aistudio.google.com/apikey",
    "OpenAI": "https://platform.openai.com/api-keys",
    "Claude": "https://console.anthropic.com/settings/keys",
    "DeepSeek": "https://platform.deepseek.com/api_keys",
}

STIMMEN = [
    "de-DE-ConradNeural",
    "de-DE-KatjaNeural",
    "de-DE-AmalaNeural",
    "de-DE-KillianNeural",
]


def _melde_zustand(widget, text):
    """Meldet eine Zustandsaenderung zusaetzlich zur optischen
    Anzeige ueber ein Accessible-Ereignis, weil der Benutzer den Bildschirm
    nicht sieht."""
    widget.setAccessibleDescription(text)
    try:
        from PySide6.QtGui import QAccessibleEvent
        ereignis = QAccessibleEvent(widget, QAccessible.Event.StateChanged)
        QAccessible.updateAccessibility(ereignis)
    except Exception:
        pass


class PruefFaden(QThread):
    """Prueft eine API-Verbindung im Hintergrund, damit das Fenster
    dabei nicht haengt."""

    fertig = Signal(str, bool, str)

    def __init__(self, anbieter, schluessel):
        super().__init__()
        self.anbieter = anbieter
        self.schluessel = schluessel

    def run(self):
        ok, text = self._pruefen()
        self.fertig.emit(self.anbieter, ok, text)

    def _pruefen(self):
        if not self.schluessel:
            return False, "Kein Schluessel eingetragen."
        try:
            import requests
        except Exception:
            return False, "Modul requests fehlt."
        try:
            if self.anbieter == "Gemini":
                r = requests.get(
                    "https://generativelanguage.googleapis.com/v1beta/models",
                    params={"key": self.schluessel}, timeout=10)
            elif self.anbieter == "OpenAI":
                r = requests.get(
                    "https://api.openai.com/v1/models",
                    headers={"Authorization": f"Bearer {self.schluessel}"},
                    timeout=10)
            elif self.anbieter == "Claude":
                r = requests.get(
                    "https://api.anthropic.com/v1/models",
                    headers={"x-api-key": self.schluessel,
                             "anthropic-version": "2023-06-01"},
                    timeout=10)
            elif self.anbieter == "DeepSeek":
                r = requests.get(
                    "https://api.deepseek.com/v1/models",
                    headers={"Authorization": f"Bearer {self.schluessel}"},
                    timeout=10)
            else:
                return False, "Unbekannter Anbieter."
        except Exception as e:
            return False, f"Keine Verbindung: {e}"

        if r.status_code == 200:
            return True, "Verbindung erfolgreich."
        if r.status_code in (401, 403):
            return False, "Schluessel wird abgelehnt."
        return False, f"Antwort {r.status_code}."


class FritzboxFaden(QThread):
    """Prueft die Fritzbox-Verbindung im Hintergrund."""

    fertig = Signal(bool, str)

    def __init__(self, adresse, benutzer, passwort):
        super().__init__()
        self.adresse = adresse
        self.benutzer = benutzer
        self.passwort = passwort

    def run(self):
        try:
            import assi_fritzbox
        except Exception as e:
            self.fertig.emit(False, f"Modul assi_fritzbox fehlt noch: {e}")
            return
        ok, text = assi_fritzbox.verbindung_pruefen(
            self.adresse, self.benutzer, self.passwort)
        self.fertig.emit(ok, text)


class Einstellungsfenster(QMainWindow):

    def __init__(self):
        super().__init__()
        # PATCH-MARKE titel-breite
        # Der Name steht in einstellungen.json. Hier stand
        # er fest im Code - dieselbe halbe Taufe wie beim
        # Weckwort und bei der Stimme.
        try:
            import assi_einstellungen as _E
            self.setWindowTitle(f"{_E.name() or 'Assistent'} - Einstellungen - {SCHILD}")
        except Exception:
            self.setWindowTitle(f"Einstellungen - {SCHILD}")
        self.setAccessibleName("Lisa Einstellungsfenster")
        self._faeden = []

        self._daten = EINST.lade_einstellungen()
        self._env = EINST.lade_env()
        self._fritz = EINST.lade_env_fritzbox()

        zentral = QWidget()
        zentral.setAccessibleName("Einstellungen Inhalt")
        self.setCentralWidget(zentral)
        aussen = QVBoxLayout(zentral)
        aussen.addWidget(QLabel(f"Einstellungen - {SCHILD}"))

        self.reiter = QTabWidget()
        self.reiter.setAccessibleName("Einstellungsbereiche")
        self.reiter.setTabPosition(QTabWidget.TabPosition.North)
        aussen.addWidget(self.reiter)

        self._bau_freigaben()
        self._bau_name()
        self._bau_schluessel()
        self._bau_stimme()
        self._bau_fritzbox()
        self._bau_telefonbuch()
        # PATCH-MARKE einstellungenfarben
        self._alles_faerben()

        unten = QHBoxLayout()
        self.status = QLabel("")
        self.status.setAccessibleName("Statusmeldung")
        unten.addWidget(self.status, 1)

        self.btn_speichern = QPushButton("Speichern")
        self.btn_speichern.setObjectName("aktion")
        self.btn_speichern.setAccessibleName("Speichern")
        self.btn_speichern.setAccessibleDescription(
            "Speichert alle Einstellungen auf der Festplatte.")
        self.btn_speichern.clicked.connect(self._speichern)

        self.btn_verwerfen = QPushButton("Verwerfen")
        self.btn_verwerfen.setObjectName("aktion")
        self.btn_verwerfen.setAccessibleName("Verwerfen")
        self.btn_verwerfen.setAccessibleDescription(
            "Verwirft alle Aenderungen und laedt den gespeicherten Stand neu.")
        self.btn_verwerfen.clicked.connect(self._verwerfen)

        self.btn_neustart = QPushButton("Neustart")
        self.btn_neustart.setObjectName("aktion")
        self.btn_neustart.setAccessibleName("Neustart")
        self.btn_neustart.setAccessibleDescription(
            "Speichert und startet Lisa neu.")
        self.btn_neustart.clicked.connect(self._neustart)

        unten.addWidget(self.btn_speichern)
        unten.addWidget(self.btn_verwerfen)
        unten.addWidget(self.btn_neustart)
        aussen.addLayout(unten)

        self.setTabOrder(self.reiter, self.btn_speichern)
        self.setTabOrder(self.btn_speichern, self.btn_verwerfen)
        self.setTabOrder(self.btn_verwerfen, self.btn_neustart)

        self.resize(720, 480)

    # -- Reiter Freigaben ------------------------------------------------

    # -- Reiter Telefonbuch -----------------------------------------
    # PATCH-MARKE telefonbuchreiter

    def _leiste_anpassen(self, stelle=None):
        """Blendet Speichern, Verwerfen und Neustart aus,
        solange das Telefonbuch offen ist.

        Dort wird sofort gespeichert. Die Leiste bewirkt
        nichts, und Verwerfen koennte aussehen, als wuerfe
        es die Kontakte weg."""
        try:
            if stelle is None:
                stelle = self.reiter.currentIndex()
            telefonbuch = (self.reiter.tabText(stelle)
                           == "Telefonbuch")
            for knopf in (self.btn_speichern,
                          self.btn_verwerfen,
                          self.btn_neustart):
                knopf.setVisible(not telefonbuch)
        except Exception:
            pass

    def _bau_telefonbuch(self):
        from PySide6.QtWidgets import (QListWidget, QLineEdit,
                                       QPushButton, QLabel,
                                       QHBoxLayout, QMessageBox)

        seite = QWidget()
        seite.setAccessibleName("Reiter Telefonbuch")
        form = QVBoxLayout(seite)

        self._buch_liste = QListWidget()
        self._buch_liste.setAccessibleName("Liste der Kontakte")
        self._buch_liste.setAccessibleDescription(
            "Die gespeicherten Kontakte mit ihren Rufnummern. "
            "Mit den Pfeiltasten durchgehen.")
        # PATCH-MARKE fensterhoehe
        # Ohne Untergrenze forderte die Liste ihre volle
        # Wunschhoehe, und weil alle Reiter
        # uebereinanderliegen, galt das fuer das ganze
        # Fenster - die Hoehe liess sich nicht ziehen.
        # Nicht sechzig Pixel: Bei grosser Schrift waere
        # das eine halbe Zeile. Der Wert wird beim
        # Skalieren nachgezogen.
        self._buch_liste.setMinimumHeight(90)
        form.addWidget(QLabel("Kontakte"))
        form.addWidget(self._buch_liste, 1)

        beschriftung = QLabel("Name")
        self._buch_name = QLineEdit()
        self._buch_name.setAccessibleName("Name des Kontakts")
        form.addWidget(beschriftung)
        form.addWidget(self._buch_name)

        form.addWidget(QLabel("Rufnummer mit Vorwahl"))
        self._buch_nummer = QLineEdit()
        self._buch_nummer.setAccessibleName("Rufnummer")
        self._buch_nummer.setAccessibleDescription(
            "Mit Vorwahl, zum Beispiel 030 1234567.")
        form.addWidget(self._buch_nummer)

        form.addWidget(QLabel("Art, etwa mobil oder privat"))
        self._buch_art = QLineEdit()
        self._buch_art.setAccessibleName("Art der Nummer")
        form.addWidget(self._buch_art)

        knoepfe = QHBoxLayout()

        knopf_neu = QPushButton("Eintragen")
        knopf_neu.setAccessibleName("Kontakt eintragen")
        knopf_neu.setAccessibleDescription(
            "Legt den Kontakt an oder ergaenzt eine weitere Nummer.")
        knopf_neu.clicked.connect(self._buch_eintragen)
        knoepfe.addWidget(knopf_neu)

        # PATCH-MARKE buchbearbeiten
        # Stift und Wort. Ein Symbol allein waere fuer den Benutzer
        # nicht erkennbar.
        self._buch_knopf_bearbeiten = QPushButton(
            "\u270e Bearbeiten")
        self._buch_knopf_bearbeiten.setAccessibleName(
            "Kontakt bearbeiten")
        self._buch_knopf_bearbeiten.setAccessibleDescription(
            "Schaltet die Felder frei, um den in der Liste "
            "gewaehlten Kontakt zu aendern.")
        self._buch_knopf_bearbeiten.clicked.connect(
            self._buch_bearbeiten_start)
        knoepfe.addWidget(self._buch_knopf_bearbeiten)

        self._buch_knopf_speichern = QPushButton("Speichern")
        self._buch_knopf_speichern.setAccessibleName(
            "Aenderung speichern")
        self._buch_knopf_speichern.setAccessibleDescription(
            "Uebernimmt den geaenderten Namen und die geaenderte "
            "Rufnummer.")
        self._buch_knopf_speichern.clicked.connect(
            self._buch_bearbeiten_speichern)
        self._buch_knopf_speichern.setEnabled(False)
        knoepfe.addWidget(self._buch_knopf_speichern)

        self._buch_knopf_abbrechen = QPushButton("Abbrechen")
        self._buch_knopf_abbrechen.setAccessibleName(
            "Bearbeiten abbrechen")
        self._buch_knopf_abbrechen.setAccessibleDescription(
            "Verwirft die Aenderung und sperrt die Felder wieder.")
        self._buch_knopf_abbrechen.clicked.connect(
            self._buch_bearbeiten_abbrechen)
        self._buch_knopf_abbrechen.setEnabled(False)
        knoepfe.addWidget(self._buch_knopf_abbrechen)

        knopf_weg = QPushButton("Loeschen")
        knopf_weg.setAccessibleName("Kontakt loeschen")
        knopf_weg.setAccessibleDescription(
            "Loescht den in der Liste gewaehlten Kontakt "
            "vollstaendig. Es wird vorher nachgefragt.")
        knopf_weg.clicked.connect(self._buch_loeschen)
        knoepfe.addWidget(knopf_weg)

        knopf_holen = QPushButton("Aus Fritzbox und Downloads holen")
        knopf_holen.setAccessibleName("Kontakte einlesen")
        knopf_holen.setAccessibleDescription(
            "Uebernimmt die Kontakte aus der Fritzbox und aus einer "
            "Kontaktdatei im Downloads-Ordner.")
        knopf_holen.clicked.connect(self._buch_einlesen)
        knoepfe.addWidget(knopf_holen)

        # PATCH-MARKE buchfarben
        # Farbe traegt die Bedeutung, Text steht daneben zum
        # Vorlesen. Frueher war es umgekehrt gedacht - das war
        # eine falsche Annahme ueber des Benutzers Sehen: Er erkennt
        # Farben sicher, Schrift und Formen nicht.
        try:
            import assi_farben as FARBEN
            FARBEN.faerben(knopf_neu, "eintragen")
            FARBEN.faerben(self._buch_knopf_bearbeiten, "bearbeiten")
            FARBEN.faerben(self._buch_knopf_speichern, "speichern")
            FARBEN.faerben(self._buch_knopf_abbrechen, "abbrechen")
            FARBEN.faerben(knopf_weg, "loeschen")
            FARBEN.faerben(knopf_holen, "einlesen")
        except Exception as fehler:
            log_hinweis = "Farbschema nicht geladen: %s" % fehler
            print(log_hinweis)

        form.addLayout(knoepfe)

        self.setTabOrder(self._buch_liste, self._buch_name)
        self.setTabOrder(self._buch_name, self._buch_nummer)
        self.setTabOrder(self._buch_nummer, self._buch_art)
        self.setTabOrder(self._buch_art, knopf_neu)
        self.setTabOrder(knopf_neu, knopf_weg)
        self.setTabOrder(knopf_weg, knopf_holen)

        self.reiter.addTab(seite, "Telefonbuch")
        # Gesperrt, bis Bearbeiten gedrueckt oder ein neuer
        # Kontakt getippt wird. Ein Feld, in das man tippen kann
        # ohne Wirkung, ist schlimmer als ein gesperrtes - NVDA
        # sagt gesperrt an, wirkungslos nicht.
        self._buch_bearbeitet = None
        self._buch_fuellen()

    def _buch_bearbeiten_start(self):
        """Schaltet die Felder fuer den gewaehlten Eintrag frei."""
        name = self._buch_gewaehlter_name()
        if not name:
            _melde_zustand(self._buch_liste,
                           "Erst einen Kontakt in der Liste waehlen")
            return

        try:
            import assi_telefonbuch as BUCH
            treffer = [e for e in BUCH.alle()
                       if (e.get("name") or "") == name]
        except Exception as fehler:
            _melde_zustand(self._buch_liste,
                           "Telefonbuch nicht lesbar: %s" % fehler)
            return

        if not treffer:
            _melde_zustand(self._buch_liste,
                           "Den Eintrag finde ich nicht mehr")
            return

        eintrag = treffer[0]
        nummern = eintrag.get("nummern") or []
        erste = nummern[0] if nummern else {}

        self._buch_bearbeitet = {
            "name": eintrag.get("name"),
            "vergleich": erste.get("vergleich"),
        }

        self._buch_name.setText(eintrag.get("name") or "")
        self._buch_nummer.setText(erste.get("nummer") or "")
        self._buch_art.setText(erste.get("art") or "")

        self._buch_knopf_speichern.setEnabled(True)
        self._buch_knopf_abbrechen.setEnabled(True)
        self._buch_knopf_bearbeiten.setEnabled(False)
        self._buch_name.setFocus()

        weitere = ""
        if len(nummern) > 1:
            weitere = (", %d weitere Nummern bleiben unveraendert"
                       % (len(nummern) - 1))
        _melde_zustand(self._buch_name,
                       "Bearbeiten von %s%s. Felder frei."
                       % (eintrag.get("name"), weitere))

    def _buch_bearbeiten_speichern(self):
        """Uebernimmt Name und Nummer des bearbeiteten Eintrags.

        Geaendert wird die eine gewaehlte Nummer. Weitere
        Nummern desselben Kontakts bleiben stehen - frueher
        waeren sie beim Loeschen und Neuanlegen mit
        verschwunden."""
        if not self._buch_bearbeitet:
            _melde_zustand(self._buch_liste, "Es wird nichts bearbeitet")
            return

        name_neu = self._buch_name.text().strip()
        nummer_neu = self._buch_nummer.text().strip()
        art_neu = self._buch_art.text().strip()

        if not name_neu or not nummer_neu:
            _melde_zustand(self._buch_name,
                           "Name und Rufnummer werden beide gebraucht")
            return

        alt_name = self._buch_bearbeitet.get("name")
        alt_vergleich = self._buch_bearbeitet.get("vergleich")

        try:
            import assi_telefonbuch as BUCH
            daten = BUCH.laden()
            gefunden = None
            for eintrag in daten.get("eintraege") or []:
                if (eintrag.get("name") or "") == alt_name:
                    gefunden = eintrag
                    break

            if gefunden is None:
                _melde_zustand(self._buch_liste,
                               "Den Eintrag gibt es nicht mehr")
                self._buch_bearbeiten_abbrechen()
                return

            gefunden["name"] = name_neu
            ersetzt = False
            for n in gefunden.get("nummern") or []:
                if n.get("vergleich") == alt_vergleich:
                    n["nummer"] = BUCH.waehlbar(nummer_neu)
                    n["vergleich"] = BUCH.vergleichsform(nummer_neu)
                    n["art"] = art_neu
                    ersetzt = True
                    break
            if not ersetzt:
                gefunden.setdefault("nummern", []).append(
                    {"art": art_neu,
                     "nummer": BUCH.waehlbar(nummer_neu),
                     "vergleich": BUCH.vergleichsform(nummer_neu)})

            BUCH.speichern(daten)
        except Exception as fehler:
            _melde_zustand(self._buch_liste,
                           "Nicht gespeichert: %s" % fehler)
            return

        self._buch_bearbeiten_abbrechen(still=True)
        self._buch_fuellen()
        _melde_zustand(self._buch_liste, "%s gespeichert" % name_neu)

    def _buch_bearbeiten_abbrechen(self, still=False):
        """Verwirft die Bearbeitung und sperrt die Felder."""
        self._buch_bearbeitet = None
        self._buch_name.clear()
        self._buch_nummer.clear()
        self._buch_art.clear()
        self._buch_knopf_speichern.setEnabled(False)
        self._buch_knopf_abbrechen.setEnabled(False)
        self._buch_knopf_bearbeiten.setEnabled(True)
        if not still:
            _melde_zustand(self._buch_liste,
                           "Bearbeiten abgebrochen, nichts geaendert")

    def _buch_fuellen(self):
        """Liest das Telefonbuch neu in die Liste.

        Name und Nummern stehen in einer Zeile: Der Screenreader
        liest je Listeneintrag genau einmal vor, und getrennte
        Spalten waeren dabei nur Bruchstuecke."""
        try:
            import assi_telefonbuch as BUCH
            eintraege = BUCH.alle()
        except Exception as fehler:
            self._buch_liste.clear()
            self._buch_liste.addItem("Telefonbuch nicht lesbar: %s"
                                     % fehler)
            return

        self._buch_liste.clear()
        for eintrag in eintraege:
            nummern = []
            for n in eintrag.get("nummern") or []:
                art = n.get("art") or ""
                nummern.append(("%s %s" % (art, n.get("nummer", "")))
                               .strip())
            zeile = "%s, %s" % (eintrag.get("name") or "ohne Namen",
                                ", ".join(nummern) or "keine Nummer")
            self._buch_liste.addItem(zeile)

        _melde_zustand(self._buch_liste,
                       "%d Kontakte im Telefonbuch" % len(eintraege))

    def _buch_gewaehlter_name(self):
        """Der Name des in der Liste gewaehlten Eintrags."""
        eintrag = self._buch_liste.currentItem()
        if eintrag is None:
            return ""
        return eintrag.text().split(",")[0].strip()

    def _buch_eintragen(self):
        name = self._buch_name.text().strip()
        nummer = self._buch_nummer.text().strip()
        art = self._buch_art.text().strip()

        if not name or not nummer:
            _melde_zustand(self._buch_name,
                           "Name und Rufnummer werden beide "
                           "gebraucht")
            return

        try:
            import assi_telefonbuch as BUCH
            was, wer = BUCH.eintragen(name, nummer, art=art,
                                      quelle="einstellungen")
        except Exception as fehler:
            _melde_zustand(self._buch_name,
                           "Nicht eingetragen: %s" % fehler)
            return

        meldung = {"neu": "%s neu angelegt" % wer,
                   "ergaenzt": "Weitere Nummer bei %s" % wer,
                   "vorhanden": "%s stand schon genau so da" % wer,
                   }.get(was, str(wer))

        self._buch_name.clear()
        self._buch_nummer.clear()
        self._buch_art.clear()
        self._buch_fuellen()
        _melde_zustand(self._buch_liste, meldung)

    def _buch_loeschen(self):
        from PySide6.QtWidgets import QMessageBox

        name = self._buch_gewaehlter_name()
        if not name:
            _melde_zustand(self._buch_liste,
                           "Erst einen Kontakt in der Liste waehlen")
            return

        frage = QMessageBox(self)
        frage.setWindowTitle("Loeschen")
        frage.setText("Soll der Kontakt %s wirklich geloescht "
                      "werden?" % name)
        frage.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        frage.setDefaultButton(QMessageBox.No)
        if frage.exec() != QMessageBox.Yes:
            _melde_zustand(self._buch_liste, "Nichts geloescht")
            return

        try:
            import assi_telefonbuch as BUCH
            anzahl, namen = BUCH.loeschen(name)
        except Exception as fehler:
            _melde_zustand(self._buch_liste,
                           "Nicht geloescht: %s" % fehler)
            return

        self._buch_fuellen()
        if anzahl == 1:
            _melde_zustand(self._buch_liste, "%s geloescht" % namen[0])
        else:
            _melde_zustand(self._buch_liste,
                           "Nichts geloescht, es passte nicht genau "
                           "einer")

    def _buch_einlesen(self):
        """Holt die Kontakte aus Fritzbox und Downloads."""
        try:
            import assi_telefonbuch as BUCH
            neu, weg = BUCH.aus_fritzbox()
            meldung = "Aus der Fritzbox %d uebernommen" % neu
        except Exception as fehler:
            _melde_zustand(self._buch_liste,
                           "Fritzbox nicht erreichbar: %s" % fehler)
            return

        # Eine Kontaktdatei aus Google, falls eine in Downloads
        # liegt. Der Weg dorthin: contacts.google.com, links
        # Exportieren, alle Kontakte, Google CSV oder vCard.
        try:
            import telefonbuch_einlesen as EINLESEN
            dateien = EINLESEN.kontaktdateien()
        except Exception:
            dateien = []

        if dateien:
            pfad = dateien[0]
            try:
                if pfad.lower().endswith(".vcf"):
                    zahl, _, fehlertext = BUCH.aus_vcard(pfad)
                else:
                    zahl, _, fehlertext = BUCH.aus_google_csv(pfad)
                if fehlertext:
                    meldung += ", Kontaktdatei nicht lesbar"
                else:
                    meldung += ", aus der Kontaktdatei %d" % zahl
            except Exception:
                meldung += ", Kontaktdatei nicht lesbar"
        else:
            meldung += ", keine Kontaktdatei in Downloads"

        self._buch_fuellen()
        _melde_zustand(self._buch_liste, meldung)

    # PATCH-MARKE einstellungenfarben

    # Welches Wort in einer Beschriftung welche Farbe ergibt.
    # Die Reihenfolge zaehlt: Der erste Treffer gewinnt, deshalb
    # steht das Genauere oben. Neustart vor start, sonst waere
    # ein Neustart-Knopf gruen wie ein harmloses Starten.
    # PATCH-MARKE farbnachtrag
    FARBWORTE = (
        ("neustart", "starten"),
        ("verbinden", "suchen"),
        ("anhoer", "suchen"),
        ("anhör", "suchen"),
        ("verwerfen", "abbrechen"),
        ("speicher", "speichern"),
        ("uebernehm", "speichern"),
        ("übernehm", "speichern"),
        ("bearbeit", "bearbeiten"),
        ("aender", "bearbeiten"),
        ("änder", "bearbeiten"),
        ("eintrag", "eintragen"),
        ("hinzu", "eintragen"),
        ("neu", "eintragen"),
        ("loesch", "loeschen"),
        ("lösch", "loeschen"),
        ("entfern", "loeschen"),
        ("beenden", "loeschen"),
        ("einlesen", "einlesen"),
        ("holen", "einlesen"),
        ("hol", "einlesen"),
        ("such", "suchen"),
        ("pruef", "suchen"),
        ("prüf", "suchen"),
        ("test", "suchen"),
        ("oeffn", "einstellungen"),
        ("öffn", "einstellungen"),
        ("abbrech", "abbrechen"),
        ("schliess", "abbrechen"),
        ("schließ", "abbrechen"),
        ("zurueck", "abbrechen"),
        ("zurück", "abbrechen"),
    )

    def _farbe_fuer_knopf(self, beschriftung):
        """Die Rolle, die zu einer Beschriftung passt."""
        klein = (beschriftung or "").lower()
        for wort, rolle in self.FARBWORTE:
            if wort in klein:
                return rolle
        return "abbrechen"

    def _reiter_rollbar(self):
        """Legt jeden Reiter in einen Rollbereich.

        Passt der Inhalt bei kleiner Fensterhoehe nicht
        mehr, wird gerollt, statt dass das Fenster das
        Verkleinern verweigert. Der Tastaturfokus rollt
        von selbst mit - fuer die Bedienung ohne Maus
        aendert sich also nichts."""
        from PySide6.QtWidgets import QScrollArea

        for stelle in range(self.reiter.count()):
            inhalt = self.reiter.widget(stelle)
            if isinstance(inhalt, QScrollArea):
                continue
            beschriftung = self.reiter.tabText(stelle)
            rollbereich = QScrollArea()
            rollbereich.setWidgetResizable(True)
            rollbereich.setFrameShape(QScrollArea.NoFrame)
            rollbereich.setAccessibleName(
                "Reiter %s" % beschriftung)
            # PATCH-MARKE alles-skaliert
            # Erst herausnehmen, dann umhaengen. Umgekehrt
            # nimmt das Umhaengen den Inhalt schon aus dem
            # Reiterwerk, Qt entfernt den leeren Reiter selbst,
            # die Nummern verschieben sich - und das folgende
            # Entfernen trifft den naechsten. Drei Reiter
            # standen danach leer da.
            self.reiter.removeTab(stelle)
            rollbereich.setWidget(inhalt)
            self.reiter.insertTab(stelle, rollbereich,
                                  beschriftung)
        self.reiter.setCurrentIndex(0)

    def _alles_faerben(self):
        """Faerbt jeden Knopf im Fenster nach seiner Handlung.

        Knoepfe, die schon eine Rolle vermerkt haben, bleiben
        unberuehrt - dort ist die Zuordnung von Hand gemacht und
        genauer als das Raten ueber die Beschriftung."""
        from PySide6.QtWidgets import QPushButton, QSizePolicy

        try:
            import assi_farben as FARBEN
        except Exception as fehler:
            print("Farbschema nicht geladen: %s" % fehler)
            return

        faktor = FARBEN.faktor_fuer(self.width(), self.height())

        for knopf in self.findChildren(QPushButton):
            if not knopf.property("farbrolle"):
                rolle = self._farbe_fuer_knopf(knopf.text())
                FARBEN.faerben(knopf, rolle, faktor)
            # Damit das Fenster sich verkleinern laesst: Ohne
            # das fordern sechs Knoepfe mit grosser Schrift in
            # einer Zeile mehr Breite, als das Fenster hergeben
            # darf, und Qt sperrt das Verkleinern ganz.
            # Nicht Ignored und nicht Breite eins: Damit
            # druecken dehnbare Nachbarn den Knopf auf
            # wenige Pixel zusammen, und ein Farbfleck von
            # drei Pixeln ist keine Farbe mehr. Mit fester
            # Untergrenze von siebzig Pixeln wiederum war
            # die Beschriftung abgeschnitten - aus
            # Eintragen wurde ntrage.
            #
            # Deshalb richtet sich die Breite danach, wie
            # breit der Text tatsaechlich ist.
            # PATCH-MARKE feinschliff
            # Gemessen wird mit der Schrift, die der Knopf
            # nach dem Faerben wirklich traegt - vorher
            # wurde mit der alten, kleineren gemessen und
            # aus Eintragen wurde Eintrager.
            breit = knopf.fontMetrics().horizontalAdvance(
                knopf.text() or "")
            knopf.setMinimumWidth(
                max(int(round(60 * faktor)),
                    int(round(breit * 1.15))
                    + int(round(52 * faktor))))
            knopf.setMinimumHeight(int(round(34 * faktor)))
            knopf.setSizePolicy(QSizePolicy.Preferred,
                                QSizePolicy.Preferred)

        FARBEN.skalieren(self, faktor)

    def showEvent(self, ereignis):
        """Beim ersten Anzeigen alles faerben.

        Die untere Leiste mit Speichern, Verwerfen und
        Neustart wird erst gebaut, nachdem die Reiter
        stehen. Ein Faerbeaufruf nach dem letzten Reiter
        kam deshalb zu frueh und liess ausgerechnet die
        wichtigsten Knoepfe grau."""
        super().showEvent(ereignis)
        if not getattr(self, "_schon_gefaerbt", False):
            self._schon_gefaerbt = True
            try:
                self._reiter_rollbar()
                self._alles_faerben()
                self.reiter.currentChanged.connect(
                    self._leiste_anpassen)
                self._leiste_anpassen()
            except Exception as fehler:
                print("Faerben: %s" % fehler)

    # PATCH-MARKE gesamtgroesse

    def _gesamtgroesse_setzen(self):
        """Setzt die Schriftgroesse des ganzen Fensters.

        Alles darin erbt sie: Beschriftungen, Eingabefelder,
        Listenzeilen, Reiterzungen. Dadurch schrumpft und
        waechst das Fenster als Ganzes, statt dass nur die
        Knoepfe sich bewegen und der Rest stehenbleibt."""
        try:
            import assi_farben as FARBEN
            faktor = FARBEN.faktor_fuer(self.width(), self.height())
        except Exception:
            return

        # Elf Punkt ist die Groesse bei Faktor eins.
        punkte = max(9, min(int(round(11 * faktor)), 40))

        schrift = self.font()
        if schrift.pointSize() == punkte:
            return
        schrift.setPointSize(punkte)
        self.setFont(schrift)

        # Die Reiterzungen erben nicht zuverlaessig, wenn das
        # Fenster schon steht - sie bekommen ihre Schrift
        # deshalb ausdruecklich.
        try:
            zungen = self.reiter.font()
            zungen.setPointSize(punkte)
            self.reiter.setFont(zungen)
        except Exception:
            pass

        # Die Liste bekommt eine Untergrenze, die mitwaechst:
        # etwa drei Zeilen. Fest gesetzte sechzig Pixel waeren
        # bei grosser Schrift eine einzige halbe Zeile.
        try:
            self._buch_liste.setMinimumHeight(
                int(round(punkte * 4.5)))
        except Exception:
            pass

        # Der Anwendungsstil setzt font-size 13pt fest. Ein
        # Stylesheet ueberstimmt immer die vererbte Schrift -
        # deshalb blieb bisher alles gross, egal was am Fenster
        # eingestellt war. Dieser Stil hier liegt naeher am
        # Element und gewinnt dadurch.
        #
        # Gesetzt werden nur Groessen, keine Farben: Das dunkle
        # Aussehen kommt weiter aus dem Anwendungsstil.
        kante = max(14, int(round(punkte * 1.8)))
        self.setStyleSheet(
            "QWidget { font-size: %(punkte)dpt; }"
            "QLabel { font-size: %(punkte)dpt; }"
            "QLineEdit {"
            " font-size: %(punkte)dpt;"
            " padding: %(polster)dpx; }"
            "QListWidget { font-size: %(punkte)dpt; }"
            "QComboBox {"
            " font-size: %(punkte)dpt;"
            " padding: %(polster)dpx; }"
            "QTabBar::tab {"
            " font-size: %(punkte)dpt;"
            " padding: %(polster)dpx %(quer)dpx;"
            " min-height: %(zunge)dpx; }"
            "QCheckBox {"
            " font-size: %(punkte)dpt;"
            " spacing: %(luft)dpx; }"
            "QCheckBox::indicator {"
            " width: %(kante)dpx; height: %(kante)dpx;"
            " background: #FFFFFF;"
            " border: %(rand)dpx solid #1A1A1A;"
            " border-radius: %(ecke)dpx; }"
            % {"punkte": punkte,
               "kante": kante,
               "polster": max(3, int(round(punkte * 0.5))),
               "quer": max(6, int(round(punkte * 1.2))),
               "zunge": max(18, int(round(punkte * 2.2))),
               "rand": max(2, int(round(punkte * 0.22))),
               "ecke": max(2, int(round(punkte * 0.25))),
               "luft": max(5, int(round(punkte * 0.7)))})

    def resizeEvent(self, ereignis):
        """Beim Ziehen wachsen Schrift und Knoepfe mit.

        Der Benutzer zieht das Fenster gross, wenn er genau hinsehen
        will, und klein, wenn es nur nebenher laeuft. Waechst
        dabei nur der leere Platz, ist nichts gewonnen."""
        super().resizeEvent(ereignis)
        try:
            self._gesamtgroesse_setzen()
            import assi_farben as FARBEN
            FARBEN.skalieren(self)
        except Exception:
            # Ein Fehler beim Faerben darf das Fenster nicht
            # mitreissen - es ist Aussehen, nicht Funktion.
            pass

    def _bau_freigaben(self):
        seite = QWidget()
        seite.setAccessibleName("Reiter Freigaben")
        form = QVBoxLayout(seite)
        self._freigaben_kaesten = {}
        freigaben = self._daten.get("freigaben", {})
        vorheriges = None
        for schluessel, titel in FREIGABEN_FELDER:
            kasten = QCheckBox(titel)
            kasten.setAccessibleName(f"Freigabe {titel}")
            kasten.setAccessibleDescription(
                f"Legt fest, ob Lisa auf {titel} zugreifen darf.")
            kasten.setChecked(bool(freigaben.get(schluessel, False)))
            kasten.stateChanged.connect(
                lambda z, t=titel, w=kasten: _melde_zustand(
                    w, f"{t} {'aktiviert' if z else 'deaktiviert'}"))
            form.addWidget(kasten)
            self._freigaben_kaesten[schluessel] = kasten
            if vorheriges is not None:
                self.setTabOrder(vorheriges, kasten)
            vorheriges = kasten
        form.addStretch(1)
        self.reiter.addTab(seite, "Freigaben")

    # -- Reiter Name ------------------------------------------------

    def _bau_name(self):
        """Wie das Programm heisst, wen es anspricht, worauf es hoert.

        Der wichtigste Reiter fuer einen neuen Nutzer: Ohne ihn muesste
        er einstellungen.json von Hand bearbeiten. Die Taufe gehoert
        dem, der das Programm benutzt."""
        seite = QWidget()
        seite.setAccessibleName("Reiter Name")
        form = QFormLayout(seite)

        self.feld_name = QLineEdit(self._daten.get("name", "Assistent"))
        self.feld_name.setAccessibleName("Name des Programms")
        self.feld_name.setAccessibleDescription(
            "Wie das Programm heissen soll. Steht im Fenstertitel und "
            "in seinen Antworten.")
        form.addRow("Das Programm heisst:", self.feld_name)

        self.feld_nutzer = QLineEdit(self._daten.get("nutzer", ""))
        self.feld_nutzer.setAccessibleName("Anrede des Nutzers")
        self.feld_nutzer.setAccessibleDescription(
            "Wie das Programm dich ansprechen soll. Bleibt das Feld "
            "leer, redet es ohne Namen.")
        form.addRow("Es nennt mich:", self.feld_nutzer)

        self.combo_weckwort = QComboBox()
        self.combo_weckwort.setAccessibleName("Weckwort")
        self.combo_weckwort.setAccessibleDescription(
            "Worauf das Programm hoert. Die Auswahl richtet sich nach "
            "den vorhandenen Klangmodellen.")
        self._weckwort_auswahl_laden(self._daten)
        form.addRow("Ich rufe es mit:", self.combo_weckwort)

        eigenes = QPushButton("Eigenes Weckwort")
        eigenes.setAccessibleName("Eigenes Weckwort")
        eigenes.setAccessibleDescription(
            "Öffnet den Dialog zum Aufnehmen, Trainieren und Testen.")
        eigenes.clicked.connect(self._eigenes_weckwort)
        form.addRow("", eigenes)

        self.setTabOrder(self.feld_name, self.feld_nutzer)
        self.setTabOrder(self.feld_nutzer, self.combo_weckwort)
        self.setTabOrder(self.combo_weckwort, eigenes)

        self.reiter.addTab(seite, "Name")

    def _weckwort_auswahl_laden(self, daten):
        self.combo_weckwort.clear()
        for titel in EINST.FESTE_WECKWOERTER.values():
            self.combo_weckwort.addItem(titel, "fest")
        konfig = EINST.weckwort_konfig(daten)
        gewaehlt = konfig["name"]
        if konfig["art"] == "frei":
            gewaehlt = f"{gewaehlt} (frei)"
            self.combo_weckwort.addItem(gewaehlt, "frei")
        elif self.combo_weckwort.findText(gewaehlt) < 0:
            self.combo_weckwort.addItem(gewaehlt, "fest")
        self.combo_weckwort.setCurrentIndex(self.combo_weckwort.findText(gewaehlt))
        self._weckwort_auswahl = self.combo_weckwort.currentIndex()

    def _eigenes_weckwort(self):
        from assi_feld_weckwort_training import oeffnen

        vorher = EINST.weckwort_konfig()
        oeffnen(self)
        nachher = EINST.weckwort_konfig()
        if vorher != nachher:
            self._weckwort_auswahl_laden({"weckwort": nachher})

    # -- Reiter Schluessel ------------------------------------------------

    def _bau_schluessel(self):
        seite = QWidget()
        seite.setAccessibleName("Reiter Schluessel")
        form = QVBoxLayout(seite)
        self._schluessel_felder = {}
        vorheriges = None
        for umgebungsname, titel in SCHLUESSEL_FELDER:
            gruppe = QGroupBox(titel)
            gruppe.setAccessibleName(f"Schluessel {titel}")
            zeile = QHBoxLayout(gruppe)

            feld = QLineEdit(self._env.get(umgebungsname, ""))
            feld.setEchoMode(QLineEdit.EchoMode.Password)
            feld.setAccessibleName(f"Schluessel {titel} Eingabe")
            feld.setAccessibleDescription(
                f"API-Schluessel fuer {titel}. Verdeckt, bis die "
                "Sichtbarkeit eingeschaltet wird.")
            zeile.addWidget(feld, 1)

            sichtbar = QCheckBox("Sichtbar")
            sichtbar.setAccessibleName(f"Schluessel {titel} sichtbar machen")
            sichtbar.setAccessibleDescription(
                f"Zeigt den Schluessel fuer {titel} im Klartext.")

            def _umschalten(z, f=feld, w=sichtbar, t=titel):
                f.setEchoMode(QLineEdit.EchoMode.Normal if z
                              else QLineEdit.EchoMode.Password)
                _melde_zustand(w, f"{t} Schluessel "
                               f"{'sichtbar' if z else 'verdeckt'}")

            sichtbar.stateChanged.connect(_umschalten)
            zeile.addWidget(sichtbar)

            pruefen = QPushButton("Pruefen")
            pruefen.setAccessibleName(f"Schluessel {titel} pruefen")
            pruefen.setAccessibleDescription(
                f"Testet die Verbindung mit dem eingetragenen {titel}-Schluessel.")
            pruefen.clicked.connect(
                lambda _=False, f=feld, t=titel: self._schluessel_pruefen(t, f))
            zeile.addWidget(pruefen)

            # Ein Knopf, der die Seite des Anbieters oeffnet. Eine
            # Adresse abzutippen, die man nicht sieht, ist eine
            # Fehlerquelle - ein Knopf ist eindeutig.
            holen = QPushButton("Schluessel holen")
            holen.setAccessibleName(
                f"Schluessel {titel} beim Anbieter holen")
            holen.setAccessibleDescription(
                f"Oeffnet die Seite von {titel} im Browser, auf der "
                "sich ein neuer Schluessel anlegen laesst.")
            holen.clicked.connect(
                lambda _=False, t=titel: self._anbieter_oeffnen(t))
            zeile.addWidget(holen)

            form.addWidget(gruppe)
            self._schluessel_felder[umgebungsname] = feld

            for w in (feld, sichtbar, pruefen, holen):
                if vorheriges is not None:
                    self.setTabOrder(vorheriges, w)
                vorheriges = w

        form.addStretch(1)
        self.reiter.addTab(seite, "Schluessel")

    def _anbieter_oeffnen(self, anbieter):
        """Oeffnet die Seite, auf der sich der Schluessel erneuern laesst.

        Ueber den Standardbrowser des Systems - so landet der Benutzer dort,
        wo er ohnehin angemeldet ist."""
        adresse = ANBIETER_SEITEN.get(anbieter)
        if not adresse:
            self.status.setText(f"Fuer {anbieter} kenne ich keine Seite.")
            return
        import webbrowser
        try:
            webbrowser.open(adresse)
            self.status.setText(
                f"Die Seite von {anbieter} wird im Browser geoeffnet.")
            _melde_zustand(self.status, f"Seite von {anbieter} geoeffnet")
        except Exception as e:
            self.status.setText(f"Der Browser liess sich nicht oeffnen: {e}")

    def _schluessel_pruefen(self, anbieter, feld):
        faden = PruefFaden(anbieter, feld.text().strip())
        faden.fertig.connect(self._schluessel_ergebnis)
        self._faeden.append(faden)
        self.status.setText(f"Pruefe {anbieter} ...")
        _melde_zustand(self.status, f"Pruefe {anbieter}")
        faden.start()

    def _schluessel_ergebnis(self, anbieter, ok, text):
        meldung = f"{anbieter}: {text}"
        self.status.setText(meldung)
        _melde_zustand(self.status, meldung)

    # -- Reiter Stimme ------------------------------------------------

    def _bau_stimme(self):
        seite = QWidget()
        seite.setAccessibleName("Reiter Stimme")
        form = QFormLayout(seite)

        stimme = self._daten.get("stimme", {})

        self.combo_stimme = QComboBox()
        self.combo_stimme.setAccessibleName("Auswahl der Stimme")
        self.combo_stimme.setAccessibleDescription(
            "Waehlt, mit welcher Stimme Lisa spricht.")
        self.combo_stimme.addItems(STIMMEN)
        vorname = stimme.get("name", STIMMEN[0])
        if vorname not in STIMMEN:
            self.combo_stimme.addItem(vorname)
        self.combo_stimme.setCurrentText(vorname)
        form.addRow("Stimme:", self.combo_stimme)

        self.schieber_geschwindigkeit = QSlider(Qt.Orientation.Horizontal)
        self.schieber_geschwindigkeit.setRange(-50, 50)
        self.schieber_geschwindigkeit.setValue(int(stimme.get("geschwindigkeit", 0)))
        self.schieber_geschwindigkeit.setAccessibleName("Sprechgeschwindigkeit")
        self.schieber_geschwindigkeit.setAccessibleDescription(
            "Minus fuenfzig ist langsamer, plus fuenfzig ist schneller, "
            "null ist die normale Geschwindigkeit.")
        self.schieber_geschwindigkeit.valueChanged.connect(
            lambda v: _melde_zustand(
                self.schieber_geschwindigkeit, f"Geschwindigkeit {v}"))
        form.addRow("Geschwindigkeit:", self.schieber_geschwindigkeit)

        self.feld_testsatz = QLineEdit(stimme.get("testsatz", "So klingt meine Stimme."))
        self.feld_testsatz.setAccessibleName("Testsatz")
        self.feld_testsatz.setAccessibleDescription(
            "Text, der bei der Schaltflaeche Anhoeren gesprochen wird.")
        form.addRow("Testsatz:", self.feld_testsatz)

        self.btn_anhoeren = QPushButton("Anhoeren")
        self.btn_anhoeren.setAccessibleName("Stimme anhoeren")
        self.btn_anhoeren.setAccessibleDescription(
            "Spricht den Testsatz mit der ausgewaehlten Stimme.")
        self.btn_anhoeren.clicked.connect(self._stimme_testen)
        form.addRow("", self.btn_anhoeren)

        self.setTabOrder(self.combo_stimme, self.schieber_geschwindigkeit)
        self.setTabOrder(self.schieber_geschwindigkeit, self.feld_testsatz)
        self.setTabOrder(self.feld_testsatz, self.btn_anhoeren)

        self.reiter.addTab(seite, "Stimme")

    def _stimme_testen(self):
        try:
            import assi_stimme
            import assi_ton
        except Exception as e:
            self.status.setText(f"Stimme kann nicht getestet werden: {e}")
            return
        try:
            # Die richtigen Namen sind _erzeugen und play. Die frueher
            # hier stehenden erzeugen und abspielen gibt es nicht -
            # sie waren geraten und der Test schlug immer fehl.
            text = self.feld_testsatz.text() or "So klingt meine Stimme."
            stimme = self.combo_stimme.currentText()
            pfad = assi_stimme._dateiname(text, stimme)
            import os
            if not os.path.exists(pfad):
                if not assi_stimme._erzeugen(text, stimme, pfad):
                    self.status.setText(
                        "Die Sprachdatei liess sich nicht erzeugen.")
                    return
            assi_ton.DIENST.play(pfad)
            self.status.setText("Testsatz wird gesprochen.")
        except Exception as e:
            self.status.setText(f"Fehler beim Test: {e}")

    # -- Reiter Fritzbox ------------------------------------------------

    def _bau_fritzbox(self):
        seite = QWidget()
        seite.setAccessibleName("Reiter Fritzbox")
        form = QFormLayout(seite)

        self.feld_fritz_adresse = QLineEdit(self._fritz.get("FRITZ_ADRESSE", ""))
        self.feld_fritz_adresse.setAccessibleName("Fritzbox Adresse")
        self.feld_fritz_adresse.setAccessibleDescription(
            "Netzwerkadresse der Fritzbox, zum Beispiel http://fritz.box:49000.")
        form.addRow("Adresse:", self.feld_fritz_adresse)

        self.feld_fritz_benutzer = QLineEdit(self._fritz.get("FRITZ_BENUTZER", ""))
        self.feld_fritz_benutzer.setAccessibleName("Fritzbox Benutzername")
        self.feld_fritz_benutzer.setAccessibleDescription(
            "Benutzername der Fritzbox. Im Kennwort-Modus bleibt das Feld leer.")
        form.addRow("Benutzername:", self.feld_fritz_benutzer)

        self.feld_fritz_passwort = QLineEdit(self._fritz.get("FRITZ_PASSWORT", ""))
        self.feld_fritz_passwort.setEchoMode(QLineEdit.EchoMode.Password)
        self.feld_fritz_passwort.setAccessibleName("Fritzbox Passwort")
        self.feld_fritz_passwort.setAccessibleDescription(
            "Kennwort der Fritzbox. Wird nie im Klartext angezeigt.")
        form.addRow("Passwort:", self.feld_fritz_passwort)

        self.btn_fritz_verbinden = QPushButton("Verbinden")
        self.btn_fritz_verbinden.setAccessibleName("Fritzbox verbinden")
        self.btn_fritz_verbinden.setAccessibleDescription(
            "Testet die Verbindung zur Fritzbox mit den eingetragenen Daten.")
        self.btn_fritz_verbinden.clicked.connect(self._fritzbox_pruefen)
        form.addRow("", self.btn_fritz_verbinden)

        self.setTabOrder(self.feld_fritz_adresse, self.feld_fritz_benutzer)
        self.setTabOrder(self.feld_fritz_benutzer, self.feld_fritz_passwort)
        self.setTabOrder(self.feld_fritz_passwort, self.btn_fritz_verbinden)

        self.reiter.addTab(seite, "Fritzbox")

    def _fritzbox_pruefen(self):
        faden = FritzboxFaden(
            self.feld_fritz_adresse.text().strip(),
            self.feld_fritz_benutzer.text().strip(),
            self.feld_fritz_passwort.text())
        faden.fertig.connect(self._fritzbox_ergebnis)
        self._faeden.append(faden)
        self.status.setText("Pruefe Fritzbox ...")
        _melde_zustand(self.status, "Pruefe Fritzbox")
        faden.start()

    def _fritzbox_ergebnis(self, ok, text):
        self.status.setText(f"Fritzbox: {text}")
        _melde_zustand(self.status, f"Fritzbox: {text}")

    # -- Aktionen ------------------------------------------------

    def _sammle_daten(self):
        freigaben = {k: kasten.isChecked()
                     for k, kasten in self._freigaben_kaesten.items()}
        stimme = {
            "name": self.combo_stimme.currentText(),
            "geschwindigkeit": self.schieber_geschwindigkeit.value(),
            "testsatz": self.feld_testsatz.text(),
        }
        weckwort = EINST.weckwort_konfig()
        if (self.combo_weckwort.currentIndex() != self._weckwort_auswahl
                and self.combo_weckwort.currentData() == "fest"):
            weckwort.update(art="fest", name=self.combo_weckwort.currentText())
        return {
            "freigaben": freigaben,
            "stimme": stimme,
            "name": self.feld_name.text().strip() or "Assistent",
            "nutzer": self.feld_nutzer.text().strip(),
            "weckwort": weckwort,
        }

    def _speichern(self):
        daten = EINST.lade_einstellungen()
        daten.update(self._sammle_daten())
        EINST.speichere_einstellungen(daten)
        self._weckwort_auswahl_laden(daten)

        schluessel_werte = {k: feld.text().strip()
                             for k, feld in self._schluessel_felder.items()}
        EINST.speichere_env(schluessel_werte)

        fritz_werte = {
            "FRITZ_ADRESSE": self.feld_fritz_adresse.text().strip(),
            "FRITZ_BENUTZER": self.feld_fritz_benutzer.text().strip(),
            "FRITZ_PASSWORT": self.feld_fritz_passwort.text(),
        }
        EINST.speichere_env_fritzbox(fritz_werte)

        self._daten = daten
        self.status.setText("Gespeichert.")
        _melde_zustand(self.status, "Einstellungen gespeichert")

    def _verwerfen(self):
        self._daten = EINST.lade_einstellungen()
        self._env = EINST.lade_env()
        self._fritz = EINST.lade_env_fritzbox()
        self._weckwort_auswahl_laden(self._daten)
        for schluessel, kasten in self._freigaben_kaesten.items():
            kasten.setChecked(bool(self._daten.get("freigaben", {}).get(schluessel, False)))
        for umgebungsname, feld in self._schluessel_felder.items():
            feld.setText(self._env.get(umgebungsname, ""))
        self.feld_fritz_adresse.setText(self._fritz.get("FRITZ_ADRESSE", ""))
        self.feld_fritz_benutzer.setText(self._fritz.get("FRITZ_BENUTZER", ""))
        self.feld_fritz_passwort.setText(self._fritz.get("FRITZ_PASSWORT", ""))
        self.status.setText("Aenderungen verworfen.")
        _melde_zustand(self.status, "Aenderungen verworfen")

    def _neustart(self):
        """PATCH-MARKE neustart-vollstaendig

        Frueher wurde eine zweite assi.py gestartet, waehrend die
        alte weiterlief. Zwei Assistenten griffen dann auf dasselbe
        Mikrofon zu, und der SIP-Dienst behielt seine alte, tote
        Verbindung - der neue Assistent meldete danach keine Anrufe
        mehr, ohne das zu sagen.

        Jetzt werden zuerst der laufende Assistent und der
        SIP-Dienst beendet, danach startet assistenz.bat alles neu.

        Beendet wird gezielt: nur Prozesse, deren Befehlszeile auf
        eine Datei im Assistenz-Ordner zeigt. Alle Python-Prozesse
        abzuschiessen wuerde fremde Programme mittreffen."""
        self._speichern()
        antwort = QMessageBox.question(
            self, "Neustart", "Den Assistenten jetzt neu starten?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if antwort != QMessageBox.StandardButton.Yes:
            return

        import subprocess
        ordner = EINST.basis()
        startdatei = os.path.join(ordner, "assistenz.bat")

        if not os.path.isfile(startdatei):
            self.status.setText("assistenz.bat nicht gefunden.")
            _melde_zustand(self.status, "Startdatei nicht gefunden")
            return

        # Erst die alten Prozesse weg. Schlaegt das fehl, wird
        # trotzdem gestartet - lieber zwei laufende Assistenten
        # als gar keiner.
        self._alte_prozesse_beenden(ordner)

        try:
            # Ueber die Eingabeaufforderung, weil assistenz.bat
            # eine Stapeldatei ist. Ohne eigenes Fenster.
            kennzeichen = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(["cmd.exe", "/c", startdatei],
                             cwd=ordner, creationflags=kennzeichen)
        except Exception as e:
            self.status.setText(f"Neustart fehlgeschlagen: {e}")
            _melde_zustand(self.status, "Neustart fehlgeschlagen")
            return

        QApplication.quit()

    def _alte_prozesse_beenden(self, ordner):
        """Beendet laufende Assistenz- und SIP-Prozesse.

        PATCH-MARKE neustart-vollstaendig
        Erkannt werden sie an ihrer Befehlszeile: Dort steht der
        Pfad des Skripts. Der eigene Prozess bleibt verschont,
        sonst wuerde sich das Einstellungsfenster selbst beenden,
        bevor es starten kann."""
        import subprocess
        eigene = os.getpid()
        gesucht = ("assi.py", "assi_sip.py")
        try:
            # Get-CimInstance liefert die Befehlszeile mit. Ohne
            # sie liesse sich der Assistent nicht von anderen
            # Python-Prozessen unterscheiden.
            befehl = (
                "Get-CimInstance Win32_Process "
                "| Where-Object { $_.Name -like 'python*' } "
                "| Select-Object ProcessId,CommandLine "
                "| ConvertTo-Csv -NoTypeInformation"
            )
            roh = subprocess.run(
                ["powershell", "-NoProfile", "-Command", befehl],
                capture_output=True, text=True, timeout=15)
            zeilen = (roh.stdout or "").splitlines()
        except Exception:
            return

        for zeile in zeilen:
            if ordner.lower() not in zeile.lower():
                continue
            if not any(name in zeile for name in gesucht):
                continue
            teile = zeile.split(",", 1)
            kennung = teile[0].strip().strip('"')
            if not kennung.isdigit():
                continue
            if int(kennung) == eigene:
                continue
            try:
                subprocess.run(["taskkill", "/PID", kennung, "/F"],
                               capture_output=True, timeout=10)
            except Exception:
                pass


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STIL)
    fenster = Einstellungsfenster()
    fenster.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
