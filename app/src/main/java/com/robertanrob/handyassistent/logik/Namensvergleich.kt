package com.robertanrob.handyassistent.logik

data class Kontakt(val name: String, val nummern: List<String>)

/** Unscharfer Namensvergleich: Gross-/Kleinschreibung, Umlaute, Tippfehler und Teilnamen. Reine Logik. */
object Namensvergleich {
    const val SICHER = 0.85
    const val MOEGLICH = 0.6
    private const val ABSTAND = 0.1

    data class Treffer(val kontakt: Kontakt, val wert: Double)

    fun normalisiere(text: String): String {
        val sb = StringBuilder()
        for (c in text.lowercase()) {
            when (c) {
                'ä' -> sb.append('a'); 'ö' -> sb.append('o'); 'ü' -> sb.append('u'); 'ß' -> sb.append("ss")
                'é', 'è', 'ê' -> sb.append('e'); 'á', 'à', 'â' -> sb.append('a')
                else -> if (c.isLetterOrDigit()) sb.append(c) else sb.append(' ')
            }
        }
        return sb.toString().trim().replace(Regex(" +"), " ")
    }

    fun abstand(a: String, b: String): Int {
        if (a == b) return 0
        if (a.isEmpty()) return b.length
        if (b.isEmpty()) return a.length
        var vor = IntArray(b.length + 1) { it }
        for (i in 1..a.length) {
            val jetzt = IntArray(b.length + 1)
            jetzt[0] = i
            for (j in 1..b.length) {
                val k = if (a[i - 1] == b[j - 1]) 0 else 1
                jetzt[j] = minOf(jetzt[j - 1] + 1, vor[j] + 1, vor[j - 1] + k)
            }
            vor = jetzt
        }
        return vor[b.length]
    }

    fun aehnlichkeit(a: String, b: String): Double {
        val l = maxOf(a.length, b.length)
        return if (l == 0) 1.0 else 1.0 - abstand(a, b).toDouble() / l
    }

    /** Wert 0..1 fuer Suchbegriff gegen einen Namen: ganzer Name oder bester einzelner Namensteil. */
    fun wert(suche: String, name: String): Double {
        val s = normalisiere(suche)
        val n = normalisiere(name)
        if (s.isEmpty() || n.isEmpty()) return 0.0
        if (s == n) return 1.0
        var best = aehnlichkeit(s, n)
        val teile = n.split(' ')
        for (t in teile) {
            val w = if (s == t) 0.95 else aehnlichkeit(s, t) * 0.95
            if (w > best) best = w
        }
        // Mehrere gesprochene Woerter: jedes muss zu einem Namensteil passen.
        val sw = s.split(' ')
        if (sw.size > 1) {
            val w = sw.map { x -> teile.maxOf { aehnlichkeit(x, it) } }.average()
            if (w > best) best = w
        }
        return best
    }

    /** Alle Kontakte ab [MOEGLICH], beste zuerst. */
    fun suche(suche: String, kontakte: List<Kontakt>): List<Treffer> =
        kontakte.map { Treffer(it, wert(suche, it.name)) }.filter { it.wert >= MOEGLICH }.sortedByDescending { it.wert }

    sealed class Ergebnis {
        data class Eindeutig(val kontakt: Kontakt) : Ergebnis()
        data class Mehrere(val kontakte: List<Kontakt>) : Ergebnis()
        data class Vielleicht(val kontakt: Kontakt) : Ergebnis()
        object Keiner : Ergebnis()
    }

    fun finde(suche: String, kontakte: List<Kontakt>): Ergebnis {
        val t = suche(suche, kontakte)
        if (t.isEmpty()) return Ergebnis.Keiner
        val erster = t[0]
        if (erster.wert < SICHER) {
            return if (t.size == 1) Ergebnis.Vielleicht(erster.kontakt) else Ergebnis.Mehrere(t.take(3).map { it.kontakt })
        }
        val nah = t.filter { it.wert >= erster.wert - ABSTAND }
        return if (nah.size == 1) Ergebnis.Eindeutig(erster.kontakt) else Ergebnis.Mehrere(nah.take(3).map { it.kontakt })
    }
}
