"""Ten real minutes of development with four Android PTYs and three UI disconnects."""
from pathlib import Path
import hashlib
import json
import os
import re
import runpy
import sys
import time

tools = Path(__file__).parent / "tools"
idle = runpy.run_path(str(tools / "idle.py"))
doctor = runpy.run_path(str(tools / "check-doctor.py"))["validate"]
rounds = (1, 4, 7)
protocol = "android-session-10m-v1"


def require(ok, step):
    if not ok:
        raise ValueError("Invalid session evidence: " + step)


def verify(report, raw, digest, commit, api):
    timing = doctor(raw, "10m", "android", "x86_64")
    require(report["protocol"] == protocol and report["api"] == api and api in (29, 35)
            and report["abi"] == "x86_64" and report["commit"] == commit
            and re.fullmatch("[0-9a-f]{40}", commit)
            and report["apk"] == digest and re.fullmatch("[0-9a-f]{64}", digest)
            and report["doctor"] == hashlib.sha256(raw).hexdigest(), "identity")
    samples = report["samples"]
    require(len(samples) == 2 + 2 * len(rounds), "missing samples")
    initial = samples[0]["processes"]
    require(len(initial) == 5 and len({p["pid"] for p in initial}) == 5, "distinct app and PTYs")
    for row in initial:
        require(set(row) == {"pid", "start"} and all(type(n) is int and n > 0 for n in row.values()),
                "process identity")
    expected = [("start", 0)]
    for cycle in rounds:
        expected.extend([("detached", cycle), ("detached", cycle + 1)])
    expected.append(("finish", 11))
    previous = -1
    for point, (stage, completed) in zip(samples, expected):
        require(point["processes"] == initial and point["stage"] == stage
                and point["completed"] == completed and point["foreground_service"] is True,
                "session or service lost")
        now = point["uptime_ms"]
        require(type(now) is int and now > previous
                and type(point["pss_kib"]) is int and point["pss_kib"] > 0, "sample")
        previous = now
    for i, n in enumerate(rounds):
        begin, end = samples[1+2*i:3+2*i]
        require(30000 <= end["uptime_ms"] - begin["uptime_ms"] <= 90000, "disconnect duration")
        require(begin["uptime_ms"] - samples[0]["uptime_ms"] >= (n-1)*60000
                and previous - end["uptime_ms"] >= (10-n)*60000-30000, "disconnect timing")
    elapsed = previous - samples[0]["uptime_ms"]
    require(timing["elapsed_ms"] <= elapsed <= 760000, "elapsed boot time")
    require(report["returns"] == [dict(cycle=i, pids=[p["pid"] for p in initial[2:]],
                                       git=i, python=i * 7, task_exit=17)
                                  for i in range(1, 4)] and report["final_pids"] ==
            [p["pid"] for p in initial[1:]], "interactive commands")
    return dict(cycles=timing["rounds"], doctor_ms=timing["elapsed_ms"],
                max_cycle_ms=timing["max_cycle_ms"], returns=len(rounds),
                peak_sampled_app_pss_kib=max(s["pss_kib"] for s in samples))


