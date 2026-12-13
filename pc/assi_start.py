"""Lisa - der Startwaechter.

Jeder Startschritt (Spracherkennung, Mikrofon, Einpegeln, Weckwort,
Netz) laeuft mit einer Zeitgrenze. Scheitert einer oder wird er nicht
rechtzeitig fertig, steht der Grund im Log und wird in Klartext
gesprochen. Ein Nutzer, der den Bildschirm nicht sieht, darf nie
still warten.

Die Schritte laufen nebeneinander in Hintergrundfaeden; der laengste
Schritt bestimmt die Gesamtdauer. Alle Grenzen liegen unter 60
Sekunden, danach kommt die Bereit-Ansage oder ein hoerbarer Fehler.

Das Modul kennt kein Qt. Gesprochen wird ueber die Funktion sagen,
die der Aufrufer uebergibt, so laesst es sich ohne Oberflaeche
testen.
"""

import logging
import socket
import threading
import time

LOG = logging.getLogger("assistenz")


def log(text, art="info"):
    try:
        LOG.log(logging.ERROR if art == "error" else logging.INFO, text)
    except Exception:
        pass


# Zeitgrenzen in Sekunden. Spracherkennung und Weckwort duerfen am
# laengsten brauchen (Pruefsumme von rund 460 MB, Laden des Modells).
GRENZE_SPRACHERKENNUNG = 50.0
GRENZE_MIKROFON = 10.0
GRENZE_EINPEGELN = 50.0
GRENZE_WECKWORT = 50.0
GRENZE_NETZ = 8.0

GESAMT_GRENZE = 60.0


class Schritt:
    """Ein Startschritt. funktion wird in einem eigenen Faden gerufen;
    sie gibt nichts zurueck und wirft bei einem Fehler. Tut sie das
    nicht rechtzeitig, gilt der Schritt als haengend.

    zeit_text ist der Satz fuer den Fall, dass die Grenze ueberschritten
    wird, fehler_text der Satz fuer eine Ausnahme ohne eigenen Satz
    (ein Fehler mit Attribut ansage bringt seinen Satz selbst mit)."""

    def __init__(self, name, funktion, grenze, zeit_text, fehler_text):
        self.name = name
        self.funktion = funktion
        self.grenze = float(grenze)
        self.zeit_text = zeit_text
        self.fehler_text = fehler_text


class Ergebnis:
    def __init__(self, name, status, sekunden, detail=""):
        self.name = name
        self.status = status          # "ok", "fehler" oder "zeit"
        self.sekunden = sekunden
        self.detail = detail

    @property
    def ok(self):
        return self.status == "ok"


def ausfuehren(schritt, sagen):
    """Fuehrt einen Schritt mit Zeitgrenze aus. Sagt Fehler und
    Zeitueberschreitung selbst an und gibt ein Ergebnis zurueck."""
    ablage = {}
    start = time.time()

    def arbeit():
        try:
            schritt.funktion()
        except BaseException as fehler:        # auch SystemExit
            ablage["fehler"] = fehler

    faden = threading.Thread(target=arbeit, daemon=True,
                             name="start-" + schritt.name)
    log("Start: %s beginnt (Grenze %.0f s)" % (schritt.name, schritt.grenze))
    faden.start()
    faden.join(schritt.grenze)
    dauer = time.time() - start
    if faden.is_alive():
        log("Start: %s nach %.0f s nicht fertig - Abbruch der Wartezeit"
            % (schritt.name, schritt.grenze), "error")
        _sagen(sagen, schritt.zeit_text)
        return Ergebnis(schritt.name, "zeit", dauer,
                        "Zeitgrenze %.0f s" % schritt.grenze)
    fehler = ablage.get("fehler")
    if fehler is not None:
        satz = getattr(fehler, "ansage", None) or schritt.fehler_text
        log("Start: %s Fehler: %s: %s"
            % (schritt.name, type(fehler).__name__,
               getattr(fehler, "detail", fehler)), "error")
        _sagen(sagen, satz)
        return Ergebnis(schritt.name, "fehler", dauer,
                        str(getattr(fehler, "detail", fehler)))
    log("Start: %s bereit nach %.1f s" % (schritt.name, dauer))
    return Ergebnis(schritt.name, "ok", dauer)


def _sagen(sagen, text):
    if not text:
        return
    try:
        sagen(text)
    except Exception as fehler:
        log("Start: Ansage nicht moeglich: %s" % fehler, "error")


def laufen_lassen(schritte, sagen, bereit_ansagen=False,
                  lokal_hinweis=False, start_satz=None, bereit_satz=None):
    """Startet alle Schritte nebeneinander und wartet auf alle. Zurueck
    kommt die Liste der Ergebnisse.

    bereit_ansagen: Anfang und Ende werden gesprochen (im Paket und
    bei eingeschalteter Startbegruessung). Fehler werden immer
    gesprochen.
    lokal_hinweis: Es gibt keinen Zugangsschluessel; die Bereit-
    Ansage sagt, dass lokal gearbeitet wird."""
    start_satz = start_satz or "Ich starte. Das dauert einen Moment."
    bereit_satz = bereit_satz or "Ich bin bereit."
    if bereit_ansagen:
        _sagen(sagen, start_satz)
    ergebnisse = [None] * len(schritte)
    faeden = []

    def lauf(i, schritt):
        ergebnisse[i] = ausfuehren(schritt, sagen)

    for i, schritt in enumerate(schritte):
        faden = threading.Thread(target=lauf, args=(i, schritt),
                                 daemon=True, name="start-wacht-" + schritt.name)
        faden.start()
        faeden.append(faden)
    for faden in faeden:
        faden.join()
    ergebnisse = [e for e in ergebnisse if e is not None]
    schlecht = [e for e in ergebnisse if not e.ok]
    if schlecht:
        log("Start: nicht alles gelungen: %s"
            % ", ".join("%s (%s)" % (e.name, e.status) for e in schlecht),
            "error")
        _sagen(sagen, "Der Start ist nur teilweise gelungen.")
    elif bereit_ansagen:
        satz = bereit_satz
        if lokal_hinweis:
            satz += (" Ohne Zugangsschlüssel arbeite ich lokal mit der "
                     "Spracherkennung auf diesem Rechner.")
        _sagen(sagen, satz)
    log("Start: fertig nach %.1f s"
        % max([e.sekunden for e in ergebnisse] or [0.0]))
    return ergebnisse


