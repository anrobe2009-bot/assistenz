package com.robertanrob.handyassistent.ui

/** Die 28 Einträge der Einstellungen, nummeriert in der Reihenfolge der früheren langen Seite. Reine Daten, kein Compose. */
enum class EinstellungsEintrag(val nummer: Int) {
    ANZEIGE_ZUHOEREN(1),
    RAHMEN_FREIGABE(2),
    OPENROUTER_VERBINDEN(3),
    OPENROUTER_PRUEFEN_AUFLADEN(4),
    SCHLUESSEL_VON_HAND(5),
    SCHLUESSEL_SPEICHERN_ENTFERNEN(6),
    HINTERGRUND_STATUS_BILDSCHIRM(7),
    AUTOSTART(8),
    AKKU_OPTIMIERUNG(9),
    HINTERGRUNDDIENST(10),
    WECKWORT_WAEHLEN(11),
    WECKWORT_DOWNLOAD(12),
    EMPFINDLICHKEIT(13),
    PAUSENENDE_ANSAGEN(14),
    GESPRAECHSMODUS(15),
    RADIO_LIEBLINGSSENDER(16),
    ANREDE(17),
    WETTER_WOHNORT(18),
    IP_TELEFON(19),
    IP_TELEFON_ZUGANG(20),
    NOTRUFANSAGE(21),
    LAUTSPRECHER_ANRUFE(22),
    NOTRUFKETTE(23),
    NOTFALLKONTAKTE(24),
    TESTNUMMER(25),
    TESTMODUS(26),
    BERECHTIGUNGEN(27),
    EIGENES_WECKWORT(28)
}

/** Die sieben Kacheln der Einstellungen in der Reihenfolge der Hauptseite. */
enum class EinstellungenGruppe(val titel: String, val eintraege: List<EinstellungsEintrag>) {
    WECKWORT(
        "Weckwort und Zuhören",
        listOf(
            EinstellungsEintrag.WECKWORT_WAEHLEN, EinstellungsEintrag.WECKWORT_DOWNLOAD,
            EinstellungsEintrag.EMPFINDLICHKEIT, EinstellungsEintrag.PAUSENENDE_ANSAGEN,
            EinstellungsEintrag.GESPRAECHSMODUS, EinstellungsEintrag.ANZEIGE_ZUHOEREN,
            EinstellungsEintrag.RAHMEN_FREIGABE, EinstellungsEintrag.EIGENES_WECKWORT
        )
    ),
    HINTERGRUND(
        "Hintergrund",
        listOf(
            EinstellungsEintrag.HINTERGRUND_STATUS_BILDSCHIRM, EinstellungsEintrag.AUTOSTART,
            EinstellungsEintrag.AKKU_OPTIMIERUNG, EinstellungsEintrag.HINTERGRUNDDIENST
        )
    ),
    PERSOENLICHES(
        "Persönliches",
        listOf(EinstellungsEintrag.ANREDE, EinstellungsEintrag.WETTER_WOHNORT, EinstellungsEintrag.RADIO_LIEBLINGSSENDER)
    ),
    TELEFON(
        "Telefon",
        listOf(EinstellungsEintrag.IP_TELEFON, EinstellungsEintrag.IP_TELEFON_ZUGANG, EinstellungsEintrag.LAUTSPRECHER_ANRUFE)
    ),
    NOTRUF(
        "Notruf",
        listOf(
            EinstellungsEintrag.NOTRUFKETTE, EinstellungsEintrag.NOTFALLKONTAKTE, EinstellungsEintrag.TESTNUMMER,
            EinstellungsEintrag.TESTMODUS, EinstellungsEintrag.NOTRUFANSAGE
        )
    ),
    KI_ZUGANG(
        "KI-Zugang",
        listOf(
            EinstellungsEintrag.OPENROUTER_VERBINDEN, EinstellungsEintrag.OPENROUTER_PRUEFEN_AUFLADEN,
            EinstellungsEintrag.SCHLUESSEL_VON_HAND, EinstellungsEintrag.SCHLUESSEL_SPEICHERN_ENTFERNEN
        )
    ),
    BERECHTIGUNGEN("Berechtigungen", listOf(EinstellungsEintrag.BERECHTIGUNGEN));

    /** Name der Kachel für die Sprachausgabe. */
    val beschreibung: String get() = "$titel, Untermenü"
}

/** Kurze Ansage, wo der Nutzer in den Einstellungen ist (für den Betrieb ohne TalkBack). Reine Logik. */
object SeitenAnsage {
    private val ZAHLEN = listOf(
        "null", "ein", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf"
    )

    private fun zahlwort(n: Int): String = ZAHLEN.getOrNull(n) ?: n.toString()

    /** Ansage der Hauptseite; die Anzahl der Bereiche kommt aus der Datenstruktur. */
    fun haupt(gruppen: List<EinstellungenGruppe> = EinstellungenGruppe.entries): String {
        val n = gruppen.size
        val bereiche = if (n == 1) "Ein Bereich." else zahlwort(n).replaceFirstChar { it.uppercase() } + " Bereiche."
        return "Einstellungen. $bereiche Tippe auf einen Bereich."
    }

    /** Ansage einer Unterseite; der Name kommt aus der Gruppe. */
    fun unterseite(g: EinstellungenGruppe): String = "${g.titel}. Zurück mit der Zurück-Taste."

    /** Text für die Seite mit dieser Nummer (-1 = Hauptseite); null, wenn es die Seite nicht gibt. */
    fun fuer(nr: Int, gruppen: List<EinstellungenGruppe> =EinstellungenGruppe.entries): String? =
        if (nr == -1) haupt(gruppen) else gruppen.getOrNull(nr)?.let { unterseite(it) }

    /** Gesprochen wird nur bei einem echten Seitenwechsel und nur, wenn TalkBack nicht selbst vorliest. */
    fun sprechen(talkBackAktiv: Boolean, zuletztAngesagt: Int, jetzt: Int): Boolean =
        !talkBackAktiv && zuletztAngesagt != jetzt

    /** Merker für "noch nichts angesagt". */
    const val NOCH_NICHTS = -2
}
