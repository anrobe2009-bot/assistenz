package com.robertanrob.handyassistent

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class MonitorschutzTest {
    @Test fun produktivquellenVerwendenKeineExplizitenMonitore() {
        var wurzel = File("").absoluteFile
        while (!File(wurzel, "app/src/main").isDirectory && wurzel.parentFile != null) wurzel = wurzel.parentFile
        val main = File(wurzel, "app/src/main")
        val quellen = main.walkTopDown().filter { it.isFile }.toList()
        assertTrue("Keine Dateien unter ${main.path} gefunden", quellen.isNotEmpty())

        val monitor = Regex("""\bsynchronized\s*\(|@(?:[\w]+\.)*Synchronized\b""")
        val treffer = quellen.filter { monitor.containsMatchIn(it.readText()) }
            .map { it.relativeTo(main) }
        assertTrue(
            "R8-VerifyError in Release 1.2.4 beim Zusammenlegen von Lambdas mit Monitoren. " +
                "ReentrantLock oder Atomic-Typen verwenden. Fundstellen: ${treffer.joinToString()}",
            treffer.isEmpty()
        )
    }
}
