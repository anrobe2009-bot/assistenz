package com.robertanrob.handyassistent.logik

import kotlin.math.abs

/** Erkennt den Wisch von links nach rechts, der auf Unterseiten "Zurück" auslöst. Reine Logik, ohne Android-Klassen. */
object WischErkennung {
    /** Mindestweg nach rechts in dp. */
    const val MIN_WEG_DP = 120f

    /** Wahr, wenn der Weg nach rechts mindestens [MIN_WEG_DP] lang ist und die senkrechte Abweichung höchstens die Hälfte davon beträgt. */
    fun istZurueckWisch(dxDp: Float, dyDp: Float): Boolean =
        dxDp >= MIN_WEG_DP && abs(dyDp) <= dxDp / 2f
}
