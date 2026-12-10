package com.robertanrob.handyassistent.logik

import java.util.Random
import java.util.logging.Level
import java.util.logging.Logger

/** Auswertung des Tests wie am PC: Entprellung je Aufnahme frisch, pro Ruf höchstens ein Treffer, im Hintergrund jeder Kandidat ein Fehlalarm. */
object WeckwortTestAuswertung {
    const val RATE = 16000
    const val SCHRITT = 1280
    const val FENSTER = 32000
    const val VORLAUF = 30720
    const val SPERRE_S = 2.0
    const val TEST_RUFE = 10
    const val TEST_RUF_SAMPLES = 38400
    const val HINTERGRUND_SAMPLES = 320000

    /** Links 30720 Nullen ergänzen, damit schon der Anfang der Aufnahme in einem vollen Fenster liegt. */
    fun gepolstert(audio: ShortArray): ShortArray {
        val aus = ShortArray(VORLAUF + audio.size)
        System.arraycopy(audio, 0, aus, VORLAUF, audio.size)
        return aus
    }

    fun fensterZahl(laenge: Int): Int = if (laenge < FENSTER) 0 else (laenge - FENSTER) / SCHRITT + 1

    /** Fensterindizes der bestätigten Kandidaten: zwei Fenster in Folge ab der Schwelle, danach 2 s Sperre. */
    fun kandidaten(scores: List<Double>, schwelle: Double): List<Int> {
        val treffer = ArrayList<Int>()
        var zaehler = 0
        var letzte = Double.NEGATIVE_INFINITY
        for ((i, p) in scores.withIndex()) {
            if (p < schwelle) {
                zaehler = 0
                continue
            }
            zaehler++
            val jetzt = i.toDouble() * SCHRITT / RATE
            if (zaehler >= 2 && jetzt - letzte >= SPERRE_S) {
                treffer.add(i)
                letzte = jetzt
                zaehler = 0
            }
        }
        return treffer
    }

    /** Ein Einzelruf zählt höchstens einmal. */
    fun testRuf(scores: List<Double>, schwelle: Double): Boolean = kandidaten(scores, schwelle).isNotEmpty()

    /** Anzahl der Fehlalarme in der Hintergrundaufnahme. */
    fun testHintergrund(scores: List<Double>, schwelle: Double): Int = kandidaten(scores, schwelle).size

    data class Ergebnis(val treffer: Int, val rufe: Int, val fehlalarme: Int) {
        val urteil: String get() = EigenesWeckwort.urteil(treffer, fehlalarme)

        /** Zum Beispiel "7 von 10 erkannt, 1 Fehlalarm. Ordentlich." */
        fun text(): String =
            "$treffer von $rufe erkannt, $fehlalarme ${if (fehlalarme == 1) "Fehlalarm" else "Fehlalarme"}. " +
                urteil.replaceFirstChar { it.uppercase() } + "."
    }

    fun auswerten(rufScores: List<List<Double>>, hintergrund: List<Double>, schwelle: Double): Ergebnis =
        Ergebnis(rufScores.count { testRuf(it, schwelle) }, rufScores.size, testHintergrund(hintergrund, schwelle))
}

/** Training aus den Aufnahmen, ohne Android: Positive aus Original und Varianten der Rufe, Negative aus der Gegenaufnahme. */
object EigenesWeckwortTraining {
    private val log: Logger = Logger.getLogger("EigenesWeckwortTraining")
    const val SEED = 42L

    /**
     * [negativeReihe] bildet aus dem Gegenbeispiel alle Fenster im Schritt 1280 (schnell über OnnxMerkmalsQuelle.merkmaleReihe).
     * [fortschritt] wird vom Rechenfaden aus aufgerufen; der Aufrufer reicht es an die Ansage weiter.
     */
    fun trainiere(
        wort: String,
        rufe: List<ShortArray>,
        gegenbeispiel: ShortArray,
        merkmale: MerkmalsQuelle,
        negativeReihe: (ShortArray) -> List<DoubleArray>,
        fortschritt: (String) -> Unit = {}
    ): EigenesWeckwortModell {
        try {
            val zufall = Random(SEED)
            val positive = ArrayList<DoubleArray>()
            fortschritt("Ich verarbeite deine Rufe.")
            for (ruf in rufe) {
                for (fenster in EigenesWeckwort.varianten(ruf, zufall)) positive.add(merkmale.merkmale(fenster))
            }
            fortschritt("Ich verarbeite die Aufnahme ohne dein Wort.")
            val negative = negativeReihe(gegenbeispiel)
            fortschritt("Ich lerne jetzt dein Wort.")
            return EigenesWeckwort.trainiere(wort, positive, negative)
        } catch (e: Exception) {
            log.log(Level.WARNING, "Training fehlgeschlagen: ${e.javaClass.simpleName}")
            throw e
        }
    }
}

