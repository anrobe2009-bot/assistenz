"""Assistenz - Abgleich mit dem gekoppelten Handy (PC-Seite).

Das Handy ist die Zweigstelle des PCs. Zwei Dinge wandern, beides
verschluesselt in einer Sitzung (assi_kopplung.Sitzung):

1. EINSTELLUNGEN und Zugangsdaten, einseitig PC -> Handy: OpenRouter,
   alle Postfaecher mit Zugang, weitere Anbieterschluessel. Was
   uebertragen wird und was nie, steht als Datenliste in
   assi_kopplung_liste.py.
2. KONTAKTE (Telefonbuch) in beide Richtungen. Gleiche Telefonnummer
   (normalisiert) ist derselbe Kontakt. Aenderungen auf beiden Seiten:
   die neuere gewinnt. Kontakte werden nie still geloescht.

Der PC ist dabei die Stelle, die zusammenfuehrt: Er holt die
Kontaktliste des Handys, fuehrt sie mit seinem Telefonbuch zusammen,
speichert das Ergebnis und schickt es zurueck. Das Handy uebernimmt
es (Protokoll, Abschnitt 7).

Der Abgleich laeuft nach der Kopplung, bei jeder Aenderung am PC und
alle paar Stunden (ABGLEICH_INTERVALL_SEK), solange das Handy
erreichbar ist. Ist es nicht erreichbar, versucht der PC es still
spaeter wieder: keine Ansage, keine Fehlermeldung.

Im Log stehen nur Anzahlen, nie Namen, Nummern, Kennwoerter oder
Schluessel.
"""

import copy
import hashlib
import hmac
import json
import logging
import os
import re
import threading
import time
import uuid

import assi_kopplung as K
import assi_kopplung_liste as LISTE
import assi_telefonbuch as BUCH

LOG = logging.getLogger("assistenz.kopplung.abgleich")

TAKT_MS = LISTE.TAKT_MS
INTERVALL_SEK = LISTE.ABGLEICH_INTERVALL_SEK
WIEDERHOLUNG_SEK = LISTE.WIEDERHOLUNG_SEK

_KENNUNG = re.compile(r"[A-Za-z0-9._-]{1,64}")


def jetzt_ms():
    return int(time.time() * 1000)


# ------------------------------------------------------------ Einstellungen

def einstellungspaket(einstellungen=None, env=None, postfaecher=None,
                      anbieter=None, openrouter_schluessel=None):
    """Das Paket PC -> Handy, nur aus der Positivliste. Alle Parameter
    sind nur fuer Tests; ohne sie wird vom PC gelesen."""
    if einstellungen is None:
        import assi_einstellungen as E
        einstellungen = E.lade_einstellungen() or {}
    if env is None:
        import assi_einstellungen as E
        env = E.lade_env() or {}
    if anbieter is None:
        anbieter = _anbieter_lesen()
    if postfaecher is None:
        postfaecher = K.postfaecher_vom_pc() \
            if LISTE.UEBERTRAGEN_POSTFAECHER else []
    if openrouter_schluessel is None:
        try:
            import assi_openrouter as OPENROUTER
            openrouter_schluessel = OPENROUTER.schluessel()
        except Exception as fehler:
            LOG.warning("OpenRouter-Schluessel nicht lesbar: %s",
                        type(fehler).__name__)
            openrouter_schluessel = ""

    werte = {}
    for name, teile in LISTE.UEBERTRAGEN_EINSTELLUNGEN.items():
        block = einstellungen.get(name)
        if block is None:
            continue
        if teile is None:
            werte[name] = copy.deepcopy(block)
        elif isinstance(block, dict):
            werte[name] = {t: copy.deepcopy(block[t])
                           for t in teile if t in block}

    erlaubte = set(LISTE.UEBERTRAGEN_ENV_NAMEN)
    for eintrag in anbieter or []:
        schluessel = str((eintrag or {}).get("schluessel") or "").strip()
        if schluessel:
            erlaubte.add(schluessel)
    schluessel = {}
    for name, wert in (env or {}).items():
        if name.startswith(tuple(LISTE.NIE_UEBERTRAGEN_ENV_PRAEFIXE)):
            continue
        if name in erlaubte or name.startswith(
                tuple(LISTE.UEBERTRAGEN_ENV_PRAEFIXE)):
            text = str(wert or "").strip()
            if text:
                schluessel[name] = text
    if str(openrouter_schluessel or "").strip():
        schluessel["OPENROUTER_API_KEY"] = openrouter_schluessel.strip()

    paket = {"art": "einstellungen", "v": K.VERSION,
             "einstellungen": werte, "schluessel": schluessel,
             "postfaecher": [dict(p) for p in postfaecher or []]}
    if LISTE.UEBERTRAGEN_DATEIEN:
        paket["anbieter_liste"] = anbieter or []
    return paket


