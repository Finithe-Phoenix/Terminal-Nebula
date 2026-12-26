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


def timing(sample, defer, start, ready):
    pid, hot, mode, *times = ready
    created, resumed, first, allowed, seen, focused, prompt, commit, skipped, last_skip = map(int, times)
    if (hot, mode) != (str(bool(sample % 2)).lower(), str(defer).lower()):
        raise ValueError("Unexpected lifecycle or drawing mode")
    start = int(start)
    if not (resumed <= first <= allowed <= seen <= prompt and resumed <= focused <= prompt):
        raise ValueError("Out-of-order traversal, prompt or focus")
    if not (0 <= skipped <= 6 and int(pid) > 0):
        raise ValueError("Invalid cancellation count or app PID")
    if skipped:
        if (not defer or sample % 2 or not first <= last_skip <= allowed
                or last_skip - first >= 100_000_000):
            raise ValueError("Cancelled a draw outside the experiment")
    elif first != allowed or last_skip:
        raise ValueError("Unaccounted traversal")
    if not (0 < created <= resumed <= prompt <= commit and 0 < start <= resumed):
        raise ValueError("Invalid clock sequence")
    if (created < start) != bool(sample % 2):
        raise ValueError("Activity was recreated or reused unexpectedly")
    return dict(sample=sample, app_pid=int(pid), defer=defer, hot=bool(sample % 2),
                created_ns=created, start_ns=start, resumed_ns=resumed,
                first_pass_ns=first, allowed_ns=allowed, seen_ns=seen, focus_ns=focused,
                skipped=skipped, last_skip_ns=last_skip, prompt_ns=prompt, commit_ns=commit,
                elapsed_ns=commit - start)


