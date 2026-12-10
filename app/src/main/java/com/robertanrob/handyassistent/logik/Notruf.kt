package com.robertanrob.handyassistent.logik

/**
 * Notrufnummern werden nie automatisch gewaehlt. Reine Logik; Treffer fuehren nie zu einem Anruf.
 */
object Notruf {
    const val ANSAGE_AUS = "Der Notruf ist in dieser Version nicht eingerichtet. Bitte wähle selbst die 112."

    private val NUMMERN = setOf(
        "110", "112", "19222", "911", "999", "144", "117", "118", "122", "133", "15", "17", "18", "000", "991", "992"
    )
    private val WOERTER = setOf(
        "notruf", "polizei", "feuerwehr", "rettung", "rettungsdienst", "krankenwagen", "notarzt", "notruf112", "notrufnummer"
    )

    /** Nur die Ziffern einer Nummer; Leer-, Binde-, Schraegstriche, Klammern, Stern und Raute fallen weg. */
    fun ziffern(nummer: String): String = nummer.filter { it.isDigit() }

    fun istNotrufnummer(nummer: String): Boolean {
        val d = ziffern(nummer)
        if (d.isEmpty()) return false
        return d in NUMMERN
    }

    /**
     * Strenger Vergleich fuer den Sicherheitsgurt beim IP-Telefon: fuehrende Nullen (Amtsholung) und die Landesvorwahl 49 zaehlen nicht.
     * "0112", "00112" und "+49 112" sind also auch Notrufnummern.
     */
    fun istNotrufnummerStreng(nummer: String): Boolean {
        if (istNotrufnummer(nummer)) return true
        var d = ziffern(nummer).trimStart('0')
        if (d.startsWith("49")) d = d.removePrefix("49").trimStart('0')
        return d in NUMMERN
    }

    /** Gesprochenes Ziel wie "Polizei" oder "Notruf". */
    fun istNotrufWort(ziel: String): Boolean = Namensvergleich.normalisiere(ziel).split(' ').any { it in WOERTER }
}
