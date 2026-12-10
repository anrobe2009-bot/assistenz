"""Assistenz - angelernte Stimmen: Daten, Klassifikator, Training.

WARUM EIN EIGENER KLASSIFIKATOR

openWakeWord 0.6 kennt Verifier-Modelle (custom_verifier_model.py), aber:
  * Model.predict wertet den Verifier nur aus, wenn der Basiswert
    mindestens custom_verifier_threshold erreicht (Vorgabe 0.1, model.py
    "if predictions[cls] >= self.custom_verifier_threshold"). des Benutzers
    verfehlte Rufe lagen bei 0.00 bis 0.06; der Verifier sieht sie nur,
    wenn die Vorpruefschwelle darunter liegt, und dann rechnet er bei
    fast jedem Block.
  * Das Ergebnis des Verifiers ERSETZT den Basiswert
    ("predictions[cls] = verifier_prediction"): ein gutes Basis-Ergebnis
    kann dabei sinken.
  * train_custom_verifier faengt positive Merkmale nur ab Basiswert 0.5
    ein (get_reference_clip_features, threshold=0.5): genau die
    verfehlten Rufe wuerden nie gelernt.
Deshalb hier ein eigener kleiner Klassifikator (logistische Regression
in numpy) auf denselben Einbettungen (AudioFeatures, 96 Werte je 80 ms),
ueber ein Fenster von FENSTER Rahmen. Der Weckwort-Faden loest aus, wenn
max(Basiswert, Klassifikator) die Schwelle erreicht.

DATEN (nur lokal, Rechte nur fuer den Benutzer)

    <Datenordner>/stimmen/<kennung>/person.json
    <Datenordner>/stimmen/<kennung>/positiv/*.wav   (16 kHz, mono)
    <Datenordner>/stimmen/<kennung>/negativ/*.wav
    <Datenordner>/stimmen/gelernt.npz               (das Modell)

Es wird kein Ton ins Log geschrieben, nur Zahlen.
"""

import json
import logging
import os
import shutil
import time
import wave

import numpy as np

_log = logging.getLogger("assistenz.stimmen")

RATE = 16000
BLOCK = 1280                      # 80 ms, wie openWakeWord
FENSTER = 16                      # Rahmen je Fenster (1,28 s), wie das Modell
CLIP_VOR_SEK = 1.2                # Ausschnitt: vor dem Wortende
CLIP_NACH_SEK = 0.3               # ... und danach
CLIP_BLOCKS = int(round((CLIP_VOR_SEK + CLIP_NACH_SEK) * RATE / BLOCK))
POSITIV_FENSTER_ENDEN = 4         # Fenster, die am Wortende enden
VORLAUF_BLOCKS = FENSTER          # Stille vor dem Clip, damit Fenster voll sind
WARMLAUF = 6                      # erste Rahmen eines Laufs zaehlen nicht

RUFE_MINDEST = 6
RUFE_HOECHST = 12
RUF_ABSTAND_SEK = 1.2
NEGATIV_MAX = 12
UMGEBUNG_CLIPS = 2

MODELL_NAME = "gelernt.npz"


def log(text, art="info"):
    try:
        from assi_ohr import log as _l
        _l(text, art)
    except Exception:
        _log.log(logging.ERROR if art == "error" else logging.INFO, text)


# ------------------------------------------------------ Ordner

def wurzel():
    import assi_plattform as P
    return os.path.join(P.datenordner(), "stimmen")


def _privat(pfad, ordner=True):
    if os.name == "nt":
        return
    try:
        os.chmod(pfad, 0o700 if ordner else 0o600)
    except OSError as fehler:
        log("Rechte fuer %s: %s" % (os.path.basename(pfad),
                                    type(fehler).__name__), "warning")


def _ordner_anlegen(pfad):
    os.makedirs(pfad, exist_ok=True)
    _privat(pfad)


def modell_pfad():
    return os.path.join(wurzel(), MODELL_NAME)


# ------------------------------------------------------ WAV

