# PATCH-MARKE post-name
"""Assistenz - der Zugang zum Postfach.

EINE BRUECKE, KEINE KOPIE

Der Benutzer hat unter start-gmail bereits einen ausgereiften
IMAP-Kern: Verbindung, Abgleich, lokaler Zwischenspeicher,
verstaendliche Fehlermeldungen. Ihn abzuschreiben hiesse, jeden
kuenftigen Fehler zweimal zu beheben.

Der Assistent benutzt ihn deshalb, aber mit eigener Datenbank
und eigenem Zugang. Zwei Programme, die sich dieselbe Datei
teilen, brechen sich gegenseitig - dieselbe Erfahrung wie bei
zwei Assistenten am selben Mikrofon.

WARUM IMAP UND NICHT POP3

POP3 holt Nachrichten ab und loescht sie meist vom Server. Was
auf dem Handy schon gelesen wurde, wuesste der Assistent dann
nicht. IMAP laesst alles liegen und haelt den Stand gleich.

WARUM IMAP UND NICHT OAUTH

Ein App-Kennwort kostet den Nutzer einmal zehn Minuten. OAuth
fuer Postfaecher kostet den Entwickler eine
Sicherheitsueberpruefung durch Google und funktioniert danach
nur bei Google. IMAP kann jeder Anbieter.

Gmail ist dabei kein eigener Weg, sondern derselbe: nur mit
App-Kennwort statt gewoehnlichem Kennwort.

VERSENDEN

Antworten geht ueber assi_werkzeug_post: erst ein Entwurf, dann
Vorlesen, abgeschickt wird nur nach einem ausdruecklichen Ja. Der
Ausgangsserver kommt je Konto aus SMTP_ANBIETER (smtp_zugang).
Eine ganz neue Mail an eine frei genannte Adresse gibt es noch nicht.
"""

import logging
import os
import sys
import time

# PATCH-MARKE: mail-eigen-13-august
# Der Mailkern liegt im eigenen Ordner, nicht daneben: Beim
# Verpacken als Anwendung kommt nur der eigene Ordner mit.
ORDNER = os.path.dirname(os.path.abspath(__file__))

# Eigene Datenbank, getrennt von der des Mailprogramms.
DATENBANK = os.path.join(ORDNER, "mail_vorrat.db")

# Die gaengigen Anbieter. Wer seinen Server kennt, traegt ihn
# von Hand ein; die uebrigen sollen nichts nachschlagen muessen.
ANBIETER = {
    "gmail.com": ("imap.gmail.com", 993, "App-Kennwort"),
    "googlemail.com": ("imap.gmail.com", 993, "App-Kennwort"),
    "gmx.de": ("imap.gmx.net", 993, "IMAP freischalten"),
    "gmx.net": ("imap.gmx.net", 993, "IMAP freischalten"),
    "web.de": ("imap.web.de", 993, "IMAP freischalten"),
    "t-online.de": ("secureimap.t-online.de", 993, ""),
    "outlook.com": ("outlook.office365.com", 993, ""),
    "hotmail.com": ("outlook.office365.com", 993, ""),
    "posteo.de": ("posteo.de", 993, ""),
    "mailbox.org": ("imap.mailbox.org", 993, ""),
}

# Die Ausgangsserver (SMTP) der gaengigen Anbieter. Port 465 heisst
# verschluesselt von Anfang an, 587 heisst STARTTLS. Wer hier nicht
# steht, traegt smtp_server und smtp_port am Konto von Hand ein -
# geraten wird nicht, denn ein falscher Server wuerde das Kennwort
# an eine fremde Stelle schicken.
SMTP_ANBIETER = {
    "gmail.com": ("smtp.gmail.com", 465),
    "googlemail.com": ("smtp.gmail.com", 465),
    "gmx.de": ("mail.gmx.net", 465),
    "gmx.net": ("mail.gmx.net", 465),
    "web.de": ("smtp.web.de", 587),
    "t-online.de": ("securesmtp.t-online.de", 465),
    "outlook.com": ("smtp-mail.outlook.com", 587),
    "hotmail.com": ("smtp-mail.outlook.com", 587),
    "posteo.de": ("posteo.de", 465),
    "mailbox.org": ("smtp.mailbox.org", 465),
    "netcologne.de": ("smtp.netcologne.de", 465),
}

