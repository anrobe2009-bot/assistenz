package com.robertanrob.handyassistent.logik

import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/**
 * Zeitbegrenzte Pause per Sprache: "Pause 10 Minuten", "Pause fuer eine halbe Stunde", "Pause bis 9 Uhr".
 * Ohne Zeitangabe ist es die offene Pause (bis "Weiter"). Reine Logik; Dauer und Uhrzeit liest der Zeitleser.
 */
object Pausenbefehl {
    /** Laengste Pause: danach hoert die Assistenz auf jeden Fall wieder zu. */
    const val HOECHSTENS_SEK = 12L * 3600

    private val AUSLOESER = Regex("^(?:mach |mache |machst )?(?:mal |jetzt |bitte )*(?:eine |ne )?(?:kleine )?(?:pause|pausiere|pausieren)(?: dich)?\\b(.*)$")
    private val NICHT_ZUHOEREN = Regex("^hoer(?:e)?(?: mir| uns)?(?: mal| jetzt| bitte)* (.*?)\\s*nicht (?:mehr )?zu$")

    /** Kurze Befehle mit dem Wort Pause und einer Dauer in beliebiger Reihenfolge ("20 Minuten Pause", "mach mal 20 Minuten Pause"). */
    private const val MAX_WOERTER = 10
    private val PAUSE_WOERTER = setOf("pause", "pausiere", "pausieren")
    private val FUELLWOERTER = setOf(
        "mach", "mache", "machst", "machen", "mal", "jetzt", "bitte", "doch", "ne", "kleine", "kurze", "kurz", "fuer", "von", "dich",
        "ich", "wir", "du", "kannst", "brauche", "moechte", "will", "muss", "gib", "mir", "uns", "lass", "lasst", "einlegen", "lang"
    )
    private val ZEITWOERTER = setOf(
        "sekunde", "sekunden", "minute", "minuten", "min", "stunde", "stunden", "std", "viertelstunde", "dreiviertelstunde",
        "anderthalb", "eineinhalb", "halbe", "halben", "halb", "viertel", "dreiviertel", "und", "nach", "vor",
        "bis", "um", "uhr", "morgen", "frueh", "abends", "nachmittags"
    )

    /** Normalisierter Satz ohne vorangestelltes Weckwort. */
    fun erkenne(n: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): Aktion? {
        val rest = AUSLOESER.find(n)?.groupValues?.get(1)?.trim()?.let(weckwort::ohnePraefix)
            ?: NICHT_ZUHOEREN.find(n)?.groupValues?.get(1)?.trim()?.takeIf { it.isNotEmpty() }
            ?: return ohneFesteReihenfolge(n)
        val lose = rest.removePrefix("bitte").trim()
        if (lose.isEmpty()) return Aktion.Pause
        return aus(lose) ?: ohneFesteReihenfolge(n)
    }

    private fun aus(lose: String): Aktion? {
        if (lose.startsWith("bis ")) {
            val angabe = lose.removePrefix("bis ")
            val morgen = angabe == "morgen" || angabe.startsWith("morgen ")
            val uhr = if (angabe == "morgen frueh") 7 to 0 else
                bisUhr(angabe.removePrefix("morgen ").removePrefix("frueh ").removePrefix("um "))
            return uhr?.let { Aktion.PauseBis(it.first, it.second, morgen) }
        }
        Zeitleser.dauer(lose)?.let { return Aktion.PauseFuer(it.coerceAtMost(HOECHSTENS_SEK)) }
        return null
    }

    /**
     * Das Wort Pause und eine Dauer, sonst nur Fuellwoerter und Zeitwoerter, hoechstens [MAX_WOERTER] Woerter.
     * Alles andere ("Pausenbrot", "in der Pause habe ich 20 Minuten gegessen") ist kein Befehl.
     */
    private fun ohneFesteReihenfolge(n: String): Aktion? {
        val w = n.split(' ').filter { it.isNotEmpty() }
        if (w.size > MAX_WOERTER || w.none { it in PAUSE_WOERTER }) return null
        var rest = w.filter { it !in PAUSE_WOERTER && it !in FUELLWOERTER }
        if (rest.isEmpty() || rest.any { it !in ZEITWOERTER && Sprache.zahl(it) == null }) return null
        if ("bis" in rest) rest = rest.dropWhile { it != "bis" }
        return aus(rest.joinToString(" "))
    }

    private fun bisUhr(lose: String): Pair<Int, Int>? {
        Zeitleser.uhrzeit(lose)?.let { return it }
        val h = Sprache.zahl(lose) ?: return null
        return if (h in 0..24) (h % 24) to 0 else null
    }

    fun ende(befehl: Aktion.PauseBis, jetztMs: Long, zone: ZoneId): Long {
        if (!befehl.morgen) return Zeitleser.naechster(jetztMs, zone, befehl.stunde, befehl.minute)
        return Instant.ofEpochMilli(jetztMs).atZone(zone).toLocalDate().plusDays(1)
            .atTime(befehl.stunde, befehl.minute).atZone(zone).toInstant().toEpochMilli()
    }

    fun abgelaufen(bisMs: Long, jetztMs: Long): Boolean = bisMs > 0 && jetztMs >= bisMs

    fun titel(bisMs: Long, zone: ZoneId = ZoneId.systemDefault()): String =
        if (bisMs <= 0) "Pause" else "Pause bis " +
            DateTimeFormatter.ofPattern("HH:mm").withZone(zone).format(Instant.ofEpochMilli(bisMs))

    fun ansageFuer(sekunden: Long): String = "Ich höre ${Zeitleser.dauerSagen(sekunden)} nicht zu."

    fun ansageBis(stunde: Int, minute: Int, morgen: Boolean = false): String =
        "Ich höre bis " + (if (morgen) "morgen früh " else "") + "$stunde Uhr" +
            (if (minute > 0) " $minute" else "") + " nicht zu."

    const val ANSAGE_WIEDER = "Ich höre wieder zu."

    /** Restzeit zum Anzeigen und Vorlesen, auf ganze Minuten aufgerundet: "noch 9 Minuten". */
    fun rest(bisMs: Long, jetztMs: Long): String {
        val s = (bisMs - jetztMs) / 1000
        if (s <= 0) return "gleich"
        if (s < 60) return "noch weniger als eine Minute"
        val min = (s + 59) / 60
        return "noch " + Zeitleser.dauerSagen(min * 60)
    }
}
