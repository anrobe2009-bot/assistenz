package com.robertanrob.handyassistent.android

import android.content.Context
import android.provider.ContactsContract
import com.robertanrob.handyassistent.logik.Kontakt

object KontakteLeser {
    /** Alle Kontakte mit Nummern, nach Namen zusammengefasst. Ohne Berechtigung oder bei Fehler: leere Liste. */
    fun lese(context: Context): List<Kontakt> {
        val karte = LinkedHashMap<String, MutableList<String>>()
        try {
            context.contentResolver.query(
                ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER, ContactsContract.CommonDataKinds.Phone.TYPE),
                null, null, ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME + " ASC"
            )?.use { c ->
                while (c.moveToNext()) {
                    val name = c.getString(0)?.trim().orEmpty()
                    val nummer = c.getString(1)?.trim().orEmpty()
                    if (name.isEmpty() || nummer.isEmpty()) continue
                    val liste = karte.getOrPut(name) { mutableListOf() }
                    // Mobilnummern zuerst
                    if (c.getInt(2) == ContactsContract.CommonDataKinds.Phone.TYPE_MOBILE) liste.add(0, nummer) else liste.add(nummer)
                }
            }
        } catch (e: Exception) {
            Protokollierer.fehler("kontakte_lesen", e)
        }
        return karte.map { Kontakt(it.key, it.value.distinct()) }
    }
}
