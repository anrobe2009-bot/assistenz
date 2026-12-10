package com.robertanrob.handyassistent.android

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import com.robertanrob.handyassistent.logik.NotrufAnsage
import java.io.File
import java.util.Locale

/**
 * Wandelt einen Text mit der Android-Stimme in eine WAV-Datei um; die Datei geht spaeter in die SIP-Leitung (Notrufansage).
 * Die Dateien heissen notrufansage_*.wav und liegen im Cache; nur solche Dateien raeumt [aufraeumen] weg.
 * Ins Protokoll kommen nur Ereignisnamen, nie der Text.
 */
class AnsageDatei(private val context: Context) {
    private val haupt = Handler(Looper.getMainLooper())
    private var stimme: TextToSpeech? = null
    private var bereit = false
    private val wartend = ArrayList<() -> Unit>()

    private fun ordner(): File = File(context.cacheDir, "ansagen").also { it.mkdirs() }

    private fun mitStimme(auf: () -> Unit) {
        if (bereit) { auf(); return }
        wartend.add(auf)
        if (stimme != null) return
        stimme = TextToSpeech(context.applicationContext) { status ->
            haupt.post {
                if (status == TextToSpeech.SUCCESS) {
                    stimme?.language = Locale.GERMANY
                    bereit = true
                } else {
                    Protokollierer.ereignis("ansage_stimme_fehlt")
                    stimme = null
                }
                val l = ArrayList(wartend); wartend.clear(); l.forEach { it() }
            }
        }
    }

    /** [fertig] bekommt den Pfad der Datei oder null (auf dem Hauptthread). */
    fun erzeuge(art: String, text: String, fertig: (String?) -> Unit) {
        mitStimme {
            val t = stimme
            if (t == null || !bereit) { fertig(null); return@mitStimme }
            val datei = File(ordner(), NotrufAnsage.dateiname(art))
            runCatching { datei.delete() }
            val id = "ansage_$art"
            t.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) {}
                override fun onDone(utteranceId: String?) {
                    if (utteranceId == id) haupt.post { fertig(datei.takeIf { it.exists() && it.length() > 1000 }?.path) }
                }
                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) {
                    if (utteranceId == id) haupt.post { Protokollierer.ereignis("ansage_datei_fehler"); fertig(null) }
                }
            })
            val r = t.synthesizeToFile(text, null, datei, id)
            if (r != TextToSpeech.SUCCESS) { Protokollierer.ereignis("ansage_datei_fehler"); fertig(null) }
        }
    }

    fun aufraeumen() {
        runCatching { ordner().listFiles()?.filter { NotrufAnsage.istAnsageDatei(it.name) }?.forEach { it.delete() } }
    }

    fun freigeben() {
        runCatching { stimme?.stop() }
        runCatching { stimme?.shutdown() }
        stimme = null; bereit = false; wartend.clear()
    }
}
