"""Gesprochene Standardansagen enthalten echte Umlaute.

Prueft zwei Dinge:
1. Bekannte feste Saetze (Kategorien, Kopplungsansagen) enthalten keine
   ASCII-Umschreibungen bekannter deutscher Woerter.
2. Der Weg zur Stimme (fuer_aussprache) reicht echte Umlaute unveraendert
   durch und laesst Woerter wie "neue" oder "Feuer" in Ruhe.
"""

import logging
import os
import re
import unittest

LOG = logging.getLogger("assistenz.test_umlaute_ansagen")

# Ganze Woerter, die gesprochen nie so geschrieben sein duerfen.
VERBOTEN = [
    "waehlbar", "flaechen", "fuer", "ueber", "schluessel", "gespraech",
    "gespraechsfuehrer", "rueckmeldung", "rueckfrage", "laeuft", "koennen",
    "moechte", "muessen", "hoeren", "groesse", "lautstaerke", "loeschen",
    "aendern", "gedaechtnis", "zurueck", "waehlen", "oeffnen", "pruefen",
    "bestaetigen", "strasse", "gruen", "verfuegbar", "naechste", "spaeter",
]
_MUSTER = re.compile(r"\b(?:" + "|".join(VERBOTEN) + r")\b", re.IGNORECASE)

# Echte Woerter mit ue/ae/oe, die unveraendert bleiben muessen.
UNVERAENDERT = ("neue", "Feuer", "aktuell", "Frauen", "Steuer", "Quelle",
                "Dauer")


def _gesprochene_saetze():
    saetze = []
    import assi_kategorien as KAT
    for k in KAT.KATEGORIEN:
        for feld in ("name", "satz", "grund"):
            if k.get(feld):
                saetze.append((f"kategorie {k['schluessel']}.{feld}",
                               k[feld]))
    import assi_kopplung as K
    for name in ("SATZ_START", "SATZ_VERBUNDEN", "SATZ_NICHT_GEFUNDEN",
                 "SATZ_ABBRUCH", "SATZ_NACHFRAGE"):
        saetze.append((f"assi_kopplung.{name}", getattr(K, name)))
    return saetze


class UmlauteInAnsagen(unittest.TestCase):

    def test_keine_ascii_umschreibung_in_festen_saetzen(self):
        for herkunft, text in _gesprochene_saetze():
            with self.subTest(herkunft):
                treffer = _MUSTER.findall(text)
                self.assertEqual([], treffer,
                                 f"{herkunft}: {treffer} in {text!r}")


class WegZurStimme(unittest.TestCase):

    def setUp(self):
        import assi_stimme
        self.stimme = assi_stimme

    def test_echte_umlaute_bleiben(self):
        text = "Gespräche über Flächen für Größe, Schlüssel und Straße."
        self.assertEqual(text, self.stimme.fuer_aussprache(text))

    def test_normale_woerter_bleiben(self):
        text = " ".join(UNVERAENDERT)
        self.assertEqual(text, self.stimme.fuer_aussprache(text))

    def test_bekannte_ascii_woerter_werden_ausgeschrieben(self):
        self.assertEqual("Das ist für dich.",
                         self.stimme.fuer_aussprache("Das ist fuer dich."))
        self.assertEqual("Über die Straße",
                         self.stimme.fuer_aussprache("Ueber die strasse"))


# Neu korrigierte Ansagen: Woerter, die gesprochen nie ASCII sein duerfen.
# Eigene Liste, damit sie nur die hier gepruefte Auswahl trifft.
VERBOTEN_NEU = [
    "aenderungen", "naechsten", "naechste", "schliesst", "pruefung",
    "gueltige", "ungueltig", "ungueltiges", "weggeraeumt", "heisst",
    "gewaehlt", "schluessel", "fuehrer", "faellt", "fuehrt", "oeffnet",
    "oeffnen", "hoeren", "hoert", "unvollstaendig", "zusaetzlich",
]
_MUSTER_NEU = re.compile(r"\b(?:" + "|".join(VERBOTEN_NEU) + r")\b",
                         re.IGNORECASE)

