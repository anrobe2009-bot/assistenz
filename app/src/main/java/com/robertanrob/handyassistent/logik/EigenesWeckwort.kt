package com.robertanrob.handyassistent.logik

import java.util.logging.Level
import java.util.logging.Logger
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt
import kotlin.math.tanh

/** Liefert die 1536 Merkmale (16 Embeddings à 96) aus einem 32000-Sample-Fenster. Umsetzung über ONNX folgt in Stufe 2. */
interface MerkmalsQuelle {
    fun merkmale(fenster: ShortArray): DoubleArray
}

/** Eigenes Weckwort: reine Rechenlogik, ohne Android. Gewicht [96*t+d] gehört zu Embedding t, Dimension d. */
class EigenesWeckwortModell(
    val wort: String,
    val gewichte: DoubleArray,
    val bias: Double,
    val schwelle: Double,
    val version: Int = 1,
) {
    init {
        require(version == 1) { "Weckwort-Modell: Version $version wird nicht unterstützt (erwartet 1)." }
        require(wort.trim().any { it.isLetterOrDigit() }) { "Weckwort-Modell: Das Wort braucht mindestens einen Buchstaben oder eine Ziffer." }
        require(gewichte.size == EigenesWeckwort.MERKMALE) {
            "Weckwort-Modell: ${gewichte.size} Gewichte, erwartet ${EigenesWeckwort.MERKMALE}."
        }
        require(gewichte.all { it.isFinite() }) { "Weckwort-Modell: Die Gewichte müssen endliche Zahlen sein." }
        require(bias.isFinite()) { "Weckwort-Modell: Der Bias muss eine endliche Zahl sein." }
        require(schwelle.isFinite() && schwelle in 0.0..1.0) { "Weckwort-Modell: Die Schwelle muss zwischen 0 und 1 liegen." }
    }

    override fun equals(other: Any?): Boolean =
        other is EigenesWeckwortModell && version == other.version && wort == other.wort &&
            bias == other.bias && schwelle == other.schwelle && gewichte.contentEquals(other.gewichte)

    override fun hashCode(): Int =
        ((wort.hashCode() * 31 + gewichte.contentHashCode()) * 31 + bias.hashCode()) * 31 + schwelle.hashCode()
}

/** Zwischenergebnis des Trainings in standardisierten Merkmalen (für die Rücktransformation prüfbar). */
class StandardisiertesModell(val mittel: DoubleArray, val streuung: DoubleArray, val w: DoubleArray, val b: Double)

object EigenesWeckwort {
    private val log: Logger = Logger.getLogger("EigenesWeckwort")

    const val MERKMALE = 1536
    const val FENSTER = 32000
    const val SCHRITT = 1280
    const val MIN_HINTERGRUND = 160000
    private const val SCHRITTE = 800
    private const val L2 = 0.1
    private const val SCHWELLE_START = 0.8

    private const val PIPELINE_JSON =
        """{"rate":16000,"audio_fenster_samples":32000,"audio_schritt_samples":1280,"mel_modell":"melspectrogram.onnx",""" +
            """"mel_skala":0.1,"mel_offset":2.0,"embedding_modell":"embedding_model.onnx","mel_fenster_frames":76,""" +
            """"mel_schritt_frames":8,"embedding_anzahl":16,"embedding_dimension":96}"""

    private val PIPELINE: Map<*, *> = JsonLeser(PIPELINE_JSON).lies() as Map<*, *>

    private fun fehler(text: String): Nothing {
        log.log(Level.WARNING, text)
        throw IllegalArgumentException(text)
    }

    // ---------- Auswertung ----------

    fun wahrscheinlichkeit(modell: EigenesWeckwortModell, x: DoubleArray): Double {
        if (x.size != MERKMALE) fehler("Merkmalszeile hat ${x.size} Werte, erwartet $MERKMALE.")
        var z = modell.bias
        for (i in 0 until MERKMALE) z += x[i] * modell.gewichte[i]
        return 0.5 + 0.5 * tanh(0.5 * z)
    }

    /** Gleiche Rechnung auf Float-Merkmalen (so liefert sie die Weckwort-Kette: x[96*t+d]). */
    fun wahrscheinlichkeit(modell: EigenesWeckwortModell, x: FloatArray): Double {
        if (x.size != MERKMALE) fehler("Merkmalszeile hat ${x.size} Werte, erwartet $MERKMALE.")
        var z = modell.bias
        for (i in 0 until MERKMALE) z += x[i].toDouble() * modell.gewichte[i]
        return 0.5 + 0.5 * tanh(0.5 * z)
    }

