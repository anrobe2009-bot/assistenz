package com.robertanrob.handyassistent.android

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import com.robertanrob.handyassistent.MainActivity
import com.robertanrob.handyassistent.logik.Weckeintrag
import com.robertanrob.handyassistent.logik.Weckliste

/**
 * Timer und Wecker ueber AlarmManager.setAlarmClock: das ist ein echter Wecker im Sinne von Android, laeuft auch im Ruhezustand
 * und braucht keine eigene Berechtigung fuer exakte Alarme. Die Liste steht in den Einstellungen und ueberlebt Neustart.
 */
class WeckPlaner(private val context: Context, private val ablage: EinstellungsAblage) {
    private val am = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager

    fun liste(): Weckliste = Weckliste.ausText(ablage.weckliste)

    private fun pending(id: Int): PendingIntent = PendingIntent.getBroadcast(
        context, 5000 + id,
        Intent(context, AlarmEmpfaenger::class.java).setAction(AlarmEmpfaenger.AKTION).putExtra(AlarmEmpfaenger.EXTRA_ID, id),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
    )

    private fun anzeigen(): PendingIntent = PendingIntent.getActivity(
        context, 4999, Intent(context, MainActivity::class.java), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
    )

    private fun setze(e: Weckeintrag) {
        try { am.setAlarmClock(AlarmManager.AlarmClockInfo(e.zeitMs, anzeigen()), pending(e.id)) }
        catch (x: Exception) { Protokollierer.fehler("alarm_setzen", x) }
    }

    private fun loesche(id: Int) { runCatching { am.cancel(pending(id)) } }

    fun stelle(art: Weckeintrag.Art, zeitMs: Long, name: String = "", gesamtSek: Long = 0): Weckeintrag {
        val (neu, e) = liste().mit(art, zeitMs, name, gesamtSek)
        ablage.weckliste = neu.alsText()
        setze(e)
        Protokollierer.ereignis("alarm_gestellt", mapOf("art" to art.ordinal.toLong()))
        return e
    }

    /** Loescht alle Eintraege dieser Art; Rueckgabe: wie viele. */
    fun loescheArt(art: Weckeintrag.Art): Int {
        val l = liste()
        val weg = l.von(art)
        weg.forEach { loesche(it.id) }
        ablage.weckliste = l.ohneArt(art).alsText()
        return weg.size
    }

    /** Eintrag ist abgelaufen und bearbeitet: aus der Liste nehmen. */
    fun erledigt(id: Int): Weckeintrag? {
        val l = liste()
        val e = l.finde(id)
        ablage.weckliste = l.ohne(id).alsText()
        loesche(id)
        return e
    }

    fun eintrag(id: Int): Weckeintrag? = liste().finde(id)

    /** Nach Neustart oder App-Update: alle noch offenen Eintraege neu setzen, verpasste sofort klingeln lassen. */
    fun alleNeuSetzen(): List<Weckeintrag> {
        val jetzt = System.currentTimeMillis()
        val l = liste()
        val verpasst = l.faellig(jetzt)
        l.alle().filter { it.zeitMs > jetzt }.forEach { setze(it) }
        return verpasst
    }
}
