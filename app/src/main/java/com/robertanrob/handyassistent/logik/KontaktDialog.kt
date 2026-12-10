package com.robertanrob.handyassistent.logik

/** Ein Dialog pro Anlage. Nur die bestätigte Nummer führt zur Prüfung des Kontaktspeichers. */
class KontaktDialog {
    data class Daten(val name: String, val nummer: String)

    internal sealed interface SpeicherErgebnis {
        data object Doppelname : SpeicherErgebnis
        data object Gespeichert : SpeicherErgebnis
        data class Gelesen(val daten: Daten) : SpeicherErgebnis
        data class Fehler(val grund: Speicherfehler) : SpeicherErgebnis
    }

    internal enum class Speicherfehler(val ereignis: String, val ansage: String) {
        LESERECHT("kontakt_speichern_leserecht_fehlt", KontaktRechte.SPEICHERN_VERBOTEN),
        SCHREIBRECHT("kontakt_speichern_schreibrecht_fehlt", KontaktRechte.SPEICHERN_VERBOTEN),
        ZUGRIFF("kontakt_speichern_zugriff_verweigert", KontaktRechte.SPEICHERN_VERBOTEN),
        LESEN("kontakt_speichern_lesen_fehler", "Ich konnte den Kontakt nicht speichern, weil ich das Adressbuch nicht lesen konnte."),
        BATCH("kontakt_speichern_batch_fehler", "Der Kontakt wurde nicht gespeichert. Das Telefonbuch hat den neuen Eintrag abgelehnt."),
        RUECKMELDUNG("kontakt_speichern_rueckmeldung_fehler", FEHLER)
    }

    sealed interface Schritt {
        data class Frage(val text: String) : Schritt
        data class Wiederholen(val ansage: Boolean) : Schritt
        data class Pruefen(val daten: Daten) : Schritt
        data class Ende(val text: String) : Schritt
    }

    private enum class Phase { NAME, NAME_JA, NUMMER, NUMMER_JA, PRUEFEN, DOPPELNAME, ENDE }

    enum class Abbruchgrund { WORT, FRIST, VERSUCHE, PAUSE, ANRUF, KLINGELN, UNTERBRECHUNG, ABGELEHNT }

    var abbruchgrund: Abbruchgrund? = null
        private set

    private var leereVersuche = 0
    private var phase = Phase.NAME
        set(wert) {
            if (field != wert) leereVersuche = 0
            field = wert
        }

    val frageKennung: Long get() = phase.ordinal.toLong()
    private var name = ""
    private var nummer = ""

    // Nur lesend, für die Anzeige. Der Ablauf bleibt unverändert.
    val anzeigeStand: KontaktStand get() = when (phase) {
        Phase.NAME -> KontaktStand.NAME
        Phase.NAME_JA -> KontaktStand.NAME_BESTAETIGEN
        Phase.NUMMER -> KontaktStand.NUMMER
        Phase.NUMMER_JA -> KontaktStand.NUMMER_BESTAETIGEN
        Phase.PRUEFEN -> KontaktStand.SPEICHERN
        Phase.DOPPELNAME -> KontaktStand.DOPPELNAME
        Phase.ENDE -> KontaktStand.ENDE
    }
    /** Der verstandene Name; leer, solange er nicht (mehr) gilt. */
    val anzeigeName: String get() = when (phase) {
        Phase.NAME_JA, Phase.NUMMER, Phase.NUMMER_JA, Phase.PRUEFEN, Phase.DOPPELNAME -> name
        else -> ""
    }
    /** Die verstandene Nummer als Ziffernfolge; leer, solange sie nicht bestätigt wird. */
    val anzeigeNummer: String get() = if (phase == Phase.NUMMER_JA || phase == Phase.PRUEFEN) nummer else ""

    val start = Schritt.Frage("Wie heißt der Kontakt?")

    fun hoerErgebnis(text: String, bereit: Boolean, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD, eigenerName: String? = null): Schritt =
        if (text.isBlank() && !bereit) Schritt.Wiederholen(ansage = false)
        else antwort(text, weckwort, eigenerName)

