"""Test the emulator idle review without a running emulator or ADB."""
import hashlib
import json
from copy import deepcopy
from types import SimpleNamespace
import importlib.util
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("idle", Path(__file__).resolve().parents[1] / "android/tools/idle.py")
idle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(idle)


def reject(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("Unexpected idle report accepted")


def stat(pid, parent, state="S"):
    return f"{pid} (name with )) {state} {parent} " + "0 " * 9 + "50 10 " + "0 " * 6 + "900"


def fixture(api):
    clock = 50
    calls = 0

    def sleep(t):
        nonlocal clock
        clock += t

    def read(*args):
        nonlocal calls
        if args[0] == "getprop":
            return {"ro.kernel.qemu": "1", "ro.product.cpu.abi": "x86_64",
                    "ro.build.version.sdk": str(api)}[args[1]]
        if args[0] == "run-as":
            if args[3] == "/proc/42/stat":
                return stat(42, 41)
            assert args[3] == "/proc/41/stat"
            calls += 1
            return stat(41, 1).replace("50 10", f"{50 + calls * 15} 10")
        return {"cat": f"{clock} 100", "pidof": "41", "getconf": "100",
                "dumpsys": "mCurrentFocus=Window{" + idle.component + "}\n TOTAL PSS: 40000"}[args[0]]

    with patch.object(idle, "read", side_effect=read), patch.object(idle.time, "sleep", side_effect=sleep), \
            patch.object(Path, "read_bytes", return_value=b"pilot"), \
            patch.dict(os.environ, GITHUB_ACTIONS="true", GITHUB_SHA="a"*40), patch("builtins.print"):
        report = idle.measure("42")
        assert calls == 21 and clock == 660
        return dict(report, resumed=True)


with tempfile.TemporaryDirectory() as tmp:
    apk = Path(tmp) / "app.apk"
    apk.write_bytes(b"pilot")
    for api in (29, 35):
        record = fixture(api)
        rows = record["samples"]
        assert record["apk_sha256"] == hashlib.sha256(b"pilot").hexdigest()
        assert idle.review(record, apk, "a"*40, api) == dict(
            seconds=600, samples=21, app_peak_pss_kib=40000, app_last_pss_kib=40000,
            app_cpu_percent=.5, shell_cpu_percent=0, app_below_budget=True)
        for k, v in [("resumed", False), ("protocol", "idle"), ("commit", "b"*40),
                     ("abi", "arm64-v8a"), ("summary", {}), ("apk_sha256", ""), ("api", 34)]:
            reject(idle.review, dict(record, **{k: v}), apk, "a"*40, api)
        reject(idle.summary, rows[1:], 100)
        reject(idle.summary, rows, 0)
        for k, v in [("app_ticks", 0), ("shell_ticks", -1), ("app_start", 99), ("shell_start", 21),
                     ("elapsed_ms", 1), ("elapsed_ms", 161000), ("pss_kib", False), ("extra", 10)]:
            invalid = rows.copy()
            invalid[5] = dict(rows[5], **{k: v})
            reject(idle.summary, invalid, 100)
        for k, v in [("app_ticks", rows[0]["app_ticks"]+600), ("pss_kib", 60*1024)]:
            assert idle.summary(rows[:-1] + [dict(rows[-1], **{k: v})], 100)["app_below_budget"] is False
for bad in (stat(42, 1), stat(42, 41, "Z"), stat(44, 41)):
    with patch.object(idle, "read", return_value=bad):
        reject(idle.identity, "42", "41")
with patch.object(idle, "read", return_value="0"), patch.dict(os.environ, GITHUB_ACTIONS="true"):
    reject(idle.measure, "42")
print("Idle emulator review OK · 21 samples, 600 s, stable processes, foreground, CPU, PSS and build identity")

# Exercise the sample window, identity hand-off and offline verification
# without labelling this synthetic series as a battery measurement.

def simulated_load(api):
    record = fixture(api)
    clock = [1000.0]
    log = []
    raw = (json.dumps(dict(os="android", arch="x86_64", schema=1, mode="lines-v1",
                           seconds=60, lines_per_second=1000)) + "\n" +
           json.dumps(dict(complete=True, start_boot_ms=1000000, elapsed_ms=60002,
                           ends_ms=[n*1000+12 for n in range(60)])) + "\n").encode()
    last = record["samples"][-1]

    def wait(duration):
        clock[0] += duration

    def sample(app, child):
        assert (app, child) == ("41", "42")
        wait(.2)
        return dict(app_start=last["app_start"], shell_start=last["shell_start"],
                    app_ticks=last["app_ticks"]+round((clock[0]-1000)*5), shell_ticks=last["shell_ticks"],
                    pss_kib=41000)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        ui = SimpleNamespace(type_line=log.append, wait=log.append, save=log.append,
                             foreground=lambda: None, adb=lambda *args: raw, evidence=root)
        with patch.object(idle, "read", side_effect=["1", "41"]), patch("builtins.print"), \
             patch.object(idle, "uptime_ms", side_effect=lambda: round(clock[0]*1000)), \
             patch.object(idle.time, "sleep", side_effect=wait), patch.object(idle, "snapshot", side_effect=sample), \
             patch.dict(os.environ, GITHUB_ACTIONS="true"):
            idle.output_load(ui, "42", record)
        assert log[0] == "neb doctor --load-1m lines.jsonl" and log[-1] == r"LOAD-42\b"
        data = json.loads((root/"load.json").read_text())
        assert raw == (root/"lines.jsonl").read_bytes()
        assert idle.load_summary(record, data, raw) == dict(lines=60000, samples=6, sampled_seconds=50,
                max_end_offset_ms=12, app_cpu_percent=5, app_peak_pss_kib=41000)
        for change in [dict(resumed=False), dict(api=11), dict(commit="x"*40), dict(lines_sha256="0"*64),
                       dict(samples=data["samples"][:-1]), dict(extra=0)]:
            reject(idle.load_summary, record, dict(data, **change), raw)
        for change in [dict(app_start=1234), dict(app_ticks=4), dict(before_boot_ms=42),
                       dict(after_boot_ms=1070000), dict(pss_kib=False), dict(extra=2)]:
            invalid = deepcopy(data)
            invalid["samples"][2].update(change)
            reject(idle.load_summary, record, invalid, raw)
        reject(idle.load_summary, record, data, raw.replace(b'1000000', b'2000000'))
        reject(idle.load_summary, record, data, raw.replace(b'1000000', b'1000001'))
        altered = raw.replace(b'1000000', b'2000000')
        reject(idle.load_summary, record, dict(data, lines_sha256=hashlib.sha256(altered).hexdigest()), altered)

for api in (29, 35):
    simulated_load(api)
print("Synthetic output windows OK: 6 samples, 60000 lines, PTY continuity, process clocks and rejection of mismatched reports")
