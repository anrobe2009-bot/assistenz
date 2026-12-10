package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.EigeneAuswahl
import com.robertanrob.handyassistent.logik.EigenerKlassifizierer
import com.robertanrob.handyassistent.logik.EigenerName
import com.robertanrob.handyassistent.logik.EigenesWeckwort
import com.robertanrob.handyassistent.logik.EigenesWeckwortModell
import com.robertanrob.handyassistent.logik.EigenesWeckwortPfade
import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import com.robertanrob.handyassistent.logik.WeckwortKette
import java.util.Random
import org.junit.Assert.*
import org.junit.Test

class EigenesWeckwortTest {
    private val n = EigenesWeckwort.MERKMALE

    private fun wolke(zufall: Random, anzahl: Int, mitte: Double) =
        List(anzahl) { DoubleArray(n) { mitte + zufall.nextGaussian() } }

    private fun modell(): EigenesWeckwortModell {
        val r = Random(7)
        return EigenesWeckwortModell("Computer", DoubleArray(n) { r.nextGaussian() * 0.01 }, -0.25, 0.8)
    }

    private fun fehlerText(block: () -> Unit): String {
        try {
            block()
        } catch (e: IllegalArgumentException) {
            return e.message ?: ""
        }
        fail("Fehler erwartet")
        return ""
    }

    // Punkt 1: Schema, Rundlauf, Ablehnung
    @Test fun jsonRundlauf() {
        val m = modell()
        val text = EigenesWeckwort.alsJson(m)
        assertEquals(m, EigenesWeckwort.ausJson(text))
        assertTrue(text.contains("\"version\":1"))
        assertTrue(text.contains("\"mel_schritt_frames\":8"))
    }

    @Test fun jsonLiestPythonDateiMitLeerzeichenUndGanzzahlen() {
        val gewichte = (0 until n).joinToString(", ") { "0" }
        val text = """
            { "version": 1, "pipeline": {"rate": 16000, "audio_fenster_samples": 32000, "audio_schritt_samples": 1280,
              "mel_modell": "melspectrogram.onnx", "mel_skala": 0.1, "mel_offset": 2.0,
              "embedding_modell": "embedding_model.onnx", "mel_fenster_frames": 76, "mel_schritt_frames": 8,
              "embedding_anzahl": 16, "embedding_dimension": 96},
              "wort": "Küche", "gewichte": [$gewichte], "bias": -1.5e0, "schwelle": 0.8 }
        """.trimIndent()
        val m = EigenesWeckwort.ausJson(text)
        assertEquals("Küche", m.wort)
        assertEquals(-1.5, m.bias, 0.0)
        assertEquals(n, m.gewichte.size)
    }

    @Test fun jsonLehntFehlerhaftesAb() {
        val text = EigenesWeckwort.alsJson(modell())
        for (k in listOf("version", "pipeline", "wort", "gewichte", "bias", "schwelle")) {
            val msg = fehlerText { EigenesWeckwort.ausJson(text.replace("\"$k\":", "\"x$k\":")) }
            assertTrue(msg, msg.contains(k))
        }
        assertTrue(fehlerText { EigenesWeckwort.ausJson(text.replace("\"rate\":16000", "\"rate\":8000")) }.contains("Pipeline"))
        assertTrue(fehlerText { EigenesWeckwort.ausJson(text.replace("\"bias\":-0.25", "\"bias\":NaN")) }.contains("endliche"))
        assertTrue(fehlerText { EigenesWeckwort.ausJson(text.replace("\"bias\":-0.25", "\"bias\":Infinity")) }.contains("endliche"))
        assertTrue(fehlerText { EigenesWeckwort.ausJson(text.replace("\"wort\":\"Computer\"", "\"wort\":\"  ?! \"")) }.contains("Wort"))
        assertTrue(fehlerText { EigenesWeckwort.ausJson(text.replace("\"schwelle\":0.8", "\"schwelle\":1.5")) }.contains("Schwelle"))
        assertTrue(fehlerText { EigenesWeckwort.ausJson("{kaputt") }.isNotEmpty())
        assertTrue(fehlerText { EigenesWeckwort.ausJson(text.replace("\"version\":1", "\"version\":2")) }.contains("Version"))
    }

