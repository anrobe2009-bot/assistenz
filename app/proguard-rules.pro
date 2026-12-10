# Protokoll: Log.i/d/v sind im Release entfernt (kein Gespraechstext, keine Nummern im System-Log).
-assumenosideeffects class android.util.Log {
    public static int v(...);
    public static int d(...);
    public static int i(...);
}

# Tink (security-crypto): nur Annotationen, zur Laufzeit nicht noetig.
-dontwarn com.google.errorprone.annotations.**

# ONNX Runtime (JNI sucht Klassen und Felder nach Namen) und Media3.
-keep class ai.onnxruntime.** { *; }
-dontwarn ai.onnxruntime.**
