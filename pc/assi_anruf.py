"""Assistenz - Anrufwunsch: Namen aufloesen, nachfragen, erst dann waehlen.

Anlass (17.10.2026): Der Benutzer sagte "ruf mein Handy an", verstanden
wurde "meine Haende", und die Assistenz antwortete "ich rufe Andrea
an" - ein geratener Name, und obendrein gelogen, weil Telefonieren
unter Linux noch nicht laeuft.

Darum gilt hier:

- Nur EXAKTE Treffer, nach Kleinschreibung und Umlaut-Normalisierung.
  Aehnlich klingende Namen werden nie geraten.
- Bezeichnungen wie "mein Handy" oder "meine Schwiegermutter" zeigen
  auf einen Kontaktnamen. "Handy" ist fest eingebaut, alles andere
  lernt die Assistenz im Gespraech und legt es in
  anrufbezeichnungen.json ab - nur Bezeichnung zu Kontaktname,
  keine Nummern.
- Vor dem Waehlen fragt sie "<Name> anrufen?" nur, wenn der Schalter
  "Vor dem Anrufen nachfragen" eingeschaltet ist (Vorgabe seit Block 375:
  aus; dann "Ich rufe an." und sofort waehlen). Mit Rueckfrage wird nur
  nach klarem Ja gewaehlt; leer oder unklar fragt einmal nach
  ("Bitte sag ja oder nein.") und gilt dann als Nein.
- Ist das Telefon nicht bereit, sagt sie nur "Das Telefon ist gerade
  nicht erreichbar." und tut nichts. Bereit heisst: Dienst laeuft und
  ist angemeldet (BEREITSCHAFT, vom Assistenten gesetzt; ohne ihn gilt
  nur, dass pjsua2 da ist).

Die Klasse AnrufDialog ist reine Logik ohne Qt: Sie bekommt den
gesprochenen Text und liefert zurueck, was gesagt und ob gewaehlt
wird. Die Oberflaeche (assi.py) spricht und waehlt.
"""

import json
import logging
import os
import re

import assi_einstellungen as E

_log = logging.getLogger("assistenz.anruf")

try:
    from assi_ohr import log as _hauptlog
except Exception:  # pragma: no cover
    _hauptlog = None


def log(text, art="info"):
    """Ins Log der Assistenz, ersatzweise ueber logging. Es werden
    nie Nummern oder Namen protokolliert."""
    try:
        if _hauptlog is not None:
            _hauptlog(text, art)
            return
    except Exception:
        pass
    _log.log(logging.ERROR if art == "error" else logging.INFO, text)


ORDNER = os.path.dirname(os.path.abspath(__file__))
DATEI = os.path.join(ORDNER, "anrufbezeichnungen.json")

# Fest eingebaut: mein Handy ist der Telefonbucheintrag "Handy".
FESTE_BEZEICHNUNGEN = {"handy": "Handy", "mobiltelefon": "Handy",
                       "mobile": "Handy", "smartphone": "Handy",
                       "mobiltelefon handy": "Handy"}

MELDUNG_NICHT_BEREIT = "Das Telefon ist gerade nicht erreichbar."

# PATCH-MARKE: telefon-linux-17-oktober
NICHT_GEFUNDEN = "Ich finde diesen Namen nicht im Telefonbuch."

# Wird vom Assistenten gesetzt (assi.Lisa): Funktion ohne Argumente, die
# sagt, ob der Telefondienst angemeldet ist. Eine einzige Entscheidung
# fuer Sprachbefehl, Werkzeug und Notruf.
BEREITSCHAFT = None

_BESITZ = ("meine", "meiner", "meinen", "meinem", "mein", "meines")
_ARTIKEL = ("die", "den", "der", "das", "dem", "einen", "eine")
_FUELL = ("mal", "bitte", "doch", "kurz")
_JA = ("ja", "jawohl", "klar", "okay", "ok", "genau", "gerne",
       "richtig", "stimmt", "mach", "mache", "los", "jo", "jep")
# "doch" steht nicht mehr hier: "ja doch" ist ein Ja.
_NEIN = ("nein", "nee", "nicht", "stopp", "stop", "abbrechen",
         "halt", "lass", "niemals")


def normal(text):
    """Klein, Umlaute aufgeloest, nur Buchstaben und Ziffern."""
    t = (text or "").strip().lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"),
                     ("ß", "ss")):
        t = t.replace(alt, neu)
    return " ".join(re.findall(r"[a-z0-9]+", t))


