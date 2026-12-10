package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.Aktion
import com.robertanrob.handyassistent.logik.FesteBefehle
import com.robertanrob.handyassistent.logik.KontaktDialog
import com.robertanrob.handyassistent.logik.KontaktDialog.Daten
import com.robertanrob.handyassistent.logik.KontaktDialog.Schritt
import com.robertanrob.handyassistent.logik.KontaktDialog.SpeicherErgebnis
import com.robertanrob.handyassistent.logik.KontaktDialog.Speicherfehler
import com.robertanrob.handyassistent.logik.Protokoll
import com.robertanrob.handyassistent.logik.Recht
import com.robertanrob.handyassistent.logik.Telefonnummer
import com.robertanrob.handyassistent.logik.StimmeKern
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.io.IOException

class KontaktDialogTest {
    private val testname = "Musterfigur Alpha"
    private val nummer = "0123456789"
    private val daten = Daten(testname, nummer)

    @Test fun erkenntDieDreiBefehle() {
        for (befehl in listOf("lege einen Kontakt an", "neuer Kontakt", "Kontakt hinzufügen")) {
            assertEquals(Aktion.KontaktAnlegen, FesteBefehle.erkenne(befehl))
        }
    }

    @Test fun erkenntWeitereFormulierungenZurKontaktanlage() {
        for (befehl in listOf(
            "neuen Kontakt anlegen",
            "Kontakt anlegen",
            "einen neuen Kontakt anlegen",
            "kannst du einen Kontakt anlegen",
            "lege bitte einen neuen Kontakt an",
            "neuer Kontakt",
            "Kontakt hinzufügen",
            "Kontakt erstellen",
            "Kontakt eintragen",
            "Kontakt speichern",
            "füge einen Kontakt hinzu",
            "Kontakt aufnehmen",
            "Alexa, neuen Kontakt anlegen",
            "Kontakte hinzufügen"
        )) {
            assertEquals(befehl, Aktion.KontaktAnlegen, FesteBefehle.erkenne(befehl))
        }
    }

    @Test fun erkenntAndereKontaktbefehleNichtAlsKontaktanlage() {
        for (befehl in listOf(
            "ruf Kontakt Anne an",
            "lösche den Kontakt Anne",
            "zeig mir meine Kontakte",
            "Notfallkontakt anrufen",
            "ruf neuen Kontakt Anne an",
            "lösche den neuen Kontakt Anne",
            "zeig mir meine neuen Kontakte",
            "neuen Notfallkontakt anlegen",
            "Kontaktpflege speichern",
            "Kontakt neuartig",
            "Kontakt Anne"
        )) {
            assertFalse(befehl, FesteBefehle.erkenne(befehl) == Aktion.KontaktAnlegen)
        }
    }

    @Test fun einzelneZiffernUndZahlwoerter() {
        assertEquals(nummer, Telefonnummer.ausSprache("null eins zwei drei vier fünf sechs sieben acht neun"))
        assertEquals("021", Telefonnummer.ausSprache("0 zwo 1"))
    }

    @Test fun gruppenUndVorwahl() {
        assertEquals(nummer, Telefonnummer.ausSprache("(012) 34 56-789"))
        assertEquals("001234", Telefonnummer.ausSprache("00 zwölf vierunddreißig"))
        assertEquals("0 1 2, 3 4 5, 6 7 8, 9", Telefonnummer.zumVorlesen(nummer))
    }

    @Test fun plusUndDoppelt() {
        assertEquals("+99122", Telefonnummer.ausSprache("plus neun neun eins doppelt zwei"))
        assertEquals("+99122", Telefonnummer.ausSprache("+99 1 doppelt 2"))
        assertEquals("plus 9 9 1, 2 2", Telefonnummer.zumVorlesen("+99122"))
    }

