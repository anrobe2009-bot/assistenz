package com.robertanrob.handyassistent.logik

/**
 * freies Hin und Her ohne Weckwort. Endet bei "Tschuess" und Verwandten oder nach [stilleMs] ohne Sprache.
 * Die Uhr laeuft ab der letzten Aktivitaet (Ende der Antwort oder letzte Aeusserung des Nutzers).
 */
class Gespraechsmodus(private val stilleMs: Long = STILLE_MS) {
    companion object {
        const val STILLE_MS = 60_000L
        private val ENDE = setOf(
            "tschuess", "tschues", "tschuss", "tschau", "ciao", "ade", "tschuessi", "auf wiedersehen", "wiedersehen", "bis spaeter", "bis dann",
            "ende", "gespraech beenden", "gespraech ende", "gespraech aus", "beenden", "genug", "danke tschuess", "das wars", "das war es",
            "gespraechsmodus beenden", "gespraechsmodus aus", "schluss", "mach schluss", "gute nacht"
        )

        /** Ist der Satz ein Abschied? Kleine Hoeflichkeitswoerter davor und danach (danke, bitte) zaehlen nicht. */
        fun istEnde(satz: String, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): Boolean {
            val kurz = Sprache.norm(satz).split(' ').filter { it !in setOf("bitte", "danke", "ok", "okay", "dann", "also", "ja") }.joinToString(" ")
            return Sprache.norm(weckwort.ohneAnrede(kurz)) in ENDE || Sprache.norm(satz) in ENDE
        }
    }

    var aktiv = false; private set
    private var letzteMs = 0L

    fun start(jetztMs: Long) { aktiv = true; letzteMs = jetztMs }
    fun aktivitaet(jetztMs: Long) { if (aktiv) letzteMs = jetztMs }
    fun beenden() { aktiv = false }
    fun restMs(jetztMs: Long): Long = if (!aktiv) 0 else (letzteMs + stilleMs - jetztMs).coerceAtLeast(0)
    fun abgelaufen(jetztMs: Long): Boolean = aktiv && jetztMs - letzteMs >= stilleMs

    /** Verarbeitet einen erkannten Satz; true = das Gespraech ist damit zu Ende. */
    fun satz(text: String, jetztMs: Long, weckwort: WeckwortAuswahl = WeckwortAuswahl.STANDARD): Boolean {
        if (!aktiv) return false
        if (istEnde(text, weckwort)) { aktiv = false; return true }
        letzteMs = jetztMs
        return false
    }
}
