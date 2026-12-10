package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class LlmKernTest {
    private fun antwort(msg: String) = """{"choices":[{"message":$msg}]}"""

    @Test fun werkzeugaufrufWirdZurAktion() {
        val j = antwort("""{"content":null,"tool_calls":[{"function":{"name":"timer_stellen","arguments":"{\"sekunden\":600,\"name\":\"Nudeln\"}"}}]}""")
        val a = LlmKern.lies(j)!!
        assertEquals(listOf<Aktion>(Aktion.TimerStellen(600, "Nudeln")), a.aktionen)
        assertEquals("", a.text)
    }

    @Test fun radioUndWeckerUndWetter() {
        fun a(n: String, o: JSONObject) = LlmKern.zuAktion(n, o)
        assertEquals(Aktion.RadioSpielen("radio koeln"), a("radio_spielen", JSONObject().put("sender", "Radio Köln")))
        assertEquals(Aktion.WeckerStellen(6, 45), a("wecker_stellen", JSONObject().put("stunde", 6).put("minute", 45)))
        assertNull(a("wecker_stellen", JSONObject().put("stunde", 25).put("minute", 0)))
        assertEquals(Aktion.Wetter("Berlin", true), a("wetter", JSONObject().put("ort", "Berlin").put("tag", "morgen")))
        assertEquals(Aktion.RadioAus, a("radio_stoppen", JSONObject()))
        assertNull(a("unbekannt", JSONObject()))
        assertNull(a("timer_stellen", JSONObject().put("sekunden", 0)))
    }

    @Test fun freierTextOhneWerkzeug() {
        val a = LlmKern.lies(antwort("""{"content":"Das war Konrad Adenauer, der erste Bundeskanzler."}"""))!!
        assertTrue(a.aktionen.isEmpty())
        assertTrue(a.text.startsWith("Das war"))
    }

    @Test fun kaputteAntwortIstNull() {
        assertNull(LlmKern.lies("kein json"))
        assertNull(LlmKern.lies("""{"choices":[]}"""))
        // Argumente kaputt: Aufruf wird ignoriert, nichts stuerzt ab
        val a = LlmKern.lies(antwort("""{"content":"","tool_calls":[{"function":{"name":"radio_spielen","arguments":"{kaputt"}}]}"""))!!
        assertTrue(a.aktionen.isEmpty())
    }

    @Test fun anfrageEnthaeltWerkzeugeUndGrenze() {
        val o = JSONObject(LlmKern.anfrage("Hallo", listOf(LlmKern.Zug("user", "a"), LlmKern.Zug("assistant", "b")), "Dienstag 8. Dezember, 16 Uhr", true))
        assertEquals(200, o.getInt("max_tokens"))
        assertEquals("mistralai/mistral-small-2603", o.getString("model"))
        val namen = (0 until o.getJSONArray("tools").length()).map { o.getJSONArray("tools").getJSONObject(it).getJSONObject("function").getString("name") }
        for (n in listOf("anrufen", "radio_spielen", "radio_stoppen", "timer_stellen", "timer_stoppen", "wecker_stellen", "wecker_aus", "uhrzeit_datum", "wetter")) assertTrue(n, n in namen)
        assertEquals(4, o.getJSONArray("messages").length())
        assertEquals("Hallo", o.getJSONArray("messages").getJSONObject(3).getString("content"))
    }

    @Test fun tabletOhneTelefonBekommtKeinenAnrufWerkzeug() {
        val a = LlmKern.werkzeuge(false)
        val namen = (0 until a.length()).map { a.getJSONObject(it).getJSONObject("function").getString("name") }
        assertFalse("anrufen" in namen)
    }

    @Test fun verlaufVergisstNachFrist() {
        val v = Verlauf()
        v.merke("frage", "antwort", 1_000)
        assertEquals(2, v.frisch(2_000).size)
        assertTrue(v.frisch(1_000 + LlmKern.VERLAUF_FRIST_MS + 1).isEmpty())
    }
}

class WeckwortTest {
    @Test fun dreiBloeckeInFolgeDannSperre() {
        val e = WeckwortEntscheider(0.5f)
        assertFalse(e.pruefe(0.9f, 0, false)); assertFalse(e.pruefe(0.9f, 80, false))
        assertTrue(e.pruefe(0.9f, 160, false))
        assertFalse(e.pruefe(0.9f, 240, false)); assertFalse(e.pruefe(0.9f, 320, false)); assertFalse(e.pruefe(0.9f, 400, false))   // Sperre 2 s
        assertFalse(e.pruefe(0.9f, 2000, false)); assertFalse(e.pruefe(0.9f, 2100, false)); assertTrue(e.pruefe(0.9f, 2200, false))
    }