_ORDNER = os.path.dirname(os.path.abspath(__file__))

# Gesprochene Saetze, die im Quelltext stehen (keine Konstanten): Die
# korrigierte Fassung muss in der Datei stehen, die ASCII-Fassung nicht.
# (Datei, richtig, falsch)
QUELLTEXTE = [
    ("assi_feld_anbieter.py", "Die Prüfung ist gescheitert.",
     "Die Pruefung ist gescheitert."),
    ("assi_feld_anbieter.py", "Es ist kein Schlüssel hinterlegt.",
     "Es ist kein Schluessel hinterlegt."),
    ("assi_feld_anbieter.py", "%d Schlüssel neu eingetragen",
     "%d Schluessel neu eingetragen"),
    ("assi_feld_anbieter.py", "Achtung: Führer und Ausweich sind",
     "Achtung: Fuehrer und Ausweich sind"),
    ("assi_feld_anbieter.py", "nach dem nächsten Neustart",
     "nach dem naechsten Neustart"),
    ("assi_feld_name.py", 'ueberschrift("Rückmeldung")',
     'ueberschrift("Rueckmeldung")'),
    ("assi_feld_name.py", "Zuhören, türkis beim", "Zuhoeren, tuerkis beim"),
    ("assi_feld_name.py", "Große Anzeige bei Timern",
     "Grosse Anzeige bei Timern"),
    ("assi_feld_name.py", "Verstanden-Signal vor Aufträgen",
     "Verstanden-Signal vor Auftraegen"),
    ("assi_feld_name.py", "Die Notrufdaten sind unvollständig.",
     "Die Notrufdaten sind unvollstaendig."),
    ("assi_feld_telefon.py", "keine Nummern gewählt.",
     "keine Nummern gewaehlt."),
    ("assi_feld_telefon.py", "Die Änderungen gelten",
     "Die Aenderungen gelten"),
    ("assi_feld_stimme.py", "Gilt nach dem nächsten Neustart.",
     "Gilt nach dem naechsten Neustart."),
    ("assi_feld_telefonbuch.py", "Änderungen wirken sofort.",
     "Aenderungen wirken sofort."),
    ("assi_feld_gedaechtnis.py", "Ein sehr ähnlicher Eintrag",
     "Ein sehr aehnlicher Eintrag"),
    ("assi_feld_audio.py", "Das Mikrofon ließ sich nicht speichern",
     "Das Mikrofon liess sich nicht speichern"),
    ("assi_einstellungsfeld.py", "Schließt diesen Bereich",
     "Schliesst diesen Bereich"),
    ("assi_einstellungsfeld.py", "Übernimmt die Änderungen",
     "Uebernimmt die Aenderungen"),
    ("assi_einstellungsbild.py", "Schließt die Einstellungen",
     "Schliesst die Einstellungen"),
    ("assi_mithoeren.py", "Gehörte Häppchen", "Gehoerte Haeppchen"),
    ("assi_ohr.py", "Abhörkanal", "Abhoerkanal"),
    ("assi_kalender.py", "ist geändert.", "ist geaendert."),
    ("assi_fuehrer.py", "Weggeräumt.", "Weggeraeumt."),
    ("assi.py", "Ich höre nicht mehr zu.", "Ich hoere nicht mehr zu."),
    ("assi.py", "Einmessen läuft.", "Einmessen laeuft."),
    ("assi.py", "Jetzt zuhören  (Leertaste)",
     "Jetzt zuhoeren  (Leertaste)"),
    ("assi.py", 'text="Zurück."', 'text="Zurueck."'),
    ("assi.py", "wenn du ihn hören willst.",
     "wenn du ihn hoeren willst."),
    # Fortsetzung (Auftrag 6504, zweiter Durchgang)
    ("assi.py", '"hoert": "Hört zu",', '"hoert": "Hoert zu",'),
    ("assi.py", '"anrufen": "Wählt",', '"anrufen": "Waehlt",'),
    ("assi.py", '"telefonbuch_eintragen": "Trägt ein",',
     '"telefonbuch_eintragen": "Traegt ein",'),
    ("assi.py", '"telefonbuch_loeschen": "Löscht",',
     '"telefonbuch_loeschen": "Loescht",'),
    ("assi.py", '"webseite_oeffnen": "Öffnet die Seite",',
     '"webseite_oeffnen": "Oeffnet die Seite",'),
    ("assi.py", '"datei_herunterladen": "Lädt herunter",',
     '"datei_herunterladen": "Laedt herunter",'),
    ("assi.py", '"seite_schliessen": "Schließt die Seite",',
     '"seite_schliessen": "Schliesst die Seite",'),
    ("assi.py", "einer unterdrückten Nummer",
     "einer unterdrueckten Nummer"),
    ("assi.py", "Der Assistent läuft dabei weiter.",
     "Der Assistent laeuft dabei weiter."),
    ("assi_agentenbild.py", "Schließt die Agentenverwaltung",
     "Schliesst die Agentenverwaltung"),
    ("assi_agentenbild.py", "Freier Text, wächst mit der Zeit.",
     "Freier Text, waechst mit der Zeit."),
    ("assi_mikrofone.py", '"hört.")', '"hoert.")'),
]


