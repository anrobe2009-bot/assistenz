package com.robertanrob.handyassistent.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Farben der Kacheln (wie HAUSGEMACHT HGSignal / HGKachelFarbe). */
class KachelFarbe(val flaeche: Color, val schrift: Color) {
    companion object {
        val Sprechen = KachelFarbe(Color(0xFF9FEFC7), Color(0xFF125433))
        val SprechenAktiv = KachelFarbe(Color(0xFF4DCB8C), Color(0xFF0B3321))
        val Weiss = KachelFarbe(Color.White, Color(0xFF171614))
        val Himmel = KachelFarbe(Color(0xFFEBF2F9), Color(0xFF16365A))
        val Sand = KachelFarbe(Color(0xFFF9F6EB), Color(0xFF5A4816))
        val Rose = KachelFarbe(Color(0xFFF9EBED), Color(0xFF5A161F))
        val Nebel = KachelFarbe(Color(0xFFF1F2F4), Color(0xFF303541))
    }
}

object HaFarbe {
    val Seitengrund = Color(0xFFE5E1D8)
    val Text = Color(0xFF171614)
    val TextLeise = Color(0xFF4A4642)
}

private const val ECKE_DP = 20f

private fun DrawScope.zeichneSchatten() {
    val argb = android.graphics.Color.argb(26, 120, 90, 40)
    drawContext.canvas.nativeCanvas.apply {
        val paint = android.graphics.Paint().apply {
            isAntiAlias = true
            color = argb
            maskFilter = android.graphics.BlurMaskFilter(10.dp.toPx(), android.graphics.BlurMaskFilter.Blur.NORMAL)
        }
        val rr = android.graphics.RectF(0f, 2.dp.toPx(), size.width, size.height + 2.dp.toPx())
        drawRoundRect(rr, ECKE_DP.dp.toPx(), ECKE_DP.dp.toPx(), paint)
    }
}

private fun DrawScope.zeichneFlaeche(flaeche: Color) {
    val cr = CornerRadius(ECKE_DP.dp.toPx())
    drawRoundRect(color = flaeche, cornerRadius = cr)
    val rand = Color(flaeche.red * 0.55f, flaeche.green * 0.55f, flaeche.blue * 0.55f, 1f)
    drawRoundRect(color = rand, cornerRadius = cr, style = Stroke(width = 1.5.dp.toPx()))
}

/** Flache Bento-Kachel: weicher Schatten, Eckradius 20, Rand 55 % dunkler als die Flaeche. */
fun Modifier.haKarte(flaeche: Color): Modifier = this
    .drawBehind { zeichneSchatten() }
    .clip(RoundedCornerShape(ECKE_DP.dp))
    .drawBehind { zeichneFlaeche(flaeche) }

/**
 * Grosse antippbare Kachel. Der Text bricht um und waechst mit der Schriftgroesse, nichts wird abgeschnitten;
 * die Mindesthoehe kommt vom Aufrufer (Bruchteil der Bildschirmhoehe). [beschreibung] ist der Name fuer Sprachausgabe.
 */
@Composable
fun HaKachel(
    titel: String,
    symbol: String,
    farbe: KachelFarbe,
    beschreibung: String,
    modifier: Modifier = Modifier,
    unterzeile: String = "",
    titelGroesse: Int = 24,
    onClick: () -> Unit
) {
    val messer = rememberTextMeasurer()
    Box(
        modifier = modifier
            .haKarte(farbe.flaeche)
            .drawBehind {
                // Wasserzeichen: Symbol gross und blass, oben rechts, rein dekorativ
                val stil = TextStyle(fontSize = (size.height * 0.5f).coerceAtMost(size.width * 0.35f).toSp(), color = farbe.schrift.copy(alpha = 0.10f))
                val r = messer.measure(symbol, stil)
                val rand = 8.dp.toPx()
                drawText(r, topLeft = Offset(size.width - rand - r.size.width, rand))
            }
            .clickable(role = Role.Button, onClick = onClick)
            .semantics(mergeDescendants = true) { contentDescription = beschreibung }
            .defaultMinSize(minHeight = 56.dp)
    ) {
        Column(
            modifier = Modifier.align(Alignment.Center).padding(horizontal = 16.dp, vertical = 16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center
        ) {
            Text(titel, color = farbe.schrift, fontSize = titelGroesse.sp, fontWeight = FontWeight.SemiBold, textAlign = TextAlign.Center)
            if (unterzeile.isNotBlank()) {
                Text(unterzeile, color = farbe.schrift.copy(alpha = 0.85f), fontSize = 16.sp, textAlign = TextAlign.Center,
                    modifier = Modifier.padding(top = 4.dp))
            }
        }
    }
}

/** Kleinere Schaltflaeche im gleichen Stil (Speichern, Entfernen, Freigeben ...). */
@Composable
fun HaKnopf(text: String, beschreibung: String, farbe: KachelFarbe = KachelFarbe.Weiss, modifier: Modifier = Modifier, onClick: () -> Unit) {
    HaKachel(titel = text, symbol = "", farbe = farbe, beschreibung = beschreibung, modifier = modifier, titelGroesse = 18, onClick = onClick)
}

/** Hilfsfunktion: Hintergrund der Seite. */
fun Modifier.haSeite(): Modifier = this.background(HaFarbe.Seitengrund)
