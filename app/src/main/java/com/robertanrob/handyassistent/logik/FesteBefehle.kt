package com.robertanrob.handyassistent.logik

/**
 * Feste Befehle vor dem Sprachmodell (wie assi.py am PC): Anrufen, Radio, Timer, Wecker, Uhrzeit, Datum, Stopp, leiser/lauter, Gespraech.
 * Alles andere liefert null und geht an das Sprachmodell. Reine Logik, kein Netz.
 */
object FesteBefehle {
    private val VORSPANN = Regex("^(?:bitte )?(?:kannst du )?")

    private val ANREDE_SETZEN = Regex(
        """^(?:bitte\s+)?nenn(?:e)?\s+mich\s+(.+)$""",
        RegexOption.IGNORE_CASE
    )

    private val KONTAKT = Regex("""\bkontakte?\b""")
    private val KONTAKT_ANLEGEN = Regex(
        """\b(anlegen|anlege|anlegst|lege|leg|erstelle|erstellen|hinzufuegen|hinzu|eintragen|trage|trag|speichere|speichern|aufnehmen|nimm|neu|neue|neuen|neuer|neues)\b"""
    )
    private val KONTAKT_ANLEGEN_AUSSCHLUSS = Regex(
        "ruf|rufe|anrufen|telefonier|waehle|nummer von|klingel|loeschen|loesche|zeig|zeige|suche|finde|notfall"
    )

    private val KEIN_SENDER = setOf(
        "musik", "ein lied", "lied", "ein video", "video", "hoerbuch", "ein hoerbuch", "meditation", "ein spiel", "schach", "mal",
        "etwas", "was", "irgendwas", "ein lied vor", "die musik", "das lied", "den song", "ein lied ab", "mir was vor",
        "ein quiz", "quiz", "ein lied von", "mir ein lied", "uns ein lied", "ein spiel mit mir", "mit mir"
    )

    private fun notrufBeiAusgeschalteterKette(satz: String): Aktion.Sage? {
        val n = VORSPANN.replace(Sprache.norm(satz), "").trim()
        val ziel = Befehl.ziel(satz)
        val notruf = n == "notfall" || NotrufErkennung.erkenne(satz) != null ||
            (Befehl.istAnrufBefehl(satz) && (Notruf.istNotrufWort(ziel) ||
                Notruf.istNotrufnummer(ziel) || ziel == "notfall"))
        return if (notruf) Aktion.Sage(Notruf.ANSAGE_AUS) else null
    }