_KERN = None
_KONTO = None
_VORRAT = None


def _kern(*, abgleich=False):
    """Der eigene IMAP-Kern.

    PATCH-MARKE: mail-eigen-13-august
    Eine Kopie aus dem Mailprogramm, kein Verweis dorthin - zwei
    Programme, die sich dieselbe Datei teilen, brechen sich
    gegenseitig, und beim Verpacken waere die fremde Datei gar
    nicht dabei."""
    global _KERN
    if _KERN is not None:
        return _KERN, ""
    try:
        import assi_mailkern
    except Exception as fehler:
        if abgleich:
            raise
        return None, ("Der Mailkern lässt sich nicht laden: %s"
                      % fehler)
    _KERN = assi_mailkern
    return _KERN, ""


# ------------------------------------------------ Einstellungen

def zugang():
    """Adresse, Server und Port aus den Einstellungen."""
    try:
        import assi_einstellungen as EINSTELLUNGEN
        daten = EINSTELLUNGEN.lade_einstellungen() or {}
        post = daten.get("post") or {}
        adresse = str(post.get("adresse") or "").strip()
        server = str(post.get("server") or "").strip()
        port = post.get("port")
        try:
            port = int(port)
        except Exception:
            port = 993
    except Exception:
        return "", "", 993

    if adresse and not server:
        server, port = vorschlag(adresse)[:2]
    return adresse, server, port


def kennwort():
    """Das Kennwort aus der .env. Nie in einstellungen.json:
    Die wird beim Sichern mitkopiert und liegt im Klartext."""
    try:
        import assi_einstellungen as EINSTELLUNGEN
        werte = EINSTELLUNGEN.lade_env() or {}
        wert = werte.get("MAIL_KENNWORT")
        if isinstance(wert, str) and wert.strip():
            return wert.strip()
    except Exception:
        pass
    return ""


def vorschlag(adresse):
    """Server, Port und Hinweis zur Adresse.

    Wer seine Adresse eintippt, soll den Server nicht
    nachschlagen muessen."""
    teil = str(adresse or "").strip().lower()
    if "@" not in teil:
        return "", 993, ""
    bereich = teil.split("@", 1)[1]
    eintrag = ANBIETER.get(bereich)
    if eintrag:
        return eintrag[0], eintrag[1], eintrag[2]
    # Die uebliche Schreibweise als Vermutung. Sie stimmt oft
    # und laesst sich von Hand berichtigen.
    return "imap." + bereich, 993, ""


def eingerichtet():
    adresse, server, _ = zugang()
    return bool(adresse and server and kennwort())


# ------------------------------------------------ Verbindung

# PATCH-MARKE post-mehrere
_KONTEN = {}


def konten():
    """Die eingerichteten Postfaecher aus den Einstellungen.

    Rueckgabe: Liste aus Woerterbuechern mit name, adresse,
    server, port und aktiv. Fehlt die Liste, wird das alte
    einzelne Konto als eines mit dem Namen post gefuehrt -
    sonst faellt bei einer alten Einstellungsdatei alles aus.
    """
    try:
        import assi_einstellungen as EINSTELLUNGEN
        daten = EINSTELLUNGEN.lade_einstellungen() or {}
        post = daten.get("post") or {}
    except Exception:
        return []

    liste = post.get("konten")
    if isinstance(liste, list) and liste:
        sauber = []
        for eintrag in liste:
            if not isinstance(eintrag, dict):
                continue
            adresse = str(eintrag.get("adresse") or "").strip()
            if not adresse:
                continue
            server = str(eintrag.get("server") or "").strip()
            if not server:
                server = vorschlag(adresse)[0]
            try:
                port = int(eintrag.get("port") or 993)
            except Exception:
                port = 993
            sauber.append({
                "name": str(eintrag.get("name") or adresse).strip(),
                "adresse": adresse,
                "server": server,
                "port": port,
                "aktiv": bool(eintrag.get("aktiv", True)),
            })
        return sauber

    adresse = str(post.get("adresse") or "").strip()
    if not adresse:
        return []
    server = str(post.get("server") or "").strip()
    if not server:
        server = vorschlag(adresse)[0]
    try:
        port = int(post.get("port") or 993)
    except Exception:
        port = 993
    return [{"name": "post", "adresse": adresse, "server": server,
             "port": port, "aktiv": True}]