/**
 * Der Ablauf zum Trainieren des eigenen Weckworts als Zustandsautomat, ohne Android. Jeder Schritt liefert den Text, der gesprochen wird
 * (der Nutzer liest nichts): kurzes Deutsch, ein bis zwei Sätze. Die Aufnahmen selbst hält der Aufrufer nur im Arbeitsspeicher;
 * der Automat prüft sie nur und zählt.
 */
class EigenesWeckwortAblauf {
    data class Schritt(val phase: AblaufPhase, val text: String)

    companion object {
        const val MIN_RUFE = 2
        const val ZIEL_RUFE = 4
        const val MAX_RUFE = 10
        const val RUF_SAMPLES = 32000
        const val GEGEN_SAMPLES = 320000
        const val MIN_GEGEN_SAMPLES = 160000
        const val MAX_NAME = 40

        const val HINTERGRUND_ANSAGE = "Jetzt kommen 20 Sekunden ohne dein Wort. Nach dem Piepton sprichst du über etwas anderes."
        fun testRufAnsage(n: Int): String = "Ruf $n. Sag dein Wort."

        /** Ansage im Ablauf: Während einer automatischen Folge kommt der Piepton von selbst, sonst erst nach dem Tippen. */
        const val RUF_VORSCHAU = "Tippe auf Ruf aufnehmen. Danach kommt ein Piepton, dann sprichst du dein Wort."

        fun namenGueltig(text: String): Boolean = text.trim().any { it.isLetterOrDigit() }

        fun ergebnisText(treffer: Int, fehlalarme: Int, rufe: Int = WeckwortTestAuswertung.TEST_RUFE): String =
            WeckwortTestAuswertung.Ergebnis(treffer, rufe, fehlalarme).text()
    }

    var phase: AblaufPhase = AblaufPhase.NAME
        private set
    var wort: String = ""
        private set
    var rufe: Int = 0
        private set
    var gegenbeispielDa: Boolean = false
        private set
    var ergebnis: WeckwortTestAuswertung.Ergebnis? = null
        private set
    private var aktuellerText = ""

    private fun setze(neu: AblaufPhase, text: String): Schritt {
        phase = neu
        aktuellerText = text
        return Schritt(neu, text)
    }

    private fun hinweis(text: String): Schritt {
        aktuellerText = text
        return Schritt(phase, text)
    }

    private fun falschePhase(): Schritt = Schritt(phase, "Das geht gerade nicht. $aktuellerText")

    private fun nichtsGehoert(audio: ShortArray) = audio.all { it.toInt() == 0 }

    /** Beginnt von vorn und fragt nach dem Wort. */
    fun start(): Schritt {
        wort = ""
        rufe = 0
        gegenbeispielDa = false
        ergebnis = null
        return setze(AblaufPhase.NAME, "Wie soll dein Weckwort heißen? Sprich oder tippe das Wort ins Feld Name des Weckworts. Tippe danach auf Weiter.")
    }

    /** Der zuletzt gesprochene Text, zum erneuten Vorlesen. */
    fun wiederholen(): Schritt = Schritt(phase, aktuellerText)

    fun nameGenannt(text: String): Schritt {
        if (phase != AblaufPhase.NAME) return falschePhase()
        val w = text.trim().trimEnd('.', '!', '?', ',').trim().take(MAX_NAME)
        if (!namenGueltig(w)) return hinweis("Das habe ich nicht verstanden. Sprich oder tippe das Wort noch einmal und tippe auf Weiter.")
        wort = w
        return setze(AblaufPhase.RUFE, "Dein Weckwort ist $w. $RUF_VORSCHAU")
    }

    /** Wie viele Rufe ein Tippen auf "Ruf aufnehmen" nacheinander aufnimmt: erst bis zum Ziel, beim Nachtrainieren zwei weitere. */
    fun rufZiel(): Int = if (gegenbeispielDa) minOf(rufe + 2, MAX_RUFE) else ZIEL_RUFE

    fun rufAufgenommen(audio: ShortArray): Schritt {
        if (phase != AblaufPhase.RUFE) return falschePhase()
        if (nichtsGehoert(audio)) return hinweis("Ich habe nichts gehört. Tippe auf Ruf aufnehmen und versuche es noch einmal.")
        if (rufe >= MAX_RUFE) return hinweis("Mehr als $MAX_RUFE Rufe brauche ich nicht. Tippe auf Weiter.")
        rufe++
        val text = when {
            rufe < ZIEL_RUFE -> "Ruf $rufe von $ZIEL_RUFE aufgenommen."
            rufe == ZIEL_RUFE -> "Ruf $rufe von $ZIEL_RUFE aufgenommen. Das ist genug."
            else -> "Ruf $rufe aufgenommen. Das ist mehr als genug."
        }
        return hinweis(text)
    }

