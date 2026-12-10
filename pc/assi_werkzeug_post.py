# PATCH-MARKE post-ansage
"""Assistenz - die Werkzeuge fuer das Postfach.

Vier Werkzeuge: post_lesen, post_vorlesen, post_antworten,
post_abschicken.

WARUM DER VERSAND GETRENNT IST

Ein Sprachmodell, das formulieren und versenden in einem Zug
darf, versendet frueher oder spaeter etwas, das der Benutzer nie
gehoert hat. Eine abgeschickte Nachricht holt niemand zurueck,
und er kann nicht nachlesen, was rausgegangen ist.

Deshalb legt post_antworten nur einen Entwurf an und gibt ihn
zurueck. Versendet wird erst ueber post_abschicken, und das
darf das Modell nur rufen, wenn der Benutzer es ausdruecklich sagt.

WARUM DER INHALT VON DER BENUTZER KOMMT

Das Modell formuliert nur aus, was der Benutzer nennt. Es denkt sich
keine Antwort aus der eingegangenen Mail heraus aus - sonst
stehen Zusagen in seinem Namen, die er nie gemacht hat.

DIE NUMMERN

Wie bei Timern und Rueckrufen: Nummer eins ist die neueste.
Der Benutzer hoert die Nummer, nicht die Kennung des Servers.
"""

import re

import assi_mail as POST
import assi_werkzeuge as WERKZEUGE

from assi_ohr import log


# Die zuletzt gezeigte Liste. Das Modell bekommt Nummern, der
# Server will Kennungen - hier stehen sie nebeneinander.
_GEZEIGT = []

# Die zuletzt vorgelesene Nachricht. Darauf bezieht sich
# "antworte ihm", ohne dass der Benutzer die Nummer wiederholt.
_LETZTE = None

# Der offene Entwurf. Nur einer auf einmal: Wer zwei Entwuerfe
# nebeneinander haelt, verschickt irgendwann den falschen.
_ENTWURF = None


def _adresse(von):
    """Holt die Mailadresse aus einem Absenderfeld heraus.

    Dort steht meist Vorname Nachname <name@haus.de>. Zum
    Antworten zaehlt nur der Teil in den spitzen Klammern.
    """
    text = str(von or "")
    treffer = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    return treffer.group(0) if treffer else ""


def _name(von):
    """Der Klarname ohne Adresse, zum Vorlesen."""
    text = str(von or "").strip()
    kurz = re.sub(r"<[^>]*>", "", text).strip().strip('"').strip()
    return kurz or _adresse(von) or "unbekannter Absender"


def _kuerzen(text, zeichen=1500):
    """Lange Mails werden gekuerzt an das Modell gegeben.

    Ein Newsletter mit vierzigtausend Zeichen kostet sonst bei
    jeder Frage Geld und Zeit, ohne dass mehr dabei herauskommt.
    """
    sauber = re.sub(r"\n{3,}", "\n\n", str(text or "").strip())
    if len(sauber) <= zeichen:
        return sauber, False
    return sauber[:zeichen].rstrip(), True


# ----------------------------------------------------------------
# Lesen
# ----------------------------------------------------------------

