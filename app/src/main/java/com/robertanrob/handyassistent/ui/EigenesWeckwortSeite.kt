package com.robertanrob.handyassistent.ui

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.os.Handler
import android.os.Looper
import android.view.accessibility.AccessibilityManager
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.robertanrob.handyassistent.android.Assistent
import com.robertanrob.handyassistent.android.AufnahmeErgebnis
import com.robertanrob.handyassistent.android.EigenesWeckwortAblage
import com.robertanrob.handyassistent.android.EigenesWeckwortAufnahme
import com.robertanrob.handyassistent.android.EigenesWeckwortDateien
import com.robertanrob.handyassistent.android.EinstellungsAblage
import com.robertanrob.handyassistent.android.OnnxMerkmalsQuelle
import com.robertanrob.handyassistent.android.Protokollierer
import com.robertanrob.handyassistent.android.eigeneScores
import com.robertanrob.handyassistent.logik.AblaufPhase
import com.robertanrob.handyassistent.logik.EigenesWeckwortAblauf
import com.robertanrob.handyassistent.logik.EigenesWeckwortModell
import com.robertanrob.handyassistent.logik.EigenesWeckwortTraining
import com.robertanrob.handyassistent.logik.WeckwortTestAuswertung

/** Hält den offenen Ablauf, solange der Prozess lebt: er übersteht Drehen und Schriftgrößenwechsel. */
object EigenesWeckwortHalter {
    var aktuell by mutableStateOf<EigenesWeckwortSitzung?>(null)
}

/**
 * Ein Anlern-Ablauf: Zustandsautomat, Aufnahmen (nur im Arbeitsspeicher), Training, Test. Alles wird gesprochen (Stimme der App).
 * Das Mikrofon wird nur nach dem Antippen einer Aufnahme-Taste geöffnet. Alle Aufrufe auf dem Hauptthread.
 */
class EigenesWeckwortSitzung(private val a: Assistent, kontext: Context) {
    private val context = kontext.applicationContext
    private val haupt = Handler(Looper.getMainLooper())
    val ablauf = EigenesWeckwortAblauf()

    var schritt by mutableStateOf(AblaufPhase.NAME); private set
    var text by mutableStateOf(""); private set
    var beschaeftigt by mutableStateOf(false); private set
    var rufeZahl by mutableStateOf(0); private set
    var fertig by mutableStateOf(false); private set

    private companion object {
        /** Kurze Pause zwischen zwei Rufen der automatischen Folge. */
        const val PAUSE_MS = 400L
    }

    private var offen = true
    private var epoche = 0
    private var aufEpoche = 0
    private var sprechGen = 0
    private var aufnahmeLaeuft = false
    private var rechnet = false
    private var spaeterSchliessen = false
    private var trainSchritte = 0
    private val rufAudio = ArrayList<ShortArray>()
    private var gegenAudio: ShortArray? = null
    private var modell: EigenesWeckwortModell? = null
    @Volatile private var quelle: OnnxMerkmalsQuelle? = null

    // Während der Ablauf offen ist, bleibt das Mithören pausiert; zurückgegeben wird es erst in beenden().
    private val aufnahme = EigenesWeckwortAufnahme(this.context, { a.schleifePausieren() }, { if (!offen) a.schleifeFortsetzen() })

    fun starten() {
        a.schleifePausieren()
        zeige(ablauf.start())
    }

    private fun zeige(s: EigenesWeckwortAblauf.Schritt, danach: (() -> Unit)? = null) {
        schritt = s.phase
        text = s.text
        rufeZahl = ablauf.rufe
        sprich(s.text, danach)
    }

    /** Spricht mit der Stimme der App. Ist die Assistenz pausiert oder kommt das Ende nie, läuft [danach] trotzdem weiter. */
    private fun sprich(t: String, danach: (() -> Unit)? = null) {
        val gen = ++sprechGen
        var erledigt = false
        val weiter = Runnable {
            if (!erledigt && gen == sprechGen) {
                erledigt = true
                danach?.invoke()
            }
        }
        if (a.pausiert) {
            if (danach != null) haupt.post(weiter)
            return
        }
        a.sage(t) { weiter.run() }
        if (danach != null) haupt.postDelayed(weiter, 5000L + t.length * 120L)
    }

