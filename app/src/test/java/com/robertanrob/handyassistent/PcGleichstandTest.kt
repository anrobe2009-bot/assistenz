package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class WetterFrageTest {
    @Test fun tageWieAmPc() {
        assertEquals(1, WetterFrage.tage("wie ist das Wetter"))
        assertEquals(2, WetterFrage.tage("Wetter morgen"))
        assertEquals(3, WetterFrage.tage("Wetter übermorgen"))
        assertEquals(7, WetterFrage.tage("wie wird das Wetter diese Woche"))
        assertEquals(14, WetterFrage.tage("Wetter für die nächsten 14 Tage"))
        assertEquals(14, WetterFrage.tage("Wetter für die nächsten vierzehn Tage"))
        assertEquals(14, WetterFrage.tage("Wetter in zwei Wochen"))
        assertEquals(16, WetterFrage.tage("Wetter 30 Tage"))
    }

    @Test fun orteWieAmPc() {
        assertNull(WetterFrage.ort("wie ist das Wetter"))
        assertNull(WetterFrage.ort("muss ich einen Regenschirm mitnehmen"))
        assertEquals("Hamburg", WetterFrage.ort("wie wird das Wetter in Hamburg"))
        assertEquals("Hongkong", WetterFrage.ort("Wetter Hongkong"))
        assertNull(WetterFrage.ort("wie wird das Wetter in 14 Tagen"))
        assertNull(WetterFrage.ort("Wetter für die nächsten Tage"))
    }

    @Test fun stufen() {
        assertEquals("temperatur", WetterFrage.stufe("wie warm ist es"))
        assertEquals("ganz", WetterFrage.stufe("wie wird das Wetter"))
        assertEquals("kurz", WetterFrage.stufe("brauche ich einen Schirm, regnet es"))
        assertEquals("kurz", WetterFrage.stufe("wie warm wird es morgen"))
    }

    @Test fun aktionAusDemSatz() {
        val a = FesteBefehle.erkenne("Alexa, wie wird das Wetter in Hamburg") as Aktion.Wetter
        assertEquals("Hamburg", a.ort)
        assertEquals(1, a.tage)
        val b = FesteBefehle.erkenne("Wetter für die nächsten 14 Tage") as Aktion.Wetter
        assertEquals(14, b.tage); assertEquals("", b.ort); assertFalse(b.morgen)
        assertNull(FesteBefehle.erkenne("erzähl mir einen Witz"))
        assertEquals(Aktion.RadioSpielen("sonnenschein"), FesteBefehle.erkenne("spiel Sonnenschein"))
    }

    @Test fun wetterfensterSchliessen() {
        val l = Lage(wetterZeigt = true)
        for (s in listOf("schließen", "weg", "danke", "Wetter schließen")) assertEquals(s, Aktion.WetterSchliessen, FesteBefehle.erkenne(s, l))
        assertNull(FesteBefehle.erkenne("schließen"))   // ohne Anzeige nichts zu schliessen
    }
}

class WetterUeberblickTest {
    private fun tag(i: Int, hoch: Int, regen: Int) = WetterKern.Tag("2026-12-%02d".format(8 + i), listOf("Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag", "Montag")[i % 7],
        "", hoch, hoch - 3, regen, "bedeckt", 3)

    @Test fun trockeneWoche() {
        val l = (0..7).map { tag(it, 12, 5) }   // heute plus sieben Tage wie am PC
        assertEquals("Diese Woche: es bleibt trocken, mild um 12 Grad.", WetterKern.wochenUeberblick(l))
    }

    @Test fun regentageBeimNamenGenannt() {
        val l = listOf(tag(0, 3, 10), tag(1, 6, 90)) + (2..7).map { tag(it, 6, 10) }
        assertEquals("Diese Woche: am Mittwoch soll es regnen, da brauchst du einen Schirm, kühl um 6 Grad.", WetterKern.wochenUeberblick(l))
    }

    @Test fun vierzehnTageGebenZweiWochen() {
        val l = (0..13).map { tag(it, if (it < 8) 4 else 10, if (it in 9..10) 80 else 5) }
        val s = WetterKern.langerUeberblick(l)
        assertTrue(s, s.startsWith("Diese Woche:"))
        assertTrue(s, s.contains("Die Woche darauf:"))
        assertTrue(WetterKern.mehrtageAntwort("Musterstadt", l, true).contains("Die Woche darauf"))
    }

