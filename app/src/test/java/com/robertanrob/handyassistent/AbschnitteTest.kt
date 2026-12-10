package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.junit.Assert.*
import org.junit.Test

class AbschnitteTest {
    @Test fun reihenfolgeBleibtBeiVertauschtenAntworten() {
        val s = AbschnittSammler()
        val a = s.neuerAbschnitt(); val b = s.neuerAbschnitt(); val c = s.neuerAbschnitt()
        s.text(c, "an"); s.text(a, "ruf"); s.text(b, "meinen Bruder")
        assertEquals("ruf meinen Bruder an", s.gesamt())
    }

    @Test fun leereAbschnitteFallenWeg() {
        val s = AbschnittSammler()
        val a = s.neuerAbschnitt(); val b = s.neuerAbschnitt()
        s.text(a, "  "); s.text(b, "Hallo")
        assertEquals("Hallo", s.gesamt())
    }

    @Test fun antwortWartetAufAlleTeile() {
        val o = OpenRouterAeusserung()
        o.abschnittGesendet(); o.abschnittGesendet()
        assertEquals(OpenRouterAeusserung.Urteil.TEXT, o.antwortDa(5))
        assertEquals(1, o.offeneErkennungen())
        assertEquals(OpenRouterAeusserung.Urteil.LEER_WEITER, o.antwortDa(0))
        assertEquals(0, o.offeneErkennungen())
    }

    @Test fun nurLeereAntwortenGebenRueckfall() {
        val o = OpenRouterAeusserung()
        o.abschnittGesendet()
        assertEquals(OpenRouterAeusserung.Urteil.RUECKFALL_LEER, o.antwortDa(0))
    }

    @Test fun fehlerZaehltAb() {
        val o = OpenRouterAeusserung()
        o.abschnittGesendet(); o.fehlerDa()
        assertEquals(0, o.offeneErkennungen())
    }

    @Test fun sprechendeLogikSchneidetNachSiebenhundertMillisekunden() {
        val l = SprechendeLogik()
        var t = 0L
        var ende = false
        repeat(20) { l.pegel(0.001, t); t += 20 }
        repeat(30) { l.pegel(0.1, t); t += 20 }
        repeat(60) { if (l.pegel(0.001, t) == SprechendeLogik.Ereignis.ABSCHNITT_ENDE) ende = true; t += 20 }
        assertTrue(ende)
        assertEquals(0.007, SprechendeLogik.SCHWELLE_MIN, 0.0)
        assertEquals(700L, SprechendeLogik.STILLE_ENDE_MS)
    }

    @Test fun erkennungAntwortLesen() {
        assertEquals("Hallo Welt", ErkennungKern.antwortText("{\"text\":\" Hallo Welt \",\"usage\":{}}"))
        assertEquals("", ErkennungKern.antwortText("{\"text\":\"\"}"))
        assertNull(ErkennungKern.antwortText("kaputt"))
        assertEquals(44 + 4, ErkennungKern.wav(ByteArray(4)).size)
    }
}
