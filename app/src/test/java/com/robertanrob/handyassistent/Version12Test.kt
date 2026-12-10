package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.Aktion
import com.robertanrob.handyassistent.logik.FesteBefehle
import com.robertanrob.handyassistent.logik.Gedaechtnis
import com.robertanrob.handyassistent.logik.Lage
import com.robertanrob.handyassistent.logik.LlmKern
import com.robertanrob.handyassistent.logik.Pausenbefehl
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PauseUndMusikTest {
    @Test fun pauseDurchSprache() {
        for (s in listOf("Alexa, Pause", "Pause", "hör auf zuzuhören", "Alexa, hör auf zuzuhören", "hör nicht mehr zu", "pausiere"))
            assertEquals(s, Aktion.Pause, FesteBefehle.erkenne(s))
    }

    @Test fun stoppBleibtStopp() {
        assertEquals(Aktion.Stopp, FesteBefehle.erkenne("hör auf"))
        assertEquals(Aktion.Stopp, FesteBefehle.erkenne("Stopp"))
    }

    @Test fun musikGibtEhrlicheAnsageStattRaten() {
        for (s in listOf("Spiel Musik", "Alexa, spiel mir ein Lied", "mach Musik an", "ich will Musik hören"))
            assertEquals(s, Aktion.Sage(FesteBefehle.MUSIK_ANSAGE), FesteBefehle.erkenne(s))
        assertTrue(FesteBefehle.MUSIK_ANSAGE.contains("Radio"))
    }

    @Test fun radioUndMusikAusBleibenRadio() {
        assertEquals(Aktion.RadioSpielen("radio koeln"), FesteBefehle.erkenne("spiel Radio Köln"))
        assertEquals(Aktion.RadioAus, FesteBefehle.erkenne("mach die Musik aus", Lage(radioLaeuft = true)))
        assertNull(FesteBefehle.musik("wie wird das wetter"))
    }

    @Test fun ankommenderAnrufKannAngenommenWerden() {
        assertEquals(Aktion.Annehmen, FesteBefehle.erkenne("annehmen", Lage(sipKlingelt = true)))
    }
}

class GedaechtnisTest {
    private val heute = "2026-12-09"

    @Test fun merkDirWirdErkannt() {
        val a = FesteBefehle.erkenne("Alexa, merk dir, dass mein Sohn Marc heißt.") as Aktion.Merken
        assertEquals("mein Sohn Marc heißt", a.text)
        assertEquals("person", a.art)
        assertTrue(FesteBefehle.erkenne("Merke dir bitte ich mag keinen Fisch") is Aktion.Merken)
    }

    @Test fun nachschlagenUndVergessenWerdenErkannt() {
        assertEquals(Aktion.Nachschlagen("meinen sohn"), FesteBefehle.erkenne("was weißt du über meinen Sohn"))
        assertEquals(Aktion.GedaechtnisAlles, FesteBefehle.erkenne("Was weißt du über mich?"))
        assertEquals(Aktion.Vergessen(3, ""), FesteBefehle.erkenne("vergiss Nummer 3"))
        assertEquals(Aktion.Vergessen(null, "den fisch"), FesteBefehle.erkenne("vergiss den Fisch"))
        assertNull(FesteBefehle.erkenne("vergiss es"))
    }

    @Test fun merkenErsetztAehnlichesStattDoppelt() {
        var l = Gedaechtnis.merken(emptyList(), "person", "Marc ist der Sohn von Anna", heute)
        assertEquals(Gedaechtnis.Vorgang.NEU, l.vorgang); assertEquals(1, l.nummer)
        l = Gedaechtnis.merken(l.liste, "fakt", "Marc ist der Sohn von Anna", heute)
        assertEquals(Gedaechtnis.Vorgang.VORHANDEN, l.vorgang)
        l = Gedaechtnis.merken(l.liste, "person", "Marc ist der älteste Sohn von Anna", heute)
        assertEquals(Gedaechtnis.Vorgang.ERSETZT, l.vorgang)
        assertEquals(1, l.liste.size)
        assertEquals(Gedaechtnis.Vorgang.LEER, Gedaechtnis.merken(l.liste, "fakt", "  ", heute).vorgang)
    }

    @Test fun suchenKernVergessenBericht() {
        var l = Gedaechtnis.merken(emptyList(), "gesundheit", "Anna ist blind", heute).liste
        l = Gedaechtnis.merken(l, "vorliebe", "Anna mag Radio Musterstadt am Morgen", heute).liste
        assertEquals(1, Gedaechtnis.suchen(l, "Radio").size)
        assertTrue(Gedaechtnis.kerntext(l).contains("Anna ist blind"))
        assertTrue(Gedaechtnis.bericht(l).contains("Nummer 2"))
        val (neu, weg) = Gedaechtnis.loeschen(l, 1)
        assertEquals("Anna ist blind", weg); assertEquals(1, neu.size)
        assertNull(Gedaechtnis.loeschen(neu, 9).second)
        assertEquals("Ich habe noch nichts über dich gespeichert.", Gedaechtnis.bericht(emptyList()))
    }

