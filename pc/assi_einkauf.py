"""Feste Einkaufsbefehle mit dauerhafter Liste offener Übergaben."""

from datetime import datetime, timezone
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import assi_einstellungen as EINSTELLUNGEN
import assi_plattform

_logger = logging.getLogger("assistenz")

MAX_POSTEN = 15
FRIST = 8.0
TAKT = 0.05
STARTFRIST = 20.0
STARTTAKT = 2.0
DATEI_PROBEFRIST = 0.2
# Exec aus /usr/share/applications/hausgemacht-HAUSGEMACHT.desktop
HAUSGEMACHT_STARTBEFEHL = ("/opt/hausgemacht/bin/HAUSGEMACHT",)
_startsperre = threading.Lock()
_einkaufssperre = threading.RLock()
_uebergabehinweise = {}
HINTERGRUND_TAKT_MS = 60_000
OFFENE_LISTE = "einkauf_offen.json"
_VORGANGS_ID = re.compile(r"pc_[a-f0-9]{32}")

TEXT_START = "Ich starte HAUSGEMACHT, einen Moment."
TEXT_NICHT_DA = ("{artikel} habe ich lokal gemerkt. "
                 "Er ist noch nicht in HAUSGEMACHT.")
TEXT_OFFEN_LEER = "Alles ist übertragen."
TEXT_OFFEN_FEHLER = "Ich kann meine eigene Einkaufsliste gerade nicht lesen."
_OFFEN_FRAGE = re.compile(r"\bwas ist noch nicht uebertragen\b")
TEXT_ABSENDER = ("HAUSGEMACHT lässt mich noch nicht auf den "
                 "Einkaufszettel schreiben. Bitte prüfe dort die Freigabe.")
TEXT_LEER = ("Was soll auf den Einkaufszettel? Sage zum Beispiel: "
             "trag Milch in den Einkaufszettel ein.")
TEXT_LISTE_LEER = "Der Einkaufszettel ist leer."
TEXT_LISTE_FEHLER = ("HAUSGEMACHT ist nicht offen oder die Liste ist nicht "
                      "lesbar, ich kann den Zettel nicht vorlesen.")
TEXT_FEHLER = ("Der Einkaufszettel konnte nicht bearbeitet werden. "
               "Es wurde nichts eingetragen.")
TEXT_LOESCHEN = ("Entfernen kann ich über die HAUSGEMACHT-Schnittstelle "
                 "noch nicht. Es wurde nichts entfernt.")

_ZETTEL = re.compile(r"einkaufs(?:zettel|liste)", re.I)
_LESEN = {"was", "wie", "lies", "lese", "zeig", "zeige", "vorlesen",
          "lesen", "inhalt", "steht", "stehen", "habe", "haben",
          "brauche", "brauchen", "einzukaufen", "anhoeren", "sag",
          "sage", "nenne"}
_LOESCHEN = {"loesch", "loesche", "loeschen", "entferne", "entfernen",
             "streich", "streiche", "streichen", "runter"}
_UNITEN = {"liter", "l", "kilo", "kilogramm", "kg", "gramm", "g",
           "pfund", "packung", "packungen", "paket", "pakete",
           "flasche", "flaschen", "dose", "dosen", "stueck", "bund",
           "becher", "glas", "glaeser", "tuete", "tueten", "kasten",
           "kaesten", "beutel", "rolle", "rollen", "tafel", "tafeln",
           "ml"}
_EIN = {"ein", "eine", "einen", "einem", "einer", "eins"}
_ZAHLWOERTER = {
    "null": 0, "zwei": 2, "drei": 3, "vier": 4, "fuenf": 5,
    "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10,
    "elf": 11, "zwoelf": 12, "dutzend": 12, "zwanzig": 20,
}

def _log(text, stufe="info"):
    getattr(_logger, stufe)("Einkauf %s", text)


def norm(text):
    """Klein, Umlaute aufgelöst, ohne Satzzeichen."""
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def ist_einkaufsbefehl(satz):
    """Jede Äußerung über den Zettel bleibt vom Sprachmodell fern."""
    return bool(_ZETTEL.search(satz or "") or _OFFEN_FRAGE.search(norm(satz)))


