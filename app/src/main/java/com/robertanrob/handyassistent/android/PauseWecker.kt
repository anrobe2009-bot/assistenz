package com.robertanrob.handyassistent.android

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import com.robertanrob.handyassistent.MainActivity

/** Weckt am Ende einer zeitbegrenzten Pause den Dienst (AlarmManager.setAlarmClock, laeuft auch bei ausgeschaltetem Bildschirm). */
object PauseWecker {
    private const val CODE = 5999

    private fun ende(context: Context): PendingIntent = PendingIntent.getBroadcast(
        context, CODE, Intent(context, AlarmEmpfaenger::class.java).setAction(AlarmEmpfaenger.AKTION_PAUSE_ENDE),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
    )

    fun setze(context: Context, zeitMs: Long) {
        try {
            val zeige = PendingIntent.getActivity(context, 4998, Intent(context, MainActivity::class.java), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            val manager = context.getSystemService(AlarmManager::class.java)
            if (Build.VERSION.SDK_INT >= 31 && !manager.canScheduleExactAlarms()) {
                manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, zeitMs, ende(context))
            } else {
                manager.setAlarmClock(AlarmManager.AlarmClockInfo(zeitMs, zeige), ende(context))
            }
        } catch (e: Exception) { Protokollierer.fehler("pause_wecker", e) }
    }

    fun loesche(context: Context) {
        runCatching { (context.getSystemService(Context.ALARM_SERVICE) as AlarmManager).cancel(ende(context)) }
    }
}
