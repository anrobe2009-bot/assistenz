"""Assistenz - der Bereich Telefonbuch.

WAS HIER STEHT

Alle Kontakte mit ihren Nummern. Suchen, vorlesen, bearbeiten,
loeschen und neu einlesen - aus Google Kontakte oder aus der
Fritzbox.

JEDE NUMMER EINZELN

Ein Eintrag kann mehrere Nummern haben. Beim Vorlesen wird jede
mit ihrer Art genannt, damit klar ist, welche gewaehlt wuerde -
wer nur den Namen hoert, weiss nicht, ob das Handy oder das
Festnetz gemeint ist.

Die Vorwahl wird Ziffer fuer Ziffer gesprochen, der Rest in
Zweiergruppen. Elf einzelne Ziffern dauern laenger, als man
zuhoert.

BEARBEITEN OEFFNET IN DER ZEILE

Kein zweites Fenster. Name und jede Nummer stehen einzeln da,
jede mit ihrer Art. Eine einzelne Nummer laesst sich entfernen,
ohne den ganzen Eintrag zu verlieren - alte Handynummern sind
genau der Fall, der oft vorkommt.

Uebernommen wird erst auf Knopfdruck. Wer abbricht, aendert
nichts.

GELOESCHT WIRD NUR NACH RUECKFRAGE

Mit Nein als Vorbelegung, in der Zeile selbst. Vorher wird der
ganze Eintrag vorgelesen.

EINLESEN ERGAENZT, ES ERSETZT NICHT

Beide Wege legen nur an, was fehlt. Ein von Hand gepflegter
Eintrag geht dabei nicht verloren.
"""

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel,
                               QVBoxLayout, QWidget)

import assi_einstellungsfeld as FELD
import assi_telefonbuch as BUCH

WORT = "Telefonbuch"
SCHLUESSEL = "e_telefonbuch"

# So viele Eintraege werden auf einmal gezeigt. Wer mehr sucht,
# tippt in das Suchfeld - fuenfhundert Knoepfe zu bauen macht
# das Oeffnen zaeh.
HOECHSTENS = 60

# Die Arten einer Nummer. Netz kommt aus der Vorwahl, zuhause und
# arbeit vergibt der Nutzer.
ARTEN = ["mobil", "festnetz", "dienst", "zuhause", "arbeit"]


def _nummer_gesprochen(nummer):
    """Vorwahl einzeln, der Rest in Zweiergruppen."""
    ziffern = "".join(z for z in str(nummer or "") if z.isdigit())
    if not ziffern:
        return ""
    if ziffern.startswith("0"):
        schnitt = 5 if ziffern[:2] == "01" else 4
    else:
        schnitt = 3
    vorwahl = " ".join(ziffern[:schnitt])
    rest = ziffern[schnitt:]
    gruppen = [rest[i:i + 2] for i in range(0, len(rest), 2)]
    if len(gruppen) > 1 and len(gruppen[-1]) == 1:
        gruppen[-2] = gruppen[-2] + gruppen[-1]
        gruppen.pop()
    return (vorwahl + " " + " ".join(gruppen)).strip()