    @Test fun ganzeFassungMitRegenzeitraum() {
        val j = """{"current":{"temperature_2m":3.0,"apparent_temperature":-1.0,"weather_code":3},
          "daily":{"time":["2026-12-08"],"temperature_2m_min":[2.0],"temperature_2m_max":[5.0],"precipitation_probability_max":[80],"weather_code":[3]},
          "hourly":{"time":["2026-12-08T10:00","2026-12-08T11:00","2026-12-08T12:00","2026-12-08T13:00","2026-12-08T14:00"],
            "temperature_2m":[3.0,4.0,5.0,4.0,3.0],"precipitation_probability":[10,60,70,20,10],"precipitation":[0.0,0.4,0.6,0.0,0.0]}}"""
        val heute = WetterKern.tageLesen(j).first()
        assertEquals("In Musterstadt ist es gerade 3 Grad und bedeckt, gefühlt -1 Grad. Heute zwischen 2 und 5 Grad, am wärmsten wird es gegen 12 Uhr mit 5 Grad. Regen ist von 11 bis 13 Uhr wahrscheinlich.",
            WetterKern.ganzAntwort("Musterstadt", heute, j, 10))
        assertEquals("Heute bleibt es trocken.", WetterKern.regenSatz(emptyList()))
    }

    @Test fun adresseHatVierzehnTageUndStunden() {
        val ort = WetterKern.Stelle("Hamburg", 53.55, 9.99)
        val a = WetterKern.vorhersageAdresse(ort, 14)
        assertTrue(a.contains("forecast_days=14")); assertFalse(a.contains("hourly"))
        assertTrue(WetterKern.vorhersageAdresse(ort, 1).contains("hourly="))
        assertTrue(WetterKern.vorhersageAdresse(ort, 99).contains("forecast_days=16"))
    }

    @Test fun formenUnterscheidenSichNichtNurInDerFarbe() {
        val formen = listOf(0, 2, 3, 61, 71, 95, 45).map { WetterKern.form(it) }
        assertEquals(formen.size, formen.toSet().size)
        assertEquals("Dienstag, 8. Dezember: bedeckt, tief 2, hoch 5 Grad, Regenwahrscheinlichkeit 80 Prozent.",
            WetterKern.tagSagen(WetterKern.Tag("2026-12-08", "Dienstag", "Di", 5, 2, 80, "bedeckt", 3)))
    }

    @Test fun promptEnthaeltStilUndDatenAberKeinenSchluessel() {
        val tage = (0..2).map { tag(it, 3, 80) }
        val o = JSONObject(LlmKern.wetterAnfrage("Wetter 3 Tage", "Musterstadt", tage, "Dienstag"))
        val system = o.getJSONArray("messages").getJSONObject(0).getString("content")
        assertTrue(system.contains("dicke Jacke")); assertTrue(system.contains("Schirm kannst du zu Hause lassen"))
        val user = o.getJSONArray("messages").getJSONObject(1).getString("content")
        assertTrue(user.contains("Ort: Musterstadt")); assertTrue(user.contains("Regenwahrscheinlichkeit 80 Prozent"))
        assertEquals(WetterKern.MAX_TAGE, 16)
    }
}

class NotrufketteTest {
    private class Attrappe : KetteAussen {
        val gewaehlt = ArrayList<NotrufSchritt>(); var aufgelegt = 0; val ende = ArrayList<String>(); var hilft: NotrufSchritt? = null
        val geplant = ArrayList<Pair<Long, () -> Unit>>(); var waehlOk = true; var auflegenOk = true; val schritte = ArrayList<String>()
        override fun schrittBeginnt(i: Int, schritt: NotrufSchritt) { schritte.add(schritt.name) }
        override fun waehlen(schritt: NotrufSchritt, i: Int): Boolean { if (waehlOk) gewaehlt.add(schritt); return waehlOk }
        override fun auflegen(): Boolean { aufgelegt++; return auflegenOk }
        override fun plane(ms: Long, f: () -> Unit): KetteHandle { val e = ms to f; geplant.add(e); return object : KetteHandle { override fun stop() { geplant.remove(e) } } }
        override fun kontaktHilft(schritt: NotrufSchritt) { hilft = schritt }
        override fun ketteEnde(ergebnis: String) { ende.add(ergebnis) }
        fun lauf() { while (geplant.isNotEmpty()) { val e = geplant.removeAt(0); e.second() } }
        fun naechster() { if (geplant.isNotEmpty()) geplant.removeAt(0).second() }
    }

