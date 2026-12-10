"""Assistenz - Spracherkennung ueber Google (Gemini), wahlweise.

Lokal mit Whisper bleibt der Standard. Wer einen Gemini-Schluessel hat
und besser verstanden werden will, kann in den Einstellungen
"Spracherkennung: ueber Google" waehlen. Dann geht NUR der gesprochene
Satz nach dem Weckwort ans Netz - das Weckwort bleibt immer lokal
(assi_oww), und Kontaktnamen werden nicht mitgeschickt: Die Anweisung
an das Modell ist fest und enthaelt nichts aus dem Telefonbuch.

SCHLUESSEL
Derselbe Schluessel wie bei Suche, Browser und Gespraechsfuehrer:
GEMINI_API_KEY in der .env (assi_einstellungen.lade_env). Er steht nie
in der URL, sondern im Header x-goog-api-key, und nie im Log.

SCHNITTSTELLE
erkennen(ton) -> Text (float32, 16 kHz, mono, wie assi_whisper.erkennen).
Jeder Fehler (kein Schluessel, Netz, Zeitlimit, Schluesselfehler, leere
Antwort) wird als GoogleFehler gemeldet; der Aufrufer (assi_whisper)
faellt dann auf die lokale Erkennung zurueck.
"""

import base64
import io
import json
import logging
import time
import urllib.error
import urllib.request
import wave

import numpy as np

_log = logging.getLogger("assistenz.google_erkennung")

try:
    from assi_ohr import log as _hauptlog
except Exception:  # pragma: no cover
    _hauptlog = None


def log(text, art="info"):
    """Ins Log der Assistenz, ersatzweise ueber logging. Nie mit
    Schluessel oder Audiodaten."""
    try:
        if _hauptlog is not None:
            _hauptlog(text, art)
            return
    except Exception:
        pass
    _log.log(logging.ERROR if art == "error" else logging.INFO, text)


ADRESSE = ("https://generativelanguage.googleapis.com/"
           "v1beta/models/gemini-2.5-flash:generateContent")
ZEITLIMIT_SEK = 8.0
SAMPLERATE = 16000

ANWEISUNG = ("Gib den gesprochenen deutschen Satz woertlich und nur "
             "als Text wieder, ohne jeden Zusatz, ohne Anfuehrungszeichen "
             "und ohne Erklaerung. Ist nichts Verstaendliches zu hoeren, "
             "gib nichts zurueck.")


class GoogleFehler(Exception):
    """Die Online-Erkennung ging nicht (Netz, Zeit, Schluessel); die
    Meldung enthaelt nie den Schluessel. Nur dann darf "Google nicht
    erreichbar" gesagt werden."""
    meldepflichtig = True


class LeereAntwort(GoogleFehler):
    """Google antwortete, aber ohne Text. Das ist kein Netzfehler:
    Es wird lokal weiter erkannt, ohne Ansage, nur mit Logeintrag."""
    meldepflichtig = False


def schluessel():
    try:
        import assi_einstellungen as E
        return ((E.lade_env() or {}).get("GEMINI_API_KEY") or "").strip()
    except Exception as fehler:
        log("Google-Schluessel lesen: %s" % fehler, "warning")
        return ""


def hat_schluessel():
    return bool(schluessel())


def als_wav(ton):
    """float32 zwischen -1 und 1 -> WAV, 16 kHz, mono, 16 Bit."""
    werte = np.asarray(ton, dtype=np.float32).flatten()
    ganz = (np.clip(werte, -1.0, 1.0) * 32767.0).astype(np.int16)
    puffer = io.BytesIO()
    with wave.open(puffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLERATE)
        w.writeframes(ganz.tobytes())
    return puffer.getvalue()


def baue_anfrage(wav_bytes):
    return {
        "contents": [{"parts": [
            {"text": ANWEISUNG},
            {"inline_data": {
                "mime_type": "audio/wav",
                "data": base64.b64encode(wav_bytes).decode("ascii")}},
        ]}],
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": 512,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }


def _senden_standard(adresse, kopf, koerper, zeitlimit):
    """Schickt die Anfrage. Gibt den Antworttext als str zurueck."""
    anfrage = urllib.request.Request(
        adresse, data=koerper, headers=kopf, method="POST")
    with urllib.request.urlopen(anfrage, timeout=zeitlimit) as antwort:
        return antwort.read().decode("utf-8")


def lies_antwort(roh):
    """Der Text aus einer generateContent-Antwort, oder ''."""
    try:
        daten = json.loads(roh)
        teile = daten["candidates"][0]["content"]["parts"]
        return " ".join(t.get("text", "") for t in teile).strip()
    except Exception:
        return ""


def lies_grund(roh):
    """finishReason der Antwort, oder 'ohne Grund'. Nur ein kurzes
    Schlagwort, nie Inhalt."""
    try:
        grund = json.loads(roh)["candidates"][0]["finishReason"]
        grund = str(grund).strip()
        return grund[:40] if grund.replace("_", "").isalnum() \
            else "ohne Grund"
    except Exception:
        return "ohne Grund"


def erkennen(ton, sender=None, schluessel_wert=None):
    """Wandelt Ton in Text ueber Gemini. sender und schluessel_wert
    sind fuer Tests austauschbar."""
    key = schluessel_wert if schluessel_wert is not None \
        else schluessel()
    if not key:
        raise GoogleFehler("kein Schluessel")
    koerper = json.dumps(baue_anfrage(als_wav(ton))).encode("utf-8")
    kopf = {"Content-Type": "application/json",
            "x-goog-api-key": key}
    sender = sender or _senden_standard
    start = time.time()
    try:
        roh = sender(ADRESSE, kopf, koerper, ZEITLIMIT_SEK)
    except urllib.error.HTTPError as fehler:
        # Nur der Statuscode, nie Adresse oder Kopf.
        raise GoogleFehler("HTTP %s" % fehler.code)
    except Exception as fehler:
        raise GoogleFehler("Netz: %s" % type(fehler).__name__)
    text = lies_antwort(roh)
    log("ZEIT %5.2f s : Google fertig" % (time.time() - start))
    if not text:
        raise LeereAntwort("leere Antwort, finishReason %s"
                           % lies_grund(roh))
    return text