def kennwort_von(name):
    """Das Kennwort eines Kontos aus der .env.

    Gesucht wird MAIL_KENNWORT_NAME in Grossbuchstaben. Fehlt
    es, gilt das alte MAIL_KENNWORT - damit laeuft das zuerst
    eingerichtete Konto weiter, ohne dass etwas nachgetragen
    werden muss.
    """
    try:
        import assi_einstellungen as EINSTELLUNGEN
        werte = EINSTELLUNGEN.lade_env() or {}
    except Exception:
        return ""

    eigen = werte.get("MAIL_KENNWORT_%s"
                      % str(name or "").strip().upper())
    if isinstance(eigen, str) and eigen.strip():
        return eigen.strip()

    # PATCH-MARKE post-rueckfall
    # Das alte MAIL_KENNWORT gilt nur fuer das erste Konto -
    # das, welches vor dem Umbau als einziges da war. Wuerde es
    # fuer alle gelten, meldeten sich die uebrigen mit einem
    # fremden Kennwort an, und wiederholte Fehlversuche sperren
    # bei Google das Konto voruebergehend.
    liste = konten()
    if liste and liste[0]["name"].strip().lower() == \
            str(name or "").strip().lower():
        alt = werte.get("MAIL_KENNWORT")
        if isinstance(alt, str) and alt.strip():
            return alt.strip()
    return ""


def _eintrag(name=None):
    """Das gemeinte Konto. Ohne Namen das erste aktive."""
    liste = [k for k in konten() if k.get("aktiv", True)]
    if not liste:
        return None

    if not name:
        return liste[0]

    gesucht = str(name).strip().lower()
    for eintrag in liste:
        if eintrag["name"].strip().lower() == gesucht:
            return eintrag
    # Auch die Adresse zaehlt als Name - wer sie nennt, meint
    # nicht ein anderes Konto.
    for eintrag in liste:
        if eintrag["adresse"].strip().lower() == gesucht:
            return eintrag
    return None


def smtp_zugang(name=None):
    """Der Ausgangsserver eines Kontos: (server, port, fehler).

    Vorrang hat, was am Konto in den Einstellungen als smtp_server
    und smtp_port steht. Sonst entscheidet die Domain der Adresse
    ueber SMTP_ANBIETER. Kennt keines von beiden den Anbieter, kommt
    ein Fehlertext statt eines geratenen Servers."""
    eintrag = _eintrag(name)
    if eintrag is None:
        return "", 0, "Es ist kein Postfach hinterlegt."

    adresse = eintrag["adresse"]
    eigen_server, eigen_port = "", None
    try:
        import assi_einstellungen as EINSTELLUNGEN
        post = (EINSTELLUNGEN.lade_einstellungen() or {}).get("post") or {}
        rohe = post.get("konten")
        if not (isinstance(rohe, list) and rohe):
            rohe = [post]
        for roh in rohe:
            if isinstance(roh, dict) and str(
                    roh.get("adresse") or "").strip().lower() \
                    == adresse.strip().lower():
                eigen_server = str(roh.get("smtp_server") or "").strip()
                eigen_port = roh.get("smtp_port")
                break
    except Exception:
        pass

    if eigen_server:
        try:
            port = int(eigen_port or 465)
        except Exception:
            port = 465
        return eigen_server, port, ""

    bereich = adresse.strip().lower().split("@", 1)[-1]
    treffer = SMTP_ANBIETER.get(bereich)
    if treffer:
        return treffer[0], treffer[1], ""

    return "", 0, ("Für %s kenne ich den Ausgangsserver nicht. Er muss "
                   "in den Einstellungen beim Postfach eingetragen "
                   "werden, sonst schicke ich nichts ab."
                   % eintrag["name"])


