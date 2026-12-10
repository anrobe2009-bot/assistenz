"""Assistenz - der Vorrat.

Alles, wonach der Benutzer fragen koennte, liegt schon da, bevor er
fragt. Ein Werkzeug des Gespraechsfuehrers greift nur hinein
und geht nie selbst ins Netz. So kostet eine Frage nur noch das
Formulieren - zwei bis drei Sekunden, nicht zehn.

WARUM DIESER VORRAT UND NICHT DER ALTE

assi_wetter hat schon einen Vorrat, aber der waermt fertig
formulierte Saetze vor: die Kurzfassung fuer heute, die lange
Fassung fuer sieben Tage, den Zweig fuer morgen. Genau das
Ablesen, das wegfallen soll.

Hier liegen nur die rohen Zahlen. Sechzehn Tage in einem Stueck -
darin steckt jede Frage von einem bis sechzehn Tagen. Wer drei
Tage will, nimmt die ersten drei. Ein zweiter Abruf dafuer waere
sinnlos.

Bei den Nachrichten gab es bisher gar keinen Vorrat: Jede Frage
ging ins Netz, mit bis zu neunzig Sekunden Zeitlimit. Jetzt
werden die eingestellten Themen laufend im Hintergrund geholt.

WAS DER VORRAT NICHT TUT

Er formuliert nicht, er waehlt nicht aus und er entscheidet
nicht, was der Benutzer gemeint hat. Er haelt Zahlen frisch. Alles
andere gehoert dem Gespraechsfuehrer.
"""

import json
import os
import threading
import time

from assi_einstellungen import basis, lade_einstellungen

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)

import assi_wetter as WETTER


# Wie lange ein Bestand als frisch gilt, in Sekunden - danach holt
# der Hintergrundfaden erneut, egal ob es Tag oder Nacht ist oder
# ob der Benutzer gerade schlaeft. Akute Infos sollen immer bereitstehen.
#
# Wetter alle fuenfzehn Minuten: Die Vorhersage aendert sich
# langsam, die aktuelle Aussentemperatur schneller - und die steht
# auf der Kachel oben links.
#
# Nachrichten alle dreissig Minuten, Tag und Nacht: Ein Abruf
# kostet Geld und ein paar Sekunden. Haeufiger waere Verschwendung,
# denn in einer halben Stunde geschieht selten etwas, das nicht
# auch eine halbe Stunde spaeter noch stimmt. Fruehre lief das nur
# zweimal am Tag (sechs und dreizehn Uhr) - das liess den Vorrat
# nachts und am Nachmittag veralten, genau wenn der Benutzer am ehesten
# ungeplant fragt.
FRISCHE_WETTER = 900.0
FRISCHE_NACHRICHTEN = 1800.0

# PATCH-MARKE vorrat-immer-frisch
# Ab diesem Alter sagt die Antwort ehrlich, von wann sie ist,
# statt eine veraltete Zahl als aktuell auszugeben. Grosszuegiger
# als die Auffrischfrist: Ein einzelner verpasster Takt (Netz war
# kurz weg) soll nicht sofort als alt gelten.
ALT_WETTER_SEK = 3600.0
ALT_NACHRICHTEN_SEK = 3 * 3600.0

# Das Postfach wird oefter nachgesehen. Ein Abruf dauert keine
# zwei Sekunden fuer alle drei Konten.
FRISCHE_POST = 600.0

# Wie oft der Faden nachsieht, ob etwas alt geworden ist.
TAKT = 60.0

# Sechzehn Tage, weil Open-Meteo nicht mehr liefert und jede
# kuerzere Frage darin enthalten ist.
TAGE = 16

# PATCH-MARKE vorrat-immer-frisch
# Die Reihenfolge ist zugleich die Reihenfolge der Kurzfassung:
# Welt, kuenstliche Intelligenz, Wissenschaft.
VORGABE_THEMEN = ["Welt", "Künstliche Intelligenz", "Wissenschaft"]

