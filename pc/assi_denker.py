"""Assistenz - der Gespraechsfuehrer.

Bisher war es umgekehrt: Erst pruefte eine lange Kette von
Mustern, ob ein Modul zustaendig ist, und nur was durchfiel kam
zum Sprachmodell. Das hatte einen Preis, den der Benutzer am 9. August
klar benannt hat - jeder Satz steht irgendwo im Quelltext, und
das hoert man. Es liest ab.

Hier fuehrt das Modell das Gespraech und ruft die Module als
Werkzeuge. Es bekommt Zahlen zurueck und formuliert selbst. Kein
Satz wird mehr abgelesen, keine Wortliste entscheidet mehr, ob
Wetterdaten eine Stadt ist.

Was bedient wird, bleibt ortsfest: annehmen, auflegen, Timer,
Uhrzeit. Was gefragt wird, darf denken.

DER ANBIETER IST FREI WAEHLBAR

OpenAI, Anthropic, Gemini, Groq, Mistral und die meisten anderen
sprechen dasselbe Schema. Deshalb steht hier kein Anbieter fest
im Code, sondern eine Liste in anbieter.json. Ein neuer Anbieter
ist ein neuer Eintrag - keine Zeile Code.

DER NEUTRALE VERLAUF

Ein Werkzeuggespraech besteht aus mindestens drei Zuegen: Das
Modell will ein Werkzeug, das Programm fuehrt es aus, das Modell
formuliert aus dem Ergebnis. Damit der zweite Zug ueberhaupt
moeglich ist, muss der Verlauf mehr tragen koennen als Text.

Die drei Anbieter machen das jeder anders. Deshalb wird der
Verlauf hier einmal neutral gefuehrt und erst beim Bauen der
Anfrage in das jeweilige Schema uebersetzt. Wer einen vierten
Anbieter ergaenzt, schreibt zwei Funktionen und faesst nichts
Bestehendes an.

Ein Eintrag im neutralen Verlauf ist eines von dreien:

    {"rolle": "nutzer",   "text": "wie wird das Wetter"}

    {"rolle": "modell",   "text": "",
     "rufe": [{"kennung": "abc", "name": "wetter",
               "eingabe": {"tage": 14}}]}

    {"rolle": "werkzeug", "kennung": "abc", "name": "wetter",
     "ergebnis": "..."}

Die Kennung verbindet Ruf und Ergebnis. Anthropic und OpenAI
verlangen sie, Gemini ordnet ueber den Namen zu - deshalb wird
sie dort weggelassen und trotzdem mitgefuehrt.
"""

import json
import os
import time
import urllib.request
import urllib.error

from assi_einstellungen import basis, lade_env, lade_einstellungen

try:
    from assi_ohr import log
except Exception:  # pragma: no cover
    def log(text, art="info"):
        print(text)


ANBIETER_DATEI = os.path.join(basis(), "anbieter.json")


# Ohne Datei diese Vorgaben. Sie decken die vier Schluessel ab,
# die schon in der .env liegen.
#
# schema unterscheidet nur drei Familien:
#   openai     - OpenAI, Groq, Mistral, DeepSeek, viele andere
#   anthropic  - Claude
#   gemini     - Google
VORGABE = [
    {
        # Seit 8.12.2026 der Hauptweg (wie HAUSGEMACHT): 8 s Frist,
        # knappe Gespraechsantworten.
        "name": "OpenRouter Mistral",
        "schema": "openai",
        "adresse": "https://openrouter.ai/api/v1/chat/completions",
        "modell": "mistralai/mistral-small-2603",
        "schluessel": "OPENROUTER_API_KEY",
        "frist": 8,
        "max_tokens_gespraech": 200,
    },
    {
        "name": "Claude Sonnet",
        "schema": "anthropic",
        "adresse": "https://api.anthropic.com/v1/messages",
        "modell": "claude-sonnet-4-5",
        "schluessel": "ANTHROPIC_API_KEY",
    },
    {
        "name": "Claude Haiku",
        "schema": "anthropic",
        "adresse": "https://api.anthropic.com/v1/messages",
        "modell": "claude-haiku-4-5-20251001",
        "schluessel": "ANTHROPIC_API_KEY",
    },
    {
        "name": "Gemini Flash",
        "schema": "gemini",
        "adresse": ("https://generativelanguage.googleapis.com/"
                    "v1beta/models/gemini-2.5-flash:generateContent"),
        "modell": "gemini-2.5-flash",
        "schluessel": "GEMINI_API_KEY",
    },
    {
        "name": "OpenAI GPT",
        "schema": "openai",
        "adresse": "https://api.openai.com/v1/chat/completions",
        "modell": "gpt-4o",
        "schluessel": "OPENAI_API_KEY",
    },
    {
        "name": "DeepSeek",
        "schema": "openai",
        "adresse": "https://api.deepseek.com/v1/chat/completions",
        "modell": "deepseek-chat",
        "schluessel": "DEEPSEEK_API_KEY",
    },
]


