"""Tests zum Umbau auf OpenRouter (Schritte 1 bis 4, 8.12.2026).

Nur Attrappen, kein Netz, kein Mikrofon, kein Lautsprecher. Schluessel
und Texte sind erfunden.
"""

import json
import logging
import os
import tempfile
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ASSI_LOG_DATEI", os.path.join(
    tempfile.gettempdir(), "assi_test_openrouter.log"))

import assi_denker as D
import assi_einstellungen as E
import assi_oww as OWW
import assi_openrouter as O
import assi_whisper as W

FALSCHER_SCHLUESSEL = "sk-or-v1-erfunden0123456789"


# ------------------------------------------------ Schritt 1: Zugang

class ZugangTest(unittest.TestCase):

    def test_weckwort_ohne_wahl_verwendet_alexa(self):
        with mock.patch.object(E, "lade_einstellungen", return_value={}):
            self.assertEqual(OWW._gewaehlt(), "alexa")
            self.assertEqual(E.weckwort(), "Alexa")

    def test_gewaehltes_weckwort_bleibt(self):
        with mock.patch.object(E, "lade_einstellungen",
                               return_value={"weckwort": "alexa"}):
            self.assertEqual(OWW._gewaehlt(), "alexa")

    def test_vorgabe_weckwort_ist_alexa_nicht_jarvis(self):
        self.assertEqual(E.VORGABE["weckwort"]["name"], "Alexa")

    def test_schalter_vorgaben_aus(self):
        with mock.patch.object(E, "lade_einstellungen", return_value={}):
            self.assertFalse(E.nachfrage_ohne_weckwort())
            self.assertFalse(E.startbegruessung_an())

    def test_schalter_wird_gelesen(self):
        daten = {"rueckmeldung": {"nachfrage_ohne_weckwort": True,
                                  "startbegruessung": True}}
        with mock.patch.object(E, "lade_einstellungen",
                               return_value=daten):
            self.assertTrue(E.nachfrage_ohne_weckwort())
            self.assertTrue(E.startbegruessung_an())

    def _lisa(self):
        import assi
        return assi.Lisa

    def test_nachfrage_ohne_alexa_nur_mit_schalter(self):
        Lisa = self._lisa()
        ich = types.SimpleNamespace(_klingel_frage=None,
                                    _notruf_laeuft=False)
        with mock.patch.object(E, "nachfrage_ohne_weckwort",
                               return_value=False):
            self.assertFalse(Lisa._ohne_alexa_erlaubt(ich))
        with mock.patch.object(E, "nachfrage_ohne_weckwort",
                               return_value=True):
            self.assertTrue(Lisa._ohne_alexa_erlaubt(ich))

    def test_telefon_und_notruf_bleiben_ohne_alexa(self):
        Lisa = self._lisa()
        with mock.patch.object(E, "nachfrage_ohne_weckwort",
                               return_value=False):
            klingelt = types.SimpleNamespace(
                _klingel_frage=lambda ja: "", _notruf_laeuft=False)
            notruf = types.SimpleNamespace(_klingel_frage=None,
                                           _notruf_laeuft=True)
            self.assertTrue(Lisa._ohne_alexa_erlaubt(klingelt))
            self.assertTrue(Lisa._ohne_alexa_erlaubt(notruf))

    def test_startbegruessung_standard_leer(self):
        Lisa = self._lisa()
        with mock.patch.object(E, "startbegruessung_an",
                               return_value=False):
            self.assertEqual(Lisa._bereit_satz(object()), "")
        with mock.patch.object(E, "startbegruessung_an",
                               return_value=True):
            self.assertTrue(Lisa._bereit_satz(object()))


# ------------------------------------------------ Schritt 2: Denken

