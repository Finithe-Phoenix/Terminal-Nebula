"""Reject incomplete or contradictory offline acceptance evidence."""
import copy
import io
from pathlib import Path
import runpy
import tarfile

journey = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/journey.py"))
verify, inspect = journey["verify"], journey["inspect_storage"]
sha, digest = "a" * 40, "b" * 64
directory = "/data/data/dev.nebula.terminal.debug/files/repo"
sample = dict(protocol="offline-journey-v1", api=35, abi="x86_64", version="example",
              commit=sha, apk=digest, network=["none"] * 3, ticks=[2, 6, 9],
              draft=["unsaved", "unsaved", "saved"], git_python=True, new_boot=True,
              scanned_files=5, private_exit=19, exit=17, elapsed_ms=41, directory=directory,
              task=dict(name="build", exit_code=17, elapsed_ms=33, cwd=directory),
              divider_px=[600] + [684] * 4, shells=[[4, 9], [4, 9], [11, 15], [4, 9]],
              restored=[dict(event=e, folders=["clock", "repo"], executions=[1, 1])
                        for e in ("force-stop", "reboot")])
verify(sample, digest, sha)


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("Invalid journey accepted")


for key, value in [
    ("commit", sha[::-1].upper()), ("apk", "0"*64), ("abi", "arm64-v8a"),
    ("network", ["none", "101", "none"]), ("ticks", [3, 3, 8]),
    ("draft", ["unsaved", "saved", "saved"]), ("git_python", False),
    ("private_exit", 0), ("exit", 1), ("scanned_files", 0), ("elapsed_ms", -1),
    ("divider_px", [600, 685, 685, 685, 600]), ("new_boot", False)
]:
    reject(verify, {**sample, key: value}, digest, sha)
for key, value in [("exit_code", 0), ("elapsed_ms", None), ("cwd", "/files/repo")]:
    reject(verify, {**sample, "task": {**sample["task"], key: value}}, digest, sha)
for index, value in [(0, 9), (1, 10), (2, 4), (3, 9)]:
    bad = copy.deepcopy(sample)
    bad["shells"][index][0] = value
    reject(verify, bad, digest, sha)
for key, value in [("executions", [1, 2]), ("folders", ["repo", "clock"])]:
    bad = copy.deepcopy(sample)
    bad["restored"][1][key] = value
    reject(verify, bad, digest, sha)


def fixture(extra, omit=None):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as archive:
        for name in ("files/repo/check.py", "files/clock/ticks", "files/clock/once",
                     "databases/layout.db", "databases/commands.db", "databases/commands.db-wal"):
            if name != omit:
                item = tarfile.TarInfo(name)
                chunk = extra if name.endswith("-wal") else b"example"
                item.size = len(chunk)
                archive.addfile(item, io.BytesIO(chunk))
    return data.getvalue()


assert inspect(fixture(b"ordinary")) == 6
reject(inspect, fixture(b"ordinary", "databases/layout.db"))
for marker in journey["PRIVATE"]:
    for codec in ("utf-8", "utf-16le", "utf-16be"):
        reject(inspect, fixture(marker.encode(codec)))
print("Offline evidence, storage controls and privacy checks passed")
