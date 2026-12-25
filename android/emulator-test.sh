#!/usr/bin/env bash
set -euo pipefail
mkdir -p evidence
trap 'adb exec-out screencap -p > evidence/final.png; adb logcat -b crash -d > evidence/crash.log; adb logcat -d | grep -E "avc: denied|nebula.terminal" > evidence/runtime.log || true' EXIT
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
adb shell getprop ro.build.version.sdk | tr -d '\r' > evidence/api.txt
if [[ $(cat evidence/api.txt) == 29 ]]; then
  adb shell am start -W -n dev.nebula.terminal.debug/dev.nebula.terminal.MainActivity
  python3 android/terminal-test.py --tools-only
  exit 0
fi
adb install -r android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
if [[ $(adb shell getprop ro.build.version.sdk | tr -d '\r') -ge 33 ]]; then
  adb shell pm grant dev.nebula.terminal.debug android.permission.POST_NOTIFICATIONS
fi
adb shell am instrument -w dev.nebula.terminal.debug.test/dev.nebula.terminal.InputProbe | tee evidence/input-test.txt
grep -q "NEBULA_INPUT_OK" evidence/input-test.txt
adb shell am force-stop dev.nebula.terminal.debug
adb shell am start -W -n dev.nebula.terminal.debug/dev.nebula.terminal.MainActivity
python3 android/terminal-test.py