def run(ui):
    adb = ui.adb
    require(__debug__ and os.getenv("GITHUB_ACTIONS") == "true"
            and adb("shell", "getprop ro.kernel.qemu").strip() == b"1", "disposable emulator")
    api = int(adb("shell", "getprop ro.build.version.sdk"))
    abi = adb("shell", "getprop ro.product.cpu.abi").decode().strip()
    apk = Path("android/app/build/outputs/apk/debug/app-debug.apk")
    digest = hashlib.sha256(apk.read_bytes()).hexdigest()
    require(idle["metrics"]["installed"](ui.package) == digest, "installed APK")
    commit = os.environ["GITHUB_SHA"]
    app = idle["read"]("pidof", "-s", ui.package)
    shells = []
    report = dict(protocol=protocol, api=api, abi=abi, commit=commit, apk=digest, samples=[], returns=[])

    def sample(stage, completed):
        require(idle["read"]("pidof", "-s", ui.package) == app, "app restarted")
        ui.foreground()
        if stage == "detached":
            require(ui.component.encode() not in adb("shell", "dumpsys activity activities"), "UI present")
        pss = idle["metrics"]["memory"](idle["read"]("dumpsys", "meminfo", app))
        processes = [dict(pid=int(pid), start=idle["identity"](pid, None if pid == app else app)[0])
                     for pid in [app, *shells]]
        report["samples"].append(dict(stage=stage, completed=completed, processes=processes,
                                      pss_kib=pss, uptime_ms=idle["uptime_ms"](), foreground_service=True))
        print(f"{stage} · {completed}/11 · {pss} KiB", flush=True)

    def select(slot):
        ui.tap(f"sh  {slot}")
        ui.wait_for_terminal_focus()

    def identify(slot, tag, command=""):
        select(slot)
        ui.type_line(command + f"echo {tag}-$slot-$$")
        pattern = rf"{tag}-{slot}-(\d+)\b"
        node = ui.wait(pattern)
        require(node.get("focused") == "true", "wrong input target")
        return re.search(pattern, node.get("content-desc"))[1]

    def progress(n):
        end = time.monotonic() + 210
        while time.monotonic() < end:
            data = adb("shell", "-T", "run-as", ui.package, "cat", "files/session.jsonl")
            (ui.evidence / "session.jsonl").write_bytes(data)
            if data.endswith(b"\n"):
                items = [json.loads(line) for line in data.splitlines()]
                require(not any("failed" in row for row in items), "doctor stopped")
                count = sum("round" in row for row in items)
                require(count <= n, "missed observation")
                if count == n and (n < 11 or items[-1].get("complete") is True):
                    return data
            time.sleep(3)
        raise RuntimeError(f"Doctor did not reach cycle {n}")

    ui.tap("Paneles", "content-desc")
    ui.tap("Cuadrícula 2 × 2")
    for slot in range(1, 5):
        shells.append(identify(slot, "begin", f"slot={slot}; "))
    require(len(set(shells)) == 4, "duplicate shells")
    select(2)
    ui.type_line("mkdir work && cd work && git init -q -b main && echo git-$?")
    ui.wait("git-0")
    select(4)
    ui.type_line("neb new checks && echo task-$?")
    ui.wait("task-0")
    select(1)
    sample("start", 0)
    ui.type_line("neb doctor --10m session.jsonl")
    ui.wait("1/11 · salida 17")
    for cycle, n in enumerate(rounds, 1):
        progress(n)
        ui.tap("Opciones", "content-desc")
        ui.tap("Desconectar")
        time.sleep(1)
        progress(n)
        sample("detached", n)
        progress(n+1)
        sample("detached", n+1)
        adb("shell", "am", "start", "-W", "-n", ui.component)
        ui.wait(f"{n+1}/11 · salida 17")
        # Combine a fresh result with a shell-local variable and the PID.
        ids = []
        select(2)
        ui.type_line(f"echo {cycle} >> steps && git add steps && echo git-{cycle}-$(git show :steps | wc -l)")
        ui.wait(rf"git-{cycle}- *{cycle}\b")
        ids.append(identify(2, f"return{cycle}"))
        select(3)
        ui.type_line(f"python3 -c 'print(\"unit{cycle}-\"+str({cycle}*7))'")
        ui.wait(rf"unit{cycle}-{cycle*7}\b")
        ids.append(identify(3, f"return{cycle}"))
        select(4)
        ui.type_line("neb run checks sh -c 'exit 17'")
        ui.wait(r"^Código 17 · \d+ ms$", "text")
        ui.type_line(f"echo status{cycle}-$?")
        ui.wait(rf"status{cycle}-17\b")
        ids.append(identify(4, f"return{cycle}"))
        require(ids == shells[1:], "shell changed after disconnect")
        report["returns"].append(dict(cycle=cycle, pids=list(map(int, ids)), git=cycle,
                                      python=cycle*7, task_exit=17))
        ui.save(f"return-{cycle}")
    raw = progress(11)
    ui.wait("Doctor OK · 10m")
    report["doctor"] = hashlib.sha256(raw).hexdigest()
    report["final_pids"] = [int(identify(slot, "finish")) for slot in range(1, 5)]
    sample("finish", 11)
    ui.save("four-shells")
    summary = verify(report, raw, digest, commit, api)
    (ui.evidence / "session.json").write_text(json.dumps(report, indent=2) + "\n")
    print("NEBULA_SESSION_OK", json.dumps(summary), flush=True)


if __name__ == "__main__":
    directory, binary, sha, api = sys.argv[1:]
    folder = Path(directory)
    print(json.dumps(verify(json.loads((folder/"session.json").read_bytes()),
                            (folder/"session.jsonl").read_bytes(), hashlib.sha256(Path(binary).read_bytes()).hexdigest(),
                            sha, int(api))))
