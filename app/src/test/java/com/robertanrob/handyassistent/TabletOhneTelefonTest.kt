package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.junit.Assert.*
import org.junit.Test

class TabletOhneTelefonTest {
    private val kontakte = listOf(Kontakt("Thomas Müller", listOf("0171 1111111")))
    private val l = Zuordnungsliste().mit("Bruder", "Thomas Müller")

    @Test fun anrufenWirdFreundlichErklaert() {
        val e = Befehl.entscheide("ruf meinen Bruder an", false, kontakte, l)
        assertTrue(e is Entscheidung.KeinTelefon)
        assertTrue((e as Entscheidung.KeinTelefon).text.contains("kein Telefon"))
    }

    @Test fun telefonModulIstUnsichtbar() {
        assertFalse("kontakte" in Faehigkeiten.startKacheln(false))
        assertTrue("sprechen" in Faehigkeiten.startKacheln(false))
        assertTrue("kontakte" in Faehigkeiten.startKacheln(true))
    }

    @Test fun keineTelefonBerechtigungenAufDemTablet() {
        assertEquals(listOf(Recht.MIKROFON), Faehigkeiten.rechte(false))
        assertFalse(Faehigkeiten.darfAnfragen(Recht.TELEFON, false))
        assertFalse(Faehigkeiten.darfAnfragen(Recht.KONTAKTE, false))
        assertTrue(Faehigkeiten.darfAnfragen(Recht.TELEFON, true))
    }
}