# ------------------------------------------------ die echten Schritte

def _spracherkennung():
    import assi_whisper as WHISPER
    WHISPER.modell_holen()


def _mikrofon():
    """Mikrofon vorhanden und zu oeffnen. Ein fehlendes Mikrofon sagt
    die Begruessung selbst an; hier geht es um ein Mikrofon, das sich
    nicht oeffnen laesst oder haengt."""
    import assi_ohr as OHR
    ok, _hinweis = OHR.mikrofon_pruefen()
    if not ok:
        log("Start: Mikrofon fehlt (%s)" % _hinweis, "error")
        return
    import sounddevice as sd
    strom = sd.InputStream(device=OHR._geraet(), channels=1,
                           samplerate=OHR.SAMPLERATE)
    try:
        strom.start()
    finally:
        try:
            strom.close()
        except Exception:
            pass


def _weckwort():
    import assi_oww as OWW
    OWW.modell_holen()


def _netz():
    """Nur mit Zugangsschluessel: ist das Netz erreichbar?"""
    socket.create_connection(("openrouter.ai", 443), timeout=5).close()


def hat_schluessel():
    try:
        import assi_denker as DENKER
        return bool(DENKER.anbieter_mit_schluessel())
    except Exception as fehler:
        log("Start: Schluesselpruefung: %s" % fehler, "error")
        return False


def bereit_ansagen_gewuenscht():
    """Im Paket immer: Ein neuer Nutzer hoert sonst nichts. Sonst nur,
    wenn die Startbegruessung eingeschaltet ist."""
    try:
        import assi_modelle as MODELLE
        if MODELLE.ist_paket():
            return True
        import assi_einstellungen as E
        return bool(E.startbegruessung_an())
    except Exception:
        return False


def standard_schritte(geeicht=None, mit_netz=False):
    """Die Schritte des echten Starts. geeicht ist ein threading.Event,
    das gesetzt wird, sobald das Einpegeln durch ist."""
    schritte = [
        Schritt("Spracherkennung", _spracherkennung, GRENZE_SPRACHERKENNUNG,
                "Das Spracherkennungsmodell lädt zu lange. "
                "Bitte starte die Assistenz neu.",
                "Das Spracherkennungsmodell konnte nicht geladen werden."),
        Schritt("Mikrofon", _mikrofon, GRENZE_MIKROFON,
                "Das Mikrofon antwortet nicht. Bitte prüfe, ob es "
                "angeschlossen und freigegeben ist.",
                "Ich kann das Mikrofon nicht öffnen. Bitte prüfe, ob es "
                "angeschlossen und freigegeben ist."),
        Schritt("Weckwort", _weckwort, GRENZE_WECKWORT,
                "Das Weckwort-Modell lädt zu lange. Bitte prüfe die "
                "Internetverbindung und starte die Assistenz neu.",
                "Das Weckwort-Modell konnte nicht geladen werden. Bitte "
                "installiere die Assistenz neu."),
    ]
    if geeicht is not None:
        def warten():
            if not geeicht.wait(GRENZE_EINPEGELN - 1.0):
                raise TimeoutError("Einpegeln nicht fertig")
        schritte.append(Schritt(
            "Einpegeln", warten, GRENZE_EINPEGELN,
            "Das Mikrofon liefert keinen Ton. Bitte prüfe das Mikrofon.",
            "Das Einpegeln des Mikrofons ist fehlgeschlagen."))
    if mit_netz:
        schritte.append(Schritt(
            "Netz", _netz, GRENZE_NETZ,
            "Ich habe keine Verbindung zum Internet. Die Spracherkennung "
            "läuft lokal, Antworten aus dem Netz gehen nicht.",
            "Ich habe keine Verbindung zum Internet. Die Spracherkennung "
            "läuft lokal, Antworten aus dem Netz gehen nicht."))
    return schritte


def starten(sagen, geeicht=None):
    """Startet den Wächter im Hintergrund und kehrt sofort zurueck.
    Gibt den Faden zurueck."""
    def arbeit():
        try:
            schluessel = hat_schluessel()
            laufen_lassen(standard_schritte(geeicht, mit_netz=schluessel),
                          sagen,
                          bereit_ansagen=bereit_ansagen_gewuenscht(),
                          lokal_hinweis=not schluessel)
        except Exception as fehler:
            log("Start: Waechter selbst gescheitert: %s" % fehler, "error")

    faden = threading.Thread(target=arbeit, daemon=True, name="start-waechter")
    faden.start()
    return faden
