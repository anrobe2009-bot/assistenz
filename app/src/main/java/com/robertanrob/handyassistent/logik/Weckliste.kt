package com.robertanrob.handyassistent.logik

/** Ein gestellter Timer oder Wecker. Nur Art, Zeit und eine kurze Bezeichnung; keine Gespraechsinhalte. */
data class Weckeintrag(val id: Int, val art: Art, val zeitMs: Long, val name: String = "", val gesamtSek: Long = 0) {
    enum class Art { TIMER, WECKER }
}

/** Liste der gestellten Weckzeiten, als Text speicherbar ("id|art|zeit|name" je Zeile). Reine Logik. */
class Weckliste(private val eintraege: List<Weckeintrag> = emptyList()) {
    companion object {
        fun ausText(text: String?): Weckliste = Weckliste((text ?: "").lines().mapNotNull { z ->
            val t = z.split('|', limit = 5)
            if (t.size < 3) return@mapNotNull null
            val art = Weckeintrag.Art.entries.firstOrNull { it.name == t[1] } ?: return@mapNotNull null
            val id = t[0].toIntOrNull() ?: return@mapNotNull null
            val zeit = t[2].toLongOrNull() ?: return@mapNotNull null
            Weckeintrag(id, art, zeit, t.getOrNull(3).orEmpty().replace("|", " ").trim(), t.getOrNull(4)?.toLongOrNull() ?: 0L)
        })
    }

    fun alle(): List<Weckeintrag> = eintraege.sortedBy { it.zeitMs }
    fun alsText(): String = eintraege.joinToString("\n") { "${it.id}|${it.art.name}|${it.zeitMs}|${it.name.replace('|', ' ').replace('\n', ' ')}|${it.gesamtSek}" }

    fun neueId(): Int = (eintraege.maxOfOrNull { it.id } ?: 0) + 1

    fun mit(art: Weckeintrag.Art, zeitMs: Long, name: String = "", gesamtSek: Long = 0): Pair<Weckliste, Weckeintrag> {
        val e = Weckeintrag(neueId(), art, zeitMs, name, gesamtSek)
        return Weckliste(eintraege + e) to e
    }

    fun ohne(id: Int): Weckliste = Weckliste(eintraege.filter { it.id != id })
    fun ohneArt(art: Weckeintrag.Art): Weckliste = Weckliste(eintraege.filter { it.art != art })
    fun von(art: Weckeintrag.Art): List<Weckeintrag> = alle().filter { it.art == art }
    fun faellig(jetztMs: Long): List<Weckeintrag> = alle().filter { it.zeitMs <= jetztMs }
    fun finde(id: Int): Weckeintrag? = eintraege.firstOrNull { it.id == id }
}
