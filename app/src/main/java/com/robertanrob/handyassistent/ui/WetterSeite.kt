package com.robertanrob.handyassistent.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.robertanrob.handyassistent.android.Assistent
import com.robertanrob.handyassistent.logik.WetterKern

private val KALT = Color(0xFF1F5FBF)
private val WARM = Color(0xFFD9411E)
private val REGEN = Color(0xFF1E7BDC)
private val SONNE = Color(0xFFF2B600)
private val WOLKE = Color(0xFF6B7683)
private val WOLKE_DUNKEL = Color(0xFF3F4752)

/** Zwischen Kalt und Warm, anteil 0 bis 1. */
internal fun mischfarbe(anteil: Float): Color {
    val a = anteil.coerceIn(0f, 1f)
    return Color(KALT.red + (WARM.red - KALT.red) * a, KALT.green + (WARM.green - KALT.green) * a, KALT.blue + (WARM.blue - KALT.blue) * a, 1f)
}

private fun DrawScope.wolke(farbe: Color, oben: Float = 0.30f) {
    val b = size.width; val h = size.height
    drawCircle(farbe, radius = b * 0.20f, center = Offset(b * 0.34f, h * (oben + 0.22f)))
    drawCircle(farbe, radius = b * 0.26f, center = Offset(b * 0.56f, h * (oben + 0.14f)))
    drawCircle(farbe, radius = b * 0.18f, center = Offset(b * 0.76f, h * (oben + 0.24f)))
    drawRoundRect(farbe, Offset(b * 0.14f, h * (oben + 0.20f)), Size(b * 0.72f, h * 0.22f), CornerRadius(h * 0.11f))
}

/** Das Wettersymbol als Form: Die Form unterscheidet, nie nur die Farbe. */
internal fun DrawScope.symbol(form: String) {
    val b = size.width; val h = size.height
    val strich = Stroke(width = b * 0.07f, cap = StrokeCap.Round)
    when (form) {
        "sonne" -> {
            drawCircle(SONNE, radius = b * 0.20f, center = center)
            for (i in 0 until 8) {
                val w = Math.toRadians(i * 45.0)
                val von = Offset(center.x + (b * 0.30f * Math.cos(w)).toFloat(), center.y + (b * 0.30f * Math.sin(w)).toFloat())
                val bis = Offset(center.x + (b * 0.43f * Math.cos(w)).toFloat(), center.y + (b * 0.43f * Math.sin(w)).toFloat())
                drawLine(SONNE, von, bis, strokeWidth = b * 0.07f, cap = StrokeCap.Round)
            }
        }
        "teils" -> {
            drawCircle(SONNE, radius = b * 0.17f, center = Offset(b * 0.34f, h * 0.30f))
            wolke(WOLKE, oben = 0.36f)
        }
        "wolken" -> wolke(WOLKE)
        "regen" -> {
            wolke(WOLKE_DUNKEL, oben = 0.12f)
            for (i in 0 until 3) {
                val x = b * (0.30f + 0.20f * i)
                drawLine(REGEN, Offset(x, h * 0.66f), Offset(x - b * 0.07f, h * 0.88f), strokeWidth = b * 0.07f, cap = StrokeCap.Round)
            }
        }
        "schnee" -> {
            wolke(WOLKE, oben = 0.12f)
            for (i in 0 until 3) {
                val c = Offset(b * (0.30f + 0.20f * i), h * (if (i == 1) 0.84f else 0.74f))
                drawCircle(Color.White, radius = b * 0.065f, center = c)
                drawCircle(KALT, radius = b * 0.065f, center = c, style = Stroke(width = b * 0.025f))
            }
        }
        "gewitter" -> {
            wolke(WOLKE_DUNKEL, oben = 0.10f)
            val p = Path().apply {
                moveTo(b * 0.55f, h * 0.58f); lineTo(b * 0.40f, h * 0.78f); lineTo(b * 0.52f, h * 0.78f)
                lineTo(b * 0.44f, h * 0.96f); lineTo(b * 0.68f, h * 0.70f); lineTo(b * 0.54f, h * 0.70f); close()
            }
            drawPath(p, SONNE)
        }
        "nebel" -> for (i in 0 until 3) {
            val y = h * (0.32f + 0.18f * i)
            drawLine(WOLKE, Offset(b * (if (i == 1) 0.22f else 0.14f), y), Offset(b * (if (i == 1) 0.88f else 0.80f), y), strokeWidth = b * 0.08f, cap = StrokeCap.Round)
        }
        else -> wolke(WOLKE)
    }
}