class DenkenTest(unittest.TestCase):

    EINTRAG = {"name": "OpenRouter Mistral", "schema": "openai",
               "adresse": "https://openrouter.ai/api/v1/chat/completions",
               "modell": "mistralai/mistral-small-2603",
               "schluessel": "OPENROUTER_API_KEY", "frist": 8,
               "max_tokens_gespraech": 200}

    def test_vorgabe_enthaelt_openrouter_mistral(self):
        eintrag = [e for e in D.VORGABE
                   if e["name"] == "OpenRouter Mistral"][0]
        self.assertEqual(eintrag["modell"], "mistralai/mistral-small-2603")
        self.assertEqual(eintrag["frist"], 8)
        self.assertEqual(eintrag["max_tokens_gespraech"], 200)
        self.assertEqual(eintrag["schema"], "openai")

    def test_anbieter_json_hat_den_eintrag(self):
        D.alle_anbieter()  # legt die Datei an, falls sie fehlt
        with open(D.ANBIETER_DATEI, encoding="utf-8") as f:
            namen = [e["name"] for e in json.load(f)]
        self.assertIn("OpenRouter Mistral", namen)

    def test_gespraech_begrenzt_auf_200_token(self):
        anfrage = D._bau_openai(self.EINTRAG, "k", "System",
                                [D.zug_nutzer("Hallo")], None, True)
        self.assertEqual(json.loads(anfrage.data)["max_tokens"], 200)
        self.assertEqual(json.loads(anfrage.data)["model"],
                         "mistralai/mistral-small-2603")

    def test_ohne_gespraech_volle_grenze(self):
        anfrage = D._bau_openai(self.EINTRAG, "k", "System",
                                [D.zug_nutzer("Hallo")], None, False)
        self.assertEqual(json.loads(anfrage.data)["max_tokens"], 1500)

    def test_frist_acht_sekunden(self):
        gesehen = {}

        def urlopen(anfrage, timeout=None):
            gesehen["timeout"] = timeout
            raise OSError("keine Verbindung")

        with mock.patch.object(D, "_schluessel_von", return_value="k"), \
                mock.patch.object(D.urllib.request, "urlopen", urlopen):
            ergebnis = D._einmal(self.EINTRAG, "", [D.zug_nutzer("x")],
                                 None, 45)
        self.assertEqual(gesehen["timeout"], 8.0)
        self.assertTrue(ergebnis["fehler"])

    def test_schluessel_aus_datei_wenn_env_leer(self):
        with mock.patch.object(D, "lade_env", return_value={}), \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(O, "schluessel",
                                  return_value=FALSCHER_SCHLUESSEL):
            os.environ.pop("OPENROUTER_API_KEY", None)
            self.assertEqual(D._schluessel_von(self.EINTRAG),
                             FALSCHER_SCHLUESSEL)

    def test_ausfall_geht_auf_gemini_und_log_ohne_text(self):
        gemini = {"name": "Gemini Flash", "schema": "gemini"}
        antworten = {"OpenRouter Mistral": D._leer("aus"),
                     "Gemini Flash": {"text": "Guten Tag", "rufe": [],
                                      "werkzeug": None, "eingabe": {},
                                      "fehler": None}}
        zeilen = []

        def roh(eintrag, *a, **k):
            return antworten[eintrag["name"]]

        with mock.patch.object(D, "gewaehlter_anbieter",
                               return_value=self.EINTRAG), \
                mock.patch.object(D, "ausweich_anbieter",
                                  return_value=gemini), \
                mock.patch.object(D, "_einmal_roh", roh), \
                mock.patch.object(D, "log",
                                  lambda t, a="info": zeilen.append(t)):
            ergebnis = D.frage("Geheimer Satz", gespraech=True)
        self.assertTrue(ergebnis["ausgewichen"])
        self.assertEqual(ergebnis["anbieter"], "Gemini Flash")
        denk = [z for z in zeilen if z.startswith("Denken:")]
        self.assertEqual(len(denk), 2)
        self.assertIn("OpenRouter Mistral", denk[0])
        self.assertIn("ms", denk[0])
        self.assertFalse([z for z in zeilen if "Geheimer Satz" in z
                          or "Guten Tag" in z])


# ------------------------------------------------ Schritt 3: Erkennung

class _Sender:
    def __init__(self, status=200, koerper=b"{\"text\": \"Hallo Welt\"}",
                 fehler=None):
        self.status, self.koerper, self.fehler = status, koerper, fehler
        self.anfrage = None
        self.frist = None

    def __call__(self, anfrage, frist):
        self.anfrage, self.frist = anfrage, frist
        if self.fehler:
            raise self.fehler
        return self.status, self.koerper