def panel_timing(sample, start, ready, *, single=False):
    pid, hot, count, *times = ready
    created, started, resumed, first, seen, focused, prompt, committed = map(int, times)
    start, pid, count = int(start), int(pid), int(count)
    if (hot != str(bool(sample % 2)).lower() or pid <= 0
            or count != (1 if single or sample // 2 % 4 in (1, 2) else 4)):
        raise ValueError("Unexpected lifecycle, process or terminal count")
    if not (0 < start <= started <= resumed <= first <= seen <= prompt <= committed
            and resumed <= focused <= prompt and 0 < created <= started):
        raise ValueError("Out-of-order launch, traversal, prompt or focus")
    if (created < start) != bool(sample % 2):
        raise ValueError("Activity was recreated or reused unexpectedly")
    return dict(sample=sample, app_pid=pid, hot=bool(sample % 2), allocated=count,
                created_ns=created, start_ns=start, started_ns=started, resumed_ns=resumed,
                first_pass_ns=first, seen_ns=seen, focus_ns=focused, prompt_ns=prompt,
                commit_ns=committed, elapsed_ns=committed - start)


def layout_timing(sample, start, ready, layout):
    row = panel_timing(sample, start, ready, single=True)
    row["early"] = sample // 2 % 4 in (1, 2)
    if row["hot"]:
        if layout is not None:
            raise ValueError("Unexpected layout read during reattachment")
        return row
    mode, *times = layout
    service, opening, opened, *extra, delivered = map(int, times)
    if extra:
        if len(extra) != 1 or not max(service, opened) <= extra[0] <= delivered:
            raise ValueError("Invalid storage completion timestamp")
        row["loaded_ns"] = extra[0]
    if (mode != str(row["early"]).lower()
            or not row["created_ns"] <= opening <= opened <= delivered <= row["seen_ns"]
            or not row["created_ns"] <= service <= delivered
            or not row["early"] and opening < service):
        raise ValueError("Invalid layout mode or clock order")
    row.update(service_ns=service, opening_ns=opening, opened_ns=opened, delivered_ns=delivered)
    return row


def launch(sample, early):
    adb("shell", "am", "start", "-n", DRIVER, "--ei", "sample", str(sample),
        "--ez", "early", str(early).lower())
    start = log(rf"^start {sample} (\d+)$")
    ready = log(rf"^ready {sample} (\d+) (true|false) ([14])" + r" (\d+)" * 8 + "$")
    layout = None if sample % 2 else log(rf"^layout {sample} (true|false)" + r" (\d+)" * 5 + "$")
    row = layout_timing(sample, start, ready, layout)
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


def distribution(values):
    values = sorted(values)
    if len(values) != 30:
        raise ValueError("Expected 30 observations per cell")
    return dict(n=len(values), median_ms=statistics.median(values) / 1e6,
                p95_ms=values[math.ceil(.95 * len(values)) - 1] / 1e6)


def summary(rows):
    if len(rows) != PAIRS * 2 or any(row["sample"] != i for i, row in enumerate(rows)):
        raise ValueError("Incomplete sequence")
    for i, row in enumerate(rows):
        fields = [row[k] for k in ("created_ns", "resumed_ns", "first_pass_ns", "allowed_ns",
                                    "seen_ns", "focus_ns", "prompt_ns", "commit_ns", "skipped",
                                    "last_skip_ns")]
        expected = timing(i, i // 2 % 4 in (1, 2), row["start_ns"],
                          (row["app_pid"], str(row["hot"]).lower(), str(row["defer"]).lower(), *fields))
        if row["shell_pid"] <= 0 or row != dict(expected, shell_pid=row["shell_pid"]):
            raise ValueError("Inconsistent startup record")
    for cold, hot in zip(rows[::2], rows[1::2]):
        if (cold["commit_ns"] >= hot["start_ns"]
                or any(cold[k] != hot[k] for k in ("created_ns", "app_pid", "shell_pid", "defer"))):
            raise ValueError("Resumption lost the process, activity or PTY")
    result = {}
    for defer in (False, True):
        for hot in (False, True):
            cell = [row for row in rows if row["defer"] == defer and row["hot"] == hot]
            name = ("bounded" if defer else "immediate") + ("_hot" if hot else "_cold")
            data = distribution(row["elapsed_ns"] for row in cell)
            data["cancelled_launches"] = sum(row["skipped"] > 0 for row in cell)
            for stage in ("resumed", "first_pass", "allowed", "seen", "focus", "prompt"):
                data[stage] = distribution(row[stage + "_ns"] - row["start_ns"] for row in cell)
            result[name] = data
    return result


def panel_summary(rows):
    return stages(rows, False)


def layout_summary(rows):
    return stages(rows, True)


def storage_summary(rows):
    return stages(rows, True, timed_storage=True)


def stages(rows, layout, *, timed_storage=False):
    if len(rows) != PAIRS * 2:
        raise ValueError("Incomplete sequence")
    for i, row in enumerate(rows):
        if any(type(v) is not (bool if k in ("hot", "early") else int) for k, v in row.items()):
            raise ValueError("Invalid measurement type")
        fields = [row[k] for k in ("created_ns", "started_ns", "resumed_ns", "first_pass_ns",
                                    "seen_ns", "focus_ns", "prompt_ns", "commit_ns")]
        ready = [row["app_pid"], str(row["hot"]).lower(), row["allocated"], *fields]
        if layout:
            opening = None
            if not i % 2:
                opening = [str(row["early"]).lower(), row["service_ns"], row["opening_ns"], row["opened_ns"]]
                if timed_storage:
                    if "loaded_ns" not in row:
                        raise ValueError("Missing storage completion timestamp")
                    opening.append(row["loaded_ns"])
                opening.append(row["delivered_ns"])
            expected = layout_timing(i, row["start_ns"], ready, opening)
        else:
            expected = panel_timing(i, row["start_ns"], ready)
        if row["shell_pid"] <= 0 or row != dict(expected, shell_pid=row["shell_pid"]):
            raise ValueError("Inconsistent startup record")
        if i % 2:
            cold = rows[i - 1]
            if any(cold[k] != row[k] for k in ("created_ns", "app_pid", "shell_pid", "allocated")):
                raise ValueError("Resumption lost the process, activity or PTY")
        if i and rows[i-1]["commit_ns"] >= row["start_ns"]:
            raise ValueError("Overlapping launches")
    result = {}
    groups = {False: "service", True: "early"} if layout else {4: "four", 1: "one"}
    for mode, label in groups.items():
        for hot in (False, True):
            cell = [row for row in rows if row["early" if layout else "allocated"] == mode and row["hot"] == hot]
            name = label + ("_hot" if hot else "_cold")
            data = distribution(row["elapsed_ns"] for row in cell)
            for stage in ("started", "resumed", "first_pass", "seen", "focus", "prompt"):
                data[stage] = distribution(row[stage + "_ns"] - row["start_ns"] for row in cell)
            if not hot:
                data["create_to_start"] = distribution(row["started_ns"] - row["created_ns"] for row in cell)
                if layout:
                    data["database_open"] = distribution(r["opened_ns"] - r["opening_ns"] for r in cell)
                    data["service_wait"] = distribution(r["delivered_ns"] - r["service_ns"] for r in cell)
                    if timed_storage:
                        data["service_to_loaded"] = distribution(r["loaded_ns"] - r["service_ns"] for r in cell)
                        data["loaded_to_delivery"] = distribution(r["delivered_ns"] - r["loaded_ns"] for r in cell)
                    data["open_before_service"] = sum(r["opened_ns"] <= r["service_ns"] for r in cell)
            result[name] = data
    return result


def review(report, apk, commit):
    record = json.loads(Path(report).read_text())
    analyze = {"first-draw-v1": summary, "panel-count-v1": panel_summary,
               "layout-open-v1": layout_summary, "layout-open-v2": storage_summary}.get(record.get("protocol"))
    if (not analyze or record["commit"] != commit
            or record["apk_sha256"] != hashlib.sha256(Path(apk).read_bytes()).hexdigest()):
        raise ValueError("Incorrect protocol, revision or APK")
    stats = analyze(record["samples"])
    if record["summary"] != stats:
        raise ValueError("Summary does not match samples")
    return stats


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
    result = dict(protocol="layout-open-v2", commit=os.environ["GITHUB_SHA"], apk_sha256=hashlib.sha256(APK.read_bytes()).hexdigest(),
                  api=adb("shell", "getprop", "ro.build.version.sdk"),
                  abi=adb("shell", "getprop", "ro.product.cpu.abi"), samples=records)
    for pair in range(PAIRS):
        early = pair % 4 in (1, 2)
        if adb("shell", "pm", "clear", PACKAGE) != "Success":
            raise RuntimeError("Cannot prepare empty benchmark install")
        adb("shell", "pm", "grant", PACKAGE, "android.permission.POST_NOTIFICATIONS")
        if adb("shell", "pidof " + PACKAGE + " || true"):
            raise RuntimeError("Cold process still running")
        for sample in (pair * 2, pair * 2 + 1):
            item = launch(sample, early)
            records.append(item)
            (OUTPUT / "startup.json").write_text(json.dumps(result, indent=2) + "\n")
            print("launch", sample, item["elapsed_ns"] / 1e6, flush=True)
    result["summary"] = storage_summary(records)
    (OUTPUT / "startup.json").write_text(json.dumps(result, indent=2) + "\n")
    print("NEBULA_STARTUP_OK", result["summary"])


if __name__ == "__main__":
    run()
