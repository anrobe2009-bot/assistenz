"""Unit-Tests: Assistenz zu langsam (Block 67).

Ohne Mikrofon und ohne Netz - ueberall Attrappen oder reine
Funktionen. Deckt die im Auftrag genannten Faelle ab:

A. Sprachende: synthetische Pegelreihen statt echtem Mikrofon.
B. Schnellweg fuer Wetter/Nachrichten aus dem Vorrat, vor dem
   Sprachmodell, ohne Vorab-Satz.
C. Kein Vorab-Satz, wenn nur schnelle Werkzeuge gerufen werden.
D. Robustes Lesen kaputter Nachrichten-JSON-Antworten.
"""

import types
import unittest

import assi
import assi_fuehrer as FUEHRER
import assi_nachrichten as NEWS
import assi_ohr as OHR

from test_unterbrechen import _dummy


# --------------------------------------------------------- Teil A

class AdaptiveSchwelleTest(unittest.TestCase):

    def test_laut_ueberschreibt_alte_kalibrierung(self):
        """Sennheiser Profile: Umgebungsgeraeusch ueber der alten
        Schwelle hebt die Schwelle an, statt sie zu unterschreiten."""
        neu = OHR._schwelle_aus_umgebung(0.0005, mindestwert=0.0001)
        self.assertGreater(neu, 0.0005)
        self.assertAlmostEqual(neu, 0.0015)

    def test_leise_umgebung_faellt_auf_alte_kalibrierung_zurueck(self):
        alt = OHR._schwelle_aus_umgebung(0.00002, mindestwert=0.0001)
        self.assertEqual(alt, 0.0001)


class _Pegelsimulator:
    """Spielt eine synthetische Pegelreihe denselben Entscheidungsweg
    entlang wie Aufnahme.run(): Je Tick wird der Pegel mit der
    Schwelle verglichen (Callback-Logik) und danach
    _aufnahme_stopp_grund() gefragt (Poll-Logik) - exakt wie im
    echten Faden, nur ohne Mikrofon und ohne echte Wartezeit."""

    TICK_SEK = 0.1

    def __init__(self, schwelle, stille_sek=OHR.Aufnahme.STILLE_SEK,
                hoechstdauer_sek=OHR.Aufnahme.HOECHSTDAUER_SEK,
                nicht_sprechen_frist=OHR.Aufnahme.KEINE_SPRACHE_SEK):
        self.schwelle = schwelle
        self.stille_sek = stille_sek
        self.hoechstdauer_sek = hoechstdauer_sek
        self.nicht_sprechen_frist = nicht_sprechen_frist
        self.letzter_ton = 0.0
        self.begonnen = False

    def abspielen(self, pegelreihe):
        """pegelreihe: Liste von rms-Werten, ein Eintrag je Tick von
        0,1 s. Gibt (grund, dauer_sek) zurueck."""
        verstrichen = 0.0
        for rms in pegelreihe:
            verstrichen += self.TICK_SEK
            if rms >= self.schwelle:
                self.letzter_ton = verstrichen
                self.begonnen = True
            grund = OHR._aufnahme_stopp_grund(
                verstrichen, self.begonnen, verstrichen - self.letzter_ton,
                self.stille_sek, self.hoechstdauer_sek,
                self.nicht_sprechen_frist)
            if grund is not None:
                return grund, verstrichen
        return None, verstrichen


