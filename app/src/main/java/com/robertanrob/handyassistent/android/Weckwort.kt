package com.robertanrob.handyassistent.android

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import com.robertanrob.handyassistent.logik.EigenerKlassifizierer
import com.robertanrob.handyassistent.logik.EigenesWeckwortModell
import com.robertanrob.handyassistent.logik.OnnxRechner
import com.robertanrob.handyassistent.logik.WeckwortEntscheider
import com.robertanrob.handyassistent.logik.WeckwortKette
import java.io.File
import java.nio.FloatBuffer
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/** openWakeWord-Modelle werden nach Zustimmung zur Lizenz in den App-Speicher geladen. */
object WeckwortDateien {
    private fun ordner(context: Context): File = File(context.filesDir, "weckwort")
    fun pfade(context: Context, wort: WeckwortAuswahl): List<File> =
        wort.dateien.map { File(ordner(context), it.name) }

    fun komplett(context: Context, wort: WeckwortAuswahl): Boolean =
        wort.dateien.zip(pfade(context, wort)).all { (datei, pfad) -> pfad.isFile && datei.passt(pfad.length()) }

    /**
     * Fehlende Dateien aus dem app-eigenen externen Ordner (Android/data/<Paket>/files/weckwort) oder aus
     * /data/local/tmp/ha_weckwort uebernehmen, z. B. per adb push. Das Ergebnis steht in files/import_status.txt.
     */
    private fun importiere(context: Context, wort: WeckwortAuswahl) {
        val status = StringBuilder()
        try {
            val ext = context.getExternalFilesDir(null)
            status.append("ext=").append(ext?.path).append('\n')
            val quellen = listOfNotNull(ext?.let { File(it, "weckwort") }, File("/data/local/tmp/ha_weckwort"))
            for ((datei, ziel) in wort.dateien.zip(pfade(context, wort))) {
                val n = datei.name
                if (ziel.isFile && datei.passt(ziel.length())) continue
                for (quelle in quellen) {
                    val q = File(quelle, n)
                    status.append(q.path).append(" datei=").append(q.isFile).append(" gross=").append(q.length()).append(" lesbar=").append(q.canRead()).append('\n')
                    if (!q.isFile || !datei.passt(q.length())) continue
                    try {
                        ordner(context).mkdirs()
                        val tmp = File(ordner(context), "$n.tmp")
                        q.copyTo(tmp, overwrite = true)
                        if (tmp.renameTo(ziel)) { Protokollierer.ereignis("weckwort_importiert"); status.append("kopiert\n"); break } else tmp.delete()
                    } catch (e: Exception) {
                        Protokollierer.fehler("weckwort_import", e)
                        status.append("fehler ").append(e.javaClass.simpleName).append('\n')
                    }
                }
            }
        } catch (e: Exception) {
            Protokollierer.fehler("weckwort_import", e)
            status.append("fehler ").append(e.javaClass.simpleName).append('\n')
        }
        runCatching { context.getExternalFilesDir(null)?.let { File(it, "import_status.txt").writeText(status.toString()) } }
    }

    private val vorhandenSperre = ReentrantLock()

    fun vorhanden(context: Context, wort: WeckwortAuswahl): Boolean = vorhandenSperre.withLock {
        if (!komplett(context, wort)) importiere(context, wort)
        komplett(context, wort)
    }

    /** Blockierend. true = alle drei Dateien da. */
    fun laden(context: Context, wort: WeckwortAuswahl, erneut: Boolean): Boolean {
        ordner(context).mkdirs()
        for ((datei, ziel) in wort.dateien.zip(pfade(context, wort))) {
            if (!erneut && ziel.isFile && datei.passt(ziel.length())) continue
            if (!Netz.lade(WeckwortAuswahl.RELEASE + datei.name, ziel, datei)) {
                Protokollierer.ereignis("weckwort_laden_fehler")
                return false
            }
        }
        Protokollierer.ereignis("weckwort_geladen")
        return komplett(context, wort)
    }
}

/** Ein ONNX-Modell ueber ONNX Runtime (MIT). */
class OrtRechner(private val umgebung: OrtEnvironment, pfad: String) : OnnxRechner, AutoCloseable {
    private val sitzung: OrtSession = OrtSession.SessionOptions().use { optionen ->
        optionen.setIntraOpNumThreads(1)
        umgebung.createSession(pfad, optionen)
    }
    private val eingangsName: String = sitzung.inputNames.first()

    override fun lauf(eingabe: FloatArray, form: LongArray): FloatArray =
        OnnxTensor.createTensor(umgebung, FloatBuffer.wrap(eingabe), form).use { t ->
            sitzung.run(mapOf(eingangsName to t)).use { r ->
                val fb = (r[0] as OnnxTensor).floatBuffer
                FloatArray(fb.remaining()).also { fb.get(it) }
            }
        }

