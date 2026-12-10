package com.robertanrob.handyassistent.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.focusable
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.role
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.foundation.selection.toggleable
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import com.robertanrob.handyassistent.logik.Rahmenphase
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.Alignment
import com.robertanrob.handyassistent.android.Assistent
import com.robertanrob.handyassistent.android.Geraet
import com.robertanrob.handyassistent.logik.Faehigkeiten
import com.robertanrob.handyassistent.logik.Recht
import com.robertanrob.handyassistent.logik.PersoenlicheEinrichtung
import com.robertanrob.handyassistent.logik.Version
import com.robertanrob.handyassistent.logik.WeckwortAuswahl

enum class Seite { START, KONTAKTE, EINSTELLUNGEN }

@Composable
fun HaApp(a: Assistent, onAkku: () -> Unit = {}, onDienst: () -> Unit = {}, onDienstEnde: () -> Unit = {},
          onRahmenFreigabe: () -> Unit = {}, einrichten: Boolean = false) {
    var seite by remember { mutableStateOf(Seite.START) }
    val alarm = a.klingelTitel
    if (alarm != null) {
        MaterialTheme {
            Column(
                Modifier.fillMaxSize().haSeite().windowInsetsPadding(WindowInsets.safeDrawing).padding(24.dp),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text(alarm, color = HaFarbe.Text, fontSize = 26.sp, modifier = Modifier.semantics { heading() })
                Button(
                    onClick = { a.klingelnStoppen() },
                    modifier = Modifier.fillMaxWidth().padding(top = 24.dp).heightIn(min = 88.dp)
                ) { Text("Stopp", fontSize = 32.sp) }
            }
        }
        return
    }
    androidx.compose.runtime.LaunchedEffect(a.wunschSeite) {
        if (a.wunschSeite.isNotEmpty()) {
            seite = if (a.wunschSeite == "einstellungen") Seite.EINSTELLUNGEN else Seite.START
            a.wunschSeite = ""
        }
    }
    BackHandler(enabled = seite != Seite.START) { seite = Seite.START }
    MaterialTheme {
        Column(Modifier.fillMaxSize().haSeite().windowInsetsPadding(WindowInsets.safeDrawing)) {
            val wetter = a.wetterAnzeige
            val kontakt = a.kontaktAnzeige
            if (a.anrufAnsicht) AnrufAnsicht(a)
            else if (einrichten) EinrichtungSeite(a)
            else if (wetter != null) WetterSeite(a, wetter)
            else if (kontakt != null) KontaktAnlegenSeite(a, kontakt)
            else when (seite) {
                Seite.START -> {
                    Button(
                        onClick = { a.sage(Version.ansage + (a.weckwortGrund()?.let { " $it" } ?: "")) },
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp)
                            .heightIn(min = 56.dp)
                            .semantics { contentDescription = "Version vorlesen. " + Version.schild },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color(0xFFFFD54F),
                            contentColor = Color.Black
                        )
                    ) {
                        Text(Version.schild, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                    }
                    a.weckwortGrund()?.let { g ->
                        Text(g, color = Color(0xFFFFB4AB), fontSize = 20.sp, fontWeight = FontWeight.Bold,
                            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp)
                                .semantics { liveRegion = androidx.compose.ui.semantics.LiveRegionMode.Polite })
                    }
                    StartSeite(a, onKontakte = { seite = Seite.KONTAKTE }, onEinstellungen = { seite = Seite.EINSTELLUNGEN }, onDienst = onDienst)
                }
                Seite.KONTAKTE -> KontakteSeite(a) { seite = Seite.START }
                Seite.EINSTELLUNGEN -> EinstellungenSeite(a, onAkku, onDienst, onDienstEnde, onRahmenFreigabe) { seite = Seite.START }
            }
        }
        a.rahmenAppBild?.let { bild ->
            androidx.compose.ui.viewinterop.AndroidView(
                factory = { com.robertanrob.handyassistent.android.StatusAnzeigeView(it) },
                update = { it.zeigen(bild) }, modifier = Modifier.fillMaxSize()
            )
        }
        if (!a.anrufAktiv && !einrichten) TimerAnzeigeUi(a)
        ErklaerungsDialog(a)
        AkkuDialog(a, onAkku)
        KlemmbrettDialog(a)
    }
}

@Composable
private fun EinrichtungSeite(a: Assistent) {
    val schritt = a.einrichtung
    val eingabefeld = schritt == PersoenlicheEinrichtung.NAME || schritt == PersoenlicheEinrichtung.ORT
    var eingabe by remember(schritt) { mutableStateOf("") }
    val laedt = a.modell == Assistent.Modell.LAEDT
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Text("Ersteinrichtung", color = HaFarbe.Text, fontSize = 28.sp, modifier = Modifier.semantics { heading() })
        Text(schritt.frage(a.weckwort), color = HaFarbe.Text, fontSize = 22.sp)
        if (eingabefeld) {
            OutlinedTextField(eingabe, { eingabe = it }, singleLine = true,
                label = { Text(if (schritt == PersoenlicheEinrichtung.NAME) "Name" else "Wohnort") },
                modifier = Modifier.fillMaxWidth())
        }
        if (laedt) Text("Das Weckwort wird geladen.", color = HaFarbe.Text, fontSize = 20.sp)
        else {
            HaKnopf(schritt.knopf, schritt.knopf, KachelFarbe.Sprechen, Modifier.fillMaxWidth()) { a.einrichtungAktion(eingabe) }
            val hoeren = if (a.einrichtungHoert) "Ich höre zu" else "Antwort sprechen"
            HaKnopf(hoeren, hoeren, KachelFarbe.Himmel, Modifier.fillMaxWidth()) { a.einrichtungZuhoeren() }
            HaKnopf("Später", "Diesen Schritt überspringen", KachelFarbe.Weiss, Modifier.fillMaxWidth()) { a.einrichtungWeiter() }
        }
        if (a.notrufAn) Text("Notruf", color = HaFarbe.Text, fontSize = 22.sp, modifier = Modifier.semantics { heading() })
        if (a.notrufAn) {
            Text(Assistent.NOTRUF_HINWEIS, color = HaFarbe.TextLeise, fontSize = 18.sp)
            NotrufEinstellungen(a)
        }
        if (a.antwort.isNotBlank() && a.antwort != schritt.frage(a.weckwort)) {
            Text(a.antwort, color = HaFarbe.TextLeise, fontSize = 18.sp,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
        }
    }
}

