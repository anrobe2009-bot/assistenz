"""Unit-Tests: Unterbrechen ist in jedem Zustand moeglich.

Ohne Netz und ohne Audio - ueberall Attrappen statt edge-tts, SAPI
oder echtem Mikrofon. Deckt die vier im Auftrag genannten Faelle ab:

a) Warteschlange mit zehn Stuecken, Abbruch nach dem zweiten.
b) Abbruch im Zustand netz (Synthese-Attrappe blockiert).
c) Attrappe, die immer mit 403 antwortet (Ausfallschutz).
d) Notbremse-Signal im Zustand spricht und im Zustand netz.
"""

import types
import unittest

import assi
import assi_stimme


class AttrappeStimme:
    """Steht fuer eine laufende oder blockierte Ausgabe.

    beschaeftigt() liefert erst False, nachdem abbrechen() gerufen
    wurde - genau das Verhalten der echten Stimme, nur ohne Audio."""

    def __init__(self, beschaeftigt=True, verworfene_stuecke=0):
        self._beschaeftigt = beschaeftigt
        self.abbrueche = 0
        self.verworfene_stuecke = verworfene_stuecke

    def beschaeftigt(self):
        return self._beschaeftigt

    def abbrechen(self):
        self.abbrueche += 1
        self._beschaeftigt = False
        return self.verworfene_stuecke


def _dummy():
    """Ein Objekt mit nur den Attributen, die die zu testenden
    Lisa-Methoden anfassen - keine echte Lisa, kein Qt-Fenster."""
    d = types.SimpleNamespace()
    d.stimme = AttrappeStimme()
    d._vorleser = None
    d._nachlauf = types.SimpleNamespace(stop=lambda: None)
    d._wecker = None
    d.uhr = types.SimpleNamespace(beginn=lambda *a: None,
                                  merke=lambda *a: None)
    d.telefonfeld = types.SimpleNamespace(lage="")
    # Block 378: kein klingelnder Alarm, keine offene Alarm-Rueckfrage.
    d.alarme = types.SimpleNamespace(klingelt_gerade=lambda: False,
                                     stopp=lambda: 0)
    d._alarm_dialog = types.SimpleNamespace(offen=False)
    d._ausgabe_stoppen = types.MethodType(assi.Lisa._ausgabe_stoppen, d)
    d._warte_auf_stille_dann = types.MethodType(
        assi.Lisa._warte_auf_stille_dann, d)
    d._geweckt = types.MethodType(assi.Lisa._geweckt, d)
    d._auflegen_hotkey_ausgeloest = types.MethodType(
        assi.Lisa._auflegen_hotkey_ausgeloest, d)
    d._echo_moeglich = types.MethodType(assi.Lisa._echo_moeglich, d)
    d._tray_links_geklickt = types.MethodType(
        assi.Lisa._tray_links_geklickt, d)
    d._tray_einstellungen = lambda: None
    d._verklungen_um = 0.0
    d.STILLE_POLL_MS = assi.Lisa.STILLE_POLL_MS
    d.STILLE_HOECHSTENS_MS = assi.Lisa.STILLE_HOECHSTENS_MS
    d.ECHO_FENSTER_SEK = assi.Lisa.ECHO_FENSTER_SEK
    return d


class WarteschlangeAbbruchTest(unittest.TestCase):
    """Fall a) Zehn Stuecke, Abbruch nach dem zweiten."""

    def setUp(self):
        self._original_erzeugen = assi_stimme._erzeugen
        self._original_einreihen = assi_stimme.DIENST.einreihen

    def tearDown(self):
        assi_stimme._erzeugen = self._original_erzeugen
        assi_stimme.DIENST.einreihen = self._original_einreihen

    def test_kein_abspielen_nach_abbruch(self):
        erzeugen_aufrufe = []
        gespielt = []
        sprecher = assi_stimme._Sprecher("irrelevant", "stimme-test")
        sprecher._teile = lambda: ["Stueck %d" % i for i in range(10)]

        def fake_erzeugen(text, stimme, pfad):
            erzeugen_aufrufe.append(text)
            if len(erzeugen_aufrufe) == 3:
                # Eine Synthese, die erst NACH dem Abbruch fertig
                # wird - sie darf trotzdem nichts mehr auf den Weg
                # bringen.
                sprecher.stoppen()
            return True

        def fake_einreihen(auftrag, ereignis=None):
            gespielt.append(auftrag[1])
            if ereignis is not None:
                ereignis.set()

        assi_stimme._erzeugen = fake_erzeugen
        assi_stimme.DIENST.einreihen = fake_einreihen

        sprecher.run()

        self.assertEqual(len(erzeugen_aufrufe), 3,
                         "nach dem Abbruch darf keine weitere Synthese "
                         "mehr starten")
        self.assertEqual(len(gespielt), 2,
                         "die dritte, verspaetet fertige Synthese darf "
                         "nicht mehr abgespielt werden")


