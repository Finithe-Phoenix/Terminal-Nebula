#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 android/notices.py
toolchain="${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME}/toolchains/llvm/prebuilt/linux-x86_64/bin"
for arch in aarch64 x86_64; do
    abi="$arch"
    if [[ $arch == aarch64 ]]; then abi=arm64-v8a; fi
    target="$arch-linux-android"
    linker="$toolchain/${target}29-clang"
    cargo rustc --release --locked --lib --target "$target" -- \
        -C "linker=$linker" -C link-arg=-Wl,-z,max-page-size=16384
    dest="android/app/src/main/jniLibs/$abi"
    mkdir -p "$dest"
    "$toolchain/llvm-strip" -o "$dest/libneb_core.so" "target/$target/release/libneb_core.so"
done