def _konto(name=None, *, abgleich=False):
    """Die Verbindung zu einem Postfach, einmal aufgebaut."""
    global _VORRAT

    eintrag = _eintrag(name)
    if eintrag is None:
        if name:
            return None, None, ("Ein Postfach namens %s gibt es "
                                "nicht." % name)
        return None, None, "Es ist kein Postfach hinterlegt."

    schon = _KONTEN.get(eintrag["name"])
    if schon is not None:
        return schon, _VORRAT, ""

    kern, fehler = _kern(abgleich=abgleich)
    if kern is None:
        return None, None, fehler

    schluessel = kennwort_von(eintrag["name"])
    if not schluessel:
        return None, None, ("Für %s ist kein Kennwort "
                            "hinterlegt." % eintrag["name"])
    if not eintrag["server"]:
        return None, None, ("Für %s ist kein Server "
                            "hinterlegt." % eintrag["name"])

    try:
        if _VORRAT is None:
            _VORRAT = kern.MailStore(DATENBANK)
        konto = kern.Account(eintrag["name"], eintrag["adresse"],
                             schluessel, host=eintrag["server"],
                             port=eintrag["port"])
    except Exception as fehler:
        if abgleich:
            raise
        return None, None, _klartext(kern, fehler)

    _KONTEN[eintrag["name"]] = konto
    return konto, _VORRAT, ""


# PATCH-MARKE post-papierkorb
def _papierkorb(verbindung):
    """Wie der Papierkorb auf diesem Server heisst.

    Gesucht wird das Merkmal Trash, das der Server selbst
    setzt - es gilt unabhaengig von der Sprache. Erst wenn es
    fehlt, werden die ueblichen Namen probiert."""
    try:
        art, ordner = verbindung.list()
    except Exception:
        return ""

    if art != "OK" or not ordner:
        return ""

    zeilen = []
    for eintrag in ordner:
        if isinstance(eintrag, bytes):
            eintrag = eintrag.decode("utf-8", "replace")
        zeilen.append(str(eintrag))

    for zeile in zeilen:
        if "\\Trash" in zeile:
            teile = zeile.split(' "')
            if len(teile) >= 2:
                return teile[-1].strip().strip('"')

    for name in ("Trash", "Papierkorb", "Deleted Items",
                 "Geloeschte Elemente"):
        for zeile in zeilen:
            if zeile.rstrip().endswith(name) or \
                    zeile.rstrip().endswith('"%s"' % name):
                return name

    return ""


def in_papierkorb(kennung, name=None):
    """Verschiebt eine Nachricht in den Papierkorb.

    Nicht endgueltig loeschen: Wer nicht nachsehen kann, was
    verschwunden ist, braucht einen Weg zurueck. Im Papierkorb
    liegt der Brief dreissig Tage.

    Rueckgabe: Erfolg und Meldung.
    """
    import imaplib

    eintrag = _eintrag(name)
    if eintrag is None:
        return False, "Das Postfach gibt es nicht."

    schluessel = kennwort_von(eintrag["name"])
    if not schluessel:
        return False, ("Für %s ist kein Kennwort hinterlegt."
                       % eintrag["name"])

    try:
        verbindung = imaplib.IMAP4_SSL(eintrag["server"],
                                       int(eintrag["port"] or 993),
                                       timeout=30)
        verbindung.login(eintrag["adresse"], schluessel)
        verbindung.select("INBOX")
    except Exception as fehler:
        return False, str(fehler)

    try:
        ziel = _papierkorb(verbindung)
        kennung = str(int(kennung))

        if ziel:
            art, _ = verbindung.uid("copy", kennung, ziel)
            if art != "OK":
                return False, ("Der Papierkorb %s ließ sich nicht "
                               "beschreiben." % ziel)
            verbindung.uid("store", kennung, "+FLAGS",
                           "(\\Deleted)")
            verbindung.expunge()
            meldung = ""
        else:
            # Kein Papierkorb zu finden. Dann wird NICHT
            # endgueltig geloescht, sondern nichts getan - ein
            # unwiderruflicher Verlust darf nicht der Notnagel
            # sein.
            return False, ("Auf diesem Server ist kein Papierkorb "
                           "zu finden. Ich habe nichts gelöscht.")

        try:
            _, vorrat, _ = _konto(eintrag["name"])
            if vorrat is not None:
                vorrat.delete_uids(eintrag["adresse"],
                                   {int(kennung)})
        except Exception:
            pass

        return True, meldung
    except Exception as fehler:
        return False, str(fehler)
    finally:
        try:
            verbindung.logout()
        except Exception:
            pass


