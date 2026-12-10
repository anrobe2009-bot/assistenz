package com.robertanrob.handyassistent.logik

import org.json.JSONObject
import java.security.MessageDigest
import java.util.Base64

/** Einen HTTP-Aufruf ausfuehren; null = kein Netz. Antwort: Statuscode und Text. */
fun interface HttpAnfrage {
    fun los(methode: String, url: String, kopf: Map<String, String>, json: String?): Pair<Int, String>?
}

/**
 * OpenRouter-Anmeldung nach der offiziellen Anleitung (OAuth PKCE, openrouter.ai/docs): Verifier und Challenge (S256),
 * Adresse fuer den Browser, Rueckruf auswerten, Code gegen den Schluessel tauschen, Guthaben abfragen.
 * Reine Logik ohne Android; der Schluessel taucht nie in einer Meldung oder einem Protokoll auf.
 */
object OpenRouterAnmeldung {
    const val AUTH = "https://openrouter.ai/auth"
    const val TAUSCH = "https://openrouter.ai/api/v1/auth/keys"
    const val SCHLUESSEL_INFO = "https://openrouter.ai/api/v1/key"
    const val GUTHABEN = "https://openrouter.ai/api/v1/credits"
    const val AUFLADEN = "https://openrouter.ai/settings/credits"
    const val SCHLUESSEL_SEITE = "https://openrouter.ai/keys"
    /** Eigenes Schema: kommt vom Browser-Sprung der Rueckkehrseite in die App. */
    const val RUECKRUF = "handyassistent://openrouter"
    /** An OpenRouter gemeldete Adresse (https, wird dort angenommen); die Seite leitet code und state auf RUECKRUF weiter. */
    const val RUECKKEHR_SEITE = "https://ki-stammtisch-cologne.de/openrouter-rueckkehr.html"

    private val B64 = Base64.getUrlEncoder().withoutPadding()

    fun base64url(b: ByteArray): String = B64.encodeToString(b)

    /** Zufaelliger Verifier (43 Zeichen aus 32 Zufallsbytes). */
    fun verifier(zufall: ByteArray): String = base64url(zufall)

    /** S256: Base64url (ohne Fuellzeichen) des SHA-256 vom Verifier. */
    fun challenge(verifier: String): String = base64url(MessageDigest.getInstance("SHA-256").digest(verifier.toByteArray(Charsets.US_ASCII)))

    private fun enc(s: String) = java.net.URLEncoder.encode(s, "UTF-8")

    fun authAdresse(challenge: String, state: String, rueckruf: String = RUECKKEHR_SEITE): String =
        "$AUTH?callback_url=${enc(rueckruf)}&code_challenge=${enc(challenge)}&code_challenge_method=S256&state=${enc(state)}"

    sealed class Rueckruf {
        data class Code(val code: String) : Rueckruf()
        /** Nutzer hat abgelehnt oder die Seite ohne Zustimmung verlassen. */
        data object Abgebrochen : Rueckruf()
        /** Der Zustand passt nicht zur eigenen Anfrage (alter oder fremder Aufruf). */
        data object Unpassend : Rueckruf()
    }

    /** Wertet die Rueckruf-Adresse aus ("handyassistent://openrouter?code=...&state=..."). */
    fun rueckruf(adresse: String, erwarteterState: String): Rueckruf {
        if (!adresse.startsWith(RUECKRUF)) return Rueckruf.Unpassend
        val q = adresse.substringAfter('?', "").substringBefore('#')
        val p = q.split('&').filter { it.contains('=') }.associate {
            it.substringBefore('=') to java.net.URLDecoder.decode(it.substringAfter('='), "UTF-8")
        }
        if (erwarteterState.isEmpty()) return Rueckruf.Unpassend
        val state = p["state"]
        val code = p["code"]
        if (p.containsKey("error") || code.isNullOrBlank()) return Rueckruf.Abgebrochen
        // Die Rueckkehrseite reicht den Zustand durch; fehlt er oder weicht er ab, ist es kein Aufruf auf meine Anfrage.
        if (state != erwarteterState) return Rueckruf.Unpassend
        return Rueckruf.Code(code)
    }

    enum class Grund { KEIN_NETZ, UNGUELTIG, SERVER, UNLESBAR }

    sealed class Tausch {
        data class Ok(val schluessel: String) : Tausch()
        data class Fehler(val grund: Grund) : Tausch()
    }

    fun tauschKoerper(code: String, verifier: String): String =
        JSONObject().put("code", code).put("code_verifier", verifier).put("code_challenge_method", "S256").toString()

