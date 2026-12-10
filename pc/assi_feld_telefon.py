"""Assistenz - der Bereich Telefon.

WAS HIER STEHT

Die Zugangsdaten der Fritzbox, der SIP-Zugang des Rechners als
IP-Telefon, und der Anrufmonitor.

ZWEI GETRENNTE ZUGAENGE

Die Fritzbox-Anmeldung ueber TR-064 dient dem Telefonbuch und
der Anrufliste. Der SIP-Zugang macht den Rechner zum Telefon.
Beide stehen in .env.fritzbox, sind aber verschiedene Dinge -
wer sie verwechselt, sucht den Fehler an der falschen Stelle.

KENNWOERTER WERDEN NIE ANGEZEIGT

Im Feld steht nur, ob eines hinterlegt ist. Ein leeres Feld
loescht nichts.

DER ANRUFMONITOR GEHT NICHT UEBER DIE WEBOBERFLAECHE

Er wird an einem Telefon der Fritzbox mit Raute 96 Stern 5 Stern
eingeschaltet, von einem DECT-Mobilteil oder einem analogen
Apparat. Ein Handy ueber Mobilfunk geht nicht. Es kommt keine
Bestaetigung, Stille ist normal. Der Hinweis steht deshalb hier,
wo danach gesucht wird.

AENDERUNGEN GELTEN NACH DEM NEUSTART

Der SIP-Dienst liest seine Zugangsdaten beim Start. Gestartet
wird immer assistenz.bat, das den Dienst selbst hochzieht - wer
nur den Dienst neu startet, haengt den Assistenten an eine tote
Verbindung, ohne dass er es meldet.
"""

import assi_einstellungen as EINSTELLUNGEN
import assi_einstellungsfeld as FELD

WORT = "Telefon"
SCHLUESSEL = "e_telefon"

# Offene Felder: Schluessel in .env.fritzbox, Wort, Hinweis.
OFFEN = [
    ("FRITZ_ADRESSE", "Fritzbox-Adresse",
     "Zum Beispiel http Doppelpunkt Schr\u00e4gstrich "
     "Schr\u00e4gstrich fritz Punkt box Doppelpunkt 49000."),
    ("FRITZ_BENUTZER", "Fritzbox-Benutzer",
     "Bleibt leer, wenn die Box im Kennwort-Modus ohne "
     "Benutzerkonten l\u00e4uft."),
    ("FRITZ_LAND", "L\u00e4ndervorwahl",
     "Ohne Null davor. F\u00fcr Deutschland 49."),
    ("FRITZ_VORWAHL", "Ortsvorwahl",
     "Ohne Null davor. F\u00fcr K\u00f6ln 221."),
    ("FRITZ_MONITOR_PORT", "Anrufmonitor-Port",
     "Standard ist 1012."),
    ("SIP_REGISTRAR", "SIP-Registrar",
     "Die Adresse der Fritzbox im Netz, etwa 192.168.178.1."),
    ("SIP_BENUTZER", "SIP-Benutzer",
     "Der Benutzername des IP-Telefons in der Fritzbox, klein "
     "geschrieben."),
    ("SIP_RUFNUMMER", "Ausgehende Rufnummer",
     "Die Nummer, mit der nach au\u00dfen telefoniert wird."),
]

# Kennwortfelder: werden nie angezeigt.
GEHEIM = [
    ("FRITZ_PASSWORT", "Fritzbox-Kennwort"),
    ("SIP_KENNWORT", "SIP-Kennwort"),
]