class AbbruchImZustandNetzTest(unittest.TestCase):
    """Fall b) Abbruch, waehrend die Anzeige auf netz steht."""

    def test_wird_sofort_beendet(self):
        dummy = _dummy()
        dummy._zustand = "netz"   # Anzeige zeigt netz, Ausgabe laeuft trotzdem

        aufgenommen = []
        dummy._aufnehmen = lambda nachlauf=False: aufgenommen.append(True)

        dummy._geweckt("lisa")

        self.assertEqual(dummy.stimme.abbrueche, 1,
                         "die Ausgabe muss trotz Zustand netz abbrechen")
        # beschaeftigt() ist nach abbrechen() False, DIENST ist in
        # diesem Test nie benutzt worden - also sofort weiter, ohne
        # auf eine feste Wartezeit angewiesen zu sein.
        self.assertEqual(aufgenommen, [True],
                         "nach dem Abbruch muss sofort aufgenommen werden, "
                         "Zustand danach gehoert zur Aufnahme (hoert)")


class OnlineAusfallschutzTest(unittest.TestCase):
    """Fall c) edge-tts antwortet immer mit einem Fehler (403)."""

    def setUp(self):
        self._original_erzeugen = assi_stimme._erzeugen
        self._original_sapi = assi_stimme._sapi
        self._original_log = assi_stimme.log
        self._original_sperre_bis = assi_stimme._online_sperre_bis
        assi_stimme._online_sperre_bis = 0.0

    def tearDown(self):
        assi_stimme._erzeugen = self._original_erzeugen
        assi_stimme._sapi = self._original_sapi
        assi_stimme.log = self._original_log
        assi_stimme._online_sperre_bis = self._original_sperre_bis

    def test_ein_fehler_dann_lokale_stimme_ohne_neuen_versuch(self):
        erzeugen_aufrufe = []
        sapi_aufrufe = []
        log_eintraege = []

        def fake_erzeugen(text, stimme, pfad):
            erzeugen_aufrufe.append(text)
            return False   # immer 403

        def fake_sapi(text, sprecher=None):
            sapi_aufrufe.append(text)
            return True

        def fake_log(text, stufe="info"):
            log_eintraege.append((text, stufe))

        assi_stimme._erzeugen = fake_erzeugen
        assi_stimme._sapi = fake_sapi
        assi_stimme.log = fake_log

        sprecher = assi_stimme._Sprecher("irrelevant", "stimme-test")
        sprecher._teile = lambda: ["Satz eins", "Satz zwei", "Satz drei"]
        sprecher.run()

        self.assertEqual(len(erzeugen_aufrufe), 2,
                         "der erste Satz bekommt einen sofortigen "
                         "zweiten Versuch, danach ist online gesperrt "
                         "und kein Satz darf es erneut versuchen")
        self.assertEqual(len(sapi_aufrufe), 3,
                         "alle drei Saetze muessen ueber die lokale "
                         "Stimme herauskommen")
        self.assertTrue(assi_stimme._online_gesperrt(),
                        "die Sperre muss zehn Minuten stehen bleiben")
        wechsel_meldungen = [e for e in log_eintraege
                            if "Online-Stimme" in e[0]]
        self.assertEqual(len(wechsel_meldungen), 1,
                         "der Wechsel wird genau einmal gemeldet, nicht "
                         "einmal pro Satz")


class NotbremseTest(unittest.TestCase):
    """Fall d) Notbremse-Signal in den Zustaenden spricht und netz."""

    def test_notbremse_im_zustand_spricht(self):
        dummy = _dummy()
        dummy._zustand = "spricht"
        dummy._auflegen_hotkey_ausgeloest()
        self.assertEqual(dummy.stimme.abbrueche, 1)

    def test_notbremse_im_zustand_netz(self):
        dummy = _dummy()
        dummy._zustand = "netz"
        dummy._auflegen_hotkey_ausgeloest()
        self.assertEqual(dummy.stimme.abbrueche, 1)

    def test_notbremse_wirkt_nicht_waehrend_telefonat(self):
        dummy = _dummy()
        dummy.telefon_aufgelegt = []
        dummy._telefon_auflegen = lambda: dummy.telefon_aufgelegt.append(True)
        dummy.telefonfeld.lage = "verbunden"
        dummy._auflegen_hotkey_ausgeloest()
        self.assertEqual(dummy.stimme.abbrueche, 0,
                         "waehrend eines Telefonats bleibt es beim Auflegen")
        self.assertEqual(dummy.telefon_aufgelegt, [True])


if __name__ == "__main__":
    unittest.main()
