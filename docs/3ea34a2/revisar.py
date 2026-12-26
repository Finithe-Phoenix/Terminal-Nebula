"""Both original runs must remain rejected, without pooling or relabelling."""
import json
import runpy
from pathlib import Path

root = Path(__file__).resolve().parent
probe = runpy.run_path("android/tools/startup.py")
for attempt, unmarked in [(1, [184]), (2, [132, 152, 198])]:
    r = json.loads((root/f"attempt-{attempt}.json").read_text())
    source = json.loads((root/f"attempt-{attempt}-source.json").read_text())
    assert r["commit"] == source["workflow_run"]["head_sha"] == (root/"toolchain.txt").read_text().splitlines()[0]
    assert r["apk_sha256"] == json.loads((root/"builds.json").read_text())["benchmark"]
    assert r["protocol"] == "key-shape-v1" and "summary" not in r
    rows = r["samples"]
    assert len(rows) == 240 and all(x["sample"] == i for i, x in enumerate(rows))
    assert all(x["frame_dropped"] == 0 and x["key_count"] == 20 for x in rows[::2])
    assert [x["sample"] for x in rows[::2] if x["frame_first"] != 1] == unmarked
    for check in [probe["key_summary"], probe["confirmed_key_summary"]]:
        try:
            check(rows)
        except ValueError as exc:
            assert "missing first frame" in str(exc) or "Incomplete button-shape" in str(exc)
        else:
            raise RuntimeError("Unexpected acceptance of an incomplete attempt")
    print(f"Attempt {attempt} rejected as expected. Unmarked frames at {unmarked}.")
