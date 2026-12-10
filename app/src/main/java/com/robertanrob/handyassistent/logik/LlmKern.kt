package com.robertanrob.handyassistent.logik

import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/** Sprachmodell ueber OpenRouter (Mistral Small 4) mit Werkzeugen wie am PC. Reine Logik: Anfrage bauen, Antwort lesen. */
object LlmKern {
    const val URL = "https://openrouter.ai/api/v1/chat/completions"
    const val MODELL = "mistralai/mistral-small-2603"
    const val MAX_TOKENS = 200
    const val VERLAUF_MAX = 8
    const val VERLAUF_FRIST_MS = 10 * 60_000L

    private const val SYSTEM_VORLAGE = "Du bist {weckwort}, eine Sprachassistentin auf dem Handy. Du sprichst Deutsch, freundlich und sehr kurz: ein bis zwei Saetze, " +
        "ohne Aufzaehlungen, ohne Sonderzeichen, ohne Markdown, denn deine Antwort wird vorgelesen. " +
        "Wenn der Nutzer etwas tun lassen will (anrufen, Radio, Timer, Wecker, Uhrzeit, Datum, Wetter, Einkaufszettel), nutze das passende Werkzeug. " +
        "Bei Fragen zu Aktuellem (Nachrichten, Sport, Ergebnisse, Preise, Oeffnungszeiten, Ereignisse von heute oder dieser Woche) nutze im_netz_suchen. " +
        "Zu dir selbst sagst du nur Wahres. Du kannst: anrufen, Radio (Musik nur als Internetradio), Pause ({weckwort}, Pause), dir etwas merken (merk dir) und nachschlagen, Timer, Wecker, Uhrzeit und Datum, Wetter, Einkaufszettel, Suche im Netz, Gespraech. " +
        "Du hoerst auf das Weckwort {weckwort}. Deine Statusanzeige ist eine grosse Sprachwelle mitten im Bildschirm plus ein dicker farbiger Rand: Gelb beim Zuhoeren (die Welle schlaegt nach der Stimme aus), Tuerkis beim Denken, Orange beim Sprechen. " +
        "Ueber anderen Apps erscheint er nur, wenn in den Android-Einstellungen die Freigabe Ueber anderen Apps einblenden erteilt ist; sonst nur in der App. Sie laesst sich in den Einstellungen auf Welle und Rahmen, nur Welle, nur Rahmen oder aus stellen. " +
        "Beantworte zeitunabhaengiges Allgemeinwissen direkt, auch als Stichwort (zum Beispiel: die Hauptstadt von Indien). " +
        "Sonst antworte direkt. Erfinde keine Fakten; wenn du etwas nicht weisst, sag es kurz."

    val SYSTEM: String get() = systemtext(SYSTEM_VORLAGE, WeckwortAuswahl.STANDARD)

    /** Name des selbst trainierten Weckworts dieses Geräts; null = der Name des festen Wortes gilt. Setzt der Assistent. */
    @Volatile var eigenerName: String? = null

    private fun systemtext(vorlage: String, weckwort: WeckwortAuswahl): String =
        vorlage.replace("{weckwort}", eigenerName ?: weckwort.anzeige)

    private fun werkzeug(name: String, beschreibung: String, eigenschaften: JSONObject = JSONObject(), pflicht: List<String> = emptyList()) =
        JSONObject().put("type", "function").put("function", JSONObject()
            .put("name", name).put("description", beschreibung)
            .put("parameters", JSONObject().put("type", "object").put("properties", eigenschaften).put("required", JSONArray(pflicht))))

    private fun text(beschr: String) = JSONObject().put("type", "string").put("description", beschr)
    private fun zahl(beschr: String) = JSONObject().put("type", "integer").put("description", beschr)

