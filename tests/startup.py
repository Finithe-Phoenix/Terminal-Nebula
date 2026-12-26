"""Synthetic clock samples and identity failures. Never invoke adb."""
import runpy
import sys
from pathlib import Path
from zipfile import ZipFile

probe = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/tools/startup.py"))
summary = probe["summary"]
timing = probe["timing"]
rows = []
for i in range(120):
    start = 1_000_000_000 * (i + 1)
    row = timing(i, i % 4 < 2, start, (
        str(i // 2 + 1), str(bool(i % 2)).lower(), str(i % 4 < 2).lower(),
        start + 1 - (i % 2) * 1_000_000_000, start + 2, start + 3, start + (i // 4 + 1) * 1_000_000))
    row["shell_pid"] = i // 2 + 21
    rows.append(row)

stats = summary(rows)
assert len(stats) == 4
assert all(v == dict(n=30, median_ms=15.5, p95_ms=29) for v in stats.values())


def rejects(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("Measurement should have failed")


for key in ("shell_pid", "app_pid", "created_ns", "serial", "hot", "sample"):
    changed = rows.copy()
    changed[1] = dict(rows[1], **{key: rows[1][key] + 1 if type(rows[1][key]) is int else not rows[1][key]})
    rejects(summary, changed)
rejects(summary, rows[1:])
rejects(timing, 0, True, 2, (12, "false", "true", 1, 4, 5, 6))
rejects(timing, 1, True, 2, (12, "true", "true", 1, 4, 5, 3))
rejects(timing, 1, False, 2, (12, "false", "false", 1, 4, 5, 6))
print("Startup metrics OK: median, nearest-rank p95, clocks, missing samples, process, activity and PTY")

# When both artifacts exist, ensure the observer stays out of the pilot
# and both variants really measure the same native libraries.
if len(sys.argv) == 3:
    with ZipFile(sys.argv[1]) as pilot, ZipFile(sys.argv[2]) as benchmark:
        for apk in (pilot, benchmark):
            dex = b"".join(apk.read(name) for name in apk.namelist() if name.endswith(".dex"))
            assert (b"/BenchmarkApplication;" in dex) == (apk is benchmark)
            assert (b"NebLaunch" in dex) == (apk is benchmark)
            assert b"/LaunchDriver;" not in dex
        libs = {name for name in pilot.namelist() if name.endswith(".so")}
        assert libs and libs == {name for name in benchmark.namelist() if name.endswith(".so")}
        assert all(pilot.read(name) == benchmark.read(name) for name in libs)
        print(f"Observer isolated from pilot, {len(libs)} identical native binaries")
