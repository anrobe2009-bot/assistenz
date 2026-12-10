import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

// Release-Signatur (optional): Pfad zu einer keystore.properties ausserhalb des Projekts (nie ins Repository), gesetzt ueber die
// Umgebungsvariable HA_KEYSTORE_PROPERTIES oder die Gradle-Property haKeystoreProperties. Die Datei enthaelt storeFile, storePassword,
// keyAlias und keyPassword. Ohne Angabe wird nicht signiert; Debug-Baeume funktionieren ohne Schluessel.
val haSchluesselProps: File? =
    (System.getenv("HA_KEYSTORE_PROPERTIES") ?: findProperty("haKeystoreProperties") as String?)
        ?.takeIf { it.isNotBlank() }?.let { File(it) }
val haProps: Properties? =
    if (haSchluesselProps != null && haSchluesselProps.exists()) Properties().also { p -> haSchluesselProps.inputStream().use { p.load(it) } } else null

android {
    namespace = "com.robertanrob.handyassistent"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.robertanrob.handyassistent"
        minSdk = 26
        targetSdk = 35
        versionCode = 30
        versionName = "1.3.0"
        val baudatum = LocalDate.now(ZoneId.of("Europe/Berlin"))
            .format(DateTimeFormatter.ofPattern("d. MMMM uuuu", Locale.GERMANY))
        buildConfigField("String", "BUILD_DATE", "\"$baudatum\"")
        // ONNX Runtime bringt Bibliotheken fuer jede Bauart mit (je rund 15 MB); Handys und Tablets ab 2017 sind arm64.
        ndk { abiFilters += listOf("arm64-v8a") }
    }

    signingConfigs {
        create("release") {
            if (haProps != null) {
                storeFile = File(haProps.getProperty("storeFile"))
                storePassword = haProps.getProperty("storePassword")
                keyAlias = haProps.getProperty("keyAlias")
                keyPassword = haProps.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            if (haProps != null) signingConfig = signingConfigs.getByName("release")
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }

    testOptions { unitTests.isReturnDefaultValues = true }

    buildFeatures { compose = true; buildConfig = true }
}

// Versionierte Kopie der Release-APK neben die Original-Datei.
tasks.matching { it.name.startsWith("package") }.configureEach {
    doLast {
        val variantName = name.removePrefix("package").replaceFirstChar { it.lowercase() }
        val outDir = layout.buildDirectory.dir("outputs/apk/$variantName").get().asFile
        val versionName = android.defaultConfig.versionName
        outDir.listFiles { f -> f.extension == "apk" && f.name.startsWith("app-") }
            ?.singleOrNull()?.copyTo(File(outDir, "handy-assistent-$versionName-$variantName.apk"), overwrite = true)
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.09.00"))
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.core:core-ktx:1.10.1")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.security:security-crypto:1.1.0-alpha06")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    // Weckwort: ONNX Runtime (MIT). Das Modell selbst liegt nicht im APK (Lizenz siehe DRITTLIZENZEN.md).
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.19.2")
    // Radio: Media3 ExoPlayer (Apache-2.0)
    implementation("androidx.media3:media3-exoplayer:1.4.1")
    // IP-Telefonie ueber die Fritzbox: Linphone SDK (SIP und Ton, GPLv3, siehe DRITTLIZENZEN.md). Nur arm64 wird mitgeliefert.
    implementation("org.linphone:linphone-sdk-android:5.4.62")
    implementation("androidx.media:media:1.7.0")
    debugImplementation("androidx.compose.ui:ui-tooling")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
    // Nur fuer den Gleichlauftest der Weckwort-Kette mit dem Python-Vorbild (JVM, Linux).
    testImplementation("com.microsoft.onnxruntime:onnxruntime:1.19.2")
}