# Alle Formen des Verbs, auch wie die Spracherkennung sie schreibt
# ("ruft mein Handy an" statt "ruf mein Handy an").
_VERB = (r"(?:ruf|rufe|ruft|rufen|rufst|waehl|waehle|waehlt|waehlen|"
         r"telefonier\w*)")
_ANRUF = r"anruf(?:e|en|st|t)?"
_ART_WORTE = {"handy": "mobil", "mobiltelefon": "mobil", "mobil": "mobil",
              "festnetz": "festnetz", "zuhause": "festnetz",
              "arbeit": "arbeit", "buero": "arbeit"}


def _art_abtrennen(t, wortlaut):
    """Trennt 'auf dem Handy', 'mobil', 'zuhause' ... vom Satz ab.
    Gibt (Satz ohne Angabe, art oder '') zurueck. Das einfache 'mein
    Handy' bleibt Teil des Ziels."""
    art = ""
    treffer = re.search(
        r"\s+(?:auf|ueber|per|am|im)\s+(?:dem |der |das |den )?"
        r"(handy|mobiltelefon|mobil|festnetz|zuhause|arbeit|buero)\b",
        t)
    if treffer:
        art = _ART_WORTE[treffer.group(1)]
    else:
        treffer = re.search(r"\s+(mobil|festnetz|zuhause|arbeit)\b"
                            r"(?=\s+an\w*$|$)", t)
        if treffer:
            art = _ART_WORTE[treffer.group(1)]
    if treffer:
        davor = t[:treffer.start()].split()
        entfernt = treffer.group().split()
        del wortlaut[len(davor):len(davor) + len(entfernt)]
        t = (t[:treffer.start()] + t[treffer.end():]).strip()
    return t, art


def wunsch_aus_satz(text):
    """Ziel und Art eines Anrufwunsches: ('mein handy', '') aus 'Ruf
    mein Handy an', ('erika', 'mobil') aus 'Ruf Erika auf dem
    Handy an'. Ziel leer, wenn keines herauszulesen ist. 'mich' und
    'mir' bedeuten 'mein handy'."""
    ziel, art, _ = _wunsch_mit_wortlaut(text)
    return ziel, art


def _wunsch_mit_wortlaut(text):
    text = E.ohne_weckwort(text)
    t = normal(text)
    # Dieselben Wortgrenzen wie in normal(), mit originalen Umlauten
    # und originaler Großschreibung für die gesprochenen Rückfragen.
    wortlaut = re.findall(r"[a-zA-Z0-9äöüßÄÖÜẞK]*İ|"
                          r"[a-zA-Z0-9äöüßÄÖÜẞK]+", text or "")
    # Hoeflichkeits- und Wunschvorspann weg: "ich moechte dass du
    # Erika anrufst" -> "Erika anrufst".
    ohne_vorspann = re.sub(r"^(?:ich (?:moechte|will|haette gern|wuerde gern)"
               r"(?: gern)? (?:dass )?du |"
               r"(?:kannst|koenntest|wuerdest) du |bitte )+", "", t)
    erster = len(t[:len(t) - len(ohne_vorspann)].split())
    t = re.sub(r"\s+(?:bitte|mal)$", "", ohne_vorspann)
    wortlaut = wortlaut[erster:erster + len(t.split())]
    t, art = _art_abtrennen(t, wortlaut)
    ziel = ""
    treffer = re.match(r"^(?P<ziel>.+?)\s+%s$" % _ANRUF, t)
    if treffer:
        ziel = treffer.group("ziel")
    else:
        treffer = re.match(
            r"^(?:ich (?:moechte|will|wuerde gern|moechte gern) "
            r"(?:dass )?(?:du )?)?"
            r"(?:%s|kannst du|kannst du mal)\s+(?P<ziel>.+?)"
            r"(?:\s+an\w*)?$" % _VERB, t)
        if treffer:
            ziel = treffer.group("ziel")
        else:
            treffer = re.match(r"^%s\s+(?P<ziel>.+)$" % _ANRUF, t)
            if treffer:
                ziel = treffer.group("ziel")
    erster = len(t[:treffer.start("ziel")].split()) if treffer else 0
    zielwoerter = ziel.split()
    stellen = [i for i, w in enumerate(zielwoerter) if w not in _FUELL]
    if stellen and zielwoerter[stellen[0]] == "sie":
        stellen = stellen[1:]              # "rufen Sie mein Handy an"
    ziel = " ".join(zielwoerter[i] for i in stellen)
    # "ruf an" allein hat kein Ziel.
    if ziel in ("an", "anruf", "mal", ""):
        return "", art, ""
    if ziel in ("mich", "mir", "ich"):
        ziel = "mein handy"
        return ziel, art, "mein Handy"
    return ziel, art, " ".join(wortlaut[erster + i] for i in stellen)


