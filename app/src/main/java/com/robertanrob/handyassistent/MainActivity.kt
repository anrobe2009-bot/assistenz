package com.robertanrob.handyassistent

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.KeyEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.robertanrob.handyassistent.android.Assistent
import com.robertanrob.handyassistent.android.AssistentHalter
import com.robertanrob.handyassistent.android.AssistenzDienst
import com.robertanrob.handyassistent.android.EinstellungsAblage
import com.robertanrob.handyassistent.android.Geraet
import com.robertanrob.handyassistent.android.Protokollierer
import com.robertanrob.handyassistent.android.RechteAnfrage
import com.robertanrob.handyassistent.logik.KontaktRechte
import com.robertanrob.handyassistent.logik.Recht
import com.robertanrob.handyassistent.logik.PersoenlicheEinrichtung
import com.robertanrob.handyassistent.ui.HaApp

class MainActivity : ComponentActivity(), RechteAnfrage {
    private val rahmenErklaerung: String
        get() = "Darf ich den Statusrahmen auch auf dem Startbildschirm und über anderen Apps zeigen? " +
            "Öffne dafür die Einstellungen und erlaube der Handy-Assistenz, sich über anderen Apps einzublenden. " +
            "Ohne Freigabe siehst du den Rahmen in dieser App und hörst nach ${assistent.weckwortName} einen kurzen Ton."

    private lateinit var assistent: Assistent
    private var wartend: ((Boolean) -> Unit)? = null
    private var wartendesRecht: String? = null
    private lateinit var einstellungen: EinstellungsAblage
    private var ablaufGestartet = false
    private var startVorgemerkt = false
    private var kontaktFreigabeBeimStartPruefen = false
    private var grundAngesagt = false
    private var akkuFrageNachEinrichtung = false
    private var ausdruecklichGeoeffnet by mutableStateOf(false)
    private var ersteSchritteFertig by mutableStateOf(false)
    private var rahmenFrageOffen by mutableStateOf(false)
    /** Pro Start einmal fragen, solange die Freigabe fehlt (nicht nur einmal im Leben). */
    private var rahmenSchonGefragt by mutableStateOf(false)
    private var imVordergrund by mutableStateOf(false)

    private val anfrage = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { ergebnis ->
        val d = wartend
        val recht = wartendesRecht
        wartend = null
        wartendesRecht = null
        val erlaubt = ergebnis.isNotEmpty() && ergebnis.values.all { it }
        if (d != null) d(erlaubt)
        else if (recht != null) assistent.kontaktRechtErgebnisNachNeustart(recht, erlaubt)
    }

