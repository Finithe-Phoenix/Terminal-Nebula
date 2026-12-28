plugins {
    id("com.android.application") version "8.9.2"
    id("org.jetbrains.kotlin.android") version "2.1.20"
}

android {
    namespace = "dev.nebula.terminal"
    compileSdk = 35
    buildToolsVersion = "35.0.0"

    defaultConfig {
        applicationId = "dev.nebula.terminal"
        testInstrumentationRunner = "dev.nebula.terminal.InputProbe"
        minSdk = 29
        targetSdk = 35
        versionCode = 42
        versionName = "0.4.33-adaptativa"
    }

    // Build a second instrumentation package targeting the non-debuggable APK.
    if (providers.gradleProperty("measureInput").orNull == "true") {
        testBuildType = "benchmark"
    }

    packaging {
        jniLibs {
            useLegacyPackaging = true
            // The hashes embedded by Rust cover the exact PackageManager files.
            keepDebugSymbols += "**/*.so"
        }
    }
    buildTypes {
        debug { applicationIdSuffix = ".debug" }
        create("pilot") {
            initWith(getByName("release"))
            applicationIdSuffix = ".pilot"
            isDebuggable = false
        }
        create("benchmark") {
            initWith(getByName("release"))
            applicationIdSuffix = ".benchmark"
            signingConfig = signingConfigs.getByName("debug")
            isDebuggable = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }

dependencies { implementation(files("../build/downloads/ssh-android.jar")) }

val verifyNative by tasks.registering {
    doLast {
        check(file("../build/downloads/ssh-android.jar").isFile) { "Run android/build-native.sh" }
        for (abi in listOf("arm64-v8a", "x86_64")) {
            for (name in listOf("libneb_core.so", "libneb_cli.so", "libneb_git.so", "libneb_python.so", "libpython3.14.so")) {
                check(file("src/main/jniLibs/$abi/$name").isFile) {
                    "Missing $abi $name. Run android/build-native.sh first."
                }
            }
        }
    }
}
tasks.named("preBuild") { dependsOn(verifyNative) }
