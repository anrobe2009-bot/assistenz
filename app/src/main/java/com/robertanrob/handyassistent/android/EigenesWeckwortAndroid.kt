package com.robertanrob.handyassistent.android

import ai.onnxruntime.OrtEnvironment
import android.content.Context
import com.robertanrob.handyassistent.logik.EigenesWeckwort
import com.robertanrob.handyassistent.logik.EigenesWeckwortModell
import com.robertanrob.handyassistent.logik.EigenesWeckwortPfade
import com.robertanrob.handyassistent.logik.EigenesWeckwortTraining
import com.robertanrob.handyassistent.logik.MerkmalsQuelle
import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import com.robertanrob.handyassistent.logik.WeckwortTestAuswertung
import java.io.File
import java.util.UUID
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.coroutines.suspendCoroutine

/** Die zwei gemeinsamen ONNX-Modelle (Mel und Einbettung) liegen schon für die festen Wörter im App-Speicher. */
object EigenesWeckwortDateien {
    private fun gemeinsam() = WeckwortAuswahl.ALEXA.dateien.take(2)

    fun gemeinsamePfade(context: Context): List<File> = WeckwortDateien.pfade(context, WeckwortAuswahl.ALEXA).take(2)

    fun gemeinsamDa(context: Context): Boolean =
        gemeinsam().zip(gemeinsamePfade(context)).all { (datei, pfad) -> pfad.isFile && datei.passt(pfad.length()) }
}

/**
 * Merkmale für ein 32000-Sample-Fenster, wie sie die Weckwort-Kette bildet: Mel-Modell, M = Ausgabe / 10 + 2,
 * sechzehn Fenster zu 76 Spalten (Schritt 8) durch das Einbettungsmodell, flach x[96*t+d].
 * Die Eingangsnamen kommen aus den Sitzungen (OrtRechner). Nichts wird gespeichert.
 */
class OnnxMerkmalsQuelle(context: Context) : MerkmalsQuelle, AutoCloseable {
    private val pfade = EigenesWeckwortDateien.gemeinsamePfade(context)
    private val umgebung = OrtEnvironment.getEnvironment()
    private val mel = OrtRechner(umgebung, pfade[0].path)
    private val einbettung: OrtRechner = try {
        OrtRechner(umgebung, pfade[1].path)
    } catch (e: Throwable) {
        mel.close()
        Protokollierer.fehler("eigen_merkmale_laden", e)
        throw e
    }

    override fun merkmale(fenster: ShortArray): DoubleArray {
        require(fenster.size == EigenesWeckwort.FENSTER) { "Das Fenster braucht ${EigenesWeckwort.FENSTER} Werte." }
        return gruppe(fenster, 0, 1)[0]
    }

    /**
     * Merkmale aller Fenster (Länge 32000) im Schritt 1280 durch die ganze Aufnahme, wie am PC: je Gruppe von bis zu 64 Fenstern
     * ein einziger Mel-Lauf und ein einziger Einbettungs-Lauf. Kürzer als ein Fenster: leere Liste.
     */
    fun merkmaleReihe(audio: ShortArray): List<DoubleArray> {
        val anzahl = if (audio.size < EigenesWeckwort.FENSTER) 0 else (audio.size - EigenesWeckwort.FENSTER) / EigenesWeckwort.SCHRITT + 1
        val ergebnis = ArrayList<DoubleArray>(anzahl)
        var i = 0
        while (i < anzahl) {
            val b = minOf(GRUPPE, anzahl - i)
            ergebnis.addAll(gruppe(audio, i, b))
            i += b
        }
        return ergebnis
    }

    /** B Fenster ab Fensterindex [start]: Mel über [start*1280, (start+B-1)*1280 + 32000), dann B+15 Ausschnitte zu 76 Zeilen im Abstand 8. */
    private fun gruppe(audio: ShortArray, start: Int, b: Int): List<DoubleArray> {
        val von = start * EigenesWeckwort.SCHRITT
        val laenge = (b - 1) * EigenesWeckwort.SCHRITT + EigenesWeckwort.FENSTER
        val roh = FloatArray(laenge) { audio[von + it].toFloat() }
        val m = mel.lauf(roh, longArrayOf(1, laenge.toLong()))
        val ausschnitte = b + EMB - 1
        val zeilen = m.size / BAENDER
        check(zeilen >= SCHRITT * (ausschnitte - 1) + FENSTER_ZEILEN) { "Das Mel-Modell lieferte nur $zeilen Zeilen." }
        for (i in m.indices) m[i] = m[i] / 10f + 2f
        val block = FENSTER_ZEILEN * BAENDER
        val eingabe = FloatArray(ausschnitte * block)
        for (s in 0 until ausschnitte) System.arraycopy(m, SCHRITT * s * BAENDER, eingabe, s * block, block)
        val e = einbettung.lauf(eingabe, longArrayOf(ausschnitte.toLong(), FENSTER_ZEILEN.toLong(), BAENDER.toLong(), 1))
        check(e.size == ausschnitte * EMB_LAENGE) { "Das Einbettungsmodell lieferte ${e.size} Werte." }
        // Fenster j fasst die Einbettungen j bis j+15 zusammen: x[96*t+d].
        return List(b) { j -> DoubleArray(EigenesWeckwort.MERKMALE) { k -> e[j * EMB_LAENGE + k].toDouble() } }
    }

