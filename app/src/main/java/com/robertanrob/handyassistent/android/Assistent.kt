package com.robertanrob.handyassistent.android

import android.provider.Settings
import com.robertanrob.handyassistent.logik.Anzeigeart
import com.robertanrob.handyassistent.logik.Pegel
import com.robertanrob.handyassistent.logik.Rahmenbild
import com.robertanrob.handyassistent.logik.Rahmenphase
import com.robertanrob.handyassistent.logik.Statusrahmen

import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.speech.SpeechRecognizer
import android.view.HapticFeedbackConstants
import android.view.View
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.robertanrob.handyassistent.logik.Aktion
import com.robertanrob.handyassistent.logik.Befehl
import com.robertanrob.handyassistent.logik.Duckung
import com.robertanrob.handyassistent.logik.Entscheidung
import com.robertanrob.handyassistent.logik.Faehigkeiten
import com.robertanrob.handyassistent.logik.FesteBefehle
import com.robertanrob.handyassistent.logik.Gedaechtnis
import com.robertanrob.handyassistent.logik.Pausenbefehl
import com.robertanrob.handyassistent.logik.Gespraechsmodus
import com.robertanrob.handyassistent.logik.Kontakt
import com.robertanrob.handyassistent.logik.KontaktAnzeige
import com.robertanrob.handyassistent.logik.KontaktAnzeigeLogik
import com.robertanrob.handyassistent.logik.KontaktDialog
import com.robertanrob.handyassistent.logik.KontaktDialog.Abbruchgrund
import com.robertanrob.handyassistent.logik.KontaktRechte
import com.robertanrob.handyassistent.logik.Lage
import com.robertanrob.handyassistent.logik.OpenRouterAnmeldung
import com.robertanrob.handyassistent.logik.LlmKern
import com.robertanrob.handyassistent.logik.Netzsuche
import com.robertanrob.handyassistent.logik.RadioKern
import com.robertanrob.handyassistent.logik.Recht
import com.robertanrob.handyassistent.logik.Sprache
import com.robertanrob.handyassistent.logik.Einkauf
import com.robertanrob.handyassistent.logik.Kette
import com.robertanrob.handyassistent.logik.KetteAussen
import com.robertanrob.handyassistent.logik.KetteHandle
import com.robertanrob.handyassistent.logik.NotrufKonfig
import com.robertanrob.handyassistent.logik.NotrufKontakt
import com.robertanrob.handyassistent.logik.NotrufSchritt
import com.robertanrob.handyassistent.logik.Notruf
import com.robertanrob.handyassistent.logik.Notrufkette
import com.robertanrob.handyassistent.logik.PersoenlicheEinrichtung
import com.robertanrob.handyassistent.logik.WetterKern
import com.robertanrob.handyassistent.logik.Verlauf
import com.robertanrob.handyassistent.logik.Weckeintrag
import com.robertanrob.handyassistent.logik.Weg
import com.robertanrob.handyassistent.logik.NotrufAnsage
import com.robertanrob.handyassistent.logik.SipAnleitung
import com.robertanrob.handyassistent.logik.SipAnsage
import com.robertanrob.handyassistent.logik.SipEnde
import com.robertanrob.handyassistent.logik.SipFehler
import com.robertanrob.handyassistent.logik.SipModus
import com.robertanrob.handyassistent.logik.SipRegie
import com.robertanrob.handyassistent.logik.SipZugang
import com.robertanrob.handyassistent.logik.Telefonart
import com.robertanrob.handyassistent.logik.Telefonweg
import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import com.robertanrob.handyassistent.logik.EigeneAuswahl
import com.robertanrob.handyassistent.logik.EigenerName
import com.robertanrob.handyassistent.logik.EigenesWeckwortModell
import com.robertanrob.handyassistent.logik.WeckwortEntscheider
import com.robertanrob.handyassistent.logik.Zeitleser
import com.robertanrob.handyassistent.logik.Zuordnungsliste
import java.time.LocalDateTime
import java.time.ZoneId
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/** Die Activity fragt die Berechtigung beim System an und meldet das Ergebnis. */
interface RechteAnfrage {
    fun frage(recht: Recht, danach: (Boolean) -> Unit)
}

/**
 * Die Steuerzentrale: Weckwort, Zuhoeren, Verstehen, Handeln, Ansagen. Lebt im Prozess, solange er lebt; der Hintergrunddienst haelt
 * den Prozess am Leben, die Oberflaeche liest nur den Zustand. Alle Aufrufe auf dem Hauptthread.
 */
class Assistent(contextRoh: Context) {
    enum class Phase { RUHE, HOERT, DENKT }
    companion object {
        const val NOTRUF_HINWEIS = "Die Handy-Assistenz ersetzt keinen Hausnotruf."
    }

    enum class Modell { FEHLT, LAEDT, DA, FEHLER }

    private val context: Context = contextRoh.applicationContext
    private val haupt = Handler(Looper.getMainLooper())

    private val einstellungen = EinstellungsAblage(context)
    var weckwort by mutableStateOf(einstellungen.weckwort); private set
    /** Das selbst trainierte Weckwort dieses Geräts gilt (dann ist [weckwort] nur der Rückfall Alexa). */
    var eigenAktiv by mutableStateOf(einstellungen.weckwortWahl is EigeneAuswahl.Wahl.Eigen); private set
    var eigenName by mutableStateOf(einstellungen.eigenName); private set
    /** Solange der Trainingsdialog aufnimmt, bleibt das Mikrofon der Weckwort-Schleife frei. */
    private var schleifeGesperrt = false
    private val eigenAblage = EigenesWeckwortAblage(context)
    val weckwortName: String get() = if (eigenAktiv) eigenName else weckwort.anzeige
    private val modellKaputt: Boolean get() = !eigenAktiv && weckwort in modellFehler
    /** Der Name des eigenen Weckworts, solange es gilt; sonst null (dann gilt der Name des festen Wortes). */
    private val eigenNameAktiv: String? get() = if (eigenAktiv) eigenName else null
    var weckwortDownload by mutableStateOf<WeckwortAuswahl?>(null); private set
    var weckwortMeldung by mutableStateOf(""); private set
    private var modellFehler by mutableStateOf(setOf<WeckwortAuswahl>())

    val telefonDa: Boolean = Geraet.telefonDa(context)

    private var aktuellePhase by mutableStateOf(Phase.RUHE)
    var phase: Phase
        get() = aktuellePhase
        private set(wert) {
            aktuellePhase = wert
            rahmenAktualisieren()
        }
    var anzeigeArt by mutableStateOf(Anzeigeart.WELLE_RAHMEN); private set
    val statusrahmenAn: Boolean get() = anzeigeArt != Anzeigeart.AUS
    var rahmenFreigabe by mutableStateOf(false); private set
    var rahmenAppBild by mutableStateOf<Rahmenbild?>(null); private set
    private var rahmenfenster: ((Rahmenbild?) -> Boolean)? = null
    private val statusrahmen = Statusrahmen { bild -> rahmenfenster?.invoke(bild) ?: false }
    /** Kurze Zustandsmeldung, wird von der Oberflaeche als Live-Region ausgegeben. */
    var zustand by mutableStateOf("Bereit. Sage $weckwortName oder tippe auf die große Fläche."); private set
    var antwort by mutableStateOf(""); private set
    var erklaerungRecht by mutableStateOf<Recht?>(null); private set
    var zuordnung by mutableStateOf(Zuordnungsliste()); private set
    var schluesselDa by mutableStateOf(false); private set
    var lautsprecher by mutableStateOf(false); private set
    var kontakte by mutableStateOf<List<Kontakt>>(emptyList()); private set
    var rechteStand by mutableStateOf<Map<Recht, Boolean>>(emptyMap()); private set

    var dienstAktiv by mutableStateOf(false); private set
    var dienstMikrofon by mutableStateOf(false); private set
    var pausiert by mutableStateOf(false); private set
    var pauseEndeAnsagen by mutableStateOf(false); private set
    /** Ende der zeitbegrenzten Pause (Epoche ms), 0 = offene Pause oder keine Pause. */
    var pauseBisMs by mutableStateOf(0L); private set
    var modell by mutableStateOf(Modell.FEHLT); private set
    var schwelle by mutableStateOf(0.5f); private set
    var lieblinge by mutableStateOf<List<RadioKern.Sender>>(emptyList()); private set
    var bildschirmImHintergrund by mutableStateOf(true); private set
    var autostart by mutableStateOf(true); private set
    var gespraechErlaubt by mutableStateOf(true); private set
    var anrede by mutableStateOf(""); private set
    var wetterOrt by mutableStateOf(""); private set
    var radioName by mutableStateOf(""); private set
    var akkuAusgenommen by mutableStateOf(false); private set
    /** Satz zum Schluessel und Guthaben fuer die Einstellungen (nie der Schluessel selbst). */
    var kontoText by mutableStateOf(""); private set
    var aufladenAnzeigen by mutableStateOf(false); private set
    /** Frage "Schluessel aus der Zwischenablage uebernehmen?" ist offen. */
    var klemmbrettFrage by mutableStateOf(false)
    private var handEingabeLaeuft = false
    private var klemmbrettSchluessel: String? = null
    var akkuFrageOffen by mutableStateOf(false)
    /** Ein Anruf klingelt oder laeuft: dann zeigt die Oberflaeche den grossen Knopf Auflegen. */
    var anrufAktiv by mutableStateOf(false); private set

    /** Wochen-Schaubild auf dem Bildschirm; null = nicht gezeigt. */
    class WetterAnzeige(val ort: String, val tage: List<WetterKern.Tag>)
    var wetterAnzeige by mutableStateOf<WetterAnzeige?>(null); private set
    /** Laufende Timer fuer die Timer-Anzeige; die Anzeige kann geschlossen werden, ohne dass ein Timer endet. */
    var timerListe by mutableStateOf<List<Weckeintrag>>(emptyList()); private set
    var timerAnzeigeOffen by mutableStateOf(true)
    var notrufAn by mutableStateOf(false); private set
    /** Die Rufkette des Notrufs läuft (Frist oder Wahl). */
    var notrufAktiv by mutableStateOf(false); private set
    var notrufText by mutableStateOf(""); private set
    var notrufKonfig by mutableStateOf(NotrufKonfig()); private set
    private var kette: Kette? = null
    /** Die laufende Rufkette waehlt ueber das IP-Telefon (mit Taste 1) statt ueber das Telefon. */
    private var ketteSip = false
    private var fristLauf: Runnable? = null
    /** Wunsch einer anderen Stelle (Benachrichtigung), eine Seite zu oeffnen: "einstellungen" oder leer. */
    var wunschSeite by mutableStateOf("")

    /** Wird von der Activity gesetzt, solange sie sichtbar ist; ohne Activity gibt es keine Berechtigungsdialoge. */
    var rechteAnfrage: RechteAnfrage? = null
    var ansicht: View? = null
    /** Der Dienst haengt hier ein, damit die Dauer-Meldung dem Zustand folgt. */
    var beiZustand: (() -> Unit)? = null
    var beiAnzeige: ((String) -> Unit)? = null

    private val schluessel = SchluesselAblage(context)
    private val gedaechtnis = GedaechtnisAblage(context)
    var einrichtung by mutableStateOf(PersoenlicheEinrichtung.aus(einstellungen.einrichtung)); private set
    var einrichtungHoert by mutableStateOf(false); private set
    private var einrichtungHoerer: Hoerer? = null
    private var offeneWetterfrage: Aktion.Wetter? = null
    private var wetterNachfrageBis = 0L
    private val sprecher = Sprecher(context) { schluessel.lese() }
    private val radio = RadioSpieler(context)
    private val klingler = Klingler(context, ::klingelnBeendet)
    private var klingelArt by mutableStateOf<Weckeintrag.Art?>(null)
    val klingelTitel: String? get() = when (klingelArt) {
        Weckeintrag.Art.TIMER -> "Dein Timer ist abgelaufen."
        Weckeintrag.Art.WECKER -> "Der Wecker klingelt."
        null -> null
    }
    private var klingelHoerer: Hoerer? = null
    private val klingelLauschen = Runnable { klingelSpracheStarten() }
    private val planer = WeckPlaner(context, einstellungen)
    private val duckung = Duckung(1f, 0.2f)
    private val gespraech = Gespraechsmodus()
    private val verlauf = Verlauf()
    private val entscheider = WeckwortEntscheider(0.5f)
    private val weck = WeckwortSchleife(context, entscheider, { sprecher.spricht }, ::weckwortTreffer)
    private val anrufe: Anrufbeobachter = Anrufbeobachter(context, ::anrufKlingelt) {
        simKlingelt = anrufe.zustand.klingelt
        if (!anrufe.zustand.aktiv && !sipKlingelt) anrufName = ""
        anrufStatusSetzen(anrufeZustandAktiv() || sip.imAnruf)
        if (!anrufAktiv) kette?.beendet()
    }
    private val audio = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager

    // IP-Telefonie ueber die Fritzbox (Linphone SDK). Muss vor dem init-Block stehen, weil laden() sie braucht.
    private val sipAblage = SipAblage(context)
    private val sip = SipRegie(LinphoneLeitung(context)) { notrufLesen().testmodus }
    private val ansagen = AnsageDatei(context)
    private val sipRinger = SipKlingelton(context)
    private val notrufAnsagen = HashMap<String, String>()
    private var sipLaeuft = false
    private var sipMelden = false
    private var simBereit = false
    private var wlanSperre: android.net.wifi.WifiManager.WifiLock? = null
    var sipModus by mutableStateOf(SipModus.AUTO); private set
    var sipZugangDa by mutableStateOf(false); private set
    var sipAngemeldet by mutableStateOf(false); private set
    var sipKlingelt by mutableStateOf(false); private set
    /** Ein Anruf ueber die SIM klingelt gerade. */
    var simKlingelt by mutableStateOf(false); private set
    /** Anzeigename des Anrufers fuer das Anruf-Fenster (Kontaktname oder "Unbekannte Nummer"); nie im Protokoll. */
    var anrufName by mutableStateOf(""); private set
    /** Das Anruf-Fenster (grosse Annehmen/Auflegen-Ansicht) soll zu sehen sein. */
    val anrufAnsicht: Boolean get() = !pausiert && (anrufAktiv || sipKlingelt || simKlingelt)
    var sipStatus by mutableStateOf(""); private set
    var notrufAnsageText by mutableStateOf(""); private set
    /** Wie dieses Geraet gerade telefoniert: Telefon, IP-Telefon ueber die Fritzbox oder gar nicht. */
    var telefonart by mutableStateOf(Telefonart.KEIN); private set
    val anrufenKann: Boolean get() = telefonart != Telefonart.KEIN

    private var hoerer: Hoerer? = null
    private class KontaktRechtAnfrage(val recht: Recht)

    private var kontaktRechtAnfrage: KontaktRechtAnfrage? = null
    private var kontaktDialog: KontaktDialog? = null
    /** Was die Seite "Kontakt anlegen" zeigt; null, solange kein Dialog läuft. Nur Anzeige, der Ablauf bleibt gesprochen. */
    var kontaktAnzeige by mutableStateOf<KontaktAnzeige?>(null); private set
    /** Zählt hoch, wenn eine Antwort getippt wurde: die unterbrochene Frage wird dann nicht noch einmal gesprochen. */
    private var kontaktAnsageGen = 0
    private var kontaktHoerer: Hoerer? = null
    /** Hält die Spracherkennung zwischen den Fragen des Kontaktdialogs; am Dialogende zwingend vernichtet. */
    private val kontaktErkennung = ErkennungsHalter()
    private var kontaktFrist: Runnable? = null
    private var kontaktHoerstart: Runnable? = null
    private var kontaktLaufendeFrageWiederholt: Boolean? = null
    private var kontaktStartMs = 0L
    private var kontaktFrage = -1L
    private var kontaktVersuch = 0L
    private var hoerManuell = false
    private var gesperrtOnline = false
    private var letzteQuellen: List<LlmKern.Quelle> = emptyList()
    private var nachfrageKandidaten: List<Kontakt> = emptyList()
    private var erklaerungWeiter: ((Boolean) -> Unit)? = null
    private var unterbricht = false
    private var denkGen = 0
    private var fokus: AudioFocusRequest? = null


