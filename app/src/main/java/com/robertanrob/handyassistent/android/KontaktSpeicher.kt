package com.robertanrob.handyassistent.android

import android.content.ContentProviderOperation
import android.content.ContentResolver
import android.provider.ContactsContract
import android.provider.ContactsContract.CommonDataKinds.Phone
import android.provider.ContactsContract.CommonDataKinds.StructuredName
import android.provider.ContactsContract.Contacts
import android.provider.ContactsContract.Data
import android.provider.ContactsContract.RawContacts
import com.robertanrob.handyassistent.logik.KontaktDialog
import com.robertanrob.handyassistent.logik.KontaktDialog.SpeicherErgebnis
import com.robertanrob.handyassistent.logik.KontaktDialog.Speicherfehler

internal class KontaktSpeicher(private val resolver: ContentResolver) {
    fun anlegen(daten: KontaktDialog.Daten): SpeicherErgebnis {
        try {
            if (nameVorhanden(daten.name)) return SpeicherErgebnis.Doppelname
        } catch (e: Exception) {
            Protokollierer.kontaktFehler("kontakt_speichern_namenspruefung", e, daten)
        }

        return try {
            val operationen = arrayListOf(
                // Ohne explizites Konto wählt der Kontakteanbieter das Standardkonto.
                ContentProviderOperation.newInsert(RawContacts.CONTENT_URI)
                    .withValue(RawContacts.AGGREGATION_MODE, RawContacts.AGGREGATION_MODE_DEFAULT).build(),
                einfuegen(StructuredName.CONTENT_ITEM_TYPE)
                    .withValue(StructuredName.DISPLAY_NAME, daten.name).build(),
                einfuegen(Phone.CONTENT_ITEM_TYPE)
                    .withValue(Phone.NUMBER, daten.nummer).build()
            )
            val ergebnisse = resolver.applyBatch(ContactsContract.AUTHORITY, operationen)
            if (ergebnisse.size != operationen.size || ergebnisse.any { it.uri == null }) {
                val e = IllegalStateException("Der Kontakteanbieter hat keine vollständigen Einfüge-IDs geliefert")
                Protokollierer.kontaktFehler("kontakt_speichern_rueckmeldung", e, daten)
                SpeicherErgebnis.Fehler(Speicherfehler.RUECKMELDUNG)
            } else {
                SpeicherErgebnis.Gespeichert
            }
        } catch (e: Exception) {
            Protokollierer.kontaktFehler("kontakt_speichern_anbieter", e, daten)
            SpeicherErgebnis.Fehler(if (e is SecurityException) Speicherfehler.ZUGRIFF else Speicherfehler.BATCH)
        }
    }

    private fun nameVorhanden(name: String): Boolean {
        val cursor = resolver.query(
            Contacts.CONTENT_URI, arrayOf(Contacts.DISPLAY_NAME_PRIMARY), null, null, null
        ) ?: error("Der Kontakteanbieter hat keine Namensliste geliefert")
        cursor.use {
            while (it.moveToNext()) {
                val vorhanden = it.getString(0) ?: continue
                if (KontaktDialog.gleicherName(name, vorhanden)) return true
            }
        }
        return false
    }

    private fun einfuegen(typ: String) =
        ContentProviderOperation.newInsert(Data.CONTENT_URI)
            .withValueBackReference(Data.RAW_CONTACT_ID, 0)
            .withValue(Data.MIMETYPE, typ)
}