    @Test fun unvollstaendigeUndMehrdeutigeNummernWerdenAbgelehnt() {
        for (text in listOf("", "plus", "null doppelt", "doppelt zwölf", "null plus eins",
            "null oder eins", "null # zwei", "null und zwei", "plus + 99", "+99 (0) 123", "-123")) {
            assertNull(text, Telefonnummer.ausSprache(text))
        }
    }

    @Test fun namenseingabeUndVergleich() {
        assertTrue(KontaktDialog.gueltigerName("Müster-Alpha 2"))
        for (name in listOf("", "123", "…", "ja", "Nein.", "a\nb")) {
            assertFalse(name, KontaktDialog.gueltigerName(name))
        }
        assertTrue(KontaktDialog.gleicherName("  Müster-Alpha  ", "MUSTER ALPHA"))
        assertTrue(KontaktDialog.gleicherName("Müster Alpha", "Muester Alpha"))
        assertFalse(KontaktDialog.gleicherName("Musterfigur Alpha", "Musterfigur Beta"))
    }

    @Test fun neinWiederholtDieJeweiligeFrageUndJaPrueftNurDenLetztenStand() {
        val dialog = KontaktDialog()
        assertEquals(Schritt.Frage("Wie heißt der Kontakt?"), dialog.start)
        assertTrue(dialog.antwort("123") is Schritt.Frage)
        assertEquals(Schritt.Frage("Ich habe Musterfigur Beta verstanden. Stimmt das?"), dialog.antwort("Musterfigur Beta"))
        assertEquals(dialog.start, dialog.antwort("Nein."))
        assertEquals(Schritt.Frage("Ich habe $testname verstanden. Stimmt das?"), dialog.antwort(testname))
        assertTrue(dialog.antwort("vielleicht") is Schritt.Frage)
        val nummerFrage = Schritt.Frage("Wie lautet die Nummer?")
        assertEquals(nummerFrage, dialog.antwort("Ja."))
        assertTrue(dialog.antwort("000") is Schritt.Frage)
        assertEquals(nummerFrage, dialog.antwort("nein"))
        assertEquals(Schritt.Frage("Ich habe 0 1 2, 3 4 5, 6 7 8, 9 verstanden. Stimmt das?"), dialog.antwort(nummer))
        assertTrue(dialog.antwort("ja oder nein") is Schritt.Frage)
        assertEquals(Schritt.Pruefen(daten), dialog.antwort("ja"))
        assertEquals(Schritt.Ende("Gespeichert"), dialog.rueckgelesen(daten.copy()))
    }

    @Test fun abbruchwortWirktSofortInJederAntwortphase() {
        for (eingabe in listOf("Abbrechen.", "Stopp!", "Stop")) {
            for (anzahl in 0..4) {
                val dialog = KontaktDialog()
                listOf(testname, "ja", nummer, "ja").take(anzahl).forEach { dialog.antwort(it) }
                if (anzahl == 4) dialog.doppelname()
                assertEquals(Schritt.Ende("Kontaktanlage abgebrochen."), dialog.antwort(eingabe))
                assertTrue(dialog.antwort("ja") is Schritt.Ende)
            }
        }
    }

    @Test fun leereAntwortWiederholtDieFrageOhneAbbruch() {
        val dialog = KontaktDialog()
        assertEquals(Schritt.Wiederholen(ansage = false), dialog.antwort("  "))
    }

    @Test fun dreiLeereVersucheBrechenMitHinweisAb() {
        val dialog = KontaktDialog()
        assertEquals(Schritt.Wiederholen(ansage = false), dialog.nichtsVerstanden())
        assertEquals(Schritt.Wiederholen(ansage = true), dialog.antwort(""))
        assertEquals(Schritt.Ende("Ich habe nichts gehört. Kontaktanlage abgebrochen."), dialog.nichtsVerstanden())
    }

