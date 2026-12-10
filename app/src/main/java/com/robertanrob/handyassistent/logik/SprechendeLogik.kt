package com.robertanrob.handyassistent.logik

import kotlin.math.sqrt

/**
 * Sprechende-Erkennung auf Pegeln (RMS 0..1), kein Audio. Schneidet Abschnitte aus einer durchgehenden Aufnahme:
 * Beginn nach kurzer Stimme ueber der Schwelle, Ende nach 700 ms Stille. Schwelle adaptiv, mindestens 0,007.
 */
class SprechendeLogik(
    private val stilleEndeMs: Long = STILLE_ENDE_MS,
    private val beginnMinMs: Long = BEGINN_MIN_MS,
    private val maxAbschnittMs: Long = MAX_ABSCHNITT_MS
) {
    companion object {
        const val STILLE_ENDE_MS = 700L
        const val BEGINN_MIN_MS = 100L
        const val MIN_STIMME_MS = 250L
        const val MAX_ABSCHNITT_MS = 30_000L
        const val VORLAUF_MS = 300L
        const val EINLERN_MS = 300L
        const val SCHWELLE_MIN = 0.007
        const val RAUSCH_FAKTOR = 2.0
        const val RAUSCH_BODEN_MAX = 0.03

        fun rms(samples: ShortArray, anzahl: Int): Double {
            if (anzahl <= 0) return 0.0
            var summe = 0.0
            for (i in 0 until anzahl) { val v = samples[i] / 32768.0; summe += v * v }
            return sqrt(summe / anzahl)
        }
    }

    enum class Ereignis { NICHTS, SPRECHBEGINN, ABSCHNITT_ENDE, ABSCHNITT_VERWORFEN }

    private var ersterMs = -1L
    private var letzterMs = 0L
    private var boden = -1.0
    private var kandidatMs: Long? = null
    private var imAbschnitt = false
    private var abschnittBeginnMs = 0L
    private var letzteStimmeMs = 0L
    private var stimmeMs = 0L

    fun stimmeBeginnMs(): Long = abschnittBeginnMs
    fun stimmeEndeMs(): Long = letzteStimmeMs
    fun stimmeDauerMs(): Long = stimmeMs
    fun schwelle(): Double = if (boden < 0) SCHWELLE_MIN else maxOf(SCHWELLE_MIN, minOf(boden, RAUSCH_BODEN_MAX) * RAUSCH_FAKTOR)
    fun laeuftAbschnitt(): Boolean = imAbschnitt

    fun pegel(rms: Double, jetztMs: Long): Ereignis {
        if (ersterMs < 0) { ersterMs = jetztMs; letzterMs = jetztMs }
        val dt = (jetztMs - letzterMs).coerceAtLeast(0)
        letzterMs = jetztMs
        if (jetztMs - ersterMs < EINLERN_MS) {
            if (rms > 0.0) boden = if (boden < 0) rms else minOf(boden, rms)
            return Ereignis.NICHTS
        }
        val stimme = rms > schwelle()
        if (!imAbschnitt) {
            if (!stimme) {
                if (rms > 0.0) boden = if (boden < 0) rms else minOf(boden, rms)
                kandidatMs = null
                return Ereignis.NICHTS
            }
            val k = kandidatMs ?: jetztMs.also { kandidatMs = it }
            if (jetztMs - k < beginnMinMs) return Ereignis.NICHTS
            imAbschnitt = true
            abschnittBeginnMs = k
            letzteStimmeMs = jetztMs
            stimmeMs = jetztMs - k
            kandidatMs = null
            return Ereignis.SPRECHBEGINN
        }
        if (stimme) { letzteStimmeMs = jetztMs; stimmeMs += dt }
        val stille = jetztMs - letzteStimmeMs
        val zuLang = jetztMs - abschnittBeginnMs >= maxAbschnittMs
        if (stille >= stilleEndeMs || zuLang) {
            imAbschnitt = false
            return if (stimmeMs >= MIN_STIMME_MS) Ereignis.ABSCHNITT_ENDE else Ereignis.ABSCHNITT_VERWORFEN
        }
        return Ereignis.NICHTS
    }

    /** Zweites Antippen mitten im Satz: den laufenden Abschnitt als beendet melden (oder verwerfen, wenn zu kurz). */
    fun erzwingeEnde(): Ereignis {
        if (!imAbschnitt) return Ereignis.NICHTS
        imAbschnitt = false
        return if (stimmeMs >= MIN_STIMME_MS) Ereignis.ABSCHNITT_ENDE else Ereignis.ABSCHNITT_VERWORFEN
    }
}
