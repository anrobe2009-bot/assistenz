package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.Aktion
import com.robertanrob.handyassistent.logik.FesteBefehle
import com.robertanrob.handyassistent.logik.NotrufKonfig
import com.robertanrob.handyassistent.logik.NotrufSchalter
import com.robertanrob.handyassistent.logik.Notrufkette
import com.robertanrob.handyassistent.logik.PersoenlicheEinrichtung
import com.robertanrob.handyassistent.logik.PersoenlicheEinrichtung.Eingabe
import com.robertanrob.handyassistent.logik.WetterKern
import com.robertanrob.handyassistent.logik.SipRegie
import java.io.File
import org.junit.Assert.*
import org.junit.Test

class VerschenkFassungTest {
    @Test fun neueInstallationBietetKeineRufketteAn() {
        val standard = NotrufSchalter.lesen(an = null, test = null, eingerichtet = false)
        assertFalse(standard.angeboten)
        assertFalse(standard.an)
        assertTrue(standard.testmodus)
        assertTrue(Notrufkette.planen("112", "den Notruf", NotrufKonfig()).isEmpty())
    }

    @Test fun frischerNotfallBefehlErzeugtNurDieAnsage() {
        val standard = NotrufSchalter.lesen(an = null, test = null, eingerichtet = false)
        val ansage = Aktion.Sage("Der Notruf ist in dieser Version nicht eingerichtet. Bitte wähle selbst die 112.")
        for (satz in listOf("Notfall", "ruf den Notarzt", "Notruf", "ruf 112 an", "ruf den Notfall an")) {
            assertEquals(satz, ansage, FesteBefehle.erkenne(satz, notrufAn = standard.an))
        }
        assertEquals(Aktion.NotrufStart("112", "den Rettungsdienst"),
            FesteBefehle.erkenne("ruf den Notarzt", notrufAn = true))
    }

    @Test fun faehigkeitenFuehrenAusgeschaltetenNotrufUnterKommtSpaeter() {
        val aus = FesteBefehle.erkenne("Was kannst du?", notrufAn = false) as Aktion.Sage
        assertTrue(aus.text.endsWith(". Die Notrufkette kommt später."))
        assertFalse(aus.text.substringBefore(".").contains("Notruf"))
        val an = FesteBefehle.erkenne("Was kannst du?", notrufAn = true) as Aktion.Sage
        assertTrue(an.text.contains("Ich kann auch die Notrufkette starten."))
    }

    @Test fun notfallEinstellungenUndHinweiseSindAnDenSchalterGebunden() {
        val quelle = File("src/main").takeIf { it.isDirectory } ?: File("app/src/main")
        val seiten = File(quelle, "java/com/robertanrob/handyassistent/ui/Seiten.kt").readText()
        val notrufBlock = Regex("""if \(a\.notrufAn\) \{\s*(?:SchalterZeile[^\n]*\n\s*)?Text\(Assistent\.NOTRUF_HINWEIS[^\n]*\n\s*NotrufEinstellungen\(a\)""")
        assertEquals(2, notrufBlock.findAll(seiten).count())
        assertEquals(2, Regex("""NotrufEinstellungen\(a\)""").findAll(seiten).count())
        assertTrue(seiten.contains("if (a.notrufAn) {\n        Text(\"Notrufansage"))
    }

    @Test fun voreingestellterTestmodusWaehltNurDieTestnummer() {
        val konfig = NotrufKonfig(testnummer = "0000550100")
        val leitung = AttrappeLeitung()
        val regie = SipRegie(leitung) { konfig.testmodus }
        leitung.anmeldungOk()
        val schritt = Notrufkette.planen("112", "den Notruf", konfig).single()
        assertTrue(regie.notrufWaehlen(schritt.nummer, null, Notrufkette.darfWaehlen(schritt, konfig)))
        assertEquals(listOf("0000550100"), leitung.gewaehlt)
    }

    @Test fun bestehendeEinrichtungUndAusgeschalteteRufketteBleibenErhalten() {
        assertEquals(NotrufSchalter(true, true, false), NotrufSchalter.lesen(null, null, eingerichtet = true))
        assertEquals(NotrufSchalter(true, true, true), NotrufSchalter.lesen(null, true, eingerichtet = false))
        assertEquals(NotrufSchalter(true, false, false), NotrufSchalter.lesen(false, false, eingerichtet = true))
    }

    @Test fun ersteinrichtungVerstehtAntwortenUndSpeichertDenFortschrittJeSchritt() {
        val name = PersoenlicheEinrichtung.NAME
        val ort = name.weiter
        val oauth = ort.weiter
        val modell = oauth.weiter
        assertEquals(Eingabe.WERT, name.sprache("Ich heiße Anna."))
        assertEquals("Anna", PersoenlicheEinrichtung.nameAusAntwort("Ich heiße Anna."))
        assertEquals(Eingabe.WERT, ort.sprache("Bad Nauheim"))
        assertEquals(oauth, PersoenlicheEinrichtung.aus(oauth.name))
        assertEquals(Eingabe.AUSFUEHREN, oauth.sprache("Bitte verbinden."))
        assertEquals(Eingabe.SPAETER, oauth.sprache("Später"))
        assertEquals(Eingabe.WIEDERHOLEN, modell.sprache("Vielleicht"))
        assertTrue(modell.frage.contains("CC BY-NC-SA 4.0"))
        assertEquals(Eingabe.AUSFUEHREN, modell.sprache("Weckwort laden"))
        assertEquals(PersoenlicheEinrichtung.FERTIG, modell.weiter)
    }

    @Test fun nurWetterOhneOrtsangabeUndWohnortBrauchtEineRueckfrage() {
        assertEquals("", WetterKern.ortFuerAnfrage("", " "))
        assertEquals("Leipzig", WetterKern.ortFuerAnfrage("", "Leipzig"))
        assertEquals("Bad Nauheim", WetterKern.ortFuerAnfrage("Bad Nauheim", "Leipzig"))
        assertEquals("Bad Nauheim", WetterKern.ortAusAntwort("Ich wohne in Bad Nauheim."))
    }
}