    @Test fun zweiBloeckeReichenNichtMehrAber3LoesenAus() {
        assertEquals(3, WeckwortEntscheider.ENTPRELLUNG)
        val zwei = WeckwortEntscheider(0.5f)
        assertFalse(zwei.pruefe(0.9f, 0, false)); assertFalse(zwei.pruefe(0.9f, 80, false))
        assertFalse(zwei.pruefe(0.1f, 160, false))   // die Folge reisst ab, danach beginnt sie von vorn
        assertFalse(zwei.pruefe(0.9f, 240, false)); assertFalse(zwei.pruefe(0.9f, 320, false))
        val drei = WeckwortEntscheider(0.5f)
        assertFalse(drei.pruefe(0.9f, 0, false)); assertFalse(drei.pruefe(0.9f, 80, false)); assertTrue(drei.pruefe(0.9f, 160, false))
    }

    @Test fun untergrenzeHebtDieSchwelleNurAn() {
        val e = WeckwortEntscheider(0.5f)
        assertEquals(0.5f, e.schwelle(false), 0.001f)
        e.untergrenze = 0.8f   // eigenes Weckwort: Schwelle aus der modell.json
        assertEquals(0.8f, e.schwelle(false), 0.001f)
        assertEquals(0.8f, e.schwelle(true), 0.001f)
        for (t in 0 until 3) assertFalse(e.pruefe(0.7f, t * 80L, false))   // ueber der Empfindlichkeit, unter der Modellschwelle
        assertFalse(e.pruefe(0.79f, 240, false))
        e.zuruecksetzen()
        assertFalse(e.pruefe(0.85f, 3000, false)); assertFalse(e.pruefe(0.85f, 3080, false)); assertTrue(e.pruefe(0.85f, 3160, false))
        // Eine hoehere Empfindlichkeitsschwelle gilt weiter, die Untergrenze senkt nie.
        e.ruhe = WeckwortEntscheider.begrenze(0.9f)
        assertEquals(0.9f, e.schwelle(false), 0.001f)
        // Ohne Untergrenze gilt wieder die Empfindlichkeit.
        e.untergrenze = 0f; e.ruhe = 0.5f
        assertEquals(0.5f, e.schwelle(false), 0.001f)
    }

    @Test fun einzelnerAusreisserLoestNichtAus() {
        val e = WeckwortEntscheider(0.5f)
        assertFalse(e.pruefe(0.9f, 0, false)); assertFalse(e.pruefe(0.1f, 80, false)); assertFalse(e.pruefe(0.9f, 160, false))
    }

    @Test fun assistentSetztFuerDasEigeneWortDieModellschwelleAlsBoden() {
        val modul = java.io.File("src/main/java/com/robertanrob/handyassistent/android/Assistent.kt")
        val quelle = (if (modul.isFile) modul else java.io.File("app", modul.path)).readText()
        val fortsetzen = quelle.substringAfter("private fun weckwortFortsetzen()").substringBefore("private fun modellDateienDa()")
        assertTrue(fortsetzen.contains("entscheider.untergrenze = eigen.schwelle.toFloat()"))
        assertTrue(fortsetzen.contains("if (!eigenAktiv) entscheider.untergrenze = 0f"))
    }

    @Test fun schwelleBeimSprechenIstNiedriger() {
        val e = WeckwortEntscheider(0.5f)
        assertEquals(0.45f, e.schwelle(true), 0.001f)   // Abzug 0,05 statt bisher 0,15
        assertFalse(e.pruefe(0.4f, 0, false)); assertFalse(e.pruefe(0.4f, 80, false)); assertFalse(e.pruefe(0.4f, 160, false))
        assertFalse(e.pruefe(0.4f, 3000, true)); assertFalse(e.pruefe(0.4f, 3080, true)); assertFalse(e.pruefe(0.4f, 3160, true))   // 0,4 liegt unter 0,45
        assertFalse(e.pruefe(0.47f, 6000, true)); assertFalse(e.pruefe(0.47f, 6080, true)); assertTrue(e.pruefe(0.47f, 6160, true))
        assertEquals(0.25f, WeckwortEntscheider.sprechSchwelle(0.30f), 0.001f)
        assertEquals(0.20f, WeckwortEntscheider.sprechSchwelle(0.22f), 0.001f)
        assertEquals(WeckwortEntscheider.MIN, WeckwortEntscheider.begrenze(0.0f), 0.001f)
        assertEquals(50, WeckwortEntscheider.prozent(0.5f))
    }

    private class Zaehler(val aus: Int, val wert: Float = 0.9f) : OnnxRechner {
        var aufrufe = 0; var letzteForm = longArrayOf()
        override fun lauf(eingabe: FloatArray, form: LongArray): FloatArray { aufrufe++; letzteForm = form; return FloatArray(aus) { wert } }
    }

