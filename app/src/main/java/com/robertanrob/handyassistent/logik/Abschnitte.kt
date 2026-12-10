package com.robertanrob.handyassistent.logik

import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/**
 * Buchhaltung EINER Aeusserung (Abschnitte, jeder einzeln erkannt). Die Antwort darf erst ausgeloest werden,
 * wenn [offeneErkennungen] 0 ist. Gemerkt wird nur die Zeichenzahl, nie der Text.
 */
class OpenRouterAeusserung {
    enum class Urteil { TEXT, LEER_WEITER, RUECKFALL_LEER }

    private val sperre = ReentrantLock()
    private var offen = 0
    private var zeichen = 0

    fun abschnittGesendet(): Unit = sperre.withLock { offen++ }

    fun antwortDa(laenge: Int): Urteil = sperre.withLock {
        if (offen > 0) offen--
        zeichen += laenge.coerceAtLeast(0)
        when {
            laenge > 0 -> Urteil.TEXT
            zeichen == 0 && offen == 0 -> Urteil.RUECKFALL_LEER
            else -> Urteil.LEER_WEITER
        }
    }

    fun fehlerDa(): Unit = sperre.withLock { if (offen > 0) offen-- }
    fun offeneErkennungen(): Int = sperre.withLock { offen }
    fun neueAeusserung() = sperre.withLock { offen = 0; zeichen = 0 }
}

/** Fuegt die Texte der Abschnitte in der Reihenfolge ihrer Aufnahme zusammen, auch wenn die Antworten durcheinander kommen. */
class AbschnittSammler {
    private val sperre = ReentrantLock()
    private val teile = java.util.TreeMap<Int, String>()
    private var naechste = 0

    /** Vergibt die Nummer fuer den naechsten Abschnitt (bei dessen Aufnahme). */
    fun neuerAbschnitt(): Int = sperre.withLock { naechste++ }

    fun text(nummer: Int, text: String) = sperre.withLock { teile[nummer] = text.trim() }

    fun gesamt(): String = sperre.withLock {
        teile.values.filter { it.isNotEmpty() }.joinToString(" ")
    }

    fun leeren() = sperre.withLock { teile.clear(); naechste = 0 }
}