def einkaufsaktion(satz):
    normalisiert = norm(EINSTELLUNGEN.ohne_weckwort(satz, anrede=True))
    if _OFFEN_FRAGE.search(normalisiert):
        return "offen"
    woerter = set(normalisiert.split())
    if woerter & _LOESCHEN:
        return "entfernen"
    normalisiert = re.sub(r"^(?:bitte )?(?:kannst du )?(?:bitte )?", "",
                          normalisiert)
    if re.match(r"^(?:trag|trage|setz|setze|schreib|schreibe|pack|packe|"
                r"fueg|fuege|nimm|leg|lege|notier|notiere)\b", normalisiert):
        return "eintragen"
    if woerter & _LESEN:
        return "vorlesen"
    return "eintragen"


def _zahl_von(wort):
    if re.fullmatch(r"\d+(?:[.,]\d+)?", wort):
        z = wort.replace(",", ".")
        return z[:-2] if z.endswith(".0") else z
    n = norm(wort)
    if n in _EIN:
        return "1"
    if n in _ZAHLWOERTER:
        return str(_ZAHLWOERTER[n])
    return None


def posten_aus(roh):
    """Einen gesprochenen Eintrag als ``(artikel, menge)`` lesen."""
    teile = [t for t in re.split(r"\s+", (roh or "").strip().strip(".,;!?"))
             if t]
    if not teile:
        return None
    i = 0
    menge = ""
    zahl = _zahl_von(teile[0])
    if zahl is not None:
        i = 1
        einheit = norm(teile[1]) if len(teile) > 1 else None
        if einheit in _UNITEN and len(teile) > 2:
            menge = "%s %s" % (zahl, teile[1])
            i = 2
        elif len(teile) > 1 and norm(teile[0]) not in _EIN:
            menge = zahl
    if i == 0 and norm(teil := teile[0]) in {"ein", "eine", "einen", "etwas",
                                            "noch", "auch", "mal"}:
        i = 1
    artikel = " ".join(teile[i:]).strip()
    if not artikel:
        return None
    return artikel[0].upper() + artikel[1:], menge


def lies(satz):
    """Bis zu 15 Posten mit Artikel, Menge und optionalem Markt lesen."""
    t = EINSTELLUNGEN.ohne_weckwort(satz, anrede=True)
    t = re.sub(r"(?i)\b(?:in|auf|an|zu|zum|zur|für|fuer)\s+"
               r"(?:den|die|dem|das|der|meinen|meine|unseren|unsere|"
               r"unserem)?\s*einkaufs(?:zettel|liste)s?\b\s*:?", " ", t)
    t = re.sub(r"(?i)\beinkaufs(?:zettel|liste)s?\b\s*:?", " ", t)
    t = re.sub(r"(?i)^\s*(?:bitte\s+)?(?:kannst du\s+)?(?:bitte\s+)?"
               r"(?:trag|trage|setz|setze|schreib|schreibe|pack|packe|"
               r"füg|füge|fueg|fuege|nimm|leg|lege|notier|notiere)\b", " ", t)
    t = re.sub(r"(?i)\b(?:mir|uns|noch|bitte|doch|mal|auch|außerdem|"
               r"ausserdem|dazu|drauf|hinzu|ein|auf|ab)\b", " ", t)
    markt = ""
    m = re.search(r"(?i)\bbei\s+(\S+(?:\s+\S+)?)\s*$", t)
    if m:
        markt = m.group(1).strip(".,! ")
        t = t[:m.start()]
    t = re.sub(r"(?i)\b(?:eintragen|aufschreiben|hinzuf(?:ü|ue)gen|"
               r"notieren)\s*[.!?]*$", "", t)
    stuecke = re.split(r"(?i)\s*(?:(?<!\d),|,(?!\d)|;|\bund\b|\bsowie\b)\s*",
                       t)
    ergebnis = []
    for stueck in stuecke:
        posten = posten_aus(stueck)
        if posten:
            ergebnis.append({"artikel": posten[0], "menge": posten[1],
                             "markt": markt})
        if len(ergebnis) >= MAX_POSTEN:
            break
    return ergebnis


