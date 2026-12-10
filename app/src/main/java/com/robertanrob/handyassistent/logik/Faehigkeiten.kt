package com.robertanrob.handyassistent.logik

/** ANRUFE: Anrufstatus, Rufnummer des Anrufers und Auflegen (drei Android-Berechtigungen, eine Frage). */
enum class Recht { MIKROFON, KONTAKTE, TELEFON, ANRUFE, BENACHRICHTIGUNG, KONTAKTE_SCHREIBEN }

/** Was dieses Geraet kann: Tablets ohne Telefon bekommen kein Telefon-Modul und fragen keine Telefon-Berechtigungen an. */
object Faehigkeiten {
    fun ansage(notrufAn: Boolean): String {
        val grundfunktionen = "Ich kann Radio spielen, Timer und Wecker stellen und das Wetter nennen"
        return if (notrufAn) "$grundfunktionen. Ich kann auch die Notrufkette starten."
        else "$grundfunktionen. Die Notrufkette kommt später."
    }

    fun rechte(telefonDa: Boolean): List<Recht> =
        if (telefonDa) listOf(Recht.MIKROFON, Recht.KONTAKTE, Recht.TELEFON, Recht.ANRUFE) else listOf(Recht.MIKROFON)

    /** Alle Berechtigungen, die der Hintergrunddienst braucht (Benachrichtigung zeigt die Dauer-Meldung des Dienstes). */
    fun rechteDienst(telefonDa: Boolean): List<Recht> = rechte(telefonDa) + Recht.BENACHRICHTIGUNG

    fun startKacheln(telefonDa: Boolean): List<String> =
        if (telefonDa) listOf("sprechen", "kontakte", "einstellungen") else listOf("sprechen", "einstellungen")

    fun darfAnfragen(recht: Recht, telefonDa: Boolean): Boolean = recht in rechteDienst(telefonDa)
}