    @Test fun verstandeneAntwortSetztDenZaehlerZurueck() {
        val dialog = KontaktDialog()
        dialog.nichtsVerstanden()
        dialog.nichtsVerstanden()
        assertTrue(dialog.antwort(testname) is Schritt.Frage)
        assertEquals(Schritt.Wiederholen(ansage = false), dialog.nichtsVerstanden())
        assertEquals(Schritt.Wiederholen(ansage = true), dialog.nichtsVerstanden())
    }

    @Test fun nameUndNummerLaufenNachJeEinemLeerenVersuchWeiter() {
        val dialog = KontaktDialog()
        assertEquals(Schritt.Wiederholen(ansage = false), dialog.nichtsVerstanden())
        assertEquals(Schritt.Frage("Ich habe $testname verstanden. Stimmt das?"), dialog.antwort(testname))
        assertEquals(Schritt.Frage("Wie lautet die Nummer?"), dialog.antwort("ja"))
        assertEquals(Schritt.Wiederholen(ansage = false), dialog.nichtsVerstanden())
        assertEquals(Schritt.Frage("Ich habe 0 1 2, 3 4 5, 6 7 8, 9 verstanden. Stimmt das?"), dialog.antwort(nummer))
        assertEquals(Schritt.Pruefen(daten), dialog.antwort("ja"))
    }

    @Test fun zeitablaufBeendetDieFrageAuchVorDreiLeerenVersuchen() {
        val dialog = KontaktDialog()
        dialog.nichtsVerstanden()
        assertEquals(Schritt.Ende("Ich habe nichts gehört. Kontaktanlage abgebrochen."), dialog.zeitAbgelaufen())
    }

    @Test fun doppelnameBrauchtEinenNeuenVollstaendigenDialogOderFuehrtZumAbbruch() {
        val dialog = bisZurPruefung()
        val rueckfrage = dialog.doppelname() as Schritt.Frage
        assertTrue(rueckfrage.text.contains("bereits vorhanden"))
        assertEquals(rueckfrage, dialog.antwort("vielleicht"))
        assertEquals(dialog.start, dialog.antwort("ja"))
        assertTrue(dialog.antwort("Musterfigur Beta") is Schritt.Frage)
        assertEquals(Schritt.Frage("Wie lautet die Nummer?"), dialog.antwort("ja"))
        assertTrue(dialog.antwort("ja") is Schritt.Frage)

        val zweiterDialog = bisZurPruefung()
        zweiterDialog.doppelname()
        assertEquals(Schritt.Ende("Kontaktanlage abgebrochen."), zweiterDialog.antwort("nein"))
    }

    @Test fun rueckleseabweichungUndLesefehlerMeldenKeinenErfolg() {
        for (abweichung in listOf(daten.copy(name = "Musterfigur Beta"), daten.copy(nummer = "000"), null)) {
            assertEquals(Schritt.Ende(KontaktDialog.FEHLER), bisZurPruefung().rueckgelesen(abweichung))
        }
    }

    @Test fun abgebrocheneFrageWirdEinmalWiederholtUndGibtDannDasHoerenFrei() {
        val wiederholt = KontaktDialog.frageErneutSprechen(abgebrochen = true, bereitsWiederholt = false)
        assertTrue(wiederholt)
        assertFalse(KontaktDialog.frageErneutSprechen(abgebrochen = true, bereitsWiederholt = wiederholt))
        assertFalse(KontaktDialog.frageErneutSprechen(abgebrochen = false, bereitsWiederholt = wiederholt))
        assertFalse(KontaktDialog.frageErneutSprechen(abgebrochen = false, bereitsWiederholt = false))
    }