# ------------------------------------------------ HAUSGEMACHT-Dateiweg

def _haus_basen():
    heim = os.path.expanduser("~")
    appdata = (os.environ.get("APPDATA") or "").strip()
    if os.name == "nt":
        return [os.path.join(appdata or heim, "HAUSGEMACHT")]
    xdg = (os.environ.get("XDG_DATA_HOME") or "").strip()
    if not (xdg and os.path.isabs(xdg)):
        xdg = os.path.join(heim, ".local", "share")
    return [os.path.join(heim, "HAUSGEMACHT"),
            os.path.join(xdg, "HAUSGEMACHT")]


def eingangsordner():
    """Den vorhandenen Eingangsordner finden, niemals selbst anlegen."""
    for basis in _haus_basen():
        ordner = os.path.join(basis, "einkauf_eingang")
        if os.path.isdir(ordner):
            return ordner
    return None


def _prozess_laeuft():
    """HAUSGEMACHT erkennen, ohne fremde Prozessdaten zu loggen."""
    try:
        import psutil
        for prozess in psutil.process_iter(["name", "exe", "cmdline"]):
            werte = [prozess.info.get("name"), prozess.info.get("exe")]
            werte.extend(prozess.info.get("cmdline") or [])
            if any(re.fullmatch(r"hausgemacht(?:[-_][\w.-]+)?"
                                r"(?:\.exe|\.jar|\.appimage)?",
                                os.path.basename(wert or "").lower())
                   for wert in werte):
                return True
    except ImportError:
        return None
    except Exception as fehler:
        _log("prozesspruefung ergebnis=c grund=%s"
             % type(fehler).__name__, "warning")
        return None
    return False


def hausgemacht_laeuft(ordner=None):
    """Vorab prüfen, ob eine direkte Übergabe überhaupt möglich ist."""
    ordner = ordner or eingangsordner()
    if not ordner or not os.path.isdir(ordner):
        return False
    prozess = _prozess_laeuft()
    return True if prozess is None else prozess


def _warte_auf_eingang(pfad, startansage):
    """Einmal starten und auf den Datei-Eingang warten."""
    with _startsperre:
        eingang = pfad or eingangsordner()
        if eingang and hausgemacht_laeuft(eingang):
            return eingang, None
        if _prozess_laeuft() is not True:
            if startansage is not None:
                startansage(TEXT_START)
            try:
                prozess = subprocess.Popen(
                    HAUSGEMACHT_STARTBEFEHL, start_new_session=True,
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL)
            except OSError as fehler:
                _log("autostart grund=%s" % type(fehler).__name__, "warning")
                return None, None
            threading.Thread(target=prozess.wait, daemon=True).start()

        ende = time.monotonic() + STARTFRIST
        while time.monotonic() < ende:
            eingang = pfad or eingangsordner()
            if eingang and hausgemacht_laeuft(eingang):
                return eingang, ende
            time.sleep(min(STARTTAKT, max(0.0, ende - time.monotonic())))
        return None, None


def listenpfade():
    """Echte Liste: erst ~/HAUSGEMACHT, dann der XDG-Datenordner."""
    return [os.path.join(basis, "einkauf_liste.json")
            for basis in _haus_basen()]


def _kennung():
    return "pc_%s" % uuid.uuid4().hex


def _antwort_entfernen(ordner, kennung):
    try:
        os.remove(os.path.join(ordner, "antwort_%s.json" % kennung))
    except FileNotFoundError:
        pass
    except OSError as fehler:
        _log("antwort_aufraeumen id=%s grund=%s"
             % (kennung, type(fehler).__name__), "warning")


