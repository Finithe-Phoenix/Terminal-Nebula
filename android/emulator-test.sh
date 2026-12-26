#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="$PWD/android${PYTHONPATH:+:$PYTHONPATH}"
mkdir -p evidence
capture_result() {
  local status=$?
  set +e
  adb exec-out screencap -p > evidence/final.png
  adb logcat -b crash -d > evidence/crash.log
  adb logcat -d | grep -E "avc: denied|nebula.terminal" > evidence/runtime.log
  if [[ ${GITHUB_ACTIONS:-} == true && $(adb shell getprop ro.kernel.qemu | tr -d '\r') == 1 ]]; then
    # Do not accept a successful script if Android logged an ANR for the app.
    local anr="evidence/anr-$(cat evidence/api.txt).txt"
    adb logcat -b events -d -s am_anr:I | grep -E 'dev\.nebula\.terminal\.(debug|benchmark),' > "$anr"
    if [[ -s "$anr" ]]; then
      echo "Android reported an application ANR" >&2
      status=1
    fi
  fi
  exit "$status"
}
trap capture_result EXIT
variant=debug
if [[ ${NEBULA_LATENCY:-} == true ]]; then
  [[ ${GITHUB_ACTIONS:-} == true && ${NEBULA_PERF:-} == true ]]
  [[ $(adb shell getprop ro.kernel.qemu | tr -d '\r') == 1 ]]
  variant=benchmark
fi
app=dev.nebula.terminal.$variant
dir=android/app/build/outputs/apk
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
  (cd "$dir/$variant" && sha256sum -c "app-$variant.apk.sha256")
fi
adb shell getprop dalvik.vm.heapsize | tr -d '\r' > evidence/heap.txt
adb shell getprop dalvik.vm.heapgrowthlimit | tr -d '\r' > evidence/heapgrowthlimit.txt
adb shell getprop ro.build.version.sdk | tr -d '\r' > evidence/api.txt
if [[ ${NEBULA_UPGRADE:-} == true ]]; then
  python3 android/tools/upgrade-test.py | tee evidence/upgrade.txt
  grep -q NEBULA_UPDATE_COMPLETE evidence/upgrade.txt
  exit 0
fi
if [[ ${NEBULA_IDLE:-} == true || ${NEBULA_JOURNEY:-} == true || ${NEBULA_SESSION:-} == true ]]; then
  [[ ${GITHUB_ACTIONS:-} == true && $variant == debug ]]
  [[ $(adb shell getprop ro.kernel.qemu | tr -d '\r') == 1 ]]
  [[ -z $(adb shell pm list packages "$app" | grep -Fx "package:$app" || true) ]]
  adb install "$dir/debug/app-debug.apk"
  api=$(cat evidence/api.txt)
  if (( api >= 33 )); then adb shell pm grant "$app" android.permission.POST_NOTIFICATIONS; fi
  adb shell settings put system screen_off_timeout 1800000
  adb shell settings put secure show_ime_with_hard_keyboard 0
  if [[ ${NEBULA_SESSION:-} == true ]]; then
    [[ -z ${PYTHONOPTIMIZE:-} ]]
    adb shell wm density 160
    adb shell wm size 1200x840
    sleep 5
    adb shell am start -W -n "$app/dev.nebula.terminal.MainActivity"
    python3 android/terminal-test.py --session-check | tee evidence/session.txt
    grep -q NEBULA_SESSION_OK evidence/session.txt
    python3 android/session_check.py evidence "$dir/debug/app-debug.apk" "$GITHUB_SHA" "$api"
    exit 0
  fi
  if [[ ${NEBULA_JOURNEY:-} == true ]]; then
    [[ "$api" == 35 && -z ${PYTHONOPTIMIZE:-} ]]
    adb shell cmd connectivity airplane-mode enable
    adb shell svc wifi disable
    adb shell svc data disable
    adb shell wm density 160
    adb shell wm size 1200x840
    sleep 5
    adb shell am start -W -n "$app/dev.nebula.terminal.MainActivity"
    python3 android/terminal-test.py --journey | tee evidence/journey.txt
    grep -q NEBULA_JOURNEY_OK evidence/journey.txt
    python3 android/journey.py evidence/journey.json "$dir/debug/app-debug.apk" "$GITHUB_SHA"
    python3 android/terminal-test.py --delivery | tee evidence/delivery.txt
    grep -q NEBULA_DELIVERY_OK evidence/delivery.txt
    python3 android/delivery.py evidence "$dir/debug/app-debug.apk" "$dir/prior/app-debug.apk" "$GITHUB_SHA"
    exit 0
  fi
  adb shell am start -W -n "$app/dev.nebula.terminal.MainActivity"
  python3 android/terminal-test.py --idle | tee evidence/idle.txt
  grep -q NEBULA_IDLE_OK evidence/idle.txt
  grep -q NEBULA_OUTPUT_LOAD_OK evidence/idle.txt
  python3 android/tools/idle.py evidence/idle.json "$dir/debug/app-debug.apk" "$GITHUB_SHA" "$api" --load evidence
  exit 0
