package com.robertanrob.handyassistent.android

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.app.PendingIntent
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import com.robertanrob.handyassistent.MainActivity
import com.robertanrob.handyassistent.logik.Pausenbefehl

/**
 * Schnelleinstellungs-Kachel "Assistenz": an = hoert auf das gewählte Weckwort, aus = pausiert oder Dienst aus.
 * Antippen schaltet die Pause um; laeuft der Dienst nicht, oeffnet es die App (sie startet den Dienst).
 */
class AssistenzKachel : TileService() {
    companion object {
        /** Bittet Android, die Kachel neu zu zeichnen (nach Pause, Dienststart und Dienstende). */
        fun aktualisieren(context: Context) {
            try {
                requestListeningState(context, ComponentName(context, AssistenzKachel::class.java))
            } catch (e: Exception) { Protokollierer.fehler("kachel", e) }
        }
    }

    override fun onStartListening() { zeichnen() }

    private fun zeichnen() {
        val k = qsTile ?: return
        val laeuft = AssistenzDienst.laeuft
        val ablage = EinstellungsAblage(this)
        val pausiert = ablage.ausdruecklichPausiert
        val bis = ablage.pauseBisMs
        k.label = "Assistenz"
        k.state = if (laeuft && !pausiert) Tile.STATE_ACTIVE else Tile.STATE_INACTIVE
        if (Build.VERSION.SDK_INT >= 29) k.subtitle = when {
            pausiert -> Pausenbefehl.titel(bis)
            !laeuft -> "Aus"
            else -> "Hört zu"
        }
        k.updateTile()
    }

    override fun onClick() {
        try {
            when {
                EinstellungsAblage(this).ausdruecklichPausiert -> {
                    val assistent = AssistentHalter.hole(this)
                    val sichtbarStarten = !assistent.dienstMikrofon
                    assistent.pauseSetzen(false)
                    if (sichtbarStarten) oeffneApp()
                }
                AssistenzDienst.laeuft -> startService(Intent(this, AssistenzDienst::class.java).setAction(AssistenzDienst.A_PAUSE))
                else -> oeffneApp()
            }
        } catch (e: Exception) {
            Protokollierer.fehler("kachel_klick", e)
            runCatching { oeffneApp() }
        }
        zeichnen()
    }

    @Suppress("DEPRECATION")
    private fun oeffneApp() {
        val i = Intent(this, MainActivity::class.java).putExtra("seite", "start").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (Build.VERSION.SDK_INT >= 34) {
            startActivityAndCollapse(PendingIntent.getActivity(this, 40, i, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
        } else startActivityAndCollapse(i)
    }
}
