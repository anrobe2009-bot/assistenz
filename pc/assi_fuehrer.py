# PATCH-MARKE: runden-11-august
# PATCH-MARKE: werkzeug-warten-11-august
"""Assistenz - der Gespraechsfuehrer als Faden.

Haelt die Werkzeugschleife am Laufen, ohne das Fenster
einzufrieren. urllib wartet blockierend auf die Antwort; im
Hauptfaden ausgefuehrt stuende die Oberflaeche zwei bis fuenf
Sekunden still, und bei einem haengenden Anbieter
fuenfundvierzig.

DIE SCHLEIFE

Das Modell bekommt die Frage und die Werkzeugliste. Es antwortet
entweder mit Text - dann ist es fertig - oder mit einem
Werkzeugruf. Dann wird das Werkzeug ausgefuehrt, das Ergebnis
in den Verlauf gehaengt und noch einmal gefragt.

In der letzten Runde werden keine Werkzeuge mehr angeboten. Ohne
diese Grenze koennte ein Modell im Kreis rufen, und der Benutzer saesse
vor einem Programm, das nie mehr etwas sagt.

DER BEGLEITTEXT

Der Benutzer hat am 10. August den Denkfehler benannt: Zwischen seiner
Frage und der Antwort stand Stille, ueberbrueckt von einem
Wartesatz aus einer festen Liste - Moment, ich schau nach. Immer
derselbe, egal worum es ging. Genau das Ablesen, gegen das der
ganze Umbau gerichtet war.

Dabei sagt das Modell laengst etwas dazu: Alle drei Anbieter
duerfen neben einem Werkzeugruf Text mitgeben, und sie tun es
auch - einen Satz zur Sache, nicht aus dem Regal. Dieser Code
hat ihn bloss weggeworfen und erst die Schlussantwort gemeldet.

Jetzt wird er gesprochen, waehrend das Werkzeug arbeitet. Die
Suche laeuft dann hinter einem Satz, der zur Frage passt, statt
hinter einer Worthuelse.

DIE ANZEIGE

Ein Werkzeug faesst die Oberflaeche nicht an - das waere ein
Qt-Zugriff aus einem fremden Faden und damit ein Absturz, der
nur manchmal kommt. Stattdessen meldet der Faden einen
Anzeigewunsch ueber ein Signal, und assi.py fuehrt ihn im
Hauptfaden aus.
"""

from PySide6.QtCore import QThread, Signal

import assi_agenten as AGENTEN
import assi_denker as DENKER
import assi_einstellungen as EINSTELLUNGEN
import assi_werkzeuge as WERKZEUGE
from assi_haltung import systemtext

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


# Hoechstzahl der Runden mit Werkzeugen.
#
# Stand bis zum 11. August auf 4. Das reicht fuer eine Frage,
# nicht fuer mehrere Auftraege in einem Satz: Bei Nachrichten,
# PDF, weiteren Nachrichten und einem Anruf war nach der
# Recherche Schluss, und der dritte Auftrag fiel lautlos aus.
HOECHSTENS = 10

# So viele Zuege bleiben im Verlauf. Ein Werkzeuggespraech
# erzeugt drei Zuege je Frage, deshalb reicht eine Frage-Antwort-
# Folge nicht als Mass.
VERLAUF_LAENGE = 40