def _lesen(eingabe):
    global _GEZEIGT

    if not POST.eingerichtet():
        return {"daten": {"eingerichtet": False,
                          "hinweis": ("Es ist kein Postfach "
                                      "hinterlegt. Sag ihm, dass er "
                                      "es in den Einstellungen unter "
                                      "Postfach eintragen kann.")},
                "anzeige": None}

    # PATCH-MARKE post-werkzeug-konto
    nur_neue = eingabe.get("nur_ungelesene")
    nur_neue = True if nur_neue is None else bool(nur_neue)

    try:
        hoechstens = int(eingabe.get("hoechstens") or 10)
    except Exception:
        hoechstens = 10
    hoechstens = max(1, min(hoechstens, 25))

    gewuenscht = (eingabe.get("postfach") or "").strip()

    alle = [k["name"] for k in POST.konten()
            if k.get("aktiv", True)]

    if gewuenscht:
        passend = [n for n in alle
                   if n.lower() == gewuenscht.lower()]
        if not passend:
            return {"daten": {"fehler": "unbekanntes Postfach",
                              "vorhanden": alle,
                              "hinweis": ("Ein Postfach mit diesem "
                                          "Namen gibt es nicht. "
                                          "Nenne ihm die "
                                          "vorhandenen.")},
                    "anzeige": None}
        gefragt = passend
    else:
        gefragt = alle

    eintraege = []
    verteilung = {}
    fehler = []

    for name in gefragt:
        POST.abgleichen(name=name)
        teil, wams = POST.liste(nur_ungelesen=nur_neue,
                                hoechstens=hoechstens, name=name)
        if wams:
            fehler.append("%s: %s" % (name, wams))
            continue
        teil = list(teil or [])
        verteilung[name] = len(teil)
        eintraege.extend(teil)

    if fehler and not eintraege:
        return {"daten": {"fehler": "; ".join(fehler),
                          "hinweis": ("Sag ihm den Fehler in eigenen "
                                      "Worten. Erfinde keine "
                                      "Nachrichten.")},
                "anzeige": None}

    # Neueste zuerst, ueber alle Postfaecher hinweg.
    try:
        eintraege.sort(key=lambda e: e.get("wann") or 0,
                       reverse=True)
    except Exception:
        pass

    _GEZEIGT = eintraege

    if not _GEZEIGT:
        return {"daten": {"anzahl": 0,
                          "nur_ungelesene": nur_neue,
                          "hinweis": ("Das Postfach ist leer. Sag das "
                                      "kurz, ohne Aufzaehlung.")},
                "anzeige": None}

    liste = []
    for stelle, eintrag in enumerate(_GEZEIGT, start=1):
        liste.append({
            "nummer": stelle,
            "von": _name(eintrag.get("von")),
            "betreff": eintrag.get("betreff") or "ohne Betreff",
            "ungelesen": bool(eintrag.get("ungelesen", True)),
            "postfach": eintrag.get("konto") or "",
        })

    return {"daten": {"anzahl": len(liste),
                      "nur_ungelesene": nur_neue,
                      "verteilung": verteilung,
                      "abgefragt": gefragt,
                      "nachrichten": liste,
                      "hinweis": ("Nenne Absender und Betreff, nicht "
                                  "die Adresse. Nummer eins ist die "
                                  "neueste. Bei mehr als fuenf sag "
                                  "erst die Anzahl, dann die "
                                  "wichtigsten - nicht alle "
                                  "herunterbeten.\n"
                                  "Wurden mehrere Postfaecher "
                                  "abgefragt, nenne zuerst die "
                                  "Verteilung, etwa bei netcologne "
                                  "neun und bei webseite drei. "
                                  "der Benutzer haelt sie bewusst "
                                  "getrennt.")},
            "anzeige": ("postfach", liste)}


WERKZEUGE.anmelden(
    "post_lesen",
    ("Sieht nach, welche Nachrichten im Postfach liegen, und gibt "
     "Absender und Betreff zurueck - nicht den Text. Benutze das, "
     "wenn der Benutzer nach seiner Post fragt, nach neuen Mails, oder "
     "wissen will, ob jemand geschrieben hat.\n"
     "Die Nachrichten sind durchnummeriert, Nummer eins ist die "
     "neueste. Diese Nummern brauchst du fuer post_vorlesen."),
    {
        "type": "object",
        "properties": {
            "nur_ungelesene": {
                "type": "boolean",
                "description": ("Wahr fuer die ungelesenen, falsch "
                                "fuer alle. Vorgabe ist wahr."),
            },
            "hoechstens": {
                "type": "integer",
                "description": ("Wie viele Nachrichten hoechstens. "
                                "Das ist eine Anzahl, keine "
                                "Nummer: 5 bedeutet die fuenf "
                                "neuesten. Vorgabe 10, mehr als 25 "
                                "geht nicht. Bei mehreren "
                                "Postfaechern gilt sie je "
                                "Postfach."),
            },
            "postfach": {
                "type": "string",
                "description": ("Der Name eines einzelnen "
                                "Postfachs, wenn der Benutzer eines "
                                "nennt - etwa was liegt bei der "
                                "Webseite. Weglassen, wenn er "
                                "allgemein nach seiner Post "
                                "fragt; dann werden alle "
                                "abgefragt."),
            },
        },
    },
    _lesen)


