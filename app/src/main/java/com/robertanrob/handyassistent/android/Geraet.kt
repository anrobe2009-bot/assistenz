package com.robertanrob.handyassistent.android

import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import androidx.core.content.ContextCompat
import com.robertanrob.handyassistent.logik.Recht

object Geraet {
    fun telefonDa(context: Context): Boolean = context.packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)

    /** Steckt eine einsatzbereite SIM-Karte im Geraet? Ohne Telefonie immer false. Braucht keine Berechtigung. */
    @Suppress("DEPRECATION")
    fun simBereit(context: Context): Boolean {
        if (!telefonDa(context)) return false
        return try {
            val tm = context.getSystemService(Context.TELEPHONY_SERVICE) as android.telephony.TelephonyManager
            (0 until maxOf(1, tm.phoneCount)).any { tm.getSimState(it) == android.telephony.TelephonyManager.SIM_STATE_READY }
        } catch (e: Exception) { Protokollierer.fehler("sim_zustand", e); false }
    }

    fun netzDa(context: Context): Boolean = try {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val n = cm.activeNetwork
        val f = if (n == null) null else cm.getNetworkCapabilities(n)
        f != null && f.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    } catch (_: Exception) { true }

    fun androidNamen(r: Recht): List<String> = when (r) {
        Recht.MIKROFON -> listOf(Manifest.permission.RECORD_AUDIO)
        Recht.KONTAKTE -> listOf(Manifest.permission.READ_CONTACTS)
        Recht.KONTAKTE_SCHREIBEN -> listOf(Manifest.permission.WRITE_CONTACTS)
        Recht.TELEFON -> listOf(Manifest.permission.CALL_PHONE)
        Recht.ANRUFE -> listOf(Manifest.permission.READ_PHONE_STATE, Manifest.permission.READ_CALL_LOG, Manifest.permission.ANSWER_PHONE_CALLS)
        Recht.BENACHRICHTIGUNG -> listOf("android.permission.POST_NOTIFICATIONS")
    }

    fun hat(context: Context, r: Recht): Boolean {
        // Benachrichtigungen brauchen erst ab Android 13 eine Erlaubnis.
        if (r == Recht.BENACHRICHTIGUNG && android.os.Build.VERSION.SDK_INT < 33) return true
        return androidNamen(r).all { ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED }
    }

    fun erklaerung(r: Recht, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD, name: String = weckwort.anzeige): String = when (r) {
        Recht.MIKROFON -> "Ich brauche das Mikrofon, damit ich hören kann, was du sagst."
        Recht.KONTAKTE -> "Ich brauche den Zugriff auf deine Kontakte, damit ich die Namen finde, die du nennst. Die Kontakte verlassen das Gerät nicht."
        Recht.KONTAKTE_SCHREIBEN -> "Ich brauche die Erlaubnis, Kontakte anzulegen."
        Recht.TELEFON -> "Ich brauche die Erlaubnis zu telefonieren, damit ich den Anruf für dich starten kann."
        Recht.ANRUFE -> "Ich brauche den Zugriff auf den Anrufstatus, damit ich eingehende Anrufe mit Namen ansagen und auf Wunsch auflegen kann."
        Recht.BENACHRICHTIGUNG -> "Ich brauche die Erlaubnis für die Dauer-Meldung. Android zeigt damit, dass ich im Hintergrund auf $name höre."
    }

    fun rechtName(r: Recht): String = when (r) {
        Recht.KONTAKTE_SCHREIBEN -> "Kontakte schreiben"
        Recht.MIKROFON -> "Mikrofon"; Recht.KONTAKTE -> "Kontakte"; Recht.TELEFON -> "Telefon"; Recht.ANRUFE -> "Anrufstatus"; Recht.BENACHRICHTIGUNG -> "Meldungen"
    }
}
