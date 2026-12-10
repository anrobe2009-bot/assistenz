package com.robertanrob.handyassistent.logik

data class WeckwortDatei(val name: String, val belegteBytes: Long? = null) {
    fun passt(bytes: Long): Boolean = bytes > 0 && bytes >= (belegteBytes ?: 0L)

    fun downloadPasst(bytes: Long, downloadBytes: Long?): Boolean =
        passt(bytes) && if (downloadBytes == null) belegteBytes != null else bytes == downloadBytes
}

enum class WeckwortAuswahl(val schluessel: String, val anzeige: String, val modell: WeckwortDatei) {
    // Die drei belegten Größen stammen aus den Release-HTTP-Headern im Projektprotokoll vom 08.12.2026.
    ALEXA("alexa", "Alexa", WeckwortDatei("alexa_v0.1.onnx", 854_246)),
    HEY_JARVIS("hey_jarvis", "Hey Jarvis", WeckwortDatei("hey_jarvis_v0.1.onnx")),
    HEY_MYCROFT("hey_mycroft", "Hey Mycroft", WeckwortDatei("hey_mycroft_v0.1.onnx"));

    val dateien get() = gemeinsam + modell
    val lizenzhinweis get() = "Das Modell für $anzeige stammt von openWakeWord und steht unter CC BY-NC-SA 4.0 (nicht kommerzielle Nutzung)."

    private val muster = if (schluessel == "alexa") """(?:(?:hey|hallo)\s+)?Alexa"""
        else anzeige.split(' ').joinToString("""[\s,]+""") { Regex.escape(it) }
    private val praefix = Regex("""^\s*$muster(?=$|[\s,.:!?])[\s,.:!?]*""", RegexOption.IGNORE_CASE)
    private val suffix = Regex("""(?:^|[\s,.:!?]+)$muster[\s,.:!?]*$""", RegexOption.IGNORE_CASE)

    fun ohnePraefix(satz: String): String = satz.replaceFirst(praefix, "")
    fun ohneAnrede(satz: String): String = ohnePraefix(satz).replaceFirst(suffix, "")

    fun wechseln(ziel: WeckwortAuswahl, aktivieren: (WeckwortAuswahl) -> Boolean): WeckwortAuswahl =
        if (ziel == this || !aktivieren(ziel)) this else ziel

    companion object {
        const val EINSTELLUNG = "weckwort_auswahl"
        const val RELEASE = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"
        val STANDARD = ALEXA
        private val gemeinsam = listOf(
            WeckwortDatei("melspectrogram.onnx", 1_087_958),
            WeckwortDatei("embedding_model.onnx", 1_326_578)
        )

        fun aus(schluessel: String?): WeckwortAuswahl = entries.firstOrNull { it.schluessel == schluessel } ?: STANDARD
    }
}
