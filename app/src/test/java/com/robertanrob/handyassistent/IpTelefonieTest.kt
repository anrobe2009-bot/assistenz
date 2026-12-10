package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.junit.Assert.*
import org.junit.Test

/** Attrappe an der Stelle der SIP-Bibliothek: merkt sich, was die App tut, und laesst die Gegenseite von Hand antworten. */
class AttrappeLeitung : SipLeitung {
    override var hoerer: SipHoerer? = null
    override var angemeldet = false
    override var imAnruf = false
    val gewaehlt = ArrayList<String>()
    val ansagen = ArrayList<String?>()
    var aufgelegt = 0
    var angenommen = 0
    var ansageGestoppt = 0
    var zugang: SipZugang? = null
    var wahlklappt = true

    override fun anmelden(zugang: SipZugang) { this.zugang = zugang }
    override fun abmelden() { angemeldet = false }
    override fun waehlen(nummer: String, ansageDatei: String?): Boolean {
        if (!wahlklappt) return false
        gewaehlt.add(nummer); ansagen.add(ansageDatei); imAnruf = true; return true
    }
    override fun annehmen(): Boolean { angenommen++; return true }
    override fun auflegen(): Boolean { aufgelegt++; return imAnruf }
    override fun lautsprecher(an: Boolean) {}
    override fun ansageStoppen() { ansageGestoppt++ }

    // Die Gegenseite
    fun anmeldungOk() { angemeldet = true; hoerer?.angemeldet(true, 200) }
    fun abgehoben() { hoerer?.verbunden() }
    fun taste(z: Char) { hoerer?.taste(z) }
    fun zu(e: SipEnde, war: Boolean) { imAnruf = false; hoerer?.beendet(e, war) }
}

/** Die Zeit der Kette: laeuft nur, wenn der Test sie weiterdreht. */
class TestUhr : KetteAussen {
    class Termin(val bei: Long, val f: () -> Unit) : KetteHandle { var tot = false; override fun stop() { tot = true } }
    var jetzt = 0L
    val termine = ArrayList<Termin>()
    val ereignisse = ArrayList<String>()
    var leitung: AttrappeLeitung? = null
    var regie: SipRegie? = null
    var konfig = NotrufKonfig()
    var ansageFuer = mapOf("kontakt" to "k.wav", "leitstelle" to "l.wav")

    override fun schrittBeginnt(i: Int, schritt: NotrufSchritt) { ereignisse.add("schritt ${schritt.art}") }
    override fun waehlen(schritt: NotrufSchritt, i: Int): Boolean =
        regie!!.notrufWaehlen(schritt.nummer, ansageFuer[schritt.art], Notrufkette.darfWaehlen(schritt, konfig))
    override fun auflegen(): Boolean = regie!!.auflegen()
    override fun plane(ms: Long, f: () -> Unit): KetteHandle = Termin(jetzt + ms, f).also { termine.add(it) }
    override fun kontaktHilft(schritt: NotrufSchritt) { ereignisse.add("hilft"); regie!!.ansageStoppen() }
    override fun ketteEnde(ergebnis: String) { ereignisse.add("ende $ergebnis") }

    fun weiter(ms: Long) {
        val ziel = jetzt + ms
        while (true) {
            val n = termine.filter { !it.tot && it.bei <= ziel }.minByOrNull { it.bei } ?: break
            n.tot = true; jetzt = n.bei; n.f()
        }
        jetzt = ziel
    }
}

class IpTelefonieTest {
    // ── Welcher Weg gilt ─────────────────────────────────────────────────

    @Test fun handyMitSimTelefoniertUeberDasTelefon() {
        assertEquals(Telefonart.TELEFON, Telefonweg.weg(true, true, SipModus.AUTO, true, true))
        assertEquals(Telefonart.TELEFON, Telefonweg.weg(true, true, SipModus.AUTO, false, false))
        assertFalse("SIP bleibt auf dem Handy aus", Telefonweg.sipLaeuft(true, true, SipModus.AUTO, true))
    }

