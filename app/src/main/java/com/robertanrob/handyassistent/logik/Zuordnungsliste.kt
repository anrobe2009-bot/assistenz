package com.robertanrob.handyassistent.logik

/**
 * Eigene Zuordnung von Bezeichnungen ("Bruder", "Schwiegermutter") zu Kontaktnamen.
 * Gespeichert wird nur Bezeichnung und Kontaktname, nie eine Nummer.
 */
class Zuordnungsliste private constructor(private val eintraege: Map<String, Pair<String, String>>) {
    constructor() : this(emptyMap())

    /** Bezeichnung (wie eingegeben) und Kontaktname, alphabetisch. */
    fun alle(): List<Pair<String, String>> = eintraege.values.sortedBy { it.first.lowercase() }

    fun kontaktName(bezeichnung: String): String? = eintraege[schluessel(bezeichnung)]?.second

    /** Genau oder unscharf (ein Tippfehler der Spracherkennung) gefunden. */
    fun suche(gesprochen: String): String? {
        val s = schluessel(gesprochen)
        if (s.isEmpty()) return null
        eintraege[s]?.let { return it.second }
        val best = eintraege.keys.maxByOrNull { Namensvergleich.aehnlichkeit(s, it) } ?: return null
        return if (Namensvergleich.aehnlichkeit(s, best) >= Namensvergleich.SICHER) eintraege[best]?.second else null
    }

    fun mit(bezeichnung: String, kontaktName: String): Zuordnungsliste {
        val b = bezeichnung.trim()
        val k = kontaktName.trim()
        if (schluessel(b).isEmpty() || k.isEmpty()) return this
        return Zuordnungsliste(eintraege + (schluessel(b) to (b to k)))
    }

    fun ohne(bezeichnung: String): Zuordnungsliste = Zuordnungsliste(eintraege - schluessel(bezeichnung))

    /** Eine Zeile je Eintrag: Bezeichnung TAB Kontaktname (Tabs und Zeilenumbrueche in Namen werden zu Leerzeichen). */
    fun alsText(): String = alle().joinToString("\n") { "${rein(it.first)}\t${rein(it.second)}" }

    companion object {
        fun schluessel(bezeichnung: String): String = Namensvergleich.normalisiere(bezeichnung)
        private fun rein(s: String) = s.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ')

        fun ausText(text: String?): Zuordnungsliste {
            var l = Zuordnungsliste()
            text.orEmpty().lines().forEach { z ->
                val teile = z.split('\t')
                if (teile.size == 2) l = l.mit(teile[0], teile[1])
            }
            return l
        }
    }
}
