package com.robertanrob.handyassistent

import android.content.SharedPreferences
import com.robertanrob.handyassistent.android.FestwerteMigration
import com.robertanrob.handyassistent.android.EinstellungsAblage
import com.robertanrob.handyassistent.logik.*
import java.lang.reflect.Proxy
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class AuflegenUndQuelleTest {
    @Test fun auflegenPerSprache() {
        for (s in listOf("Auflegen", "leg auf", "Alexa leg bitte auf", "Anruf beenden", "beende das Telefonat", "häng auf"))
            assertEquals(s, Aktion.Auflegen, FesteBefehle.erkenne(s))
    }

    @Test fun anrufenBleibtAnrufen() {
        assertEquals(Aktion.Anrufen("ruf Andi an"), FesteBefehle.erkenne("ruf Andi an"))
    }

    @Test fun quelleNurAufNachfrage() {
        assertEquals(Aktion.Quelle, FesteBefehle.erkenne("welche Quelle"))
        assertEquals(Aktion.Quelle, FesteBefehle.erkenne("woher weißt du das"))
        assertNull(FesteBefehle.erkenne("wer wird Meister"))
    }

    @Test fun lautstaerkeUndRadioAusBleibenFest() {
        assertEquals(Aktion.Leiser, FesteBefehle.erkenne("leiser"))
        assertEquals(Aktion.Lauter, FesteBefehle.erkenne("Radio lauter"))
        assertEquals(Aktion.RadioAus, FesteBefehle.erkenne("Radio aus"))
        assertEquals(Aktion.RadioSpielen("radio koeln"), FesteBefehle.erkenne("spiel Radio Köln"))
    }
}

class WebsucheTest {
    private val antwort = """{"choices":[{"message":{"content":"Der FC gewann 2 zu 1.","annotations":[
        {"type":"url_citation","url_citation":{"url":"https://www.kicker.de/artikel/1","title":"Spielbericht"}},
        {"type":"url_citation","url_citation":{"url":"https://www.kicker.de/artikel/2","title":"Zweiter"}},
        {"type":"url_citation","url_citation":{"url":"https://sportschau.de/x?a=1","title":"Sportschau"}}]}}]}"""

    @Test fun suchanfrageWieAmPc() {
        val o = JSONObject(LlmKern.suchAnfrage("Wie hat der FC gespielt?", "Dienstag, 12 Uhr"))
        assertEquals("google/gemini-3.1-flash-lite", o.getString("model"))
        val suche = o.getJSONArray("plugins").getJSONObject(0)
        assertEquals("web", suche.getString("id"))
        assertEquals("native", suche.getString("engine"))
        assertFalse(o.has("tools"))
        val text = o.getJSONArray("messages").getJSONObject(0).getString("content")
        assertTrue(text.startsWith("Jetzt ist es: Dienstag, 12 Uhr"))
        assertTrue(text.contains("Wie hat der FC gespielt?"))
        assertTrue(text.contains("Eine erfundene Telefonnummer ist schlimmer als keine"))
        assertTrue(text.contains("Trainingswissen"))
    }

    @Test fun nachrichtenFrageBekommtMeldungenVonHeute() {
        assertTrue(LlmKern.istNachrichten("die neuesten Nachrichten von heute"))
        assertTrue(LlmKern.istNachrichten("Was gibt es Neues?"))
        assertFalse(LlmKern.istNachrichten("Wie hat der FC gespielt?"))
        val t = JSONObject(LlmKern.suchAnfrage("die neuesten Nachrichten von heute", "Mittwoch, 9. Dezember 2026")).getJSONArray("messages").getJSONObject(0).getString("content")
        assertTrue(t.contains("drei bis fuenf wichtigsten Meldungen"))
        assertTrue(t.contains("9. Dezember 2026"))
        assertFalse(JSONObject(LlmKern.suchAnfrage("Wie hat der FC gespielt?", "x")).getJSONArray("messages").getJSONObject(0).getString("content").contains("Nachrichtenfrage"))
        val o = JSONObject(LlmKern.suchAnfrage("Nachrichten", "x", modell = LlmKern.MODELL_SUCHE_AUSWEG))
        assertEquals("google/gemini-3.7-flash", o.getString("model"))
    }