@Composable
private fun KlemmbrettDialog(a: Assistent) {
    if (!a.klemmbrettFrage) return
    AlertDialog(
        onDismissRequest = { a.klemmbrettAntwort(false) },
        title = { Text("Schlüssel übernehmen?", fontSize = 22.sp) },
        text = { Text("In der Zwischenablage steht ein OpenRouter-Schlüssel. Soll ich ihn übernehmen? Er wird verschlüsselt gespeichert und nie angezeigt.", fontSize = 18.sp) },
        confirmButton = { TextButton(onClick = { a.klemmbrettAntwort(true) }, modifier = Modifier.heightIn(min = 56.dp)) { Text("Übernehmen", fontSize = 20.sp) } },
        dismissButton = { TextButton(onClick = { a.klemmbrettAntwort(false) }, modifier = Modifier.heightIn(min = 56.dp)) { Text("Nein", fontSize = 20.sp) } }
    )
}

@Composable
private fun AkkuDialog(a: Assistent, onAkku: () -> Unit) {
    if (!a.akkuFrageOffen) return
    AlertDialog(
        onDismissRequest = { a.akkuFrageMerken() },
        title = { Text("Akku-Optimierung ausnehmen?", fontSize = 22.sp) },
        text = {
            Text(
                "Damit ich im Hintergrund zuverlässig auf ${a.weckwortName} höre, sollte Android mich nicht schlafen legen. " +
                    "Das kostet etwas Akku, weil das Mikrofon dauernd mithört. Du kannst es jederzeit in den Einstellungen ändern.",
                fontSize = 18.sp
            )
        },
        confirmButton = { TextButton(onClick = { a.akkuFrageMerken(); onAkku() }, modifier = Modifier.heightIn(min = 56.dp)) { Text("Ausnehmen", fontSize = 20.sp) } },
        dismissButton = { TextButton(onClick = { a.akkuFrageMerken() }, modifier = Modifier.heightIn(min = 56.dp)) { Text("Später", fontSize = 20.sp) } }
    )
}

/** Große Schrift: ab Faktor 1,3 stehen Knopfreihen untereinander und das Raster ist einspaltig. */
@Composable
internal fun grosseSchrift(): Boolean = LocalDensity.current.fontScale > 1.3f

/** Knöpfe nebeneinander (gleich breit), bei großer Schrift untereinander in voller Breite. */
@Composable
internal fun KnopfReihe(anzahl: Int, modifier: Modifier = Modifier, inhalt: @Composable (Int, Modifier) -> Unit) {
    if (grosseSchrift()) {
        Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            repeat(anzahl) { inhalt(it, Modifier.fillMaxWidth()) }
        }
    } else {
        Row(modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            repeat(anzahl) { inhalt(it, Modifier.weight(1f)) }
        }
    }
}

@Composable
private fun SchalterZeile(text: String, an: Boolean, onWechsel: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 56.dp).toggleable(value = an, role = Role.Switch, onValueChange = onWechsel)
            .semantics { stateDescription = if (an) "an" else "aus" },
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(text, color = HaFarbe.Text, fontSize = 20.sp, modifier = Modifier.weight(1f))
        Switch(checked = an, onCheckedChange = null)
    }
}

@Composable
private fun ErklaerungsDialog(a: Assistent) {
    val r = a.erklaerungRecht ?: return
    AlertDialog(
        onDismissRequest = { a.erklaerungAblehnen() },
        title = { Text("${Geraet.rechtName(r)} erlauben?", fontSize = 22.sp) },
        text = { Text(Geraet.erklaerung(r, a.weckwort), fontSize = 18.sp) },
        confirmButton = { TextButton(onClick = { a.erklaerungErlauben() }, modifier = Modifier.heightIn(min = 56.dp)) { Text("Erlauben", fontSize = 20.sp) } },
        dismissButton = { TextButton(onClick = { a.erklaerungAblehnen() }, modifier = Modifier.heightIn(min = 56.dp)) { Text("Nicht jetzt", fontSize = 20.sp) } }
    )
}

@Composable
private fun Kopf(titel: String) {
    Text(titel, color = HaFarbe.Text, fontSize = 28.sp, modifier = Modifier.padding(16.dp).semantics { heading() })
}