def wav_schreiben(pfad, daten):
    daten = np.asarray(daten, dtype=np.int16)
    with wave.open(pfad, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(daten.tobytes())
    _privat(pfad, ordner=False)


def wav_lesen(pfad):
    with wave.open(pfad, "rb") as w:
        if w.getnchannels() != 1 or w.getframerate() != RATE:
            raise ValueError("falsches Format")
        return np.frombuffer(w.readframes(w.getnframes()),
                             dtype=np.int16).copy()


# ------------------------------------------------------ Personen

def _kennung_neu(name, vorhandene):
    basis = "".join(c for c in name.lower() if c.isalnum())[:16] or "person"
    kennung, n = basis, 1
    while kennung in vorhandene:
        n += 1
        kennung = "%s%d" % (basis, n)
    return kennung


def personen_liste(ordner=None):
    """Alle angelernten Personen: Kennung, Name, Datum, Aufnahmen."""
    ordner = ordner or wurzel()
    ergebnis = []
    if not os.path.isdir(ordner):
        return ergebnis
    for kennung in sorted(os.listdir(ordner)):
        pfad = os.path.join(ordner, kennung)
        meta = os.path.join(pfad, "person.json")
        if not os.path.isfile(meta):
            continue
        try:
            with open(meta, "r", encoding="utf-8") as f:
                daten = json.load(f)
            positiv = [n for n in os.listdir(os.path.join(pfad, "positiv"))
                       if n.endswith(".wav")]
        except Exception:
            continue
        ergebnis.append({"kennung": kennung,
                         "name": str(daten.get("name") or kennung),
                         "datum": str(daten.get("datum") or ""),
                         "aufnahmen": len(positiv)})
    ergebnis.sort(key=lambda p: (p["datum"], p["kennung"]))
    return ergebnis


def naechster_standardname(ordner=None):
    """"Person 1", "Person 2" ... - die erste noch freie Nummer."""
    namen = {p["name"] for p in personen_liste(ordner)}
    n = 1
    while "Person %d" % n in namen:
        n += 1
    return "Person %d" % n


def person_speichern(name, positive, negative, ordner=None, jetzt=None):
    """Legt die Person mit ihren Ausschnitten an. Atomar: erst in einen
    Zwischenordner, dann umbenennen - bei einem Fehler bleibt nichts
    zurueck. positive/negative: Listen von int16-Feldern. Gibt die
    Kennung zurueck."""
    ordner = ordner or wurzel()
    _ordner_anlegen(ordner)
    name = (name or "").strip() or naechster_standardname(ordner)
    vorhandene = set(os.listdir(ordner))
    kennung = _kennung_neu(name, vorhandene)
    zwischen = os.path.join(ordner, ".neu_%d" % os.getpid())
    if os.path.isdir(zwischen):
        shutil.rmtree(zwischen)
    try:
        _ordner_anlegen(zwischen)
        for art, clips in (("positiv", positive), ("negativ", negative)):
            _ordner_anlegen(os.path.join(zwischen, art))
            for i, clip in enumerate(clips):
                wav_schreiben(os.path.join(zwischen, art, "%03d.wav" % i),
                              clip)
        datum = time.strftime("%Y-%m-%d", time.localtime(time.time() if jetzt is None else jetzt))
        meta = os.path.join(zwischen, "person.json")
        with open(meta, "w", encoding="utf-8") as f:
            json.dump({"name": name, "datum": datum}, f,
                      ensure_ascii=False)
        _privat(meta, ordner=False)
        os.rename(zwischen, os.path.join(ordner, kennung))
    except Exception:
        shutil.rmtree(zwischen, ignore_errors=True)
        raise
    log("Stimme angelernt: %d Rufe, %d Gegenbeispiele"
        % (len(positive), len(negative)))
    return kennung


def person_loeschen(kennung, ordner=None):
    """Entfernt die Aufnahmen der Person wirklich."""
    ordner = ordner or wurzel()
    pfad = os.path.join(ordner, kennung)
    if os.path.dirname(os.path.abspath(pfad)) != os.path.abspath(ordner):
        raise ValueError("ungueltige Kennung")
    if os.path.isdir(pfad):
        shutil.rmtree(pfad)
        log("Stimme geloescht.")
        return True
    return False


def alles_loeschen(ordner=None):
    """Alle Personen und das Modell."""
    ordner = ordner or wurzel()
    n = 0
    for p in personen_liste(ordner):
        if person_loeschen(p["kennung"], ordner):
            n += 1
    modell_entfernen(ordner)
    return n


def lade_alle_clips(ordner=None, nur_kennung=None, ohne_kennung=None,
                    mit_besitzer=False):
    """(positive, negative) als Listen von int16-Feldern, optional fuer
    eine Person oder ohne eine Person. Mit mit_besitzer kommen
    zusaetzlich zwei Listen mit der Kennung je Ausschnitt."""
    ordner = ordner or wurzel()
    positive, negative = [], []
    besitzer_p, besitzer_n = [], []
    for p in personen_liste(ordner):
        if nur_kennung and p["kennung"] != nur_kennung:
            continue
        if ohne_kennung and p["kennung"] == ohne_kennung:
            continue
        for art, ziel, wer in (("positiv", positive, besitzer_p),
                               ("negativ", negative, besitzer_n)):
            pfad = os.path.join(ordner, p["kennung"], art)
            if not os.path.isdir(pfad):
                continue
            for n in sorted(os.listdir(pfad)):
                if n.endswith(".wav"):
                    try:
                        ziel.append(wav_lesen(os.path.join(pfad, n)))
                        wer.append(p["kennung"])
                    except Exception as fehler:
                        log("Aufnahme nicht lesbar: %s"
                            % type(fehler).__name__, "warning")
    if mit_besitzer:
        return positive, negative, besitzer_p, besitzer_n
    return positive, negative


# ------------------------------------------------------ Klassifikator

class Klassifikator:
    """Logistische Regression auf einem Fenster von Einbettungen, rein
    numpy. Eingabe: (1, FENSTER, 96) oder (FENSTER, 96)."""

    def __init__(self, mittel, streuung, gewicht, achsenabschnitt,
                 fenster=FENSTER):
        self.mittel = np.asarray(mittel, dtype=np.float32)
        self.streuung = np.asarray(streuung, dtype=np.float32)
        self.gewicht = np.asarray(gewicht, dtype=np.float32)
        self.achsenabschnitt = float(achsenabschnitt)
        self.fenster = int(fenster)

    def p(self, merkmale):
        x = np.asarray(merkmale, dtype=np.float32).reshape(1, -1)
        z = ((x - self.mittel) / self.streuung) @ self.gewicht \
            + self.achsenabschnitt
        z = float(np.clip(z[0], -30.0, 30.0))
        return 1.0 / (1.0 + np.exp(-z))

    def p_viele(self, matrix):
        x = np.asarray(matrix, dtype=np.float32).reshape(len(matrix), -1)
        z = ((x - self.mittel) / self.streuung) @ self.gewicht \
            + self.achsenabschnitt
        return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))

    def speichern(self, pfad):
        """Atomar: erst eine Zwischendatei, dann ersetzen."""
        zwischen = pfad + ".%d.teil" % os.getpid()
        try:
            with open(zwischen, "wb") as f:
                np.savez(f, mittel=self.mittel, streuung=self.streuung,
                         gewicht=self.gewicht,
                         achsenabschnitt=np.float32(self.achsenabschnitt),
                         fenster=np.int32(self.fenster))
            _privat(zwischen, ordner=False)
            os.replace(zwischen, pfad)
        finally:
            if os.path.exists(zwischen):
                try:
                    os.remove(zwischen)
                except OSError:
                    pass


