package com.robertanrob.handyassistent.logik

import java.time.LocalDateTime
import java.time.ZoneId
import java.time.ZonedDateTime

/** Dauer und Uhrzeit aus gesprochenen Saetzen ("fuenf Minuten", "halb acht", "7 Uhr 30"). Reine Logik. */
object Zeitleser {
    private val EINHEIT = mapOf(
        "sekunde" to 1L, "sekunden" to 1L, "minute" to 60L, "minuten" to 60L, "min" to 60L, "stunde" to 3600L, "stunden" to 3600L, "std" to 3600L
    )

    /** Dauer in Sekunden oder null. "zwei Stunden 30 Minuten", "eine halbe Stunde", "anderthalb Stunden", "viertelstunde". */
    fun dauer(satz: String): Long? {
        val n = Sprache.norm(satz)
        val w = n.split(' ').filter { it.isNotEmpty() }
        var summe = 0L
        var i = 0
        while (i < w.size) {
            val t = w[i]
            val naechste = w.getOrNull(i + 1)?.let { EINHEIT[it] }
            when {
                t == "viertelstunde" -> summe += 900
                t == "dreiviertelstunde" -> summe += 2700
                (t == "anderthalb" || t == "eineinhalb") && naechste != null -> { summe += naechste * 3 / 2; i++ }
                (t == "halbe" || t == "halben") && naechste != null -> { summe += naechste / 2; i++ }
                t == "viertel" && naechste != null -> { summe += naechste / 4; i++ }
                t == "dreiviertel" && naechste != null -> { summe += naechste * 3 / 4; i++ }
                EINHEIT.containsKey(t) -> {
                    val z = w.getOrNull(i - 1)?.let { Sprache.zahl(it) }
                    if (z != null) summe += z * EINHEIT.getValue(t)
                }
            }
            i++
        }
        return if (summe > 0) summe else null
    }

    /** Uhrzeit (Stunde, Minute) oder null. "halb acht" = 7:30, "viertel nach sechs" = 6:15, "7 Uhr 30", "um 7 30". */
    fun uhrzeit(satz: String): Pair<Int, Int>? {
        val w = Sprache.norm(satz).split(' ').filter { it.isNotEmpty() }
        val abends = w.any { it == "abends" || it == "nachmittags" }
        fun tag(h: Int, m: Int): Pair<Int, Int>? {
            if (h !in 0..24 || m !in 0..59) return null
            var hh = h % 24
            if (abends && hh in 1..11) hh += 12
            return hh to m
        }
        fun zahlAt(i: Int): Int? = w.getOrNull(i)?.let { Sprache.zahl(it) }
        for (i in w.indices) {
            val x = zahlAt(i + 1)
            when (w[i]) {
                "halb" -> if (x != null && x in 1..12) return tag(if (x == 1) 12 else x - 1, 30)
                "viertel" -> {
                    if (w.getOrNull(i + 1) == "nach" && zahlAt(i + 2) != null) return tag(zahlAt(i + 2)!!, 15)
                    if (w.getOrNull(i + 1) == "vor" && zahlAt(i + 2) != null) return tag(zahlAt(i + 2)!! - 1, 45)
                    if (x != null && x in 1..12) return tag(x - 1, 15)
                }
                "dreiviertel" -> if (x != null && x in 1..12) return tag(x - 1, 45)
                "uhr" -> {
                    val davor = zahlAt(i - 1)
                    val davor2 = zahlAt(i - 2)
                    if (davor != null && x != null && x in 0..59 && w.getOrNull(i + 1) != "uhr") return tag(davor, x)
                    if (davor != null && davor2 != null && davor2 in 0..24 && davor in 0..59) return tag(davor2, davor)
                    if (davor != null) return tag(davor, 0)
                }
            }
        }
        for (i in w.indices) {
            if (w[i] != "um" && w[i] != "auf") continue
            val h = zahlAt(i + 1) ?: continue
            if (w.getOrNull(i + 2) in setOf("minuten", "minute", "stunden", "stunde", "sekunden")) continue
            val m = zahlAt(i + 2)
            if (m != null && m in 0..59 && (w[i + 2].length == 2 || m >= 10)) return tag(h, m)
            return tag(h, 0)
        }
        return null
    }

    /** Naechster Zeitpunkt (Epoche ms) mit dieser Uhrzeit; ist sie heute schon vorbei, dann morgen. */
    fun naechster(jetztMs: Long, zone: ZoneId, stunde: Int, minute: Int): Long {
        val jetzt = ZonedDateTime.ofInstant(java.time.Instant.ofEpochMilli(jetztMs), zone)
        var ziel = jetzt.toLocalDate().atTime(stunde % 24, minute).atZone(zone)
        if (!ziel.isAfter(jetzt)) ziel = ziel.plusDays(1)
        return ziel.toInstant().toEpochMilli()
    }

    /** "5 Minuten", "1 Stunde 30 Minuten", "45 Sekunden". */
    fun dauerSagen(sekunden: Long): String {
        val s = sekunden.coerceAtLeast(0)
        val h = s / 3600; val m = (s % 3600) / 60; val r = s % 60
        val teile = ArrayList<String>()
        if (h > 0) teile.add(if (h == 1L) "1 Stunde" else "$h Stunden")
        if (m > 0) teile.add(if (m == 1L) "1 Minute" else "$m Minuten")
        if (r > 0 && h == 0L) teile.add(if (r == 1L) "1 Sekunde" else "$r Sekunden")
        return if (teile.isEmpty()) "0 Sekunden" else teile.joinToString(" ")
    }

    private val TAGE = arrayOf("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
    private val MONATE = arrayOf("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")

    fun uhrzeitSagen(t: LocalDateTime): String =
        if (t.minute == 0) "Es ist ${t.hour} Uhr." else "Es ist ${t.hour} Uhr ${t.minute}."

    fun datumSagen(t: LocalDateTime): String =
        "Heute ist ${TAGE[t.dayOfWeek.value - 1]}, der ${t.dayOfMonth}. ${MONATE[t.monthValue - 1]} ${t.year}."

    fun weckerSagen(stunde: Int, minute: Int): String =
        if (minute == 0) "$stunde Uhr" else "$stunde Uhr $minute"
}