    fun erkenne(text: String, lage: Lage = Lage(), notrufAn: Boolean = true, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): Aktion? {
        val satz = weckwort.ohnePraefix(text)
        if (!notrufAn) notrufBeiAusgeschalteterKette(satz)?.let { return it }
        val n = VORSPANN.replace(Sprache.norm(satz), "").trim()
        if (n.isEmpty()) return null
        val stopp = VORSPANN.replace(Sprache.norm(weckwort.ohneAnrede(text)), "").trim() in STOPP
        ANREDE_SETZEN.matchEntire(satz.trim().trimEnd('.', '!', '?'))?.groupValues?.get(1)
            ?.trim()?.takeIf { it.any(Char::isLetter) }?.let { return Aktion.AnredeSetzen(it) }
        if (lage.notrufLaeuft) {
            if (n in NOTRUF_STOPP || n in AUFLEGEN || stopp) return Aktion.NotrufAbbruch
            if (n in NOTRUF_HILFE) return Aktion.NotrufHilfeDa
        } else NotrufErkennung.erkenne(satz)?.let { return Aktion.NotrufStart(it.first, it.second) }
        if (n in setOf("zeig dich", "zeige dich", "zeig dich bitte")) return Aktion.ZeigDich
        if (lage.wetterZeigt && n in WETTER_ZU) return Aktion.WetterSchliessen
        if (Einkauf.istEinkaufBefehl(satz)) return Aktion.Einkauf(Einkauf.lies(text, weckwort))
        if (lage.sipKlingelt) {
            if (n in ANNEHMEN) return Aktion.Annehmen
            if (n in ABLEHNEN) return Aktion.Auflegen
        }
        if (n in AUFLEGEN) return Aktion.Auflegen
        if (KONTAKT.containsMatchIn(n) && KONTAKT_ANLEGEN.containsMatchIn(n) &&
            !KONTAKT_ANLEGEN_AUSSCHLUSS.containsMatchIn(n))
            return Aktion.KontaktAnlegen
        if (n == "was kannst du") return Aktion.Sage(Faehigkeiten.ansage(notrufAn))
        if (n in QUELLE) return Aktion.Quelle
        if (n == "welche version hast du") return Aktion.Sage(Version.ansage)
        if (n in PAUSE) return Aktion.Pause
        Pausenbefehl.erkenne(n, weckwort)?.let { return it }
        Gedaechtnis.erkenne(text, weckwort)?.let { return it }
        if (Befehl.istAnrufBefehl(satz)) return Aktion.Anrufen(satz)

        if (lage.klingelt && stopp) return Aktion.Stopp
        gespraech(n)?.let { return it }
        radio(n, lage.radioLaeuft)?.let { return it }
        musik(n)?.let { return it }
        timerUndWecker(n, lage)?.let { return it }
        WetterFrage.erkenne(satz, weckwort)?.let { return it }

        if (Regex("\\b(wie spaet|uhrzeit|wie viel uhr|wieviel uhr|wie viele uhr|sag mir die uhrzeit)\\b").containsMatchIn(n)) return Aktion.Uhrzeit
        if (Regex("\\b(welcher tag|welches datum|den wievielten|welcher wochentag|datum|welchen tag haben wir)\\b").containsMatchIn(n)) return Aktion.Datum

        if (n in LEISER) return Aktion.Leiser
        if (n in LAUTER) return Aktion.Lauter
        if (stopp) return Aktion.Stopp
        return null
    }

    private val PAUSE = setOf(
        "pause", "pause bitte", "mach pause", "pausiere", "pausieren", "pausiere bitte", "pausiere dich",
        "hoer auf zuzuhoeren", "hoere auf zuzuhoeren", "hoer bitte auf zuzuhoeren", "hoere bitte auf zuzuhoeren", "hoer nicht mehr zu", "hoere nicht mehr zu",
        "hoer mir nicht mehr zu", "hoer jetzt nicht mehr zu", "nicht mehr zuhoeren", "hoer auf mir zuzuhoeren", "hoer auf zu lauschen", "lausche nicht mehr"
    )

    const val MUSIK_ANSAGE = "Einzelne Lieder kann ich nicht abspielen. Ich kann Radio über das Internet spielen. Sag zum Beispiel: Spiel Deutschlandfunk."

    /** "Spiel Musik", "mach Musik an": Der PC spielt Musik nur als Internetradio, die App genauso. Ehrliche Ansage statt Raten. */
    fun musik(n: String): Aktion? {
        val w = n.split(' ')
        if (w.none { it in setOf("musik", "lied", "song", "lieder", "songs") }) return null
        if (w.any { it in setOf("radio", "aus", "stopp", "leiser", "lauter", "ausmachen", "ausschalten", "timer", "wecker") }) return null
        if (w.first() !in setOf("spiel", "spiele", "mach", "mache", "ich", "hoer", "hoere", "spielt", "mir", "gib", "lass", "kannst", "kennst")) return null
        return Aktion.Sage(MUSIK_ANSAGE)
    }

    private val ANNEHMEN = setOf(
        "annehmen", "nimm an", "nimm den anruf an", "nimm ab", "geh ran", "geh dran", "abheben", "heb ab", "hebe ab", "anruf annehmen",
        "den anruf annehmen", "ja", "ja bitte", "nimm das gespraech an", "ans telefon gehen", "geh ans telefon"
    )
    private val ABLEHNEN = setOf("ablehnen", "lehne ab", "lehn ab", "anruf ablehnen", "den anruf ablehnen", "nicht annehmen", "nein", "nicht abheben", "ignorieren")