def _klartext(kern, fehler):
    """Die verstaendliche Fassung einer IMAP-Meldung."""
    try:
        return kern.friendly_error(fehler)
    except Exception:
        return str(fehler)


def loesen():
    """Verbindung vergessen, etwa nach geaendertem Zugang."""
    global _KONTO, _VORRAT
    try:
        for _k in list(_KONTEN.values()):
            _k.close()
        _KONTEN.clear()
        if _KONTO is not None:
            _KONTO.close()
    except Exception:
        pass
    _KONTO, _VORRAT = None, None


def pruefen(name=None):
    """Probiert den Zugang. Zurueck kommt Erfolg und Meldung."""
    loesen()
    konto, vorrat, fehler = _konto(name)
    if konto is None:
        return False, fehler
    kern, _ = _kern()
    try:
        konto.sync(vorrat, limit=20)
    except Exception as fehler:
        return False, _klartext(kern, kern.error_message(fehler, konto.password))
    adresse = zugang()[0]
    return True, "Das Postfach %s ist erreichbar." % adresse


# ------------------------------------------------ Abrufen

def abgleichen(hoechstens=100, name=None):
    """Holt neue Kopfzeilen vom Server."""
    konto = None
    try:
        konto, vorrat, meldung = _konto(name, abgleich=True)
        if konto is not None:
            konto.sync(vorrat, limit=int(hoechstens))
            return True, ""
        # Fehlende Einrichtung wurde als Meldung zurückgegeben.
        ausnahme = None
    except Exception as fehler:
        ausnahme = fehler
        meldung = str(fehler)

    if konto is not None:
        kontoname, server, port = konto.name, konto.host, konto.port
    else:
        eintrag = _eintrag(name) or {}
        kontoname = eintrag.get("name") or name or "unbekannt"
        server, port = eintrag.get("server", "unbekannt"), eintrag.get("port", "unbekannt")
    if ausnahme is not None and _KERN is not None:
        geheim = konto.password if konto is not None else kennwort_von(kontoname)
        meldung = _KERN.error_message(ausnahme, geheim)
    logging.getLogger("assistenz").error(
        "Postfach: Abgleich für %s fehlgeschlagen (Server %s, Port %s): %s: %r",
        kontoname, server, port,
        type(ausnahme).__name__ if ausnahme is not None else "Einrichtung",
        meldung)
    return False, "Ich komme gerade nicht an das Postfach %s." % kontoname


# PATCH-MARKE post-adresse
def absender(kennung, name=None):
    """Die Mailadresse des Absenders, frisch aus dem Kopf.

    In der Liste steht nur der Anzeigename - der
    Zwischenspeicher legt sender_addr nicht mit ab. Wer die
    Adresse aus dem Anzeigenamen raten will, hat bei
    Max Muster keine Chance.

    Rueckgabe: Adresse und Name, beides moeglicherweise leer.
    """
    konto, _vorrat, _fehler = _konto(name)
    if konto is None:
        return "", ""

    try:
        kopf = konto._fetch_headers([int(kennung)])
    except Exception:
        return "", ""

    if not kopf:
        return "", ""

    eintrag = kopf[0] or {}
    return (str(eintrag.get("sender_addr") or "").strip(),
            str(eintrag.get("sender") or "").strip())


