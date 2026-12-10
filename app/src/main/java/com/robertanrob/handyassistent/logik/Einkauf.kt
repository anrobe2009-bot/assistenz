package com.robertanrob.handyassistent.logik

/** Ein Eintrag fuer den Einkaufszettel: [artikel] (Pflicht), [menge] und [markt] optional. */
data class Posten(val artikel: String, val menge: String = "", val markt: String = "")

/** Antwort der HAUSGEMACHT-Schnittstelle: ok, code und ein vorlesbarer Satz. */
data class EinkaufAntwort(val ok: Boolean, val code: String, val text: String)

/** Verbindung zu HAUSGEMACHT. null = die App ist nicht installiert oder nicht erreichbar. */
interface EinkaufTor {
    fun hinzufuegen(p: Posten): EinkaufAntwort?
}

/**
 * Einkaufszettel per Sprache ("trag Blumenkohl in den Einkaufszettel ein", "Milch, Eier und Butter", "zwei Liter Milch").
 * Hinzufuegen laeuft ueber die Schnittstelle von HAUSGEMACHT (schnittstelle_einkauf.md). Reine Logik, ohne Android.
 */
object Einkauf {
    const val MAX_POSTEN = 15
    const val TEXT_NICHT_DA = "HAUSGEMACHT ist nicht installiert oder gerade nicht erreichbar. Sobald die App da ist, trage ich gern für dich ein."
    const val TEXT_ABSENDER = "HAUSGEMACHT lässt mich noch nicht auf den Einkaufszettel schreiben. Bitte prüfe dort die Freigabe für den Assistenten."
    const val TEXT_LEER = "Was soll auf den Einkaufszettel? Sage zum Beispiel: trag Milch in den Einkaufszettel ein."

    private val ZETTEL = Regex("(?i)einkaufs(?:zettel|liste)")
    private val VERBEN = setOf("trag", "trage", "tragt", "setz", "setze", "schreib", "schreibe", "pack", "packe", "fuege", "nimm", "leg", "lege", "notier", "notiere", "schreibs")
    private val NO_GO = setOf("was", "wie", "lies", "lese", "zeig", "zeige", "vorlesen", "loesch", "loesche", "streich", "streiche", "entferne", "leer", "leere")

    private val UNITEN = setOf(
        "liter", "l", "kilo", "kilogramm", "kg", "gramm", "g", "pfund", "packung", "packungen", "paket", "pakete", "flasche", "flaschen",
        "dose", "dosen", "stueck", "bund", "becher", "glas", "glaeser", "tuete", "tueten", "kasten", "kaesten", "beutel", "rolle", "rollen", "tafel", "tafeln", "ml"
    )

    /** Wahr, wenn der Satz etwas auf den Einkaufszettel setzen will (Verb plus Zettel; Fragen und Loeschen zaehlen nicht). */
    fun istEinkaufBefehl(satz: String): Boolean {
        if (!ZETTEL.containsMatchIn(satz)) return false
        val w = Sprache.norm(satz).split(' ')
        return w.any { it in VERBEN } && w.none { it in NO_GO }
    }

    /** Gesprochener Eintrag wie "zwei Liter Milch" oder "Eier" als Posten, sonst null. Die Schreibweise des Artikels bleibt. */
    fun posten(roh: String): Posten? {
        val teile = roh.trim().trim('.', ',', ';', '!', '?').split(Regex("\\s+")).filter { it.isNotEmpty() }
        if (teile.isEmpty()) return null
        var i = 0
        var menge = ""
        val zahl = zahlVon(teile[0])
        if (zahl != null) {
            i = 1
            val einheit = teile.getOrNull(1)?.let { Sprache.norm(it) }
            if (einheit != null && einheit in UNITEN && teile.size > 2) { menge = "$zahl ${teile[1]}"; i = 2 }
            else if (teile.size > 1 && !(Sprache.norm(teile[0]) in setOf("ein", "eine", "einen", "einem", "einer"))) menge = zahl
        }
        if (i == 0 && Sprache.norm(teile[0]) in setOf("ein", "eine", "einen", "etwas", "noch", "auch", "mal", "ein paar")) i = 1
        val artikel = teile.drop(i).joinToString(" ").trim()
        if (artikel.isEmpty()) return null
        return Posten(artikel.replaceFirstChar { it.uppercase() }, menge)
    }