@Composable
fun StartSeite(a: Assistent, onKontakte: () -> Unit, onEinstellungen: () -> Unit, onDienst: () -> Unit = {}) {
    val kacheln = com.robertanrob.handyassistent.logik.Telefonweg.startKacheln(a.telefonart)
    val hoert = a.phase == Assistent.Phase.HOERT
    val denkt = a.phase == Assistent.Phase.DENKT
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val querformat = maxWidth > maxHeight
        val hoehe = maxHeight
        @Composable
        fun sprech(m: Modifier) = HaKachel(
            titel = when { a.pausiert -> "Pause beenden"; hoert -> "Ich höre zu"; denkt -> "Einen Moment"; else -> "Sprechen" },
            unterzeile = when { a.pausiert -> a.meldungTitel(); hoert -> "Zum Beenden antippen"; denkt -> ""; else -> "Antippen und sprechen" },
            symbol = if (a.pausiert) "⏸" else "🎤",
            farbe = if (hoert) KachelFarbe.SprechenAktiv else KachelFarbe.Sprechen,
            beschreibung = when {
                a.pausiert -> a.meldungTitel() + ". Antippen zum Beenden."
                hoert -> "Ich höre zu. Zum Beenden antippen."
                denkt -> "Einen Moment, ich verarbeite deine Worte."
                else -> "Sprechen. Antippen, dann sprechen. Zum Beenden noch einmal antippen."
            },
            titelGroesse = 32, modifier = m, onClick = { if (a.pausiert) onDienst() else a.sprechKachel() }
        )
        @Composable
        fun dienstKachel(m: Modifier) = HaKachel(
            titel = when { a.pausiert -> "Weiter"; !a.dienstMikrofon -> "Assistenz starten"; else -> "Pause" },
            symbol = "⏯", farbe = KachelFarbe.Nebel,
            beschreibung = when {
                a.pausiert -> "Weiter. Ich höre wieder auf ${a.weckwortName}."
                !a.dienstMikrofon -> "Assistenz starten. Ich höre dann im Hintergrund auf ${a.weckwortName}."
                else -> "Pause. Ich höre dann nicht mehr auf ${a.weckwortName}."
            },
            modifier = m, unterzeile = a.statusZeile(), titelGroesse = 22, onClick = onDienst
        )
        @Composable
        fun kontakteKachel(m: Modifier) = HaKachel("Kontakte zuordnen", "👥", KachelFarbe.Himmel,
            "Kontakte zuordnen. Bezeichnungen wie Bruder oder Mutter Kontakten zuweisen.", m, "Bruder, Mutter ...", 22, onKontakte)
        @Composable
        fun einstellungenKachel(m: Modifier) = HaKachel("Einstellungen", "⚙", KachelFarbe.Sand,
            "Einstellungen. Schlüssel, Lautsprecher und Berechtigungen.", m, "", 22, onEinstellungen)

        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text(
                a.zustand, color = HaFarbe.TextLeise, fontSize = 18.sp,
                modifier = Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite }
            )
            if (a.notrufAktiv) {
                Text(a.notrufText, color = HaFarbe.Text, fontSize = 20.sp, modifier = Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Assertive })
                HaKachel(
                    titel = "Notruf abbrechen", symbol = "✖", farbe = KachelFarbe.Rose,
                    beschreibung = "Notruf abbrechen. Beendet die Rufkette.", modifier = Modifier.fillMaxWidth().heightIn(min = hoehe * 0.2f),
                    unterzeile = "Fehlalarm", titelGroesse = 32, onClick = { a.notrufAbbrechen() }
                )
                HaKnopf("Hilfe ist da", "Hilfe ist da. Der Kontakt hat sich gemeldet, die Rufkette stoppt und das Gespräch bleibt offen.",
                    KachelFarbe.Sprechen, Modifier.fillMaxWidth().heightIn(min = hoehe * 0.12f)) { a.notrufHilfeDa() }
            }
            if (a.timerListe.isNotEmpty() && !a.timerAnzeigeOffen) {
                HaKnopf("Timer anzeigen", "Timer anzeigen. Die Timer laufen weiter.", KachelFarbe.Sand, Modifier.fillMaxWidth()) { a.timerAnzeigeSetzen(true) }
            }
            if (a.sipKlingelt) HaKachel(
                titel = "Annehmen", symbol = "📞", farbe = KachelFarbe.Sprechen,
                beschreibung = "Annehmen. Nimmt den eingehenden Anruf an.", modifier = Modifier.fillMaxWidth().heightIn(min = hoehe * 0.25f),
                unterzeile = "Anruf annehmen", titelGroesse = 36, onClick = { a.anrufAnnehmen() }
            )
            if (a.anrufAktiv) HaKachel(
                titel = if (a.sipKlingelt) "Ablehnen" else "Auflegen", symbol = "📵", farbe = KachelFarbe.Rose,
                beschreibung = if (a.sipKlingelt) "Ablehnen. Weist den eingehenden Anruf ab." else "Auflegen. Beendet den Anruf.",
                modifier = Modifier.fillMaxWidth().heightIn(min = hoehe * 0.25f),
                unterzeile = if (a.sipKlingelt) "Anruf abweisen" else "Anruf beenden", titelGroesse = 36, onClick = { a.auflegen() }
            )
            if (querformat) {
                Row(
                    Modifier.fillMaxWidth().heightIn(min = hoehe * 0.7f).height(IntrinsicSize.Min),
                    horizontalArrangement = Arrangement.spacedBy(16.dp)
                ) {
                    sprech(Modifier.weight(0.6f).fillMaxHeight())
                    Column(Modifier.weight(0.4f).fillMaxHeight(), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                        dienstKachel(Modifier.weight(1f).fillMaxWidth())
                        if ("kontakte" in kacheln) kontakteKachel(Modifier.weight(1f).fillMaxWidth())
                        einstellungenKachel(Modifier.weight(1f).fillMaxWidth())
                    }
                }
            } else {
                sprech(Modifier.fillMaxWidth().heightIn(min = hoehe * 0.40f))
                dienstKachel(Modifier.fillMaxWidth().heightIn(min = hoehe * 0.15f))
                if ("kontakte" in kacheln) kontakteKachel(Modifier.fillMaxWidth().heightIn(min = hoehe * 0.15f))
                einstellungenKachel(Modifier.fillMaxWidth().heightIn(min = hoehe * 0.15f))
            }
            if (a.antwort.isNotBlank()) {
                Text(a.antwort, color = HaFarbe.Text, fontSize = 20.sp, modifier = Modifier.fillMaxWidth())
            }
        }
    }
}