    private val k = NotrufKonfig(listOf(NotrufKontakt("Anna", "0171111"), NotrufKontakt("Ben", "0172222", 20)), false, "")

    @Test fun erkennung() {
        assertEquals("112" to "den Notruf", NotrufErkennung.erkenne("Notruf"))
        assertEquals("110" to "die Polizei", NotrufErkennung.erkenne("Notruf Polizei"))
        assertEquals("112" to "den Rettungsdienst", NotrufErkennung.erkenne("ruf einen Krankenwagen"))
        assertEquals("110" to "die Polizei", NotrufErkennung.erkenne("ruf die Polizei an"))
        assertNull(NotrufErkennung.erkenne("die Feuerwehr war gestern da"))   // ohne Waehlwort wird nicht gewaehlt
        assertNull(NotrufErkennung.erkenne("ruf meinen Bruder an"))
        assertEquals(Aktion.NotrufStart("112", "den Notruf"), FesteBefehle.erkenne("Alexa Notruf"))
    }

    @Test fun kontakteDannLeitstelle() {
        val s = Notrufkette.planen("112", "den Notruf", k)
        assertEquals(listOf("kontakt", "kontakt", "leitstelle"), s.map { it.art })
        assertEquals(listOf("0171111", "0172222", "112"), s.map { it.nummer })
        val a = Attrappe(); val kette = Kette(s, a)
        kette.start()
        assertEquals("Anna", a.gewaehlt.last().name)
        a.naechster()                 // Klingelzeit vorbei: auflegen
        assertEquals(1, a.aufgelegt)
        kette.beendet(); a.naechster() // Leitung zu, Pause, weiter
        assertEquals("Ben", a.gewaehlt.last().name)
        a.naechster(); kette.beendet(); a.lauf()
        assertEquals("112", a.gewaehlt.last().nummer)
        assertEquals(listOf("leitstelle"), a.ende)    // Gespraech bleibt offen, nie aufgelegt nach der Leitstelle
        assertEquals(2, a.aufgelegt)
    }

    @Test fun ohneKontakteGleichDieLeitstelle() {
        val a = Attrappe(); Kette(Notrufkette.planen("110", "die Polizei", NotrufKonfig(testmodus = false)), a).start()
        assertEquals(listOf("110"), a.gewaehlt.map { it.nummer })
    }

    @Test fun hilfeDaStopptDieKetteUndLaesstDasGespraechOffen() {
        val a = Attrappe(); val kette = Kette(Notrufkette.planen("112", "den Notruf", k), a)
        kette.start(); kette.hilfeDa()
        assertEquals(listOf("kontakt"), a.ende); assertEquals("Anna", a.hilft?.name)
        assertEquals(0, a.aufgelegt); assertTrue(a.geplant.isEmpty())
        assertEquals(1, a.gewaehlt.size)
    }

    @Test fun abbrechenLegtAufUndWaehltNichtMehr() {
        val a = Attrappe(); val kette = Kette(Notrufkette.planen("112", "den Notruf", k), a)
        kette.start(); assertTrue(kette.abbrechen())
        assertEquals(1, a.aufgelegt); assertEquals(listOf("abgebrochen"), a.ende); assertTrue(a.geplant.isEmpty())
        assertFalse(kette.abbrechen())
    }

    @Test fun nichtGewaehltGehtWeiter() {
        val a = Attrappe(); a.waehlOk = false
        Kette(Notrufkette.planen("112", "den Notruf", k), a).start(); a.lauf()
        assertEquals(listOf("erschoepft"), a.ende); assertTrue(a.gewaehlt.isEmpty())
    }

    @Test fun auflegenBefehlWirdNichtAngenommenDannPauseUndWeiter() {
        val a = Attrappe(); a.auflegenOk = false
        val kette = Kette(Notrufkette.planen("112", "den Notruf", k), a)
        kette.start(); a.naechster()
        assertEquals(Notrufkette.PAUSE_ZWISCHEN_MS, a.geplant.first().first)
        a.naechster(); assertEquals("Ben", a.gewaehlt.last().name)
    }