def modell_laden(pfad=None):
    """Der gelernte Klassifikator oder None (fehlt), bei einer
    beschaedigten Datei wird ModellDefekt geworfen."""
    pfad = pfad or modell_pfad()
    if not os.path.isfile(pfad):
        return None
    try:
        with np.load(pfad, allow_pickle=False) as d:
            klf = Klassifikator(d["mittel"], d["streuung"], d["gewicht"],
                                float(d["achsenabschnitt"]),
                                int(d["fenster"]))
        n = klf.fenster * 96
        if (klf.mittel.shape != (n,) or klf.streuung.shape != (n,)
                or klf.gewicht.shape != (n,)
                or not np.all(np.isfinite(klf.gewicht))
                or not np.all(klf.streuung > 0)):
            raise ValueError("Form")
        return klf
    except Exception as fehler:
        raise ModellDefekt(type(fehler).__name__)


class ModellDefekt(Exception):
    pass


def modell_entfernen(ordner=None):
    pfad = os.path.join(ordner or wurzel(), MODELL_NAME)
    if os.path.isfile(pfad):
        os.remove(pfad)
        return True
    return False


def trainieren(positiv, negativ, schritte=400, lern=0.05, l2=0.05):
    """Trainiert die logistische Regression (Adam, ausgewogene
    Gewichte). positiv/negativ: Matrizen (n, FENSTER, 96) oder
    (n, FENSTER*96). Gibt einen Klassifikator zurueck."""
    p = np.asarray(positiv, dtype=np.float32).reshape(len(positiv), -1)
    n = np.asarray(negativ, dtype=np.float32).reshape(len(negativ), -1)
    if len(p) == 0 or len(n) == 0:
        raise ValueError("zu wenige Daten")
    x = np.vstack([p, n])
    y = np.concatenate([np.ones(len(p)), np.zeros(len(n))]).astype(np.float32)
    w_pos = 0.5 / len(p)
    w_neg = 0.5 / len(n)
    gew = np.where(y > 0, w_pos, w_neg).astype(np.float32)
    mittel = x.mean(axis=0)
    streuung = x.std(axis=0)
    streuung[streuung < 1e-6] = 1.0
    z = (x - mittel) / streuung
    w = np.zeros(z.shape[1], dtype=np.float32)
    b = np.float32(0.0)
    m_w = np.zeros_like(w)
    v_w = np.zeros_like(w)
    m_b = v_b = 0.0
    b1, b2, eps = 0.9, 0.999, 1e-8
    for t in range(1, schritte + 1):
        s = z @ w + b
        q = 1.0 / (1.0 + np.exp(-np.clip(s, -30, 30)))
        fehler = (q - y) * gew
        g_w = z.T @ fehler + l2 * 0.01 * w
        g_b = float(fehler.sum())
        m_w = b1 * m_w + (1 - b1) * g_w
        v_w = b2 * v_w + (1 - b2) * g_w * g_w
        m_b = b1 * m_b + (1 - b1) * g_b
        v_b = b2 * v_b + (1 - b2) * g_b * g_b
        w = w - lern * (m_w / (1 - b1 ** t)) / (np.sqrt(v_w / (1 - b2 ** t)) + eps)
        b = np.float32(b - lern * (m_b / (1 - b1 ** t))
                       / (np.sqrt(v_b / (1 - b2 ** t)) + eps))
    return Klassifikator(mittel, streuung, w, float(b))