    private fun aufnehmenMit(samples: Int, ep: Int, ergebnis: (AufnahmeErgebnis) -> Unit) {
        val aep = ++aufEpoche
        aufnahmeLaeuft = true
        aufnahme.aufnehmen(samples) { res ->
            if (ep != epoche || aep != aufEpoche) return@aufnehmen
            aufnahmeLaeuft = false
            ergebnis(res)
        }
    }

    /** Name der Taste, die in der aktuellen Phase die Aufnahme startet; die Ansagen nennen sie. */
    private fun tasteDerPhase(): String = when (schritt) {
        AblaufPhase.RUFE -> "Ruf aufnehmen"
        AblaufPhase.GEGENBEISPIEL -> "20 Sekunden aufnehmen"
        AblaufPhase.TEST -> "Test starten"
        else -> "die Taste"
    }

    private fun aufnahmeFehler(t: String) {
        beschaeftigt = false
        text = "$t Tippe noch einmal auf ${tasteDerPhase()}."
        sprich(text)
    }

    // ── Name und Rufe ────────────────────────────────────────────────────

    fun nameAbgeben(eingabe: String) {
        if (beschaeftigt || ablauf.phase != AblaufPhase.NAME) return
        zeige(ablauf.nameGenannt(eingabe))
    }

    fun rufAufnehmen() {
        if (beschaeftigt || ablauf.phase != AblaufPhase.RUFE) return
        beschaeftigt = true
        // Ein Tippen startet die ganze Folge: mehrere Rufe nacheinander, ohne weiteres Tippen.
        rufFolge(epoche, ablauf.rufZiel())
    }

    private fun rufFolge(ep: Int, ziel: Int) {
        if (ep != epoche) return
        if (ablauf.rufe >= ziel) {
            beschaeftigt = false
            weiter()
            return
        }
        val n = ablauf.rufe + 1
        text = EigenesWeckwortAblauf.testRufAnsage(n)
        sprich(text) {
            if (ep == epoche) aufnehmenMit(EigenesWeckwortAblauf.RUF_SAMPLES, ep) { res ->
                when (res) {
                    is AufnahmeErgebnis.Fertig -> {
                        val vorher = ablauf.rufe
                        val s = ablauf.rufAufgenommen(res.audio)
                        if (ablauf.rufe > vorher) {
                            rufAudio.add(res.audio)
                            rufeZahl = ablauf.rufe
                            haupt.postDelayed({ rufFolge(ep, ziel) }, PAUSE_MS)
                        } else {
                            // Nichts gehört: die Folge hält an, die Ansage nennt die Taste.
                            beschaeftigt = false
                            zeige(s)
                        }
                    }
                    is AufnahmeErgebnis.Fehler -> aufnahmeFehler(res.text)
                    AufnahmeErgebnis.Abgebrochen -> beschaeftigt = false
                }
            }
        }
    }

    fun weiter() {
        if (beschaeftigt) return
        val s = ablauf.weiter()
        zeige(s)
        if (s.phase == AblaufPhase.TRAINIEREN) starteTraining()
    }

    // ── Gegenbeispiel ────────────────────────────────────────────────────

    fun gegenAufnehmen() {
        if (beschaeftigt || ablauf.phase != AblaufPhase.GEGENBEISPIEL) return
        beschaeftigt = true
        val ep = epoche
        text = "Nach dem Piepton sprichst du 20 Sekunden ganz normal, aber ohne dein Weckwort."
        sprich(text) {
            if (ep == epoche) aufnehmenMit(EigenesWeckwortAblauf.GEGEN_SAMPLES, ep) { res ->
                when (res) {
                    is AufnahmeErgebnis.Fertig -> {
                        val s = ablauf.gegenbeispielAufgenommen(res.audio)
                        beschaeftigt = false
                        if (s.phase == AblaufPhase.TRAINIEREN) {
                            // Beim Nachtrainieren kommt die neue Aufnahme zur alten dazu.
                            gegenAudio = gegenAudio?.let { it + res.audio } ?: res.audio
                            zeige(s)
                            starteTraining()
                        } else zeige(s)
                    }
                    is AufnahmeErgebnis.Fehler -> aufnahmeFehler(res.text)
                    AufnahmeErgebnis.Abgebrochen -> beschaeftigt = false
                }
            }
        }
    }