    @Test fun tabletOhneTelefonieNimmtSip() {
        assertEquals(Telefonart.SIP, Telefonweg.weg(false, false, SipModus.AUTO, true, false))
        assertTrue(Telefonweg.sipLaeuft(false, false, SipModus.AUTO, true))
        assertEquals("ohne Zugangsdaten gibt es keinen Weg", Telefonart.KEIN, Telefonweg.weg(false, false, SipModus.AUTO, false, false))
        assertFalse(Telefonweg.sipLaeuft(false, false, SipModus.AUTO, false))
    }

    @Test fun handyOhneSimNimmtSip() {
        assertEquals(Telefonart.SIP, Telefonweg.weg(true, false, SipModus.AUTO, true, false))
        assertTrue(Telefonweg.sipLaeuft(true, false, SipModus.AUTO, true))
    }

    @Test fun sipLaesstSichAufDemHandyZuschaltenUndAbschalten() {
        assertTrue(Telefonweg.sipLaeuft(true, true, SipModus.AN, true))
        assertEquals("zugeschaltet und angemeldet: SIP", Telefonart.SIP, Telefonweg.weg(true, true, SipModus.AN, true, true))
        assertEquals("zugeschaltet, aber nicht angemeldet: Telefon", Telefonart.TELEFON, Telefonweg.weg(true, true, SipModus.AN, true, false))
        assertFalse(Telefonweg.sipLaeuft(false, false, SipModus.AUS, true))
        assertEquals(Telefonart.KEIN, Telefonweg.weg(false, false, SipModus.AUS, true, true))
        assertEquals(Telefonart.TELEFON, Telefonweg.weg(true, true, SipModus.AUS, true, true))
    }

    @Test fun berechtigungenFolgenDemWeg() {
        assertTrue(Recht.TELEFON in Telefonweg.rechte(Telefonart.TELEFON))
        assertFalse(Recht.TELEFON in Telefonweg.rechte(Telefonart.SIP))
        assertFalse(Recht.ANRUFE in Telefonweg.rechte(Telefonart.SIP))
        assertTrue(Recht.KONTAKTE in Telefonweg.rechte(Telefonart.SIP))
        assertEquals(listOf(Recht.MIKROFON), Telefonweg.rechte(Telefonart.KEIN))
        assertTrue("kontakte" in Telefonweg.startKacheln(Telefonart.SIP))
        assertFalse("kontakte" in Telefonweg.startKacheln(Telefonart.KEIN))
    }

    @Test fun modusAusTextFaelltAufAutoZurueck() {
        assertEquals(SipModus.AN, SipModus.ausText("AN"))
        assertEquals(SipModus.AUTO, SipModus.ausText("quatsch"))
        assertEquals(SipModus.AUTO, SipModus.ausText(null))
    }

    // ── Zugangsdaten ─────────────────────────────────────────────────────

    @Test fun kennwortStehtNieInToString() {
        val z = SipZugang("fritz.box", "tablet", "geheim123")
        assertFalse(z.toString().contains("geheim123"))
        assertTrue(z.eingerichtet)
        assertFalse(SipZugang("fritz.box", "tablet", "").eingerichtet)
    }

    @Test fun eingabePruefung() {
        assertNull(SipZugang.pruefe("fritz.box", "tablet", "abc12345"))
        assertNotNull(SipZugang.pruefe("fritz.box", "", "abc"))
        assertNotNull(SipZugang.pruefe("fritz.box", "tab let", "abc"))
        assertNotNull(SipZugang.pruefe("fritz.box", "tablet", ""))
        assertNotNull(SipZugang.pruefe("fritz box", "tablet", "abc"))
        assertEquals("fritz.box", SipZugang.serverBereinigen("  "))
        assertEquals("192.168.178.1", SipZugang.serverBereinigen("sip:192.168.178.1:5060"))
        assertEquals("fritz.box", SipZugang.serverBereinigen("http://FRITZ.box/"))
    }

