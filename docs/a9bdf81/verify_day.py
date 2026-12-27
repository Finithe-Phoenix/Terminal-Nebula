"""Verify the two Linux runs at their actual cadence, including negative tests."""
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
import runpy
import sys

root = Path(__file__).resolve().parent


def require(ok):
    if not ok:
        raise ValueError("Evidencia de jornada incompleta o incompatible")


def unique(pairs):
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def timing(file, expected):
    start, end = [datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ") for s in (root/file).read_text().splitlines()]
    require(-1000 < 1000*(end-start).total_seconds() - expected < 10000)


def stats(items):
    values = sorted(items)
    return dict(n=len(values), p50_ms=values[len(values)//2], p95_ms=values[math.ceil(len(values)*.95)-1],
                max_ms=values[-1])


def sessions(rows, digest):
    require(len(rows) == 50)
    first = rows[0]["pids"]
    require(type(first) is list and len(first)==len(set(first))==4)
    require(all(type(p) is int and p>0 for p in first))
    for index, sample in enumerate(rows[:-1]):
        require(set(sample)=={"turn","begin_ms","end_ms","pids","detached"})
        require(all(type(sample[k]) is int for k in ("turn","begin_ms","end_ms","detached")))
        require(sample["turn"]==index and sample["detached"]==4 and sample["pids"]==first)
        require(all(type(p) is int for p in sample["pids"]))
        target = index*600000
        require(target <= sample["begin_ms"] <= sample["end_ms"] <= target+15000)
    require(rows[-1]==dict(complete=True,sha256=digest,loops=49,period_ms=600000))
    require(rows[-1]["complete"] is True and type(rows[-1]["loops"]) is int and type(rows[-1]["period_ms"]) is int)
    return dict(initial_attachments=4,reattachments=192,distinct_pids=4,elapsed_ms=rows[-2]["end_ms"],
                rounds=stats(row["end_ms"]-row["begin_ms"] for row in rows[:-1]))


def negative(rows,digest):
    for invalid in (rows[:-1], rows[1:], [*rows[:3], *rows[2:]], rows[::-1]):
        try:
            sessions(invalid,digest)
        except (ValueError,KeyError):
            pass
        else:
            raise AssertionError("Incomplete session run accepted")
    for delta in (dict(pids=[3,3,3,3]),dict(begin_ms=0),dict(end_ms=615001),dict(detached=3),dict(turn=True)):
        try:
            sessions([rows[0],dict(rows[1],**delta),*rows[2:]],digest)
        except ValueError:
            pass
        else:
            raise AssertionError("Changed PTY result accepted")


def main():
    checker = root / "check-doctor.py"
    if not checker.exists():
        checker = root.parents[1] / "android/tools/check-doctor.py"
    verify = runpy.run_path(str(checker))["validate"]
    digest = (root/"binary.txt").read_text().split()[0]
    require(len(digest) == 64 and int(digest,16)>0)
    if len(sys.argv)>1:
        require(sha256(Path(sys.argv[1]).read_bytes()).hexdigest()==digest)
    raw = (root/"jornada.jsonl").read_bytes()
    result = verify(raw,"8h","linux","x86_64")
    timing("dates.txt", result["elapsed_ms"])
    rounds = [json.loads(line) for line in raw.splitlines()[1:-1]]
    result["cycles"] = stats(item["ms"] for item in rounds)
    result["max_delay_ms"] = max(r["start_ms"]-i*60000 for i,r in enumerate(rounds))
    data=(root/"workday.jsonl").read_bytes()
    require(len(data)<=16384 and data.endswith(b"\n"))
    rows=[json.loads(line,object_pairs_hook=unique) for line in data.splitlines()]
    live=sessions(rows,digest)
    timing("workday-dates.txt",live["elapsed_ms"])
    negative(rows,digest)
    print(json.dumps(dict(sha256=digest,commit=(root/"commit.txt").read_text().strip(),
                          doctor=result,sessions=live),indent=2))


if __name__ == "__main__":
    main()
