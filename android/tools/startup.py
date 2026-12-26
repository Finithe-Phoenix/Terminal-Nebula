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
SHAPE_ROUNDS = 17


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


def cycle_timing(sample, start, ready, layout, draw):
    row = panel_timing(sample, start, ready, single=True)
    row["saved"] = sample % 4 >= 2
    if row["hot"]:
        if layout is not None or draw is not None:
            raise ValueError("Unexpected cold data during reattachment")
        return row
    mode, *times = layout
    service, opening, opened, loaded, delivered = map(int, times)
    begin, returned, cpu, first_commit = map(int, draw)
    if mode != ("saved" if row["saved"] else "empty"):
        raise ValueError("Persisted shell exit or empty layout missing")
    if not row["created_ns"] <= service <= opening <= opened <= loaded <= delivered <= row["seen_ns"]:
        raise ValueError("Invalid service, database or delivery time")
    if not (row["first_pass_ns"] <= begin <= returned and begin <= first_commit
            and 0 <= cpu <= returned - begin + 1_000_000):
        raise ValueError("Invalid first draw or UI CPU time")
    row.update(service_ns=service, opening_ns=opening, opened_ns=opened, loaded_ns=loaded,
               delivered_ns=delivered, draw_ns=begin, returned_ns=returned, draw_cpu_ns=cpu,
               first_commit_ns=first_commit)
    return row


def overlap(row):
    return max(0, min(row["returned_ns"], row["delivered_ns"]) - max(row["draw_ns"], row["loaded_ns"]))


def cycle_summary(rows, *, per_cell=30):
    def timing_stats(values):
        return distribution(values, size=per_cell)

    if len(rows) != per_cell * 4:
        raise ValueError("Incomplete cold launch blocks")
    required = set("sample app_pid shell_pid hot saved allocated start_ns created_ns started_ns resumed_ns first_pass_ns seen_ns focus_ns prompt_ns commit_ns elapsed_ns".split())
    cold = set("service_ns opening_ns opened_ns loaded_ns delivered_ns draw_ns returned_ns draw_cpu_ns first_commit_ns".split())
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or set(r) != (required if i % 2 else required | cold):
            raise ValueError("Unexpected or missing lifecycle fields")
        if any(type(v) is not (bool if k in ("hot", "saved") else int) for k, v in r.items()):
            raise ValueError("Invalid lifecycle data type")
        ready = [r["app_pid"], str(r["hot"]).lower(), r["allocated"],
                 *(r[k+"_ns"] for k in ("created", "started", "resumed", "first_pass", "seen", "focus", "prompt", "commit"))]
        layout = draw = None
        if i % 2 == 0:
            layout = ["saved" if r["saved"] else "empty", *(r[k+"_ns"] for k in (
                "service", "opening", "opened", "loaded", "delivered"))]
            draw = [r[k+"_ns"] for k in ("draw", "returned", "draw_cpu", "first_commit")]
        expected = cycle_timing(i, r["start_ns"], ready, layout, draw)
        if r["shell_pid"] <= 0 or r != dict(expected, shell_pid=r["shell_pid"]):
            raise ValueError("Inconsistent launch record")
        if i and r["start_ns"] <= rows[i-1]["commit_ns"]:
            raise ValueError("Overlapping launches")
        if i % 2:
            if any(r[k] != rows[i-1][k] for k in ("created_ns", "app_pid", "shell_pid", "saved")):
                raise ValueError("Reattachment lost the activity, process or shell")
        elif i % 4 == 2 and any(r[k] == rows[i-2][k] for k in ("app_pid", "shell_pid")):
            raise ValueError("The second cold launch must use new app and shell processes")
    output = {}
    for saved in (False, True):
        for hot in (False, True):
            cell = [r for r in rows if r["hot"] == hot and r["saved"] == saved]
            name = ("saved" if saved else "empty") + ("_hot" if hot else "_cold")
            data = timing_stats(r["elapsed_ns"] for r in cell)
            for stage in ("first_pass", "seen", "focus", "prompt"):
                data[stage] = timing_stats(r[stage+"_ns"] - r["start_ns"] for r in cell)
            if not hot:
                for label, first, last in [
                    ("database_open", "opening", "opened"), ("service_to_loaded", "service", "loaded"),
                    ("loaded_to_delivery", "loaded", "delivered"), ("draw_to_loop", "draw", "returned"),
                    ("draw_to_commit", "draw", "first_commit"), ("first_commit", "start", "first_commit")]:
                    data[label] = timing_stats(r[last+"_ns"] - r[first+"_ns"] for r in cell)
                data["draw_cpu"] = timing_stats(r["draw_cpu_ns"] for r in cell)
                data["overlap"] = timing_stats(overlap(r) for r in cell)
                data["overlapping_samples"] = sum(overlap(r) > 0 for r in cell)
                wait = sum(r["delivered_ns"] - r["loaded_ns"] for r in cell)
                data["overlap_percent"] = round(100 * sum(map(overlap, cell)) / wait, 2) if wait else None
            output[name] = data
    return output


