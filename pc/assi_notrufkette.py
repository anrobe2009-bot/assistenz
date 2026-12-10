"""Assistenz - die Rufkette des Notrufs.

WARUM

Ein Hausnotruf ruft nicht nur eine Nummer. Er ruft erst die Menschen,
die helfen koennen, der Reihe nach, und zum Schluss die Leitstelle.
Der Benutzer hat das so gewuenscht: Kontakt A, dann B, ..., zum Schluss
112 (Rettung, Feuerwehr) oder 110 (Polizei).

ABLAUF

Jeder Notfallkontakt wird gewaehlt. Hebt jemand ab (CONFIRMED), sagt die
Ansage, wer anruft und wo, und bittet um die Taste 1. Nur die Taste 1
innerhalb von 20 Sekunden stoppt die Kette; das Gespraech bleibt
dann ueber den Lautsprecher offen. Besetzt, keine Antwort oder ein
Anrufbeantworter ohne Taste 1: auflegen, der Naechste. Bei 110 und 112
gibt es keinen Tastendruck: Die Ansage laeuft, danach ist das Gespraech
offen. Ohne eingetragene Kontakte wird direkt 112 oder 110 gewaehlt.

TESTMODUS

Der Benutzer testet nie mit 112. Im Testmodus gehen ALLE Schritte (Kontakte
und 110/112) an die Testnummer. Fehlt sie, bricht der Test vor der
Wahl ab. Dazu gibt es einen Sicherheitsgurt, der im SIP-Dienst und im
Telefon direkt vor dem Waehlen prueft (assi_sip.waehlen_erlaubt).

DIESES MODUL

Die Logik (Kette) kennt weder Qt noch SIP. Alles Aeussere kommt ueber
ein Objekt "aussen" herein. So laesst sich die Kette mit Attrappen
pruefen, ohne Netz und ohne Anruf. Die Anbindung an die Assistenz
(KetteAnbindung) steht weiter unten.

Im Log stehen nie Namen, Nummern oder Adressen, nur Schritte und Zustaende.
"""

import logging

LOG = logging.getLogger("assi_notrufkette")

KLINGELZEIT_STANDARD = 30      # Sekunden bis zum Auflegen
TASTENFRIST = 20               # Sekunden nach dem Abheben
PAUSE_ZWISCHEN_MS = 800        # Luft zwischen zwei Anrufen
RICHTIGE_TASTE = "1"


def _log(text):
    try:
        import assi_ohr
        assi_ohr.log(text)
    except Exception:
        pass
    LOG.info(text)


def _ziffern(nummer):
    return "".join(z for z in str(nummer or "") if z.isdigit() or z in "*#+")


def testnummer_gueltig(nummer):
    """Eine Testnummer muss waehlbar sein und darf keine Notrufnummer sein."""
    import assi_sip
    ziffern = _ziffern(nummer)
    if len([z for z in ziffern if z.isdigit()]) < 3:
        return False
    return not assi_sip.nummer_ist_notruf(ziffern)


def lade_konfig(daten=None):
    """Die Notruf-Einstellungen, bereinigt: kontakte, testmodus,
    testnummer, hinweise."""
    if daten is None:
        try:
            import assi_einstellungen as E
            daten = E.lade_einstellungen()
        except Exception as fehler:
            _log("Notrufkette, Einstellungen: %s" % type(fehler).__name__)
            daten = {}
    roh = (daten or {}).get("notruf") or {}
    kontakte = []
    for eintrag in roh.get("kontakte") or []:
        if not isinstance(eintrag, dict):
            continue
        nummer = _ziffern(eintrag.get("nummer"))
        if not nummer:
            continue
        try:
            klingel = int(eintrag.get("klingelzeit") or KLINGELZEIT_STANDARD)
        except Exception:
            klingel = KLINGELZEIT_STANDARD
        kontakte.append({
            "name": str(eintrag.get("name") or "").strip(),
            "nummer": nummer,
            "klingelzeit": max(5, min(120, klingel)),
        })
    return {
        "kontakte": kontakte,
        "testmodus": bool(roh.get("testmodus")),
        "testnummer": _ziffern(roh.get("testnummer")),
        "hinweise": str(roh.get("hinweise") or "").strip(),
    }