def _anbieter_lesen():
    try:
        import assi_einstellungen as E
        pfad = os.path.join(E.basis(), LISTE.UEBERTRAGEN_DATEIEN[
            "anbieter_liste"])
        with open(pfad, "r", encoding="utf-8") as datei:
            liste = json.load(datei)
        return liste if isinstance(liste, list) else []
    except (OSError, ValueError, KeyError):
        return []


def paket_anzahl(paket):
    """Nur Zahlen fuers Log."""
    return {"bloecke": len(paket.get("einstellungen") or {}),
            "schluessel": len(paket.get("schluessel") or {}),
            "postfaecher": len(paket.get("postfaecher") or [])}


# ------------------------------------------------------------ Kontakte

def nummer_normal(text, ortsvorwahl=""):
    """Die Vergleichsform einer Rufnummer (Protokoll, Abschnitt 6).

    Alles ausser Ziffern und einem fuehrenden Plus faellt weg. 00 am
    Anfang wird Plus. +49 wird die Null (auch +49 (0)...), eine andere
    Landesvorwahl bleibt mit Plus. Eine Nummer mit hoechstens vier
    Ziffern ist eine Kurzwahl und bleibt. Eine laengere Nummer ohne
    Null und Plus ist eine Ortsnummer und bekommt die Ortsvorwahl.
    Nummern mit Stern oder Raute bleiben, wie sie sind."""
    roh = str(text or "").strip()
    if not roh:
        return ""
    if "*" in roh or "#" in roh:
        return re.sub(r"[^\d+*#]", "", roh)
    rest = re.sub(r"[^\d+]", "", roh)
    plus = rest.startswith("+")
    ziffern = rest.replace("+", "")
    if not ziffern:
        return ""
    if plus:
        ziffern = "+" + ziffern
    elif ziffern.startswith("00"):
        ziffern = "+" + ziffern[2:]
    if ziffern.startswith("+490"):
        ziffern = "0" + ziffern[4:]
    elif ziffern.startswith("+49"):
        ziffern = "0" + ziffern[3:]
    if ziffern.startswith("+") or ziffern.startswith("0"):
        return ziffern
    if len(ziffern) <= 4:
        return ziffern
    return ortsvorwahl + ziffern


def _sig(kontakt):
    nummern = sorted((n["art"], n["vergleich"])
                     for n in kontakt["nummern"])
    roh = json.dumps([kontakt["name"], kontakt["notiz"], nummern],
                     ensure_ascii=False)
    return hashlib.sha1(roh.encode("utf-8")).hexdigest()


def kontakt_pruefen(roh, ortsvorwahl=""):
    """Ein Kontakt aus der Leitung, bereinigt. None, wenn unbrauchbar
    (kein Objekt oder keine Nummer)."""
    if not isinstance(roh, dict):
        return None
    nummern = []
    gesehen = set()
    liste = roh.get("nummern")
    if not isinstance(liste, list):
        return None
    for eintrag in liste[:LISTE.MAX_NUMMERN]:
        if not isinstance(eintrag, dict):
            continue
        nummer = BUCH.lesbar(eintrag.get("nummer"))[:LISTE.MAX_NUMMER]
        normal = nummer_normal(nummer, ortsvorwahl)
        if not nummer or not normal or normal in gesehen:
            continue
        gesehen.add(normal)
        nummern.append({"art": str(eintrag.get("art") or "").strip()[:20],
                        "nummer": nummer, "vergleich": normal})
    if not nummern:
        return None
    name = " ".join(str(roh.get("name") or "").split())[:LISTE.MAX_NAME]
    kennung = roh.get("id")
    if not isinstance(kennung, str) or not _KENNUNG.fullmatch(kennung):
        kennung = ""
    zeit = roh.get("geaendert")
    if isinstance(zeit, bool) or not isinstance(zeit, (int, float)):
        zeit = 0
    return {"id": kennung,
            "name": name or nummern[0]["nummer"],
            "nummern": nummern,
            "notiz": str(roh.get("notiz") or "")[:LISTE.MAX_NOTIZ],
            "geaendert": max(0, int(zeit))}


