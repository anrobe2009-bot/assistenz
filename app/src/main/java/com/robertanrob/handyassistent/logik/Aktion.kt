package com.robertanrob.handyassistent.logik

/** Was der Assistent auf einen Satz hin tut. Entsteht aus festen Befehlen oder aus Werkzeugaufrufen des Sprachmodells. */
sealed class Aktion {
    data object KontaktAnlegen : Aktion()
    data class AnredeSetzen(val name: String) : Aktion()
    /** Anruf-Wunsch; [name] ist der gesprochene Name (leer = der ganze Satz wird ausgewertet). */
    data class Anrufen(val satz: String) : Aktion()
    data class RadioSpielen(val sender: String) : Aktion()
    data object RadioAn : Aktion()
    data object RadioAus : Aktion()
    data object RadioWelcher : Aktion()
    data object Leiser : Aktion()
    data object Lauter : Aktion()
    data class TimerStellen(val sekunden: Long, val name: String = "") : Aktion()
    data object TimerStopp : Aktion()
    data class WeckerStellen(val stunde: Int, val minute: Int) : Aktion()
    data object WeckerAus : Aktion()
    data object Uhrzeit : Aktion()
    data object Datum : Aktion()
    data object UhrzeitUndDatum : Aktion()
    /** [ort] leer = Wohnort oder Rückfrage; [morgen] = nur morgen; [tage] ab heute gezaehlt (1 bis 16); [stufe] temperatur, kurz oder ganz (nur fuer heute). */
    data class Wetter(val ort: String = "", val morgen: Boolean = false, val tage: Int = 1, val stufe: String = "kurz", val frage: String = "") : Aktion()
    data object ZeigDich : Aktion()
    data object WetterSchliessen : Aktion()
    /** Notruf mit Rufkette: [nummer] 110 oder 112, [wer] zum Ansagen. */
    data class NotrufStart(val nummer: String, val wer: String) : Aktion()
    data object NotrufAbbruch : Aktion()
    /** Der Notfallkontakt hat sich gemeldet: die Kette stoppt, das Gespraech bleibt offen. */
    data object NotrufHilfeDa : Aktion()
    /** Einkaufszettel: Posten, die ueber HAUSGEMACHT eingetragen werden. */
    data class Einkauf(val posten: List<Posten>) : Aktion()
    data object Auflegen : Aktion()
    /** Eingehenden IP-Telefon-Anruf annehmen. */
    data object Annehmen : Aktion()
    /** Frage zu Aktuellem: Antwort mit Websuche ueber OpenRouter. */
    data class Suche(val frage: String, val hier: Boolean = false) : Aktion()
    /** Nachfrage nach der Quelle der letzten Suchantwort. */
    data object Quelle : Aktion()
    data object Stopp : Aktion()
    /** Das Zuhoeren pausieren ("Pause"); weiter per Benachrichtigung, App oder Kachel. */
    data object Pause : Aktion()
    /** Zeitbegrenzte Pause: [sekunden] ab jetzt, oder bis zur naechsten [stunde]:[minute]. */
    data class PauseFuer(val sekunden: Long) : Aktion()
    data class PauseBis(val stunde: Int, val minute: Int, val morgen: Boolean = false) : Aktion()
    data class Merken(val text: String, val art: String = "fakt") : Aktion()
    data class Nachschlagen(val begriff: String) : Aktion()
    /** [nummer] oder [begriff] des Eintrags, der aus dem Gedaechtnis soll. */
    data class Vergessen(val nummer: Int?, val begriff: String) : Aktion()
    data object GedaechtnisAlles : Aktion()
    data object GespraechStart : Aktion()
    /** Freie Frage oder Unterhaltung: geht an das Sprachmodell. */
    data class Frage(val text: String) : Aktion()
    /** Fertiger Antworttext (zum Beispiel direkt aus dem Sprachmodell). */
    data class Sage(val text: String) : Aktion()
}

/** Zustand, den feste Befehle brauchen ("Stopp" und "leiser" wirken nur, wenn etwas laeuft). */
data class Lage(val radioLaeuft: Boolean = false, val klingelt: Boolean = false, val spricht: Boolean = false, val notrufLaeuft: Boolean = false, val wetterZeigt: Boolean = false, val sipKlingelt: Boolean = false)