    private val AUFLEGEN = setOf(
        "auflegen", "leg auf", "lege auf", "leg bitte auf", "bitte auflegen", "leg doch auf", "aufhaengen", "haeng auf", "haenge auf",
        "anruf beenden", "den anruf beenden", "beende den anruf", "beende anruf", "telefonat beenden", "das telefonat beenden",
        "beende das telefonat", "beende das gespraech am telefon", "anruf auflegen"
    )
    private val NOTRUF_STOPP = setOf("stopp", "stop", "abbrechen", "halt", "nein", "doch nicht", "versehen", "notruf abbrechen", "notruf stopp", "fehlalarm", "alles gut")
    private val NOTRUF_HILFE = setOf(
        "hilfe ist da", "hilfe ist dran", "er ist dran", "sie ist dran", "jemand ist dran", "ist dran", "hat abgehoben", "hat sich gemeldet",
        "er hat abgenommen", "sie hat abgenommen", "kontakt ist da", "ich hoere jemanden", "ich habe jemanden"
    )
    private val WETTER_ZU = setOf("schliessen", "schliesse", "weg", "danke", "zumachen", "mach zu", "wetter schliessen", "wetter weg", "schliess das", "anzeige schliessen", "fenster schliessen")
    private val QUELLE = setOf(
        "quelle", "quellen", "welche quelle", "welche quellen", "was ist die quelle", "was war die quelle", "nenne die quelle", "nenn die quelle",
        "nenne mir die quelle", "woher weisst du das", "woher hast du das", "woher hast du diese information", "woher stammt das", "wo stand das"
    )

    private val STOPP = setOf(
        "stopp", "stop", "halt", "ruhe", "sei still", "sei leise", "aus", "hoer auf", "hoere auf", "abbrechen", "genug", "danke stopp",
        "ruhe bitte", "halt stopp"
    )
    private val LEISER = setOf("leiser", "etwas leiser", "bisschen leiser", "ein bisschen leiser", "mach leiser", "leiser bitte", "mach es leiser", "mach das leiser", "sei leiser")
    private val LAUTER = setOf("lauter", "etwas lauter", "bisschen lauter", "ein bisschen lauter", "mach lauter", "lauter bitte", "mach es lauter", "mach das lauter", "sei lauter")

    private fun gespraech(n: String): Aktion? {
        val w = n.split(' ')
        if (n in setOf("gespraech", "gespraechsmodus", "gespraech starten", "gespraech beginnen", "gespraechsmodus an", "lass uns reden",
                "lass uns quatschen", "lass uns unterhalten", "lass uns ein gespraech fuehren", "lass uns plaudern", "unterhalte dich mit mir",
                "ich moechte mich unterhalten", "starte den gespraechsmodus", "starte gespraechsmodus", "gespraechsmodus starten")) return Aktion.GespraechStart
        if (w.size <= 4 && w.any { it == "gespraech" || it == "gespraechsmodus" } && w.none { it in setOf("beenden", "aus", "ende", "stopp") }) return Aktion.GespraechStart
        return null
    }

    // ── Radio (Port von assi_radio.befehl_erkennen) ──────────────────────