    override fun close() {
        mel.close()
        einbettung.close()
    }

    private companion object {
        const val BAENDER = 32
        const val FENSTER_ZEILEN = 76
        const val SCHRITT = 8
        const val EMB = 16
        const val EMB_LAENGE = 96
        const val GRUPPE = 64
    }
}

/** Die Scores eines Fensterlaufs: Wahrscheinlichkeit je Fenster der aufgefüllten Aufnahme (siehe WeckwortTestAuswertung). */
fun eigeneScores(quelle: OnnxMerkmalsQuelle, modell: EigenesWeckwortModell, audio: ShortArray): List<Double> =
    quelle.merkmaleReihe(WeckwortTestAuswertung.gepolstert(audio)).map { EigenesWeckwort.wahrscheinlichkeit(modell, it) }

/** Die schnelle Reihe, wenn die Quelle sie kann, sonst Fenster für Fenster über die Schnittstelle. */
private fun negativeReihe(merkmale: MerkmalsQuelle): (ShortArray) -> List<DoubleArray> {
    if (merkmale is OnnxMerkmalsQuelle) return merkmale::merkmaleReihe
    return { audio -> EigenesWeckwort.hintergrundFenster(audio).map { merkmale.merkmale(it) } }
}

/**
 * Trainiert aus den Aufnahmen. Die Rechnung läuft auf einem eigenen Hintergrundfaden (nicht auf dem Hauptthread);
 * [fortschritt] kommt von diesem Faden. Fehler werden protokolliert und weitergereicht.
 */
suspend fun trainiereAusAufnahmen(
    wort: String,
    rufe: List<ShortArray>,
    gegenbeispiel: ShortArray,
    merkmale: MerkmalsQuelle,
    fortschritt: (String) -> Unit = {}
): EigenesWeckwortModell = suspendCoroutine { weiter ->
    Thread {
        try {
            weiter.resume(EigenesWeckwortTraining.trainiere(wort, rufe, gegenbeispiel, merkmale, negativeReihe(merkmale), fortschritt))
        } catch (e: Throwable) {
            Protokollierer.fehler("eigen_training", e)
            weiter.resumeWithException(e)
        }
    }.also { it.isDaemon = true; it.name = "ha-eigen-training"; it.start() }
}

/** Das gelernte Modell liegt je Gerät unter files/weckwort/eigen/<uuid>/modell.json. Rohaufnahmen werden nie gespeichert. */
class EigenesWeckwortAblage(context: Context) {
    private val basis = File(context.filesDir, EigenesWeckwortPfade.ORDNER)

    /** Speichert das Modell unter einer neuen Kennung und liefert den Pfad, bei einem Fehler null. */
    fun speichern(modell: EigenesWeckwortModell): String? {
        val ziel = EigenesWeckwortPfade.datei(basis, UUID.randomUUID().toString())
        return try {
            val ordner = checkNotNull(ziel.parentFile)
            check(ordner.mkdirs() || ordner.isDirectory) { "Ordner nicht anlegbar" }
            val tmp = File(ordner, EigenesWeckwortPfade.DATEI + ".tmp")
            tmp.writeText(EigenesWeckwort.alsJson(modell), Charsets.UTF_8)
            check(tmp.renameTo(ziel)) { "Datei nicht umbenennbar" }
            ziel.path
        } catch (e: Exception) {
            Protokollierer.fehler("eigen_speichern", e)
            ziel.parentFile?.deleteRecursively()
            null
        }
    }

    /** Liest das Modell; bei fremdem Pfad, fehlender oder defekter Datei null (mit Logeintrag). */
    fun laden(pfad: String): EigenesWeckwortModell? {
        if (pfad.isBlank() || !EigenesWeckwortPfade.istEigenerPfad(basis, pfad)) return null
        return try {
            EigenesWeckwort.ausJson(File(pfad).readText(Charsets.UTF_8))
        } catch (e: Exception) {
            Protokollierer.fehler("eigen_laden", e)
            null
        }
    }

    /** Löscht Datei und Ordner, aber nur innerhalb der eigenen Ablage. */
    fun loeschen(pfad: String): Boolean {
        if (pfad.isBlank() || !EigenesWeckwortPfade.istEigenerPfad(basis, pfad)) return false
        return try {
            checkNotNull(File(pfad).canonicalFile.parentFile).deleteRecursively()
        } catch (e: Exception) {
            Protokollierer.fehler("eigen_loeschen", e)
            false
        }
    }

    fun aktuellerPfad(einstellungen: EinstellungsAblage): String? = einstellungen.eigenModellPfad.takeIf { it.isNotBlank() }
}
