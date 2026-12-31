plugins {
    id("com.android.application")
}

android {
    namespace = "com.amirwolf.mangacloud"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.amirwolf.mangacloud"
        minSdk = 24
        targetSdk = 34
        versionCode = ((findProperty("cloudVersionCode") as String?) ?: "1").toInt()
        versionName = (findProperty("cloudVersionName") as String?) ?: "1.0"
    }

    splits {
        abi {
            isEnable = true
            reset()
            include("arm64-v8a", "armeabi-v7a", "x86", "x86_64")
            isUniversalApk = true
        }
    }

    packaging { jniLibs { useLegacyPackaging = true; keepDebugSymbols += "**/lib*.so" } }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
}

dependencies {
    implementation("androidx.webkit:webkit:1.12.1")
}