/**
 * Wochen-Schaubild wie am PC (assi_wetterschaubild.py): bis 14 Tage, je Tag eine Zeile mit Wochentag, Wettersymbol, einem Balken von Tief
 * bis Hoch (kalt blau, warm rot) und der Regenwahrscheinlichkeit. Grosse Formen und Farben, Zeilen im Raster nach Anteilen, jede Zeile mit Sprechtext.
 */
@Composable
fun WetterSeite(a: Assistent, anzeige: Assistent.WetterAnzeige) {
    BackHandler { a.wetterSchliessen() }
    val tage = anzeige.tage
    val alle = tage.flatMap { listOfNotNull(it.hoch, it.tief) }
    val gmin = alle.minOrNull() ?: 0
    val spanne = ((alle.maxOrNull() ?: 1) - gmin).coerceAtLeast(1)
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        HaKnopf("Schließen", "Wetteranzeige schließen", KachelFarbe.Rose, Modifier.fillMaxWidth()) { a.wetterSchliessen() }
        Text(
            "Wetter für die nächsten ${tage.size} Tage" + if (anzeige.ort.isNotBlank()) " in ${anzeige.ort}" else "",
            color = HaFarbe.Text, fontSize = 26.sp, fontWeight = FontWeight.Bold, modifier = Modifier.semantics { heading() }
        )
        tage.forEach { t ->
            Row(
                Modifier.fillMaxWidth().haKarte(Color.White).padding(horizontal = 12.dp, vertical = 8.dp)
                    .semantics(mergeDescendants = true) { contentDescription = WetterKern.tagSagen(t) },
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Column(Modifier.weight(0.20f), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(t.kurz, color = HaFarbe.Text, fontSize = 24.sp, fontWeight = FontWeight.Bold)
                    Text(WetterKern.datumKurz(t.datum), color = HaFarbe.TextLeise, fontSize = 14.sp, textAlign = TextAlign.Center)
                }
                Canvas(Modifier.weight(0.16f).aspectRatio(1f)) { symbol(WetterKern.form(t.code, t.regen)) }
                Column(Modifier.weight(0.38f), horizontalAlignment = Alignment.CenterHorizontally) {
                    val hoch = t.hoch; val tief = t.tief
                    if (hoch != null && tief != null) {
                        Text("$hoch°", color = mischfarbe((hoch - gmin) / spanne.toFloat()), fontSize = 22.sp, fontWeight = FontWeight.Bold)
                        Canvas(Modifier.fillMaxWidth().heightIn(min = 36.dp)) {
                            val an = ((hoch - gmin) / spanne.toFloat()); val un = ((tief - gmin) / spanne.toFloat())
                            val breite = size.width * 0.9f
                            val x0 = size.width * 0.05f + breite * un
                            val x1 = size.width * 0.05f + breite * an.coerceAtLeast(un + 0.04f)
                            drawRoundRect(Color(0x22000000), Offset(size.width * 0.05f, size.height * 0.30f), Size(breite, size.height * 0.4f), CornerRadius(size.height * 0.2f))
                            drawRoundRect(
                                Brush.horizontalGradient(listOf(mischfarbe(un), mischfarbe(an)), startX = x0, endX = x1),
                                Offset(x0, size.height * 0.2f), Size(x1 - x0, size.height * 0.6f), CornerRadius(size.height * 0.3f)
                            )
                        }
                        Text("$tief°", color = mischfarbe((tief - gmin) / spanne.toFloat()), fontSize = 22.sp, fontWeight = FontWeight.Bold)
                    } else Text("–", color = HaFarbe.TextLeise, fontSize = 22.sp)
                }
                Column(Modifier.weight(0.26f), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("${t.regen} %", color = REGEN, fontSize = 20.sp, fontWeight = FontWeight.Bold)
                    Canvas(Modifier.fillMaxWidth().heightIn(min = 18.dp)) {
                        drawRoundRect(Color(0x22000000), Offset.Zero, size, CornerRadius(size.height / 2))
                        drawRoundRect(REGEN, Offset.Zero, Size(size.width * (t.regen / 100f).coerceIn(0.04f, 1f), size.height), CornerRadius(size.height / 2))
                    }
                }
            }
        }
        HaKnopf("Schließen", "Wetteranzeige schließen", KachelFarbe.Rose, Modifier.fillMaxWidth()) { a.wetterSchliessen() }
        Box(Modifier.fillMaxWidth().heightIn(min = 8.dp))
    }
}