    fun treffer(p: Double, schwelle: Double): Boolean = p >= schwelle

    fun urteil(treffer: Int, fehlalarme: Int): String = when {
        treffer >= 9 && fehlalarme == 0 -> "sehr gut"
        treffer >= 7 && fehlalarme <= 1 -> "ordentlich"
        else -> "noch unsicher, bitte nachtrainieren"
    }

    // ---------- Training ----------

    fun trainiere(wort: String, positive: List<DoubleArray>, negative: List<DoubleArray>): EigenesWeckwortModell {
        val st = trainiereStandardisiert(positive, negative)
        val wJson = DoubleArray(MERKMALE) { st.w[it] / st.streuung[it] }
        var biasJson = st.b
        for (d in 0 until MERKMALE) biasJson -= st.mittel[d] * wJson[d]
        if (!wort.trim().any { it.isLetterOrDigit() }) fehler("Das Wort braucht mindestens einen Buchstaben oder eine Ziffer.")
        return EigenesWeckwortModell(wort.trim(), wJson, biasJson, SCHWELLE_START)
    }

    fun trainiereStandardisiert(positive: List<DoubleArray>, negative: List<DoubleArray>): StandardisiertesModell {
        if (positive.size < 2) fehler("Zum Trainieren braucht es mindestens 2 Aufnahmen des Weckworts, es sind ${positive.size}.")
        if (negative.isEmpty()) fehler("Zum Trainieren braucht es mindestens 1 Aufnahme ohne das Weckwort.")
        for (z in positive + negative) {
            if (z.size != MERKMALE) fehler("Merkmalszeile hat ${z.size} Werte, erwartet $MERKMALE.")
            if (!z.all { it.isFinite() }) fehler("Merkmalszeile enthält eine nicht endliche Zahl.")
        }
        val zeilen = positive + negative
        val n = zeilen.size
        val y = DoubleArray(n) { if (it < positive.size) 1.0 else 0.0 }
        val a = DoubleArray(n) { if (it < positive.size) 0.5 / positive.size else 0.5 / negative.size }

        val mu = DoubleArray(MERKMALE)
        for (i in 0 until n) for (d in 0 until MERKMALE) mu[d] += a[i] * zeilen[i][d]
        val s = DoubleArray(MERKMALE)
        for (i in 0 until n) for (d in 0 until MERKMALE) {
            val v = zeilen[i][d] - mu[d]
            s[d] += a[i] * v * v
        }
        for (d in 0 until MERKMALE) s[d] = max(sqrt(s[d]), 0.1)

        val x = Array(n) { i -> DoubleArray(MERKMALE) { d -> (zeilen[i][d] - mu[d]) / s[d] } }
        var summe = 0.0
        for (i in 0 until n) {
            var q = 0.0
            for (d in 0 until MERKMALE) q += x[i][d] * x[i][d]
            summe += a[i] * q
        }
        val eta = 1.0 / (0.25 * (summe + 1.0) + L2)

        var w = DoubleArray(MERKMALE)
        var b = 0.0
        val e = DoubleArray(n)
        for (schritt in 0 until SCHRITTE) {
            var summeE = 0.0
            for (i in 0 until n) {
                var z = b
                val xi = x[i]
                for (d in 0 until MERKMALE) z += xi[d] * w[d]
                e[i] = a[i] * (sigmoid(z) - y[i])
                summeE += e[i]
            }
            val neu = DoubleArray(MERKMALE)
            for (i in 0 until n) {
                val xi = x[i]
                val ei = e[i]
                for (d in 0 until MERKMALE) neu[d] += ei * xi[d]
            }
            for (d in 0 until MERKMALE) neu[d] = w[d] - eta * (neu[d] + L2 * w[d])
            w = neu
            b -= eta * summeE
        }
        return StandardisiertesModell(mu, s, w, b)
    }

    private fun sigmoid(z: Double): Double =
        if (z >= 0) 1.0 / (1.0 + exp(-z)) else exp(z).let { it / (1.0 + it) }

    // ---------- Aufnahmen aufbereiten ----------

    fun zentriere(audio: ShortArray): ShortArray {
        val n = audio.size
        if (n >= FENSTER) return audio.copyOfRange(n - FENSTER, n)
        val aus = ShortArray(FENSTER)
        System.arraycopy(audio, 0, aus, (FENSTER - n) / 2, n)
        return aus
    }