# PATCH-MARKE post-leertext
def _als_text(inhalt):
    """Holt den lesbaren Text aus dem, was der Kern liefert.

    Der Kern gibt je nach Nachricht eine Zeichenkette, ein
    Tupel aus Text, Anhaengen und HTML, oder ein Woerterbuch
    zurueck. Wer nur den einen Fall annimmt, bekommt beim
    naechsten Absender eine leere Nachricht."""
    html = ""
    if isinstance(inhalt, (list, tuple)) and inhalt:
        if len(inhalt) > 2:
            html = inhalt[2]
        inhalt = inhalt[0]
    if isinstance(inhalt, dict):
        html = inhalt.get("html") or ""
        inhalt = inhalt.get("text") or inhalt.get("body") or ""
    klar = str(inhalt or "").strip()
    if klar:
        return klar
    # Kein Nur-Text-Teil: der HTML-Teil ist die Quelle.
    if html and str(html).strip():
        from assi_mailhilfen import strip_html
        return (strip_html(str(html), zitat_weg=True)
                or strip_html(str(html)) or "").strip()
    return ""


def _hat_inhalt(inhalt):
    """Steht ueberhaupt etwas drin?"""
    return bool(_als_text(inhalt))


# PATCH-MARKE post-schluessel
def _schluessel(konto):
    """Unter welchem Namen dieses Konto in der Ablage steht.

    Der Kern entscheidet das selbst - er setzt self.key auf die
    Mailadresse, nicht auf den Namen, den er beim Anlegen
    bekommen hat. Wer hier raet, sucht in der falschen
    Schublade und bekommt eine leere Liste ohne Fehler."""
    name = getattr(konto, "key", None)
    return name if name else "assistenz"


def ungelesen(name=None):
    """Wie viele ungelesene Nachrichten im Postfach liegen."""
    konto, vorrat, fehler = _konto(name)
    if konto is None:
        return 0, fehler
    try:
        return int(vorrat.count_unread(_schluessel(konto))), ""
    except Exception as fehler:
        return 0, str(fehler)


def liste(nur_ungelesen=True, hoechstens=20, name=None, absender="",
          eigene_ausblenden=False):
    """Die neuesten Nachrichten als Liste.

    absender: Text, der im Absendernamen oder in der Adresse stehen
    muss. eigene_ausblenden: Nachrichten von den Adressen der
    eigenen Konten weglassen."""
    konto, vorrat, fehler = _konto(name)
    if konto is None:
        return [], fehler
    eigene = []
    if eigene_ausblenden:
        eigene = [k["adresse"] for k in konten() if k.get("adresse")]
    # Die neuen Angaben nur mitgeben, wenn sie gebraucht werden:
    # Der Aufruf ohne Suche bleibt genau der alte.
    zusatz = {}
    suche = str(absender or "").strip()
    if suche:
        zusatz.update(filter_text=suche, sender_only=True)
    if eigene:
        zusatz["exclude_addrs"] = eigene
    try:
        roh = vorrat.list_messages(_schluessel(konto),
                                   only_unread=bool(nur_ungelesen),
                                   limit=int(hoechstens),
                                   **zusatz)
    except Exception as fehler:
        return [], str(fehler)

    liste = []
    for eintrag in roh or []:
        # Der Kern liefert Zeilen als Woerterbuch oder Tupel, je
        # nach Fassung. Beides wird angenommen, statt sich auf
        # eine Form zu verlassen.
        if isinstance(eintrag, dict):
            liste.append({
                "kennung": eintrag.get("uid"),
                "von": eintrag.get("sender") or eintrag.get("von")
                       or "",
                "betreff": eintrag.get("subject")
                           or eintrag.get("betreff") or "",
                "wann": eintrag.get("ts") or eintrag.get("wann"),
                "ungelesen": bool(eintrag.get("unread", True)),
                "konto": _eintrag(name)["name"]
                         if _eintrag(name) else "",
            })
        else:
            liste.append({"kennung": None, "von": "",
                          "betreff": str(eintrag), "wann": None,
                          "ungelesen": True})
    return liste, ""


