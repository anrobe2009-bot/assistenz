package com.robertanrob.handyassistent.android

import android.media.AudioRecord
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.NoiseSuppressor

/** Haengt Android-Echounterdrueckung und Rauschunterdrueckung an eine Aufnahme (wenn das Geraet sie hat). */
class EchoSchutz {
    private var aec: AcousticEchoCanceler? = null
    private var ns: NoiseSuppressor? = null

    fun anheften(r: AudioRecord) {
        try {
            if (AcousticEchoCanceler.isAvailable()) aec = AcousticEchoCanceler.create(r.audioSessionId)?.also { it.enabled = true }
            if (NoiseSuppressor.isAvailable()) ns = NoiseSuppressor.create(r.audioSessionId)?.also { it.enabled = true }
        } catch (e: Exception) {
            Protokollierer.fehler("echoschutz", e)
        }
        Protokollierer.ereignis("echoschutz", mapOf("aec" to (if (aec?.enabled == true) 1L else 0L), "ns" to (if (ns?.enabled == true) 1L else 0L)))
    }

    fun loesen() {
        runCatching { aec?.release() }
        runCatching { ns?.release() }
        aec = null; ns = null
    }
}
