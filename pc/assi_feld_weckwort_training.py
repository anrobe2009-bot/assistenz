"""Der gesprochene PC-Dialog für das eigene Weckwort."""

import logging

from PySide6.QtCore import QLockFile, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

import assi_ansage as ANSAGE
import assi_farben as FARBEN
import assi_masstab as MASS
import assi_statusfeld as STATUSFELD
import assi_weckwort_training as T

_log = logging.getLogger("assistenz.feld_weckwort_training")

TITEL = "Eigenes Weckwort"
NAMEN_HILFE = "Empfohlen sind mindestens zwei Silben oder fünf Buchstaben."
HINWEIS = ("Das eigene Wort ist neu und wird mit der Zeit besser. "
           "Wenn es zu oft auslöst, nimm Gegenbeispiele auf.")
WEITER = ("Das Wort gilt ohne Neustart. Schließe die Einstellungen, "
          "damit ich im Alltag wieder zuhöre.")
RUF_ORDNUNG = ("Erste", "Zweite", "Dritte", "Vierte")
HINTERGRUND = ("Sprich jetzt etwa zwanzig Sekunden normal, zum Beispiel "
               "erzähle, was du heute vorhast. Lass zwischendurch kurze Pausen "
               "für die Raumgeräusche. Nach dem Ton.")
TEST_HINTERGRUND = ("Jetzt folgen zwanzig Sekunden für mögliche Fehlalarme. "
                    "Rede normal oder lass es ruhig sein, ohne dein Weckwort zu sagen. "
                    "Nach dem Ton.")

def stil(faktor=1.0):
    """Das Stylesheet aus dem Farbschema (assi_farben) und dem
    Fensterfaktor (assi_masstab). Keine festen Farben, keine festen
    Pixelgroessen ausser Linien."""
    f = FARBEN.schema()
    px = MASS.px(MASS.TEXT_PX * 0.8, faktor)
    hoch = MASS.px(36, faktor)
    pad = MASS.px(8, faktor)
    werte = {
        "fenster": f["fenster"], "flaeche": f["flaeche"],
        "text": f["text"], "feld": f["feld"], "feld_rand": f["feld_rand"],
        "rand": f["rand"], "fokus": f["fokus"], "hover": f["hover"],
        "aus": f["aus"], "px": px, "hoch": hoch, "pad": pad,
        "gewaehlt": f["fokus"],
        "wahl_text": f["gewaehlt_text"], "pegel": f["pegel"]["gruen"],
        "pegel_grund": f["pegel_grund"],
        "dicke": max(3, int(f["fokus_dicke"] * faktor)),
    }
    return """
QDialog, QWidget#weckwortInhalt {
    background: %(fenster)s; color: %(text)s; font-size: %(px)dpx;
}
QLabel { background: transparent; color: %(text)s; font-size: %(px)dpx; }
QPlainTextEdit#weckwortStatus {
    background: %(feld)s; color: %(text)s; font-size: %(px)dpx;
    border: 2px solid %(feld_rand)s; font-weight: bold;
}
QPlainTextEdit#weckwortStatus:focus { border: %(dicke)dpx solid %(fokus)s; }
QPushButton, QLineEdit, QComboBox {
    background: %(feld)s; color: %(text)s; font-size: %(px)dpx;
    min-height: %(hoch)dpx; padding: %(pad)dpx;
    border: 2px solid %(feld_rand)s;
}
QPushButton:hover { background: %(hover)s; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus {
    border: %(dicke)dpx solid %(fokus)s;
}
QPushButton:disabled, QComboBox:disabled {
    background: %(flaeche)s; color: %(aus)s;
}
QComboBox QAbstractItemView {
    background: %(feld)s; color: %(text)s;
    selection-background-color: %(gewaehlt)s; selection-color: %(wahl_text)s;
}
QPushButton#weckwortUebernehmen { border: 3px solid %(gewaehlt)s; }
QScrollArea { border: none; background: %(fenster)s; }
QProgressBar {
    min-height: %(hoch)dpx; background: %(pegel_grund)s; color: %(text)s;
    text-align: center; border: 1px solid %(feld_rand)s;
}
QProgressBar::chunk { background: %(pegel)s; }
""" % werte




