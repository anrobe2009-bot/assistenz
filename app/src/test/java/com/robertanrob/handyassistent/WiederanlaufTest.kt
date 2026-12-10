package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.junit.Assert.*
import org.junit.Test

class WiederanlaufTest {
    @Test fun nachUpdateStartetDerDienst() {
        assertEquals(Neustartplan.DIENST_STARTEN, Wiederanlauf.plan(autostart = true, ausdruecklichPausiert = false))
    }

    @Test fun gewollteAusOderPauseBleibt() {
        assertEquals(Neustartplan.NICHTS, Wiederanlauf.plan(false, false))
        assertEquals(Neustartplan.NICHTS, Wiederanlauf.plan(true, true))
    }

    @Test fun meldungSagtWasZuTunIst() {
        assertEquals("Assistent antippen, damit er wieder zuhört", Wiederanlauf.meldungstitel(true))
        assertTrue(Wiederanlauf.meldungstitel(false).contains("Mikrofon"))
        assertTrue(Wiederanlauf.meldungstext(true).contains("Tippe"))
    }

    @Test fun tabletFragtNachMikrofonMeldungenUndKontaktenOhneTelefon() {
        val r = Ersteinrichtung.rechte(Telefonart.KEIN)
        assertEquals(listOf(Recht.MIKROFON, Recht.BENACHRICHTIGUNG, Recht.KONTAKTE), r)
        assertFalse(Recht.TELEFON in r); assertFalse(Recht.ANRUFE in r)
        assertEquals(r, Ersteinrichtung.rechte(Telefonart.SIP))
    }

    @Test fun handyFragtAuchTelefon() {
        val r = Ersteinrichtung.rechte(Telefonart.TELEFON)
        assertEquals(Recht.MIKROFON, r.first())
        assertTrue(Recht.TELEFON in r && Recht.ANRUFE in r && Recht.KONTAKTE in r)
        assertEquals(r.size, r.toSet().size)
        assertTrue(Recht.TELEFON !in Ersteinrichtung.erlaubt(Telefonart.KEIN))
        assertTrue(Recht.KONTAKTE in Ersteinrichtung.erlaubt(Telefonart.KEIN))
    }

    @Test fun weckwortGrundWirdBenannt() {
        assertNull(Weckwortstatus.grund(true, true, true, false, true))
        assertTrue(Weckwortstatus.grund(false, true, false, false, true)!!.contains("dienst"))
        assertTrue(Weckwortstatus.grund(true, false, false, false, true)!!.contains("nicht erlaubt"))
        assertTrue(Weckwortstatus.grund(true, true, false, false, true)!!.contains("läuft nicht"))
        assertTrue(Weckwortstatus.grund(true, true, true, true, true)!!.contains("pausiert"))
        assertTrue(Weckwortstatus.grund(true, true, true, false, false)!!.contains("Modell"))
    }

    @Test fun manifestHatEmpfaengerFuerUpdateUndStart() {
        val m = java.io.File("src/main/AndroidManifest.xml").readText()
        assertTrue(m.contains("android.intent.action.MY_PACKAGE_REPLACED"))
        assertTrue(m.contains("android.intent.action.BOOT_COMPLETED"))
    }
}
