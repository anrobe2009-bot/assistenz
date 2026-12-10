package com.robertanrob.handyassistent.android

import android.content.Context
import android.content.Intent
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import com.robertanrob.handyassistent.logik.AbschnittSammler
import com.robertanrob.handyassistent.logik.ErkennungKern
import com.robertanrob.handyassistent.logik.OpenRouterAeusserung
import com.robertanrob.handyassistent.logik.SprechendeLogik
import okhttp3.Call
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/** [autoEnde]: nach dem ersten Satz und einer Sprechpause beenden. [keinSprechenMs]: 0 = unbegrenzt warten, sonst Frist bis zum Sprechbeginn. */
data class HoerOptionen(val autoEnde: Boolean = false, val keinSprechenMs: Long = 0L, val stilleMs: Long = 1_100L)

/**
 * Hält die Android-Spracherkennung zwischen zwei Fragen eines Dialogs, damit sie nicht für jede Frage neu aufgebaut wird.
 * Eine abgelegte Erkennung nimmt nichts auf. Nur auf dem Hauptthread benutzen; am Dialogende [vernichten] rufen.
 */
class ErkennungsHalter {
    private var liegt: SpeechRecognizer? = null

    fun nehmen(): SpeechRecognizer? {
        val r = liegt
        liegt = null
        return r
    }

    fun ablegen(r: SpeechRecognizer) {
        liegt?.let { if (it !== r) runCatching { it.destroy() } }
        liegt = r
    }

    fun vernichten() {
        liegt?.let {
            runCatching { it.cancel() }
            runCatching { it.destroy() }
        }
        liegt = null
    }
}

/** Gemeinsame Schnittstelle: ein Hoerer hoert zu, bis [beende] gerufen wird, und meldet dann EINEN Text. */
interface Hoerer {
    /**
     * Alle Rueckmeldungen kommen auf dem Hauptthread. [fertig] mit dem ganzen Satz ("" = nichts gehoert). [fehler] mit Code (fuer Rueckfall).
     * [optionen]: Ende automatisch nach einer Sprechpause; Frist, wie lange auf den Sprechbeginn gewartet wird.
     */
    fun start(fertig: (String) -> Unit, fehler: (String) -> Unit, optionen: HoerOptionen = HoerOptionen()): Boolean
    /** Zweites Antippen: Aufnahme beenden und auf alle Teile warten. */
    fun beende()
    fun abbrechen()
}

/**
 * Eigene Aufnahme (16 kHz mono) mit Erkennung ueber OpenRouter (microsoft/mai-transcribe-2). Die Aufnahme laeuft durchgehend,
 * [SprechendeLogik] schneidet Abschnitte, jeder geht als WAV an die Erkennung. Die Antwort kommt erst, wenn alle Abschnitte erkannt sind.
 * Nichts wird gespeichert; im Protokoll stehen nur Zeiten und Codes.
 */
class OpenRouterHoerer(private val context: Context, private val schluessel: String) : Hoerer {
    companion object {
        private val aufnahmen = AtomicInteger()
        val mikrofonBelegt: Boolean get() = aufnahmen.get() > 0

        private const val FRAME = 320
        private const val NACHLAUF_MS = 200L
        private const val WARTE_MAX_MS = 12_000L
        private const val AUTO_STILLE_MS = 1_100L
    }

    private val haupt = Handler(Looper.getMainLooper())
    private val sender = Executors.newSingleThreadExecutor { r -> Thread(r, "ha-upload").apply { isDaemon = true } }
    private val client = OkHttpClient.Builder()
        .connectTimeout(4, TimeUnit.SECONDS)
        .callTimeout(ErkennungKern.ABRUFFRIST_MS, TimeUnit.MILLISECONDS).build()
    private val buch = OpenRouterAeusserung()
    private val sammler = AbschnittSammler()

    @Volatile private var generation = 0
    @Volatile private var aktiv = false
    @Volatile private var beendet = false
    private var gemeldet = false
    private var fertig: ((String) -> Unit)? = null
    private var fehler: ((String) -> Unit)? = null
    @Volatile private var rec: AudioRecord? = null
    private val aufrufSperre = ReentrantLock()
    private val offeneAufrufe = ArrayList<Call>()
    private var optionen = HoerOptionen()
    private val echo = EchoSchutz()

