"""Assistenz - der Abschnitt "Weckwort anlernen" in "Stimme und Ton".

Hier lernt die Assistenz die Stimmen im Haushalt kennen, einmalig je
Person: Knopf "Person anlernen" (Name aus dem Feld, sonst "Person 1"),
die Liste der angelernten Personen mit Datum und Zahl der Aufnahmen, je
Person "Löschen" mit gesprochener Rückfrage, "Alles löschen", der
Schalter "Gelerntes Weckwort verwenden" und der Ordner mit den
Aufnahmen. Der Ablauf selbst (Aufnahme, Training) steht in
assi_anlernen und läuft über den Assistenten; diese Datei meldet nur
Wünsche nach oben und löscht nach klarem Ja.

Gespeichert werden nur kurze Ausschnitte des Weckworts und der Umgebung, lokal.
"""

import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

import assi_einstellungen as E
import assi_einstellungsfeld as FELD
import assi_stimmen as ST

_log = logging.getLogger("assistenz.feld_anlernen")

WORT = "Weckwort anlernen"
SCHLUESSEL = "e_anlernen"

DATENSCHUTZ = ("Kurze Aufnahmen von {wort} und der Umgebung bleiben auf "
               "diesem Rechner.")


def datum_gesprochen(datum):
    """2026-10-17 -> 17.10.2026 (leer bleibt leer)."""
    teile = str(datum or "").split("-")
    if len(teile) == 3:
        return "%s.%s.%s" % (teile[2], teile[1], teile[0])
    return str(datum or "")


def zeilen_text(person):
    n = person["aufnahmen"]
    return "%s, %s, %d %s" % (
        person["name"], datum_gesprochen(person["datum"]), n,
        "Aufnahme" if n == 1 else "Aufnahmen")