    @Test fun suchwerkzeugGehtAnDasModell() {
        val a = LlmKern.werkzeuge(true)
        val namen = (0 until a.length()).map { a.getJSONObject(it).getJSONObject("function").getString("name") }
        assertTrue("im_netz_suchen" in namen)
        assertEquals(Aktion.Suche("Wer führt die Bundesliga an?"), LlmKern.zuAktion("im_netz_suchen", JSONObject().put("frage", "Wer führt die Bundesliga an?")))
        assertNull(LlmKern.zuAktion("im_netz_suchen", JSONObject().put("frage", "  ")))
    }

    @Test fun quellenWerdenGelesenOhneDoppelte() {
        val a = LlmKern.lies(antwort)!!
        assertEquals("Der FC gewann 2 zu 1.", a.text)
        assertEquals(3, a.quellen.size)
    }

    @Test fun quelleWirdNurAlsSeitennameGesagt() {
        val s = LlmKern.quelleSagen(LlmKern.lies(antwort)!!.quellen)
        assertEquals("Die Quellen sind kicker.de und sportschau.de.", s)
        assertFalse(s.contains("http"))
        assertEquals("Dazu habe ich keine Quelle.", LlmKern.quelleSagen(emptyList()))
        assertEquals("Die Quelle ist tagesschau.de.", LlmKern.quelleSagen(listOf(LlmKern.Quelle("t", "https://www.tagesschau.de/a"))))
    }

    @Test fun antwortOhneQuellenIstLeer() {
        assertTrue(LlmKern.lies("""{"choices":[{"message":{"content":"Hallo"}}]}""")!!.quellen.isEmpty())
    }
}

class AnrufansageTest {
    private val k = listOf(Kontakt("Max Beispiel", listOf("0000 1234567")), Kontakt("Oma", listOf("+49 000 998877")))

    @Test fun nameAusKontaktenAuchMitLandesvorwahl() {
        assertEquals("Anruf von Max Beispiel.", Anrufansage.text("+4900001234567", k))
        assertEquals("Anruf von Oma.", Anrufansage.text("0000998877", k))
        assertEquals("Anruf von Oma.", Anrufansage.text("00490009988 77".replace(" ", ""), k))
    }

    @Test fun unbekanntUndOhneNummer() {
        assertEquals("Anruf von einer unbekannten Nummer.", Anrufansage.text("0000 5555555", k))
        assertEquals("Es ruft jemand an.", Anrufansage.text(null, k))
        assertEquals("Es ruft jemand an.", Anrufansage.text("", k))
    }

    @Test fun kurzeNummernPassenNichtZufaellig() {
        assertFalse(Anrufansage.gleich("112", "0112"))
        assertNull(Anrufansage.name("12", listOf(Kontakt("X", listOf("12")))))
    }

    @Test fun zustandAnsageEinmalProAnruf() {
        val z = AnrufZustand()
        assertTrue(z.ereignis("RINGING", null))
        assertFalse(z.ereignis("RINGING", "0000 1234567"))   // zweites Signal mit Nummer: kein neuer Anruf
        assertEquals("0000 1234567", z.nummer)
        assertTrue(z.aktiv)
        assertTrue(z.ansageFaellig())
        assertFalse(z.ansageFaellig())
        z.ereignis("OFFHOOK", null)
        assertFalse(z.klingelt); assertTrue(z.imGespraech); assertTrue(z.aktiv)
        z.ereignis("IDLE", null)
        assertFalse(z.aktiv)
        assertTrue(z.ereignis("RINGING", null))              // naechster Anruf ist wieder neu
        assertTrue(z.ansageFaellig())
    }

    @Test fun verpassterAnrufWirdNichtMehrAngesagt() {
        val z = AnrufZustand()
        z.ereignis("RINGING", null)
        z.ereignis("IDLE", null)
        assertFalse(z.ansageFaellig())
    }
}

