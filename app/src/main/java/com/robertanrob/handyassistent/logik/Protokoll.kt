package com.robertanrob.handyassistent.logik

/**
 * Ereignisse und Fehlerdiagnosen ohne Gesprächs- oder Kontaktdaten.
 * Ereignis und Schlüssel bestehen aus Kleinbuchstaben, Ziffern und Unterstrichen. Ereigniswerte sind Zahlen.
 */
object Protokoll {
    private val NAME = Regex("^[a-z][a-z0-9_]{0,39}$")

    fun zeile(zeit: Long, ereignis: String, werte: Map<String, Long> = emptyMap()): String {
        if (!NAME.matches(ereignis)) return "$zeit ereignis_ungueltig"
        val sb = StringBuilder().append(zeit).append(' ').append(ereignis)
        for ((k, v) in werte) if (NAME.matches(k)) sb.append(' ').append(k).append('=').append(v)
        return sb.toString()
    }

    /** Fehlerzeile: nur der Klassenname der Ausnahme, nie ihre Meldung (die kann Text oder Nummern enthalten). */
    fun fehlerZeile(zeit: Long, ort: String, fehler: Throwable): String {
        val o = if (NAME.matches(ort)) ort else "ort_ungueltig"
        val klasse = fehler.javaClass.simpleName.filter { it.isLetterOrDigit() }.take(60)
        return "$zeit fehler ort=$o klasse=$klasse"
    }

    internal fun kontaktFehlerZeile(zeit: Long, ort: String, fehler: Throwable, daten: KontaktDialog.Daten): String {
        val meldung = fehler.message.orEmpty()
            .replace(daten.name, "⟨Name⟩", ignoreCase = true)
            .replace(daten.nummer, "⟨Nummer⟩")
            .replace(Regex("""'[^']*'|"[^"]*"|\[[^]]*]"""), "[…]")
            .map { if (it.isISOControl()) ' ' else it }.joinToString("")
        return "${fehlerZeile(zeit, ort, fehler)} meldung=${maskiere(meldung).take(300).ifBlank { "keine" }}"
    }

    /** Ersetzt jede Ziffernfolge ab drei Ziffern (auch mit Leerzeichen, Bindestrich, Plus, Klammern) durch #. */
    fun maskiere(text: String): String =
        Regex("\\+?[0-9][0-9 ()/.\\-]{1,}[0-9]|[0-9]{3,}").replace(text) { m ->
            if (m.value.count { it.isDigit() } >= 3) "#" else m.value
        }
}