fi
adb install -r "$dir/$variant/app-$variant.apk"
if [[ ${NEBULA_BACKUP:-} == true ]]; then
  python3 android/tools/backup-test.py
  grep -q NEBULA_BACKUP_OK "evidence/backup-$(cat evidence/api.txt).txt"
  exit 0
fi
if [[ ${NEBULA_SSH:-} == true ]]; then
  python3 android/tools/ssh-test.py
  grep -q NEBULA_SSH_OK evidence/ssh.txt
  exit 0
fi
if [[ $(cat evidence/api.txt) == 29 && ${NEBULA_CAPACITY:-} != true && ${NEBULA_HISTORY:-} != true ]]; then
  if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    python3 android/tools/install-test.py | tee evidence/package-install.txt
  fi
  adb shell am start -W -n dev.nebula.terminal.debug/dev.nebula.terminal.MainActivity
  python3 android/terminal-test.py --tools-only
  exit 0
fi
adb install -r -t "$dir/androidTest/$variant/app-$variant-androidTest.apk"
if [[ $(cat evidence/api.txt) -ge 33 ]]; then
  adb shell pm grant "$app" android.permission.POST_NOTIFICATIONS
fi
if [[ ${GITHUB_ACTIONS:-} == true && $(adb shell getprop ro.kernel.qemu | tr -d '\r') == 1 ]]; then
  if [[ ${NEBULA_STARTUP:-} == true ]]; then
    (cd android/app/build/outputs/apk/benchmark && sha256sum -c app-benchmark.apk.sha256)
    python3 android/tools/startup.py | tee evidence/startup.txt
    grep -q NEBULA_STARTUP_OK evidence/startup.txt
    exit 0
  fi
  if [[ ${NEBULA_CAPACITY:-} == true || ${NEBULA_HISTORY:-} == true ]]; then
    adb shell settings put secure show_ime_with_hard_keyboard 0
    adb shell wm density 160
    adb shell wm size 1200x840
    sleep 5
    adb shell getprop ro.product.cpu.abi > evidence/abi.txt
    probe=dev.nebula.terminal.debug.test/dev.nebula.terminal.InputProbe
    if [[ ${NEBULA_HISTORY:-} == true ]]; then
      adb shell am instrument -w -e capacity history "$probe" | tee evidence/history.txt
      grep -q NEBULA_LONG_HISTORY_OK evidence/history.txt
      grep -q NEBULA_INPUT_PRESSURE_OK evidence/history.txt
      grep -q NEBULA_RAW_OK evidence/history.txt
      adb exec-out run-as dev.nebula.terminal.debug cat files/queue-keys.jsonl > evidence/keys.jsonl
      python3 android/tools/check-input.py evidence/keys.jsonl --mode keys --arch x86_64
      grep -q NEBULA_DAMAGED_DB_PRESERVED evidence/history.txt
      adb exec-out run-as dev.nebula.terminal.debug cat cache/match.png > evidence/match.png
      exit 0
    fi
    adb shell am instrument -w -e capacity create "$probe" | tee evidence/twenty.txt
    grep -q NEBULA_CAPACITY_OK evidence/twenty.txt
    grep -q NEBULA_DAMAGED_DB_PRESERVED evidence/twenty.txt
    adb exec-out run-as dev.nebula.terminal.debug cat cache/switcher.png > evidence/switcher.png
    adb shell am force-stop dev.nebula.terminal.debug
    adb shell am instrument -w -e capacity restore "$probe" | tee evidence/restore.txt
    grep -q NEBULA_RESTORE_20_OK evidence/restore.txt
    grep -q NEBULA_DAMAGED_DB_PRESERVED evidence/restore.txt
    exit 0
  fi
  if [[ ${NEBULA_PERF:-} == true ]]; then
    adb shell settings put secure show_ime_with_hard_keyboard 0
    adb shell wm density 160
    adb shell wm size 1200x840
    sleep 5
    adb shell wm size > evidence/display.txt
    adb shell wm density >> evidence/display.txt
    adb shell getprop ro.product.cpu.abi >> evidence/display.txt
    adb shell am instrument -w -e performance true "$app.test/dev.nebula.terminal.InputProbe" | tee evidence/performance.txt
    if ! grep -q NEBULA_PERF_OK evidence/performance.txt; then
      if [[ $variant == benchmark ]]; then exit 1; fi
      for capture in direct cached; do
        adb exec-out run-as dev.nebula.terminal.debug cat "cache/$capture.png" > "evidence/$capture.png" || true
      done
      exit 1
    fi
    grep -q NEBULA_SCROLL_OK evidence/performance.txt
    python3 android/tools/latency.py evidence/performance.txt "$variant" "$GITHUB_SHA" \
      "$dir/$variant/app-$variant.apk" > evidence/latency.json
    # Exercise read-only measurements outside instrumentation, including benchmark.
    adb shell am start -W -n "$app/dev.nebula.terminal.MainActivity"
    flags=(--channel "$variant" --apk "$dir/$variant/app-$variant.apk" --commit "$GITHUB_SHA")
    python3 android/tools/device-metrics.py smoke "${flags[@]}" > evidence/collector-smoke.json
    python3 android/tools/check-metrics.py smoke evidence/collector-smoke.json "${flags[@]}"
    exit 0
  fi
  adb shell settings put secure show_ime_with_hard_keyboard 1
  if [[ ${NEBULA_TABLET:-} == true ]]; then
    adb shell wm density 160
    adb shell wm size 1200x840
    adb shell settings put system font_scale 1.3
    sleep 4
  fi
