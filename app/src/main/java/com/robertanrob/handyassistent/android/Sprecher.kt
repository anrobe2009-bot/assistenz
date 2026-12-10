package com.robertanrob.handyassistent.android

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import com.robertanrob.handyassistent.logik.ErkennungKern
import com.robertanrob.handyassistent.logik.StimmeKern
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit

/**
 * Stimme: Harper ueber OpenRouter (microsoft/mai-voice-2.1-flash), Rueckfall Android-TTS (Deutsch).
 * [sprich] meldet das Ende (oder den Abbruch) genau einmal auf dem Hauptthread.
 */
class Sprecher(private val context: Context, private val schluessel: () -> String?) {
    private val haupt = Handler(Looper.getMainLooper())
    private val client = OkHttpClient.Builder().connectTimeout(4, TimeUnit.SECONDS).callTimeout(15, TimeUnit.SECONDS).build()
    private var tts: TextToSpeech? = null
    private var ttsBereit = false
    private var ttsDefekt = false

    private class Wartend(val text: String, val gen: Int)

    private val warten = ArrayList<Wartend>()
    @Volatile private var generation = 0
    @Volatile private var track: AudioTrack? = null
    @Volatile private var aufruf: okhttp3.Call? = null
    private var ende: ((Boolean) -> Unit)? = null

    /** Wahr, solange eine Ansage laeuft (steuert die Weckwort-Schwelle beim Sprechen). */
    @Volatile var spricht = false
        private set

    init { ttsStarten() }

