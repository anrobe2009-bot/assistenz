package com.robertanrob.handyassistent.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.robertanrob.handyassistent.android.Assistent
import com.robertanrob.handyassistent.logik.TimerAnzeige
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

private val FARBEN = listOf(Color(0xFFFFD24D), Color(0xFF7FD4FF), Color(0xFFA8E05F), Color(0xFFFF9D5C), Color(0xFFD9A8FF))
private val HINTERGRUND = Color(0xFF16222E)

private fun DrawScope.formZeichnen(index: Int, farbe: Color) {
    val b = size.width; val h = size.height
    when (index) {
        0 -> drawCircle(farbe, radius = b * 0.46f, center = center)
        1 -> drawRect(farbe, Offset(b * 0.06f, h * 0.06f), Size(b * 0.88f, h * 0.88f))
        2 -> drawPath(Path().apply { moveTo(b / 2, 0f); lineTo(b, h / 2); lineTo(b / 2, h); lineTo(0f, h / 2); close() }, farbe)
        3 -> drawPath(Path().apply { moveTo(b / 2, h * 0.04f); lineTo(b * 0.98f, h * 0.94f); lineTo(b * 0.02f, h * 0.94f); close() }, farbe)
        else -> drawPath(Path().apply {
            for (i in 0 until 6) {
                val w = Math.toRadians(60.0 * i - 90.0)
                val x = center.x + (b * 0.48f * Math.cos(w)).toFloat(); val y = center.y + (h * 0.48f * Math.sin(w)).toFloat()
                if (i == 0) moveTo(x, y) else lineTo(x, y)
            }
            close()
        }, farbe)
    }
}

/**
 * Schwebende Timer-Anzeige wie am PC (assi_timerbild.py): Minuten und Sekunden laufen mit, der Ring leert sich, jeder Timer hat Nummer, Form und Farbe.
 * Sie laesst sich per Wischen verschieben, mit Knoepfen verkleinern und vergroessern und schliessen, OHNE dass ein Timer endet.
 * Fuer TalkBack gibt es Bedienaktionen zum Verschieben und Beschreibung mit Restzeit.
 */
@Composable
fun TimerAnzeigeUi(a: Assistent) {
    val timer = a.timerListe
    if (timer.isEmpty() || !a.timerAnzeigeOffen) return
    var groesse by remember { mutableFloatStateOf(1f) }
    var ax by remember { mutableFloatStateOf(0.5f) }
    var ay by remember { mutableFloatStateOf(0.18f) }
    var jetzt by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var karte by remember { mutableStateOf(androidx.compose.ui.unit.IntSize.Zero) }
    LaunchedEffect(timer) {
        while (true) { jetzt = System.currentTimeMillis(); delay(250) }
    }
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val breitePx = with(LocalDensity.current) { maxWidth.toPx() }
        val hoehePx = with(LocalDensity.current) { maxHeight.toPx() }
        val freiX = (breitePx - karte.width).coerceAtLeast(0f)
        val freiY = (hoehePx - karte.height).coerceAtLeast(0f)
        val beschreibung = timer.mapIndexed { i, t -> "Timer ${i + 1}: noch ${TimerAnzeige.restSagen((t.zeitMs - jetzt) / 1000)}" }.joinToString(". ")
        Column(
            Modifier
                .offset { IntOffset((ax * freiX).roundToInt(), (ay * freiY).roundToInt()) }
                .fillMaxWidth((0.5f * groesse).coerceAtMost(1f))
                .onSizeChanged { karte = it }
                .haKarte(HINTERGRUND)
                .pointerInput(freiX, freiY) {
                    detectDragGestures { change, drag ->
                        change.consume()
                        ax = TimerAnzeige.ziehen(ax, drag.x, freiX); ay = TimerAnzeige.ziehen(ay, drag.y, freiY)
                    }
                }
                .semantics {
                    contentDescription = "Timer-Anzeige. $beschreibung"
                    customActions = listOf(
                        CustomAccessibilityAction("Nach links") { ax = TimerAnzeige.lage(ax, -TimerAnzeige.LAGE_SCHRITT); true },
                        CustomAccessibilityAction("Nach rechts") { ax = TimerAnzeige.lage(ax, TimerAnzeige.LAGE_SCHRITT); true },
                        CustomAccessibilityAction("Nach oben") { ay = TimerAnzeige.lage(ay, -TimerAnzeige.LAGE_SCHRITT); true },
                        CustomAccessibilityAction("Nach unten") { ay = TimerAnzeige.lage(ay, TimerAnzeige.LAGE_SCHRITT); true }
                    )
                }
                .padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            timer.forEachIndexed { i, t ->
                val rest = ((t.zeitMs - jetzt) / 1000).coerceAtLeast(0)
                val nummer = i + 1
                val farbe = FARBEN[TimerAnzeige.farbIndex(nummer)]
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Box(Modifier.weight(0.28f).aspectRatio(1f), contentAlignment = Alignment.Center) {
                        Canvas(Modifier.fillMaxSize()) {
                            formZeichnen(TimerAnzeige.farbIndex(nummer), farbe)
                            // Der Ring leert sich, waehrend die Zeit ablaeuft.
                            val anteil = TimerAnzeige.ring(rest, if (t.gesamtSek > 0) t.gesamtSek else rest)
                            drawArc(Color(0xCC16222E), -90f, 360f * anteil, false, Offset(size.width * 0.18f, size.height * 0.18f),
                                Size(size.width * 0.64f, size.height * 0.64f), style = Stroke(width = size.width * 0.07f, cap = StrokeCap.Butt))
                        }
                        Text("$nummer", color = Color(0xFF16222E), fontSize = (22 * groesse).sp, fontWeight = FontWeight.Bold)
                    }
                    Column(Modifier.weight(0.72f)) {
                        Text(TimerAnzeige.zeittext(rest), color = Color.White, fontSize = (34 * groesse).sp, fontWeight = FontWeight.Bold)
                        if (t.name.isNotBlank()) Text(t.name, color = Color(0xFF9FB0C0), fontSize = (14 * groesse).sp)
                    }
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                HaKnopf("−", "Timer-Anzeige verkleinern", KachelFarbe.Nebel, Modifier.weight(1f)) { groesse = TimerAnzeige.kleiner(groesse) }
                HaKnopf("+", "Timer-Anzeige vergrößern", KachelFarbe.Nebel, Modifier.weight(1f)) { groesse = TimerAnzeige.groesser(groesse) }
                HaKnopf("Zu", "Timer-Anzeige schließen. Die Timer laufen weiter.", KachelFarbe.Rose, Modifier.weight(1.4f)) { a.timerAnzeigeSetzen(false) }
            }
        }
    }
}
