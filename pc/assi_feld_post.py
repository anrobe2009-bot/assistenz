"""Assistenz - der Einstellungsbereich Postfach.

Mehrere Konten untereinander in einem Rollbereich. Je Konto ein
Block aus Name, Adresse, Server, Port, Kennwort, einem Schalter
und einem Knopf zum Entfernen. Unten ein Knopf, der ein
weiteres anlegt.

WARUM FLACH UND NICHT VERSCHACHTELT

Bei drei, vier Konten lohnt eine zweite Ebene nicht. Ein
flacher Bereich laesst sich mit NVDA durchtabben; eine
Verschachtelung kostet bei jedem Konto zwei Schritte hin und
zwei zurueck.

WARUM DER NAME DAS ERSTE FELD IST

Mit dem Namen spricht der Benutzer das Konto an - was liegt bei der
Webseite. Er steht deshalb oben, nicht die Adresse.

KENNWOERTER

Sie werden nie angezeigt. Im Feld steht, ob eines hinterlegt
ist. Ein leeres Feld aendert nichts; zum Loeschen gibt es
Entfernen. Abgelegt wird in der .env unter MAIL_KENNWORT_NAME
in Grossbuchstaben, nie in einstellungen.json - die wird beim
Sichern mitkopiert und liegt im Klartext.

DER NAME IST DER SCHLUESSEL ZUM KENNWORT

Wer ein Konto umbenennt, wuerde sein Kennwort verlieren: Es
haengt am alten Namen. Beim Sichern wird es deshalb
mitumgezogen.
"""

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

import assi_einstellungsfeld as FELD
import assi_mail as POST

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


# So viele Konten hoechstens. Keine technische Grenze, sondern
# eine der Bedienbarkeit: Was darueber liegt, gehoert in eine
# Liste mit eigener Ebene.
HOECHSTENS = 6


def _sauber(name):
    """Ein Name, der sich als Schluessel eignet.

    Nur Buchstaben und Ziffern. Ein Name mit Leerzeichen oder
    Umlaut wuerde in der .env zu einem Schluessel, den niemand
    mehr trifft."""
    kurz = re.sub(r"[^0-9A-Za-zäöüÄÖÜß]+", "", str(name or ""))
    return kurz.strip().lower()


class Konto(QWidget):
    """Ein Block: alles zu einem Postfach."""

    def __init__(self, feld, daten=None, parent=None):
        super().__init__(parent)
        self.feld = feld
        daten = daten or {}

        self.alter_name = str(daten.get("name") or "")

        self.feld_name = feld.text_feld(self.alter_name)
        self.feld_adresse = feld.text_feld(
            str(daten.get("adresse") or ""))
        self.feld_server = feld.text_feld(
            str(daten.get("server") or ""))
        self.feld_port = feld.text_feld(
            str(daten.get("port") or 993))
        self.feld_kennwort = feld.text_feld("", geheim=True)

        self.schalter = feld.kaestchen(
            "Wird abgerufen",
            bool(daten.get("aktiv", True)),
            "Ist der Schalter aus, bleibt das Konto stehen, "
            "wird aber nicht abgefragt.")

        hat = bool(POST.kennwort_von(self.alter_name)) \
            if self.alter_name else False
        self.feld_kennwort.setPlaceholderText(
            "hinterlegt" if hat else "nicht hinterlegt")

        self.entfernen = feld.knopf("Entfernen", "unwiderruflich")
        self.entfernen.setAccessibleDescription(
            "Nimmt dieses Postfach aus der Liste. Auf dem Server "
            "wird nichts gelöscht.")

    def als_daten(self):
        """Was gespeichert wird."""
        name = _sauber(self.feld_name.text())
        adresse = self.feld_adresse.text().strip()
        server = self.feld_server.text().strip()

        try:
            port = int(self.feld_port.text().strip() or 993)
        except Exception:
            port = 993

        if adresse and not server:
            server = POST.vorschlag(adresse)[0]

        return {"name": name,
                "adresse": adresse,
                "server": server,
                "port": port,
                "aktiv": self.schalter.isChecked()}