# ----------------------------------------------------------------
# Vorlesen
# ----------------------------------------------------------------

def _vorlesen(eingabe):
    global _LETZTE

    if not _GEZEIGT:
        return {"daten": {"fehler": "keine Liste",
                          "hinweis": ("Du weisst noch nicht, welche "
                                      "Nachrichten da sind. Rufe "
                                      "erst post_lesen.")},
                "anzeige": None}

    try:
        nummer = int(eingabe.get("nummer") or 0)
    except Exception:
        nummer = 0

    if nummer < 1 or nummer > len(_GEZEIGT):
        return {"daten": {"fehler": "Nummer gibt es nicht",
                          "vorhanden": len(_GEZEIGT),
                          "hinweis": ("Frag nach, welche er meint. "
                                      "Rate nicht.")},
                "anzeige": None}

    eintrag = _GEZEIGT[nummer - 1]
    # Das Konto steht an der Nachricht. Die Kennung allein ist
    # mehrdeutig - zwei Postfaecher koennen dieselbe haben.
    inhalt, fehler = POST.text(eintrag.get("kennung"),
                               name=eintrag.get("konto") or None)

    if fehler:
        return {"daten": {"fehler": fehler,
                          "hinweis": ("Sag ihm, dass du die Nachricht "
                                      "nicht oeffnen konntest. Erfinde "
                                      "keinen Inhalt.")},
                "anzeige": None}

    _LETZTE = eintrag

    text, gekuerzt = _kuerzen(inhalt)

    return {"daten": {"nummer": nummer,
                      "von": _name(eintrag.get("von")),
                      "betreff": eintrag.get("betreff")
                                 or "ohne Betreff",
                      "text": text,
                      "gekuerzt": gekuerzt,
                      "hinweis": ("Lies den Inhalt vor. Bei einer "
                                  "langen Mail fasse zusammen, was "
                                  "verlangt wird und bis wann, und "
                                  "biete an, den Rest vorzulesen. "
                                  "Wurde gekuerzt, sag das dazu.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "post_vorlesen",
    ("Holt den Text einer einzelnen Nachricht, damit du ihn "
     "vorlesen oder zusammenfassen kannst. Die Nummer stammt aus "
     "post_lesen; rufe das zuerst, wenn du noch keine Liste hast.\n"
     "Auf die zuletzt so geoeffnete Nachricht bezieht sich "
     "danach post_antworten."),
    {
        "type": "object",
        "properties": {
            "nummer": {
                "type": "integer",
                "description": ("Die Nummer aus der Liste. Eins ist "
                                "die neueste."),
            },
        },
        "required": ["nummer"],
    },
    _vorlesen)


# ----------------------------------------------------------------
# Antworten - der Entwurf
# ----------------------------------------------------------------

def _antworten(eingabe):
    global _ENTWURF

    nummer = eingabe.get("nummer")
    eintrag = None

    if nummer:
        try:
            stelle = int(nummer)
        except Exception:
            stelle = 0
        if 1 <= stelle <= len(_GEZEIGT):
            eintrag = _GEZEIGT[stelle - 1]
    else:
        eintrag = _LETZTE

    if eintrag is None:
        return {"daten": {"fehler": "unklar, worauf",
                          "hinweis": ("Es ist nicht klar, welche "
                                      "Nachricht er meint. Frag nach, "
                                      "statt zu raten.")},
                "anzeige": None}

    # PATCH-MARKE post-ziel
    # Erst der Kopf der Nachricht, denn in der Liste steht oft
    # nur der Anzeigename. Dann erst der Notnagel.
    adresse, name = POST.absender(
        eintrag.get("kennung"),
        name=eintrag.get("konto") or None)
    if not adresse:
        adresse = _adresse(eintrag.get("von"))
    if name:
        eintrag = dict(eintrag)
        eintrag["von"] = name

    if not adresse:
        return {"daten": {"fehler": "keine Absenderadresse",
                          "hinweis": ("Zu dieser Nachricht steht "
                                      "keine Adresse im Kopf. Sag "
                                      "ihm das und frag, an welche "
                                      "Adresse die Antwort gehen "
                                      "soll.\n"
                                      "Nimm KEINE Adresse aus dem "
                                      "Telefonbuch, aus deinem "
                                      "Gedaechtnis oder aus dem "
                                      "bisherigen Gespraech. "
                                      "Dieselbe Person hat oft "
                                      "mehrere Postfaecher, und "
                                      "der Benutzer hoert einen Namen und "
                                      "keine Adresse - eine Antwort "
                                      "an das falsche Postfach "
                                      "faellt ihm nie auf.")},
                "anzeige": None}

    text = (eingabe.get("text") or "").strip()
    if not text:
        return {"daten": {"fehler": "kein Text",
                          "hinweis": ("Frag ihn, was in der Antwort "
                                      "stehen soll. Denk dir nichts "
                                      "aus.")},
                "anzeige": None}

    alt = str(eintrag.get("betreff") or "").strip()
    betreff = alt if alt.lower().startswith("re:") else ("Re: " + alt
                                                         if alt
                                                         else "Antwort")

    _ENTWURF = {"an": adresse,
                "name": _name(eintrag.get("von")),
                "betreff": betreff,
                "text": text}

    return {"daten": {"entwurf": {"an": adresse,
                                  "name": _name(eintrag.get("von")),
                                  "betreff": betreff,
                                  "text": text},
                      "abgeschickt": False,
                      "hinweis": ("Lies den Entwurf vollstaendig vor: "
                                  "erst an wen er geht, dann der "
                                  "Betreff, dann der ganze Text.\n"
                                  "Nenne dabei IMMER die "
                                  "Mailadresse, nicht nur den Namen "
                                  "- sprich sie aus, at und punkt "
                                  "als Wort. Der Benutzer hat mehrere "
                                  "Postfaecher und Menschen um ihn "
                                  "herum ebenso; am Namen allein "
                                  "kann er nicht hoeren, ob das "
                                  "richtige Konto gemeint ist.\n"
                                  "Frag danach, ob abgeschickt "
                                  "werden soll. Rufe post_abschicken "
                                  "erst, wenn der Benutzer ausdruecklich "
                                  "zustimmt - nie im selben Zug.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "post_antworten",
    # PATCH-MARKE post-beschreibung
    ("Beantwortet eine E-Mail. Benutze das immer, wenn der Benutzer auf "
     "eine Nachricht antworten will - etwa schreib ihm, antworte "
     "ihr, sag ihm Bescheid. Du kannst das; es ist der richtige "
     "erste Schritt und keine Ausnahme.\n"
     "Du bringst den Inhalt in eine hoefliche Form mit Anrede und "
     "Gruss und legst damit einen Entwurf an. Den liest du ihm "
     "danach vor. Abgeschickt wird er erst mit post_abschicken, "
     "wenn der Benutzer ausdruecklich zustimmt - das ist der zweite "
     "Schritt, kein Hindernis fuer diesen hier.\n"
     "Den Inhalt nennt der Benutzer. Denk dir nie selbst aus, was er "
     "antworten koennte - sonst stehen Zusagen in seinem Namen, "
     "die er nie gemacht hat. Nennt er keinen Inhalt, frag "
     "danach.\n"
     "Ohne Nummer gilt die zuletzt vorgelesene Nachricht."),
    {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": ("Die fertig ausformulierte Antwort, "
                                "so wie sie in der Mail stehen soll. "
                                "Inhaltlich genau das, was der Benutzer "
                                "gesagt hat - nur in hoeflicher "
                                "Form, mit Anrede und Gruss."),
            },
            "nummer": {
                "type": "integer",
                "description": ("Nur noetig, wenn er eine andere als "
                                "die zuletzt vorgelesene meint."),
            },
        },
        "required": ["text"],
    },
    _antworten)


# ----------------------------------------------------------------
# Abschicken
# ----------------------------------------------------------------

def _abschicken(_eingabe):
    global _ENTWURF

    if not _ENTWURF:
        return {"daten": {"fehler": "kein Entwurf",
                          "hinweis": ("Es liegt nichts zum Abschicken "
                                      "bereit. Setz erst eine Antwort "
                                      "auf.")},
                "anzeige": None}

    entwurf = _ENTWURF

    try:
        kern, fehler = POST._kern()
        if kern is None:
            raise RuntimeError(fehler or "kein Zugang zum Postfach")

        konto, _vorrat, fehler = POST._konto()
        if konto is None:
            raise RuntimeError(fehler or "kein Zugang zum Postfach")

        konto.send(entwurf["an"], entwurf["betreff"], entwurf["text"])

    except Exception as fehler:
        log("Postfach: Versand gescheitert - %s" % fehler, "fehler")
        return {"daten": {"abgeschickt": False,
                          "fehler": str(fehler),
                          "hinweis": ("Sag ihm klar, dass die Antwort "
                                      "NICHT rausgegangen ist, und "
                                      "warum. Der Entwurf bleibt "
                                      "stehen.")},
                "anzeige": None}

    _ENTWURF = None
    log("Postfach: Antwort an %s abgeschickt" % entwurf["an"])

    return {"daten": {"abgeschickt": True,
                      "an": entwurf["name"],
                      "hinweis": ("Bestaetige kurz, dass die Antwort "
                                  "raus ist, und an wen.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "post_abschicken",
    ("Verschickt den Entwurf, der ueber post_antworten entstanden "
     "ist.\n"
     "Rufe das ausschliesslich, wenn der Benutzer nach dem Vorlesen "
     "ausdruecklich zustimmt - etwa schick ab, ja send das, "
     "raus damit. Niemals im selben Zug wie post_antworten, "
     "niemals von dir aus, und niemals wenn er den Entwurf noch "
     "aendert. Eine abgeschickte Nachricht holt niemand zurueck, "
     "und er kann nicht nachlesen, was rausgegangen ist."),
    {
        "type": "object",
        "properties": {},
    },
    _abschicken)


# ----------------------------------------------------------------
# Wegraeumen
# ----------------------------------------------------------------

# PATCH-MARKE post-loeschen
# Was weggeraeumt werden soll, sobald der Benutzer zustimmt. Nur
# eines auf einmal.
_WEG = None


def _wegraeumen(eingabe):
    global _WEG

    if not _GEZEIGT:
        _lesen({"nur_ungelesene": False})

    if not _GEZEIGT:
        return {"daten": {"fehler": "keine Nachrichten",
                          "hinweis": "Im Postfach liegt nichts."},
                "anzeige": None}

    nummer = eingabe.get("nummer")
    eintrag = None

    if nummer:
        try:
            stelle = int(nummer)
        except Exception:
            stelle = 0
        if 1 <= stelle <= len(_GEZEIGT):
            eintrag = _GEZEIGT[stelle - 1]
    else:
        eintrag = _LETZTE
        if eintrag is None and len(_GEZEIGT) == 1:
            eintrag = _GEZEIGT[0]

    if eintrag is None:
        return {"daten": {"fehler": "welche denn",
                          "hinweis": ("Es ist nicht klar, welche er "
                                      "meint. Nenne die Absender und "
                                      "frag nach. Rate nicht - eine "
                                      "faelschlich weggeraeumte "
                                      "Nachricht faellt ihm nicht "
                                      "auf.")},
                "anzeige": None}

    _WEG = eintrag

    return {"daten": {"weggeraeumt": False,
                      "von": _name(eintrag.get("von")),
                      "betreff": eintrag.get("betreff")
                                 or "ohne Betreff",
                      "hinweis": ("Nenne Absender und Betreff und "
                                  "frag, ob das weg soll. Rufe "
                                  "post_wegraeumen_ja erst, wenn er "
                                  "zustimmt - nie im selben Zug. "
                                  "Sag dazu, dass es in den "
                                  "Papierkorb wandert und nicht "
                                  "endgueltig weg ist.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "post_wegraeumen",
    ("Raeumt eine E-Mail aus dem Posteingang in den Papierkorb. "
     "Benutze das, wenn der Benutzer eine Nachricht loswerden will - "
     "etwa loesch die Mail, raeum das weg, kann weg.\n"
     "Es geht ausschliesslich um E-Mails in seinem Postfach, nie "
     "um Schlagzeilen oder Meldungen aus den Nachrichten. Wer "
     "von Nachrichten spricht und dabei sein Postfach meint, "
     "meint dieses Werkzeug.\n"
     "Verschickt wird nichts und geloescht wird nichts "
     "endgueltig: Der Brief liegt danach dreissig Tage im "
     "Papierkorb. Dieses Werkzeug raeumt noch nicht weg, es "
     "legt nur fest was gemeint ist - weg ist es erst mit "
     "post_wegraeumen_ja.\n"
     "Ohne Nummer gilt die zuletzt vorgelesene Nachricht."),
    {
        "type": "object",
        "properties": {
            "nummer": {
                "type": "integer",
                "description": ("Nur noetig, wenn er eine andere "
                                "als die zuletzt vorgelesene "
                                "meint."),
            },
        },
    },
    _wegraeumen)


def _wegraeumen_ja(_eingabe):
    global _WEG, _GEZEIGT, _LETZTE

    if not _WEG:
        return {"daten": {"fehler": "nichts vorgemerkt",
                          "hinweis": ("Es ist nichts zum Wegraeumen "
                                      "vorgemerkt. Frag nach, welche "
                                      "Nachricht er meint.")},
                "anzeige": None}

    eintrag = _WEG
    wer = _name(eintrag.get("von"))

    gelungen, meldung = POST.in_papierkorb(
        eintrag.get("kennung"),
        name=eintrag.get("konto") or None)

    if not gelungen:
        log("Postfach wegraeumen: %s" % meldung, "fehler")
        return {"daten": {"weggeraeumt": False,
                          "fehler": meldung,
                          "hinweis": ("Sag ihm klar, dass die "
                                      "Nachricht NOCH DA ist, und "
                                      "warum.")},
                "anzeige": None}

    _WEG = None
    _GEZEIGT = [e for e in _GEZEIGT
                if e.get("kennung") != eintrag.get("kennung")]
    if _LETZTE is not None and \
            _LETZTE.get("kennung") == eintrag.get("kennung"):
        _LETZTE = None

    log("Postfach: Nachricht von %s in den Papierkorb" % wer)

    return {"daten": {"weggeraeumt": True,
                      "von": wer,
                      "hinweis": ("Bestaetige kurz, dass sie im "
                                  "Papierkorb liegt.")},
            "anzeige": None}


WERKZEUGE.anmelden(
    "post_wegraeumen_ja",
    ("Raeumt die mit post_wegraeumen vorgemerkte E-Mail wirklich "
     "in den Papierkorb.\n"
     "Rufe das ausschliesslich, wenn der Benutzer nach der Rueckfrage "
     "zustimmt - etwa ja, weg damit, kann weg. Niemals im selben "
     "Zug wie post_wegraeumen und niemals von dir aus. Er kann "
     "nicht nachsehen, was verschwunden ist."),
    {
        "type": "object",
        "properties": {},
    },
    _wegraeumen_ja)


log("Postfachwerkzeuge angemeldet.")