    @Test fun jsonRundlauf() {
        val l = Gedaechtnis.merken(emptyList(), "ort", "Anna wohnt in Musterstadt", heute).liste
        assertEquals(l, Gedaechtnis.ausJson(Gedaechtnis.zuJson(l)))
        assertEquals(emptyList<Gedaechtnis.Eintrag>(), Gedaechtnis.ausJson("kaputt"))
    }

    @Test fun modellBekommtWissenUndWerkzeuge() {
        val kern = Gedaechtnis.kerntext(Gedaechtnis.merken(emptyList(), "gesundheit", "Anna ist blind", heute).liste)
        val o = JSONObject(LlmKern.anfrage("Hallo", emptyList(), "heute", false, kern))
        assertTrue(o.getJSONArray("messages").getJSONObject(0).getString("content").contains("Anna ist blind"))
        val namen = LlmKern.werkzeuge(false).let { a -> (0 until a.length()).map { a.getJSONObject(it).getJSONObject("function").getString("name") } }
        assertTrue("merken" in namen && "nachschlagen" in namen)
        assertEquals(Aktion.Merken("Anna mag Tee", "vorliebe"), LlmKern.zuAktion("merken", JSONObject().put("text", "Anna mag Tee").put("art", "vorliebe")))
        assertNull(LlmKern.zuAktion("merken", JSONObject().put("text", " ")))
        assertEquals(Aktion.Nachschlagen("Sohn"), LlmKern.zuAktion("nachschlagen", JSONObject().put("begriff", "Sohn")))
    }
}

class ZeitPauseTest {
    private fun e(s: String) = FesteBefehle.erkenne(s)

    @Test fun pauseMitDauer() {
        assertEquals(Aktion.PauseFuer(600), e("Alexa, Pause 10 Minuten"))
        assertEquals(Aktion.PauseFuer(1800), e("Pause für eine halbe Stunde"))
        assertEquals(Aktion.PauseFuer(3600), e("mach eine Pause für eine Stunde"))
        assertEquals(Aktion.PauseFuer(900), e("pausiere eine Viertelstunde"))
        assertEquals(Aktion.PauseFuer(600), e("hör für 10 Minuten nicht zu"))
    }

    @Test fun pauseUndDauerInBeliebigerReihenfolge() {
        for (s in listOf("20 Minuten Pause", "Alexa, 20 Minuten Pause", "mach mal 20 Minuten Pause", "mach 20 Minuten Pause",
            "Pause für 20 Minuten", "Pause 20 Minuten", "zwanzig Minuten Pause", "ich brauche 20 Minuten Pause", "kannst du bitte 20 Minuten Pause machen"))
            assertEquals(s, Aktion.PauseFuer(1200), e(s))
        assertEquals(Aktion.PauseFuer(3600), e("eine Stunde Pause"))
        assertEquals(Aktion.PauseFuer(1800), e("mach eine halbe Stunde Pause"))
        assertEquals(Aktion.PauseBis(7, 0), e("bis 7 Uhr Pause"))
        assertEquals(Aktion.PauseBis(7, 0), e("Pause bis 7 Uhr"))
        assertEquals("Ich höre 20 Minuten nicht zu.", Pausenbefehl.ansageFuer(1200))
    }

    @Test fun pauseWortImFliesstextIstKeinBefehl() {
        for (s in listOf("Pausenbrot 20 Minuten", "das Pausenbrot in 20 Minuten", "ich habe in der Pause 20 Minuten gegessen",
            "die Pause dauert 20 Minuten", "wann ist die Pause vorbei", "Pause ich weiß nicht", "Pause bis morgen früh 27 Uhr",
            "was ist eine Pause im Fußball nach 20 Minuten und dann noch einmal"))
            assertNull(s, Pausenbefehl.erkenne(com.robertanrob.handyassistent.logik.Sprache.norm(s)))
    }

    @Test fun pauseBisUhrzeit() {
        assertEquals(Aktion.PauseBis(9, 0), e("Pause bis 9 Uhr"))
        assertEquals(Aktion.PauseBis(9, 30), e("Pause bis halb zehn"))
        assertEquals(Aktion.PauseBis(9, 0), e("Alexa, Pause bis neun"))
    }

