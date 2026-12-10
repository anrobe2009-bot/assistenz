package com.robertanrob.handyassistent.android

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.telecom.TelecomManager
import com.robertanrob.handyassistent.logik.Notruf

object Anrufer {
    /**
     * Kontakte werden über Telecom angerufen. Für Leitstellennummern muss der
     * Nutzer den Anruf in der Android-Telefon-App auslösen.
     */
    fun notrufWaehlen(context: Context, nummer: String, erlaubt: Boolean): Boolean {
        if (!erlaubt) { Protokollierer.ereignis("notruf_wahl_gesperrt"); return false }
        if (!Notruf.istNotrufnummer(nummer)) return anrufen(context, nummer, lautsprecher = true)
        return try {
            val i = Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", nummer, null))
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(i)
            Protokollierer.ereignis("notruf_waehlmaske")
            true
        } catch (e: Exception) {
            Protokollierer.fehler("notruf_wahl", e)
            false
        }
    }

    /** Nimmt den klingelnden Anruf an (braucht ANSWER_PHONE_CALLS). true = Android hat angenommen. */
    @android.annotation.SuppressLint("MissingPermission")
    fun annehmen(context: Context): Boolean {
        if (!Geraet.hat(context, com.robertanrob.handyassistent.logik.Recht.ANRUFE)) return false
        return try {
            context.getSystemService(TelecomManager::class.java).acceptRingingCall()
            Protokollierer.ereignis("annehmen")
            true
        } catch (e: Exception) {
            Protokollierer.fehler("annehmen", e)
            false
        }
    }

    /** Beendet den laufenden Anruf (braucht ANSWER_PHONE_CALLS). true = Android hat aufgelegt. */
    fun auflegen(context: Context): Boolean {
        if (!Geraet.hat(context, com.robertanrob.handyassistent.logik.Recht.ANRUFE)) return false
        return try {
            val ok = (context.getSystemService(Context.TELECOM_SERVICE) as TelecomManager).endCall()
            Protokollierer.ereignis("auflegen", mapOf("ok" to if (ok) 1L else 0L))
            ok
        } catch (e: Exception) {
            Protokollierer.fehler("auflegen", e)
            false
        }
    }

    /** Startet einen normalen Anruf. Notrufnummern werden hier nochmals abgewiesen. true = Anruf gestartet. */
    fun anrufen(context: Context, nummer: String, lautsprecher: Boolean): Boolean {
        if (Notruf.istNotrufnummer(nummer)) return false
        return try {
            val extras = Bundle().apply {
                if (lautsprecher) putBoolean(TelecomManager.EXTRA_START_CALL_WITH_SPEAKERPHONE, true)
            }
            context.getSystemService(TelecomManager::class.java).placeCall(Uri.fromParts("tel", nummer, null), extras)
            Protokollierer.ereignis("anruf_gestartet", mapOf("lautsprecher" to if (lautsprecher) 1L else 0L))
            true
        } catch (e: Exception) {
            Protokollierer.fehler("anruf", e)
            false
        }
    }
}