@Composable
fun KontakteSeite(a: Assistent, zurueck: () -> Unit) {
    var bezeichnung by remember { mutableStateOf("") }
    var suche by remember { mutableStateOf("") }
    // Rückmeldung nach Zuordnen oder Entfernen; als Live-Region, damit TalkBack sie ohne Fokuswechsel ansagt.
    var meldung by rememberSaveable { mutableStateOf("") }
    androidx.compose.runtime.LaunchedEffect(Unit) { a.kontakteLaden() }
    val talkBack = talkBackAktiv()
    val treffer = remember(a.kontakte, suche) {
        val s = com.robertanrob.handyassistent.logik.Namensvergleich.normalisiere(suche)
        a.kontakte.filter { s.isEmpty() || com.robertanrob.handyassistent.logik.Namensvergleich.normalisiere(it.name).contains(s) }.take(30)
    }
    Column(Modifier.fillMaxSize().wischZurueck(!talkBack, zurueck).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        HaKnopf("Zurück", "Zurück zur Startseite", KachelFarbe.Nebel, Modifier.fillMaxWidth().heightIn(min = 72.dp), zurueck)
        Kopf("Kontakte zuordnen")
        if (meldung.isNotBlank()) {
            Text(meldung, color = HaFarbe.Text, fontSize = 20.sp, fontWeight = FontWeight.Bold,
                modifier = Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite })
        }
        Text("Gib eine Bezeichnung ein, zum Beispiel Bruder, und tippe dann den passenden Kontakt an.", color = HaFarbe.TextLeise, fontSize = 18.sp)
        OutlinedTextField(bezeichnung, { bezeichnung = it }, label = { Text("Bezeichnung") },
            singleLine = true, modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
        OutlinedTextField(suche, { suche = it }, label = { Text("Kontakt suchen") },
            singleLine = true, modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
        if (a.kontakte.isEmpty()) {
            HaKnopf("Kontakte erlauben und laden", "Kontakte erlauben und laden", KachelFarbe.Himmel, Modifier.fillMaxWidth().heightIn(min = 56.dp)) { a.kontakteLaden() }
        }
        treffer.forEach { k ->
            HaKnopf(k.name, "${k.name} als ${bezeichnung.ifBlank { "Bezeichnung" }} zuordnen", KachelFarbe.Weiss, Modifier.fillMaxWidth().heightIn(min = 56.dp)) {
                if (bezeichnung.isBlank()) {
                    meldung = "Bitte zuerst eine Bezeichnung eingeben."
                } else {
                    a.zuordnen(bezeichnung, k.name)
                    meldung = "Gespeichert: ${bezeichnung.trim()} ist ${k.name}."
                }
            }
        }
        Kopf("Deine Zuordnungen")
        val liste = a.zuordnung.alle()
        if (liste.isEmpty()) Text("Noch keine Zuordnung.", color = HaFarbe.TextLeise, fontSize = 18.sp)
        liste.forEach { (b, k) ->
            HaKnopf("$b: $k – entfernen", "Zuordnung $b zu $k entfernen", KachelFarbe.Rose, Modifier.fillMaxWidth().heightIn(min = 56.dp)) {
                a.zuordnungEntfernen(b)
                meldung = "Entfernt: $b."
            }
        }
    }
}

@Composable
fun EinstellungenSeite(a: Assistent, onAkku: () -> Unit, onDienst: () -> Unit, onDienstEnde: () -> Unit, onRahmenFreigabe: () -> Unit, zurueck: () -> Unit) {
    val gruppen = EinstellungenGruppe.entries
    // Nummer der offenen Unterseite (-1 = Hauptseite) und der zuletzt geöffneten Kachel; überlebt Drehen des Geräts.
    var offenNr by rememberSaveable { mutableStateOf(-1) }
    var zuletztNr by rememberSaveable { mutableStateOf(-1) }
    // Die Seite "Eigenes Weckwort" liegt über der Weckwort-Unterseite; Systemzurück geht dorthin zurück.
    var eigenOffen by rememberSaveable { mutableStateOf(false) }
    val kachelFokus = remember { gruppen.map { FocusRequester() } }
    val kopfFokus = remember { FocusRequester() }
    val halter = rememberSaveableStateHolder()
    androidx.compose.runtime.LaunchedEffect(Unit) { a.rechteAktualisieren() }
    BackHandler(enabled = offenNr >= 0) { offenNr = -1 }
    androidx.compose.runtime.LaunchedEffect(offenNr) {
        // Fokus auf die Überschrift der Unterseite, beim Zurückgehen wieder auf die zuvor geöffnete Kachel.
        runCatching {
            if (offenNr >= 0) kopfFokus.requestFocus()
            else if (zuletztNr >= 0) kachelFokus[zuletztNr].requestFocus()
        }
    }
    // Orientierung ohne TalkBack: einmal pro echtem Seitenwechsel ansagen, nicht beim Drehen oder Schriftwechsel.
    var angesagtNr by rememberSaveable { mutableStateOf(SeitenAnsage.NOCH_NICHTS) }
    val talkBack = talkBackAktiv()
    androidx.compose.runtime.LaunchedEffect(offenNr) {
        if (SeitenAnsage.sprechen(talkBack, angesagtNr, offenNr)) SeitenAnsage.fuer(offenNr, gruppen)?.let { a.seitenAnsage(it) }
        angesagtNr = offenNr
    }
    val offen = gruppen.getOrNull(offenNr)
    if (offen == null) {
        EinstellungenHaupt(a, gruppen, kachelFokus, !talkBack, zurueck) { g -> zuletztNr = g.ordinal; offenNr = g.ordinal }
    } else if (eigenOffen) {
        EigenesWeckwortSeite(a) { eigenOffen = false }
    } else {
        Box(Modifier.fillMaxSize().wischZurueck(!talkBack) { offenNr = -1 }.verticalScroll(rememberScrollState()), contentAlignment = Alignment.TopCenter) {
            Column(Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                HaKachel(
                    titel = "Zurück", symbol = "←", farbe = KachelFarbe.Nebel,
                    beschreibung = "Zurück zu den Einstellungen",
                    modifier = Modifier.fillMaxWidth().heightIn(min = 72.dp), titelGroesse = 24
                ) { offenNr = -1 }
                Text(
                    offen.titel, color = HaFarbe.Text, fontSize = 28.sp,
                    modifier = Modifier.padding(vertical = 8.dp).focusRequester(kopfFokus).focusable().semantics { heading() }
                )
                // Der Halter bewahrt die Eingaben jeder Unterseite beim Verlassen, Drehen und Schriftwechsel.
                halter.SaveableStateProvider(offen.name) {
                    when (offen) {
                        EinstellungenGruppe.WECKWORT -> { WeckwortEinstellungen(a) { eigenOffen = true }; AnzeigeEinstellungen(a, onRahmenFreigabe) }
                        EinstellungenGruppe.HINTERGRUND -> HintergrundEinstellungen(a, onAkku, onDienst, onDienstEnde)
                        EinstellungenGruppe.PERSOENLICHES -> { AnredeEinstellungen(a); WetterEinstellungen(a); RadioEinstellungen(a) }
                        EinstellungenGruppe.TELEFON -> TelefonEinstellungen(a)
                        EinstellungenGruppe.NOTRUF -> NotrufGruppe(a)
                        EinstellungenGruppe.KI_ZUGANG -> KiZugangEinstellungen(a)
                        EinstellungenGruppe.BERECHTIGUNGEN -> BerechtigungenEinstellungen(a)
                    }
                }
                Spacer(Modifier.height(16.dp))
            }
        }
    }
}

@Composable
private fun EinstellungenHaupt(
    a: Assistent, gruppen: List<EinstellungenGruppe>, fokus: List<FocusRequester>, wischAktiv: Boolean,
    zurueck: () -> Unit, oeffnen: (EinstellungenGruppe) -> Unit
) {
    @Composable
    fun kachel(g: EinstellungenGruppe, m: Modifier) {
        val farbe = when (g) {
            EinstellungenGruppe.WECKWORT -> KachelFarbe.Sprechen
            EinstellungenGruppe.HINTERGRUND -> KachelFarbe.Nebel
            EinstellungenGruppe.PERSOENLICHES -> KachelFarbe.Sand
            EinstellungenGruppe.TELEFON -> KachelFarbe.Himmel
            EinstellungenGruppe.NOTRUF -> KachelFarbe.Rose
            EinstellungenGruppe.KI_ZUGANG -> KachelFarbe.Himmel
            EinstellungenGruppe.BERECHTIGUNGEN -> KachelFarbe.Nebel
        }
        val symbol = when (g) {
            EinstellungenGruppe.WECKWORT -> "🎤"
            EinstellungenGruppe.HINTERGRUND -> "⏯"
            EinstellungenGruppe.PERSOENLICHES -> "👤"
            EinstellungenGruppe.TELEFON -> "📞"
            EinstellungenGruppe.NOTRUF -> "✖"
            EinstellungenGruppe.KI_ZUGANG -> "🔑"
            EinstellungenGruppe.BERECHTIGUNGEN -> "✔"
        }
        HaKachel(
            titel = g.titel, symbol = symbol, farbe = farbe, beschreibung = g.beschreibung,
            modifier = m.heightIn(min = 88.dp).focusRequester(fokus[g.ordinal]), titelGroesse = 22
        ) { oeffnen(g) }
    }
    val gross = grosseSchrift()
    BoxWithConstraints(Modifier.fillMaxSize().wischZurueck(wischAktiv, zurueck)) {
        // Zweispaltig nur auf breiten Anzeigen und nur bei normaler Schrift, sonst einspaltig.
        val breit = maxWidth >= 600.dp && !gross
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            HaKnopf("Zurück", "Zurück zur Startseite", KachelFarbe.Nebel, Modifier.fillMaxWidth().heightIn(min = 72.dp), zurueck)
            Kopf("Einstellungen")
            if (breit) {
                gruppen.chunked(2).forEach { paar ->
                    Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        paar.forEach { g -> kachel(g, Modifier.weight(1f).fillMaxHeight()) }
                        if (paar.size == 1) Spacer(Modifier.weight(1f))
                    }
                }
            } else {
                gruppen.forEach { g -> kachel(g, Modifier.fillMaxWidth()) }
            }
            Text(Version.schild, color = HaFarbe.TextLeise, fontSize = 16.sp)
            a.weckwortGrund()?.let { Text(it, color = Color(0xFFFFB4AB), fontSize = 18.sp, fontWeight = FontWeight.Bold) }
            Spacer(Modifier.height(16.dp))
        }
    }
}