def trainingssperre(pfad):
    sperre = QLockFile(str(pfad))
    sperre.setStaleLockTime(0)
    return sperre


def training_laueft(pfad):
    """Erkennt auch einen Dialog im eigenständigen Einstellungsfenster."""
    if not pfad.exists():
        return False
    sperre = trainingssperre(pfad)
    if not sperre.tryLock(0):
        return sperre.error() == QLockFile.LockError.LockFailedError
    sperre.unlock()
    return False


def oeffnen(eltern):
    ordner = T.trainingsordner()
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        sperre = trainingssperre(ordner / T.SPERRENDATEI)
        if not sperre.tryLock(0):
            QMessageBox.information(eltern, TITEL,
                                    "Der Trainingsdialog ist bereits offen oder nicht verfügbar.")
            return
    except OSError:
        QMessageBox.warning(eltern, TITEL, "Der lokale Trainingsordner ist nicht verfügbar.")
        return
    try:
        dialog = Trainingsdialog(eltern)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
    finally:
        sperre.unlock()


class Aufgabe(QThread):
    fortschritt = Signal(int, float)
    phase = Signal(str)

    def __init__(self, arbeit, parent):
        super().__init__(parent)
        self.arbeit = arbeit
        self.wert = None
        self.fehler = ""

    def run(self):
        try:
            self.wert = self.arbeit(self)
        except ValueError as fehler:
            self.fehler = str(fehler)
        except Exception as fehler:
            self.fehler = str(fehler)
            _log.warning("Weckwort-Training: %s", fehler, exc_info=True)