    fun laden() {
        anzeigeArt = einstellungen.anzeige
        rahmenAktualisieren()
        zuordnung = einstellungen.zuordnung()
        schluesselDa = schluessel.hat()
        kontoText = if (schluesselDa) "Schlüssel vorhanden." else ""
        lautsprecher = einstellungen.lautsprecher
        schwelle = WeckwortEntscheider.begrenze(einstellungen.schwelle)
        entscheider.ruhe = schwelle
        lieblinge = RadioKern.lieblingeLesen(einstellungen.lieblinge)
        autostart = einstellungen.autostart
        bildschirmImHintergrund = einstellungen.bildschirmImHintergrund
        pauseEndeAnsagen = einstellungen.pauseEndeAnsagen
        pausiert = einstellungen.ausdruecklichPausiert
        pauseBisMs = if (pausiert) einstellungen.pauseBisMs else 0L
        if (pausiert) zustand = "Pausiert. Ich höre nicht auf $weckwortName."
        gespraechErlaubt = einstellungen.gespraechsmodus
        anrede = einstellungen.anrede
        wetterOrt = einstellungen.wetterOrt
        notrufAn = einstellungen.notrufSchalter.an
        notrufKonfig = notrufLesen()
        sipModus = SipModus.ausText(einstellungen.sipModus)
        sipZugangDa = sipAblage.lese().eingerichtet
        notrufAnsageText = einstellungen.notrufAnsage
        sip.rueck = sipRueck
        timerAktualisieren()
        LlmKern.eigenerName = if (eigenAktiv) eigenName else null
        modell = if (modellDateienDa()) Modell.DA else Modell.FEHLT
        rechteAktualisieren()
    }

    fun rechteAktualisieren() {
        sipPruefen()
        rechteStand = Telefonweg.rechteDienst(telefonart).associateWith { Geraet.hat(context, it) }
        akkuAusgenommen = (context.getSystemService(Context.POWER_SERVICE) as PowerManager).isIgnoringBatteryOptimizations(context.packageName)
        meldeZustand()
    }

    /** Eine Zeile fuer Oberflaeche und Einstellungen: was der Hintergrunddienst gerade tut. */
    fun statusZeile(): String = when {
        pausiert -> "Pausiert" + (if (pauseBisMs > 0L) ", " + Pausenbefehl.rest(pauseBisMs, System.currentTimeMillis()) else "") + ". Ich höre nicht auf $weckwortName."
        !dienstAktiv -> "Der Hintergrunddienst ist aus."
        !dienstMikrofon -> "Das Mikrofon für $weckwortName ist aus."
        modell == Modell.LAEDT -> "Das Modell für $weckwortName wird heruntergeladen."
        modellKaputt -> "Das Modell für $weckwortName konnte nicht geöffnet werden."
        modell != Modell.DA -> "Das Modell für $weckwortName fehlt noch."
        radioName.isNotEmpty() && radio.laeuft -> "Ich höre auf $weckwortName. Radio: $radioName."
        else -> "Ich höre auf $weckwortName."
    }

    /** Warum das Weckwort gerade nicht aktiv ist; null, wenn der Assistent auf das Weckwort hört. Liest nur Zustandsfelder, taugt fuer die Oberflaeche. */
    fun weckwortGrund(): String? = com.robertanrob.handyassistent.logik.Weckwortstatus.grund(
        dienstAktiv, rechteStand[Recht.MIKROFON] != false, dienstMikrofon, pausiert, modell == Modell.DA
    )

    fun anzeigeSetzen(art: Anzeigeart) {
        anzeigeArt = art
        einstellungen.anzeige = art
        rahmenAktualisieren()
    }

    internal fun rahmenfensterSetzen(anzeigen: ((Rahmenbild?) -> Boolean)?) {
        rahmenfenster?.invoke(null)
        rahmenfenster = anzeigen
        rahmenAktualisieren()
    }

    private var rahmenTest: Rahmenphase? = null
    private val rahmenTestEnde = Runnable { rahmenTest = null; Pegel.simuliert = false; rahmenAktualisieren() }

    /** Zeigt den Statusrahmen kurz in einer Phase (nur zum Pruefen der Anzeige, ohne Hoeren). */
    fun rahmenProbe(name: String, ms: Long = 15000) {
        val p = Rahmenphase.values().firstOrNull { it.name.equals(name, true) && it.farbe != null } ?: return
        rahmenTest = p
        Pegel.simuliert = true
        haupt.removeCallbacks(rahmenTestEnde)
        haupt.postDelayed(rahmenTestEnde, ms)
        rahmenAktualisieren()
    }

    fun rahmenAktualisieren() {
        rahmenFreigabe = Settings.canDrawOverlays(context)
        val rahmenphase = if (pausiert) Rahmenphase.RUHE else rahmenTest ?: when {
            sprecher.spricht -> Rahmenphase.SPRICHT
            phase == Phase.HOERT -> Rahmenphase.HOERT
            phase == Phase.DENKT -> Rahmenphase.DENKT
            else -> Rahmenphase.RUHE
        }
        val ohneAnimation = Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f
        rahmenAppBild = statusrahmen.anzeigen(rahmenphase, anzeigeArt, rahmenFreigabe, ohneAnimation)
    }

    private fun meldeZustand() { beiZustand?.invoke() }