    @Test fun modellLehntLeeresWortAb() {
        fehlerText { EigenesWeckwortModell("   ", DoubleArray(n), 0.0, 0.8) }
        fehlerText { EigenesWeckwortModell("x", DoubleArray(n - 1), 0.0, 0.8) }
        fehlerText { EigenesWeckwortModell("x", DoubleArray(n) { Double.NaN }, 0.0, 0.8) }
    }

    // Punkt 2: Auswertung
    @Test fun auswertungUndTreffer() {
        val g = DoubleArray(n)
        g[0] = 1.0
        val m = EigenesWeckwortModell("Test", g, 0.0, 0.8)
        val x = DoubleArray(n)
        assertEquals(0.5, EigenesWeckwort.wahrscheinlichkeit(m, x), 1e-12)
        x[0] = 2.0
        val erwartet = 0.5 + 0.5 * Math.tanh(1.0)
        assertEquals(erwartet, EigenesWeckwort.wahrscheinlichkeit(m, x), 1e-12)
        assertTrue(EigenesWeckwort.treffer(0.8, 0.8))
        assertFalse(EigenesWeckwort.treffer(0.79, 0.8))
    }

    // Punkt 3: Training
    @Test fun trainingOrdnetAlleTrainingszeilenRichtigEin() {
        val z = Random(1)
        val pos = wolke(z, 8, 1.5)
        val neg = wolke(z, 16, -1.5)
        val m = EigenesWeckwort.trainiere("Computer", pos, neg)
        assertEquals(0.8, m.schwelle, 0.0)
        assertEquals(n, m.gewichte.size)
        for (x in pos) assertTrue(EigenesWeckwort.wahrscheinlichkeit(m, x) >= 0.5)
        for (x in neg) assertTrue(EigenesWeckwort.wahrscheinlichkeit(m, x) < 0.5)
    }

    @Test fun trainingBrauchtGenugBeispiele() {
        val z = Random(2)
        assertTrue(fehlerText { EigenesWeckwort.trainiere("Wort", wolke(z, 1, 1.0), wolke(z, 3, -1.0)) }.contains("2"))
        assertTrue(fehlerText { EigenesWeckwort.trainiere("Wort", wolke(z, 3, 1.0), emptyList()) }.contains("1"))
        fehlerText { EigenesWeckwort.trainiere("Wort", listOf(DoubleArray(5), DoubleArray(5)), wolke(z, 1, 0.0)) }
    }

    @Test fun ruecktransformationGleichtStandardisierterRechnung() {
        val z = Random(3)
        val pos = wolke(z, 6, 0.8)
        val neg = wolke(z, 10, -0.8)
        val st = EigenesWeckwort.trainiereStandardisiert(pos, neg)
        val m = EigenesWeckwort.trainiere("Computer", pos, neg)
        for (x in pos + neg + wolke(z, 5, 0.0)) {
            var zs = st.b
            for (d in 0 until n) zs += (x[d] - st.mittel[d]) / st.streuung[d] * st.w[d]
            val p = 0.5 + 0.5 * Math.tanh(0.5 * zs)
            assertEquals(p, EigenesWeckwort.wahrscheinlichkeit(m, x), 1e-6)
        }
    }

    // Punkt 4: Aufnahmen
    @Test fun zentriereLaengen() {
        val kurz = ShortArray(1000) { 5 }
        val z = EigenesWeckwort.zentriere(kurz)
        assertEquals(32000, z.size)
        assertEquals(0, z[15499].toInt())
        assertEquals(5, z[15500].toInt())
        assertEquals(5, z[16499].toInt())
        assertEquals(0, z[16500].toInt())
        val lang = ShortArray(40000) { (it / 1000).toShort() }
        val l = EigenesWeckwort.zentriere(lang)
        assertEquals(32000, l.size)
        assertEquals(lang[8000], l[0])
        assertEquals(lang[39999], l[31999])
    }