class SprachendeTest(unittest.TestCase):
    """Fall A: synthetische Pegelreihen statt Mikrofon."""

    SPRACHE = 0.05
    STILLE = 0.0001
    SCHWELLE = 0.001

    def test_kurze_frage_endet_nach_stille_nicht_bei_hoechstdauer(self):
        # Zwei Sekunden Sprache, danach eine Sekunde Stille.
        reihe = ([self.SPRACHE] * 20) + ([self.STILLE] * 10)
        sim = _Pegelsimulator(self.SCHWELLE)
        grund, dauer = sim.abspielen(reihe)
        self.assertEqual(grund, "Stille")
        # Sprache endet bei 2,0 s, 0,9 s Stille danach: um 2,9 s.
        self.assertAlmostEqual(dauer, 2.9, delta=0.15)

    def test_dauerrauschen_endet_bei_hoechstdauer_nicht_bei_dreissig(self):
        # Durchgehend lauter Pegel - Stille tritt nie ein.
        reihe = [self.SPRACHE] * 200   # 20 s Dauerton
        sim = _Pegelsimulator(self.SCHWELLE)
        grund, dauer = sim.abspielen(reihe)
        self.assertEqual(grund, "Hoechstdauer")
        self.assertAlmostEqual(dauer, 15.0, delta=0.15)
        self.assertLess(dauer, 20.0, "darf nicht bis zur alten "
                        "Hoechstdauer von 30 s laufen")

    def test_keine_sprache_endet_nach_vier_sekunden(self):
        reihe = [self.STILLE] * 100   # 10 s Stille, nie Sprache
        sim = _Pegelsimulator(self.SCHWELLE)
        grund, dauer = sim.abspielen(reihe)
        self.assertEqual(grund, "keine Sprache")
        self.assertAlmostEqual(dauer, 4.0, delta=0.15)


# --------------------------------------------------------- Teil B

class SchnellwegTest(unittest.TestCase):
    """Fall B: Wetter/Nachrichten aus dem Vorrat, ohne Sprachmodell,
    ohne Vorab-Satz."""

    def _dummy_mit_bearbeiten(self):
        d = _dummy()
        d._alarm_bearbeiten = lambda text: False     # Block 378
        d._letzte_war_wetter = False
        d._notruf_laeuft = False
        d._vorleser = None
        d.telefon = None
        d._einstellungsseite = None
        d._aufraeumen = lambda: None
        d._fuehrer_starten = types.MethodType(
            lambda self, text: self._fuehrer_aufrufe.append(text), d)
        d._fuehrer_aufrufe = []
        d._notruf_erkannt = lambda klein: None
        d._wetterschaubild = types.SimpleNamespace(
            ist_offen=lambda: False)
        d._bearbeiten = types.MethodType(assi.Lisa._bearbeiten, d)
        return d

    def test_wetterfrage_mit_vorrat_bereit_geht_ohne_fuehrer(self):
        d = self._dummy_mit_bearbeiten()
        gesagt = []
        d.stimme.sprich = lambda t: gesagt.append(t)
        self._original_liegt_bereit = assi.WETTER.liegt_bereit
        self._original_antwort = assi.WETTER.antwort
        assi.WETTER.liegt_bereit = lambda text: True
        assi.WETTER.antwort = lambda text: "Im Moment sind es 14 Grad."
        try:
            d._bearbeiten("Wie ist das Wetter draussen?")
        finally:
            assi.WETTER.liegt_bereit = self._original_liegt_bereit
            assi.WETTER.antwort = self._original_antwort
        self.assertEqual(gesagt, ["Im Moment sind es 14 Grad."],
                         "keine Vorab-Ansage, direkt die fertige Antwort")
        self.assertEqual(d._fuehrer_aufrufe, [],
                         "das Sprachmodell darf dafuer nicht laufen")

    def test_wetterfrage_ohne_vorrat_faellt_auf_fuehrer_zurueck(self):
        d = self._dummy_mit_bearbeiten()
        d.stimme.sprich = lambda t: None
        self._original_liegt_bereit = assi.WETTER.liegt_bereit
        assi.WETTER.liegt_bereit = lambda text: False
        try:
            d._bearbeiten("Wie ist das Wetter draussen?")
        finally:
            assi.WETTER.liegt_bereit = self._original_liegt_bereit
        self.assertEqual(d._fuehrer_aufrufe,
                         ["Wie ist das Wetter draussen?"],
                         "leerer Vorrat: normaler Weg ueber den Fuehrer")

    def test_nachrichtenfrage_mit_vorrat_bereit_geht_ohne_fuehrer(self):
        d = self._dummy_mit_bearbeiten()
        gesagt = []
        d.stimme.sprich = lambda t: gesagt.append(t)
        self._original = NEWS.kurzfassung_aus_vorrat
        NEWS.kurzfassung_aus_vorrat = (
            lambda: "Das sind die Nachrichten von 9 Uhr. Schlagzeile.")
        try:
            d._bearbeiten("Was gibt es Neues?")
        finally:
            NEWS.kurzfassung_aus_vorrat = self._original
        self.assertEqual(
            gesagt, ["Das sind die Nachrichten von 9 Uhr. Schlagzeile."])
        self.assertEqual(d._fuehrer_aufrufe, [])

    def test_nachrichtenfrage_ohne_vorrat_faellt_auf_fuehrer_zurueck(self):
        d = self._dummy_mit_bearbeiten()
        d.stimme.sprich = lambda t: None
        self._original = NEWS.kurzfassung_aus_vorrat
        NEWS.kurzfassung_aus_vorrat = lambda: None
        try:
            d._bearbeiten("Was gibt es Neues?")
        finally:
            NEWS.kurzfassung_aus_vorrat = self._original
        self.assertEqual(d._fuehrer_aufrufe, ["Was gibt es Neues?"])