    @Test fun fehlerVorMikrofonbereitschaftVerbrauchtKeinenVersuch() {
        val dialog = KontaktDialog()
        repeat(5) {
            assertEquals(Schritt.Wiederholen(ansage = false), dialog.hoerErgebnis("", bereit = false))
        }
        assertEquals(Schritt.Wiederholen(ansage = false), dialog.hoerErgebnis("", bereit = true))
        assertEquals(Schritt.Wiederholen(ansage = false), dialog.hoerErgebnis("", bereit = false))
        assertEquals(Schritt.Wiederholen(ansage = true), dialog.hoerErgebnis("", bereit = true))
        assertTrue(dialog.hoerErgebnis("", bereit = true) is Schritt.Ende)
        assertEquals(KontaktDialog.Abbruchgrund.VERSUCHE, dialog.abbruchgrund)
    }

    @Test fun kontaktprotokollEnthaeltNurDieErgebnislaengeOderLeerkennung() {
        for (eingabe in listOf(testname, nummer, "$testname $nummer")) {
            val zeile = Protokoll.zeile(42, "kontakt_ergebnis", KontaktDialog.ergebnisWerte(eingabe))
            assertEquals("42 kontakt_ergebnis zeichen=${eingabe.length}", zeile)
            assertFalse(zeile.contains(testname))
            assertFalse(zeile.contains(nummer))
        }
        assertEquals("42 kontakt_ergebnis leer=1",
            Protokoll.zeile(42, "kontakt_ergebnis", KontaktDialog.ergebnisWerte("  ")))
    }

    @Test fun bestaetigteNummerWirdNormalisiertGenauEinmalGespeichert() {
        val dialog = KontaktDialog()
        listOf(testname, "ja", "plus neun neun eins doppelt zwei").forEach { dialog.antwort(it) }
        val erwartet = Daten(testname, "+99122")
        assertEquals(Schritt.Pruefen(erwartet), dialog.antwort("ja"))

        val gespeichert = mutableListOf<Daten>()
        val ende = dialog.speichern(
            hat = { true },
            anlegen = {
                gespeichert.add(it)
                SpeicherErgebnis.Gelesen(it)
            },
            fehlerMelden = { error("Unerwarteter Speicherfehler ${it.ereignis}") }
        )

        assertEquals(Schritt.Ende("Gespeichert"), ende)
        assertEquals(listOf(erwartet), gespeichert)
    }

    @Test fun fehlendesRechtNachDerNummerBeendetOhneSchreibversuch() {
        for ((recht, grund) in listOf(
            Recht.KONTAKTE to Speicherfehler.LESERECHT,
            Recht.KONTAKTE_SCHREIBEN to Speicherfehler.SCHREIBRECHT
        )) {
            val fehler = mutableListOf<Speicherfehler>()
            val ende = bisZurPruefung().speichern(
                hat = { it != recht },
                anlegen = { error("Der Anbieter darf hier nicht aufgerufen werden") },
                fehlerMelden = { fehler.add(it) }
            )
            assertEquals(
                Schritt.Ende("Ich darf keine Kontakte speichern, bitte in den Einstellungen erlauben."),
                ende
            )
            assertEquals(listOf(grund), fehler)
        }
    }

    @Test fun entzogenerZugriffBeimSpeichernMeldetDasFehlendeSchreibrecht() {
        var schreibenErlaubt = true
        val fehler = mutableListOf<Speicherfehler>()
        val ende = bisZurPruefung().speichern(
            hat = { it != Recht.KONTAKTE_SCHREIBEN || schreibenErlaubt },
            anlegen = {
                schreibenErlaubt = false
                SpeicherErgebnis.Fehler(Speicherfehler.ZUGRIFF)
            },
            fehlerMelden = { fehler.add(it) }
        )
        assertEquals(Schritt.Ende(Speicherfehler.SCHREIBRECHT.ansage), ende)
        assertEquals(listOf(Speicherfehler.SCHREIBRECHT), fehler)
    }

