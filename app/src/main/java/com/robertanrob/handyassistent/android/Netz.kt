package com.robertanrob.handyassistent.android

import com.robertanrob.handyassistent.logik.ErkennungKern
import com.robertanrob.handyassistent.logik.WeckwortDatei
import com.robertanrob.handyassistent.logik.LlmKern
import com.robertanrob.handyassistent.logik.RadioKern
import com.robertanrob.handyassistent.logik.WetterKern
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit

/** Netzaufrufe fuer Sprachmodell, Radio-Verzeichnis und Wetter. Blockierend: nur von Hintergrundfaeden rufen. Fehler stehen als Klassenname im Protokoll. */
object Netz {
    private val client = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS).callTimeout(20, TimeUnit.SECONDS).build()

    private fun hole(url: String, kopf: Map<String, String> = emptyMap()): String? = try {
        val b = Request.Builder().url(url).header("User-Agent", RadioKern.USER_AGENT)
        kopf.forEach { (k, v) -> b.header(k, v) }
        client.newCall(b.build()).execute().use { a -> if (a.isSuccessful) a.body?.string() else null }
    } catch (e: Exception) {
        Protokollierer.fehler("netz_get", e)
        null
    }

    /** HTTP fuer die Anmeldung: null = kein Netz. Der Schluessel steht nur im Kopf, nie im Protokoll. */
    val anmeldungHttp = com.robertanrob.handyassistent.logik.HttpAnfrage { methode, url, kopf, json ->
        try {
            val b = Request.Builder().url(url).header("User-Agent", RadioKern.USER_AGENT)
            kopf.forEach { (k, v) -> b.header(k, v) }
            if (methode == "POST") b.post((json ?: "").toRequestBody("application/json".toMediaType())) else b.get()
            client.newCall(b.build()).execute().use { a -> a.code to (a.body?.string() ?: "") }
        } catch (e: java.io.IOException) {
            Protokollierer.fehler("anmeldung_netz", e)
            null
        } catch (e: Exception) {
            Protokollierer.fehler("anmeldung", e)
            null
        }
    }

    /** Antwort des Sprachmodells als JSON-Text oder null (kein Netz, Fehler). */
    fun llm(schluessel: String, koerper: String, lang: Boolean = false, fristMs: Long? = null): String? = try {
        val c = if (lang) client.newBuilder().callTimeout(40, TimeUnit.SECONDS).build() else client
        val a = Request.Builder().url(LlmKern.URL).header("Authorization", ErkennungKern.kopfzeile(schluessel))
            .post(koerper.toRequestBody("application/json".toMediaType())).build()
        val aufruf = c.newCall(a)
        fristMs?.let { aufruf.timeout().timeout(it, TimeUnit.MILLISECONDS) }
        aufruf.execute().use { r ->
            if (!r.isSuccessful) { Protokollierer.ereignis("llm_http", mapOf("status" to r.code.toLong())); null } else r.body?.string()
        }
    } catch (e: Exception) {
        Protokollierer.fehler("llm", e)
        null
    }

    /** Sender zur Anfrage aus radio-browser.info: Deutschland zuerst, dann weltweit. null = nichts gefunden, Ausnahme = kein Server erreichbar. */
    fun senderSuche(anfrage: String): RadioKern.Sender? {
        var erreicht = false
        for (host in RadioKern.SERVER) {
            var antwortete = false
            for (land in listOf("DE", "")) for (name in RadioKern.varianten(anfrage)) {
                val j = hole(RadioKern.suchAdresse(host, name, land), mapOf("Accept" to "application/json")) ?: continue
                antwortete = true
                RadioKern.waehle(anfrage, j)?.let { return it }
            }
            if (antwortete) { erreicht = true; break }
        }
        if (!erreicht) throw java.io.IOException("kein_server")
        return null
    }

    /** Ergebnis eines Wetterabrufs: Stelle und Rohdaten oder eine Fehlermeldung zum Vorlesen. */
    class WetterAbruf(val stelle: WetterKern.Stelle?, val json: String?, val fehler: String?)

    /** Vorhersage für [ort] ueber [tage] Tage. */
    fun wetterAbruf(ort: String, tage: Int): WetterAbruf {
        val stelle = hole(WetterKern.geocodeAdresse(ort))?.let { WetterKern.ortLesen(it, ort) }
            ?: return WetterAbruf(null, null, "Den Ort $ort habe ich nicht gefunden.")
        val j = hole(WetterKern.vorhersageAdresse(stelle, tage)) ?: return WetterAbruf(stelle, null, "Ich komme gerade nicht an die Wetterdaten.")
        return WetterAbruf(stelle, j, null)
    }

    /** Laedt [url] in [ziel] (ueber eine Zwischendatei). true = vollstaendig geschrieben. */
    fun lade(url: String, ziel: java.io.File, datei: WeckwortDatei): Boolean {
        val teil = java.io.File(ziel.path + ".teil")
        return try {
            val anfrage = Request.Builder().url(url).header("Accept-Encoding", "identity").build()
            client.newBuilder().callTimeout(120, TimeUnit.SECONDS).build().newCall(anfrage).execute().use { r ->
                if (r.code != 200) return false
                val body = r.body ?: return false
                val downloadBytes = body.contentLength().takeIf { it > 0 }
                // Für Dateien ohne belegte Größe dient der Content-Length des Release-Downloads als Mindestmaß.
                if (downloadBytes == null && datei.belegteBytes == null) return false
                body.byteStream().use { ein -> teil.outputStream().use { aus -> ein.copyTo(aus) } }
                datei.downloadPasst(teil.length(), downloadBytes) && teil.renameTo(ziel)
            }
        } catch (e: Exception) {
            Protokollierer.fehler("netz_laden", e)
            false
        } finally {
            teil.delete()
        }
    }
}
