package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.Aktion
import com.robertanrob.handyassistent.logik.FesteBefehle
import com.robertanrob.handyassistent.logik.Gespraechsmodus
import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import com.robertanrob.handyassistent.logik.WeckwortAuswahl.ALEXA
import com.robertanrob.handyassistent.logik.WeckwortAuswahl.HEY_JARVIS
import com.robertanrob.handyassistent.logik.WeckwortAuswahl.HEY_MYCROFT
import com.robertanrob.handyassistent.logik.WeckwortEntscheider
import org.junit.Assert.*
import org.junit.Test

class WeckwortAuswahlTest {
    @Test fun auswahlVerwendetStabileSchluesselMitAlexaAlsStandard() {
        assertEquals("weckwort_auswahl", WeckwortAuswahl.EINSTELLUNG)
        assertEquals(listOf("alexa", "hey_jarvis", "hey_mycroft"), WeckwortAuswahl.entries.map { it.schluessel })
        assertEquals(ALEXA, WeckwortAuswahl.aus(null))
        assertEquals(ALEXA, WeckwortAuswahl.aus("unbekannt"))
        WeckwortAuswahl.entries.forEach { assertEquals(it, WeckwortAuswahl.aus(it.schluessel)) }
    }

    @Test fun releaseDateienVerwendenBelegteGroessenOderDieDownloadLaenge() {
        assertEquals(
            "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/",
            WeckwortAuswahl.RELEASE
        )
        assertEquals(
            listOf("alexa_v0.1.onnx", "hey_jarvis_v0.1.onnx", "hey_mycroft_v0.1.onnx"),
            WeckwortAuswahl.entries.map { it.modell.name }
        )
        WeckwortAuswahl.entries.forEach { wort ->
            assertEquals(listOf("melspectrogram.onnx", "embedding_model.onnx", wort.modell.name),
                wort.dateien.map { it.name })
            assertEquals(listOf(1_087_958L, 1_326_578L), wort.dateien.take(2).map { it.belegteBytes })
        }
        assertEquals(854_246L, ALEXA.modell.belegteBytes)
        ALEXA.dateien.forEach {
            val minimum = checkNotNull(it.belegteBytes)
            assertFalse(it.passt(minimum - 1))
            assertTrue(it.passt(minimum))
            assertTrue(it.downloadPasst(minimum, null))
        }
        listOf(HEY_JARVIS, HEY_MYCROFT).forEach {
            assertNull(it.modell.belegteBytes)
            // Eine beispielhafte HTTP-Länge, keine Größenangabe für das Modell.
            assertFalse(it.modell.downloadPasst(999, downloadBytes = 1_000))
            assertFalse(it.modell.downloadPasst(1_001, downloadBytes = 1_000))
            assertTrue(it.modell.downloadPasst(1_000, downloadBytes = 1_000))
            assertFalse(it.modell.downloadPasst(1_000, null))
            assertFalse(it.modell.passt(0))
        }
    }

    @Test fun wechselBrauchtEinLadbaresModell() {
        assertEquals(HEY_JARVIS, HEY_JARVIS.wechseln(HEY_MYCROFT) { false })
        assertEquals(HEY_MYCROFT, HEY_JARVIS.wechseln(HEY_MYCROFT) { it == HEY_MYCROFT })
        assertEquals(HEY_JARVIS, HEY_JARVIS.wechseln(HEY_JARVIS) { error("Bereits ausgewählt") })
    }

    @Test fun befehleVerwendenDieAusgewaehlteAnrede() {
        for (wort in WeckwortAuswahl.entries) {
            assertEquals(Aktion.PauseFuer(600), FesteBefehle.erkenne("${wort.anzeige}, Pause 10 Minuten", weckwort = wort))
            assertEquals(Aktion.AnredeSetzen("Änne"), FesteBefehle.erkenne("${wort.anzeige}, nenne mich Änne", weckwort = wort))
            assertTrue(Gespraechsmodus.istEnde("Tschüss, ${wort.anzeige}", wort))
        }
        assertEquals("Alexandra", ALEXA.ohnePraefix("Alexandra"))
        assertEquals("Hey Jarvis, Pause", HEY_MYCROFT.ohnePraefix("Hey Jarvis, Pause"))
        assertEquals("Hey Mycroft, Pause", HEY_JARVIS.ohnePraefix("Hey Mycroft, Pause"))
    }

    @Test fun empfindlichkeitBehaeltIhreGrenzen() {
        assertEquals(10, WeckwortEntscheider.prozent(WeckwortEntscheider.begrenze(1f)))
        assertEquals(80, WeckwortEntscheider.prozent(WeckwortEntscheider.begrenze(0f)))
    }
}
