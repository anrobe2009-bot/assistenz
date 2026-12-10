package com.robertanrob.handyassistent.android

import android.content.Context
import android.os.SystemClock
import com.robertanrob.handyassistent.BuildConfig
import com.robertanrob.handyassistent.logik.SipEnde
import com.robertanrob.handyassistent.logik.SipHoerer
import com.robertanrob.handyassistent.logik.SipLeitung
import com.robertanrob.handyassistent.logik.SipZugang
import com.robertanrob.handyassistent.logik.TastenSammler
import org.linphone.core.Account
import org.linphone.core.AudioDevice
import org.linphone.core.Call
import org.linphone.core.Core
import org.linphone.core.CoreListenerStub
import org.linphone.core.Factory
import org.linphone.core.MediaEncryption
import org.linphone.core.Player
import org.linphone.core.PlayerListener
import org.linphone.core.Reason
import org.linphone.core.RegistrationState

/**
 * Die SIP-Anbindung ueber das Linphone-SDK (GPLv3). Alles auf dem Hauptthread: Das SDK ruft seine Meldungen dort auf.
 * Zugangsdaten bleiben im Speicher und werden nie in eine Datei geschrieben: Die Konfiguration des Kerns liegt nur im Arbeitsspeicher.
 * Ins Protokoll kommen nur Ereignisnamen und Zahlen, nie Nummern, Namen, Adressen oder das Kennwort.
 */
class LinphoneLeitung(context: Context) : SipLeitung {
    private val ctx = context.applicationContext
    override var hoerer: SipHoerer? = null

    private var kern: Core? = null
    private var konto: Account? = null
    private var anmeldeOk = false
    private var anruf: Call? = null
    private var ansageDatei: String? = null
    private var ansageGespielt = false
    private var verbunden = false
    private var ruftGemeldet = false
    private var lautsprecherAn = false
    private val tasten = TastenSammler({ SystemClock.elapsedRealtime() })

    override val angemeldet: Boolean get() = anmeldeOk
    override val imAnruf: Boolean get() = anruf != null

    private val kernHoerer = object : CoreListenerStub() {
        override fun onAccountRegistrationStateChanged(core: Core, account: Account, state: RegistrationState?, message: String) {
            if (account !== konto) return
            when (state) {
                RegistrationState.Ok -> { anmeldeOk = true; Protokollierer.ereignis("sip_angemeldet"); hoerer?.angemeldet(true, 200) }
                RegistrationState.Failed -> {
                    anmeldeOk = false
                    val code = codeAus(account)
                    Protokollierer.ereignis("sip_anmeldung_fehler", mapOf("code" to code.toLong()))
                    hoerer?.angemeldet(false, code)
                }
                RegistrationState.Cleared, RegistrationState.None -> {
                    if (anmeldeOk) { anmeldeOk = false; hoerer?.angemeldet(false, 0) }
                }
                else -> {}
            }
        }

        override fun onCallStateChanged(core: Core, call: Call, state: Call.State?, message: String) {
            try { anrufZustand(call, state) } catch (e: Exception) { Protokollierer.fehler("sip_anrufzustand", e) }
        }

        override fun onDtmfReceived(core: Core, call: Call, dtmf: Int) {
            val z = dtmf.toChar()
            tasten.neu(z)?.let { Protokollierer.ereignis("sip_taste"); hoerer?.taste(z) }
        }
    }

    private fun codeAus(a: Account): Int {
        val c = runCatching { a.errorInfo?.protocolCode ?: 0 }.getOrDefault(0)
        if (c != 0) return c
        return when (runCatching { a.error }.getOrNull()) {
            Reason.Unauthorized -> 401
            Reason.Forbidden -> 403
            Reason.NotFound -> 404
            Reason.NoResponse, Reason.IOError -> 408
            else -> 0
        }
    }

