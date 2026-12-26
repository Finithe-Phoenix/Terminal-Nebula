#!/bin/bash
set -euo pipefail
repo=$(realpath "$1")
script=$(realpath "$(dirname "$0")/build.py")
scratch=$(mktemp -d)
trap 'rm -f "$scratch/NativeBridge.java" "$scratch/dev/nebula/terminal/NativeBridge.class"; rmdir "$scratch/dev/nebula/terminal" "$scratch/dev/nebula" "$scratch/dev" "$scratch"' EXIT
cd "$scratch"
python3 "$script" "$repo/tests/NativeBridge.java"
java -m jdk.compiler/com.sun.tools.javac.Main -d . NativeBridge.java
timeout 120s java -Xcheck:jni -Djava.library.path="$repo/target/release" -cp . dev.nebula.terminal.NativeBridge