    override fun start(fertig: (String) -> Unit, fehler: (String) -> Unit, optionen: HoerOptionen): Boolean {
        if (aktiv) return true
        this.fertig = fertig; this.fehler = fehler; this.optionen = optionen
        var erstellt: AudioRecord? = null
        val r: AudioRecord
        try {
            val min = AudioRecord.getMinBufferSize(ErkennungKern.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            if (min <= 0) { Protokollierer.ereignis("or_start_nein_puffer"); return false }
            // VOICE_COMMUNICATION schaltet auf vielen Geraeten die Echounterdrueckung des Systems zu; dazu kommen die Effekte unten.
            r = AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, ErkennungKern.RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(min, FRAME * 16)).also { erstellt = it }
            if (r.state != AudioRecord.STATE_INITIALIZED) { r.release(); Protokollierer.ereignis("or_start_nein_init"); return false }
            echo.anheften(r)
            r.startRecording()
        } catch (e: Exception) {
            echo.loesen()
            runCatching { erstellt?.release() }
            Protokollierer.fehler("or_start", e)
            return false
        }
        aufnahmen.incrementAndGet()
        rec = r; aktiv = true; beendet = false; gemeldet = false
        buch.neueAeusserung(); sammler.leeren()
        val gen = ++generation
        Protokollierer.ereignis("or_aufnahme_start")
        Thread { schleife(r, gen) }.also { it.isDaemon = true; it.name = "ha-aufnahme"; it.start() }
        return true
    }

    private class Frame(val ms: Long, val samples: ShortArray)

    private fun schleife(r: AudioRecord, gen: Int) {
        val logik = if (optionen.autoEnde) SprechendeLogik(stilleEndeMs = AUTO_STILLE_MS) else SprechendeLogik()
        val beginnMs = SystemClock.elapsedRealtime()
        var sprachGehoert = false
        val frames = ArrayList<Frame>()
        val puffer = ShortArray(FRAME)
        fun abschnitt(von: Long, bis: Long) {
            val teil = frames.filter { it.ms in von..bis }
            val bytes = ByteArray(teil.sumOf { it.samples.size } * 2)
            var p = 0
            for (f in teil) for (s in f.samples) { bytes[p++] = (s.toInt() and 0xFF).toByte(); bytes[p++] = ((s.toInt() shr 8) and 0xFF).toByte() }
            frames.removeAll { it.ms <= bis }
            val nummer = sammler.neuerAbschnitt()
            buch.abschnittGesendet()
            Protokollierer.ereignis("or_abschnitt", mapOf("dauer_ms" to bytes.size / 32L))
            sender.execute { hochladen(bytes, gen, nummer) }
        }
        try {
            while (gen == generation) {
                if (beendet) {
                    val ev = logik.erzwingeEnde()
                    if (ev == SprechendeLogik.Ereignis.ABSCHNITT_ENDE) {
                        abschnitt(logik.stimmeBeginnMs() - SprechendeLogik.VORLAUF_MS, SystemClock.elapsedRealtime())
                    }
                    break
                }
                val n = r.read(puffer, 0, FRAME)
                if (n < 0) break
                if (n == 0) continue
                val jetzt = SystemClock.elapsedRealtime()
                if (optionen.keinSprechenMs > 0 && !sprachGehoert && !logik.laeuftAbschnitt() && jetzt - beginnMs > optionen.keinSprechenMs) {
                    Protokollierer.ereignis("or_keine_sprache")
                    break
                }
                frames.add(Frame(jetzt, puffer.copyOf(n)))
                if (!logik.laeuftAbschnitt()) {
                    val grenze = jetzt - SprechendeLogik.VORLAUF_MS - 200L
                    while (frames.isNotEmpty() && frames.first().ms < grenze) frames.removeAt(0)
                }
                val rmsJetzt = SprechendeLogik.rms(puffer, n)
                com.robertanrob.handyassistent.logik.Pegel.eingang = rmsJetzt.toFloat()
                when (logik.pegel(rmsJetzt, jetzt)) {
                    SprechendeLogik.Ereignis.ABSCHNITT_VERWORFEN -> frames.removeAll { it.ms <= logik.stimmeEndeMs() + NACHLAUF_MS }
                    SprechendeLogik.Ereignis.ABSCHNITT_ENDE -> {
                        abschnitt(logik.stimmeBeginnMs() - SprechendeLogik.VORLAUF_MS, logik.stimmeEndeMs() + NACHLAUF_MS)
                        if (optionen.autoEnde) { haupt.post { if (gen == generation) beende() }; break }
                    }
                    SprechendeLogik.Ereignis.SPRECHBEGINN -> sprachGehoert = true
                    else -> Unit
                }
            }
        } catch (e: Exception) {
            Protokollierer.fehler("or_aufnahme", e)
        } finally {
            com.robertanrob.handyassistent.logik.Pegel.eingang = 0f
            runCatching { r.stop() }
            echo.loesen()
            runCatching { r.release() }
            if (rec === r) rec = null
            aufnahmen.decrementAndGet()
        }
        // Keine Sprache innerhalb der Frist: wie ein beendetes Zuhoeren ohne Text melden.
        haupt.post { if (gen == generation && aktiv && !beendet && optionen.keinSprechenMs > 0) beende(); pruefeFertig(gen) }
    }

