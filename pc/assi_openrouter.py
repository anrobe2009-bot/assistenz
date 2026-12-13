"""Assistenz - Zugang zu OpenRouter (Erkennung und Stimme).

Seit 8.12.2026 laufen Spracherkennung (microsoft/mai-transcribe-2)
und Stimme (microsoft/mai-voice-2.1-flash, de-DE-Harper) ueber
OpenRouter, wie bei HAUSGEMACHT und im Diktator. Das Denken laeuft
ueber den bestehenden OpenAI-Weg in assi_denker.

Der Schluessel kommt aus der Prozessumgebung, der Projekt-.env oder
~/.config/CWB/openrouter.key (nur gelesen). Er wird nie ausgegeben,
nie geloggt und nie in eine Datei kopiert. In Fehlermeldungen
stehen nur Statuscodes und Fehlerarten, nie Gespraechstext.
"""

import io
import json
import logging
import os
import re
import time
import uuid
import urllib.error
import urllib.request
import wave

import numpy as np

LOG = logging.getLogger("assistenz.openrouter")

BASIS = "https://openrouter.ai/api/v1"
ADRESSE_ERKENNUNG = BASIS + "/audio/transcriptions"
ADRESSE_STIMME = BASIS + "/audio/speech"

MODELL_ERKENNUNG = "microsoft/mai-transcribe-2"
MODELL_STIMME = "microsoft/mai-voice-2.1-flash"
STIMME_VORGABE = "de-DE-Harper:MAI-Voice-2.1-Flash"

FRIST_ERKENNUNG_SEK = 8.0
FRIST_STIMME_SEK = 6.0
SAMPLERATE = 16000
TEMPO_MIN = 0.5
TEMPO_MAX = 2.0
SCHLUESSEL_DATEI = os.path.join(os.path.expanduser("~"), ".config",
                                "CWB", "openrouter.key")


class OpenRouterFehler(Exception):
    """Der Dienst ging nicht (Netz, Frist, Schluessel, Antwort). Die
    Meldung enthaelt nie den Schluessel und nie Gespraechstext."""
    meldepflichtig = True


class LeereAntwort(OpenRouterFehler):
    """OpenRouter antwortete ohne Text. Kein Netzfehler."""
    meldepflichtig = False


