"""Validate the per-frame measurements from PerformanceProbe without ADB."""
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

N = 32
SERIES = ("echo_direct", "echo_cached", "switch_direct", "switch_cached", "switch_reset", "switch_reuse")


def stats(times):
    if len(times) != N or min(times) < 0:
        raise ValueError("Incomplete series or inverted frame times")
    return {"median_ms": statistics.median(times) / 1e6, "p95_ms": sorted(times)[30] / 1e6}


def scroll_summary(one, hz):
    one("NEBULA_SCROLL_OK")
    moved, full = map(int, one(r"scroll_pixels=6 moved_runs=(\d+) full_runs=(\d+)"))
    if not 0 <= moved < full:
        raise ValueError("No display list reuse")
    result = {"matching_images": 6, "moved_runs": moved, "full_runs": full}
    for mode, passes in (("screen", (0, 3)), ("history", (1, 2))):
        durations = []
        late = missing = skipped = merged = 0
        for index in passes:
            prefix = f"scroll_{index}_"
            offsets = list(map(int, one(prefix + r"offsets=([0-9,]+)").split(",")))
            ticks = list(map(int, one(prefix + r"ticks=([0-9,]+)").split(",")))
            end = int(one(prefix + r"end=(\d+)"))
            if len(ticks) != 64 or ticks[0] <= 0 or ticks[-1] > end:
                raise ValueError("Invalid animation interval")
            step = 1 if index % 2 == 0 else -1
            start = 2000 - 32 * step
            if offsets[-1] != start + 64 * step or any(
                    (b - a) * step <= 0 for a, b in zip([start] + offsets, offsets)):
                raise ValueError("Invalid scroll position or direction")
            merged += len(ticks) - len(offsets)
            for a, b in zip(ticks, ticks[1:]):
                if b <= a:
                    raise ValueError("Animation time did not advance")
                skipped += max(0, round((b - a) * hz / 1e9) - 1)
            frames = one(prefix + r"frames=([0-9/,]+)").split(",")
            for frame in frames:
                vsync, duration, deadline, dropped = map(int, frame.split("/"))
                if not ticks[0] <= vsync <= end or min(duration, deadline) <= 0 or dropped < 0:
                    raise ValueError("Invalid Android frame metrics")
                durations.append(duration)
                late += duration > deadline
                missing += dropped
        if len(durations) < 30:
            raise ValueError("Insufficient frame metrics")
        result[mode] = dict(steps=128, merged=merged, skipped_tick_estimate=skipped,
                            frames=len(durations), late_frames=late, lost_reports=missing,
                            median_ms=statistics.median(durations) / 1e6,
                            p95_ms=sorted(durations)[math.ceil(.95 * len(durations)) - 1] / 1e6)
    return result


def summary(report, variant):
    if variant not in ("debug", "benchmark"):
        raise ValueError("Wrong variant")

    def one(pattern):
        matches = re.findall("^" + pattern + "$", report, re.M)
        if len(matches) != 1:
            raise ValueError("Expected one record for " + pattern)
        return matches[0]

    debug, hz = one(r"debuggable=(true|false) debugger=false refresh_hz=([0-9.]+)")
    if (debug == "true") != (variant == "debug") or not 0 < float(hz) < 1000:
        raise ValueError("Wrong build or refresh rate")
    one("NEBULA_PERF_OK")
    one("stable_geometry=true identical_pixels=true")
    grid = one(r"hidden_deferred=true recovered=true grid=(\d+x\d+)")
    rows = {}
    for name in SERIES:
        def read(suffix):
            data = list(map(int, one(name + suffix + r"_ns=([0-9,]+)").split(",")))
            if len(data) != N or min(data) <= 0:
                raise ValueError("Invalid samples for " + name + suffix)
            return data

        def delta(a, b):
            return stats([y - x for x, y in zip(a, b, strict=True)])

        total, pre, dispatch = read(""), read("_predraw"), read("_action")
        median, p95 = one(name + r" n=32 median_ns=(\d+) p95_ns=(\d+) recorded_runs=\d+")
        if int(statistics.median(total)) != int(median) or sorted(total)[30] != int(p95):
            raise ValueError("Inconsistent total for " + name)
        parts = {"dispatch": stats(dispatch), "predraw_to_commit": delta(pre, total), "total": stats(total)}
        if name.startswith("echo_"):
            ready, received, applied = read("_ready"), read("_received"), read("_applied")
            # The worker may finish while the main thread is handling key-up.
            if any(a > b for a, b in zip(dispatch, received, strict=True)):
                raise ValueError("Frame consumed before key dispatch completed")
            parts.update(key_to_ready=stats(ready), queue=delta(ready, received),
                         apply=delta(received, applied), wait_predraw=delta(applied, pre))
        else:
            parts.update(wait_predraw=delta(dispatch, pre))
        rows[name] = parts
    result = dict(variant=variant, refresh_hz=float(hz), grid=grid, samples_per_series=N, metrics=rows)
    # Retain support for archived runs predating the scroll test.
    if "scroll_" in report or "NEBULA_SCROLL_OK" in report:
        result["scroll"] = scroll_summary(one, float(hz))
    return result


if __name__ == "__main__":
    report, variant, commit, apk = sys.argv[1:]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a full git revision")
    result = summary(Path(report).read_text(), variant)
    result.update(commit=commit, apk_sha256=hashlib.sha256(Path(apk).read_bytes()).hexdigest())
    print(json.dumps(result, indent=2))
