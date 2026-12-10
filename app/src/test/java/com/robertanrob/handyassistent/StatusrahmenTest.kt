package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.Anzeigeart
import com.robertanrob.handyassistent.logik.Pegelglaettung
import com.robertanrob.handyassistent.logik.Rahmenbild
import com.robertanrob.handyassistent.logik.Rahmenphase
import com.robertanrob.handyassistent.logik.Statusrahmen
import com.robertanrob.handyassistent.logik.Wellenform
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class StatusrahmenTest {
    private fun rahmen(fenster: MutableList<Rahmenbild?> = mutableListOf()) = Statusrahmen { b -> fenster.add(b); b != null }

    @Test fun zustandUndArtBestimmenDieAnzeige() {
        val r = rahmen()
        assertNull(r.bild(Rahmenphase.RUHE, Anzeigeart.WELLE_RAHMEN, false))
        for (p in listOf(Rahmenphase.HOERT, Rahmenphase.DENKT, Rahmenphase.SPRICHT)) {
            val b = r.bild(p, Anzeigeart.WELLE_RAHMEN, false)!!
            assertTrue(b.welle && b.rahmen && b.animiert)
            assertEquals(p.farbe, b.farbe)
            val w = r.bild(p, Anzeigeart.NUR_WELLE, false)!!
            assertTrue(w.welle && !w.rahmen)
            val n = r.bild(p, Anzeigeart.NUR_RAHMEN, false)!!
            assertTrue(!n.welle && n.rahmen)
            assertNull(r.bild(p, Anzeigeart.AUS, false))
        }
    }

    @Test fun farbenUndBreite() {
        assertEquals(0xFFFFE600.toInt(), Rahmenphase.HOERT.farbe)
        assertEquals(0xFF00E5D4.toInt(), Rahmenphase.DENKT.farbe)
        assertEquals(0xFFFF9F0A.toInt(), Rahmenphase.SPRICHT.farbe)
        assertEquals(16, Rahmenphase.BREITE_DP)
    }

    @Test fun ohneAnimationenBleibtDieWelleRuhig() {
        val b = rahmen().bild(Rahmenphase.HOERT, Anzeigeart.WELLE_RAHMEN, animationenAus = true)!!
        assertTrue(b.welle)
        assertFalse(b.animiert)
    }

    @Test fun zustandswechselSetzenUndEntfernenDasFenster() {
        val fenster = mutableListOf<Rahmenbild?>()
        val r = rahmen(fenster)
        for (p in Rahmenphase.entries) assertNull(r.anzeigen(p, Anzeigeart.WELLE_RAHMEN, overlayErlaubt = true))
        assertNull(fenster.first()); assertNotNull(fenster.last())
        assertEquals(Rahmenphase.entries.size, fenster.size)
        assertNotNull(fenster[1])
    }

    @Test fun ohneFreigabeOderBeiFehlerBleibtDieAnzeigeInDerApp() {
        val r = Statusrahmen { false }
        assertNotNull(r.anzeigen(Rahmenphase.HOERT, Anzeigeart.WELLE_RAHMEN, overlayErlaubt = false))
        assertNotNull(r.anzeigen(Rahmenphase.HOERT, Anzeigeart.NUR_WELLE, overlayErlaubt = true))
        assertNull(r.anzeigen(Rahmenphase.RUHE, Anzeigeart.WELLE_RAHMEN, overlayErlaubt = false))
        assertNull(r.anzeigen(Rahmenphase.HOERT, Anzeigeart.AUS, overlayErlaubt = false))
    }

    @Test fun ausschaltenEntferntAktiveAnzeige() {
        var letztes: Rahmenbild? = null
        val r = Statusrahmen { b -> letztes = b; b != null }
        r.anzeigen(Rahmenphase.DENKT, Anzeigeart.WELLE_RAHMEN, true)
        assertNotNull(letztes)
        assertNull(r.anzeigen(Rahmenphase.DENKT, Anzeigeart.AUS, true))
        assertNull(letztes)
    }

    @Test fun artAusSchluessel() {
        for (a in Anzeigeart.entries) assertEquals(a, Anzeigeart.aus(a.schluessel))
        assertEquals(Anzeigeart.WELLE_RAHMEN, Anzeigeart.aus(null))
        assertEquals(Anzeigeart.WELLE_RAHMEN, Anzeigeart.aus("quatsch"))
    }

    @Test fun pegelSteuertDenAusschlag() {
        assertEquals(Wellenform.RUHE_AUSSCHLAG, Wellenform.ausschlag(0f), 0f)
        val leise = Wellenform.ausschlag(0.01f)
        val mittel = Wellenform.ausschlag(0.05f)
        val laut = Wellenform.ausschlag(0.12f)
        assertTrue(leise < mittel && mittel < laut)
        assertEquals(1f, laut, 0.001f)
        assertEquals(1f, Wellenform.ausschlag(0.9f), 0f)
        assertEquals(Wellenform.RUHE_AUSSCHLAG, Wellenform.ausschlag(Float.NaN), 0f)
    }

    @Test fun hoeheWaechstMitAusschlagUndBleibtImBand() {
        var maxKlein = 0f; var maxGross = 0f
        for (i in 0..200) {
            val x = i / 200f
            maxKlein = maxOf(maxKlein, Math.abs(Wellenform.hoehe(x, 0.3f, 0.1f)))
            val g = Wellenform.hoehe(x, 0.3f, 1f)
            assertTrue(g in -1f..1f)
            maxGross = maxOf(maxGross, Math.abs(g))
        }
        assertTrue(maxGross > maxKlein * 3)
        assertEquals(0f, Wellenform.hoehe(0.5f, 0.3f, 0f), 0f)
    }

    @Test fun welleLaeuftAnBeidenRaendernAus() {
        for (rand in listOf(0f, 1f)) {
            assertEquals(0f, Wellenform.randhuelle(rand), 0f)
            assertEquals(0f, Wellenform.hoehe(rand, 0.3f, 1f), 0f)
        }
        assertEquals(0.5f, Wellenform.randhuelle(0.1f), 0.0001f)
        assertEquals(0.5f, Wellenform.randhuelle(0.9f), 0.0001f)
        assertEquals(1f, Wellenform.randhuelle(0.5f), 0f)
    }

    @Test fun denkenPulstRuhigUndGlaettungIstFluessig() {
        for (i in 0..50) assertTrue(Wellenform.denken(i / 10f) in 0.1f..0.45f)
        val g = Pegelglaettung()
        val hoch = g.schritt(1f)
        assertTrue(hoch in 0.1f..1f)
        val runter = g.schritt(0f)
        assertTrue(runter < hoch && runter > 0f)
    }
}