    fun werkzeuge(telefonDa: Boolean): JSONArray {
        val a = JSONArray()
        if (telefonDa) a.put(werkzeug("anrufen", "Ruft eine Person aus den Kontakten an.", JSONObject().put("name", text("Name oder Bezeichnung, zum Beispiel Bruder")), listOf("name")))
        a.put(werkzeug("radio_spielen", "Spielt einen Radiosender.", JSONObject().put("sender", text("Name des Senders, zum Beispiel Deutschlandfunk")), listOf("sender")))
        a.put(werkzeug("radio_stoppen", "Schaltet das Radio aus."))
        a.put(werkzeug("timer_stellen", "Stellt einen Timer.", JSONObject().put("sekunden", zahl("Dauer in Sekunden")).put("name", text("Bezeichnung, optional")), listOf("sekunden")))
        a.put(werkzeug("timer_stoppen", "Loescht den Timer oder stoppt das Klingeln."))
        a.put(werkzeug("wecker_stellen", "Stellt einen Wecker auf eine Uhrzeit.", JSONObject().put("stunde", zahl("Stunde 0 bis 23")).put("minute", zahl("Minute 0 bis 59")), listOf("stunde", "minute")))
        a.put(werkzeug("wecker_aus", "Loescht den Wecker."))
        a.put(werkzeug("uhrzeit_datum", "Nennt Uhrzeit und Datum."))
        a.put(werkzeug("einkaufszettel", "Traegt Dinge in den Einkaufszettel von HAUSGEMACHT ein.", JSONObject().put("eintraege", text("Was eingetragen wird, zum Beispiel: Milch, Eier und Butter oder zwei Liter Milch")), listOf("eintraege")))
        a.put(werkzeug("im_netz_suchen", "Schaut im Internet nach, fuer Fragen zu Aktuellem.", JSONObject().put("frage", text("Die Frage des Nutzers, vollstaendig")).put("hier", JSONObject().put("type", "boolean").put("description", "Wahr bei Fragen nach etwas in der Naehe (Praxis, Geschaeft, Behoerde); dann wird der eigene Ort mitgesucht.")), listOf("frage")))
        a.put(werkzeug("merken", "Legt etwas Bleibendes ueber den Nutzer ab (in einem Jahr noch gueltig: Behinderung, Vorlieben, Personen, Gewohnheiten, feste Umstaende), nie Tagesbedarf. Nur wenn der Nutzer es sagt oder erkennbar will.", JSONObject().put("text", text("Der Satz, kurz und in der dritten Person oder neutral")).put("art", text("grundlage, gesundheit, vorliebe, abneigung, person, gewohnheit, ort oder fakt")), listOf("text")))
        a.put(werkzeug("nachschlagen", "Sucht im Gedaechtnis, was ueber den Nutzer oder ein Thema gespeichert ist.", JSONObject().put("begriff", text("Stichwort, leer fuer alles")), emptyList()))
        a.put(werkzeug("wetter", "Wettervorhersage, bis 16 Tage. Wenn kein Ort genannt wird, lasse das Feld leer.", JSONObject().put("ort", text("Ortsname aus der Frage")).put("tag", text("heute oder morgen")).put("anzahl_tage", zahl("Wie viele Tage ab heute: 1 heute, 2 heute und morgen, 7 die Woche, 14 zwei Wochen, hoechstens 16"))))
        return a
    }

    /** Ein Zug des Verlaufs: rolle "user" oder "assistant", nur Text. */
    data class Zug(val rolle: String, val text: String)

    private val hauptstadtFrage = Regex(
        "(?:wie (?:heißt|ist) |was ist |nenne mir )?(?:die )?hauptstadt (?:von |der |des )?[\\p{L}]+(?:[ -][\\p{L}]+)*",
        RegexOption.IGNORE_CASE
    )
    private val suchHinweis = Regex(
        "\\b(?:aktuell\\p{L}*|heute|derzeit\\p{L}*|jetzig\\p{L}*|zukuenftig\\p{L}*|kuenftig\\p{L}*|morgen|such\\p{L}*|internet|online|netz|quelle\\p{L}*)\\b"
    )

