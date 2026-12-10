package com.robertanrob.handyassistent.android

import android.content.Context
import com.robertanrob.handyassistent.logik.KontaktDialog
import com.robertanrob.handyassistent.logik.Protokoll
import java.io.File
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/**
 * Protokolldatei (protokoll.txt im app-eigenen externen Ordner): Ereignisse und bereinigte Fehlerdiagnosen (siehe [Protokoll]).
 * Kein Gespraechstext, keine Telefonnummern, kein Schluessel. Nutzt bewusst kein android.util.Log.
 */
object Protokollierer {
    private const val MAX_BYTES = 200_000L
    private val sperre = ReentrantLock()
    private var datei: File? = null

    fun init(context: Context) = sperre.withLock {
        val extern = runCatching {
            context.getExternalFilesDir(null)?.takeIf { it.isDirectory && it.canWrite() }
        }.getOrNull()
        datei = File(extern ?: context.filesDir, "protokoll.txt")
    }

    fun ereignis(name: String, werte: Map<String, Long> = emptyMap()) = sperre.withLock {
        schreibe(Protokoll.zeile(System.currentTimeMillis(), name, werte))
    }

    fun fehler(ort: String, t: Throwable) = sperre.withLock {
        schreibe(Protokoll.fehlerZeile(System.currentTimeMillis(), ort, t))
    }

    internal fun kontaktFehler(ort: String, t: Throwable, daten: KontaktDialog.Daten) = sperre.withLock {
        schreibe(Protokoll.kontaktFehlerZeile(System.currentTimeMillis(), ort, t, daten))
    }

    private fun schreibe(zeile: String) {
        val f = datei ?: return
        try {
            val bytes = (zeile + "\n").toByteArray(Charsets.UTF_8)
            if (bytes.size > MAX_BYTES) return
            if (f.length() + bytes.size > MAX_BYTES) f.writeBytes(bytes)
            else f.appendBytes(bytes)
        } catch (_: Exception) { /* Protokoll darf nie den Betrieb stoeren */ }
    }
}
