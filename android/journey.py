"""Offline, single-install acceptance path on a disposable Android 15 tablet."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tarfile
import time

APK = Path("android/app/build/outputs/apk/debug/app-debug.apk")
DRAFT = "assert 6 * 7 == 42"
PRIVATE = ("NebulaPrivateInput", "OUTPUTNEBULA")
FOLDERS = ["clock", "repo"]


def require(ok, step):
    if not ok:
        raise ValueError("Invalid offline journey: " + step)


def inspect_storage(data):
    # Never extract or upload private storage. Include WAL and journal files.
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for item in archive:
            if not item.isfile():
                continue
            raw = archive.extractfile(item).read()
            for marker in PRIVATE:
                for encoding in ("utf-8", "utf-16le", "utf-16be"):
                    require(marker.encode(encoding) not in raw, "private marker in app storage")
            seen.add(item.name)
    require({"databases/layout.db", "databases/commands.db", "files/repo/check.py",
             "files/clock/ticks", "files/clock/once"} <= seen, "missing storage controls")
    return len(seen)


def verify(row, digest, revision):
    require(row["protocol"] == "offline-journey-v1" and row["api"] == 35
            and row["abi"] == "x86_64" and row["version"]
            and row["commit"] == revision and re.fullmatch("[0-9a-f]{40}", revision)
            and row["apk"] == digest and re.fullmatch("[0-9a-f]{64}", digest), "identity")
    require(row["network"] == ["none"] * 3, "network")
    before, during, after = row["ticks"]
    require(all(type(n) is int for n in row["ticks"]) and 0 < before < during < after <= 300,
            "detached counter")
    require(row["draft"] == ["unsaved", "unsaved", "saved"] and row["git_python"] is True,
            "editor or local test")
    require(type(row["scanned_files"]) is int and row["scanned_files"] >= 5
            and row["private_exit"] == 19, "privacy")
    require(row["exit"] == row["task"]["exit_code"] == 17 and row["task"]["name"] == "build"
            and row["task"]["cwd"] == row["directory"] and row["directory"].endswith("/files/repo")
            and all(type(n) is int and n >= 0 for n in [row["elapsed_ms"], row["task"]["elapsed_ms"]]),
            "task or UI status")
    initial, resized, live, stopped, rebooted = row["divider_px"]
    require(all(type(x) is int for x in row["divider_px"])
            and 0 < initial < resized == live == stopped == rebooted < 1200, "divider")
    first, attached, cold, boot = row["shells"]
    for pair in row["shells"]:
        require(len(pair) == 2 and pair[0] != pair[1]
                and all(type(pid) is int and pid > 0 for pid in pair), "independent shells")
    # Numeric PIDs can be reused after a reboot. Check the boot ID on the device.
    require(first == attached and set(first).isdisjoint(cold) and row["new_boot"] is True, "lifecycle")
    require(row["restored"] == [dict(event=e, folders=FOLDERS, executions=[1, 1])
                                for e in ("force-stop", "reboot")], "recovery")


def run(ui):
    adb, wait, tap, line = ui.adb, ui.wait, ui.tap, ui.type_line
    require(__debug__ and os.getenv("GITHUB_ACTIONS") == "true"
            and adb("shell", "getprop ro.kernel.qemu").strip() == b"1", "disposable emulator")

    def prop(key):
        return adb("shell", "getprop", key).decode().strip()

    def local(*args):
        return adb("exec-out", "run-as", ui.package, *args)

    def read(path):
        return local("cat", "files/" + path)

    def network():
        for _ in range(15):
            state = adb("shell", "dumpsys connectivity").decode(errors="replace")
            if re.search(r"Active default network:\s*none\b", state, re.I):
                return "none"
            time.sleep(1)
        raise AssertionError("Emulator still has a default network or status is unavailable")

    def box(node):
        return [int(i) for i in re.findall(r"\d+", node.get("bounds"))]

    def divider():
        x, y, end, bottom = box(wait("^Ajustar columnas$"))
        return (x + end) // 2, (y + bottom) // 2

    def select(index):
        tap(f"sh  {index+1}")
        ui.wait_for_terminal_focus()

    def identify(phase, index):
        tag = phase + str(index)
        line(f"echo {tag}-$$-${{PWD##*/}}")
        pattern = rf"{tag}-(\d+)-{FOLDERS[index]}\b"
        view = wait(pattern)
        assert view.get("focused") == "true"
        return int(re.search(pattern, view.get("content-desc"))[1])

    def ticks():
        values = list(map(int, read("clock/ticks").splitlines()))
        assert values and values == list(range(1, len(values)+1))
        return values[-1]

    def unsaved():
        view = wait(re.escape(DRAFT))
        assert "Esc men" in view.get("content-desc") and view.get("focused") == "true"
        assert b"check.py" not in local("ls", "-a", "files/repo").splitlines()
        result["draft"].append("unsaved")

    def check_files():
        assert read("repo/check.py") == (DRAFT + "\n").encode()
        counts = []
        for folder in FOLDERS:
            data = read(folder + "/once")
            assert data == b"one\n"
            counts.append(len(data.splitlines()))
        return counts

    def reopen():
        adb("shell", "am", "start", "-W", "-n", ui.component)

    version = re.search(rb"versionName=(\S+)", adb("shell", "dumpsys", "package", ui.package))
    result = dict(protocol="offline-journey-v1", commit=os.environ["GITHUB_SHA"],
                  apk=hashlib.sha256(APK.read_bytes()).hexdigest(), version=version[1].decode(),
                  abi=prop("ro.product.cpu.abi"), api=int(prop("ro.build.version.sdk")),
                  network=[network()], shells=[], draft=[], restored=[])
    path = adb("shell", "pm", "path", ui.package).decode().strip().removeprefix("package:")
    require(path.startswith("/data/app/") and path.endswith("/base.apk") and "\n" not in path,
            "installed package")
    require(adb("shell", "sha256sum", path).decode().split()[0] == result["apk"], "installed APK")
    tap("Paneles", "content-desc")
    tap("Dos columnas")
    x, y = divider()
    select(0)
    line("mkdir clock && cd clock && echo one >> once")
    left = identify("start", 0)
    line("i=0; while [ ! -f stop ] && [ $i -lt 300 ]; do i=$((i+1)); echo $i >> ticks; sleep 1; done; echo end-$$")
    select(1)
    line("mkdir repo && cd repo")
    right = identify("start", 1)
    result["shells"].append([left, right])
    line("neb edit check.py")
    wait("Esc men")
    line(DRAFT)
    wait(re.escape(DRAFT))
    adb("shell", f"input swipe {x} {y} {x+84} {y} 500")
    time.sleep(.5)
    result["divider_px"] = [x, divider()[0]]
    unsaved()
    ui.save("draft")
    tap("Opciones", "content-desc")
    tap("Desconectar")
    time.sleep(1)
    ui.foreground()
    assert ui.component.encode() not in adb("shell", "dumpsys activity activities")
    result["ticks"] = [ticks()]
    time.sleep(4)
    result["ticks"].append(ticks())
    ui.foreground()
    reopen()
    unsaved()
    result["divider_px"].append(divider()[0])
    ui.save("reattached")
    tap("Escape", "content-desc")
    wait("W guardar")
    adb("shell", "input text w")
    ui.wait_for_terminal_focus()
    assert read("repo/check.py") == (DRAFT + "\n").encode()
    result["draft"].append("saved")
    live_right = identify("live", 1)
    line("touch ../clock/stop")
    wait(rf"end-{left}\b")
    result["ticks"].append(ticks())
    select(0)
    result["shells"].append([identify("live", 0), live_right])
    select(1)
    line("neb new build")
    line("neb run build sh -c 'echo one >> once; exit 17'")
    status = wait(r"^Código 17 · \d+ ms$", "text").get("text")
    result["exit"], result["elapsed_ms"] = map(int, re.findall(r"\d+", status))
    tap(status)
    result["directory"] = wait(r"^/.*/files/repo$", "text").get("text")
    ui.save("exit17")
    tap(wait("(?i)^cerrar$", "text").get("text"))
    select(0)
    line("neb list --json > tasks.json && echo list-$?")
    wait("list-0")
    report = json.loads(read("clock/tasks.json"))
    assert report["schema"] == 1
    result["task"], = report["tasks"]
    select(1)
    tap("Registro")
    tap("+ Privada")
    wait("^Terminal privada$")
    wait("Privada ·", "text")
    # Distinct synthetic input and output. Neither marker is a credential.
    line("echo NebulaPrivateInput; echo outputnebula | tr a-z A-Z && sh -c 'exit 19'")
    status = wait(r"^Código 19 · \d+ ms$", "text").get("text")
    result["private_exit"] = int(status.split()[1])
    assert all(marker.encode() not in (ui.evidence / "screen.xml").read_bytes() for marker in PRIVATE)
    select(1)
    check_files()
    time.sleep(2)
    adb("shell", "am", "force-stop", ui.package)
    result["scanned_files"] = inspect_storage(adb("shell", "-T", "run-as", ui.package,
                                                  "tar", "cf", "-", "databases", "shared_prefs", "files"))

    for event in ("force-stop", "reboot"):
        if event == "reboot":
            ui.reboot_emulator()
            result["new_boot"] = True
        result["network"].append(network())
        reopen()
        wait("Sesiones interrumpidas", "text")
        warning = wait("2 shells nuevas", "text").get("text")
        assert all(folder in warning for folder in FOLDERS)
        ui.save(event + "-warning")
        ui.restore()
        ui.wait_for_terminal_focus()
        result["divider_px"].append(divider()[0])
        assert not any(n.get("text", "").startswith("Priv  ") for n in ui.dump())
        pair = []
        for index in range(2):
            select(index)
            pair.append(identify("cold", index))
        result["shells"].append(pair)
        result["restored"].append(dict(event=event, folders=FOLDERS, executions=check_files()))
        ui.save(event + "-restored")
        time.sleep(2)

    line("git init -q -b main && git add check.py")
    line("git -c user.name=CI -c user.email=ci@example.invalid commit -m offline")
    wait("create mode 100644")
    line("git show HEAD:check.py > unit.py && cmp check.py unit.py && python3 unit.py && echo test-$?")
    wait("test-0")
    assert read("repo/unit.py") == read("repo/check.py")
    result["git_python"] = True
    ui.save("local-test")
    verify(result, result["apk"], result["commit"])
    (ui.evidence / "journey.json").write_text(json.dumps(result, indent=2) + "\n")
    print("NEBULA_JOURNEY_OK", flush=True)


if __name__ == "__main__":
    report, apk, sha = sys.argv[1:]
    verify(json.loads(Path(report).read_text()), hashlib.sha256(Path(apk).read_bytes()).hexdigest(), sha)