    fun radio(n: String, laeuft: Boolean): Aktion? {
        if (Regex("\\b(welcher|was fuer ein) sender\\b").containsMatchIn(n) || Regex("\\bwas laeuft (gerade )?(im radio|da)\\b").containsMatchIn(n)) return Aktion.RadioWelcher
        if (laeuft && Regex("\\bwas laeuft\\b").containsMatchIn(n)) return Aktion.RadioWelcher

        if (Regex("\\bradio (aus|ausschalten|ausmachen|stopp|stop|beenden|abschalten)\\b").containsMatchIn(n) ||
            Regex("\\b(schalt|schalte|mach|mache|stell|stelle) (das |den )?radio (aus|ab)\\b").containsMatchIn(n)) return Aktion.RadioAus
        if (laeuft && n in setOf("stopp", "stop", "aus", "ausmachen", "ausschalten", "mach aus", "mach es aus", "halt", "ruhe", "musik aus",
                "mach die musik aus", "stopp radio")) return Aktion.RadioAus

        if (Regex("\\bradio (leiser|lauter)\\b").containsMatchIn(n) || Regex("\\b(leiser|lauter) (das )?radio\\b").containsMatchIn(n))
            return if ("leiser" in n) Aktion.Leiser else Aktion.Lauter

        if (Regex("^(?:mach|mache|schalt|schalte|stell|stelle)(?: mir| uns)? (?:das |den )?radio (?:an|ein)$").containsMatchIn(n) ||
            n in setOf("radio an", "radio einschalten", "radio anmachen", "radio anschalten", "radio spielen", "spiel radio", "spiel das radio",
                "spiel mal radio", "spiel mir radio", "spiele radio", "radio", "radio bitte", "radio an bitte", "radio ein", "mach radio an bitte")) return Aktion.RadioAn

        Regex("^(?:spiel|spiele|spielt|spiel doch)(?: mir| uns| mal| doch| bitte)* (.+)$").find(n)?.let { m ->
            var sender = m.groupValues[1].trim()
            sender = Regex(" (bitte|mal|doch|ab|vor|an)$").replace(sender, "").trim()
            sender = Regex("^(?:den |die |das |dem |ein |einen )?(?:sender |radiosender )").replace(sender, "").trim()
            if (sender.isEmpty() || sender in KEIN_SENDER) return null
            if (sender == "radio" || sender == "das radio") return Aktion.RadioAn
            return Aktion.RadioSpielen(sender)
        }
        Regex("^(?:hoer|hoere|schalt|schalte|mach|mache)(?: mir| uns)? (?:das )?(radio .+?)(?: an| ein)?$").find(n)?.let {
            return Aktion.RadioSpielen(it.groupValues[1].trim())
        }
        Regex("^(?:ich moechte|ich will|ich moecht) (radio .+?)(?: hoeren)?$").find(n)?.let { return Aktion.RadioSpielen(it.groupValues[1].trim()) }
        return null
    }

    // ── Timer und Wecker ─────────────────────────────────────────────────

    private fun timerUndWecker(n: String, lage: Lage): Aktion? {
        val w = n.split(' ')
        val hatTimer = "timer" in w || "stoppuhr" in w || "kurzzeitwecker" in w
        val hatWecker = "wecker" in w || "weck" in w || "wecke" in w
        val aus = w.any { it in setOf("aus", "stopp", "stop", "loeschen", "loesche", "abbrechen", "beenden", "ausschalten", "abstellen", "absagen", "stornieren", "weg") }
        if (hatTimer && aus) return Aktion.TimerStopp
        if (hatWecker && aus && "weck" !in w) return Aktion.WeckerAus
        if (hatTimer) {
            Zeitleser.dauer(n)?.let { return Aktion.TimerStellen(it) }
            return null
        }
        if (hatWecker || "weck" in w || "wecke" in w) {
            Zeitleser.uhrzeit(n)?.let { return Aktion.WeckerStellen(it.first, it.second) }
            Zeitleser.dauer(n)?.let { return Aktion.TimerStellen(it, "wecker") }
            return null
        }
        // "erinnere mich in 10 Minuten", "in 5 Minuten bescheid"
        if (Regex("\\b(erinnere|erinner|bescheid|sag bescheid)\\b").containsMatchIn(n) && Regex("\\bin\\b").containsMatchIn(n)) {
            Zeitleser.dauer(n)?.let { return Aktion.TimerStellen(it) }
        }
        return null
    }
}
