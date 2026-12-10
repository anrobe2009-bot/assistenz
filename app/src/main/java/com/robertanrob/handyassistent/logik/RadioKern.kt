package com.robertanrob.handyassistent.logik

import org.json.JSONArray
import org.json.JSONObject

/** Senderwahl wie assi_radio.py: Lieblinge, Zwischenspeicher, radio-browser.info. Reine Logik, kein Netz. */
object RadioKern {
    const val USER_AGENT = "Assistenz-Radio/0.2"
    val SERVER = listOf("de1.api.radio-browser.info", "de2.api.radio-browser.info", "nl1.api.radio-browser.info", "at1.api.radio-browser.info")

    data class Sender(val name: String, val url: String)

    /** Sendername aus den Einstellungen: pro Zeile "Name" oder "Name|Adresse". */
    fun lieblingeLesen(text: String?): List<Sender> = (text ?: "").lines().mapNotNull { z ->
        val t = z.trim()
        if (t.isEmpty()) return@mapNotNull null
        val teile = t.split('|', limit = 2)
        val name = teile[0].trim(' ', '.', ',', ';', ':', '!', '?')
        if (name.isEmpty()) null else Sender(name, teile.getOrNull(1)?.trim().orEmpty())
    }

    fun lieblingeSchreiben(l: List<Sender>): String = l.joinToString("\n") { if (it.url.isEmpty()) it.name else it.name + "|" + it.url }

    fun lieblingFinden(anfrage: String, lieblinge: List<Sender>): Sender? {
        val a = Sprache.norm(anfrage)
        if (a.isEmpty()) return null
        lieblinge.firstOrNull { Sprache.norm(it.name) == a }?.let { return it }
        val worte = a.split(' ')
        return lieblinge.firstOrNull { l -> val n = Sprache.norm(l.name).split(' '); worte.all { it in n } }
    }

    /** Suchvarianten fuer das Verzeichnis: normalisiert (ae/oe/ue) und mit Umlauten. */
    fun varianten(anfrage: String): List<String> {
        val a = Sprache.norm(anfrage)
        val umlaut = a.replace("ae", "ä").replace("oe", "ö").replace("ue", "ü")
        return listOf(a, umlaut).distinct().filter { it.isNotEmpty() }
    }

    fun suchAdresse(host: String, name: String, land: String): String {
        val q = StringBuilder("https://").append(host).append("/json/stations/search?name=")
            .append(java.net.URLEncoder.encode(name, "UTF-8")).append("&hidebroken=true&order=votes&reverse=true&limit=30")
        if (land.isNotEmpty()) q.append("&countrycode=").append(land)
        return q.toString()
    }

    private fun punkte(anfrage: String, e: JSONObject): List<Long> {
        val a = Sprache.norm(anfrage)
        val n = Sprache.norm(e.optString("name"))
        val worte = a.split(' ')
        return listOf(
            if (n == a) 1L else 0L,
            if (worte.isNotEmpty() && worte.all { it in n.split(' ') }) 1L else 0L,
            if (n.startsWith(a)) 1L else 0L,
            if (e.optString("countrycode").uppercase() == "DE") 1L else 0L,
            e.optLong("votes", 0), e.optLong("bitrate", 0)
        )
    }

    private fun vergleich(a: List<Long>, b: List<Long>): Int {
        for (i in a.indices) { val c = a[i].compareTo(b[i]); if (c != 0) return c }
        return 0
    }

    /** Bester brauchbarer Treffer; unbrauchbar: keine http(s)-Adresse, nicht geprueft ok, Woerter der Anfrage fehlen im Namen. */
    fun waehle(anfrage: String, json: String): Sender? {
        val arr = try { JSONArray(json) } catch (e: Exception) { return null }
        val worte = Sprache.norm(anfrage).split(' ').filter { it.isNotEmpty() }
        var bester: Pair<List<Long>, Sender>? = null
        for (i in 0 until arr.length()) {
            val e = arr.optJSONObject(i) ?: continue
            val url = e.optString("url_resolved").ifEmpty { e.optString("url") }
            if (!(url.startsWith("http://") || url.startsWith("https://"))) continue
            if (e.optInt("lastcheckok", 1) == 0) continue
            val n = Sprache.norm(e.optString("name"))
            if (worte.isNotEmpty() && !worte.all { it in n }) continue
            val p = punkte(anfrage, e)
            if (bester == null || vergleich(p, bester.first) > 0) bester = p to Sender(e.optString("name").trim(), url)
        }
        return bester?.second
    }

    // Zwischenspeicher: Anfrage (normalisiert) -> Sender, als Text "anfrage\tname\turl" je Zeile.
    fun cacheLesen(text: String?): Map<String, Sender> = (text ?: "").lines().mapNotNull { z ->
        val t = z.split('\t')
        if (t.size == 3 && t[2].isNotEmpty()) t[0] to Sender(t[1], t[2]) else null
    }.toMap()

    fun cacheSchreiben(m: Map<String, Sender>): String = m.entries.joinToString("\n") { it.key + "\t" + it.value.name + "\t" + it.value.url }

    fun cacheMit(text: String?, anfrage: String, s: Sender): String =
        cacheSchreiben(cacheLesen(text).toMutableMap().also { it[Sprache.norm(anfrage)] = s }.entries.toList().takeLast(60).associate { it.key to it.value })

    fun cacheOhne(text: String?, anfrage: String): String =
        cacheSchreiben(cacheLesen(text).toMutableMap().also { it.remove(Sprache.norm(anfrage)) })
}
