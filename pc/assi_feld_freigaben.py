"""Assistenz - der Bereich Freigaben.

WAS HIER STEHT

Was der Assistent darf und was nicht. Neun Schalter, jeder
unabhaengig vom anderen - deshalb runde Kontrollkaestchen und
keine Radio-Knoepfe.

WAS HIER NICHT STEHT

Schalter fuer Dinge, die es noch nicht gibt. Kamera und Scanner
kommen erst, wenn sie gebaut sind. Ein Schalter, der nichts
schaltet, ist schlimmer als kein Schalter: Wer nicht nachsehen
kann, glaubt, etwas eingeschaltet zu haben.

WAS DIE SCHALTER BEDEUTEN

Die Beschreibung sagt in einem Satz, was jeder freigibt. Ein
Wort wie Smart Home allein sagt nicht, ob damit gelesen oder
geschaltet werden darf.

Beim Speichern wird gesagt, wie viele offen sind - nicht alle
neun einzeln aufgezaehlt. Wer es genau wissen will, geht die
Schalter mit dem Screenreader durch.
"""

import assi_einstellungen as EINSTELLUNGEN
import assi_einstellungsfeld as FELD

WORT = "Freigaben"
SCHLUESSEL = "e_freigaben"

HG_TITEL = "Zugriff auf HAUSGEMACHT: nur Einkaufszettel"
HG_KLARTEXT = ("Die Assistenz darf Artikel auf deinen HAUSGEMACHT-"
               "Einkaufszettel setzen. Auf nichts anderes in HAUSGEMACHT "
               "hat sie Zugriff.")

# Schluessel, Wort und was er wirklich freigibt. Die Reihenfolge
# aendert sich nicht, wenn etwas dazukommt - Neues geht ans Ende.
SCHALTER = [
    ("pc_zugriff", "PC-Zugriff",
     "Der Assistent darf Dateien und Programme auf diesem "
     "Rechner öffnen."),
    ("email", "E-Mail",
     "Der Assistent darf Nachrichten lesen und vorlesen."),
    ("kalender", "Kalender",
     "Der Assistent darf Termine lesen."),
    ("kontakte", "Kontakte",
     "Der Assistent darf das Telefonbuch lesen und "
     "erg\u00e4nzen."),
    ("drucker", "Drucker",
     "Der Assistent darf Dokumente drucken."),
    ("smart_home", "Smart Home",
     "Der Assistent darf Ger\u00e4te im Haus schalten."),
    ("fritzbox", "Fritzbox",
     "Der Assistent darf Telefonbuch und Anrufliste der "
     "Fritzbox lesen."),
    ("handy", "Handy",
     "Der Assistent darf mit dem Handy zusammenarbeiten."),
    ("hintergrundarbeit", "Hintergrundarbeit",
     "Der Assistent darf ungefragt im Hintergrund arbeiten, "
     "etwa Wetter und Nachrichten frisch halten."),
    ("internet", "Internet und Browser",
     "Der Assistent darf im Internet suchen und Internetseiten "
     "im Browser öffnen."),
    ("hausgemacht_autostart", "HAUSGEMACHT automatisch starten",
     "Beim Eintragen auf den Einkaufszettel darf der Assistent "
     "HAUSGEMACHT starten."),
]


class FeldFreigaben(FELD.Feld):

    def __init__(self, farbe, parent=None):
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        # Eigene, gut sichtbare Einwilligung: Zugriff auf HAUSGEMACHT,
        # nur Einkaufszettel. Ohne gespeichertes Ja gilt Nein.
        self.hg_titel = self.ueberschrift(HG_TITEL)
        self.hg_text = self.ueberschrift(HG_KLARTEXT)
        self.hg_text.setWordWrap(True)
        self.hg_schalter = self.kaestchen(HG_TITEL, False, HG_KLARTEXT)
        self.hg_zustand = self.ueberschrift("")
        self.hg_schalter.toggled.connect(self._hg_zustand_zeigen)
        self._hg_start = "offen"
        self.abstand()

        self.schalter = {}
        for schluessel, wort, beschreibung in SCHALTER:
            self.schalter[schluessel] = self.kaestchen(
                wort, False, beschreibung)


        self.laden()

    def _hg_zustand_zeigen(self, an=None):
        an = self.hg_schalter.isChecked() if an is None else an
        self.hg_zustand.setText("Zugriff auf HAUSGEMACHT ist %s."
                                % ("eingeschaltet" if an else "ausgeschaltet"))
        self.hg_schalter.setAccessibleDescription(
            "%s %s" % (HG_KLARTEXT, self.hg_zustand.text()))

    # ------------------------------------------------ Laden

    def laden(self):
        daten = EINSTELLUNGEN.lade_einstellungen()
        freigaben = daten.get("freigaben") or {}
        for schluessel, feld in self.schalter.items():
            feld.setChecked(bool(freigaben.get(schluessel, False)))
        self._hg_start = EINSTELLUNGEN.hausgemacht_verbinden()
        self.hg_schalter.setChecked(self._hg_start == "ja")
        self._hg_zustand_zeigen()

    # ------------------------------------------------ Sichern

    def sichern(self):
        daten = EINSTELLUNGEN.lade_einstellungen()
        freigaben = dict(daten.get("freigaben") or {})
        for schluessel, feld in self.schalter.items():
            freigaben[schluessel] = bool(feld.isChecked())
        daten["freigaben"] = freigaben
        # Eine noch offene Entscheidung bleibt offen, solange der
        # Schalter nicht angefasst wurde.
        an = bool(self.hg_schalter.isChecked())
        if an != (self._hg_start == "ja"):
            self._hg_start = "ja" if an else "nein"
            einkauf = dict(daten.get("einkauf") or {})
            einkauf["hausgemacht"] = self._hg_start
            daten["einkauf"] = einkauf
        EINSTELLUNGEN.speichere_einstellungen(daten)

        offen = sum(1 for feld in self.schalter.values()
                    if feld.isChecked())
        gesamt = len(self.schalter)
        if offen == 0:
            zusatz = "Keine Freigabe ist erteilt."
        elif offen == gesamt:
            zusatz = "Alle %d Freigaben sind erteilt." % gesamt
        else:
            zusatz = ("%d von %d Freigaben sind erteilt."
                      % (offen, gesamt))
        hg = ("Zugriff auf HAUSGEMACHT ist eingeschaltet, nur Einkaufszettel."
              if an else "Zugriff auf HAUSGEMACHT ist ausgeschaltet.")
        return "Freigaben gespeichert. %s %s" % (zusatz, hg)