    @Test fun variantenFuenfStueckOriginalZuerst() {
        val ruf = ShortArray(20000) { (Math.sin(it / 20.0) * 12000).toInt().toShort() }
        val v = EigenesWeckwort.varianten(ruf, Random(42))
        assertEquals(5, v.size)
        for (a in v) assertEquals(32000, a.size)
        assertArrayEquals(EigenesWeckwort.zentriere(ruf), v[0])
        assertFalse(v[1].contentEquals(v[0]))
        // sehr laut: Begrenzung auf den Short-Bereich, keine Überläufe
        val laut = ShortArray(32000) { if (it % 2 == 0) 32767 else -32768 }
        for (a in EigenesWeckwort.varianten(laut, Random(42))) assertEquals(32000, a.size)
        // gleicher Seed, gleiches Ergebnis
        val v2 = EigenesWeckwort.varianten(ruf, Random(42))
        for (i in v.indices) assertArrayEquals(v[i], v2[i])
        fehlerText { EigenesWeckwort.varianten(ShortArray(0), Random(42)) }
    }

    @Test fun hintergrundFensterZahlUndGrenzen() {
        val a = ShortArray(320000) { 1 }
        val f = EigenesWeckwort.hintergrundFenster(a)
        assertEquals(226, f.size)
        assertTrue(f.all { it.size == 32000 })
        assertEquals(101, EigenesWeckwort.hintergrundFenster(ShortArray(160000) { 1 }).size)
        assertTrue(EigenesWeckwort.hintergrundFenster(ShortArray(159999) { 1 }).isEmpty())
        assertTrue(EigenesWeckwort.hintergrundFenster(ShortArray(320000)).isEmpty())
        val b = ShortArray(160000)
        for (i in b.indices) b[i] = i.toShort()
        assertEquals(b[1280 * 3 + 5], EigenesWeckwort.hintergrundFenster(b)[3][5])
    }

    // Stufe 2a: Auswahl "eigen" (feste Wörter bleiben unverändert)
    @Test fun auswahlEigenGiltNurMitPfadUndName() {
        assertEquals(3, WeckwortAuswahl.entries.size)
        assertEquals(EigeneAuswahl.Wahl.Eigen("p/modell.json", "Computer"), EigeneAuswahl.waehle("eigen", "p/modell.json", " Computer "))
        assertEquals(EigeneAuswahl.Wahl.Fest(WeckwortAuswahl.ALEXA), EigeneAuswahl.waehle("eigen", "", "Computer"))
        assertEquals(EigeneAuswahl.Wahl.Fest(WeckwortAuswahl.ALEXA), EigeneAuswahl.waehle("eigen", "p/modell.json", " ?! "))
        assertEquals(EigeneAuswahl.Wahl.Fest(WeckwortAuswahl.HEY_JARVIS), EigeneAuswahl.waehle("hey_jarvis", "p/modell.json", "Computer"))
        assertEquals(EigeneAuswahl.Wahl.Fest(WeckwortAuswahl.ALEXA), EigeneAuswahl.waehle(null, "", ""))
        assertEquals("weckwort_auswahl", WeckwortAuswahl.EINSTELLUNG)
        assertEquals("eigen", EigeneAuswahl.SCHLUESSEL)
    }

    @Test fun eigenerNameFiltertAnredeVornUndHinten() {
        assertEquals("wie spät ist es", EigenerName.ohnePraefix("Computer, wie spät ist es", "Computer"))
        assertEquals("Stopp", EigenerName.ohneAnrede("Stopp Computer", "Computer"))
        assertEquals("stopp", EigenerName.ohneAnrede("computer stopp computer", "Computer"))
        assertEquals("Mein Computer ist kaputt", EigenerName.ohnePraefix("Mein Computer ist kaputt", "Computer"))
        assertEquals("Computerspiele", EigenerName.ohnePraefix("Computerspiele", "Computer"))
        assertEquals("ruf Oma an", EigenerName.ohneAnrede("Hallo Welt, ruf Oma an", "Hallo Welt"))
        assertEquals("Stopp", EigenerName.ohneAnrede("Stopp", "  "))
    }