RENDER_FIELDS = ("frame_dropped", "frame_first", "frame_layout_ns", "frame_draw_ns",
                 "frame_sync_ns", "frame_issue_ns", "frame_swap_ns", "frame_gpu_ns", "frame_total_ns")


def render_summary(rows, *, marked_only=False):
    # Keep the original first-frame-v1 validator and archived reports intact.
    lifecycle = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError("Invalid launch record")
        if i % 2:
            lifecycle.append(row)
            continue
        if any(type(row.get(k)) is not int for k in RENDER_FIELDS):
            raise ValueError("Missing or invalid render data")
        if row["frame_dropped"] != 0 or row["frame_first"] not in (0, 1):
            raise ValueError("Dropped frame reports or invalid first-draw marker")
        if row["frame_total_ns"] <= 0 or any(row[k] < -1 for k in RENDER_FIELDS[2:]):
            raise ValueError("Invalid frame duration")
        lifecycle.append({k:v for k,v in row.items() if k not in RENDER_FIELDS})
    stats = cycle_summary(lifecycle, per_cell=2 * SHAPE_ROUNDS if marked_only else 30)
    for saved, name in [(False, "empty_cold"), (True, "saved_cold")]:
        cold = [r for r in rows if r["saved"] == saved and not r["hot"]]
        stats[name]["first_draw_marked"] = sum(r["frame_first"] for r in cold)
        if marked_only:
            # Keep every launch in the lifecycle statistics. Only Android can
            # label the first frame, independently of the ready prompt.
            cold = [r for r in cold if r["frame_first"] == 1]
            if len(cold) < 30:
                raise ValueError("Fewer than 30 confirmed first draws in a cell")
        for k in RENDER_FIELDS[2:]:
            measured = [r[k] for r in cold if r[k] >= 0]
            # Negative values are unsupported durations, never zero time.
            stats[name][k[:-3]] = (distribution(measured, size=len(measured)) if len(measured) >= 30
                                   else {"n":len(measured), "median_ms":None, "p95_ms":None})
    return stats


def confirmed_key_summary(rows):
    return key_summary(rows, marked_only=True)


def key_summary(rows, *, marked_only=False):
    """The shape stays fixed for two cold starts and both live returns."""
    if len(rows) != (16 * SHAPE_ROUNDS if marked_only else 4 * PAIRS):
        raise ValueError("Incomplete button-shape comparison")
    groups = {"rounded": [], "square": []}
    controls = None
    previous = 0
    for i, r in enumerate(rows):
        if (not isinstance(r, dict) or type(r.get("sample")) is not int or r["sample"] != i
                or type(r.get("start_ns")) is not int or r["start_ns"] <= previous
                or type(r.get("commit_ns")) is not int):
            raise ValueError("Incorrect trial order or clock")
        previous = r["commit_ns"]
        square = i // 4 % 4 in (1, 2)
        entries = groups["square" if square else "rounded"]
        record = dict(r, sample=len(entries))
        if i % 2 == 0:
            count = record.pop("key_count", None)
            flat = record.pop("square_count", None)
            if type(count) is not int or type(flat) is not int or count <= 0 or flat != (count if square else 0):
                raise ValueError("Invalid control count or appearance")
            if controls is None:
                controls = count
            if controls != count or (not marked_only and r.get("frame_first") != 1):
                raise ValueError("Unequal controls or missing first frame")
        entries.append(record)
    # Each partition has the same four-step sequence as first-frame-v2.
    return {shape+"_"+name:data for shape, group in groups.items()
            for name, data in render_summary(group, marked_only=marked_only).items()}