class Trainingsdialog(QDialog):
    def __init__(self, parent=None, *, training=None, mikrofon=None, stimme=None):
        super().__init__(parent)
        self.training = training if training is not None else T.Training()
        self.mikrofon = mikrofon if mikrofon is not None else T.Mikrofon()
        if stimme is None:
            from assi_stimme import Stimme

            stimme = Stimme(parent=self)
        self.stimme = stimme
        self.stimme.gesprochen.connect(self._verklungen)
        self._weiter = None
        self._aufgabe = None
        self._abbruch = False
        self._schliessen = False
        self.setWindowTitle(TITEL)
        self.setAccessibleName(TITEL)
        faktor = MASS.faktor_von(parent) if parent is not None else 1.0
        self.setStyleSheet(stil(faktor))
        # Groesse aus der Schrift, nicht aus Pixelzahlen.
        metrik = self.fontMetrics()
        self.resize(metrik.averageCharWidth() * 80,
                    metrik.lineSpacing() * 38)

        aussen = QVBoxLayout(self)
        self.rollen = QScrollArea(self)
        self.rollen.setWidgetResizable(True)
        self.rollen.setAccessibleName("Trainingsschritte")
        aussen.addWidget(self.rollen, 1)
        inhalt = QWidget()
        inhalt.setObjectName("weckwortInhalt")
        self.rollen.setWidget(inhalt)
        form = QVBoxLayout(inhalt)
        form.setSpacing(9)

        self.aktiv = self._label(form, "")
        self._label(form, HINWEIS)
        self.hilfe = self._knopf(form, "Anleitung vorlesen", self._anleitung)
        name_label = self._label(form, "Name des Weckworts")
        self.name = QLineEdit(self.training.name)
        self.name.setAccessibleName(name_label.text())
        self.name.setAccessibleDescription(NAMEN_HILFE)
        self.name.returnPressed.connect(self._name_bestaetigen)
        self.name.textChanged.connect(self._warnen)
        name_label.setBuddy(self.name)
        form.addWidget(self.name)
        self.warnung = self._label(form, NAMEN_HILFE)
        self.name_ok = self._knopf(form, "Name bestätigen", self._name_bestaetigen)
        self.rufstand = self._label(form, "")
        self.ruf = self._knopf(form, "Ruf aufnehmen", self._ruf_aufnehmen)
        wiederholen = QHBoxLayout()
        self.rufe = QComboBox()
        self.rufe.setAccessibleName("Aufgenommenen Ruf auswählen")
        self.rufe.setAccessibleDescription("Wähle einen Ruf, den du nochmal aufnehmen willst.")
        wiederholen.addWidget(self.rufe, 1)
        self.nochmal = self._knopf(wiederholen, "Nochmal", self._wiederholen,
                                  "Ausgewählten Ruf ersetzen")
        form.addLayout(wiederholen)
        self.hintergrund = self._knopf(form, "Gegenbeispiele aufnehmen", self._hintergrund)
        self.falschalarm = self._knopf(form, "Falschalarm als Gegenbeispiel hinzufügen",
                                      self._falschalarm_hinzufuegen)
        self.falschalarm.setAccessibleDescription(
            "Fügt die letzten zwei Sekunden der letzten Auslösung deines aktiven eigenen Weckworts hinzu.")
        self.trainieren = self._knopf(form, "Training starten", self._trainieren)
        self.testen = self._knopf(form, "Test starten", self._testen)
        self.ergebnis = self._label(form, "")
        self.uebernehmen = self._knopf(form, "Übernehmen", self._speichern)
        self.uebernehmen.setObjectName("weckwortUebernehmen")
        self.uebernehmen.setAccessibleDescription(
            "Speichert das getestete Modell als aktives Weckwort.")
        self.wechseln = self._knopf(form, "Wort wechseln", self._wort_wechseln)
        self.alexa = self._knopf(form, "Auf Alexa zurückstellen", self._alexa)
        self._label(form, "Die Aufnahmen und die letzte Auslösung des eigenen "
                          "Weckworts werden lokal gespeichert.")

        # Fokussierbares, schreibgeschuetztes Statusfeld (Name "Status"):
        # die letzte Meldung zum Nachlesen, auch ohne Ton.
        self.status = STATUSFELD.Statusfeld(self, zeilen=3)
        self.status.setObjectName("weckwortStatus")
        self.status.setAccessibleDescription(
            "Die letzte Meldung des Trainings. Mit den Pfeiltasten "
            "lesbar.")
        self.status.verbinden()
        aussen.addWidget(self.status)
        self.pegel = QProgressBar()
        self.pegel.setFormat("Mikrofonpegel %p %")
        self.pegel.setAccessibleName("Mikrofonpegel in Prozent")
        aussen.addWidget(self.pegel)
        self.fortschritt = QProgressBar()
        self.fortschritt.setFormat("Aufnahme %p %")
        self.fortschritt.setAccessibleName("Fortschritt der Aufnahme in Prozent")
        aussen.addWidget(self.fortschritt)
        unten = QHBoxLayout()
        self.abbrechen = self._knopf(unten, "Vorgang abbrechen", self._abbrechen)
        self.schliessen = self._knopf(unten, "Schließen", self.reject)
        aussen.addLayout(unten)

        # Ausdrueckliche Tab-Reihenfolge: Schritte, Status, Abbrechen,
        # Schliessen.
        QDialog.setTabOrder(self.alexa, self.status)
        QDialog.setTabOrder(self.status, self.abbrechen)
        QDialog.setTabOrder(self.abbrechen, self.schliessen)

        self._rufliste()
        self.pegel.hide()
        self.fortschritt.hide()
        self._anzeigen()
        QTimer.singleShot(0, self._anleitung)

    @staticmethod
    def _label(layout, text):
        label = QLabel(text)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        return label

    @staticmethod
    def _knopf(layout, text, slot, name=None):
        knopf = QPushButton(text)
        knopf.setAccessibleName(name or text)
        knopf.setAutoDefault(False)
        knopf.clicked.connect(lambda _checked=False: slot())
        layout.addWidget(knopf)
        return knopf

    def _beschaeftigt(self):
        return self._weiter is not None or self._aufgabe is not None

    def _anzeigen(self):
        t = self.training
        frei = not self._beschaeftigt()
        konfig = t.konfig
        self.aktiv.setText(f"Aktives Weckwort in den Einstellungen: {konfig['name']}")
        self.name.setReadOnly(bool(t.name) or not frei)
        self.name_ok.setEnabled(frei and not t.name)
        self.hilfe.setEnabled(frei)
        self.rufstand.setText(
            f"{len(t.rufe)} Rufe für das Training. Mindestens zwei, empfohlen vier.")
        nummer = len(t.rufe)
        ruftext = (f"Ruf aufnehmen ({nummer + 1} von vier)" if nummer < T.RUFE_EMPFOHLEN
                   else "Weiteren Ruf aufnehmen")
        self.ruf.setText(ruftext)
        self.ruf.setAccessibleName(ruftext)
        self.ruf.setEnabled(frei and bool(t.name))
        self.rufe.setEnabled(frei and bool(t.rufe))
        self.nochmal.setEnabled(frei and bool(t.rufe))
        self.hintergrund.setEnabled(frei and len(t.rufe) >= T.RUFE_MIN)
        self.falschalarm.setEnabled(frei and t.falschalarm_moeglich())
        self.trainieren.setEnabled(frei and t.trainierbar and t.modell is None)
        self.testen.setEnabled(frei and t.modell is not None)
        self.ergebnis.setText(t.ergebnis.text() if t.ergebnis else "")
        self.uebernehmen.setEnabled(frei and t.ergebnis is not None)
        self.wechseln.setEnabled(frei and bool(t.name))
        self.alexa.setEnabled(frei and (konfig["art"], konfig["name"]) != ("fest", "Alexa"))
        self.abbrechen.setEnabled(not frei and not self._abbruch)
        self.abbrechen.setVisible(not frei)

    def _warnen(self, text):
        try:
            hinweis = T.namen_hinweis(text)
        except ValueError:
            hinweis = ""
        self.warnung.setText(" ".join(filter(None, (NAMEN_HILFE, hinweis))))

    def _rufliste(self, auswahl=None):
        if auswahl is None:
            auswahl = self.rufe.currentIndex()
        self.rufe.clear()
        for index in range(len(self.training.rufe)):
            self.rufe.addItem(f"Ruf {index + 1}")
        if self.rufe.count():
            self.rufe.setCurrentIndex(max(0, min(auswahl, self.rufe.count() - 1)))

    def _name_bestaetigen(self):
        if self._beschaeftigt() or self.training.name:
            return
        try:
            hinweis = self.training.name_setzen(self.name.text())
        except ValueError as fehler:
            self._sprich(str(fehler), fokus=self.name)
            return
        self.name.setText(self.training.name)
        self._sprich(" ".join(filter(None, (hinweis, self._naechster_schritt()))))

    def _naechster_schritt(self):
        t = self.training
        if t.schritt is T.Schritt.NAME:
            return "Gib einen Namen ein und bestätige ihn. " + NAMEN_HILFE
        if t.schritt is T.Schritt.RUFE:
            return "Nimm mindestens zwei Rufe auf. Ich empfehle vier."
        if t.schritt is T.Schritt.GEGENBEISPIELE:
            if len(t.rufe) < T.RUFE_EMPFOHLEN:
                return "Du kannst bis zu vier Rufe aufnehmen oder jetzt Gegenbeispiele aufnehmen."
            return "Nimm jetzt etwa zwanzig Sekunden Gegenbeispiele auf."
        if t.schritt is T.Schritt.TRAINIEREN:
            return "Du kannst jetzt das Training starten oder weitere Rufe aufnehmen."
        if t.schritt is T.Schritt.TESTEN:
            return ("Du kannst jetzt mit zehn Rufen testen. "
                    "Fürs Nachtraining nimm weitere Rufe oder Gegenbeispiele auf.")
        return "Du kannst übernehmen, erneut testen oder weitere Beispiele fürs Nachtraining aufnehmen."

    def _anleitung(self):
        self._warnen(self.name.text())
        text = f"{TITEL}. {self.aktiv.text()}. {HINWEIS} "
        if self.training.ladehinweis:
            text += self.training.ladehinweis + " "
        self._sprich(text + self._naechster_schritt())

    def _fokus_naechster(self):
        t = self.training
        if t.schritt is T.Schritt.GEGENBEISPIELE and len(t.rufe) < T.RUFE_EMPFOHLEN:
            return self.ruf
        return {
            T.Schritt.NAME: self.name,
            T.Schritt.RUFE: self.ruf,
            T.Schritt.GEGENBEISPIELE: self.hintergrund,
            T.Schritt.TRAINIEREN: self.trainieren,
            T.Schritt.TESTEN: self.testen,
            T.Schritt.ERGEBNIS: self.uebernehmen,
        }[t.schritt]

    def _fokus_setzen(self, ziel=None):
        ziel = ziel or self._fokus_naechster()
        if self.rollen.widget().isAncestorOf(ziel):
            self.rollen.ensureWidgetVisible(ziel)
        ziel.setFocus()

    def _sprich(self, text, danach=None, fokus=None):
        self.status.setText(text)
        self._weiter = danach or (lambda: self._fokus_setzen(fokus))
        self._anzeigen()
        # Zentral: NVDA zuerst, sonst die eigene Stimme; die Meldung
        # steht ausserdem im Statusfeld.
        ANSAGE.sage(text, self.stimme)

    def _verklungen(self):
        weiter, self._weiter = self._weiter, None
        self._anzeigen()
        if self._abbruch:
            self._abbruch_fertig()
        elif weiter is not None:
            weiter()

    def _starten(self, arbeit, fertig, *, anzeigen=False):
        self.pegel.setVisible(anzeigen)
        self.fortschritt.setVisible(anzeigen)
        self.pegel.setValue(0)
        self.fortschritt.setValue(0)
        aufgabe = self._aufgabe = Aufgabe(arbeit, self)
        self._arbeit_fertig = fertig
        aufgabe.fortschritt.connect(self._messwerte)
        aufgabe.phase.connect(self.status.setText)
        aufgabe.finished.connect(self._aufgabe_fertig)
        self._anzeigen()
        aufgabe.start()

    def _messwerte(self, pegel, anteil):
        self.pegel.setValue(pegel)
        self.fortschritt.setValue(round(anteil * 100))

    def _aufgabe_fertig(self):
        aufgabe, self._aufgabe = self._aufgabe, None
        fertig, self._arbeit_fertig = self._arbeit_fertig, None
        aufgabe.deleteLater()
        self._anzeigen()
        if self._abbruch:
            self._abbruch_fertig()
            return
        try:
            if aufgabe.fehler:
                raise ValueError(aufgabe.fehler)
            fertig(aufgabe.wert)
        except (ValueError, KeyError, OSError) as fehler:
            self._sprich(f"Der Vorgang ist fehlgeschlagen. {fehler}")

    def _ton_und_aufnahme(self, aufgabe, sekunden):
        from assi_ton import DIENST

        if DIENST.pausiert:
            raise ValueError("Schalte das Mikrofon vor der Aufnahme wieder ein.")
        DIENST.beep(880, 120)
        if not DIENST.leerlauf(grenze=5):
            raise ValueError("Der Startton konnte nicht abgespielt werden.")
        return self.mikrofon.aufnehmen(sekunden, aufgabe.fortschritt.emit,
                                       aufgabe.isInterruptionRequested)

    def _ruf_aufnehmen(self, nummer=None):
        index = len(self.training.rufe) if nummer is None else nummer
        ansage = (f"{RUF_ORDNUNG[index]} von vier" if index < len(RUF_ORDNUNG)
                  else f"Ruf {index + 1}")
        text = f"Sprich jetzt dein Wort. Nach dem Ton. {ansage}."
        self._sprich(text, lambda: self._starten(
            lambda a: self._ton_und_aufnahme(a, 2),
            lambda ton: self._ruf_fertig(ton, nummer, index), anzeigen=True))

    def _wiederholen(self):
        self._ruf_aufnehmen(self.rufe.currentIndex())

    def _ruf_fertig(self, ton, nummer, index):
        self.training.ruf_hinzufuegen(ton, nummer)
        self._rufliste(index)
        self._sprich(f"Ruf {index + 1} aufgenommen. " + self._naechster_schritt())

    def _hintergrund(self):
        self._sprich(HINTERGRUND, lambda: self._starten(
            lambda a: self._ton_und_aufnahme(a, T.HINTERGRUND_SEK),
            self._hintergrund_fertig, anzeigen=True))

    def _hintergrund_fertig(self, ton):
        self.training.hintergrund_hinzufuegen(ton)
        self._sprich("Gegenbeispiele aufgenommen. " + self._naechster_schritt())

    def _falschalarm_hinzufuegen(self):
        try:
            self.training.falschalarm_hinzufuegen()
        except (ValueError, KeyError, OSError) as fehler:
            self._sprich(str(fehler), fokus=self.falschalarm)
            return
        self._sprich("Die letzte Auslösung ist jetzt ein Gegenbeispiel. "
                     + self._naechster_schritt())

    def _trainieren(self):
        self._sprich("Ich lerne dein Wort.", lambda: self._starten(
            lambda _a: self.training.modell_berechnen(), self._gelernt))

    def _gelernt(self, modell):
        self.training.gelernt(modell)
        self._sprich("Das Training ist fertig. " + self._naechster_schritt())

    def _testen(self):
        text = ("Sag jetzt zehnmal dein Wort. Sprich nach jedem Ton einmal "
                "und warte dann auf den nächsten Ton.")
        self._sprich(text, lambda: self._starten(self._testrufe, self._testhintergrund,
                                                anzeigen=True))

    def _testrufe(self, aufgabe):
        rufe = []
        for nummer in range(1, T.TEST_RUFE + 1):
            if aufgabe.isInterruptionRequested():
                break
            aufgabe.phase.emit(f"Testruf {nummer} von {T.TEST_RUFE}. Nach dem Ton.")
            rufe.append(self._ton_und_aufnahme(aufgabe, T.TEST_RUF_SEK))
        return rufe

    def _testhintergrund(self, rufe):
        self._sprich(TEST_HINTERGRUND, lambda: self._starten(
            lambda a: self._ton_und_aufnahme(a, T.HINTERGRUND_SEK),
            lambda ton: self._test_auswerten(rufe, ton), anzeigen=True))

    def _test_auswerten(self, rufe, ton):
        self.status.setText("Ich werte den Test aus.")
        self._starten(lambda a: T.test_auswerten(
            self.training.modell, rufe, ton, self.training.konfig["pruefung"] is True,
            a.isInterruptionRequested), self._test_fertig)

    def _test_fertig(self, ergebnis):
        self.training.ergebnis = ergebnis
        self._sprich(ergebnis.text() + " " + self._naechster_schritt())

    def _speichern(self):
        try:
            self.training.speichern()
        except (ValueError, OSError) as fehler:
            self._sprich(f"Das Weckwort ließ sich nicht speichern. {fehler}")
            return
        self._sprich(f"Mein neues Weckwort ist {self.training.name}. {WEITER}",
                     fokus=self.schliessen)

    def _wort_wechseln(self):
        self._mit_verwerfen_bestaetigen(self._wort_neu)

    def _wort_neu(self):
        self.training.wort_wechseln()
        self.name.clear()
        self._rufliste()
        self._sprich(self._naechster_schritt())

    def _alexa(self):
        try:
            self.training.alexa_zurueckstellen()
        except OSError as fehler:
            self._sprich(f"Alexa ließ sich nicht einstellen. {fehler}")
            return
        self._sprich(f"Mein Weckwort ist wieder Alexa. {WEITER}")

    def _mit_verwerfen_bestaetigen(self, danach):
        if not self.training.geaendert:
            danach()
            return
        frage = "Die ungespeicherten Trainingsaufnahmen verwerfen?"

        def bestaetigen():
            if QMessageBox.question(
                    self, TITEL, frage,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
                danach()
            else:
                self._fokus_setzen()

        self._sprich(frage, bestaetigen)

    def _abbrechen(self):
        self._abbruch = True
        self.abbrechen.setEnabled(False)
        self.status.setText("Der Vorgang wird abgebrochen.")
        if self._aufgabe is not None:
            self._aufgabe.requestInterruption()

    def _abbruch_fertig(self):
        self._abbruch = False
        if self._schliessen:
            self._schliessen = False
            self._mit_verwerfen_bestaetigen(super().reject)
            return
        self._sprich("Vorgang abgebrochen. " + self._naechster_schritt())

    def reject(self):
        if self._schliessen:
            return
        if self._beschaeftigt():
            self._schliessen = True
            self._abbrechen()
        else:
            self._mit_verwerfen_bestaetigen(super().reject)
