package com.robertanrob.handyassistent.android

import android.content.Context
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import com.robertanrob.handyassistent.logik.Recht
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/** Ausgang einer Aufnahme: das Audio, ein Abbruch oder ein Fehler mit gesprochenem Text. */
sealed interface AufnahmeErgebnis {
    class Fertig(val audio: ShortArray) : AufnahmeErgebnis
    object Abgebrochen : AufnahmeErgebnis
    class Fehler(val text: String) : AufnahmeErgebnis
}

/**
 * Nimmt PCM16 mono 16 kHz nur im Arbeitsspeicher auf (nie auf Platte), mit Ton vorher und anderem Ton nachher.
 * Das Mikrofon der Weckwort-Schleife wird vor der ersten Aufnahme freigegeben ([pausieren]) und erst mit [sitzungBeenden]
 * oder [abbrechen] wieder übergeben ([fortsetzen]). Aufgenommen wird nur auf ausdrücklichen Aufruf, nie von selbst.
 * Ergebnisse kommen auf dem Hauptthread.
 */
class EigenesWeckwortAufnahme(
    private val context: Context,
    private val pausieren: () -> Unit,
    private val fortsetzen: () -> Unit
) {
    companion object {
        const val RATE = 16000
        private const val LESEBLOCK = 1280
        private const val TON_FRIST_MS = 1500L
    }

    private val haupt = Handler(Looper.getMainLooper())
    private val sperre = ReentrantLock()
    private var generation = 0
    private var laufend: AudioRecord? = null
    private var pausiert = false
    private var gestartet = false
    private var wartend: ((AufnahmeErgebnis) -> Unit)? = null

    val aktiv: Boolean get() = sperre.withLock { laufend != null || (pausiert && gestartet) }

    /** Nimmt genau [samples] Werte auf. Vorher ein aufsteigender Ton; nachher ein absteigender. */
    fun aufnehmen(samples: Int, beiErgebnis: (AufnahmeErgebnis) -> Unit) {
        require(samples > 0) { "Die Aufnahmelänge muss größer als null sein." }
        if (!Geraet.hat(context, Recht.MIKROFON)) {
            beiErgebnis(AufnahmeErgebnis.Fehler("Ohne die Erlaubnis für das Mikrofon kann ich nichts aufnehmen. Du kannst sie in den Einstellungen erteilen."))
            return
        }
        val gen = sperre.withLock {
            generation++
            gestartet = false
            wartend = beiErgebnis
            generation
        }
        if (!pausiert) {
            pausiert = true
            pausieren()
        }
        val beginn = Runnable { beginnen(gen, samples, beiErgebnis) }
        // Verklingt der Ton nicht ordentlich (zum Beispiel weil ihn jemand stoppt), startet die Aufnahme nach der Frist trotzdem.
        haupt.postDelayed(beginn, TON_FRIST_MS)
        Ton.hoere {
            haupt.removeCallbacks(beginn)
            beginn.run()
        }
    }

    private fun beginnen(gen: Int, samples: Int, beiErgebnis: (AufnahmeErgebnis) -> Unit) {
        val darf = sperre.withLock {
            if (gen != generation || gestartet) false else { gestartet = true; wartend = null; true }
        }
        if (!darf) return
        Thread { nimmAuf(gen, samples, beiErgebnis) }.also { it.isDaemon = true; it.name = "ha-eigen-aufnahme"; it.start() }
    }

    private fun nimmAuf(gen: Int, samples: Int, beiErgebnis: (AufnahmeErgebnis) -> Unit) {
        var ergebnis: AufnahmeErgebnis = AufnahmeErgebnis.Abgebrochen
        var rec: AudioRecord? = null
        var echo: EchoSchutz? = null
        try {
            val min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            // Dieselbe Quelle und derselbe Echoschutz wie beim späteren Mithören, damit das Modell dasselbe Signal lernt.
            val aufn = AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(min, LESEBLOCK * 2 * 8))
            rec = aufn
            if (aufn.state != AudioRecord.STATE_INITIALIZED) {
                Protokollierer.ereignis("eigen_mikro_nein")
                ergebnis = AufnahmeErgebnis.Fehler("Das Mikrofon ist gerade nicht frei. Bitte versuche es gleich noch einmal.")
            } else {
                val schutz = EchoSchutz()
                echo = schutz
                schutz.anheften(aufn)
                val ziel = ShortArray(samples)
                var n = 0
                sperre.withLock {
                    if (gen != generation) return@withLock
                    aufn.startRecording()
                    laufend = aufn
                }
                while (n < samples && gen == sperre.withLock { generation }) {
                    val r = aufn.read(ziel, n, minOf(LESEBLOCK, samples - n))
                    if (r < 0) {
                        Protokollierer.ereignis("eigen_lesefehler", mapOf("code" to r.toLong()))
                        ergebnis = AufnahmeErgebnis.Fehler("Die Aufnahme hat nicht geklappt. Bitte versuche es noch einmal.")
                        break
                    }
                    n += r
                }
                if (n >= samples && gen == sperre.withLock { generation }) ergebnis = AufnahmeErgebnis.Fertig(ziel)
            }
        } catch (e: Throwable) {
            Protokollierer.fehler("eigen_aufnahme", e)
            ergebnis = AufnahmeErgebnis.Fehler("Die Aufnahme hat nicht geklappt. Bitte versuche es noch einmal.")
        } finally {
            val r = rec
            if (r != null) {
                runCatching { r.stop() }
                runCatching { echo?.loesen() }
                runCatching { r.release() }
            }
            sperre.withLock { if (laufend === r) laufend = null }
        }
        val fertig = ergebnis
        haupt.post {
            if (fertig is AufnahmeErgebnis.Fertig) Ton.ende()
            beiErgebnis(fertig)
        }
    }

    /** Bricht die laufende Aufnahme ab, gibt das Mikrofon frei und übergibt es wieder an das Mithören. */
    fun abbrechen() {
        val ungestartet = sperre.withLock {
            generation++
            runCatching { laufend?.stop() }
            wartend.also { wartend = null }
        }
        Ton.stopp()
        // Eine noch nicht begonnene Aufnahme meldet den Abbruch selbst; die laufende meldet ihn aus ihrem Faden.
        if (ungestartet != null) haupt.post { ungestartet(AufnahmeErgebnis.Abgebrochen) }
        sitzungBeenden()
    }

    /** Ende des Trainingsdialogs: das Mithören auf das Weckwort darf wieder starten (nur wenn der Dienst das Mikrofon hat). */
    fun sitzungBeenden() {
        if (pausiert) {
            pausiert = false
            fortsetzen()
        }
    }
}