class ErkennungTest(unittest.TestCase):

    TON = [0.0] * 1600

    def test_anfrage_deutsch_mit_modell(self):
        sender = _Sender()
        text = O.transkribieren(self.TON, sender=sender,
                                key=FALSCHER_SCHLUESSEL)
        self.assertEqual(text, "Hallo Welt")
        koerper = sender.anfrage.data
        self.assertIn(b"microsoft/mai-transcribe-2", koerper)
        self.assertIn(b'name="language"\r\n\r\nde', koerper)
        self.assertIn(b"RIFF", koerper)
        self.assertEqual(sender.frist, 8.0)
        self.assertEqual(sender.anfrage.get_header("Authorization"),
                         "Bearer " + FALSCHER_SCHLUESSEL)

    def test_fehlertext_enthaelt_nie_den_schluessel(self):
        sender = _Sender(fehler=OSError(FALSCHER_SCHLUESSEL))
        with self.assertRaises(O.OpenRouterFehler) as f:
            O.transkribieren(self.TON, sender=sender,
                             key=FALSCHER_SCHLUESSEL)
        self.assertNotIn(FALSCHER_SCHLUESSEL, str(f.exception))

    def test_leere_antwort_ist_nicht_meldepflichtig(self):
        sender = _Sender(koerper=b"{\"text\": \"  \"}")
        with self.assertRaises(O.LeereAntwort) as f:
            O.transkribieren(self.TON, sender=sender,
                             key=FALSCHER_SCHLUESSEL)
        self.assertFalse(f.exception.meldepflichtig)

    def test_ohne_schluessel_fehler(self):
        with self.assertRaises(O.OpenRouterFehler):
            O.transkribieren(self.TON, sender=_Sender(), key="")

    def _erkennen(self, quelle, openrouter, google, **kw):
        W._letzte_quelle = None
        melder = mock.Mock()
        with mock.patch.object(W, "_quelle", return_value=quelle), \
                mock.patch.object(W, "_lokal_waehlen",
                                  return_value="lokal") as lokal, \
                mock.patch.object(W, "rueckfall_melder", melder):
            text = W.erkennen(self.TON, google=google,
                              openrouter=openrouter, **kw)
        return text, lokal, melder

    def test_openrouter_zuerst_ohne_google(self):
        google = mock.Mock(return_value="google")
        text, lokal, _ = self._erkennen(
            "openrouter", mock.Mock(return_value="openrouter"), google)
        self.assertEqual(text, "openrouter")
        google.assert_not_called()
        lokal.assert_not_called()

    def test_ausfall_openrouter_dann_gemini(self):
        text, lokal, melder = self._erkennen(
            "openrouter", mock.Mock(side_effect=O.OpenRouterFehler("x")),
            mock.Mock(return_value="google"))
        self.assertEqual(text, "google")
        lokal.assert_not_called()
        melder.assert_not_called()

    def test_beide_aus_dann_whisper_und_meldung(self):
        text, lokal, melder = self._erkennen(
            "openrouter", mock.Mock(side_effect=O.OpenRouterFehler("x")),
            mock.Mock(side_effect=RuntimeError("y")))
        self.assertEqual(text, "lokal")
        lokal.assert_called_once()
        melder.assert_called_once()

    def test_kurze_sprache_geht_nicht_ins_netz(self):
        google = mock.Mock()
        openrouter = mock.Mock()
        text, lokal, _ = self._erkennen("openrouter", openrouter, google,
                                        sprache_sek=0.1)
        self.assertEqual(text, "lokal")
        openrouter.assert_not_called()
        google.assert_not_called()

    def test_lokal_bleibt_ohne_netz(self):
        openrouter = mock.Mock()
        text, lokal, _ = self._erkennen("lokal", openrouter, mock.Mock())
        self.assertEqual(text, "lokal")
        openrouter.assert_not_called()

    def test_quelle_openrouter_ist_zulaessig(self):
        with mock.patch.object(
                E, "lade_einstellungen",
                return_value={"spracherkennung": {"quelle": "openrouter"}}):
            self.assertEqual(E.spracherkennung_quelle(), "openrouter")


# ------------------------------------------------ Schritt 4: Stimme

