#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Stamp the same revision into the Rust command and the signed app assets.
# An edited checkout or a source folder without Git must not claim a clean HEAD.
revision=local
if head=$(git rev-parse --verify HEAD 2>/dev/null) && [[ $head =~ ^[a-f0-9]{40}$ ]] &&
    git diff --quiet HEAD -- && [[ -z $(git ls-files --others --exclude-standard) ]]; then
    revision=$head
fi
export NEBULA_APK_REVISION="$revision"
version=$(sed -n 's/^ *versionName = "\([^"]*\)"$/\1/p' android/app/build.gradle.kts)
[[ $version =~ ^[a-zA-Z0-9.+-]+$ ]]
export NEBULA_APK_VERSION="$version"
python3 android/notices.py
python3 android/tools/ssh.py
android/tools/build.sh
toolchain="${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME}/toolchains/llvm/prebuilt/linux-x86_64/bin"
for arch in aarch64 x86_64; do
    abi="$arch"
    if [[ $arch == aarch64 ]]; then abi=arm64-v8a; fi
    target="$arch-linux-android"
    linker="$toolchain/${target}29-clang"
    export "CC_${arch}_linux_android=$linker" "AR_${arch}_linux_android=$toolchain/llvm-ar"
    dest="android/app/src/main/jniLibs/$abi"
    NEBULA_TOOL_DIGESTS=$(python3 android/tools/manifest.py "$dest")
    export NEBULA_TOOL_DIGESTS
    cargo rustc --release --locked --lib --features backup --target "$target" -- \
        -C "linker=$linker" -C link-arg=-Wl,-z,max-page-size=16384
    "$toolchain/llvm-strip" -o "$dest/libneb_core.so" "target/$target/release/libneb_core.so"
    # Let PackageManager install the PIE under nativeLibraryDir for the device ABI.
    env "CARGO_TARGET_${arch^^}_LINUX_ANDROID_LINKER=$linker" \
        cargo rustc --release --locked --bin neb --features apk-tools --target "$target" -- \
            -C link-arg=-Wl,-z,max-page-size=16384
    "$toolchain/llvm-strip" -o "$dest/libneb_cli.so" "target/$target/release/neb"
    "$toolchain/llvm-readelf" -l "$dest/libneb_cli.so" | grep 'Requesting program interpreter: /system/bin/linker64'
done
printf '%s\n' "$revision" > android/app/src/main/assets/nebula-revision.txt
