package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.Kontakt
import com.robertanrob.handyassistent.logik.Namensvergleich
import com.robertanrob.handyassistent.logik.Namensvergleich.Ergebnis
import org.junit.Assert.*
import org.junit.Test

class NamensvergleichTest {
    private val k = listOf(
        Kontakt("Thomas Müller", listOf("0171 1111111")),
        Kontakt("Thorsten Meier", listOf("0171 2222222")),
        Kontakt("Anna Schmidt", listOf("0171 3333333")),
        Kontakt("Jürgen Becker", listOf("0171 4444444"))
    )

    @Test fun exakterVornameIstEindeutig() {
        val e = Namensvergleich.finde("anna", k)
        assertTrue(e is Ergebnis.Eindeutig)
        assertEquals("Anna Schmidt", (e as Ergebnis.Eindeutig).kontakt.name)
    }

    @Test fun umlauteUndGrossschreibung() {
        assertNotEquals(Ergebnis.Keiner, Namensvergleich.finde("JUERGEN", k))
        assertTrue(Namensvergleich.finde("JÜRGEN", k) is Ergebnis.Eindeutig)
        assertEquals(1.0, Namensvergleich.wert("jürgen becker", "Jürgen Becker"), 0.0001)
        assertEquals("muller", Namensvergleich.normalisiere("Müller"))
    }

    @Test fun tippfehlerWirdGefunden() {
        assertTrue(Namensvergleich.finde("schmidt", k) is Ergebnis.Eindeutig)
        val e = Namensvergleich.finde("schmid", k)
        assertTrue(e is Ergebnis.Vielleicht)
        assertEquals("Anna Schmidt", (e as Ergebnis.Vielleicht).kontakt.name)
    }

    @Test fun aehnlicheNamenGebenNachfrage() {
        val e = Namensvergleich.finde("tho", listOf(k[0], k[1]))
        assertFalse(e is Ergebnis.Eindeutig)
    }

    @Test fun unbekanntesGibtKeinenTreffer() {
        assertEquals(Ergebnis.Keiner, Namensvergleich.finde("xaver", k))
    }

    @Test fun abstand() {
        assertEquals(1, Namensvergleich.abstand("anna", "ana"))
        assertEquals(0, Namensvergleich.abstand("", ""))
    }
}
