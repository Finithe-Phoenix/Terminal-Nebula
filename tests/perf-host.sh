#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cargo build --release --locked --lib --features backup
dest="${CARGO_TARGET_DIR:-target}"
java -m jdk.compiler/com.sun.tools.javac.Main -d "$dest/perf-host" tests/{NativeBridge,HostBench}.java
timeout 30s java -Xms32m -Xmx32m -XX:+UseSerialGC -Djava.library.path="$dest/release" -cp "$dest/perf-host" dev.nebula.terminal.HostBench --search-memory
timeout 150s java -Djava.library.path="$dest/release" -cp "$dest/perf-host" dev.nebula.terminal.HostBench