    private val VARIANTEN = listOf(
        doubleArrayOf(0.94, 0.8, 0.012),
        doubleArrayOf(1.06, 1.15, 0.02),
        doubleArrayOf(1.12, 0.65, 0.035),
        doubleArrayOf(1.0, 1.25, 0.008),
    )

    fun varianten(ruf: ShortArray, zufall: java.util.Random): List<ShortArray> {
        if (ruf.isEmpty()) fehler("Die Aufnahme ist leer.")
        val n = ruf.size
        val ergebnis = ArrayList<ShortArray>()
        ergebnis.add(zentriere(ruf))
        for (v in VARIANTEN) {
            val tempo = v[0]
            val laut = v[1]
            val rausch = v[2]
            val l = min(FENSTER, (n / tempo).roundToInt()).coerceAtLeast(1)
            val u = DoubleArray(l) { k ->
                val pos = if (l > 1) k.toDouble() * (n - 1) / (l - 1) else 0.0
                val i0 = min(floor(pos).toInt(), n - 1)
                val i1 = min(i0 + 1, n - 1)
                val f = pos - i0
                ruf[i0] * (1.0 - f) + ruf[i1] * f
            }
            var q = 0.0
            for (t in u) q += t * t
            val rms = sqrt(q / l)
            val out = DoubleArray(l) { k -> u[k] * laut + zufall.nextGaussian() * rms * rausch }
            val s = min((FENSTER - l) / 2, SCHRITT)
            val versatz = zufall.nextInt(2 * s + 1) - s
            val links = (FENSTER - l) / 2 + versatz
            val aus = ShortArray(FENSTER)
            for (k in 0 until l) {
                val r = Math.round(out[k]).coerceIn(-32768L, 32767L)
                aus[links + k] = r.toInt().toShort()
            }
            ergebnis.add(aus)
        }
        return ergebnis
    }

    fun hintergrundFenster(audio: ShortArray): List<ShortArray> {
        if (audio.size < MIN_HINTERGRUND || audio.all { it.toInt() == 0 }) return emptyList()
        val anzahl = (audio.size - FENSTER) / SCHRITT + 1
        return List(anzahl) { i -> audio.copyOfRange(i * SCHRITT, i * SCHRITT + FENSTER) }
    }

    // ---------- modell.json ----------

    fun alsJson(m: EigenesWeckwortModell): String {
        val sb = StringBuilder(m.gewichte.size * 24 + 512)
        sb.append("{\"version\":").append(m.version)
        sb.append(",\"pipeline\":").append(PIPELINE_JSON)
        sb.append(",\"wort\":")
        JsonLeser.schreibeText(sb, m.wort)
        sb.append(",\"gewichte\":[")
        for (i in m.gewichte.indices) {
            if (i > 0) sb.append(',')
            sb.append(m.gewichte[i].toString())
        }
        sb.append("],\"bias\":").append(m.bias.toString())
        sb.append(",\"schwelle\":").append(m.schwelle.toString()).append('}')
        return sb.toString()
    }

    fun ausJson(text: String): EigenesWeckwortModell {
        val wurzel = try {
            JsonLeser(text).lies()
        } catch (e: IllegalArgumentException) {
            fehler("modell.json ist kein gültiges JSON: ${e.message}")
        }
        if (wurzel !is Map<*, *>) fehler("modell.json: Es fehlt das Objekt auf oberster Ebene.")
        for (k in listOf("version", "pipeline", "wort", "gewichte", "bias", "schwelle"))
            if (!wurzel.containsKey(k)) fehler("modell.json: Der Schlüssel \"$k\" fehlt.")
        val version = zahl(wurzel["version"], "version")
        if (version != 1.0) fehler("modell.json: Version $version wird nicht unterstützt (erwartet 1).")
        if (wurzel["pipeline"] != PIPELINE) fehler("modell.json: Die Pipeline passt nicht zu dieser App.")
        val wort = wurzel["wort"] as? String ?: fehler("modell.json: \"wort\" muss ein Text sein.")
        if (!wort.trim().any { it.isLetterOrDigit() }) fehler("modell.json: Das Wort braucht mindestens einen Buchstaben oder eine Ziffer.")
        val liste = wurzel["gewichte"] as? List<*> ?: fehler("modell.json: \"gewichte\" muss eine Liste sein.")
        if (liste.size != MERKMALE) fehler("modell.json: ${liste.size} Gewichte, erwartet $MERKMALE.")
        val gewichte = DoubleArray(MERKMALE) { zahl(liste[it], "gewichte[$it]") }
        val bias = zahl(wurzel["bias"], "bias")
        val schwelle = zahl(wurzel["schwelle"], "schwelle")
        if (schwelle < 0.0 || schwelle > 1.0) fehler("modell.json: Die Schwelle muss zwischen 0 und 1 liegen.")
        return EigenesWeckwortModell(wort.trim(), gewichte, bias, schwelle)
    }

