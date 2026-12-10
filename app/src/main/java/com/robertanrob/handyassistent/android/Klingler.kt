package com.robertanrob.handyassistent.android

import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import android.content.Context
import android.database.ContentObserver
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import com.robertanrob.handyassistent.logik.Sprache

/** Eine Klingelrunde für Timer und Wecker, mit gemeinsamer Abschaltung für alle Eingaben. */
internal class Klingelrunde(
    private val fristSetzen: (Runnable, Long) -> Unit,
    private val fristLoeschen: (Runnable) -> Unit,
    private val beendet: (automatisch: Boolean) -> Unit
) {
    companion object { const val MAX_MS = 60_000L }

    var id: Int? = null
        private set
    private var frist: Runnable? = null

    fun start(id: Int): Boolean {
        if (this.id != null) return false
        this.id = id
        val ablauf = object : Runnable {
            override fun run() {
                if (frist === this) stopp(automatisch = true)
            }
        }
        frist = ablauf
        fristSetzen(ablauf, MAX_MS)
        return true
    }

    fun sprache(text: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): Boolean {
        val befehl = Sprache.norm(weckwort.ohnePraefix(text)).removePrefix("bitte ")
        return befehl in setOf("stop", "stopp", "aus", "timer aus", "wecker aus", "timer stopp", "wecker stopp") && stopp()
    }

    fun stopp(id: Int? = null, automatisch: Boolean = false): Boolean {
        val aktiv = this.id ?: return false
        if (id != null && id != aktiv) return false
        this.id = null
        frist?.let(fristLoeschen)
        frist = null
        beendet(automatisch)
        return true
    }
}

internal class Klingler(private val context: Context, beendet: (Boolean) -> Unit) {
    private val haupt = Handler(Looper.getMainLooper())
    private var spieler: MediaPlayer? = null
    private var sperre: PowerManager.WakeLock? = null
    private var duck = 1f
    private val audio = context.getSystemService(AudioManager::class.java)
    private var lautstaerken: List<Int>? = null
    private val beobachter = object : ContentObserver(haupt) {
        override fun onChange(selfChange: Boolean) {
            if (lautstaerken?.let { it != lautstaerkenLesen() } == true) stopp()
        }
    }

    private val runde = Klingelrunde({ aufgabe, ms -> haupt.postDelayed(aufgabe, ms) }, haupt::removeCallbacks) { automatisch ->
        runCatching { spieler?.release() }.onFailure { Protokollierer.fehler("klingeln_release", it) }
        spieler = null
        runCatching { if (sperre?.isHeld == true) sperre?.release() }
        sperre = null
        if (lautstaerken != null) runCatching { context.contentResolver.unregisterContentObserver(beobachter) }
            .onFailure { Protokollierer.fehler("klingeln_lautstaerke", it) }
        lautstaerken = null
        Protokollierer.ereignis("klingeln_stopp")
        beendet(automatisch)
    }
    val id get() = runde.id
    val klingelt get() = id != null

    fun start(id: Int) {
        if (!runde.start(id)) return
        try {
            val pm = context.getSystemService(PowerManager::class.java)
            sperre = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "handyassistent:klingeln")
                .also { it.acquire(Klingelrunde.MAX_MS + 5_000) }
            lautstaerken = lautstaerkenLesen()
            context.contentResolver.registerContentObserver(Settings.System.CONTENT_URI, true, beobachter)
        } catch (e: Exception) {
            Protokollierer.fehler("klingeln_system", e)
        }
        try {
            val uri = RingtoneManager.getActualDefaultRingtoneUri(context, RingtoneManager.TYPE_ALARM)
                ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
            val player = MediaPlayer().also { spieler = it }
            player.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            player.setDataSource(context, uri)
            player.isLooping = true
            player.setOnPreparedListener {
                if (spieler === it) {
                    duckung(duck)
                    runCatching { it.start() }.onFailure { e -> Protokollierer.fehler("klingeln_start", e) }
                }
            }
            player.setOnErrorListener { _, what, extra ->
                Protokollierer.ereignis("klingeln_player_fehler", mapOf("code" to what.toLong(), "extra" to extra.toLong()))
                true
            }
            player.prepareAsync()
            Protokollierer.ereignis("klingeln_start")
        } catch (e: Exception) {
            Protokollierer.fehler("klingeln", e)
        }
    }

    fun stopp(id: Int? = null): Boolean = runde.stopp(id)
    fun sprache(text: String, weckwort: WeckwortAuswahl) = runde.sprache(text, weckwort)

    fun duckung(faktor: Float) {
        duck = faktor
        val pegel = 0.18f * faktor
        runCatching { spieler?.setVolume(pegel, pegel) }
    }

    private fun lautstaerkenLesen() = listOf(
        audio.getStreamVolume(AudioManager.STREAM_ALARM),
        audio.getStreamVolume(AudioManager.STREAM_MUSIC),
        audio.getStreamVolume(AudioManager.STREAM_RING)
    )
}