def schluessel():
    """Der Schluessel oder ein leerer Text. Reihenfolge: Prozess-
    umgebung, Projekt-.env, Schluesseldatei im Konfigurationsordner."""
    wert = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
    if wert:
        return wert
    try:
        import assi_einstellungen as E
        wert = ((E.lade_env() or {}).get("OPENROUTER_API_KEY")
                or "").strip()
        if wert:
            return wert
    except Exception as fehler:
        LOG.warning("OpenRouter-Schluessel (.env) nicht lesbar: %s",
                    type(fehler).__name__)
    try:
        with open(SCHLUESSEL_DATEI, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def hat_schluessel():
    return bool(schluessel())


def _einstellung():
    try:
        import assi_einstellungen as E
        return (E.lade_einstellungen().get("openrouter") or {})
    except Exception as fehler:
        LOG.warning("OpenRouter-Einstellung nicht lesbar: %s",
                    type(fehler).__name__)
        return {}


def stimme_an():
    """Ob die Stimme ueber OpenRouter laufen soll (Vorgabe ja, sofern
    ein Schluessel da ist)."""
    return bool(_einstellung().get("stimme_an", True)) and hat_schluessel()


def tempo():
    """Sprechtempo fuer speed, begrenzt auf 0,5 bis 2,0. Vorgabe 1,0.

    Steht in einstellungen.json unter openrouter ein tempo, gilt es.
    Sonst gilt die Tempo-Stufe der Stimmenseite (stimme.geschwindigkeit,
    minus 50 bis plus 50 Prozent): plus 20 ergibt 1,2."""
    roh = _einstellung().get("tempo")
    if roh is None:
        try:
            import assi_einstellungen as E
            roh = 1.0 + int((E.lade_einstellungen().get("stimme")
                             or {}).get("geschwindigkeit", 0)) / 100.0
        except Exception:
            roh = 1.0
    try:
        wert = float(roh)
    except (TypeError, ValueError):
        wert = 1.0
    return max(TEMPO_MIN, min(TEMPO_MAX, wert))


def stimmen_kennung():
    """Modell und Stimme, wie eingestellt (sonst Harper)."""
    daten = _einstellung()
    modell = str(daten.get("stimme_modell") or MODELL_STIMME)
    stimme = str(daten.get("stimme") or STIMME_VORGABE)
    return modell, stimme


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


def _multipart(felder, datei):
    """Baut einen multipart/form-data-Koerper. datei = (feld,
    dateiname, mime, bytes)."""
    grenze = "assi" + uuid.uuid4().hex
    teile = []
    for name, wert in felder.items():
        teile.append(("--%s\r\nContent-Disposition: form-data; "
                      'name="%s"\r\n\r\n%s\r\n'
                      % (grenze, name, wert)).encode("utf-8"))
    feld, dateiname, mime, inhalt = datei
    teile.append(("--%s\r\nContent-Disposition: form-data; "
                  'name="%s"; filename="%s"\r\nContent-Type: %s\r\n\r\n'
                  % (grenze, feld, dateiname, mime)).encode("utf-8"))
    teile.append(inhalt)
    teile.append(("\r\n--%s--\r\n" % grenze).encode("utf-8"))
    return b"".join(teile), "multipart/form-data; boundary=" + grenze


def _senden_standard(anfrage, frist):
    """Schickt die Anfrage. Gibt (Statuscode, Koerper in Bytes) zurueck."""
    with urllib.request.urlopen(anfrage, timeout=frist) as antwort:
        return antwort.status, antwort.read()


def _schluessel_pruefen(key):
    if not key:
        raise OpenRouterFehler("kein Schluessel")
    if not re.fullmatch(r"[A-Za-z0-9._~-]+", key):
        raise OpenRouterFehler("Schluesselformat ungueltig")


def _fehler_aus(fehler):
    """Ein Ausnahmeobjekt als kurzer Text ohne Inhalt."""
    if isinstance(fehler, urllib.error.HTTPError):
        return "HTTP %s" % fehler.code
    if isinstance(fehler, TimeoutError) or "timed out" in str(fehler):
        return "Frist abgelaufen"
    return "Netz: %s" % type(fehler).__name__


ADRESSE_KONTO = BASIS + "/key"
FRIST_PRUEFEN_SEK = 8.0


def verbindung_pruefen(key=None, sender=None, frist=FRIST_PRUEFEN_SEK):
    """Fragt bei OpenRouter nur die Schluesselauskunft ab (kostenlos).

    Gibt (ok, Satz) zurueck. Der Satz nennt nie den Schluessel."""
    key = schluessel() if key is None else (key or "").strip()
    if not key:
        return False, "Kein Schlüssel hinterlegt."
    if not re.fullmatch(r"[A-Za-z0-9._~-]+", key):
        return False, "Der Schlüssel hat ein ungültiges Format."
    anfrage = urllib.request.Request(
        ADRESSE_KONTO, method="GET",
        headers={"Authorization": "Bearer " + key})
    try:
        status, _roh = (sender or _senden_standard)(anfrage, frist)
    except urllib.error.HTTPError as fehler:
        if fehler.code in (401, 403):
            return False, "Schlüssel ungültig."
        return False, "OpenRouter antwortet mit Fehler %s." % fehler.code
    except Exception as fehler:
        LOG.warning("OpenRouter-Pruefung: %s", _fehler_aus(fehler))
        return False, "Kein Netz oder OpenRouter nicht erreichbar."
    if status == 200:
        return True, "Verbindung in Ordnung."
    if status in (401, 403):
        return False, "Schlüssel ungültig."
    return False, "OpenRouter antwortet mit Fehler %s." % status


def transkribieren(ton, sender=None, key=None, frist=FRIST_ERKENNUNG_SEK):
    """Wandelt Ton (float32, 16 kHz) in deutschen Text.

    sender und key sind fuer Tests austauschbar. Wirft
    OpenRouterFehler (LeereAntwort, wenn nichts Verstaendliches kam)."""
    key = schluessel() if key is None else key
    _schluessel_pruefen(key)
    koerper, kopf_typ = _multipart(
        {"model": MODELL_ERKENNUNG, "language": "de",
         "response_format": "json"},
        ("file", "aufnahme.wav", "audio/wav", als_wav(ton)))
    anfrage = urllib.request.Request(
        ADRESSE_ERKENNUNG, data=koerper, method="POST",
        headers={"Content-Type": kopf_typ,
                 "Authorization": "Bearer " + key})
    start = time.time()
    try:
        status, roh = (sender or _senden_standard)(anfrage, frist)
    except Exception as fehler:
        raise OpenRouterFehler(_fehler_aus(fehler))
    if status != 200:
        raise OpenRouterFehler("HTTP %s" % status)
    try:
        text = json.loads(roh.decode("utf-8", errors="replace")).get("text")
    except Exception:
        raise OpenRouterFehler("Antwort nicht lesbar")
    if not isinstance(text, str) or not text.strip():
        raise LeereAntwort("leere Antwort")
    if key in text:
        raise OpenRouterFehler("Antwort unbrauchbar")
    LOG.info("OpenRouter Erkennung: %d ms, %d Zeichen",
             round((time.time() - start) * 1000), len(text.strip()))
    return text.strip()


def sprechen(text, sender=None, key=None, frist=FRIST_STIMME_SEK,
             geschwindigkeit=None):
    """Erzeugt Sprache (mp3) zu einem Text. Gibt die Bytes zurueck.

    Wirft OpenRouterFehler bei Netz-, Frist- oder Schluesselproblemen
    und bei leerem Audio."""
    key = schluessel() if key is None else key
    _schluessel_pruefen(key)
    modell, stimme = stimmen_kennung()
    inhalt = {"model": modell, "voice": stimme, "input": text,
              "response_format": "mp3"}
    tempo_wert = tempo() if geschwindigkeit is None else max(
        TEMPO_MIN, min(TEMPO_MAX, float(geschwindigkeit)))
    if abs(tempo_wert - 1.0) > 1e-9:
        inhalt["speed"] = tempo_wert
    anfrage = urllib.request.Request(
        ADRESSE_STIMME, data=json.dumps(inhalt, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key})
    start = time.time()
    try:
        status, roh = (sender or _senden_standard)(anfrage, frist)
    except Exception as fehler:
        raise OpenRouterFehler(_fehler_aus(fehler))
    if status != 200:
        raise OpenRouterFehler("HTTP %s" % status)
    if len(roh) < 200 or roh.lstrip()[:1] == b"{":
        raise OpenRouterFehler("kein Audio erhalten")
    LOG.info("OpenRouter Stimme: %d ms, %d Zeichen",
             round((time.time() - start) * 1000), len(text))
    return roh
