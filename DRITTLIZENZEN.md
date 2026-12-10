# Drittsoftware und Modelle

Die App steht unter der GNU General Public License Version 3 (siehe [LICENSE](LICENSE)). Die folgenden Lizenzen gelten für die jeweiligen Komponenten.

| Komponente | Verwendung | Lizenz |
| --- | --- | --- |
| [Linphone SDK für Android 5.4.62](https://gitlab.linphone.org/BC/public/linphone-sdk) | SIP-Telefonie, im APK enthalten | GPLv3 |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | Referenzcode für die Weckwort-Erkennung | Apache-2.0 |
| [openWakeWord, Alexa v0.1](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) | `alexa_v0.1.onnx`, Download nach Bestätigung | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [openWakeWord, Hey Jarvis v0.1](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) | `hey_jarvis_v0.1.onnx`, Download nach Bestätigung | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [openWakeWord, Hey Mycroft v0.1](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) | `hey_mycroft_v0.1.onnx`, Download nach Bestätigung | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) |
| [AndroidX](https://github.com/androidx/androidx) | Compose BOM, Compose UI, UI Graphics, Material 3, Activity Compose, Core KTX, Lifecycle Runtime Compose, Security Crypto, Media, Media3 ExoPlayer und Compose UI Tooling im Debug-Build | Apache-2.0 |
| [OkHttp 4.12.0](https://github.com/square/okhttp) | HTTP-Client | Apache-2.0 |
| [ONNX Runtime 1.19.2](https://github.com/microsoft/onnxruntime) | Android-Inferenz und JVM-Gleichlauftest | MIT |
| [JUnit 4.13.2](https://github.com/junit-team/junit4) | JVM-Tests | EPL-1.0 |
| [JSON-java 20240303](https://github.com/stleary/JSON-java/tree/20240303) | JVM-Tests | Public Domain laut Projektlizenz |
| [Android Gradle Plugin](https://android.googlesource.com/platform/tools/base/) und [Kotlin Compose Compiler Plugin](https://github.com/JetBrains/kotlin) | Build-Werkzeuge | Apache-2.0 |

Die Versionen der direkten Abhängigkeiten stehen in [app/build.gradle.kts](app/build.gradle.kts) und [gradle/libs.versions.toml](gradle/libs.versions.toml). Bei Weitergabe des APK sind insbesondere die GPLv3-Pflichten für Linphone und die Hinweise der mitgelieferten Komponenten zu berücksichtigen.
