package com.robertanrob.handyassistent.logik

/** Ansage eines eingehenden Anrufs: Name aus den Kontakten, sonst "unbekannte Nummer". Reine Logik. */
object Anrufansage {
    /** Nur Ziffern, ohne Landesvorwahl 0049 / +49 und ohne fuehrende Null. */
    fun ziffern(nummer: String): String {
        var z = nummer.filter { it.isDigit() }
        if (z.startsWith("00")) z = z.removePrefix("00")
        if (z.startsWith("49") && nummer.trim().let { it.startsWith("+") || it.startsWith("00") }) z = z.removePrefix("49")
        return z.trimStart('0')
    }

    fun gleich(a: String, b: String): Boolean {
        val x = ziffern(a); val y = ziffern(b)
        return x.length >= 5 && x == y
    }

    fun name(nummer: String?, kontakte: List<Kontakt>): String? {
        if (nummer.isNullOrBlank()) return null
        return kontakte.firstOrNull { k -> k.nummern.any { gleich(it, nummer) } }?.name
    }

    fun text(nummer: String?, kontakte: List<Kontakt>): String {
        val n = name(nummer, kontakte)
        return when {
            n != null -> "Anruf von $n."
            nummer.isNullOrBlank() -> "Es ruft jemand an."
            else -> "Anruf von einer unbekannten Nummer."
        }
    }
}

/**
 * Verfolgt die Telefonzustaende RINGING, OFFHOOK und IDLE. Android meldet RINGING oft zweimal, das erste Mal ohne Nummer.
 * [ereignis] liefert true genau dann, wenn ein neuer Anruf zu klingeln beginnt.
 */
class AnrufZustand {
    var klingelt = false; private set
    var imGespraech = false; private set
    var nummer: String? = null; private set
    private var angesagt = false

    /** Ein Anruf ist da (klingelt oder laeuft): der Knopf Auflegen gilt. */
    val aktiv: Boolean get() = klingelt || imGespraech

    fun ereignis(zustand: String, eingehendeNummer: String?): Boolean {
        when (zustand) {
            "RINGING" -> {
                if (!eingehendeNummer.isNullOrBlank()) nummer = eingehendeNummer
                val neu = !klingelt
                klingelt = true
                return neu
            }
            "OFFHOOK" -> { klingelt = false; imGespraech = true; nummer = null; angesagt = false }
            "IDLE" -> { klingelt = false; imGespraech = false; nummer = null; angesagt = false }
        }
        return false
    }

    /** true genau einmal je Anruf, solange er klingelt. */
    fun ansageFaellig(): Boolean {
        if (!klingelt || angesagt) return false
        angesagt = true
        return true
    }
}