    private fun zahlVon(wort: String): String? {
        if (Regex("\\d+(?:[.,]\\d+)?").matches(wort)) return wort.replace(',', '.').removeSuffix(".0")
        val n = Sprache.norm(wort)
        if (n in setOf("ein", "eine", "einen", "einem", "einer", "eins")) return "1"
        return Sprache.zahl(n)?.toString()
    }

    /** Alle Posten des Satzes: Fuellwoerter und die Zettel-Wendung fallen weg, Kommas und "und" trennen. Optional ein Markt am Ende ("bei Rewe"). */
    fun lies(satz: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): List<Posten> {
        var t = weckwort.ohnePraefix(satz).trim()
        t = t.replace(Regex("(?i)\\b(?:in|auf|an|zu|zum|zur|für)\\s+(?:den|die|dem|das|der|meinen|meine|unseren|unsere|unserem|unsere)?\\s*einkaufs(?:zettel|liste)s?\\b"), " ")
        t = t.replace(Regex("(?i)\\beinkaufs(?:zettel|liste)s?\\b"), " ")
        t = t.replace(Regex("(?i)^\\s*(?:bitte\\s+)?(?:kannst du\\s+)?(?:bitte\\s+)?(?:trag|trage|setz|setze|schreib|schreibe|pack|packe|füg|füge|fuege|nimm|leg|lege|notier|notiere)\\b"), " ")
        t = t.replace(Regex("(?i)\\b(?:mir|uns|noch|bitte|doch|mal|auch|außerdem|ausserdem|dazu|drauf|hinzu|ein|auf|ab)\\b"), " ")
        var markt = ""
        Regex("(?i)\\bbei\\s+(\\S+(?:\\s+\\S+)?)\\s*$").find(t)?.let { markt = it.groupValues[1].trim('.', ',', '!'); t = t.substring(0, it.range.first) }
        return t.split(Regex("\\s*(?:(?<!\\d),|,(?!\\d)|;|\\bund\\b|\\bsowie\\b)\\s*", RegexOption.IGNORE_CASE))
            .mapNotNull { posten(it) }.take(MAX_POSTEN).map { it.copy(markt = markt) }
    }

    /** Eintragen und den gesprochenen Satz bauen. Jeder Posten ist ein eigener Aufruf. */
    fun eintragen(posten: List<Posten>, tor: EinkaufTor): String {
        if (posten.isEmpty()) return TEXT_LEER
        val gut = ArrayList<Posten>(); val zusammen = ArrayList<Posten>(); val fehler = LinkedHashSet<String>()
        for (p in posten) {
            val a = try { tor.hinzufuegen(p) } catch (e: Exception) { null }
            when {
                a == null -> { fehler.add(TEXT_NICHT_DA); break }       // nicht erreichbar: die anderen scheitern genauso
                a.ok && a.code == "ok_zusammengefasst" -> { gut.add(p); zusammen.add(p) }
                a.ok -> gut.add(p)
                a.code == "fehler_absender" -> { fehler.add(TEXT_ABSENDER); break }
                else -> fehler.add(a.text.ifBlank { "${p.artikel} konnte ich nicht eintragen." })
            }
        }
        val teile = ArrayList<String>()
        if (gut.isNotEmpty()) teile.add(aufzaehlung(gut.map { it.artikel }) + (if (gut.size == 1) " steht" else " stehen") + " auf dem Einkaufszettel.")
        if (zusammen.isNotEmpty()) teile.add(aufzaehlung(zusammen.map { it.artikel }) + (if (zusammen.size == 1) " war" else " waren") + " schon drauf, ich habe die Menge zusammengefasst.")
        teile.addAll(fehler.take(2))
        return teile.joinToString(" ")
    }

    private fun aufzaehlung(l: List<String>): String = when (l.size) {
        1 -> l[0]
        else -> l.dropLast(1).joinToString(", ") + " und " + l.last()
    }
}