    private fun zahl(v: Any?, name: String): Double {
        if (v !is Double) fehler("modell.json: \"$name\" muss eine Zahl sein.")
        if (!v.isFinite()) fehler("modell.json: \"$name\" muss eine endliche Zahl sein.")
        return v
    }
}

/** Auswertung des eigenen Weckworts als Ersatz für den ONNX-Klassifizierer: Eingabe flach 16 x 96, Ausgabe ein Wert 0..1. */
class EigenerKlassifizierer(private val modell: EigenesWeckwortModell) : OnnxRechner {
    override fun lauf(eingabe: FloatArray, form: LongArray): FloatArray {
        require(eingabe.size == EigenesWeckwort.MERKMALE) { "Eigenes Weckwort: ${eingabe.size} Werte, erwartet ${EigenesWeckwort.MERKMALE}." }
        return floatArrayOf(EigenesWeckwort.wahrscheinlichkeit(modell, eingabe).toFloat())
    }

    /** Probe vor dem Umschalten: liefert die Auswertung auf einer Nullzeile einen endlichen Wert? */
    fun probe(): Boolean = lauf(FloatArray(EigenesWeckwort.MERKMALE), longArrayOf(1, 16, 96))[0].isFinite()
}

/** Welches Weckwort gilt? Der Schlüssel "eigen" gilt nur mit gespeichertem Pfad und Namen, sonst greift die feste Auswahl (Standard Alexa). */
object EigeneAuswahl {
    const val SCHLUESSEL = "eigen"

    sealed class Wahl {
        data class Fest(val wort: WeckwortAuswahl) : Wahl()
        data class Eigen(val pfad: String, val name: String) : Wahl()
    }

    fun waehle(schluessel: String?, pfad: String, name: String): Wahl =
        if (schluessel == SCHLUESSEL && pfad.isNotBlank() && name.trim().any { it.isLetterOrDigit() }) Wahl.Eigen(pfad, name.trim())
        else Wahl.Fest(WeckwortAuswahl.aus(schluessel))
}

/** Anrede-Filter für den eigenen Namen, gleich gebaut wie bei den festen Wörtern: vorn und hinten abschneiden. */
object EigenerName {
    private fun muster(name: String): String? {
        val woerter = name.trim().split(Regex("""\s+""")).filter { it.isNotEmpty() }
        return if (woerter.isEmpty()) null else woerter.joinToString("""[\s,]+""") { Regex.escape(it) }
    }

    fun ohnePraefix(satz: String, name: String): String {
        val m = muster(name) ?: return satz
        return satz.replaceFirst(Regex("""^\s*$m(?=$|[\s,.:!?])[\s,.:!?]*""", RegexOption.IGNORE_CASE), "")
    }

    fun ohneAnrede(satz: String, name: String): String {
        val m = muster(name) ?: return satz
        return ohnePraefix(satz, name).replaceFirst(Regex("""(?:^|[\s,.:!?]+)$m[\s,.:!?]*$""", RegexOption.IGNORE_CASE), "")
    }
}

/** Ablage-Pfade des eigenen Weckworts: <Basis>/<id>/modell.json. Rohaufnahmen werden nie gespeichert. */
object EigenesWeckwortPfade {
    const val ORDNER = "weckwort/eigen"
    const val DATEI = "modell.json"

    fun idGueltig(id: String): Boolean = id.isNotEmpty() && id.all { it.isLetterOrDigit() || it == '-' }

    fun datei(basis: java.io.File, id: String): java.io.File {
        require(idGueltig(id)) { "Ungültige Kennung für das eigene Weckwort." }
        return java.io.File(java.io.File(basis, id), DATEI)
    }

    /** Liegt der Pfad genau als <Basis>/<id>/modell.json in der Ablage? Nur dann darf die App ihn lesen oder löschen. */
    fun istEigenerPfad(basis: java.io.File, pfad: String): Boolean = try {
        val f = java.io.File(pfad).canonicalFile
        val ordner = f.parentFile
        f.name == DATEI && ordner != null && idGueltig(ordner.name) && ordner.parentFile == basis.canonicalFile
    } catch (e: java.io.IOException) {
        false
    }
}

