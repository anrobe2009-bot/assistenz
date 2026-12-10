package com.robertanrob.handyassistent.logik

data class NotrufSchalter(val angeboten: Boolean, val an: Boolean, val testmodus: Boolean) {
    companion object {
        fun lesen(an: Boolean?, test: Boolean?, eingerichtet: Boolean): NotrufSchalter {
            val bestand = eingerichtet || test != null
            return NotrufSchalter(an != null || bestand, an ?: bestand, test ?: (!bestand || an != null))
        }
    }
}
