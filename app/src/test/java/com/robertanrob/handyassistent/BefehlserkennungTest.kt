package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.junit.Assert.*
import org.junit.Test

class BefehlserkennungTest {
    private fun e(s: String, l: Lage = Lage()) = FesteBefehle.erkenne(s, l)

    @Test fun versionsfrageVerwendetDieAnsageDesVersionsschilds() {
        assertEquals("Version ${BuildConfig.VERSION_NAME}", Version.schild)
        assertEquals("Assistenz ${Version.schild} vom ${BuildConfig.BUILD_DATE}", Version.ansage)
        assertEquals(Aktion.Sage(Version.ansage), e("Alexa, welche Version hast du?"))
        assertEquals(Aktion.Sage(Version.ansage), e("Welche Version hast du"))
        assertNull(e("Welche Version hat Android?"))
    }

    @Test fun spielRadioKoeln() {
        assertEquals(Aktion.RadioSpielen("radio koeln"), e("spiel Radio Köln"))
        assertEquals(Aktion.RadioSpielen("radio koeln"), e("Alexa, spiel bitte Radio Köln"))
        assertEquals(Aktion.RadioSpielen("radio koeln"), e("Spiel mir Radio Köln vor"))
        assertEquals(Aktion.RadioSpielen("wdr 2"), e("spiel WDR 2"))
    }

    @Test fun spielMusikIstKeinSender() {
        // seit 1.2.0: kein Sender, sondern die ehrliche Ansage (Musik nur als Internetradio, wie am PC)
        assertEquals(Aktion.Sage(FesteBefehle.MUSIK_ANSAGE), e("spiel Musik"))
        assertEquals(Aktion.Sage(FesteBefehle.MUSIK_ANSAGE), e("spiel mal ein Lied"))
    }

    @Test fun radioSteuerung() {
        assertEquals(Aktion.RadioAn, e("Radio an"))
        assertEquals(Aktion.RadioAn, e("spiel Radio"))
        assertEquals(Aktion.RadioAus, e("Radio aus"))
        assertEquals(Aktion.RadioWelcher, e("welcher Sender läuft"))
    }

    @Test fun stoppWirktJeNachLage() {
        assertEquals(Aktion.Stopp, e("Stopp"))
        assertEquals(Aktion.RadioAus, e("Stopp", Lage(radioLaeuft = true)))
        assertEquals(Aktion.Stopp, e("Stopp", Lage(radioLaeuft = true, klingelt = true)))
    }

    @Test fun leiserLauter() {
        assertEquals(Aktion.Leiser, e("leiser"))
        assertEquals(Aktion.Lauter, e("etwas lauter"))
        assertEquals(Aktion.Leiser, e("Radio leiser"))
    }

    @Test fun timer() {
        assertEquals(Aktion.TimerStellen(300), e("stell einen Timer auf 5 Minuten"))
        assertEquals(Aktion.TimerStellen(300), e("Timer auf fünf Minuten"))
        assertEquals(Aktion.TimerStellen(1800), e("Timer für eine halbe Stunde"))
        assertEquals(Aktion.TimerStellen(5400), e("Timer anderthalb Stunden"))
        assertEquals(Aktion.TimerStellen(900), e("stelle einen Timer auf eine Viertelstunde"))
        assertEquals(Aktion.TimerStellen(7800), e("Timer zwei Stunden 10 Minuten"))
        assertEquals(Aktion.TimerStellen(45), e("Timer 45 Sekunden"))
        assertEquals(Aktion.TimerStopp, e("Timer stopp"))
        assertEquals(Aktion.TimerStopp, e("lösche den Timer"))
    }

    @Test fun erinnereMichInZehnMinuten() {
        assertEquals(Aktion.TimerStellen(600), e("erinnere mich in 10 Minuten"))
    }

