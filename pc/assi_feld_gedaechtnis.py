"""Assistenz - der Bereich Gedaechtnis.

WAS HIER STEHT

Alles, was der Assistent ueber den Benutzer weiss. Neu eintragen,
vorlesen, einzeln loeschen.

ZWEI WEGE HINEIN

Der Assistent legt von selbst ab, was im Gespraech faellt und in
einem Jahr noch gilt. Daneben laesst sich hier von Hand
eintragen - was man nicht sagen mag oder was beim Sprechen
untergeht, kommt sonst nie hinein.

ZWEI ARTEN WIEGEN SCHWERER

Grundlage und Gesundheit stehen bei jedem Gespraech im
Systemtext, ohne dass jemand danach fragt. Wer dort viel
eintraegt, verteuert jede einzelne Antwort. Alles Uebrige wird
nur bei Bedarf nachgeschlagen. Das steht in der Beschreibung,
weil man es sonst nicht merkt.

SEHR AEHNLICHES ERSETZT

Steht schon etwas fast Gleiches da, wird es ersetzt statt ein
zweites Mal angelegt. Was dabei geschah, wird gesagt - neu,
ersetzt oder schon vorhanden.

GELOESCHT WIRD NUR NACH RUECKFRAGE

Mit Nein als Vorbelegung, in der Zeile selbst. Vorher wird der
ganze Eintrag vorgelesen. Wer nicht sieht, was verschwindet,
kann es nicht zurueckholen.

KEIN SPEICHERN-KNOPF

Eintragen und Loeschen wirken sofort. Ein Knopf, der nichts tut,
ist fuer einen blinden Nutzer schlimmer als kein Knopf.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

import assi_einstellungsfeld as FELD

WORT = "Ged\u00e4chtnis"
SCHLUESSEL = "e_gedaechtnis"

# Die Arten und was sie bedeuten. Die ersten beiden stehen immer
# im Systemtext.
ARTEN = [
    ("grundlage", "Grundlage - steht immer im Systemtext"),
    ("gesundheit", "Gesundheit - steht immer im Systemtext"),
    ("person", "Person - wer jemand ist"),
    ("vorliebe", "Vorliebe - was du magst"),
    ("abneigung", "Abneigung - was du nicht magst"),
    ("gewohnheit", "Gewohnheit - was du regelm\u00e4\u00dfig tust"),
    ("ort", "Ort - Adressen und Wege"),
    ("fakt", "Fakt - alles \u00dcbrige"),
]

# So viele Zeichen stehen auf dem Knopf. Der ganze Wortlaut steht
# im Namen fuer den Screenreader.
VORSCHAU = 70


class FeldGedaechtnis(FELD.Feld):

    def __init__(self, farbe, parent=None):
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self.knopf_speichern.setVisible(False)

        # ------------------------------------ Neuer Eintrag
        self.ueberschrift("Neuer Eintrag")

        self.feld_art = self.auswahl(
            [wort for _, wort in ARTEN])
        # Fakt ist die harmloseste Vorbelegung: Sie kostet nichts
        # im Systemtext.
        self.feld_art.setCurrentIndex(len(ARTEN) - 1)
        self.zeile("Art", self.feld_art,
                   "Grundlage und Gesundheit stehen bei jedem "
                   "Gespr\u00e4ch im Systemtext und kosten "
                   "dauerhaft.")

        self.feld_text = self.text_feld()
        self.feld_text.setPlaceholderText(
            "Ein bis zwei S\u00e4tze")
        self.zeile("Wortlaut", self.feld_text,
                   "So, dass der Satz in einem Jahr ohne "
                   "Zusammenhang verst\u00e4ndlich ist.")

        self.knopf_merken = self.knopf("Merken", "hinzufuegen",
                                       anhaengen=True)
        self.knopf_merken.beschriften(
            "Legt den Eintrag sofort ab.")
        self.knopf_merken.clicked.connect(self._merken)
        self.feld_text.returnPressed.connect(self._merken)

        self.abstand(2)

        # ------------------------------------ Bestand
        self.ueberschrift("Gespeichert")

        self.kopf = QLabel("", self._traeger)
        self.kopf.setFocusPolicy(Qt.NoFocus)
        self.kopf.setWordWrap(True)
        self.inhalt.addWidget(self.kopf)

        self._zeilen = []
        self._frage = None

        self.laden()

    # ------------------------------------------------ Bestand

    def _alle(self):
        try:
            import assi_gedaechtnis as GEDAECHTNIS
            return list(GEDAECHTNIS.alle() or [])
        except Exception:
            return []

    def _leeren(self):
        for stueck in self._zeilen:
            self.inhalt.removeWidget(stueck)
            stueck.setParent(None)
            stueck.deleteLater()
        self._zeilen = []
        self._frage = None

    # ------------------------------------------------ Eintragen

    def _merken(self):
        text = self.feld_text.text().strip()
        if not text:
            self.sagen.emit("Ohne Wortlaut lässt sich nichts "
                            "merken.")
            self.feld_text.setFocus(Qt.OtherFocusReason)
            return

        stelle = self.feld_art.currentIndex()
        art = ARTEN[stelle][0] if 0 <= stelle < len(ARTEN) else "fakt"

        try:
            import assi_gedaechtnis as GEDAECHTNIS
            vorgang, nummer = GEDAECHTNIS.merken(art, text)
        except Exception as fehler:
            self.sagen.emit("Merken scheiterte: %s" % fehler)
            return

        if vorgang == "neu":
            satz = "Gemerkt als %s, Nummer %s: %s" % (
                art, nummer, text)
        elif vorgang == "ersetzt":
            satz = ("Ein sehr aehnlicher Eintrag stand schon da "
                    "und wurde ersetzt, Nummer %s: %s"
                    % (nummer, text))
        elif vorgang == "vorhanden":
            satz = ("Das steht schon so im Gedächtnis, "
                    "Nummer %s." % nummer)
        else:
            satz = "Es wurde nichts gemerkt."

        self.feld_text.clear()
        self.sagen.emit(satz)
        self.laden()
        self.feld_text.setFocus(Qt.OtherFocusReason)

    # ------------------------------------------------ Laden

    def laden(self):
        self._leeren()
        eintraege = self._alle()

        if not eintraege:
            self._kopf_setzen(
                "Der Assistent hat noch nichts \u00fcber dich "
                "gespeichert.")
            return

        self._kopf_setzen(
            "%d Eintr\u00e4ge. Antippen liest vor, "
            "L\u00f6schen fragt nach." % len(eintraege))

        # Neueste zuerst - was zuletzt abgelegt wurde, wird am
        # ehesten gesucht.
        for eintrag in sorted(
                eintraege,
                key=lambda e: e.get("nummer") or 0,
                reverse=True):
            self._zeile_bauen(eintrag)

    def _kopf_setzen(self, text):
        self.kopf.setText(text)
        self.kopf.setAccessibleName(text)

    def _wortlaut(self, eintrag):
        art = str(eintrag.get("art") or "fakt")
        wann = str(eintrag.get("wann") or "")
        text = str(eintrag.get("text") or "")
        if wann:
            return "%s, vom %s: %s" % (art.capitalize(), wann, text)
        return "%s: %s" % (art.capitalize(), text)

    def _zeile_bauen(self, eintrag):
        reihe = QWidget(self._traeger)
        reihe.setObjectName("zeile")
        legen = QHBoxLayout(reihe)
        legen.setContentsMargins(0, 0, 0, int(8 * self.faktor))
        legen.setSpacing(12)

        voll = self._wortlaut(eintrag)
        kurz = (voll if len(voll) <= VORSCHAU
                else voll[:VORSCHAU] + "\u2026")

        lesen = FELD.Knopf(kurz, "anzeigen", reihe)
        lesen.skalieren(self.faktor)
        lesen.setAccessibleName(voll)
        lesen.beschriften("Liest den ganzen Eintrag vor.")
        lesen.clicked.connect(
            lambda _=False, satz=voll: self.sagen.emit(satz))
        legen.addWidget(lesen, 1)

        weg = FELD.Knopf("L\u00f6schen", "loeschen", reihe)
        weg.skalieren(self.faktor)
        weg.beschriften("Fragt nach und l\u00f6scht dann "
                        "unwiderruflich.")
        weg.clicked.connect(
            lambda _=False, e=eintrag, r=reihe: self._fragen(e, r))
        legen.addWidget(weg)

        self.inhalt.addWidget(reihe)
        self._zeilen.append(reihe)

    # ------------------------------------------------ Loeschen

    def _fragen(self, eintrag, reihe):
        """Die Rueckfrage erscheint in der Zeile selbst.

        Kein eigenes Fenster: Der Tastaturweg soll nicht
        abreissen, und ein Fenster hinter dem Feld bliebe
        unbemerkt."""
        if self._frage is not None:
            self._frage_weg()

        voll = self._wortlaut(eintrag)
        self.sagen.emit("Wirklich löschen? %s" % voll)

        frage = QWidget(self._traeger)
        frage.setObjectName("zeile")
        legen = QHBoxLayout(frage)
        legen.setContentsMargins(0, 0, 0, int(8 * self.faktor))
        legen.setSpacing(12)

        wort = QLabel("Wirklich l\u00f6schen?", frage)
        wort.setFocusPolicy(Qt.NoFocus)
        legen.addWidget(wort, 1)

        # Nein steht zuerst und bekommt den Fokus. Die
        # Vorbelegung ist immer die harmlose Antwort.
        nein = FELD.Knopf("Nein", "abbrechen", frage)
        nein.skalieren(self.faktor)
        nein.beschriften("L\u00e4sst den Eintrag stehen.")
        nein.clicked.connect(self._frage_weg)
        legen.addWidget(nein)

        ja = FELD.Knopf("Ja, l\u00f6schen", "loeschen", frage)
        ja.skalieren(self.faktor)
        ja.beschriften("L\u00f6scht unwiderruflich.")
        ja.clicked.connect(
            lambda _=False, e=eintrag: self._loeschen(e))
        legen.addWidget(ja)

        stelle = self.inhalt.indexOf(reihe)
        self.inhalt.insertWidget(stelle + 1, frage)
        self._zeilen.append(frage)
        self._frage = frage
        nein.setFocus(Qt.OtherFocusReason)

    def _frage_weg(self):
        if self._frage is None:
            return
        frage = self._frage
        self._frage = None
        if frage in self._zeilen:
            self._zeilen.remove(frage)
        self.inhalt.removeWidget(frage)
        frage.setParent(None)
        frage.deleteLater()

    def _loeschen(self, eintrag):
        nummer = eintrag.get("nummer")
        voll = self._wortlaut(eintrag)
        self._frage_weg()

        if nummer is None:
            self.sagen.emit("Der Eintrag hat keine Nummer und "
                            "lässt sich nicht löschen.")
            return
        try:
            import assi_gedaechtnis as GEDAECHTNIS
            GEDAECHTNIS.loeschen(nummer)
        except Exception as fehler:
            self.sagen.emit("Löschen scheiterte: %s" % fehler)
            return

        self.sagen.emit("Gelöscht: %s" % voll)
        self.laden()

    # ------------------------------------------------ Sichern

    def sichern(self):
        return ("Im Gedächtnis gibt es nichts zu speichern. "
                "Merken und Löschen wirken sofort.")

    # ------------------------------------------------ Groesse

    def skalieren(self, faktor):
        super().skalieren(faktor)
        for reihe in getattr(self, "_zeilen", []):
            for stueck in reihe.findChildren(FELD.Knopf):
                stueck.skalieren(self.faktor)