    @Test fun ketteLiefertErstNachDemVorlaufWerte() {
        val mel = Zaehler(8 * 32, 0f); val emb = Zaehler(96); val w = Zaehler(1, 0.8f)
        val k = WeckwortKette(mel, emb, w)
        val block = ShortArray(1280)
        val werte = (1..8).map { k.block(block) }
        assertEquals(listOf(0f, 0f, 0f, 0f, 0f), werte.take(5))
        assertEquals(0.8f, werte[5], 0.0001f)
        assertEquals(8, mel.aufrufe)
        assertArrayEquals(longArrayOf(1, 16, 96), w.letzteForm)
        assertArrayEquals(longArrayOf(1, 76, 32, 1), emb.letzteForm)
        assertArrayEquals(longArrayOf(1, 1760), mel.letzteForm)
    }
}

class RadioKernTest {
    private val json = """[
      {"name":"Radio Köln","url_resolved":"https://stream.example/koeln","lastcheckok":1,"countrycode":"DE","votes":900,"bitrate":128},
      {"name":"Radio Köln Oldies","url_resolved":"https://stream.example/oldies","lastcheckok":1,"countrycode":"DE","votes":2000,"bitrate":128},
      {"name":"Radio Köln kaputt","url_resolved":"https://stream.example/kaputt","lastcheckok":0,"countrycode":"DE","votes":9000,"bitrate":128},
      {"name":"Cologne FM","url_resolved":"ftp://x","lastcheckok":1,"countrycode":"DE","votes":9999,"bitrate":128}]"""

    @Test fun gleicherNameSchlaegtMehrStimmen() {
        val s = RadioKern.waehle("radio koeln", json)!!
        assertEquals("Radio Köln", s.name)
        assertEquals("https://stream.example/koeln", s.url)
    }

    @Test fun nichtsBrauchbaresGibtNull() {
        assertNull(RadioKern.waehle("antenne bayern", json))
        assertNull(RadioKern.waehle("x", "kein json"))
    }

    @Test fun lieblingeUndSpeicher() {
        val l = RadioKern.lieblingeLesen("Radio Köln.\nWDR 2|https://wdr/2\n\n")
        assertEquals(2, l.size)
        assertEquals("Radio Köln", l[0].name)
        assertEquals("radio koeln", Sprache.norm(RadioKern.lieblingFinden("Radio Köln", l)!!.name))
        assertEquals("https://wdr/2", RadioKern.lieblingFinden("wdr 2", l)!!.url)
        assertEquals(l, RadioKern.lieblingeLesen(RadioKern.lieblingeSchreiben(l)))
        val c = RadioKern.cacheMit(null, "Radio Köln", RadioKern.Sender("Radio Köln", "https://a"))
        assertEquals("https://a", RadioKern.cacheLesen(c)["radio koeln"]!!.url)
        assertTrue(RadioKern.cacheLesen(RadioKern.cacheOhne(c, "radio köln")).isEmpty())
    }

    @Test fun suchvariantenMitUmlaut() {
        assertEquals(listOf("radio koeln", "radio köln"), RadioKern.varianten("radio koeln"))
    }
}

class DienstlogikTest {
    @Test fun duckungHaeltBisDerLetzteGrundWeg() {
        val d = Duckung(1f, 0.2f)
        assertEquals(1f, d.pegel(), 0f)
        assertEquals(0.2f, d.halte("hoert"), 0f)
        assertEquals(0.2f, d.halte("spricht"), 0f)
        assertEquals(0.2f, d.loese("hoert"), 0f)
        assertEquals(1f, d.loese("spricht"), 0f)
        d.halte("denkt"); assertEquals(1f, d.alleLoesen(), 0f)
    }

    @Test fun gespraechEndetBeiTschuess() {
        val g = Gespraechsmodus()
        g.start(0)
        assertFalse(g.satz("erzähl mir was über Mond", 1000))
        assertTrue(g.satz("Tschüss", 2000))
        assertFalse(g.aktiv)
        assertTrue(Gespraechsmodus.istEnde("Ok, tschüss Alexa"))
        assertTrue(Gespraechsmodus.istEnde("Gespräch beenden"))
        assertFalse(Gespraechsmodus.istEnde("Wie spät ist es"))
    }

    @Test fun gespraechEndetNach60SekundenStille() {
        val g = Gespraechsmodus()
        g.start(0)
        assertFalse(g.abgelaufen(59_999)); assertEquals(1L, g.restMs(59_999))
        g.aktivitaet(30_000)
        assertFalse(g.abgelaufen(89_999)); assertTrue(g.abgelaufen(90_000))
        g.beenden(); assertFalse(g.abgelaufen(1_000_000))
    }