class FeldTelefon(FELD.Feld):

    def __init__(self, farbe, parent=None):
        super().__init__(SCHLUESSEL, WORT, farbe, parent)

        self.felder = {}
        self.geheim = {}

        # PATCH-MARKE: telefonschalter-13-august
        # Ganz nach oben: Wer ihn ausschaltet, braucht die
        # Angaben darunter gar nicht zu lesen.
        self.feld_aktiv = self.kaestchen(
            "Telefonie benutzen", True,
            "Aus bedeutet: kein SIP-Dienst, keine Anrufe. Alles "
            "\u00fcbrige l\u00e4uft weiter.")
        self.abstand(1)
        self.feld_nachfragen = self.kaestchen(
            "Vor dem Anrufen nachfragen", False,
            "Aus (Vorgabe): Hat die Assistenz den Anruf verstanden, "
            "ruft sie sofort an; zum Abbrechen legst du auf. Ein: Sie "
            "fragt zum Beispiel Erika anrufen? und w\u00e4hlt nur "
            "nach einem klaren Ja.")
        self.abstand(1)

        self.ueberschrift("Fritzbox und SIP")
        for name, wort, hinweis in OFFEN:
            feld = self.text_feld()
            self.felder[name] = feld
            self.zeile(wort, feld, hinweis)

        for name, wort in GEHEIM:
            feld = self.text_feld("", geheim=True)
            self.geheim[name] = feld
            self.zeile(wort, feld, "Leer lassen \u00e4ndert "
                                   "nichts.")

        self.abstand(2)
        self.feld_monitor = self.kaestchen(
            "Anrufmonitor benutzen", True,
            "Meldet eingehende Anrufe \u00fcber die Fritzbox. "
            "Muss einmalig an einem Telefon der Box mit Raute "
            "96 Stern 5 Stern eingeschaltet werden.")

        self.abstand(1)
        self.knopf_hinweis = self.knopf(
            "Anrufmonitor erkl\u00e4ren", "anzeigen",
            anhaengen=True)
        self.knopf_hinweis.beschriften(
            "Liest vor, wie der Anrufmonitor eingeschaltet wird.")
        self.knopf_hinweis.clicked.connect(self._erklaeren)

        self.laden()

    # ------------------------------------------------ Laden

    def _werte(self):
        try:
            return EINSTELLUNGEN.lade_env_fritzbox() or {}
        except Exception:
            return {}

    def laden(self):
        werte = self._werte()

        for name, feld in self.felder.items():
            feld.setText(str(werte.get(name) or ""))

        for name, feld in self.geheim.items():
            feld.clear()
            hinterlegt = bool(
                isinstance(werte.get(name), str)
                and werte.get(name).strip())
            feld.setPlaceholderText(
                "hinterlegt" if hinterlegt else "nicht hinterlegt")
            feld.setAccessibleDescription(
                "Zurzeit %s. Leer lassen \u00e4ndert nichts."
                % ("hinterlegt" if hinterlegt
                   else "nicht hinterlegt"))

        aktiv = str(werte.get("FRITZ_MONITOR_AKTIV") or "1").strip()
        self.feld_monitor.setChecked(aktiv not in ("0", "", "nein"))

        # PATCH-MARKE: telefonschalter-13-august
        # Fehlt der Wert, gilt an - wer nichts eingestellt hat,
        # soll nicht ploetzlich ohne Telefon dastehen.
        daten = EINSTELLUNGEN.lade_einstellungen()
        telefon = daten.get("telefon") or {}
        wert = telefon.get("aktiv")
        self.feld_aktiv.setChecked(True if wert is None
                                   else bool(wert))
        nachfragen = telefon.get("nachfragen")
        self.feld_nachfragen.setChecked(
            False if nachfragen is None else bool(nachfragen))

    # ------------------------------------------------ Hinweis

    def _erklaeren(self):
        self.sagen.emit(
            "Der Anrufmonitor lässt sich nicht in der "
            "Weboberfläche einschalten. Wähle an einem "
            "Telefon, das an der Fritzbox angemeldet ist, "
            "Raute 96 Stern 5 Stern. Ein DECT-Mobilteil oder "
            "ein analoger Apparat geht, ein Handy über "
            "Mobilfunk nicht. Es kommt keine Bestätigung, "
            "Stille ist normal. Ausschalten geht mit "
            "Raute 96 Stern 4 Stern.")

    # ------------------------------------------------ Sichern

    def sichern(self):
        neue = {}
        for name, feld in self.felder.items():
            neue[name] = feld.text().strip()

        # Nur was eingetippt wurde. Ein leeres Kennwortfeld
        # loescht nichts.
        for name, feld in self.geheim.items():
            wert = feld.text().strip()
            if wert:
                neue[name] = wert

        neue["FRITZ_MONITOR_AKTIV"] = (
            "1" if self.feld_monitor.isChecked() else "0")

        # PATCH-MARKE: telefonschalter-13-august
        daten = EINSTELLUNGEN.lade_einstellungen()
        telefon = dict(daten.get("telefon") or {})
        telefon["aktiv"] = bool(self.feld_aktiv.isChecked())
        telefon["nachfragen"] = bool(self.feld_nachfragen.isChecked())
        daten["telefon"] = telefon
        EINSTELLUNGEN.speichere_einstellungen(daten)

        try:
            EINSTELLUNGEN.speichere_env_fritzbox(neue)
        except Exception as fehler:
            return "Telefon nicht gespeichert: %s" % fehler

        self.laden()

        teile = ["Telefon gespeichert."]
        # PATCH-MARKE: telefonschalter-13-august
        if not self.feld_aktiv.isChecked():
            teile.append("Die Telefonie ist abgeschaltet. Es "
                         "werden keine Anrufe gemeldet und "
                         "keine Nummern gewaehlt.")
            teile.append("Das gilt, sobald der Assistent neu "
                         "gestartet ist.")
            return " ".join(teile)

        fehlt = [wort for name, wort, _ in OFFEN
                 if not self.felder[name].text().strip()]
        if fehlt:
            teile.append("Ohne Angabe: %s." % ", ".join(fehlt))
        teile.append("Der Anrufmonitor ist %s."
                     % ("an" if self.feld_monitor.isChecked()
                        else "aus"))
        teile.append("Die Aenderungen gelten, sobald der "
                     "Assistent neu gestartet ist.")
        return " ".join(teile)
