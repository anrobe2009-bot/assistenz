package com.robertanrob.handyassistent.logik

/** Wo der Sprachdialog "Neuer Kontakt" gerade steht, nur für die Anzeige. */
enum class KontaktStand { NAME, NAME_BESTAETIGEN, NUMMER, NUMMER_BESTAETIGEN, SPEICHERN, DOPPELNAME, ENDE }

/** Was die Seite "Kontakt anlegen" zeigt. Name und Nummer sind erst gefüllt, wenn sie verstanden wurden. */
data class KontaktAnzeige(val stand: KontaktStand, val name: String, val nummer: String, val frage: String)

/** Reine Logik für die Anzeige. Der Sprachablauf selbst bleibt in [KontaktDialog]. */
object KontaktAnzeigeLogik {
    /** Ja und Nein werden nur gezeigt, wenn der Dialog genau darauf wartet. */
    fun jaNeinSichtbar(stand: KontaktStand): Boolean =
        stand == KontaktStand.NAME_BESTAETIGEN || stand == KontaktStand.NUMMER_BESTAETIGEN || stand == KontaktStand.DOPPELNAME

    const val STILLE_STANDARD_MS = 1_100L
    const val STILLE_JA_NEIN_MS = 700L

    /** Wie lange Stille die Antwort beendet: bei Ja/Nein kürzer, bei Name und Nummer unverändert (dort gibt es Sprechpausen). */
    fun stilleEndeMs(stand: KontaktStand): Long = if (jaNeinSichtbar(stand)) STILLE_JA_NEIN_MS else STILLE_STANDARD_MS

    fun jaBeschreibung(stand: KontaktStand): String = when (stand) {
        KontaktStand.NAME_BESTAETIGEN -> "Ja, der Name stimmt."
        KontaktStand.NUMMER_BESTAETIGEN -> "Ja, die Nummer stimmt."
        KontaktStand.DOPPELNAME -> "Ja, einen anderen Namen eingeben."
        else -> "Ja."
    }

    fun neinBeschreibung(stand: KontaktStand): String = when (stand) {
        KontaktStand.NAME_BESTAETIGEN -> "Nein, der Name stimmt nicht. Noch einmal nennen."
        KontaktStand.NUMMER_BESTAETIGEN -> "Nein, die Nummer stimmt nicht. Noch einmal nennen."
        KontaktStand.DOPPELNAME -> "Nein, das Anlegen abbrechen."
        else -> "Nein."
    }

    /** Ziffern in Dreiergruppen zum Lesen auf dem Bildschirm; ein führendes Plus bleibt an der ersten Gruppe. */
    fun nummerGruppiert(nummer: String): String {
        val ziffern = nummer.filter { it in '0'..'9' }
        if (ziffern.isEmpty()) return ""
        return (if (nummer.startsWith('+')) "+" else "") + ziffern.chunked(3).joinToString(" ")
    }
}
