package com.robertanrob.handyassistent.logik

/** Sucht und bereitet den Fund innerhalb eines gemeinsamen Zeitbudgets auf. */
object Netzsuche {
    const val FRIST_MS = 15_000L
    const val FEHLER = "Die Suche hat nicht geklappt."

    data class Fund(val text: String, val quellen: List<LlmKern.Quelle>)

    fun abrufen(
        frage: String,
        zeit: String,
        hier: Boolean,
        ort: String,
        endeMs: Long,
        jetzt: () -> Long,
        abruf: (String, Long) -> String?,
        fehler: (Exception) -> Unit,
        weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD,
        eigenerName: String? = null
    ): Fund? {
        fun antwort(anfrage: String, hoechstensMs: Long): LlmKern.Antwort? {
            val rest = (endeMs - jetzt() - 300).coerceAtMost(hoechstensMs)
            if (rest <= 0) return null
            return try {
                abruf(anfrage, rest)?.let(LlmKern::lies)
                    ?.takeIf { LlmKern.fundKurz(it.text).isNotBlank() }
            } catch (e: Exception) {
                fehler(e)
                null
            }
        }

        val ohneName = if (eigenerName.isNullOrBlank()) frage else EigenerName.ohnePraefix(frage, eigenerName)
        val befehl = weckwort.ohnePraefix(ohneName)
        val fund = antwort(LlmKern.suchAnfrage(befehl, zeit, hier, ort), 10_000)
            ?: antwort(LlmKern.suchAnfrage(befehl, zeit, hier, ort, LlmKern.MODELL_SUCHE_AUSWEG), FRIST_MS)
            ?: return null
        val formuliert = antwort(LlmKern.formulierAnfrage(befehl, fund.text, zeit, weckwort), 2_000)
        val text = formuliert?.text?.let(LlmKern::sprechtext) ?: LlmKern.fundKurz(fund.text)
        return Fund(text, fund.quellen).takeIf { jetzt() < endeMs }
    }
}
