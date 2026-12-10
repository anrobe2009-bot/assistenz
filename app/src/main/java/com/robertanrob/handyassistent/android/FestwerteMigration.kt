package com.robertanrob.handyassistent.android

import android.content.SharedPreferences
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

internal object FestwerteMigration {
    private const val ERLEDIGT = "festwerte_migriert"
    private val sperre = ReentrantLock()

    fun hatBestandsdaten(prefs: SharedPreferences, hatWeitereAltdaten: () -> Boolean): Boolean =
        prefs.all.keys.any { it != NotrufMigration.ERLEDIGT } || hatWeitereAltdaten()

    /**
     * Setzt keine persönlichen Voreinstellungen mehr: Anrede und Wetterort bleiben leer,
     * bis der Nutzer sie in den Einstellungen einträgt. Vorhandene Werte bleiben unberührt.
     */
    fun migriere(prefs: SharedPreferences, hatWeitereAltdaten: () -> Boolean) {
        sperre.withLock {
            if (prefs.getBoolean(ERLEDIGT, false)) return
            prefs.edit().putBoolean(ERLEDIGT, true).commit()
        }
    }
}