def schritte_planen(dienst_nummer, dienst_wort, konfig):
    """Die Schritte der Kette: erst die Kontakte, zum Schluss der Dienst.

    Im Testmodus zeigt JEDER Schritt auf die Testnummer, die Art
    (Kontakt oder Leitstelle) bleibt erhalten - so wird der echte
    Ablauf geprobt, einschliesslich der Taste 1."""
    test = bool(konfig.get("testmodus"))
    ziel = konfig.get("testnummer") if test else ""
    schritte = []
    for kontakt in konfig.get("kontakte") or []:
        schritte.append({
            "art": "kontakt",
            "name": kontakt.get("name") or "ein Notfallkontakt",
            "nummer": ziel or kontakt["nummer"],
            "klingel": int(kontakt.get("klingelzeit")
                           or KLINGELZEIT_STANDARD),
            "test": test,
        })
    schritte.append({
        "art": "leitstelle",
        "name": dienst_wort or "den Notruf",
        "nummer": ziel or dienst_nummer,
        "klingel": 0,
        "dienst": dienst_nummer,
        "test": test,
    })
    return schritte


class Kette:
    """Der Ablauf. Laeuft im Hauptfaden; Zeiten kommen ueber aussen.plane.

    aussen muss haben:
      schritt_beginnt(i, schritt)   - ansagen, wer gerufen wird
      waehlen(schritt, i) -> bool   - wirklich waehlen (mit Ansage)
      auflegen()                    - Leitung beenden
      plane(ms, funktion) -> Handle - mit .stop()
      kontakt_hilft(schritt)        - Taste 1 wurde gedrueckt
      kette_ende(ergebnis)          - einmal am Schluss
    Ergebnisse: kontakt, leitstelle, erschoepft, abgebrochen.
    """

    def __init__(self, schritte, aussen):
        self.schritte = list(schritte)
        self.aussen = aussen
        self.i = -1
        self.zustand = "neu"
        self.ergebnis = ""
        self._klingel = None
        self._taste = None
        self._pause = None

    @property
    def aktiv(self):
        return self.zustand in ("pause", "waehlt", "verbunden",
                                "auflegen_wartet")

    @property
    def schritt(self):
        if 0 <= self.i < len(self.schritte):
            return self.schritte[self.i]
        return None

    # ---------- Zeiten ----------

    def _zeiten_stoppen(self):
        for name in ("_klingel", "_taste", "_pause"):
            handle = getattr(self, name)
            if handle is not None:
                try:
                    handle.stop()
                except Exception:
                    pass
                setattr(self, name, None)

    # ---------- Ablauf ----------

    def start(self):
        _log("Notrufkette startet, %d Schritte" % len(self.schritte))
        self._weiter()

    def _weiter(self):
        self._zeiten_stoppen()
        self.i += 1
        if self.i >= len(self.schritte):
            self._ende("erschoepft")
            return
        schritt = self.schritte[self.i]
        self.zustand = "waehlt"
        _log("Notrufkette Schritt %d von %d, Art %s"
             % (self.i + 1, len(self.schritte), schritt["art"]))
        try:
            self.aussen.schritt_beginnt(self.i, schritt)
        except Exception as fehler:
            _log("Notrufkette, Ansage: %s" % type(fehler).__name__)
        try:
            gewaehlt = self.aussen.waehlen(schritt, self.i)
        except Exception as fehler:
            _log("Notrufkette, Waehlen: %s" % type(fehler).__name__)
            gewaehlt = False
        if not gewaehlt:
            _log("Notrufkette, Schritt %d nicht gewaehlt" % (self.i + 1))
            # Naechster Schritt, nicht stehenbleiben.
            self.zustand = "pause"
            self._pause = self.aussen.plane(0, self._weiter)
            return
        if schritt["art"] == "kontakt" and schritt.get("klingel"):
            self._klingel = self.aussen.plane(
                int(schritt["klingel"]) * 1000, self._klingeln_vorbei)

    def _klingeln_vorbei(self):
        self._klingel = None
        if self.zustand != "waehlt":
            return
        _log("Notrufkette, keine Antwort, lege auf")
        self._auflegen_und_warten()

    def _auflegen_und_warten(self):
        self.zustand = "auflegen_wartet"
        try:
            ok = self.aussen.auflegen()
        except Exception:
            ok = False
        if ok is False:
            # Der Dienst nimmt den Befehl nicht an: nicht ewig warten.
            self._pause = self.aussen.plane(PAUSE_ZWISCHEN_MS, self._weiter)

    # ---------- Ereignisse von aussen ----------

    def verbunden(self):
        """Die Gegenseite hat abgehoben (CONFIRMED)."""
        if self.zustand != "waehlt":
            return
        self._zeiten_stoppen()
        schritt = self.schritt
        if schritt["art"] == "leitstelle":
            # Keine Taste. Die Ansage laeuft, das Gespraech ist offen.
            self.zustand = "offen"
            self._ende("leitstelle")
            return
        self.zustand = "verbunden"
        self._taste = self.aussen.plane(
            TASTENFRIST * 1000, self._tastenfrist_vorbei)

    def taste(self, ziffer):
        """Eine Taste der Gegenseite. Nur die 1 zaehlt, nur nach dem
        Abheben und nur bei einem Kontakt."""
        if self.zustand != "verbunden":
            return
        if str(ziffer) != RICHTIGE_TASTE:
            return
        self._zeiten_stoppen()
        schritt = self.schritt
        self.zustand = "gestoppt"
        _log("Notrufkette, Taste 1, Kette gestoppt")
        try:
            self.aussen.kontakt_hilft(schritt)
        except Exception as fehler:
            _log("Notrufkette, Rueckmeldung: %s" % type(fehler).__name__)
        self._ende("kontakt")

    def _tastenfrist_vorbei(self):
        self._taste = None
        if self.zustand != "verbunden":
            return
        _log("Notrufkette, keine Taste 1, lege auf")
        self._auflegen_und_warten()

    def beendet(self):
        """Die Leitung ist zu. Zwischen den Schritten geht es weiter."""
        if self.zustand in ("waehlt", "verbunden", "auflegen_wartet"):
            self._zeiten_stoppen()
            self.zustand = "pause"
            self._pause = self.aussen.plane(PAUSE_ZWISCHEN_MS, self._weiter)

    def abbrechen(self, grund=""):
        """Alles beenden: Stopp, Auflegen, Fehlalarm."""
        if not self.aktiv:
            return False
        _log("Notrufkette abgebrochen")
        self._zeiten_stoppen()
        self.zustand = "abgebrochen"
        try:
            self.aussen.auflegen()
        except Exception:
            pass
        self._ende("abgebrochen")
        return True

    def _ende(self, ergebnis):
        self._zeiten_stoppen()
        if self.ergebnis:
            return
        self.ergebnis = ergebnis
        _log("Notrufkette Ende: %s" % ergebnis)
        try:
            self.aussen.kette_ende(ergebnis)
        except Exception as fehler:
            _log("Notrufkette, Ende: %s" % type(fehler).__name__)


