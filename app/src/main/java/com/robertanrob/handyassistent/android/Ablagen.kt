package com.robertanrob.handyassistent.android

import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import com.robertanrob.handyassistent.logik.EigeneAuswahl
import com.robertanrob.handyassistent.logik.NotrufSchalter
import com.robertanrob.handyassistent.logik.Anzeigeart
import android.content.Context
import android.content.SharedPreferences
import com.robertanrob.handyassistent.logik.Zuordnungsliste
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/** OpenRouter-Schluessel in verschluesselten SharedPreferences (Android Keystore). Der Wert wird nie angezeigt oder protokolliert. */
class SchluesselAblage(private val context: Context) {
    private val sperre = ReentrantLock()
    private var offen: SharedPreferences? = null

    private fun prefs(): SharedPreferences? = sperre.withLock {
        offen?.let { return@withLock it }
        try {
            val master = androidx.security.crypto.MasterKey.Builder(context)
                .setKeyScheme(androidx.security.crypto.MasterKey.KeyScheme.AES256_GCM).build()
            androidx.security.crypto.EncryptedSharedPreferences.create(
                context, "ha_keys_enc", master,
                androidx.security.crypto.EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                androidx.security.crypto.EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
            ).also { offen = it }
        } catch (e: Exception) {
            Protokollierer.fehler("schluesselablage", e)
            null
        }
    }

    fun lese(): String? = prefs()?.getString("openrouter", null)?.takeIf { it.isNotBlank() }
    fun hat(): Boolean = lese() != null
    fun schreibe(schluessel: String): Boolean = prefs()?.edit()?.putString("openrouter", schluessel.trim())?.commit() ?: false
    fun loesche(): Boolean = prefs()?.edit()?.remove("openrouter")?.commit() ?: false
}

/** Einfache Einstellungen und die Zuordnungsliste (nur Bezeichnung und Kontaktname, nie Nummern). */
class EinstellungsAblage internal constructor(private val p: SharedPreferences) {
    constructor(context: Context) : this(context.getSharedPreferences("ha_einstellungen", Context.MODE_PRIVATE)) {
        migriereBestand {
            listOf("ha_gedaechtnis_enc", "ha_keys_enc", "ha_sip_enc").any { datei ->
                context.getSharedPreferences(datei, Context.MODE_PRIVATE).all.keys
                    .any { !it.startsWith("__androidx_security_crypto_encrypted_prefs_") }
            }
        }
    }

    internal fun migriereBestand(hatWeitereAltdaten: () -> Boolean) {
        NotrufMigration.migriere(p, hatWeitereAltdaten) { bisherigerNotrufSchalter() }
        FestwerteMigration.migriere(p, hatWeitereAltdaten)
    }

    /** Anzeige beim Zuhoeren; alte Einstellung "Statusrahmen aus" bleibt als "aus" erhalten. */
    var anzeige: Anzeigeart
        get() = if (p.contains("anzeige")) Anzeigeart.aus(p.getString("anzeige", null))
            else if (p.getBoolean("statusrahmen", true)) Anzeigeart.WELLE_RAHMEN else Anzeigeart.AUS
        set(v) { p.edit().putString("anzeige", v.schluessel).apply() }

    var kontaktFreigabeVorgemerkt: Boolean
        get() = p.getBoolean("kontakt_freigabe_vorgemerkt", false)
        set(v) { p.edit().putBoolean("kontakt_freigabe_vorgemerkt", v).apply() }

    var rahmenFreigabeGefragt: Boolean
        get() = p.getBoolean("rahmen_freigabe_gefragt", false)
        set(v) { p.edit().putBoolean("rahmen_freigabe_gefragt", v).apply() }

    var lautsprecher: Boolean
        get() = p.getBoolean("lautsprecher", false)
        set(v) { p.edit().putBoolean("lautsprecher", v).apply() }