    private fun kernHolen(): Core? {
        kern?.let { return it }
        return try {
            val f = Factory.instance()
            f.setDebugMode(false, "HA")
            f.enableLogcatLogs(false)
            // Konfiguration nur im Speicher: Das Kennwort landet nie in einer Datei des Kerns.
            val c = f.createCoreWithConfig(f.createConfig(null), ctx)
            c.addListener(kernHoerer)
            c.setUserAgent("Assistenz", BuildConfig.VERSION_NAME)
            c.isIpv6Enabled = false
            c.isVideoCaptureEnabled = false
            c.isVideoDisplayEnabled = false
            c.videoActivationPolicy.let { it.automaticallyAccept = false; it.automaticallyInitiate = false; c.videoActivationPolicy = it }
            c.isEchoCancellationEnabled = true
            c.isKeepAliveEnabled = true
            c.useRfc2833ForDtmf = true
            c.useInfoForDtmf = false
            c.setMediaEncryption(MediaEncryption.None)
            c.isNativeRingingEnabled = false
            c.ring = null
            // Die Fritzbox spricht G.711 (PCMA und PCMU): nur diese, das schont Akku und Leitung.
            for (pt in c.audioPayloadTypes) pt.enable(pt.mimeType == "PCMA" || pt.mimeType == "PCMU")
            c.start()
            kern = c
            c
        } catch (e: Throwable) {
            Protokollierer.fehler("sip_kern", e)
            null
        }
    }

    override fun anmelden(zugang: SipZugang) {
        val c = kernHolen() ?: run { hoerer?.angemeldet(false, 0); return }
        try {
            abmelden()
            val f = Factory.instance()
            c.addAuthInfo(f.createAuthInfo(zugang.benutzer, null, zugang.kennwort, null, null, zugang.server))
            val p = c.createAccountParams()
            val identitaet = f.createAddress("sip:${zugang.benutzer}@${zugang.server}")
            val server = f.createAddress("sip:${zugang.server};transport=udp")
            if (identitaet == null || server == null) { hoerer?.angemeldet(false, 0); return }
            p.setIdentityAddress(identitaet)
            p.setServerAddress(server)
            p.isRegisterEnabled = true
            p.expires = 600
            p.isPublishEnabled = false
            val k = c.createAccount(p)
            konto = k
            c.addAccount(k)
            c.defaultAccount = k
            Protokollierer.ereignis("sip_anmelden")
        } catch (e: Throwable) {
            Protokollierer.fehler("sip_anmelden", e)
            hoerer?.angemeldet(false, 0)
        }
    }

    override fun abmelden() {
        val c = kern ?: return
        try {
            konto?.let { c.removeAccount(it) }
            c.clearAllAuthInfo()
        } catch (e: Throwable) { Protokollierer.fehler("sip_abmelden", e) }
        konto = null
        anmeldeOk = false
    }

