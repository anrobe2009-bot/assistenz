package com.robertanrob.handyassistent.logik

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WischErkennungTest {
    @Test fun genugWegUndWaagerechtIstZurueck() {
        assertTrue(WischErkennung.istZurueckWisch(200f, 0f))
        assertTrue(WischErkennung.istZurueckWisch(200f, 30f))
    }

    @Test fun zuKurzIstKeinZurueck() {
        assertFalse(WischErkennung.istZurueckWisch(119f, 0f))
        assertFalse(WischErkennung.istZurueckWisch(40f, 0f))
    }

    @Test fun zuSchraegIstKeinZurueck() {
        assertFalse(WischErkennung.istZurueckWisch(200f, 101f))
        assertFalse(WischErkennung.istZurueckWisch(200f, -101f))
    }

    @Test fun vonRechtsNachLinksIstKeinZurueck() {
        assertFalse(WischErkennung.istZurueckWisch(-200f, 0f))
        assertFalse(WischErkennung.istZurueckWisch(-120f, 0f))
    }

    @Test fun genau120DpZaehlt() {
        assertTrue(WischErkennung.istZurueckWisch(120f, 0f))
        assertTrue(WischErkennung.istZurueckWisch(120f, 60f))
        assertTrue(WischErkennung.istZurueckWisch(120f, -60f))
    }

    @Test fun knappUnter120UndKnappUeberDerHalftenGrenze() {
        assertFalse(WischErkennung.istZurueckWisch(119.9f, 0f))
        assertFalse(WischErkennung.istZurueckWisch(120f, 60.1f))
    }

    @Test fun reinSenkrechtUndStillstandSindKeinZurueck() {
        assertFalse(WischErkennung.istZurueckWisch(0f, 300f))
        assertFalse(WischErkennung.istZurueckWisch(0f, 0f))
    }
}
