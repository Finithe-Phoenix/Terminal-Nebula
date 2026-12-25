plugins {
    id("com.android.application") version "8.9.2"
    id("org.jetbrains.kotlin.android") version "2.1.20"
}

android {
    namespace = "dev.nebula.terminal"
    compileSdk = 35

    defaultConfig {
        applicationId = "dev.nebula.terminal"
        testInstrumentationRunner = "dev.nebula.terminal.InputProbe"
        minSdk = 29
        targetSdk = 35
        versionCode = 3
        versionName = "0.1.0-sessions"
    }

    buildTypes {
        debug { applicationIdSuffix = ".debug" }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }

val verifyNative by tasks.registering {
    doLast {
        for (abi in listOf("arm64-v8a", "x86_64")) {
            check(file("src/main/jniLibs/$abi/libneb_core.so").isFile) {
                "Missing $abi JNI library. Run android/build-native.sh first."
            }
        }
    }
}
tasks.named("preBuild") { dependsOn(verifyNative) }