    override fun waehlen(nummer: String, ansageDatei: String?): Boolean {
        val c = kernHolen() ?: return false
        val k = konto ?: return false
        if (anruf != null) return false
        return try {
            val domain = k.params.identityAddress?.domain ?: return false
            val ziel = Factory.instance().createAddress("sip:${nummer.replace("#", "%23")}@$domain") ?: return false
            val params = c.createCallParams(null) ?: return false
            params.isVideoEnabled = false
            params.mediaEncryption = MediaEncryption.None
            this.ansageDatei = ansageDatei?.takeIf { java.io.File(it).isFile }
            ansageGespielt = false; verbunden = false; ruftGemeldet = false
            val a = c.inviteAddressWithParams(ziel, params)
            anruf = a
            if (a == null) { this.ansageDatei = null; return false }
            Protokollierer.ereignis("sip_wahl", mapOf("ansage" to if (this.ansageDatei != null) 1L else 0L))
            true
        } catch (e: Throwable) {
            Protokollierer.fehler("sip_wahl", e)
            anruf = null
            false
        }
    }

    override fun annehmen(): Boolean {
        val a = anruf ?: return false
        return try {
            val c = kern ?: return false
            val params = c.createCallParams(a) ?: return false
            params.isVideoEnabled = false
            val r = a.acceptWithParams(params)
            Protokollierer.ereignis("sip_annehmen", mapOf("ok" to if (r == 0) 1L else 0L))
            r == 0
        } catch (e: Throwable) { Protokollierer.fehler("sip_annehmen", e); false }
    }

    override fun auflegen(): Boolean {
        val a = anruf ?: return false
        return try {
            val r = if (a.state == Call.State.IncomingReceived || a.state == Call.State.IncomingEarlyMedia) a.decline(Reason.Declined) else a.terminate()
            Protokollierer.ereignis("sip_auflegen", mapOf("ok" to if (r == 0) 1L else 0L))
            r == 0
        } catch (e: Throwable) { Protokollierer.fehler("sip_auflegen", e); false }
    }

    override fun lautsprecher(an: Boolean) {
        lautsprecherAn = an
        routeSetzen()
    }

    private fun routeSetzen() {
        val c = kern ?: return
        if (!lautsprecherAn) return
        runCatching {
            val d = c.audioDevices.firstOrNull { it.type == AudioDevice.Type.Speaker && it.hasCapability(AudioDevice.Capabilities.CapabilityPlay) }
            if (d != null) c.outputAudioDevice = d
        }.onFailure { Protokollierer.fehler("sip_route", it) }
    }

    override fun ansageStoppen() {
        runCatching { anruf?.player?.close() }
    }

    private fun anrufZustand(call: Call, state: Call.State?) {
        when (state) {
            Call.State.IncomingReceived -> {
                if (anruf != null && anruf !== call) { call.decline(Reason.Busy); return }
                anruf = call
                verbunden = false; ruftGemeldet = false; ansageDatei = null
                val adr = call.remoteAddress
                hoerer?.klingelt(adr.username ?: "", adr.displayName ?: "")
            }
            Call.State.OutgoingRinging, Call.State.OutgoingEarlyMedia -> {
                if (!ruftGemeldet) { ruftGemeldet = true; hoerer?.ruft() }
            }
            Call.State.StreamsRunning -> {
                routeSetzen()
                if (!verbunden) {
                    verbunden = true
                    Protokollierer.ereignis("sip_verbunden")
                    ansageSpielen(call)
                    hoerer?.verbunden()
                }
            }
            Call.State.Error, Call.State.End -> {
                if (anruf !== call) return
                val code = runCatching { call.errorInfo?.protocolCode ?: 0 }.getOrDefault(0)
                val ausgehend = call.dir == Call.Dir.Outgoing
                val ende = when {
                    verbunden -> SipEnde.AUFGELEGT
                    code in setOf(486, 600) -> SipEnde.BESETZT
                    code == 603 && ausgehend -> SipEnde.ABGELEHNT
                    ausgehend -> SipEnde.NICHT_ERREICHBAR
                    else -> SipEnde.AUFGELEGT
                }
                val war = verbunden
                anruf = null; verbunden = false; ansageDatei = null
                Protokollierer.ereignis("sip_beendet", mapOf("code" to code.toLong(), "verbunden" to if (war) 1L else 0L))
                hoerer?.beendet(ende, war)
            }
            else -> {}
        }
    }

    private fun ansageSpielen(call: Call) {
        val datei = ansageDatei ?: return
        if (ansageGespielt) return
        ansageGespielt = true
        try {
            val p: Player = call.player ?: return
            p.addListener(object : PlayerListener {
                override fun onEofReached(player: Player) { runCatching { player.close() } }
            })
            val o = p.open(datei)
            val s = if (o == 0) p.start() else -1
            Protokollierer.ereignis("sip_ansage", mapOf("ok" to if (s == 0) 1L else 0L))
        } catch (e: Throwable) { Protokollierer.fehler("sip_ansage", e) }
    }

    /** Beendet den Kern (App-Ende). Danach darf die Leitung nicht mehr benutzt werden. */
    fun beenden() {
        val c = kern ?: return
        runCatching { c.removeListener(kernHoerer) }
        runCatching { c.stop() }
        kern = null; konto = null; anruf = null; anmeldeOk = false
    }
}