class StimmeTest(unittest.TestCase):

    AUDIO = b"\xff\xf3\xe4" + b"\x00" * 400

    def test_anfrage_modell_stimme_und_tempo(self):
        sender = _Sender(koerper=self.AUDIO)
        satz = "Die Bäckerin öffnet früh und grüßt."
        with mock.patch.object(O, "_einstellung",
                               return_value={"tempo": 1.25}):
            O.sprechen(satz, sender=sender, key=FALSCHER_SCHLUESSEL)
        self.assertIn(satz.encode("utf-8"), sender.anfrage.data)
        inhalt = json.loads(sender.anfrage.data)
        self.assertEqual(inhalt["input"], satz)
        self.assertEqual(inhalt["model"], "microsoft/mai-voice-2.1-flash")
        self.assertEqual(inhalt["voice"],
                         "de-DE-Harper:MAI-Voice-2.1-Flash")
        self.assertEqual(inhalt["speed"], 1.25)
        self.assertEqual(inhalt["response_format"], "mp3")

    def test_tempo_wird_begrenzt(self):
        for roh, soll in ((5, 2.0), (0.1, 0.5), ("x", 1.0)):
            with mock.patch.object(O, "_einstellung",
                                   return_value={"tempo": roh}):
                self.assertEqual(O.tempo(), soll)

    def test_tempo_aus_stimmenseite_abgeleitet(self):
        daten = {"stimme": {"geschwindigkeit": 20}}
        with mock.patch.object(O, "_einstellung", return_value={}), \
                mock.patch.object(E, "lade_einstellungen",
                                  return_value=daten):
            self.assertAlmostEqual(O.tempo(), 1.2)

    def test_normales_tempo_sendet_kein_speed(self):
        sender = _Sender(koerper=self.AUDIO)
        with mock.patch.object(O, "_einstellung", return_value={}), \
                mock.patch.object(E, "lade_einstellungen",
                                  return_value={}):
            O.sprechen("Hallo", sender=sender, key=FALSCHER_SCHLUESSEL)
        self.assertNotIn("speed", json.loads(sender.anfrage.data))

    def test_kein_audio_ist_fehler(self):
        with self.assertRaises(O.OpenRouterFehler):
            O.sprechen("Hallo", sender=_Sender(koerper=b"{\"error\":1}"),
                       key=FALSCHER_SCHLUESSEL)

    def test_http_fehler_ohne_schluessel_im_text(self):
        import urllib.error
        fehler = urllib.error.HTTPError("u", 401, "x", {}, None)
        with self.assertRaises(O.OpenRouterFehler) as f:
            O.sprechen("Hallo", sender=_Sender(fehler=fehler),
                       key=FALSCHER_SCHLUESSEL)
        self.assertIn("401", str(f.exception))
        self.assertNotIn(FALSCHER_SCHLUESSEL, str(f.exception))


class StimmeAusgabeTest(unittest.TestCase):
    """assi_stimme: OpenRouter zuerst, edge-tts als Rueckfall."""

    def setUp(self):
        import assi_stimme as S
        self.S = S
        S._or_gesperrt_bis = 0.0
        self.ordner = tempfile.mkdtemp(prefix="or_stimme_")
        self.pfad = os.path.join(self.ordner, "satz.mp3")

    def tearDown(self):
        self.S._or_gesperrt_bis = 0.0
        for name in os.listdir(self.ordner):
            os.remove(os.path.join(self.ordner, name))
        os.rmdir(self.ordner)

    def test_openrouter_schreibt_datei_ohne_edge(self):
        S = self.S
        with mock.patch.object(S, "_or_aktiv", return_value=True), \
                mock.patch.object(O, "sprechen",
                                  return_value=StimmeTest.AUDIO), \
                mock.patch.object(S, "_lautstaerke_anwenden",
                                  side_effect=lambda a: a), \
                mock.patch.object(S, "_erzeugen_edge") as edge:
            self.assertTrue(S._erzeugen("Hallo", "katja", self.pfad))
        edge.assert_not_called()
        self.assertEqual(os.path.getsize(self.pfad),
                         len(StimmeTest.AUDIO))

    def test_ausfall_faellt_auf_edge_und_sperrt_kurz(self):
        S = self.S
        with mock.patch.object(S, "_or_aktiv", return_value=True), \
                mock.patch.object(O, "sprechen",
                                  side_effect=O.OpenRouterFehler("x")), \
                mock.patch.object(S, "_erzeugen_edge",
                                  return_value=True) as edge:
            self.assertTrue(S._erzeugen("Hallo", "katja", self.pfad))
        edge.assert_called_once()
        self.assertGreater(S._or_gesperrt_bis, 0.0)

    def test_gesperrt_fragt_openrouter_nicht(self):
        S = self.S
        import time
        S._or_gesperrt_bis = time.time() + 30
        with mock.patch.object(O, "stimme_an", return_value=True), \
                mock.patch.object(O, "sprechen") as sprechen, \
                mock.patch.object(S, "_erzeugen_edge",
                                  return_value=True):
            self.assertTrue(S._erzeugen("Hallo", "katja", self.pfad))
        sprechen.assert_not_called()

    def test_cachename_je_motor_verschieden(self):
        S = self.S
        with mock.patch.object(S, "_or_aktiv", return_value=False):
            edge = S._dateiname("Hallo", "katja", "+0%")
        with mock.patch.object(S, "_or_aktiv", return_value=True), \
                mock.patch.object(O, "tempo", return_value=1.0):
            harper = S._dateiname("Hallo", "katja", "+0%")
        with mock.patch.object(S, "_or_aktiv", return_value=True), \
                mock.patch.object(O, "tempo", return_value=1.5):
            schnell = S._dateiname("Hallo", "katja", "+0%")
        self.assertEqual(len({edge, harper, schnell}), 3)

    def test_ohne_schluessel_bleibt_edge(self):
        S = self.S
        with mock.patch.object(O, "hat_schluessel", return_value=False):
            self.assertFalse(S._or_aktiv())

    def test_log_ohne_gespraechstext(self):
        S = self.S
        zeilen = []
        with mock.patch.object(S, "_or_aktiv", return_value=True), \
                mock.patch.object(O, "sprechen",
                                  return_value=StimmeTest.AUDIO), \
                mock.patch.object(S, "_lautstaerke_anwenden",
                                  side_effect=lambda a: a), \
                mock.patch.object(S, "log",
                                  lambda t, a="info": zeilen.append(t)):
            S._erzeugen("Streng geheimer Satz", "katja", self.pfad)
        self.assertTrue([z for z in zeilen if "OpenRouter" in z
                         and "ms" in z])
        self.assertFalse([z for z in zeilen if "geheim" in z])