    @Test fun testmodusGehtNurAnDieTestnummerNie112() {
        val t = k.copy(testmodus = true, testnummer = "0151999")
        val s = Notrufkette.planen("112", "den Notruf", t)
        assertTrue(s.all { it.nummer == "0151999" && it.test })
        assertTrue(s.none { it.nummer == "112" || it.nummer == "110" })
        assertEquals("leitstelle", s.last().art)
        for (x in s) assertTrue(Notrufkette.darfWaehlen(x, t))
        // Sicherheitsgurt: selbst ein falsch gebauter Schritt mit 112 wird im Testmodus nie gewaehlt
        assertFalse(Notrufkette.darfWaehlen(NotrufSchritt("leitstelle", "x", "112", 0, true), t))
        assertFalse(Notrufkette.darfWaehlen(NotrufSchritt("leitstelle", "x", "110", 0, false), t))
        assertFalse(Notrufkette.darfWaehlen(NotrufSchritt("kontakt", "x", "0171111", 0, false), t))
        // Testmodus ohne gueltige Testnummer: nichts wird gewaehlt
        val ohne = k.copy(testmodus = true, testnummer = "")
        assertTrue(Notrufkette.planen("112", "den Notruf", ohne).isEmpty())
        val notrufAlsTest = k.copy(testmodus = true, testnummer = "112")
        assertTrue(Notrufkette.planen("112", "den Notruf", notrufAlsTest).isEmpty())
        assertFalse(NotrufKonfig.testnummerGueltig("112")); assertFalse(NotrufKonfig.testnummerGueltig("110")); assertFalse(NotrufKonfig.testnummerGueltig("12"))
        assertTrue(NotrufKonfig.testnummerGueltig("0151 999"))
    }

    @Test fun ausserhalbDesTestmodusDarfDieLeitstelleGewaehltWerden() {
        for (x in Notrufkette.planen("112", "den Notruf", k)) assertTrue(Notrufkette.darfWaehlen(x, k))
    }

    @Test fun konfigWirdGespeichertOhneUeberraschungen() {
        val text = NotrufKonfig.kontakteAlsText(k.kontakte)
        assertEquals(k.kontakte, NotrufKonfig.kontakteAusText(text))
        assertTrue(NotrufKonfig.kontakteAusText("muell\n|\nX|abc").isEmpty())
        assertEquals(120, NotrufKonfig.kontakteAusText("A|0171|999")[0].klingelzeit)
    }

    @Test fun waehrendDerKetteStoppUndHilfeSatz() {
        val l = Lage(notrufLaeuft = true)
        assertEquals(Aktion.NotrufAbbruch, FesteBefehle.erkenne("Stopp", l))
        assertEquals(Aktion.NotrufAbbruch, FesteBefehle.erkenne("auflegen", l))
        assertEquals(Aktion.NotrufHilfeDa, FesteBefehle.erkenne("Hilfe ist da", l))
        // ein zweiter Notruf-Satz startet keine zweite Kette
        assertFalse(FesteBefehle.erkenne("Notruf", l) is Aktion.NotrufStart)
    }

    @Test fun normalerAnrufWaehltWeiterNieEineNotrufnummer() {
        assertTrue(Befehl.entscheide("ruf 112 an", true, emptyList(), Zuordnungsliste()) !is Entscheidung.Anrufen)
        assertTrue(Befehl.anruf(Kontakt("Praxis", listOf("112"))) is Entscheidung.Notruf)
    }
}

class TimerAnzeigeTest {
    @Test fun zeitLaeuftDurchgehendInMinutenUndSekunden() {
        assertEquals("7:05", TimerAnzeige.zeittext(425)); assertEquals("0:09", TimerAnzeige.zeittext(9)); assertEquals("1:07:05", TimerAnzeige.zeittext(4025))
        assertEquals("0:00", TimerAnzeige.zeittext(-5))
        assertEquals("7 Minuten 5 Sekunden", TimerAnzeige.restSagen(425))
    }

    @Test fun ringLeertSich() {
        assertEquals(1f, TimerAnzeige.ring(300, 300)); assertEquals(0.5f, TimerAnzeige.ring(150, 300)); assertEquals(0f, TimerAnzeige.ring(0, 300)); assertEquals(0f, TimerAnzeige.ring(5, 0))
    }

