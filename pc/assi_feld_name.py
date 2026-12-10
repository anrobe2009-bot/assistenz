"""Assistenz - der Bereich Name.

WAS HIER STEHT

Wie der Assistent heisst, worauf er hoert, wie er den Nutzer
anspricht - und die Notrufdaten.

DIE NOTRUFDATEN GEHOEREN HIERHER

Sie stehen im Gedaechtnis des Assistenten unter der Kennung
NOTRUFDATEN, nicht in einstellungen.json. Die Notrufansage holt
sie ueber genau diese Kennung, nicht ueber eine Textsuche - eine
Suche fand beim ersten Versuch den Namen von eines Angehoerigen.

Wer sie hier aendert, aendert damit den Wortlaut, den eine
Leitstelle im Ernstfall hoert. Deshalb werden sie nach dem
Speichern vollstaendig vorgelesen: Ein blinder Nutzer kann nicht
nachsehen, ob die Hausnummer stimmt.

Fehlen sie, sagt das Feld das deutlich. Ein Notruf ohne Adresse
ist ein Notruf, bei dem niemand weiss, wohin.

DAS WECKWORT IST KEIN FREIER TEXT

Es ist der Name eines Klangmodells von openWakeWord. Wer dort
etwas Eigenes hineinschreibt, bekommt ein Programm, das nicht
mehr aufwacht - und sieht nicht, warum. Deshalb eine Auswahl
statt eines Eingabefeldes.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel

import assi_einstellungen as EINSTELLUNGEN
import assi_einstellungsfeld as FELD
import assi_farben as FARBEN

# PATCH-MARKE: name-und-anzeige-30-september
# Der Bereich heisst jetzt Name und Anzeige - die Rueckmeldung
# (Rahmen, grosse Anzeige, Schaubilder) lag vorher unauffindbar
# unter Name allein.
WORT = "Name und Anzeige"
SCHLUESSEL = "e_name"

WECKWOERTER = list(EINSTELLUNGEN.FESTE_WECKWOERTER.values())

# Sekunden und Anzeigetext des Nachfrage-Fensters. Null zuerst,
# damit "aus" oben in der Liste steht.
ANZEIGE_ARTEN_TEXT = [
    ("welle_rahmen", "Welle und Rahmen"),
    ("nur_welle", "Nur Welle"),
    ("nur_rahmen", "Nur Rahmen"),
    ("aus", "Aus"),
]

NACHFRAGE_STUFEN = [
    (0, "0 - sofort zurück zum Weckwort"),
    (3, "3 Sekunden"),
    (5, "5 Sekunden"),
    (8, "8 Sekunden"),
    (12, "12 Sekunden"),
    (20, "20 Sekunden"),
    (30, "30 Sekunden"),
]

# So beginnt der Eintrag im Gedaechtnis. Muss zu assi_notruf
# passen - dort steht dieselbe Zeichenfolge.
KENNUNG = "NOTRUFDATEN:"

# PATCH-MARKE: notruf-kette-08-dezember
# Die Rufkette: so viele Notfallkontakte lassen sich eintragen. Die
# Reihenfolge ist die der Plaetze: Platz 1 wird zuerst gerufen.
KONTAKT_PLAETZE = 4
KLINGEL_STUFEN = [
    (15, "15 Sekunden"),
    (20, "20 Sekunden"),
    (30, "30 Sekunden"),
    (45, "45 Sekunden"),
    (60, "60 Sekunden"),
]
KLINGEL_STANDARD = 30

# PATCH-MARKE: radio-08-dezember
# Lieblingssender fuer das Internetradio: Name und eine freie Adresse.
LIEBLING_PLAETZE = 6



class FeldName(FELD.Feld):

    # PATCH-MARKE: weckwort-test-17-oktober
    weckwort_test_angefordert = Signal()
    # PATCH-MARKE: darstellung-17-oktober
    # Die Darstellung (Hell, Dunkel, Hoher Kontrast) wurde gespeichert;
    # die Einstellungen faerben sich sofort um.
    darstellung_geaendert = Signal()

    def __init__(self, farbe, parent=None):
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self.feld_name = self.text_feld()
        self.zeile("Name des Assistenten", self.feld_name,
                   "Unter diesem Namen spricht das Programm von "
                   "sich selbst.")

        self.feld_weckwort = self.auswahl(WECKWOERTER)
        self.zeile("Weckwort", self.feld_weckwort,
                   "Das Wort, auf das die Assistenz hört.")

        # PATCH-MARKE: darstellung-17-oktober
        self.feld_darstellung = self.auswahl(
            [wort for _, wort in FARBEN.DARSTELLUNGEN])
        self.zeile("Darstellung", self.feld_darstellung,
                   "Hell ist die Vorgabe. Dunkel ist ein dunkler Grund "
                   "mit blassen Farben, Hoher Kontrast ist schwarz auf "
                   "wei\u00df mit dicken Linien. Gilt nach dem "
                   "Speichern sofort in den Einstellungen.")

        self.knopf_mikrofontest = self.knopf(
            "Mikrofontest", "anzeigen", anhaengen=True)
        self.knopf_mikrofontest.beschriften(
            "Stellt die Weckwort-Schwelle nach deiner Stimme ein. "
            "Drei Messungen zu je f\u00fcnfzehn Sekunden, jeweils "
            "mit Ansage und Ton. Dauert etwa zwei Minuten.")
        self.knopf_mikrofontest.clicked.connect(
            self.weckwort_test_angefordert.emit)

        self.feld_nutzer = self.text_feld()
        self.zeile("Anrede", self.feld_nutzer,
                   "So spricht der Assistent dich an.")

        self.feld_wohnort = self.text_feld()
        self.zeile("Wohnort", self.feld_wohnort,
                   "F\u00fcr Wetter und Suche vor Ort. Leer lassen, wenn "
                   "der Assistent keinen Ort annehmen soll.")

        self.abstand(2)
        self.ueberschrift("Notrufdaten")

        self.warnung = QLabel("", self._traeger)
        self.warnung.setFocusPolicy(Qt.NoFocus)
        self.warnung.setWordWrap(True)
        self.warnung.setObjectName("warnung")
        self.inhalt.addWidget(self.warnung)

        self.feld_person = self.text_feld()
        self.zeile("Vollst\u00e4ndiger Name", self.feld_person,
                   "Der Name, den die Leitstelle im Notruf hoert.")

        self.feld_strasse = self.text_feld()
        self.zeile("Stra\u00dfe und Hausnummer", self.feld_strasse,
                   "Wohin der Rettungswagen faehrt.")

        self.feld_ort = self.text_feld()
        self.zeile("Postleitzahl und Ort", self.feld_ort,
                   "Zum Beispiel 12345 Musterstadt.")

        self.feld_hinweise = self.text_feld()
        self.zeile("Hinweise (freiwillig)", self.feld_hinweise,
                   "Ein kurzer Satz fuer die Leitstelle, zum Beispiel "
                   "ein Hinweis auf Blindheit. Er steht nur in der "
                   "Ansage, wenn hier etwas eingetragen ist.")

        # PATCH-MARKE: notruf-kette-08-dezember
        self.abstand(2)
        self.ueberschrift("Notfallkontakte (Rufkette)")
        self.hinweis_kette = QLabel(
            "Zuerst wird Platz 1 angerufen, dann Platz 2 und so weiter, "
            "zum Schluss 112 oder 110. Ein Kontakt stoppt die Kette mit "
            "der Taste 1. Ohne Eintraege wird sofort 112 oder 110 "
            "gewaehlt.", self._traeger)
        self.hinweis_kette.setFocusPolicy(Qt.NoFocus)
        self.hinweis_kette.setWordWrap(True)
        self.inhalt.addWidget(self.hinweis_kette)

        self.kontakt_felder = []
        for platz in range(1, KONTAKT_PLAETZE + 1):
            name = self.text_feld()
            self.zeile("Notfallkontakt %d, Name" % platz, name,
                       "Wie der Kontakt heisst. Platz %d in der Reihenfolge."
                       % platz)
            nummer = self.text_feld()
            self.zeile("Notfallkontakt %d, Nummer" % platz, nummer,
                       "Die Rufnummer, die zuerst angerufen wird, wenn "
                       "Platz %d an der Reihe ist." % platz)
            klingel = self.auswahl([w for _, w in KLINGEL_STUFEN])
            self.zeile("Notfallkontakt %d, Klingelzeit" % platz, klingel,
                       "So lange klingelt es, bevor der naechste "
                       "Kontakt an die Reihe kommt.")
            self.kontakt_felder.append((name, nummer, klingel))

        # PATCH-MARKE: radio-08-dezember
        self.abstand(2)
        self.ueberschrift("Lieblingssender (Radio)")
        self.hinweis_radio = QLabel(
            "Lieblingssender gehen vor der Suche. Ohne Adresse wird der "
            "Name im Radioverzeichnis gesucht. Gesagt wird zum Beispiel: "
            "Spiel Radio K\u00f6ln.", self._traeger)
        self.hinweis_radio.setFocusPolicy(Qt.NoFocus)
        self.hinweis_radio.setWordWrap(True)
        self.inhalt.addWidget(self.hinweis_radio)
        self.liebling_felder = []
        for platz in range(1, LIEBLING_PLAETZE + 1):
            name = self.text_feld()
            self.zeile("Lieblingssender %d, Name" % platz, name,
                       "Der Name, den du sagst, zum Beispiel Radio K\u00f6ln.")
            adresse = self.text_feld()
            self.zeile("Lieblingssender %d, Adresse (freiwillig)" % platz,
                       adresse,
                       "Eine feste Stream-Adresse, die mit http beginnt. "
                       "Leer lassen, dann wird gesucht.")
            self.liebling_felder.append((name, adresse))

        self.ueberschrift("Notruf-Testmodus")
        self.feld_testmodus = self.kaestchen(
            "Notruf-Testmodus", False,
            "Im Testmodus gehen alle Schritte der Rufkette, auch 110 und "
            "112, nur an die Testnummer. Der Schalter bleibt, bis du ihn "
            "selbst ausschaltest, auch nach einem Neustart.")
        self.feld_testnummer = self.text_feld()
        self.zeile("Testnummer", self.feld_testnummer,
                   "Deine eigene Nummer, zum Beispiel das Handy. Ohne "
                   "gueltige Testnummer bricht ein Testnotruf vor der "
                   "Wahl ab. 110 und 112 sind hier nicht erlaubt.")

        self.abstand(2)
        self.ueberschrift("Rueckmeldung")

        self.feld_anzeige_art = self.auswahl(
            [t for _, t in ANZEIGE_ARTEN_TEXT])
        self.zeile("Anzeige bei Zustand", self.feld_anzeige_art,
                   "Die Welle in der Bildschirmmitte zeigt gelb beim "
                   "Zuhoeren, tuerkis beim Nachdenken und orange beim "
                   "Sprechen. Der Rahmen am Bildschirmrand zeigt "
                   "dieselben Zustaende in Farbe, auch einen Fehler.")

        self.feld_rahmen_breite = self.auswahl(
            ["schmal", "mittel", "breit"])
        self.zeile("Rahmenbreite", self.feld_rahmen_breite,
                   "Wie breit der Rahmen ist.")

        self.feld_grossanzeige = self.kaestchen(
            "Grosse Anzeige bei Timern", True,
            "Eine grosse Tafel in der Bildschirmmitte zeigt die "
            "Restzeit eines Timers. Ein Klick oder Escape schliesst sie.")

        self.feld_grossanzeige_anrufe = self.kaestchen(
            "Grosse Anzeige bei Anrufen", False,
            "Zeigt auch Anrufe als grosse Tafel. Aus ist besser: "
            "Das Gespraech steht im Assistenzfenster mit dem "
            "grossen roten Auflegen-Knopf.")

        self.feld_schaubilder = self.kaestchen(
            "Wetter-Schaubild fuer vierzehn Tage", True,
            "Bei einer Frage nach dem Wetter fuer vierzehn Tage "
            "oder zwei Wochen erscheint zusaetzlich ein grosses "
            "bildschirmfuellendes Schaubild.")

        self.feld_nachfrage = self.auswahl(
            [wort for _, wort in NACHFRAGE_STUFEN])
        self.zeile("Nachfrage-Fenster", self.feld_nachfrage,
                   "Wie lange nach einer Antwort noch ohne Weckwort "
                   "zugehoert wird. Null schaltet das Fenster ab.")

        self.feld_nachfrage_ton = self.kaestchen(
            "Leiser Ton am Ende des Nachfrage-Fensters", True,
            "Ein kurzer Ton statt einer Ansage, wenn das "
            "Nachfrage-Fenster ohne weitere Worte endet.")

        self.feld_quittungston = self.kaestchen(
            "Quittungston bei Aufnahme-Ende", True,
            "Ein kurzer Ton, sobald die Aufnahme endet - noch "
            "bevor der Satz erkannt ist.")

        self.feld_verstanden_signal = self.kaestchen(
            "Verstanden-Signal vor Auftraegen", True,
            "Ein kurzes Wort wie Mach ich, sobald ein Auftrag "
            "erkannt ist und bevor er ausgefuehrt wird.")

        self.feld_helfernamen = self.kaestchen(
            "Helfernamen ansagen", False,
            "Ob interne Namen wie Michael oder Helga beilaeufig "
            "fallen duerfen, etwa Michael kuemmert sich darum. "
            "Aus: es kommt nur das Verstanden-Signal, ganz ohne "
            "Namen.")

        # PATCH-MARKE: ereignis-waechter-17-oktober
        self.feld_waechter = self.kaestchen(
            "Hänger im Log festhalten", True,
            "Schreibt eine Zeile ins Log, wenn das Fenster länger als "
            "eine halbe Sekunde nicht reagiert hat, mit den "
            "Funktionsnamen, nie mit Inhalten. Hilft, Hänger zu finden.")

        self.laden()

    # ------------------------------------------------ Gedaechtnis

    def _notrufeintrag(self):
        """Der vorhandene Eintrag, oder None.

        Gesucht wird ueber die Kennung am Anfang, nie ueber den
        Inhalt. Eine Textsuche fand hier schon einmal den
        falschen Namen."""
        try:
            import assi_gedaechtnis as GEDAECHTNIS
            for eintrag in GEDAECHTNIS.alle():
                text = (eintrag.get("text") or "").strip()
                if text.upper().startswith(KENNUNG):
                    return eintrag
        except Exception:
            return None
        return None

    def _notruf_teile(self):
        """Name, Strasse und Ort aus dem Eintrag."""
        eintrag = self._notrufeintrag()
        if eintrag is None:
            return "", "", ""
        rest = (eintrag.get("text") or "").split(":", 1)
        if len(rest) < 2:
            return "", "", ""
        stuecke = [s.strip() for s in rest[1].strip().rstrip(".")
                   .split(",") if s.strip()]
        while len(stuecke) < 3:
            stuecke.append("")
        # Mehr als drei Teile: Alles zwischen Name und Ort gilt
        # als Strasse. Lieber zusammenfassen als etwas verlieren.
        if len(stuecke) > 3:
            stuecke = [stuecke[0], ", ".join(stuecke[1:-1]),
                       stuecke[-1]]
        return stuecke[0], stuecke[1], stuecke[2]

    def _notruf_sichern(self):
        """Schreibt die Notrufdaten als einen Eintrag.

        Der alte wird zuerst geloescht, statt auf die
        Aehnlichkeitspruefung zu vertrauen: Bei Notrufdaten darf
        nicht zweierlei nebeneinander stehen."""
        person = self.feld_person.text().strip()
        strasse = self.feld_strasse.text().strip()
        ort = self.feld_ort.text().strip()

        if not (person or strasse or ort):
            return False

        satz = "%s %s, %s, %s" % (KENNUNG, person, strasse, ort)
        try:
            import assi_gedaechtnis as GEDAECHTNIS
            alt = self._notrufeintrag()
            if alt is not None and alt.get("nummer") is not None:
                GEDAECHTNIS.loeschen(alt.get("nummer"))
            GEDAECHTNIS.merken("grundlage", satz, ersetzen=False)
            return True
        except Exception:
            return False

    # ------------------------------------------------ Laden

    def laden(self):
        daten = EINSTELLUNGEN.lade_einstellungen()

        self.feld_name.setText(str(daten.get("name") or ""))
        self.feld_nutzer.setText(str(daten.get("nutzer") or ""))
        self.feld_wohnort.setText(str(daten.get("wohnort") or ""))

        konfig = EINSTELLUNGEN.weckwort_konfig(daten)
        weckwort = konfig["name"]
        self.feld_weckwort.clear()
        for name in WECKWOERTER:
            self.feld_weckwort.addItem(name, "fest")
        if konfig["art"] == "frei":
            self.feld_weckwort.addItem(f"{weckwort} (frei)", "frei")
            self.feld_weckwort.setCurrentIndex(self.feld_weckwort.count() - 1)
        else:
            if self.feld_weckwort.findText(weckwort) < 0:
                self.feld_weckwort.addItem(weckwort, "fest")
            self.feld_weckwort.setCurrentIndex(
                self.feld_weckwort.findText(weckwort))

        aktuell = FARBEN.aktuelle_darstellung()
        for lauf, (kennung, _wort) in enumerate(FARBEN.DARSTELLUNGEN):
            if kennung == aktuell:
                self.feld_darstellung.setCurrentIndex(lauf)

        person, strasse, ort = self._notruf_teile()
        self.feld_person.setText(person)
        self.feld_strasse.setText(strasse)
        self.feld_ort.setText(ort)
        self._warnung_setzen()

        # PATCH-MARKE: notruf-kette-08-dezember
        notruf = daten.get("notruf") or {}
        self.feld_hinweise.setText(str(notruf.get("hinweise") or ""))
        kontakte = [k for k in (notruf.get("kontakte") or [])
                    if isinstance(k, dict)]
        for platz, (name, nummer, klingel) in enumerate(self.kontakt_felder):
            eintrag = kontakte[platz] if platz < len(kontakte) else {}
            name.setText(str(eintrag.get("name") or ""))
            nummer.setText(str(eintrag.get("nummer") or ""))
            try:
                sek = int(eintrag.get("klingelzeit") or KLINGEL_STANDARD)
            except Exception:
                sek = KLINGEL_STANDARD
            stelle = next((i for i, (w, _) in enumerate(KLINGEL_STUFEN)
                           if w == sek), 2)
            klingel.setCurrentIndex(stelle)
        radio = daten.get("radio") or {}
        lieblinge = [k for k in (radio.get("lieblinge") or [])
                     if isinstance(k, dict)]
        for platz, (name, adresse) in enumerate(self.liebling_felder):
            eintrag = lieblinge[platz] if platz < len(lieblinge) else {}
            name.setText(str(eintrag.get("name") or ""))
            adresse.setText(str(eintrag.get("url") or ""))
        self.feld_testmodus.setChecked(bool(notruf.get("testmodus")))
        self.feld_testnummer.setText(str(notruf.get("testnummer") or ""))

        rueckmeldung = daten.get("rueckmeldung") or {}
        import assi_einstellungen as _E
        art = _E.anzeige_art()
        self.feld_anzeige_art.setCurrentIndex(max(0, [
            k for k, _ in ANZEIGE_ARTEN_TEXT].index(art)))
        breite = str(rueckmeldung.get("rahmen_breite") or "mittel")
        stelle = self.feld_rahmen_breite.findText(breite)
        self.feld_rahmen_breite.setCurrentIndex(max(0, stelle))
        self.feld_grossanzeige.setChecked(
            bool(rueckmeldung.get("grossanzeige", True)))
        self.feld_grossanzeige_anrufe.setChecked(
            bool(rueckmeldung.get("grossanzeige_anrufe", False)))
        self.feld_schaubilder.setChecked(
            bool(rueckmeldung.get("schaubilder", True)))

        sekunden = EINSTELLUNGEN.nachfrage_sekunden(rueckmeldung)
        stelle = next(i for i, (wert, _) in enumerate(NACHFRAGE_STUFEN)
                      if wert == sekunden)
        self.feld_nachfrage.setCurrentIndex(stelle)
        self.feld_nachfrage_ton.setChecked(
            bool(rueckmeldung.get("nachfrage_ton", True)))
        self.feld_quittungston.setChecked(
            bool(rueckmeldung.get("quittungston", True)))
        self.feld_verstanden_signal.setChecked(
            bool(rueckmeldung.get("verstanden_signal", True)))
        self.feld_helfernamen.setChecked(
            bool(rueckmeldung.get("helfernamen", False)))
        self.feld_waechter.setChecked(
            bool(daten.get("ereignis_waechter", True)))

    def _warnung_setzen(self):
        """Sagt deutlich, wenn die Notrufdaten unvollstaendig sind."""
        fehlt = []
        if not self.feld_person.text().strip():
            fehlt.append("der Name")
        if not self.feld_strasse.text().strip():
            fehlt.append("die Stra\u00dfe")
        if not self.feld_ort.text().strip():
            fehlt.append("der Ort")

        if fehlt:
            text = ("Achtung: Im Notruf %s %s. Die Leitstelle "
                    "erf\u00e4hrt dann nicht, wohin sie fahren soll."
                    % (" und ".join(fehlt),
                       "fehlen" if len(fehlt) > 1 else "fehlt"))
        else:
            text = ""
        self.warnung.setText(text)
        self.warnung.setVisible(bool(text))
        self.warnung.setAccessibleName(text)

    # ------------------------------------------------ Sichern

    def sichern(self):
        daten = EINSTELLUNGEN.lade_einstellungen()

        konfig = EINSTELLUNGEN.weckwort_konfig(daten)
        bisher = (konfig["art"], konfig["name"])
        if self.feld_weckwort.currentData() == "fest":
            konfig.update(art="fest", name=self.feld_weckwort.currentText())
        geaendert = bisher != (konfig["art"], konfig["name"])

        # PATCH-MARKE: darstellung-17-oktober
        stelle = self.feld_darstellung.currentIndex()
        darstellung_neu = FARBEN.DARSTELLUNGEN[
            max(0, min(stelle, len(FARBEN.DARSTELLUNGEN) - 1))][0]
        darstellung_alt = FARBEN.aktuelle_darstellung()
        daten["darstellung"] = darstellung_neu

        daten["name"] = self.feld_name.text().strip() or "Assistent"
        daten["nutzer"] = self.feld_nutzer.text().strip()
        daten["wohnort"] = self.feld_wohnort.text().strip()
        daten["weckwort"] = konfig
        neue_rueckmeldung = {
            "rahmen": ANZEIGE_ARTEN_TEXT[
                self.feld_anzeige_art.currentIndex()][0]
            in ("welle_rahmen", "nur_rahmen"),
            "anzeige_art": ANZEIGE_ARTEN_TEXT[
                self.feld_anzeige_art.currentIndex()][0],
            "rahmen_breite": self.feld_rahmen_breite.currentText(),
            "grossanzeige": bool(self.feld_grossanzeige.isChecked()),
            "grossanzeige_anrufe": bool(
                self.feld_grossanzeige_anrufe.isChecked()),
            "schaubilder": bool(self.feld_schaubilder.isChecked()),
            "nachfrage_sekunden":
                NACHFRAGE_STUFEN[self.feld_nachfrage.currentIndex()][0],
            "nachfrage_ton": bool(self.feld_nachfrage_ton.isChecked()),
            "quittungston": bool(self.feld_quittungston.isChecked()),
            "verstanden_signal":
                bool(self.feld_verstanden_signal.isChecked()),
            "helfernamen": bool(self.feld_helfernamen.isChecked()),
        }
        # Gemerkte Werte der Grossanzeige (Position, Groesse) bleiben.
        gemischt = dict(daten.get("rueckmeldung") or {})
        gemischt.update(neue_rueckmeldung)
        daten["rueckmeldung"] = gemischt
        daten["ereignis_waechter"] = bool(self.feld_waechter.isChecked())

        # PATCH-MARKE: notruf-kette-08-dezember
        alt_notruf = daten.get("notruf") or {}
        testmodus_alt = bool(alt_notruf.get("testmodus"))
        kontakte = []
        for name, nummer, klingel in self.kontakt_felder:
            ziffern = "".join(z for z in nummer.text()
                              if z.isdigit() or z in "+*#")
            if not ziffern:
                continue
            kontakte.append({
                "name": name.text().strip(),
                "nummer": ziffern,
                "klingelzeit":
                    KLINGEL_STUFEN[max(0, klingel.currentIndex())][0],
            })
        testmodus_neu = bool(self.feld_testmodus.isChecked())
        testnummer = "".join(z for z in self.feld_testnummer.text()
                             if z.isdigit() or z in "+*#")
        daten["notruf"] = {
            "kontakte": kontakte,
            "testmodus": testmodus_neu,
            "testnummer": testnummer,
            "hinweise": self.feld_hinweise.text().strip(),
        }
        # PATCH-MARKE: radio-08-dezember
        lieblinge = []
        for name, adresse in self.liebling_felder:
            wort = name.text().strip()
            url = adresse.text().strip()
            if url and not url.lower().startswith(("http://", "https://")):
                url = ""
            if wort:
                lieblinge.append({"name": wort, "url": url})
        radio_neu = dict(daten.get("radio") or {})
        radio_neu["lieblinge"] = lieblinge
        daten["radio"] = radio_neu
        EINSTELLUNGEN.speichere_einstellungen(daten)
        if darstellung_neu != darstellung_alt:
            FARBEN.waehle_darstellung(darstellung_neu)
            self.darstellung_geaendert.emit()

        notruf_ok = self._notruf_sichern()
        self._warnung_setzen()

        teile = ["Name gespeichert."]
        if darstellung_neu != darstellung_alt:
            teile.append("Die Darstellung ist jetzt %s." % next(
                w for k, w in FARBEN.DARSTELLUNGEN
                if k == darstellung_neu))
        if geaendert:
            teile.append("Das Weckwort ist jetzt %s." % konfig["name"])
        if notruf_ok:
            # Vollstaendig vorlesen. Wer nicht nachsehen kann, muss
            # hoeren, was im Ernstfall gesagt wird.
            teile.append(
                "Im Notruf steht jetzt: %s, %s, %s."
                % (self.feld_person.text().strip(),
                   self.feld_strasse.text().strip(),
                   self.feld_ort.text().strip()))
        elif self.warnung.text():
            teile.append("Die Notrufdaten sind unvollstaendig.")

        # PATCH-MARKE: notruf-kette-08-dezember
        if kontakte:
            teile.append("Die Rufkette hat %d Notfallkontakte, danach "
                         "folgt der Notruf." % len(kontakte))
        else:
            teile.append("Keine Notfallkontakte. Der Notruf w\u00e4hlt "
                         "sofort 112 oder 110.")
        if lieblinge:
            teile.append("%d Lieblingssender gespeichert." % len(lieblinge))
        if testmodus_neu and not testmodus_alt:
            teile.append("Achtung: Der Notruf-Testmodus ist jetzt "
                         "eingeschaltet. Alle Notrufe gehen nur an die "
                         "Testnummer, nicht an 110 oder 112.")
        elif testmodus_alt and not testmodus_neu:
            teile.append("Der Notruf-Testmodus ist ausgeschaltet. Notrufe "
                         "gehen jetzt wirklich an 112 und 110.")
        elif testmodus_neu:
            teile.append("Der Notruf-Testmodus ist weiter eingeschaltet.")
        if testmodus_neu:
            try:
                import assi_notrufkette as _K
                if not _K.testnummer_gueltig(testnummer):
                    teile.append("Es ist keine g\u00fcltige Testnummer "
                                 "eingetragen. Ein Testnotruf bricht "
                                 "deshalb vor der Wahl ab.")
            except Exception:
                pass
        return " ".join(teile)

    # ------------------------------------------------ Groesse

    def skalieren(self, faktor):
        super().skalieren(faktor)
        if hasattr(self, "hinweis_kette"):
            self.hinweis_kette.setFont(FELD.schrift(self.faktor))
        if hasattr(self, "hinweis_radio"):
            self.hinweis_radio.setFont(FELD.schrift(self.faktor))
        if hasattr(self, "warnung"):
            self.warnung.setFont(FELD.schrift(self.faktor, None, True))
            # Gelb heisst Achtung. Der Satz daneben sagt dasselbe
            # in Worten - die Farbe allein traegt nie eine
            # Warnung.
            self.warnung.setStyleSheet(
                "QLabel#warnung { color: %s; }" % FELD.sch()["warn"])