    @Test fun anmeldefehlerWerdenErklaert() {
        assertTrue(SipFehler.anmeldung(401).contains("Kennwort"))
        assertTrue(SipFehler.anmeldung(408).contains("WLAN"))
        assertEquals("Das IP-Telefon ist angemeldet.", SipFehler.anmeldung(200))
        assertFalse(SipFehler.anmeldung(401).contains("401"))
    }

    @Test fun nummernFuerDieFritzbox() {
        assertEquals("00490001234567", SipFehler.nummerFuerFritzbox("+49 000 1234567"))
        assertEquals("0000123456", SipFehler.nummerFuerFritzbox("0000 / 123-456"))
        assertEquals("**610", SipFehler.nummerFuerFritzbox("**610"))
    }

    @Test fun anleitungIstVollstaendigUndLesbar() {
        assertTrue(SipAnleitung.SCHRITTE.size >= 8)
        val t = SipAnleitung.alsText()
        assertTrue(t.contains("Telefoniegeräte"))
        assertTrue(t.contains("IP-Telefon"))
        assertFalse("Punkte in Adressen werden ausgesprochen", t.contains("fritz.box"))
        assertFalse(t.contains("http"))
    }

    // ── Regie mit Attrappe ───────────────────────────────────────────────

    private fun regie(test: Boolean = false): Pair<SipRegie, AttrappeLeitung> {
        val l = AttrappeLeitung()
        val r = SipRegie(l) { test }
        l.anmeldungOk()
        return r to l
    }

    @Test fun ohneAnmeldungWirdNichtGewaehlt() {
        val l = AttrappeLeitung(); val r = SipRegie(l) { false }
        assertFalse(r.anrufen("0000 123456"))
        assertTrue(l.gewaehlt.isEmpty())
    }

    @Test fun gewoehnlicherAnrufWaehltUndEndet() {
        val (r, l) = regie()
        assertTrue(r.anrufen("+49 000 123456"))
        assertEquals(listOf("0049000123456"), l.gewaehlt)
        assertTrue(r.zustand.aktiv)
        assertFalse("zweiter Anruf waehrend des ersten", r.anrufen("0000 888"))
        l.abgehoben(); assertTrue(r.zustand.verbunden)
        l.zu(SipEnde.AUFGELEGT, true)
        assertFalse(r.zustand.aktiv)
        assertTrue(r.anrufen("0000 888"))
    }

    @Test fun gewoehnlicherAnrufWaehltNieEineNotrufnummer() {
        val (r, l) = regie()
        for (n in listOf("112", "110", "0112", "00112", "+49 112", "(110)", "0 110")) assertFalse(n, r.anrufen(n))
        assertTrue(l.gewaehlt.isEmpty())
    }

    @Test fun testmodusWaehltNie110Oder112AuchNichtDurchDieKette() {
        val (r, l) = regie(test = true)
        for (n in listOf("112", "110", "0112", "+49 110", "00110")) assertFalse(n, r.notrufWaehlen(n, "a.wav", erlaubt = true))
        assertTrue(l.gewaehlt.isEmpty())
        assertTrue(r.notrufWaehlen("0000 777", "a.wav", erlaubt = true))
        assertEquals(listOf("a.wav"), l.ansagen)
    }

    @Test fun notrufWaehltNichtOhneErlaubnisDerKette() {
        val (r, l) = regie()
        assertFalse(r.notrufWaehlen("0000 777", null, erlaubt = false))
        assertTrue(l.gewaehlt.isEmpty())
    }

