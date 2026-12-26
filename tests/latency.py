"""Validate phase ordering, identity, completeness and nearest-rank p95."""
from pathlib import Path
import runpy

probe = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/tools/latency.py"))
summary = probe["summary"]
lines = ["debuggable=false debugger=false refresh_hz=60.0",
         "stable_geometry=true identical_pixels=true",
         "hidden_deferred=true recovered=true grid=29x146"]
for name in probe["SERIES"]:
    lines.append(name + " n=32 median_ns=16500000 p95_ns=31000000 recorded_runs=32")
    for key, scale in [("", 1000), ("_action", 200), ("_predraw", 700),
                       ("_ready", 150), ("_received", 300), ("_applied", 450)]:
        if key in ("_ready", "_received", "_applied") and not name.startswith("echo_"):
            continue
        lines.append(name + key + "_ns=" + ",".join(str(i * scale * 1000) for i in range(1, 33)))
lines.append("NEBULA_PERF_OK")
report = "\n".join(lines)
data = summary(report, "benchmark")["metrics"]
assert data["echo_cached"]["queue"] == dict(median_ms=2.475, p95_ms=4.65)
assert data["echo_direct"]["wait_predraw"]["p95_ms"] == 7.75
assert data["switch_reuse"]["wait_predraw"]["p95_ms"] == 15.5
assert data["switch_reset"]["predraw_to_commit"]["p95_ms"] == 9.3
assert summary(report.replace("debuggable=false", "debuggable=true"), "debug")["variant"] == "debug"
for old, new in [
    ("NEBULA_PERF_OK", ""), ("debuggable=false", "debuggable=true"), ("debugger=false", "debugger=true"),
    ("identical_pixels=true", "identical_pixels=false"), ("p95_ns=31000000", "p95_ns=30000000"),
    ("_received_ns=300000", "_received_ns=195000"), ("_ready_ns=150000", "_ready_ns=310000"),
    ("_applied_ns=450000", "_applied_ns=299999"), ("_applied_ns=450000", "_applied_ns=750000"),
    ("_predraw_ns=700000", "_predraw_ns=1000001"), ("_action_ns=200000,", "_action_ns="),
    ("switch_reset_ns", "switch_reuse_ns")
]:
    try:
        summary(report.replace(old, new), "benchmark")
    except ValueError:
        continue
    raise AssertionError(old)
print("Latency OK: both builds, stage ordering, missing and duplicate samples, p95")

lines.append("scroll_pixels=6 moved_runs=28 full_runs=180")
for index in range(4):
    prefix = f"scroll_{index}_"
    step = 1 if index % 2 == 0 else -1
    offsets = [2000 + (i - 32) * step for i in range(1, 65) if i != 4]
    ticks = [16_666_667 * (i + 1 + (i > 20)) for i in range(64)]
    frames = [f"{tick}/{17000000 if i % 4 == 0 else 5000000}/16666667/{int(i == 12)}"
              for i, tick in enumerate(ticks)]
    lines.extend([prefix + "offsets=" + ",".join(map(str, offsets)),
                  prefix + "ticks=" + ",".join(map(str, ticks)),
                  prefix + "frames=" + ",".join(frames), prefix + "end=" + str(ticks[-1])])
lines.append("NEBULA_SCROLL_OK")
report = "\n".join(lines)
data = summary(report, "benchmark")["scroll"]
for mode in ("screen", "history"):
    assert data[mode] == dict(steps=128, merged=2, skipped_tick_estimate=2, frames=128,
                              late_frames=32, lost_reports=2, median_ms=5, p95_ms=17)
for old, new in [
    ("NEBULA_SCROLL_OK", ""), ("scroll_pixels=6", "scroll_pixels=5"), ("moved_runs=28", "moved_runs=181"),
    ("offsets=1969", "offsets=1967"), ("2032\n", "2031\n"), ("ticks=16666667,", "ticks="),
    ("ticks=16666667,", "ticks=66666667,"), ("/16666667/", "/0/"), ("frames=16666667", "frames=1"),
    ("scroll_1_frames", "scroll_0_frames"), ("scroll_3_end=", "scroll_3_end=1\nignored=")
]:
    assert old in report
    try:
        summary(report.replace(old, new), "benchmark")
    except ValueError:
        continue
    raise AssertionError(old)
print("Scroll OK: direction, offsets, ticks, deadlines, reports, pixel checks and cache reuse")
