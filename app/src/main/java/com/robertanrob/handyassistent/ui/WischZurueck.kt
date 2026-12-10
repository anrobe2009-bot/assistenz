package com.robertanrob.handyassistent.ui

import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import com.robertanrob.handyassistent.logik.WischErkennung

/**
 * Wisch von links nach rechts löst [onZurueck] aus (für den Betrieb ohne TalkBack). Nur wenn [aktiv].
 * Die Bewegung wird über die ganze Geste addiert und in dp umgerechnet. Bewegungen, die ein Kind schon verbraucht hat
 * (zum Beispiel senkrechtes Scrollen), kommen hier nicht an. Nicht auf Seiten mit Reglern oder waagerecht scrollenden Elementen verwenden.
 */
fun Modifier.wischZurueck(aktiv: Boolean, onZurueck: () -> Unit): Modifier = composed {
    val aktuell = rememberUpdatedState(onZurueck)
    val dichte = LocalDensity.current.density
    if (!aktiv) Modifier
    else Modifier.pointerInput(dichte) {
        var dx = 0f
        var dy = 0f
        detectDragGestures(
            onDragStart = { dx = 0f; dy = 0f },
            onDragEnd = { if (WischErkennung.istZurueckWisch(dx / dichte, dy / dichte)) aktuell.value() },
            onDragCancel = { dx = 0f; dy = 0f },
            onDrag = { _, weg -> dx += weg.x; dy += weg.y }
        )
    }
}