    override fun close() { runCatching { sitzung.close() } }
}

/**
 * Dauerhaftes Mithoeren auf das Weckwort (16 kHz mono, Bloecke von 80 ms) mit Echo- und Rauschunterdrueckung.
 * Nichts wird gespeichert oder gesendet; im Protokoll stehen nur Zaehler. Laeuft in einem eigenen Faden;
 * [beiTreffer] kommt auf dem Hauptthread, danach ist die Aufnahme freigegeben (das Aufnehmen des Satzes folgt separat).
 * Waehrend eines Telefonats (AudioManager-Modus) ruht die Aufnahme.
 */
class WeckwortSchleife(
    private val context: Context,
    private val entscheider: WeckwortEntscheider,
    private val spricht: () -> Boolean,
    private val beiTreffer: () -> Unit
) {
    private val haupt = Handler(Looper.getMainLooper())
    @Volatile private var generation = 0
    private val lebenszyklusSperre = ReentrantLock()
    private val aufnahmeSperre = ReentrantLock()
    @Volatile private var aufnahme: AudioRecord? = null
    val mikrofonBelegt: Boolean get() = aufnahme != null

    @Volatile private var faden: Thread? = null
    @Volatile var laeuft = false; private set

    private class Modelle(private val sitzungen: List<AutoCloseable>, private val kette: WeckwortKette) : AutoCloseable {
        private var geschlossen = false
        private val sperre = ReentrantLock()

        init {
            // Prüft auch, ob alle drei Modelle mit den Eingabeformen der Kette laufen.
            kette.block(ShortArray(WeckwortKette.BLOCK))
        }

        fun zuruecksetzen() = sperre.withLock { kette.zuruecksetzen() }
        fun block(pcm: ShortArray): Float = sperre.withLock { if (geschlossen) 0f else kette.block(pcm) }
        override fun close() = sperre.withLock {
            geschlossen = true
            sitzungen.forEach { it.close() }
        }
    }

    private var geladeneModelle: Modelle? = null
    /** Was geladen ist: der Schlüssel des festen Wortes oder "eigen:" mit dem Pfad des eigenen Modells. */
    private var geladeneKennung: String? = null

    /** Baut die Modelle (mit Probe) und tauscht sie erst bei Erfolg aus. Bei einem Fehler läuft die bisherige Erkennung weiter. */
    private fun uebernehmen(kennung: String, bauen: () -> Modelle): Boolean {
        val neu = try {
            bauen()
        } catch (e: Throwable) {
            Protokollierer.fehler("weckwort_modell", e)
            return false
        }
        stopp()
        geladeneModelle?.close()
        geladeneModelle = neu
        geladeneKennung = kennung
        Protokollierer.ereignis("weckwort_modell_bereit")
        return true
    }

    /** Bereitet die neuen Sitzungen vor. Bei einem Fehler läuft die bisherige Erkennung weiter. */
    fun umstellen(wort: WeckwortAuswahl): Boolean = lebenszyklusSperre.withLock {
        if (wort.schluessel == geladeneKennung) return@withLock true
        if (!WeckwortDateien.vorhanden(context, wort)) return@withLock false
        uebernehmen(wort.schluessel) {
            val rechner = mutableListOf<OrtRechner>()
            try {
                val env = OrtEnvironment.getEnvironment()
                WeckwortDateien.pfade(context, wort).forEach { rechner.add(OrtRechner(env, it.path)) }
                Modelle(rechner, WeckwortKette(rechner[0], rechner[1], rechner[2]))
            } catch (e: Throwable) {
                rechner.forEach { it.close() }
                throw e
            }
        }
    }

    /**
     * Eigenes Weckwort: die zwei gemeinsamen ONNX-Modelle wie bisher, statt des Klassifizierers die Kotlin-Auswertung.
     * Geschaltet wird erst nach der Probe (Modelle laden, Auswertung liefert einen endlichen Wert).
     */
    fun umstellenEigen(modell: EigenesWeckwortModell, pfad: String): Boolean = lebenszyklusSperre.withLock {
        val kennung = "eigen:$pfad"
        if (kennung == geladeneKennung) return@withLock true
        if (!EigenesWeckwortDateien.gemeinsamDa(context)) return@withLock false
        uebernehmen(kennung) {
            val rechner = mutableListOf<OrtRechner>()
            try {
                val env = OrtEnvironment.getEnvironment()
                EigenesWeckwortDateien.gemeinsamePfade(context).forEach { rechner.add(OrtRechner(env, it.path)) }
                val klassifizierer = EigenerKlassifizierer(modell)
                check(klassifizierer.probe()) { "Die Auswertung des eigenen Weckworts liefert keinen endlichen Wert." }
                Modelle(rechner, WeckwortKette(rechner[0], rechner[1], klassifizierer))
            } catch (e: Throwable) {
                rechner.forEach { it.close() }
                throw e
            }
        }
    }

    fun startEigen(modell: EigenesWeckwortModell, pfad: String): Boolean = lebenszyklusSperre.withLock {
        if (!umstellenEigen(modell, pfad)) return@withLock false
        laufStarten()
    }

    fun start(wort: WeckwortAuswahl): Boolean = lebenszyklusSperre.withLock {
        if (!umstellen(wort)) return@withLock false
        laufStarten()
    }

    private fun laufStarten(): Boolean {
        if (laeuft) return true
        val modelle = checkNotNull(geladeneModelle)
        val gen = ++generation
        laeuft = true
        faden = Thread { arbeite(gen, modelle) }.also { it.isDaemon = true; it.name = "ha-weckwort"; it.start() }
        return true
    }

    /** Beendet das Mithoeren und gibt das Mikrofon frei (wartet kurz auf den Faden). */
    fun stopp(): Unit = lebenszyklusSperre.withLock {
        aufnahmeSperre.withLock {
            generation++
            runCatching { aufnahme?.stop() }
        }
        laeuft = false
        val f = faden
        faden = null
        if (f != null && f !== Thread.currentThread()) {
            f.interrupt()
            runCatching { f.join(1500) }
        }
    }

    fun freigeben(): Unit = lebenszyklusSperre.withLock {
        stopp()
        geladeneModelle?.close()
        geladeneModelle = null
        geladeneKennung = null
    }

    private fun arbeite(gen: Int, modelle: Modelle) {
        var treffer = false
        try {
            val audio = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            val block = ShortArray(WeckwortKette.BLOCK)
            var hoechster = 0f
            var bericht = SystemClock.elapsedRealtime()
            var bloecke = 0L

            while (gen == generation) {
                if (audio.mode == AudioManager.MODE_IN_CALL || audio.mode == AudioManager.MODE_IN_COMMUNICATION || audio.mode == AudioManager.MODE_RINGTONE) {
                    Thread.sleep(1500); continue
                }
                val min = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
                val rec = try {
                    AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, 16000, AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT, maxOf(min, WeckwortKette.BLOCK * 2 * 8))
                } catch (e: Exception) { Protokollierer.fehler("weckwort_aufnahme", e); null }
                if (rec == null || rec.state != AudioRecord.STATE_INITIALIZED) {
                    runCatching { rec?.release() }
                    Protokollierer.ereignis("weckwort_mikro_nein")
                    Thread.sleep(5000); continue
                }
                val echo = EchoSchutz()
                echo.anheften(rec)
                try {
                    aufnahmeSperre.withLock {
                        if (gen != generation) return
                        rec.startRecording()
                        aufnahme = rec
                    }
                    modelle.zuruecksetzen(); entscheider.zuruecksetzen()
                    Protokollierer.ereignis("weckwort_lauscht", mapOf("schwelle_prozent" to (entscheider.schwelle(false) * 100).toLong()))
                    var gelesen = 0
                    while (gen == generation) {
                        val n = rec.read(block, gelesen, block.size - gelesen)
                        if (n < 0) { Protokollierer.ereignis("weckwort_lesefehler", mapOf("code" to n.toLong())); break }
                        gelesen += n
                        if (gelesen < block.size) continue
                        gelesen = 0
                        val wert = modelle.block(block)
                        if (gen != generation) break
                        bloecke++
                        if (wert > hoechster) hoechster = wert
                        val jetzt = SystemClock.elapsedRealtime()
                        if (entscheider.pruefe(wert, jetzt, spricht())) {
                            Protokollierer.ereignis("weckwort_treffer", mapOf("wert_prozent" to (wert * 100).toLong()))
                            treffer = true
                            break
                        }
                        if (jetzt - bericht > 60_000) {
                            Protokollierer.ereignis("weckwort_bilanz", mapOf("hoechster_prozent" to (hoechster * 100).toLong(), "bloecke" to bloecke))
                            hoechster = 0f; bericht = jetzt
                        }
                    }
                } finally {
                    aufnahmeSperre.withLock {
                        runCatching { rec.stop() }
                    }
                    echo.loesen()
                    runCatching { rec.release() }
                    aufnahmeSperre.withLock {
                        if (aufnahme === rec) aufnahme = null
                    }
                }
                if (treffer) break
                if (gen == generation) Thread.sleep(1000)   // Lesefehler: kurz warten, dann neu oeffnen
            }
        } catch (e: InterruptedException) {
            // beendet
        } catch (e: Throwable) {
            Protokollierer.fehler("weckwort_schleife", e)
        }
        haupt.post {
            if (gen != generation) return@post
            laeuft = false
            if (treffer) beiTreffer()
        }
    }
}