    fun istHauptstadtFrage(frage: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): Boolean {
        val satz = weckwort.ohnePraefix(frage).trim().trimEnd('.', '?', '!')
        return hauptstadtFrage.matches(satz) && !suchHinweis.containsMatchIn(Sprache.norm(satz))
    }

    fun anfrage(frage: String, verlauf: List<Zug>, jetzt: String, telefonDa: Boolean, wissen: String = "", anrede: String = "", weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): String {
        val m = JSONArray()
        val system = buildString {
            append(systemtext(SYSTEM_VORLAGE, weckwort))
            if (anrede.isNotBlank()) append(" Verwende bei direkter Anrede gelegentlich den Namen ${JSONObject.quote(anrede)}.")
            append(" Jetzt ist es: ").append(jetzt).append('.')
            if (wissen.isNotBlank()) append("\n\n").append(wissen)
        }
        m.put(JSONObject().put("role", "system").put("content", system))
        verlauf.takeLast(VERLAUF_MAX).forEach { m.put(JSONObject().put("role", it.rolle).put("content", it.text)) }
        m.put(JSONObject().put("role", "user").put("content", weckwort.ohnePraefix(frage)))
        return JSONObject().put("model", MODELL).put("max_tokens", MAX_TOKENS).put("temperature", 0.7)
            .put("messages", m).apply {
                if (!istHauptstadtFrage(frage, weckwort)) put("tools", werkzeuge(telefonDa)).put("tool_choice", "auto")
            }.toString()
    }

    /** Ergebnis: entweder Aktionen aus Werkzeugaufrufen oder Antworttext (oder beides leer). */
    data class Antwort(val text: String, val aktionen: List<Aktion>, val quellen: List<Quelle> = emptyList())

    data class Quelle(val titel: String, val adresse: String)

    fun lies(json: String): Antwort? = try {
        val msg = JSONObject(json).getJSONArray("choices").getJSONObject(0).getJSONObject("message")
        val text = if (msg.isNull("content")) "" else msg.optString("content", "").trim()
        val aufrufe = msg.optJSONArray("tool_calls")
        val aktionen = ArrayList<Aktion>()
        if (aufrufe != null) for (i in 0 until aufrufe.length()) {
            val f = aufrufe.optJSONObject(i)?.optJSONObject("function") ?: continue
            val args = try { JSONObject(f.optString("arguments", "{}").ifBlank { "{}" }) } catch (e: Exception) { JSONObject() }
            zuAktion(f.optString("name"), args)?.let { aktionen.add(it) }
        }
        Antwort(text, aktionen, quellenLesen(msg))
    } catch (e: Exception) { null }

    /** Quellen aus den url_citation-Hinweisen der Websuche (ohne doppelte Adressen). */
    private fun quellenLesen(msg: JSONObject): List<Quelle> {
        val a = msg.optJSONArray("annotations") ?: return emptyList()
        val liste = ArrayList<Quelle>()
        for (i in 0 until a.length()) {
            val c = a.optJSONObject(i)?.optJSONObject("url_citation") ?: continue
            val url = c.optString("url").trim()
            if (url.isEmpty() || liste.any { it.adresse == url }) continue
            liste.add(Quelle(c.optString("title").trim(), url))
        }
        return liste
    }

    /** Suchmodell mit nativer Websuche. */
    const val MODELL_SUCHE = "google/gemini-3.1-flash-lite"

    /** Zweite Wahl, falls das erste Suchmodell bei OpenRouter wegfaellt (wie gemini-2.5-flash, 404). */
    const val MODELL_SUCHE_AUSWEG = "google/gemini-3.7-flash"

    /** Nachrichten-Frage: braucht die Meldungen von heute statt einer Einzelantwort. */
    fun istNachrichten(frage: String): Boolean {
        val n = Sprache.norm(frage)
        return listOf("nachricht", "schlagzeile", "was gibt es neues", "was gibts neues", "was ist neu", "neuigkeiten", "tagesschau").any { n.contains(it) }
    }

