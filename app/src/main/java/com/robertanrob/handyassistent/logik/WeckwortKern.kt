package com.robertanrob.handyassistent.logik

/** Ein ONNX-Modell als reine Funktion: flache Zahlen hinein, flache Zahlen heraus (die Form kennt der Aufrufer). */
fun interface OnnxRechner {
    fun lauf(eingabe: FloatArray, form: LongArray): FloatArray
}

/**
 * openWakeWord-Kette wie in der Python-Bibliothek (AudioFeatures + Model.predict): pro Block von 1280 Abtastwerten (80 ms, 16 kHz, Werte im
 * int16-Bereich) entstehen aus den letzten 1760 Werten 8 Mel-Spalten, aus den letzten 76 Spalten ein Einbettungsvektor (96) und aus den letzten
 * 16 Vektoren der Wert des Weckwort-Modells (0..1). Die ersten 5 Werte sind 0, wie in der Bibliothek.
 */
class WeckwortKette(private val mel: OnnxRechner, private val einbettung: OnnxRechner, private val weckwort: OnnxRechner) {
    companion object {
        const val BLOCK = 1280
        const val KONTEXT = 160 * 3
        const val MEL_BAENDER = 32
        const val MEL_FENSTER = 76
        const val EMB_LAENGE = 96
        const val EMB_FENSTER = 16
        const val EMB_MAX = 120
        const val MEL_MAX = 970
        const val VORLAUF = 5
    }

    private val roh = FloatArray(BLOCK + KONTEXT)
    private var rohAnzahl = 0
    private val melSpalten = ArrayDeque<FloatArray>()
    private val vektoren = ArrayDeque<FloatArray>()
    private var aufrufe = 0

    init { zuruecksetzen() }

    fun zuruecksetzen() {
        rohAnzahl = 0; aufrufe = 0
        melSpalten.clear(); vektoren.clear()
        repeat(MEL_FENSTER) { melSpalten.addLast(FloatArray(MEL_BAENDER) { 1f }) }
        repeat(EMB_FENSTER) { vektoren.addLast(FloatArray(EMB_LAENGE)) }
    }

    /** Letzter Einbettungsvektor (fuer den Vergleich mit dem Python-Vorbild im Test). */
    fun letzteEinbettung(): FloatArray = vektoren.last().copyOf()

    /** Ein Block mit genau [BLOCK] Werten; Rueckgabe: Wert des Weckwort-Modells (0 in den ersten Aufrufen). */
    fun block(pcm: ShortArray): Float {
        require(pcm.size == BLOCK) { "Block muss $BLOCK Werte haben" }
        // Rohpuffer: die letzten BLOCK+KONTEXT Werte
        if (rohAnzahl > 0) System.arraycopy(roh, BLOCK, roh, 0, KONTEXT)
        for (i in 0 until BLOCK) roh[KONTEXT + i] = pcm[i].toFloat()
        val verfuegbar = if (rohAnzahl == 0) BLOCK + KONTEXT else BLOCK + KONTEXT
        if (rohAnzahl == 0) { for (i in 0 until KONTEXT) roh[i] = 0f }
        rohAnzahl += BLOCK

        val m = mel.lauf(roh.copyOf(verfuegbar), longArrayOf(1, verfuegbar.toLong()))
        val spalten = m.size / MEL_BAENDER
        for (s in 0 until spalten) {
            val z = FloatArray(MEL_BAENDER) { b -> m[s * MEL_BAENDER + b] / 10f + 2f }
            melSpalten.addLast(z)
        }
        while (melSpalten.size > MEL_MAX) melSpalten.removeFirst()

        val fenster = FloatArray(MEL_FENSTER * MEL_BAENDER)
        val start = melSpalten.size - MEL_FENSTER
        for (i in 0 until MEL_FENSTER) System.arraycopy(melSpalten[start + i], 0, fenster, i * MEL_BAENDER, MEL_BAENDER)
        val e = einbettung.lauf(fenster, longArrayOf(1, MEL_FENSTER.toLong(), MEL_BAENDER.toLong(), 1))
        vektoren.addLast(e.copyOf(EMB_LAENGE))
        while (vektoren.size > EMB_MAX) vektoren.removeFirst()

        val eingabe = FloatArray(EMB_FENSTER * EMB_LAENGE)
        val v0 = vektoren.size - EMB_FENSTER
        for (i in 0 until EMB_FENSTER) System.arraycopy(vektoren[v0 + i], 0, eingabe, i * EMB_LAENGE, EMB_LAENGE)
        val w = weckwort.lauf(eingabe, longArrayOf(1, EMB_FENSTER.toLong(), EMB_LAENGE.toLong()))
        aufrufe++
        return if (aufrufe <= VORLAUF) 0f else (w.firstOrNull() ?: 0f)
    }
}

/**
 * Entscheidung ueber das Weckwort: drei Bloecke in Folge ueber der Schwelle, danach 2 s Sperre.
 * Waehrend die Assistenz spricht, gilt die Schwelle minus 0,05 (nie unter 0,20), damit die eigene Stimme nicht so leicht ausloest.
 * [untergrenze] ist ein Boden fuer die Schwelle (eigenes Weckwort: die im Modell gespeicherte Schwelle); die Empfindlichkeit kann sie nur anheben.
 */
class WeckwortEntscheider(ruhe: Float = VORGABE) {
    companion object {
        const val VORGABE = 0.50f
        const val MIN = 0.20f
        const val MAX = 0.90f
        const val SPRECH_ABZUG = 0.05f
        const val ENTPRELLUNG = 3
        const val SPERRE_MS = 2000L

        fun begrenze(w: Float): Float = Math.round(w.coerceIn(MIN, MAX) * 100f) / 100f
        fun sprechSchwelle(ruhe: Float): Float = Math.round(maxOf(MIN, ruhe - SPRECH_ABZUG) * 100f) / 100f
        /** Empfindlichkeit in Prozent: (1 - Schwelle) * 100. */
        fun prozent(schwelle: Float): Int = Math.round((1f - schwelle) * 100f)
    }

    var ruhe: Float = begrenze(ruhe)
    /** Boden fuer die Schwelle, 0 = keiner. Gilt auch waehrend die Assistenz spricht. */
    @Volatile var untergrenze: Float = 0f
    private var folge = 0
    private var letzterTreffer = Long.MIN_VALUE / 2

    fun schwelle(spricht: Boolean): Float = maxOf(untergrenze, if (spricht) sprechSchwelle(ruhe) else ruhe)

    fun zuruecksetzen() { folge = 0 }

    /** true = Weckwort erkannt. */
    fun pruefe(wert: Float, jetztMs: Long, spricht: Boolean): Boolean {
        if (wert < schwelle(spricht)) { folge = 0; return false }
        folge++
        if (folge < ENTPRELLUNG) return false
        if (jetztMs - letzterTreffer < SPERRE_MS) return false
        letzterTreffer = jetztMs
        folge = 0
        return true
    }
}
