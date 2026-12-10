# PATCH-MARKE: anrufen-beschreibung-11-august
# PATCH-MARKE: anrufen-art-11-august
"""Assistenz - das Telefon als Werkzeug.

Bisher entschied eine Wortliste, ob ein Satz ein Anruf ist. Am
10. August sagte der Benutzer: Ich moechte, dass du Erika anrufst.
Kein Muster traf, der Satz ging an den Gespraechsfuehrer, und der
antwortete wahrheitsgemaess, er koenne keine Anrufe taetigen.
Beides war richtig und das Ergebnis trotzdem falsch.

Mit diesen Werkzeugen versteht das Modell jede Formulierung und
handelt danach.

WARUM DIE WERKZEUGE NICHT SELBST WAEHLEN

Sie laufen im Faden des Gespraechsfuehrers. Von dort das Telefon
oder die Kacheln anzufassen waere ein Qt-Zugriff aus einem
fremden Faden - ein Absturz, der nur manchmal kommt und deshalb
besonders teuer ist.

Stattdessen sucht das Werkzeug die Nummer heraus, gibt sie dem
Modell zurueck und meldet einen Handlungswunsch. assi.py fuehrt
ihn im Hauptfaden aus, ueber denselben Weg wie die
Wetterkacheln.

Das Modell weiss damit sofort, wen es anruft, und kann den Namen
nennen, bevor gewaehlt wird - wer nicht sehen kann, wen er
anruft, soll es hoeren.
"""

import difflib

import assi_werkzeuge as WERKZEUGE

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


# Ab welcher Aehnlichkeit ein Name als derselbe gilt. 0,75 laesst
# Erikka und Erika zusammenfinden, haelt aber Busch und
# Hausarzt auseinander. Hoeher angesetzt faende es den einen
# Buchstaben Unterschied nicht mehr, niedriger wuerde geraten -
# und einen falschen Menschen anzurufen ist teuer.
AEHNLICHKEIT = 0.75


def _aehnlicher_name(gesucht):
    """Der Name aus dem Telefonbuch, der am ehesten passt.

    Gibt None zurueck, wenn keiner nahe genug liegt oder wenn
    zwei gleich nahe liegen - dann waere die Wahl geraten."""
    try:
        import assi_fritzbox as FRITZ
        buch = FRITZ.telefonbuch_holen()
    except Exception as e:
        log("Telefonbuch fuer Namensvergleich: %s" % e, "warning")
        return None

    if not buch:
        return None

    namen = list(buch.values()) if isinstance(buch, dict) else list(buch)
    namen = [n for n in namen if n and isinstance(n, str)]
    if not namen:
        return None

    klein = {n.lower(): n for n in namen}
    treffer = difflib.get_close_matches(
        (gesucht or "").lower(), list(klein.keys()),
        n=2, cutoff=AEHNLICHKEIT)

    if not treffer:
        return None
    if len(treffer) > 1:
        # Zwei gleich nahe Namen: lieber nachfragen lassen als
        # den falschen anrufen.
        erst = difflib.SequenceMatcher(
            None, (gesucht or "").lower(), treffer[0]).ratio()
        zweit = difflib.SequenceMatcher(
            None, (gesucht or "").lower(), treffer[1]).ratio()
        if abs(erst - zweit) < 0.05:
            return None

    return klein[treffer[0]]


def _ausnahme_loggen(wo, fehler):
    """Typ und Stelle (Datei:Zeile) ins Log, nie Nummern oder Namen."""
    try:
        import os
        spur = fehler.__traceback__
        stelle = "?"
        innerste = None
        while spur is not None:
            innerste = "%s:%d" % (os.path.basename(
                spur.tb_frame.f_code.co_filename), spur.tb_lineno)
            # Die innerste Stelle im eigenen Code (assi_*), sonst die
            # innerste ueberhaupt.
            if innerste.startswith("assi_"):
                stelle = innerste
            spur = spur.tb_next
        if stelle == "?" and innerste:
            stelle = innerste
        log("Werkzeug %s: %s bei %s" % (wo, type(fehler).__name__,
                                        stelle), "error")
    except Exception:
        pass