    @Test fun ablagePfadeNurInnerhalbDerEigenenAblage() {
        val basis = java.nio.file.Files.createTempDirectory("eigen").toFile()
        try {
            val datei = EigenesWeckwortPfade.datei(basis, "abc-123")
            assertEquals("modell.json", datei.name)
            assertEquals("abc-123", datei.parentFile!!.name)
            datei.parentFile!!.mkdirs()
            datei.writeText("{}")
            assertTrue(EigenesWeckwortPfade.istEigenerPfad(basis, datei.path))
            assertFalse(EigenesWeckwortPfade.istEigenerPfad(basis, java.io.File(basis, "abc-123/andere.json").path))
            assertFalse(EigenesWeckwortPfade.istEigenerPfad(basis, java.io.File(basis, "modell.json").path))
            assertFalse(EigenesWeckwortPfade.istEigenerPfad(basis, java.io.File(basis, "abc-123/../abc-123/../modell.json").path))
            assertFalse(EigenesWeckwortPfade.istEigenerPfad(basis, java.io.File(basis.parentFile, "abc-123/modell.json").path))
            assertFalse(EigenesWeckwortPfade.istEigenerPfad(basis, ""))
            assertTrue(EigenesWeckwortPfade.idGueltig("0b1c2d3e-aaaa-bbbb-cccc-dddd0000eeee"))
            assertFalse(EigenesWeckwortPfade.idGueltig(".."))
            assertFalse(EigenesWeckwortPfade.idGueltig("a/b"))
            assertFalse(EigenesWeckwortPfade.idGueltig(""))
            fehlerText { EigenesWeckwortPfade.datei(basis, "../x") }
        } finally {
            basis.deleteRecursively()
        }
    }

    @Test fun klassifizierhilfeRechnetWieDieAuswertungUndKeepsReihenfolge() {
        val g = DoubleArray(n)
        g[96 * 3 + 5] = 2.0
        val m = EigenesWeckwortModell("Computer", g, -1.0, 0.8)
        val k = EigenerKlassifizierer(m)
        assertTrue(k.probe())
        val x = FloatArray(n)
        x[96 * 3 + 5] = 1.5f
        assertEquals(EigenesWeckwort.wahrscheinlichkeit(m, x.map { it.toDouble() }.toDoubleArray()), k.lauf(x, longArrayOf(1, 16, 96))[0].toDouble(), 1e-6)
        val falsch = FloatArray(n)
        falsch[96 * 5 + 3] = 1.5f
        assertEquals(EigenesWeckwort.wahrscheinlichkeit(m, FloatArray(n)), k.lauf(falsch, longArrayOf(1, 16, 96))[0].toDouble(), 1e-6)
        fehlerText { k.lauf(FloatArray(5), longArrayOf(1, 16, 96)) }
    }

    @Test fun weckwortKetteMitEigenerAuswertungLiefertWertNachVorlauf() {
        val m = EigenesWeckwortModell("Computer", DoubleArray(n), 0.0, 0.8)
        val kette = WeckwortKette({ _, _ -> FloatArray(8 * 32) }, { _, _ -> FloatArray(96) { 0.5f } }, EigenerKlassifizierer(m))
        val werte = List(8) { kette.block(ShortArray(WeckwortKette.BLOCK)) }
        for (i in 0 until 5) assertEquals(0f, werte[i], 0f)
        assertEquals(0.5f, werte[5], 1e-6f)
    }

    // Punkt 5: Urteil
    @Test fun urteilStufen() {
        assertEquals("sehr gut", EigenesWeckwort.urteil(9, 0))
        assertEquals("sehr gut", EigenesWeckwort.urteil(10, 0))
        assertEquals("ordentlich", EigenesWeckwort.urteil(9, 1))
        assertEquals("ordentlich", EigenesWeckwort.urteil(7, 0))
        assertEquals("ordentlich", EigenesWeckwort.urteil(8, 1))
        assertEquals("noch unsicher, bitte nachtrainieren", EigenesWeckwort.urteil(6, 0))
        assertEquals("noch unsicher, bitte nachtrainieren", EigenesWeckwort.urteil(10, 2))
    }
}
