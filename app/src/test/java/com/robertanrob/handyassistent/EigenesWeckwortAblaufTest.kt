package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.AblaufPhase
import com.robertanrob.handyassistent.logik.EigenesWeckwort
import com.robertanrob.handyassistent.logik.EigenesWeckwortAblauf
import com.robertanrob.handyassistent.logik.EigenesWeckwortTraining
import com.robertanrob.handyassistent.logik.KontaktDialog
import com.robertanrob.handyassistent.logik.MerkmalsQuelle
import com.robertanrob.handyassistent.logik.Netzsuche
import com.robertanrob.handyassistent.logik.PersoenlicheEinrichtung
import com.robertanrob.handyassistent.logik.WeckwortAuswahl
import com.robertanrob.handyassistent.logik.WeckwortTestAuswertung
import java.util.Random
import org.junit.Assert.*
import org.junit.Test

class EigenesWeckwortAblaufTest {
    private fun laut(n: Int) = ShortArray(n) { 1000 }
    private fun stille(n: Int) = ShortArray(n)

    private fun bisRufe(a: EigenesWeckwortAblauf, anzahl: Int) {
        a.start()
        a.nameGenannt("Computer")
        repeat(anzahl) { a.rufAufgenommen(laut(EigenesWeckwortAblauf.RUF_SAMPLES)) }
    }

    private fun bisTest(a: EigenesWeckwortAblauf) {
        bisRufe(a, 2)
        a.weiter()
        a.gegenbeispielAufgenommen(laut(EigenesWeckwortAblauf.GEGEN_SAMPLES))
        a.trainingFertig()
    }

    // Punkt 1: Zustandsautomat
    @Test fun ablaufVomNamenBisZurUebernahme() {
        val a = EigenesWeckwortAblauf()
        assertEquals(AblaufPhase.NAME, a.start().phase)
        // ungültiger Name bleibt in NAME
        assertEquals(AblaufPhase.NAME, a.nameGenannt("  ?! ").phase)
        assertEquals(AblaufPhase.NAME, a.nameGenannt("").phase)
        val r = a.nameGenannt("  Computer. ")
        assertEquals(AblaufPhase.RUFE, r.phase)
        assertEquals("Computer", a.wort)
        assertTrue(r.text.contains("Computer"))
        // weiter ohne genug Rufe geht nicht
        assertEquals(AblaufPhase.RUFE, a.weiter().phase)
        assertEquals(AblaufPhase.RUFE, a.rufAufgenommen(stille(32000)).phase)
        assertEquals(0, a.rufe)
        assertTrue(a.rufAufgenommen(laut(32000)).text.contains("1 von 4"))
        assertEquals(AblaufPhase.RUFE, a.weiter().phase)
        assertEquals(1, a.rufe)
        assertTrue(a.rufAufgenommen(laut(32000)).text.contains("2 von 4"))
        val g = a.weiter()
        assertEquals(AblaufPhase.GEGENBEISPIEL, g.phase)
        assertTrue(g.text.contains("20 Sekunden"))
        // Gegenbeispiel zu kurz, still, dann gut
        val kurz = a.gegenbeispielAufgenommen(laut(159999))
        assertEquals(AblaufPhase.GEGENBEISPIEL, kurz.phase)
        assertTrue(kurz.text.contains("zu kurz"))
        assertEquals(AblaufPhase.GEGENBEISPIEL, a.gegenbeispielAufgenommen(stille(160000)).phase)
        assertEquals(AblaufPhase.TRAINIEREN, a.gegenbeispielAufgenommen(laut(160000)).phase)
        assertTrue(a.gegenbeispielDa)
        assertEquals(AblaufPhase.TEST, a.trainingFertig().phase)
        val e = a.testErgebnis(7, 1)
        assertEquals(AblaufPhase.ERGEBNIS, e.phase)
        assertTrue(e.text.startsWith("7 von 10 erkannt, 1 Fehlalarm. Ordentlich."))
        val u = a.uebernehmen()
        assertEquals(AblaufPhase.UEBERNOMMEN, u.phase)
        assertTrue(u.text.contains("Computer"))
    }

