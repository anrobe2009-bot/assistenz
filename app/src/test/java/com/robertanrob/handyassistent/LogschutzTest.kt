package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.KontaktDialog
import com.robertanrob.handyassistent.logik.Protokoll
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class LogschutzTest {
    @Test fun freierTextKommtNichtInsProtokoll() {
        val z = Protokoll.zeile(1L, "ruf meinen Bruder an", mapOf("zeichen" to 5L))
        assertFalse(z.contains("Bruder"))
        assertEquals("1 ereignis_ungueltig", z)
        assertEquals("1 anruf_gestartet lautsprecher=1", Protokoll.zeile(1L, "anruf_gestartet", mapOf("lautsprecher" to 1L)))
    }

    @Test fun unzulaessigeSchluesselFallenWeg() {
        val z = Protokoll.zeile(2L, "satz", mapOf("0000 1234567" to 1L, "ok" to 3L))
        assertEquals("2 satz ok=3", z)
    }

    @Test fun fehlerzeileHatNurDenKlassennamen() {
        val z = Protokoll.fehlerZeile(3L, "anruf", IllegalStateException("Nummer 0000 1234567 und Text"))
        assertTrue(z.contains("IllegalStateException"))
        assertFalse(z.contains("1234567"))
        assertFalse(z.contains("Text"))
    }

    @Test fun kontaktfehlerEnthaeltAnbieterdiagnoseOhneKontaktdaten() {
        val daten = KontaktDialog.Daten("Musterfigur Alpha", "+49123456")
        val fehler = IllegalArgumentException("Invalid column data1 for Musterfigur Alpha (+49 123456)\nargs=[privat]")
        val zeile = Protokoll.kontaktFehlerZeile(3L, "kontakt_speichern_anbieter", fehler, daten)
        assertTrue(zeile.contains("IllegalArgumentException"))
        assertTrue(zeile.contains("Invalid column data1"))
        assertFalse(zeile.contains(daten.name))
        assertFalse(zeile.contains("123456"))
        assertFalse(zeile.contains("privat"))
        assertFalse(zeile.contains('\n'))
    }

    @Test fun nummernWerdenMaskiert() {
        for (n in listOf("0000 1234567", "+49 000 1234567", "0000-1234567", "(000) 123456", "00001234567"))
            assertFalse(n, Protokoll.maskiere("rufe $n an").any { it.isDigit() })
        assertEquals("Version 1", Protokoll.maskiere("Version 1"))
    }

    @Test fun quellcodeProtokolliertNieMitLogI() {
        // Das Protokoll nutzt kein android.util.Log; Log.i/d/v sind im Release zusaetzlich per ProGuard entfernt.
        var wurzel = File("").absoluteFile
        while (!File(wurzel, "app/src/main").isDirectory && wurzel.parentFile != null) wurzel = wurzel.parentFile
        val quellen = File(wurzel, "app/src/main/java").walkTopDown().filter { it.extension == "kt" }.toList()
        assertTrue(quellen.isNotEmpty())
        for (q in quellen) assertFalse(q.name, q.readText().contains("Log.i(") || q.readText().contains("Log.d("))
        val regeln = File(wurzel, "app/proguard-rules.pro").readText()
        assertTrue(regeln.contains("public static int i(...)"))
    }
}
