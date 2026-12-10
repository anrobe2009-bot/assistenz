package com.robertanrob.handyassistent.android

import android.content.Context
import android.content.SharedPreferences
import com.robertanrob.handyassistent.logik.Gedaechtnis
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/**
 * Das Gedaechtnis der Assistenz in verschluesselten SharedPreferences (Android Keystore, AES-256).
 * Der Inhalt wird nie protokolliert; ins Protokoll kommen hoechstens Zaehler.
 */
class GedaechtnisAblage(private val context: Context) {
    private val sperre = ReentrantLock()
    private var offen: SharedPreferences? = null

    private fun prefs(): SharedPreferences? = sperre.withLock {
        offen?.let { return@withLock it }
        try {
            val master = androidx.security.crypto.MasterKey.Builder(context)
                .setKeyScheme(androidx.security.crypto.MasterKey.KeyScheme.AES256_GCM).build()
            androidx.security.crypto.EncryptedSharedPreferences.create(
                context, "ha_gedaechtnis_enc", master,
                androidx.security.crypto.EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                androidx.security.crypto.EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
            ).also { offen = it }
        } catch (e: Exception) {
            Protokollierer.fehler("gedaechtnisablage", e)
            null
        }
    }

    fun lese(): List<Gedaechtnis.Eintrag> = Gedaechtnis.ausJson(prefs()?.getString("liste", "") ?: "")

    fun schreibe(liste: List<Gedaechtnis.Eintrag>): Boolean =
        prefs()?.edit()?.putString("liste", Gedaechtnis.zuJson(liste))?.commit() ?: false
}
