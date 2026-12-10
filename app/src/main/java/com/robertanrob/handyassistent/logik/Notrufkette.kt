package com.robertanrob.handyassistent.logik

/**
 * Notruf mit Rufkette wie am PC (assi_notrufkette.py): erst die Notfallkontakte der Reihe nach, zum Schluss die Leitstelle (112 oder 110).
 * Auf dem Handy wird ueber das Telefon gewaehlt. Die Gegenseite kann keine Taste 1 druecken (Android meldet fremde Tastentoene nicht);
 * stattdessen stoppt die Kette, wenn der Nutzer "Hilfe ist da" sagt oder den Knopf drueckt, denn er hoert den Kontakt ueber den Lautsprecher.
 * Testmodus: ALLE Schritte gehen an die Testnummer, nie an 110 oder 112. Reine Logik, ohne Android; alles Aeussere kommt ueber [KetteAussen].
 */
object NotrufErkennung {
    private val RETTUNG = listOf("krankenwagen", "notarzt", "rettungswagen", "rettungsdienst", "feuerwehr", "sanitaeter", "erste hilfe")
    private val POLIZEI = listOf("polizei", "streifenwagen")
    private val WAEHLWOERTER = setOf("ruf", "rufe", "rufst", "anrufen", "waehl", "waehle", "hol", "hole", "brauche", "schnell", "sofort", "verbinde", "verbinden")

    /** Nummer und Wort ("112" zu "den Notruf") oder null. Das Wort Notruf steht allein; alles andere braucht ein Waehlwort. */
    fun erkenne(satz: String): Pair<String, String>? {
        val n = Sprache.norm(satz)
        if (n.isEmpty()) return null
        val w = n.split(' ')
        if (w.any { it == "notruf" || it == "notruf112" }) return if (POLIZEI.any { it in n }) "110" to "die Polizei" else "112" to "den Notruf"
        if (w.none { it in WAEHLWOERTER }) return null
        if (RETTUNG.any { it in n }) return "112" to "den Rettungsdienst"
        if (POLIZEI.any { it in n }) return "110" to "die Polizei"
        return null
    }
}

data class NotrufKontakt(val name: String, val nummer: String, val klingelzeit: Int = Notrufkette.KLINGELZEIT_STANDARD)

data class NotrufKonfig(val kontakte: List<NotrufKontakt> = emptyList(), val testmodus: Boolean = true, val testnummer: String = "") {
    companion object {
        fun ziffern(n: String): String = n.filter { it.isDigit() || it == '+' }

        /** Eine Testnummer muss waehlbar sein und darf keine Notrufnummer sein. */
        fun testnummerGueltig(n: String): Boolean = ziffern(n).count { it.isDigit() } >= 3 && !Notruf.istNotrufnummer(n)

        fun kontakteAusText(text: String?): List<NotrufKontakt> = (text ?: "").lines().mapNotNull { z ->
            val t = z.split('|')
            if (t.size < 2) return@mapNotNull null
            val nr = ziffern(t[1])
            if (nr.isEmpty()) return@mapNotNull null
            NotrufKontakt(t[0].trim(), nr, (t.getOrNull(2)?.toIntOrNull() ?: Notrufkette.KLINGELZEIT_STANDARD).coerceIn(5, 120))
        }

        fun kontakteAlsText(l: List<NotrufKontakt>): String = l.joinToString("\n") { "${it.name.replace('|', ' ').replace('\n', ' ')}|${it.nummer}|${it.klingelzeit}" }
    }
}

data class NotrufSchritt(val art: String, val name: String, val nummer: String, val klingel: Int, val test: Boolean)

interface KetteHandle { fun stop() }

interface KetteAussen {
    fun schrittBeginnt(i: Int, schritt: NotrufSchritt)
    /** Wirklich waehlen. false = nicht gewaehlt. */
    fun waehlen(schritt: NotrufSchritt, i: Int): Boolean
    /** Leitung beenden. false = der Befehl wurde nicht angenommen. */
    fun auflegen(): Boolean
    fun plane(ms: Long, f: () -> Unit): KetteHandle
    fun kontaktHilft(schritt: NotrufSchritt)
    fun ketteEnde(ergebnis: String)
}

object Notrufkette {
    const val KLINGELZEIT_STANDARD = 30
    /** Nur ueber IP-Telefon: so lange hat die Gegenseite nach dem Abheben Zeit, die Taste 1 zu druecken. */
    const val TASTENFRIST_MS = 20_000L
    const val RICHTIGE_TASTE = '1'
    const val PAUSE_ZWISCHEN_MS = 800L
    /** Zeit zwischen der Ansage und der ersten Wahl, in der "Stopp" einen Fehlalarm verhindert. */
    const val FRIST_MS = 6000L

    /** Die Schritte: erst die Kontakte, zum Schluss die Leitstelle. Im Testmodus zeigt JEDER Schritt auf die Testnummer. */
    fun planen(dienstNummer: String, dienstWort: String, k: NotrufKonfig): List<NotrufSchritt> {
        val test = k.testmodus
        if (test && !NotrufKonfig.testnummerGueltig(k.testnummer)) return emptyList()
        val ziel = if (test) k.testnummer else ""
        val s = ArrayList<NotrufSchritt>()
        for (c in k.kontakte) s.add(NotrufSchritt("kontakt", c.name.ifBlank { "ein Notfallkontakt" }, ziel.ifEmpty { c.nummer }, c.klingelzeit, test))
        s.add(NotrufSchritt("leitstelle", dienstWort.ifBlank { "den Notruf" }, ziel.ifEmpty { dienstNummer }, 0, test))
        return s
    }