# PATCH-MARKE vorrat-immer-frisch
# Ein Vorrat, eine Datei - vorher lag nur Nachrichten auf der
# Platte, Wetter kam nach jedem Neustart neu. Der alte Dateiname
# wird beim Laden noch gelesen, falls er von einem frueheren Lauf
# da liegt, damit keine schon gesammelten Meldungen verloren gehen.
VORRAT_DATEI = os.path.join(basis(), "vorrat.json")
_ALTE_NACHRICHTEN_DATEI = os.path.join(basis(), "nachrichten_vorrat.json")


def _schluessel(text):
    """Der Ablageschluessel eines Themas.

    Umlaute werden umschrieben, damit Koeln und Köln derselbe
    Bestand sind. Das Sprachmodell schreibt die Themen mal so und
    mal so - am 10. August fragte es mit Koeln nach, waehrend der
    Vorrat unter köln lag. Der Vorrat griff dadurch nie, und jede
    Nachrichtenfrage kostete wieder zwanzig Sekunden."""
    text = (text or "").strip().lower()
    for von, nach in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"),
                      ("ß", "ss")):
        text = text.replace(von, nach)
    return text


def _uhrzeit_wort(zeitpunkt):
    """Die Stunde eines Zeitpunkts, gesprochen: 9 Uhr, 14 Uhr."""
    import datetime
    if not zeitpunkt:
        return "unbekannter Zeit"
    return "%d Uhr" % datetime.datetime.fromtimestamp(zeitpunkt).hour


def _alt_zusatz(zeitpunkt, schwelle):
    """Ein ehrlicher Zusatz, wenn ein Bestand aelter als die
    Schwelle ist - sonst ein leerer Text.

    PATCH-MARKE vorrat-immer-frisch
    der Benutzer soll nie eine veraltete Zahl fuer aktuell halten. Lieber
    eine Stunde alte Zahlen mit Zeitstempel als gar keine - aber
    niemals stillschweigend."""
    if not zeitpunkt:
        return ""
    if time.time() - zeitpunkt <= schwelle:
        return ""
    return " Stand von %s." % _uhrzeit_wort(zeitpunkt)


def themen():
    """Die Themen, die vorgehalten werden.

    Stehen in einstellungen.json unter nachrichten, Schluessel
    themen. Der Benutzer soll sie spaeter im Einstellungsfenster
    ankreuzen koennen - bis dahin gelten die Vorgaben."""
    daten = (lade_einstellungen().get("nachrichten") or {})
    liste = daten.get("themen")
    if isinstance(liste, list) and liste:
        return [str(t) for t in liste if str(t).strip()]
    return list(VORGABE_THEMEN)


