package com.robertanrob.handyassistent.logik

import org.json.JSONArray
import org.json.JSONObject

/**
 * Was die Assistenz ueber den Nutzer weiss (Port von assi_gedaechtnis.py): merken, suchen, vorlesen, einzeln loeschen.
 * Reine Logik ohne Android. Der Inhalt steht nie im Protokoll; gespeichert wird verschluesselt (GedaechtnisAblage).
 */
object Gedaechtnis {
    data class Eintrag(val nummer: Int, val art: String, val text: String, val wann: String)

    enum class Vorgang { LEER, NEU, ERSETZT, VORHANDEN }

    class Ergebnis(val vorgang: Vorgang, val nummer: Int?, val liste: List<Eintrag>)

    val ARTEN = listOf("grundlage", "gesundheit", "vorliebe", "abneigung", "person", "gewohnheit", "ort", "fakt")
    private val IMMER = setOf("grundlage", "gesundheit")
    const val KERN_HOECHSTENS = 25

    private val FUELL = setOf(
        "der", "die", "das", "ein", "eine", "einen", "einem", "und", "oder", "aber", "ist", "sind", "war", "hat", "haben", "wird", "werden",
        "mit", "von", "fuer", "auf", "in", "im", "am", "an", "zu", "zum", "zur", "er", "sie", "es", "ich", "du", "sein", "seine", "ihr", "ihre",
        "nicht", "kein", "keine", "sich", "dass", "wenn", "als", "mein", "meine", "meinen", "meiner", "mir", "mich", "dir", "dich"
    )

    fun worte(text: String): Set<String> =
        Regex("[a-z0-9]+").findAll(Sprache.norm(text)).map { it.value }.filter { it.length > 2 && it !in FUELL }.toSet()

    private fun aehnlich(a: String, b: String): Double {
        val x = worte(a); val y = worte(b)
        if (x.isEmpty() || y.isEmpty()) return 0.0
        return (x intersect y).size.toDouble() / minOf(x.size, y.size)
    }

    fun ausJson(s: String): List<Eintrag> = try {
        val a = JSONArray(s.ifBlank { "[]" })
        (0 until a.length()).mapNotNull { i ->
            val o = a.optJSONObject(i) ?: return@mapNotNull null
            val t = o.optString("text").trim()
            if (t.isEmpty()) null else Eintrag(o.optInt("nummer"), o.optString("art", "fakt"), t, o.optString("wann"))
        }
    } catch (e: Exception) { emptyList() }

    fun zuJson(l: List<Eintrag>): String = JSONArray().also { a ->
        l.forEach { a.put(JSONObject().put("nummer", it.nummer).put("art", it.art).put("text", it.text).put("wann", it.wann)) }
    }.toString()

    /** Legt etwas Bleibendes ab. Steht schon etwas sehr Aehnliches da, wird es ersetzt statt doppelt angelegt. */
    fun merken(liste: List<Eintrag>, art: String, text: String, heute: String): Ergebnis {
        val t = text.trim()
        if (t.isEmpty()) return Ergebnis(Vorgang.LEER, null, liste)
        val a = art.trim().lowercase().takeIf { it in ARTEN } ?: "fakt"
        val gleich = liste.firstOrNull { aehnlich(it.text, t) >= 0.85 }
        if (gleich != null) {
            if (gleich.text.trim() == t) return Ergebnis(Vorgang.VORHANDEN, gleich.nummer, liste)
            val neu = liste.map { if (it.nummer == gleich.nummer) Eintrag(it.nummer, a, t, heute) else it }
            return Ergebnis(Vorgang.ERSETZT, gleich.nummer, neu)
        }
        val nr = 1 + (liste.maxOfOrNull { it.nummer } ?: 0)
        return Ergebnis(Vorgang.NEU, nr, liste + Eintrag(nr, a, t, heute))
    }

    /** Findet Eintraege ueber gemeinsame Woerter. Ohne Begriff kommen die letzten. */
    fun suchen(liste: List<Eintrag>, begriff: String, hoechstens: Int = 8): List<Eintrag> {
        val b = begriff.trim()
        if (b.isEmpty()) return liste.takeLast(hoechstens)
        val gesucht = worte(b)
        return liste.map { e -> (gesucht intersect worte(e.text)).size to e }
            .filter { (n, e) -> n > 0 || e.text.contains(b, ignoreCase = true) }
            .sortedByDescending { it.first }.take(hoechstens).map { it.second }
    }