    @Test fun pauseBisMorgenFrueh() {
        val siebenMorgen = Aktion.PauseBis(7, 0, morgen = true)
        assertEquals(siebenMorgen, e("Pause bis morgen früh sieben Uhr"))
        assertEquals(siebenMorgen, e("Pause bis morgen früh 7 Uhr"))
        assertEquals(siebenMorgen, e("Pause bis morgen früh"))
        assertEquals(Aktion.PauseBis(7, 15, morgen = true), e("Pause bis morgen früh um 7 Uhr 15"))
        assertNull(e("Pause bis morgen früh 27 Uhr"))
        assertEquals("Ich höre bis morgen früh 7 Uhr nicht zu.", Pausenbefehl.ansageBis(7, 0, morgen = true))
    }

    @Test fun pauseEndeAnDerMitternachtsgrenze() {
        val zone = java.time.ZoneId.of("Europe/Berlin")
        fun ms(zeit: String) = java.time.LocalDateTime.parse(zeit).atZone(zone).toInstant().toEpochMilli()
        val neun = e("Pause bis 9 Uhr") as Aktion.PauseBis
        val vorMitternacht = ms("2026-12-09T23:59:59")
        val nachMitternacht = ms("2026-12-10T00:00:01")
        val neunAmZehnten = ms("2026-12-10T09:00:00")
        assertEquals(neunAmZehnten, Pausenbefehl.ende(neun, vorMitternacht, zone))
        assertEquals(neunAmZehnten, Pausenbefehl.ende(neun, nachMitternacht, zone))
        assertEquals(ms("2026-12-11T09:00:00"), Pausenbefehl.ende(neun, neunAmZehnten, zone))
        val morgen = e("Pause bis morgen früh") as Aktion.PauseBis
        assertEquals(ms("2026-12-10T07:00:00"), Pausenbefehl.ende(morgen, vorMitternacht, zone))
        assertEquals(ms("2026-12-11T07:00:00"), Pausenbefehl.ende(morgen, nachMitternacht, zone))
        assertFalse(Pausenbefehl.abgelaufen(neunAmZehnten, neunAmZehnten - 1))
        assertTrue(Pausenbefehl.abgelaufen(neunAmZehnten, neunAmZehnten))
        assertFalse(Pausenbefehl.abgelaufen(0L, neunAmZehnten))
    }

    @Test fun pauseOhneZeitBleibtOffen() {
        assertEquals(Aktion.Pause, e("Pause"))
        assertEquals(Aktion.Pause, e("Alexa, Pause bitte"))
        assertNull(e("Pause ich weiß nicht"))
    }

    @Test fun hoechstDauerUndAnsagen() {
        assertEquals(Aktion.PauseFuer(12L * 3600), e("Pause 30 Stunden"))
        assertEquals("Ich höre 10 Minuten nicht zu.", Pausenbefehl.ansageFuer(600))
        assertEquals("Ich höre bis 9 Uhr nicht zu.", Pausenbefehl.ansageBis(9, 0))
        assertEquals("Ich höre wieder zu.", Pausenbefehl.ANSAGE_WIEDER)
    }

    @Test fun restzeit() {
        val r = Pausenbefehl::rest
        assertEquals("noch 9 Minuten", r(9 * 60_000L, 0))
        assertEquals("noch 10 Minuten", r(9 * 60_000L + 30_000, 0))
        assertEquals("noch 10 Minuten", r(600_000, 0))
        assertEquals("noch weniger als eine Minute", r(20_000, 0))
        assertEquals("gleich", r(1000, 5000))
        assertEquals("noch 1 Stunde 5 Minuten", r(65 * 60_000L, 0))
    }
}


class PausenSperreTest {
    @Test fun alteEreignisseDuerfenWederAufnahmeNochAntwortStarten() {
        val gradleModul = java.io.File("src/main/java/com/robertanrob/handyassistent/android/Assistent.kt")
        val quelle = (if (gradleModul.isFile) gradleModul else java.io.File("app", gradleModul.path)).readText()
        for (eingang in listOf(
            "weckwortTreffer", "sprechKachel", "zuhoerenKnopf", "hoerenStarten", "startHoeren",
            "fertig", "fehler", "verarbeite", "sage", "klingelSpracheStarten", "einrichtungZuhoeren"
        )) {
            val ersteAnweisung = quelle.substringAfter("fun $eingang(", "").substringAfter("{", "").trimStart()
            assertTrue(eingang, ersteAnweisung.startsWith("if (pausiert") || ersteAnweisung.startsWith("if (!dienstAktiv || pausiert)"))
        }
        val pause = quelle.substringAfter("fun pauseSetzen(").substringBefore("fun meldungTitel(")
        for (stopp in listOf("weck.stopp()", "hoerer?.abbrechen()", "einrichtungAufnahmeBeenden()", "klingelHoerer?.abbrechen()")) {
            assertTrue(stopp, stopp in pause)
        }
        assertTrue("Die Pause hat Vorrang vor der Welle", "if (pausiert) Rahmenphase.RUHE" in quelle)
    }
}
