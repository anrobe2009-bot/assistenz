package com.robertanrob.handyassistent.logik

import kotlin.math.PI
import kotlin.math.sin

enum class Rahmenphase(val farbe: Int?) {
    RUHE(null),
    HOERT(0xFFFFE600.toInt()),
    DENKT(0xFF00E5D4.toInt()),
    SPRICHT(0xFFFF9F0A.toInt());

    companion object {
        const val BREITE_DP = 16
    }
}

/** Was auf dem Bildschirm erscheint: "Welle + Rahmen" (Standard), nur Welle, nur Rahmen oder nichts. */
enum class Anzeigeart(val schluessel: String, val bezeichnung: String, val welle: Boolean, val rahmen: Boolean) {
    WELLE_RAHMEN("welle_rahmen", "Welle und Rahmen", true, true),
    NUR_WELLE("nur_welle", "Nur Welle", true, false),
    NUR_RAHMEN("nur_rahmen", "Nur Rahmen", false, true),
    AUS("aus", "Aus", false, false);

    companion object {
        fun aus(schluessel: String?): Anzeigeart = entries.firstOrNull { it.schluessel == schluessel } ?: WELLE_RAHMEN
    }
}

/** Ein fertiges Bild: Farbe, ob Rahmen und/oder Welle, und ob die Welle sich bewegt. */
data class Rahmenbild(val phase: Rahmenphase, val farbe: Int, val rahmen: Boolean, val welle: Boolean, val animiert: Boolean)

/** Entscheidet, was gezeigt wird; ist das Systemfenster nicht moeglich, bekommt die App das Bild zurueck. */
class Statusrahmen(private val overlay: (Rahmenbild?) -> Boolean) {
    fun bild(phase: Rahmenphase, art: Anzeigeart, animationenAus: Boolean): Rahmenbild? {
        val farbe = phase.farbe ?: return null
        if (!art.welle && !art.rahmen) return null
        return Rahmenbild(phase, farbe, art.rahmen, art.welle, !animationenAus)
    }

    fun anzeigen(phase: Rahmenphase, art: Anzeigeart, overlayErlaubt: Boolean, animationenAus: Boolean = false): Rahmenbild? {
        val bild = bild(phase, art, animationenAus)
        val extern = overlay(bild.takeIf { overlayErlaubt })
        return bild.takeUnless { overlayErlaubt && extern }
    }
}

/** Gemeinsame Pegelquelle: Mikrofon beim Zuhoeren, Ausgabe beim Sprechen (Werte 0..1, negativ = unbekannt). */
object Pegel {
    @Volatile var eingang = 0f
    @Volatile var ausgang = -1f
    /** Nur fuer den Probe-Ausloeser: erzeugt einen sprechaehnlichen Pegel ohne Mikrofon. */
    @Volatile var simuliert = false
}

/** Rechnet Pegel in Ausschlag um und formt die Welle. Alles rein rechnerisch, ohne Android. */
object Wellenform {
    const val RUHE_AUSSCHLAG = 0.10f
    const val BAND_ANTEIL = 0.25f

    /** RMS (0..1, Sprache liegt meist bei 0,02 bis 0,2) -> Ausschlag 0..1 mit kleinem Grundwert, damit die Welle sichtbar bleibt. */
    fun ausschlag(rms: Float): Float {
        if (rms.isNaN() || rms <= 0f) return RUHE_AUSSCHLAG
        val s = Math.pow((rms / 0.12).coerceIn(0.0, 1.0), 0.6).toFloat()
        return (RUHE_AUSSCHLAG + (1f - RUHE_AUSSCHLAG) * s).coerceIn(RUHE_AUSSCHLAG, 1f)
    }

    /** Ruhig pulsierend beim Denken. */
    fun denken(sekunden: Float): Float = 0.28f + 0.14f * sin(2f * PI.toFloat() * sekunden / 1.8f)

    /** Sprechaehnlicher Ersatzpegel (Probe und Android-Stimme ohne Pegelzugriff). */
    fun ersatz(sekunden: Float): Float {
        val t = 2f * PI.toFloat() * sekunden
        return (0.5f + 0.3f * sin(t * 1.3f) + 0.2f * sin(t * 3.1f)).coerceIn(0f, 1f) * 0.12f
    }

    /** Sanfter Auslauf auf dem aeusseren Fuenftel jeder Seite. */
    fun randhuelle(x: Float): Float {
        val rand = (minOf(x, 1f - x) / 0.2f).coerceIn(0f, 1f)
        return rand * rand * (3f - 2f * rand)
    }

    /** Hoehe der Welle an Stelle x (0..1) zur Zeit t, Ergebnis -1..1 mal Ausschlag. */
    fun hoehe(x: Float, sekunden: Float, ausschlag: Float): Float {
        val tau = 2f * PI.toFloat()
        val huelle = 0.35f + 0.65f * sin(PI.toFloat() * x.coerceIn(0f, 1f))
        val f = 0.6f * sin(tau * 1.5f * x - 6f * sekunden) + 0.3f * sin(tau * 3.2f * x + 9f * sekunden) +
            0.1f * sin(tau * 5.5f * x - 13f * sekunden)
        return (f * huelle * randhuelle(x) * ausschlag).coerceIn(-1f, 1f)
    }
}

/** Schnell steigend, langsam fallend: macht den Ausschlag fluessig statt zappelig. */
class Pegelglaettung(private val anstieg: Float = 0.6f, private val abfall: Float = 0.15f) {
    var wert = 0f
        private set

    fun schritt(ziel: Float): Float {
        val k = if (ziel > wert) anstieg else abfall
        wert += (ziel - wert) * k
        return wert
    }
}