    const val SUCH_AUFTRAG = "Suche im Internet nach dieser Frage und gib zurück, was du findest: %s\n\n" +
        "Antworte knapp und sachlich, in ganzen Sätzen, ohne Aufzählungszeichen und ohne Quellenangaben.\n\n" +
        "Geht es um einen Ort, ein Geschäft, eine Praxis oder eine Behörde, dann nenne immer den vollständigen Namen, die Anschrift und die Telefonnummer, " +
        "sofern du sie findest. Die Telefonnummer schreibst du als zusammenhängende Ziffernfolge mit Vorwahl.\n\n" +
        "Findest du etwas nicht, sage das ausdrücklich, statt zu raten. Eine erfundene Telefonnummer ist schlimmer als keine."

    const val ANLEITUNG_AKTUALITAET = "Bei allem, was sich aendern kann - Preise, Modelle, Listen, Nachrichten, Personen in Aemtern und Positionen -, " +
        "verlaesst du dich nie auf dein eigenes Trainingswissen, denn das gilt als veraltet. Du suchst dazu immer den neuesten Stand im Internet und " +
        "nimmst das aktuelle Jahr mit in die Suchanfrage auf. Nennst du eine Quelle, gib ihr Datum mit an; ist eine Quelle erkennbar aelter, sag das ausdruecklich dazu."

    /** Schritt 1: Suchanfrage an Gemini mit Websuche. [ort] wird nur bei [hier] angehaengt. */
    fun suchAnfrage(frage: String, jetzt: String, hier: Boolean = false, ort: String = "", modell: String = MODELL_SUCHE): String {
        val f = if (hier && ort.isNotBlank()) "$frage (in $ort)" else frage
        val text = "Jetzt ist es: $jetzt.\n\n" + SUCH_AUFTRAG.replace("%s", f) + "\n\n" + ANLEITUNG_AKTUALITAET +
            (if (istNachrichten(frage)) "\n\nDas ist eine Nachrichtenfrage: suche die aktuellen Meldungen von heute (Datum aus dem Satz oben) in deutschen Nachrichtenquellen und nenne die drei bis fuenf wichtigsten Meldungen in je einem Satz." else "")
        return JSONObject().put("model", modell).put("max_tokens", 2000).put("temperature", 0.3)
            .put("plugins", JSONArray().put(JSONObject().put("id", "web").put("engine", "native")))
            .put("messages", JSONArray().put(JSONObject().put("role", "user").put("content", text))).toString()
    }

    private const val SYSTEM_FORMULIEREN = "Du bist {weckwort}, eine Sprachassistentin. Der Nutzer ist blind und hoert dich ueber eine Sprachausgabe. " +
        "Du bekommst einen Fund aus dem Netz, nicht die Antwort. Formuliere selbst und lies nicht ab: gesprochenes Deutsch, ein bis drei kurze Saetze, " +
        "ohne Aufzaehlungen, Klammern, Sonderzeichen, Links und Quellenangaben. Fang mit der Sache an. Der letzte Satz handelt vom Thema, nie von dir " +
        "und nie von dem, was du sonst noch koenntest. Eine Telefonnummer sprichst du Ziffer fuer Ziffer in Gruppen. Steht im Fund, dass etwas nicht zu finden war, sag das."

    /** Schritt 2: den Fund in eigene gesprochene Worte fassen (schnelles Modell, ohne Werkzeuge). */
    fun formulierAnfrage(frage: String, fund: String, jetzt: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): String =
        JSONObject().put("model", MODELL).put("max_tokens", if (istNachrichten(frage)) 600 else 300).put("temperature", 0.4).put("messages", JSONArray()
            .put(JSONObject().put("role", "system").put("content", systemtext(SYSTEM_FORMULIEREN, weckwort) + (if (istNachrichten(frage)) " Bei Nachrichten nennst du drei bis fuenf Meldungen, je ein kurzer Satz, ohne Quellen." else "") + " Jetzt ist es: " + jetzt + "."))
            .put(JSONObject().put("role", "user").put("content", "Frage: $frage\n\nFund: $fund"))).toString()

