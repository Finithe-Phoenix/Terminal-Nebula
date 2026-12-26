"""Synthetic ADB samples only. Never connect to a device in the host test."""
from copy import deepcopy
import io
import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import importlib.util
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "android/tools/device-metrics.py"
spec = importlib.util.spec_from_file_location("metrics", path)
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)


def stats(ticks, start=887):
    return "41 (test (terminal)) S " + "0 " * 10 + f"{ticks} 3 " + "0 " * 6 + str(start)


assert metrics.counters(stats(12)) == (887, 15)
assert metrics.memory("    TOTAL  40690 12 43 0") == 40690
assert metrics.memory(" TOTAL PSS:    62188 TOTAL RSS: 88868") == 62188
assert metrics.battery("temperature: -12")["battery_c"] == -1.2
assert metrics.battery("level: 70")["powered"] is None
assert metrics.battery("USB powered: true\nAC powered: false")["powered"] is True
assert metrics.battery("Charge counter: 0")["remaining_uah"] is None


try:
    metrics.battery("UPDATES STOPPED")
    raise AssertionError("Simulated battery")
except ValueError:
    pass


checks = run_path(str(path.with_name("check-metrics.py")))
review = checks["review"]
commit = "123abcd" * 5 + "54281"
checksum = metrics.digest(path)
pilot = metrics.CHANNELS["pilot"]


def reject(f, *args):
    try:
        f(*args)
    except (RuntimeError, ValueError):
        return
    raise AssertionError("Unexpectedly accepted device measurement")


def fixture(scenario="smoke", start=887, wrong_file=False, focus=True, emulator=False, replace=False):
    interval = 5 if scenario == "smoke" else 30
    count = metrics.DURATIONS[scenario] // interval + 1
    inputs = {
        ("getprop", "ro.product.cpu.abi"): "arm64-v8a", ("getprop", "ro.kernel.qemu"): "0",
        ("getprop", "ro.boot.qemu"): "0", ("getprop", "ro.product.model"): "Tablet",
        ("getprop", "ro.hardware"): "ranchu" if emulator else "device",
        ("getprop", "ro.build.version.release"): "15", ("getprop", "ro.soc.model"): "SoC",
        ("pm", "path", pilot): "package:/data/app/~~ab/nebula==/base.apk",
        ("dumpsys", "package", pilot): "versionCode=28 minSdk=29\nversionName=0.4.19\nserialNumber=secret",
        ("getconf", "CLK_TCK"): "100", ("pidof", "-s", pilot): "41",
        ("dumpsys", "window"): f"mCurrentFocus=Window{{u0 {pilot}/dev.nebula.terminal.MainActivity}}" if focus else "",
        ("dumpsys", "meminfo", "41"): " TOTAL PSS: 50333",
    }
    remaining = iter(range(count))
    processes = iter([stats(9)]+[stats(9+i, start) for i in range(1, count+1)])
    hashes = iter([checksum, "0"*64 if replace else checksum])

    def read(*args):
        if args == ("cat", "/proc/41/stat"):
            return next(processes)
        if args == ("sha256sum", "/data/app/~~ab/nebula==/base.apk"):
            return next(hashes)
        if args == ("dumpsys", "battery"):
            charge = 1000000 - next(remaining) * (25 if scenario == "energy-load" else 10)
            return f"USB powered: false\nCharge counter: {charge}\ntemperature: 299"
        return inputs[args]

    times = [0] + [interval*i for i in range(1,count) for _ in range(2)]
    with patch.object(metrics, "read", side_effect=read), patch.object(metrics.time, "sleep"), \
            patch.object(metrics.time, "monotonic", side_effect=times), patch("sys.stderr", io.StringIO()):
        return metrics.measure(scenario, 60, commit, "pilot", Path(__file__) if wrong_file else path, "tablet")


def inspect(report, scenario, load=None):
    return review(report, load, scenario, checksum, commit, "pilot")


smoke = fixture(emulator=True)
assert "secret" not in str(smoke) and "41 (" not in str(smoke)
assert inspect(smoke, "smoke")["emulator_reported"]
assert smoke["summary"] == dict(elapsed_s=5, process_cpu_percent_one_core=0.2,
    process_peak_pss_kib=50333, process_last_pss_kib=50333, device_discharge_uah=10)
smoke["samples"][0]["powered"] = True
assert metrics.summarize(smoke["samples"], 100)["device_discharge_uah"] is None
reject(fixture, "smoke", 999)
reject(fixture, "smoke", 887, True)
reject(fixture, "smoke", 887, False, False)
reject(fixture, "idle", 887, False, True, True)
reject(fixture, "idle", 887, False, True, False, True)
idle = fixture("idle")
assert inspect(idle, "idle")["measurements"][0]["below_idle_budget"]
reject(inspect, idle, "smoke")
for change in [dict(emulator_reported=True), dict(abi="x86_64"), dict(form_reported=None),
               dict(apk_sha256="a"*64), dict(package=metrics.PACKAGE), dict(commit_reported="b"*40),
               dict(samples=idle["samples"][:-1]), dict(ticks_per_second=True), dict(summary={}),
               dict(serial="secret"), dict(model="sdk_gphone64_arm64")]:
    reject(inspect,dict(idle, **change),"idle")
baseline, load = fixture("energy-idle"), fixture("energy-load")
assert inspect(baseline,"energy-idle",load)["device_load_minus_idle_uah_per_hour"] == 1800
reject(inspect, baseline, "energy-idle", baseline)
for change in [dict(form_reported="phone"), dict(refresh_hz_reported=120), dict(model="other")]:
    reject(inspect, baseline, "energy-idle", dict(load, **change))
for update in [dict(remaining_uah=None), dict(remaining_uah=2000000), dict(powered=True),
               dict(powered=0), dict(battery_c=None), dict(cpu_ticks=1), dict(pss_kib=0),
               dict(seconds=float("nan")), dict(seconds=162), dict(extra="text")]:
    altered = deepcopy(load)
    altered["samples"][5].update(update)
    reject(inspect, baseline, "energy-idle", altered)
hot = deepcopy(load)
hot["samples"][0]["battery_c"] += 2.1
reject(inspect, baseline, "energy-idle", hot)
with TemporaryDirectory() as folder:
    f = Path(folder) / "report.json"
    f.write_text(json.dumps(idle))
    assert checks["load"](f) == idle
    f.write_text('{"abi":"x86_64","abi":"arm64-v8a"}')
    reject(checks["load"], f)
    f.write_text(" "*65537 + "{}")
    reject(checks["load"], f)
print("Synthetic Android metrics OK: package, PID, focus, 21 idle samples, 122 energy samples and privacy")