class KorrigierteQuelltexte(unittest.TestCase):

    def _quelle(self, datei):
        with open(os.path.join(_ORDNER, datei), encoding="utf-8") as f:
            return f.read()

    def test_richtige_fassung_steht_da_und_die_falsche_nicht(self):
        for datei, richtig, falsch in QUELLTEXTE:
            with self.subTest(datei=datei, text=richtig):
                quelle = self._quelle(datei)
                self.assertIn(richtig, quelle)
                self.assertNotIn(falsch, quelle)


class NeueKonstanten(unittest.TestCase):

    def test_openrouter_pruefsaetze(self):
        import urllib.error
        import assi_openrouter as O

        def fehler_401(anfrage, frist):
            raise urllib.error.HTTPError("x", 401, "n", {}, None)

        def ok(anfrage, frist):
            return 200, b"{}"

        saetze = [
            O.verbindung_pruefen("", sender=ok)[1],
            O.verbindung_pruefen("a$b", sender=ok)[1],
            O.verbindung_pruefen("abc", sender=fehler_401)[1],
            O.verbindung_pruefen("abc", sender=ok)[1],
        ]
        self.assertEqual("Kein Schlüssel hinterlegt.", saetze[0])
        self.assertEqual("Der Schlüssel hat ein ungültiges Format.",
                         saetze[1])
        self.assertEqual("Schlüssel ungültig.", saetze[2])
        for satz in saetze:
            self.assertEqual([], _MUSTER_NEU.findall(satz), satz)

    def test_fuehrer_begleitworte(self):
        try:
            from assi_fuehrer import Fuehrer
        except ImportError as fehler:
            self.skipTest("assi_fuehrer nicht ladbar: %s" % fehler)
        for name, satz in Fuehrer.WORTE.items():
            with self.subTest(name):
                self.assertEqual([], _MUSTER_NEU.findall(satz), satz)
        self.assertEqual("Weggeräumt.", Fuehrer.WORTE["post_wegraeumen_ja"])

    def test_freigaben_beschreibungen(self):
        try:
            import assi_feld_freigaben as F
        except ImportError as fehler:
            self.skipTest("assi_feld_freigaben nicht ladbar: %s" % fehler)
        for schluessel, wort, beschreibung in F.SCHALTER:
            with self.subTest(schluessel):
                self.assertEqual([], _MUSTER_NEU.findall(beschreibung),
                                 beschreibung)
        beschreibungen = {s: b for s, _w, b in F.SCHALTER}
        self.assertIn("öffnen", beschreibungen["pc_zugriff"])
        self.assertIn("öffnen", beschreibungen["internet"])


if __name__ == "__main__":
    unittest.main()