def hinzufuegen(posten, ordner=None, frist=FRIST, takt=TAKT, *,
                nach_start=False, erfolgsantwort_behalten=False):
    """Eine Anfrage übergeben und höchstens ``frist`` Sekunden warten."""
    ordner = ordner or eingangsordner()
    kennung = posten.get("vorgangs_id") or _kennung()
    if not ordner or not os.path.isdir(ordner):
        _log("uebergabe id=%s ergebnis=b grund=kein_ordner" % kennung,
             "warning")
        return None
    anfrage = os.path.join(ordner, "anfrage_%s.json" % kennung)
    antwort = os.path.join(ordner, "antwort_%s.json" % kennung)
    tmp = anfrage + ".tmp"
    inhalt = {"artikel": posten["artikel"], "vorgangs_id": kennung}
    if posten.get("menge"):
        inhalt["menge"] = posten["menge"]
    if posten.get("markt"):
        inhalt["markt"] = posten["markt"]
    ende = time.monotonic() + min(STARTFRIST if nach_start else FRIST,
                                 max(0.0, frist))
    try:
        if time.monotonic() >= ende:
            return None
        if not os.path.exists(anfrage) and not os.path.exists(antwort):
            with open(tmp, "w", encoding="utf-8") as datei:
                json.dump(inhalt, datei, ensure_ascii=False)
                datei.flush()
                os.fsync(datei.fileno())
            os.replace(tmp, anfrage)
        while True:
            if os.path.isfile(antwort):
                try:
                    with open(antwort, encoding="utf-8") as datei:
                        daten = json.load(datei)
                except (OSError, ValueError):
                    daten = None
                else:
                    try:
                        os.remove(anfrage)
                    except OSError:
                        pass
                    if not (erfolgsantwort_behalten and _war_erfolgreich(daten)):
                        _antwort_entfernen(ordner, kennung)
                    if isinstance(daten, dict):
                        return daten
                    return {"ok": False, "code": "fehler_antwort",
                            "text": "HAUSGEMACHT hat eine ungültige Antwort "
                                    "gesendet."}
            restzeit = ende - time.monotonic()
            if restzeit <= 0:
                break
            time.sleep(min(takt, restzeit))
        if not erfolgsantwort_behalten:
            _log("uebergabe id=%s ergebnis=b grund=keine_antwort" % kennung,
                 "warning")
        return None
    except OSError as fehler:
        _log("uebergabe id=%s ergebnis=b grund=%s"
             % (kennung, type(fehler).__name__), "error")
        return None
    finally:
        # Ausstehende lokale Aufträge dürfen auch nach Ablauf der
        # Wartefrist noch beim Empfänger ankommen.
        for pfad in (tmp,) if erfolgsantwort_behalten else (anfrage, tmp):
            try:
                os.remove(pfad)
            except OSError:
                pass


# ------------------------------------------------ offene lokale Liste

def offene_liste_pfad(ordner=None):
    return os.path.join(ordner or assi_plattform.datenordner(), OFFENE_LISTE)


def _offene_laden(pfad):
    try:
        with open(pfad, encoding="utf-8") as datei:
            daten = json.load(datei)
    except FileNotFoundError:
        return []
    if not isinstance(daten, list) or not all(
            isinstance(posten, dict)
            and all(isinstance(posten.get(feld), str)
                    for feld in ("vorgangs_id", "artikel", "menge", "zeit"))
            and _VORGANGS_ID.fullmatch(posten["vorgangs_id"])
            and isinstance(posten.get("markt", ""), str)
            for posten in daten):
        raise ValueError("Ungültige lokale Einkaufsliste")
    return daten