def alle_anbieter():
    """Die Liste aller eingetragenen Anbieter.

    Fehlt die Datei, wird sie mit den Vorgaben angelegt. So hat
    der Benutzer beim ersten Oeffnen der Einstellungen etwas zu waehlen
    und muss nicht erst eine Datei von Hand bauen."""
    if not os.path.isfile(ANBIETER_DATEI):
        try:
            with open(ANBIETER_DATEI, "w", encoding="utf-8") as f:
                json.dump(VORGABE, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log("anbieter.json anlegen: %s" % e, "warning")
        return list(VORGABE)
    try:
        with open(ANBIETER_DATEI, "r", encoding="utf-8") as f:
            daten = json.load(f)
        if isinstance(daten, list) and daten:
            return daten
    except Exception as e:
        log("anbieter.json lesen: %s" % e, "warning")
    return list(VORGABE)


def anbieter_speichern(liste):
    """Schreibt die Anbieterliste zurueck."""
    with open(ANBIETER_DATEI, "w", encoding="utf-8") as f:
        json.dump(liste, f, ensure_ascii=False, indent=2)


def gewaehlter_anbieter():
    """Der Anbieter, der gerade gilt.

    Steht in einstellungen.json unter denker. Ist dort nichts
    eingetragen oder fehlt der Schluessel dazu, wird der erste
    genommen, fuer den ein Schluessel vorliegt - ein Assistent,
    der wegen einer fehlenden Einstellung gar nicht mehr
    antwortet, waere schlimmer als einer mit dem falschen
    Modell."""
    liste = alle_anbieter()
    daten = lade_einstellungen()
    gewuenscht = (daten.get("denker") or {}).get("anbieter")

    if gewuenscht:
        for eintrag in liste:
            if eintrag.get("name") == gewuenscht:
                if _schluessel_von(eintrag):
                    return eintrag
                log("Anbieter %s hat keinen Schluessel." % gewuenscht,
                    "warning")
                break

    for eintrag in liste:
        if _schluessel_von(eintrag):
            return eintrag
    return None


def ausweich_anbieter(ausser=None):
    """Der Anbieter, der einspringt, wenn der gewaehlte ausfaellt.

    Steht in einstellungen.json unter denker, Schluessel
    ausweich. Ist dort nichts eingetragen, gibt es keinen
    Ausweich - dann meldet der Assistent den Ausfall, statt
    stillschweigend irgendwen zu nehmen."""
    name = (lade_einstellungen().get("denker") or {}).get("ausweich")
    if not name:
        return None
    if ausser is not None and name == ausser.get("name"):
        return None
    for eintrag in alle_anbieter():
        if eintrag.get("name") == name and _schluessel_von(eintrag):
            return eintrag
    log("Ausweichanbieter %s hat keinen Schluessel." % name, "warning")
    return None


def _schluessel_von(eintrag):
    """Der Zugangsschluessel eines Anbieters aus der .env."""
    name = (eintrag or {}).get("schluessel") or ""
    if not name:
        return ""
    wert = (lade_env() or {}).get(name) or os.environ.get(name) or ""
    if not wert.strip() and name == "OPENROUTER_API_KEY":
        # Auch die Schluesseldatei im Konfigurationsordner (nur lesen).
        import assi_openrouter
        wert = assi_openrouter.schluessel()
    return wert.strip()


def anbieter_mit_schluessel():
    """Nur die Anbieter, fuer die ein Schluessel vorliegt.

    Fuer die Auswahlliste in den Einstellungen: Einen Anbieter
    anzubieten, der mangels Schluessel nicht antworten kann,
    waere eine Falle."""
    return [e for e in alle_anbieter() if _schluessel_von(e)]


# ------------------------------------------- Verlauf bauen

def zug_nutzer(text):
    """Ein Zug des Nutzers fuer den neutralen Verlauf."""
    return {"rolle": "nutzer", "text": text or ""}


def zug_modell(text, rufe=None):
    """Ein Zug des Modells, gegebenenfalls mit Werkzeugrufen.

    Wird nach jeder Antwort in den Verlauf gehaengt - auch dann,
    wenn nur Werkzeuge gerufen wurden und kein Text kam. Fehlt
    dieser Zug, findet der naechste Zug kein Gegenstueck zu
    seinem Ergebnis, und Anthropic wie OpenAI weisen die Anfrage
    mit einem Fehler zurueck."""
    return {"rolle": "modell", "text": text or "",
            "rufe": list(rufe or [])}


def zug_werkzeug(kennung, name, ergebnis):
    """Das Ergebnis eines ausgefuehrten Werkzeugs.

    Das Ergebnis wird als Text gefuehrt. Kommt ein Woerterbuch
    oder eine Liste herein, wird sie als JSON gesetzt - Zahlen
    kommen so unverfaelscht beim Modell an, statt vorher in
    einen Satz gegossen zu werden, den es dann nur noch
    abschreiben koennte."""
    if not isinstance(ergebnis, str):
        try:
            ergebnis = json.dumps(ergebnis, ensure_ascii=False)
        except Exception:
            ergebnis = str(ergebnis)
    return {"rolle": "werkzeug", "kennung": kennung or "",
            "name": name or "", "ergebnis": ergebnis}


# --------------------------------------------------- Anfrage

def frage(text=None, systemtext="", verlauf=None, werkzeuge=None,
          zeitlimit=45, gespraech=False):
    """Stellt eine Frage an den gewaehlten Anbieter.

    text darf leer bleiben. Dann zaehlt allein der Verlauf - so
    laeuft die zweite Runde, in der das Modell aus einem
    Werkzeugergebnis formuliert.

    Zurueck kommt ein Woerterbuch:
        text       die Antwort als Text, oder leer
        rufe       Liste gewuenschter Werkzeuge, je mit
                   kennung, name und eingabe
        werkzeug   Name des ersten Werkzeugs, oder None
        eingabe    dessen Argumente als Woerterbuch
        fehler     Fehlertext, oder None

    werkzeug und eingabe stehen nur der Bequemlichkeit halber
    daneben. Wer mehrere Rufe verarbeiten will, nimmt rufe -
    alle drei Anbieter koennen in einem Zug mehrere Werkzeuge
    verlangen."""
    zuege = list(verlauf or [])
    if text:
        zuege.append(zug_nutzer(text))
    if not zuege:
        return _leer("Es lag keine Frage vor.")

    eintrag = gewaehlter_anbieter()
    if eintrag is None:
        return _leer("Ich habe kein Sprachmodell mit gültigem Schlüssel.")

    ergebnis = _einmal(eintrag, systemtext, zuege, werkzeuge, zeitlimit,
                       gespraech)
    if not ergebnis.get("fehler"):
        ergebnis["anbieter"] = eintrag.get("name")
        ergebnis["ausgewichen"] = False
        return ergebnis

    # Eine Stufe, nicht mehr. Wer sich durch vier Anbieter
    # hangelt, wartet eine Minute auf eine Antwort und weiss
    # am Ende nicht, wer geredet hat. Faellt auch der Ausweich
    # aus, ist etwas Grundsaetzliches kaputt - dann gehoert das
    # gesagt, nicht ueberdeckt.
    ausweich = ausweich_anbieter(ausser=eintrag)
    if ausweich is None:
        ergebnis["anbieter"] = eintrag.get("name")
        ergebnis["ausgewichen"] = False
        return ergebnis

    log("%s faellt aus, weiche auf %s aus." %
        (eintrag.get("name"), ausweich.get("name")), "warning")

    zweiter = _einmal(ausweich, systemtext, zuege, werkzeuge, zeitlimit,
                      gespraech)
    zweiter["anbieter"] = ausweich.get("name")
    zweiter["ausgewichen"] = True
    if zweiter.get("fehler"):
        zweiter["fehler"] = ("Weder " + str(eintrag.get("name")) +
                             " noch " + str(ausweich.get("name")) +
                             " antworten.")
    return zweiter


def _einmal(eintrag, systemtext, zuege, werkzeuge, zeitlimit,
            gespraech=False):
    """Ein einzelner Versuch bei einem bestimmten Anbieter.

    Misst die Dauer und schreibt Anbieter und Millisekunden ins Log
    (nie den Gespraechstext)."""
    start = time.time()
    ergebnis = _einmal_roh(eintrag, systemtext, zuege, werkzeuge,
                           zeitlimit, gespraech)
    log("Denken: Anbieter %s, %d ms%s" % (
        eintrag.get("name"), round((time.time() - start) * 1000),
        ", Fehler" if ergebnis.get("fehler") else ""))
    return ergebnis


def _einmal_roh(eintrag, systemtext, zuege, werkzeuge, zeitlimit,
                gespraech=False):
    # Eine eigene Frist im Eintrag (OpenRouter: 8 s) ersetzt die
    # allgemeine.
    try:
        if eintrag.get("frist"):
            zeitlimit = float(eintrag["frist"])
    except (TypeError, ValueError):
        pass
    schluessel = _schluessel_von(eintrag)
    schema = (eintrag.get("schema") or "openai").lower()

    try:
        if schema == "anthropic":
            anfrage = _bau_anthropic(eintrag, schluessel, systemtext,
                                     zuege, werkzeuge)
        elif schema == "gemini":
            anfrage = _bau_gemini(eintrag, schluessel, systemtext,
                                  zuege, werkzeuge)
        else:
            anfrage = _bau_openai(eintrag, schluessel, systemtext,
                                  zuege, werkzeuge, gespraech)
    except Exception as e:
        log("Anfrage bauen: %s" % e, "error")
        return _leer("Ich konnte die Anfrage nicht zusammenstellen.")

    try:
        with urllib.request.urlopen(anfrage, timeout=zeitlimit) as roh:
            ergebnis = json.loads(
                roh.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        leib = ""
        try:
            leib = e.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        log("%s meldet %s: %s" % (eintrag.get("name"), e.code, leib),
            "error")
        return _leer("Das Sprachmodell antwortet nicht.")
    except Exception as e:
        log("%s: %s" % (eintrag.get("name"), e), "error")
        return _leer("Ich komme gerade nicht an das Sprachmodell.")

    try:
        if schema == "anthropic":
            gelesen = _lies_anthropic(ergebnis)
        elif schema == "gemini":
            gelesen = _lies_gemini(ergebnis)
        else:
            gelesen = _lies_openai(ergebnis)
    except Exception as e:
        log("Antwort lesen: %s" % e, "error")
        return _leer("Die Antwort war nicht lesbar.")

    rufe = gelesen.get("rufe") or []
    gelesen["werkzeug"] = rufe[0]["name"] if rufe else None
    gelesen["eingabe"] = rufe[0]["eingabe"] if rufe else {}
    gelesen["fehler"] = None

    # Eine leere Antwort ohne Werkzeugruf ist auch ein Ausfall.
    # Sie faellt sonst nicht auf: kein Fehler im Log, nur Stille -
    # und Stille ist die schlechteste Rueckmeldung.
    if not gelesen.get("text") and not rufe:
        gelesen["fehler"] = "Es kam keine Antwort zurück."
    return gelesen


def _leer(fehler):
    return {"text": "", "rufe": [], "werkzeug": None,
            "eingabe": {}, "fehler": fehler,
            "anbieter": None, "ausgewichen": False}


# --------------------------------------------------- Anthropic

def _bau_anthropic(eintrag, schluessel, systemtext, zuege, werkzeuge):
    nachrichten = []
    for zug in zuege[-40:]:
        rolle = zug.get("rolle")

        if rolle == "nutzer":
            nachrichten.append({"role": "user",
                                "content": zug.get("text", "")})

        elif rolle == "modell":
            teile = []
            if zug.get("text"):
                teile.append({"type": "text", "text": zug["text"]})
            for ruf in zug.get("rufe") or []:
                teile.append({"type": "tool_use",
                              "id": ruf.get("kennung") or "ruf",
                              "name": ruf.get("name"),
                              "input": ruf.get("eingabe") or {}})
            if teile:
                nachrichten.append({"role": "assistant",
                                    "content": teile})

        elif rolle == "werkzeug":
            # Ergebnisse gehen bei Anthropic als Nutzerzug, mit
            # der Kennung des Rufs. Mehrere Ergebnisse
            # hintereinander werden in denselben Zug gelegt,
            # sonst kaeme zwischen zwei Nutzerzuegen kein
            # Modellzug - das weist die Schnittstelle ab.
            block = {"type": "tool_result",
                     "tool_use_id": zug.get("kennung") or "ruf",
                     "content": zug.get("ergebnis", "")}
            if (nachrichten and nachrichten[-1]["role"] == "user"
                    and isinstance(nachrichten[-1]["content"], list)):
                nachrichten[-1]["content"].append(block)
            else:
                nachrichten.append({"role": "user",
                                    "content": [block]})

    inhalt = {
        "model": eintrag.get("modell"),
        "max_tokens": 1500,
        "messages": nachrichten,
    }
    if systemtext:
        inhalt["system"] = systemtext
    if werkzeuge:
        inhalt["tools"] = [
            {"name": w["name"],
             "description": w["beschreibung"],
             "input_schema": w["felder"]}
            for w in werkzeuge]

    return urllib.request.Request(
        eintrag.get("adresse"),
        data=json.dumps(inhalt).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "x-api-key": schluessel,
                 "anthropic-version": "2023-06-01"},
        method="POST")


def _lies_anthropic(ergebnis):
    text = ""
    rufe = []
    for teil in ergebnis.get("content") or []:
        if teil.get("type") == "text":
            text += teil.get("text") or ""
        elif teil.get("type") == "tool_use":
            rufe.append({"kennung": teil.get("id") or "ruf",
                         "name": teil.get("name"),
                         "eingabe": teil.get("input") or {}})
    return {"text": text.strip(), "rufe": rufe}


# --------------------------------------------------- Gemini

def _bau_gemini(eintrag, schluessel, systemtext, zuege, werkzeuge):
    inhalte = []
    for zug in zuege[-40:]:
        rolle = zug.get("rolle")

        if rolle == "nutzer":
            inhalte.append({"role": "user",
                            "parts": [{"text": zug.get("text", "")}]})

        elif rolle == "modell":
            teile = []
            if zug.get("text"):
                teile.append({"text": zug["text"]})
            for ruf in zug.get("rufe") or []:
                teile.append({"functionCall": {
                    "name": ruf.get("name"),
                    "args": ruf.get("eingabe") or {}}})
            if teile:
                inhalte.append({"role": "model", "parts": teile})

        elif rolle == "werkzeug":
            # Gemini kennt keine Kennung und ordnet ueber den
            # Namen zu. Das Ergebnis kommt als Nutzerzug.
            teil = {"functionResponse": {
                "name": zug.get("name"),
                "response": {"ergebnis": zug.get("ergebnis", "")}}}
            if (inhalte and inhalte[-1]["role"] == "user"
                    and "functionResponse" in (inhalte[-1]["parts"] or [{}])[0]):
                inhalte[-1]["parts"].append(teil)
            else:
                inhalte.append({"role": "user", "parts": [teil]})

    erzeugung = {
        "maxOutputTokens": 1500,
        "temperature": 0.7,
    }
    # Ohne Werkzeuge kostet Nachdenken nur Zeit. Mit Werkzeugen
    # ist es noetig: Bei abgeschaltetem Nachdenken rief Gemini in
    # der Probe am 10. August gar kein Werkzeug, sondern fragte
    # zurueck, fuer welchen Ort es das Wetter holen solle.
    if not werkzeuge:
        erzeugung["thinkingConfig"] = {"thinkingBudget": 0}

    inhalt = {
        "contents": inhalte,
        "generationConfig": erzeugung,
    }
    if systemtext:
        inhalt["systemInstruction"] = {"parts": [{"text": systemtext}]}
    if werkzeuge:
        inhalt["tools"] = [{"function_declarations": [
            {"name": w["name"],
             "description": w["beschreibung"],
             "parameters": w["felder"]}
            for w in werkzeuge]}]
        inhalt["toolConfig"] = {
            "functionCallingConfig": {"mode": "AUTO"}}

    return urllib.request.Request(
        eintrag.get("adresse"),
        data=json.dumps(inhalt).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "x-goog-api-key": schluessel},
        method="POST")


