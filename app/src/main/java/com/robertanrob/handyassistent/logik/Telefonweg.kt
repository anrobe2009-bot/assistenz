package com.robertanrob.handyassistent.logik

/** Einstellung "IP-Telefonie": Automatisch, immer an (zugeschaltet) oder aus. */
enum class SipModus {
    AUTO, AN, AUS;

    companion object {
        fun ausText(t: String?): SipModus = entries.firstOrNull { it.name == t } ?: AUTO
    }
}

/** Ueber welchen Weg diese App gerade telefoniert. */
enum class Telefonart { TELEFON, SIP, KEIN }

/**
 * Welcher Weg gilt? Eine App fuer alle Geraete:
 * - Handy mit Telefonie und SIM: das Telefon, SIP bleibt aus (ausser der Nutzer schaltet es zu).
 * - Geraet ohne Telefonie oder ohne SIM: IP-Telefon ueber die Fritzbox (WLAN), sobald die Zugangsdaten eingetragen sind.
 * Reine Logik, ohne Android.
 */
object Telefonweg {
    fun telefonOk(telefonDa: Boolean, simBereit: Boolean): Boolean = telefonDa && simBereit

    fun weg(telefonDa: Boolean, simBereit: Boolean, modus: SipModus, sipEingerichtet: Boolean, sipAngemeldet: Boolean): Telefonart {
        val telefon = telefonOk(telefonDa, simBereit)
        return when (modus) {
            SipModus.AUS -> if (telefon) Telefonart.TELEFON else Telefonart.KEIN
            SipModus.AUTO -> when { telefon -> Telefonart.TELEFON; sipEingerichtet -> Telefonart.SIP; else -> Telefonart.KEIN }
            SipModus.AN -> when {
                sipEingerichtet && sipAngemeldet -> Telefonart.SIP
                telefon -> Telefonart.TELEFON
                sipEingerichtet -> Telefonart.SIP
                else -> Telefonart.KEIN
            }
        }
    }

    /** Soll die Anmeldung an der Fritzbox laufen (fuer eingehende Anrufe)? Auf einem Handy mit SIM nur, wenn zugeschaltet. */
    fun sipLaeuft(telefonDa: Boolean, simBereit: Boolean, modus: SipModus, sipEingerichtet: Boolean): Boolean =
        sipEingerichtet && when (modus) {
            SipModus.AUS -> false
            SipModus.AN -> true
            SipModus.AUTO -> !telefonOk(telefonDa, simBereit)
        }

    fun anrufenKann(weg: Telefonart): Boolean = weg != Telefonart.KEIN

    /** Berechtigungen je Weg. Das Telefon braucht die Telefonrechte, SIP nur Mikrofon und Kontakte (fuer die Namen). */
    fun rechte(weg: Telefonart): List<Recht> = when (weg) {
        Telefonart.TELEFON -> Faehigkeiten.rechte(true)
        Telefonart.SIP -> listOf(Recht.MIKROFON, Recht.KONTAKTE)
        Telefonart.KEIN -> listOf(Recht.MIKROFON)
    }

    fun rechteDienst(weg: Telefonart): List<Recht> = rechte(weg) + Recht.BENACHRICHTIGUNG

    fun startKacheln(weg: Telefonart): List<String> =
        if (anrufenKann(weg)) listOf("sprechen", "kontakte", "einstellungen") else listOf("sprechen", "einstellungen")

    /** Ein kurzer Satz fuer die Einstellungen: was gerade gilt. */
    fun beschreibung(weg: Telefonart, modus: SipModus, sipEingerichtet: Boolean, sipAngemeldet: Boolean): String = when {
        weg == Telefonart.TELEFON && modus == SipModus.AUS -> "IP-Telefonie ist aus. Es wird über das Telefon gewählt."
        weg == Telefonart.TELEFON -> "Es wird über das Telefon gewählt. IP-Telefonie bleibt aus."
        weg == Telefonart.SIP && sipAngemeldet -> "Es wird über die Fritzbox telefoniert. Das IP-Telefon ist angemeldet."
        weg == Telefonart.SIP -> "Es wird über die Fritzbox telefoniert, aber das IP-Telefon ist nicht angemeldet. Prüfe das WLAN und die Zugangsdaten."
        sipEingerichtet -> "Telefonieren ist ausgeschaltet."
        else -> "Dieses Gerät kann nicht über das Telefon anrufen. Trage die Zugangsdaten des IP-Telefons der Fritzbox ein, dann telefoniere ich über das WLAN."
    }
}
