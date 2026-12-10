"""Unit-Tests: Ergaenzung zu Block 47 (Unterbrechen).

Baut auf test_unterbrechen.py auf und nutzt dieselben Attrappen.
Ohne Netz und ohne Audio. Deckt die vier Faelle des Auftrags ab:

a) 25 Stuecke, Anzeigezustand netz simuliert, Weckwort: sofort aus,
   Rest verworfen.
b) Text, der zu einem Grossteil aus dem letzten Antworttext besteht,
   direkt nach Abbruch: wird verworfen. Ein kurzes "Stopp" nicht.
c) Linksklick auf das Taskleistensymbol: stoppt im Zustand Sprechen,
   oeffnet die Einstellungen im Zustand Bereit.
d) Vorsprung: bei 25 Stuecken sind nie mehr als 3 erzeugt, aber noch
   nicht gespielt.
"""

import threading
import time
import unittest

import assi_nachrichten as NEWS
import assi_stimme

from test_unterbrechen import AttrappeStimme, _dummy


class AttrappeStimmeMitStuecken:
    """Simuliert eine mehrteilige Wiedergabe, die Stueck fuer Stueck
    freigegeben wird - ohne echten Sprecher-Faden und ohne Audio."""

    def __init__(self, anzahl):
        self._rest = list(range(anzahl))
        self.gespielt = []
        self.abbrueche = 0
        self._abgebrochen = False

    def beschaeftigt(self):
        return not self._abgebrochen and bool(self._rest)

    def abbrechen(self):
        self.abbrueche += 1
        self._abgebrochen = True

    def weiterspielen(self, n):
        """Von aussen gesteuert: so viele weitere Stuecke "spielen",
        wie der Vorsprung (Teil D) gerade freigibt. Nach einem
        Abbruch bewegt sich nichts mehr."""
        if self._abgebrochen:
            return
        for _ in range(n):
            if not self._rest:
                return
            self.gespielt.append(self._rest.pop(0))


class VorgemerkteStueckeAbbruchTest(unittest.TestCase):
    """Fall a) 25 Stuecke, Anzeige netz, Weckwort bricht sofort ab."""

    def test_rest_wird_verworfen(self):
        dummy = _dummy()
        dummy._zustand = "netz"   # Anzeige zeigt netz, Ausgabe laeuft
        dummy._aufnehmen = lambda nachlauf=False: None

        stimme = AttrappeStimmeMitStuecken(25)
        dummy.stimme = stimme

        # Drei Stuecke liegen schon vor (der Vorsprung aus Teil D),
        # der Rest wartet noch.
        stimme.weiterspielen(3)
        self.assertEqual(stimme.gespielt, [0, 1, 2])

        dummy._geweckt("lisa")

        self.assertEqual(stimme.abbrueche, 1,
                         "Weckwort muss trotz Zustand netz abbrechen")
        # Nach dem Abbruch bewegt sich nichts mehr, auch wenn von
        # aussen weiter nachgezogen werden koennte.
        stimme.weiterspielen(10)
        self.assertEqual(stimme.gespielt, [0, 1, 2],
                         "der Rest der 25 Stuecke darf nicht mehr "
                         "gespielt werden")


class EigeneStimmeVerwerfenTest(unittest.TestCase):
    """Fall b) Eigene Stimme im Mikrofon wird verworfen."""

    GESAGT = ("Es gab den ersten Nachweis von schwerem Methanol im "
             "Weltraum und Papst Leo vierzehn ist an Lungenkrebs "
             "erkrankt teilte der Vatikan heute mit.")

    def _dummy_verklungen_vor(self, sekunden, beschaeftigt=False):
        d = _dummy()
        d.stimme = AttrappeStimme(beschaeftigt=beschaeftigt)
        d._verklungen_um = time.time() - sekunden
        return d

    def test_waehrend_der_ausgabe_verworfen(self):
        d = self._dummy_verklungen_vor(0.0, beschaeftigt=True)
        text = "Es gab den ersten Nachweis von schwerem Methanol"
        self.assertTrue(d._echo_moeglich() and NEWS.ist_echo(text, self.GESAGT),
                        "waehrend sie noch spricht, zaehlt es als Echo")

    def test_bis_fuenf_sekunden_nach_abbruch_verworfen(self):
        d = self._dummy_verklungen_vor(3.0, beschaeftigt=False)
        text = "Papst Leo vierzehn ist an Lungenkrebs erkrankt"
        self.assertTrue(d._echo_moeglich() and NEWS.ist_echo(text, self.GESAGT),
                        "drei Sekunden nach dem Abbruch zaehlt es noch")

    def test_nach_dem_fenster_nicht_mehr_verworfen(self):
        d = self._dummy_verklungen_vor(6.0, beschaeftigt=False)
        text = "Papst Leo vierzehn ist an Lungenkrebs erkrankt"
        self.assertFalse(
            d._echo_moeglich() and NEWS.ist_echo(text, self.GESAGT),
            "nach mehr als fuenf Sekunden ist das Fenster vorbei")

    def test_kurzes_stopp_bleibt_auftrag(self):
        d = self._dummy_verklungen_vor(0.5, beschaeftigt=False)
        self.assertFalse(
            d._echo_moeglich() and NEWS.ist_echo("Stopp", self.GESAGT),
            "ein kurzes Stopp darf nicht als eigenes Echo verworfen "
            "werden")