def _lies_gemini(ergebnis):
    text = ""
    rufe = []
    zaehler = 0
    for kandidat in ergebnis.get("candidates") or []:
        for teil in (kandidat.get("content") or {}).get("parts") or []:
            if "text" in teil:
                text += teil.get("text") or ""
            ruf = teil.get("functionCall")
            if ruf:
                zaehler += 1
                rufe.append({"kennung": "ruf%d" % zaehler,
                             "name": ruf.get("name"),
                             "eingabe": ruf.get("args") or {}})
    return {"text": text.strip(), "rufe": rufe}


# --------------------------------------------------- OpenAI

def _bau_openai(eintrag, schluessel, systemtext, zuege, werkzeuge,
                gespraech=False):
    nachrichten = []
    if systemtext:
        nachrichten.append({"role": "system", "content": systemtext})

    for zug in zuege[-40:]:
        rolle = zug.get("rolle")

        if rolle == "nutzer":
            nachrichten.append({"role": "user",
                                "content": zug.get("text", "")})

        elif rolle == "modell":
            nachricht = {"role": "assistant",
                         "content": zug.get("text") or None}
            rufe = zug.get("rufe") or []
            if rufe:
                nachricht["tool_calls"] = [
                    {"id": r.get("kennung") or "ruf",
                     "type": "function",
                     "function": {
                         "name": r.get("name"),
                         "arguments": json.dumps(
                             r.get("eingabe") or {},
                             ensure_ascii=False)}}
                    for r in rufe]
            if nachricht.get("content") or nachricht.get("tool_calls"):
                nachrichten.append(nachricht)

        elif rolle == "werkzeug":
            # Jedes Ergebnis ist bei OpenAI ein eigener Zug mit
            # der Kennung des Rufs.
            nachrichten.append({"role": "tool",
                                "tool_call_id": zug.get("kennung") or "ruf",
                                "content": zug.get("ergebnis", "")})

    inhalt = {
        "model": eintrag.get("modell"),
        "messages": nachrichten,
        "max_tokens": 1500,
    }
    # Gespraechsantworten knapp halten (OpenRouter-Eintrag, wie bei
    # HAUSGEMACHT), andere Aufrufe behalten die volle Grenze.
    if gespraech and eintrag.get("max_tokens_gespraech"):
        inhalt["max_tokens"] = int(eintrag["max_tokens_gespraech"])
    if werkzeuge:
        inhalt["tools"] = [
            {"type": "function",
             "function": {"name": w["name"],
                          "description": w["beschreibung"],
                          "parameters": w["felder"]}}
            for w in werkzeuge]

    return urllib.request.Request(
        eintrag.get("adresse"),
        data=json.dumps(inhalt).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + schluessel},
        method="POST")


def _lies_openai(ergebnis):
    text = ""
    rufe = []
    for wahl in ergebnis.get("choices") or []:
        nachricht = wahl.get("message") or {}
        text += nachricht.get("content") or ""
        for ruf in nachricht.get("tool_calls") or []:
            fkt = ruf.get("function") or {}
            roh = fkt.get("arguments") or "{}"
            try:
                eingabe = json.loads(roh)
            except Exception:
                eingabe = {}
            rufe.append({"kennung": ruf.get("id") or "ruf",
                         "name": fkt.get("name"),
                         "eingabe": eingabe})
    return {"text": text.strip(), "rufe": rufe}


if __name__ == "__main__":
    print("Anbieter mit Schluessel:")
    for e in anbieter_mit_schluessel():
        print("  -", e.get("name"), "/", e.get("modell"))
    gewaehlt = gewaehlter_anbieter()
    print()
    print("Gewaehlt:", gewaehlt.get("name") if gewaehlt else "keiner")