class FeldPost(FELD.Feld):
    """Der Bereich Postfach."""

    NAME = "Postfach"

    # PATCH-MARKE: handy-koppeln-11-dezember
    # Der Knopf "Handy koppeln" und die Antwort auf den Code gehen nach
    # oben; der Assistent fuehrt die Kopplung (assi_kopplung).
    koppeln_angefordert = Signal()
    koppeln_antwort = Signal(bool)

    def __init__(self, farbe, parent=None):
        # PATCH-MARKE: farben-aus-schema-17-oktober
        # Schluessel, Wort, Farbe, Eltern - wie bei allen Feldern. Hier
        # fehlte der Schluessel: Die Farbe landete als Titel im Kopf
        # ("#4d6485" statt "Postfach"), und die Kategoriefarbe kam nicht
        # an.
        super().__init__("e_nachrichten", "Postfach", farbe, parent)
        self.konten = []
        self._bauen()

    # ---------------------------------------------------- Aufbau

    def _bauen(self):
        self.ueberschrift("Postfächer")

        for daten in POST.konten():
            self._block(daten)

        self.abstand(1)

        self.knopf_neu = self.knopf("Postfach hinzufügen", "neu",
                                    anhaengen=True)
        self.knopf_neu.clicked.connect(self._neues)

        self._koppeln_bauen()

    def _koppeln_bauen(self):
        """Handy koppeln: ein Knopf, darunter Code und Ja/Nein, die
        nur waehrend der Frage sichtbar sind."""
        luecke = self.abstand(1)
        kopf = self.ueberschrift("Handy")
        self.knopf_koppeln = self.knopf("Handy koppeln", "neu",
                                        anhaengen=True)
        self.knopf_koppeln.beschriften(
            "Verbindet das Handy automatisch über das Heim-WLAN, ohne "
            "Code und ohne Bedienung am Handy. Die App muss am Handy "
            "laufen. Danach gleicht der PC Einstellungen und Kontakte "
            "ab.")
        self.knopf_koppeln.clicked.connect(self.koppeln_angefordert.emit)

        self.koppel_code = QLabel("", self._traeger)
        self.koppel_code.setObjectName("zwischen")
        self.koppel_code.setWordWrap(True)
        self.koppel_code.setFocusPolicy(Qt.StrongFocus)
        self.koppel_code.hide()
        self.inhalt.addWidget(self.koppel_code)

        self.koppel_reihe = QWidget(self._traeger)
        quer = QHBoxLayout(self.koppel_reihe)
        quer.setContentsMargins(0, 0, 0, 0)
        self.koppel_ja = self.knopf("Ja", "speichern")
        self.koppel_ja.beschriften("Der Code stimmt, Postfächer senden.")
        self.koppel_nein = self.knopf("Nein", "zurueck")
        self.koppel_nein.beschriften("Der Code stimmt nicht, abbrechen.")
        for stueck in (self.koppel_ja, self.koppel_nein):
            stueck.setParent(self.koppel_reihe)
            quer.addWidget(stueck, 0, Qt.AlignLeft)
        quer.addStretch(1)
        self.koppel_ja.clicked.connect(
            lambda _geklickt=False: self.koppeln_antwort.emit(True))
        self.koppel_nein.clicked.connect(
            lambda _geklickt=False: self.koppeln_antwort.emit(False))
        self.koppel_reihe.hide()
        self.inhalt.addWidget(self.koppel_reihe)
        self._koppel_teile = [luecke, kopf, self.knopf_koppeln,
                              self.koppel_code, self.koppel_reihe]
        self.skalieren(self.faktor)

    def skalieren(self, faktor):
        super().skalieren(faktor)
        if hasattr(self, "koppel_reihe"):
            for knopf in (self.koppel_ja, self.koppel_nein):
                knopf.setMinimumSize(max(56, knopf.minimumWidth()),
                                     max(56, knopf.minimumHeight()))
            self.koppel_code.setStyleSheet(
                "font-size: %dpx;" % max(32, round(32 * self.faktor)))

    def koppeln_frage(self, code):
        """Zeigt den Code gross mit Ja und Nein. Leer: wieder weg."""
        if not code:
            self.koppel_code.clear()
            self.koppel_code.setAccessibleName("")
            self.koppel_code.hide()
            self.koppel_reihe.hide()
            return
        text = " ".join(str(code))
        self.koppel_code.setText(text)
        self.koppel_code.setAccessibleName("Vergleichscode " + text)
        self.koppel_code.show()
        self.koppel_reihe.show()
        self.koppel_ja.setFocus(Qt.OtherFocusReason)
        self.rollen.ensureWidgetVisible(self.koppel_reihe)

    def _block(self, daten=None):
        """Ein Konto als Zeilenfolge."""
        konto = Konto(self, daten, self._traeger)

        nummer = len(self.konten) + 1
        self.abstand(1)
        self.ueberschrift("Postfach %d" % nummer)

        self.zeile("Name", konto.feld_name,
                   "Damit sprichst du das Postfach an, etwa "
                   "webseite. Ein Wort, keine Umlaute.")
        self.zeile("E-Mail-Adresse", konto.feld_adresse,
                   "Die vollständige Adresse.")
        self.zeile("Server", konto.feld_server,
                   "Wird aus der Adresse vorgeschlagen, wenn das "
                   "Feld leer bleibt.")
        self.zeile("Port", konto.feld_port,
                   "Fast immer 993.")
        self.zeile("Kennwort", konto.feld_kennwort,
                   "Bei Gmail ein App-Kennwort, nicht das "
                   "gewöhnliche. Ein leeres Feld ändert nichts.")

        self.inhalt.addWidget(konto.schalter)

        reihe = QWidget(self._traeger)
        quer = QHBoxLayout(reihe)
        quer.setContentsMargins(0, 0, 0, 0)
        quer.addWidget(konto.entfernen, 0, Qt.AlignLeft)
        quer.addStretch(1)
        self.inhalt.addWidget(reihe)

        konto.entfernen.clicked.connect(
            lambda _geklickt=False, k=konto: self._weg(k))

        self.konten.append(konto)
        return konto

    # ---------------------------------------------------- Handeln

    def _neues(self):
        if len(self.konten) >= HOECHSTENS:
            self.sagen.emit("Mehr als %d Postfächer sind nicht "
                            "vorgesehen." % HOECHSTENS)
            return

        # Der neue Block gehoert vor den Knopf und vor den Abschnitt
        # Handy, nicht dahinter.
        hinten = [self.knopf_neu] + self._koppel_teile
        for stueck in hinten:
            self.inhalt.removeWidget(stueck)
        konto = self._block()
        for stueck in hinten:
            if isinstance(stueck, FELD.Knopf):
                self.inhalt.addWidget(stueck, 0, Qt.AlignLeft)
            else:
                self.inhalt.addWidget(stueck)

        self.skalieren(self.faktor)
        konto.feld_name.setFocus(Qt.OtherFocusReason)
        self.sagen.emit("Postfach %d angelegt. Trag einen Namen "
                        "ein." % len(self.konten))

    def _weg(self, konto):
        """Ein Konto aus der Liste nehmen.

        Ohne Rueckfrage: Auf dem Server wird nichts geloescht,
        und ein versehentlich entferntes Konto ist in einer
        Minute wieder eingetragen. Gesagt wird trotzdem, was
        verschwunden ist - der Benutzer sieht es nicht."""
        name = konto.feld_name.text().strip() or "ohne Namen"

        if konto in self.konten:
            self.konten.remove(konto)

        for stueck in (konto.feld_name, konto.feld_adresse,
                       konto.feld_server, konto.feld_port,
                       konto.feld_kennwort, konto.schalter,
                       konto.entfernen):
            stueck.hide()
            stueck.setParent(None)
            stueck.deleteLater()

        self.sagen.emit("Postfach %s entfernt. Zum Übernehmen "
                        "speichern." % name)

    # ---------------------------------------------------- Laden

    def laden(self):
        """Die Blöcke stehen schon aus dem Aufbau."""
        return

    # ---------------------------------------------------- Sichern

    def sichern(self):
        import assi_einstellungen as EINSTELLUNGEN

        liste = []
        namen = set()
        geheim = {}

        for konto in self.konten:
            daten = konto.als_daten()

            if not daten["adresse"]:
                continue

            if not daten["name"]:
                daten["name"] = _sauber(
                    daten["adresse"].split("@", 1)[0])

            # Zwei gleiche Namen wuerden dasselbe Kennwort
            # teilen und einander ueberschreiben.
            grund = daten["name"]
            zaehler = 2
            while daten["name"] in namen:
                daten["name"] = "%s%d" % (grund, zaehler)
                zaehler += 1
            namen.add(daten["name"])

            liste.append(daten)

            # Das Kennwort haengt am Namen. Wer umbenennt,
            # wuerde es sonst verlieren.
            neu = konto.feld_kennwort.text().strip()
            alt_name = konto.alter_name
            schluessel = "MAIL_KENNWORT_%s" % daten["name"].upper()

            if neu:
                geheim[schluessel] = neu
            elif alt_name and alt_name != daten["name"]:
                mitgenommen = POST.kennwort_von(alt_name)
                if mitgenommen:
                    geheim[schluessel] = mitgenommen

            konto.alter_name = daten["name"]
            konto.feld_kennwort.setText("")

        daten = EINSTELLUNGEN.lade_einstellungen() or {}
        post = daten.get("post") or {}
        post["konten"] = liste
        daten["post"] = post
        EINSTELLUNGEN.speichere_einstellungen(daten)

        # Alles auf einmal. Beim Eintragen einzelner Schluessel
        # gingen am 10. August zwei vorhandene verloren.
        if geheim:
            try:
                EINSTELLUNGEN.speichere_env(geheim)
            except Exception as fehler:
                return ("Die Postfächer sind gespeichert, die "
                        "Kennwörter nicht: %s" % fehler)

        try:
            POST.loesen()
        except Exception as fehler:
            log("Postfach loesen: %s" % fehler, "error")

        # Erst jetzt, nach dem Schreiben: Vorher stuende im
        # Feld noch der Stand von vor dem Speichern.
        for konto in self.konten:
            if not konto.alter_name:
                continue
            konto.feld_kennwort.setPlaceholderText(
                "hinterlegt" if POST.kennwort_von(konto.alter_name)
                else "nicht hinterlegt")

        if not liste:
            return "Es ist kein Postfach eingetragen."

        ohne = [k["name"] for k in liste
                if not POST.kennwort_von(k["name"])]

        satz = "%d Postfächer gespeichert: %s." % (
            len(liste), ", ".join(k["name"] for k in liste))

        if ohne:
            satz += (" Ohne Kennwort und deshalb noch nicht "
                     "abrufbar: %s." % ", ".join(ohne))

        return satz