    // ── Training ─────────────────────────────────────────────────────────

    private fun starteTraining() {
        val gegen = gegenAudio ?: return
        val rufe = rufAudio.toList()
        val wort = ablauf.wort
        val ep = epoche
        beschaeftigt = true
        trainSchritte = 0
        rechnet = true
        Thread {
            var m: EigenesWeckwortModell? = null
            try {
                val q = quelle ?: OnnxMerkmalsQuelle(context).also { quelle = it }
                m = EigenesWeckwortTraining.trainiere(wort, rufe, gegen, q, { audio -> q.merkmaleReihe(audio) }) { z ->
                    haupt.post {
                        if (ep == epoche) {
                            trainSchritte++
                            // Die gesprochene Ansage bleibt stehen, der Fortschritt kommt als Zahl dazu.
                            text = "${ablauf.wiederholen().text} Fortschritt: $trainSchritte von 3."
                        }
                    }
                }
            } catch (e: Throwable) {
                Protokollierer.fehler("eigen_training_seite", e)
            }
            val ergebnis = m
            haupt.post { trainingEnde(ep, ergebnis) }
        }.also { it.isDaemon = true; it.name = "ha-eigen-lernen"; it.start() }
    }

    private fun rechnenEnde() {
        rechnet = false
        if (spaeterSchliessen) {
            spaeterSchliessen = false
            quelle?.close()
            quelle = null
        }
    }

    private fun trainingEnde(ep: Int, m: EigenesWeckwortModell?) {
        rechnenEnde()
        if (ep != epoche) return
        beschaeftigt = false
        if (m != null) {
            modell = m
            // Nach der Vorwarnung startet der Test von selbst, ohne weiteres Tippen.
            zeige(ablauf.trainingFertig()) { testStarten() }
        } else {
            gegenAudio = null
            zeige(ablauf.trainingFehlgeschlagen())
        }
    }

    // ── Test ─────────────────────────────────────────────────────────────

    fun testStarten() {
        if (beschaeftigt || ablauf.phase != AblaufPhase.TEST) return
        val m = modell ?: return
        val q = quelle ?: return
        beschaeftigt = true
        testRuf(epoche, m, q, 1, ArrayList())
    }

    private fun testRuf(ep: Int, m: EigenesWeckwortModell, q: OnnxMerkmalsQuelle, n: Int, scores: MutableList<List<Double>>) {
        if (ep != epoche) return
        if (n > WeckwortTestAuswertung.TEST_RUFE) {
            testHintergrund(ep, m, q, scores)
            return
        }
        text = "Ruf $n. Sag dein Wort."
        sprich(text) {
            if (ep == epoche) aufnehmenMit(WeckwortTestAuswertung.TEST_RUF_SAMPLES, ep) { res ->
                when (res) {
                    is AufnahmeErgebnis.Fertig -> rechneScores(ep, m, q, res.audio) { sc ->
                        scores.add(sc)
                        testRuf(ep, m, q, n + 1, scores)
                    }
                    is AufnahmeErgebnis.Fehler -> testFehler(res.text)
                    AufnahmeErgebnis.Abgebrochen -> beschaeftigt = false
                }
            }
        }
    }

    private fun testHintergrund(ep: Int, m: EigenesWeckwortModell, q: OnnxMerkmalsQuelle, rufScores: List<List<Double>>) {
        text = EigenesWeckwortAblauf.HINTERGRUND_ANSAGE
        sprich(text) {
            if (ep == epoche) aufnehmenMit(WeckwortTestAuswertung.HINTERGRUND_SAMPLES, ep) { res ->
                when (res) {
                    is AufnahmeErgebnis.Fertig -> rechneScores(ep, m, q, res.audio) { sc ->
                        // Die Schwelle kommt aus der Empfindlichkeit dieses Geräts, wie bei den festen Wörtern.
                        val e = WeckwortTestAuswertung.auswerten(rufScores, sc, a.schwelle.toDouble())
                        beschaeftigt = false
                        val s = ablauf.testErgebnis(e.treffer, e.fehlalarme, e.rufe)
                        zeige(s)
                    }
                    is AufnahmeErgebnis.Fehler -> testFehler(res.text)
                    AufnahmeErgebnis.Abgebrochen -> beschaeftigt = false
                }
            }
        }
    }

