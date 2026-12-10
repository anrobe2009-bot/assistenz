package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.android.Klingelrunde
import org.junit.Assert.*
import org.junit.Test

class KlingelrundeTest {
    private class Attrappe {
        var frist: Runnable? = null
        var dauer = 0L
        val beendet = mutableListOf<Boolean>()
        val runde = Klingelrunde({ aufgabe, ms ->
            frist = aufgabe
            dauer = ms
        }, { aufgabe ->
            assertSame(frist, aufgabe)
            frist = null
        }, beendet::add)
    }

    @Test fun stoppworteBeendenDasKlingelnOhneWeckwort() {
        for (text in listOf("Alexa, stopp!", "aus", "Timer aus", "Stopp", "Wecker aus")) {
            val a = Attrappe()
            assertFalse(a.runde.sprache(text))
            assertTrue(a.runde.start(7))
            assertFalse(a.runde.sprache("Timer stellen"))
            assertTrue(a.runde.sprache(text))
            assertNull(a.runde.id)
            assertNull(a.frist)
            assertEquals(listOf(false), a.beendet)
        }
    }

    @Test fun manuellesStoppenEntferntDieFristUndEinAlterMeldungsknopfIstWirkungslos() {
        val a = Attrappe()
        assertTrue(a.runde.start(7))
        val alteFrist = a.frist!!
        assertTrue(a.runde.stopp(7))
        assertTrue(a.runde.start(8))
        assertFalse(a.runde.stopp(7))
        alteFrist.run()
        assertEquals(8, a.runde.id)
        assertTrue(a.runde.stopp())
        assertFalse(a.runde.stopp())
        assertNull(a.frist)
        assertEquals(listOf(false, false), a.beendet)
    }

    @Test fun fristStopptEinmalUndEinWeitererAlarmVerlaengertSieNicht() {
        val a = Attrappe()
        assertTrue(a.runde.start(7))
        val frist = a.frist!!
        assertTrue(a.dauer in 1..300_000L)
        assertFalse(a.runde.start(8))
        assertSame(frist, a.frist)
        frist.run()
        frist.run()
        assertNull(a.runde.id)
        assertNull(a.frist)
        assertEquals(listOf(true), a.beendet)
    }
}