@Composable
private fun AnzeigeEinstellungen(a: Assistent, onRahmenFreigabe: () -> Unit) {
        Text("Anzeige beim Zuhören", color = HaFarbe.Text, fontSize = 22.sp, modifier = Modifier.semantics { heading() })
        Column(Modifier.selectableGroup(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            for (art in com.robertanrob.handyassistent.logik.Anzeigeart.entries) {
                Row(
                    Modifier.fillMaxWidth().selectable(selected = a.anzeigeArt == art, role = Role.RadioButton) { a.anzeigeSetzen(art) }
                        .padding(vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    androidx.compose.material3.RadioButton(selected = a.anzeigeArt == art, onClick = null)
                    Text(art.bezeichnung, color = HaFarbe.Text, fontSize = 20.sp)
                }
            }
        }
        if (a.statusrahmenAn && !a.rahmenFreigabe) {
            HaKnopf("Rahmen über anderen Apps erlauben", "Android-Einstellungen für den Statusrahmen öffnen",
                KachelFarbe.Himmel, Modifier.fillMaxWidth(), onRahmenFreigabe)
        }
}

@Composable
private fun KiZugangEinstellungen(a: Assistent) {
    var eingabe by rememberSaveable { mutableStateOf("") }
        Text("OpenRouter: Schlüssel für Stimme, Erkennung und Denken", color = HaFarbe.Text, fontSize = 22.sp, modifier = Modifier.semantics { heading() })
        Text(
            if (a.schluesselDa) (a.kontoText.ifBlank { "Schlüssel vorhanden." }) else "Noch kein Schlüssel. Ohne Schlüssel nutze ich Erkennung und Stimme des Geräts.",
            color = HaFarbe.Text, fontSize = 20.sp,
            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite }
        )
        HaKnopf(if (a.schluesselDa) "Neu mit OpenRouter verbinden" else "Mit OpenRouter verbinden",
            "Mit OpenRouter verbinden. Ich öffne die Anmeldeseite im Browser. Dort meldest du dich an oder legst ein Konto an.",
            KachelFarbe.Sprechen, Modifier.fillMaxWidth()) { a.openRouterVerbinden() }
        if (a.schluesselDa) {
            HaKnopf("Verbindung und Guthaben prüfen", "Verbindung und Guthaben prüfen", KachelFarbe.Himmel, Modifier.fillMaxWidth()) { a.verbindungPruefen() }
            HaKnopf("Guthaben aufladen", "Guthaben aufladen. Öffnet die Seite von OpenRouter im Browser.",
                if (a.aufladenAnzeigen) KachelFarbe.Sand else KachelFarbe.Weiss, Modifier.fillMaxWidth()) { a.guthabenAufladen() }
        }
        Text("Schlüssel von Hand eintragen", color = HaFarbe.Text, fontSize = 20.sp, modifier = Modifier.semantics { heading() })
        Text(
            "Öffne die Schlüsselseite von OpenRouter, erzeuge dort einen Schlüssel und kopiere ihn. Wenn du zurückkommst, frage ich, ob ich ihn aus der Zwischenablage übernehmen soll.",
            color = HaFarbe.TextLeise, fontSize = 18.sp
        )
        HaKnopf("Schlüsselseite öffnen", "Schlüsselseite von OpenRouter im Browser öffnen", KachelFarbe.Himmel, Modifier.fillMaxWidth()) { a.schluesselSeiteOeffnen() }
        HaKnopf("Schlüssel aus Zwischenablage übernehmen", "Schlüssel aus der Zwischenablage übernehmen", KachelFarbe.Himmel, Modifier.fillMaxWidth()) { a.klemmbrettPruefen(true) }
        OutlinedTextField(eingabe, { eingabe = it }, label = { Text("Schlüssel einfügen") }, singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            modifier = Modifier.fillMaxWidth(), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
        HaKnopf("Schlüssel speichern", "Schlüssel speichern", KachelFarbe.Sprechen, Modifier.fillMaxWidth()) {
            a.schluesselSpeichern(eingabe); eingabe = ""
        }
        if (a.schluesselDa) HaKnopf("Schlüssel entfernen", "Schlüssel entfernen", KachelFarbe.Rose, Modifier.fillMaxWidth()) { a.schluesselEntfernen() }
}

@Composable
private fun HintergrundEinstellungen(a: Assistent, onAkku: () -> Unit, onDienst: () -> Unit, onDienstEnde: () -> Unit) {
        Text(a.statusZeile(), color = HaFarbe.Text, fontSize = 20.sp)
        SchalterZeile("Bildschirm im Hintergrund halten", a.bildschirmImHintergrund) { a.bildschirmImHintergrundSetzen(it) }
        SchalterZeile("Beim Hochfahren starten", a.autostart) { a.autostartSetzen(it) }
        Text(
            if (a.akkuAusgenommen) "Akku-Optimierung: ich bin ausgenommen." else "Akku-Optimierung: Android darf mich schlafen legen. Dann höre ich nicht zuverlässig.",
            color = HaFarbe.TextLeise, fontSize = 18.sp
        )
        if (!a.akkuAusgenommen) HaKnopf("Akku-Optimierung ausnehmen", "Akku-Optimierung für diese App ausnehmen", KachelFarbe.Himmel, Modifier.fillMaxWidth(), onAkku)
        if (a.dienstAktiv) HaKnopf("Hintergrunddienst beenden", "Hintergrunddienst beenden", KachelFarbe.Rose, Modifier.fillMaxWidth(), onDienstEnde)
        else HaKnopf("Hintergrunddienst starten", "Hintergrunddienst starten", KachelFarbe.Sprechen, Modifier.fillMaxWidth(), onDienst)
}

@Composable
private fun WeckwortEinstellungen(a: Assistent, onEigenes: () -> Unit) {
        Text("Weckwort", color = HaFarbe.Text, fontSize = 22.sp, modifier = Modifier.semantics { heading() })
        val woerter = WeckwortAuswahl.entries
        Column(Modifier.selectableGroup()) {
            woerter.forEachIndexed { index, wort ->
                val ausgewaehlt = wort == a.weckwort
                val modellstatus = a.weckwortModellStatus(wort)
                val status = when (modellstatus) {
                    Assistent.Modell.DA -> "Modell geladen"
                    Assistent.Modell.LAEDT -> "Modell wird heruntergeladen"
                    Assistent.Modell.FEHLER -> "Modell kann nicht geöffnet werden, erneut herunterladen"
                    Assistent.Modell.FEHLT -> "Modell fehlt, herunterladen"
                }
                val auswahl = if (ausgewaehlt) "ausgewählt" else "nicht ausgewählt"
                Row(
                    Modifier.fillMaxWidth().heightIn(min = 56.dp)
                        .selectable(
                            selected = ausgewaehlt,
                            enabled = a.weckwortDownload == null,
                            role = Role.RadioButton,
                            onClick = { a.weckwortWaehlen(wort) }
                        )
                        .semantics {
                            contentDescription = "Weckwort, $auswahl: ${wort.anzeige}, ${index + 1} von ${woerter.size}. $status."
                        }
                        .padding(vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    RadioButton(selected = ausgewaehlt, onClick = null, enabled = a.weckwortDownload == null)
                    Column(Modifier.padding(start = 12.dp).clearAndSetSemantics {}) {
                        Text(wort.anzeige, color = HaFarbe.Text, fontSize = 20.sp)
                        Text(status, color = HaFarbe.TextLeise, fontSize = 18.sp)
                    }
                }
            }
        }
        woerter.filter {
            val status = a.weckwortModellStatus(it)
            status == Assistent.Modell.FEHLT || status == Assistent.Modell.FEHLER
        }.forEach { wort ->
            Text(wort.lizenzhinweis, color = HaFarbe.TextLeise, fontSize = 18.sp)
            if (a.weckwortDownload == null) {
                val laden = "${wort.anzeige} herunterladen"
                HaKnopf(laden, "$laden. Lizenz CC BY-NC-SA 4.0.", KachelFarbe.Himmel, Modifier.fillMaxWidth()) {
                    a.weckwortModellLaden(wort)
                }
            }
        }
        if (a.weckwortMeldung.isNotBlank()) {
            Text(a.weckwortMeldung, color = HaFarbe.Text, fontSize = 18.sp,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
        }
        Text("Empfindlichkeit: ${com.robertanrob.handyassistent.logik.WeckwortEntscheider.prozent(a.schwelle)} Prozent. Höher heißt: ich reagiere leichter, aber auch öfter aus Versehen.",
            color = HaFarbe.Text, fontSize = 18.sp,
            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
        KnopfReihe(2) { i, m ->
            if (i == 0) HaKnopf("Empfindlicher", "Weckwort empfindlicher machen", KachelFarbe.Weiss, m) { a.empfindlichkeitSchritt(5) }
            else HaKnopf("Weniger empfindlich", "Weckwort weniger empfindlich machen", KachelFarbe.Weiss, m) { a.empfindlichkeitSchritt(-5) }
        }
        SchalterZeile("Pausenende ansagen", a.pauseEndeAnsagen) { a.pauseEndeAnsagenSetzen(it) }
        SchalterZeile("Gesprächsmodus erlauben (${a.weckwortName}, Gespräch)", a.gespraechErlaubt) { a.gespraechsmodusSetzen(it) }
        HaKnopf("Eigenes Weckwort", "Eigenes Weckwort. Ein eigenes Wort anlernen, verwenden oder entfernen.", KachelFarbe.Sprechen,
            Modifier.fillMaxWidth().heightIn(min = 64.dp), onEigenes)
}

@Composable
private fun RadioEinstellungen(a: Assistent) {
    var neuerSender by rememberSaveable { mutableStateOf("") }
        Text("Radio: Lieblingssender", color = HaFarbe.Text, fontSize = 22.sp, modifier = Modifier.semantics { heading() })
        if (a.lieblinge.isEmpty()) Text("Noch kein Lieblingssender. Sage: spiel Deutschlandfunk, ich suche den Sender selbst.", color = HaFarbe.TextLeise, fontSize = 18.sp)
        a.lieblinge.forEach { s ->
            HaKnopf("${s.name} – entfernen", "Lieblingssender ${s.name} entfernen", KachelFarbe.Rose, Modifier.fillMaxWidth()) { a.lieblingWeg(s.name) }
        }
        Text("Sendername, zum Beispiel Deutschlandfunk", color = HaFarbe.TextLeise, fontSize = 18.sp)
        OutlinedTextField(neuerSender, { neuerSender = it }, label = { Text("Sendername") }, singleLine = true,
            modifier = Modifier.fillMaxWidth(), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
        HaKnopf("Sender hinzufügen", "Lieblingssender hinzufügen", KachelFarbe.Sprechen, Modifier.fillMaxWidth()) { a.lieblingHinzu(neuerSender); neuerSender = "" }
}

@Composable
private fun AnredeEinstellungen(a: Assistent) {
    var anredeEingabe by rememberSaveable(a.anrede) { mutableStateOf(a.anrede) }
        OutlinedTextField(anredeEingabe, { anredeEingabe = it }, label = { Text("Name für die Anrede") },
            singleLine = true, modifier = Modifier.fillMaxWidth())
        HaKnopf("Anrede speichern", "Anrede speichern", KachelFarbe.Sprechen, Modifier.fillMaxWidth()) { a.anredeSetzen(anredeEingabe) }
}

@Composable
private fun WetterEinstellungen(a: Assistent) {
    var ortEingabe by rememberSaveable(a.wetterOrt) { mutableStateOf(a.wetterOrt) }
        Text("Wetter", color = HaFarbe.Text, fontSize = 22.sp, modifier = Modifier.semantics { heading() })
        Text("Ohne gespeicherten Ort frage ich beim Wetter nach.", color = HaFarbe.TextLeise, fontSize = 18.sp)
        OutlinedTextField(ortEingabe, { ortEingabe = it }, label = { Text("Wohnort") }, singleLine = true,
            modifier = Modifier.fillMaxWidth(), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
        HaKnopf("Ort speichern", "Ort für das Wetter speichern", KachelFarbe.Sprechen, Modifier.fillMaxWidth()) { a.wetterOrtSetzen(ortEingabe) }
}

@Composable
private fun TelefonEinstellungen(a: Assistent) {
        SipEinstellungen(a)

        if (a.anrufenKann) {
            Text("Anrufe", color = HaFarbe.Text, fontSize = 22.sp, modifier = Modifier.semantics { heading() })
            Row(
                Modifier.fillMaxWidth().heightIn(min = 56.dp).toggleable(value = a.lautsprecher, role = Role.Switch, onValueChange = { a.lautsprecherSetzen(it) })
                    .semantics { stateDescription = if (a.lautsprecher) "an" else "aus" },
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Text("Lautsprecher bei Anrufen", color = HaFarbe.Text, fontSize = 20.sp, modifier = Modifier.weight(1f))
                Switch(checked = a.lautsprecher, onCheckedChange = null)
            }
        } else {
            Text("Dieses Gerät kann zurzeit nicht anrufen. Richte oben das IP-Telefon ein.", color = HaFarbe.TextLeise, fontSize = 18.sp)
        }
}

@Composable
private fun NotrufGruppe(a: Assistent) {
    if (a.notrufAn) {
        SchalterZeile("Notrufkette", a.notrufAn) { a.notrufKetteSetzen(it) }
        Text(Assistent.NOTRUF_HINWEIS, color = HaFarbe.TextLeise, fontSize = 18.sp)
        NotrufEinstellungen(a)
        NotrufAnsageEinstellung(a)
    } else {
        Text("Die Notrufkette ist zurzeit nicht eingeschaltet.", color = HaFarbe.TextLeise, fontSize = 18.sp)
    }
}

@Composable
private fun BerechtigungenEinstellungen(a: Assistent) {
        com.robertanrob.handyassistent.logik.Telefonweg.rechteDienst(a.telefonart).forEach { r ->
            val da = a.rechteStand[r] == true
            val name = Geraet.rechtName(r)
            if (da) Text("$name: erlaubt", color = HaFarbe.Text, fontSize = 20.sp)
            else {
                Text("$name: nicht erlaubt. ${Geraet.erklaerung(r, a.weckwort)}", color = HaFarbe.Text, fontSize = 18.sp)
                HaKnopf("$name erlauben", "$name erlauben", KachelFarbe.Himmel, Modifier.fillMaxWidth()) { a.rechtFreigeben(r) }
            }
        }
}

@Composable
private fun NotrufEinstellungen(a: Assistent) {
    var name by rememberSaveable { mutableStateOf("") }
    var nummer by rememberSaveable { mutableStateOf("") }
    var test by rememberSaveable { mutableStateOf(a.notrufKonfig.testnummer) }
    val k = a.notrufKonfig
    Text(
        if (a.telefonart == com.robertanrob.handyassistent.logik.Telefonart.SIP)
            "Sage Notruf, Polizei rufen oder Krankenwagen rufen. Ich rufe erst die Notfallkontakte der Reihe nach an, zum Schluss 112 oder 110, über das IP-Telefon der Fritzbox und mit Lautsprecher. " +
                "Beim Anruf spiele ich eine Ansage in die Leitung. Ein Kontakt drückt die Taste 1, dann stoppt die Kette. Ohne Taste 1 innerhalb von 20 Sekunden lege ich auf und rufe den Nächsten. " +
                "Nach der Ansage hast du ein paar Sekunden, um mit Stopp abzubrechen."
        else
            "Sage Notruf, Polizei rufen oder Krankenwagen rufen. Ich rufe erst die Notfallkontakte der Reihe nach an, zum Schluss 112 oder 110, über das Telefon und mit Lautsprecher. " +
                "Nach der Ansage hast du ein paar Sekunden, um mit Stopp abzubrechen. Sage Hilfe ist da, wenn sich ein Kontakt meldet, dann stoppt die Kette.",
        color = HaFarbe.TextLeise, fontSize = 18.sp
    )
    if (k.kontakte.isEmpty()) Text("Noch kein Notfallkontakt. Ohne Kontakt wähle ich gleich die Leitstelle.", color = HaFarbe.Text, fontSize = 18.sp)
    k.kontakte.forEachIndexed { i, c ->
        HaKnopf("${i + 1}. ${c.name.ifBlank { "Kontakt" }} entfernen", "Notfallkontakt ${c.name.ifBlank { "Kontakt" }} an Stelle ${i + 1} entfernen", KachelFarbe.Weiss, Modifier.fillMaxWidth()) { a.notrufKontaktWeg(i) }
    }
    OutlinedTextField(name, { name = it }, label = { Text("Name des Notfallkontakts") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
        textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
    OutlinedTextField(nummer, { nummer = it }, label = { Text("Telefonnummer") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
    HaKnopf("Notfallkontakt hinzufügen", "Notfallkontakt hinzufügen", KachelFarbe.Sprechen, Modifier.fillMaxWidth()) { a.notrufKontaktHinzu(name, nummer); name = ""; nummer = "" }
    Text("Testmodus: Ein Notruf geht nur an die Testnummer, nie an 110 oder 112.", color = HaFarbe.TextLeise, fontSize = 18.sp)
    OutlinedTextField(test, { test = it }, label = { Text("Testnummer") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
    HaKnopf("Testnummer speichern", "Testnummer speichern", KachelFarbe.Himmel, Modifier.fillMaxWidth()) { a.notrufTestnummerSetzen(test) }
    SchalterZeile("Testmodus", k.testmodus) { a.notrufTestSetzen(it) }
    if (k.testmodus) Text("Achtung: Der Testmodus ist an. Ein echter Notruf geht jetzt NICHT an die Leitstelle.", color = HaFarbe.Text, fontSize = 18.sp)
}

@Composable
private fun SipEinstellungen(a: Assistent) {
    var server by rememberSaveable { mutableStateOf(com.robertanrob.handyassistent.logik.SipZugang.STANDARD_SERVER) }
    var benutzer by rememberSaveable { mutableStateOf("") }
    var kennwort by rememberSaveable { mutableStateOf("") }
    val modus = a.sipModus
    Text("IP-Telefon (Fritzbox)", color = HaFarbe.Text, fontSize = 22.sp, modifier = Modifier.semantics { heading() })
    Text(a.sipBeschreibung(), color = HaFarbe.Text, fontSize = 18.sp, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
    if (a.sipStatus.isNotBlank()) Text(a.sipStatus, color = HaFarbe.TextLeise, fontSize = 18.sp,
        modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
    Text(
        "Mit dem IP-Telefon telefoniere ich über das WLAN und die Fritzbox, wenn dieses Gerät kein Telefon oder keine SIM-Karte hat. " +
            "Auf einem Handy mit SIM-Karte bleibt es aus, außer du schaltest es zu.",
        color = HaFarbe.TextLeise, fontSize = 18.sp
    )
    val modi = com.robertanrob.handyassistent.logik.SipModus.entries
    KnopfReihe(modi.size, Modifier.selectableGroup()) { i, mod ->
        val m = modi[i]
        val name = when (m) {
            com.robertanrob.handyassistent.logik.SipModus.AUTO -> "Automatisch"
            com.robertanrob.handyassistent.logik.SipModus.AN -> "Immer an"
            com.robertanrob.handyassistent.logik.SipModus.AUS -> "Aus"
        }
        // Der Zustand kommt nur aus der Auswahl-Semantik (ausgewählt), nicht noch einmal aus der Beschreibung.
        HaKnopf(
            if (m == modus) "$name, gewählt" else name,
            "IP-Telefonie $name",
            if (m == modus) KachelFarbe.Sprechen else KachelFarbe.Weiss,
            mod.semantics { selected = m == modus; role = Role.RadioButton }
        ) { a.sipModusSetzen(m) }
    }
    HaKnopf("Anleitung für die Fritzbox vorlesen", "Anleitung vorlesen: Was du in der Fritzbox anlegen musst", KachelFarbe.Himmel, Modifier.fillMaxWidth()) { a.sipAnleitungSprechen() }
    Text("Adresse der Fritzbox, zum Beispiel fritz.box", color = HaFarbe.TextLeise, fontSize = 18.sp)
    OutlinedTextField(server, { server = it }, label = { Text("Adresse der Fritzbox") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
    Text(
        if (a.sipZugangDa) "Benutzername und Kennwort sind gespeichert. Gib sie neu ein, um sie zu ändern."
        else "Benutzername und Kennwort des IP-Telefons.",
        color = HaFarbe.TextLeise, fontSize = 18.sp
    )
    OutlinedTextField(benutzer, { benutzer = it }, label = { Text("Benutzername") },
        singleLine = true, modifier = Modifier.fillMaxWidth(), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
    OutlinedTextField(kennwort, { kennwort = it }, label = { Text("Kennwort") },
        singleLine = true, modifier = Modifier.fillMaxWidth(), visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password), textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
    HaKnopf("Speichern und anmelden", "Zugangsdaten verschlüsselt speichern und an der Fritzbox anmelden", KachelFarbe.Sprechen, Modifier.fillMaxWidth()) {
        a.sipZugangSpeichern(server, benutzer, kennwort); kennwort = ""
    }
    if (a.sipZugangDa) HaKnopf("Zugangsdaten löschen", "Zugangsdaten des IP-Telefons löschen", KachelFarbe.Rose, Modifier.fillMaxWidth()) { a.sipZugangLoeschen() }
}

@Composable
private fun NotrufAnsageEinstellung(a: Assistent) {
    var ansage by rememberSaveable { mutableStateOf(a.notrufAnsageText) }
    if (a.notrufAn) {
        Text("Notrufansage mit Name und Anschrift.", color = HaFarbe.TextLeise, fontSize = 18.sp)
        OutlinedTextField(ansage, { ansage = it }, label = { Text("Wer und wo") }, modifier = Modifier.fillMaxWidth(),
            textStyle = androidx.compose.ui.text.TextStyle(fontSize = 20.sp))
        HaKnopf("Notrufansage speichern", "Notrufansage speichern", KachelFarbe.Himmel, Modifier.fillMaxWidth()) { a.notrufAnsageSetzen(ansage) }
    }
}
