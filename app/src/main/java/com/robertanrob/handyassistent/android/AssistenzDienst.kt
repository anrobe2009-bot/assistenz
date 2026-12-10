package com.robertanrob.handyassistent.android

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.robertanrob.handyassistent.MainActivity
import com.robertanrob.handyassistent.R
import com.robertanrob.handyassistent.logik.Recht
import com.robertanrob.handyassistent.logik.Pausenbefehl
import com.robertanrob.handyassistent.logik.Wiederanlauf

/**
 * Vordergrunddienst (Typen microphone und mediaPlayback): haelt den Prozess am Leben, zeigt die dauerhafte Meldung
 * "Assistenz hoert auf das gewählte Weckwort" mit den Knoepfen Öffnen und Pause und gibt dem Assistenten Hintergrund-Aufrufe (Alarm, Zuhoeren).
 */
class AssistenzDienst : Service() {
    companion object {
        private const val KANAL = "assistenz_dauer"
        private const val KANAL_ALARM = "assistenz_klingeln"
        private const val KANAL_ANZEIGE = "assistenz_anzeige"
        private const val MELDUNG_ANZEIGE = 3
        private const val MELDUNG = 1
        private const val MELDUNG_NEUSTART = 4
        private const val MELDUNG_PAUSE = 5
        private const val MELDUNG_ALARM = 2
        const val A_START = "com.robertanrob.handyassistent.START"
        private const val A_WEITER = "com.robertanrob.handyassistent.WEITER"
        const val A_PAUSE = "com.robertanrob.handyassistent.PAUSE"
        const val A_ZUHOEREN = "com.robertanrob.handyassistent.ZUHOEREN"
        const val A_ALARM = "com.robertanrob.handyassistent.ALARM_DIENST"
        const val A_ANNEHMEN = "com.robertanrob.handyassistent.ANNEHMEN"
        const val A_AUFLEGEN = "com.robertanrob.handyassistent.AUFLEGEN"
        const val A_BEENDEN = "com.robertanrob.handyassistent.BEENDEN"
        const val X_ID = "id"

        @Volatile var laeuft = false; private set

        /** Startet den Dienst (nur aus sichtbarer App oder Meldung heraus erlaubt). true = Start angestossen. */
        fun starte(context: Context): Boolean = try {
            ContextCompat.startForegroundService(context, Intent(context, AssistenzDienst::class.java).setAction(A_START)); true
        } catch (e: Exception) { Protokollierer.fehler("dienst_start", e); false }

        /**
         * Nach Hochfahren oder Update: Der Start des Dienstes ist aus diesen Ereignissen erlaubt. Verweigert Android nur das
         * Mikrofon (ab Android 11/14 aus dem Hintergrund), meldet [onCreate] das und zeigt die Meldung zum Antippen.
         */
        fun starteBeimHochfahren(context: Context) {
            if (!starte(context)) meldungZumStarten(context)
        }

        fun neustartMeldungWeg(context: Context) {
            context.getSystemService(NotificationManager::class.java).cancel(MELDUNG_NEUSTART)
        }

        /** Ein Timer oder Wecker ist fällig. Bei blockiertem Dienststart übernimmt der Assistent im Prozess. */
        fun alarm(context: Context, id: Int) {
            if (EinstellungsAblage(context).ausdruecklichPausiert) {
                AssistentHalter.hole(context).alarmKlingelt(id)
                return
            }
            val i = Intent(context, AssistenzDienst::class.java).setAction(A_ALARM).putExtra(X_ID, id)
            try {
                if (laeuft) context.startService(i) else ContextCompat.startForegroundService(context, i)
            } catch (e: Exception) {
                Protokollierer.fehler("dienst_alarm", e)
                AssistentHalter.hole(context).alarmKlingelt(id)
            }
        }

        fun pauseEnde(context: Context) {
            val assistent = AssistentHalter.hole(context)
            if (!assistent.pausiert) return
            assistent.pauseEnde()
            if (!assistent.pausiert && !laeuft && assistent.autostart) starteBeimHochfahren(context)
        }

        fun pauseAntippen(context: Context) {
            val assistent = AssistentHalter.hole(context)
            if (!assistent.pausiert) return
            assistent.pauseSetzen(false)
            if (!assistent.dienstMikrofon) starteBeimHochfahren(context)
        }

        private fun pauseAntippenIntent(context: Context): PendingIntent = PendingIntent.getBroadcast(
            context, 25, Intent(context, AlarmEmpfaenger::class.java).setAction(AlarmEmpfaenger.AKTION_PAUSE_ANTIPPEN),
            PendingIntent.FLAG_IMMUTABLE
        )

        fun pauseMeldung(context: Context, bisMs: Long) {
            if (!Geraet.hat(context, Recht.BENACHRICHTIGUNG)) return
            kanaele(context)
            neustartMeldungWeg(context)
            val antippen = pauseAntippenIntent(context)
            val n = NotificationCompat.Builder(context, KANAL)
                .setSmallIcon(R.drawable.ic_launcher)
                .setContentTitle(Pausenbefehl.titel(bisMs))
                .setContentText("Antippen zum Beenden")
                .setContentIntent(antippen).addAction(0, "Pause beenden", antippen)
                .setOngoing(true).setSilent(true).build()
            context.getSystemService(NotificationManager::class.java).notify(MELDUNG_PAUSE, n)
        }

        fun pauseMeldungWeg(context: Context) {
            context.getSystemService(NotificationManager::class.java).cancel(MELDUNG_PAUSE)
        }

        private fun kanaele(context: Context) {
            if (Build.VERSION.SDK_INT < 26) return
            val nm = context.getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel(KANAL, "Assistenz im Hintergrund", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Zeigt, dass die Assistenz auf das gewählte Weckwort hört."
                setShowBadge(false)
            })
            nm.createNotificationChannel(NotificationChannel(KANAL_ANZEIGE, "Anzeigen der Assistenz", NotificationManager.IMPORTANCE_HIGH).apply {
                setSound(null, null)
                setShowBadge(false)
            })
            nm.createNotificationChannel(NotificationChannel(KANAL_ALARM, "Timer und Wecker", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Meldung, wenn ein Timer oder Wecker abläuft."
                setSound(null, null)
            })
        }