    private fun rechneScores(ep: Int, m: EigenesWeckwortModell, q: OnnxMerkmalsQuelle, audio: ShortArray, weiter: (List<Double>) -> Unit) {
        rechnet = true
        Thread {
            val sc = try {
                eigeneScores(q, m, audio)
            } catch (e: Throwable) {
                Protokollierer.fehler("eigen_test_scores", e)
                null
            }
            haupt.post {
                rechnenEnde()
                if (ep == epoche) {
                    if (sc == null) testFehler("Der Test hat nicht geklappt.") else weiter(sc)
                }
            }
        }.also { it.isDaemon = true; it.name = "ha-eigen-test"; it.start() }
    }

    private fun testFehler(t: String) {
        beschaeftigt = false
        zeige(EigenesWeckwortAblauf.Schritt(AblaufPhase.TEST, "$t Tippe auf Test starten, um es noch einmal zu versuchen."))
    }

    // ── Ergebnis ─────────────────────────────────────────────────────────

    fun uebernehmen() {
        if (beschaeftigt || ablauf.phase != AblaufPhase.ERGEBNIS) return
        val m = modell ?: return
        if (!a.eigenesWeckwortUebernehmen(m)) {
            // Der Assistent hat den Grund schon gesagt.
            text = "Das Weckwort konnte nicht übernommen werden. Du kannst es noch einmal versuchen oder verwerfen."
            return
        }
        ablauf.uebernehmen()
        val t = "Fertig, dein Weckwort ist ${ablauf.wort}."
        schritt = AblaufPhase.UEBERNOMMEN
        text = t
        sprich(t) { beenden() }
    }

    fun nachtrainieren() {
        if (beschaeftigt || ablauf.phase != AblaufPhase.ERGEBNIS) return
        val e = ablauf.ergebnis
        // Viele Treffer, aber Fehlalarme: ein neues Gegenbeispiel hilft. Sonst helfen weitere Rufe.
        val mitGegenbeispiel = e != null && e.fehlalarme > 0 && e.treffer >= 7
        zeige(ablauf.nachtrainieren(mitGegenbeispiel))
    }

    fun verwerfen() {
        if (beschaeftigt || ablauf.phase != AblaufPhase.ERGEBNIS) return
        val s = ablauf.verwerfen()
        schritt = s.phase
        text = s.text
        sprich(s.text) { beenden() }
    }

    // ── Abbruch und Ende ─────────────────────────────────────────────────

    /** Taste Abbrechen und Systemzurück: bricht ab, sagt es und kehrt zur Übersicht zurück. */
    fun abbrechen() {
        if (!offen || schritt == AblaufPhase.UEBERNOMMEN || schritt == AblaufPhase.ABGEBROCHEN) return
        epoche++
        aufEpoche++
        aufnahmeLaeuft = false
        aufnahme.abbrechen()
        beschaeftigt = false
        val s = ablauf.abbrechen()
        schritt = s.phase
        text = s.text
        sprich(s.text) { beenden() }
    }

    /** Seite verlassen oder Bildschirm aus: sofort und still beenden, Mikrofon frei, Mithören läuft wieder. */
    fun stillBeenden() {
        if (!offen) return
        epoche++
        aufEpoche++
        aufnahmeLaeuft = false
        aufnahme.abbrechen()
        beschaeftigt = false
        beenden()
    }

    /** Drehen oder Schriftwechsel: nur eine laufende Aufnahme bricht ab, der Ablauf bleibt offen. */
    fun aufnahmeUnterbrechen() {
        if (!offen || !aufnahmeLaeuft) return
        aufEpoche++
        aufnahmeLaeuft = false
        aufnahme.abbrechen()
        beschaeftigt = false
        text = "Die Aufnahme wurde unterbrochen. Tippe noch einmal auf ${tasteDerPhase()}."
        sprich(text)
    }

    private fun beenden() {
        if (!offen) return
        offen = false
        epoche++
        rufAudio.clear()
        gegenAudio = null
        modell = null
        if (rechnet) spaeterSchliessen = true else {
            quelle?.close()
            quelle = null
        }
        aufnahme.sitzungBeenden()
        a.schleifeFortsetzen()
        fertig = true
    }
}