fi
adb shell pm list packages | grep -i talkback > evidence/talkback.txt || echo "No TalkBack package detected" > evidence/talkback.txt
adb shell wm size > evidence/display.txt
adb shell settings get system font_scale >> evidence/display.txt
adb shell am instrument -w dev.nebula.terminal.debug.test/dev.nebula.terminal.InputProbe | tee evidence/input-test.txt
grep -q "NEBULA_DISPLAY_OK" evidence/input-test.txt
if [[ ${NEBULA_TABLET:-} == true ]]; then
  grep -q "NEBULA_IME_ROUNDTRIP_OK" evidence/input-test.txt
fi
awk '/NEBULA_INPUT_END/{show=0} show{print} /NEBULA_INPUT_REPORT/{show=1}' evidence/input-test.txt > evidence/input.jsonl
arch="$(adb shell getprop ro.product.cpu.abi | tr -d '\r' | sed 's/^arm64-v8a$/aarch64/')"
python3 android/tools/check-input.py evidence/input.jsonl --arch "$arch"
awk '/NEBULA_KEYS_END/{show=0} show{print} /NEBULA_KEYS_REPORT/{show=1}' evidence/input-test.txt > evidence/keys.jsonl
python3 android/tools/check-input.py evidence/keys.jsonl --mode keys --arch "$arch"
adb shell am force-stop dev.nebula.terminal.debug
adb shell am instrument -w -e projects true dev.nebula.terminal.debug.test/dev.nebula.terminal.InputProbe | tee evidence/workspace-test.txt
grep -q "NEBULA_WORKSPACES_OK" evidence/workspace-test.txt
# Only change accessibility settings on the disposable Actions tablet.
if [[ ${GITHUB_ACTIONS:-} == true && ${NEBULA_TABLET:-} == true && $(adb shell getprop ro.kernel.qemu | tr -d '\r') == 1 ]]; then
  reader=com.google.android.marvin.talkback
  # Keep the system notification permission prompt from covering the test window.
  adb shell pm grant "$reader" android.permission.POST_NOTIFICATIONS
  adb shell dumpsys package "$reader" | grep -m1 versionName >> evidence/talkback.txt || true
  adb shell settings put secure enabled_accessibility_services "$reader/com.google.android.marvin.talkback.TalkBackService"
  adb shell settings put secure accessibility_enabled 1
  sleep 8
  adb shell input keyevent HOME
  adb shell dumpsys accessibility > evidence/accessibility.txt
  adb shell am instrument -w -e talkback true dev.nebula.terminal.debug.test/dev.nebula.terminal.InputProbe | tee -a evidence/talkback.txt
  adb shell settings delete secure enabled_accessibility_services
  adb shell settings put secure accessibility_enabled 0
  grep -q NEBULA_TALKBACK_FOCUS_OK evidence/talkback.txt
fi
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
  adb shell am force-stop dev.nebula.terminal.debug
  adb shell am instrument -w -e files true dev.nebula.terminal.debug.test/dev.nebula.terminal.InputProbe | tee evidence/files-test.txt
  grep -q "NEBULA_FILES_OK" evidence/files-test.txt
fi
adb shell am force-stop dev.nebula.terminal.debug
adb shell am start -W -n dev.nebula.terminal.debug/dev.nebula.terminal.MainActivity
if [[ ${NEBULA_TABLET:-} == true ]]; then
  python3 android/terminal-test.py --tablet
else
  python3 android/terminal-test.py
fi