    @Test fun eingehenderAnrufKlingeltWirdAngenommenUndAufgelegt() {
        val (r, l) = regie()
        val rueck = ArrayList<String>()
        r.rueck = object : SipRegie.Rueck {
            override fun angemeldet(ok: Boolean, code: Int) {}
            override fun klingelt(nummer: String, name: String) { rueck.add("klingelt") }
            override fun verbunden() { rueck.add("verbunden") }
            override fun beendet(ende: SipEnde, warVerbunden: Boolean, richtung: String) { rueck.add("ende $richtung $warVerbunden") }
            override fun taste(ziffer: Char) {}
            override fun geaendert() {}
        }
        l.hoerer!!.klingelt("0000123", "Tante")
        assertTrue(r.zustand.klingelt)
        assertEquals("ein", r.zustand.richtung)
        assertTrue(r.annehmen()); assertEquals(1, l.angenommen)
        l.imAnruf = true; l.abgehoben()
        assertFalse(r.zustand.klingelt); assertTrue(r.zustand.verbunden)
        assertTrue(r.auflegen()); assertEquals(1, l.aufgelegt)
        l.zu(SipEnde.AUFGELEGT, true)
        assertEquals(listOf("klingelt", "verbunden", "ende ein true"), rueck)
        assertFalse(r.annehmen())
    }

    @Test fun zweiterEingehenderAnrufStoertNicht() {
        val (r, l) = regie()
        l.hoerer!!.klingelt("111", "")
        l.hoerer!!.klingelt("222", "")
        assertEquals("111", r.zustand.nummer)
    }

    @Test fun ansageEingehenderAnrufe() {
        val k = listOf(Kontakt("Max Beispiel", listOf("0000 1234567")))
        assertEquals("Anruf von Max Beispiel.", SipAnsage.text("0000 1234567", "", k))
        assertEquals("Anruf von Max Beispiel.", SipAnsage.text("+49 000 1234567", "irgendwer", k))
        assertEquals("Anruf von Frau Muster.", SipAnsage.text("0000 99999", "Frau Muster", k))
        assertEquals("Anruf von einer unbekannten Nummer.", SipAnsage.text("0000 99999", "0000 99999", k))
        assertEquals("Anruf von einer unbekannten Nummer.", SipAnsage.text("0000 99999", "", k))
        assertEquals("Es ruft jemand an.", SipAnsage.text("", "", k))
    }

    // ── Notrufkette ueber SIP mit Taste 1 ────────────────────────────────

    private fun kette(testmodus: Boolean = false, kontakte: Int = 2): Triple<Kette, TestUhr, AttrappeLeitung> {
        val (r, l) = regie(testmodus)
        val k = NotrufKonfig(
            (1..kontakte).map { NotrufKontakt("Kontakt $it", "0000 10$it", 30) }, testmodus, if (testmodus) "0000 555" else ""
        )
        val uhr = TestUhr().also { it.regie = r; it.leitung = l; it.konfig = k }
        val kette = Kette(Notrufkette.planen("112", "den Notruf", k), uhr, mitTaste = true)
        // Die Verdrahtung wie im Assistenten: Abheben, Tasten und Ende der Leitung gehen an die Kette.
        r.rueck = object : SipRegie.Rueck {
            override fun angemeldet(ok: Boolean, code: Int) {}
            override fun klingelt(nummer: String, name: String) {}
            override fun verbunden() = kette.verbunden()
            override fun beendet(ende: SipEnde, warVerbunden: Boolean, richtung: String) = kette.beendet()
            override fun taste(ziffer: Char) = kette.taste(ziffer)
            override fun geaendert() {}
        }
        return Triple(kette, uhr, l)
    }

    @Test fun tasteEinsDerGegenseiteStopptDieKette() {
        val (kette, uhr, l) = kette()
        kette.start()
        assertEquals("0000101", l.gewaehlt[0])
        assertEquals(1, l.gewaehlt.size)
        assertEquals("k.wav", l.ansagen[0])
        l.abgehoben()
        assertEquals("verbunden", kette.zustand)
        l.taste('1')
        assertEquals("gestoppt", kette.zustand)
        assertEquals("kontakt", kette.ergebnis)
        assertEquals("die Ansage wird gestoppt, das Gespraech bleibt offen", 1, l.ansageGestoppt)
        assertEquals("nur ein Anruf", 1, l.gewaehlt.size)
        assertEquals(0, l.aufgelegt)
        uhr.weiter(60_000)
        assertEquals("nach dem Stopp wird nicht weitergewaehlt", 1, l.gewaehlt.size)
    }