class FeldTelefonbuch(FELD.Feld):

    def __init__(self, farbe, parent=None):
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self.knopf_speichern.setVisible(False)

        self.feld_suche = self.text_feld()
        self.feld_suche.setPlaceholderText("Name eingeben")
        self.zeile("Suchen", self.feld_suche,
                   "Zeigt nur Kontakte, deren Name passt.")
        self.feld_suche.textChanged.connect(self._zeigen)

        self.kopf = QLabel("", self._traeger)
        self.kopf.setFocusPolicy(Qt.NoFocus)
        self.kopf.setWordWrap(True)
        self.inhalt.addWidget(self.kopf)

        self._zeilen = []
        self._zusatz = None
        self._bestand = []

        self.laden()

        self.abstand(2)
        self.ueberschrift("Kontakte einlesen")

        self.knopf_google = self.knopf(
            "Aus Google Kontakte", "einlesen", anhaengen=True)
        self.knopf_google.beschriften(
            "Liest die neueste CSV-Datei aus dem Download-Ordner "
            "ein und erg\u00e4nzt fehlende Kontakte.")
        self.knopf_google.clicked.connect(self._google)

        self.knopf_fritz = self.knopf(
            "Aus der Fritzbox", "einlesen", anhaengen=True)
        self.knopf_fritz.beschriften(
            "\u00dcbernimmt die Kontakte aus dem Telefonbuch der "
            "Fritzbox.")
        self.knopf_fritz.clicked.connect(self._fritzbox)

    # ------------------------------------------------ Laden

    def laden(self):
        try:
            self._bestand = list(BUCH.alle() or [])
        except Exception as fehler:
            self._bestand = []
            self.kopf.setText("Das Telefonbuch l\u00e4sst sich "
                              "nicht lesen: %s" % fehler)
            return
        self._zeigen()

    def _leeren(self):
        for stueck in self._zeilen:
            self.inhalt.removeWidget(stueck)
            stueck.setParent(None)
            stueck.deleteLater()
        self._zeilen = []
        self._zusatz = None

    def _passend(self):
        suche = self.feld_suche.text().strip().lower()
        if not suche:
            return list(self._bestand)
        return [eintrag for eintrag in self._bestand
                if suche in str(eintrag.get("name") or "").lower()]

    def _zeigen(self):
        self._leeren()
        treffer = self._passend()
        gesamt = len(self._bestand)

        if not gesamt:
            self._kopf_setzen("Das Telefonbuch ist leer.")
            return
        if not treffer:
            self._kopf_setzen(
                "Kein Kontakt passt. Insgesamt %d Eintr\u00e4ge."
                % gesamt)
            return

        if len(treffer) > HOECHSTENS:
            self._kopf_setzen(
                "%d von %d Eintr\u00e4gen, gezeigt werden die "
                "ersten %d. Suchfeld benutzen."
                % (len(treffer), gesamt, HOECHSTENS))
        else:
            self._kopf_setzen(
                "%d von %d Eintr\u00e4gen. Antippen liest vor."
                % (len(treffer), gesamt))

        for eintrag in treffer[:HOECHSTENS]:
            self._zeile_bauen(eintrag)

    def _kopf_setzen(self, text):
        self.kopf.setText(text)
        self.kopf.setAccessibleName(text)

    # ------------------------------------------------ Wortlaut

    def _wortlaut(self, eintrag):
        name = str(eintrag.get("name") or "ohne Namen")
        nummern = eintrag.get("nummern") or []
        if not nummern:
            return "%s, keine Nummer hinterlegt." % name
        teile = []
        for stueck in nummern:
            art = str(stueck.get("art") or "").strip()
            gesprochen = _nummer_gesprochen(stueck.get("nummer"))
            teile.append("%s: %s" % (art, gesprochen) if art
                         else gesprochen)
        return "%s. %s" % (name, ". ".join(teile))

    def _kurz(self, eintrag):
        name = str(eintrag.get("name") or "ohne Namen")
        anzahl = len(eintrag.get("nummern") or [])
        if anzahl == 1:
            return "%s, eine Nummer" % name
        return "%s, %d Nummern" % (name, anzahl)

    # ------------------------------------------------ Zeile

    def _zeile_bauen(self, eintrag):
        # PATCH-MARKE: farben-aus-schema-17-oktober
        # Der Name ueber die ganze Breite, darunter Bearbeiten und
        # Loeschen: Nebeneinander war der Name-Knopf schmaler als sein
        # Text ("zu schmal: 283, noetig 346").
        reihe = QWidget(self._traeger)
        reihe.setObjectName("zeile")
        legen = QGridLayout(reihe)
        legen.setContentsMargins(0, 0, 0, int(8 * self.faktor))
        legen.setSpacing(12)

        voll = self._wortlaut(eintrag)

        lesen = FELD.Knopf(self._kurz(eintrag), "anzeigen", reihe)
        lesen.skalieren(self.faktor)
        lesen.setAccessibleName(voll)
        lesen.beschriften("Liest Name und alle Nummern vor.")
        lesen.clicked.connect(
            lambda _=False, satz=voll: self.sagen.emit(satz))
        legen.addWidget(lesen, 0, 0, 1, 3)

        aendern = FELD.Knopf("Bearbeiten", "bearbeiten", reihe)
        aendern.skalieren(self.faktor)
        aendern.beschriften("\u00d6ffnet Name und Nummern zum "
                            "\u00c4ndern.")
        aendern.clicked.connect(
            lambda _=False, e=eintrag, r=reihe:
            self._bearbeiten(e, r))
        legen.addWidget(aendern, 1, 0)

        weg = FELD.Knopf("L\u00f6schen", "loeschen", reihe)
        weg.skalieren(self.faktor)
        weg.beschriften("Fragt nach und l\u00f6scht dann den "
                        "ganzen Eintrag.")
        weg.clicked.connect(
            lambda _=False, e=eintrag, r=reihe: self._fragen(e, r))
        legen.addWidget(weg, 1, 1)
        legen.setColumnStretch(2, 1)

        self.inhalt.insertWidget(
            self.inhalt.indexOf(self.kopf) + 1 + len(self._zeilen),
            reihe)
        self._zeilen.append(reihe)

    def _zusatz_weg(self):
        """Nimmt eine offene Maske oder Rueckfrage wieder weg."""
        if self._zusatz is None:
            return
        stueck = self._zusatz
        self._zusatz = None
        if stueck in self._zeilen:
            self._zeilen.remove(stueck)
        self.inhalt.removeWidget(stueck)
        stueck.setParent(None)
        stueck.deleteLater()

    def _einhaengen(self, stueck, reihe):
        stelle = self.inhalt.indexOf(reihe)
        self.inhalt.insertWidget(stelle + 1, stueck)
        self._zeilen.append(stueck)
        self._zusatz = stueck

    # ------------------------------------------------ Bearbeiten

    def _bearbeiten(self, eintrag, reihe):
        self._zusatz_weg()

        maske = QWidget(self._traeger)
        maske.setObjectName("zeile")
        aussen = QVBoxLayout(maske)
        aussen.setContentsMargins(0, int(6 * self.faktor), 0,
                                  int(10 * self.faktor))
        aussen.setSpacing(int(8 * self.faktor))

        self._ur_name = str(eintrag.get("name") or "")

        kopf = QHBoxLayout()
        kopf.setSpacing(12)
        wort = QLabel("Name", maske)
        wort.setFocusPolicy(Qt.NoFocus)
        kopf.addWidget(wort, 3)
        self._feld_name = self.text_feld(self._ur_name)
        self._feld_name.setParent(maske)
        self._feld_name.setAccessibleName("Name des Kontakts")
        kopf.addWidget(self._feld_name, 7)
        aussen.addLayout(kopf)

        # Jede Nummer eine eigene Zeile. Die Liste haelt die
        # Bedienelemente, damit sie beim Uebernehmen ausgelesen
        # werden koennen.
        self._nummernzeilen = []
        self._nummernkasten = QWidget(maske)
        self._nummernlage = QVBoxLayout(self._nummernkasten)
        self._nummernlage.setContentsMargins(0, 0, 0, 0)
        self._nummernlage.setSpacing(int(6 * self.faktor))
        aussen.addWidget(self._nummernkasten)

        for stueck in (eintrag.get("nummern") or []):
            self._nummernzeile(str(stueck.get("art") or ""),
                               str(stueck.get("nummer") or ""))
        if not self._nummernzeilen:
            self._nummernzeile("", "")

        leiste = QHBoxLayout()
        leiste.setSpacing(12)

        neu = FELD.Knopf("Nummer hinzuf\u00fcgen", "hinzufuegen",
                         maske)
        neu.skalieren(self.faktor)
        neu.beschriften("F\u00fcgt eine leere Zeile f\u00fcr eine "
                        "weitere Nummer an.")
        neu.clicked.connect(lambda _=False: self._nummernzeile("", ""))
        leiste.addWidget(neu)

        leiste.addStretch(1)

        ab = FELD.Knopf("Abbrechen", "abbrechen", maske)
        ab.skalieren(self.faktor)
        ab.beschriften("\u00c4ndert nichts.")
        ab.clicked.connect(self._zusatz_weg)
        leiste.addWidget(ab)

        ok = FELD.Knopf("\u00dcbernehmen", "uebernehmen", maske)
        ok.skalieren(self.faktor)
        ok.beschriften("Schreibt Name und Nummern ins "
                       "Telefonbuch.")
        ok.clicked.connect(lambda _=False: self._uebernehmen())
        leiste.addWidget(ok)

        aussen.addLayout(leiste)

        self._einhaengen(maske, reihe)
        self.sagen.emit("%s wird bearbeitet." % self._ur_name)
        self._feld_name.setFocus(Qt.OtherFocusReason)

    def _nummernzeile(self, art, nummer):
        reihe = QWidget(self._nummernkasten)
        legen = QHBoxLayout(reihe)
        legen.setContentsMargins(0, 0, 0, 0)
        legen.setSpacing(12)

        auswahl = self.auswahl(list(ARTEN))
        auswahl.setParent(reihe)
        art = (art or "").strip()
        if art and auswahl.findText(art) < 0:
            auswahl.addItem(art)
        if art:
            auswahl.setCurrentIndex(auswahl.findText(art))
        auswahl.setAccessibleName("Art der Nummer")
        legen.addWidget(auswahl, 3)

        feld = self.text_feld(str(nummer or ""))
        feld.setParent(reihe)
        feld.setAccessibleName("Rufnummer")
        feld.setPlaceholderText("Rufnummer")
        legen.addWidget(feld, 6)

        weg = FELD.Knopf("Weg", "entfernen", reihe)
        weg.skalieren(self.faktor)
        weg.beschriften("Entfernt nur diese Nummer, nicht den "
                        "ganzen Kontakt.")
        weg.clicked.connect(
            lambda _=False, r=reihe: self._nummer_weg(r))
        legen.addWidget(weg)

        self._nummernlage.addWidget(reihe)
        self._nummernzeilen.append((reihe, auswahl, feld))

    def _nummer_weg(self, reihe):
        for stueck in list(self._nummernzeilen):
            if stueck[0] is reihe:
                self._nummernzeilen.remove(stueck)
                break
        self._nummernlage.removeWidget(reihe)
        reihe.setParent(None)
        reihe.deleteLater()
        # Eine leere Maske waere eine Sackgasse.
        if not self._nummernzeilen:
            self._nummernzeile("", "")

    def _uebernehmen(self):
        name = self._feld_name.text().strip()
        if not name:
            self.sagen.emit("Ohne Namen lässt sich der Eintrag "
                            "nicht speichern.")
            return

        nummern = []
        for _, auswahl, feld in self._nummernzeilen:
            roh = BUCH.lesbar(feld.text().strip())
            if not roh:
                continue
            nummern.append({
                "art": auswahl.currentText().strip(),
                "nummer": roh,
                "vergleich": BUCH.vergleichsform(roh),
            })

        if not nummern:
            self.sagen.emit("Ohne Nummer lässt sich der Eintrag "
                            "nicht speichern. Zum Entfernen des "
                            "ganzen Kontakts gibt es Löschen.")
            return

        try:
            daten = BUCH.laden()
            liste = daten.get("eintraege") or []
            ziel = None
            for eintrag in liste:
                if str(eintrag.get("name") or "") == self._ur_name:
                    ziel = eintrag
                    break
            if ziel is None:
                self.sagen.emit("Der Eintrag ist nicht mehr da.")
                return
            ziel["name"] = name
            ziel["nummern"] = nummern
            BUCH.speichern(daten)
        except Exception as fehler:
            self.sagen.emit("Speichern scheiterte: %s" % fehler)
            return

        self._zusatz_weg()
        self.laden()
        # Vollstaendig vorlesen, was jetzt dasteht. Wer nicht
        # nachsehen kann, muss hoeren, was gespeichert wurde.
        self.sagen.emit(
            "Gespeichert. %s"
            % self._wortlaut({"name": name, "nummern": nummern}))

    # ------------------------------------------------ Loeschen

    def _fragen(self, eintrag, reihe):
        self._zusatz_weg()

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

        nein = FELD.Knopf("Nein", "abbrechen", frage)
        nein.skalieren(self.faktor)
        nein.beschriften("L\u00e4sst den Eintrag stehen.")
        nein.clicked.connect(self._zusatz_weg)
        legen.addWidget(nein)

        ja = FELD.Knopf("Ja, l\u00f6schen", "loeschen", frage)
        ja.skalieren(self.faktor)
        ja.beschriften("L\u00f6scht unwiderruflich.")
        ja.clicked.connect(
            lambda _=False, e=eintrag: self._loeschen(e))
        legen.addWidget(ja)

        self._einhaengen(frage, reihe)
        nein.setFocus(Qt.OtherFocusReason)

    def _loeschen(self, eintrag):
        name = str(eintrag.get("name") or "")
        self._zusatz_weg()
        try:
            BUCH.loeschen(name)
        except Exception as fehler:
            self.sagen.emit("Löschen scheiterte: %s" % fehler)
            return
        self.sagen.emit("%s ist gelöscht." % name)
        self.laden()

    # ------------------------------------------------ Einlesen

    def _google(self):
        ordner = os.path.join(os.path.expanduser("~"), "Downloads")
        neueste = None
        try:
            for name in os.listdir(ordner):
                if not name.lower().endswith(".csv"):
                    continue
                pfad = os.path.join(ordner, name)
                if (neueste is None
                        or os.path.getmtime(pfad)
                        > os.path.getmtime(neueste)):
                    neueste = pfad
        except Exception as fehler:
            self.sagen.emit("Der Download-Ordner lässt sich "
                            "nicht lesen: %s" % fehler)
            return

        if neueste is None:
            self.sagen.emit(
                "Im Download-Ordner liegt keine CSV-Datei. Der "
                "Weg führt über contacts punkt google punkt "
                "com, links Exportieren, alle Kontakte, Format "
                "Google CSV.")
            return

        vorher = len(self._bestand)
        try:
            BUCH.aus_google_csv(neueste)
        except Exception as fehler:
            self.sagen.emit("Einlesen scheiterte: %s" % fehler)
            return
        self.laden()
        self._melden(vorher, os.path.basename(neueste))

    def _fritzbox(self):
        vorher = len(self._bestand)
        try:
            BUCH.aus_fritzbox()
        except Exception as fehler:
            self.sagen.emit("Die Fritzbox antwortet nicht: %s"
                            % fehler)
            return
        self.laden()
        self._melden(vorher, "der Fritzbox")

    def _melden(self, vorher, quelle):
        neu = len(self._bestand) - vorher
        if neu > 0:
            self.sagen.emit(
                "%d neue Kontakte aus %s. Jetzt %d Einträge."
                % (neu, quelle, len(self._bestand)))
        else:
            # Null neue heisst nicht, dass nichts geschah -
            # vorhandene koennen Nummern dazubekommen haben.
            self.sagen.emit(
                "Eingelesen aus %s. Kein neuer Kontakt, "
                "weiterhin %d Einträge."
                % (quelle, len(self._bestand)))

    # ------------------------------------------------ Sichern

    def sichern(self):
        return ("Im Telefonbuch gibt es nichts zu speichern. "
                "Aenderungen wirken sofort.")

    # ------------------------------------------------ Groesse

    def skalieren(self, faktor):
        super().skalieren(faktor)
        for reihe in getattr(self, "_zeilen", []):
            for stueck in reihe.findChildren(FELD.Knopf):
                stueck.skalieren(self.faktor)
