package com.robertanrob.handyassistent.logik

import org.json.JSONObject

/** Reine Logik fuer Erkennung (microsoft/mai-transcribe-2) und Stimme (Harper) ueber OpenRouter. Kein Netz, kein Audio. */
object ErkennungKern {
    const val URL = "https://openrouter.ai/api/v1/audio/transcriptions"
    const val MODELL = "microsoft/mai-transcribe-2"
    const val SPRACHE = "de"
    const val DATEINAME = "aufnahme.wav"
    const val MIME = "audio/wav"
    const val ABRUFFRIST_MS = 8_000L
    const val RATE = 16_000

    fun felder(): List<Pair<String, String>> = listOf("model" to MODELL, "language" to SPRACHE, "response_format" to "json")
    fun kopfzeile(schluessel: String): String = "Bearer ${schluessel.trim()}"

    fun wav(pcm: ByteArray, rate: Int = RATE): ByteArray {
        val kopf = ByteArray(44)
        fun text(pos: Int, s: String) { for (i in s.indices) kopf[pos + i] = s[i].code.toByte() }
        fun int32(pos: Int, v: Int) { for (i in 0 until 4) kopf[pos + i] = ((v shr (8 * i)) and 0xFF).toByte() }
        fun int16(pos: Int, v: Int) { for (i in 0 until 2) kopf[pos + i] = ((v shr (8 * i)) and 0xFF).toByte() }
        text(0, "RIFF"); int32(4, 36 + pcm.size); text(8, "WAVE"); text(12, "fmt ")
        int32(16, 16); int16(20, 1); int16(22, 1); int32(24, rate); int32(28, rate * 2); int16(32, 2); int16(34, 16)
        text(36, "data"); int32(40, pcm.size)
        return kopf + pcm
    }

    /** Feld "text" der JSON-Antwort; null = nicht lesbar, "" = gueltig leer. */
    fun antwortText(json: String): String? = try {
        JSONObject(json).let { if (it.has("text")) it.optString("text", "").trim() else null }
    } catch (e: Exception) { null }

    fun fehlerCode(httpStatus: Int?, art: String? = null): String = when {
        art != null -> art
        httpStatus == null -> "unbekannt"
        else -> "http_$httpStatus"
    }
}

object StimmeKern {
    const val URL = "https://openrouter.ai/api/v1/audio/speech"
    const val MODELL = "microsoft/mai-voice-2.1-flash"
    const val STIMME = "de-DE-Harper:MAI-Voice-2.1-Flash"
    const val RATE_VORGABE = 24_000

    fun koerper(text: String): String = JSONObject()
        .put("model", MODELL).put("voice", STIMME).put("input", text)
        .put("response_format", "pcm").put("speed", 1.0).toString()

    /** Sobald Harper Audiodaten ausgegeben hat, gehört ihm die gesamte Ansage. */
    internal fun harperWiedergeben(spielen: (() -> Unit) -> Unit, fehler: (Exception) -> Unit): Boolean {
        var begonnen = false
        return try {
            spielen { begonnen = true }
            true
        } catch (e: Exception) {
            fehler(e)
            begonnen
        }
    }

    fun abtastrate(mime: String?): Int = mime?.let {
        Regex("(?:^|[;,\\s])rate\\s*=\\s*\"?(\\d+)", RegexOption.IGNORE_CASE).find(it)?.groupValues?.get(1)?.toIntOrNull()
    }?.takeIf { it > 0 } ?: RATE_VORGABE
}

/** Welcher Weg: OpenRouter nur mit Schluessel, Netz und solange nichts gescheitert ist; sonst Android. */
object Weg {
    enum class Art { OPENROUTER, ANDROID }
    fun waehle(schluesselDa: Boolean, netzDa: Boolean, gesperrt: Boolean): Art =
        if (schluesselDa && netzDa && !gesperrt) Art.OPENROUTER else Art.ANDROID
}