    @Test fun andereTastenUndFruehesDruckenZaehlenNicht() {
        val (kette, uhr, l) = kette()
        kette.start()
        l.taste('1')
        assertEquals("vor dem Abheben zaehlt keine Taste", "waehlt", kette.zustand)
        l.abgehoben()
        l.taste('2'); l.taste('5'); l.taste('#')
        assertEquals("verbunden", kette.zustand)
    }

    @Test fun ohneTasteEinsLegtDieKetteNachZwanzigSekundenAufUndRuftDenNaechsten() {
        val (kette, uhr, l) = kette()
        kette.start()
        l.abgehoben()
        uhr.weiter(19_000)
        assertEquals(0, l.aufgelegt)
        uhr.weiter(2_000)
        assertEquals(1, l.aufgelegt)
        assertEquals("auflegen_wartet", kette.zustand)
        l.zu(SipEnde.AUFGELEGT, true)
        uhr.weiter(1_000)
        assertEquals("der zweite Kontakt wird gewaehlt", 2, l.gewaehlt.size)
        assertEquals("waehlt", kette.zustand)
    }

    @Test fun keineAntwortBeimKontaktLegtNachDerKlingelzeitAuf() {
        val (kette, uhr, l) = kette()
        kette.start()
        uhr.weiter(31_000)
        assertEquals(1, l.aufgelegt)
        l.zu(SipEnde.NICHT_ERREICHBAR, false)
        uhr.weiter(1_000)
        assertEquals(2, l.gewaehlt.size)
    }

    @Test fun besetztGehtSofortZumNaechsten() {
        val (kette, uhr, l) = kette()
        kette.start()
        l.zu(SipEnde.BESETZT, false)
        uhr.weiter(1_000)
        assertEquals(2, l.gewaehlt.size)
    }

    @Test fun zuletztDieLeitstelleOhneTasteMitAnsage() {
        val (kette, uhr, l) = kette(kontakte = 1)
        kette.start()
        l.zu(SipEnde.NICHT_ERREICHBAR, false)
        uhr.weiter(1_000)
        assertEquals(2, l.gewaehlt.size)
        assertEquals("112", l.gewaehlt[1])
        assertEquals("l.wav", l.ansagen[1])
        assertEquals("waehlt", kette.zustand)
        l.abgehoben()
        assertEquals("leitstelle", kette.ergebnis)
        assertEquals("keine Taste und kein Auflegen bei der Leitstelle", 0, l.aufgelegt)
        uhr.weiter(60_000)
        assertEquals(0, l.aufgelegt)
    }

    @Test fun leitstelleOhneAntwortEndetMitErschoepft() {
        val (kette, uhr, l) = kette(kontakte = 0)
        kette.start()
        assertEquals("112", l.gewaehlt[0])
        l.zu(SipEnde.NICHT_ERREICHBAR, false)
        uhr.weiter(1_000)
        assertEquals("erschoepft", kette.ergebnis)
    }

    @Test fun testmodusLeitetAlleSchritteAnDieTestnummerUndNieAn112() {
        val (kette, uhr, l) = kette(testmodus = true)
        kette.start()
        l.zu(SipEnde.BESETZT, false); uhr.weiter(1_000)
        l.zu(SipEnde.BESETZT, false); uhr.weiter(1_000)
        l.zu(SipEnde.BESETZT, false); uhr.weiter(1_000)
        assertEquals(3, l.gewaehlt.size)
        assertTrue(l.gewaehlt.all { it == "0000555" })
        assertFalse(l.gewaehlt.any { it == "112" || it == "110" })
        assertEquals("erschoepft", kette.ergebnis)
    }

