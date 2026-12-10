package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.junit.Assert.*
import org.junit.Test

class ZuordnungslisteTest {
    private val kontakte = listOf(
        Kontakt("Thomas Müller", listOf("0171 1111111")),
        Kontakt("Gisela Meier", listOf("0172 2222222"))
    )

    @Test fun zuordnenUndFinden() {
        val l = Zuordnungsliste().mit("Bruder", "Thomas Müller")
        assertEquals("Thomas Müller", l.kontaktName("bruder"))
        assertEquals("Thomas Müller", l.suche("Bruder"))
        assertNull(l.suche("Onkel"))
    }

    @Test fun hinSpeichernUndZurueck() {
        val l = Zuordnungsliste().mit("Mutter", "Gisela Meier").mit("Schwiegermutter", "Gisela Meier")
        val l2 = Zuordnungsliste.ausText(l.alsText())
        assertEquals(2, l2.alle().size)
        assertEquals("Gisela Meier", l2.kontaktName("Schwiegermutter"))
        assertFalse(l.alsText().contains("0172"))
    }

    @Test fun entfernen() {
        val l = Zuordnungsliste().mit("Bruder", "Thomas Müller").ohne("BRUDER")
        assertTrue(l.alle().isEmpty())
    }

    @Test fun ruefMeinenBruderAnRuftSofortAn() {
        val l = Zuordnungsliste().mit("Bruder", "Thomas Müller")
        val e = Befehl.entscheide("Ruf meinen Bruder an", true, kontakte, l)
        assertTrue(e is Entscheidung.Anrufen)
        assertEquals("Thomas Müller", (e as Entscheidung.Anrufen).name)
        assertEquals("0171 1111111", e.nummer)
    }

    @Test fun schwiegermutterUndMeineMutter() {
        val l = Zuordnungsliste().mit("Schwiegermutter", "Gisela Meier")
        assertTrue(Befehl.entscheide("ruf bitte meine Schwiegermutter an", true, kontakte, l) is Entscheidung.Anrufen)
    }

    @Test fun zuordnungOhneKontaktGibtNachfrage() {
        val l = Zuordnungsliste().mit("Bruder", "Unbekannt Person")
        assertTrue(Befehl.entscheide("ruf meinen Bruder an", true, kontakte, l) is Entscheidung.Nachfrage)
    }

    @Test fun unklarerNameGibtNachfrageNachDannAnruf() {
        val k = listOf(Kontakt("Thomas Müller", listOf("1")), Kontakt("Thorsten Müller", listOf("2")))
        val e = Befehl.entscheide("ruf Müller an", true, k, Zuordnungsliste())
        assertTrue(e is Entscheidung.Nachfrage)
        val antwort = Befehl.antwortAufNachfrage("Thorsten", (e as Entscheidung.Nachfrage).kandidaten)
        assertTrue(antwort is Entscheidung.Anrufen)
        assertEquals("Thorsten Müller", (antwort as Entscheidung.Anrufen).name)
    }

    @Test fun neinBrichtAb() {
        val k = listOf(Kontakt("Thomas Müller", listOf("1")))
        assertTrue(Befehl.antwortAufNachfrage("nein", k) is Entscheidung.Abbruch)
        assertTrue(Befehl.antwortAufNachfrage("ja", k) is Entscheidung.Anrufen)
    }

    @Test fun keinAnrufbefehl() {
        assertTrue(Befehl.entscheide("wie wird das Wetter", true, kontakte, Zuordnungsliste()) is Entscheidung.NichtVerstanden)
    }
}