class FeldAnlernen(FELD.Feld):

    anlernen_angefordert = Signal(str)       # Name (leer: Standard)
    neu_lernen_angefordert = Signal()
    ja_nein_erwartet = Signal(object)

    def __init__(self, farbe, parent=None, personen=None, ordner=None):
        self._personen_fkt = personen or ST.personen_liste
        self._ordner_fkt = ordner or ST.wurzel
        self._eingebettet = False
        self._zeilen = []
        self._ladend = False
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self.datenschutz = QLabel("", self._traeger)
        self.datenschutz.setWordWrap(True)
        self.datenschutz.setFocusPolicy(Qt.NoFocus)
        self.inhalt.addWidget(self.datenschutz)

        self.feld_name = self.text_feld("")
        self.zeile("Name der Person", self.feld_name,
                   "Leer lassen, dann heißt sie Person 1, Person 2 und "
                   "so weiter.")
        self.knopf_anlernen = self.knopf("Person anlernen", "anlegen",
                                         anhaengen=True)
        self.knopf_anlernen.clicked.connect(self._anlernen)

        self.liste_titel = QLabel("Angelernte Personen", self._traeger)
        self.liste_titel.setObjectName("zwischen")
        self.liste_titel.setFocusPolicy(Qt.NoFocus)
        self.inhalt.addWidget(self.liste_titel)
        self._behaelter = QWidget(self._traeger)
        self._behaelter.setObjectName("traeger")
        self._liste = QVBoxLayout(self._behaelter)
        self._liste.setContentsMargins(0, 0, 0, 0)
        self.inhalt.addWidget(self._behaelter)

        self.knopf_alles = self.knopf("Alles löschen", "loeschen",
                                      anhaengen=True)
        self.knopf_alles.beschriften(
            "Löscht alle angelernten Aufnahmen und das gelernte Modell, "
            "nach einer Rückfrage.")
        self.knopf_alles.clicked.connect(self._alles_fragen)

        self.schalter_gelernt = self.kaestchen(
            "Gelerntes Weckwort verwenden", True,
            "Wenn an, nutzt die Assistenz das gelernte Stimmenmodell "
            "für ein festes Weckwort.")
        self.schalter_gelernt.toggled.connect(self._schalter_geaendert)

        self.ordner_zeile = QLabel("", self._traeger)
        self.ordner_zeile.setWordWrap(True)
        self.ordner_zeile.setFocusPolicy(Qt.NoFocus)
        self.ordner_zeile.setTextInteractionFlags(
            Qt.TextSelectableByMouse)
        self.inhalt.addWidget(self.ordner_zeile)

        self.laden()

    # ------------------------------------------------ Laden

    def laden(self):
        self._ladend = True
        try:
            wort = E.weckwort()
            fest = E.weckwort_konfig()["art"] == "fest"
            self.datenschutz.setText(DATENSCHUTZ.format(wort=wort))
            self.knopf_anlernen.setEnabled(fest)
            self.knopf_anlernen.beschriften(
                f"Etwa dreißig Sekunden {wort} sagen, dann normal sprechen, "
                "dann Ruhe." if fest else
                "Das Anlernen von Stimmen ist für feste Weckwörter verfügbar.")
            self.schalter_gelernt.setEnabled(fest)
            self._liste_neu()
            self.schalter_gelernt.setChecked(E.weckwort_gelernt_an())
            ordner = self._ordner_fkt()
            self.ordner_zeile.setText("Ordner mit den Aufnahmen: %s"
                                      % ordner)
            self.ordner_zeile.setAccessibleName(
                "Ordner mit den Aufnahmen: %s" % ordner)
        except Exception as fehler:
            _log.error("Anlernen laden: %s", type(fehler).__name__)
        finally:
            self._ladend = False

    def _liste_neu(self):
        for z in self._zeilen:
            if z["knopf"] is not None and z["knopf"] in self._knoepfe:
                self._knoepfe.remove(z["knopf"])
            z["widget"].setParent(None)
            z["widget"].deleteLater()
        self._zeilen = []
        personen = list(self._personen_fkt())
        if not personen:
            leer = QLabel("Noch niemand angelernt.", self._behaelter)
            leer.setFocusPolicy(Qt.NoFocus)
            self._liste.addWidget(leer)
            self._zeilen.append({"widget": leer, "knopf": None})
        for p in personen:
            self._zeile_bauen(p)
        vorhanden = bool(personen)
        self.knopf_alles.setEnabled(vorhanden)
        # Ohne Daten gibt es nichts zu verwenden: Schalter ausgegraut.
        self.schalter_gelernt.setEnabled(vorhanden)
        self._tab_folge()
        self.skalieren(self.faktor)

    def _zeile_bauen(self, person):
        zeile = QWidget(self._behaelter)
        zeile.setObjectName("zeile")
        waagerecht = QHBoxLayout(zeile)
        waagerecht.setContentsMargins(0, 0, 0, 0)
        text = QLabel(zeilen_text(person), zeile)
        text.setWordWrap(True)
        text.setFocusPolicy(Qt.NoFocus)
        knopf = FELD.Knopf("Löschen", "loeschen", zeile)
        knopf.setAccessibleName("Aufnahmen von %s löschen" % person["name"])
        knopf.beschriften("Löscht alle Aufnahmen von %s, nach einer "
                          "Rückfrage." % person["name"])
        knopf.clicked.connect(
            lambda _=False, p=person: self._loeschen_fragen(p))
        waagerecht.addWidget(text, 1)
        waagerecht.addWidget(knopf, 0)
        self._liste.addWidget(zeile)
        self._zeilen.append({"widget": zeile, "knopf": knopf})
        self._knoepfe.append(knopf)

    def _tab_folge(self):
        kette = [self.feld_name, self.knopf_anlernen]
        kette += [z["knopf"] for z in self._zeilen
                  if isinstance(z["knopf"], FELD.Knopf)]
        kette += [self.knopf_alles, self.schalter_gelernt,
                  self.knopf_zurueck, self.knopf_speichern, self.status]
        from PySide6.QtWidgets import QWidget as W
        for a, b in zip(kette, kette[1:]):
            W.setTabOrder(a, b)

    # ------------------------------------------------ Handlungen

    def _anlernen(self):
        self.anlernen_angefordert.emit(self.feld_name.text().strip())

    def _loeschen_fragen(self, person):
        self.sagen.emit("Alle Aufnahmen von %s löschen?" % person["name"])
        self.ja_nein_erwartet.emit(
            lambda ja, p=person: self._loeschen_antwort(ja, p))

    def _loeschen_antwort(self, ja, person):
        if not ja:
            return "Gut, ich lasse alles, wie es ist."
        try:
            ST.person_loeschen(person["kennung"], self._ordner_fkt())
        except Exception as fehler:
            _log.error("Löschen: %s", type(fehler).__name__)
            return "Das Löschen hat nicht geklappt."
        self.laden()
        self.neu_lernen_angefordert.emit()
        return "Die Aufnahmen von %s sind gelöscht." % person["name"]

    def _alles_fragen(self):
        self.sagen.emit("Alle Aufnahmen löschen?")
        self.ja_nein_erwartet.emit(self._alles_antwort)

    def _alles_antwort(self, ja):
        if not ja:
            return "Gut, ich lasse alles, wie es ist."
        try:
            ST.alles_loeschen(self._ordner_fkt())
        except Exception as fehler:
            _log.error("Alles löschen: %s", type(fehler).__name__)
            return "Das Löschen hat nicht geklappt."
        self.laden()
        return ("Alles gelöscht. Ich benutze wieder das Standardmodell.")

    def _schalter_geaendert(self, an):
        if self._ladend:
            return
        try:
            E.setze_weckwort_gelernt_an(an)
        except Exception as fehler:
            _log.error("Schalter speichern: %s", type(fehler).__name__)
            return
        self.sagen.emit("Gelerntes Weckwort %s." % ("an" if an else "aus"))

    def sichern(self):
        return ""

    def seite_oeffnen(self):
        """Beim Zeigen der Seite die Liste neu lesen (nach dem Anlernen
        stehen neue Personen da)."""
        self.laden()