def bericht(hoechstens=5):
    """Was angekommen ist, als gesprochener Satz.

    Kein Vorlesen ganzer Nachrichten und keine Aufzaehlung mit
    Nummern: Wer fuenfzig Mails am Tag bekommt, will zuerst
    wissen, ob etwas dabei ist."""
    geklappt, fehler = abgleichen()
    if not geklappt:
        return "Das Postfach antwortet nicht. %s" % fehler

    anzahl, fehler = ungelesen()
    if fehler:
        return "Das Postfach lässt sich nicht lesen. %s" % fehler
    if anzahl == 0:
        return "Es liegt nichts Ungelesenes im Postfach."

    eintraege, fehler = liste(True, hoechstens)
    if fehler or not eintraege:
        if anzahl == 1:
            return "Eine ungelesene Nachricht."
        return "%d ungelesene Nachrichten." % anzahl

    teile = []
    for eintrag in eintraege:
        von = (eintrag.get("von") or "").strip() or "unbekannt"
        betreff = (eintrag.get("betreff") or "").strip()
        if betreff:
            teile.append("von %s: %s" % (von, betreff))
        else:
            teile.append("von %s, ohne Betreff" % von)

    if anzahl == 1:
        kopf = "Eine ungelesene Nachricht"
    else:
        kopf = "%d ungelesene Nachrichten" % anzahl
    if anzahl > len(teile):
        kopf += ", die neuesten %d" % len(teile)
    return "%s. %s." % (kopf, ". ".join(teile))


def zwischenstand(kennung, name=None):
    """Gespeicherter Mailtext und sein Alter in Minuten, ohne Serverabruf."""
    konto, vorrat, _ = _konto(name)
    if konto is None:
        return "", None
    schluessel = _schluessel(konto)
    inhalt, abgelegt = vorrat.get_body(schluessel, kennung, mit_zeit=True)
    alter = None if abgelegt is None else max(0, int((time.time() - abgelegt) / 60))
    return _als_text(inhalt), alter


def text(kennung, name=None):
    """Der Text einer Nachricht, zum Vorlesen."""
    konto, vorrat, fehler = _konto(name)
    if konto is None:
        return "", fehler
    kern, _ = _kern()

    try:
        # PATCH-MARKE post-leertext
        # Abgelegt heisst nicht gefuellt. Ein leerer Eintrag
        # wird uebergangen, sonst bleibt eine Nachricht auf
        # immer stumm, obwohl sie auf dem Server steht.
        inhalt = ""
        if vorrat.has_body(_schluessel(konto), kennung):
            inhalt = vorrat.get_body(_schluessel(konto), kennung)

        if not _hat_inhalt(inhalt):
            inhalt = konto.fetch_body(kennung)
            klar = _als_text(inhalt)
            if klar:
                try:
                    vorrat.put_body(_schluessel(konto), kennung,
                                    klar, [], "")
                except Exception:
                    pass
    except Exception as fehler:
        return "", _klartext(kern, kern.error_message(fehler, konto.password))

    return (_als_text(inhalt), "")


if __name__ == "__main__":
    # Erster Lauf: prueft den Zugang und sagt, was anliegt.
    if not eingerichtet():
        adresse, server, port = zugang()
        print("Noch nicht eingerichtet.")
        print("Adresse:", repr(adresse))
        print("Server:", repr(server), "Port:", port)
        print("Kennwort hinterlegt:", bool(kennwort()))
    else:
        geklappt, meldung = pruefen()
        print(meldung)
        if geklappt:
            print(bericht())