    var weckwort: WeckwortAuswahl
        get() = WeckwortAuswahl.aus(p.getString(WeckwortAuswahl.EINSTELLUNG, null))
        set(v) { p.edit().putString(WeckwortAuswahl.EINSTELLUNG, v.schluessel).apply() }

    /** Pfad der modell.json des eigenen Weckworts auf diesem Gerät, leer = keines. */
    var eigenModellPfad: String
        get() = p.getString("eigen_modell_pfad", "") ?: ""
        set(v) { p.edit().putString("eigen_modell_pfad", v).apply() }

    /** Das Wort, das der Nutzer selbst trainiert hat (für Ansagen und Befehlsfilter). */
    var eigenName: String
        get() = p.getString("eigen_name", "") ?: ""
        set(v) { p.edit().putString("eigen_name", v).apply() }

    /** Die Auswahl "eigen" gilt nur mit Pfad und Namen; sonst die feste Auswahl (siehe EigeneAuswahl). */
    val weckwortWahl: EigeneAuswahl.Wahl
        get() = EigeneAuswahl.waehle(p.getString(WeckwortAuswahl.EINSTELLUNG, null), eigenModellPfad, eigenName)

    /** Schaltet auf das eigene Weckwort um; ein späteres Setzen von [weckwort] schaltet wieder auf ein festes Wort. */
    fun eigenGewaehlt() { p.edit().putString(WeckwortAuswahl.EINSTELLUNG, EigeneAuswahl.SCHLUESSEL).apply() }

    var schwelle: Float
        get() = p.getFloat("weckwort_schwelle", 0.50f)
        set(v) { p.edit().putFloat("weckwort_schwelle", v).apply() }
    /** Dienst soll laufen und beim Hochfahren starten (Standard an). */
    var autostart: Boolean
        get() = p.getBoolean("autostart", true)
        set(v) { p.edit().putBoolean("autostart", v).apply() }
    var bildschirmImHintergrund: Boolean
        get() = p.getBoolean("bildschirm_im_hintergrund", true)
        set(v) { p.edit().putBoolean("bildschirm_im_hintergrund", v).apply() }

    var hintergrundEingerichtet: Boolean
        get() = p.getBoolean("hintergrund_eingerichtet", false)
        set(v) { p.edit().putBoolean("hintergrund_eingerichtet", v).apply() }

    fun hintergrundEinrichten(ausdruecklichGeoeffnet: Boolean = false, verschieben: () -> Boolean) {
        if (!hintergrundEingerichtet && (!bildschirmImHintergrund || ausdruecklichGeoeffnet || verschieben())) {
            hintergrundEingerichtet = true
        }
    }

    val ausdruecklichPausiert: Boolean
        get() = p.getBoolean("pausiert", pauseBisMs > 0 || p.contains("pausiert_seit_start"))

    /** Ende einer zeitbegrenzten Pause (Epoche ms), 0 = offene Pause oder keine. */
    val pauseBisMs: Long get() = p.getLong("pause_bis_ms", 0L)

    fun pauseSpeichern(an: Boolean, bisMs: Long = 0L) {
        val edit = p.edit().putBoolean("pausiert", an).remove("pausiert_seit_start")
        if (an && bisMs > 0) edit.putLong("pause_bis_ms", bisMs) else edit.remove("pause_bis_ms")
        if (!edit.commit()) Protokollierer.ereignis("pause_speichern_fehlgeschlagen")
    }

    var pauseEndeAnsagen: Boolean
        get() = p.getBoolean("pause_ende_ansagen", false)
        set(v) { p.edit().putBoolean("pause_ende_ansagen", v).apply() }