def ziel_aus_satz(text):
    """Das Ziel eines Anrufwunsches, etwa 'mein handy' aus
    'Ruf mein Handy an.' Leer, wenn keines herauszulesen ist."""
    return wunsch_aus_satz(text)[0]


_BEHAUPTUNG = re.compile(
    r"\bich (?:ruf|rufe|rufen|waehl|waehle|telefonier\w*)\b"
    r"(?:\s+\w+){0,5}\s+(?:an|zurueck)\b"
    r"|\bich habe (?:\w+\s+){0,3}(?:an|zurueck)?gerufen\b"
    r"|\bich habe (?:\w+\s+){0,3}(?:angerufen|gewaehlt)\b")


def behauptet_anruf(satz):
    """Wahr, wenn ein Satz so klingt, als wuerde gleich gewaehlt:
    'Okay, ich rufe mein Handy an.' Nicht bei 'ich rufe die
    Nachrichten ab'. Dient als Sperre fuer Saetze des Sprachmodells,
    die einen Anruf nur behaupten."""
    return bool(_BEHAUPTUNG.search(normal(satz)))


def ist_anrufwunsch(text):
    """Wahr bei Saetzen wie 'ruf mein Handy an', 'Erika
    anrufen', 'waehle Erika'. Nicht bei 'wer hat angerufen'."""
    t = normal(text)
    if not t or "angerufen" in t or "anrufliste" in t \
            or "anrufbeantworter" in t:
        return False
    if not re.search(r"\b(?:%s|%s)\b" % (_VERB, _ANRUF), t):
        return False
    return bool(ziel_aus_satz(text))


def _bezeichnung_und_name(ziel):
    """Zerlegt 'mein handy' in (True, 'handy'); 'erika' in
    (False, 'erika')."""
    woerter = normal(ziel).split()
    besitz = False
    if woerter and woerter[0] in _BESITZ:
        besitz = True
        woerter = woerter[1:]
    elif woerter and woerter[0] in _ARTIKEL:
        woerter = woerter[1:]
    return besitz, " ".join(woerter)


# ---------------------------------------------------- Ablage

def lade_bezeichnungen(datei=None):
    pfad = datei or DATEI
    try:
        with open(pfad, "r", encoding="utf-8") as f:
            daten = json.load(f)
        roh = daten.get("bezeichnungen") or {}
        return {normal(k): str(v) for k, v in roh.items()
                if normal(k) and str(v).strip()}
    except FileNotFoundError:
        return {}
    except Exception as fehler:
        log("Anrufbezeichnungen lesen: %s" % fehler, "error")
        return {}


def speichere_bezeichnung(bezeichnung, kontaktname, datei=None):
    """Legt Bezeichnung -> Kontaktname dauerhaft ab. Gibt True bei
    Erfolg zurueck."""
    pfad = datei or DATEI
    alle = lade_bezeichnungen(pfad)
    alle[normal(bezeichnung)] = kontaktname
    try:
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump({"bezeichnungen": alle}, f, ensure_ascii=False,
                      indent=2, sort_keys=True)
        return True
    except Exception as fehler:
        log("Anrufbezeichnungen schreiben: %s" % fehler, "error")
        return False


# ---------------------------------------------------- Suche

def exakt_im_telefonbuch(name, eintraege):
    """Eintraege, deren Name nach Normalisierung genau passt."""
    gesucht = normal(name)
    if not gesucht:
        return []
    return [e for e in eintraege if normal(e.get("name")) == gesucht]


def _eintraege_standard():
    import assi_telefonbuch as BUCH
    return BUCH.laden().get("eintraege") or []


def _rollen_standard():
    """Beziehung -> Name aus assi_kontakte (falls dort etwas steht)."""
    try:
        import assi_kontakte as K
        return {normal(k.get("beziehung")): k.get("name")
                for k in K.alle()
                if normal(k.get("beziehung")) and k.get("name")}
    except Exception as fehler:
        log("Kontakte fuer Anruf: %s" % fehler, "warning")
        return {}