    @Test fun wecker() {
        assertEquals(Aktion.WeckerStellen(7, 30), e("stell den Wecker auf halb acht"))
        assertEquals(Aktion.WeckerStellen(7, 30), e("Wecker um 7 Uhr 30"))
        assertEquals(Aktion.WeckerStellen(6, 0), e("weck mich um sechs Uhr"))
        assertEquals(Aktion.WeckerStellen(7, 30), e("Wecker um 7:30"))
        assertEquals(Aktion.WeckerStellen(6, 15), e("Wecker auf viertel nach sechs"))
        assertEquals(Aktion.WeckerStellen(5, 45), e("Wecker auf viertel vor sechs"))
        assertEquals(Aktion.WeckerStellen(19, 30), e("Wecker auf halb acht abends"))
        assertEquals(Aktion.WeckerStellen(22, 15), e("Wecker um 22 Uhr 15"))
        assertEquals(Aktion.WeckerAus, e("Wecker aus"))
    }

    @Test fun uhrzeitUndDatum() {
        assertEquals(Aktion.Uhrzeit, e("wie spät ist es"))
        assertEquals(Aktion.Uhrzeit, e("Uhrzeit"))
        assertEquals(Aktion.Datum, e("welcher Tag ist heute"))
        assertEquals(Aktion.Datum, e("welches Datum haben wir"))
    }

    @Test fun gespraech() {
        assertEquals(Aktion.GespraechStart, e("Gespräch"))
        assertEquals(Aktion.GespraechStart, e("lass uns reden"))
        assertEquals(Aktion.GespraechStart, e("Gesprächsmodus starten"))
    }

    @Test fun anrufenBleibtWieBisher() {
        assertTrue(e("ruf meinen Bruder an") is Aktion.Anrufen)
        assertTrue(e("Anruf bei Mama") is Aktion.Anrufen)
    }

    @Test fun alltagsfragenGehenAnDasModell() {
        // Wetter ist seit 1.0.1 ein fester Befehl wie am PC; freie Fragen gehen weiter an das Modell
        assertEquals(Aktion.Wetter("", true, 2, "kurz", "wie wird das wetter morgen"), e("wie wird das Wetter morgen"))
        assertNull(e("erzähl mir einen Witz"))
        assertNull(e("wer war Konrad Adenauer"))
    }

    @Test fun notrufsperreBleibt() {
        // Seit 1.0.1 geht "ruf die Polizei an" in die Notrufkette (gewollt); der gewoehnliche Anrufweg waehlt Notrufnummern weiterhin nie.
        assertEquals(Aktion.NotrufStart("110", "die Polizei"), e("ruf die Polizei an"))
        val d = Befehl.entscheide("ruf die Polizei an", true, emptyList(), Zuordnungsliste())
        assertTrue(d is Entscheidung.Notruf)
        // auch ueber einen Werkzeugaufruf des Modells
        val w = LlmKern.zuAktion("anrufen", org.json.JSONObject().put("name", "Notruf")) as Aktion.Anrufen
        assertTrue(Befehl.entscheide(w.satz, true, emptyList(), Zuordnungsliste()) is Entscheidung.Notruf)
        val k = Kontakt("Notarzt Praxis", listOf("112"))
        assertTrue(Befehl.anruf(k) is Entscheidung.Notruf)
    }
}

class ZeitleserTest {
    @Test fun naechsterZeitpunktHeuteOderMorgen() {
        val zone = java.time.ZoneId.of("Europe/Berlin")
        val jetzt = java.time.ZonedDateTime.of(2026, 12, 8, 16, 0, 0, 0, zone).toInstant().toEpochMilli()
        val heute = Zeitleser.naechster(jetzt, zone, 18, 30)
        assertEquals(2.5 * 3600_000, (heute - jetzt).toDouble(), 1.0)
        val morgen = Zeitleser.naechster(jetzt, zone, 7, 0)
        assertEquals(15 * 3600_000.0, (morgen - jetzt).toDouble(), 1.0)
    }

    @Test fun ansagen() {
        assertEquals("5 Minuten", Zeitleser.dauerSagen(300))
        assertEquals("1 Stunde 30 Minuten", Zeitleser.dauerSagen(5400))
        assertEquals("45 Sekunden", Zeitleser.dauerSagen(45))
        val t = java.time.LocalDateTime.of(2026, 12, 8, 14, 5)
        assertEquals("Es ist 14 Uhr 5.", Zeitleser.uhrzeitSagen(t))
        assertEquals("Heute ist Dienstag, der 8. Dezember 2026.", Zeitleser.datumSagen(t))
    }
}
