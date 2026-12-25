#!/usr/bin/env bash
set -eu
java -m jdk.compiler/com.sun.tools.javac.Main -d target/jni-tests tests/NativeBridge.java
java -Xcheck:jni -Djava.library.path=target/release -cp target/jni-tests dev.nebula.terminal.NativeBridge
