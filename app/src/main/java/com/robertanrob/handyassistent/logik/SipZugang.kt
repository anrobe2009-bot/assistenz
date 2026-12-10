package com.robertanrob.handyassistent.logik

/**
 * Zugangsdaten des IP-Telefons an der Fritzbox. Das Kennwort steht nie in toString, nie im Protokoll und nie in einem Satz,
 * der vorgelesen wird. Reine Logik, ohne Android.
 */
data class SipZugang(val server: String = STANDARD_SERVER, val benutzer: String = "", val kennwort: String = "") {
    val eingerichtet: Boolean get() = server.isNotBlank() && benutzer.isNotBlank() && kennwort.isNotBlank()

    override fun toString(): String = "SipZugang(server=$server, benutzer=$benutzer, kennwort=***)"

    companion object {
        const val STANDARD_SERVER = "fritz.box"

        /** "sip:", "http://", Schraegstriche, Port und Leerzeichen weg; leer ergibt den Standard. */
        fun serverBereinigen(roh: String): String {
            var s = roh.trim().lowercase()
            s = s.removePrefix("sip:").removePrefix("sips:").removePrefix("https://").removePrefix("http://")
            s = s.substringBefore('/').substringBefore(':').trim()
            return s.ifEmpty { STANDARD_SERVER }
        }

        /** Ein Name aus Buchstaben, Ziffern und . _ - * # ; keine Leer- oder Sonderzeichen, die eine SIP-Adresse brechen. */
        fun benutzerGueltig(b: String): Boolean = b.isNotBlank() && b.length <= 64 && b.all { it.isLetterOrDigit() || it in "._-*+" }

        fun serverGueltig(s: String): Boolean = s.isNotEmpty() && s.length <= 100 && s.all { it.isLetterOrDigit() || it in ".-" } && !s.startsWith('.') && !s.startsWith('-')

        /** null = in Ordnung, sonst ein Satz, der erklaert, was fehlt. */
        fun pruefe(server: String, benutzer: String, kennwort: String): String? {
            val sv = serverBereinigen(server)
            return when {
                !serverGueltig(sv) -> "Die Adresse der Fritzbox ist ungültig. Meist heißt sie fritz.box, sonst 192.168.178.1."
                benutzer.isBlank() -> "Der Benutzername fehlt. Es ist der Name, den du in der Fritzbox für das IP-Telefon vergeben hast."
                !benutzerGueltig(benutzer.trim()) -> "Der Benutzername darf nur Buchstaben, Ziffern und Punkt oder Strich enthalten."
                kennwort.isBlank() -> "Das Kennwort fehlt. Es ist das Kennwort, das du in der Fritzbox für das IP-Telefon vergeben hast."
                kennwort.any { it == '\n' || it == '\r' } -> "Das Kennwort darf keinen Zeilenumbruch enthalten."
                else -> null
            }
        }

        fun ausEingabe(server: String, benutzer: String, kennwort: String): SipZugang =
            SipZugang(serverBereinigen(server), benutzer.trim(), kennwort.trim())
    }
}

/** Was in der Fritzbox eingerichtet werden muss, Schritt fuer Schritt, so geschrieben, dass es vorgelesen werden kann. */
object SipAnleitung {
    val SCHRITTE: List<String> = listOf(
        "Öffne am Computer oder am Handy im Heimnetz die Seite fritz Punkt box und melde dich mit dem Kennwort der Fritzbox an.",
        "Wähle links Telefonie und dann Telefoniegeräte.",
        "Wähle unten Neues Gerät einrichten.",
        "Wähle Telefon, mit oder ohne Anrufbeantworter, und dann Weiter.",
        "Wähle LAN oder WLAN, IP-Telefon, und dann Weiter.",
        "Gib einen Namen für das Gerät ein, zum Beispiel Assistenz. Gib einen Benutzernamen ein, zum Beispiel tablet. Denke dir ein Kennwort aus, mit Buchstaben und Ziffern. Schreibe beides auf. Dann Weiter.",
        "Wähle die Rufnummer, über die ausgehende Anrufe laufen sollen. Wähle dann, auf welche eingehenden Anrufe das Gerät klingeln soll, am besten auf alle. Dann Weiter und Übernehmen.",
        "Öffne in der Assistenz die Einstellungen und den Bereich IP-Telefon. Trage die Adresse fritz Punkt box, den Benutzernamen und das Kennwort ein und tippe auf Speichern und anmelden.",
        "Wenn die Anmeldung nicht klappt: Das Gerät muss im selben WLAN wie die Fritzbox sein. Versuche statt fritz Punkt box die Adresse 192 Punkt 168 Punkt 178 Punkt 1."
    )

    fun alsText(): String = SCHRITTE.mapIndexed { i, s -> "Schritt ${i + 1}: $s" }.joinToString(" ")
}

/** Die Antwort der Fritzbox auf die Anmeldung, als Satz fuer den Nutzer. */
object SipFehler {
    fun anmeldung(code: Int): String = when (code) {
        401, 403, 407 -> "Die Fritzbox lehnt die Anmeldung ab. Benutzername oder Kennwort stimmen nicht."
        404 -> "Die Fritzbox kennt dieses IP-Telefon nicht. Prüfe den Benutzernamen."
        408, 480, 503, 504 -> "Die Fritzbox antwortet nicht. Ist das Gerät im selben WLAN wie die Fritzbox?"
        in 200..299 -> "Das IP-Telefon ist angemeldet."
        else -> "Die Anmeldung an der Fritzbox hat nicht geklappt."
    }

    fun ende(e: SipEnde, ausgehend: Boolean): String = when (e) {
        SipEnde.BESETZT -> "Es ist besetzt."
        SipEnde.NICHT_ERREICHBAR -> if (ausgehend) "Niemand ist erreichbar." else "Der Anruf ist beendet."
        SipEnde.ABGELEHNT -> "Der Anruf wurde abgelehnt."
        SipEnde.AUFGELEGT -> "Das Gespräch ist beendet."
    }

    /** Die Fritzbox erwartet Ziffern, Stern und Raute; "+" wird zu "00", Leer- und Bindestriche fallen weg. */
    fun nummerFuerFritzbox(nummer: String): String {
        val roh = nummer.trim()
        val plus = roh.startsWith("+")
        val rest = roh.filter { it.isDigit() || it == '*' || it == '#' }
        return if (plus) "00$rest" else rest
    }
}
