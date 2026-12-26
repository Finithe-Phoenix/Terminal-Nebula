"""Summarize the paired first-draw experiment. Inputs are local and no device is needed."""
import json
from pathlib import Path
from statistics import median
from math import ceil
import runpy

here = Path(__file__).resolve().parent
data = json.loads((here / "startup.json").read_text())
if data.get("protocol") != "first-draw-v1":
    raise SystemExit("Incorrect protocol")
# Support the evidence bundle as well as a copy in docs/<commit>/.
root = here if (here / "android/tools/startup.py").is_file() else here.parents[1]
rows = data["samples"]
stats = runpy.run_path(str(root / "android/tools/startup.py"))["summary"](rows)
if stats != data["summary"]:
    raise SystemExit("Summary mismatch")


def describe(numbers):
    v = sorted(numbers)
    return dict(n=len(v), median=round(median(v), 3), p95=round(v[ceil(.95*len(v))-1], 3))


def cell(group, limit):
    out = dict(elapsed_ms=describe(r["elapsed_ns"]/1e6 for r in group),
               at_or_above_target=sum(r["elapsed_ns"] >= limit * 1e6 for r in group),
               prompt_before_focus=sum(r["seen_ns"] < r["focus_ns"] for r in group),
               skipped=sum(r["skipped"] for r in group),
               affected=sum(r["skipped"] > 0 for r in group))
    for before, after in (("start", "resumed"), ("resumed", "first_pass"),
                          ("first_pass", "allowed"), ("allowed", "seen"),
                          ("seen", "prompt"), ("prompt", "commit"),
                          ("start", "focus"), ("start", "seen")):
        out[before + "_to_" + after + "_ms"] = describe(
            (r[after + "_ns"] - r[before + "_ns"])/1e6 for r in group)
    return out


report = {}
for hot in [False, True]:
    trials = rows[int(hot)::2]
    groups = {}
    for defer in [False, True]:
        group = [row for row in trials if row["defer"] == defer]
        groups["bounded" if defer else "immediate"] = cell(group, 150 if hot else 500)
    # The difference of two means is computed within each ABBA block.
    diffs = []
    for i in range(0, len(trials), 4):
        a, b, c, d = [row["elapsed_ns"] for row in trials[i:i+4]]
        diffs.append(round(((b+c)-(a+d))/2e6, 3))
    groups["block_delta_ms"] = diffs
    groups["faster_blocks"] = sum(v < 0 for v in diffs)
    groups["median_block_delta_ms"] = round(median(diffs), 3)
    report["hot" if hot else "cold"] = groups
print(json.dumps(report, indent=2))
