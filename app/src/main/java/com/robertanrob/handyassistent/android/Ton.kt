package com.robertanrob.handyassistent.android

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Handler
import android.os.Looper
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock
import kotlin.math.PI
import kotlin.math.sin

/** Kurze Toene als Rueckmeldung: aufsteigend = ich hoere zu, absteigend = Ende. */
object Ton {
    private const val RATE = 16_000
    private val haupt = Handler(Looper.getMainLooper())
    private val sperre = ReentrantLock()
    private var generation = 0
    private val tracks = mutableSetOf<AudioTrack>()

    fun stopp() = sperre.withLock {
        generation++
        tracks.forEach { runCatching { it.stop() } }
    }

    private fun erzeuge(toene: List<Pair<Int, Int>>): ShortArray {
        val aus = ShortArray(toene.sumOf { (_, dauer) -> RATE * dauer / 1000 })
        var p = 0
        for ((frequenz, dauer) in toene) {
            val pro = RATE * dauer / 1000
            for (i in 0 until pro) {
                val huelle = minOf(1.0, minOf(i, pro - i) / (RATE * 0.01))
                aus[p++] = (sin(2 * PI * frequenz * i / RATE) * huelle * 0.35 * Short.MAX_VALUE).toInt().toShort()
            }
        }
        return aus
    }

    private fun spiele(werte: ShortArray, danach: (() -> Unit)?) {
        val gen = sperre.withLock { generation }
        Thread {
            try {
                val t = AudioTrack.Builder()
                    .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                    .setAudioFormat(AudioFormat.Builder().setSampleRate(RATE).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                    .setBufferSizeInBytes(werte.size * 2).setTransferMode(AudioTrack.MODE_STATIC).build()
                try {
                    t.write(werte, 0, werte.size)
                    sperre.withLock {
                        if (gen != generation) return@Thread
                        tracks.add(t)
                        t.play()
                    }
                    Thread.sleep(werte.size * 1000L / RATE + 60)
                } finally {
                    sperre.withLock {
                        tracks.remove(t)
                        runCatching { t.stop() }
                        runCatching { t.release() }
                    }
                }
            } catch (e: Exception) {
                Protokollierer.fehler("ton", e)
            }
            if (danach != null) haupt.post {
                if (sperre.withLock { gen == generation }) danach()
            }
        }.also { it.isDaemon = true; it.name = "ha-ton"; it.start() }
    }

    /** Aufsteigender Doppelton; [danach] laeuft auf dem Hauptthread, wenn er verklungen ist. */
    fun hoere(danach: (() -> Unit)? = null) = spiele(erzeuge(listOf(520 to 55, 760 to 70)), danach)

    /** Absteigender Doppelton: Gespraech beendet. */
    fun ende(danach: (() -> Unit)? = null) = spiele(erzeuge(listOf(1100 to 110, 700 to 110)), danach)
}