# --------------------------------------------------------- Teil C

class VorabSatzTest(unittest.TestCase):
    """Fall C: kein Vorab-Satz bei ausschliesslich schnellen
    Werkzeugen (Wetter, Uhrzeit, Datum)."""

    def test_kein_vorab_satz_nur_wetter(self):
        self.assertFalse(FUEHRER.Fuehrer._braucht_begleitung(
            "Ich schaue mal nach dem Wetter.", [{"name": "wetter"}]))

    def test_vorab_satz_bei_echter_recherche(self):
        self.assertTrue(FUEHRER.Fuehrer._braucht_begleitung(
            "Ich suche das mal raus.", [{"name": "suche"}]))

    def test_vorab_satz_bei_gemischten_werkzeugen(self):
        self.assertTrue(FUEHRER.Fuehrer._braucht_begleitung(
            "Ich schaue nach.",
            [{"name": "wetter"}, {"name": "nachrichten"}]))

    def test_kein_vorab_satz_fuer_uhrzeit_und_datum(self):
        """Uhrzeit und Datum laufen beide ueber das Werkzeug jetzt."""
        self.assertFalse(FUEHRER.Fuehrer._braucht_begleitung(
            "Ich sehe mal nach.", [{"name": "jetzt"}]))

    def test_kein_satz_ohne_text(self):
        self.assertFalse(FUEHRER.Fuehrer._braucht_begleitung(
            "", [{"name": "suche"}]))


# --------------------------------------------------------- Teil D

class NachrichtenJsonReparaturTest(unittest.TestCase):
    """Fall D: kaputte JSON-Antworten aus dem Fehlerprotokoll."""

    def test_fehlendes_komma_wird_geflickt(self):
        kaputt = ('[{"gebiet": "Deutschland", "titel": "A", '
                  '"abriss": "B"} {"gebiet": "Deutschland", '
                  '"titel": "C", "abriss": "D"}]')
        artikel = NEWS._artikel_aus(kaputt)
        self.assertEqual(len(artikel), 2)
        self.assertEqual(artikel[0]["titel"], "A")
        self.assertEqual(artikel[1]["titel"], "C")

    def test_abgeschnittene_antwort_liefert_vollstaendige_meldungen(self):
        kaputt = ('[{"gebiet": "Deutschland", "titel": "A", '
                  '"abriss": "B"}, {"gebiet": "Deutschland", '
                  '"titel": "C", "abr')
        artikel = NEWS._artikel_aus(kaputt)
        self.assertEqual(len(artikel), 1,
                         "Thema darf nicht leer bleiben, wenn die erste "
                         "Meldung vollstaendig lesbar ist")
        self.assertEqual(artikel[0]["titel"], "A")

    def test_codezaun_bleibt_lesbar(self):
        mit_zaun = ('```json\n[{"gebiet": "Welt", "titel": "X", '
                    '"abriss": "Y"}]\n```')
        artikel = NEWS._artikel_aus(mit_zaun)
        self.assertEqual(len(artikel), 1)
        self.assertEqual(artikel[0]["titel"], "X")

    def test_fliesstext_ohne_json_bleibt_leer(self):
        self.assertEqual(
            NEWS._artikel_aus("Dazu liegen mir leider keine Daten vor."),
            [])

    def test_restlos_kaputtes_json_bleibt_leer(self):
        self.assertEqual(NEWS._artikel_aus("[{{{nicht lesbar"), [])


if __name__ == "__main__":
    unittest.main()