def _offene_speichern(pfad, offen):
    ordner = os.path.dirname(os.path.abspath(pfad))
    os.makedirs(ordner, exist_ok=True)
    datei = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ordner,
                                        prefix=OFFENE_LISTE + ".", suffix=".tmp",
                                        delete=False)
    zwischen = datei.name
    try:
        with datei:
            json.dump(offen, datei, ensure_ascii=False, indent=2)
            datei.write("\n")
            datei.flush()
            os.fsync(datei.fileno())
        os.replace(zwischen, pfad)
        if hasattr(os, "O_DIRECTORY"):
            verzeichnis = os.open(ordner, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(verzeichnis)
            finally:
                os.close(verzeichnis)
    finally:
        if os.path.exists(zwischen):
            os.unlink(zwischen)


def _war_erfolgreich(antwort):
    return isinstance(antwort, dict) and antwort.get("ok") is True


def _senden(posten, sender, eingang, ende, nach_start=False):
    try:
        if sender is not None:
            return sender(posten)
        restzeit = ende - time.monotonic()
        if eingang and os.path.isdir(eingang) and restzeit > 0:
            return hinzufuegen(
                posten, ordner=eingang, frist=restzeit,
                takt=STARTTAKT if nach_start else TAKT,
                nach_start=nach_start, erfolgsantwort_behalten=True)
    except Exception as fehler:
        _log("uebergabe id=%s grund=%s"
             % (posten["vorgangs_id"], type(fehler).__name__), "error")
    return None


def _offenen_entfernen(pfad, offen, posten, eingang):
    rest = [eintrag for eintrag in offen
            if eintrag["vorgangs_id"] != posten["vorgangs_id"]]
    _offene_speichern(pfad, rest)
    if eingang:
        _antwort_entfernen(eingang, posten["vorgangs_id"])
    return rest


def abgleichen(sender=None, ordner=None, eingangsordner_pfad=None, *,
               auslassen=(), frist=None):
    """Offene Vorgänge mit derselben ID erneut über den Dateiweg senden."""
    with _einkaufssperre:
        pfad = offene_liste_pfad(ordner)
        try:
            offen = _offene_laden(pfad)
            bereit = [p for p in offen if p["vorgangs_id"] not in auslassen]
            if not bereit:
                return
            # Auch ein Empfänger ohne lokal sichtbaren Prozess kann antworten.
            eingang = None if sender is not None else (
                eingangsordner_pfad or eingangsordner())
            if sender is None and not eingang:
                return
            frist_pro_posten = (FRIST if frist is None else frist) / len(bereit)
            for posten in bereit:
                antwort = _senden(posten, sender, eingang,
                                  time.monotonic() + frist_pro_posten)
                if _war_erfolgreich(antwort):
                    offen = _offenen_entfernen(pfad, offen, posten, eingang)
                    _uebergabehinweise.setdefault(pfad, []).append(posten["artikel"])
                    _log("nachgereicht id=%s status=eingetragen" % posten["vorgangs_id"])
        except (OSError, ValueError) as fehler:
            _log("abgleich grund=%s" % type(fehler).__name__, "error")


def _hintergrundlauf():
    if _einkaufssperre.acquire(blocking=False):
        try:
            abgleichen()
        finally:
            _einkaufssperre.release()


def hintergrund_anstossen():
    threading.Thread(target=_hintergrundlauf, daemon=True).start()


# ------------------------------------------------ gesprochene Ergebnisse

def _aufzaehlung(namen):
    if len(namen) == 1:
        return namen[0]
    return ", ".join(namen[:-1]) + " und " + namen[-1]


def eintragen(posten, sender=None, ordner=None, eingangsordner_pfad=None,
              *, startansage=None):
    """Jeden Posten direkt versuchen und eine offene Übergabe absichern."""
    if not posten:
        return TEXT_LEER
    with _einkaufssperre:
        try:
            return _eintragen(posten, sender, ordner, eingangsordner_pfad, startansage)
        except (OSError, ValueError) as fehler:
            _log("lokale_liste grund=%s" % type(fehler).__name__, "error")
            return "Ich kann den Einkauf gerade nicht lokal absichern."


def _eintragen(posten, sender, ordner, eingangsordner_pfad, startansage):
    pfad = offene_liste_pfad(ordner)
    offen = _offene_laden(pfad)
    nach_id = {p["vorgangs_id"]: p for p in offen}
    neue = {}
    for eintrag in posten:
        kennung = eintrag.get("vorgangs_id") or _kennung()
        if not isinstance(kennung, str) or not _VORGANGS_ID.fullmatch(kennung):
            raise ValueError("Ungültige Vorgangs-ID")
        aktuell = nach_id.get(kennung)
        if aktuell is None:
            aktuell = {"vorgangs_id": kennung, "artikel": eintrag["artikel"],
                       "menge": eintrag.get("menge") or "",
                       "zeit": datetime.now(timezone.utc).isoformat()}
            if eintrag.get("markt"):
                aktuell["markt"] = eintrag["markt"]
            offen.append(aktuell)
            nach_id[kennung] = aktuell
        neue[kennung] = aktuell
    _offene_speichern(pfad, offen)

    eingang = None
    startende = None
    frist = FRIST
    if sender is None:
        eingang = eingangsordner_pfad or eingangsordner()
        if not hausgemacht_laeuft(eingang):
            if (sys.platform.startswith("linux")
                    and EINSTELLUNGEN.freigabe("hausgemacht_autostart")):
                eingang, startende = _warte_auf_eingang(
                    eingangsordner_pfad, startansage)
            else:
                frist = min(FRIST, DATEI_PROBEFRIST)

    ende = startende if startende is not None else time.monotonic() + frist
    antworten = []
    for kennung, aktuell in neue.items():
        artikel = aktuell["artikel"]
        _log("eingang aktion=eintragen id=%s" % kennung)
        antwort = _senden(aktuell, sender, eingang, ende, startende is not None)
        if startende is not None:
            startende = None
            if antwort is not None:
                ende = time.monotonic() + FRIST

        if _war_erfolgreich(antwort):
            markt = str(antwort.get("markt") or aktuell.get("markt") or "").strip()
            antworten.append("%s steht auf dem Einkaufszettel%s." % (
                artikel, " bei " + markt if markt else ""))
            _log("ergebnis id=%s status=eingetragen" % kennung)
        elif antwort is None or (
                isinstance(antwort, dict) and antwort.get("code") == "fehler_antwort"):
            antworten.append(TEXT_NICHT_DA.format(artikel=artikel))
            _log("ergebnis id=%s status=lokal_gemerkt" % kennung)
            continue
        else:
            code = antwort.get("code") if isinstance(antwort, dict) else None
            absage = "Ich kann %s nicht eintragen." % artikel
            if code == "fehler_absender":
                absage += " " + TEXT_ABSENDER
            elif code == "fehler_markt_unbekannt" and aktuell.get("markt"):
                absage += " Den Markt %s gibt es nicht." % aktuell["markt"]
            antworten.append(absage)
            _log("ergebnis id=%s status=abgelehnt" % kennung, "warning")
        try:
            offen = _offenen_entfernen(pfad, offen, aktuell, eingang)
        except OSError as fehler:
            _log("lokal_entfernen id=%s grund=%s"
                 % (kennung, type(fehler).__name__), "error")
            # Ein Fehler kann auch nach dem atomaren Austausch auftreten.
            offen = _offene_laden(pfad)
    abgleichen(sender, ordner, eingang or eingangsordner_pfad,
               auslassen=neue, frist=frist)
    return " ".join(antworten)


# ------------------------------------------------ echte Liste vorlesen

_ARTIKEL_FELDER = ("artikel", "name", "titel", "produkt", "bezeichnung")
_CONTAINER_FELDER = {"eintraege", "einträge", "posten", "artikel", "items",
                     "liste", "einkaufsliste", "einkaufszettel", "maerkte",
                     "märkte", "einkauf"}
_META_FELDER = {"version", "stand", "zeit", "aktualisiert", "id", "status"}


def _json_posten(knoten, markt="", ergebnis=None):
    """Bekannte Kotlin-/JSON-Formen lesen, ohne ein Format zu erfinden."""
    if ergebnis is None:
        ergebnis = []
    if isinstance(knoten, list):
        for element in knoten:
            if isinstance(element, str):
                if element.strip():
                    ergebnis.append({"artikel": element.strip(), "menge": "",
                                     "markt": markt})
                else:
                    raise ValueError("Leerer Artikelname")
            elif isinstance(element, dict) and element:
                _json_posten(element, markt, ergebnis)
            else:
                raise ValueError("Ungültiger Listeneintrag")
        return ergebnis
    if not isinstance(knoten, dict):
        raise ValueError("Ungültiges Listenformat")
    artikel_feld = next((f for f in _ARTIKEL_FELDER if f in knoten), None)
    eigener_markt = str(knoten.get("markt") or knoten.get("laden")
                        or knoten.get("geschaeft") or markt or "").strip()
    if artikel_feld and isinstance(knoten[artikel_feld], str):
        if not knoten[artikel_feld].strip():
            raise ValueError("Leerer Artikelname")
        if not knoten.get("erledigt") and not knoten.get("gekauft"):
            ergebnis.append({
                "artikel": knoten[artikel_feld].strip(),
                "menge": str(knoten.get("menge") or "").strip(),
                "markt": eigener_markt,
            })
        return ergebnis
    container = False
    for schluessel, wert in knoten.items():
        if schluessel in _META_FELDER or schluessel in {
                "menge", "markt", "laden", "geschaeft", "erledigt",
                "gekauft"}:
            continue
        if not isinstance(wert, (list, dict)):
            raise ValueError("Ungültiger Listencontainer")
        container = True
        naechster_markt = eigener_markt
        if schluessel not in _CONTAINER_FELDER and not eigener_markt:
            naechster_markt = schluessel
        _json_posten(wert, naechster_markt, ergebnis)
    if knoten and not container:
        raise ValueError("Liste enthält keine erkennbaren Einträge")
    return ergebnis


def liste_lesen(pfade=None):
    """``(posten, fehlertext)``; eine Lesestörung ist niemals „leer“."""
    for pfad in pfade if pfade is not None else listenpfade():
        try:
            with open(pfad, encoding="utf-8-sig") as datei:
                daten = json.load(datei)
            return _json_posten(daten), ""
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RecursionError):
            return [], TEXT_LISTE_FEHLER
    return [], TEXT_LISTE_FEHLER