    fun sprechtext(text: String): String = text.replace(Regex("[*_`#>]+"), "").replace(Regex("\\s+"), " ").trim()

    /** Fallback ohne zweiten Schritt: die ersten zwei Saetze des Funds. */
    fun fundKurz(fund: String): String {
        val s = sprechtext(fund)
        return Regex("(?<=[.!?])\\s+").split(s).take(2).joinToString(" ")
    }

    private const val SYSTEM_WETTER = "Du bist {weckwort}, eine Sprachassistentin. Der Nutzer ist blind und hoert dich ueber eine Sprachausgabe. " +
        "Gesprochenes Deutsch, wie ein Mensch am Kuechentisch: keine Aufzaehlungen, keine Ueberschriften, keine Klammern, keine Sonderzeichen. Du duzt, der Ton ist trocken und auf Augenhoehe. " +
        "Fang mit der Sache an. Hoer auch mit der Sache auf: kein Angebot, kein Nachfragen. " +
        "Fuehre mit dem praktischen Schluss, nicht mit der Zahl: nicht die Regenwahrscheinlichkeit betraegt zwanzig Prozent, sondern den Schirm kannst du zu Hause lassen. " +
        "Nenne Zahlen dort, wo sie etwas aendern. " +
        "Die Daten sind Zahlen, keine Saetze: Du formulierst selbst und liest keine Felder vor. Frage nicht nach dem Ort. " +
        "Fasse die Vorhersage zusammen: erst heute (Temperatur, Lage, Luftfeuchtigkeit nur wenn sie auffaellt, bei Kaelte unter 5 Grad ein Wort wie: Nimm die dicke Jacke mit), " +
        "dann den Verlauf der folgenden Tage in zwei oder drei Abschnitten (zum Beispiel: Ab morgen regnet es ohne Pause, bei vier bis sechs Grad), " +
        "und nenne das Wochenende, wenn es im Zeitraum liegt. Bei mehr als einer Woche sagst du, welche Woche gemeint ist. " +
        "Stil-Beispiel: Heute bleibt es den ganzen Tag bei 3 Grad und bedeckt bei 80 Prozent Luftfeuchtigkeit. Nimm die dicke Jacke mit. " +
        "Ab morgen regnet es ohne Pause. Am Wochenende gibt es leichte Schneeschauer. " +
        "Erfinde nichts, was nicht in den Daten steht. Hoechstens fuenf Saetze."

    /** Die Vorhersage als kurze Zeilen fuer das Sprachmodell. */
    fun wetterZeilen(ort: String, tage: List<WetterKern.Tag>): String = buildString {
        append("Ort: $ort\n")
        tage.forEachIndexed { i, t ->
            append(if (i == 0) "heute" else if (i == 1) "morgen" else t.tag).append(" ").append(WetterKern.datumLang(t.datum)).append(" (${t.tag}): ")
            append(t.lage)
            if (t.tief != null && t.hoch != null) append(", tief ${t.tief}, hoch ${t.hoch} Grad")
            append(", Regenwahrscheinlichkeit ${t.regen} Prozent")
            if (i == 0) {
                t.aktuell?.let { append(", jetzt $it Grad") }
                t.feuchte?.let { append(", Luftfeuchtigkeit $it Prozent") }
                t.wind?.let { if (it >= 25) append(", Wind $it Kilometer pro Stunde") }
            }
            append("\n")
        }
    }

    fun wetterAnfrage(frage: String, ort: String, tage: List<WetterKern.Tag>, jetzt: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): String =
        JSONObject().put("model", MODELL).put("max_tokens", 400).put("temperature", 0.5).put("messages", JSONArray()
            .put(JSONObject().put("role", "system").put("content", systemtext(SYSTEM_WETTER, weckwort) + " Jetzt ist es: " + jetzt + "."))
            .put(JSONObject().put("role", "user").put("content", "Frage: $frage\n\n" + wetterZeilen(ort, tage)))).toString()

