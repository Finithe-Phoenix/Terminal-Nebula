"""Negative checks with synthetic timings. These are not emulator measurements."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy

check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/session_check.py"))
apk, commit = "a"*64, "b"*40
header = dict(schema=1, mode="10m", os="android", arch="x86_64", rounds=11)
cycles = [dict(round=i+1, start_ms=60000*i, ms=140) for i in range(11)]
end = dict(complete=True, elapsed_ms=600140)


def encode(rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("Invalid session evidence accepted")


raw = encode([header, *cycles, end])
for mode in ("quick", "8h", "other"):
    reject(check["doctor"], raw, mode, "android", "x86_64")
for samples in [cycles[:-1], cycles*2, [*cycles, cycles[-1]], cycles[::-1],
                [*cycles[:-1], dict(cycles[-1], start_ms=600000+15001)]]:
    reject(check["doctor"], encode([header, *samples, end]), "10m", "android", "x86_64")


def point(stage, n, seconds):
    return dict(processes=[dict(pid=i, start=10+i) for i in range(1,6)],
                stage=stage, completed=n, foreground_service=True, pss_kib=51200,
                uptime_ms=seconds*1000)


for api in (29, 35):
    fixture = dict(protocol="android-session-10m-v1", api=api, abi="x86_64", apk=apk, commit=commit,
                   doctor=hashlib.sha256(raw).hexdigest(), samples=[point("start", 0, 100)],
                   returns=[dict(cycle=i, pids=[3, 4, 5], git=i, python=i*7, task_exit=17) for i in range(1,4)],
                   final_pids=[2,3,4,5])
    for n in (1, 4, 7):
        fixture["samples"].extend([point("detached", n, 50+n*60), point("detached", n+1, 104+n*60)])
    fixture["samples"].append(point("finish", 11, 726))
    verify = check["verify"]
    assert verify(fixture, raw, apk, commit, api) == dict(
        cycles=11, doctor_ms=600140, max_cycle_ms=140, returns=3, peak_sampled_app_pss_kib=51200)
    for key, value in [("api", 30), ("abi", "arm64-v8a"), ("apk", ""), ("commit", "c"*40),
                       ("doctor", ""), ("final_pids", [2,3,4,6]), ("returns", []), ("samples", [])]:
        reject(verify, dict(fixture, **{key:value}), raw, apk, commit, api)
    for key, value in [("foreground_service", False), ("completed", 8), ("stage", "finish"),
                       ("uptime_ms", 161000), ("pss_kib", 0)]:
        row = deepcopy(fixture)
        row["samples"][1][key] = value
        reject(verify, row, raw, apk, commit, api)
    for key, value in [("pid", 25), ("start", 500)]:
        row = deepcopy(fixture)
        row["samples"][2]["processes"][3][key] = value
        reject(verify, row, raw, apk, commit, api)
    for key, value in [("task_exit", 0), ("pids", [3, 5, 4]), ("python", 20), ("git", 2)]:
        row = deepcopy(fixture)
        row["returns"][-1][key] = value
        reject(verify, row, raw, apk, commit, api)
print("Session verifier OK: separate modes, timing, service, process identity, focus and native commands")
