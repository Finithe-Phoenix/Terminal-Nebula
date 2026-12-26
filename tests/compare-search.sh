#!/usr/bin/env bash
# Compare two prebuilt release libraries using this checkout's JNI harness.
set -euo pipefail
cd "$(dirname "$0")/.."
before=$(realpath "${1:?directory containing the reference libneb_core.so}")
after=$(realpath "${2:?directory containing the candidate libneb_core.so}")
dest="${CARGO_TARGET_DIR:-target}/perf-host"
java -m jdk.compiler/com.sun.tools.javac.Main -d "$dest" tests/{NativeBridge,HostBench}.java
sample() {
  local library=$1 label=$2
  printf '%s ' "$label"
  timeout 30s java -Xms32m -Xmx32m -XX:+UseSerialGC -Djava.library.path="$library" \
      -cp "$dest" dev.nebula.terminal.HostBench --search-memory | tail -1
}
for ((round=0; round<15; round++)); do
  sample "$before" before
  sample "$after" after
  sample "$after" after
  sample "$before" before
done