def anmelden(fenster):
    """Traegt die Telefonwerkzeuge ein.

    fenster ist das Hauptfenster. Es wird nur gelesen - gehandelt
    wird ueber den Handlungswunsch.

    Mehrfaches Aufrufen schadet nicht: Die Anmeldung liegt in
    einem Woerterbuch und wird dabei nur ueberschrieben."""

    # ------------------------------------------------ anrufen

    def _anrufen(eingabe):
        """Das Werkzeug entscheidet nichts selbst: Jeder Wunsch geht an
        denselben Anrufdialog wie der direkte Sprachbefehl (assi_anruf,
        deterministisch, ohne Sprachmodell). art=mobil mit wen=der Benutzer,
        leer oder "mein Handy" ergibt denselben Anruf. Jeder Ausgang
        wird vom System gesprochen, nie vom Sprachmodell - auch ein
        Fehler (siehe _anzeige_wunsch)."""
        try:
            wen = (eingabe.get("wen") or "").strip()
            art = (eingabe.get("art") or "").strip()
            if not wen and art.lower() in ("mobil", "handy"):
                wen = "mein Handy"
            return {"daten": {"hinweis": ("Sage nur: Einen Moment. "
                                          "Das System meldet sich "
                                          "selbst. Sage nicht, dass du "
                                          "anrufst und nicht, dass du "
                                          "nicht angerufen hast.")},
                    "anzeige": ("anruf_wunsch", wen, art)}
        except Exception as fehler:
            _ausnahme_loggen("anrufen", fehler)
            return {"daten": {"hinweis": "Sage nichts weiter."},
                    "anzeige": ("anruf_fehler",)}

    WERKZEUGE.anmelden(
        "anrufen",
        ("Ruft jemanden an. Der Name wird im Telefonbuch gesucht. "
         "Benutze dieses Werkzeug bei jedem Wunsch zu telefonieren, "
         "gleich wie er formuliert ist."),
        {
            "type": "object",
            "properties": {
                "wen": {
                    "type": "string",
                    "description": (
                        "Nur der Name selbst, ohne Wörter wie "
                        "anrufen und ohne die Angabe mobil, "
                        "Handy, zuhause oder Arbeit - die "
                        "gehört in art. "
                        "Ruf der Benutzer mobil an ergibt wen gleich "
                        "der Benutzer. "
                        "Wähle Erika zuhause ergibt wen "
                        "gleich Erika. "
                        "Statt eines Namens ist auch eine "
                        "Rufnummer zulässig."),
                },
                "art": {
                    "type": "string",
                    "description": (
                        "Welche Nummer gemeint ist: mobil, "
                        "festnetz, zuhause oder arbeit. "
                        "Immer ausfüllen, sobald im Satz eine "
                        "solche Angabe vorkommt - nicht erst "
                        "nach einer Rückfrage. "
                        "Ruf der Benutzer mobil an ergibt art gleich "
                        "mobil. "
                        "Ruf Bernd auf dem Handy an ergibt art "
                        "gleich mobil. "
                        "Ruf Erika zuhause an ergibt art "
                        "gleich zuhause. "
                        "Ruf im Büro von Uwe an ergibt art "
                        "gleich arbeit. "
                        "Kommt keine solche Angabe vor, bleibt "
                        "das Feld leer."),
                },
            },
            "required": ["wen"],
        },
        _anrufen)

    # ----------------------------------------------- annehmen

    def _annehmen(eingabe):
        telefon = getattr(fenster, "telefon", None)
        if telefon is None or not getattr(telefon, "es_klingelt",
                                          False):
            return {"daten": {"fehler": "Es klingelt gerade nicht."},
                    "anzeige": None}
        return {"daten": {"getan": "angenommen"},
                "anzeige": ("annehmen",)}

    WERKZEUGE.anmelden(
        "annehmen",
        "Nimmt einen klingelnden Anruf an.",
        {"type": "object", "properties": {}},
        _annehmen)

    # ----------------------------------------------- auflegen

    def _auflegen(eingabe):
        telefon = getattr(fenster, "telefon", None)
        if telefon is None:
            return {"daten": {"fehler": "Das Telefon ist nicht "
                                        "bereit."},
                    "anzeige": None}
        if getattr(telefon, "im_gespraech", False):
            return {"daten": {"getan": "aufgelegt"},
                    "anzeige": ("auflegen",)}
        if getattr(telefon, "es_klingelt", False):
            return {"daten": {"getan": "abgewiesen"},
                    "anzeige": ("ablehnen",)}
        return {"daten": {"fehler": "Es läuft gerade kein "
                                    "Gespräch."},
                "anzeige": None}

    WERKZEUGE.anmelden(
        "auflegen",
        ("Beendet das laufende Gespräch. Klingelt es nur, wird der "
         "Anruf stattdessen abgewiesen."),
        {"type": "object", "properties": {}},
        _auflegen)

    # -------------------------------------------- wer anrief

    def _anrufliste(eingabe):
        try:
            import assi_anrufe as ANRUFE
            bericht = ANRUFE.bericht()
        except Exception as e:
            log("Anrufliste: %s" % e, "error")
            return {"daten": {"fehler": "Ich komme nicht an die "
                                        "Anrufliste."},
                    "anzeige": None}
        return {"daten": {"bericht": bericht,
                          "hinweis": ("Gib das mit eigenen Worten "
                                      "wieder, lies es nicht ab.")},
                "anzeige": None}

    WERKZEUGE.anmelden(
        "anrufliste",
        "Sagt, wer heute angerufen hat.",
        {"type": "object", "properties": {}},
        _anrufliste)

    # ------------------------------------------ Telefonbuch

    def _buch_suchen(eingabe):
        import assi_telefonbuch as BUCH
        wen = (eingabe.get("wen") or "").strip()

        if not wen:
            eintraege = BUCH.alle()
            return {"daten": {"anzahl": len(eintraege),
                              "eintraege": [
                                  {"name": e.get("name"),
                                   "nummern": [n.get("nummer") for n
                                               in e.get("nummern") or []]}
                                  for e in eintraege],
                              "hinweis": ("Trage die Namen \u00fcber "
                                          "eine Vorlesestimme vor, "
                                          "nicht als Liste. Bei mehr "
                                          "als zehn nenne nur die "
                                          "Anzahl und frage, wonach "
                                          "gesucht werden soll.")},
                    "anzeige": None}

        treffer = BUCH.suchen(wen)
        return {"daten": {"gesucht": wen,
                          "anzahl": len(treffer),
                          "eintraege": [
                              {"name": e.get("name"),
                               "nummern": [n.get("nummer") for n
                                           in e.get("nummern") or []]}
                              for e in treffer]},
                "anzeige": None}

    WERKZEUGE.anmelden(
        "telefonbuch_suchen",
        ("Sucht im Telefonbuch oder liest es ganz vor. Ohne Namen "
         "kommen alle Eintr\u00e4ge."),
        {"type": "object",
         "properties": {
             "wen": {"type": "string",
                     "description": ("Name oder Teil davon. "
                                     "Weglassen f\u00fcr alle.")}}},
        _buch_suchen)

    def _buch_eintragen(eingabe):
        import assi_telefonbuch as BUCH
        name = (eingabe.get("name") or "").strip()
        nummer = (eingabe.get("nummer") or "").strip()
        art = (eingabe.get("art") or "").strip()

        was, wer = BUCH.eintragen(name, nummer, art=art)
        return {"daten": {"ergebnis": was, "name": wer,
                          "hinweis": ("neu hei\u00dft angelegt, "
                                      "erg\u00e4nzt hei\u00dft eine "
                                      "weitere Nummer dazu, "
                                      "vorhanden hei\u00dft es stand "
                                      "schon so da.")},
                "anzeige": None}

    WERKZEUGE.anmelden(
        "telefonbuch_eintragen",
        ("Legt einen Kontakt an oder erg\u00e4nzt eine Nummer. "
         "Rufnummern immer als zusammenh\u00e4ngende Ziffernfolge, "
         "mit Vorwahl."),
        {"type": "object",
         "properties": {
             "name": {"type": "string",
                      "description": "Name der Person."},
             "nummer": {"type": "string",
                        "description": ("Die Rufnummer mit Vorwahl, "
                                        "etwa 030 1234567.")},
             "art": {"type": "string",
                     "description": ("Nur ausf\u00fcllen, wenn eine "
                                     "Person mehrere Nummern hat und "
                                     "unterschieden werden muss: "
                                     "mobil, privat oder arbeit. Bei "
                                     "einer einzigen Nummer, etwa "
                                     "bei einer Praxis oder einer "
                                     "Firma, wegzulassen - sonst "
                                     "hei\u00dft der Kontakt "
                                     "sp\u00e4ter Urologe Arbeit und "
                                     "muss so gerufen werden.")}},
         "required": ["name", "nummer"]},
        _buch_eintragen)

    def _buch_loeschen(eingabe):
        import assi_telefonbuch as BUCH
        name = (eingabe.get("name") or "").strip()
        anzahl, namen = BUCH.loeschen(name)

        if anzahl == 1:
            return {"daten": {"geloescht": namen[0]},
                    "anzeige": None}
        if namen:
            return {"daten": {"geloescht": None,
                              "mehrere": namen,
                              "hinweis": ("Es passt mehr als einer. "
                                          "Frage nach, wer gemeint "
                                          "ist. Gel\u00f6scht wurde "
                                          "nichts.")},
                    "anzeige": None}
        return {"daten": {"geloescht": None,
                          "hinweis": "Den Namen gibt es nicht."},
                "anzeige": None}

    WERKZEUGE.anmelden(
        "telefonbuch_loeschen",
        ("L\u00f6scht einen Kontakt. Passt mehr als einer, wird "
         "nichts gel\u00f6scht und nachgefragt."),
        {"type": "object",
         "properties": {
             "name": {"type": "string",
                      "description": "Name des Kontakts."}},
         "required": ["name"]},
        _buch_loeschen)

    # ------------------------------------------------ zurueckrufen
    # PATCH-MARKE: rueckruf-werkzeug-zwei-12-august

    def _zurueckrufen(eingabe):
        """Ruft einen offenen Anrufer von heute zurueck.

        Ohne Angabe gilt der neueste - ruf zurueck meint den, der
        gerade angerufen hat."""
        import assi_anrufe as ANRUFE
        import assi_telefonbuch as BUCH

        telefon = getattr(fenster, "telefon", None)
        if telefon is None:
            return {"daten": {"fehler": "Das Telefon ist nicht "
                                        "bereit."},
                    "anzeige": None}
        if getattr(telefon, "im_gespraech", False):
            return {"daten": {"fehler": "Es l\u00e4uft schon ein "
                                        "Gespr\u00e4ch."},
                    "anzeige": None}

        offen = ANRUFE.offene()
        if not offen:
            return {"daten": {"fehler": "Es liegt kein Anruf zum "
                                        "Zur\u00fcckrufen vor."},
                    "anzeige": None}

        eintrag = None
        platz = eingabe.get("welcher")
        wen = (eingabe.get("wen") or "").strip().lower()

        if platz:
            try:
                platz = int(platz)
            except Exception:
                platz = None
            eintrag = ANRUFE.nach_nummer(platz) if platz else None
            if eintrag is None:
                # Nicht auf den ersten zurueckfallen. Wer den
                # dritten meint und den ersten bekommt, ruft
                # einen Fremden an.
                return {"daten": {
                    "gefunden": False,
                    "wieviele": len(offen),
                    "hinweis": ("So viele Anrufe liegen nicht vor. "
                                "Sag kurz, wie viele es sind.")},
                    "anzeige": None}
        elif wen:
            for e in offen:
                if wen in (e.get("name") or "").lower():
                    eintrag = e
                    break
            if eintrag is None:
                return {"daten": {
                    "gefunden": False,
                    "gesucht": eingabe.get("wen"),
                    "angerufen_haben": [ANRUFE._wer(e) for e in offen],
                    "hinweis": ("Der steht nicht unter den offenen "
                                "Anrufen. Sag kurz, wer angerufen "
                                "hat.")},
                    "anzeige": None}
        else:
            eintrag = offen[0]

        nummer = (eintrag.get("nummer") or "").strip()
        if not nummer:
            # Unterdrueckte Nummer. Dorthin fuehrt kein Rueckweg,
            # und das muss gesagt werden statt still zu scheitern.
            return {"daten": {"fehler": ("Der hat seine Nummer nicht "
                                         "gezeigt. Zur\u00fcckrufen "
                                         "geht da nicht.")},
                    "anzeige": None}

        nummer = BUCH.waehlbar(nummer)
        name = eintrag.get("name") or ""

        return {
            "daten": {"gefunden": True,
                      "name": name or nummer,
                      "nummer": nummer,
                      "hinweis": ("Es wird noch nicht gew\u00e4hlt. "
                                  "Das System fragt selbst nach. "
                                  "Sage nur: Einen Moment. Sage "
                                  "nicht, dass du anrufst.")},
            "anzeige": ("anruf_nummer", nummer, name or nummer),
        }

    WERKZEUGE.anmelden(
        "zurueckrufen",
        ("Ruft jemanden zur\u00fcck, der heute angerufen hat. "
         "Benutze dieses Werkzeug bei jedem Wunsch zur\u00fcckzurufen. "
         "Ohne Angabe wird der neueste offene Anruf gew\u00e4hlt."),
        {"type": "object",
         "properties": {
             "welcher": {
                 "type": "integer",
                 "description": (
                     "Die Stelle in der Liste, gez\u00e4hlt ab 1. "
                     "Der erste ist der neueste Anruf. "
                     "Ruf den ersten zur\u00fcck ergibt 1. "
                     "Ruf den zweiten zur\u00fcck ergibt 2. "
                     "Ruf zur\u00fcck ohne Zahl l\u00e4sst das "
                     "Feld leer.")},
             "wen": {
                 "type": "string",
                 "description": (
                     "Nur ausf\u00fcllen, wenn statt einer Stelle "
                     "ein Name genannt wird. "
                     "Ruf Bernd zur\u00fcck ergibt wen gleich "
                     "Bernd.")}}},
        _zurueckrufen)

    log("Telefonwerkzeuge angemeldet.")