# ---------------------------------------------------------------------
# Anbindung an die Assistenz
# ---------------------------------------------------------------------

class _QtHandle:
    def __init__(self, timer):
        self._timer = timer

    def stop(self):
        try:
            self._timer.stop()
            self._timer.deleteLater()
        except Exception:
            pass


def qt_planer(parent):
    """Ein Planer ueber QTimer: plane(ms, funktion) -> Handle."""
    from PySide6.QtCore import QTimer

    def plane(ms, funktion):
        timer = QTimer(parent)
        timer.setSingleShot(True)
        timer.timeout.connect(funktion)
        timer.start(int(ms))
        return _QtHandle(timer)
    return plane


class KetteAnbindung:
    """Verbindet die Kette mit Telefon, Stimme und Anzeige der Assistenz.

    lisa: das Hauptfenster (telefon, stimme, telefonfeld, zustand).
    ansagen: {"kontakt": Pfad oder None, "leitstelle": Pfad oder None}
    Von jeder Ansage wird je Anruf eine eigene Kopie angelegt. Der
    SIP-Dienst loescht die Kopie, wenn der Anruf endet; die Vorlagen
    raeumt kette_ende auf."""

    def __init__(self, lisa, ansagen, planer=None):
        self.lisa = lisa
        self.ansagen = ansagen or {}
        self.plane = planer or qt_planer(lisa)
        self._kopien = []

    # --- Kette -> Welt ---

    def schritt_beginnt(self, i, schritt):
        name = schritt.get("name") or ""
        knopf = getattr(self.lisa, "_anrufknopf", None)
        if knopf is not None:
            knopf.setze_lage("waehlt", name or schritt["nummer"])
        if schritt["art"] == "kontakt":
            text = "Ich rufe %s." % name if i == 0 else \
                "Weiter. Ich rufe %s." % name
        else:
            text = "Ich rufe %s." % name if i == 0 else \
                "Niemand hat geholfen. Ich rufe %s." % name
        if schritt.get("test"):
            text = "Testnotruf. " + text
        self.lisa.zustand("spricht")
        self.lisa.stimme.sprich(text)

    def waehlen(self, schritt, i):
        vorlage = self.ansagen.get(schritt["art"])
        datei = ""
        if vorlage:
            try:
                import shutil
                import os
                datei = os.path.join(
                    os.path.dirname(vorlage),
                    "notrufansage_schritt%d.wav" % (i + 1))
                shutil.copyfile(vorlage, datei)
                self._kopien.append(datei)
            except Exception as fehler:
                _log("Notrufkette, Ansagekopie: %s" % type(fehler).__name__)
                datei = ""
        ok = self.lisa.telefon.waehlen(
            schritt["nummer"], schritt.get("name") or "", ansage=datei)
        if ok:
            try:
                self.lisa.telefonfeld.waehlt(schritt.get("name") or "")
            except Exception:
                pass
        return bool(ok)

    def auflegen(self):
        return bool(self.lisa.telefon.auflegen())

    def kontakt_hilft(self, schritt):
        self.lisa.zustand("spricht")
        self.lisa.stimme.sprich(
            "%s hat die Taste 1 gedrückt. Das Gespräch bleibt offen. "
            "Du kannst jetzt sprechen." % (schritt.get("name") or "Der Kontakt"))

    def kette_ende(self, ergebnis):
        self._aufraeumen()
        lisa = self.lisa
        knopf = getattr(lisa, "_anrufknopf", None)
        if knopf is not None:
            if ergebnis in ("erschoepft", "abgebrochen"):
                knopf.setze_lage("")
                lisa.telefonfeld.vorbei()
            knopf.setze_notruf(False)
        if ergebnis == "leitstelle":
            # Gespraech offen, Ansage laeuft. Nichts sagen, was in die
            # Leitung hineinsprechen koennte.
            return
        if ergebnis == "erschoepft":
            try:
                lisa.telefon.ton("kopfhoerer")
                lisa._ton_zurueck = False
            except Exception:
                pass
            lisa.zustand("spricht")
            lisa.stimme.sprich(
                "Niemand ist erreichbar. Wähle selbst am Apparat.")
        elif ergebnis == "abgebrochen":
            try:
                lisa.telefon.ton("kopfhoerer")
                lisa._ton_zurueck = False
            except Exception:
                pass
            lisa.zustand("spricht")
            lisa.stimme.sprich("Notruf beendet.")

    def _aufraeumen(self):
        """Die Vorlagen sind nach dem Start der Kette nicht mehr noetig,
        die Kopien der Anrufe loescht der Dienst - hier nur, was
        liegenblieb (kein Anruf zustande kam)."""
        import os
        for datei in self._kopien:
            try:
                # Wenn der Dienst sie schon geloescht hat, ist das ein
                # No-op. Eine noch laufende Ansage bleibt unberuehrt,
                # solange der Anruf steht: dann ist kein Ende gemeldet.
                if os.path.isfile(datei) and not self._im_gespraech():
                    os.remove(datei)
            except Exception:
                pass
        if not self._im_gespraech():
            self._kopien = []
        try:
            import assi_notruf
            assi_notruf.vorlagen_loeschen(self.ansagen)
        except Exception:
            pass

    def _im_gespraech(self):
        try:
            return bool(self.lisa.telefon.im_gespraech)
        except Exception:
            return False