    private fun ttsStarten() {
        tts = TextToSpeech(context.applicationContext) { status ->
            haupt.post {
                if (status == TextToSpeech.SUCCESS) {
                    tts?.language = java.util.Locale.GERMANY
                    tts?.setAudioAttributes(
                        AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
                    )
                    tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                        override fun onStart(utteranceId: String?) {}
                        override fun onDone(utteranceId: String?) { fertigMelden(utteranceId) }
                        @Deprecated("Deprecated in Java")
                        override fun onError(utteranceId: String?) { androidFehlerMelden(utteranceId) }
                        override fun onError(utteranceId: String?, errorCode: Int) { androidFehlerMelden(utteranceId) }
                        override fun onStop(utteranceId: String?, interrupted: Boolean) {}
                    })
                    ttsBereit = true
                    warten.toList().also { warten.clear() }.forEach { if (it.gen == generation) androidSprich(it.text, it.gen) }
                } else {
                    Protokollierer.ereignis("tts_init_fehler", mapOf("status" to status.toLong()))
                    ttsDefekt = true
                    val rueckfallWartet = warten.any { it.gen == generation }
                    warten.clear()
                    if (rueckfallWartet) beende(false)
                }
            }
        }
    }

    private fun androidFehlerMelden(id: String?) {
        Protokollierer.ereignis("tts_wiedergabe_fehler")
        fertigMelden(id)
    }

    private fun fertigMelden(id: String?) {
        val g = id?.removePrefix("ha")?.toIntOrNull() ?: return
        haupt.post { if (g == generation) beende(false) }
    }

    private fun beende(abgebrochen: Boolean) {
        val e = ende
        ende = null
        spricht = false
        // Zeitstempel für die Messung "Stimme fertig bis Mikrofon offen" (nur Zahlen, kein Text).
        if (e != null) Protokollierer.ereignis("stimme_ende", mapOf("abgebrochen" to if (abgebrochen) 1L else 0L))
        e?.invoke(abgebrochen)
    }

    fun sprich(text: String, beiEnde: ((Boolean) -> Unit)? = null) {
        stoppe(meldeEnde = false)
        ende = beiEnde
        spricht = true
        val gen = generation
        val key = schluessel()
        if (key != null && Geraet.netzDa(context)) {
            Thread { openRouter(text, key, gen) }.also { it.isDaemon = true; it.name = "ha-stimme"; it.start() }
        } else androidSprich(text, gen)
    }

    private fun androidSprich(text: String, gen: Int) {
        if (ttsDefekt) {
            haupt.post { if (gen == generation) beende(false) }
            return
        }
        if (!ttsBereit) { warten.add(Wartend(text, gen)); return }
        val r = tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "ha$gen")
        if (r != TextToSpeech.SUCCESS) {
            Protokollierer.ereignis("tts_speak_fehler")
            haupt.post { if (gen == generation) beende(false) }
        }
    }

    private fun openRouter(text: String, key: String, gen: Int) {
        val harperUebernommen = StimmeKern.harperWiedergeben(spielen = { begonnen ->
            val anfrage = Request.Builder().url(StimmeKern.URL)
                .header("Authorization", ErkennungKern.kopfzeile(key))
                .post(StimmeKern.koerper(text).toRequestBody("application/json".toMediaType())).build()
            val call = client.newCall(anfrage)
            aufruf = call
            call.execute().use { a ->
                if (!a.isSuccessful) throw java.io.IOException("HTTP ${a.code}")
                val bytes = a.body?.bytes() ?: throw java.io.IOException("leer")
                if (bytes.isEmpty() || bytes.size % 2 != 0) throw java.io.IOException("leer")
                if (gen != generation) return@use
                val rate = StimmeKern.abtastrate(a.header("Content-Type"))
                spiele(bytes, rate, gen, begonnen)
            }
        }, fehler = { e ->
            if (gen == generation) Protokollierer.fehler("stimme_fehler", e)
        })
        haupt.post {
            if (gen == generation) {
                if (harperUebernommen) beende(false)
                else androidSprich(text, gen)
            }
        }
    }

    private fun spiele(pcm: ByteArray, rate: Int, gen: Int, begonnen: () -> Unit) {
        val min = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val t = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
            .setBufferSizeInBytes(maxOf(min, 4096)).setTransferMode(AudioTrack.MODE_STREAM).build()
        track = t
        try {
            if (gen != generation) return
            t.play()
            var p = 0
            while (p < pcm.size && gen == generation) {
                val teil = minOf(2048, pcm.size - p)
                com.robertanrob.handyassistent.logik.Pegel.ausgang = pegelVon(pcm, p, teil)
                val n = t.write(pcm, p, teil)
                if (n <= 0) throw java.io.IOException("AudioTrack.write: $n")
                if (p == 0) begonnen()
                p += n
            }
            // Den Rest des Puffers noch ausspielen lassen, sonst wird der Satzschluss abgeschnitten.
            if (gen == generation) Thread.sleep(minOf(1500L, min * 1000L / (rate * 2) + 150L))
        } finally {
            com.robertanrob.handyassistent.logik.Pegel.ausgang = -1f
            runCatching { t.stop() }
            runCatching { t.release() }
            if (track === t) track = null
        }
    }

    private fun pegelVon(pcm: ByteArray, von: Int, laenge: Int): Float {
        val n = laenge / 2
        if (n <= 0) return 0f
        var summe = 0.0
        for (i in 0 until n) {
            val v = ((pcm[von + 2 * i + 1].toInt() shl 8) or (pcm[von + 2 * i].toInt() and 0xFF)).toShort() / 32768.0
            summe += v * v
        }
        return Math.sqrt(summe / n).toFloat()
    }

    private fun stoppe(meldeEnde: Boolean) {
        generation++
        runCatching { aufruf?.cancel() }
        runCatching { track?.pause(); track?.flush() }
        runCatching { tts?.stop() }
        warten.clear()
        if (meldeEnde) beende(true) else { ende = null; spricht = false }
    }

    /** Bricht die Ansage ab; das Ende wird als "abgebrochen" gemeldet. */
    fun stopp() = stoppe(meldeEnde = true)

    fun beenden() {
        stoppe(meldeEnde = false)
        runCatching { tts?.shutdown() }
        tts = null
    }
}