    @Test fun wecklisteRundlaufUndFaellig() {
        var l = Weckliste()
        val (l1, t) = l.mit(Weckeintrag.Art.TIMER, 1000, "Nudeln|x")
        val (l2, w) = l1.mit(Weckeintrag.Art.WECKER, 5000)
        l = Weckliste.ausText(l2.alsText())
        assertEquals(2, l.alle().size)
        assertEquals("Nudeln x", l.finde(t.id)!!.name)
        assertEquals(listOf(t.id), l.faellig(2000).map { it.id })
        assertEquals(listOf(w.id), l.ohneArt(Weckeintrag.Art.TIMER).alle().map { it.id })
        assertTrue(l.ohne(t.id).ohne(w.id).alle().isEmpty())
        assertTrue(Weckliste.ausText("muell\n1|X|1|a").alle().isEmpty())
    }

    private val wetterJson = """{"current":{"temperature_2m":8.4,"apparent_temperature":5.0,"weather_code":3,"relative_humidity_2m":80,"wind_speed_10m":10},
      "daily":{"time":["2026-12-08","2026-12-09"],"temperature_2m_min":[5.2,3.0],"temperature_2m_max":[10.1,7.4],"precipitation_probability_max":[60,10],"weather_code":[61,2]}}"""

    @Test fun wetterTageUndSaetzeWieAmPc() {
        val t = WetterKern.tageLesen(wetterJson)
        assertEquals(2, t.size)
        assertEquals("Dienstag", t[0].tag)
        assertEquals(8, t[0].aktuell)
        assertEquals("bedeckt", t[0].lage)           // Lage von jetzt statt Tagesmittel
        assertEquals("teilweise bewölkt", t[1].lage)
        assertEquals("Im Moment sind es 8 Grad.", WetterKern.temperaturAntwort(t[0]))
        assertEquals("Im Moment sind es 8 Grad. Nimm den Schirm mit, 60 Prozent Regenwahrscheinlichkeit.", WetterKern.kurzAntwort(t[0]))
        assertEquals("Mittwoch wird es in Musterstadt teilweise bewölkt, zwischen 3 und 7 Grad.", WetterKern.morgenAntwort("Musterstadt", t))
        assertTrue(WetterKern.tageLesen("kein json").isEmpty())
        assertEquals("Ich habe keine Wetterdaten bekommen.", WetterKern.kurzAntwort(null))
    }

    @Test fun kurzAntwortNenntDenHoechstwertErstAbDreiGradUnterschied() {
        val t = WetterKern.Tag("2026-12-08", "Dienstag", "Di", 14, 5, 0, "klar", 0, aktuell = 8)
        assertEquals("Im Moment sind es 8 Grad, bis 14 Grad werden es heute noch. Regen ist heute kein Thema.", WetterKern.kurzAntwort(t))
    }

    @Test fun ortssucheWieAmPc() {
        val j = """{"results":[{"name":"Koelnoah","latitude":1.0,"longitude":2.0},{"name":"Hamburg","latitude":53.5,"longitude":10.0}]}"""
        assertEquals(WetterKern.Stelle("Hamburg", 53.5, 10.0), WetterKern.ortLesen(j, "Hamburg"))
        // Ein fremder Ort behaelt seinen eigenen Namen und wird nie als Koeln vorgelesen
        assertEquals("Koelnoah", WetterKern.ortLesen(j, "Köln")!!.name)
        assertNull(WetterKern.ortLesen("{}", "x"))
    }
}

class ProtokollSchutzTest {
    @Test fun keinGespraechstextImProtokollCode() {
        // Jeder Aufruf von Protokollierer.ereignis/fehler im Quelltext darf nur feste Namen und Zahlen enthalten, nie Texte zusammensetzen.
        val wurzel = java.io.File("src/main/java/com/robertanrob/handyassistent")
        val dateien = wurzel.walkTopDown().filter { it.extension == "kt" }.toList()
        assertTrue(dateien.size > 10)
        for (f in dateien) f.readLines().forEachIndexed { i, z ->
            if (z.contains("Protokollierer.ereignis(") || z.contains("Protokollierer.fehler(")) {
                assertFalse("${f.name}:${i + 1} setzt Text im Protokoll zusammen", z.contains("\$") || z.contains("\" +") || z.contains("+ \""))
                assertFalse("${f.name}:${i + 1} protokolliert eine Variable namens text/satz/nummer", Regex("""\((?:text|satz|nummer|antwort|name)\b""").containsMatchIn(z.substringAfter("Protokollierer.")))
            }
        }
    }
}