def pjsua2_da():
    """Gibt es pjsua2 fuer den Dienst? Unter Windows bleibt es beim
    bisherigen Verhalten (der Dienst meldet Fehler selbst)."""
    try:
        import assi_plattform as P
        if not P.laeuft_unter_linux():
            return True
    except Exception:
        return True
    import importlib.util
    try:
        return importlib.util.find_spec("pjsua2") is not None
    except Exception:
        return False


def telefon_bereit_standard():
    """Kann jetzt telefoniert werden? Mit gesetzter BEREITSCHAFT zaehlt
    deren Antwort (Dienst angemeldet), sonst nur pjsua2.

    Alter Text: Kann auf diesem System ueberhaupt telefoniert werden?
    Unter Windows bleibt es beim bisherigen Verhalten (der Dienst
    meldet Fehler selbst). Unter Linux braucht der SIP-Dienst
    pjsua2."""
    if BEREITSCHAFT is not None:
        try:
            return bool(BEREITSCHAFT())
        except Exception as fehler:
            log("Bereitschaft: %s" % type(fehler).__name__, "warning")
            return False
    return pjsua2_da()


def nachfragen_standard():
    try:
        import assi_einstellungen as E
        return E.anruf_nachfragen()
    except Exception:
        return False


def antwort_art(text):
    """"ja", "nein" oder "unklar" fuer die Antwort auf eine Rueckfrage.
    Satzzeichen und Gross-/Kleinschreibung zaehlen nicht ("Ja." ist ja);
    ein Nein-Wort im Satz gewinnt immer; leer oder fremd ist unklar."""
    woerter = normal(text).split()
    if not woerter:
        return "unklar"
    if any(w in _NEIN for w in woerter):
        return "nein"
    if woerter[0] in _JA:
        return "ja"
    return "unklar"


def _art_normal(art):
    """mobil, festnetz oder arbeit (zuhause = festnetz); sonst leer."""
    t = normal(art)
    return _ART_WORTE.get(t, t if t in ("mobil", "festnetz",
                                        "arbeit") else "")


def _eigene_namen_standard():
    """Die Namen, die des Benutzers eigenes Handy meinen: der Nutzername aus
    den Einstellungen sowie mich, mir, ich."""
    namen = {"mich", "mir", "ich"}
    try:
        import assi_einstellungen as E
        name = normal(E.lade_einstellungen().get("nutzer"))
        if name:
            namen.add(name)
    except Exception as fehler:
        log("Nutzername: %s" % type(fehler).__name__, "warning")
    return namen


def klares_ja(text):
    """Wahr nur bei einem klaren Ja (erstes Wort ja/klar/okay ...
    und kein Nein-Wort im Satz). Alles andere gilt als Nein."""
    return antwort_art(text) == "ja"


class Antwort:
    """Was die Oberflaeche tun soll: sprich (Text oder leer) und
    waehlen (None oder (name, nummer))."""

    def __init__(self, sprich="", waehlen=None):
        self.sprich = sprich
        self.waehlen = waehlen

    def __repr__(self):  # nie Nummern ausgeben
        return "Antwort(sprich=%r, waehlen=%s)" % (
            self.sprich, "ja" if self.waehlen else "nein")


