package com.robertanrob.handyassistent.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.robertanrob.handyassistent.android.Assistent

/**
 * Anruf-Fenster (wie am PC): ein Anruf klingelt oder laeuft, die ganze Seite gehoert dem Anruf.
 * Grosse Knoepfe Annehmen und Auflegen teilen sich die Hoehe; ueber anderen Apps zeigt es die Vollbild-Meldung des Dienstes.
 */
@Composable
fun AnrufAnsicht(a: Assistent) {
    val klingelt = a.sipKlingelt || a.simKlingelt
    val wer = a.anrufName.ifBlank { if (klingelt) "Unbekannte Nummer" else "Anruf" }
    val status = if (klingelt) "Eingehender Anruf" else "Anruf läuft"
    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Text(
            status + ": " + wer, color = HaFarbe.Text, fontSize = 30.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center,
            modifier = Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite }
        )
        if (klingelt) HaKachel(
            titel = "Annehmen", symbol = "📞", farbe = KachelFarbe.Sprechen,
            beschreibung = "Annehmen. Nimmt den eingehenden Anruf an.", modifier = Modifier.fillMaxWidth().weight(1f),
            unterzeile = "Anruf annehmen", titelGroesse = 40, onClick = { a.anrufAnnehmen() }
        )
        HaKachel(
            titel = if (klingelt) "Ablehnen" else "Auflegen", symbol = "📵", farbe = KachelFarbe.Rose,
            beschreibung = if (klingelt) "Ablehnen. Weist den eingehenden Anruf ab." else "Auflegen. Beendet den Anruf.",
            modifier = Modifier.fillMaxWidth().weight(1f),
            unterzeile = if (klingelt) "Anruf abweisen" else "Anruf beenden", titelGroesse = 40, onClick = { a.auflegen() }
        )
    }
}