class RechteGrundpaketTest {
    @Test fun anrufRechtNurAufDemHandy() {
        assertTrue(Recht.ANRUFE in Faehigkeiten.rechte(true))
        assertFalse(Recht.ANRUFE in Faehigkeiten.rechte(false))
        assertFalse(Faehigkeiten.darfAnfragen(Recht.ANRUFE, false))
    }
}

class HintergrundEinrichtungTest {
    private class Attrappe {
        private val werte = mutableMapOf<String, Any>()
        private fun <T> proxy(typ: Class<T>, methode: (Any, String, Array<out Any>) -> Any?): T =
            typ.cast(Proxy.newProxyInstance(typ.classLoader, arrayOf(typ)) { selbst, aufruf, args ->
                methode(selbst, aufruf.name, args ?: emptyArray())
            })!!

        private fun editor(): SharedPreferences.Editor {
            val aenderungen = mutableMapOf<String, Any?>()
            return proxy(SharedPreferences.Editor::class.java) { selbst, name, args ->
                when (name) {
                    "putBoolean", "putInt", "putLong", "putString" -> {
                        aenderungen[args[0] as String] = args[1]
                        selbst
                    }
                    "remove" -> {
                        aenderungen[args[0] as String] = null
                        selbst
                    }
                    "apply", "commit" -> {
                        for ((schluessel, wert) in aenderungen) {
                            if (wert == null) werte.remove(schluessel) else werte[schluessel] = wert
                        }
                        aenderungen.clear()
                        if (name == "commit") true else null
                    }
                    else -> error(name)
                }
            }
        }

        private val prefs = proxy(SharedPreferences::class.java) { _, name, args ->
            when (name) {
                "getAll" -> werte.toMap()
                "getBoolean", "getInt", "getLong", "getString" -> werte[args[0] as String] ?: args[1]
                "contains" -> werte.containsKey(args[0])
                "edit" -> editor()
                else -> error(name)
            }
        }

        fun ablage() = EinstellungsAblage(prefs)
        fun migrieren(hatWeitereAltdaten: Boolean = false) =
            FestwerteMigration.migriere(prefs) { hatWeitereAltdaten }
        fun altePause(bisMs: Long) {
            werte["pausiert_seit_start"] = 17
            werte["pause_bis_ms"] = bisMs
        }
    }

    @Test fun notrufMigrationErkenntBestandUndLaesstFrischeInstallationAus() {
        val frisch = Attrappe().ablage()
        frisch.migriereBestand { false }
        assertFalse(frisch.notrufSchalter.an)
        assertTrue(frisch.notrufSchalter.testmodus)
        assertEquals("", frisch.anrede)
        frisch.hintergrundEingerichtet = true
        frisch.migriereBestand { false }
        assertFalse(frisch.notrufSchalter.an)

        val lokal = Attrappe().ablage()
        lokal.notrufKontakte = "Anna|0000550100|30"
        lokal.migriereBestand { false }
        assertTrue(lokal.notrufSchalter.an)
        assertFalse(lokal.notrufSchalter.testmodus)

        val verschluesselt = Attrappe().ablage()
        verschluesselt.migriereBestand { true }
        assertTrue(verschluesselt.notrufSchalter.an)
        assertTrue(verschluesselt.notrufSchalter.testmodus)
    }

    @Test fun notrufMigrationErhaeltAusdruecklichGespeichertenSchalter() {
        for (an in listOf(false, true)) {
            val bestand = Attrappe().ablage()
            bestand.notrufAnSpeichern(an)
            bestand.notrufTest = false
            bestand.migriereBestand { true }
            assertEquals(an, bestand.notrufSchalter.an)
            assertFalse(bestand.notrufSchalter.testmodus)
        }
    }

