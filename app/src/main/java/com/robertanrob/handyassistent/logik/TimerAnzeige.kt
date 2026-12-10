package com.robertanrob.handyassistent.logik

/**
 * Rechnen fuer die Timer-Anzeige (wie assi_timerbild.py am PC): Zeittext, Ring, Farbe plus Form, Groesse und Lage.
 * Die Anzeige ist verschiebbar, verkleinerbar und schliessbar, ohne dass ein Timer endet. Reine Logik.
 */
object TimerAnzeige {
    const val GROESSE_MIN = 0.6f
    const val GROESSE_MAX = 1.8f
    const val GROESSE_SCHRITT = 0.2f
    /** Verschieben per Knopf (fuer TalkBack und Tastatur): Anteil der freien Flaeche. */
    const val LAGE_SCHRITT = 0.15f

    /** Restzeit durchgehend als Minuten und Sekunden: 7:05, 7:04; ab einer Stunde 1:07:05. */
    fun zeittext(restSekunden: Long): String {
        val r = restSekunden.coerceAtLeast(0)
        val h = r / 3600; val m = (r % 3600) / 60; val s = r % 60
        return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%d:%02d".format(m, s)
    }

    /** Restzeit fuer die Sprachausgabe der Bedienhilfe: "7 Minuten 5 Sekunden". */
    fun restSagen(restSekunden: Long): String = Zeitleser.dauerSagen(restSekunden.coerceAtLeast(0)).ifEmpty { "0 Sekunden" }

    /** Anteil der noch verbleibenden Zeit, 1 = voll, 0 = abgelaufen. Der Ring leert sich. */
    fun ring(restSekunden: Long, gesamtSekunden: Long): Float =
        if (gesamtSekunden <= 0) 0f else (restSekunden.toFloat() / gesamtSekunden).coerceIn(0f, 1f)

    /** Form nach Nummer: die Farbe steht nie allein, die Nummer steht als Ziffer daneben. */
    val FORMEN = listOf("Kreis", "Quadrat", "Raute", "Dreieck", "Sechseck")
    fun form(nummer: Int): String = FORMEN[Math.floorMod(nummer - 1, FORMEN.size)]
    fun farbIndex(nummer: Int): Int = Math.floorMod(nummer - 1, FORMEN.size)

    fun groesser(g: Float): Float = (g + GROESSE_SCHRITT).coerceAtMost(GROESSE_MAX)
    fun kleiner(g: Float): Float = (g - GROESSE_SCHRITT).coerceAtLeast(GROESSE_MIN)

    /** Lage als Anteil 0..1 der freien Flaeche; nie ausserhalb des Bildschirms. */
    fun lage(wert: Float, schritt: Float): Float = (wert + schritt).coerceIn(0f, 1f)

    /** Verschiebung in Pixeln ueber die Wischgeste: neuer Anteil, begrenzt auf die freie Strecke. */
    fun ziehen(anteil: Float, deltaPx: Float, freiPx: Float): Float = if (freiPx <= 0f) 0f else (anteil + deltaPx / freiPx).coerceIn(0f, 1f)
}
