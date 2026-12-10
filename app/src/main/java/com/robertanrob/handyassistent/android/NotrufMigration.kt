package com.robertanrob.handyassistent.android

import android.content.SharedPreferences
import com.robertanrob.handyassistent.logik.NotrufSchalter
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

internal object NotrufMigration {
    const val ERLEDIGT = "notruf_migriert"
    private val sperre = ReentrantLock()

    fun migriere(
        prefs: SharedPreferences,
        hatWeitereAltdaten: () -> Boolean,
        bisherigerSchalter: () -> NotrufSchalter
    ) {
        sperre.withLock {
            if (prefs.getBoolean(ERLEDIGT, false)) return

            val edit = prefs.edit()
            if (!prefs.contains("notruf_an") && FestwerteMigration.hatBestandsdaten(prefs, hatWeitereAltdaten)) {
                edit.putBoolean("notruf_an", true)
                edit.putBoolean("notruf_test", bisherigerSchalter().testmodus)
            }
            edit.putBoolean(ERLEDIGT, true).commit()
        }
    }
}
