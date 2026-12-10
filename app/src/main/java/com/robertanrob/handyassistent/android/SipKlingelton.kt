package com.robertanrob.handyassistent.android

import android.content.Context
import android.media.AudioAttributes
import android.media.Ringtone
import android.media.RingtoneManager
import android.os.Build

/** Klingelton fuer eingehende IP-Telefon-Anrufe (der Standard-Klingelton des Geraets). Fehler kommen ins Protokoll, nie ein Name oder eine Nummer. */
class SipKlingelton(private val context: Context) {
    private var ton: Ringtone? = null

    val klingelt: Boolean get() = ton != null

    fun start() {
        if (ton != null) return
        try {
            val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE) ?: return
            val r = RingtoneManager.getRingtone(context, uri) ?: return
            r.audioAttributes = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
            if (Build.VERSION.SDK_INT >= 28) r.isLooping = true
            r.play()
            ton = r
        } catch (e: Exception) { Protokollierer.fehler("sip_klingelton", e) }
    }

    fun stopp() {
        val r = ton ?: return
        ton = null
        runCatching { r.stop() }
    }
}
