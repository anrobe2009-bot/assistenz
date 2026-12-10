package com.robertanrob.handyassistent.logik

/**
 * Wetterfragen erkennen wie am PC (assi_wetter.py): Ort, Tageszahl, Stufe. Ohne Ortsangabe bleibt der Ort leer.
 * Reine Logik.
 */
object WetterFrage {
    private val SCHLUESSEL = listOf("wetter", "regnet", "regen", "temperatur", "wie warm", "wie kalt", "grad draussen", "grad draußen", "sonne", "schneit", "vorhersage", "aussichten")
    private val AUSFUEHRLICH = listOf(
        "wetterbericht", "bericht", "prognose", "vorhersage", "aussichten", "ausfuehrlich", "ausführlich", "genau", "alles", "woche", "wochenende",
        "naechsten tage", "nächsten tage", "kommenden tage", "mehrere tage", "luftfeuchtigkeit", "gefuehlt", "gefühlt", "wind", "im detail", "details"
    )
    private val NUR_TEMP = listOf("wie warm", "wie kalt", "wieviel grad", "wie viel grad", "wie viele grad", "temperatur")
    private val MARKER = listOf(" in ", " fuer ", " für ", " bei ", " um ")
    private val FUELL = setOf(
        "wie", "was", "wo", "ist", "sind", "wird", "werden", "war", "sein", "das", "der", "die", "den", "dem", "des", "ein", "eine", "einen", "es", "und", "oder",
        "aber", "denn", "doch", "mal", "bitte", "mir", "mich", "du", "ich", "sag", "sage", "erzaehl", "erzähl", "zeig", "zeige", "gib", "hol", "hole", "schau", "guck",
        "kannst", "koennen", "können", "wetter", "temperatur", "temperaturen", "grad", "regen", "regnet", "regnen", "sonne", "sonnig", "schnee", "schneit", "wind",
        "vorhersage", "aussichten", "wettervorhersage", "wetterbericht", "heute", "morgen", "uebermorgen", "übermorgen", "gestern", "jetzt", "gerade", "spaeter",
        "später", "nachher", "abend", "abends", "nachmittag", "vormittag", "nacht", "frueh", "früh", "woche", "wochenende", "wochen", "tage", "tagen", "naechste",
        "nächste", "naechsten", "nächsten", "kommende", "kommenden", "in", "im", "am", "an", "auf", "bei", "beim", "fuer", "für", "um", "von", "vom", "nach", "zu",
        "zum", "zur", "aus", "eigentlich", "gleich", "draussen", "draußen", "warm", "kalt", "kuehl", "kühl", "heiss", "heiß", "hier", "dort", "da", "so",
        "viel", "wieviel", "prozent", "wahrscheinlich", "luftfeuchtigkeit", "feuchtigkeit", "feucht", "regenwahrscheinlichkeit", "wahrscheinlichkeit", "schirm",
        "regenschirm", "jacke", "brauche", "braucht", "brauchen", "hoechsttemperatur", "höchsttemperatur", "tiefsttemperatur", "aussicht", "bewoelkt", "bewölkt",
        "gewitter", "sturm", "nebel", "frost", "hitze", "grade", "wetterlage", "windig", "regnerisch", "mitnehmen", "muss", "mitnehme", "nehmen", "vierzehn", "zehn", "sieben", "drei", "zwei"
    )
    private val KEIN_ORT_ENDEN = listOf("daten", "bericht", "berichte", "werte", "angaben", "vorhersage", "aussichten", "schirm", "jacke", "prognose", "uebersicht", "übersicht", "verlauf", "trend")
    private val ZEIT_IM_ORT = listOf("tag", "tage", "tagen", "woche", "wochen", "monat", "stunde", "stunden", "naechst", "nächst", "kommend", "morgen", "heute", "uebermorgen", "übermorgen")

    fun istWetterfrage(satz: String): Boolean {
        val k = satz.lowercase()
        return SCHLUESSEL.any { it in k }
    }

