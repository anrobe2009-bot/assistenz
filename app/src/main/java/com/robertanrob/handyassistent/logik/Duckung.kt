package com.robertanrob.handyassistent.logik

/**
 * Lautstaerke der Wiedergabe (Radio): normal, solange niemand spricht, sonst auf [geduckt]. Mehrere Gruende gleichzeitig
 * (hoert, denkt, spricht) halten die Duckung, bis der letzte weg ist.
 */
class Duckung(private val normal: Float = 1f, private val geduckt: Float = 0.2f) {
    private val gruende = LinkedHashSet<String>()

    fun halte(grund: String): Float { gruende.add(grund); return pegel() }
    fun loese(grund: String): Float { gruende.remove(grund); return pegel() }
    fun alleLoesen(): Float { gruende.clear(); return pegel() }
    fun aktiv(): Boolean = gruende.isNotEmpty()
    fun pegel(): Float = if (gruende.isEmpty()) normal else geduckt
}