    /** Sicherheitsgurt direkt vor dem Waehlen: im Testmodus nie 110, 112 oder eine andere Notrufnummer; ausserhalb nur ueber diese Kette. */
    fun darfWaehlen(schritt: NotrufSchritt, k: NotrufKonfig): Boolean {
        if (schritt.nummer.isBlank()) return false
        if (schritt.test || k.testmodus) {
            if (Notruf.istNotrufnummer(schritt.nummer)) return false
            if (!NotrufKonfig.testnummerGueltig(k.testnummer)) return false
            return NotrufKonfig.ziffern(schritt.nummer) == NotrufKonfig.ziffern(k.testnummer)
        }
        return true
    }
}

/**
 * Der Ablauf. Ergebnisse: kontakt, leitstelle, erschoepft, abgebrochen. Alle Zeiten kommen ueber [KetteAussen.plane].
 * [mitTaste] = Wahl ueber IP-Telefon: Die Kette bekommt das Abheben ([verbunden]) und die Tasten der Gegenseite ([taste]) gemeldet;
 * nur die Taste 1 stoppt sie. Ohne [mitTaste] (Telefon) gilt wie bisher "Hilfe ist da" vom Nutzer.
 */
class Kette(schritte: List<NotrufSchritt>, private val aussen: KetteAussen, private val mitTaste: Boolean = false) {
    private val schritte = schritte.toList()
    private var i = -1
    var zustand = "neu"; private set
    var ergebnis = ""; private set
    private var klingel: KetteHandle? = null
    private var pause: KetteHandle? = null
    private var taste: KetteHandle? = null

    val aktiv: Boolean get() = zustand in setOf("pause", "waehlt", "verbunden", "auflegen_wartet")
    val schritt: NotrufSchritt? get() = schritte.getOrNull(i)

    private fun zeitenStoppen() {
        runCatching { klingel?.stop() }; klingel = null
        runCatching { pause?.stop() }; pause = null
        runCatching { taste?.stop() }; taste = null
    }

    fun start() { weiter() }

    private fun weiter() {
        zeitenStoppen()
        i++
        if (i >= schritte.size) { ende("erschoepft"); return }
        val s = schritte[i]
        zustand = "waehlt"
        runCatching { aussen.schrittBeginnt(i, s) }
        val gewaehlt = try { aussen.waehlen(s, i) } catch (e: Exception) { false }
        if (!gewaehlt) {
            zustand = "pause"
            pause = aussen.plane(0) { weiter() }
            return
        }
        if (s.art == "leitstelle" && !mitTaste) { zustand = "offen"; ende("leitstelle"); return }
        if (s.klingel > 0) klingel = aussen.plane(s.klingel * 1000L) { klingelnVorbei() }
    }

    private fun klingelnVorbei() {
        klingel = null
        if (zustand != "waehlt") return
        zustand = "auflegen_wartet"
        val ok = try { aussen.auflegen() } catch (e: Exception) { false }
        if (!ok) pause = aussen.plane(Notrufkette.PAUSE_ZWISCHEN_MS) { weiter() }
    }

    /** Nur IP-Telefon: die Gegenseite hat abgehoben. Die Leitstelle braucht keine Taste, ein Kontakt hat [Notrufkette.TASTENFRIST_MS] fuer die Taste 1. */
    fun verbunden() {
        if (!mitTaste || zustand != "waehlt") return
        zeitenStoppen()
        val s = schritt ?: return
        if (s.art == "leitstelle") { zustand = "offen"; ende("leitstelle"); return }
        zustand = "verbunden"
        taste = aussen.plane(Notrufkette.TASTENFRIST_MS) { tastenfristVorbei() }
    }

    /** Nur IP-Telefon: ein Tastendruck der Gegenseite. Nur die 1, nur nach dem Abheben, nur bei einem Kontakt. */
    fun taste(ziffer: Char) {
        if (!mitTaste || zustand != "verbunden" || ziffer != Notrufkette.RICHTIGE_TASTE) return
        val s = schritt ?: return
        zeitenStoppen()
        zustand = "gestoppt"
        runCatching { aussen.kontaktHilft(s) }
        ende("kontakt")
    }

    private fun tastenfristVorbei() {
        taste = null
        if (zustand != "verbunden") return
        zustand = "auflegen_wartet"
        val ok = try { aussen.auflegen() } catch (e: Exception) { false }
        if (!ok) pause = aussen.plane(Notrufkette.PAUSE_ZWISCHEN_MS) { weiter() }
    }

    /** Die Leitung ist zu (vom Telefon gemeldet). Zwischen den Schritten geht es weiter. */
    fun beendet() {
        if (zustand == "waehlt" || zustand == "verbunden" || zustand == "auflegen_wartet") {
            zeitenStoppen()
            zustand = "pause"
            pause = aussen.plane(Notrufkette.PAUSE_ZWISCHEN_MS) { weiter() }
        }
    }

    /** Der Nutzer meldet: der Kontakt hat sich gemeldet. Die Kette stoppt, das Gespraech bleibt offen. */
    fun hilfeDa() {
        if (zustand != "waehlt" && zustand != "verbunden" && zustand != "auflegen_wartet") return
        val s = schritt ?: return
        if (s.art != "kontakt") return
        zeitenStoppen()
        zustand = "gestoppt"
        runCatching { aussen.kontaktHilft(s) }
        ende("kontakt")
    }

    fun abbrechen(): Boolean {
        if (!aktiv) return false
        zeitenStoppen()
        zustand = "abgebrochen"
        runCatching { aussen.auflegen() }
        ende("abgebrochen")
        return true
    }

    private fun ende(e: String) {
        zeitenStoppen()
        if (ergebnis.isNotEmpty()) return
        ergebnis = e
        runCatching { aussen.ketteEnde(e) }
    }
}