    var gespraechsmodus: Boolean
        get() = p.getBoolean("gespraechsmodus", true)
        set(v) { p.edit().putBoolean("gespraechsmodus", v).apply() }
    /** Lieblingssender: je Zeile "Name" oder "Name|Adresse". */
    var lieblinge: String
        get() = p.getString("lieblinge", "") ?: ""
        set(v) { p.edit().putString("lieblinge", v).apply() }
    var senderCache: String
        get() = p.getString("sender_cache", "") ?: ""
        set(v) { p.edit().putString("sender_cache", v).apply() }
    /** Letzter Sender "Name|Adresse" (fuer "Radio an"). */
    var letzterSender: String
        get() = p.getString("letzter_sender", "") ?: ""
        set(v) { p.edit().putString("letzter_sender", v).apply() }
    var einrichtung: String
        get() = p.getString("persoenliche_einrichtung", null) ?: if (hintergrundEingerichtet) "FERTIG" else "NAME"
        set(v) { p.edit().putString("persoenliche_einrichtung", v).apply() }

    var anrede: String
        get() = p.getString("anrede", "") ?: ""
        set(v) { p.edit().putString("anrede", v).apply() }

    var wetterOrt: String
        get() = p.getString("wetter_ort", "") ?: ""
        set(v) { p.edit().putString("wetter_ort", v).apply() }
    var weckliste: String
        get() = p.getString("weckliste", "") ?: ""
        set(v) { p.edit().putString("weckliste", v).commit() }
    /** Laufende Anmeldung bei OpenRouter (nur bis zur Rueckkehr aus dem Browser; kein Schluessel). */
    var pkceVerifier: String
        get() = p.getString("pkce_verifier", "") ?: ""
        set(v) { p.edit().putString("pkce_verifier", v).commit() }
    var pkceState: String
        get() = p.getString("pkce_state", "") ?: ""
        set(v) { p.edit().putString("pkce_state", v).commit() }
    /** Notfallkontakte je Zeile "Name|Nummer|Klingelzeit"; Testmodus und Testnummer fuer die Rufkette. */
    var notrufKontakte: String
        get() = p.getString("notruf_kontakte", "") ?: ""
        set(v) { p.edit().putString("notruf_kontakte", v).commit() }
    val notrufSchalter: NotrufSchalter
        get() {
            val an = p.getBoolean("notruf_an", false)
            return NotrufSchalter(an, an, p.getBoolean("notruf_test", true))
        }

    private fun bisherigerNotrufSchalter(): NotrufSchalter =
        NotrufSchalter.lesen(
            an = if (p.contains("notruf_an")) p.getBoolean("notruf_an", false) else null,
            test = if (p.contains("notruf_test")) p.getBoolean("notruf_test", true) else null,
            eingerichtet = notrufKontakte.isNotBlank() || notrufTestnummer.isNotBlank() || notrufAnsage.isNotBlank()
        )

    fun notrufAnSpeichern(an: Boolean) {
        val bisherTest = notrufSchalter.testmodus
        p.edit().putBoolean("notruf_an", an).putBoolean("notruf_test", bisherTest).commit()
    }

    var notrufTest: Boolean
        get() = notrufSchalter.testmodus
        set(v) { p.edit().putBoolean("notruf_test", v).commit() }
    var notrufTestnummer: String
        get() = p.getString("notruf_testnummer", "") ?: ""
        set(v) { p.edit().putString("notruf_testnummer", v).commit() }
    /** IP-Telefonie: AUTO, AN oder AUS (siehe SipModus). Die Zugangsdaten stehen verschluesselt in der SipAblage, nicht hier. */
    var sipModus: String
        get() = p.getString("sip_modus", "AUTO") ?: "AUTO"
        set(v) { p.edit().putString("sip_modus", v).commit() }
    /** Freier Satz für die Notrufansage in der SIP-Leitung. */
    var notrufAnsage: String
        get() = p.getString("notruf_ansage", "") ?: ""
        set(v) { p.edit().putString("notruf_ansage", v).commit() }
    var akkuGefragt: Boolean
        get() = p.getBoolean("akku_gefragt", false)
        set(v) { p.edit().putBoolean("akku_gefragt", v).apply() }

    fun zuordnung(): Zuordnungsliste = Zuordnungsliste.ausText(p.getString("zuordnung", ""))
    fun speichereZuordnung(l: Zuordnungsliste) { p.edit().putString("zuordnung", l.alsText()).apply() }
}
