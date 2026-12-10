package com.robertanrob.handyassistent.logik

/** Was nach Neustart des Geraets oder nach einem Update (der Dienst ist dann beendet) zu tun ist. Reine Logik, ohne Android. */
enum class Neustartplan { NICHTS, DIENST_STARTEN }

object Wiederanlauf {
    /**
     * Der Dienst wird immer angestossen, auch ohne Mikrofon-Erlaubnis: ein Start aus BOOT_COMPLETED oder MY_PACKAGE_REPLACED
     * ist fuer Vordergrunddienste erlaubt. Verweigert Android (ab 14) nur den Mikrofon-Typ, laeuft der Dienst ohne Mikrofon
     * weiter und zeigt eine Meldung zum Antippen (siehe [meldungstext]).
     */
    fun plan(autostart: Boolean, ausdruecklichPausiert: Boolean): Neustartplan =
        if (autostart && !ausdruecklichPausiert) Neustartplan.DIENST_STARTEN else Neustartplan.NICHTS

    fun meldungstitel(mikrofonErlaubt: Boolean): String =
        if (mikrofonErlaubt) "Assistent antippen, damit er wieder zuhört" else "Mikrofon erlauben, damit ich zuhören kann"

    fun meldungstext(mikrofonErlaubt: Boolean, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): String =
        if (mikrofonErlaubt) "Android lässt das Mikrofon im Hintergrund nicht starten. Tippe hier, dann höre ich wieder auf ${weckwort.anzeige}."
        else "Ohne Mikrofon-Erlaubnis höre ich nicht auf ${weckwort.anzeige}. Tippe hier, um sie zu geben."
}

/** Die Berechtigungen beim allerersten Start, in dieser Reihenfolge. Ueberlagerung und Akku-Ausnahme folgen danach als eigene Fragen. */
object Ersteinrichtung {
    fun rechte(weg: Telefonart): List<Recht> = buildList {
        add(Recht.MIKROFON)
        add(Recht.BENACHRICHTIGUNG)
        // Telefon-Rechte nur, wenn dieses Geraet ueber das Telefon waehlt (Tablets ohne Telefonie: nie).
        if (weg == Telefonart.TELEFON) { add(Recht.TELEFON); add(Recht.ANRUFE) }
        add(Recht.KONTAKTE)
    }

    /** Alle Rechte, die ueberhaupt erfragt werden duerfen. */
    fun erlaubt(weg: Telefonart): Set<Recht> = (rechte(weg) + Telefonweg.rechteDienst(weg)).toSet()
}

/** Warum hoert der Assistent nicht auf das Weckwort? null = er hoert. */
object Weckwortstatus {
    fun grund(dienstAktiv: Boolean, mikrofonErlaubt: Boolean, mikrofonLaeuft: Boolean, pausiert: Boolean, modellDa: Boolean): String? = when {
        !dienstAktiv -> "Das Weckwort ist nicht aktiv: Der Hintergrunddienst ist aus."
        !mikrofonErlaubt -> "Das Weckwort ist nicht aktiv: Das Mikrofon ist nicht erlaubt."
        !mikrofonLaeuft -> "Das Weckwort ist nicht aktiv: Das Mikrofon läuft nicht. Tippe auf Assistenz starten."
        pausiert -> "Das Weckwort ist nicht aktiv: Die Assistenz ist pausiert."
        !modellDa -> "Das Weckwort ist nicht aktiv: Das Weckwort-Modell fehlt noch."
        else -> null
    }
}