    private fun hochladen(pcm: ByteArray, gen: Int, nummer: Int) {
        if (gen != generation) return
        val start = SystemClock.elapsedRealtime()
        val wav = ErkennungKern.wav(pcm)
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
        for ((n, w) in ErkennungKern.felder()) form.addFormDataPart(n, w)
        form.addFormDataPart("file", ErkennungKern.DATEINAME, wav.toRequestBody(ErkennungKern.MIME.toMediaType()))
        val anfrage = Request.Builder().url(ErkennungKern.URL)
            .header("Authorization", ErkennungKern.kopfzeile(schluessel)).post(form.build()).build()
        val call = client.newCall(anfrage)
        aufrufSperre.withLock { offeneAufrufe.add(call) }
        try {
            call.execute().use { a ->
                val dauer = SystemClock.elapsedRealtime() - start
                val body = a.body?.string().orEmpty()
                if (!a.isSuccessful) { scheitern(ErkennungKern.fehlerCode(a.code), gen); return }
                val text = ErkennungKern.antwortText(body)
                if (text == null) { scheitern("antwort_unlesbar", gen); return }
                Protokollierer.ereignis("or_antwort", mapOf("status" to a.code.toLong(), "zeit_ms" to dauer, "zeichen" to text.length.toLong()))
                haupt.post {
                    if (gen == generation) {
                        sammler.text(nummer, text)
                        buch.antwortDa(text.length)
                        pruefeFertig(gen)
                    }
                }
            }
        } catch (e: IOException) {
            if (gen == generation) scheitern(if (e is java.io.InterruptedIOException) "zeitlimit" else "netz", gen)
        } catch (e: Exception) {
            if (gen == generation) scheitern("fehler", gen)
        } finally {
            aufrufSperre.withLock { offeneAufrufe.remove(call) }
        }
    }

    private fun scheitern(code: String, gen: Int) {
        Protokollierer.ereignis("or_fehler")
        haupt.post {
            if (gen == generation && !gemeldet) {
                buch.fehlerDa()
                gemeldet = true
                abbrechen()
                fehler?.invoke(code)
            }
        }
    }

    /** Nur auf dem Hauptthread: meldet den ganzen Satz, sobald beendet und nichts mehr unterwegs ist. */
    private fun pruefeFertig(gen: Int) {
        if (gen != generation || !beendet || gemeldet) return
        if (rec != null || buch.offeneErkennungen() > 0) return
        gemeldet = true
        val text = sammler.gesamt()
        generation++
        aktiv = false
        Protokollierer.ereignis("or_fertig", mapOf("zeichen" to text.length.toLong()))
        fertig?.invoke(text)
    }

    override fun beende() {
        if (!aktiv || beendet) return
        beendet = true
        val gen = generation
        haupt.postDelayed({
            if (gen == generation && !gemeldet) {
                gemeldet = true
                val text = sammler.gesamt()
                abbrechen()
                Protokollierer.ereignis("or_warten_zeitlimit")
                if (text.isEmpty()) fehler?.invoke("zeitlimit") else fertig?.invoke(text)
            }
        }, WARTE_MAX_MS)
    }

    override fun abbrechen() {
        generation++
        aktiv = false
        beendet = false
        aufrufSperre.withLock { offeneAufrufe.forEach { runCatching { it.cancel() } } }
        runCatching { rec?.stop() }
        buch.neueAeusserung()
    }
}