    /** Weiter von den Rufen: erst das Gegenbeispiel, beim Nachtrainieren gleich das Lernen. */
    fun weiter(): Schritt {
        if (phase != AblaufPhase.RUFE) return falschePhase()
        if (rufe < MIN_RUFE) return hinweis("Ich brauche mindestens $MIN_RUFE Rufe. Tippe auf Ruf aufnehmen.")
        return if (gegenbeispielDa) setze(AblaufPhase.TRAINIEREN, "Ich lerne dein Wort neu. Das dauert einen Moment.")
        else setze(AblaufPhase.GEGENBEISPIEL, "$rufe Rufe aufgenommen. " + gegenText())
    }

    private fun gegenText() =
        "Tippe auf 20 Sekunden aufnehmen. Danach kommt ein Piepton, dann sprichst du 20 Sekunden ganz normal, ohne dein Weckwort."

    fun gegenbeispielAufgenommen(audio: ShortArray): Schritt {
        if (phase != AblaufPhase.GEGENBEISPIEL) return falschePhase()
        if (audio.size < MIN_GEGEN_SAMPLES) return hinweis("Die Aufnahme war zu kurz, bitte nochmal.")
        if (nichtsGehoert(audio)) return hinweis("Ich habe nichts gehört, bitte nochmal.")
        gegenbeispielDa = true
        return setze(AblaufPhase.TRAINIEREN, "Danke. Ich lerne jetzt dein Wort. Das dauert einen Moment.")
    }

    fun trainingFertig(): Schritt {
        if (phase != AblaufPhase.TRAINIEREN) return falschePhase()
        // Der Test startet danach von selbst; die Taste Test starten gilt nur für einen neuen Versuch.
        return setze(AblaufPhase.TEST, "Training fertig. Jetzt kommt der Test. Sag nach jedem Piepton dein Wort.")
    }

    fun trainingFehlgeschlagen(): Schritt {
        if (phase != AblaufPhase.TRAINIEREN) return falschePhase()
        gegenbeispielDa = false
        return setze(AblaufPhase.GEGENBEISPIEL, "Das Lernen hat nicht geklappt. " + gegenText())
    }

    fun testErgebnis(treffer: Int, fehlalarme: Int, rufeImTest: Int = WeckwortTestAuswertung.TEST_RUFE): Schritt {
        if (phase != AblaufPhase.TEST) return falschePhase()
        val e = WeckwortTestAuswertung.Ergebnis(treffer, rufeImTest, fehlalarme)
        ergebnis = e
        return setze(AblaufPhase.ERGEBNIS, e.text() + " Tippe auf Übernehmen, Nachtrainieren oder Verwerfen.")
    }

    fun uebernehmen(): Schritt {
        if (phase != AblaufPhase.ERGEBNIS) return falschePhase()
        return setze(AblaufPhase.UEBERNOMMEN, "Dein Weckwort $wort ist übernommen. Ich höre jetzt darauf.")
    }

    fun verwerfen(): Schritt {
        if (phase != AblaufPhase.ERGEBNIS) return falschePhase()
        return setze(AblaufPhase.ABGEBROCHEN, "Verworfen. Dein bisheriges Weckwort bleibt.")
    }

    /** Nachtrainieren: weitere Rufe oder ein neues Gegenbeispiel hinzufügen, dann erneut lernen. */
    fun nachtrainieren(mitGegenbeispiel: Boolean): Schritt {
        if (phase != AblaufPhase.ERGEBNIS) return falschePhase()
        if (!mitGegenbeispiel && rufe < MAX_RUFE) {
            return setze(AblaufPhase.RUFE, "Ich nehme zwei weitere Rufe auf. $RUF_VORSCHAU")
        }
        return setze(AblaufPhase.GEGENBEISPIEL, gegenText())
    }

    fun abbrechen(): Schritt {
        if (phase == AblaufPhase.UEBERNOMMEN || phase == AblaufPhase.ABGEBROCHEN) return falschePhase()
        return setze(AblaufPhase.ABGEBROCHEN, "Abgebrochen. Dein bisheriges Weckwort bleibt.")
    }
}

enum class AblaufPhase { NAME, RUFE, GEGENBEISPIEL, TRAINIEREN, TEST, ERGEBNIS, UEBERNOMMEN, ABGEBROCHEN }