    @Test fun testmodusOhneTestnummerWaehltGarNicht() {
        val (r, l) = regie(true)
        val k = NotrufKonfig(emptyList(), true, "")
        assertTrue(Notrufkette.planen("112", "den Notruf", k).isEmpty())
        assertFalse(r.notrufWaehlen("112", null, Notrufkette.darfWaehlen(NotrufSchritt("leitstelle", "x", "112", 0, true), k)))
        assertTrue(l.gewaehlt.isEmpty())
    }

    @Test fun hilfeIstDaKnopfStopptAuchBeiSip() {
        val (kette, _, l) = kette()
        kette.start(); l.abgehoben()
        kette.hilfeDa()
        assertEquals("kontakt", kette.ergebnis)
    }

    @Test fun abbrechenLegtAuf() {
        val (kette, _, l) = kette()
        kette.start()
        assertTrue(kette.abbrechen())
        assertEquals(1, l.aufgelegt)
        assertEquals("abgebrochen", kette.ergebnis)
    }

    @Test fun ketteOhneTasteVerhaeltSichWieBisher() {
        val l = AttrappeLeitung()
        val uhr = TestUhr()
        val aussen = object : KetteAussen by uhr {
            override fun waehlen(schritt: NotrufSchritt, i: Int): Boolean = true
            override fun auflegen(): Boolean = true
        }
        val k = Kette(Notrufkette.planen("112", "den Notruf", NotrufKonfig(listOf(NotrufKontakt("A", "0000 1", 30)), testmodus = false)), aussen)
        k.start()
        k.verbunden(); k.taste('1')
        assertEquals("ohne mitTaste zaehlen weder Abheben noch Tasten", "waehlt", k.zustand)
    }

    // ── Ansage, Befehle, Tasten ──────────────────────────────────────────

    @Test fun notrufAnsageNenntWerUndBittetUmTasteEins() {
        val t = NotrufAnsage.text("kontakt", "Hier ist Anna, Musterstraße 1 in Musterstadt.", false)
        assertTrue(t.contains("Anna"))
        assertTrue(t.contains("Taste 1"))
        assertFalse(t.contains("Test"))
        val l = NotrufAnsage.text("leitstelle", "Hier ist Anna", false)
        assertFalse(l.contains("Taste"))
        assertTrue(l.contains("Hilfe"))
        assertTrue(NotrufAnsage.text("kontakt", "", true).startsWith("Das ist ein Test."))
        assertTrue(NotrufAnsage.text("kontakt", "", false).contains("Hausnotruf"))
        assertTrue(NotrufAnsage.istAnsageDatei(NotrufAnsage.dateiname("kontakt")))
        assertFalse(NotrufAnsage.istAnsageDatei("protokoll.txt"))
    }

    @Test fun annehmenGiltNurWennEsKlingelt() {
        assertNotEquals(Aktion.Annehmen, FesteBefehle.erkenne("nimm den Anruf an", Lage()))
        assertEquals(Aktion.Annehmen, FesteBefehle.erkenne("nimm den Anruf an", Lage(sipKlingelt = true)))
        assertEquals(Aktion.Annehmen, FesteBefehle.erkenne("Alexa annehmen", Lage(sipKlingelt = true)))
        assertEquals(Aktion.Auflegen, FesteBefehle.erkenne("ablehnen", Lage(sipKlingelt = true)))
        assertNull(FesteBefehle.erkenne("ja", Lage()))
    }

    @Test fun tastenSammlerVerwirftDoppelmeldungen() {
        var zeit = 0L
        val s = TastenSammler({ zeit })
        assertEquals('1', s.neu('1'))
        zeit = 100; assertNull(s.neu('1'))
        zeit = 500; assertEquals('1', s.neu('1'))
        zeit = 510; assertEquals('2', s.neu('2'))
    }
}
