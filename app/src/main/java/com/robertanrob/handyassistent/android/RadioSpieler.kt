package com.robertanrob.handyassistent.android

import android.content.Context
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer

/** Internetradio mit Media3/ExoPlayer im selben Dienst. Alle Aufrufe auf dem Hauptthread. Die Lautstaerke setzt sich aus Nutzerpegel und Duckung zusammen. */
class RadioSpieler(private val context: Context) {
    private var spieler: ExoPlayer? = null
    var name: String = ""; private set
    var laeuft: Boolean = false; private set
    private var nutzerPegel = 0.7f
    private var duck = 1f
    private var beiFehler: (() -> Unit)? = null

    private fun holeSpieler(): ExoPlayer = spieler ?: ExoPlayer.Builder(context.applicationContext)
        .setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(), false)
        .setWakeMode(C.WAKE_MODE_NETWORK)
        .build().also { p ->
            p.addListener(object : Player.Listener {
                override fun onPlayerError(error: PlaybackException) {
                    Protokollierer.ereignis("radio_fehler", mapOf("code" to error.errorCode.toLong()))
                    val f = beiFehler
                    stopp()
                    f?.invoke()
                }
            })
            spieler = p
            lautstaerkeAnwenden()
        }

    fun spiele(url: String, sendername: String, beiFehler: () -> Unit) {
        this.beiFehler = beiFehler
        val p = holeSpieler()
        p.setMediaItem(MediaItem.fromUri(url))
        p.prepare()
        p.playWhenReady = true
        name = sendername
        laeuft = true
        lautstaerkeAnwenden()
        Protokollierer.ereignis("radio_start")
    }

    fun stopp() {
        if (!laeuft && spieler == null) return
        runCatching { spieler?.stop() }
        laeuft = false
        Protokollierer.ereignis("radio_stopp")
    }

    /** Gibt den Spieler ganz frei (Dienst endet). */
    fun freigeben() {
        laeuft = false
        runCatching { spieler?.release() }
        spieler = null
    }

    /** Schritt +1/-1 am Nutzerpegel. Rueckgabe: neuer Pegel in Prozent. */
    fun schritt(richtung: Int): Int {
        nutzerPegel = (nutzerPegel + 0.15f * richtung).coerceIn(0.1f, 1f)
        lautstaerkeAnwenden()
        return Math.round(nutzerPegel * 100)
    }

    fun duckung(faktor: Float) { duck = faktor; lautstaerkeAnwenden() }

    private fun lautstaerkeAnwenden() { runCatching { spieler?.volume = (nutzerPegel * duck).coerceIn(0f, 1f) } }
}