    fun nichtsVerstanden(): Schritt {
        if (phase == Phase.ENDE || phase == Phase.PRUEFEN) return ende(FEHLER)
        leereVersuche++
        return if (leereVersuche >= 3) keineAntwort(Abbruchgrund.VERSUCHE)
        else Schritt.Wiederholen(ansage = leereVersuche == 2)
    }

    fun zeitAbgelaufen(): Schritt.Ende = keineAntwort(Abbruchgrund.FRIST)

    private fun keineAntwort(grund: Abbruchgrund): Schritt.Ende =
        ende("Ich habe nichts gehört. Kontaktanlage abgebrochen.", grund)

    fun antwort(text: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD, eigenerName: String? = null): Schritt {
        if (text.isBlank()) return nichtsVerstanden()
        // Beim eigenen Weckwort gilt dessen Name als Anrede, die vor "Abbrechen" stehen darf.
        val ohneName = if (eigenerName.isNullOrBlank()) text else EigenerName.ohnePraefix(text, eigenerName)
        val wort = Sprache.norm(weckwort.ohnePraefix(ohneName)).removePrefix("bitte ").removeSuffix(" bitte")
        if (wort in setOf("abbrechen", "stopp", "stop")) return ende("Kontaktanlage abgebrochen.", Abbruchgrund.WORT)
        return when (phase) {
            Phase.NAME -> {
                val kandidat = text.trim().trimEnd('.', '!', '?').trim()
                if (!gueltigerName(kandidat)) Schritt.Frage("Den Namen habe ich nicht verstanden. " + start.text)
                else {
                    name = kandidat
                    phase = Phase.NAME_JA
                    Schritt.Frage("Ich habe $name verstanden. Stimmt das?")
                }
            }
            Phase.NAME_JA -> when (wort) {
                "ja" -> frageNummer()
                "nein" -> { phase = Phase.NAME; start }
                else -> Schritt.Frage("Ich habe $name verstanden. Stimmt das? Sage ja oder nein.")
            }
            Phase.NUMMER -> {
                val kandidat = Telefonnummer.ausSprache(text)
                if (kandidat == null) Schritt.Frage("Die Nummer habe ich nicht verstanden. Wie lautet die Nummer?")
                else {
                    nummer = kandidat
                    phase = Phase.NUMMER_JA
                    nummerBestaetigen()
                }
            }
            Phase.NUMMER_JA -> when (wort) {
                "ja" -> { phase = Phase.PRUEFEN; Schritt.Pruefen(Daten(name, nummer)) }
                "nein" -> frageNummer()
                else -> nummerBestaetigen()
            }
            Phase.DOPPELNAME -> when (wort) {
                "ja" -> { phase = Phase.NAME; name = ""; nummer = ""; start }
                "nein" -> ende("Kontaktanlage abgebrochen.", Abbruchgrund.ABGELEHNT)
                else -> doppelnameFrage()
            }
            Phase.PRUEFEN, Phase.ENDE -> ende(FEHLER)
        }
    }

    fun doppelname(): Schritt {
        check(phase == Phase.PRUEFEN)
        phase = Phase.DOPPELNAME
        return doppelnameFrage()
    }

    internal fun speichern(
        hat: (Recht) -> Boolean,
        anlegen: (Daten) -> SpeicherErgebnis,
        fehlerMelden: (Speicherfehler) -> Unit
    ): Schritt {
        check(phase == Phase.PRUEFEN)
        val daten = Daten(name, nummer)
        fun fehlendesRecht() = when (KontaktRechte.benoetigt.firstOrNull { !hat(it) }) {
            Recht.KONTAKTE -> Speicherfehler.LESERECHT
            Recht.KONTAKTE_SCHREIBEN -> Speicherfehler.SCHREIBRECHT
            else -> null
        }
        fun fehler(grund: Speicherfehler): Schritt.Ende {
            fehlerMelden(grund)
            return ende(grund.ansage)
        }

        fehlendesRecht()?.let { return fehler(it) }
        return when (val ergebnis = anlegen(daten)) {
            SpeicherErgebnis.Doppelname -> doppelname()
            SpeicherErgebnis.Gespeichert -> ende("Gespeichert")
            is SpeicherErgebnis.Gelesen -> {
                if (ergebnis.daten == daten) rueckgelesen(ergebnis.daten)
                else fehler(Speicherfehler.RUECKMELDUNG)
            }
            is SpeicherErgebnis.Fehler -> fehler(fehlendesRecht() ?: ergebnis.grund)
        }
    }