private fun Context.aktivitaet(): Activity? {
    var c: Context? = this
    while (c is ContextWrapper) {
        if (c is Activity) return c
        c = c.baseContext
    }
    return null
}

/** Ist TalkBack (Sprachausgabe der Bedienungshilfe) an? Nur dann bekommt die Statuszeile eine Live-Region, sonst sprächen zwei Stimmen. */
@Composable
internal fun talkBackAktiv(): Boolean {
    val context = LocalContext.current
    val am = remember { context.getSystemService(Context.ACCESSIBILITY_SERVICE) as AccessibilityManager }
    var an by remember { mutableStateOf(am.isEnabled && am.isTouchExplorationEnabled) }
    DisposableEffect(am) {
        val hoerer = AccessibilityManager.TouchExplorationStateChangeListener { an = am.isEnabled && it }
        am.addTouchExplorationStateChangeListener(hoerer)
        onDispose { am.removeTouchExplorationStateChangeListener(hoerer) }
    }
    return an
}

@Composable
private fun SeitenRahmen(modifier: Modifier = Modifier, inhalt: @Composable ColumnScope.() -> Unit) {
    Box(modifier.fillMaxSize().verticalScroll(rememberScrollState()), contentAlignment = Alignment.TopCenter) {
        Column(
            Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            content = inhalt
        )
    }
}

@Composable
private fun GrosserKnopf(text: String, beschreibung: String, farbe: KachelFarbe, gesperrt: Boolean = false, onClick: () -> Unit) {
    HaKnopf(
        text, if (gesperrt) "$beschreibung. Gerade gesperrt." else beschreibung,
        if (gesperrt) KachelFarbe.Nebel else farbe,
        Modifier.fillMaxWidth().heightIn(min = 64.dp)
    ) { if (!gesperrt) onClick() }
}

private fun titelFuer(p: AblaufPhase): String = when (p) {
    AblaufPhase.NAME -> "Schritt 1: Name des Weckworts"
    AblaufPhase.RUFE -> "Schritt 2: Rufe aufnehmen"
    AblaufPhase.GEGENBEISPIEL -> "Schritt 3: Aufnahme ohne dein Wort"
    AblaufPhase.TRAINIEREN -> "Schritt 4: Ich lerne dein Wort"
    AblaufPhase.TEST -> "Schritt 5: Test"
    AblaufPhase.ERGEBNIS -> "Ergebnis des Tests"
    AblaufPhase.UEBERNOMMEN -> "Fertig"
    AblaufPhase.ABGEBROCHEN -> "Abgebrochen"
}

/** Die Seite "Eigenes Weckwort": Übersicht und geführter Anlern-Ablauf. Systemzurück kehrt zur Weckwort-Unterseite zurück. */
@Composable
fun EigenesWeckwortSeite(a: Assistent, zurueck: () -> Unit) {
    val context = LocalContext.current
    val sitzung = EigenesWeckwortHalter.aktuell
    var imAblauf by rememberSaveable { mutableStateOf(false) }
    val talkBack = talkBackAktiv()

    // Der Prozess war beendet, die Aufnahmen sind weg: von vorn beginnen.
    LaunchedEffect(Unit) {
        if (imAblauf && EigenesWeckwortHalter.aktuell == null) {
            imAblauf = false
            a.sage("Bitte noch einmal von vorn.")
        }
    }
    if (sitzung != null) {
        LaunchedEffect(sitzung.fertig) {
            if (sitzung.fertig) {
                EigenesWeckwortHalter.aktuell = null
                imAblauf = false
            }
        }
        AblaufAnsicht(sitzung, talkBack)
    } else {
        Uebersicht(a, talkBack, zurueck) {
            if (!EigenesWeckwortDateien.gemeinsamDa(context)) {
                a.sage("Die Erkennungsmodelle fehlen noch. Lade zuerst das Modell für Alexa herunter, in den Weckwort-Einstellungen.")
            } else {
                val neu = EigenesWeckwortSitzung(a, context)
                EigenesWeckwortHalter.aktuell = neu
                imAblauf = true
                neu.starten()
            }
        }
    }
}