def kontakte_pruefen(roh, ortsvorwahl=""):
    """Eine Kontaktliste aus der Leitung, bereinigt und begrenzt."""
    if not isinstance(roh, list):
        return []
    liste = []
    for eintrag in roh[:LISTE.MAX_KONTAKTE]:
        kontakt = kontakt_pruefen(eintrag, ortsvorwahl)
        if kontakt is not None:
            liste.append(kontakt)
    return liste


def _vorwahl(buch):
    """Die Ortsvorwahl aus den Einstellungen (leer, wenn keine gesetzt ist)."""
    if hasattr(buch, "ortsvorwahl"):
        return buch.ortsvorwahl()
    return getattr(buch, "ORTSVORWAHL", "")


def kontakte_lesen(buch=BUCH, ortsvorwahl=None):
    """Das PC-Telefonbuch in der Form des Protokolls. Eintraege aus der
    Zeit vor dem Abgleich bekommen dabei einmal ihre Kennung und ihren
    Zeitpunkt (assi_telefonbuch.speichern)."""
    ortsvorwahl = ortsvorwahl or _vorwahl(buch)
    daten = buch.laden()
    eintraege = [e for e in (daten.get("eintraege") or [])
                 if isinstance(e, dict)]
    if any(not e.get("id") or "geaendert" not in e or "sig" not in e
           for e in eintraege):
        try:
            buch.speichern(daten)
        except OSError as fehler:
            LOG.error("Telefonbuch stempeln: %s", type(fehler).__name__)
        eintraege = [e for e in (daten.get("eintraege") or [])
                     if isinstance(e, dict)]
    liste = []
    for eintrag in eintraege:
        roh = {"id": str(eintrag.get("id") or ""),
               "name": eintrag.get("name"),
               "nummern": eintrag.get("nummern") or [],
               "notiz": eintrag.get("notiz"),
               "geaendert": eintrag.get("geaendert") or 0}
        kontakt = kontakt_pruefen(roh, ortsvorwahl)
        if kontakt is None:
            continue
        # Die PC-Kennung ist 32 Zeichen hex und damit immer gueltig.
        liste.append(kontakt)
    return liste


def zusammenfuehren(pc, handy):
    """Fuehrt die Kontaktliste des Handys mit der des PCs zusammen.

    Rueckgabe: (Ergebnisliste, Bericht). Das Ergebnis enthaelt jeden
    PC-Kontakt und jeden Handy-Kontakt, nichts geht verloren. Regeln:

    - Zwei Kontakte sind derselbe, wenn sie die Kennung teilen oder
      mindestens eine normalisierte Nummer.
    - Nur im Handy: wird uebernommen. Nur am PC: bleibt.
    - Beide, gleicher Inhalt: nichts zu tun.
    - Beide, verschieden: die neuere Fassung (geaendert) gewinnt als
      Ganzes (Name, Notiz, alle Nummern). Bei Gleichstand gewinnt
      der PC. Die Kennung des PC-Kontakts bleibt.
    """
    ergebnis = [copy.deepcopy(k) for k in pc]
    nach_kennung = {}
    nach_nummer = {}

    def eintragen(kontakt):
        if kontakt["id"]:
            nach_kennung.setdefault(kontakt["id"], kontakt)
        for n in kontakt["nummern"]:
            nach_nummer.setdefault(n["vergleich"], kontakt)

    for kontakt in ergebnis:
        eintragen(kontakt)

    bericht = {"neu": 0, "vom_handy": 0, "vom_pc": 0, "gleich": 0}
    for h in handy:
        p = nach_kennung.get(h["id"]) if h["id"] else None
        if p is None:
            for n in h["nummern"]:
                p = nach_nummer.get(n["vergleich"])
                if p is not None:
                    break
        if p is None:
            neu = copy.deepcopy(h)
            if not neu["id"] or neu["id"] in nach_kennung:
                neu["id"] = uuid.uuid4().hex
            ergebnis.append(neu)
            eintragen(neu)
            bericht["neu"] += 1
        elif _sig(p) == _sig(h):
            bericht["gleich"] += 1
        elif h["geaendert"] > p["geaendert"]:
            p["name"] = h["name"]
            p["notiz"] = h["notiz"]
            p["nummern"] = copy.deepcopy(h["nummern"])
            p["geaendert"] = h["geaendert"]
            eintragen(p)
            bericht["vom_handy"] += 1
        else:
            bericht["vom_pc"] += 1
    return ergebnis, bericht