    @Test fun festwerteMigrationNurBeiBestandsdatenUndNurEinmal() {
        val frisch = Attrappe()
        frisch.migrieren()
        val neueAblage = frisch.ablage()
        neueAblage.hintergrundEingerichtet = true
        frisch.migrieren()
        assertEquals("", neueAblage.anrede)
        assertEquals("", neueAblage.wetterOrt)

        for (nurWeitereAltdaten in listOf(false, true)) {
            val bestand = Attrappe()
            if (!nurWeitereAltdaten) bestand.altePause(123_000)
            bestand.migrieren(nurWeitereAltdaten)
            val alteAblage = bestand.ablage()
            assertEquals("", alteAblage.anrede)
            assertEquals("", alteAblage.wetterOrt)

            alteAblage.anrede = ""
            alteAblage.wetterOrt = "Leipzig"
            bestand.migrieren(nurWeitereAltdaten)
            assertEquals("", alteAblage.anrede)
            assertEquals("Leipzig", alteAblage.wetterOrt)
        }
    }

    @Test fun festwerteMigrationErhaeltVorhandenePersoenlicheEinstellungen() {
        val bestand = Attrappe()
        val ablage = bestand.ablage()
        ablage.anrede = "Anna"
        ablage.wetterOrt = "Berlin"
        bestand.migrieren()
        assertEquals("Anna", ablage.anrede)
        assertEquals("Berlin", ablage.wetterOrt)
    }

    @Test fun offenePauseBleibtBisZumAntippen() {
        val telefon = Attrappe()
        assertFalse(telefon.ablage().ausdruecklichPausiert)
        telefon.ablage().pauseSpeichern(true)
        assertTrue(telefon.ablage().ausdruecklichPausiert)
        assertEquals(0L, telefon.ablage().pauseBisMs)
        telefon.ablage().pauseSpeichern(false)
        assertFalse(telefon.ablage().ausdruecklichPausiert)
    }

    @Test fun befristetePauseSpeichertAbsolutenZeitpunkt() {
        val telefon = Attrappe()
        val bis = 1_800_000_000_000L
        telefon.ablage().pauseSpeichern(true, bis)
        assertTrue(telefon.ablage().ausdruecklichPausiert)
        assertEquals(bis, telefon.ablage().pauseBisMs)
        telefon.ablage().pauseSpeichern(false)
        assertFalse(telefon.ablage().ausdruecklichPausiert)
        assertEquals(0L, telefon.ablage().pauseBisMs)
    }

    @Test fun updateErkenntAltePauseOhneBootNummer() {
        val telefon = Attrappe()
        val bis = 1_800_000_000_000L
        telefon.altePause(bis)
        assertTrue(telefon.ablage().ausdruecklichPausiert)
        assertEquals(bis, telefon.ablage().pauseBisMs)
        telefon.ablage().pauseSpeichern(false)
        assertFalse(telefon.ablage().ausdruecklichPausiert)
        assertEquals(0L, telefon.ablage().pauseBisMs)
    }

    @Test fun nachEinrichtungEinmalInDenHintergrund() {
        val telefon = Attrappe()
        val ablage = telefon.ablage()
        assertTrue(ablage.bildschirmImHintergrund)
        ablage.hintergrundEinrichten { false }
        assertFalse(ablage.hintergrundEingerichtet)
        ablage.hintergrundEinrichten { true }
        assertTrue(telefon.ablage().hintergrundEingerichtet)
        telefon.ablage().hintergrundEinrichten { error("Beim Öffnen sichtbar bleiben") }
    }

    @Test fun ausdruecklichesOeffnenWaehrendDerEinrichtungBleibtSichtbar() {
        val telefon = Attrappe()
        telefon.ablage().hintergrundEinrichten(ausdruecklichGeoeffnet = true) {
            error("Ein ausdrücklich geöffnetes Menü bleibt sichtbar")
        }
        assertTrue(telefon.ablage().hintergrundEingerichtet)
    }

    @Test fun ohneHintergrundmodusBleibtDasMenueSichtbar() {
        val telefon = Attrappe()
        telefon.ablage().bildschirmImHintergrund = false
        telefon.ablage().hintergrundEinrichten { error("Menü bleibt sichtbar") }
        assertTrue(telefon.ablage().hintergrundEingerichtet)
    }

    @Test fun sprachbefehlErkenntZeigDichAuchOhneWeckwortImTranskript() {
        assertEquals(Aktion.ZeigDich, FesteBefehle.erkenne("Alexa, zeig dich"))
        assertEquals(Aktion.ZeigDich, FesteBefehle.erkenne("zeig dich"))
    }
}