class Vorrat:
    """Haelt Wetter und Nachrichten frisch.

    zeit_funktion ist nur fuer Tests gedacht: Eine Attrappe steht an
    der Stelle von time.time, damit sich Takt und Alterung ohne
    echte Wartezeit pruefen lassen."""

    def __init__(self, zeit_funktion=None):
        self._schloss = threading.Lock()
        self._wetter = {}       # ort -> (zeitpunkt, daten)
        self._nachrichten = {}  # thema -> (zeitpunkt, meldungen)
        self._faden = None
        self._laeuft = False
        self._zeit = zeit_funktion or time.time
        self._laden()

    # ------------------------------------------------ Zugriff

    def wetter(self, ort=None):
        """Die Wetterdaten fuer einen Ort, sechzehn Tage.

        Liegt nichts bereit, wird geholt und gewartet. Das
        passiert nur beim allerersten Mal oder wenn ein fremder
        Ort gefragt ist - im Regelfall ist es ein Zugriff auf
        den Speicher und kostet nichts."""
        schluessel = (ort or "").strip().lower() or "_heimat"

        with self._schloss:
            eintrag = self._wetter.get(schluessel)
        if eintrag and self._zeit() - eintrag[0] <= FRISCHE_WETTER:
            return eintrag[1]

        daten = self._wetter_holen(ort)
        if daten is None and eintrag:
            # Lieber ein halbe Stunde alte Zahlen als gar keine.
            log("Wetter fuer %s nicht erneuerbar, nehme den alten "
                "Bestand." % schluessel, "warning")
            return eintrag[1]
        return daten

    def wetter_stufe_bereit(self, stufe):
        """Der vorab erzeugte Text einer Wetterstufe (temperatur,
        kurz, ganz) fuer die Heimat, mit Zeitstempel - oder None,
        wenn noch nichts da ist.

        PATCH-MARKE vorrat-immer-frisch
        Holt nichts nach: Wer das braucht, nutzt wetter(). Diese
        Methode ist fuer die beilaeufige Frage nach heute gedacht,
        die sofort beantwortet werden soll oder gar nicht ueber den
        Vorrat laeuft."""
        with self._schloss:
            eintrag = self._wetter.get("_heimat")
        if not eintrag:
            return None
        zeitpunkt, daten = eintrag
        text = (daten.get("stufen") or {}).get(stufe)
        if not text:
            return None
        return text, zeitpunkt

    def nachrichten(self, thema=None):
        """Die Meldungen zu einem Thema.

        Ohne Thema kommen alle vorgehaltenen zusammen. Ein
        unbekanntes Thema wird geholt - so kann der
        Gespraechsfuehrer auch nach etwas fragen, das nicht in
        den Einstellungen steht."""
        if not thema:
            gesammelt = []
            with self._schloss:
                for _, (_, meldungen) in self._nachrichten.items():
                    gesammelt.extend(meldungen)
            return gesammelt

        schluessel = _schluessel(thema)
        with self._schloss:
            eintrag = self._nachrichten.get(schluessel)
        if eintrag and self._zeit() - eintrag[0] <= FRISCHE_NACHRICHTEN:
            return eintrag[1]

        meldungen = self._nachrichten_holen(thema)
        if meldungen is None and eintrag:
            log("Nachrichten zu %s nicht erneuerbar, nehme den "
                "alten Bestand." % thema, "warning")
            return eintrag[1]
        return meldungen or []

    def nachrichten_bereit(self, thema):
        """Wie nachrichten(), aber ohne nachzuladen.

        None, wenn zu diesem Thema noch gar nichts im Vorrat liegt
        - sonst (zeitpunkt, meldungen), auch wenn es schon alt ist.
        Fuer die sofortige Kurzfassung: Die soll nie auf ein
        Netzwerk warten."""
        with self._schloss:
            return self._nachrichten.get(_schluessel(thema))

    def stand(self):
        """Was gerade bereitliegt, mit Alter in Sekunden.

        Fuer die Fehlersuche: Ob eine Antwort langsam war, weil
        der Vorrat leer stand, sieht man sonst nirgends."""
        jetzt = self._zeit()
        with self._schloss:
            return {
                "wetter": {k: {"alter": round(jetzt - w),
                               "tage": _tageszahl(d)}
                           for k, (w, d) in self._wetter.items()},
                "nachrichten": {k: {"alter": round(jetzt - w),
                                    "meldungen": len(m)}
                                for k, (w, m) in self._nachrichten.items()},
            }

    def stand_satz(self):
        """Ein gesprochener Satz: wann Wetter und Nachrichten
        zuletzt aktualisiert wurden - fuer wie aktuell bist du."""
        with self._schloss:
            wetter_eintrag = self._wetter.get("_heimat")
            zeiten_nachrichten = [w for w, _ in self._nachrichten.values()]
        if wetter_eintrag:
            wetter_teil = ("Das Wetter ist von %s"
                          % _uhrzeit_wort(wetter_eintrag[0]))
        else:
            wetter_teil = "Das Wetter habe ich noch nicht geholt"
        if zeiten_nachrichten:
            nachrichten_teil = ("die Nachrichten sind von %s"
                                % _uhrzeit_wort(min(zeiten_nachrichten)))
        else:
            nachrichten_teil = "die Nachrichten habe ich noch nicht geholt"
        return "%s, %s." % (wetter_teil, nachrichten_teil)

    @staticmethod
    def _vorab_sprechen(texte):
        """Erzeugt die Sprachdateien zu fertigen Texten schon jetzt,
        nicht erst wenn der Benutzer fragt.

        PATCH-MARKE vorrat-immer-frisch
        Best Effort: Scheitert es, bleibt der Text trotzdem im
        Vorrat - die Synthese holt die fehlende Datei beim
        naechsten Sprechen einfach nach."""
        try:
            import assi_stimme as STIMMEMODUL
            STIMMEMODUL.vorab_erzeugen(list(texte))
        except Exception as e:
            log("Vorrat: Sprachbausteine nicht vorbereitet: %s" % e,
                "warning")

    # ------------------------------------------------ Betrieb

    def starten(self):
        """Startet den Faden, der den Vorrat frisch haelt.

        Wird beim Programmstart einmal gerufen. Der erste
        Durchgang laeuft sofort, damit gleich etwas dasteht."""
        if self._laeuft:
            return self._faden
        self._laeuft = True
        self._faden = threading.Thread(target=self._schleife,
                                       daemon=True)
        self._faden.start()
        return self._faden

    def anhalten(self):
        self._laeuft = False

    def _schleife(self):
        while self._laeuft:
            try:
                self._durchgang()
            except Exception as e:
                log("Vorrat: %s" % e, "error")
            # In kleinen Schritten warten, damit das Programm
            # beim Beenden nicht eine Minute lang haengt.
            gewartet = 0.0
            while self._laeuft and gewartet < TAKT:
                time.sleep(1.0)
                gewartet += 1.0

    def _durchgang(self):
        jetzt = self._zeit()

        # Das Wetter im kurzen Takt: Die aktuelle Temperatur steht
        # auf der Kachel und aendert sich im Tagesverlauf. Die
        # Vorhersage kommt aus derselben Abfrage und kostet nicht
        # extra.
        with self._schloss:
            eintrag = self._wetter.get("_heimat")
        if not eintrag or jetzt - eintrag[0] > FRISCHE_WETTER:
            self._wetter_holen(None)

        # PATCH-MARKE vorrat-immer-frisch
        # Dieselbe Frist wie beim beilaeufigen Zugriff, rund um
        # die Uhr - auch nachts und im Ruhemodus. Fruehre lief das
        # nur zweimal am Tag (sechs und dreizehn Uhr): Fragte
        # der Benutzer nachmittags oder nachts, war der Bestand bis zu
        # acht Stunden alt, ohne dass es im Satz auffiel.
        for thema in themen():
            if not self._laeuft:
                return
            schluessel = _schluessel(thema)
            with self._schloss:
                eintrag = self._nachrichten.get(schluessel)
            wann = eintrag[0] if eintrag else 0
            if not eintrag or jetzt - wann > FRISCHE_NACHRICHTEN:
                self._nachrichten_holen(thema)

        # PATCH-MARKE vorrat-immer-frisch
        # Die Kurzfassung gleich mitsprechen lassen, damit auch sie
        # ohne Wartezeit auf die Synthese herauskommt - nicht nur
        # die rohen Meldungen je Thema.
        if self._laeuft:
            try:
                import assi_nachrichten as NEWS
                kurz = NEWS.kurzfassung_aus_vorrat()
                if kurz:
                    self._vorab_sprechen([kurz])
            except Exception as e:
                log("Vorrat: Kurzfassung nicht vorbereitet: %s" % e,
                    "warning")

        # Das Postfach frisch halten, damit ein Abruf nur
        # zugreift. Faellt es aus, laeuft der Rest weiter - ein
        # stiller Postfachfehler darf den Vorrat nicht anhalten.
        if not self._laeuft:
            return

        if jetzt - getattr(self, "_post_zuletzt", 0) > FRISCHE_POST:
            self._post_zuletzt = jetzt
            try:
                import assi_mail as POST
                for konto in POST.konten():
                    if not self._laeuft:
                        return
                    if not konto.get("aktiv", True):
                        continue
                    POST.abgleichen(name=konto["name"])
            except Exception as e:
                log("Vorrat Postfach: %s" % e, "error")

    # ------------------------------------------------ Holen
    def _wetter_holen(self, ort):
        schluessel = (ort or "").strip().lower() or "_heimat"
        begonnen = self._zeit()
        try:
            # vorhersage liefert ein Paar: Ortsname und Liste der
            # Tage. Nicht ein Woerterbuch - das war am 10. August
            # meine falsche Annahme, und weil ein Paar mit leerer
            # Liste trotzdem wahr ist, fiel es nicht auf.
            name, tage = WETTER.vorhersage(ort, TAGE)
        except Exception as e:
            log("Vorrat: Wetter %s fehlgeschlagen nach %.1f s: %s"
                % (schluessel, self._zeit() - begonnen, e), "error")
            return None

        if not tage:
            log("Vorrat: Wetter %s kam leer zurueck (Ort: %s, %.1f s)."
                % (schluessel, name, self._zeit() - begonnen), "warning")
            return None

        daten = {"ort": name, "tage": tage}

        # PATCH-MARKE vorrat-immer-frisch
        # Nur fuer die Heimat: die drei Stufen (nur Temperatur,
        # dazwischen, ganz) gleich als fertigen Text ablegen, damit
        # eine beilaeufige Frage nach heute nur noch abgelesen
        # werden muss, statt selbst noch einmal zu rechnen oder gar
        # ins Netz zu gehen. Ein Fehlschlag hier wirft den Rest
        # nicht um - die Kacheldaten oben sind trotzdem da.
        if schluessel == "_heimat":
            try:
                stelle, jetzt_block, taeglich, hourly = \
                    WETTER.heute_rohdaten(ort)
                if stelle is not None:
                    daten["stufen"] = WETTER.alle_stufen(
                        stelle, jetzt_block, taeglich, hourly)
                    self._vorab_sprechen(daten["stufen"].values())
            except Exception as e:
                log("Vorrat: Stufen fuer heute nicht erneuerbar: %s"
                    % e, "warning")

        with self._schloss:
            self._wetter[schluessel] = (self._zeit(), daten)
        log("Vorrat: Wetter %s aufgefrischt, %d Tage (%.1f s)."
            % (schluessel, len(tage), self._zeit() - begonnen))
        self._sichern()
        return daten

    def _nachrichten_holen(self, thema):
        # Erst hier importiert: assi_nachrichten zieht PySide6
        # und assi_kopf nach sich. Wer den Vorrat nur zum Pruefen
        # laedt, soll das nicht mitschleppen.
        try:
            import assi_nachrichten as NEWS
        except Exception as e:
            log("Vorrat: assi_nachrichten fehlt: %s" % e, "error")
            return None

        begonnen = self._zeit()
        try:
            # run() wird bewusst direkt gerufen, nicht start():
            # Der Faden laeuft schon, ein zweiter brauchte einen
            # Signalempfaenger, den es hier nicht gibt. Das
            # Briefing macht es genauso.
            sammler = NEWS.Sammeln(thema)
            sammler.run()
            meldungen = list(getattr(sammler, "_ergebnis", []) or [])
        except Exception as e:
            log("Vorrat: Nachrichten %s fehlgeschlagen nach %.1f s: %s"
                % (thema, self._zeit() - begonnen, e), "error")
            return None

        if not meldungen:
            log("Vorrat: keine Meldungen zu %s (%.1f s)."
                % (thema, self._zeit() - begonnen), "warning")
            return None

        with self._schloss:
            self._nachrichten[_schluessel(thema)] = (self._zeit(),
                                                     meldungen)
        log("Vorrat: %d Meldungen zu %s (%.1f s)."
            % (len(meldungen), thema, self._zeit() - begonnen))
        self._sichern()
        return meldungen

    # ------------------------------------------------ Platte

    def _sichern(self):
        """Legt Wetter und Nachrichten auf die Platte.

        PATCH-MARKE vorrat-immer-frisch
        Frueher wurde nur das Wetter nicht gesichert - das sei in
        zwei Sekunden wieder da. Genau diese Wartezeit soll nach
        einem Neustart aber entfallen, deshalb jetzt auch das
        Wetter samt der drei vorberechneten Stufen."""
        try:
            with self._schloss:
                inhalt = {
                    "wetter": {k: {"zeitpunkt": w, "daten": d}
                              for k, (w, d) in self._wetter.items()},
                    "nachrichten": {k: {"zeitpunkt": w, "meldungen": m}
                                   for k, (w, m)
                                   in self._nachrichten.items()},
                }
            with open(VORRAT_DATEI, "w", encoding="utf-8") as f:
                json.dump(inhalt, f, ensure_ascii=False)
        except Exception as e:
            log("Vorrat sichern: %s" % e, "warning")

    @staticmethod
    def _datei_lesen(pfad):
        if not os.path.isfile(pfad):
            return None
        try:
            with open(pfad, "r", encoding="utf-8-sig") as f:
                return json.load(f) or {}
        except Exception as e:
            log("Vorrat laden (%s): %s" % (pfad, e), "warning")
            return None

    def _laden(self):
        inhalt = self._datei_lesen(VORRAT_DATEI)
        if inhalt is None:
            # PATCH-MARKE vorrat-immer-frisch
            # Noch keine neue Datei - die alte, die nur Nachrichten
            # kannte, einmalig uebernehmen. Sonst waeren schon
            # gesammelte Meldungen nach dieser Umstellung weg.
            alt = self._datei_lesen(_ALTE_NACHRICHTEN_DATEI)
            if alt is None:
                return
            inhalt = {"nachrichten": alt}

        anzahl_wetter = 0
        for schluessel, satz in (inhalt.get("wetter") or {}).items():
            daten = (satz or {}).get("daten") or {}
            zeitpunkt = (satz or {}).get("zeitpunkt") or 0
            if not daten:
                continue
            self._wetter[schluessel] = (zeitpunkt, daten)
            anzahl_wetter += 1

        anzahl_meldungen = 0
        for schluessel, satz in (inhalt.get("nachrichten") or {}).items():
            meldungen = (satz or {}).get("meldungen") or []
            zeitpunkt = (satz or {}).get("zeitpunkt") or 0
            if not meldungen:
                continue
            # Alter als Zeitpunkt uebernehmen, nicht als frisch
            # ausgeben: Sonst gaelten Meldungen von gestern
            # Abend beim Start als aktuell und wuerden erst eine
            # halbe Stunde spaeter erneuert.
            # Der Schluessel wird neu gebildet, nicht uebernommen:
            # Aeltere Dateien liegen noch mit Umlaut ab.
            self._nachrichten[_schluessel(schluessel)] = (zeitpunkt,
                                                          meldungen)
            anzahl_meldungen += len(meldungen)
        if anzahl_wetter or anzahl_meldungen:
            log("Vorrat von der Platte: %d Wetterorte, %d Meldungen."
                % (anzahl_wetter, anzahl_meldungen))


def _tageszahl(daten):
    """Wie viele Tage in einem Wetterbestand stecken."""
    try:
        return len((daten or {}).get("tage") or [])
    except Exception:
        return 0


VORRAT = Vorrat()


if __name__ == "__main__":
    print("Themen:", ", ".join(themen()))
    print()
    print("Wetter holen ...")
    beginn = time.time()
    daten = VORRAT.wetter()
    print("  %.1f Sekunden, %d Tage" %
          (time.time() - beginn, _tageszahl(daten)))
    print()
    print("Zweiter Zugriff (soll sofort kommen) ...")
    beginn = time.time()
    VORRAT.wetter()
    print("  %.3f Sekunden" % (time.time() - beginn))
    print()
    print("Stand:")
    print(json.dumps(VORRAT.stand(), ensure_ascii=False, indent=2))
