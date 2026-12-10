package com.robertanrob.handyassistent.logik

/** Wie ein SIP-Anruf endete. */
enum class SipEnde { AUFGELEGT, BESETZT, NICHT_ERREICHBAR, ABGELEHNT }

/** Was die SIP-Bibliothek der App meldet. Alle Meldungen kommen auf dem Hauptthread. */
interface SipHoerer {
    fun angemeldet(ok: Boolean, code: Int)
    /** Ein Anruf kommt herein. [name] ist der Anzeigename der Gegenseite (kann leer oder gleich der Nummer sein). */
    fun klingelt(nummer: String, name: String)
    /** Bei der Gegenseite klingelt es (ausgehender Anruf). */
    fun ruft()
    /** Die Gegenseite hat abgehoben oder wir haben angenommen. */
    fun verbunden()
    fun beendet(ende: SipEnde, warVerbunden: Boolean)
    /** Ein Tastendruck der Gegenseite (Wahlton). */
    fun taste(ziffer: Char)
}

/** Die Bibliothek hinter einer Schnittstelle: im Betrieb Linphone, in den Tests eine Attrappe. */
interface SipLeitung {
    var hoerer: SipHoerer?
    val angemeldet: Boolean
    val imAnruf: Boolean
    fun anmelden(zugang: SipZugang)
    fun abmelden()
    /** Wahl starten. [ansageDatei] (WAV) wird in die Leitung gespielt, sobald abgehoben wurde. false = nicht gewaehlt. */
    fun waehlen(nummer: String, ansageDatei: String?): Boolean
    fun annehmen(): Boolean
    /** Beendet den Anruf, lehnt ihn ab oder bricht die Wahl ab. false = es gab nichts zu beenden. */
    fun auflegen(): Boolean
    fun lautsprecher(an: Boolean)
    /** Eine laufende Ansage in der Leitung abbrechen (das Mikrofon geht wieder in die Leitung). */
    fun ansageStoppen()
}

/**
 * Zustand des SIP-Anrufs. Es gibt hoechstens einen Anruf; ein zweiter eingehender wird von der Bibliothek abgewiesen.
 * [richtung] ist "ein" oder "aus".
 */
class SipAnrufZustand {
    var klingelt = false; private set
    var ruft = false; private set
    var verbunden = false; private set
    var richtung = ""; private set
    var nummer = ""; private set
    var name = ""; private set

    /** Wahl laeuft, klingelt oder Gespraech: der grosse Knopf Auflegen gilt. */
    val aktiv: Boolean get() = klingelt || ruft || verbunden || richtung == "aus"

    fun wahlBeginnt(nummer: String) { zuruecksetzen(); richtung = "aus"; this.nummer = nummer }
    fun eingehend(nummer: String, name: String) { zuruecksetzen(); richtung = "ein"; klingelt = true; this.nummer = nummer; this.name = name }
    fun ruftBeiGegenseite() { if (richtung == "aus") ruft = true }
    fun abgehoben() { klingelt = false; ruft = false; verbunden = true }
    fun zuende() { zuruecksetzen() }

    private fun zuruecksetzen() { klingelt = false; ruft = false; verbunden = false; richtung = ""; nummer = ""; name = "" }
}

/** PJSIP und Linphone melden dieselbe Taste manchmal doppelt: nur die erste innerhalb der Frist zaehlt. */
class TastenSammler(private val uhr: () -> Long, private val fristMs: Long = 300) {
    private var letzte = ' '
    private var wann = -1_000_000L

    fun neu(ziffer: Char): Char? {
        val jetzt = uhr()
        if (ziffer == letzte && jetzt - wann < fristMs) return null
        letzte = ziffer; wann = jetzt
        return ziffer
    }
}

/** Ansage eines eingehenden SIP-Anrufs. Reihenfolge: Kontaktname, Anzeigename der Fritzbox (wenn kein reiner Zahlenname), sonst unbekannt. */
object SipAnsage {
    fun anzeigename(name: String, nummer: String): String? {
        val n = name.trim().trim('"')
        if (n.isEmpty()) return null
        if (n.all { it.isDigit() || it in "+*#- ()" }) return null
        if (n == nummer) return null
        return n
    }

    fun text(nummer: String, name: String, kontakte: List<Kontakt>): String {
        Anrufansage.name(nummer, kontakte)?.let { return "Anruf von $it." }
        anzeigename(name, nummer)?.let { return "Anruf von $it." }
        return if (nummer.isBlank()) "Es ruft jemand an." else "Anruf von einer unbekannten Nummer."
    }
}

/**
 * Die gesprochene Ansage, die der Notruf in die Leitung spielt (wie am PC): wer anruft und wo, und beim Kontakt die Bitte um die Taste 1.
 * [angabe] ist der freie Satz aus den Einstellungen, zum Beispiel mit Name und Anschrift.
 */
object NotrufAnsage {
    fun text(art: String, angabe: String, test: Boolean): String {
        val wer = angabe.trim().trimEnd('.', '!', ',').ifEmpty { "Hier ist ein Hausnotruf" }
        val vorsatz = if (test) "Das ist ein Test. " else ""
        val kern = if (art == "leitstelle")
            "Notruf. $wer. Ich brauche Hilfe. Bitte schicken Sie Hilfe. Dies ist eine automatische Ansage. Bitte bleiben Sie in der Leitung."
        else
            "Notruf. $wer. Es ist ein Notfall. Bitte drücke jetzt die Taste 1, wenn du helfen kannst."
        return "$vorsatz$kern $vorsatz$kern"
    }

    /** Dateiname: nur solche Dateien raeumt die App wieder auf. */
    fun dateiname(art: String): String = "notrufansage_$art.wav"
    fun istAnsageDatei(name: String): Boolean = name.startsWith("notrufansage") && name.endsWith(".wav")
}
