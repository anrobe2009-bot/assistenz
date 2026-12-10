package com.robertanrob.handyassistent.logik

/**
 * Die Regie des IP-Telefons: verbindet die SIP-Bibliothek ([SipLeitung]) mit dem Rest der App und haelt die Sicherheitsregeln.
 * - Notrufnummern wählt nur die Notrufkette ([notrufWaehlen]), nie ein gewoehnlicher Anruf.
 * - Im Testmodus erreicht keine Wahl 110 oder 112, auch nicht ueber "0112" oder "+49 112".
 * Reine Logik, ohne Android; in den Tests steht eine Attrappe an der Stelle der Bibliothek.
 */
class SipRegie(private val leitung: SipLeitung, private val testmodus: () -> Boolean) : SipHoerer {
    interface Rueck {
        fun angemeldet(ok: Boolean, code: Int)
        /** Ein Anruf kommt herein; die Ansage und der Klingelton gehoeren der Oberflaeche. */
        fun klingelt(nummer: String, name: String)
        fun verbunden()
        /** [richtung] ist "ein" oder "aus". */
        fun beendet(ende: SipEnde, warVerbunden: Boolean, richtung: String)
        fun taste(ziffer: Char)
        fun geaendert()
    }

    val zustand = SipAnrufZustand()
    var rueck: Rueck? = null
    var angemeldet = false; private set
    private var notrufAnruf = false

    init { leitung.hoerer = this }

    val imAnruf: Boolean get() = zustand.aktiv

    fun anmelden(zugang: SipZugang) {
        if (!zugang.eingerichtet) return
        leitung.anmelden(zugang)
    }

    fun abmelden() {
        angemeldet = false
        leitung.abmelden()
        rueck?.geaendert()
    }

    /** Gewoehnlicher Anruf. Notrufnummern werden abgewiesen. */
    fun anrufen(nummer: String): Boolean {
        if (Notruf.istNotrufnummerStreng(nummer)) return false
        return waehle(nummer, null, false)
    }

    /** Ein Schritt der Notrufkette. [erlaubt] kommt aus [Notrufkette.darfWaehlen]; im Testmodus gilt zusaetzlich der Gurt hier. */
    fun notrufWaehlen(nummer: String, ansageDatei: String?, erlaubt: Boolean): Boolean {
        if (!erlaubt) return false
        if (testmodus() && Notruf.istNotrufnummerStreng(nummer)) return false
        return waehle(nummer, ansageDatei, true)
    }

    private fun waehle(nummer: String, ansage: String?, notruf: Boolean): Boolean {
        if (!angemeldet || zustand.aktiv) return false
        val ziel = SipFehler.nummerFuerFritzbox(nummer)
        if (ziel.isEmpty()) return false
        zustand.wahlBeginnt(ziel)
        notrufAnruf = notruf
        val ok = try { leitung.waehlen(ziel, ansage) } catch (e: Exception) { false }
        if (!ok) { zustand.zuende(); notrufAnruf = false }
        rueck?.geaendert()
        return ok
    }

    fun annehmen(): Boolean {
        if (!zustand.klingelt) return false
        val ok = try { leitung.annehmen() } catch (e: Exception) { false }
        if (ok) rueck?.geaendert()
        return ok
    }

    fun auflegen(): Boolean {
        if (!zustand.aktiv) return false
        return try { leitung.auflegen() } catch (e: Exception) { false }
    }

    fun lautsprecher(an: Boolean) = leitung.lautsprecher(an)
    fun ansageStoppen() = leitung.ansageStoppen()

    // ── Meldungen der Bibliothek ─────────────────────────────────────────

    override fun angemeldet(ok: Boolean, code: Int) {
        angemeldet = ok
        rueck?.angemeldet(ok, code)
        rueck?.geaendert()
    }

    override fun klingelt(nummer: String, name: String) {
        if (zustand.aktiv) return
        zustand.eingehend(nummer, name)
        rueck?.klingelt(nummer, name)
        rueck?.geaendert()
    }

    override fun ruft() { zustand.ruftBeiGegenseite(); rueck?.geaendert() }

    override fun verbunden() {
        zustand.abgehoben()
        rueck?.verbunden()
        rueck?.geaendert()
    }

    override fun beendet(ende: SipEnde, warVerbunden: Boolean) {
        val richtung = zustand.richtung
        zustand.zuende()
        notrufAnruf = false
        rueck?.beendet(ende, warVerbunden, richtung)
        rueck?.geaendert()
    }

    override fun taste(ziffer: Char) { rueck?.taste(ziffer) }
}
