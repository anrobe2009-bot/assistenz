package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.Aktion
import com.robertanrob.handyassistent.logik.FesteBefehle
import com.robertanrob.handyassistent.logik.LlmKern
import com.robertanrob.handyassistent.logik.WetterKern
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class FestwerteTest {
    private val quelle = File("src/main").takeIf { it.isDirectory } ?: File("app/src/main")

    @Test fun keinePersoenlichenFestwerteImAppCode() {
        val migration = "java/com/robertanrob/handyassistent/android/FestwerteMigration.kt"
        val kennungen = Regex("""\bcom\.robertanrob\.(?:handyassistent|hausgemacht)\b""")
        val nameOderOrt = Regex("""köln|koeln|robert""", RegexOption.IGNORE_CASE)
        val persoenlicheAngaben = Regex(
            """elbel|wei(?:ß|ss)dorfweg|\b50827\b|entwickler|(?:/home/|/Users/|\\Users\\)\w+|""" +
                """[\w.%+-]+@[\w.-]+\.[a-z]{2,}|(?<!\w)(?:\+\d{1,3}|00\d{1,3}|0)[\d ()/-]{7,}\d\b""",
            RegexOption.IGNORE_CASE
        )
        val dateien = quelle.walkTopDown().filter { it.isFile }.toList()
        assertTrue(dateien.isNotEmpty())
        assertTrue(File(quelle, migration).isFile)
        for (datei in dateien) {
            val pfad = datei.relativeTo(quelle).invariantSeparatorsPath
            val pfadOhnePaket = pfad.removePrefix("java/com/robertanrob/handyassistent/")
            assertFalse(pfad, nameOderOrt.containsMatchIn(pfadOhnePaket))
            assertFalse(pfad, persoenlicheAngaben.containsMatchIn(pfadOhnePaket))
            for ((index, zeile) in datei.readLines().withIndex()) {
                val text = kennungen.replace(zeile, "")
                assertFalse("${pfad}:${index + 1}", persoenlicheAngaben.containsMatchIn(text))
                if (pfad != migration) assertFalse("${pfad}:${index + 1}", nameOderOrt.containsMatchIn(text))
            }
        }
    }

    @Test fun wetterOhneOrtFragtNachUndMerktDieAntwortVorDemAbruf() {
        val aktion = FesteBefehle.erkenne("Wie wird das Wetter?") as Aktion.Wetter
        assertEquals("", WetterKern.ortFuerAnfrage(aktion.ort, ""))
        assertEquals("Für welchen Ort soll ich das Wetter sagen?", WetterKern.ORT_NACHFRAGE)
        val ort = WetterKern.ortAusAntwort("In Berlin.")
        assertEquals("Berlin", WetterKern.ortFuerAnfrage(aktion.ort, ort))

        val code = File(quelle, "java/com/robertanrob/handyassistent/android/Assistent.kt").readText()
        val aufnahme = code.substringAfter("private fun verarbeite(").substringBefore("private fun fuehreAus(")
        assertTrue("ort = WetterKern.ortAusAntwort(text)), ortMerken = true" in aufnahme)
        val wetter = code.substringAfter("private fun wetter(").substringBefore("fun wetterSchliessen(")
        assertTrue("if (ort.isBlank())" in wetter)
        assertTrue("sage(WetterKern.ORT_NACHFRAGE)" in wetter)
        assertTrue("hoerenStarten(" in wetter)
        assertTrue("if (ortMerken)" in wetter.substringBefore("Netz.wetterAbruf("))
        assertTrue("einstellungen.wetterOrt = ort" in wetter.substringBefore("Netz.wetterAbruf("))
    }

    @Test fun leererNameFuegtKeinenPlatzhalterEin() {
        fun system(name: String): String =
            JSONObject(LlmKern.anfrage("Hallo", emptyList(), "heute", false, anrede = name))
                .getJSONArray("messages").getJSONObject(0).getString("content")

        assertEquals("${LlmKern.SYSTEM} Jetzt ist es: heute.", system(""))
        assertEquals(system(""), system(" "))
        assertTrue(system("Anna").contains("den Namen \"Anna\""))
    }

    @Test fun namensbefehlErhaeltGrossschreibungUndUmlaute() {
        assertEquals(Aktion.AnredeSetzen("Anna"), FesteBefehle.erkenne("Nenn mich Anna"))
        assertEquals(Aktion.AnredeSetzen("Änne"), FesteBefehle.erkenne("Alexa, bitte nenne mich Änne."))
    }
}
