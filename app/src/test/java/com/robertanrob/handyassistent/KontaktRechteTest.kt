package com.robertanrob.handyassistent

import com.robertanrob.handyassistent.logik.KontaktRechte
import com.robertanrob.handyassistent.logik.KontaktRechte.Schritt
import com.robertanrob.handyassistent.logik.Recht
import org.junit.Assert.assertEquals
import org.junit.Test

class KontaktRechteTest {
    @Test fun zuerstLeserechtMitAnsageWennBeideRechteFehlen() {
        val schritt = KontaktRechte.entscheide(false, false) { false } as Schritt.Fenster
        assertEquals(Recht.KONTAKTE, schritt.recht)
        assertEquals("Android zeigt dir gleich ein Fenster. Tippe auf Zulassen.", schritt.ansage)
    }

    @Test fun nachErlaubnisFuerLesenFolgtDasSchreibrecht() {
        val schritt = KontaktRechte.entscheide(false, false, erlaubt = true) { it == Recht.KONTAKTE }
        assertEquals(Schritt.Fenster(Recht.KONTAKTE_SCHREIBEN), schritt)
    }

    @Test fun letzteErlaubnisSetztDenDialogSofortFort() {
        assertEquals(Schritt.Dialog, KontaktRechte.entscheide(false, false, erlaubt = true) { true })
    }

    @Test fun vorhandeneRechteStartenDenDialogOhneFenster() {
        assertEquals(Schritt.Dialog, KontaktRechte.entscheide(false, false) { true })
    }

    @Test fun ablehnungBeendetMitAnsageOhneZweitesFenster() {
        val schritt = KontaktRechte.entscheide(false, false, erlaubt = false) { error("Keine weitere Rechteprüfung") }
        assertEquals(Schritt.Abgelehnt, schritt)
        assertEquals("Ohne die Erlaubnis kann ich keinen Kontakt anlegen.", Schritt.Abgelehnt.ansage)
    }

    @Test fun pauseHatVorrangUndVerhindertDasFenster() {
        val schritt = KontaktRechte.entscheide(true, true, erlaubt = true) { error("Keine Rechteprüfung in Pause") }
        assertEquals(Schritt.Pause, schritt)
    }

    @Test fun anrufNotrufOderKlingelnVerhindertDasFensterAuchNachErlaubnis() {
        for (erlaubt in listOf(null, true)) {
            val schritt = KontaktRechte.entscheide(false, true, erlaubt) { error("Keine Rechteprüfung während Anruf oder Alarm") }
            assertEquals(Schritt.Besetzt, schritt)
        }
    }
}
