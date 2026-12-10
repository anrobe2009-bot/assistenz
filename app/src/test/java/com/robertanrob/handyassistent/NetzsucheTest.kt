package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.LlmKern
import com.robertanrob.handyassistent.logik.Netzsuche
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class NetzsucheTest {
    private fun antwort(text: String, mitQuelle: Boolean = false): String {
        val nachricht = JSONObject().put("content", text)
        if (mitQuelle) nachricht.put("annotations", JSONArray().put(JSONObject().put(
            "url_citation", JSONObject().put("title", "Quelle").put("url", "https://example.org")
        )))
        return JSONObject().put("choices", JSONArray().put(JSONObject().put("message", nachricht))).toString()
    }

    private fun suche(jetzt: () -> Long = { 0 }, abruf: (String, Long) -> String?) =
        Netzsuche.abrufen("Was gibt es Neues?", "heute", false, "", Netzsuche.FRIST_MS, jetzt,
            { body, frist -> abruf(JSONObject(body).getString("model"), frist) }, {})

    @Test fun hauptstadtfragenOhneSuchwerkzeugAuchImVerlauf() {
        val verlauf = listOf(LlmKern.Zug("user", "Wie ist die Hauptstadt von Indien?"),
            LlmKern.Zug("assistant", "Neu-Delhi"))
        for (frage in listOf("Alexa, wie ist die Hauptstadt von Indien?", "die Hauptstadt von Indien", "Hauptstadt der Vereinigten Staaten")) {
            val anfrage = JSONObject(LlmKern.anfrage(frage, verlauf, "heute", false))
            assertFalse(frage, anfrage.has("tools"))
            assertEquals(LlmKern.MODELL, anfrage.getString("model"))
        }
        for (frage in listOf("die Hauptstadt von Indonesien heute", "Suche im Netz nach der Hauptstadt von Indien", "Was gibt es Neues?")) {
            assertTrue(frage, JSONObject(LlmKern.anfrage(frage, verlauf, "heute", false)).has("tools"))
        }
    }

    @Test fun gueltigerFundWirdFormuliertUndBehaeltSeineQuelle() {
        val modelle = mutableListOf<String>()
        val fund = suche { modell, _ ->
            modelle += modell
            if (modell == LlmKern.MODELL_SUCHE) antwort("Rohfund.", mitQuelle = true)
            else antwort("**Gesprochener Fund.**")
        }
        assertEquals(listOf(LlmKern.MODELL_SUCHE, LlmKern.MODELL), modelle)
        assertEquals("Gesprochener Fund.", fund?.text)
        assertEquals(listOf(LlmKern.Quelle("Quelle", "https://example.org")), fund?.quellen)
    }

    @Test fun leereUngueltigeUndFehlgeschlagenePrimaerantwortNutzenAusweg() {
        val fehler = listOf<() -> String?>({ null }, { antwort("  ") }, { "ungültig" }, { throw IOException() })
        for (primaer in fehler) {
            val fund = suche { modell, _ ->
                when (modell) {
                    LlmKern.MODELL_SUCHE -> primaer()
                    LlmKern.MODELL_SUCHE_AUSWEG -> antwort("Ein Fund aus dem Ersatzmodell.")
                    else -> throw IOException()
                }
            }
            assertEquals("Ein Fund aus dem Ersatzmodell.", fund?.text)
        }
    }

    @Test fun ohneBrauchbarenFundGibtEsEinFehlerergebnis() {
        assertNull(suche { _, _ -> antwort("**") })
    }

    @Test fun auswegUndFormulierungTeilenDieFrist() {
        var jetzt = 0L
        val aufrufe = mutableListOf<Pair<String, Long>>()
        val fund = suche({ jetzt }) { modell, frist ->
            aufrufe += modell to frist
            jetzt += frist
            if (modell == LlmKern.MODELL_SUCHE_AUSWEG) antwort("Fund kurz vor Fristende.") else null
        }
        assertEquals(listOf(LlmKern.MODELL_SUCHE to 10_000L, LlmKern.MODELL_SUCHE_AUSWEG to 4_700L), aufrufe)
        assertEquals("Fund kurz vor Fristende.", fund?.text)
    }

    @Test fun verspaeteterFundWirdVerworfen() {
        var jetzt = 0L
        var aufrufe = 0
        val fund = suche({ jetzt }) { _, _ ->
            aufrufe++
            jetzt = Netzsuche.FRIST_MS
            antwort("Verspätet.")
        }
        assertNull(fund)
        assertEquals(1, aufrufe)
    }
}
