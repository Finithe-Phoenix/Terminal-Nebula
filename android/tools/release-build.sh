#!/usr/bin/env bash
# Run in a clean checkout. No signing configuration or owner key required.
set -euo pipefail
cd "$(dirname "$0")/../.."
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/27.3.13750724"
export RUSTUP_TOOLCHAIN=1.101.0
# rust-embed records creation times for the localization files in age.
# Choose the revision timestamp rather than the Cargo extraction time.
SOURCE_DATE_EPOCH=$(git show -s --format=%ct HEAD)
[[ "$SOURCE_DATE_EPOCH" =~ ^[0-9]+$ ]]
export SOURCE_DATE_EPOCH
if [[ ! -f "$ANDROID_NDK_HOME/source.properties" ]]; then
    sdkmanager --install "ndk;27.3.13750724"
fi
rustup toolchain install "$RUSTUP_TOOLCHAIN" --profile minimal --target aarch64-linux-android,x86_64-linux-android
android/build-native.sh
test "$(cat android/app/src/main/assets/nebula-revision.txt)" = "$(git rev-parse HEAD)"
(cd android && ./gradlew --no-build-cache :app:packageRelease :app:packagePilot)
out=android/app/build/outputs/apk/release
python3 android/notices.py --verify "$out/app-release-unsigned.apk"
python3 android/tools/verify-apk.py "$out/app-release-unsigned.apk"
(
    cd "$out"
    sha256sum app-release-unsigned.apk > app-release-unsigned.apk.sha256
    {
        git rev-parse HEAD
        echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"
        rustc -V
        cargo -V
        java -version 2>&1
        python3 -V
        grep Pkg.Revision "$ANDROID_NDK_HOME/source.properties"
        grep Pkg.Revision "$ANDROID_HOME/build-tools/35.0.0/source.properties"
        grep Pkg.Revision "$ANDROID_HOME/platforms/android-35/source.properties"
    } > toolchain.txt
)

pilot=android/app/build/outputs/apk/pilot
python3 android/notices.py --verify "$pilot/app-pilot-unsigned.apk"
python3 android/tools/verify-apk.py "$pilot/app-pilot-unsigned.apk"
cp "$out/toolchain.txt" "$pilot/"
(cd "$pilot" && sha256sum app-pilot-unsigned.apk > app-pilot-unsigned.apk.sha256)