    private fun seite(adresse: String): String =
        adresse.substringAfter("://").substringBefore('/').substringBefore('?').removePrefix("www.")

    /** Quellen zum Vorlesen: nur die Namen der Seiten, nie ganze Adressen. */
    fun quelleSagen(q: List<Quelle>): String {
        val namen = q.map { seite(it.adresse) }.filter { it.isNotEmpty() }.distinct().take(3)
        return when (namen.size) {
            0 -> "Dazu habe ich keine Quelle."
            1 -> "Die Quelle ist ${namen[0]}."
            else -> "Die Quellen sind " + namen.dropLast(1).joinToString(", ") + " und " + namen.last() + "."
        }
    }

    fun zuAktion(name: String, a: JSONObject): Aktion? = when (name) {
        "anrufen" -> a.optString("name").takeIf { it.isNotBlank() }?.let { Aktion.Anrufen("ruf $it an") }
        "radio_spielen" -> a.optString("sender").takeIf { it.isNotBlank() }?.let { Aktion.RadioSpielen(Sprache.norm(it)) }
        "radio_stoppen" -> Aktion.RadioAus
        "timer_stellen" -> a.optLong("sekunden", 0).takeIf { it in 1..(24 * 3600) }?.let { Aktion.TimerStellen(it, a.optString("name")) }
        "timer_stoppen" -> Aktion.TimerStopp
        "wecker_stellen" -> {
            val h = a.optInt("stunde", -1); val m = a.optInt("minute", 0)
            if (h in 0..23 && m in 0..59) Aktion.WeckerStellen(h, m) else null
        }
        "wecker_aus" -> Aktion.WeckerAus
        "uhrzeit_datum" -> Aktion.UhrzeitUndDatum
        "einkaufszettel" -> Einkauf.lies("trag " + a.optString("eintraege")).takeIf { it.isNotEmpty() }?.let { Aktion.Einkauf(it) }
        "merken" -> a.optString("text").trim().takeIf { it.isNotEmpty() }?.let { Aktion.Merken(it, a.optString("art", "fakt")) }
        "nachschlagen" -> Aktion.Nachschlagen(a.optString("begriff").trim())
        "im_netz_suchen" -> a.optString("frage").trim().takeIf { it.isNotEmpty() }?.let { Aktion.Suche(it, a.optBoolean("hier", false)) }
        "wetter" -> {
            val morgen = Sprache.norm(a.optString("tag")).contains("morgen")
            val n = a.optInt("anzahl_tage", 1).coerceIn(1, WetterKern.MAX_TAGE)
            Aktion.Wetter(a.optString("ort").trim(), morgen && n <= 2, n, "kurz")
        }
        else -> null
    }
}

/** Gespraechsverlauf im Speicher: nie auf die Platte, nie ins Protokoll; vergisst nach [LlmKern.VERLAUF_FRIST_MS]. */
class Verlauf {
    private val sperre = ReentrantLock()
    private val zuege = ArrayList<LlmKern.Zug>()
    private var letzteMs = 0L

    fun frisch(jetztMs: Long): List<LlmKern.Zug> = sperre.withLock {
        if (jetztMs - letzteMs > LlmKern.VERLAUF_FRIST_MS) zuege.clear()
        zuege.toList()
    }

    fun merke(frage: String, antwort: String, jetztMs: Long) = sperre.withLock {
        zuege.add(LlmKern.Zug("user", frage)); zuege.add(LlmKern.Zug("assistant", antwort))
        while (zuege.size > LlmKern.VERLAUF_MAX) zuege.removeAt(0)
        letzteMs = jetztMs
    }

    fun leeren() = sperre.withLock { zuege.clear() }
}
