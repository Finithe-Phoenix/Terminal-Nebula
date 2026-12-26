"""Disposable GitHub emulator only. Never run commands on an existing install."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import statistics
import subprocess
import time

PACKAGE = "dev.nebula.terminal.benchmark"
DRIVER = "dev.nebula.terminal.debug.test/dev.nebula.terminal.LaunchDriver"
APK = Path("android/app/build/outputs/apk/benchmark/app-benchmark.apk")
OUTPUT = Path("evidence")
PAIRS = 60


def adb(*args):
    return subprocess.check_output(["adb", *args], timeout=45, text=True).strip()


def log(pattern):
    deadline = time.monotonic() + 18
    while time.monotonic() < deadline:
        data = adb("logcat", "-d", "-v", "raw", "-s", "NebLaunch:I")
        matches = re.findall(pattern, data, re.M)
        if len(matches) == 1:
            return matches[0]
        if matches:
            raise AssertionError(f"Repeated event {pattern}")
        time.sleep(.12)
    raise RuntimeError(f"Timeout waiting for {pattern}")


def timing(sample, serial, start, ready):
    pid, hot, mode, created, resumed, prompt, commit = ready
    if (hot, mode) != (str(bool(sample % 2)).lower(), str(serial).lower()):
        raise ValueError("Unexpected lifecycle or verification mode")
    start, created, resumed, prompt, commit = map(int, (start, created, resumed, prompt, commit))
    if not (0 < created <= resumed <= prompt <= commit and 0 < start <= resumed):
        raise ValueError("Invalid clock sequence")
    if (created < start) != bool(sample % 2):
        raise ValueError("Activity was recreated or reused unexpectedly")
    return dict(sample=sample, app_pid=int(pid), serial=serial, hot=bool(sample % 2),
                created_ns=created, start_ns=start, resumed_ns=resumed,
                prompt_ns=prompt, commit_ns=commit, elapsed_ns=commit - start)


def launch(sample, serial):
    adb("shell", "am", "start", "-n", DRIVER, "--ei", "sample", str(sample),
        "--ez", "serial", str(serial).lower())
    start = log(rf"^start {sample} (\d+)$")
    ready = log(rf"^ready {sample} (\d+) (true|false) (true|false) (\d+) (\d+) (\d+) (\d+)$")
    row = timing(sample, serial, start, ready)
    # Validate actual keyboard routing, shell execution and state after the timer.
    # The app never receives a command in its launch Intent.
    focus = adb("shell", "dumpsys", "window", "windows")
    if not any(PACKAGE + "/dev.nebula.terminal.MainActivity" in line and "mCurrentFocus=" in line
               for line in focus.splitlines()):
        focus = adb("shell", "dumpsys", "window")
        if not any(PACKAGE + "/dev.nebula.terminal.MainActivity" in line and "mCurrentFocus=" in line
                   for line in focus.splitlines()):
            raise RuntimeError("Terminal window lost focus")
    command = (f"n={sample}; " if sample % 2 == 0 else "") + f"log -t NebLaunch check-{sample}-$n-$$"
    adb("shell", "input text " + shlex.quote(command.replace(" ", "%s")))
    adb("shell", "input", "keyevent", "ENTER")
    row["shell_pid"] = int(log(rf"^check-{sample}-{sample - sample % 2}-(\d+)$"))
    return row


def summary(rows):
    if len(rows) != PAIRS * 2 or any(row["sample"] != i for i, row in enumerate(rows)):
        raise ValueError("Incomplete sequence")
    for cold, hot in zip(rows[::2], rows[1::2]):
        if (cold["hot"] or not hot["hot"] or cold["commit_ns"] >= hot["start_ns"]
                or any(cold[k] != hot[k] for k in ("created_ns", "app_pid", "shell_pid", "serial"))):
            raise ValueError("Resumption lost the process, activity or PTY")
    result = {}
    for serial in (True, False):
        for hot in (False, True):
            values = sorted(row["elapsed_ns"] for row in rows if row["serial"] == serial and row["hot"] == hot)
            if len(values) != 30:
                raise ValueError("Expected 30 observations per cell")
            name = ("serial" if serial else "early") + ("_hot" if hot else "_cold")
            result[name] = dict(n=len(values), median_ms=statistics.median(values) / 1e6,
                                p95_ms=values[math.ceil(.95 * len(values)) - 1] / 1e6)
    return result


def run():
    if os.environ.get("GITHUB_ACTIONS") != "true" or adb("shell", "getprop", "ro.kernel.qemu") != "1":
        raise RuntimeError("Only supported on disposable GitHub emulators")
    if adb("shell", "pm", "list", "packages", PACKAGE):
        raise RuntimeError("Benchmark install already exists")
    adb("install", str(APK))
    adb("shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "0")
    adb("shell", "svc", "wifi", "disable")
    adb("shell", "svc", "data", "disable")
    records = []
    result = dict(commit=os.environ["GITHUB_SHA"], apk_sha256=hashlib.sha256(APK.read_bytes()).hexdigest(),
                  api=adb("shell", "getprop", "ro.build.version.sdk"),
                  abi=adb("shell", "getprop", "ro.product.cpu.abi"), samples=records)
    for pair in range(PAIRS):
        serial = pair % 4 in (0, 3)
        if adb("shell", "pm", "clear", PACKAGE) != "Success":
            raise RuntimeError("Cannot prepare empty benchmark install")
        adb("shell", "pm", "grant", PACKAGE, "android.permission.POST_NOTIFICATIONS")
        if adb("shell", "pidof " + PACKAGE + " || true"):
            raise RuntimeError("Cold process still running")
        for sample in (pair * 2, pair * 2 + 1):
            item = launch(sample, serial)
            records.append(item)
            (OUTPUT / "startup.json").write_text(json.dumps(result, indent=2) + "\n")
            print("launch", sample, item["elapsed_ns"] / 1e6, flush=True)
    result["summary"] = summary(records)
    (OUTPUT / "startup.json").write_text(json.dumps(result, indent=2) + "\n")
    print("NEBULA_STARTUP_OK", result["summary"])


if __name__ == "__main__":
    run()