    @Test fun nachVierRufenSagtDieAnsageEsIstGenug() {
        val a = EigenesWeckwortAblauf()
        bisRufe(a, 3)
        assertFalse(a.wiederholen().text.contains("genug"))
        a.rufAufgenommen(laut(32000))
        assertTrue(a.wiederholen().text.contains("genug"))
        assertTrue(a.wiederholen().text.contains("4 von 4"))
        a.rufAufgenommen(laut(32000))
        assertEquals(5, a.rufe)
        repeat(10) { a.rufAufgenommen(laut(32000)) }
        assertEquals(EigenesWeckwortAblauf.MAX_RUFE, a.rufe)
    }

    @Test fun nachtrainierenFuegtRufeOderGegenbeispielHinzu() {
        val a = EigenesWeckwortAblauf()
        bisTest(a)
        a.testErgebnis(4, 2)
        assertTrue(a.wiederholen().text.contains("Noch unsicher"))
        // weitere Rufe: danach geht es ohne neues Gegenbeispiel direkt zum Lernen
        assertEquals(AblaufPhase.RUFE, a.nachtrainieren(mitGegenbeispiel = false).phase)
        a.rufAufgenommen(laut(32000))
        assertEquals(3, a.rufe)
        assertEquals(AblaufPhase.TRAINIEREN, a.weiter().phase)
        a.trainingFertig()
        a.testErgebnis(9, 0)
        // neues Gegenbeispiel
        assertEquals(AblaufPhase.GEGENBEISPIEL, a.nachtrainieren(mitGegenbeispiel = true).phase)
        assertEquals(AblaufPhase.TRAINIEREN, a.gegenbeispielAufgenommen(laut(320000)).phase)
    }

    @Test fun verwerfenUndAbbrechenUndFalscheEreignisse() {
        val a = EigenesWeckwortAblauf()
        bisTest(a)
        a.testErgebnis(10, 0)
        assertEquals(AblaufPhase.ABGEBROCHEN, a.verwerfen().phase)
        // Endzustand: nichts geht mehr
        assertEquals(AblaufPhase.ABGEBROCHEN, a.uebernehmen().phase)
        assertEquals(AblaufPhase.ABGEBROCHEN, a.abbrechen().phase)

        val b = EigenesWeckwortAblauf()
        b.start()
        // Ereignisse aus der falschen Phase ändern nichts
        assertEquals(AblaufPhase.NAME, b.rufAufgenommen(laut(10)).phase)
        assertEquals(AblaufPhase.NAME, b.weiter().phase)
        assertEquals(AblaufPhase.NAME, b.uebernehmen().phase)
        assertEquals(AblaufPhase.NAME, b.trainingFertig().phase)
        assertEquals(AblaufPhase.ABGEBROCHEN, b.abbrechen().phase)
        assertTrue(b.abbrechen().text.isNotBlank())

        val c = EigenesWeckwortAblauf()
        bisRufe(c, 2)
        assertEquals(AblaufPhase.ABGEBROCHEN, c.abbrechen().phase)
    }

    @Test fun fehlgeschlagenesTrainingFuehrtZumGegenbeispielZurueck() {
        val a = EigenesWeckwortAblauf()
        bisRufe(a, 2)
        a.weiter()
        a.gegenbeispielAufgenommen(laut(160000))
        val s = a.trainingFehlgeschlagen()
        assertEquals(AblaufPhase.GEGENBEISPIEL, s.phase)
        assertFalse(a.gegenbeispielDa)
        assertTrue(s.text.contains("nicht geklappt"))
    }

    @Test fun textHatKeineTelefonnummerAehnlicheFolge() {
        val a = EigenesWeckwortAblauf()
        val texte = mutableListOf(a.start().text, a.nameGenannt("Computer").text, EigenesWeckwortAblauf.HINTERGRUND_ANSAGE,
            EigenesWeckwortAblauf.testRufAnsage(10), EigenesWeckwortAblauf.ergebnisText(10, 0))
        for (i in 1..4) texte.add(a.rufAufgenommen(laut(10)).text)
        texte.add(a.weiter().text)
        val muster = Regex("""(?<!\w)(?:\+\d{1,3}|00\d{1,3}|0)[\d ()/-]{7,}\d\b""")
        for (t in texte) {
            assertFalse(t, muster.containsMatchIn(t))
            assertTrue(t, t.isNotBlank())
            assertTrue(t, t.count { it == '.' || it == '?' } in 1..3)
        }
    }

