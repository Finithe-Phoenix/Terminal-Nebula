"""Audit only the recovered samples. Both complete-day checks must reject them."""
import json
import runpy

from verify_day import root, require, unique, stats, sessions

validate = runpy.run_path(str(root.parents[1] / "android/tools/check-doctor.py"))["validate"]
raw = (root / "jornada.jsonl").read_bytes()
records = [json.loads(line, object_pairs_hook=unique) for line in raw.splitlines()]
require(records[0] == dict(arch="x86_64", mode="8h", os="linux", rounds=481, schema=1))
cycles = records[1:]
require(len(cycles) == 372)
for i, item in enumerate(cycles):
    require(set(item) == {"round", "start_ms", "ms"} and all(type(v) is int for v in item.values()))
    require(item["round"] == i+1 and item["ms"] >= 0)
    require(i*60000 <= item["start_ms"] <= item["start_ms"] + item["ms"] <= i*60000+15000)
data = (root / "workday.jsonl").read_bytes()
turns = [json.loads(line, object_pairs_hook=unique) for line in data.splitlines()]
require(len(turns) == 37 and raw.endswith(b"\n") and data.endswith(b"\n"))
pids = turns[0]["pids"]
require(len(set(pids)) == len(pids) == 4)
for i, row in enumerate(turns):
    require(set(row) == {"turn", "begin_ms", "end_ms", "pids", "detached"})
    require(row["turn"] == i and row["detached"] == 4 and row["pids"] == pids)
    require(all(type(p) is int and p > 0 for p in row["pids"]))
    require(all(type(row[k]) is int for k in ("turn","begin_ms","end_ms","detached")))
    require(i*600000 <= row["begin_ms"] <= row["end_ms"] <= i*600000 + 15000)
for test in (lambda: validate(raw, "8h", "linux", "x86_64"),
             lambda: sessions(turns, (root / "binary.txt").read_text().split()[0])):
    try:
        test()
    except ValueError:
        continue
    raise ValueError("Se aceptó una jornada incompleta")
ci = json.loads((root / "ci.json").read_bytes())
require(ci["commit"] == (root / "commit.txt").read_text().strip())
require(len(ci["jobs"]) == 25 and all(j["conclusion"] == "success" for j in ci["jobs"]))
print(json.dumps(dict(complete=False, os="linux", arch="x86_64",
                      cycles=stats(c["ms"] for c in cycles),
                      last_cycle_ms=cycles[-1]["start_ms"] + cycles[-1]["ms"],
                      turns=stats(t["end_ms"] - t["begin_ms"] for t in turns),
                      last_turn_ms=turns[-1]["end_ms"], reattachments=(len(turns)-1)*4), indent=2))
