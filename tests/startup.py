"""Synthetic clock samples and identity failures. Never invoke adb."""
import hashlib
import json
import runpy
import tempfile
import sys
from pathlib import Path
from zipfile import ZipFile

probe = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/tools/startup.py"))
summary = probe["summary"]
timing = probe["timing"]
rows = []
for i in range(120):
    start = 1_000_000_000 * (i + 1)
    defer = i // 2 % 4 in (1, 2)
    skip = defer and not i % 2
    row = timing(i, defer, start, (
        str(i // 2 + 1), str(bool(i % 2)).lower(), str(defer).lower(),
        start + 1 - (i % 2) * 1_000_000_000, start + 2, start + 3, start + (5 if skip else 3),
        start + 6, start + (7 if skip else 4), start + 8, start + (i // 4 + 1) * 1_000_000,
        int(skip), start + 3 if skip else 0))
    row["shell_pid"] = i // 2 + 21
    rows.append(row)

stats = summary(rows)
assert len(stats) == 4
assert all((v["n"], v["median_ms"], v["p95_ms"]) == (30, 15.5, 29) for v in stats.values())
for name, cell in stats.items():
    assert cell["cancelled_launches"] == (30 if name == "bounded_cold" else 0)
    assert cell["seen"]["median_ms"] == 6e-6


def rejects(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("Measurement should have failed")


def altered(index, **overrides):
    changed = rows.copy()
    changed[index] = dict(rows[index], **overrides)
    rejects(summary, changed)


for key in ("shell_pid", "app_pid", "created_ns", "defer", "hot", "sample", "elapsed_ns"):
    altered(1, **{key: rows[1][key] + 1 if type(rows[1][key]) is int else not rows[1][key]})
rejects(summary, rows[1:])
altered(0, created_ns=1)
altered(1, commit_ns=rows[1]["start_ns"])
altered(0, skipped=1, last_skip_ns=rows[0]["first_pass_ns"])
altered(2, skipped=7)
altered(2, last_skip_ns=0)
altered(2, seen_ns=rows[2]["first_pass_ns"])
altered(2, focus_ns=rows[2]["commit_ns"])
altered(2, skipped=0, last_skip_ns=0)
altered(3, skipped=1, last_skip_ns=rows[3]["first_pass_ns"])
rejects(timing, 2, True, 1, (12, "false", "true", 2, 3, 4, 100000005, 100000006, 6,
                              100000007, 100000008, 1, 100000004))
# A busy UI thread may only get its next traversal well after the deadline.
timing(2, True, 1, (12, "false", "true", 2, 3, 4, 110000000, 110000001, 6,
                    110000002, 110000003, 6, 99999999))
print("Startup metrics OK: traversal limits, ABBA order, median, p95, focus, clocks, process, activity and PTY")

with tempfile.TemporaryDirectory() as tmp:
    apk = Path(tmp) / "sample.apk"
    apk.write_bytes(b"fixture")
    report = Path(tmp) / "startup.json"
    payload = dict(protocol="first-draw-v1", commit="abc", samples=rows,
                   apk_sha256=hashlib.sha256(apk.read_bytes()).hexdigest(), summary=stats)
    report.write_text(json.dumps(payload))
    assert probe["review"](report, apk, "abc") == stats
    rejects(probe["review"], report, apk, "def")
    report.write_text(json.dumps(dict(payload, summary={})))
    rejects(probe["review"], report, apk, "abc")
    report.write_text(json.dumps(payload))
    current = []
    for r in rows:
        n = r["sample"]
        t = r["start_ns"]
        sample = probe["panel_timing"](n, t, [r["app_pid"], str(r["hot"]).lower(),
            1 if r["defer"] else 4, r["created_ns"], t + 2, t + 3, t + 4,
            t + 5, t + 6, t + 7, r["commit_ns"]])
        current.append(dict(sample, shell_pid=r["shell_pid"]))
    analyze = probe["panel_summary"]
    by_panel = analyze(current)
    assert set(by_panel) == {"one_cold", "four_cold", "one_hot", "four_hot"}
    for cell in by_panel.values():
        assert cell["median_ms"] == 15.5 and cell["p95_ms"] == 29
    assert by_panel["one_cold"]["create_to_start"]["median_ms"] == 1e-6
    assert "create_to_start" not in by_panel["one_hot"]
    for i, key, val in [(0,"allocated",1), (2,"allocated",True), (1,"shell_pid",99),
                        (0,"start_ns",0), (3,"created_ns",current[3]["start_ns"]),
                        (4,"started_ns",1), (0,"focus_ns",1), (3,"first_pass_ns",0),
                        (0,"commit_ns",1), (2,"elapsed_ns",1), (1,"hot",False)]:
        invalid = current.copy()
        invalid[i] = dict(current[i], **{key: val})
        rejects(analyze, invalid)
    rejects(analyze, current[1:])
    report.write_text(json.dumps(dict(payload, protocol="panel-count-v1", samples=current, summary=by_panel)))
    assert probe["review"](report, apk, "abc") == by_panel
    print("Panel startup OK: observed 4/1/1/4 surfaces, creation, focus, PTY and identity")
    layout = []
    for r in current:
        n, t = r["sample"], r["start_ns"]
        early = r["allocated"] == 1
        rec = dict(r, allocated=1, early=early)
        if not r["hot"]:
            rec.update(service_ns=t+3, opening_ns=t+(1 if early else 3),
                       opened_ns=t+(2 if early else 4), delivered_ns=t+(3 if early else 5))
        layout.append(rec)
    analyze = probe["layout_summary"]
    by_layout = analyze(layout)
    assert set(by_layout) == {"service_cold", "early_cold", "service_hot", "early_hot"}
    assert by_layout["service_cold"]["open_before_service"] == 0
    assert by_layout["early_cold"]["open_before_service"] == 30
    assert by_layout["service_cold"]["service_wait"]["median_ms"] == 2e-6
    assert "database_open" not in by_layout["early_hot"]
    for i, key, val in [(0,"allocated",4), (1,"early",True), (2,"early",1), (2,"early",False),
                        (0,"opening_ns",layout[0]["service_ns"]-1), (0,"opened_ns",0),
                        (0,"delivered_ns",layout[0]["seen_ns"]+1), (1,"delivered_ns",1),
                        (3,"app_pid",0), (5,"shell_pid",900), (0,"service_ns",0)]:
        invalid = layout.copy()
        invalid[i] = dict(layout[i], **{key: val})
        rejects(analyze, invalid)
    report.write_text(json.dumps(dict(payload, protocol="layout-open-v1", samples=layout, summary=by_layout)))
    assert probe["review"](report, apk, "abc") == by_layout
    print("Layout startup OK: one surface, service/early/early/service, database order, focus and PTY")
    storage = [r if r["hot"] else dict(r, loaded_ns=max(r["opened_ns"], r["service_ns"])) for r in layout]
    stats2 = probe["storage_summary"](storage)
    assert stats2["service_cold"]["service_to_loaded"]["median_ms"] == 1e-6
    assert stats2["service_cold"]["loaded_to_delivery"]["median_ms"] == 1e-6
    assert stats2["early_cold"]["loaded_to_delivery"]["median_ms"] == 0
    assert "loaded_to_delivery" not in stats2["early_hot"]
    rejects(analyze, storage)
    rejects(probe["storage_summary"], layout)
    for index, value in ((0, 0), (1, 1), (2, storage[2]["service_ns"]-1), (4, storage[4]["delivered_ns"]+1)):
        invalid = storage.copy()
        invalid[index] = dict(invalid[index], loaded_ns=value)
        rejects(probe["storage_summary"], invalid)
    report.write_text(json.dumps(dict(payload,protocol="layout-open-v2",samples=storage,summary=stats2)))
    assert probe["review"](report, apk, "abc") == stats2
    print("Storage completion OK: separates background work from main thread delivery")
    cycles = []
    for i, r in enumerate(current):
        t = r["start_ns"]
        rec = dict(r, saved=i % 4 >= 2, allocated=1, seen_ns=t+300, focus_ns=t+301, prompt_ns=t+302)
        if not r["hot"]:
            rec.update(service_ns=t+2, opening_ns=t+3, opened_ns=t+10, loaded_ns=t+20,
                       delivered_ns=t+210, draw_ns=t+8, returned_ns=t+200, draw_cpu_ns=20,
                       first_commit_ns=t+205)
        cycles.append(rec)
    analyze = probe["cycle_summary"]
    stats3 = analyze(cycles)
    assert set(stats3) == {"empty_cold", "saved_cold", "empty_hot", "saved_hot"}
    assert all(cell["n"] == 30 for cell in stats3.values())
    assert stats3["saved_cold"]["overlap"]["median_ms"] == 180e-6
    assert stats3["empty_cold"]["overlap_percent"] == 94.74
    assert stats3["empty_cold"]["overlapping_samples"] == 30
    assert "draw_cpu" not in stats3["saved_hot"]
    assert probe["overlap"](dict(cycles[0], returned_ns=cycles[0]["loaded_ns"]-1)) == 0
    for i, key, val in [(0,"saved",True), (2,"saved",1), (0,"draw_ns",1), (1,"draw_ns",1),
                        (0,"draw_cpu_ns",-1), (0,"draw_cpu_ns",2000000), (2,"returned_ns",1),
                        (0,"first_commit_ns",1), (0,"opened_ns",1), (2,"start_ns",0),
                        (1,"app_pid",99), (2,"shell_pid",cycles[0]["shell_pid"]), (0,"draw_ns",None)]:
        invalid = cycles.copy()
        invalid[i] = dict(cycles[i], **{key: val})
        if val is None:
            del invalid[i][key]
        rejects(analyze, invalid)
    rejects(analyze, cycles[:-1])
    rejects(probe["cycle_timing"], 2, 1, [1,"false",1,2,3,4,5,8,8,9,10],
            ["empty",3,4,5,6,7], [5,6,1,7])
    report.write_text(json.dumps(dict(payload,protocol="first-frame-v1",samples=cycles,summary=stats3)))
    assert probe["review"](report, apk, "abc") == stats3
    print("First frame OK: overlap, empty and saved tabs, live shell and process restart")
    render = probe["render_summary"]
    metrics = dict(zip(probe["RENDER_FIELDS"], [0,1,2,3,4,5,6,7,30], strict=True))
    frames = [dict(r, **metrics) if not r["hot"] else r for r in cycles]
    stats4 = render(frames)
    assert stats4["empty_cold"]["first_draw_marked"] == 30
    assert stats4["saved_cold"]["frame_sync"]["p95_ms"] == 4e-6
    assert "frame_sync" not in stats4["saved_hot"]
    incomplete = frames.copy()
    incomplete[0] = dict(incomplete[0],frame_first=0,frame_gpu_ns=-1)
    partial = render(incomplete)["empty_cold"]
    assert partial["first_draw_marked"] == 29
    assert partial["frame_gpu"] == {"n":29,"median_ms":None,"p95_ms":None}
    for i,key,value in [(0,"frame_total_ns",0), (1,"frame_gpu_ns",1), (0,"frame_dropped",1),
                         (2,"frame_first",True), (0,"frame_sync_ns",-2)]:
        invalid = frames.copy()
        invalid[i] = dict(frames[i], **{key:value})
        rejects(render, invalid)
    rejects(render, cycles)
    rejects(analyze, frames)
    report.write_text(json.dumps(dict(payload,protocol="first-frame-v2",samples=frames,summary=stats4)))
    assert probe["review"](report, apk, "abc") == stats4
    print("Rendering OK: first window report, drops, unsupported metrics and cold-only fields")
    shapes = []
    for i in range(272):
        frame = frames[i % 120]
        square = i // 4 % 4 in (1,2)
        rec = dict(frame, sample=i)
        if i >= 120:
            for k in ("created","start","started","resumed","first_pass","seen","focus","prompt",
                      "commit","service","opening","opened","loaded","delivered","draw","returned","first_commit"):
                if k+"_ns" in rec:
                    rec[k+"_ns"] += (i // 120) * 120_000_000_000
        if not rec["hot"]:
            rec.update(key_count=14, square_count=14 if square else 0, frame_draw_ns=9 if square else 8)
        shapes.append(rec)
    expanded = shapes
    shapes = expanded[:240]
    analyze = probe["key_summary"]
    stats5 = analyze(shapes)
    assert len(stats5)==8 and all(s["n"]==30 for s in stats5.values())
    assert stats5["rounded_saved_cold"]["frame_draw"]["median_ms"] == 8e-6
    assert stats5["square_empty_cold"]["frame_draw"]["median_ms"] == 9e-6
    assert "frame_draw" not in stats5["rounded_saved_hot"]
    for i,key,value in [(0,"square_count",14),(4,"square_count",0),(6,"square_count",True),
                         (1,"key_count",14),(8,"key_count",13),(12,"key_count",15),
                         (4,"start_ns",shapes[3]["commit_ns"]),(16,"frame_first",0),
                         (121,"sample",1),(122,"shell_pid",shapes[120]["shell_pid"])]:
        invalid=shapes.copy()
        invalid[i]=dict(shapes[i], **{key:value})
        rejects(analyze, invalid)
    rejects(analyze, shapes[:-1])
    report.write_text(json.dumps(dict(payload,protocol="key-shape-v1",samples=shapes,summary=stats5)))
    assert probe["review"](report, apk, "abc") == stats5
    print("Button shape OK: 240 launches, ABBA blocks, actual controls, first frame, live and cold checks")
    confirmed = probe["confirmed_key_summary"]
    rejects(confirmed, shapes)
    rejects(analyze, expanded)
    all_stats = confirmed(expanded)
    assert all(s["n"] == 34 for s in all_stats.values())
    partial = expanded.copy()
    for i in range(4):
        k = i*16
        partial[k] = dict(expanded[k], frame_first=0, frame_draw_ns=500000, frame_total_ns=900000)
    cleaned = confirmed(partial)
    group = cleaned["rounded_empty_cold"]
    assert group["n"] == 34 and group["first_draw_marked"] == 30
    assert group["frame_draw"]["n"] == 30 and group["frame_draw"]["p95_ms"] == 8e-6
    assert group["p95_ms"] == all_stats["rounded_empty_cold"]["p95_ms"]
    assert cleaned["square_empty_cold"]["frame_total"]["n"] == 34
    for i,key,value in [(64,"frame_first",0),(0,"frame_first",2),(0,"frame_dropped",1),
                         (0,"shell_pid",0),(255,"hot",False),(271,"sample",0),(270,"square_count",1)]:
        invalid = partial.copy()
        invalid[i] = dict(partial[i], **{key:value})
        rejects(confirmed, invalid)
    report.write_text(json.dumps(dict(payload,protocol="key-shape-v2",samples=partial,summary=cleaned)))
    assert probe["review"](report, apk, "abc") == cleaned
    print("Frame coverage OK: 272 launches, 30+ confirmed frames per cell, unmatched reports excluded")
    apk.write_bytes(b"different")
    rejects(probe["review"], report, apk, "abc")

# When both artifacts exist, ensure the observer stays out of the pilot
# and both variants really measure the same native libraries.
if len(sys.argv) not in (1, 3, 5):
    sys.exit('startup.py [pilot.apk benchmark.apk [startup.json COMMIT]]')
if len(sys.argv) >= 3:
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

if len(sys.argv) == 5:
    results = probe["review"](sys.argv[3], sys.argv[2], sys.argv[4])
    for cell, values in results.items():
        print(cell, "n", values["n"], "median_ms", values["median_ms"],
              "p95_ms", values["p95_ms"], "create_to_start", values.get("create_to_start"))