    // Stufe 2b-3: Ansagen nennen die Taste, die Folge läuft mit einem Tippen
    @Test fun ansagenNennenDieTasteUndVersprechenKeinenFruehenPiepton() {
        val a = EigenesWeckwortAblauf()
        val name = a.start().text
        assertTrue(name, name.contains("Weiter"))
        val rufe = a.nameGenannt("Computer").text
        assertTrue(rufe, rufe.contains("Tippe auf Ruf aufnehmen"))
        assertTrue(rufe, rufe.indexOf("Tippe auf Ruf aufnehmen") < rufe.indexOf("Piepton"))
        repeat(4) { a.rufAufgenommen(laut(32000)) }
        val gegen = a.weiter()
        assertEquals(AblaufPhase.GEGENBEISPIEL, gegen.phase)
        assertTrue(gegen.text, gegen.text.contains("4 Rufe aufgenommen"))
        assertTrue(gegen.text, gegen.text.contains("Tippe auf 20 Sekunden aufnehmen"))
        assertTrue(gegen.text, gegen.text.indexOf("Tippe auf") < gegen.text.indexOf("Piepton"))
        a.gegenbeispielAufgenommen(laut(320000))
        val test = a.trainingFertig()
        // Der Test startet von selbst: die Vorwarnung verlangt kein Tippen
        assertEquals("Training fertig. Jetzt kommt der Test. Sag nach jedem Piepton dein Wort.", test.text)
        assertFalse(test.text.contains("Tippe"))
        val ergebnis = a.testErgebnis(8, 0)
        assertTrue(ergebnis.text, ergebnis.text.endsWith("Tippe auf Übernehmen, Nachtrainieren oder Verwerfen."))
        assertTrue(ergebnis.text, ergebnis.text.startsWith("8 von 10 erkannt, 0 Fehlalarme. Ordentlich."))
        assertEquals(AblaufPhase.RUFE, a.nachtrainieren(mitGegenbeispiel = false).phase)
        assertTrue(a.wiederholen().text.contains("Tippe auf Ruf aufnehmen"))
    }

    @Test fun einTippenNimmtVierRufeAufUndNachtrainierenZweiWeitere() {
        val a = EigenesWeckwortAblauf()
        a.start()
        a.nameGenannt("Computer")
        assertEquals(EigenesWeckwortAblauf.ZIEL_RUFE, a.rufZiel())
        // so läuft die automatische Folge: Rufe aufnehmen, bis das Ziel erreicht ist, dann weiter
        val ziel = a.rufZiel()
        while (a.rufe < ziel) a.rufAufgenommen(laut(32000))
        assertEquals(4, a.rufe)
        assertEquals(AblaufPhase.GEGENBEISPIEL, a.weiter().phase)
        a.gegenbeispielAufgenommen(laut(320000))
        a.trainingFertig()
        a.testErgebnis(5, 1)
        a.nachtrainieren(mitGegenbeispiel = false)
        // das Ziel wird einmal beim Tippen bestimmt, nicht nach jedem Ruf neu
        val zweitesZiel = a.rufZiel()
        assertEquals(6, zweitesZiel)
        while (a.rufe < zweitesZiel) a.rufAufgenommen(laut(32000))
        assertEquals(6, a.rufe)
        // beim Nachtrainieren geht es nach den Rufen gleich zum Lernen
        assertEquals(AblaufPhase.TRAINIEREN, a.weiter().phase)
        a.trainingFertig()
        a.testErgebnis(5, 1)
        a.nachtrainieren(mitGegenbeispiel = false)
        repeat(4) { a.rufAufgenommen(laut(32000)) }
        assertEquals(EigenesWeckwortAblauf.MAX_RUFE, a.rufe)
        assertEquals(EigenesWeckwortAblauf.MAX_RUFE, a.rufZiel())
    }

