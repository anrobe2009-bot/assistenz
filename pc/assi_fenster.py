"""Assistenz - Groesse, Lage und Zustand des Fensters merken.

Beim Schliessen und beim Ziehen (nach einer kurzen Ruhe, nicht bei jedem
Pixel) werden Groesse, Position und "maximiert" in einstellungen.json
unter "fenster" abgelegt und beim Start wiederhergestellt. Es gibt keine
Zoomtasten und keine Abfrage: Die Groesse, die der Benutzer zuletzt hatte, ist
beim naechsten Mal wieder da.

SICHERHEITEN

- Ohne gespeicherte Werte: Standardgroesse (960 mal 720, Faktor 1,0),
  zentriert auf dem Hauptbildschirm.
- Liegt das Fenster nicht mehr auf einem vorhandenen Bildschirm (anderer
  Monitor abgesteckt), gilt die zentrierte Standardgroesse.
- Wayland erlaubt Programmen nicht, ihr Fenster selbst zu verschieben.
  Dort wird nur die Groesse (und maximiert) wiederhergestellt, die
  Position setzt der Fenstermanager.
- Die Groesse wird auf die Fenstergroesse-Grenzen und den Bildschirm
  begrenzt.

Die reinen Rechnungen (Sichtbarkeit, Standardgeometrie, Begrenzung) sind
von Qt unabhaengig und ohne Fenster testbar.
"""

import logging

_log = logging.getLogger("assistenz.fenster")

try:
    from assi_ohr import log as _hauptlog
except Exception:  # pragma: no cover
    _hauptlog = None


def log(text, art="info"):
    """Ins Log der Assistenz, ersatzweise ueber logging. Nur Masse."""
    try:
        if _hauptlog is not None:
            _hauptlog(text, art)
            return
    except Exception:
        pass
    _log.log(logging.ERROR if art == "error" else logging.INFO, text)


import assi_masstab as MASS

SCHLUESSEL = "fenster"
STANDARD_BREITE = int(MASS.BASIS_BREITE)
STANDARD_HOEHE = int(MASS.BASIS_HOEHE)
# Wie viel vom Fenster mindestens auf einem Bildschirm liegen muss,
# damit es erreichbar bleibt (Titelleiste zum Ziehen).
MIN_SICHTBAR_X = 160
MIN_SICHTBAR_Y = 80
# Etwa so hoch ist eine Titelleiste; die Fensterflaeche beginnt nie
# oberhalb davon (der Rahmen waere sonst nicht mehr zu greifen).
TITELLEISTE = 32
# Ruhezeit, bevor nach Ziehen oder Verschieben gespeichert wird.
ENTPRELL_MS = 700


# ------------------------------------------------------ reine Rechnung

def begrenzen(breite, hoehe, bildschirm=None):
    """Groesse in die erlaubten Grenzen: nicht kleiner als das
    Mindestmass, nicht groesser als der Bildschirm (falls bekannt).
    bildschirm ist (x, y, b, h)."""
    breite = max(MASS.MIN_BREITE, int(breite))
    hoehe = max(MASS.MIN_HOEHE, int(hoehe))
    if bildschirm:
        breite = min(breite, max(MASS.MIN_BREITE, int(bildschirm[2])))
        hoehe = min(hoehe, max(MASS.MIN_HOEHE, int(bildschirm[3])))
    return breite, hoehe


