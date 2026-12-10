"""Assistenz - Hilfsprozess fuer den Rahmen unter Wayland.

Wird von assi_randanzeige mit QT_QPA_PLATFORM=xcb gestartet (XWayland).
Zeichnet die vier Streifen am Rand des Hauptbildschirms und liest
Befehle von der Standardeingabe, je eine Zeile:

    an <farbe> <stufe>     Rahmen zeigen (zum Beispiel: an #ff4fd8 mittel)
    aus                    Rahmen weg
    knopf <json>           grossen Anruf-Knopf zeigen, zum Beispiel
                           knopf {"art": "auflegen", "zustand": "Es
                           klingelt", "name": "Handy"}
    knopf aus              Anruf-Knopf weg
    welle <modus>          Sprachwelle zeigen: hoert, denkt oder spricht
    welle aus              Sprachwelle weg
    pegel <0..1>           Pegel fuer die Welle (hoert, spricht)
    ende                   beenden

Meldungen an die Assistenz (Standardausgabe, je eine Zeile):

    geklickt:auflegen | geklickt:annehmen | geklickt:ablehnen

Schliesst die Assistenz die Leitung (oder stirbt), beendet sich dieser
Prozess von selbst: Der Rahmen bleibt nie ohne Besitzer stehen.
Der Rahmen nimmt keine Eingaben an. Das Anruffenster ist separat
und kann Maus- und Tastaturfokus erhalten.
"""

import sys
import threading


def befehl_auswerten(zeile):
    """Eine Befehlszeile als (art, farbe, stufe); art ist an, aus, ende
    oder None bei Unsinn."""
    teile = (zeile or "").strip().split()
    if not teile:
        return None, None, None
    art = teile[0].lower()
    if art == "an" and len(teile) >= 2:
        return "an", teile[1], (teile[2] if len(teile) > 2 else "mittel")
    if art in ("aus", "ende"):
        return art, None, None
    if art == "welle" and len(teile) >= 2:
        return "welle", teile[1].lower(), None
    if art == "pegel" and len(teile) >= 2:
        try:
            return "pegel", float(teile[1]), None
        except ValueError:
            return None, None, None
    if art == "knopf":
        rest = (zeile or "").strip()[len("knopf"):].strip()
        if rest.lower() == "aus":
            return "knopf", "aus", None
        try:
            import json
            daten = json.loads(rest)
            if isinstance(daten, dict):
                return "knopf", daten, None
        except Exception:
            pass
        return None, None, None
    return None, None, None


def main():
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication
    import assi_randanzeige as R

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    rahmen = R.Randanzeige(wayland=False)
    import assi_knopffenster as K
    from assi_anruffenster import AnrufFenster
    fenster = {}

    def knopf_zeigen(daten):
        typ = "stopp" if daten.get("art") == "stopp" else "anruf"
        for art, anderes in fenster.items():
            if art != typ and anderes.isVisible():
                anderes.hide()
        if typ not in fenster:
            f = K.KnopfFenster() if typ == "stopp" else AnrufFenster()
            f.geklickt.connect(
                lambda aktion: print("geklickt:" + aktion, flush=True))
            fenster[typ] = f
        f = fenster[typ]
        if typ == "stopp":
            from PySide6.QtGui import QGuiApplication
            import assi_masstab as M
            schirm = QGuiApplication.primaryScreen().geometry()
            f.setze("stopp", daten["zustand"], "", schirm,
                    M.faktor_fuer(schirm.width(), schirm.height()))
            f.show()
        else:
            f.anzeigen(daten)

    def knopf_weg():
        for f in fenster.values():
            if f.isVisible():
                f.hide()

    import assi_welle as W
    welle = W.WelleFenster(None)

    class Bruecke(QObject):
        zeile = Signal(str)

    bruecke = Bruecke()

    def behandeln(zeile):
        art, farbe, stufe = befehl_auswerten(zeile)
        if art == "an":
            rahmen._stufe = stufe if stufe in R.BREITEN else "mittel"
            rahmen._farbe = farbe
            rahmen._freigegeben = True
            rahmen._auswerten()
        elif art == "aus":
            rahmen._farbe = None
            rahmen._auswerten()
        elif art == "welle":
            if farbe in W.MODI:
                welle.zeige(farbe)
            else:
                welle.verberge()
        elif art == "pegel":
            welle.setze_pegel(farbe)
        elif art == "knopf":
            if farbe == "aus":
                knopf_weg()
            else:
                knopf_zeigen(farbe)
        elif art == "ende":
            rahmen._farbe = None
            rahmen._auswerten()
            welle.verberge()
            knopf_weg()
            app.quit()

    bruecke.zeile.connect(behandeln)

    def lesen():
        try:
            for zeile in sys.stdin:
                bruecke.zeile.emit(zeile)
        finally:
            bruecke.zeile.emit("ende")

    threading.Thread(target=lesen, daemon=True).start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