/** Kleiner JSON-Leser (org.json läuft in Unit-Tests der App nicht verlässlich). Zahlen werden immer Double. */
internal class JsonLeser(private val s: String) {
    private var i = 0

    fun lies(): Any? {
        val v = wert()
        leer()
        if (i < s.length) bruch("Unerwartete Zeichen nach dem Ende")
        return v
    }

    private fun bruch(text: String): Nothing = throw IllegalArgumentException("$text (Position $i)")

    private fun leer() {
        while (i < s.length && s[i].isWhitespace()) i++
    }

    private fun wert(): Any? {
        leer()
        if (i >= s.length) bruch("Unerwartetes Ende")
        return when (val c = s[i]) {
            '{' -> objekt()
            '[' -> liste()
            '"' -> text()
            else -> when {
                s.startsWith("true", i) -> { i += 4; true }
                s.startsWith("false", i) -> { i += 5; false }
                s.startsWith("null", i) -> { i += 4; null }
                s.startsWith("NaN", i) -> { i += 3; Double.NaN }
                s.startsWith("Infinity", i) -> { i += 8; Double.POSITIVE_INFINITY }
                s.startsWith("-Infinity", i) -> { i += 9; Double.NEGATIVE_INFINITY }
                c == '-' || c.isDigit() -> zahl()
                else -> bruch("Unerwartetes Zeichen '$c'")
            }
        }
    }

    private fun zahl(): Double {
        val start = i
        while (i < s.length && (s[i].isDigit() || s[i] in "+-.eE")) i++
        return s.substring(start, i).toDoubleOrNull() ?: run { i = start; bruch("Ungültige Zahl") }
    }

    private fun text(): String {
        i++ // "
        val sb = StringBuilder()
        while (true) {
            if (i >= s.length) bruch("Text nicht beendet")
            val c = s[i++]
            when (c) {
                '"' -> return sb.toString()
                '\\' -> {
                    if (i >= s.length) bruch("Text nicht beendet")
                    when (val e = s[i++]) {
                        '"' -> sb.append('"')
                        '\\' -> sb.append('\\')
                        '/' -> sb.append('/')
                        'b' -> sb.append('\b')
                        'f' -> sb.append('\u000c')
                        'n' -> sb.append('\n')
                        'r' -> sb.append('\r')
                        't' -> sb.append('\t')
                        'u' -> {
                            if (i + 4 > s.length) bruch("Ungültiges \\u")
                            val code = s.substring(i, i + 4).toIntOrNull(16) ?: bruch("Ungültiges \\u")
                            sb.append(code.toChar())
                            i += 4
                        }
                        else -> bruch("Ungültiges Fluchtzeichen '$e'")
                    }
                }
                else -> sb.append(c)
            }
        }
    }

    private fun liste(): List<Any?> {
        i++ // [
        val l = ArrayList<Any?>()
        leer()
        if (i < s.length && s[i] == ']') { i++; return l }
        while (true) {
            l.add(wert())
            leer()
            if (i >= s.length) bruch("Liste nicht beendet")
            when (s[i++]) {
                ',' -> {}
                ']' -> return l
                else -> { i--; bruch("Komma oder ] erwartet") }
            }
        }
    }

    private fun objekt(): Map<String, Any?> {
        i++ // {
        val m = LinkedHashMap<String, Any?>()
        leer()
        if (i < s.length && s[i] == '}') { i++; return m }
        while (true) {
            leer()
            if (i >= s.length || s[i] != '"') bruch("Schlüssel in Anführungszeichen erwartet")
            val k = text()
            leer()
            if (i >= s.length || s[i] != ':') bruch(": erwartet")
            i++
            m[k] = wert()
            leer()
            if (i >= s.length) bruch("Objekt nicht beendet")
            when (s[i++]) {
                ',' -> {}
                '}' -> return m
                else -> { i--; bruch("Komma oder } erwartet") }
            }
        }
    }

    companion object {
        fun schreibeText(sb: StringBuilder, t: String) {
            sb.append('"')
            for (c in t) when {
                c == '"' -> sb.append("\\\"")
                c == '\\' -> sb.append("\\\\")
                c == '\n' -> sb.append("\\n")
                c == '\r' -> sb.append("\\r")
                c == '\t' -> sb.append("\\t")
                c < ' ' -> sb.append("\\u").append(String.format("%04x", c.code))
                else -> sb.append(c)
            }
            sb.append('"')
        }
    }
}