def standard_geometrie(bildschirm):
    """Zentrierte Standardgroesse auf einem Bildschirm (x, y, b, h);
    ohne Bildschirmangabe nur die Groesse mit Ursprung 0,0."""
    if not bildschirm:
        return (0, 0, STANDARD_BREITE, STANDARD_HOEHE)
    x, y, b, h = bildschirm
    breite, hoehe = begrenzen(STANDARD_BREITE, STANDARD_HOEHE,
                              (x, y, int(b * 0.95), int(h * 0.95)))
    return (x + (b - breite) // 2, y + (h - hoehe) // 2, breite, hoehe)


def schneidet(geometrie, bildschirm):
    """Wie viel (Breite, Hoehe) vom Fenster auf dem Bildschirm liegt."""
    gx, gy, gb, gh = geometrie
    bx, by, bb, bh = bildschirm
    links, oben = max(gx, bx), max(gy, by)
    rechts, unten = min(gx + gb, bx + bb), min(gy + gh, by + bh)
    return max(0, rechts - links), max(0, unten - oben)


def sichtbar(geometrie, bildschirme):
    """Liegt genug vom Fenster auf irgendeinem Bildschirm?"""
    for b in bildschirme or []:
        breit, hoch = schneidet(geometrie, b)
        if breit >= MIN_SICHTBAR_X and hoch >= MIN_SICHTBAR_Y:
            return True
    return False


def bildschirm_fuer(geometrie, bildschirme):
    """Der Bildschirm, auf dem das Fenster am meisten liegt (oder der
    erste)."""
    beste, bester = None, -1
    for b in bildschirme or []:
        breit, hoch = schneidet(geometrie, b)
        if breit * hoch > bester:
            beste, bester = b, breit * hoch
    return beste


def wiederherstellung(gespeichert, bildschirme, wayland=False):
    """Was beim Start gilt: Woerterbuch mit breite, hoehe, x, y (x und y
    None, wenn nicht gesetzt werden darf oder soll), maximiert und
    grund ('gespeichert', 'standard', 'bildschirm_weg', 'wayland')."""
    haupt = bildschirme[0] if bildschirme else None
    if not isinstance(gespeichert, dict):
        x, y, b, h = standard_geometrie(haupt)
        return {"breite": b, "hoehe": h, "x": x, "y": y,
                "maximiert": False, "grund": "standard"}
    try:
        b = int(gespeichert["breite"])
        h = int(gespeichert["hoehe"])
        x = gespeichert.get("x")
        y = gespeichert.get("y")
        x = None if x is None else int(x)
        y = None if y is None else int(y)
        maximiert = bool(gespeichert.get("maximiert"))
    except Exception:
        x, y, b, h = standard_geometrie(haupt)
        return {"breite": b, "hoehe": h, "x": x, "y": y,
                "maximiert": False, "grund": "standard"}
    if wayland:
        # Position setzt der Fenstermanager; nur Groesse und Zustand.
        b, h = begrenzen(b, h, haupt)
        return {"breite": b, "hoehe": h, "x": None, "y": None,
                "maximiert": maximiert, "grund": "wayland"}
    # Zu kleine oder zu grosse gespeicherte Masse zuerst in die Grenzen
    # bringen, dann pruefen, ob das Fenster erreichbar liegt.
    b, h = begrenzen(b, h)
    if x is None or y is None or not sichtbar((x, y, b, h), bildschirme):
        sx, sy, sb, sh = standard_geometrie(haupt)
        return {"breite": sb, "hoehe": sh, "x": sx, "y": sy,
                "maximiert": False, "grund": "bildschirm_weg"}
    ziel = bildschirm_fuer((x, y, b, h), bildschirme)
    b, h = begrenzen(b, h, ziel)
    # Die Titelleiste soll nie ueber dem Bildschirmrand liegen: Die
    # Fensterflaeche beginnt mindestens eine Titelleistenhoehe darunter.
    y = max(y, ziel[1] + TITELLEISTE)
    return {"breite": b, "hoehe": h, "x": x, "y": y,
            "maximiert": maximiert, "grund": "gespeichert"}


# ------------------------------------------------------ Qt-Teil

def _bildschirme():
    """Verfuegbare Flaechen aller Bildschirme als (x, y, b, h), der
    Hauptbildschirm zuerst."""
    from PySide6.QtGui import QGuiApplication
    liste = []
    haupt = QGuiApplication.primaryScreen()
    schirme = list(QGuiApplication.screens())
    if haupt in schirme:
        schirme.remove(haupt)
        schirme.insert(0, haupt)
    for s in schirme:
        g = s.availableGeometry()
        liste.append((g.x(), g.y(), g.width(), g.height()))
    return liste


def ist_wayland():
    try:
        from PySide6.QtGui import QGuiApplication
        return QGuiApplication.platformName().lower().startswith("wayland")
    except Exception:
        return False


def lesen():
    try:
        import assi_einstellungen as E
        return (E.lade_einstellungen() or {}).get(SCHLUESSEL)
    except Exception as fehler:
        log("Fenster lesen: %s" % fehler, "warning")
        return None


def schreiben(werte):
    try:
        import assi_einstellungen as E
        daten = E.lade_einstellungen() or {}
        daten[SCHLUESSEL] = werte
        E.speichere_einstellungen(daten)
        return True
    except Exception as fehler:
        log("Fenster speichern: %s" % fehler, "error")
        return False


def aktuelle_werte(fenster):
    """Groesse, Position und Zustand des Fensters. Maximiert gilt die
    normale Groesse davor, nicht die des ganzen Bildschirms."""
    from PySide6.QtCore import Qt
    maximiert = bool(fenster.windowState() & Qt.WindowMaximized)
    voll = bool(fenster.windowState() & Qt.WindowFullScreen)
    g = fenster.normalGeometry() if (maximiert or voll) \
        else fenster.geometry()
    if g.width() <= 0 or g.height() <= 0:
        g = fenster.geometry()
    # Gemerkt wird die Lage der Fensterflaeche (geometry), nicht des
    # Rahmens, und mit setGeometry wiederhergestellt. Wer die Rahmenlage
    # speichert und vor dem ersten Zeigen mit move() setzt, rutscht bei
    # jedem Neustart um die Hoehe der Titelleiste nach oben - so geschah
    # es am 17.10.2026 (y von 26 auf -3).
    return {"breite": g.width(), "hoehe": g.height(),
            "x": g.x(), "y": g.y(), "maximiert": maximiert}


class FensterMerker:
    """Haengt an einem Hauptfenster (QWidget): stellt beim Start wieder
    her und speichert nach Ruhe oder beim Schliessen.

    Das Fenster ruft geaendert() aus resizeEvent, moveEvent und
    changeEvent und speichern() beim Schliessen und Verbergen."""

    def __init__(self, fenster, lesen_fn=None, schreiben_fn=None,
                 bildschirme_fn=None, wayland_fn=None):
        from PySide6.QtCore import QTimer
        self.fenster = fenster
        self._lesen = lesen_fn or lesen
        self._schreiben = schreiben_fn or schreiben
        self._bildschirme = bildschirme_fn or _bildschirme
        self._wayland = wayland_fn or ist_wayland
        self._wiederherstellend = False
        self._takt = QTimer(fenster)
        self._takt.setSingleShot(True)
        self._takt.setInterval(ENTPRELL_MS)
        self._takt.timeout.connect(self.speichern)

    def wiederherstellen(self):
        """Setzt Groesse, Position und Zustand. Gibt das Ergebnis der
        Rechnung zurueck (fuer Log und Tests)."""
        from PySide6.QtCore import Qt
        erg = wiederherstellung(self._lesen(), self._bildschirme(),
                                self._wayland())
        self._wiederherstellend = True
        try:
            if erg["x"] is not None and erg["y"] is not None:
                from PySide6.QtCore import QRect
                self.fenster.setGeometry(QRect(erg["x"], erg["y"],
                                               erg["breite"],
                                               erg["hoehe"]))
            else:
                self.fenster.resize(erg["breite"], erg["hoehe"])
            if erg["maximiert"]:
                self.fenster.setWindowState(
                    self.fenster.windowState() | Qt.WindowMaximized)
        finally:
            self._wiederherstellend = False
        log("Fenster: %d mal %d, Grund %s%s"
            % (erg["breite"], erg["hoehe"], erg["grund"],
               ", maximiert" if erg["maximiert"] else ""))
        return erg

    def geaendert(self):
        """Nach Groessen- oder Lageaenderung: kurz warten, dann sichern.
        Waehrend der Wiederherstellung wird nichts vorgemerkt."""
        if self._wiederherstellend:
            return
        self._takt.start()

    def speichern(self):
        self._takt.stop()
        try:
            return self._schreiben(aktuelle_werte(self.fenster))
        except Exception as fehler:
            log("Fenster merken: %s" % fehler, "error")
            return False