    @Test fun stilleRufHaeltDieFolgeAnUndNenntDieTaste() {
        val a = EigenesWeckwortAblauf()
        bisRufe(a, 1)
        val s = a.rufAufgenommen(stille(32000))
        assertEquals(1, a.rufe)
        assertTrue(s.text, s.text.contains("Tippe auf Ruf aufnehmen"))
        assertEquals(AblaufPhase.RUFE, s.phase)
        assertTrue(a.weiter().text.contains("Tippe auf Ruf aufnehmen"))
    }

    // Punkt 2: Testauswertung
    @Test fun ergebnisTextFormate() {
        assertEquals("7 von 10 erkannt, 1 Fehlalarm. Ordentlich.", EigenesWeckwortAblauf.ergebnisText(7, 1))
        assertEquals("9 von 10 erkannt, 0 Fehlalarme. Sehr gut.", EigenesWeckwortAblauf.ergebnisText(9, 0))
        assertEquals("3 von 10 erkannt, 2 Fehlalarme. Noch unsicher, bitte nachtrainieren.", EigenesWeckwortAblauf.ergebnisText(3, 2))
    }

    private fun folge(laenge: Int, hoch: Set<Int>) = List(laenge) { if (it in hoch) 0.9 else 0.1 }

    @Test fun kandidatBeiZweiFensternInFolge() {
        assertEquals(listOf(11), WeckwortTestAuswertung.kandidaten(folge(40, setOf(10, 11)), 0.5))
        // ein einzelnes Fenster genügt nicht, ein Loch setzt den Zähler zurück
        assertTrue(WeckwortTestAuswertung.kandidaten(folge(40, setOf(10)), 0.5).isEmpty())
        assertTrue(WeckwortTestAuswertung.kandidaten(folge(40, setOf(10, 12, 14)), 0.5).isEmpty())
        // gleich der Schwelle zählt
        assertEquals(listOf(1), WeckwortTestAuswertung.kandidaten(listOf(0.5, 0.5, 0.1), 0.5))
    }

    @Test fun sperrzeitVonZweiSekunden() {
        // Fenster 11 = 0,88 s; Paar 30/31 liegt 1,6 s danach und wird gesperrt; Paar 39/40 liegt 2,32 s danach
        val scores = folge(60, setOf(10, 11, 30, 31, 39, 40))
        assertEquals(listOf(11, 40), WeckwortTestAuswertung.kandidaten(scores, 0.5))
        // Dauerhoch: nach dem Treffer wieder nur im Abstand von mindestens 2 s
        val dauer = WeckwortTestAuswertung.kandidaten(List(100) { 0.9 }, 0.5)
        assertEquals(1, dauer[0])
        for (i in 1 until dauer.size) assertTrue((dauer[i] - dauer[i - 1]) * 0.08 >= 2.0 - 1e-9)
    }

    @Test fun rufZaehltEinmalUndHintergrundZaehltJedenFehlalarm() {
        val doppelt = folge(40, setOf(10, 11, 12, 13, 14, 15, 16))
        assertTrue(WeckwortTestAuswertung.testRuf(doppelt, 0.5))
        assertEquals(1, WeckwortTestAuswertung.kandidaten(folge(40, setOf(10, 11, 12, 13, 14)), 0.5).size)
        assertFalse(WeckwortTestAuswertung.testRuf(folge(40, emptySet()), 0.5))
        assertEquals(2, WeckwortTestAuswertung.testHintergrund(folge(250, setOf(20, 21, 100, 101)), 0.5))
        assertEquals(0, WeckwortTestAuswertung.testHintergrund(folge(250, emptySet()), 0.5))
        // Entprellung ist je Aufnahme frisch: dieselbe Folge liefert zweimal denselben Treffer
        val r = WeckwortTestAuswertung.auswerten(List(10) { if (it < 7) folge(30, setOf(5, 6)) else folge(30, emptySet()) },
            folge(250, setOf(50, 51)), 0.5)
        assertEquals(7, r.treffer)
        assertEquals(10, r.rufe)
        assertEquals(1, r.fehlalarme)
        assertEquals("7 von 10 erkannt, 1 Fehlalarm. Ordentlich.", r.text())
    }