    private fun fuehle() { runCatching { ansicht?.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS) } }

    private fun jetzt() = android.os.SystemClock.elapsedRealtime()

    // ── Anrufe: ansagen und auflegen ─────────────────────────────────────

    private fun anrufStatusSetzen(aktiv: Boolean) {
        val neu = aktiv && !anrufAktiv
        anrufAktiv = aktiv
        if (kontaktDialog != null && (aktiv || simKlingelt || sipKlingelt)) {
            stoppeAnsage(if (simKlingelt || sipKlingelt) Abbruchgrund.KLINGELN else Abbruchgrund.ANRUF)
        }
        meldeZustand()
        if (neu && !pausiert) beiAnzeige?.invoke("anruf")
    }

    private fun anrufeZustandAktiv(): Boolean = anrufe.zustand.aktiv

    /** Startet die Beobachtung des Telefonstatus, sobald Dienst und Berechtigung da sind. */
    fun anrufBeobachtungPruefen() {
        if (telefonDa && dienstAktiv && Geraet.hat(context, Recht.ANRUFE)) anrufe.start()
    }

    private fun anrufKlingelt(nummer: String?) {
        if (pausiert) return
        kontaktDialogBeenden(Abbruchgrund.KLINGELN)
        val kontakte = if (Geraet.hat(context, Recht.KONTAKTE)) KontakteLeser.lese(context) else emptyList()
        val bekannt = com.robertanrob.handyassistent.logik.Anrufansage.name(nummer, kontakte) != null
        Protokollierer.ereignis("anruf_eingehend", mapOf("bekannt" to if (bekannt) 1L else 0L))
        anrufName = com.robertanrob.handyassistent.logik.Anrufansage.name(nummer, kontakte) ?: "Unbekannte Nummer"
        sage(com.robertanrob.handyassistent.logik.Anrufansage.text(nummer, kontakte) + " Sage annehmen oder tippe auf Annehmen.")
    }

    /** Grosser Knopf und Sprachbefehl "Auflegen". */
    fun auflegen() {
        if (notrufAktiv) { notrufAbbrechen(); return }
        if (sip.imAnruf) {
            sipRinger.stopp()
            if (sip.auflegen()) still() else sage("Das Auflegen hat nicht geklappt.")
            return
        }
        if (!telefonDa) { sage("Dieses Gerät hat kein Telefon."); return }
        braucheRecht(Recht.ANRUFE) { ok ->
            if (!ok) { sage("Ohne die Erlaubnis für den Anrufstatus kann ich nicht auflegen."); return@braucheRecht }
            if (Anrufer.auflegen(context)) { anrufStatusSetzen(false); still() }
            else sage("Es läuft gerade kein Anruf, oder das Auflegen hat nicht geklappt.")
        }
    }

    // ── IP-Telefonie (SIP ueber die Fritzbox) ────────────────────────────

    private val sipRueck = object : SipRegie.Rueck {
        override fun angemeldet(ok: Boolean, code: Int) {
            sipAngemeldet = ok
            sipStatus = SipFehler.anmeldung(if (ok) 200 else code)
            wegAktualisieren()
            if (sipMelden) { sipMelden = false; sage(sipStatus) }
        }
        override fun klingelt(nummer: String, name: String) = sipEingehend(nummer, name)
        override fun verbunden() {
            sipRinger.stopp()
            weck.stopp()
            sip.lautsprecher(lautsprecher || notrufAktiv || !telefonDa)
            kette?.verbunden()
        }
        override fun beendet(ende: SipEnde, warVerbunden: Boolean, richtung: String) {
            sipRinger.stopp()
            kette?.beendet()
            if (kette == null) {
                if (!warVerbunden && richtung == "aus") sage(SipFehler.ende(ende, true))
                else if (warVerbunden) still()
            }
            weckwortFortsetzen()
        }
        override fun taste(ziffer: Char) { kette?.taste(ziffer) }
        override fun geaendert() {
            sipKlingelt = sip.zustand.klingelt
            anrufStatusSetzen(anrufeZustandAktiv() || sip.imAnruf)
        }
    }

    /** Erneuert Telefonart und Berechtigungsliste aus SIM, Einstellung und Anmeldung. */
    private fun wegAktualisieren() {
        simBereit = Geraet.simBereit(context)
        val neu = Telefonweg.weg(telefonDa, simBereit, sipModus, sipZugangDa, sipAngemeldet)
        if (neu != telefonart) {
            telefonart = neu
            Protokollierer.ereignis("telefonart", mapOf("sip" to if (neu == Telefonart.SIP) 1L else 0L, "telefon" to if (neu == Telefonart.TELEFON) 1L else 0L))
        }
        rechteStand = Telefonweg.rechteDienst(telefonart).associateWith { Geraet.hat(context, it) }
        meldeZustand()
    }

    /** Meldet das IP-Telefon an der Fritzbox an oder ab, je nach Gerät (SIM) und Einstellung. */
    private fun sipPruefen(erzwingen: Boolean = false) {
        simBereit = Geraet.simBereit(context)
        val soll = !pausiert && Telefonweg.sipLaeuft(telefonDa, simBereit, sipModus, sipZugangDa)
        if (soll && (!sipLaeuft || erzwingen)) {
            sipLaeuft = true
            wlanSperreSetzen(true)
            sip.anmelden(sipAblage.lese())
        } else if (!soll && sipLaeuft) {
            sipLaeuft = false
            wlanSperreSetzen(false)
            sip.abmelden()
            sipAngemeldet = false
        }
        wegAktualisieren()
    }

    @Suppress("DEPRECATION")
    private fun wlanSperreSetzen(an: Boolean) {
        try {
            if (an) {
                if (wlanSperre == null) {
                    val wm = context.getSystemService(Context.WIFI_SERVICE) as android.net.wifi.WifiManager
                    val modus = if (android.os.Build.VERSION.SDK_INT >= 29) android.net.wifi.WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                    else android.net.wifi.WifiManager.WIFI_MODE_FULL_HIGH_PERF
                    wlanSperre = wm.createWifiLock(modus, "handyassistent:sip").also { it.setReferenceCounted(false) }
                }
                if (wlanSperre?.isHeld == false) wlanSperre?.acquire()
            } else if (wlanSperre?.isHeld == true) wlanSperre?.release()
        } catch (e: Exception) { Protokollierer.fehler("wlan_sperre", e) }
    }

    private fun sipEingehend(nummer: String, name: String) {
        if (pausiert) return
        kontaktDialogBeenden(Abbruchgrund.KLINGELN)
        if (notrufAktiv) { sip.auflegen(); return }
        val kontakte = if (Geraet.hat(context, Recht.KONTAKTE)) KontakteLeser.lese(context) else emptyList()
        val bekannt = com.robertanrob.handyassistent.logik.Anrufansage.name(nummer, kontakte) != null
        Protokollierer.ereignis("sip_eingehend", mapOf("bekannt" to if (bekannt) 1L else 0L))
        sipRinger.start()
        anrufName = com.robertanrob.handyassistent.logik.Anrufansage.name(nummer, kontakte) ?: name.ifBlank { "Unbekannte Nummer" }
        sage(SipAnsage.text(nummer, name, kontakte) + " Sage annehmen oder tippe auf Annehmen.")
    }

    private fun sipAnrufen(name: String, nummer: String) {
        if (!sip.angemeldet) { sage("Das IP-Telefon ist nicht angemeldet. Prüfe das WLAN und die Zugangsdaten in den Einstellungen."); return }
        sage("Ich rufe $name an.") {
            radio.stopp(); radioName = ""
            gespraech.beenden()
            if (!sip.anrufen(nummer)) sage("Der Anruf konnte nicht gestartet werden.")
        }
    }

    /** Grosser Knopf Annehmen und Sprachbefehl. */
    fun anrufAnnehmen() {
        if (simKlingelt && !sipKlingelt) {
            if (!Anrufer.annehmen(context)) sage("Das Annehmen hat nicht geklappt. Nimm den Anruf am Telefon an.")
            return
        }
        sipRinger.stopp()
        if (!sip.annehmen()) sage("Es klingelt gerade kein Anruf.")
    }

    fun sipZugangSpeichern(server: String, benutzer: String, kennwort: String) {
        val problem = SipZugang.pruefe(server, benutzer, kennwort)
        if (problem != null) { sage(problem); return }
        if (!sipAblage.schreibe(SipZugang.ausEingabe(server, benutzer, kennwort))) { sage("Die Zugangsdaten konnten nicht sicher gespeichert werden."); return }
        sipZugangDa = true
        sipMelden = true
        sipStatus = "Ich melde mich an der Fritzbox an."
        sage("Gespeichert. Ich melde mich jetzt an der Fritzbox an.")
        sipPruefen(erzwingen = true)
        // Wird auf diesem Handy nicht angemeldet (Telefon mit SIM, SIP aus), sagt das die Einstellung selbst.
        if (!sipLaeuft) { sipMelden = false; sage("Die Zugangsdaten sind gespeichert. Die IP-Telefonie ist auf diesem Gerät aus. Schalte sie in den Einstellungen zu.") }
    }

    fun sipZugangLoeschen() {
        sip.abmelden()
        sipAblage.loesche()
        sipZugangDa = false; sipAngemeldet = false; sipLaeuft = false; sipStatus = ""
        wlanSperreSetzen(false)
        wegAktualisieren()
        sage("Die Zugangsdaten des IP-Telefons sind gelöscht.")
    }

    fun sipModusSetzen(m: SipModus) {
        einstellungen.sipModus = m.name
        sipModus = m
        sipPruefen()
        sage(when (m) {
            SipModus.AUTO -> "IP-Telefonie automatisch. Auf Geräten ohne Telefon oder SIM-Karte telefoniere ich über die Fritzbox."
            SipModus.AN -> "IP-Telefonie ist zugeschaltet. Anrufe laufen über die Fritzbox, solange das IP-Telefon angemeldet ist."
            SipModus.AUS -> "IP-Telefonie ist aus."
        })
    }

    fun notrufAnsageSetzen(text: String) {
        einstellungen.notrufAnsage = text.trim()
        notrufAnsageText = einstellungen.notrufAnsage
        sage(if (notrufAnsageText.isEmpty()) "Die Notrufansage ist leer. Ich sage nur, dass es ein Hausnotruf ist." else "Die Notrufansage ist gespeichert.")
    }

    fun sipAnleitungSprechen() = sage(SipAnleitung.alsText())

    fun sipBeschreibung(): String = Telefonweg.beschreibung(telefonart, sipModus, sipZugangDa, sipAngemeldet)

    // ── Dienst ───────────────────────────────────────────────────────────

    fun dienstGestartet(mikrofon: Boolean) {
        dienstAktiv = true
        dienstMikrofon = mikrofon
        rechteAktualisieren()
        anrufBeobachtungPruefen()
        pauseEnde()
        weckwortFortsetzen()
        meldeZustand()
        Protokollierer.ereignis("dienst_start", mapOf("modell" to (if (modell == Modell.DA) 1L else 0L)))
        AssistenzKachel.aktualisieren(context)
    }

    fun dienstBeendet() {
        dienstAktiv = false
        dienstMikrofon = false
        denkFristLoeschen()
        denkGen++
        anrufe.stopp(); anrufAktiv = false; simKlingelt = false
        sipRinger.stopp(); ansagen.aufraeumen()
        weck.freigeben()
        hoerer?.abbrechen(); hoerer = null
        stoppeAnsage()
        klingler.stopp()
        radio.stopp()
        duckung.alleLoesen(); duckungAnwenden()
        gespraech.beenden()
        phase = Phase.RUHE
        zustand = "Die Assistenz im Hintergrund ist beendet."
        AssistenzKachel.aktualisieren(context)
        meldeZustand()
    }

    fun pauseUmschalten() = if (pausiert) pauseSetzen(false) else pauseOffen()

    /** Pause ohne Ende (bis zum Antippen). */
    fun pauseOffen() = pauseSetzen(true)

    /** Alte Alarme koennen eintreffen, nachdem eine andere Pause begonnen hat. */
    fun pauseEnde() {
        if (!pausiert || pauseBisMs <= 0L) return
        if (Pausenbefehl.abgelaufen(pauseBisMs, System.currentTimeMillis())) {
            pauseSetzen(false)
            if (dienstMikrofon && pauseEndeAnsagen) sage(Pausenbefehl.ANSAGE_WIEDER)
            if (dienstAktiv && !dienstMikrofon) AssistenzDienst.meldungZumStarten(context)
        } else PauseWecker.setze(context, pauseBisMs)
    }

    fun pauseEndeAnsagenSetzen(an: Boolean) {
        pauseEndeAnsagen = an
        einstellungen.pauseEndeAnsagen = an
    }

    private fun pausenAnsage(ziel: Long, text: String) {
        if (pausiert) return
        pauseSetzen(true, ziel)
        // Die einmalige Bestätigung startet erst, wenn alle Sprachaufnahmen gestoppt sind.
        sprecher.sprich(text) {}
    }

    fun pauseSetzen(an: Boolean, bisMs: Long = 0L) {
        if (pausiert == an) return
        einstellungen.pauseSpeichern(an, bisMs)
        pausiert = an
        pauseBisMs = if (an) bisMs else 0L
        if (pausiert) {
            kontaktRechtAnfrage = null
            denkFristLoeschen()
            denkGen++
            Ton.stopp()
            stoppeAnsage(Abbruchgrund.PAUSE)
            weck.stopp()
            hoerer?.abbrechen(); hoerer = null
            einrichtungAufnahmeBeenden()
            haupt.removeCallbacks(klingelLauschen)
            klingelHoerer?.abbrechen(); klingelHoerer = null
            klingler.stopp()
            sipRinger.stopp()
            if (sip.imAnruf) sip.auflegen()
            sipPruefen()
            radio.stopp(); radioName = ""
            gespraech.beenden()
            phase = Phase.RUHE
            antwort = ""
            duckung.alleLoesen(); duckungAnwenden()
            zustand = "Pausiert. Ich höre nicht auf $weckwortName."
            if (bisMs > 0) PauseWecker.setze(context, bisMs)
        } else {
            PauseWecker.loesche(context)
            AssistenzDienst.pauseMeldungWeg(context)
            stoppeAnsage()
            zustand = "Ich höre wieder auf $weckwortName."
            sipPruefen()
            weckwortFortsetzen()
        }
        rahmenAktualisieren()
        Protokollierer.ereignis("pause", mapOf("an" to (if (pausiert) 1L else 0L)))
        AssistenzKachel.aktualisieren(context)
        meldeZustand()
    }

    /** Text fuer die Dauer-Meldung. */
    fun meldungTitel(): String = when {
        pausiert -> Pausenbefehl.titel(pauseBisMs)
        !dienstMikrofon && dienstAktiv -> "Assistenz bereit"
        modell != Modell.DA -> "Assistenz bereit"
        else -> "Assistenz hört auf $weckwortName"
    }

    fun meldungText(): String = when {
        pausiert -> "Antippen zum Beenden"
        !dienstMikrofon && dienstAktiv -> "Tippe auf Öffnen, um das Mikrofon zu starten."
        modell == Modell.LAEDT -> "Das Modell für $weckwortName wird heruntergeladen."
        modellKaputt -> "Das Modell für $weckwortName konnte nicht geöffnet werden. Öffne die Einstellungen und lade es erneut."
        modell != Modell.DA -> "Das Modell für $weckwortName fehlt noch. Öffne die Einstellungen und lade es."
        !Geraet.hat(context, Recht.MIKROFON) -> "Das Mikrofon ist nicht erlaubt."
        else -> "Sage $weckwortName und dann deinen Wunsch."
    }

    private fun weckwortFortsetzen() {
        if (!eigenAktiv) entscheider.untergrenze = 0f
        if (schleifeGesperrt || kontaktDialog != null || einrichtung != PersoenlicheEinrichtung.FERTIG || !dienstMikrofon || pausiert || hoerer != null || klingler.klingelt) return
        if (sip.zustand.verbunden) return   // das Mikrofon gehoert dem Gespraech
        if (!Geraet.hat(context, Recht.MIKROFON)) { meldeZustand(); return }
        if (eigenAktiv) {
            if (weckwortDownload != null) return
            val pfad = einstellungen.eigenModellPfad
            val eigen = eigenAblage.laden(pfad)
            if (eigen == null) { eigenRueckfall("Das eigene Weckwort $eigenName konnte nicht gelesen werden."); return }
            if (!EigenesWeckwortDateien.gemeinsamDa(context)) { eigenRueckfall("Die Erkennungsmodelle für das eigene Weckwort fehlen."); return }
            // Die im Modell gespeicherte Schwelle ist der Boden; die Empfindlichkeit kann sie nur anheben.
            entscheider.untergrenze = eigen.schwelle.toFloat()
            if (weck.startEigen(eigen, pfad)) modell = Modell.DA
            else eigenRueckfall("Das eigene Weckwort $eigenName konnte nicht geöffnet werden.")
            return
        }
        if (weckwortDownload == weckwort || weckwort in modellFehler) return
        if (!WeckwortDateien.vorhanden(context, weckwort)) { modell = Modell.FEHLT; meldeZustand(); return }
        if (weck.start(weckwort)) modell = Modell.DA
        else {
            modellFehler = modellFehler + weckwort
            modell = Modell.FEHLER
            zustand = "Das Modell für $weckwortName konnte nicht geöffnet werden."
            meldeZustand()
        }
    }

    /** Sind die Dateien für die gewählte Erkennung da (eigenes Wort: Modelldatei und die zwei gemeinsamen ONNX-Modelle)? */
    private fun modellDateienDa(): Boolean =
        if (eigenAktiv) EigenesWeckwortDateien.gemeinsamDa(context) && eigenAblage.aktuellerPfad(einstellungen) != null
        else WeckwortDateien.vorhanden(context, weckwort)

    /** Das eigene Weckwort ist nicht benutzbar: zurück auf Alexa, mit Logeintrag und Ansage. */
    private fun eigenRueckfall(grund: String) {
        Protokollierer.ereignis("eigen_rueckfall")
        eigenAktiv = false
        LlmKern.eigenerName = null
        weckwort = WeckwortAuswahl.ALEXA
        einstellungen.weckwort = WeckwortAuswahl.ALEXA
        modell = if (WeckwortDateien.komplett(context, weckwort)) Modell.DA else Modell.FEHLT
        meldeZustand()
        sage("$grund Ich höre wieder auf ${weckwort.anzeige}.") { weckwortFortsetzen() }
    }

    // ── Weckwort-Modell (nur auf Bestaetigung, CC BY-NC-SA 4.0) ──────────

    fun weckwortModellStatus(wort: WeckwortAuswahl): Modell = when {
        weckwortDownload == wort -> Modell.LAEDT
        wort in modellFehler -> Modell.FEHLER
        WeckwortDateien.komplett(context, wort) -> Modell.DA
        else -> Modell.FEHLT
    }

    fun weckwortWaehlen(ziel: WeckwortAuswahl) {
        val bisher = weckwort
        val vonEigen = eigenAktiv
        if (weckwortDownload != null || (ziel == bisher && !vonEigen)) return
        weckwortMeldung = ""
        val bisherName = weckwortName
        // Vom eigenen Weckwort aus gilt auch das feste Alexa als Wechsel.
        val umgestellt = if (vonEigen) weck.umstellen(ziel) else bisher.wechseln(ziel, weck::umstellen) == ziel
        if (!umgestellt) {
            val grund = if (WeckwortDateien.komplett(context, ziel)) {
                modellFehler = modellFehler + ziel
                "Das Modell für ${ziel.anzeige} konnte nicht geöffnet werden."
            } else "Das Modell für ${ziel.anzeige} fehlt. Lade es zuerst herunter."
            val meldung = "$grund Ausgewählt bleibt $bisherName."
            weckwortMeldung = meldung
            sage(meldung)
            return
        }
        weckwort = ziel
        eigenAktiv = false
        LlmKern.eigenerName = null
        einstellungen.weckwort = weckwort
        modellFehler = modellFehler - weckwort
        modell = Modell.DA
        if (phase == Phase.RUHE) zustand = statusZeile()
        weckwortFortsetzen()
        meldeZustand()
    }

    /** Ist [wort] gerade das gewählte feste Weckwort? Beim eigenen Weckwort ist keines davon gewählt. */
    private fun gewaehlt(wort: WeckwortAuswahl): Boolean = !eigenAktiv && wort == weckwort

    fun weckwortModellLaden(wort: WeckwortAuswahl = weckwort) {
        if (weckwortDownload != null) return
        weckwortMeldung = ""
        val erneut = wort in modellFehler
        weckwortDownload = wort
        if (gewaehlt(wort)) modell = Modell.LAEDT
        meldeZustand()
        sage("Ich lade jetzt das Modell für ${wort.anzeige}. Das dauert einen Moment.")
        Thread {
            val geladen = try {
                WeckwortDateien.laden(context, wort, erneut)
            } catch (e: Exception) {
                Protokollierer.fehler("weckwort_laden", e)
                false
            }
            haupt.post {
                weckwortDownload = null
                val ok = geladen && (!gewaehlt(wort) || weck.umstellen(wort))
                if (ok) modellFehler = modellFehler - wort
                else if (geladen) modellFehler = modellFehler + wort
                if (gewaehlt(wort)) {
                    modell = if (ok) Modell.DA else Modell.FEHLER
                } else if (ok && eigenAktiv) {
                    // Das eigene Weckwort braucht nur die zwei gemeinsamen Modelle, die dieser Weg mitlädt.
                    modell = Modell.DA
                }
                meldeZustand()
                when {
                    ok && gewaehlt(wort) && einrichtung == PersoenlicheEinrichtung.WECKWORT -> einrichtungWeiter()
                    ok && gewaehlt(wort) -> sage("Das Modell ist bereit. Sage $weckwortName.") { weckwortFortsetzen() }
                    ok && eigenAktiv -> sage("Die Erkennungsmodelle sind geladen. Ich höre wieder auf $weckwortName.") { weckwortFortsetzen() }
                    ok -> sage("Das Modell für ${wort.anzeige} ist geladen. Du kannst das Weckwort jetzt auswählen.")
                    !geladen -> weckwortDownloadMelden("Das Modell für ${wort.anzeige} konnte nicht heruntergeladen werden.")
                    else -> weckwortDownloadMelden("Das Modell für ${wort.anzeige} konnte nicht geöffnet werden.")
                }
            }
        }.also { it.isDaemon = true; it.name = "ha-modell"; it.start() }
    }

    private fun weckwortDownloadMelden(text: String) {
        weckwortMeldung = text
        sage(text)
    }

    // ── Eigenes Weckwort (Schnittstelle für den Trainingsdialog) ─────────

    /** Mikrofon freigeben, solange der Trainingsdialog aufnimmt. Die Schleife startet erst nach [schleifeFortsetzen] wieder. */
    fun schleifePausieren() {
        schleifeGesperrt = true
        weck.stopp()
    }

    /** Nach dem Training wieder mithören (nur, wenn der Dienst das Mikrofon ohnehin hat; geöffnet wird es nie von selbst). */
    fun schleifeFortsetzen() {
        schleifeGesperrt = false
        weckwortFortsetzen()
    }

    /** Der gespeicherte Name des eigenen Weckworts auf diesem Gerät, null = keines trainiert. */
    fun eigenesWeckwortName(): String? =
        einstellungen.eigenName.takeIf { it.isNotBlank() && eigenAblage.aktuellerPfad(einstellungen) != null }

    /**
     * Speichert das trainierte Modell und schaltet erst nach erfolgreicher Probe auf das eigene Weckwort um.
     * Bei einem Fehler bleibt die bisherige Auswahl, die Ansage nennt den Grund.
     */
    fun eigenesWeckwortUebernehmen(neu: EigenesWeckwortModell): Boolean {
        val bisherName = weckwortName
        if (!EigenesWeckwortDateien.gemeinsamDa(context)) {
            sage("Die Erkennungsmodelle fehlen noch. Lade zuerst das Modell für ${WeckwortAuswahl.ALEXA.anzeige} herunter. Ausgewählt bleibt $bisherName.")
            return false
        }
        val pfad = eigenAblage.speichern(neu)
        if (pfad == null) {
            sage("Das eigene Weckwort konnte nicht gespeichert werden. Ausgewählt bleibt $bisherName.")
            return false
        }
        if (!weck.umstellenEigen(neu, pfad)) {
            eigenAblage.loeschen(pfad)
            sage("Das eigene Weckwort konnte nicht geöffnet werden. Ausgewählt bleibt $bisherName.")
            return false
        }
        val alt = einstellungen.eigenModellPfad
        einstellungen.eigenModellPfad = pfad
        einstellungen.eigenName = neu.wort
        einstellungen.eigenGewaehlt()
        if (alt.isNotBlank() && alt != pfad) eigenAblage.loeschen(alt)
        eigenName = neu.wort
        eigenAktiv = true
        LlmKern.eigenerName = neu.wort
        modell = Modell.DA
        if (phase == Phase.RUHE) zustand = statusZeile()
        Protokollierer.ereignis("eigen_uebernommen")
        weckwortFortsetzen()
        meldeZustand()
        return true
    }

    /** Löscht das eigene Weckwort dieses Geräts. War es gewählt, gilt wieder Alexa. */
    fun eigenesWeckwortEntfernen() {
        val warAktiv = eigenAktiv
        if (warAktiv) weck.stopp()
        eigenAblage.loeschen(einstellungen.eigenModellPfad)
        einstellungen.eigenModellPfad = ""
        einstellungen.eigenName = ""
        eigenName = ""
        LlmKern.eigenerName = null
        if (warAktiv) {
            eigenAktiv = false
            weckwort = WeckwortAuswahl.ALEXA
            einstellungen.weckwort = WeckwortAuswahl.ALEXA
            modell = if (WeckwortDateien.komplett(context, weckwort)) Modell.DA else Modell.FEHLT
        }
        Protokollierer.ereignis("eigen_entfernt")
        meldeZustand()
        sage(if (warAktiv) "Dein eigenes Weckwort ist gelöscht. Ich höre wieder auf $weckwortName." else "Dein eigenes Weckwort ist gelöscht.") {
            weckwortFortsetzen()
        }
    }

    // ── Lautstaerke-Duckung ──────────────────────────────────────────────

    private fun duckHalte(grund: String) {
        val war = duckung.aktiv()
        duckung.halte(grund)
        if (!war) fokusAnfragen()
        duckungAnwenden()
    }

    private fun duckLoese(grund: String) {
        duckung.loese(grund)
        if (!duckung.aktiv()) fokusFreigeben()
        duckungAnwenden()
    }

    private fun duckungAnwenden() {
        val f = duckung.pegel()
        radio.duckung(f)
        klingler.duckung(f)
    }

    /** Andere Apps (Musik, Videos) leiser stellen lassen, solange ich zuhoere oder spreche. */
    private fun fokusAnfragen() {
        try {
            val r = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .setWillPauseWhenDucked(false).setOnAudioFocusChangeListener { }.build()
            fokus = r
            audio.requestAudioFocus(r)
        } catch (e: Exception) { Protokollierer.fehler("fokus", e) }
    }

    private fun fokusFreigeben() {
        fokus?.let { runCatching { audio.abandonAudioFocusRequest(it) } }
        fokus = null
    }

    // ── Ansage ───────────────────────────────────────────────────────────

    /**
     * Ansage: als Text anzeigen und vorlesen (Harper, sonst Android). [danach] laeuft, wenn die Ansage zu Ende ist
     * (auch wenn die Stimme ausfaellt), nicht aber, wenn der Nutzer sie unterbricht.
     */
    fun sage(text: String, danach: (() -> Unit)? = null) {
        if (pausiert) return
        kontaktDialogBeenden()
        antwort = text
        duckHalte("spricht")
        sprecher.sprich(text) { abgebrochen ->
            duckLoese("spricht")
            val durchNutzer = abgebrochen && unterbricht
            if (!durchNutzer) danach?.invoke()
            nachAntwort(durchNutzer)
            rahmenAktualisieren()
        }
        denkenAbschliessen()
        rahmenAktualisieren()
    }

    /**
     * Kurze Orientierungsansage beim Seitenwechsel: gleiche Stimme, ersetzt eine laufende Ansage, öffnet nie das Mikrofon
     * (kein Weiterschalten nach der Antwort) und ändert den Antworttext nicht.
     */
    fun seitenAnsage(text: String) {
        if (pausiert || kontaktDialog != null || anrufAnsicht) return
        duckHalte("spricht")
        sprecher.sprich(text) {
            duckLoese("spricht")
            rahmenAktualisieren()
        }
        rahmenAktualisieren()
    }

    private fun stoppeAnsage(grund: Abbruchgrund? = Abbruchgrund.UNTERBRECHUNG) {
        kontaktDialogBeenden(grund)
        unterbricht = true
        sprecher.stopp()
        unterbricht = false
    }

    /** Nach einer Antwort: Gespraechsmodus hoert weiter zu, sonst wartet das Weckwort. */
    private fun nachAntwort(durchNutzer: Boolean) {
        duckLoese("denkt")
        if (pausiert || kontaktDialog != null || durchNutzer || phase != Phase.RUHE || hoerer != null || sprecher.spricht) return
        val jetzt = jetzt()
        if (gespraech.aktiv) {
            gespraech.aktivitaet(jetzt)   // die 60 Sekunden Stille zaehlen ab dem Ende meiner Antwort
            hoerenStarten(manuell = false, piep = false, keinSprechenMs = gespraech.restMs(jetzt))
        } else weckwortFortsetzen()
    }

    /** Antwort ohne Sprache (zum Beispiel "leiser"): nur den Zustand weiterschalten. */
    private fun denkenAbschliessen() {
        if (phase != Phase.DENKT) return
        denkFristLoeschen()
        phase = Phase.RUHE
        zustand = "Bereit."
    }

    private fun still() {
        denkenAbschliessen()
        nachAntwort(false)
    }

    private fun gespraechVorbei() {
        if (pausiert) return
        gespraech.beenden()
        verlauf.leeren()
        Protokollierer.ereignis("gespraech_ende")
        zustand = "Das Gespräch ist beendet."
        Ton.ende { weckwortFortsetzen() }
    }

    // ── Berechtigungen einzeln, mit Erklaerung ───────────────────────────

    fun braucheRecht(r: Recht, weiter: (Boolean) -> Unit) {
        if (Geraet.hat(context, r)) { weiter(true); return }
        if (r !in com.robertanrob.handyassistent.logik.Ersteinrichtung.erlaubt(telefonart)) { weiter(false); return }
        if (rechteAnfrage == null) {
            sage("${Geraet.rechtName(r)} fehlt. Bitte öffne die App und erlaube es.")
            weiter(false); return
        }
        erklaerungRecht = r
        erklaerungWeiter = weiter
        sage(Geraet.erklaerung(r, weckwort, weckwortName) + " Möchtest du das erlauben?")
    }

    fun erklaerungErlauben() {
        val r = erklaerungRecht ?: return
        val weiter = erklaerungWeiter
        erklaerungRecht = null; erklaerungWeiter = null
        val anfrage = rechteAnfrage
        if (anfrage == null) { weiter?.invoke(false); return }
        anfrage.frage(r) { ok ->
            rechteAktualisieren()
            if (!ok) sage("${Geraet.rechtName(r)} wurde nicht erlaubt. Du kannst es in den Einstellungen nachholen.")
            else if (r == Recht.MIKROFON) weckwortFortsetzen()
            weiter?.invoke(ok)
        }
    }

    fun erklaerungAblehnen() {
        val r = erklaerungRecht ?: return
        val weiter = erklaerungWeiter
        erklaerungRecht = null; erklaerungWeiter = null
        sage("Gut, ohne ${Geraet.rechtName(r)} geht das nicht. Du kannst es in den Einstellungen erlauben.")
        weiter?.invoke(false)
    }

    /** Aus den Einstellungen: Berechtigung einzeln freigeben. */
    fun rechtFreigeben(r: Recht) = braucheRecht(r) { rechteAktualisieren() }

    // ── Zuhoeren ─────────────────────────────────────────────────────────

    /** Das Weckwort wurde gehoert (vom Weckwort-Faden, Hauptthread). Gibt jede laufende Ausgabe frei und hoert zu. */
    private fun weckwortTreffer() {
        if (pausiert || !dienstAktiv || kontaktDialog != null) return
        Protokollierer.ereignis("weckwort_erkannt")
        denkGen++
        stoppeAnsage()
        klingler.stopp()
        if (phase == Phase.HOERT) return
        denkenAbschliessen()
        hoerenStarten(manuell = false, piep = true, keinSprechenMs = 7_000)
    }

    /** Tippen auf die grosse Flaeche. */
    fun sprechKachel() {
        if (pausiert || kontaktDialog != null) return
        when (phase) {
            Phase.RUHE -> {
                denkGen++
                stoppeAnsage()
                klingler.stopp()
                braucheRecht(Recht.MIKROFON) { ok ->
                    if (ok) hoerenStarten(manuell = true, piep = false, keinSprechenMs = 10_000)
                    else sage("Ohne Mikrofon kann ich dich nicht hören.")
                }
            }
            Phase.HOERT -> {
                fuehle()
                val aufnahme = hoerer
                if (aufnahme == null) {
                    phase = Phase.RUHE
                    zustand = "Bereit."
                    nachAntwort(false)
                    return
                }
                denkenStarten("Ich habe dich gehört. Einen Moment.", fristMs = 15_000L)
                aufnahme.beende()
            }
            Phase.DENKT -> Unit
        }
    }

    /** Knopf "Zuhören" in der Dauer-Meldung (auch ohne Weckwort-Modell). */
    fun zuhoerenKnopf() {
        if (pausiert) return
        if (phase == Phase.RUHE && hoerer == null) {
            denkGen++
            stoppeAnsage()
            klingler.stopp()
            if (Geraet.hat(context, Recht.MIKROFON)) hoerenStarten(manuell = false, piep = true, keinSprechenMs = 8_000)
        }
    }

    private fun hoerenStarten(manuell: Boolean, piep: Boolean, keinSprechenMs: Long) {
        if (pausiert || kontaktDialog != null || einrichtung != PersoenlicheEinrichtung.FERTIG || hoerer != null) return
        weck.stopp()
        duckHalte("hoert")
        val gen = denkGen
        if (piep || (manuell && !Settings.canDrawOverlays(context))) Ton.hoere {
            if (gen == denkGen && !pausiert) startHoeren(manuell, keinSprechenMs)
            else duckLoese("hoert")
        } else startHoeren(manuell, keinSprechenMs)
    }

    private fun startHoeren(manuell: Boolean, keinSprechenMs: Long) {
        if (pausiert || kontaktDialog != null || hoerer != null) return
        val key = schluessel.lese()
        val weg = Weg.waehle(key != null, Geraet.netzDa(context), gesperrtOnline)
        val optionen = HoerOptionen(autoEnde = true, keinSprechenMs = keinSprechenMs)
        var h: Hoerer? = null
        var gestartet = false
        if (weg == Weg.Art.OPENROUTER && key != null) {
            h = OpenRouterHoerer(context, key)
            gestartet = h.start({ t -> fertig(t, manuell) }, ::fehler, optionen)
        }
        if (!gestartet) {
            h = AndroidHoerer(context)
            gestartet = h.start({ t -> fertig(t, manuell) }, ::fehler, optionen)
        }
        if (!gestartet) {
            hoerer = null
            duckLoese("hoert")
            phase = Phase.RUHE
            sage("Die Spracherkennung ist auf diesem Gerät gerade nicht verfügbar.")
            return
        }
        hoerer = h
        hoerManuell = manuell
        phase = Phase.HOERT
        fuehle()
        zustand = "Ich höre zu."
        Protokollierer.ereignis("hoeren_start", mapOf("online" to (if (h is OpenRouterHoerer) 1L else 0L), "manuell" to (if (manuell) 1L else 0L)))
        meldeZustand()
    }

    private fun fehler(code: String) {
        if (pausiert) return
        Protokollierer.ereignis("hoeren_fehler")
        gesperrtOnline = true
        denkenAbschliessen()
        hoerer = null
        duckLoese("hoert")
        phase = Phase.RUHE
        zustand = "Bereit."
        sage("Die Online-Erkennung ist gerade nicht erreichbar. Ich nutze jetzt die Erkennung des Geräts. Bitte sag es noch einmal.") {
            hoerenStarten(manuell = false, piep = true, keinSprechenMs = 8_000)
        }
    }

    private fun fertig(text: String, manuell: Boolean) {
        if (pausiert) return
        hoerer = null
        duckLoese("hoert")
        denkenAbschliessen()
        zustand = "Bereit."
        if (text.isBlank()) {
            phase = Phase.RUHE
            offeneWetterfrage = null
            keinText(manuell)
            return
        }
        denkenStarten("Einen Moment.")
        duckHalte("denkt")
        try {
            verarbeite(text)
        } catch (e: Exception) {
            denkGen++
            Protokollierer.fehler("satz_verarbeiten", e)
            sage("Das hat gerade nicht geklappt. Versuche es bitte noch einmal.")
        }
    }

    private var denkFrist: Runnable? = null

    private fun denkenStarten(text: String, fristMs: Long = 90_000L) {
        denkFristLoeschen()
        phase = Phase.DENKT
        zustand = text
        denkFrist = Runnable {
            denkFrist = null
            if (phase == Phase.DENKT) {
                denkGen++
                hoerer?.abbrechen()
                hoerer = null
                duckLoese("hoert")
                Protokollierer.ereignis("denken_frist")
                sage("Das hat zu lange gedauert. Versuche es bitte noch einmal.")
            }
        }.also { haupt.postDelayed(it, fristMs) }
    }

    private fun denkFristLoeschen() {
        denkFrist?.let(haupt::removeCallbacks)
        denkFrist = null
    }

    private fun keinText(manuell: Boolean) {
        val jetzt = jetzt()
        if (gespraech.aktiv) {
            if (gespraech.abgelaufen(jetzt)) gespraechVorbei()
            else hoerenStarten(manuell = false, piep = false, keinSprechenMs = gespraech.restMs(jetzt).coerceAtLeast(2_000))
            return
        }
        if (manuell) sage("Ich habe nichts gehört.") else Ton.ende { weckwortFortsetzen() }
    }

    // ── Verstehen und Handeln ────────────────────────────────────────────

    private fun lage() = Lage(radio.laeuft, klingler.klingelt, sprecher.spricht, notrufAktiv, wetterAnzeige != null, sipKlingelt || simKlingelt)

    /** Beim eigenen Weckwort die Anrede mit dem eigenen Namen vorn und hinten abschneiden, wie es der Filter der festen Wörter tut. */
    private fun ohneEigenenNamen(satz: String): String = if (eigenAktiv) EigenerName.ohneAnrede(satz, eigenName) else satz

    private fun verarbeite(textRoh: String) {
        if (pausiert) return
        val text = ohneEigenenNamen(textRoh)
        val fest = FesteBefehle.erkenne(text, lage(), notrufAn, weckwort)
        if (fest == Aktion.Sage(Notruf.ANSAGE_AUS)) {
            sage(Notruf.ANSAGE_AUS)
            return
        }
        Protokollierer.ereignis("satz_erkannt", mapOf("zeichen" to text.length.toLong()))
        val jetzt = jetzt()
        gespraech.aktivitaet(jetzt)
        if (gespraech.aktiv && gespraech.satz(text, jetzt, weckwort)) {
            verlauf.leeren()
            sage("Tschüss!") { Ton.ende { } }
            return
        }
        val wetterfrage = offeneWetterfrage
        offeneWetterfrage = null
        if (wetterfrage != null && jetzt < wetterNachfrageBis && fest == null && text.any { it.isLetter() }) {
            wetter(wetterfrage.copy(ort = WetterKern.ortAusAntwort(text)), ortMerken = true)
            return
        }
        if (fest != null && (fest == Aktion.KontaktAnlegen || fest is Aktion.AnredeSetzen ||
                fest == Aktion.ZeigDich || fest == Aktion.Pause || fest is Aktion.PauseFuer || fest is Aktion.PauseBis)
        ) {
            fuehreAus(fest, text)
            return
        }
        if (nachfrageKandidaten.isNotEmpty()) {
            handle(Befehl.antwortAufNachfrage(text, nachfrageKandidaten))
            return
        }
        val aktion = fest ?: Aktion.Frage(text)
        fuehreAus(aktion, text)
    }

    private fun fuehreAus(a: Aktion, satz: String) {
        if (pausiert) return
        when (a) {
            Aktion.KontaktAnlegen -> kontaktAnlegen()
            is Aktion.AnredeSetzen -> anredeSetzen(a.name)
            is Aktion.Anrufen -> anrufWunsch(a.satz)
            is Aktion.RadioSpielen -> radioSpielen(a.sender)
            Aktion.RadioAn -> radioAn()
            Aktion.RadioAus -> { stoppeAnsage(); radio.stopp(); radioName = ""; sage("Radio aus.") }
            Aktion.RadioWelcher -> sage(if (radio.laeuft) "Es läuft ${radio.name}." else "Das Radio ist aus.")
            Aktion.Leiser, Aktion.Lauter -> lautstaerke(if (a == Aktion.Leiser) -1 else 1)
            is Aktion.TimerStellen -> timerStellen(a)
            Aktion.TimerStopp -> timerStopp()
            is Aktion.WeckerStellen -> weckerStellen(a.stunde, a.minute)
            Aktion.WeckerAus -> {
                val n = planer.loescheArt(Weckeintrag.Art.WECKER)
                sage(if (n > 0) "Der Wecker ist gelöscht." else "Es ist kein Wecker gestellt.")
            }
            Aktion.Uhrzeit -> sage(Zeitleser.uhrzeitSagen(LocalDateTime.now()))
            Aktion.Datum -> sage(Zeitleser.datumSagen(LocalDateTime.now()))
            Aktion.UhrzeitUndDatum -> sage(Zeitleser.uhrzeitSagen(LocalDateTime.now()) + " " + Zeitleser.datumSagen(LocalDateTime.now()))
            is Aktion.Wetter -> wetter(a)
            Aktion.ZeigDich -> { beiAnzeige?.invoke("start"); still() }
            Aktion.WetterSchliessen -> { wetterAnzeige = null; still() }
            is Aktion.NotrufStart -> notrufStart(a.nummer, a.wer)
            Aktion.NotrufAbbruch -> notrufAbbrechen()
            Aktion.NotrufHilfeDa -> { kette?.hilfeDa(); still() }
            Aktion.Auflegen -> auflegen()
            Aktion.Annehmen -> anrufAnnehmen()
            is Aktion.Einkauf -> einkaufEintragen(a.posten)
            is Aktion.Suche -> suche(a.frage, a.hier)
            Aktion.Quelle -> sage(if (letzteQuellen.isEmpty()) "Dazu habe ich keine Quelle." else LlmKern.quelleSagen(letzteQuellen))
            Aktion.Stopp -> { stoppeAnsage(); klingler.stopp(); still() }
            Aktion.GespraechStart -> gespraechStarten()
            Aktion.Pause -> pausenAnsage(0L, "Ich höre nicht mehr zu.")
            is Aktion.PauseFuer -> {
                val sek = a.sekunden.coerceIn(10L, Pausenbefehl.HOECHSTENS_SEK)
                pausenAnsage(System.currentTimeMillis() + sek * 1000, Pausenbefehl.ansageFuer(sek))
            }
            is Aktion.PauseBis -> pausenAnsage(
                Pausenbefehl.ende(a, System.currentTimeMillis(), java.time.ZoneId.systemDefault()),
                Pausenbefehl.ansageBis(a.stunde, a.minute, a.morgen)
            )
            is Aktion.Merken -> merken(a.text, a.art)
            is Aktion.Nachschlagen -> nachschlagen(a.begriff)
            is Aktion.Vergessen -> vergessen(a.nummer, a.begriff)
            Aktion.GedaechtnisAlles -> sage(Gedaechtnis.bericht(gedaechtnis.lese()))
            is Aktion.Sage -> sage(a.text)
            is Aktion.Frage -> frageModell(a.text)
        }
    }

    // Anrufen (wie 0.1.0, Notrufsperre in Befehl und Anrufer)

    private fun anrufWunsch(satz: String) {
        sipPruefen()
        if (!anrufenKann) { handle(Befehl.entscheide(satz, false, emptyList(), zuordnung)); return }
        braucheRecht(Recht.KONTAKTE) { ok ->
            if (ok) handle(Befehl.entscheide(satz, true, KontakteLeser.lese(context), zuordnung))
            else sage("Ohne Zugriff auf die Kontakte kann ich niemanden anrufen.")
        }
    }

    private fun handle(e: Entscheidung) {
        when (e) {
            is Entscheidung.Anrufen -> {
                nachfrageKandidaten = emptyList()
                if (telefonart == Telefonart.SIP) { sipAnrufen(e.name, e.nummer); return }
                braucheRecht(Recht.TELEFON) { ok ->
                    if (!ok) { sage("Ohne die Telefon-Erlaubnis kann ich nicht anrufen."); return@braucheRecht }
                    // Erst die Ansage zu Ende sprechen, dann waehlen (sonst wird sie vom Anruf abgeschnitten).
                    sage("Ich rufe ${e.name} an.") {
                        radio.stopp(); radioName = ""
                        gespraech.beenden()
                        if (Anrufer.anrufen(context, e.nummer, lautsprecher)) { anrufStatusSetzen(true) } else sage("Der Anruf konnte nicht gestartet werden.")
                    }
                }
            }
            is Entscheidung.Nachfrage -> { nachfrageKandidaten = e.kandidaten; sage(e.text) }
            is Entscheidung.KeinTelefon -> {
                nachfrageKandidaten = emptyList()
                sage(e.text + if (!telefonDa || !simBereit) " Du kannst in den Einstellungen das IP-Telefon der Fritzbox einrichten." else "")
            }
            is Entscheidung.Notruf -> { nachfrageKandidaten = emptyList(); sage(e.text) }
            is Entscheidung.NichtVerstanden -> { nachfrageKandidaten = emptyList(); sage(e.text) }
            is Entscheidung.Abbruch -> { nachfrageKandidaten = emptyList(); sage(e.text) }
        }
    }

    // Radio

    private fun radioAn() {
        val letzter = einstellungen.letzterSender.split('|', limit = 2)
        val s = if (letzter.size == 2 && letzter[1].isNotBlank()) RadioKern.Sender(letzter[0], letzter[1]) else null
        when {
            s != null -> radioStart(s, "")
            lieblinge.isNotEmpty() -> radioSpielen(lieblinge[0].name)
            else -> sage("Welchen Sender soll ich spielen? Sage zum Beispiel: spiel Deutschlandfunk.")
        }
    }

    private fun radioSpielen(anfrage: String) {
        val liebling = RadioKern.lieblingFinden(anfrage, lieblinge)
        if (liebling != null && liebling.url.isNotEmpty()) { radioStart(liebling, ""); return }
        val suche = liebling?.name ?: anfrage
        RadioKern.cacheLesen(einstellungen.senderCache)[Sprache.norm(suche)]?.let { radioStart(it, suche); return }
        if (!Geraet.netzDa(context)) { sage("Ich bin gerade nicht mit dem Internet verbunden."); return }
        zustand = "Ich suche den Sender."
        val gen = ++denkGen
        Thread {
            var fund: RadioKern.Sender? = null
            var erreicht = true
            try { fund = Netz.senderSuche(suche) } catch (e: java.io.IOException) { erreicht = false }
            haupt.post {
                if (gen != denkGen) return@post
                when {
                    fund != null -> radioStart(fund, suche)
                    !erreicht -> sage("Das Senderverzeichnis ist gerade nicht erreichbar.")
                    else -> sage("Ich finde keinen Sender, der so heißt.")
                }
            }
        }.also { it.isDaemon = true; it.name = "ha-radio"; it.start() }
    }

    private fun radioStart(s: RadioKern.Sender, anfrage: String) {
        einstellungen.letzterSender = s.name + "|" + s.url
        if (anfrage.isNotEmpty()) einstellungen.senderCache = RadioKern.cacheMit(einstellungen.senderCache, anfrage, s)
        sage("Ich spiele ${s.name}.") {
            radio.spiele(s.url, s.name) {
                if (anfrage.isNotEmpty()) einstellungen.senderCache = RadioKern.cacheOhne(einstellungen.senderCache, anfrage)
                radioName = ""
                sage("Der Sender startet nicht.")
            }
            radioName = s.name
            meldeZustand()
        }
    }

    private fun lautstaerke(richtung: Int) {
        if (radio.laeuft) radio.schritt(richtung)
        else {
            runCatching { audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, if (richtung < 0) AudioManager.ADJUST_LOWER else AudioManager.ADJUST_RAISE, 0) }
        }
        still()
    }

    // Timer und Wecker

    private fun timerStellen(a: Aktion.TimerStellen) {
        planer.stelle(Weckeintrag.Art.TIMER, System.currentTimeMillis() + a.sekunden * 1000, a.name, a.sekunden)
        timerAnzeigeOffen = true
        timerAktualisieren()
        beiAnzeige?.invoke("timer")
        sage("Timer auf ${Zeitleser.dauerSagen(a.sekunden)} gestellt.")
    }

    private fun timerStopp() {
        if (klingler.klingelt) { klingler.stopp(); still(); return }
        val n = planer.loescheArt(Weckeintrag.Art.TIMER)
        timerAktualisieren()
        sage(if (n > 0) "Der Timer ist gelöscht." else "Es läuft kein Timer.")
    }

    private fun weckerStellen(h: Int, m: Int) {
        val zone = ZoneId.systemDefault()
        val ziel = Zeitleser.naechster(System.currentTimeMillis(), zone, h, m)
        planer.stelle(Weckeintrag.Art.WECKER, ziel)
        val heute = java.time.Instant.ofEpochMilli(ziel).atZone(zone).toLocalDate() == LocalDateTime.now().toLocalDate()
        sage("Wecker gestellt auf ${Zeitleser.weckerSagen(h % 24, m)}${if (heute) "" else " morgen"}.")
    }

    /** Vom Dienst: ein Timer oder Wecker ist abgelaufen. */
    fun alarmKlingelt(id: Int) {
        val e = planer.erledigt(id) ?: return
        timerAktualisieren()
        if (pausiert || klingler.klingelt) return
        Protokollierer.ereignis("alarm_klingelt", mapOf("art" to e.art.ordinal.toLong()))
        stoppeAnsage(Abbruchgrund.KLINGELN)
        hoerer?.abbrechen(); hoerer = null
        weck.stopp()
        denkGen++
        duckLoese("hoert")
        denkenAbschliessen()
        phase = Phase.RUHE
        gespraech.beenden()
        klingelArt = e.art
        val text = checkNotNull(klingelTitel)
        zustand = if (pausiert) statusZeile() else text
        klingler.start(id)
        runCatching { AssistenzDienst.klingelMeldung(context, id, text) }
            .onFailure { Protokollierer.fehler("klingel_meldung", it) }
        klingelSpracheStarten()
    }

    private fun klingelSpracheStarten() {
        if (pausiert) return
        val id = klingler.id ?: return
        if ((!dienstMikrofon && rechteAnfrage == null) || sip.zustand.verbunden || notrufAktiv) return
        if (!Geraet.hat(context, Recht.MIKROFON) || klingelHoerer != null) return
        val aufnahme = AndroidHoerer(context, bevorzugtLokal = true)
        klingelHoerer = aufnahme
        val gestartet = aufnahme.start(fertig = { text ->
            if (klingler.id == id && klingelHoerer === aufnahme) {
                klingelHoerer = null
                if (!klingler.sprache(ohneEigenenNamen(text), weckwort)) haupt.postDelayed(klingelLauschen, 350)
            }
        }, fehler = {})
        if (!gestartet) klingelHoerer = null
    }

    private fun klingelnBeendet(automatisch: Boolean) {
        val warTimer = klingelArt == Weckeintrag.Art.TIMER
        haupt.removeCallbacks(klingelLauschen)
        klingelHoerer?.abbrechen()
        klingelHoerer = null
        klingelArt = null
        AssistenzDienst.klingelMeldungWeg(context)
        zustand = if (pausiert) statusZeile() else "Bereit."
        if (automatisch) sage(if (warTimer) "Timer beendet." else "Wecker beendet.")
        else weckwortFortsetzen()
    }

    fun klingelAnsichtGeoeffnet() { klingelSpracheStarten() }

    fun timerAktualisieren() { timerListe = planer.liste().von(Weckeintrag.Art.TIMER) }

    /** Die Timer-Anzeige schliessen oder wieder zeigen; kein Timer endet dadurch. */
    fun timerAnzeigeSetzen(offen: Boolean) { timerAnzeigeOffen = offen }

    /** Einen einzelnen Timer aus der Anzeige loeschen. */
    fun timerLoeschen(id: Int) { planer.erledigt(id); timerAktualisieren() }

    fun klingelnStoppen(id: Int? = null): Boolean = klingler.stopp(id)

    // Wetter

    private fun wetter(a: Aktion.Wetter, ortMerken: Boolean = false) {
        val ort = WetterKern.ortFuerAnfrage(a.ort, wetterOrt)
        if (ort.isBlank()) {
            offeneWetterfrage = a
            wetterNachfrageBis = jetzt() + 60_000
            sage(WetterKern.ORT_NACHFRAGE) {
                if (offeneWetterfrage === a && Geraet.hat(context, Recht.MIKROFON)) {
                    hoerenStarten(manuell = true, piep = true, keinSprechenMs = 10_000)
                }
            }
            return
        }
        if (ortMerken) {
            einstellungen.wetterOrt = ort
            wetterOrt = ort
        }
        if (!Geraet.netzDa(context)) { sage("Ich bin gerade nicht mit dem Internet verbunden."); return }
        zustand = "Ich hole die Wetterdaten."
        val gen = ++denkGen
        val tage = maxOf(a.tage, if (a.morgen) 2 else 1).coerceIn(1, WetterKern.MAX_TAGE)
        val key = schluessel.lese()
        val jetztZeit = jetztText()
        Thread {
            val abruf = Netz.wetterAbruf(ort, tage)
            val liste = abruf.json?.let { WetterKern.tageLesen(it) }.orEmpty()
            val name = abruf.stelle?.name.orEmpty()
            // Mehrere Tage: das Sprachmodell fasst zusammen wie am PC; ohne Schluessel oder Netz rechnet die App den Ueberblick selbst.
            val mehrere = tage > 1 && !a.morgen && liste.size > 1
            val gesprochen: String? = when {
                abruf.fehler != null -> abruf.fehler
                liste.isEmpty() -> "Ich habe keine Wetterdaten bekommen."
                a.morgen -> WetterKern.morgenAntwort(name, liste)
                tage == 1 -> when (a.stufe) {
                    "temperatur" -> WetterKern.temperaturAntwort(liste.first())
                    "ganz" -> WetterKern.ganzAntwort(name, liste.first(), abruf.json.orEmpty(), LocalDateTime.now().hour)
                    else -> WetterKern.kurzAntwort(liste.first())
                }
                else -> null
            }
            val text = gesprochen ?: run {
                val ki = if (mehrere && key != null) Netz.llm(key, LlmKern.wetterAnfrage(a.frage.ifBlank { "Wie wird das Wetter?" }, name, liste, jetztZeit, weckwort), lang = true)
                    ?.let { LlmKern.lies(it) }?.text?.let(LlmKern::sprechtext).orEmpty() else ""
                ki.ifEmpty { WetterKern.mehrtageAntwort(name, liste, mitHeute = true) }
            }
            haupt.post {
                if (gen != denkGen) return@post
                // Das Schaubild zeigt die ganze Woche und mehr: ab zwei Tagen ausser bei der Frage nach morgen allein.
                if (liste.size > 1 && !a.morgen) {
                    wetterAnzeige = WetterAnzeige(name, liste.take(WetterKern.SCHAUBILD_TAGE))
                    beiAnzeige?.invoke("wetter")
                }
                Protokollierer.ereignis("wetter", mapOf("tage" to tage.toLong(), "schaubild" to if (wetterAnzeige != null) 1L else 0L))
                sage(text)
            }
        }.also { it.isDaemon = true; it.name = "ha-wetter"; it.start() }
    }

    fun wetterSchliessen() { wetterAnzeige = null }

    // Gespraechsmodus

    private fun gespraechStarten() {
        if (!gespraechErlaubt) { sage("Der Gesprächsmodus ist ausgeschaltet. Du kannst ihn in den Einstellungen einschalten."); return }
        verlauf.leeren()
        gespraech.start(jetzt())
        Protokollierer.ereignis("gespraech_start")
        sage("Gerne. Worüber möchtest du sprechen? Zum Beenden sage Tschüss.")
    }

    // ── Gedaechtnis (wie am PC: assi_gedaechtnis.py) ─────────────────────

    private fun merken(text: String, art: String) {
        val r = Gedaechtnis.merken(gedaechtnis.lese(), art, text, java.time.LocalDate.now().toString())
        if (r.vorgang == Gedaechtnis.Vorgang.LEER) { sage("Was soll ich mir merken?"); return }
        if (r.vorgang != Gedaechtnis.Vorgang.VORHANDEN && !gedaechtnis.schreibe(r.liste)) { sage("Das konnte ich nicht sicher speichern."); return }
        Protokollierer.ereignis("gedaechtnis_merken", mapOf("eintraege" to r.liste.size.toLong()))
        sage(when (r.vorgang) {
            Gedaechtnis.Vorgang.NEU -> "Gemerkt, Nummer ${r.nummer}."
            Gedaechtnis.Vorgang.ERSETZT -> "Das hatte ich schon ähnlich. Ich habe Nummer ${r.nummer} aktualisiert."
            else -> "Das wusste ich schon."
        })
    }

    private fun nachschlagen(begriff: String) {
        val treffer = Gedaechtnis.suchen(gedaechtnis.lese(), begriff, 3)
        sage(if (treffer.isEmpty()) "Dazu habe ich nichts gespeichert." else treffer.joinToString(" ") { it.text.trimEnd('.', '!', '?') + "." })
    }

    private fun vergessen(nummer: Int?, begriff: String) {
        val liste = gedaechtnis.lese()
        val nr = nummer ?: Gedaechtnis.suchen(liste, begriff, 2).let { if (it.size == 1) it[0].nummer else null }
        if (nr == null) { sage(if (nummer == null && begriff.isNotBlank() && Gedaechtnis.suchen(liste, begriff, 2).size > 1) "Dazu gibt es mehrere Einträge. Sage: vergiss Nummer, und die Zahl." else "Dazu habe ich nichts gespeichert."); return }
        val (neu, weg) = Gedaechtnis.loeschen(liste, nr)
        if (weg == null) { sage("Diese Nummer gibt es nicht."); return }
        if (!gedaechtnis.schreibe(neu)) { sage("Das konnte ich nicht sicher speichern."); return }
        Protokollierer.ereignis("gedaechtnis_vergessen", mapOf("eintraege" to neu.size.toLong()))
        sage("Vergessen: " + weg.trimEnd('.', '!', '?') + ".")
    }

    // Sprachmodell

    private fun frageModell(text: String) {
        val key = schluessel.lese()
        if (key == null) { sage("Dafür brauche ich den OpenRouter-Schlüssel. Du kannst ihn in den Einstellungen eintragen."); return }
        if (!Geraet.netzDa(context)) { sage("Ich bin gerade nicht mit dem Internet verbunden."); return }
        val gen = ++denkGen
        val body = LlmKern.anfrage(text, verlauf.frisch(jetzt()), jetztText(), anrufenKann, Gedaechtnis.kerntext(gedaechtnis.lese()), anrede = anrede, weckwort = weckwort)
        Thread {
            val antwort = Netz.llm(key, body)?.let { LlmKern.lies(it) }
            haupt.post {
                if (gen != denkGen) return@post
                if (antwort == null) { sage("Das hat gerade nicht geklappt. Versuche es gleich noch einmal."); return@post }
                val aktion = antwort.aktionen.firstOrNull()
                if (aktion != null) { fuehreAus(aktion, text); return@post }
                val t = LlmKern.sprechtext(antwort.text)
                if (t.isEmpty()) sage("Dazu fällt mir nichts ein.")
                else { verlauf.merke(text, t, jetzt()); sage(t) }
            }
        }.also { it.isDaemon = true; it.name = "ha-denken"; it.start() }
    }

    /** Die Quelle nennt nur die Nachfrage "Quelle". [hier] haengt den eingestellten Ort an die Suche. */
    private fun suche(frage: String, hier: Boolean) {
        letzteQuellen = emptyList()
        val key = schluessel.lese()
        if (key == null) {
            sage("${Netzsuche.FEHLER} Für die Suche brauche ich den OpenRouter-Schlüssel.")
            return
        }
        if (!Geraet.netzDa(context)) {
            sage("${Netzsuche.FEHLER} Ich bin gerade nicht mit dem Internet verbunden.")
            return
        }

        denkFristLoeschen()
        zustand = "Ich schaue im Netz nach."
        val gen = ++denkGen
        val ende = jetzt() + Netzsuche.FRIST_MS
        val jetztZeit = jetztText()
        val ort = wetterOrt
        val suchWeckwort = weckwort
        val suchEigenerName = eigenNameAktiv

        fun abschliessen(fund: Netzsuche.Fund?) {
            // Der Hauptthread entscheidet einmal: Ergebnis, Frist oder inzwischen unterbrochen.
            if (gen != denkGen) return
            denkGen++
            if (fund == null || jetzt() >= ende) {
                sage(Netzsuche.FEHLER)
                return
            }
            letzteQuellen = fund.quellen
            verlauf.merke(frage, fund.text, jetzt())
            Protokollierer.ereignis("suche", mapOf("quellen" to fund.quellen.size.toLong()))
            sage(fund.text)
        }

        val frist = Runnable { abschliessen(null) }
        haupt.postDelayed(frist, (ende - jetzt()).coerceAtLeast(0))
        try {
            Thread {
                val fund = try {
                    Netzsuche.abrufen(frage, jetztZeit, hier, ort, ende, ::jetzt,
                        { body, rest -> Netz.llm(key, body, fristMs = rest) },
                        { Protokollierer.fehler("suche_abruf", it) }, suchWeckwort, suchEigenerName)
                } catch (e: Exception) {
                    Protokollierer.fehler("suche", e)
                    null
                }
                haupt.post {
                    haupt.removeCallbacks(frist)
                    abschliessen(fund)
                }
            }.also { it.isDaemon = true; it.name = "ha-suche"; it.start() }
        } catch (e: Exception) {
            haupt.removeCallbacks(frist)
            Protokollierer.fehler("suche_start", e)
            abschliessen(null)
        }
    }

    // ── Einkaufszettel (HAUSGEMACHT) ─────────────────────────────────────

    /** Posten ueber die Schnittstelle von HAUSGEMACHT eintragen und das Ergebnis vorlesen. */
    private fun einkaufEintragen(posten: List<com.robertanrob.handyassistent.logik.Posten>) {
        zustand = "Ich trage auf den Einkaufszettel ein."
        val gen = ++denkGen
        Thread {
            val text = Einkauf.eintragen(posten, EinkaufHausgemacht(context))
            haupt.post {
                if (gen != denkGen) return@post
                Protokollierer.ereignis("einkauf", mapOf("anzahl" to posten.size.toLong()))
                sage(text)
            }
        }.also { it.isDaemon = true; it.name = "ha-einkauf"; it.start() }
    }

    // ── Notruf mit Rufkette ──────────────────────────────────────────────

    private fun notrufLesen() = NotrufKonfig(
        NotrufKonfig.kontakteAusText(einstellungen.notrufKontakte), einstellungen.notrufTest, NotrufKonfig.ziffern(einstellungen.notrufTestnummer)
    )

    fun notrufKetteSetzen(an: Boolean) {
        if (!notrufAn) return
        einstellungen.notrufAnSpeichern(an)
        notrufAn = an
        if (!an && notrufAktiv) notrufAbbrechen()
    }

    fun notrufKontaktHinzu(name: String, nummer: String) {
        val nr = NotrufKonfig.ziffern(nummer)
        if (nr.count { it.isDigit() } < 3) { sage("Bitte gib eine Telefonnummer ein."); return }
        if (Notruf.istNotrufnummer(nr)) { sage("Das ist eine Notrufnummer. Die Leitstelle ruft die Kette zum Schluss ohnehin."); return }
        einstellungen.notrufKontakte = NotrufKonfig.kontakteAlsText(notrufKonfig.kontakte + NotrufKontakt(name.trim(), nr))
        notrufKonfig = notrufLesen()
        sage("${name.trim().ifBlank { "Der Kontakt" }} ist als Notfallkontakt eingetragen.")
    }

    fun notrufKontaktWeg(index: Int) {
        val l = notrufKonfig.kontakte.toMutableList()
        if (index !in l.indices) return
        l.removeAt(index)
        einstellungen.notrufKontakte = NotrufKonfig.kontakteAlsText(l)
        notrufKonfig = notrufLesen()
        sage("Der Notfallkontakt ist entfernt.")
    }

    fun notrufTestSetzen(an: Boolean) {
        if (an && !NotrufKonfig.testnummerGueltig(notrufKonfig.testnummer)) { sage("Trage zuerst eine Testnummer ein. Eine Notrufnummer ist dafür nicht erlaubt."); return }
        einstellungen.notrufTest = an
        notrufKonfig = notrufLesen()
        sage(if (an) "Testmodus an. Ein Notruf geht nur an die Testnummer." else "Testmodus aus. Ein Notruf geht jetzt wirklich an die Kontakte und die Leitstelle.")
    }

    fun notrufTestnummerSetzen(nummer: String) {
        val nr = NotrufKonfig.ziffern(nummer)
        if (nr.isNotEmpty() && !NotrufKonfig.testnummerGueltig(nr)) { sage("Diese Testnummer ist nicht erlaubt. Eine Notrufnummer kann keine Testnummer sein."); return }
        einstellungen.notrufTestnummer = nr
        notrufKonfig = notrufLesen()
        sage(when {
            nr.isNotEmpty() -> "Die Testnummer ist gespeichert."
            notrufKonfig.testmodus -> "Die Testnummer ist entfernt. Der Testmodus bleibt an. Ohne Testnummer wird nicht gewählt."
            else -> "Die Testnummer ist entfernt."
        })
    }

    private val ketteAussen = object : KetteAussen {
        override fun schrittBeginnt(i: Int, schritt: NotrufSchritt) {
            notrufText = (if (schritt.test) "Testnotruf. " else "") + "Ich rufe ${schritt.name}."
            zustand = notrufText
        }
        override fun waehlen(schritt: NotrufSchritt, i: Int): Boolean {
            if (pausiert || !notrufAn) return false
            if (ketteSip) {
                val erlaubt = Notrufkette.darfWaehlen(schritt, notrufLesen())
                val ok = sip.notrufWaehlen(schritt.nummer, notrufAnsagen[schritt.art], erlaubt)
                if (ok) anrufStatusSetzen(true)
                Protokollierer.ereignis("notruf_sip_wahl", mapOf("ok" to if (ok) 1L else 0L))
                return ok
            }
            val ok = Anrufer.notrufWaehlen(context, schritt.nummer, Notrufkette.darfWaehlen(schritt, notrufLesen()))
            if (ok) {
                if (Notruf.istNotrufnummer(schritt.nummer)) {
                    sage("Die Nummer ist in der Telefon-App eingetragen. Tippe auf Anrufen, um die Leitstelle zu erreichen.")
                } else {
                    anrufStatusSetzen(true)
                }
            }
            return ok
        }
        override fun auflegen(): Boolean = if (ketteSip) sip.auflegen() else Anrufer.auflegen(context)
        override fun plane(ms: Long, f: () -> Unit): KetteHandle {
            val r = Runnable { f() }
            haupt.postDelayed(r, ms)
            return object : KetteHandle { override fun stop() { haupt.removeCallbacks(r) } }
        }
        override fun kontaktHilft(schritt: NotrufSchritt) {
            if (ketteSip) sip.ansageStoppen()
            sage("${schritt.name} hat sich gemeldet. Das Gespräch bleibt offen. Du kannst jetzt sprechen.")
        }
        override fun ketteEnde(ergebnis: String) {
            notrufAktiv = false; kette = null; notrufText = ""; ketteSip = false
            ansagen.aufraeumen(); notrufAnsagen.clear()
            Protokollierer.ereignis("notruf_ende")
            when (ergebnis) {
                "erschoepft" -> sage("Niemand ist erreichbar. Wähle selbst am Telefon.")
                "abgebrochen" -> sage("Notruf beendet.")
            }
        }
    }

    /**
     * Notruf auf Zuruf: kurze Ansage, dann nach einer Frist (Stopp bricht ab) die Rufkette.
     * Auf dem Handy mit SIM ueber das Telefon; sonst ueber das IP-Telefon der Fritzbox, dann mit Ansage in der Leitung und Taste 1 der Gegenseite.
     * Im Testmodus nur an die Testnummer.
     */
    private fun notrufStart(nummer: String, wer: String) {
        if (!notrufAn) {
            sage(Notruf.ANSAGE_AUS)
            return
        }
        sipPruefen()
        when (telefonart) {
            Telefonart.KEIN -> { sage("Dieses Gerät kann nicht telefonieren. Richte in den Einstellungen das IP-Telefon ein. Wähle den Notruf bis dahin selbst."); return }
            Telefonart.SIP -> if (!sip.angemeldet) { sage("Das IP-Telefon ist nicht angemeldet. Ich kann keinen Notruf wählen. Wähle den Notruf selbst."); return }
            Telefonart.TELEFON -> {}
        }
        val k = notrufLesen()
        if (k.testmodus && !NotrufKonfig.testnummerGueltig(k.testnummer)) { sage("Testnotruf abgebrochen. Es ist keine gültige Testnummer eingetragen."); return }
        val ueberSip = telefonart == Telefonart.SIP
        if (ueberSip) notrufDurchfuehren(nummer, wer, k, true)
        else braucheRecht(Recht.TELEFON) { ok ->
            if (!ok) { sage("Ohne die Telefon-Erlaubnis kann ich den Notruf nicht wählen. Wähle selbst."); return@braucheRecht }
            notrufDurchfuehren(nummer, wer, k, false)
        }
    }

    private fun notrufDurchfuehren(nummer: String, wer: String, k: NotrufKonfig, ueberSip: Boolean) {
        if (pausiert || !notrufAn) return
        radio.stopp(); radioName = ""; gespraech.beenden(); nachfrageKandidaten = emptyList()
        ketteSip = ueberSip
        val neueKette = Kette(Notrufkette.planen(nummer, wer, k), ketteAussen, mitTaste = ueberSip)
        kette = neueKette
        notrufAktiv = true
        notrufText = "Notruf wird gewählt. Zum Abbrechen sage Stopp oder tippe auf Abbrechen."
        Protokollierer.ereignis("notruf_start", mapOf("test" to if (k.testmodus) 1L else 0L, "kontakte" to k.kontakte.size.toLong(), "sip" to if (ueberSip) 1L else 0L))
        if (ueberSip) notrufAnsagenErzeugen(k.testmodus)
        sage((if (k.testmodus) "Dies ist ein Testnotruf. Es wird nur die Testnummer gewählt. " else "") + "Ich rufe $wer. Sage Stopp, um abzubrechen.") {
            if (kette !== neueKette) return@sage
            val r = Runnable {
                if (!pausiert && kette === neueKette) {
                    fristLauf = null
                    neueKette.start()
                }
            }
            fristLauf = r
            haupt.postDelayed(r, Notrufkette.FRIST_MS)
        }
    }

    /** Die gesprochene Ansage fuer die Leitung wird vorab als Datei erzeugt (waehrend der Frist), je eine fuer Kontakte und Leitstelle. */
    private fun notrufAnsagenErzeugen(test: Boolean) {
        notrufAnsagen.clear()
        for (art in listOf("kontakt", "leitstelle")) {
            ansagen.erzeuge(art, NotrufAnsage.text(art, einstellungen.notrufAnsage, test)) { pfad ->
                if (pfad != null && kette != null) notrufAnsagen[art] = pfad
                else if (pfad == null) Protokollierer.ereignis("notruf_ansage_fehlt")
            }
        }
    }

    /** Knopf Abbrechen und "Stopp": auch waehrend der Frist vor der ersten Wahl. */
    fun notrufAbbrechen() {
        fristLauf?.let { haupt.removeCallbacks(it); fristLauf = null }
        val k = kette
        if (k != null && k.zustand == "neu") { kette = null; notrufAktiv = false; notrufText = ""; sage("Notruf abgebrochen."); return }
        if (k?.abbrechen() != true && notrufAktiv) { notrufAktiv = false; notrufText = "" }
    }

    /** Knopf "Hilfe ist da": der Notfallkontakt hat sich gemeldet, die Kette stoppt, das Gespraech bleibt offen. */
    fun notrufHilfeDa() { kette?.hilfeDa() }

    private fun jetztText(): String {
        val t = LocalDateTime.now()
        return Zeitleser.datumSagen(t).removePrefix("Heute ist ").removeSuffix(".") + ", " + t.hour + ":" + t.minute.toString().padStart(2, '0') + " Uhr"
    }

    private fun kontaktRechtGesperrt() = anrufAnsicht || notrufAktiv || klingler.klingelt

    private fun kontaktAnlegen() {
        if (pausiert) return
        if (kontaktRechtAnfrage != null) return
        nachfrageKandidaten = emptyList()
        kontaktStartEntscheiden()
    }

    private fun kontaktStartEntscheiden(erlaubt: Boolean? = null) {
        if (pausiert) return
        when (val schritt = KontaktRechte.entscheide(pausiert, kontaktRechtGesperrt(), erlaubt) {
            Geraet.hat(context, it)
        }) {
            KontaktRechte.Schritt.Pause -> return
            is KontaktRechte.Schritt.Besetzt -> sage(schritt.ansage)
            is KontaktRechte.Schritt.Abgelehnt -> sage(schritt.ansage)
            is KontaktRechte.Schritt.Fenster -> {
                if (rechteAnfrage == null) kontaktFreigabeVormerken(schritt.recht)
                else sage(schritt.ansage) { kontaktRechtFensterOeffnen(schritt.recht) }
            }
            KontaktRechte.Schritt.Dialog -> {
                if (sprecher.spricht) stoppeAnsage()
                weck.stopp()
                denkenAbschliessen()
                duckLoese("denkt")
                val dialog = KontaktDialog()
                kontaktDialog = dialog
                kontaktStartMs = jetzt()
                kontaktSchritt(dialog, dialog.start)
            }
        }
    }

    private fun kontaktRechtFensterOeffnen(recht: Recht) {
        if (pausiert) return
        if (kontaktRechtGesperrt() || kontaktRechtAnfrage != null) return
        val anfrage = rechteAnfrage ?: run {
            kontaktFreigabeVormerken(recht)
            return
        }
        val vorgang = KontaktRechtAnfrage(recht)
        kontaktRechtAnfrage = vorgang
        Protokollierer.ereignis("kontakt_recht_fenster_start")
        try {
            anfrage.frage(recht) { erlaubt -> kontaktRechtErgebnis(vorgang, erlaubt) }
        } catch (e: Exception) {
            kontaktRechtAnfrage = null
            Protokollierer.fehler("kontakt_recht_fenster_fehler", e)
            kontaktFreigabeVormerken(recht)
        }
    }

    private fun kontaktFreigabeVormerken(recht: Recht) {
        einstellungen.kontaktFreigabeVorgemerkt = true
        val grund = if (recht == Recht.KONTAKTE) KontaktDialog.Speicherfehler.LESERECHT
            else KontaktDialog.Speicherfehler.SCHREIBRECHT
        Protokollierer.ereignis(grund.ereignis)
        sage(grund.ansage)
    }

    internal fun kontaktRechtErgebnisNachNeustart(name: String, erlaubt: Boolean) {
        if (pausiert) return
        val vorgang = kontaktRechtAnfrage ?: return
        if (vorgang.recht.name == name) kontaktRechtErgebnis(vorgang, erlaubt)
    }

    private fun kontaktRechtErgebnis(vorgang: KontaktRechtAnfrage, erlaubt: Boolean) {
        if (pausiert) return
        if (kontaktRechtAnfrage !== vorgang) return
        kontaktRechtAnfrage = null
        rechteAktualisieren()
        val erteilt = erlaubt && Geraet.hat(context, vorgang.recht)
        if (erteilt) {
            Protokollierer.ereignis("kontakt_recht_erlaubt")
            if (!kontaktRechtGesperrt()) kontaktStartEntscheiden(true)
        } else {
            Protokollierer.ereignis("kontakt_recht_abgelehnt")
            if (kontaktRechtGesperrt()) einstellungen.kontaktFreigabeVorgemerkt = true
            else kontaktFreigabeVormerken(vorgang.recht)
        }
    }

    private fun kontaktSchritt(dialog: KontaktDialog, schritt: KontaktDialog.Schritt, warteMs: Long = 150L) {
        if (pausiert || kontaktDialog !== dialog) return
        when (schritt) {
            is KontaktDialog.Schritt.Frage -> {
                kontaktAnzeige = KontaktAnzeige(dialog.anzeigeStand, dialog.anzeigeName, dialog.anzeigeNummer, schritt.text)
                if (kontaktFrage != dialog.frageKennung) {
                    kontaktFristLoeschen()
                    kontaktFrage = dialog.frageKennung
                    kontaktVersuch = 0L
                    kontaktFrist = Runnable {
                        if (pausiert || kontaktDialog !== dialog) return@Runnable
                        kontaktSchritt(dialog, dialog.zeitAbgelaufen())
                    }.also { haupt.postDelayed(it, 45_000L) }
                }
                kontaktFrageSprechen(dialog, schritt.text)
            }
            is KontaktDialog.Schritt.Wiederholen -> {
                phase = Phase.DENKT
                zustand = "Kontakt anlegen."
                fun weiter() {
                    kontaktHoerstartPlanen(dialog, warteMs)
                }
                if (schritt.ansage) {
                    kontaktAnsage(dialog, "Ich höre noch zu.") { weiter() }
                } else {
                    weiter()
                    rahmenAktualisieren()
                }
            }
            is KontaktDialog.Schritt.Ende -> {
                stoppeAnsage(dialog.abbruchgrund)
                sage(schritt.text)
            }
            is KontaktDialog.Schritt.Pruefen -> {
                kontaktFristLoeschen()
                val folge = dialog.speichern(
                    hat = { Geraet.hat(context, it) },
                    anlegen = { daten ->
                        KontaktSpeicher(context.contentResolver).anlegen(daten).also { ergebnis ->
                            if (ergebnis == KontaktDialog.SpeicherErgebnis.Gespeichert) {
                                kontakte = KontakteLeser.lese(context)
                            }
                        }
                    },
                    fehlerMelden = { grund ->
                        kontaktProtokoll(grund.ereignis)
                        if (grund == KontaktDialog.Speicherfehler.LESERECHT ||
                            grund == KontaktDialog.Speicherfehler.SCHREIBRECHT
                        ) einstellungen.kontaktFreigabeVorgemerkt = true
                    }
                )
                kontaktSchritt(dialog, folge)
            }
        }
    }

    private fun kontaktFrageSprechen(dialog: KontaktDialog, text: String, wiederholt: Boolean = false) {
        if (pausiert || kontaktDialog !== dialog) return
        kontaktLaufendeFrageWiederholt = wiederholt
        kontaktAnsage(dialog, text) { abgebrochen ->
            kontaktFrageEndeProtokollieren(abgebrochen)
            if (KontaktDialog.frageErneutSprechen(abgebrochen, wiederholt)) {
                kontaktFrageSprechen(dialog, text, wiederholt = true)
            } else {
                kontaktHoerstartPlanen(dialog, 100L)
            }
        }
    }

    private fun kontaktFrageEndeProtokollieren(abgebrochen: Boolean) {
        val wiederholt = kontaktLaufendeFrageWiederholt ?: return
        kontaktLaufendeFrageWiederholt = null
        kontaktProtokoll("kontakt_frage_ende", mapOf(
            "abgebrochen" to kontaktFlag(abgebrochen),
            "wiederholt" to kontaktFlag(wiederholt)
        ))
    }

    private fun kontaktAnsage(dialog: KontaktDialog, text: String, danach: (Boolean) -> Unit) {
        if (pausiert || kontaktDialog !== dialog) return
        phase = Phase.DENKT
        zustand = "Kontakt anlegen."
        antwort = text
        duckHalte("spricht")
        val gen = kontaktAnsageGen
        sprecher.sprich(text) {
            if (pausiert || kontaktDialog !== dialog || gen != kontaktAnsageGen) return@sprich
            duckLoese("spricht")
            danach(it)
        }
        rahmenAktualisieren()
    }

    private fun kontaktHoerstartPlanen(dialog: KontaktDialog, warteMs: Long) {
        if (pausiert || kontaktDialog !== dialog) return
        kontaktHoerstart?.let(haupt::removeCallbacks)
        kontaktHoerstart = Runnable {
            kontaktHoerstart = null
            kontaktZuhoeren(dialog)
        }.also { haupt.postDelayed(it, warteMs) }
    }

    private fun kontaktZuhoeren(dialog: KontaktDialog) {
        if (pausiert || kontaktDialog !== dialog || kontaktHoerer != null) return
        if (weck.laeuft) {
            kontaktProtokoll("kontakt_weck_stopp")
            weck.stopp()
        }
        val andererHoerer = hoerer != null || klingelHoerer != null || einrichtungHoerer != null ||
            OpenRouterHoerer.mikrofonBelegt
        if (weck.laeuft || weck.mikrofonBelegt || andererHoerer || sprecher.spricht) {
            kontaktProtokoll("kontakt_mikro_warten", mapOf("anderer_hoerer" to kontaktFlag(andererHoerer)))
            kontaktHoerstartPlanen(dialog, 150L)
            return
        }

        var bereit = false
        val aufnahme = AndroidHoerer(context, kontaktEreignis = { ereignis, werte ->
            val erstmalsBereit = ereignis == "on_ready_for_speech" && !bereit
            if (erstmalsBereit) {
                bereit = true
                kontaktVersuch++
            }
            kontaktProtokoll(when (ereignis) {
                "on_ready_for_speech" -> "kontakt_on_ready_for_speech"
                "on_beginning_of_speech" -> "kontakt_on_beginning_of_speech"
                "on_end_of_speech" -> "kontakt_on_end_of_speech"
                "on_error" -> "kontakt_on_error"
                else -> return@AndroidHoerer
            }, werte)
            if (erstmalsBereit) {
                zustand = "Ich höre zu."
                Ton.hoere()
                fuehle()
                kontaktProtokoll("kontakt_ton")
                rahmenAktualisieren()
            }
        }, halter = kontaktErkennung)
        kontaktHoerer = aufnahme
        phase = Phase.HOERT
        zustand = "Mikrofon wird geöffnet."
        duckHalte("hoert")

        fun ergebnis(text: String, code: String? = null) {
            if (pausiert || kontaktDialog !== dialog || kontaktHoerer !== aufnahme) return
            kontaktProtokoll("kontakt_ergebnis", KontaktDialog.ergebnisWerte(text))
            // AndroidHoerer hat den Recognizer vor der Rückmeldung bereits zerstört.
            kontaktHoerer = null
            duckLoese("hoert")
            val schritt = dialog.hoerErgebnis(text, bereit, weckwort, eigenNameAktiv)
            val neuVerbinden = when (code?.toIntOrNull()) {
                SpeechRecognizer.ERROR_RECOGNIZER_BUSY, SpeechRecognizer.ERROR_CLIENT,
                SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED, SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE -> true
                else -> false
            }
            if (neuVerbinden && schritt is KontaktDialog.Schritt.Wiederholen) {
                kontaktSchritt(dialog, schritt.copy(ansage = false), warteMs = 900L)
            } else {
                kontaktSchritt(dialog, schritt)
            }
        }

        val gestartet = aufnahme.start({ ergebnis(it) }, { ergebnis("", it) },
            HoerOptionen(autoEnde = true, keinSprechenMs = 12_000L, stilleMs = KontaktAnzeigeLogik.stilleEndeMs(dialog.anzeigeStand)))
        kontaktProtokoll("kontakt_hoeren_start", mapOf("gestartet" to kontaktFlag(gestartet)))
        if (!gestartet) ergebnis("")
        rahmenAktualisieren()
    }

    /** Knopf Abbrechen auf der Seite "Kontakt anlegen": genau der Weg des gesprochenen Wortes "Abbrechen". */
    fun kontaktAbbrechen() {
        val dialog = kontaktDialog ?: return
        kontaktSchritt(dialog, dialog.antwort("abbrechen", weckwort, eigenNameAktiv))
    }

    /**
     * Knopf Ja oder Nein auf der Seite "Kontakt anlegen": dieselbe Antwort wie das gesprochene "ja" oder "nein".
     * Die laufende Frage und das Zuhören werden dafür beendet; das Mikrofon öffnet hier nichts.
     */
    fun kontaktAntwortTippen(ja: Boolean) {
        val dialog = kontaktDialog ?: return
        if (pausiert || !KontaktAnzeigeLogik.jaNeinSichtbar(dialog.anzeigeStand)) return
        kontaktAnsageGen++
        kontaktHoerstart?.let(haupt::removeCallbacks)
        kontaktHoerstart = null
        kontaktHoerer?.abbrechen()
        kontaktHoerer = null
        Ton.stopp()
        sprecher.stopp()
        duckLoese("spricht")
        duckLoese("hoert")
        kontaktFrageEndeProtokollieren(abgebrochen = true)
        kontaktSchritt(dialog, dialog.antwort(if (ja) "ja" else "nein", weckwort, eigenNameAktiv))
    }

    private fun kontaktFlag(wert: Boolean): Long = if (wert) 1L else 0L

    private fun kontaktProtokoll(ereignis: String, werte: Map<String, Long> = emptyMap()) {
        Protokollierer.ereignis(ereignis, mapOf(
            "seit_start_ms" to (jetzt() - kontaktStartMs),
            "frage" to kontaktFrage,
            "versuch" to kontaktVersuch,
            "weck" to kontaktFlag(weck.laeuft),
            "weck_mikro" to kontaktFlag(weck.mikrofonBelegt),
            "spricht" to kontaktFlag(sprecher.spricht),
            "pausiert" to kontaktFlag(pausiert)
        ) + werte)
    }

    private fun kontaktFristLoeschen() {
        kontaktFrist?.let(haupt::removeCallbacks)
        kontaktFrist = null
    }

    private fun kontaktDialogBeenden(grund: Abbruchgrund? = Abbruchgrund.UNTERBRECHUNG) {
        // Die behaltene Spracherkennung wird in jedem Fall zerstört, damit das Mikrofon frei ist.
        kontaktErkennung.vernichten()
        if (kontaktDialog == null) return
        kontaktFrageEndeProtokollieren(abgebrochen = true)
        if (grund != null) {
            kontaktProtokoll(when (grund) {
                Abbruchgrund.WORT -> "kontakt_abbruch_wort"
                Abbruchgrund.FRIST -> "kontakt_abbruch_frist"
                Abbruchgrund.VERSUCHE -> "kontakt_abbruch_versuche"
                Abbruchgrund.PAUSE -> "kontakt_abbruch_pause"
                Abbruchgrund.ANRUF -> "kontakt_abbruch_anruf"
                Abbruchgrund.KLINGELN -> "kontakt_abbruch_klingeln"
                Abbruchgrund.UNTERBRECHUNG -> "kontakt_abbruch_unterbrechung"
                Abbruchgrund.ABGELEHNT -> "kontakt_abbruch_abgelehnt"
            })
        }
        kontaktDialog = null
        kontaktAnzeige = null
        kontaktFristLoeschen()
        kontaktHoerstart?.let(haupt::removeCallbacks)
        kontaktHoerstart = null
        kontaktHoerer?.abbrechen()
        Ton.stopp()
        kontaktHoerer = null
        kontaktFrage = -1L
        duckLoese("hoert")
        duckLoese("spricht")
        antwort = ""
        phase = Phase.RUHE
        zustand = "Bereit."
    }

    // ── Kontakte zuordnen ────────────────────────────────────────────────

    fun kontakteLaden() {
        braucheRecht(Recht.KONTAKTE) { ok ->
            if (ok) {
                kontakte = KontakteLeser.lese(context)
                zustand = "${kontakte.size} Kontakte geladen."
            } else sage("Ohne Zugriff auf die Kontakte kann ich nichts zuordnen.")
        }
    }

    fun zuordnen(bezeichnung: String, kontaktName: String) {
        if (bezeichnung.isBlank()) { sage("Bitte gib zuerst eine Bezeichnung ein, zum Beispiel Bruder."); return }
        zuordnung = zuordnung.mit(bezeichnung, kontaktName)
        einstellungen.speichereZuordnung(zuordnung)
        sage("${bezeichnung.trim()} ist jetzt ${kontaktName.trim()}.")
    }

    fun zuordnungEntfernen(bezeichnung: String) {
        zuordnung = zuordnung.ohne(bezeichnung)
        einstellungen.speichereZuordnung(zuordnung)
        sage("Zuordnung $bezeichnung entfernt.")
    }

    // ── Einstellungen ────────────────────────────────────────────────────

    fun schluesselSpeichern(wert: String) {
        if (wert.isBlank()) { sage("Es wurde kein Schlüssel eingegeben."); return }
        if (!OpenRouterAnmeldung.istSchluessel(wert)) { sage("Das sieht nicht wie ein OpenRouter-Schlüssel aus. Er beginnt mit s k Strich o r."); return }
        schluesselUebernehmen(wert.trim(), "Schlüssel gespeichert.")
    }

    fun schluesselEntfernen() {
        schluessel.loesche()
        schluesselDa = schluessel.hat()
        kontoText = ""; aufladenAnzeigen = false
        sage("Schlüssel entfernt. Ich nutze jetzt die Erkennung und Stimme des Geräts.")
    }

    // ── OpenRouter verbinden (OAuth PKCE) ────────────────────────────────

    private fun browserOeffnen(adresse: String): Boolean = try {
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(adresse)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        true
    } catch (e: Exception) { Protokollierer.fehler("browser", e); false }

    /** Kachel "Mit OpenRouter verbinden": sagt es an, oeffnet dann die Anmeldeseite im Browser. */
    fun openRouterVerbinden() {
        if (!Geraet.netzDa(context)) { sage(OpenRouterAnmeldung.fehlerText(OpenRouterAnmeldung.Grund.KEIN_NETZ)); return }
        val zufall = ByteArray(32).also { java.security.SecureRandom().nextBytes(it) }
        val verifier = OpenRouterAnmeldung.verifier(zufall)
        val state = OpenRouterAnmeldung.base64url(ByteArray(16).also { java.security.SecureRandom().nextBytes(it) })
        einstellungen.pkceVerifier = verifier
        einstellungen.pkceState = state
        val adresse = OpenRouterAnmeldung.authAdresse(OpenRouterAnmeldung.challenge(verifier), state)
        Protokollierer.ereignis("or_anmeldung_start_https")
        sage("Ich öffne jetzt OpenRouter. Wenn du angemeldet bist, tippe auf Zustimmen oder Authorize.") {
            if (!browserOeffnen(adresse)) sage("Ich konnte keinen Browser öffnen. Du kannst den Schlüssel auch von Hand eintragen.")
        }
    }

    /** Rueckkehr aus dem Browser (App-Link handyassistent://openrouter). */
    fun openRouterRueckruf(adresse: String) {
        val verifier = einstellungen.pkceVerifier
        val state = einstellungen.pkceState
        einstellungen.pkceVerifier = ""; einstellungen.pkceState = ""
        when (val r = OpenRouterAnmeldung.rueckruf(adresse, state)) {
            OpenRouterAnmeldung.Rueckruf.Abgebrochen -> {
                Protokollierer.ereignis("or_anmeldung_abbruch")
                sage("Die Verbindung wurde abgebrochen. Du kannst es noch einmal versuchen oder den Schlüssel von Hand eintragen.")
            }
            OpenRouterAnmeldung.Rueckruf.Unpassend -> {
                Protokollierer.ereignis("or_anmeldung_unpassend")
                sage("Diese Antwort passt nicht zu meiner Anfrage. Bitte starte die Verbindung noch einmal.")
            }
            is OpenRouterAnmeldung.Rueckruf.Code -> {
                if (verifier.isEmpty()) { sage("Die Verbindung wurde nicht von mir gestartet. Bitte starte sie noch einmal."); return }
                sage("Einen Moment, ich hole den Schlüssel.")
                Thread {
                    val t = OpenRouterAnmeldung.tausche(r.code, verifier, Netz.anmeldungHttp)
                    haupt.post {
                        when (t) {
                            is OpenRouterAnmeldung.Tausch.Ok -> { Protokollierer.ereignis("or_anmeldung_ok"); schluesselUebernehmen(t.schluessel, "Verbunden, Schlüssel gespeichert.") }
                            is OpenRouterAnmeldung.Tausch.Fehler -> { Protokollierer.ereignis("or_anmeldung_fehler"); sage(OpenRouterAnmeldung.fehlerText(t.grund)) }
                        }
                    }
                }.also { it.isDaemon = true; it.name = "ha-anmeldung"; it.start() }
            }
        }
    }

    /** Speichert den Schluessel verschluesselt, sagt [meldung] und prueft danach Verbindung und Guthaben. */
    private fun schluesselUebernehmen(wert: String, meldung: String) {
        val ok = schluessel.schreibe(wert)
        schluesselDa = schluessel.hat()
        gesperrtOnline = false
        if (!ok) { sage("Der Schlüssel konnte nicht gespeichert werden."); return }
        if (einrichtung == PersoenlicheEinrichtung.OPENROUTER) einrichtungWeiter()
        else sage(meldung) { verbindungPruefen(nachMeldung = true) }
    }

    /** Verbindung wie am PC pruefen: Schluessel gueltig, Guthaben ansagen. */
    fun verbindungPruefen(nachMeldung: Boolean = false) {
        val key = schluessel.lese()
        if (key == null) { kontoText = ""; sage("Es ist noch kein Schlüssel gespeichert. Tippe auf Mit OpenRouter verbinden."); return }
        if (!nachMeldung) sage("Ich prüfe die Verbindung.")
        Thread {
            val p = OpenRouterAnmeldung.pruefe(key, Netz.anmeldungHttp)
            haupt.post {
                when (p) {
                    is OpenRouterAnmeldung.Pruefung.Ok -> {
                        val (text, leer) = OpenRouterAnmeldung.guthabenAnsage(p.rest)
                        kontoText = "Schlüssel vorhanden und gültig. " + text.substringBefore(" Für Stimme").substringBefore(" Das ist kein")
                        aufladenAnzeigen = leer || p.rest == null
                        sage(text)
                    }
                    OpenRouterAnmeldung.Pruefung.Abgelehnt -> {
                        kontoText = "Der Schlüssel wird nicht angenommen."
                        sage("OpenRouter nimmt den Schlüssel nicht an. Bitte verbinde dich neu oder trage einen neuen Schlüssel ein.")
                    }
                    OpenRouterAnmeldung.Pruefung.KeinNetz -> sage(OpenRouterAnmeldung.fehlerText(OpenRouterAnmeldung.Grund.KEIN_NETZ))
                    OpenRouterAnmeldung.Pruefung.Fehler -> sage(OpenRouterAnmeldung.fehlerText(OpenRouterAnmeldung.Grund.SERVER))
                }
            }
        }.also { it.isDaemon = true; it.name = "ha-pruefung"; it.start() }
    }

    fun guthabenAufladen() {
        sage("Ich öffne die Seite zum Aufladen bei OpenRouter.") { browserOeffnen(OpenRouterAnmeldung.AUFLADEN) }
    }

    /** Rueckfall: Schluesselseite oeffnen; danach wird beim Zurueckkommen die Zwischenablage geprueft. */
    fun schluesselSeiteOeffnen() {
        handEingabeLaeuft = true
        sage("Ich öffne jetzt die Schlüsselseite von OpenRouter. Melde dich an, erzeuge einen Schlüssel und kopiere ihn. Dann komme zurück zu mir.") {
            if (!browserOeffnen(OpenRouterAnmeldung.SCHLUESSEL_SEITE)) sage("Ich konnte keinen Browser öffnen.")
        }
    }

    private fun klemmbrettText(): String? = try {
        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        val clip = cm.primaryClip
        if (clip != null && clip.itemCount > 0) clip.getItemAt(0).text?.toString() else null
    } catch (e: Exception) { null }

    /** Prueft die Zwischenablage (nur mit Fenster im Vordergrund erlaubt). [ausdruecklich] = der Nutzer hat den Knopf getippt. */
    fun klemmbrettPruefen(ausdruecklich: Boolean) {
        if (!ausdruecklich && !handEingabeLaeuft) return
        val k = OpenRouterAnmeldung.schluesselAusKlemmbrett(klemmbrettText())
        if (k == null) {
            if (ausdruecklich) sage("In der Zwischenablage steht kein OpenRouter-Schlüssel. Er beginnt mit s k Strich o r. Kopiere ihn zuerst auf der Schlüsselseite.")
            return
        }
        handEingabeLaeuft = false
        klemmbrettSchluessel = k
        klemmbrettFrage = true
        sage("Schlüssel aus der Zwischenablage übernehmen?")
    }

    fun klemmbrettAntwort(ja: Boolean) {
        klemmbrettFrage = false
        val k = klemmbrettSchluessel
        klemmbrettSchluessel = null
        if (!ja || k == null) { sage("Gut, ich übernehme nichts."); return }
        runCatching { (context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).clearPrimaryClip() }
        schluesselUebernehmen(k, "Schlüssel gespeichert.")
    }

    fun lautsprecherSetzen(an: Boolean) {
        lautsprecher = an
        einstellungen.lautsprecher = an
        sage(if (an) "Lautsprecher bei Anrufen ist an." else "Lautsprecher bei Anrufen ist aus.")
    }

    /** Empfindlichkeit des Weckworts: Schritte in Prozent, mehr = empfindlicher (niedrigere Schwelle). */
    fun empfindlichkeitSchritt(prozentSchritt: Int) {
        val neu = WeckwortEntscheider.begrenze(schwelle - prozentSchritt / 100f)
        schwelle = neu
        entscheider.ruhe = neu
        einstellungen.schwelle = neu
        Protokollierer.ereignis("schwelle", mapOf("prozent" to WeckwortEntscheider.prozent(neu).toLong()))
    }

    fun lieblingHinzu(name: String) {
        val n = name.trim(' ', '.', ',', ';', ':', '!', '?')
        if (n.isEmpty()) { sage("Bitte gib den Namen des Senders ein."); return }
        if (lieblinge.any { Sprache.norm(it.name) == Sprache.norm(n) }) { sage("$n ist schon in der Liste."); return }
        lieblinge = lieblinge + RadioKern.Sender(n, "")
        einstellungen.lieblinge = RadioKern.lieblingeSchreiben(lieblinge)
        sage("$n ist jetzt ein Lieblingssender.")
    }

    fun lieblingWeg(name: String) {
        lieblinge = lieblinge.filter { it.name != name }
        einstellungen.lieblinge = RadioKern.lieblingeSchreiben(lieblinge)
        sage("$name ist aus der Liste entfernt.")
    }

    fun bildschirmImHintergrundSetzen(an: Boolean) {
        bildschirmImHintergrund = an
        einstellungen.bildschirmImHintergrund = an
    }

    fun autostartSetzen(an: Boolean) {
        autostart = an
        einstellungen.autostart = an
        sage(if (an) "Die Assistenz startet beim Hochfahren." else "Die Assistenz startet nicht mehr beim Hochfahren.")
    }

    fun gespraechsmodusSetzen(an: Boolean) {
        gespraechErlaubt = an
        einstellungen.gespraechsmodus = an
        if (!an) gespraech.beenden()
        sage(if (an) "Der Gesprächsmodus ist an." else "Der Gesprächsmodus ist aus.")
    }

    fun einrichtungStarten() {
        einstellungen.einrichtung = einrichtung.name
        when {
            einrichtung == PersoenlicheEinrichtung.OPENROUTER && schluesselDa -> einrichtungWeiter()
            einrichtung == PersoenlicheEinrichtung.WECKWORT && modell == Modell.DA -> einrichtungWeiter()
            else -> einrichtungFragen()
        }
    }

    private fun einrichtungFragen() {
        val schritt = einrichtung
        if (schritt == PersoenlicheEinrichtung.FERTIG || rechteAnfrage == null ||
            einrichtungFrageLaeuft() || einrichtungHoert || modell == Modell.LAEDT) return
        sage(schritt.frage(weckwort, eigenNameAktiv)) {
            if (einrichtung == schritt) einrichtungZuhoeren()
        }
    }

    fun einrichtungZuhoeren() {
        if (pausiert) return
        if (einrichtung == PersoenlicheEinrichtung.FERTIG || einrichtungHoert ||
            rechteAnfrage == null || modell == Modell.LAEDT) return
        einrichtungAufnahmeBeenden()
        if (!Geraet.hat(context, Recht.MIKROFON)) return
        val h = AndroidHoerer(context, bevorzugtLokal = true)
        val gestartet = h.start({ text ->
            einrichtungHoerer = null
            einrichtungHoert = false
            if (text.isNotBlank()) {
                when (einrichtung.sprache(text)) {
                    PersoenlicheEinrichtung.Eingabe.WERT -> einrichtungAktion(text)
                    PersoenlicheEinrichtung.Eingabe.AUSFUEHREN -> einrichtungAktion("")
                    PersoenlicheEinrichtung.Eingabe.SPAETER -> einrichtungWeiter()
                    PersoenlicheEinrichtung.Eingabe.WIEDERHOLEN -> einrichtungFragen()
                }
            }
        }, {}, HoerOptionen(autoEnde = true, keinSprechenMs = 10_000))
        if (gestartet) {
            einrichtungHoerer = h
            einrichtungHoert = true
        } else sage("Die Spracherkennung ist gerade nicht verfügbar. Du kannst die Knöpfe benutzen.")
    }

    fun einrichtungAktion(text: String) {
        when (einrichtung) {
            PersoenlicheEinrichtung.NAME -> {
                val name = PersoenlicheEinrichtung.nameAusAntwort(text)
                if (name.isBlank()) return
                anredeSpeichern(name)
                einrichtungWeiter()
            }
            PersoenlicheEinrichtung.ORT -> {
                val ort = WetterKern.ortAusAntwort(text)
                if (ort.isBlank()) return
                wetterOrt = ort
                einstellungen.wetterOrt = ort
                einrichtungWeiter()
            }
            PersoenlicheEinrichtung.OPENROUTER -> { einrichtungAufnahmeBeenden(); openRouterVerbinden() }
            PersoenlicheEinrichtung.WECKWORT -> { einrichtungAufnahmeBeenden(); weckwortModellLaden() }
            PersoenlicheEinrichtung.FERTIG -> Unit
        }
    }

    fun einrichtungWeiter() {
        if (einrichtung == PersoenlicheEinrichtung.FERTIG) return
        einrichtungAufnahmeBeenden()
        einrichtung = einrichtung.weiter
        einstellungen.einrichtung = einrichtung.name
        if (einrichtung == PersoenlicheEinrichtung.FERTIG) {
            val name = anrede
            sage(if (name.isBlank()) "Die Einrichtung ist abgeschlossen." else "Die Einrichtung ist abgeschlossen, $name.")
        }
    }

    private fun einrichtungFrageLaeuft(): Boolean = sprecher.spricht && antwort == einrichtung.frage(weckwort, eigenNameAktiv)

    fun einrichtungAufnahmeBeenden() {
        einrichtungHoerer?.abbrechen()
        einrichtungHoerer = null
        einrichtungHoert = false
        if (einrichtungFrageLaeuft()) stoppeAnsage()
    }

    fun anredeSetzen(text: String) {
        anredeSpeichern(text.trim().take(80))
        sage(if (anrede.isBlank()) "Die Anrede wurde entfernt." else "Ich nenne dich $anrede.")
    }

    private fun anredeSpeichern(name: String) {
        anrede = name
        einstellungen.anrede = name
    }

    fun wetterOrtSetzen(ort: String) {
        offeneWetterfrage = null
        wetterOrt = ort.trim()
        einstellungen.wetterOrt = wetterOrt
        sage(if (wetterOrt.isEmpty()) "Ich frage beim Wetter nach dem Ort." else "Das Wetter gilt jetzt für $wetterOrt.")
    }

    fun akkuFrageMerken() { einstellungen.akkuGefragt = true; akkuFrageOffen = false }

    fun akkuFrageNoetig(): Boolean = !einstellungen.akkuGefragt && !akkuAusgenommen

    // ── Lebenslauf der Oberflaeche ───────────────────────────────────────

    /** Oberflaeche im Hintergrund und kein Dienst: Mikrofon sofort freigeben. */
    fun ansichtVerlassen() {
        einrichtungAufnahmeBeenden()
        if (dienstAktiv) return
        haupt.removeCallbacks(klingelLauschen)
        klingelHoerer?.abbrechen()
        klingelHoerer = null
        denkFristLoeschen()
        denkGen++
        hoerer?.abbrechen(); hoerer = null
        stoppeAnsage()
        duckung.alleLoesen(); duckungAnwenden()
        phase = Phase.RUHE
        zustand = "Bereit."
    }

    // Zuletzt: Alle Eigenschaften oben sind vorher gesetzt.
    init { laden() }
}

/** Ein einziger Assistent pro Prozess: Dienst und Oberflaeche teilen ihn. */
object AssistentHalter {
    private val sperre = ReentrantLock()
    @Volatile private var instanz: Assistent? = null

    fun hole(context: Context): Assistent = instanz ?: sperre.withLock {
        instanz ?: run {
            Protokollierer.init(context.applicationContext)
            Assistent(context.applicationContext).also { instanz = it }
        }
    }
}