        fun anzeigeGesehen(context: Context) {
            context.getSystemService(NotificationManager::class.java).cancel(MELDUNG_ANZEIGE)
        }

        internal fun bildschirmIntent(context: Context, seite: String? = null) =
            Intent(context, MainActivity::class.java).apply {
                if (seite != null) putExtra("seite", seite)
            }
                .setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_NEW_TASK)

        private fun oeffnen(context: Context, seite: String, code: Int): PendingIntent = PendingIntent.getActivity(
            context, code, bildschirmIntent(context, seite),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        internal fun meldungZumStarten(context: Context) {
            if (!Geraet.hat(context, Recht.BENACHRICHTIGUNG)) return
            kanaele(context)
            val mik = Geraet.hat(context, Recht.MIKROFON)
            val weckwort = EinstellungsAblage(context).weckwort
            val n = NotificationCompat.Builder(context, KANAL_ANZEIGE)
                .setSmallIcon(R.drawable.ic_launcher).setContentTitle(Wiederanlauf.meldungstitel(mik))
                .setContentText(Wiederanlauf.meldungstext(mik, weckwort))
                .setStyle(NotificationCompat.BigTextStyle().bigText(Wiederanlauf.meldungstext(mik, weckwort)))
                .setContentIntent(oeffnen(context, "start", 10)).setAutoCancel(true).build()
            context.getSystemService(NotificationManager::class.java).notify(MELDUNG_NEUSTART, n)
        }

        internal fun klingelMeldung(context: Context, id: Int, titel: String) {
            if (!Geraet.hat(context, Recht.BENACHRICHTIGUNG)) return
            kanaele(context)
            val stopp = PendingIntent.getBroadcast(context, id,
                Intent(context, AlarmEmpfaenger::class.java).setAction(AlarmEmpfaenger.AKTION_STOPP).putExtra(X_ID, id),
                PendingIntent.FLAG_IMMUTABLE)
            val vollbild = PendingIntent.getActivity(context, 31,
                bildschirmIntent(context, "start"),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            val n = NotificationCompat.Builder(context, KANAL_ALARM)
                .setSmallIcon(R.drawable.ic_launcher).setContentTitle(titel)
                .setContentText("Antippen zum Stoppen")
                .setCategory(NotificationCompat.CATEGORY_ALARM).setPriority(NotificationCompat.PRIORITY_MAX)
                .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
                .setContentIntent(stopp).addAction(0, "Stopp", stopp)
                .setFullScreenIntent(vollbild, true).setAutoCancel(true)
                .setTimeoutAfter(Klingelrunde.MAX_MS)
                .build()
            context.getSystemService(NotificationManager::class.java).notify(MELDUNG_ALARM, n)
        }

        internal fun klingelMeldungWeg(context: Context) {
            context.getSystemService(NotificationManager::class.java).cancel(MELDUNG_ALARM)
        }
    }

    private lateinit var assistent: Assistent
    private val wachSperre by lazy {
        getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "handyassistent:weckwort")
    }

    override fun onCreate() {
        super.onCreate()
        Protokollierer.init(applicationContext)
        assistent = AssistentHalter.hole(applicationContext)
        kanaele(this)
        laeuft = true
        runCatching { Rahmenfenster(this) }
            .onSuccess { assistent.rahmenfensterSetzen(it::anzeigen) }
            .onFailure { Protokollierer.fehler("statusrahmen", it) }
        assistent.beiZustand = { melden() }
        assistent.beiAnzeige = ::anzeigeOeffnen
        vordergrund(mikrofon = Build.VERSION.SDK_INT < 30 || Geraet.hat(this, Recht.MIKROFON))
    }

    private fun vordergrund(mikrofon: Boolean) {
        val n = baueMeldung()
        val medien = if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK else 0
        val typ = if (Build.VERSION.SDK_INT >= 30 && mikrofon) {
            medien or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
        } else medien
        try {
            ServiceCompat.startForeground(this, MELDUNG, n, typ)
            val mik = mikrofon && Geraet.hat(this, Recht.MIKROFON)
            assistent.dienstGestartet(mik)
            pauseMeldungWeg(this)
            if (mik || assistent.pausiert) neustartMeldungWeg(this) else meldungZumStarten(this)
        } catch (e: Exception) {
            Protokollierer.fehler("dienst_vordergrund", e)
            try {
                ServiceCompat.startForeground(this, MELDUNG, n, medien)
                assistent.dienstGestartet(false)
                pauseMeldungWeg(this)
                if (!assistent.pausiert) meldungZumStarten(this)
            } catch (ex: Exception) {
                Protokollierer.fehler("dienst_medien", ex)
                stopSelf()
            }
        }
    }

    private fun aktion(a: String, code: Int): PendingIntent = PendingIntent.getService(
        this, code, Intent(this, AssistenzDienst::class.java).setAction(a), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
    )

    private fun baueMeldung(): Notification {
        val b = NotificationCompat.Builder(this, KANAL)
            .setSmallIcon(R.drawable.ic_launcher)
            .setContentTitle(assistent.meldungTitel())
            .setContentText(assistent.meldungText())
            .setOngoing(true).setOnlyAlertOnce(true).setSilent(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setContentIntent(if (assistent.pausiert) pauseAntippenIntent(this) else oeffnen(this, "start", 12))
            .addAction(0, "Öffnen", oeffnen(this, "start", 12))
            .addAction(0, if (assistent.pausiert) "Pause beenden" else "Pause",
                if (assistent.pausiert) pauseAntippenIntent(this) else aktion(A_PAUSE, 21))
        if (assistent.anrufAktiv && !assistent.pausiert) b.addAction(0, "Auflegen", aktion(A_AUFLEGEN, 24))
        if (assistent.modell != Assistent.Modell.DA && !assistent.pausiert) b.addAction(0, "Zuhören", aktion(A_ZUHOEREN, 23))
        return b.build()
    }

    private val haupt = android.os.Handler(android.os.Looper.getMainLooper())
    private var anzeigeAusstehend: Runnable? = null
    private var anzeigeSeite: String? = null

    private fun anzeigeOeffnen(seite: String) {
        assistent.wunschSeite = seite
        anzeigeVerwerfen()
        if (assistent.rechteAnfrage != null) return
        anzeigeSeite = seite

        // Ein Start aus dem Hintergrund kann von Android blockiert werden.
        runCatching { startActivity(bildschirmIntent(this, seite)) }
            .onFailure { Protokollierer.fehler("anzeige_start", it) }
        anzeigeAusstehend = Runnable {
            if (assistent.rechteAnfrage == null && Geraet.hat(this, Recht.BENACHRICHTIGUNG) &&
                (seite != "anruf" || assistent.anrufAktiv)
            ) {
                val titel = when (seite) {
                    "anruf" -> "Anruf aktiv"
                    "wetter" -> "Wetter-Schaubild"
                    "timer" -> "Timer anzeigen"
                    else -> "Assistenz öffnen"
                }
                val anzeigen = oeffnen(this, seite, 30)
                val meldung = NotificationCompat.Builder(this, KANAL_ANZEIGE)
                    .setSmallIcon(R.drawable.ic_launcher).setContentTitle(titel)
                    .setContentIntent(anzeigen).setAutoCancel(true)
                    .setPriority(NotificationCompat.PRIORITY_HIGH)
                    .addAction(0, "Öffnen", anzeigen)
                if (seite == "anruf") {
                    // Anruf-Fenster auch ueber anderen Apps und bei gesperrtem Bildschirm (Vollbild-Meldung wie bei jedem Telefon).
                    meldung.setCategory(NotificationCompat.CATEGORY_CALL).setFullScreenIntent(anzeigen, true)
                    if (assistent.simKlingelt || assistent.sipKlingelt) meldung.addAction(0, "Annehmen", aktion(A_ANNEHMEN, 25))
                    meldung.addAction(0, "Auflegen", aktion(A_AUFLEGEN, 24))
                }
                getSystemService(NotificationManager::class.java).notify(MELDUNG_ANZEIGE, meldung.build())
            }
        }.also { haupt.postDelayed(it, 600) }
    }

    private fun anzeigeVerwerfen() {
        anzeigeAusstehend?.let(haupt::removeCallbacks)
        anzeigeAusstehend = null
        anzeigeSeite = null
        anzeigeGesehen(this)
    }

    private val pausenTakt = Runnable {
        if (System.currentTimeMillis() >= assistent.pauseBisMs) assistent.pauseEnde()
        else melden()
    }

    private fun melden() {
        haupt.removeCallbacks(pausenTakt)
        if (assistent.pausiert && assistent.pauseBisMs > 0) {
            val rest = assistent.pauseBisMs - System.currentTimeMillis()
            haupt.postDelayed(pausenTakt, rest.coerceIn(0L, 30_000L))
        }
        if (assistent.pausiert) anzeigeVerwerfen()
        if (anzeigeSeite == "anruf" && !assistent.anrufAktiv) anzeigeVerwerfen()
        val sollLauschen = assistent.dienstMikrofon && !assistent.pausiert &&
            assistent.modell == Assistent.Modell.DA
        if (sollLauschen && !wachSperre.isHeld) wachSperre.acquire()
        if (!sollLauschen && wachSperre.isHeld) wachSperre.release()
        runCatching { getSystemService(NotificationManager::class.java).notify(MELDUNG, baueMeldung()) }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            A_START -> if (!assistent.dienstMikrofon && Geraet.hat(this, Recht.MIKROFON)) {
                vordergrund(mikrofon = true)
            }
            A_PAUSE -> assistent.pauseOffen()
            A_WEITER -> pauseAntippen(this)
            A_ZUHOEREN -> assistent.zuhoerenKnopf()
            A_ANNEHMEN -> assistent.anrufAnnehmen()
            A_AUFLEGEN -> assistent.auflegen()
            A_ALARM -> assistent.alarmKlingelt(intent.getIntExtra(X_ID, -1))
            A_BEENDEN -> { stopSelf(); return START_NOT_STICKY }
        }
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        laeuft = false
        haupt.removeCallbacks(pausenTakt)
        if (wachSperre.isHeld) wachSperre.release()
        assistent.beiZustand = null
        assistent.beiAnzeige = null
        anzeigeVerwerfen()
        assistent.dienstBeendet()
        if (assistent.pausiert) pauseMeldung(this, assistent.pauseBisMs)
        assistent.rahmenfensterSetzen(null)
        Protokollierer.ereignis("dienst_ende")
        super.onDestroy()
    }
}
