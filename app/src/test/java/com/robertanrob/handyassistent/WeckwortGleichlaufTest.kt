package com.robertanrob.handyassistent

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import com.robertanrob.handyassistent.logik.OnnxRechner
import com.robertanrob.handyassistent.logik.WeckwortKette
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import java.nio.FloatBuffer
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin

/**
 * Vergleicht die Kotlin-Kette mit der echten openWakeWord-Bibliothek (Python) auf demselben Testsignal.
 * Laeuft nur, wenn die Modelldateien der PC-Assistenz vorhanden sind (sie stehen unter CC BY-NC-SA und gehoeren nicht ins Repository).
 * Referenzwerte stammen aus /tmp/ha_ref/ref.py (Model.predict und feature_buffer der Bibliothek).
 */
class WeckwortGleichlaufTest {
    /** Ordner mit den openWakeWord-Modellen: Umgebungsvariable WECKWORT_MODELLE, sonst Systemeigenschaft weckwort.modelle, sonst "weckwort-modelle". */
    private val ordner = File(
        System.getenv("WECKWORT_MODELLE")?.takeIf { it.isNotBlank() }
            ?: System.getProperty("weckwort.modelle")?.takeIf { it.isNotBlank() }
            ?: "weckwort-modelle"
    )

    private class Rechner(env: OrtEnvironment, pfad: String) : OnnxRechner {
        private val umgebung = env
        private val sitzung = env.createSession(pfad)
        private val name = sitzung.inputNames.first()
        override fun lauf(eingabe: FloatArray, form: LongArray): FloatArray =
            OnnxTensor.createTensor(umgebung, FloatBuffer.wrap(eingabe), form).use { t ->
                sitzung.run(mapOf(name to t)).use { r -> val fb = (r[0] as OnnxTensor).floatBuffer; FloatArray(fb.remaining()).also { fb.get(it) } }
            }
    }

    @Test fun stimmtMitDerBibliothekUeberein() {
        assumeTrue(File(ordner, "alexa_v0.1.onnx").isFile && File(ordner, "melspectrogram.onnx").isFile && File(ordner, "embedding_model.onnx").isFile)
        val env = OrtEnvironment.getEnvironment()
        val kette = WeckwortKette(
            Rechner(env, File(ordner, "melspectrogram.onnx").path),
            Rechner(env, File(ordner, "embedding_model.onnx").path),
            Rechner(env, File(ordner, "alexa_v0.1.onnx").path)
        )
        val n = 1280 * 60
        val s = ShortArray(n)
        var st = 1L
        for (i in 0 until n) {
            st = (st * 1103515245L + 12345L) and 0x7fffffffL
            val rausch = ((st shr 16) % 2001).toInt() - 1000
            val v = Math.rint(2500 * sin(2 * PI * 300 * i / 16000) + 1500 * sin(2 * PI * 2100 * i / 16000)).toInt() + rausch
            s[i] = v.coerceIn(-32768, 32767).toShort()
        }
        val werte = FloatArray(60)
        for (k in 0 until 60) werte[k] = kette.block(s.copyOfRange(k * 1280, (k + 1) * 1280))
        val erwartet = floatArrayOf(3.9e-05f, 3.1e-05f, 1.8e-05f, 1.8e-05f, 1.8e-05f)
        for (i in 0 until 5) assertEquals("Wert ${55 + i}", erwartet[i].toDouble(), werte[55 + i].toDouble(), 1.0e-6)
        val e = kette.letzteEinbettung()
        val ref = floatArrayOf(-15.39949f, 23.81374f, 6.9615f, 6.52126f, 16.80223f, 16.65345f)
        for (i in ref.indices) assertEquals("Einbettung $i", ref[i].toDouble(), e[i].toDouble(), 0.01)
        assertEquals(189.0047, e.sum().toDouble(), 0.05)
    }
}