class AbspielenTest(unittest.TestCase):
    """Die OpenRouter-Datei geht denselben Weg wie jede Sprachdatei:
    in den Tondienst. Dort greift das Unterbrechen (abbrechen/stoppen)
    unveraendert."""

    def test_sprecher_reiht_openrouter_datei_zum_abspielen_ein(self):
        import assi_stimme as S
        ordner = tempfile.mkdtemp(prefix="or_spiel_")
        eingereiht, zeilen = [], []
        try:
            with mock.patch.object(S, "SPEICHER", ordner), \
                    mock.patch.object(S, "_or_aktiv", return_value=True), \
                    mock.patch.object(O, "sprechen",
                                      return_value=StimmeTest.AUDIO), \
                    mock.patch.object(O, "tempo", return_value=1.0), \
                    mock.patch.object(S, "_lautstaerke_anwenden",
                                      side_effect=lambda a: a), \
                    mock.patch.object(S.DIENST, "einreihen",
                                      lambda art, ereignis=None:
                                      eingereiht.append(art)), \
                    mock.patch.object(S.DIENST, "leerlauf",
                                      lambda *a, **k: None), \
                    mock.patch.object(S.DIENST, "abgebrochen",
                                      return_value=False), \
                    mock.patch.object(S, "log",
                                      lambda t, a="info": zeilen.append(t)):
                sprecher = S._Sprecher("Ein kurzer Satz.", "katja")
                sprecher.run()
            self.assertEqual(len(eingereiht), 1)
            self.assertEqual(eingereiht[0][0], "PLAY")
            self.assertTrue(os.path.isfile(eingereiht[0][1]))
            self.assertTrue([z for z in zeilen
                             if z.startswith("Stimme: erster Ton nach")])
        finally:
            for name in os.listdir(ordner):
                os.remove(os.path.join(ordner, name))
            os.rmdir(ordner)

    def test_abbruch_vor_dem_start_spielt_nichts(self):
        import assi_stimme as S
        eingereiht = []
        with mock.patch.object(S, "_or_aktiv", return_value=True), \
                mock.patch.object(O, "sprechen") as sprechen, \
                mock.patch.object(S.DIENST, "einreihen",
                                  lambda art, ereignis=None:
                                  eingereiht.append(art)), \
                mock.patch.object(S.DIENST, "abgebrochen",
                                  return_value=True):
            S._Sprecher("Ein Satz.", "katja").run()
        self.assertEqual(eingereiht, [])
        sprechen.assert_not_called()


class SchluesselTest(unittest.TestCase):

    def test_reihenfolge_umgebung_vor_datei(self):
        with mock.patch.dict(os.environ,
                             {"OPENROUTER_API_KEY": FALSCHER_SCHLUESSEL}):
            self.assertEqual(O.schluessel(), FALSCHER_SCHLUESSEL)

    def test_datei_wird_nur_gelesen(self):
        ordner = tempfile.mkdtemp(prefix="or_key_")
        datei = os.path.join(ordner, "openrouter.key")
        with open(datei, "w") as f:
            f.write(FALSCHER_SCHLUESSEL + "\n")
        try:
            with mock.patch.dict(os.environ, {}, clear=False), \
                    mock.patch.object(O, "SCHLUESSEL_DATEI", datei), \
                    mock.patch.object(E, "lade_env", return_value={}):
                os.environ.pop("OPENROUTER_API_KEY", None)
                self.assertEqual(O.schluessel(), FALSCHER_SCHLUESSEL)
            with open(datei) as f:
                self.assertEqual(f.read(), FALSCHER_SCHLUESSEL + "\n")
        finally:
            os.remove(datei)
            os.rmdir(ordner)

    def test_modul_hat_logging(self):
        self.assertIsInstance(O.LOG, logging.Logger)


if __name__ == "__main__":
    unittest.main()
