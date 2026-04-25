# kotlinx.serialization
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.AnnotationsKt
-keepclassmembers class kotlinx.serialization.json.** {
    *** Companion;
}
-keepclasseswithmembers class kotlinx.serialization.json.** {
    kotlinx.serialization.KSerializer serializer(...);
}

# Keep all serializable data classes used by the app
-keep @kotlinx.serialization.Serializable class com.example.rpiwifictrl.data.model.** { *; }
-keepclassmembers class com.example.rpiwifictrl.data.model.** {
    *** Companion;
    kotlinx.serialization.KSerializer serializer(...);
}

# Hilt
-keep class * extends dagger.hilt.android.HiltAndroidApp
-keep class dagger.hilt.android.internal.** { *; }

# Compose preserves preview annotations in non-debug builds otherwise
-keep class androidx.compose.runtime.** { *; }