def _posten_text(eintrag):
    return ("%s %s" % (eintrag.get("menge") or "",
                       eintrag.get("artikel") or "")).strip()


def _gruppen_text(posten):
    gruppen = {}
    for eintrag in posten:
        markt = (eintrag.get("markt") or "").strip()
        gruppen.setdefault(markt, []).append(_posten_text(eintrag))
    teile = []
    for markt in sorted(gruppen, key=lambda m: (not m, norm(m))):
        artikel = _aufzaehlung(gruppen[markt])
        teile.append(("bei %s: " % markt if markt else "ohne Markt: ")
                     + artikel)
    return "; ".join(teile)


def _offen_vorlesen(ordner):
    try:
        offen = _offene_laden(offene_liste_pfad(ordner))
    except (OSError, ValueError):
        return TEXT_OFFEN_FEHLER
    return ("Noch nicht in HAUSGEMACHT übertragen: " + _gruppen_text(offen) + "."
            if offen else "")


def vorlesen(sender=None, ordner=None, eingangsordner_pfad=None, pfade=None):
    """Die HAUSGEMACHT-Liste und offene lokale Artikel vorlesen."""
    with _einkaufssperre:
        abgleichen(sender, ordner, eingangsordner_pfad)
        zentral, lesefehler = liste_lesen(pfade)
        offen = _offen_vorlesen(ordner)
        haus_text = lesefehler
        if zentral:
            haus_text = "In HAUSGEMACHT, " + _gruppen_text(zentral) + "."
        antwort = " ".join(filter(None, (haus_text, offen))) or TEXT_LISTE_LEER
        return _mit_uebergabehinweis(antwort, ordner)