    @Test fun jedeNummerHatEineEigeneFormNichtNurFarbe() {
        assertEquals(5, (1..5).map { TimerAnzeige.form(it) }.toSet().size)
        assertEquals(TimerAnzeige.form(1), TimerAnzeige.form(6))
    }

    @Test fun groesseBleibtInDenGrenzen() {
        var g = 1f
        repeat(20) { g = TimerAnzeige.groesser(g) }; assertEquals(TimerAnzeige.GROESSE_MAX, g)
        repeat(20) { g = TimerAnzeige.kleiner(g) }; assertEquals(TimerAnzeige.GROESSE_MIN, g)
    }

    @Test fun lageBleibtAufDemBildschirm() {
        assertEquals(1f, TimerAnzeige.lage(0.9f, 0.15f)); assertEquals(0f, TimerAnzeige.lage(0.05f, -0.15f))
        assertEquals(0.6f, TimerAnzeige.ziehen(0.5f, 10f, 100f), 0.0001f)
        assertEquals(1f, TimerAnzeige.ziehen(0.9f, 500f, 100f)); assertEquals(0f, TimerAnzeige.ziehen(0.5f, 5f, 0f))
    }

    @Test fun weckeintragMerktDieGesamtdauerFuerDenRing() {
        val (l, e) = Weckliste().mit(Weckeintrag.Art.TIMER, 1000, "Eier", 300)
        assertEquals(300, Weckliste.ausText(l.alsText()).finde(e.id)!!.gesamtSek)
        // alte Zeilen ohne Gesamtdauer bleiben lesbar
        assertEquals(0, Weckliste.ausText("1|TIMER|5000|Tee").finde(1)!!.gesamtSek)
    }
}

class SucheWieAmPcTest {
    @Test fun formulierSchrittNimmtDenFundNichtDieAntwort() {
        val o = JSONObject(LlmKern.formulierAnfrage("Praxis Beispielviertel", "Dr. X, Musterweg 1, 0000123", "Dienstag"))
        assertEquals("mistralai/mistral-small-2603", o.getString("model"))
        val u = o.getJSONArray("messages").getJSONObject(1).getString("content")
        assertTrue(u.contains("Fund: Dr. X"))
        assertTrue(o.getJSONArray("messages").getJSONObject(0).getString("content").contains("Formuliere selbst und lies nicht ab"))
    }

    @Test fun hierHaengtDenOrtAnNurWennGewuenscht() {
        fun text(h: Boolean) = JSONObject(LlmKern.suchAnfrage("Urologe", "heute", h, "Musterstadt")).getJSONArray("messages").getJSONObject(0).getString("content")
        assertTrue(text(true).contains("Urologe (in Musterstadt)"))
        assertFalse(text(false).contains("(in Musterstadt)"))
        assertEquals(Aktion.Suche("Urologe", true), LlmKern.zuAktion("im_netz_suchen", JSONObject().put("frage", "Urologe").put("hier", true)))
    }

    @Test fun fundKurzNimmtZweiSaetze() {
        assertEquals("Eins. Zwei.", LlmKern.fundKurz("**Eins.** Zwei. Drei."))
    }
}

class EinkaufszettelTest {
    private class Tor(val antwort: (Posten) -> EinkaufAntwort?) : EinkaufTor {
        val aufrufe = ArrayList<Posten>()
        override fun hinzufuegen(p: Posten): EinkaufAntwort? { aufrufe.add(p); return antwort(p) }
    }
    private val ok = { _: Posten -> EinkaufAntwort(true, "ok", "egal") }

    @Test fun einEintrag() {
        assertEquals(listOf(Posten("Blumenkohl")), Einkauf.lies("Alexa, trag Blumenkohl in den Einkaufszettel ein"))
        assertEquals(listOf(Posten("Blumenkohl")), Einkauf.lies("trag mir noch Blumenkohl auf den Einkaufszettel ein"))
        assertEquals(listOf(Posten("Brot")), Einkauf.lies("setz Brot auf die Einkaufsliste"))
    }

