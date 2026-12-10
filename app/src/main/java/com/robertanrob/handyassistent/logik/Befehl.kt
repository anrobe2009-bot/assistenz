package com.robertanrob.handyassistent.logik

/** Was auf einen gesprochenen Satz folgt. Anrufen heisst: sofort anrufen, keine Rueckfrage. */
sealed class Entscheidung {
    data class Anrufen(val name: String, val nummer: String) : Entscheidung()
    /** Kurze Nachfrage; [kandidaten] sind die moeglichen Kontakte fuer die naechste Antwort. */
    data class Nachfrage(val text: String, val kandidaten: List<Kontakt> = emptyList()) : Entscheidung()
    data class KeinTelefon(val text: String) : Entscheidung()
    data class Notruf(val text: String) : Entscheidung()
    data class NichtVerstanden(val text: String) : Entscheidung()
    data class Abbruch(val text: String) : Entscheidung()
}

object Befehl {
    const val TEXT_KEIN_TELEFON = "Dieses Gerät hat kein Telefon, deshalb kann ich nicht anrufen. Auf einem Handy rufe ich gern für dich an."
    const val TEXT_NOTRUF = "Notrufnummern wähle ich nie von allein. Bitte wähle den Notruf selbst."
    const val TEXT_NICHT_VERSTANDEN = "Das habe ich nicht verstanden. Sage zum Beispiel: ruf meinen Bruder an."

    private val FUELL = setOf(
        "ruf", "rufe", "ruft", "an", "anrufen", "anruf", "mal", "bitte", "doch", "mein", "meinen", "meine", "meiner", "meinem", "meines",
        "den", "die", "das", "dem", "der", "einmal", "jetzt", "kannst", "du", "mich", "mit", "telefoniere", "telefonier", "telefonieren",
        "wahle", "wahl", "wahlen", "sofort", "doch", "bei", "unseren", "unsere", "unser", "kontakt", "ich", "will", "mochte", "moechte", "soll"
    )
    private val ANRUF_ZEICHEN = setOf("anrufen", "anruf", "telefoniere", "telefonier", "telefonieren", "wahle", "wahlen")

    fun istAnrufBefehl(satz: String): Boolean {
        val w = Namensvergleich.normalisiere(satz).split(' ')
        if (w.any { it in ANRUF_ZEICHEN }) return true
        return w.any { it == "ruf" || it == "rufe" } && "an" in w
    }

    /** Der gesprochene Name ohne Fuellwoerter; leer, wenn keiner genannt wurde. */
    fun ziel(satz: String): String =
        Namensvergleich.normalisiere(satz).split(' ').filter { it.isNotEmpty() && it !in FUELL }.joinToString(" ")

    fun entscheide(satz: String, telefonDa: Boolean, kontakte: List<Kontakt>, zuordnung: Zuordnungsliste): Entscheidung {
        if (!istAnrufBefehl(satz)) return Entscheidung.NichtVerstanden(TEXT_NICHT_VERSTANDEN)
        if (!telefonDa) return Entscheidung.KeinTelefon(TEXT_KEIN_TELEFON)
        val ziel = ziel(satz)
        if (ziel.isEmpty()) return Entscheidung.Nachfrage("Wen soll ich anrufen?")
        if (Notruf.istNotrufWort(ziel) || Notruf.istNotrufnummer(ziel)) return Entscheidung.Notruf(TEXT_NOTRUF)
        if (ziel.any { it.isDigit() }) return Entscheidung.Nachfrage("Nummern wähle ich nicht. Nenne bitte einen Namen.")

        zuordnung.suche(ziel)?.let { kn ->
            val k = kontakte.firstOrNull { Namensvergleich.normalisiere(it.name) == Namensvergleich.normalisiere(kn) }
                ?: return Entscheidung.Nachfrage("$kn ist in deinen Kontakten nicht zu finden. Bitte prüfe die Zuordnung.")
            return anruf(k)
        }
        return when (val e = Namensvergleich.finde(ziel, kontakte)) {
            is Namensvergleich.Ergebnis.Eindeutig -> anruf(e.kontakt)
            is Namensvergleich.Ergebnis.Vielleicht -> Entscheidung.Nachfrage("Meinst du ${e.kontakt.name}?", listOf(e.kontakt))
            is Namensvergleich.Ergebnis.Mehrere ->
                Entscheidung.Nachfrage("Wen meinst du: " + e.kontakte.joinToString(" oder ") { it.name } + "?", e.kontakte)
            Namensvergleich.Ergebnis.Keiner ->
                Entscheidung.Nachfrage("Ich finde niemanden, der $ziel heißt. Unter Kontakte zuordnen kannst du die Bezeichnung festlegen.")
        }
    }

    /** Antwort auf eine Nachfrage: "ja" bei einem Kandidaten, sonst Name eines der Kandidaten, "nein" bricht ab. */
    fun antwortAufNachfrage(satz: String, kandidaten: List<Kontakt>): Entscheidung {
        val n = Namensvergleich.normalisiere(satz)
        val w = n.split(' ')
        if (w.any { it in setOf("nein", "nee", "abbrechen", "stopp", "stop", "nicht") }) return Entscheidung.Abbruch("Gut, ich rufe niemanden an.")
        if (kandidaten.size == 1 && w.any { it in setOf("ja", "jawohl", "genau", "klar", "richtig", "stimmt") }) return anruf(kandidaten[0])
        return when (val e = Namensvergleich.finde(n.split(' ').filter { it !in FUELL && it != "ja" }.joinToString(" "), kandidaten)) {
            is Namensvergleich.Ergebnis.Eindeutig -> anruf(e.kontakt)
            else -> Entscheidung.Nachfrage("Das habe ich nicht verstanden. Sage den Namen oder nein.", kandidaten)
        }
    }

    /** Letzte Stelle vor dem Anruf: Notrufnummern werden nie gewaehlt. */
    fun anruf(k: Kontakt): Entscheidung {
        val ok = k.nummern.firstOrNull { it.isNotBlank() && !Notruf.istNotrufnummer(it) }
        if (ok == null) {
            return if (k.nummern.any { Notruf.istNotrufnummer(it) }) Entscheidung.Notruf(TEXT_NOTRUF)
            else Entscheidung.Nachfrage("${k.name} hat keine Telefonnummer.")
        }
        return Entscheidung.Anrufen(k.name, ok)
    }
}