    fun tausche(code: String, verifier: String, http: HttpAnfrage): Tausch {
        val a = http.los("POST", TAUSCH, mapOf("Content-Type" to "application/json"), tauschKoerper(code, verifier)) ?: return Tausch.Fehler(Grund.KEIN_NETZ)
        return when {
            a.first == 400 || a.first == 401 || a.first == 403 -> Tausch.Fehler(Grund.UNGUELTIG)
            a.first >= 500 || a.first == 429 -> Tausch.Fehler(Grund.SERVER)
            a.first !in 200..299 -> Tausch.Fehler(Grund.UNLESBAR)
            else -> schluesselAusAntwort(a.second)?.let { Tausch.Ok(it) } ?: Tausch.Fehler(Grund.UNLESBAR)
        }
    }

    fun schluesselAusAntwort(json: String): String? = try {
        JSONObject(json).optString("key", "").trim().takeIf { istSchluessel(it) }
    } catch (e: Exception) { null }

    fun fehlerText(g: Grund): String = when (g) {
        Grund.KEIN_NETZ -> "Ich komme gerade nicht ins Internet. Bitte prüfe die Verbindung und versuche es noch einmal."
        Grund.UNGUELTIG -> "Der Code war ungültig oder ist abgelaufen. Bitte starte die Verbindung noch einmal."
        Grund.SERVER -> "OpenRouter antwortet gerade nicht richtig. Bitte versuche es in ein paar Minuten noch einmal."
        Grund.UNLESBAR -> "Die Antwort von OpenRouter konnte ich nicht lesen. Du kannst den Schlüssel auch von Hand eintragen."
    }

    // ── Zwischenablage ───────────────────────────────────────────────────

    /** Ein OpenRouter-Schluessel: beginnt mit sk-or-, keine Leerzeichen, nicht zu kurz. */
    fun istSchluessel(text: String?): Boolean {
        val t = text?.trim() ?: return false
        return t.startsWith("sk-or-") && t.length >= 20 && t.none { it.isWhitespace() }
    }

    /** Der Schluessel aus einem Text der Zwischenablage (auch mit Zeilenumbruch drumherum) oder null. */
    fun schluesselAusKlemmbrett(text: String?): String? = text?.trim()?.takeIf { istSchluessel(it) }

    // ── Pruefung und Guthaben ────────────────────────────────────────────

    sealed class Pruefung {
        /** [rest] in Dollar, null = unbekannt (kein Limit abrufbar). */
        data class Ok(val rest: Double?) : Pruefung()
        data object Abgelehnt : Pruefung()
        data object KeinNetz : Pruefung()
        data object Fehler : Pruefung()
    }

    private fun kopf(schluessel: String) = mapOf("Authorization" to ErkennungKern.kopfzeile(schluessel))

    /** Prueft den Schluessel (GET /key) und fragt das Guthaben (GET /credits, sonst das Limit aus /key). */
    fun pruefe(schluessel: String, http: HttpAnfrage): Pruefung {
        val k = http.los("GET", SCHLUESSEL_INFO, kopf(schluessel), null) ?: return Pruefung.KeinNetz
        if (k.first == 401 || k.first == 403) return Pruefung.Abgelehnt
        if (k.first !in 200..299) return Pruefung.Fehler
        val c = http.los("GET", GUTHABEN, kopf(schluessel), null)
        if (c != null && c.first in 200..299) guthabenAusCredits(c.second)?.let { return Pruefung.Ok(it) }
        return Pruefung.Ok(restAusSchluesselInfo(k.second))
    }

    fun guthabenAusCredits(json: String): Double? = try {
        val d = JSONObject(json).getJSONObject("data")
        d.getDouble("total_credits") - d.getDouble("total_usage")
    } catch (e: Exception) { null }

    fun restAusSchluesselInfo(json: String): Double? = try {
        val d = JSONObject(json).getJSONObject("data")
        if (d.isNull("limit_remaining")) null else d.getDouble("limit_remaining")
    } catch (e: Exception) { null }

    /** Ansage zum Guthaben; [leer] ist wahr, wenn aufgeladen werden muss. */
    fun guthabenAnsage(rest: Double?): Pair<String, Boolean> = when {
        rest == null -> "Dein Kontostand ist hier nicht abrufbar. Das ist kein Problem, solange du bei OpenRouter Guthaben hast." to false
        rest <= 0.0 ->
            ("Dein Guthaben bei OpenRouter ist aufgebraucht. Für Stimme, Erkennung und Denken brauche ich ein kleines Guthaben, " +
                "ein paar Dollar reichen lange. Tippe auf Guthaben aufladen.") to true
        else -> "Dein Guthaben beträgt ${"%.2f".format(java.util.Locale.GERMANY, rest)} Dollar." to false
    }
}