@Composable
private fun Uebersicht(a: Assistent, talkBack: Boolean, zurueck: () -> Unit, anlernen: () -> Unit) {
    val context = LocalContext.current
    var rueckfrage by rememberSaveable { mutableStateOf(false) }
    val name = a.eigenName.takeIf { it.isNotBlank() }?.let { a.eigenesWeckwortName() }
    val aktiv = a.eigenAktiv
    val kopfFokus = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { kopfFokus.requestFocus() } }
    BackHandler(true) { if (rueckfrage) rueckfrage = false else zurueck() }
    val status = when {
        name == null -> "Kein eigenes Weckwort angelernt."
        aktiv -> "Eigenes Weckwort: $name, wird verwendet."
        else -> "Eigenes Weckwort: $name, wird nicht verwendet."
    }
    SeitenRahmen(Modifier.wischZurueck(!talkBack, zurueck)) {
        // Zurück steht als Erstes; während der Rückfrage entscheidet nur Ja oder Nein.
        if (!(rueckfrage && name != null)) {
            GrosserKnopf("Zurück", "Zurück zu den Weckwort-Einstellungen", KachelFarbe.Nebel, onClick = zurueck)
        }
        Text(
            "Eigenes Weckwort", color = HaFarbe.Text, fontSize = 28.sp,
            modifier = Modifier.focusRequester(kopfFokus).focusable().semantics { heading() }
        )
        Text(
            status, color = HaFarbe.Text, fontSize = 24.sp,
            modifier = Modifier.fillMaxWidth().semantics { if (talkBack) liveRegion = LiveRegionMode.Polite }
        )
        if (rueckfrage && name != null) {
            Text("Soll ich dein eigenes Weckwort $name wirklich entfernen?", color = HaFarbe.Text, fontSize = 22.sp)
            GrosserKnopf("Ja, entfernen", "Ja, eigenes Weckwort entfernen", KachelFarbe.Rose) {
                rueckfrage = false
                a.eigenesWeckwortEntfernen()
            }
            GrosserKnopf("Nein, behalten", "Nein, das eigene Weckwort behalten", KachelFarbe.Weiss) {
                rueckfrage = false
                a.sage("Gut, ich behalte es.")
            }
        } else {
            GrosserKnopf("Neues Weckwort anlernen", "Neues Weckwort anlernen. Ich führe dich Schritt für Schritt mit der Stimme.", KachelFarbe.Sprechen, onClick = anlernen)
            if (name != null && !aktiv) {
                GrosserKnopf("Eigenes Weckwort verwenden", "Eigenes Weckwort $name verwenden", KachelFarbe.Himmel) {
                    val pfad = EigenesWeckwortAblage(context).aktuellerPfad(EinstellungsAblage(context))
                    val gelesen = pfad?.let { EigenesWeckwortAblage(context).laden(it) }
                    if (gelesen == null) a.sage("Das eigene Weckwort konnte nicht gelesen werden. Bitte lerne es neu an.")
                    else if (a.eigenesWeckwortUebernehmen(gelesen)) a.sage("Ich höre jetzt auf $name.")
                }
            }
            if (name != null) {
                GrosserKnopf("Eigenes Weckwort entfernen", "Eigenes Weckwort entfernen. Ich frage vorher noch einmal nach.", KachelFarbe.Rose) {
                    rueckfrage = true
                    a.sage("Soll ich dein eigenes Weckwort $name wirklich entfernen? Tippe auf Ja, entfernen, oder auf Nein, behalten.")
                }
            }
        }
    }
}