def kontakte_schreiben(zusammen, buch=BUCH):
    """Schreibt das Ergebnis ins PC-Telefonbuch. Nur, wenn sich etwas
    geaendert hat. Rueckgabe: Zahl der neuen oder geaenderten Eintraege."""
    daten = buch.laden()
    eintraege = [e for e in (daten.get("eintraege") or [])
                 if isinstance(e, dict)]
    vorhanden = {str(e.get("id")): e for e in eintraege if e.get("id")}
    im_ergebnis = {k["id"] for k in zusammen}
    neue = []
    geaendert = 0
    for kontakt in zusammen:
        alt = vorhanden.get(kontakt["id"])
        if alt is not None:
            vorher = _proto(alt, buch)
            if vorher is not None and _sig(vorher) == _sig(kontakt):
                neue.append(alt)
                continue
        eintrag = dict(alt) if alt is not None else {"quelle": "handy"}
        eintrag["id"] = kontakt["id"]
        eintrag["name"] = kontakt["name"]
        eintrag["notiz"] = kontakt["notiz"]
        eintrag["nummern"] = [
            {"art": n["art"], "nummer": n["nummer"],
             "vergleich": buch.vergleichsform(n["nummer"])}
            for n in kontakt["nummern"]]
        eintrag["geaendert"] = kontakt["geaendert"]
        eintrag["sig"] = buch._signatur(eintrag)
        neue.append(eintrag)
        geaendert += 1
    # Eintraege, die nicht im Ergebnis stehen (zum Beispiel ohne
    # brauchbare Nummer), bleiben unberuehrt am Ende stehen.
    uebrig = [e for e in eintraege
              if str(e.get("id") or "") not in im_ergebnis]
    if geaendert:
        daten["eintraege"] = neue + uebrig
        buch.speichern(daten)
    return geaendert


def _proto(eintrag, buch):
    return kontakt_pruefen(
        {"id": eintrag.get("id"), "name": eintrag.get("name"),
         "nummern": eintrag.get("nummern") or [],
         "notiz": eintrag.get("notiz"),
         "geaendert": eintrag.get("geaendert") or 0}, _vorwahl(buch))


# ------------------------------------------------------------ Stand

def _stand_lesen():
    try:
        daten = json.loads(K._pfad("handy_abgleich.json")
                           .read_text(encoding="utf-8"))
        return daten if isinstance(daten, dict) else {}
    except (OSError, ValueError):
        return {}


def _stand_schreiben(daten):
    try:
        K._atomar_schreiben(K._pfad("handy_abgleich.json"), daten)
    except OSError as fehler:
        LOG.error("Abgleichstand speichern: %s", type(fehler).__name__)