    @Test fun auffuellenUndFensterzahl() {
        val ruf = ShortArray(WeckwortTestAuswertung.TEST_RUF_SAMPLES) { 7 }
        val g = WeckwortTestAuswertung.gepolstert(ruf)
        assertEquals(69120, g.size)
        assertEquals(0, g[30719].toInt())
        assertEquals(7, g[30720].toInt())
        assertEquals(30, WeckwortTestAuswertung.fensterZahl(g.size))
        assertEquals(250, WeckwortTestAuswertung.fensterZahl(WeckwortTestAuswertung.gepolstert(ShortArray(WeckwortTestAuswertung.HINTERGRUND_SAMPLES)).size))
        assertEquals(0, WeckwortTestAuswertung.fensterZahl(31999))
    }

    // Punkt 5: Training aus den Aufnahmen (reine Rechnung, ohne ONNX)
    @Test fun trainingAusAufnahmenTrenntRufeVomGegenbeispiel() {
        val n = EigenesWeckwort.MERKMALE
        val quelle = object : MerkmalsQuelle {
            var aufrufe = 0
            override fun merkmale(fenster: ShortArray): DoubleArray {
                aufrufe++
                return DoubleArray(n) { 2.0 + fenster[it % 100] / 32768.0 }
            }
        }
        val zufall = Random(5)
        val negative = List(20) { DoubleArray(n) { -2.0 + zufall.nextGaussian() * 0.05 } }
        var gegenAufrufe = 0
        val meldungen = mutableListOf<String>()
        val rufe = List(2) { ShortArray(32000) { 1000 } }
        val gegen = ShortArray(320000) { 1 }
        val m = EigenesWeckwortTraining.trainiere("Computer", rufe, gegen, quelle, { audio ->
            gegenAufrufe++
            assertSame(gegen, audio)
            negative
        }, { meldungen.add(it) })
        assertEquals(10, quelle.aufrufe)
        assertEquals(1, gegenAufrufe)
        assertEquals(3, meldungen.size)
        assertEquals("Computer", m.wort)
        assertTrue(EigenesWeckwort.wahrscheinlichkeit(m, DoubleArray(n) { 2.0 }) >= 0.5)
        assertTrue(EigenesWeckwort.wahrscheinlichkeit(m, negative[0]) < 0.5)
    }

    // Punkt 6: eigener Name statt der drei festen Stellen
    @Test fun eigenerNameImKontaktDialogUndInDerEinrichtung() {
        val ohne = KontaktDialog().antwort("Computer abbrechen")
        assertFalse(ohne is KontaktDialog.Schritt.Ende)
        val mit = KontaktDialog()
        val s = mit.antwort("Computer abbrechen", eigenerName = "Computer")
        assertTrue(s is KontaktDialog.Schritt.Ende)
        assertEquals(KontaktDialog.Abbruchgrund.WORT, mit.abbruchgrund)
        val fest = KontaktDialog().antwort("Alexa abbrechen")
        assertTrue(fest is KontaktDialog.Schritt.Ende)

        val frage = PersoenlicheEinrichtung.WECKWORT.frage(WeckwortAuswahl.ALEXA, "Computer")
        assertTrue(frage.contains("Computer"))
        assertFalse(frage.contains("Alexa"))
        assertTrue(PersoenlicheEinrichtung.WECKWORT.frage(WeckwortAuswahl.ALEXA).contains("Alexa"))
        assertEquals(PersoenlicheEinrichtung.NAME.frage, PersoenlicheEinrichtung.NAME.frage(WeckwortAuswahl.ALEXA, "Computer"))
    }

    @Test fun netzsucheSchneidetDenEigenenNamenAb() {
        val bodies = mutableListOf<String>()
        val fund = Netzsuche.abrufen("Computer, wer wird Meister", "Mittwoch", false, "", 1_000_000L, { 0L },
            { body, _ ->
                bodies.add(body)
                """{"choices":[{"message":{"content":"Der FC."}}]}"""
            }, {}, WeckwortAuswahl.ALEXA, "Computer")
        assertNotNull(fund)
        assertTrue(bodies[0].contains("wer wird Meister"))
        assertFalse(bodies[0].contains("Computer"))
    }
}