    @Test fun anbieterfehlerBeendenMitGrundUndOhneKontaktdatenImProtokoll() {
        for (grund in listOf(Speicherfehler.LESEN, Speicherfehler.BATCH, Speicherfehler.RUECKMELDUNG)) {
            val zeilen = mutableListOf<String>()
            val ende = bisZurPruefung().speichern(
                hat = { true },
                anlegen = { SpeicherErgebnis.Fehler(grund) },
                fehlerMelden = { zeilen.add(Protokoll.zeile(42, it.ereignis)) }
            )
            assertEquals(Schritt.Ende(grund.ansage), ende)
            assertEquals(listOf("42 ${grund.ereignis}"), zeilen)
            assertFalse(zeilen.single().contains(testname))
            assertFalse(zeilen.single().contains(nummer))
        }
    }

    @Test fun kontaktDialogSprichtBisZurSpeicherbestaetigungMitGenauEinerStimme() {
        for (stoerung in listOf("keine", "vor Harper", "nach Harper")) {
            val dialog = KontaktDialog()
            val ausgabe = mutableListOf<Pair<String, String>>()
            val gespeichert = mutableListOf<Daten>()

            fun sprechen(text: String) {
                val harper = StimmeKern.harperWiedergeben(spielen = { begonnen ->
                    if (stoerung == "vor Harper") throw IOException("kein Netz")
                    begonnen()
                    ausgabe.add("Harper" to text)
                    if (stoerung == "nach Harper") throw IOException("AudioTrack")
                }, fehler = {})
                if (!harper) ausgabe.add("Android" to text)
            }

            val fragen = listOf(dialog.start) +
                listOf(testname, "ja", nummer).map { dialog.antwort(it) as Schritt.Frage }
            fragen.forEach { sprechen(it.text) }
            assertEquals(Schritt.Pruefen(daten), dialog.antwort("ja"))
            assertTrue(gespeichert.isEmpty())

            val ende = dialog.speichern(
                hat = { true },
                anlegen = {
                    gespeichert.add(it)
                    SpeicherErgebnis.Gespeichert
                },
                fehlerMelden = { error(it.ereignis) }
            ) as Schritt.Ende
            assertEquals(listOf(daten), gespeichert)
            sprechen(ende.text)

            val stimme = if (stoerung == "vor Harper") "Android" else "Harper"
            assertEquals((fragen.map { it.text } + "Gespeichert").map { stimme to it }, ausgabe)
        }
    }

    @Test fun produktiverKontaktpfadNutztGemeinsameAusgabeUndEinenReinenSchreibbatch() {
        val wurzel = generateSequence(File("").absoluteFile) { it.parentFile }
            .map { File(it, "app/src/main/java/com/robertanrob/handyassistent/android") }
            .first { it.isDirectory }
        val assistent = File(wurzel, "Assistent.kt").readText()
        val ansage = assistent.substringAfter("private fun kontaktAnsage(").substringBefore("private fun kontaktHoerstartPlanen(")
        val schritte = assistent.substringAfter("private fun kontaktSchritt(").substringBefore("private fun kontaktFrageSprechen(")
        assertEquals(1, Regex("""sprecher[.]sprich[(]text[)]""").findAll(ansage).count())
        assertTrue(schritte.contains("sage(schritt.text)"))
        assertTrue(schritte.indexOf("KontaktSpeicher(context.contentResolver).anlegen(daten)") in
            0 until schritte.indexOf("KontakteLeser.lese(context)"))

        val speicher = File(wurzel, "KontaktSpeicher.kt").readText()
        assertFalse(speicher.contains("newAssertQuery"))
        assertEquals(1, Regex("""resolver[.]applyBatch[(]""").findAll(speicher).count())
        assertTrue(speicher.contains("ergebnisse.any { it.uri == null }"))
        assertTrue(File(wurzel, "Sprecher.kt").readText().contains("StimmeKern.harperWiedergeben"))
    }

    private fun bisZurPruefung() = KontaktDialog().apply {
        antwort(testname)
        antwort("ja")
        antwort(nummer)
        assertEquals(Schritt.Pruefen(daten), antwort("ja"))
    }
}
