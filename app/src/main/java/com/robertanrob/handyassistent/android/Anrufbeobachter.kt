package com.robertanrob.handyassistent.android

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.telephony.TelephonyManager
import androidx.core.content.ContextCompat
import com.robertanrob.handyassistent.logik.AnrufZustand

/**
 * Hoert auf den Telefonstatus (klingelt, im Gespraech, frei) und meldet Beginn und Ende von Anrufen.
 * Ins Protokoll kommen nur Zustandsnamen, nie Rufnummern.
 */
class Anrufbeobachter(private val context: Context, private val beiKlingeln: (String?) -> Unit, private val beiAenderung: () -> Unit) {
    val zustand = AnrufZustand()
    private var empfaenger: BroadcastReceiver? = null

    val laeuft: Boolean get() = empfaenger != null

    fun start() {
        if (empfaenger != null) return
        val e = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                try { verarbeite(i) } catch (ex: Exception) { Protokollierer.fehler("anrufstatus", ex) }
            }
        }
        try {
            ContextCompat.registerReceiver(context, e, IntentFilter(TelephonyManager.ACTION_PHONE_STATE_CHANGED), ContextCompat.RECEIVER_EXPORTED)
            empfaenger = e
        } catch (ex: Exception) { Protokollierer.fehler("anrufstatus_start", ex) }
    }

    fun stopp() {
        val e = empfaenger ?: return
        empfaenger = null
        runCatching { context.unregisterReceiver(e) }
    }

    @Suppress("DEPRECATION")
    private fun verarbeite(i: Intent) {
        val s = i.getStringExtra(TelephonyManager.EXTRA_STATE) ?: return
        val neu = zustand.ereignis(s, i.getStringExtra(TelephonyManager.EXTRA_INCOMING_NUMBER))
        when (s) {
            "RINGING" -> Protokollierer.ereignis("anrufstatus_klingelt")
            "OFFHOOK" -> Protokollierer.ereignis("anrufstatus_gespraech")
            else -> Protokollierer.ereignis("anrufstatus_frei")
        }
        beiAenderung()
        // Die Nummer kommt oft erst mit dem zweiten Signal: kurz warten, dann einmal ansagen.
        if (neu) android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
            if (zustand.ansageFaellig()) beiKlingeln(zustand.nummer)
        }, 800)
    }
}
