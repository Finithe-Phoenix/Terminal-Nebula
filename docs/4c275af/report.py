"""Generate a standalone Spanish report from two verified Android launch samples."""
import json
from pathlib import Path
import runpy
from statistics import median
from math import ceil

root = Path(__file__).resolve().parent
review = runpy.run_path(str(root.parents[1] / "android/tools/startup.py"))["summary"]
rows = []
for tag, name in (("1882b3d", "first.json"), ("4c275af", "startup.json")):
    src = json.loads((root / name).read_text())
    if (not src["commit"].startswith(tag) or src["api"] != "35" or src["abi"] != "x86_64"
            or src["protocol"] != "first-draw-v1" or review(src["samples"]) != src["summary"]):
        raise ValueError("La serie no coincide con la prueba esperada")
    for s in src["samples"]:
        fields = [(s[x+"_ns"]-s["start_ns"]) / 1e6 for x in ("first_pass", "allowed", "seen", "focus", "commit")]
        rows.append([tag, s["sample"], int(s["hot"]), int(s["defer"]), s["skipped"], *fields])
for temp in [0,1]:
    for tag in ["1882b3d","4c275af","both"]:
        for mode in [0,1]:
            group = [r for r in rows if (r[0]==tag or tag=="both") and r[2]==temp and r[3]==mode]
            stats = []
            for i in [-1,-2,-3]:
                times = sorted(r[i] for r in group)
                stats.append((round(median(times),3),round(times[ceil(.95*len(times))-1],3)))
            print(temp,tag,mode,stats,"outside",sum(r[-1]>=(150 if temp else 500) for r in group))
html = (root / "report-template.html").read_text()
(root / "Nebula.html").write_text(html.replace("/*RESULTS*/",json.dumps(rows,separators=(",",":"))))