    /** Der Absatz fuer den Systemtext: Grundlagen und Gesundheit immer, sonst die juengsten. */
    fun kerntext(liste: List<Eintrag>): String {
        if (liste.isEmpty()) return ""
        val wichtig = liste.filter { it.art in IMMER }.toMutableList()
        if (wichtig.size < KERN_HOECHSTENS) wichtig += liste.filter { it.art !in IMMER }.takeLast(KERN_HOECHSTENS - wichtig.size)
        return "Das weisst du ueber den Nutzer:\n" + wichtig.take(KERN_HOECHSTENS).joinToString("\n") { "- " + it.text }
    }

    fun loeschen(liste: List<Eintrag>, nummer: Int): Pair<List<Eintrag>, String?> {
        val weg = liste.firstOrNull { it.nummer == nummer } ?: return liste to null
        return liste.filter { it.nummer != nummer } to weg.text
    }

    fun bericht(liste: List<Eintrag>): String {
        if (liste.isEmpty()) return "Ich habe noch nichts über dich gespeichert."
        val kopf = if (liste.size == 1) "Ich habe eine Sache über dich gespeichert." else "Ich habe ${liste.size} Dinge über dich gespeichert."
        return kopf + " " + liste.joinToString(" ") { "Nummer ${it.nummer}: ${it.text}." }
    }

    /** Grobe Einordnung fuer "merk dir ..." per Sprache. */
    fun artRaten(text: String): String {
        val n = Sprache.norm(text)
        return when {
            Regex("\\b(blind|krank|allergi|medikament|tablette|diabetes|schwerhoerig)").containsMatchIn(n) -> "gesundheit"
            Regex("\\b(mag nicht|hasse|moechte nicht|mag keine?n?)\\b").containsMatchIn(n) -> "abneigung"
            Regex("\\b(mag|liebe|esse gern|trinke gern|hoere gern)\\b").containsMatchIn(n) -> "vorliebe"
            Regex("\\b(mein|meine|meinem|meiner) (sohn|tochter|bruder|schwester|mutter|vater|frau|mann|enkel|enkelin|freund|freundin|nachbar|nachbarin)\\b").containsMatchIn(n) -> "person"
            Regex("\\b(jeden|immer|abends|morgens|meistens)\\b").containsMatchIn(n) -> "gewohnheit"
            Regex("\\b(wohne|wohnt|zuhause)\\b").containsMatchIn(n) -> "ort"
            else -> "fakt"
        }
    }

    private val MERKE = Regex("^\\s*(?:bitte )?merke?\\s+dir[,\\s]+(?:bitte[,\\s]+)?(?:dass\\s+)?(.+?)[.!?\\s]*$", RegexOption.IGNORE_CASE)

    /** Feste Sprachbefehle: "merk dir ...", "was weisst du ueber ...", "vergiss ...". null = kein Gedaechtnisbefehl. */
    fun erkenne(text: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): Aktion? {
        val satz = weckwort.ohnePraefix(text)
        MERKE.find(satz)?.let { m ->
            val t = m.groupValues[1].trim()
            if (t.isNotEmpty()) return Aktion.Merken(t, artRaten(t))
        }
        val n = Regex("^(?:bitte )?").replace(Sprache.norm(satz), "").trim()
        if (n in setOf("was hast du dir gemerkt", "was hast du dir alles gemerkt", "was weisst du ueber mich", "was weisst du alles ueber mich",
                "lies mein gedaechtnis vor", "lies mir mein gedaechtnis vor", "was steht in deinem gedaechtnis", "was hast du ueber mich gespeichert",
                "was hast du gespeichert")) return Aktion.GedaechtnisAlles
        Regex("^was weisst du (?:noch )?(?:ueber|von|zu) (.+)$").find(n)?.let { m ->
            val b = m.groupValues[1].trim()
            if (b in setOf("mich", "mir")) return Aktion.GedaechtnisAlles
            if (b.isNotEmpty()) return Aktion.Nachschlagen(b)
        }
        Regex("^(?:vergiss|loesche|loesch|entferne)(?: bitte)? (?:nummer |eintrag |eintrag nummer )(\\d{1,4})(?: aus (?:deinem )?gedaechtnis)?$").find(n)?.let {
            return Aktion.Vergessen(it.groupValues[1].toInt(), "")
        }
        Regex("^vergiss (?:bitte )?(.+)$").find(n)?.let { m ->
            val b = m.groupValues[1].trim()
            if (b.isNotEmpty() && b !in setOf("es", "das", "alles", "den anruf", "ihn", "sie")) return Aktion.Vergessen(null, b)
        }
        return null
    }
}
