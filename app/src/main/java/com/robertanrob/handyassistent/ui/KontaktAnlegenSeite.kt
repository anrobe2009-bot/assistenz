package com.robertanrob.handyassistent.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.robertanrob.handyassistent.android.Assistent
import com.robertanrob.handyassistent.logik.KontaktAnzeige
import com.robertanrob.handyassistent.logik.KontaktAnzeigeLogik
import com.robertanrob.handyassistent.logik.Telefonnummer

/**
 * Große Anzeige für den Sprachdialog "Neuer Kontakt". Sie ist nur ein zusätzlicher Weg: der Dialog läuft weiter komplett
 * per Sprache. Die Seite öffnet nie das Mikrofon und hat bewusst keine Live-Region, weil die App-Stimme die Frage schon spricht.
 */
@Composable
fun KontaktAnlegenSeite(a: Assistent, anzeige: KontaktAnzeige) {
    val talkBack = talkBackAktiv()
    BackHandler(true) { a.kontaktAbbrechen() }
    Box(
        Modifier.fillMaxSize().wischZurueck(!talkBack) { a.kontaktAbbrechen() }.verticalScroll(rememberScrollState()),
        contentAlignment = Alignment.TopCenter
    ) {
        Column(Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            // Erstes Element: Abbrechen, wie das gesprochene Wort.
            HaKnopf("Abbrechen", "Abbrechen. Beendet das Anlegen des Kontakts.", KachelFarbe.Rose,
                Modifier.fillMaxWidth().heightIn(min = 72.dp)) { a.kontaktAbbrechen() }
            Text("Kontakt anlegen", color = HaFarbe.Text, fontSize = 28.sp, modifier = Modifier.semantics { heading() })
            Text(anzeige.frage, color = HaFarbe.Text, fontSize = 24.sp, modifier = Modifier.fillMaxWidth())
            WertZeile("Name", anzeige.name, anzeige.name)
            val gruppiert = KontaktAnzeigeLogik.nummerGruppiert(anzeige.nummer)
            WertZeile("Nummer", gruppiert, if (anzeige.nummer.isBlank()) "" else Telefonnummer.zumVorlesen(anzeige.nummer))
            if (KontaktAnzeigeLogik.jaNeinSichtbar(anzeige.stand)) {
                KnopfReihe(2) { i, m ->
                    val mod = m.heightIn(min = 72.dp)
                    if (i == 0) HaKnopf("Ja", KontaktAnzeigeLogik.jaBeschreibung(anzeige.stand), KachelFarbe.Sprechen, mod) { a.kontaktAntwortTippen(true) }
                    else HaKnopf("Nein", KontaktAnzeigeLogik.neinBeschreibung(anzeige.stand), KachelFarbe.Weiss, mod) { a.kontaktAntwortTippen(false) }
                }
            }
        }
    }
}

/** Eine große Zeile: kleine Bezeichnung, darunter der Wert in 32 sp. Für TalkBack ein einziges Element. */
@Composable
private fun WertZeile(titel: String, wert: String, vorlesen: String) {
    val leer = wert.isBlank()
    Column(
        Modifier.fillMaxWidth().haKarte(KachelFarbe.Weiss.flaeche).heightIn(min = 56.dp).padding(16.dp)
            .semantics(mergeDescendants = true) {
                contentDescription = "$titel: " + if (leer) "noch nicht verstanden" else vorlesen
            }
    ) {
        Text(titel, color = HaFarbe.TextLeise, fontSize = 20.sp)
        Text(
            if (leer) "noch nicht verstanden" else wert,
            color = if (leer) HaFarbe.TextLeise else HaFarbe.Text,
            fontSize = 32.sp, fontWeight = FontWeight.Bold
        )
    }
}
