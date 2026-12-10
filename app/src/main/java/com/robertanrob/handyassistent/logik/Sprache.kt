package com.robertanrob.handyassistent.logik

/** Gemeinsame Hilfen fuer gesprochene deutsche Saetze: Normalform und Zahlwoerter. Reine Logik. */
object Sprache {
    /** Klein, Umlaute als ae/oe/ue/ss, nur Buchstaben und Ziffern, einfache Leerzeichen. */
    fun norm(text: String): String {
        val sb = StringBuilder()
        for (c in text.lowercase()) {
            when (c) {
                'ä' -> sb.append("ae"); 'ö' -> sb.append("oe"); 'ü' -> sb.append("ue"); 'ß' -> sb.append("ss")
                'é', 'è', 'ê' -> sb.append('e'); 'á', 'à', 'â' -> sb.append('a')
                else -> if (c in 'a'..'z' || c in '0'..'9') sb.append(c) else sb.append(' ')
            }
        }
        return sb.toString().trim().replace(Regex(" +"), " ")
    }

    private val EINER = mapOf(
        "null" to 0, "ein" to 1, "eins" to 1, "eine" to 1, "einen" to 1, "einer" to 1, "einem" to 1, "zwei" to 2, "zwo" to 2, "drei" to 3,
        "vier" to 4, "fuenf" to 5, "sechs" to 6, "sieben" to 7, "acht" to 8, "neun" to 9, "zehn" to 10, "elf" to 11, "zwoelf" to 12,
        "dreizehn" to 13, "vierzehn" to 14, "fuenfzehn" to 15, "sechzehn" to 16, "siebzehn" to 17, "achtzehn" to 18, "neunzehn" to 19
    )
    private val ZEHNER = mapOf(
        "zwanzig" to 20, "dreissig" to 30, "vierzig" to 40, "fuenfzig" to 50, "sechzig" to 60, "siebzig" to 70, "achtzig" to 80, "neunzig" to 90
    )

    /** Ein Zahlwort oder eine Ziffernfolge (normalisiert) als Zahl, sonst null. Zusammengesetzt bis 99: "dreiundzwanzig". */
    fun zahl(wort: String): Int? {
        wort.toIntOrNull()?.let { return it }
        EINER[wort]?.let { return it }
        ZEHNER[wort]?.let { return it }
        val i = wort.indexOf("und")
        if (i > 0) {
            val e = EINER[wort.substring(0, i)]
            val z = ZEHNER[wort.substring(i + 3)]
            if (e != null && z != null && e in 1..9) return z + e
        }
        return null
    }
}
