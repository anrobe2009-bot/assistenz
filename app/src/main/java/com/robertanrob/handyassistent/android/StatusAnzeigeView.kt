package com.robertanrob.handyassistent.android

import android.content.Context
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Shader
import android.os.SystemClock
import android.view.View
import com.robertanrob.handyassistent.logik.Pegel
import com.robertanrob.handyassistent.logik.Pegelglaettung
import com.robertanrob.handyassistent.logik.Rahmenbild
import com.robertanrob.handyassistent.logik.Rahmenphase
import com.robertanrob.handyassistent.logik.Wellenform
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * Zeichnet Rahmen (16 dp) und die grosse Sprachwelle (ein Viertel der Hoehe, volle Breite, weicher Auslauf).
 * Die Welle laeuft mit etwa 30 Bildern pro Sekunde und nur, solange sie sichtbar ist. Beruehrungen gehen durch.
 */
internal class StatusAnzeigeView(context: Context) : View(context) {
    private var bild: Rahmenbild? = null
    private val glatt = Pegelglaettung()
    private val start = SystemClock.elapsedRealtime()
    private val pfad = Path()
    private val rahmenStift = Paint().apply { style = Paint.Style.STROKE }
    private val flaeche = Paint().apply { style = Paint.Style.FILL; isAntiAlias = true }
    private val kontur = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeJoin = Paint.Join.ROUND
    }
    private val linie = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val verlaufPositionen = FloatArray(41) { it / 40f }
    private val halbhoehen = FloatArray(65)
    private var verlaufBreite = 0f
    private var verlaufFarbe = 0
    private val takt = object : Runnable {
        override fun run() {
            if (bild?.welle != true || bild?.animiert != true || !isAttachedToWindow) return
            invalidate()
            postDelayed(this, FRAME_MS)
        }
    }

    init {
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
        isClickable = false
        isFocusable = false
    }

    fun zeigen(neu: Rahmenbild) {
        val war = bild
        bild = neu
        if (war?.phase != neu.phase) Pegel.ausgang = -1f
        removeCallbacks(takt)
        invalidate()
        if (neu.welle && neu.animiert && isAttachedToWindow) post(takt)
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        if (bild?.welle == true && bild?.animiert == true) post(takt)
    }

    override fun onDetachedFromWindow() {
        removeCallbacks(takt)
        super.onDetachedFromWindow()
    }

    private fun ziel(b: Rahmenbild, t: Float): Float = when (b.phase) {
        Rahmenphase.HOERT -> Wellenform.ausschlag(if (Pegel.simuliert) Wellenform.ersatz(t) else Pegel.eingang)
        Rahmenphase.DENKT -> Wellenform.denken(t)
        else -> Wellenform.ausschlag(
            if (Pegel.simuliert) Wellenform.ersatz(t) else Pegel.ausgang.takeIf { it >= 0f } ?: Wellenform.ersatz(t)
        )
    }

    override fun onDraw(canvas: Canvas) {
        val b = bild ?: return
        val dichte = resources.displayMetrics.density
        val w = width.toFloat()
        val h = height.toFloat()
        if (b.welle) zeichneWelle(canvas, b, w, h, dichte)
        if (b.rahmen) {
            val breite = Rahmenphase.BREITE_DP * dichte
            rahmenStift.color = b.farbe
            rahmenStift.strokeWidth = breite
            val halb = breite / 2
            canvas.drawRect(halb, halb, w - halb, h - halb, rahmenStift)
        }
    }

    private fun zeichneWelle(canvas: Canvas, b: Rahmenbild, w: Float, h: Float, dichte: Float) {
        if (w <= 0f || h <= 0f) return
        if (w != verlaufBreite || b.farbe != verlaufFarbe) {
            flaeche.shader = randverlauf(w, b.farbe)
            kontur.shader = randverlauf(w, 0xCC000000.toInt())
            linie.shader = randverlauf(w, 0xFFFFFFFF.toInt())
            verlaufBreite = w
            verlaufFarbe = b.farbe
        }

        val band = h * Wellenform.BAND_ANTEIL
        val mitte = h / 2
        val t = (SystemClock.elapsedRealtime() - start) / 1000f
        val a = if (b.animiert) glatt.schritt(ziel(b, t)) else 0f
        val max = band / 2 * 0.95f
        val schritte = halbhoehen.lastIndex
        for (i in halbhoehen.indices) {
            val x = i / schritte.toFloat()
            val huelle = Wellenform.randhuelle(x)
            halbhoehen[i] = if (b.animiert) {
                max * abs(Wellenform.hoehe(x, t, a) + a * 0.12f * huelle)
            } else {
                band * 0.3f * huelle
            }
        }
        pfad.rewind()
        pfad.moveTo(0f, mitte)
        for (i in 1..schritte) {
            pfad.lineTo(i / schritte.toFloat() * w, mitte - halbhoehen[i])
        }
        for (i in schritte - 1 downTo 0) {
            pfad.lineTo(i / schritte.toFloat() * w, mitte + halbhoehen[i])
        }
        pfad.close()
        kontur.strokeWidth = 2f * dichte
        canvas.drawPath(pfad, kontur)
        canvas.drawPath(pfad, flaeche)
        if (b.animiert) {
            linie.strokeWidth = 2f * dichte
            canvas.drawLine(0f, mitte, w, mitte, linie)
        }
    }

    private fun randverlauf(breite: Float, farbe: Int): LinearGradient {
        val farben = IntArray(verlaufPositionen.size) { i ->
            val alpha = ((farbe ushr 24) * Wellenform.randhuelle(verlaufPositionen[i])).roundToInt()
            (farbe and 0x00FFFFFF) or (alpha shl 24)
        }
        return LinearGradient(0f, 0f, breite, 0f, farben, verlaufPositionen, Shader.TileMode.CLAMP)
    }

    private companion object { const val FRAME_MS = 33L }
}