def _mit_uebergabehinweis(antwort, ordner):
    artikel = _uebergabehinweise.pop(offene_liste_pfad(ordner), [])
    if artikel:
        antwort += " Vorhin habe ich %s an HAUSGEMACHT übergeben." % _aufzaehlung(artikel)
    return antwort


def einkaufszettel_befehl(satz, sender=None, ordner=None,
                          eingangsordner_pfad=None, pfade=None, *,
                          startansage=None):
    """Jeden Einkaufssatz fest behandeln; andere Sätze mit ``None``."""
    if not ist_einkaufsbefehl(satz):
        return None
    aktion = einkaufsaktion(satz)
    if aktion == "vorlesen":
        return vorlesen(sender, ordner, eingangsordner_pfad, pfade)
    with _einkaufssperre:
        posten = lies(satz) if aktion == "eintragen" else []
        if posten:
            antwort = eintragen(posten, sender, ordner, eingangsordner_pfad,
                                startansage=startansage)
        else:
            abgleichen(sender, ordner, eingangsordner_pfad)
            if aktion == "offen":
                antwort = _offen_vorlesen(ordner) or TEXT_OFFEN_LEER
            else:
                antwort = TEXT_LOESCHEN if aktion == "entfernen" else TEXT_LEER
        return _mit_uebergabehinweis(antwort, ordner)