@Composable
private fun AblaufAnsicht(s: EigenesWeckwortSitzung, talkBack: Boolean) {
    val context = LocalContext.current
    val aktivitaet = remember(context) { context.aktivitaet() }
    val lebenszyklus = LocalLifecycleOwner.current.lifecycle
    var nameEingabe by rememberSaveable { mutableStateOf("") }
    val kopfFokus = remember { FocusRequester() }

    // Seite verlassen oder Bildschirm aus: beenden. Drehen: nur eine laufende Aufnahme abbrechen.
    DisposableEffect(s, lebenszyklus) {
        val beobachter = LifecycleEventObserver { _, ereignis ->
            if (ereignis == Lifecycle.Event.ON_STOP) {
                if (aktivitaet?.isChangingConfigurations == true) s.aufnahmeUnterbrechen() else s.stillBeenden()
            }
        }
        lebenszyklus.addObserver(beobachter)
        onDispose {
            lebenszyklus.removeObserver(beobachter)
            if (aktivitaet?.isChangingConfigurations == true) s.aufnahmeUnterbrechen() else s.stillBeenden()
        }
    }
    LaunchedEffect(s.schritt) { runCatching { kopfFokus.requestFocus() } }
    BackHandler(true) { s.abbrechen() }

    SeitenRahmen {
        if (s.schritt != AblaufPhase.UEBERNOMMEN && s.schritt != AblaufPhase.ABGEBROCHEN) {
            GrosserKnopf("Abbrechen", "Abbrechen. Beendet das Anlernen und gibt das Mikrofon frei.", KachelFarbe.Weiss) { s.abbrechen() }
        }
        Text(
            titelFuer(s.schritt), color = HaFarbe.Text, fontSize = 28.sp,
            modifier = Modifier.focusRequester(kopfFokus).focusable().semantics { heading() }
        )
        Text(
            s.text, color = HaFarbe.Text, fontSize = 24.sp,
            modifier = Modifier.fillMaxWidth().semantics { if (talkBack) liveRegion = LiveRegionMode.Polite }
        )
        val gesperrt = s.beschaeftigt
        when (s.schritt) {
            AblaufPhase.NAME -> {
                OutlinedTextField(
                    nameEingabe, { nameEingabe = it }, singleLine = true,
                    label = { Text("Name des Weckworts") },
                    textStyle = TextStyle(fontSize = 24.sp),
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                    keyboardActions = KeyboardActions(onDone = { s.nameAbgeben(nameEingabe) }),
                    modifier = Modifier.fillMaxWidth()
                )
                GrosserKnopf("Weiter", "Weiter. Name übernehmen und mit den Rufen beginnen.", KachelFarbe.Sprechen, gesperrt) { s.nameAbgeben(nameEingabe) }
            }
            AblaufPhase.RUFE -> {
                GrosserKnopf("Ruf aufnehmen", "Ruf aufnehmen. Ich nehme mehrere Rufe nacheinander auf, jeweils nach einem Piepton.", KachelFarbe.Sprechen, gesperrt) { s.rufAufnehmen() }
                if (s.rufeZahl >= EigenesWeckwortAblauf.MIN_RUFE) {
                    GrosserKnopf("Weiter", "Weiter. Zur Aufnahme ohne dein Wort.", KachelFarbe.Himmel, gesperrt) { s.weiter() }
                }
            }
            AblaufPhase.GEGENBEISPIEL ->
                GrosserKnopf("20 Sekunden aufnehmen", "20 Sekunden aufnehmen. Nach dem Ton sprichst du normal, ohne dein Weckwort.", KachelFarbe.Sprechen, gesperrt) { s.gegenAufnehmen() }
            AblaufPhase.TRAINIEREN ->
                GrosserKnopf("Ich lerne, bitte warten", "Ich lerne dein Wort, bitte warten", KachelFarbe.Nebel, true) {}
            AblaufPhase.TEST ->
                GrosserKnopf("Test starten", "Test starten. Zehn Rufe, danach 20 Sekunden ohne dein Wort.", KachelFarbe.Sprechen, gesperrt) { s.testStarten() }
            AblaufPhase.ERGEBNIS -> {
                GrosserKnopf("Übernehmen", "Übernehmen. Dieses Weckwort ab jetzt verwenden.", KachelFarbe.Sprechen, gesperrt) { s.uebernehmen() }
                GrosserKnopf("Nachtrainieren", "Nachtrainieren. Weitere Aufnahmen hinzufügen und neu lernen.", KachelFarbe.Himmel, gesperrt) { s.nachtrainieren() }
                GrosserKnopf("Verwerfen", "Verwerfen. Das bisherige Weckwort bleibt.", KachelFarbe.Rose, gesperrt) { s.verwerfen() }
            }
            AblaufPhase.UEBERNOMMEN, AblaufPhase.ABGEBROCHEN -> Unit
        }
    }
}