    private val kontaktFreigabe = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        assistent.rechteAktualisieren()
        val fehlt = fehlendeKontaktBerechtigungen()
        Protokollierer.ereignis(if (fehlt.isEmpty()) "kontakt_recht_erlaubt" else "kontakt_recht_abgelehnt")
        if (fehlt.any { !shouldShowRequestPermissionRationale(it) }) {
            android.app.AlertDialog.Builder(this)
                .setMessage(KontaktRechte.SPEICHERN_VERBOTEN)
                .setNegativeButton("Schließen", null)
                .setPositiveButton("App-Einstellungen") { _, _ ->
                    startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
                }
                .show()
        }
    }

    private fun fehlendeKontaktBerechtigungen() =
        KontaktRechte.benoetigt.filterNot { Geraet.hat(this, it) }.flatMap { Geraet.androidNamen(it) }

    private fun vorgemerkteKontaktFreigabeAnfragen() {
        if (!einstellungen.kontaktFreigabeVorgemerkt || wartendesRecht != null) return
        val fehlt = fehlendeKontaktBerechtigungen()
        einstellungen.kontaktFreigabeVorgemerkt = false
        if (fehlt.isEmpty()) return
        Protokollierer.ereignis("kontakt_recht_fenster_start")
        try {
            kontaktFreigabe.launch(fehlt.toTypedArray())
        } catch (e: Exception) {
            einstellungen.kontaktFreigabeVorgemerkt = true
            Protokollierer.fehler("kontakt_recht_fenster_fehler", e)
        }
    }

    override fun frage(recht: Recht, danach: (Boolean) -> Unit) {
        check(wartendesRecht == null)
        wartend = danach
        wartendesRecht = recht.name
        try {
            anfrage.launch(Geraet.androidNamen(recht).toTypedArray())
        } catch (e: Exception) {
            wartend = null
            wartendesRecht = null
            throw e
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        Protokollierer.init(applicationContext)
        assistent = AssistentHalter.hole(applicationContext)
        einstellungen = EinstellungsAblage(this)
        wartendesRecht = savedInstanceState?.getString("wartendes_recht")
        ausdruecklichGeoeffnet = savedInstanceState?.getBoolean("ausdruecklich_geoeffnet") == true
        rahmenFrageOffen = savedInstanceState?.getBoolean("rahmen_frage_offen") == true
        wunschLesen(intent)
        setContent {
            val einrichten = !assistent.pausiert && ersteSchritteFertig && assistent.einrichtung != PersoenlicheEinrichtung.FERTIG
            HaApp(assistent, einrichten = einrichten, onAkku = ::akkuAusnehmen, onDienst = ::dienstUmschalten,
                onDienstEnde = ::dienstBeenden, onRahmenFreigabe = ::rahmenEinstellungen)
            val klingelt = assistent.klingelTitel != null
            LaunchedEffect(assistent.anrufAnsicht, klingelt) {
                anrufUeberSperre(assistent.anrufAnsicht || klingelt)
                if (klingelt) assistent.klingelAnsichtGeoeffnet()
            }
            val einrichtung = assistent.einrichtung
            val einrichtungSichtbar = einrichten && imVordergrund && !klingelt &&
                !assistent.anrufAnsicht && assistent.erklaerungRecht == null
            LaunchedEffect(ersteSchritteFertig, einrichtungSichtbar, einrichtung) {
                if (einrichtungSichtbar) assistent.einrichtungStarten()
                else assistent.einrichtungAufnahmeBeenden()
                if (ersteSchritteFertig && akkuFrageNachEinrichtung && einrichtung == PersoenlicheEinrichtung.FERTIG) {
                    akkuFrageNachEinrichtung = false
                    if (assistent.akkuFrageNoetig()) assistent.akkuFrageOffen = true
                }
            }
            if (klingelt || einrichten) return@setContent
            val rahmenFragen = imVordergrund && ersteSchritteFertig &&
                assistent.statusrahmenAn && !assistent.rahmenFreigabe &&
                !rahmenSchonGefragt && !assistent.akkuFrageOffen &&
                assistent.erklaerungRecht == null && !assistent.klemmbrettFrage &&
                assistent.phase == Assistent.Phase.RUHE
            LaunchedEffect(rahmenFragen) {
                if (rahmenFragen && !rahmenFrageOffen) {
                    rahmenSchonGefragt = true
                    rahmenFrageOffen = true
                    assistent.sage(rahmenErklaerung)
                }
            }
            if (rahmenFrageOffen) {
                AlertDialog(
                    onDismissRequest = { rahmenFrageBeantworten(false) },
                    title = { Text("Statusrahmen über anderen Apps") },
                    text = { Text(rahmenErklaerung) },
                    confirmButton = {
                        TextButton(onClick = { rahmenFrageBeantworten(true) }) { Text("Einstellungen öffnen") }
                    },
                    dismissButton = {
                        TextButton(onClick = { rahmenFrageBeantworten(false) }) { Text("Nur in der App") }
                    }
                )
            }
            val grund = assistent.weckwortGrund()
            LaunchedEffect(ersteSchritteFertig, grund != null, rahmenFrageOffen, assistent.akkuFrageOffen, assistent.erklaerungRecht) {
                // Einmal pro Start ansagen, wenn das Weckwort nicht aktiv ist (ausser bei gewollter Pause).
                if (!grundAngesagt && ersteSchritteFertig && grund != null && !assistent.pausiert && !rahmenFrageOffen &&
                    !assistent.akkuFrageOffen && assistent.erklaerungRecht == null && assistent.phase == Assistent.Phase.RUHE
                ) {
                    grundAngesagt = true
                    assistent.sage(grund)
                }
            }
            val fertig = ersteSchritteFertig && assistent.dienstMikrofon &&
                assistent.modell == Assistent.Modell.DA && !assistent.pausiert &&
                !rahmenFragen && !rahmenFrageOffen &&
                !assistent.akkuFrageOffen && assistent.erklaerungRecht == null &&
                !assistent.klemmbrettFrage && assistent.wetterAnzeige == null &&
                !assistent.anrufAktiv && !assistent.notrufAktiv &&
                !(assistent.timerAnzeigeOffen && assistent.timerListe.isNotEmpty())
            LaunchedEffect(fertig, imVordergrund, assistent.bildschirmImHintergrund, ausdruecklichGeoeffnet) {
                if (fertig && imVordergrund) {
                    einstellungen.hintergrundEinrichten(ausdruecklichGeoeffnet) { moveTaskToBack(true) }
                }
            }
        }
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.action == KeyEvent.ACTION_DOWN && event.keyCode in listOf(
                KeyEvent.KEYCODE_VOLUME_DOWN, KeyEvent.KEYCODE_VOLUME_UP, KeyEvent.KEYCODE_VOLUME_MUTE
            ) && assistent.klingelnStoppen()) return true
        return super.dispatchKeyEvent(event)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        ausdruecklichGeoeffnet = true
        wunschLesen(intent)
        if (imVordergrund) vorgemerkteKontaktFreigabeAnfragen()
        AssistenzDienst.anzeigeGesehen(this)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString("wartendes_recht", wartendesRecht)
        outState.putBoolean("ausdruecklich_geoeffnet", ausdruecklichGeoeffnet)
        outState.putBoolean("rahmen_frage_offen", rahmenFrageOffen)
    }

    private fun wunschLesen(i: Intent?) {
        i?.getStringExtra("rahmen_probe")?.let { assistent.rahmenProbe(it) }
        val s = i?.getStringExtra("seite").orEmpty()
        if (s.isNotEmpty()) {
            ausdruecklichGeoeffnet = true
            assistent.wunschSeite = s
        }
        // Rueckkehr aus dem Browser nach der Anmeldung bei OpenRouter (handyassistent://openrouter?code=...)
        val d = i?.data
        if (d != null && d.scheme == "handyassistent") {
            ausdruecklichGeoeffnet = true
            if (assistent.einrichtung == PersoenlicheEinrichtung.FERTIG) assistent.wunschSeite = "einstellungen"
            assistent.openRouterRueckruf(d.toString())
            i.data = null
        }
    }

    override fun onStart() {
        super.onStart()
        kontaktFreigabeBeimStartPruefen = einstellungen.kontaktFreigabeVorgemerkt
        assistent.rechteAnfrage = this
        assistent.ansicht = window.decorView
    }

    override fun onStop() {
        super.onStop()
        assistent.rechteAnfrage = null
        assistent.ansicht = null
        assistent.ansichtVerlassen()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        // Die Zwischenablage darf Android nur lesen lassen, wenn das Fenster den Fokus hat.
        if (hasFocus && assistent.einrichtung == PersoenlicheEinrichtung.FERTIG) assistent.klemmbrettPruefen(ausdruecklich = false)
    }

    override fun onResume() {
        super.onResume()
        imVordergrund = true
        assistent.pauseEnde()
        AssistenzDienst.anzeigeGesehen(this)
        assistent.rechteAktualisieren()
        assistent.rahmenAktualisieren()
        if (kontaktFreigabeBeimStartPruefen) {
            kontaktFreigabeBeimStartPruefen = false
            vorgemerkteKontaktFreigabeAnfragen()
        }
        if (!ablaufGestartet) { ablaufGestartet = true; ersteSchritte() }
        vorgemerktenDienstStarten()
    }

    override fun onPause() {
        imVordergrund = false
        super.onPause()
    }

    private fun ersteSchritte() {
        assistent.braucheRecht(Recht.MIKROFON) { mikrofon ->
            startVorgemerkt = mikrofon
            vorgemerktenDienstStarten()
            if (einstellungen.hintergrundEingerichtet) {
                ersteSchritteFertig = true
                return@braucheRecht
            }
            // Alle weiteren Rechte nacheinander, jeweils mit gesprochener Erklaerung (Tablets: keine Telefon-Rechte).
            rechteNacheinander(com.robertanrob.handyassistent.logik.Ersteinrichtung.rechte(assistent.telefonart).drop(1))
        }
    }

    private fun rechteNacheinander(rest: List<Recht>) {
        if (rest.isEmpty()) { einrichtungAbschliessen(); return }
        assistent.braucheRecht(rest.first()) { rechteNacheinander(rest.drop(1)) }
    }

    private fun vorgemerktenDienstStarten() {
        if (!imVordergrund || !startVorgemerkt) return
        startVorgemerkt = false
        if (!assistent.dienstMikrofon) AssistenzDienst.starte(this)
    }

    private fun einrichtungAbschliessen() {
        assistent.anrufBeobachtungPruefen()
        akkuFrageNachEinrichtung = true
        ersteSchritteFertig = true
    }

    private fun dienstUmschalten() {
        when {
            assistent.pausiert -> {
                assistent.pauseSetzen(false)
                if (!assistent.dienstMikrofon) AssistenzDienst.starte(this)
            }
            !assistent.dienstMikrofon -> {
                assistent.braucheRecht(Recht.MIKROFON) { ok -> if (ok) AssistenzDienst.starte(this) }
            }
            else -> assistent.pauseUmschalten()
        }
    }

    private fun dienstBeenden() { stopService(Intent(this, AssistenzDienst::class.java)) }

    /** Waehrend eines Anrufs auch bei gesperrtem Bildschirm zeigen und den Bildschirm einschalten. */
    private fun anrufUeberSperre(an: Boolean) {
        if (android.os.Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(an); setTurnScreenOn(an) }
    }

    private fun rahmenFrageBeantworten(einstellungenOeffnen: Boolean) {
        rahmenFrageOffen = false
        if (einstellungenOeffnen) rahmenEinstellungen()
    }

    private fun rahmenEinstellungen() {
        einstellungen.rahmenFreigabeGefragt = true
        runCatching {
            startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
        }.onFailure { Protokollierer.fehler("statusrahmen_freigabe", it) }
    }

    private fun akkuAusnehmen() {
        try {
            startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
        } catch (e: Exception) {
            runCatching { startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
        }
    }
}
