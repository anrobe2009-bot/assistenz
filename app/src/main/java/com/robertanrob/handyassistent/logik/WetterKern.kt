package com.robertanrob.handyassistent.logik

import org.json.JSONObject
import java.time.LocalDate

/**
 * Wetter ueber Open-Meteo (ohne Schluessel), Daten und Saetze wie in der PC-Assistenz (assi_wetter.py).
 * Reine Logik: Adressen bauen, Antworten lesen, Saetze fuer das Ohr formulieren. Bis zu 16 Tage.
 */
object WetterKern {
    const val MAX_TAGE = 16
    const val SCHAUBILD_TAGE = 14

    data class Stelle(val name: String, val breite: Double, val laenge: Double)

    /** Ein Tag der Vorhersage. [aktuell], [feuchte] und [wind] gibt es nur fuer heute. */
    data class Tag(
        val datum: String, val tag: String, val kurz: String, val hoch: Int?, val tief: Int?, val regen: Int,
        val lage: String, val code: Int, val aktuell: Int? = null, val feuchte: Int? = null, val gefuehlt: Int? = null, val wind: Int? = null
    )

    private val WOCHENTAGE = listOf("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
    private val KURZ = listOf("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
    private val MONATE = listOf("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")

    const val ORT_NACHFRAGE = "Für welchen Ort soll ich das Wetter sagen?"

    fun ortFuerAnfrage(genannt: String, wohnort: String): String =
        genannt.trim().ifBlank { wohnort.trim() }

    fun ortAusAntwort(text: String): String =
        text.trim().replace(Regex("^(ich wohne in|in) +", RegexOption.IGNORE_CASE), "")
            .trimEnd('.', '!', '?').trim()

    fun geocodeAdresse(ort: String): String =
        "https://geocoding-api.open-meteo.com/v1/search?count=5&language=de&format=json&name=" + java.net.URLEncoder.encode(ort, "UTF-8")

    fun vorhersageAdresse(s: Stelle, tage: Int): String = vorhersageAdresse(s.breite, s.laenge, tage, tage <= 1)

    fun vorhersageAdresse(breite: Double, laenge: Double, tage: Int, stundenweise: Boolean = false): String =
        "https://api.open-meteo.com/v1/forecast?latitude=$breite&longitude=$laenge" +
            "&current=temperature_2m,apparent_temperature,weather_code,relative_humidity_2m,wind_speed_10m" +
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max" +
            (if (stundenweise) "&hourly=precipitation_probability,precipitation,temperature_2m" else "") +
            "&timezone=Europe%2FBerlin&forecast_days=${tage.coerceIn(1, MAX_TAGE)}"

    /**
     * Treffer der Ortssuche waehlen wie am PC: fuenf Treffer, der gleichnamige gewinnt, sonst einer mit gleichem Anfang,
     * sonst der erste. Der Name stammt aus der Ortssuche.
     */
    fun ortLesen(json: String, gesucht: String = ""): Stelle? = try {
        val r = JSONObject(json).getJSONArray("results")
        val wunsch = gesucht.trim().lowercase()
        var bester: JSONObject? = null
        for (i in 0 until r.length()) {
            val e = r.getJSONObject(i)
            val n = e.optString("name").trim().lowercase()
            if (wunsch.isNotEmpty() && n == wunsch) { bester = e; break }
            if (bester == null && wunsch.length >= 4 && n.startsWith(wunsch.take(4))) bester = e
        }
        val b = bester ?: r.getJSONObject(0)
        val gefunden = b.optString("name").trim()
        val passt = wunsch.isNotEmpty() && gefunden.lowercase().startsWith(wunsch.take(4)) && gefunden.length <= wunsch.length + 2
        Stelle(if (passt) gesucht.trim().replaceFirstChar { it.uppercase() } else gefunden, b.getDouble("latitude"), b.getDouble("longitude"))
    } catch (e: Exception) { null }

    /** Lage in Worten fuer das Ohr (WMO-Schluessel wie am PC). */
    fun beschreibung(code: Int): String = when (code) {
        0 -> "klar"; 1 -> "überwiegend klar"; 2 -> "teilweise bewölkt"; 3 -> "bedeckt"
        45 -> "neblig"; 48 -> "neblig mit Reifbildung"
        51 -> "leichter Nieselregen"; 53 -> "Nieselregen"; 55 -> "starker Nieselregen"
        56 -> "gefrierender Nieselregen"; 57 -> "starker gefrierender Nieselregen"
        61 -> "leichter Regen"; 63 -> "Regen"; 65 -> "starker Regen"
        66 -> "gefrierender Regen"; 67 -> "starker gefrierender Regen"
        71 -> "leichter Schneefall"; 73 -> "Schneefall"; 75 -> "starker Schneefall"; 77 -> "Schneegriesel"
        80 -> "leichte Schauer"; 81 -> "Schauer"; 82 -> "kräftige Schauer"
        85 -> "leichte Schneeschauer"; 86 -> "Schneeschauer"
        95 -> "Gewitter"; 96 -> "Gewitter mit Hagel"; 99 -> "schweres Gewitter mit Hagel"
        else -> "wechselhaft"
    }

    /** Grobe Form fuer das Schaubild: sonne, wolken, regen, schnee, gewitter, nebel. Die Form steht immer dabei, nie nur Farbe. */
    fun form(code: Int, regen: Int = 0): String = when (code) {
        0, 1 -> "sonne"
        2 -> "teils"
        3 -> if (regen >= 50) "regen" else "wolken"
        45, 48 -> "nebel"
        51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82 -> "regen"
        71, 73, 75, 77, 85, 86 -> "schnee"
        95, 96, 99 -> "gewitter"
        else -> "wolken"
    }

    private fun grad(x: Double): Int = Math.round(x).toInt()
    private fun JSONObject.zahlOderNull(k: String, i: Int): Double? =
        optJSONArray(k)?.let { if (i < it.length() && !it.isNull(i)) it.getDouble(i) else null }

    /** Alle Tage der Vorhersage; der erste traegt die Werte von jetzt (und die Lage von jetzt statt des Tagesmittels). */
    fun tageLesen(json: String): List<Tag> = try {
        val o = JSONObject(json)
        val d = o.getJSONObject("daily")
        val zeiten = d.getJSONArray("time")
        val c = o.optJSONObject("current")
        (0 until zeiten.length()).mapNotNull { i ->
            val datum = zeiten.getString(i)
            val wann = try { LocalDate.parse(datum) } catch (e: Exception) { return@mapNotNull null }
            val code = d.zahlOderNull("weather_code", i)?.toInt() ?: -1
            val regen = d.zahlOderNull("precipitation_probability_max", i)?.toInt() ?: 0
            val heute = i == 0 && c != null
            val codeJetzt = if (heute && !c!!.isNull("weather_code")) c.getInt("weather_code") else code
            Tag(
                datum, WOCHENTAGE[wann.dayOfWeek.value - 1], KURZ[wann.dayOfWeek.value - 1],
                d.zahlOderNull("temperature_2m_max", i)?.let { grad(it) }, d.zahlOderNull("temperature_2m_min", i)?.let { grad(it) },
                regen, beschreibung(codeJetzt), codeJetzt,
                aktuell = if (heute && !c!!.isNull("temperature_2m")) grad(c.getDouble("temperature_2m")) else null,
                feuchte = if (heute && !c!!.isNull("relative_humidity_2m")) grad(c.getDouble("relative_humidity_2m")) else null,
                gefuehlt = if (heute && !c!!.isNull("apparent_temperature")) grad(c.getDouble("apparent_temperature")) else null,
                wind = if (heute && !c!!.isNull("wind_speed_10m")) grad(c.getDouble("wind_speed_10m")) else null
            )
        }
    } catch (e: Exception) { emptyList() }

    fun datumKurz(iso: String): String = try {
        val d = LocalDate.parse(iso); "${d.dayOfMonth}. ${MONATE[d.monthValue - 1].take(3)}"
    } catch (e: Exception) { "" }

    fun datumLang(iso: String): String = try {
        val d = LocalDate.parse(iso); "${d.dayOfMonth}. ${MONATE[d.monthValue - 1]}"
    } catch (e: Exception) { "" }

    /** Sprechtext eines Tages fuer TalkBack. */
    fun tagSagen(t: Tag): String = buildString {
        append("${t.tag}, ${datumLang(t.datum)}: ${t.lage}")
        if (t.tief != null && t.hoch != null) append(", tief ${t.tief}, hoch ${t.hoch} Grad")
        append(", Regenwahrscheinlichkeit ${t.regen} Prozent.")
    }

    // ── Saetze wie am PC (rein rechnerisch, ohne Sprachmodell) ──────────

    fun temperaturAntwort(heute: Tag?): String =
        heute?.aktuell?.let { "Im Moment sind es $it Grad." } ?: "Ich habe keine Temperatur bekommen."

    fun kurzAntwort(heute: Tag?): String {
        if (heute == null) return "Ich habe keine Wetterdaten bekommen."
        val t = ArrayList<String>()
        val grad = heute.aktuell
        if (grad != null) {
            var s = "Im Moment sind es $grad Grad"
            if (heute.hoch != null && heute.hoch - grad >= 3) s += ", bis ${heute.hoch} Grad werden es heute noch"
            t.add("$s.")
        } else if (heute.hoch != null) t.add("Heute bis ${heute.hoch} Grad.")
        val mass = heute.hoch ?: grad
        if (mass != null) {
            if (mass < 3) t.add("Richtig kalt heute.") else if (mass >= 30) t.add("Also richtig heiß.")
        }
        val n = heute.regen
        t.add(when {
            n == 0 -> "Regen ist heute kein Thema."
            n < 20 -> "Den Schirm kannst du zu Hause lassen, nur $n Prozent Regenwahrscheinlichkeit."
            n < 40 -> "Bleibt wohl trocken, $n Prozent Regenwahrscheinlichkeit."
            n < 70 -> "Nimm den Schirm mit, $n Prozent Regenwahrscheinlichkeit."
            else -> "Ohne Schirm gehst du besser nicht raus, $n Prozent Regenwahrscheinlichkeit."
        })
        return t.joinToString(" ")
    }

    /** Stunde und Grad des waermsten Zeitpunkts von heute (aus den stuendlichen Werten). */
    fun hoechstUhrzeit(json: String): Pair<Int, Int>? = try {
        val h = JSONObject(json).getJSONObject("hourly")
        val z = h.getJSONArray("time"); val t = h.getJSONArray("temperature_2m")
        val tag = z.getString(0).substringBefore('T')
        var bs = -1; var bw = Double.NEGATIVE_INFINITY
        for (i in 0 until z.length()) {
            if (!z.getString(i).startsWith(tag) || t.isNull(i)) continue
            if (t.getDouble(i) > bw) { bw = t.getDouble(i); bs = z.getString(i).substringAfter('T').take(2).toInt() }
        }
        if (bs < 0) null else bs to grad(bw)
    } catch (e: Exception) { null }

    /** Zusammenhaengende Regenstunden ab [abStunde] heute: ab 40 Prozent und ab 0,1 Millimeter, wie am PC. */
    fun regenZeitraeume(json: String, abStunde: Int): List<Pair<Int, Int>> = try {
        val h = JSONObject(json).getJSONObject("hourly")
        val z = h.getJSONArray("time"); val w = h.optJSONArray("precipitation_probability"); val m = h.optJSONArray("precipitation")
        val tag = z.getString(0).substringBefore('T')
        val stunden = ArrayList<Pair<Int, Boolean>>()
        for (i in 0 until z.length()) {
            if (!z.getString(i).startsWith(tag)) continue
            val st = z.getString(i).substringAfter('T').take(2).toInt()
            if (st < abStunde) continue
            val wa = if (w != null && i < w.length() && !w.isNull(i)) w.getDouble(i) else 0.0
            val me = if (m != null && i < m.length() && !m.isNull(i)) m.getDouble(i) else 0.0
            stunden.add(st to (wa >= 40 && me >= 0.1))
        }
        val res = ArrayList<Pair<Int, Int>>()
        var start = -1
        for ((st, regnet) in stunden) {
            if (regnet && start < 0) start = st
            else if (!regnet && start >= 0) { res.add(start to st); start = -1 }
        }
        if (start >= 0) res.add(start to stunden.last().first + 1)
        res
    } catch (e: Exception) { emptyList() }

    fun regenSatz(z: List<Pair<Int, Int>>): String =
        if (z.isEmpty()) "Heute bleibt es trocken." else "Regen ist " + z.take(2).joinToString(" und ") { "von ${it.first} bis ${it.second} Uhr" } + " wahrscheinlich."

    /** Die ausfuehrliche Fassung fuer heute (aktuell, Spanne mit Uhrzeit des Hoechstwerts, Regenzeitraeume). */
    fun ganzAntwort(ort: String, heute: Tag?, stundenJson: String, abStunde: Int): String {
        if (heute == null) return "Ich habe keine Wetterdaten bekommen."
        val t = ArrayList<String>()
        if (heute.aktuell != null) {
            var s = "In $ort ist es gerade ${heute.aktuell} Grad und ${heute.lage}"
            if (heute.gefuehlt != null && Math.abs(heute.gefuehlt - heute.aktuell) >= 3) s += ", gefühlt ${heute.gefuehlt} Grad"
            t.add("$s.")
        }
        if (heute.hoch != null && heute.tief != null) {
            var s = "Heute zwischen ${heute.tief} und ${heute.hoch} Grad"
            hoechstUhrzeit(stundenJson)?.let { s += ", am wärmsten wird es gegen ${it.first} Uhr mit ${it.second} Grad" }
            t.add("$s.")
        }
        t.add(regenSatz(regenZeitraeume(stundenJson, abStunde)))
        return t.joinToString(" ")
    }

    private fun zeitraumWort(anzahl: Int) = when {
        anzahl <= 2 -> "Die nächsten zwei Tage"
        anzahl <= 6 -> "Die nächsten $anzahl Tage"
        anzahl <= 8 -> "Diese Woche"
        else -> "Die nächsten $anzahl Tage"
    }

    /** Ein Satz ueber die kommenden Tage (Tag 0 ist heute und faellt weg), wie wochen_ueberblick am PC. */
    fun wochenUeberblick(tage: List<Tag>, wort: ((Int) -> String)? = null): String {
        val folge = tage.drop(1).filter { it.hoch != null }
        if (folge.isEmpty()) return ""
        val hoechst = folge.map { it.hoch!! }
        val mittel = hoechst.average()
        val werte = folge.map { it.regen }
        val ruhig = werte.sorted()[werte.size / 2]
        val nasse = folge.filter { it.regen >= 30 || (it.regen >= 15 && it.regen >= ruhig + 15) }
        val wetterteil = when {
            nasse.isEmpty() -> "es bleibt trocken"
            nasse.size == 1 -> "am ${nasse[0].tag} soll es regnen, da brauchst du einen Schirm"
            nasse.size == 2 -> "am ${nasse[0].tag} und am ${nasse[1].tag} soll es regnen"
            nasse.size >= folge.size - 1 -> "es regnet fast durchgehend"
            else -> "Regen gibt es am " + nasse.dropLast(1).joinToString(", ") { it.tag } + " und am " + nasse.last().tag
        }
        val r = Math.round(mittel).toInt()
        val waerme = when {
            mittel < 5 -> "kalt um $r Grad"; mittel < 12 -> "kühl um $r Grad"; mittel < 20 -> "mild um $r Grad"
            mittel < 27 -> "warm um $r Grad"; else -> "heiß um $r Grad"
        }
        var satz = "${(wort ?: ::zeitraumWort)(folge.size)}: $wetterteil, $waerme."
        val schwankung = hoechst.max() - hoechst.min()
        if (schwankung >= 8) satz += " Dabei geht es um $schwankung Grad auf und ab."
        return satz
    }

    /** Ab neun Folgetagen zwei Saetze: kommende Woche, dann die Woche darauf (sonst waere jeder Wochentag doppelt vergeben). */
    fun langerUeberblick(tage: List<Tag>): String {
        val folge = tage.drop(1).filter { it.hoch != null }
        if (folge.size < 9) return wochenUeberblick(tage)
        val platz = Tag("", "", "", null, null, 0, "", -1)
        val eins = wochenUeberblick(listOf(platz) + folge.take(7))
        val zwei = wochenUeberblick(listOf(platz) + folge.drop(7)) { "Die Woche darauf" }
        return "$eins $zwei".trim()
    }

    /** Antwort ohne Sprachmodell fuer mehrere Tage: Lage heute und der Ueberblick. */
    fun mehrtageAntwort(ort: String, tage: List<Tag>, mitHeute: Boolean): String {
        val t = ArrayList<String>()
        val h = tage.firstOrNull()
        if (mitHeute && h?.aktuell != null) t.add("In $ort ist es gerade ${h.aktuell} Grad und ${h.lage}.")
        if (mitHeute && h?.hoch != null && h.tief != null) t.add("Heute zwischen ${h.tief} und ${h.hoch} Grad.")
        val u = if (tage.size > 9) langerUeberblick(tage) else wochenUeberblick(tage)
        if (u.isNotEmpty()) t.add(u)
        return if (t.isEmpty()) "Ich habe keine Wetterdaten bekommen." else t.joinToString(" ")
    }

    /** Antwort fuer morgen allein. */
    fun morgenAntwort(ort: String, tage: List<Tag>): String {
        val m = tage.getOrNull(1) ?: return "Für morgen habe ich keine Vorhersage bekommen."
        if (m.hoch == null || m.tief == null) return "Für morgen habe ich keine Vorhersage bekommen."
        var s = "${m.tag} wird es in $ort ${m.lage}, zwischen ${m.tief} und ${m.hoch} Grad"
        if (m.regen >= 30) s += ", Regenwahrscheinlichkeit ${m.regen} Prozent"
        return "$s."
    }
}