class TrayLinksklickTest(unittest.TestCase):
    """Fall c) Linksklick stoppt beim Sprechen, oeffnet sonst."""

    def test_stoppt_waehrend_sie_spricht(self):
        d = _dummy()
        d.stimme = AttrappeStimme(beschaeftigt=True)
        geoeffnet = []
        d._tray_einstellungen = lambda: geoeffnet.append(True)

        d._tray_links_geklickt()

        self.assertEqual(d.stimme.abbrueche, 1)
        self.assertEqual(geoeffnet, [],
                         "waehrend sie spricht darf der Klick die "
                         "Einstellungen nicht oeffnen")

    def test_oeffnet_einstellungen_wenn_bereit(self):
        d = _dummy()
        d.stimme = AttrappeStimme(beschaeftigt=False)
        geoeffnet = []
        d._tray_einstellungen = lambda: geoeffnet.append(True)

        d._tray_links_geklickt()

        self.assertEqual(d.stimme.abbrueche, 0)
        self.assertEqual(geoeffnet, [True])


class VorsprungBegrenzenTest(unittest.TestCase):
    """Fall d) Bei 25 Stuecken nie mehr als 3 unbestaetigt."""

    def setUp(self):
        self._original_erzeugen = assi_stimme._erzeugen
        self._original_einreihen = assi_stimme.DIENST.einreihen

    def tearDown(self):
        assi_stimme._erzeugen = self._original_erzeugen
        assi_stimme.DIENST.einreihen = self._original_einreihen

    def test_hoechstens_drei_unbestaetigt(self):
        eingereiht = []          # (auftrag, ereignis) in Enqueue-Reihenfolge
        hoechststand = [0]

        def fake_erzeugen(text, stimme, pfad):
            return True

        def fake_einreihen(auftrag, ereignis=None):
            eingereiht.append((auftrag, ereignis))

        assi_stimme._erzeugen = fake_erzeugen
        assi_stimme.DIENST.einreihen = fake_einreihen

        sprecher = assi_stimme._Sprecher("irrelevant", "stimme-test")
        sprecher._teile = lambda: ["Stueck %d" % i for i in range(25)]

        lauf = threading.Thread(target=sprecher.run, daemon=True)
        lauf.start()

        # Nicht nur die 25 Stuecke selbst muessen "gespielt" werden -
        # DIENST.leerlauf() am Ende reiht noch einen eigenen
        # Abschluss-Auftrag ein und wartet darauf. Ohne den
        # mitzuloesen haengt run() dort bis zu drei Minuten (die
        # Vorgabe von DIENST.leerlauf), weit laenger als jeder
        # Testlauf warten sollte. Deshalb hier: so lange nachziehen,
        # bis der Sprecher-Faden selbst fertig ist.
        gespielt = 0
        schritte = 0
        while lauf.is_alive() and schritte < 4000:
            offen = len(eingereiht) - gespielt
            if offen > hoechststand[0]:
                hoechststand[0] = offen
            if offen > 0:
                _, ereignis = eingereiht[gespielt]
                if ereignis is not None:
                    ereignis.set()
                gespielt += 1
            else:
                time.sleep(0.005)
            schritte += 1
        # Was ganz am Ende noch offen ist (der Abschluss-Auftrag),
        # ebenfalls loesen, falls der Faden gerade in diesem Moment
        # zwischen Pruefung und Warten steht.
        for _, ereignis in eingereiht[gespielt:]:
            if ereignis is not None:
                ereignis.set()

        lauf.join(5.0)
        self.assertFalse(lauf.is_alive(),
                         "der Sprecher-Faden muss fertig sein")

        stuecke = [a for a, _ in eingereiht if a[0] == "PLAY"]
        self.assertEqual(len(stuecke), 25,
                         "alle 25 Stuecke muessen am Ende erzeugt sein")
        self.assertLessEqual(hoechststand[0], 3,
                             "nie mehr als drei Stuecke gleichzeitig "
                             "erzeugt, aber noch nicht gespielt")


if __name__ == "__main__":
    unittest.main()
