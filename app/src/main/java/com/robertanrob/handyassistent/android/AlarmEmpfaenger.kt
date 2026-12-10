package com.robertanrob.handyassistent.android

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.robertanrob.handyassistent.logik.Pausenbefehl

/** Weckt bei Ablauf eines Timers oder Weckers den Dienst; bei Neustart werden die Alarme neu gesetzt. */
class AlarmEmpfaenger : BroadcastReceiver() {
    companion object {
        const val AKTION = "com.robertanrob.handyassistent.ALARM"
        const val AKTION_STOPP = "com.robertanrob.handyassistent.ALARM_STOPP"
        const val EXTRA_ID = "id"
        const val AKTION_PAUSE_ANTIPPEN = "com.robertanrob.handyassistent.PAUSE_ANTIPPEN"
        const val AKTION_PAUSE_ENDE = "com.robertanrob.handyassistent.PAUSE_ENDE"
    }

    override fun onReceive(context: Context, intent: Intent) {
        Protokollierer.init(context.applicationContext)
        when (intent.action) {
            AKTION -> {
                val id = intent.getIntExtra(EXTRA_ID, -1)
                Protokollierer.ereignis("alarm_empfangen")
                AssistenzDienst.alarm(context.applicationContext, id)
            }
            AKTION_STOPP -> AssistentHalter.hole(context).klingelnStoppen(intent.getIntExtra(EXTRA_ID, -1))
            AKTION_PAUSE_ANTIPPEN -> AssistenzDienst.pauseAntippen(context.applicationContext)
            AKTION_PAUSE_ENDE -> {
                Protokollierer.ereignis("pause_ende_alarm")
                AssistenzDienst.pauseEnde(context.applicationContext)
            }
            Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED -> {
                val ablage = EinstellungsAblage(context.applicationContext)
                if (ablage.ausdruecklichPausiert) {
                    val bis = ablage.pauseBisMs
                    if (Pausenbefehl.abgelaufen(bis, System.currentTimeMillis())) {
                        AssistentHalter.hole(context).pauseEnde()
                    } else {
                        if (bis > 0) PauseWecker.setze(context, bis)
                        if (!AssistenzDienst.laeuft) AssistenzDienst.pauseMeldung(context, bis)
                        AssistenzKachel.aktualisieren(context)
                    }
                }
                val verpasst = WeckPlaner(context.applicationContext, ablage).alleNeuSetzen()
                verpasst.forEach { AssistenzDienst.alarm(context.applicationContext, it.id) }
                val plan = com.robertanrob.handyassistent.logik.Wiederanlauf.plan(ablage.autostart, ablage.ausdruecklichPausiert)
                Protokollierer.ereignis("wiederanlauf", mapOf("update" to (if (intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) 1L else 0L)))
                if (plan == com.robertanrob.handyassistent.logik.Neustartplan.DIENST_STARTEN)
                    AssistenzDienst.starteBeimHochfahren(context.applicationContext)
            }
        }
    }
}
