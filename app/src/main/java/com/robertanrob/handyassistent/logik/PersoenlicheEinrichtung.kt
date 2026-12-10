package com.robertanrob.handyassistent.logik

enum class PersoenlicheEinrichtung(val frage: String, val knopf: String) {
    NAME("Wie soll ich dich nennen? Sage deinen Namen oder sage später.", "Name speichern"),
    ORT("In welchem Ort wohnst du? Sage den Ort fürs Wetter oder sage später.", "Wohnort speichern"),
    OPENROUTER("Möchtest du OpenRouter verbinden? Sage verbinden oder später.", "Mit OpenRouter verbinden"),
    WECKWORT("${WeckwortAuswahl.STANDARD.lizenzhinweis} Sage laden oder später.", "Weckwort laden (nur privat)"),
    FERTIG("", "");

    /** Beim eigenen Weckwort ([eigenerName] gesetzt) nennt der Hinweis dessen Namen statt eines festen Wortes. */
    fun frage(weckwort: WeckwortAuswahl, eigenerName: String? = null): String = when {
        this != WECKWORT -> frage
        eigenerName.isNullOrBlank() -> "${weckwort.lizenzhinweis} Sage laden oder später."
        else -> "Für $eigenerName brauche ich Erkennungsmodelle von openWakeWord. Sie stehen unter CC BY-NC-SA 4.0 (nicht kommerzielle Nutzung). Sage laden oder später."
    }

    val weiter: PersoenlicheEinrichtung get() = entries.getOrElse(ordinal + 1) { FERTIG }

    enum class Eingabe { WERT, AUSFUEHREN, SPAETER, WIEDERHOLEN }

    fun sprache(text: String): Eingabe {
        val wort = Sprache.norm(text).removePrefix("bitte ").removeSuffix(" bitte")
        if (wort in setOf("spaeter", "ueberspringen", "nein")) return Eingabe.SPAETER
        if (wort.isBlank()) return Eingabe.WIEDERHOLEN
        return when (this) {
            NAME, ORT -> Eingabe.WERT
            OPENROUTER -> if (wort in setOf("verbinden", "openrouter verbinden", "ja")) Eingabe.AUSFUEHREN else Eingabe.WIEDERHOLEN
            WECKWORT -> if (wort in setOf("laden", "weckwort laden", "ja")) Eingabe.AUSFUEHREN else Eingabe.WIEDERHOLEN
            FERTIG -> Eingabe.WIEDERHOLEN
        }
    }

    companion object {
        fun nameAusAntwort(text: String): String =
            text.trim().replace(Regex("^(ich heiße|ich heisse|mein name ist) +", RegexOption.IGNORE_CASE), "")
                .trimEnd('.', '!', '?').trim().take(80)

        fun aus(gespeichert: String): PersoenlicheEinrichtung = entries.firstOrNull { it.name == gespeichert } ?: NAME
    }
}