class Fuehrer(QThread):
    """Ein Wortwechsel mit dem Sprachmodell, samt Werkzeugen."""

    antwort = Signal(str)
    begleitung = Signal(str)

    # Werkzeuge, die in die Welt eingreifen. Sie warten, bis der
    # Begleitsatz zu Ende gesprochen ist. Alles andere - holen,
    # nachsehen, suchen - laeuft nebenher weiter.
    WIRKENDE = ("anrufen", "annehmen", "auflegen", "aufhaengen",
                "notiz_ablegen", "pdf_ablegen", "datei_ablegen",
                "programm_starten", "programm_beenden",
                "telefonbuch_eintragen", "telefonbuch_loeschen")

    # PATCH-MARKE: schnelle-werkzeuge-14-oktober
    # Werkzeuge, deren Antwort praktisch sofort da ist. Ein
    # Vorab-Satz ("Ich schaue mal nach") wirkt hier nur wie eine
    # Verzoegerung, weil die Antwort schneller kommt als der Satz
    # gesprochen ist - anders als bei einer echten Recherche
    # (Suche, Nachrichten, Dateien), wo die Wartezeit wirklich
    # ueber drei Sekunden liegen kann.
    #
    # "jetzt" ist der in assi_werkzeuge.py angemeldete Name fuer
    # Uhrzeit UND Datum zusammen - es gibt dafuer kein eigenes
    # "uhrzeit"- oder "datum"-Werkzeug.
    SCHNELLE_WERKZEUGE = ("wetter", "jetzt")
    anzeige = Signal(object)
    stoerung = Signal(str)
    # PATCH-MARKE zustandarbeit
    # Welches Werkzeug gerade laeuft. In der Fenstermitte stand
    # sonst Antwortet, waehrend gesucht wurde.
    taetigkeit = Signal(str)

    def __init__(self, text, verlauf=None, zusatz="", fachbereich="allgemein",
                quelle="pc", parent=None):
        super().__init__(parent)
        self.text = text
        self.verlauf = list(verlauf or [])
        self.zusatz = zusatz
        self.fachbereich = fachbereich or "allgemein"
        # Woher der Satz kam - heute immer pc. Der Wert wird nur
        # mitgefuehrt, noch nicht ausgewertet. Vorbereitung dafuer,
        # dass spaeter weitere Quellen (Satelliten) dazukommen,
        # ohne die Ablaufe hier umbauen zu muessen.
        self.quelle = quelle or "pc"
        self.anbieter = None
        self.ausgewichen = False
        self.kontakt_rueckfrage = None
        self._gesagt = []
        self._fertig_gemeldet = False

    # PATCH-MARKE: garantierter-endzustand-30-september
    # Ohne diese Huelle blieb der Rahmen an mehreren Stellen fuer
    # immer auf denkt oder netz stehen: eine Ausnahme mitten in
    # _run_innen liess run() abstuerzen, ohne dass antwort oder
    # stoerung je ausgeloest wurde - und nur diese beiden Signale
    # fuehren zurueck in einen Ruhezustand. Jetzt meldet run()
    # in jedem Fall etwas, notfalls eine leere Antwort. Die fuehrt
    # ueber stimme.sprich("") sofort zu gesprochen und damit zu
    # _nach_dem_sprechen, das den Rahmen zuruecksetzt.
    def run(self):
        try:
            self._run_innen()
        except Exception as fehler:
            log("Fuehrer abgestuerzt: %s" % fehler, "error")
            self.stoerung.emit("Da ist etwas schiefgegangen. Frag mich "
                               "noch einmal.")
            self._fertig_gemeldet = True
        finally:
            if not self._fertig_gemeldet:
                log("Fuehrer endete ohne Antwort oder Stoerung, "
                    "Rahmen wird ueber eine leere Antwort "
                    "zurueckgesetzt.")
                self._fertig_gemeldet = True
                self.antwort.emit("")

    def _run_innen(self):
        import assi_einkauf as EINKAUF
        if EINKAUF.ist_einkaufsbefehl(self.text):
            try:
                antwort = EINKAUF.einkaufszettel_befehl(
                    self.text, startansage=self.begleitung.emit)
            except Exception as fehler:
                log("Einkauf im Fuehrer: %s" % type(fehler).__name__,
                    "error")
                antwort = EINKAUF.TEXT_FEHLER
            self._fertig_gemeldet = True
            self.antwort.emit(antwort or EINKAUF.TEXT_FEHLER)
            return
        log("Fuehrer startet: fachbereich=%s quelle=%s"
            % (self.fachbereich, self.quelle))
        # Der Satz geht an das Postwerkzeug: Abschicken prueft dort
        # selbst, ob er ein ausdrueckliches Ja ist.
        try:
            import assi_werkzeug_post as POSTWERKZEUG
            POSTWERKZEUG.nutzersatz_merken(self.text)
        except Exception as fehler:
            log("Postwerkzeug: Satz nicht gemerkt (%s)"
                % type(fehler).__name__, "warning")
        self.verlauf.append(DENKER.zug_nutzer(self.text))
        werkzeugliste = WERKZEUGE.liste(self.fachbereich)

        # Agentenprofile (Jarvis-Erweiterung, Stufe eins): der
        # kurze Ueberblick kommt immer mit, das volle Profil -
        # Hauptaufgabe und Wissensbasis - nur fuer den Fachbereich,
        # der tatsaechlich erkannt wurde. Beides liegt editierbar
        # in assi_agenten.py/agenten.json, nicht fest im Code.
        zusatz_teile = [self.zusatz, AGENTEN.uebersicht_text()]
        if self.fachbereich != "allgemein":
            zusatz_teile.append(AGENTEN.profil_text(
                self.fachbereich,
                helfernamen=EINSTELLUNGEN.helfernamen_an()))
        zusatz = "\n\n".join(teil for teil in zusatz_teile if teil)

        haltung = systemtext(zusatz)
        text = ""

        for runde in range(HOECHSTENS + 1):
            letzte = (runde == HOECHSTENS)

            ergebnis = DENKER.frage(
                None,
                systemtext=haltung,
                verlauf=self.verlauf,
                werkzeuge=None if letzte else werkzeugliste,
                gespraech=True)

            self.anbieter = ergebnis.get("anbieter")
            if ergebnis.get("ausgewichen"):
                self.ausgewichen = True

            if ergebnis.get("fehler"):
                self._fertig_gemeldet = True
                self.stoerung.emit(ergebnis["fehler"])
                return

            rufe = ergebnis.get("rufe") or []
            text = ergebnis.get("text") or ""
            self.verlauf.append(DENKER.zug_modell(text, rufe))

            if not rufe:
                break

            if any(ruf["name"] == "einkaufszettel" for ruf in rufe):
                self._fertig_gemeldet = True
                self.antwort.emit(EINKAUF.TEXT_FEHLER)
                return

            # Eine Kontaktfrage beendet den Zug. Die Antwort muss vom
            # Nutzer kommen, bevor weitere Werkzeuge ausgefuehrt werden.
            for ruf in rufe:
                if ruf["name"] == "kontakt_rueckfrage":
                    getan = WERKZEUGE.ausfuehren(ruf["name"], ruf["eingabe"])
                    if getan.get("kontakt_rueckfrage"):
                        self.kontakt_rueckfrage = getan["kontakt_rueckfrage"]
                        self.verlauf[-1] = DENKER.zug_modell(
                            getan["daten"]["frage"], [])
                        self.verlauf = self.verlauf[-VERLAUF_LAENGE:]
                        self._fertig_gemeldet = True
                        self.antwort.emit(getan["daten"]["frage"])
                        return

            # Der Satz, den das Modell neben den Werkzeugruf
            # gestellt hat, wird sofort gesprochen. Er gehoert
            # zur Frage - anders als der alte Wartesatz, der bei
            # jedem Thema derselbe war. Ausnahme siehe
            # _braucht_begleitung.
            if self._braucht_begleitung(text, rufe):
                self._begleiten(text)

            for ruf in rufe:
                log("Werkzeug %s %s" % (ruf["name"], ruf["eingabe"]))
                # Wirkende Werkzeuge warten, bis ausgesprochen
                # ist. Sonst klingelt das Telefon mitten im
                # Vorlesen - genau das ist am 11. August
                # passiert.
                if ruf["name"] in self.WIRKENDE:
                    self._ausreden_lassen()
                self.taetigkeit.emit(ruf["name"])

                # PATCH-MARKE begleiten-zwischenstand
                import time as _zeit
                _begonnen = _zeit.time()

                getan = WERKZEUGE.ausfuehren(ruf["name"],
                                             ruf["eingabe"])

                if getan.get("anzeige"):
                    self.anzeige.emit(getan["anzeige"])

                # Hat das Werkzeug etwas zu erzaehlen, kommt es
                # sofort - auch wenn danach noch weitere Rufe
                # folgen. Wer nicht sieht, was geschieht, soll
                # nicht vor einem stummen Fenster warten.
                _melden = None
                try:
                    _melden = (getan.get("daten") or {}).get("melden")
                except Exception:
                    _melden = None

                if _melden:
                    # Vom Werkzeug selbst, aus dem Code: wird nicht
                    # gegengeprueft (bei Mails ist es der Wortlaut).
                    self._begleiten(str(_melden), pruefen=False)
                elif _zeit.time() - _begonnen > 2.0:
                    # Kein eigener Satz, aber es hat gedauert.
                    # Dann wenigstens ein Lebenszeichen mit dem,
                    # was das Werkzeug tat.
                    _wort = self.WORTE.get(ruf["name"], "")
                    if _wort:
                        self._begleiten(_wort)
                self.verlauf.append(DENKER.zug_werkzeug(
                    ruf["kennung"], ruf["name"], getan["daten"]))

        if rufe and runde >= HOECHSTENS - 1:
            # Die Runden sind aufgebraucht, das Modell wollte
            # aber noch greifen. Das gehoert gesagt: Wer nicht
            # sehen kann, was passiert, wartet sonst auf etwas,
            # das nie kommt.
            log("Runden aufgebraucht, Auftrag unvollstaendig.")
            self.begleitung.emit(
                "Ich komme hier nicht weiter, das war mir zu "
                "viel auf einmal. Sag mir noch einmal, was "
                "davon noch offen ist.")

        self.verlauf = self.verlauf[-VERLAUF_LAENGE:]

        if not text:
            # Kein Text nach allen Runden: Das Modell hat nur
            # gegriffen und nie geredet.
            if self._gesagt:
                # Immerhin lief eine Begleitung - dann war es
                # nicht stumm, und eine Fehlermeldung waere
                # jetzt verwirrender als Schweigen.
                return
            self._fertig_gemeldet = True
            self.stoerung.emit("Da habe ich mich verrannt. "
                               "Frag noch einmal.")
            return

        # Hat das Modell zum Schluss denselben Satz wiederholt,
        # den es schon als Begleitung gesagt hat, faellt er weg.
        # Zweimal dasselbe zu hoeren wirkt wie ein Stottern.
        if self._schon_gesagt(text):
            log("Schlusssatz war schon die Begleitung, "
                "uebersprungen.")
            return

        # Lief ein Postwerkzeug, wird der Modelltext gegen den Inhalt
        # der Mail geprueft: Erfundene Orte, Zeiten oder Namen
        # werden nicht gesprochen.
        text = self._post_geprueft(text)
        if not (text or "").strip():
            # Verworfen: Der Wortlaut war schon gesprochen. Die leere
            # Antwort setzt den Rahmen zurueck (siehe run()).
            return

        self._fertig_gemeldet = True
        self.antwort.emit(text)

    # ------------------------------------------------ intern

    @staticmethod
    def _braucht_begleitung(text, rufe):
        """Ob der Vorab-Satz gesprochen werden soll.

        PATCH-MARKE: schnelle-werkzeuge-14-oktober
        Nein, wenn das Modell nichts gesagt hat, oder wenn
        ausschliesslich schnelle Werkzeuge gerufen werden - dort
        kommt die eigentliche Antwort oft schneller als der
        Vorab-Satz gesprochen ist, und er wirkt dann nur wie eine
        unnoetige Verzoegerung (Wetter, Uhrzeit, Datum)."""
        if not (text or "").strip():
            return False
        return not all(ruf["name"] in Fuehrer.SCHNELLE_WERKZEUGE
                      for ruf in rufe)

    def _ausreden_lassen(self):
        """Wartet, bis die Sprachausgabe fertig ist.

        Nur die Sprech-Faeden werden abgewartet, die Oberflaeche
        wird nicht angefasst - aus einem Hintergrundfaden waere
        das ein Absturz, der nur manchmal kommt.

        Der Stimmdienst liegt im Fenster als self.stimme. Ein
        erster Versuch griff auf assi_stimme.STIMMDIENST zu, den
        es nicht gibt - das Warten haette dann still nie
        stattgefunden.

        Die Obergrenze verhindert, dass ein haengender Sprecher
        den ganzen Auftrag festhaelt. Lieber ein Anruf, der
        einen halben Satz ueberlappt, als einer, der nie
        kommt."""
        try:
            fenster = self.parent()
            dienst = getattr(fenster, "stimme", None)
            if dienst is None:
                log("Kein Stimmdienst erreichbar, "
                    "Werkzeug wartet nicht.")
                return
            if not dienst.beschaeftigt():
                return
            log("Werkzeug wartet, bis ausgesprochen ist.")
            dienst.warten(20000)
        except Exception as fehler:
            log("Warten auf die Stimme misslang: %s" % fehler)

    # PATCH-MARKE begleiten-zwischenstand
    # Was gesagt wird, wenn ein Werkzeug gedauert hat und
    # selbst nichts zu melden hatte. Bewusst knapp und im
    # Rueckblick formuliert - der Ruf ist ja schon vorbei.
    WORTE = {
        "post_lesen": "So, ich war im Postfach.",
        "post_vorlesen": "Ich habe die Nachricht.",
        "post_antworten": "Die Antwort steht.",
        "post_abschicken": "Ist raus.",
        "post_wegraeumen_ja": "Weggeräumt.",
        "nachrichten": "Die Schlagzeilen habe ich.",
        "artikel": "Den Artikel habe ich.",
        "suche": "Ich habe etwas gefunden.",
        "wetter": "Die Wetterdaten sind da.",
        "kalender_nachsehen": "Ich habe in den Kalender gesehen.",
        "kalender_eintragen": "Der Termin steht im Kalender.",
        "notiz_ablegen": "Die Notiz liegt in der Ablage.",
        "pdf_ablegen": "Das PDF liegt in der Ablage.",
    }

    @staticmethod
    def _post_geprueft(text):
        """Prueft Modelltext gegen den Mailinhalt, falls ein
        Postwerkzeug lief (siehe assi_werkzeug_post.antwort_pruefen).
        Erfundene Angaben fuehren zum Verwerfen oder zum Originaltext.
        Faellt die Pruefung selbst aus, geht der Text unveraendert
        durch - sie ist eine zweite Sicherung, kein Ersatz fuer den
        Wortlaut, den der Code spricht."""
        try:
            import assi_werkzeug_post as POSTWERKZEUG
            return POSTWERKZEUG.antwort_pruefen(text)
        except Exception as fehler:
            log("Postpruefung: %s" % type(fehler).__name__, "warning")
            return text

    def _begleiten(self, text, pruefen=True):
        """Spricht den Satz, der neben dem Werkzeugruf stand."""
        satz = text.strip()
        if pruefen:
            satz = (self._post_geprueft(satz) or "").strip()
            if not satz:
                return
        if self._schon_gesagt(satz):
            return
        self._gesagt.append(satz)
        self.begleitung.emit(satz)

    def _schon_gesagt(self, text):
        """War dieser Satz schon dran?

        Verglichen wird ohne Satzzeichen und Grossschreibung:
        Modelle wiederholen sich gern mit winzigen
        Abweichungen."""
        kern = "".join(z for z in (text or "").lower() if z.isalnum())
        if not kern:
            return True
        for alt in self._gesagt:
            alter = "".join(z for z in alt.lower() if z.isalnum())
            if kern == alter or kern in alter or alter in kern:
                return True
        return False