/** Rueckfall: Android-Spracherkennung (Deutsch). */
class AndroidHoerer(
    private val context: Context,
    private val bevorzugtLokal: Boolean = false,
    private val kontaktEreignis: ((String, Map<String, Long>) -> Unit)? = null,
    /** Mit Halter bleibt die Erkennung nach einem Ergebnis für die nächste Frage erhalten; jeder Fehler baut sie neu auf. */
    private val halter: ErkennungsHalter? = null
) : Hoerer {
    private val haupt = Handler(Looper.getMainLooper())
    private var sr: SpeechRecognizer? = null
    private var generation = 0
    private var sprechfrist: Runnable? = null
    private var neustart: Runnable? = null
    private var fertigOhneAufnahme: (() -> Unit)? = null

    companion object {
        fun verfuegbar(context: Context): Boolean = SpeechRecognizer.isRecognitionAvailable(context)
    }

    override fun start(fertig: (String) -> Unit, fehler: (String) -> Unit, optionen: HoerOptionen): Boolean {
        if (!verfuegbar(context)) return false
        abbrechen()
        val gen = generation
        val bis = SystemClock.elapsedRealtime() + optionen.keinSprechenMs

        fun melde(text: String, code: Int? = null) {
            if (gen != generation) return
            // Nur nach einem echten Ergebnis darf die Erkennung für die nächste Frage bleiben; Fehler und Stille bauen neu auf.
            abbrechenIntern(behalten = halter != null && code == null && text.isNotBlank())
            if (code != null && kontaktEreignis != null) fehler(code.toString())
            else fertig(text)
        }

        fun erkennungStarten(wiederverwenden: Boolean = true): Boolean = try {
            val r = (if (wiederverwenden) halter?.nehmen() else null) ?: SpeechRecognizer.createSpeechRecognizer(context)
            sr = r
            r.setRecognitionListener(object : RecognitionListener {
                override fun onResults(results: Bundle?) {
                    if (sr !== r) return
                    val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                    if (text.isBlank()) leeresErgebnis() else melde(text)
                }

                override fun onError(error: Int) {
                    Protokollierer.ereignis("android_fehler", mapOf("code" to error.toLong()))
                    if (sr !== r) return
                    kontaktEreignis?.invoke("on_error", mapOf("code" to error.toLong()))
                    if (error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT || error == SpeechRecognizer.ERROR_NO_MATCH) {
                        leeresErgebnis(error)
                    } else {
                        melde("", error)
                    }
                }

                // Manche Dienste melden Stille vor der gewünschten Frist. Dann weiter zuhören.
                private fun leeresErgebnis(code: Int? = null) {
                    val restMs = bis - SystemClock.elapsedRealtime()
                    if (kontaktEreignis == null && sprechfrist != null && restMs > 0) {
                        erkennungFreigeben()
                        if (restMs > 400L) {
                            neustart = Runnable {
                                neustart = null
                                if (gen != generation) return@Runnable
                                if (SystemClock.elapsedRealtime() >= bis || !erkennungStarten()) melde("")
                            }.also { haupt.postDelayed(it, 400L) }
                        }
                    } else {
                        melde("", code)
                    }
                }

                override fun onReadyForSpeech(params: Bundle?) {
                    if (sr === r) kontaktEreignis?.invoke("on_ready_for_speech", emptyMap())
                }
                override fun onBeginningOfSpeech() {
                    if (sr !== r) return
                    kontaktEreignis?.invoke("on_beginning_of_speech", emptyMap())
                    sprechfrist?.let(haupt::removeCallbacks)
                    sprechfrist = null
                }
                override fun onRmsChanged(rmsdB: Float) {
                    if (sr !== r) return
                    com.robertanrob.handyassistent.logik.Pegel.eingang = 0.2f * ((rmsdB + 2f) / 12f).coerceIn(0f, 1f)
                }
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {
                    if (sr === r) kontaktEreignis?.invoke("on_end_of_speech", emptyMap())
                }
                override fun onPartialResults(partialResults: Bundle?) {}
                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
            val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "de-DE")
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "de-DE")
            if (bevorzugtLokal) i.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            if (optionen.autoEnde) {
                i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, optionen.stilleMs)
            }
            r.startListening(i)
            Protokollierer.ereignis("android_hoeren_start")
            true
        } catch (e: Exception) {
            Protokollierer.fehler("android_hoeren", e)
            erkennungFreigeben()
            false
        }

        fertigOhneAufnahme = { melde("") }
        if (optionen.keinSprechenMs > 0) {
            sprechfrist = Runnable { melde("") }
                .also { haupt.postDelayed(it, optionen.keinSprechenMs) }
        }
        // Klappt die behaltene Erkennung nicht, wird sie verworfen und einmal neu aufgebaut.
        if (erkennungStarten() || (halter != null && erkennungStarten(wiederverwenden = false))) return true
        abbrechen()
        return false
    }

    override fun beende() {
        sprechfrist?.let(haupt::removeCallbacks)
        sprechfrist = null
        // Während eines Neustarts gibt es gerade keinen Recognizer, der ein Ergebnis liefern kann.
        val r = sr
        if (r == null) fertigOhneAufnahme?.invoke()
        else runCatching { r.stopListening() }
    }

    override fun abbrechen() = abbrechenIntern(behalten = false)

    private fun abbrechenIntern(behalten: Boolean) {
        generation++
        sprechfrist?.let(haupt::removeCallbacks)
        neustart?.let(haupt::removeCallbacks)
        sprechfrist = null
        neustart = null
        fertigOhneAufnahme = null
        erkennungFreigeben(behalten)
    }

    /** [behalten]: die Erkennung wird nur beendet und beim Halter abgelegt (nimmt nichts auf); sonst zerstört. */
    private fun erkennungFreigeben(behalten: Boolean = false) {
        val r = sr
        sr = null
        if (r != null) {
            runCatching { r.cancel() }
            if (behalten && halter != null) halter.ablegen(r) else runCatching { r.destroy() }
            com.robertanrob.handyassistent.logik.Pegel.eingang = 0f
        }
    }
}
