package com.robertanrob.handyassistent.android

import android.content.Context
import android.net.Uri
import android.os.Bundle
import com.robertanrob.handyassistent.logik.EinkaufAntwort
import com.robertanrob.handyassistent.logik.EinkaufTor
import com.robertanrob.handyassistent.logik.Posten

/**
 * Anbindung an HAUSGEMACHT (ContentProvider com.robertanrob.hausgemacht.einkauf_eingang, nur Hinzufuegen).
 * HAUSGEMACHT prueft den Absender selbst (Paketname und Zertifikat). Im Protokoll stehen nie Artikel, nur der Code.
 */
class EinkaufHausgemacht(private val context: Context) : EinkaufTor {
    companion object {
        const val PAKET = "com.robertanrob.hausgemacht"
        private val ADRESSE = Uri.parse("content://$PAKET.einkauf_eingang")
    }

    override fun hinzufuegen(p: Posten): EinkaufAntwort? {
        try {
            val extras = Bundle().apply {
                putString("artikel", p.artikel)
                if (p.menge.isNotBlank()) putString("menge", p.menge)
                if (p.markt.isNotBlank()) putString("markt", p.markt)
            }
            val b = context.contentResolver.call(ADRESSE, "hinzufuegen", null, extras)
            if (b == null) { Protokollierer.ereignis("einkauf_nicht_erreichbar"); return null }
            val code = b.getString("code") ?: "fehler_format"
            Protokollierer.ereignis("einkauf_antwort")
            return EinkaufAntwort(b.getBoolean("ok", false), code, b.getString("text").orEmpty())
        } catch (e: Exception) {
            Protokollierer.fehler("einkauf", e)
            return null
        }
    }
}
