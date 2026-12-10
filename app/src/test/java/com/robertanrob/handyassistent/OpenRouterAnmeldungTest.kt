package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.*
import com.robertanrob.handyassistent.logik.OpenRouterAnmeldung as A
import org.junit.Assert.*
import org.junit.Test

class OpenRouterAnmeldungTest {
    private val schluessel = "sk-or-v1-0123456789abcdef0123456789abcdef"

    private class Attrappe(val antwort: (String, String, String?) -> Pair<Int, String>?) : HttpAnfrage {
        val aufrufe = ArrayList<Triple<String, String, String?>>()
        val koepfe = ArrayList<Map<String, String>>()
        override fun los(methode: String, url: String, kopf: Map<String, String>, json: String?): Pair<Int, String>? {
            aufrufe.add(Triple(methode, url, json)); koepfe.add(kopf)
            return antwort(methode, url, json)
        }
    }

    @Test fun challengeIstS256NachRfc7636() {
        // Beispiel aus RFC 7636, Anhang B
        assertEquals("E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM", A.challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"))
        val v = A.verifier(ByteArray(32) { it.toByte() })
        assertEquals(43, v.length)
        assertTrue(v.all { it.isLetterOrDigit() || it == '-' || it == '_' })
    }

    @Test fun authAdresseHatAlleParameter() {
        val u = A.authAdresse("CHAL", "ZUSTAND")
        assertTrue(u.startsWith("https://openrouter.ai/auth?"))
        assertTrue(u.contains("callback_url=https%3A%2F%2Fki-stammtisch-cologne.de%2Fopenrouter-rueckkehr.html"))
        assertTrue(u.contains("code_challenge=CHAL"))
        assertTrue(u.contains("code_challenge_method=S256"))
        assertTrue(u.contains("state=ZUSTAND"))
    }

    @Test fun rueckrufMitCode() {
        assertEquals(A.Rueckruf.Code("abc123"), A.rueckruf("handyassistent://openrouter?code=abc123&state=Z1", "Z1"))
        assertEquals(A.Rueckruf.Unpassend, A.rueckruf("handyassistent://openrouter?code=abc123", "Z1"))
    }

    @Test fun rueckrufFehlerfaelle() {
        assertEquals(A.Rueckruf.Abgebrochen, A.rueckruf("handyassistent://openrouter", "Z1"))
        assertEquals(A.Rueckruf.Abgebrochen, A.rueckruf("handyassistent://openrouter?error=access_denied&state=Z1", "Z1"))
        assertEquals(A.Rueckruf.Abgebrochen, A.rueckruf("handyassistent://openrouter?code=", "Z1"))
        assertEquals(A.Rueckruf.Unpassend, A.rueckruf("handyassistent://openrouter?code=abc&state=anderer", "Z1"))
        assertEquals(A.Rueckruf.Unpassend, A.rueckruf("handyassistent://openrouter?code=abc&state=Z1", ""))
        assertEquals(A.Rueckruf.Unpassend, A.rueckruf("https://boese.example/?code=abc&state=Z1", "Z1"))
    }

    @Test fun codeWirdGegenSchluesselGetauscht() {
        val h = Attrappe { _, _, _ -> 200 to """{"key":"$schluessel"}""" }
        val t = A.tausche("abc123", "VERIFIER", h)
        assertEquals(A.Tausch.Ok(schluessel), t)
        val (m, url, body) = h.aufrufe.single()
        assertEquals("POST", m); assertEquals("https://openrouter.ai/api/v1/auth/keys", url)
        val j = org.json.JSONObject(body!!)
        assertEquals("abc123", j.getString("code")); assertEquals("VERIFIER", j.getString("code_verifier")); assertEquals("S256", j.getString("code_challenge_method"))
    }

    @Test fun tauschFehlerfaelle() {
        assertEquals(A.Tausch.Fehler(A.Grund.KEIN_NETZ), A.tausche("c", "v") { _, _, _, _ -> null })
        assertEquals(A.Tausch.Fehler(A.Grund.UNGUELTIG), A.tausche("falsch", "v") { _, _, _, _ -> 403 to """{"error":"x"}""" })
        assertEquals(A.Tausch.Fehler(A.Grund.UNGUELTIG), A.tausche("c", "v") { _, _, _, _ -> 400 to "" })
        assertEquals(A.Tausch.Fehler(A.Grund.SERVER), A.tausche("c", "v") { _, _, _, _ -> 502 to "" })
        assertEquals(A.Tausch.Fehler(A.Grund.UNLESBAR), A.tausche("c", "v") { _, _, _, _ -> 200 to "kein json" })
        assertEquals(A.Tausch.Fehler(A.Grund.UNLESBAR), A.tausche("c", "v") { _, _, _, _ -> 200 to """{"key":"zu kurz"}""" })
        A.Grund.entries.forEach { assertTrue(A.fehlerText(it).isNotBlank()) }
    }

    @Test fun zwischenablageErkennung() {
        assertEquals(schluessel, A.schluesselAusKlemmbrett("  $schluessel\n"))
        assertNull(A.schluesselAusKlemmbrett("hallo welt"))
        assertNull(A.schluesselAusKlemmbrett("sk-or-kurz"))
        assertNull(A.schluesselAusKlemmbrett("sk-or-v1-0123456789 abcdef0123456789abcdef"))
        assertNull(A.schluesselAusKlemmbrett("sk-ant-api03-0123456789abcdef0123456789abcdef"))
        assertNull(A.schluesselAusKlemmbrett(null))
        assertTrue(A.istSchluessel(schluessel))
    }

    @Test fun pruefungUndGuthaben() {
        val ok = Attrappe { _, url, _ ->
            if (url.endsWith("/credits")) 200 to """{"data":{"total_credits":5.0,"total_usage":2.7}}""" else 200 to """{"data":{"limit_remaining":null}}"""
        }
        val p = A.pruefe(schluessel, ok) as A.Pruefung.Ok
        assertEquals(2.3, p.rest!!, 1e-9)
        assertEquals("Bearer $schluessel", ok.koepfe.first()["Authorization"])
        // /credits nicht erlaubt: Limit aus /key
        val nurKey = Attrappe { _, url, _ -> if (url.endsWith("/credits")) 403 to "" else 200 to """{"data":{"limit_remaining":1.5}}""" }
        assertEquals(1.5, (A.pruefe(schluessel, nurKey) as A.Pruefung.Ok).rest!!, 1e-9)
        val unbekannt = Attrappe { _, url, _ -> if (url.endsWith("/credits")) 403 to "" else 200 to """{"data":{"limit_remaining":null}}""" }
        assertNull((A.pruefe(schluessel, unbekannt) as A.Pruefung.Ok).rest)
        assertEquals(A.Pruefung.Abgelehnt, A.pruefe(schluessel, Attrappe { _, _, _ -> 401 to "" }))
        assertEquals(A.Pruefung.KeinNetz, A.pruefe(schluessel, Attrappe { _, _, _ -> null }))
        assertEquals(A.Pruefung.Fehler, A.pruefe(schluessel, Attrappe { _, _, _ -> 500 to "" }))
    }

    @Test fun guthabenAnsagen() {
        val (voll, leer1) = A.guthabenAnsage(2.3)
        assertEquals("Dein Guthaben beträgt 2,30 Dollar.", voll); assertFalse(leer1)
        val (null0, leer2) = A.guthabenAnsage(0.0)
        assertTrue(leer2); assertTrue(null0.contains("Guthaben aufladen")); assertTrue(null0.contains("Stimme, Erkennung und Denken"))
        assertTrue(A.guthabenAnsage(-1.0).second)
        assertFalse(A.guthabenAnsage(null).second)
    }

    @Test fun schluesselNieImProtokollOderInMeldungen() {
        val geheim = Exception("Authorization: Bearer $schluessel")
        assertFalse(Protokoll.fehlerZeile(1L, "anmeldung", geheim).contains("sk-or"))
        assertFalse(Protokoll.zeile(1L, "or_anmeldung_ok").contains("sk-or"))
        // keine Fehlermeldung enthaelt den Wert, auch wenn die Antwort ihn zeigt
        val t = A.tausche("c", "v") { _, _, _, _ -> 500 to "Fehler $schluessel" }
        assertFalse(t.toString().contains("sk-or"))
        A.Grund.entries.forEach { assertFalse(A.fehlerText(it).contains("sk-or")) }
    }
}