    @Test fun mehrere() {
        assertEquals(listOf(Posten("Milch"), Posten("Eier"), Posten("Butter")), Einkauf.lies("trag Milch, Eier und Butter in den Einkaufszettel ein"))
        assertEquals(listOf(Posten("Äpfel"), Posten("Birnen")), Einkauf.lies("schreib Äpfel und Birnen auf den Einkaufszettel"))
    }

    @Test fun mengen() {
        assertEquals(listOf(Posten("Milch", "2 Liter")), Einkauf.lies("trag zwei Liter Milch in den Einkaufszettel ein"))
        assertEquals(listOf(Posten("Eier", "6"), Posten("Butter", "1 Packung")), Einkauf.lies("trag 6 Eier und eine Packung Butter in den Einkaufszettel ein"))
        assertEquals(listOf(Posten("Mehl", "1.5 Kilo")), Einkauf.lies("trag 1,5 Kilo Mehl auf den Einkaufszettel ein"))
        assertEquals(listOf(Posten("Brot")), Einkauf.lies("trag ein Brot auf den Einkaufszettel ein"))   // "ein" ist hier der Artikel, keine Menge
    }

    @Test fun marktAmEnde() {
        assertEquals(listOf(Posten("Milch", "", "Rewe")), Einkauf.lies("trag Milch in den Einkaufszettel ein bei Rewe"))
    }

    @Test fun nurEchteBefehleUndNieFragenOderLoeschen() {
        assertTrue(FesteBefehle.erkenne("Alexa, trag Blumenkohl in den Einkaufszettel ein") is Aktion.Einkauf)
        assertNull(FesteBefehle.erkenne("was steht auf dem Einkaufszettel"))
        assertNull(FesteBefehle.erkenne("lösch den Einkaufszettel"))
        assertNull(FesteBefehle.erkenne("trag einen Termin ein"))                     // ohne Zettel nicht
        assertFalse(Einkauf.istEinkaufBefehl("lies mir den Einkaufszettel vor"))
        assertEquals(Aktion.Einkauf(listOf(Posten("Milch"), Posten("Eier"))),
            LlmKern.zuAktion("einkaufszettel", JSONObject().put("eintraege", "Milch und Eier")))
    }

    @Test fun rueckmeldungGesprochen() {
        val tor = Tor(ok)
        assertEquals("Blumenkohl steht auf dem Einkaufszettel.", Einkauf.eintragen(listOf(Posten("Blumenkohl")), tor))
        assertEquals("Milch, Eier und Butter stehen auf dem Einkaufszettel.", Einkauf.eintragen(listOf(Posten("Milch"), Posten("Eier"), Posten("Butter")), Tor(ok)))
        assertEquals(3, Tor(ok).let { t -> Einkauf.eintragen(listOf(Posten("A1"), Posten("B1"), Posten("C1")), t); t.aufrufe.size })
    }

    @Test fun zusammengefasstUndFehler() {
        val t = Tor { p -> if (p.artikel == "Milch") EinkaufAntwort(true, "ok_zusammengefasst", "") else EinkaufAntwort(false, "fehler_kein_markt", "Es ist kein Markt markiert.") }
        assertEquals("Milch steht auf dem Einkaufszettel. Milch war schon drauf, ich habe die Menge zusammengefasst. Es ist kein Markt markiert.",
            Einkauf.eintragen(listOf(Posten("Milch"), Posten("Eier")), t))
    }

    @Test fun hausgemachtFehltOderLaesstNichtZu() {
        assertEquals(Einkauf.TEXT_NICHT_DA, Einkauf.eintragen(listOf(Posten("Milch"), Posten("Eier")), Tor { null }))
        val t = Tor { null }; Einkauf.eintragen(listOf(Posten("Milch"), Posten("Eier")), t)
        assertEquals(1, t.aufrufe.size)                       // nicht erreichbar: kein zweiter Versuch
        assertEquals(Einkauf.TEXT_ABSENDER, Einkauf.eintragen(listOf(Posten("Milch")), Tor { EinkaufAntwort(false, "fehler_absender", "x") }))
        assertEquals(Einkauf.TEXT_NICHT_DA, Einkauf.eintragen(listOf(Posten("Milch")), object : EinkaufTor { override fun hinzufuegen(p: Posten): EinkaufAntwort? = throw RuntimeException("x") }))
        assertEquals(Einkauf.TEXT_LEER, Einkauf.eintragen(emptyList(), Tor(ok)))
    }
}
