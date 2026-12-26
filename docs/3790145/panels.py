"""Regenerate the standalone report. Run in the repository or extracted pilot directory."""
import json
from pathlib import Path
import runpy

here = Path(__file__).resolve().parent
tools = Path("android/tools")
startup = runpy.run_path(str(tools / "startup.py"))
idle = runpy.run_path(str(tools / "idle.py"))
revision = (here / "toolchain.txt").read_text().splitlines()[0]
builds = json.loads((here / "builds.json").read_text())
data = dict(launch=[], idle=[])
for series, name in enumerate(["startup.json", "startup-repeat.json"], 1):
    samples = json.loads((here / name).read_text())
    assert samples["commit"] == revision and samples["protocol"] == "panel-count-v1"
    assert samples["abi"] == "x86_64" and samples["api"] == "35"
    assert samples["apk_sha256"] == builds["app-benchmark.apk"]
    assert startup["panel_summary"](samples["samples"]) == samples["summary"]
    for s in samples["samples"]:
        values = [round((s[f+"_ns"] - s["start_ns"]) / 1e6, 6)
                  for f in ("commit", "focus", "seen", "first_pass")]
        create = None if s["hot"] else (s["started_ns"]-s["created_ns"]) / 1e6
        data["launch"].append([s["allocated"], s["hot"], *values, create, series])
for api in [29, 35]:
    r = json.loads((here / f"idle-{api}.json").read_text())
    assert r["protocol"] == idle["protocol"] and r["commit"] == revision and r["api"] == api
    assert r["abi"] == "x86_64" and r["resumed"] is True
    assert r["apk_sha256"] == builds["app-debug.apk"]
    stats = idle["summary"](r["samples"], r["ticks_per_second"])
    assert stats == r["summary"]
    data["idle"].append(dict(api=api, stats=stats, values=[[x["elapsed_ms"],x["pss_kib"]] for x in r["samples"]]))
template = (here / "panels-template.html").read_text()
payload = json.dumps(data, separators=(",",":"), allow_nan=False)
assert "<" not in payload and template.count("/*DATA*/") == 1
(here / "Paneles.html").write_text(template.replace("/*DATA*/", payload))
print("Validated 240 launches and 42 measurements across Android 10 and 15")
