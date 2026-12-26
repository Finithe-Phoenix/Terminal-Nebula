"""Validate the per-frame measurements from PerformanceProbe without ADB."""
import hashlib
import json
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
    return dict(variant=variant, refresh_hz=float(hz), grid=grid, samples_per_series=N, metrics=rows)


if __name__ == "__main__":
    report, variant, commit, apk = sys.argv[1:]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a full git revision")
    result = summary(Path(report).read_text(), variant)
    result.update(commit=commit, apk_sha256=hashlib.sha256(Path(apk).read_bytes()).hexdigest())
    print(json.dumps(result, indent=2))
