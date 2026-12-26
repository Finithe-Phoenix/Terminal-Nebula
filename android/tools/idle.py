"""Ten minutes with a visible shell. Only the disposable CI emulator may collect data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import time

metrics = runpy.run_path(str(Path(__file__).with_name("device-metrics.py")))
read = metrics["read"]
package = metrics["PACKAGE"]
component = f"{package}/dev.nebula.terminal.MainActivity"
protocol = "emulator-idle-v1"


def require(ok):
    if not ok:
        raise ValueError("Incomplete or inconsistent idle measurement")


def summary(rows, hz):
    require(type(hz) is int and hz > 0 and len(rows) == 21)
    keys = {"elapsed_ms", "app_start", "app_ticks", "shell_start", "shell_ticks", "pss_kib"}
    first, last = rows[0], rows[-1]
    for i, row in enumerate(rows):
        require(set(row) == keys and all(type(n) is int and n >= 0 for n in row.values()))
        require(row["pss_kib"] > 0 and i * 30_000 <= row["elapsed_ms"] <= i * 30_000 + 10_000)
        for process in ("app", "shell"):
            start, ticks = process + "_start", process + "_ticks"
            require(row[start] == first[start] > 0)
            if i:
                require(row[ticks] >= rows[i-1][ticks])
    require(first["elapsed_ms"] == 0)
    duration = last["elapsed_ms"] / 1000
    cpu = {p: 100 * (last[p+"_ticks"] - first[p+"_ticks"]) / (hz * duration) for p in ("app", "shell")}
    peak = max(r["pss_kib"] for r in rows)
    return dict(seconds=duration, samples=len(rows), app_peak_pss_kib=peak,
                app_last_pss_kib=last["pss_kib"], app_cpu_percent=round(cpu["app"], 4),
                shell_cpu_percent=round(cpu["shell"], 4),
                app_below_budget=peak < 60 * 1024 and cpu["app"] < 1)


def identity(pid, parent=None):
    record = read("run-as", package, "cat", f"/proc/{pid}/stat")
    fields = record.rsplit(")", 1)[1].split()
    require(record.startswith(f"{pid} (") and fields[0] not in ("X", "Z"))
    if parent:
        require(fields[1] == parent)
    return metrics["counters"](record)


def uptime_ms():
    return round(float(read("cat", "/proc/uptime").split()[0]) * 1000)


def snapshot(app, shell):
    require(read("pidof", "-s", package) == app)
    require(any("mCurrentFocus=" in line and component in line
                for line in read("dumpsys", "window").splitlines()))
    start, ticks = identity(app)
    sh_start, sh_ticks = identity(shell, app)
    return dict(app_start=start, app_ticks=ticks, shell_start=sh_start, shell_ticks=sh_ticks,
                pss_kib=metrics["memory"](read("dumpsys", "meminfo", app)))


def measure(shell):
    require(os.environ.get("GITHUB_ACTIONS") == "true" and read("getprop", "ro.kernel.qemu") == "1")
    abi = read("getprop", "ro.product.cpu.abi")
    api = int(read("getprop", "ro.build.version.sdk"))
    require(abi == "x86_64" and api in (29, 35))
    hz = int(read("getconf", "CLK_TCK"))
    app = read("pidof", "-s", package)
    require(app.isdecimal() and shell.isdecimal() and app != shell)
    apk = Path("android/app/build/outputs/apk/debug/app-debug.apk")
    report = dict(protocol=protocol, commit=os.environ["GITHUB_SHA"], api=api, abi=abi,
                  apk_sha256=hashlib.sha256(apk.read_bytes()).hexdigest(), ticks_per_second=hz,
                  samples=[])
    # Let the initial command finish and the UI settle before collecting any counters.
    time.sleep(10)
    deadline = time.monotonic() + 720
    for interval in range(21):
        target = interval * 30_000
        if not interval:
            start = uptime_ms()
            elapsed = 0
        else:
            elapsed = uptime_ms() - start
        while elapsed < target:
            require(time.monotonic() < deadline)
            time.sleep((target - elapsed) / 1000)
            elapsed = uptime_ms() - start
        row = snapshot(app, shell)
        report["samples"].append(dict(row, elapsed_ms=elapsed))
        require(elapsed <= target + 10_000)
        print(f"Idle {interval+1}/21 · {row['pss_kib']} KiB", flush=True)
    report["summary"] = summary(report["samples"], hz)
    return report


def review(record, apk, commit, api):
    require(record["protocol"] == protocol and record["abi"] == "x86_64")
    require(record["api"] == api and api in (29, 35) and record["commit"] == commit)
    require(re.fullmatch("[0-9a-f]{40}", commit) and record["resumed"] is True)
    require(record["apk_sha256"] == hashlib.sha256(apk.read_bytes()).hexdigest())
    result = summary(record["samples"], record["ticks_per_second"])
    require(record["summary"] == result)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Review recorded emulator data without ADB")
    cli.add_argument("report", type=Path)
    cli.add_argument("apk", type=Path)
    cli.add_argument("commit")
    cli.add_argument("api", type=int)
    args = cli.parse_args()
    print(json.dumps(review(json.loads(args.report.read_text()), args.apk, args.commit, args.api)))