def launch(sample):
    adb("shell", "am", "start", "-n", DRIVER, "--ei", "sample", str(sample))
    start = log(rf"^start {sample} (\d+)$")
    ready = log(rf"^ready {sample} (\d+) (true|false) ([14])" + r" (\d+)" * 8 + "$")
    layout = draw = None
    if sample % 2 == 0:
        layout = log(rf"^layout {sample} (empty|saved|unexpected)" + r" (\d+)" * 5 + "$")
        draw = [*log(rf"^draw {sample} (\d+) (\d+) (\d+)$"), log(rf"^first {sample} (\d+)$")]
    row = cycle_timing(sample, start, ready, layout, draw)
    if not row["hot"]:
        caps = log(rf"^caps {sample} (\d+) (\d+)$")
        row["key_count"], row["square_count"] = map(int, caps)
        metrics = log(rf"^render {sample}" + r" (-?\d+)" * len(RENDER_FIELDS) + "$")
        row.update(zip(RENDER_FIELDS, map(int, metrics), strict=True))
    # Validate actual keyboard routing, shell execution and state after the timer.
    # The app never receives a command in its launch Intent.
    focus = adb("shell", "dumpsys", "window", "windows")
    if not any(PACKAGE + "/dev.nebula.terminal.MainActivity" in line and "mCurrentFocus=" in line
               for line in focus.splitlines()):
        focus = adb("shell", "dumpsys", "window")
        if not any(PACKAGE + "/dev.nebula.terminal.MainActivity" in line and "mCurrentFocus=" in line
                   for line in focus.splitlines()):
            raise RuntimeError("Terminal window lost focus")
    prefix = ""
    if sample % 4 == 0:
        prefix = f"n={sample}; echo $n > .launch && "
    elif sample % 4 == 2:
        prefix = f"n={sample}; test $(cat .launch) = {sample-2} && "
    command = prefix + f"log -t NebLaunch check-{sample}-$n-$$"
    adb("shell", "input text " + shlex.quote(command.replace(" ", "%s")))
    adb("shell", "input", "keyevent", "ENTER")
    row["shell_pid"] = int(log(rf"^check-{sample}-{sample - sample % 2}-(\d+)$"))
    if sample % 4 == 1:
        # Close cleanly. The next process must observe the committed exit, not
        # an interrupted tab. Force-stop only this disposable benchmark APK.
        adb("shell", "input", "text", "exit%s17")
        adb("shell", "input", "keyevent", "ENTER")
        deadline = time.monotonic() + 12
        pid = row["shell_pid"]
        while adb("shell", f"if [ -d /proc/{pid} ]; then echo alive; fi"):
            if time.monotonic() >= deadline:
                raise RuntimeError("Shell failed to exit")
            time.sleep(.1)
        time.sleep(.8)
    return row


def distribution(values, *, size=30):
    values = sorted(values)
    if size < 30 or len(values) != size:
        raise ValueError("Unexpected sample count")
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
               "layout-open-v1": layout_summary, "layout-open-v2": storage_summary,
               "first-frame-v1": cycle_summary, "first-frame-v2": render_summary,
               "key-shape-v1": key_summary, "key-shape-v2": confirmed_key_summary}.get(record.get("protocol"))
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
    result = dict(protocol="key-shape-v2", commit=os.environ["GITHUB_SHA"], apk_sha256=hashlib.sha256(APK.read_bytes()).hexdigest(),
                  api=adb("shell", "getprop", "ro.build.version.sdk"),
                  abi=adb("shell", "getprop", "ro.product.cpu.abi"), samples=records)
    for pair in range(SHAPE_ROUNDS * 8):
        if pair % 2 == 0:
            if adb("shell", "pm", "clear", PACKAGE) != "Success":
                raise RuntimeError("Cannot prepare empty benchmark install")
            adb("shell", "pm", "grant", PACKAGE, "android.permission.POST_NOTIFICATIONS")
        else:
            adb("shell", "am", "force-stop", PACKAGE)
        if adb("shell", "pidof " + PACKAGE + " || true"):
            raise RuntimeError("Cold process still running")
        for sample in (pair * 2, pair * 2 + 1):
            item = launch(sample)
            records.append(item)
            (OUTPUT / "startup.json").write_text(json.dumps(result, indent=2) + "\n")
            print("launch", sample, item["elapsed_ns"] / 1e6, flush=True)
    result["summary"] = confirmed_key_summary(records)
    (OUTPUT / "startup.json").write_text(json.dumps(result, indent=2) + "\n")
    print("NEBULA_STARTUP_OK", result["summary"])


if __name__ == "__main__":
    run()