    /** Wie viele Tage die Frage umfasst, ab heute gezaehlt (1 bis 16). */
    fun tage(satz: String): Int {
        val k = satz.lowercase()
        Regex("(\\d{1,2})\\s*tag").find(k)?.let { return it.groupValues[1].toInt().coerceIn(1, 16) }
        for ((w, n) in listOf("vierzehn tag" to 14, "zehn tag" to 10, "sieben tag" to 7, "drei tag" to 3, "zwei tag" to 2)) if (w in k) return n
        Regex("(\\d{1,2})\\s*woche").find(k)?.let { return (it.groupValues[1].toInt() * 7).coerceIn(1, 16) }
        if ("zwei wochen" in k) return 14
        if ("woche" in k || "naechsten tage" in k || "nächsten tage" in k || "kommenden tage" in k) return 7
        if ("uebermorgen" in k || "übermorgen" in k) return 3
        if ("morgen" in k || "die naechsten" in k) return 2
        return 1
    }

    /** Wahr, wenn ausdruecklich nur nach morgen gefragt wird. */
    fun nurMorgen(satz: String): Boolean {
        val k = satz.lowercase()
        return "morgen" in k && "heute" !in k && "übermorgen" !in k && "uebermorgen" !in k
    }

    private fun ausfuehrlich(satz: String): Boolean {
        val k = satz.lowercase()
        return AUSFUEHRLICH.any { it in k } || tage(satz) > 1
    }

    private fun nurTemperatur(satz: String): Boolean {
        val k = satz.lowercase()
        if (NUR_TEMP.none { it in k } || "wetter" in k || AUSFUEHRLICH.any { it in k }) return false
        if ("morgen" in k || "uebermorgen" in k || "übermorgen" in k) return false
        return tage(satz) <= 1
    }

    /** temperatur, kurz oder ganz: Stufe fuer die beilaeufige Frage nach heute. */
    fun stufe(satz: String): String {
        val k = satz.lowercase()
        if (nurTemperatur(satz)) return "temperatur"
        if ("wetter" in k && tage(satz) <= 1 && (ausfuehrlich(satz) || "heute" in k || "wird" in k)) return "ganz"
        return "kurz"
    }

    private fun kannOrtSein(kand: String): Boolean {
        for (wort in kand.split(' ')) {
            val k = wort.lowercase().trim('.', ',', ';', ':', '!', '?')
            if (k.isEmpty()) continue
            if (k.any { it.isDigit() } || k in FUELL || KEIN_ORT_ENDEN.any { k.endsWith(it) } || ZEIT_IM_ORT.any { k.contains(it) }) return false
        }
        return true
    }

    /** Ort aus der Frage: erst hinter "in/fuer/bei", sonst ein grossgeschriebenes Wort, das kein Wetterwort ist; sonst null. */
    fun ort(satz: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): String? {
        var roh = weckwort.ohneAnrede(satz).trim()
        if (roh.isEmpty()) return null
        for (z in "?!,.;:") roh = roh.replace(z, ' ')
        val klein = " " + roh.lowercase() + " "
        for (m in MARKER) {
            val st = klein.indexOf(m)
            if (st < 0) continue
            val rest = roh.substring((st + m.length - 1).coerceAtMost(roh.length)).split(' ').filter { it.isNotEmpty() }
            val uebrig = rest.filter { it.lowercase() !in FUELL }
            if (uebrig.isNotEmpty()) {
                val k = uebrig.take(3).joinToString(" ").trim()
                if (k.length >= 3 && kannOrtSein(k)) return k
            }
        }
        val w = roh.split(' ').filter { it.isNotEmpty() }
        for (wort in w.drop(1)) {
            if (wort.length < 3 || !wort[0].isUpperCase() || wort.lowercase() in FUELL || !kannOrtSein(wort)) continue
            return wort
        }
        return null
    }

    /** Die Aktion zur Frage, oder null, wenn es keine Wetterfrage ist. */
    fun erkenne(satz: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): Aktion.Wetter? {
        if (!istWetterfrage(satz)) return null
        val t = tage(satz)
        return Aktion.Wetter(ort(satz, weckwort).orEmpty(), nurMorgen(satz), t, if (t <= 1 && !nurMorgen(satz)) stufe(satz) else "kurz", Sprache.norm(satz))
    }
}
