package com.robertanrob.handyassistent.logik

internal object KontaktRechte {
    const val SPEICHERN_VERBOTEN = "Ich darf keine Kontakte speichern, bitte in den Einstellungen erlauben."
    val benoetigt = listOf(Recht.KONTAKTE, Recht.KONTAKTE_SCHREIBEN)

    sealed interface Schritt {
        data object Pause : Schritt
        data object Besetzt : Schritt {
            const val ansage = "Versuche die Kontaktanlage nach dem Anruf oder Alarm noch einmal."
        }
        data object Abgelehnt : Schritt {
            const val ansage = "Ohne die Erlaubnis kann ich keinen Kontakt anlegen."
        }
        data class Fenster(val recht: Recht) : Schritt {
            val ansage: String get() = "Android zeigt dir gleich ein Fenster. Tippe auf Zulassen."
        }
        data object Dialog : Schritt
    }

    fun entscheide(
        pausiert: Boolean,
        besetzt: Boolean,
        erlaubt: Boolean? = null,
        hat: (Recht) -> Boolean
    ): Schritt = when {
        pausiert -> Schritt.Pause
        besetzt -> Schritt.Besetzt
        erlaubt == false -> Schritt.Abgelehnt
        else -> benoetigt.firstOrNull { !hat(it) }?.let { Schritt.Fenster(it) } ?: Schritt.Dialog
    }
}
