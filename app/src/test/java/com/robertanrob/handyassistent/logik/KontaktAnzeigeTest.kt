package com.robertanrob.handyassistent.logik

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class KontaktAnzeigeTest {
    @Test fun jaNeinNurWoDerDialogDarauffWartet() {
        val sichtbar = KontaktStand.entries.filter { KontaktAnzeigeLogik.jaNeinSichtbar(it) }.toSet()
        assertEquals(setOf(KontaktStand.NAME_BESTAETIGEN, KontaktStand.NUMMER_BESTAETIGEN, KontaktStand.DOPPELNAME), sichtbar)
        assertFalse(KontaktAnzeigeLogik.jaNeinSichtbar(KontaktStand.NAME))
        assertFalse(KontaktAnzeigeLogik.jaNeinSichtbar(KontaktStand.NUMMER))
        assertFalse(KontaktAnzeigeLogik.jaNeinSichtbar(KontaktStand.SPEICHERN))
        assertFalse(KontaktAnzeigeLogik.jaNeinSichtbar(KontaktStand.ENDE))
    }

    @Test fun nummerWirdInDreiergruppenGezeigt() {
        assertEquals("123 45", KontaktAnzeigeLogik.nummerGruppiert("12345"))
        assertEquals("123 456", KontaktAnzeigeLogik.nummerGruppiert("123456"))
        assertEquals("+123 4", KontaktAnzeigeLogik.nummerGruppiert("+1234"))
        assertEquals("12", KontaktAnzeigeLogik.nummerGruppiert("12"))
        assertEquals("", KontaktAnzeigeLogik.nummerGruppiert(""))
        assertEquals("", KontaktAnzeigeLogik.nummerGruppiert("+"))
    }

    @Test fun stilleIstNurBeiJaNeinKuerzer() {
        assertEquals(700L, KontaktAnzeigeLogik.stilleEndeMs(KontaktStand.NAME_BESTAETIGEN))
        assertEquals(700L, KontaktAnzeigeLogik.stilleEndeMs(KontaktStand.NUMMER_BESTAETIGEN))
        assertEquals(700L, KontaktAnzeigeLogik.stilleEndeMs(KontaktStand.DOPPELNAME))
        assertEquals(1_100L, KontaktAnzeigeLogik.stilleEndeMs(KontaktStand.NAME))
        assertEquals(1_100L, KontaktAnzeigeLogik.stilleEndeMs(KontaktStand.NUMMER))
        assertEquals(1_100L, KontaktAnzeigeLogik.stilleEndeMs(KontaktStand.SPEICHERN))
        assertTrue(KontaktAnzeigeLogik.STILLE_JA_NEIN_MS < KontaktAnzeigeLogik.STILLE_STANDARD_MS)
    }

    @Test fun beschreibungenNennenDieFrage() {
        assertTrue(KontaktAnzeigeLogik.jaBeschreibung(KontaktStand.NAME_BESTAETIGEN).contains("Name"))
        assertTrue(KontaktAnzeigeLogik.jaBeschreibung(KontaktStand.NUMMER_BESTAETIGEN).contains("Nummer"))
        assertTrue(KontaktAnzeigeLogik.neinBeschreibung(KontaktStand.DOPPELNAME).contains("abbrechen"))
    }

    @Test fun nameUndNummerErscheinenErstWennVerstanden() {
        val d = KontaktDialog()
        assertEquals(KontaktStand.NAME, d.anzeigeStand)
        assertEquals("", d.anzeigeName)
        assertEquals("", d.anzeigeNummer)

        d.antwort("Xyz")
        assertEquals(KontaktStand.NAME_BESTAETIGEN, d.anzeigeStand)
        assertEquals("Xyz", d.anzeigeName)
        assertEquals("", d.anzeigeNummer)

        d.antwort("nein")
        assertEquals(KontaktStand.NAME, d.anzeigeStand)
        assertEquals("", d.anzeigeName)

        d.antwort("Xyz")
        d.antwort("ja")
        assertEquals(KontaktStand.NUMMER, d.anzeigeStand)
        assertEquals("Xyz", d.anzeigeName)
        assertEquals("", d.anzeigeNummer)

        d.antwort("1 2 3 4")
        assertEquals(KontaktStand.NUMMER_BESTAETIGEN, d.anzeigeStand)
        assertEquals("1234", d.anzeigeNummer)
        assertEquals("123 4", KontaktAnzeigeLogik.nummerGruppiert(d.anzeigeNummer))

        d.antwort("nein")
        assertEquals(KontaktStand.NUMMER, d.anzeigeStand)
        assertEquals("", d.anzeigeNummer)
    }

    @Test fun tippenUndSprechenFuehrenZumSelbenSchritt() {
        val gesprochen = KontaktDialog()
        val getippt = KontaktDialog()
        for (d in listOf(gesprochen, getippt)) { d.antwort("Xyz") }
        // Der Knopf Ja ruft dieselbe Funktion wie das gesprochene "ja".
        assertEquals(gesprochen.antwort("ja"), getippt.antwort("ja"))
        assertEquals(gesprochen.anzeigeStand, getippt.anzeigeStand)
    }

    @Test fun abbrechenBeendetWieDasGesprocheneWort() {
        val d = KontaktDialog()
        d.antwort("Xyz")
        val schritt = d.antwort("abbrechen")
        assertTrue(schritt is KontaktDialog.Schritt.Ende)
        assertEquals(KontaktDialog.Abbruchgrund.WORT, d.abbruchgrund)
        assertEquals(KontaktStand.ENDE, d.anzeigeStand)
        assertEquals("", d.anzeigeName)
    }
}