    fun rueckgelesen(daten: Daten?): Schritt.Ende {
        check(phase == Phase.PRUEFEN)
        return ende(if (daten == Daten(name, nummer)) "Gespeichert" else FEHLER)
    }

    private fun doppelnameFrage() =
        Schritt.Frage("Ein Kontakt mit dem Namen $name ist bereits vorhanden. Möchtest du einen anderen Namen eingeben? Sage ja oder nein.")

    private fun frageNummer(): Schritt.Frage {
        phase = Phase.NUMMER
        return Schritt.Frage("Wie lautet die Nummer?")
    }

    private fun nummerBestaetigen() =
        Schritt.Frage("Ich habe ${Telefonnummer.zumVorlesen(nummer)} verstanden. Stimmt das?")

    private fun ende(text: String, grund: Abbruchgrund? = null): Schritt.Ende {
        abbruchgrund = grund
        phase = Phase.ENDE
        name = ""
        nummer = ""
        return Schritt.Ende(text)
    }

    companion object {
        fun frageErneutSprechen(abgebrochen: Boolean, bereitsWiederholt: Boolean): Boolean =
            abgebrochen && !bereitsWiederholt

        fun ergebnisWerte(text: String): Map<String, Long> =
            if (text.isBlank()) mapOf("leer" to 1L) else mapOf("zeichen" to text.length.toLong())

        const val FEHLER = "Ich konnte nicht bestätigen, dass der Kontakt mit dieser Nummer gespeichert wurde."

        fun gueltigerName(name: String): Boolean =
            name.length in 1..160 && name.any { it.isLetter() } && name.none { it.isISOControl() } &&
                Sprache.norm(name) !in setOf("ja", "nein", "abbrechen", "stopp", "stop")

        fun gleicherName(a: String, b: String): Boolean =
            Namensvergleich.normalisiere(a) == Namensvergleich.normalisiere(b) ||
                Sprache.norm(a).let { it.isNotEmpty() && it == Sprache.norm(b) }
    }
}

object Telefonnummer {
    private val format = Regex("""[\p{L}\p{M}0-9+\s(),./\-]+""")
    private val trenner = Regex("""[\s(),./\-]+""")
    private val ziffern = Regex("[0-9]+")
    private val optionaleNull = Regex("""\(\s*0\s*\)""")

    fun ausSprache(text: String): String? {
        if (!format.matches(text) || text.trimStart().startsWith('-') || optionaleNull.containsMatchIn(text)) return null
        val teile = text.replace("+", " + ").split(trenner).filter { it.isNotEmpty() }
        val nummer = StringBuilder()
        var doppelt = false
        for (teil in teile) {
            val wort = Sprache.norm(teil)
            if (teil == "+" || wort == "plus") {
                if (nummer.isNotEmpty() || doppelt) return null
                nummer.append('+')
                continue
            }
            if (wort == "doppelt") {
                if (doppelt) return null
                doppelt = true
                continue
            }
            val gruppe = if (ziffern.matches(teil)) teil else Sprache.zahl(wort)?.toString() ?: return null
            if (doppelt && gruppe.length != 1) return null
            nummer.append(gruppe)
            if (doppelt) nummer.append(gruppe)
            doppelt = false
        }
        val anzahl = nummer.count { it in '0'..'9' }
        return nummer.toString().takeIf { !doppelt && anzahl > 0 }
    }

    fun zumVorlesen(nummer: String): String {
        val gruppen = nummer.removePrefix("+").chunked(3).joinToString(", ") { it.toList().joinToString(" ") }
        return if (nummer.startsWith('+')) "plus $gruppen" else gruppen
    }
}
