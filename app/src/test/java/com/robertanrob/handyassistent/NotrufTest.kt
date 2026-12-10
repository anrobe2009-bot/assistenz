package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.junit.Assert.*
import org.junit.Test

class NotrufTest {
    @Test fun nummernErkannt() {
        for (n in listOf("112", "110", "11 2", "+112", "*112#", "19222", "911", "999", "(112)"))
            assertTrue(n, Notruf.istNotrufnummer(n))
        for (n in listOf("0171 1234567", "1120", "", "030 112233"))
            assertFalse(n, Notruf.istNotrufnummer(n))
    }

    @Test fun woerterErkannt() {
        assertTrue(Notruf.istNotrufWort("Polizei"))
        assertTrue(Notruf.istNotrufWort("die Feuerwehr"))
        assertFalse(Notruf.istNotrufWort("Bruder"))
    }

    @Test fun sprachbefehlWaehltNie() {
        val k = listOf(Kontakt("Thomas", listOf("0171 1")))
        for (satz in listOf("ruf die Polizei an", "ruf den Notruf an", "ruf 112 an", "ruf die Feuerwehr an"))
            assertTrue(satz, Befehl.entscheide(satz, true, k, Zuordnungsliste()) is Entscheidung.Notruf)
    }

    @Test fun kontaktMitNotrufnummerWirdGesperrt() {
        val k = Kontakt("Notfall", listOf("112"))
        assertTrue(Befehl.anruf(k) is Entscheidung.Notruf)
        val gemischt = Kontakt("Thomas", listOf("112", "0171 1"))
        val e = Befehl.anruf(gemischt)
        assertTrue(e is Entscheidung.Anrufen)
        assertEquals("0171 1", (e as Entscheidung.Anrufen).nummer)
    }

    @Test fun zuordnungAufNotrufkontaktWirdGesperrt() {
        val l = Zuordnungsliste().mit("Hilfe", "Notfall")
        val e = Befehl.entscheide("ruf Hilfe an", true, listOf(Kontakt("Notfall", listOf("110"))), l)
        assertTrue(e is Entscheidung.Notruf)
    }
}
