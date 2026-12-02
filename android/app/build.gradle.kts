plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }
android {
    namespace = "org.plx.community"
    compileSdk = 36
    defaultConfig { applicationId = "org.plx.community"; minSdk = 26; targetSdk = 34; versionCode = 301; versionName = "3.0-preview2" }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}
kotlin { jvmToolchain(17) }
