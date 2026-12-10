package com.robertanrob.handyassistent.android

import android.content.Context
import android.content.SharedPreferences
import com.robertanrob.handyassistent.logik.SipZugang
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/**
 * Zugangsdaten des IP-Telefons in verschluesselten SharedPreferences (Android Keystore, AES-256).
 * Weder das Kennwort noch der Benutzername wird je angezeigt oder protokolliert.
 */
class SipAblage(private val context: Context) {
    private val sperre = ReentrantLock()
    private var offen: SharedPreferences? = null

    private fun prefs(): SharedPreferences? = sperre.withLock {
        offen?.let { return@withLock it }
        try {
            val master = androidx.security.crypto.MasterKey.Builder(context)
                .setKeyScheme(androidx.security.crypto.MasterKey.KeyScheme.AES256_GCM).build()
            androidx.security.crypto.EncryptedSharedPreferences.create(
                context, "ha_sip_enc", master,
                androidx.security.crypto.EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                androidx.security.crypto.EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
            ).also { offen = it }
        } catch (e: Exception) {
            Protokollierer.fehler("sipablage", e)
            null
        }
    }

    fun lese(): SipZugang {
        val p = prefs() ?: return SipZugang()
        return SipZugang(
            p.getString("server", null)?.takeIf { it.isNotBlank() } ?: SipZugang.STANDARD_SERVER,
            p.getString("benutzer", "") ?: "", p.getString("kennwort", "") ?: ""
        )
    }

    fun schreibe(z: SipZugang): Boolean =
        prefs()?.edit()?.putString("server", z.server)?.putString("benutzer", z.benutzer)?.putString("kennwort", z.kennwort)?.commit() ?: false

    fun loesche(): Boolean = prefs()?.edit()?.clear()?.commit() ?: false
}
