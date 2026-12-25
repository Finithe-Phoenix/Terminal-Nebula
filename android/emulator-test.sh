#!/usr/bin/env bash
set -euo pipefail
mkdir -p evidence
trap 'adb exec-out screencap -p > evidence/diagnostic.png; adb logcat -b crash -d > evidence/crash.log; adb logcat -d | grep -E "avc: denied|nebula.terminal" > evidence/runtime.log || true' EXIT
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
adb shell am start -W -n dev.nebula.terminal.debug/dev.nebula.terminal.MainActivity
for attempt in {1..20}; do
    sleep 1
    if adb shell uiautomator dump /sdcard/nebula.xml >/dev/null && adb exec-out cat /sdcard/nebula.xml > evidence/diagnostic.xml; then
        if grep -q '20/20 · PTY OK' evidence/diagnostic.xml && grep -q '/dev/pts/' evidence/diagnostic.xml; then
            echo 'Verified 20 PTY cycles inside the Android app'
            exit 0
        fi
        if grep -q 'Fallo en ciclo' evidence/diagnostic.xml; then break; fi
    fi
done
cat evidence/diagnostic.xml || true
exit 1