def _pruefsumme(koppel, objekt):
    """Ein Fingerabdruck, aus dem man weder Kennwoerter noch Namen
    zurueckrechnen kann (HMAC mit dem Koppelschluessel)."""
    roh = json.dumps(objekt, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
    return hmac.new(koppel, roh, hashlib.sha256).hexdigest()


def _quittung(antwort, bezug):
    if antwort.get("art") != "quittung" or antwort.get("bezug") != bezug:
        raise K.Abbruch("fehler")


# ------------------------------------------------------------ Sitzung

def sitzung_abgleichen(sitzung, koppel, *, paket=None, einstellungen=True,
                       buch=BUCH):
    """Der Inhalt einer Sitzung: Einstellungen senden (wenn gewollt),
    dann die Kontakte abgleichen. Rueckgabe: Zahlen fuers Log. Netzfehler
    kommen als Abbruch nach oben, andere Fehler im Kontaktteil bleiben
    hier und beenden die Sitzung nicht."""
    ergebnis = {"einstellungen": False, "kontakte": None}
    if einstellungen:
        if paket is None:
            paket = einstellungspaket()
        antwort = sitzung.anfrage(dict(paket, zeit=jetzt_ms()))
        _quittung(antwort, "einstellungen")
        ergebnis["einstellungen"] = True
        LOG.info("Abgleich: Einstellungen gesendet %s", paket_anzahl(paket))
        stand = _stand_lesen()
        stand["einstellungen"] = _pruefsumme(koppel, paket)
        _stand_schreiben(stand)

    try:
        ergebnis["kontakte"] = _kontakte_abgleichen(sitzung, buch)
    except K.Abbruch:
        raise
    except Exception as fehler:
        LOG.error("Abgleich Kontakte: %s", type(fehler).__name__)
        return ergebnis

    stand = _stand_lesen()
    stand["zeit"] = time.time()
    try:
        stand["kontakte"] = _pruefsumme(koppel, kontakte_lesen(buch))
    except Exception as fehler:
        LOG.error("Abgleich Stand: %s", type(fehler).__name__)
    _stand_schreiben(stand)
    return ergebnis


def _kontakte_abgleichen(sitzung, buch):
    ortsvorwahl = _vorwahl(buch)
    antwort = sitzung.anfrage({"art": "kontakte_anfrage", "v": K.VERSION,
                               "ortsvorwahl": ortsvorwahl})
    if antwort.get("art") != "kontakte":
        raise K.Abbruch("fehler")
    handy = kontakte_pruefen(antwort.get("kontakte"), ortsvorwahl)
    pc = kontakte_lesen(buch, ortsvorwahl)
    zusammen, bericht = zusammenfuehren(pc, handy)
    geschrieben = kontakte_schreiben(zusammen, buch)
    # Das Ergebnis mit den Kennungen, wie sie jetzt am PC stehen.
    antwort = sitzung.anfrage({
        "art": "kontakte_ergebnis", "v": K.VERSION,
        "ortsvorwahl": ortsvorwahl,
        "kontakte": [dict(k) for k in zusammen]})
    _quittung(antwort, "kontakte_ergebnis")
    bericht["am_pc_geschrieben"] = geschrieben
    bericht["gesamt"] = len(zusammen)
    bericht["vom_handy_gelesen"] = len(handy)
    LOG.info("Abgleich: Kontakte %s", bericht)
    return bericht


# ------------------------------------------------------------ Abgleich

def _stat(pfad):
    try:
        info = os.stat(pfad)
        return (info.st_mtime_ns, info.st_size)
    except (OSError, TypeError):
        return None


class Abgleich:
    """Der zeitgesteuerte Abgleich mit dem gekoppelten Handy.

    takt() wird jede Minute gerufen (QTimer im Hauptfaden), tut fast
    nie etwas und blockiert nie: Wenn ein Abgleich faellig ist, laeuft
    er in einem eigenen Faden. Ohne gekoppeltes Handy kostet takt()
    einen Blick auf eine Datei."""

    def __init__(self, *, ziele=None, udp_port=K.UDP_PORT, suche_sek=6.0,
                 verbinden_sek=K.VERBINDEN_SEK, lesen_sek=K.LESEN_SEK,
                 erlaubt=K.adresse_erlaubt, uhr=time.time,
                 intervall=None, wiederholung=None, buch=BUCH,
                 paket_holen=None, stand_pruefen=None):
        self._ziele = ziele
        self._udp_port = udp_port
        self._suche_sek = suche_sek
        self._verbinden_sek = verbinden_sek
        self._lesen_sek = lesen_sek
        self._erlaubt = erlaubt
        self._uhr = uhr
        self._intervall = INTERVALL_SEK if intervall is None else intervall
        self._wiederholung = (WIEDERHOLUNG_SEK if wiederholung is None
                              else wiederholung)
        self._buch = buch
        self._paket_holen = paket_holen or einstellungspaket
        self._stat_stand = stand_pruefen or self._dateistand
        self._stat_zuletzt = None
        self._ausstehend = True
        self._letzter_versuch = 0.0
        self._faden = None
        self.letztes = ""

    def laeuft(self):
        return self._faden is not None and self._faden.is_alive()

    def _dateistand(self):
        try:
            import assi_einstellungen as E
            import assi_openrouter as OPENROUTER
            pfade = (E.EINSTELLUNGEN_DATEI, E.ENV_DATEI,
                     os.path.join(E.basis(),
                                  LISTE.UEBERTRAGEN_DATEIEN.get(
                                      "anbieter_liste", "")),
                     self._buch.DATEI, OPENROUTER.SCHLUESSEL_DATEI)
        except Exception:
            return None
        return tuple(_stat(p) for p in pfade)

    def anstossen(self):
        """Der naechste takt() gleicht ab, egal wie lange es her ist
        (zum Beispiel nach einer Aenderung per Programm)."""
        self._ausstehend = True
        self._letzter_versuch = 0.0

    def takt(self):
        """Stoesst einen Abgleich an, wenn einer faellig ist. Nie ein
        Fehler nach aussen. True, wenn ein Faden gestartet wurde."""
        try:
            if self.laeuft() or K.kopplung_laden() is None:
                return False
            jetzt = self._uhr()
            stand = self._stat_stand()
            if stand != self._stat_zuletzt:
                self._stat_zuletzt = stand
                self._ausstehend = True
            faellig = jetzt - float(
                _stand_lesen().get("zeit") or 0) >= self._intervall
            if not (self._ausstehend or faellig):
                return False
            if jetzt - self._letzter_versuch < self._wiederholung:
                return False
            self._faden = threading.Thread(
                target=self._faden_lauf, daemon=True, name="handy-abgleich")
            self._faden.start()
            return True
        except Exception as fehler:
            LOG.error("Abgleich-Takt: %s", type(fehler).__name__)
            return False

    def _faden_lauf(self):
        try:
            ergebnis = self.lauf()
        except Exception as fehler:
            LOG.error("Abgleich: %s", type(fehler).__name__)
            ergebnis = "fehler"
        if ergebnis in ("nicht_erreichbar", "unterbrochen", "belegt",
                        "fehler"):
            # Still spaeter noch einmal, ohne Ansage.
            self._letzter_versuch = self._uhr()

    def lauf(self):
        """Ein Abgleich, jetzt, in diesem Faden. Rueckgabe:
        kein_handy, belegt, nichts_zu_tun, nicht_erreichbar, fertig,
        unterbrochen."""
        gekoppelt = K.kopplung_laden()
        if gekoppelt is None:
            self.letztes = "kein_handy"
            return self.letztes
        geraet, koppel = gekoppelt
        if not K.SITZUNG_SPERRE.acquire(blocking=False):
            self.letztes = "belegt"
            return self.letztes
        try:
            self.letztes = self._lauf_gesperrt(geraet, koppel)
        finally:
            K.SITZUNG_SPERRE.release()
        return self.letztes

    def _lauf_gesperrt(self, geraet, koppel):
        stand = _stand_lesen()
        paket = self._paket_holen()
        neu_einst = _pruefsumme(koppel, paket)
        neu_kont = _pruefsumme(koppel, kontakte_lesen(self._buch))
        faellig = (self._uhr() - float(stand.get("zeit") or 0)
                   >= self._intervall)
        einst_geaendert = neu_einst != stand.get("einstellungen")
        kont_geaendert = neu_kont != stand.get("kontakte")
        if not (faellig or einst_geaendert or kont_geaendert):
            self._ausstehend = False
            return "nichts_zu_tun"
        treffer = K.handy_suchen(
            self._ziele, udp_port=self._udp_port,
            sekunden=self._suche_sek, erlaubt=self._erlaubt,
            geraet=geraet, uhr=time.monotonic)
        if treffer is None:
            LOG.info("Abgleich: Handy nicht erreichbar")
            return "nicht_erreichbar"
        try:
            sitzung = K.sync_aufbauen(
                treffer, geraet, koppel, erlaubt=self._erlaubt,
                verbinden_sek=self._verbinden_sek,
                lesen_sek=self._lesen_sek)
        except K.Abbruch as abbruch:
            LOG.info("Abgleich: keine Sitzung (%s)", abbruch.grund)
            return "nicht_erreichbar"
        try:
            sitzung_abgleichen(
                sitzung, koppel, paket=paket,
                einstellungen=faellig or einst_geaendert, buch=self._buch)
        except K.Abbruch as abbruch:
            LOG.info("Abgleich unterbrochen (%s)", abbruch.grund)
            return "unterbrochen"
        finally:
            sitzung.schliessen()
        self._ausstehend = False
        return "fertig"