class AnrufDialog:
    """Ein Anrufwunsch von der Aeusserung bis zum Waehlen."""

    MAX_NACHFRAGEN = 2

    def __init__(self, bereit=None, nachfragen=None, eintraege=None,
                 rollen=None, bezeichnungen_datei=None, eigene=None):
        self._bereit = bereit or telefon_bereit_standard
        self._nachfragen = nachfragen or nachfragen_standard
        self._eintraege = eintraege or _eintraege_standard
        self._rollen = rollen or _rollen_standard
        self._datei = bezeichnungen_datei
        # des Benutzers eigener Name (aus den Einstellungen, nie im Code):
        # "ruf der Benutzer an" bedeutet "mein Handy".
        self._eigene = eigene or _eigene_namen_standard
        self.zustand = None      # None, "wer", "art", "ja"
        self._bez = ""
        self._bez_wortlaut = ""
        self._eintrag = None
        self._versuche = 0
        self._art = ""

    @property
    def offen(self):
        return self.zustand is not None

    def abbrechen(self, sprechen=True):
        war_offen = self.offen
        self._zuruecksetzen()
        if war_offen and sprechen:
            return Antwort("Gut, ich rufe nicht an.")
        return Antwort()

    def _zuruecksetzen(self):
        self.zustand = None
        self._bez = ""
        self._bez_wortlaut = ""
        self._eintrag = None
        self._versuche = 0
        self._art = ""

    # ------------------------------------------------ Anfang

    def starten(self, satz_oder_ziel, ist_ziel=False, art=""):
        self._zuruecksetzen()
        if not self._bereit():
            return Antwort(MELDUNG_NICHT_BEREIT)
        if ist_ziel:
            ziel, art_im_ziel, wortlaut = _wunsch_mit_wortlaut(
                "ruf %s an" % (satz_oder_ziel or ""))
            ziel = ziel or ""
            art = art or art_im_ziel
        else:
            ziel, art_im_satz, wortlaut = _wunsch_mit_wortlaut(satz_oder_ziel)
            art = art or art_im_satz
        self._art = _art_normal(art)
        if not ziel:
            return Antwort("Wen soll ich anrufen?")
        besitz, kern = _bezeichnung_und_name(ziel)
        if kern != ziel:
            wortlaut = wortlaut.partition(" ")[2]
        if not kern:
            return Antwort("Wen soll ich anrufen?")
        # des Benutzers eigener Name und "mich" sind sein Handy.
        if kern in self._eigene():
            besitz, kern = False, "handy"

        # Eine genannte Rufnummer geht direkt in die Rueckfrage.
        ziffern = re.sub(r"\D", "", ziel)
        if len(ziffern) >= 3 and not re.search(r"[a-z]", normal(ziel)):
            self._eintrag = {"name": "",
                             "nummern": [{"nummer": ziffern}]}
            return self._bestaetigen("diese Nummer")

        eintraege = self._eintraege()

        # 1. Bezeichnung: fest, gelernt oder Rolle in den Kontakten.
        name = self._name_zu_bezeichnung(kern)
        if name:
            return self._eintrag_pruefen(
                exakt_im_telefonbuch(name, eintraege), name)

        # 2. Genauer Name im Telefonbuch.
        treffer = exakt_im_telefonbuch(kern, eintraege)
        if treffer:
            return self._eintrag_pruefen(treffer, wortlaut)

        # 3. Unbekannt. Mit Besitzwort ist es eine Bezeichnung: lernen.
        if besitz:
            self.zustand = "wer"
            self._bez = kern
            self._bez_wortlaut = wortlaut
            return Antwort("%s kenne ich nicht. Wer ist das?"
                           % (wortlaut[:1].upper() + wortlaut[1:]))
        return Antwort(NICHT_GEFUNDEN)

    def _name_zu_bezeichnung(self, kern):
        gelernt = lade_bezeichnungen(self._datei)
        if kern in gelernt:
            return gelernt[kern]
        if kern in FESTE_BEZEICHNUNGEN:
            return FESTE_BEZEICHNUNGEN[kern]
        rollen = self._rollen()
        return rollen.get(kern)

    def starten_mit_nummer(self, name, nummer):
        """Anruf an einen schon ausgewaehlten Kontakt (Antippen,
        Rueckrufkachel, Rueckruf-Werkzeug): gleiche Pruefung wie beim
        Sprachbefehl - Bereitschaft, dann Rueckfrage, dann erst
        Waehlen."""
        self._zuruecksetzen()
        if not self._bereit():
            return Antwort(MELDUNG_NICHT_BEREIT)
        ziffern = re.sub(r"[^\d*#+]", "", str(nummer or ""))
        if not ziffern:
            return Antwort("Da ist keine brauchbare Nummer hinterlegt.")
        self._eintrag = {"name": name or "",
                         "nummern": [{"nummer": ziffern}]}
        return self._bestaetigen(name or "diese Nummer")

    def _eintrag_pruefen(self, treffer, gesucht):
        if not treffer:
            return Antwort(NICHT_GEFUNDEN)
        if len(treffer) > 1:
            anzeige = str(gesucht)
            return Antwort("%s gibt es mehrfach. Das ist mir zu "
                           "unklar." % (anzeige[:1].upper() + anzeige[1:]))
        eintrag = treffer[0]
        nummern = [n for n in (eintrag.get("nummern") or [])
                   if (n.get("nummer") or "").strip()]
        if not nummern:
            return Antwort("Bei %s ist keine Nummer hinterlegt."
                           % (eintrag.get("name") or gesucht))
        self._eintrag = dict(eintrag, nummern=nummern)
        if len(nummern) > 1 and getattr(self, "_art", ""):
            # Die Art ist schon gesagt (auf dem Handy, mobil ...): keine
            # Rueckfrage, wenn genau eine Nummer passt.
            try:
                import assi_telefonbuch as BUCH
                gewaehlt = BUCH.nummer_waehlen(nummern, self._art)
            except Exception as fehler:
                log("Nummernart: %s" % type(fehler).__name__, "warning")
                gewaehlt = None
            if gewaehlt is not None:
                self._eintrag = dict(eintrag, nummern=[gewaehlt])
                return self._bestaetigen(eintrag.get("name"))
        if len(nummern) > 1:
            self.zustand = "art"
            self._versuche = 0
            return Antwort("%s hat mehrere Nummern. Mobil, "
                           "Festnetz oder Arbeit?"
                           % (eintrag.get("name") or "Der Kontakt"))
        return self._bestaetigen(eintrag.get("name"))

    def _bestaetigen(self, anzeige):
        nummer = self._eintrag["nummern"][0]["nummer"]
        name = self._eintrag.get("name") or ""
        if not self._nachfragen():
            self._zuruecksetzen()
            return Antwort("", (name, nummer))
        self._eintrag = dict(self._eintrag,
                             nummern=[{"nummer": nummer}])
        self.zustand = "ja"
        return Antwort("%s anrufen?" % anzeige)

    # ------------------------------------------------ Antworten

    def antwort(self, text):
        """Die Aeusserung auf eine Rueckfrage."""
        zustand = self.zustand
        if zustand == "wer":
            return self._antwort_wer(text)
        if zustand == "art":
            return self._antwort_art(text)
        if zustand == "ja":
            return self._antwort_ja(text)
        return Antwort()

    def _antwort_ja(self, text):
        art = antwort_art(text)
        # Nur das Ergebnis ins Log, nie der erkannte Text.
        log("Antwort auf die Rueckfrage: %s" % art)
        if art == "ja":
            nummer = self._eintrag["nummern"][0]["nummer"]
            name = self._eintrag.get("name") or ""
            self._zuruecksetzen()
            return Antwort("", (name, nummer))
        if art == "unklar":
            # Einmal nachfragen, dann gilt es als Nein - nie als Ja.
            self._versuche += 1
            if self._versuche < 2:
                return Antwort("Bitte sag ja oder nein.")
        self._zuruecksetzen()
        return Antwort("Gut, ich rufe nicht an.")

    def _antwort_art(self, text):
        try:
            import assi_telefonbuch as BUCH
            gewaehlt = BUCH.nummer_waehlen(
                self._eintrag["nummern"], normal(text))
        except Exception as fehler:
            log("Nummernart: %s" % fehler, "warning")
            gewaehlt = None
        if gewaehlt is None:
            self._versuche += 1
            if self._versuche >= self.MAX_NACHFRAGEN:
                self._zuruecksetzen()
                return Antwort("Dann rufe ich nicht an.")
            return Antwort("Das habe ich nicht verstanden. Mobil, "
                           "Festnetz oder Arbeit?")
        self._eintrag = dict(self._eintrag, nummern=[gewaehlt])
        return self._bestaetigen(self._eintrag.get("name"))

    def _antwort_wer(self, text):
        t = normal(text)
        # "meine schwiegermutter ist erika" -> erika
        if " ist " in " %s " % t:
            t = (" %s " % t).split(" ist ", 1)[1].strip()
        woerter = [w for w in t.split()
                   if w not in _BESITZ + _ARTIKEL + _FUELL]
        name = " ".join(woerter)
        treffer = exakt_im_telefonbuch(name, self._eintraege())
        if len(treffer) == 1:
            echter = treffer[0].get("name")
            speichere_bezeichnung(self._bez, echter, self._datei)
            log("Anrufbezeichnung gelernt.")
            bez = self._bez_wortlaut
            antwort = self._eintrag_pruefen(treffer, name)
            if antwort.sprich or antwort.waehlen:
                antwort.sprich = ("Gut, %s ist %s. %s"
                                  % (bez, echter, antwort.sprich)
                                  ).strip()
            return antwort
        self._versuche += 1
        if self._versuche >= self.MAX_NACHFRAGEN:
            self._zuruecksetzen()
            return Antwort("Den finde ich nicht. Dann rufe ich "
                           "nicht an.")
        if len(treffer) > 1:
            return Antwort("Den gibt es mehrfach. Sag es bitte "
                           "genauer.")
        return Antwort("Den Namen finde ich nicht im Telefonbuch. "
                       "Wer ist das?")
