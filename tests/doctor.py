"""Use real native tools and isolate the team's working directory and task state."""
import concurrent.futures
import json
import os
from pathlib import Path
import platform
import runpy
import subprocess
import sys
import tempfile
import time

validate = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/tools/check-doctor.py"))["validate"]
exe = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve()
arch = platform.machine()


def rejected(raw, mode="quick"):
    try:
        validate(raw, mode, "linux", arch)
    except ValueError:
        return
    raise AssertionError("invalid evidence accepted")


def test(root):
    tmp = root / "tmp"
    tmp.mkdir()
    env = dict(os.environ, HOME=str(root), TMPDIR=str(tmp), NEBULA_HOME=str(root),
               GIT_DIR=str(root / "trap"), PYTHONPATH=str(root), PATH=str(root))
    for name in ["python3", "git", "tty", "neb", "sh"]:
        trap = root / name
        trap.write_text("#!/bin/sh\n> trap\nexit 40\n")
        trap.chmod(0o700)
    for name in [".gitconfig", "check.py", "sitecustomize.py"]:
        (root / name).write_text("private-sentinel")
    (root / "sessions").mkdir()
    db = root / "sessions/tasks.sqlite3"
    db.write_text("private-sentinel")

    def check(name):
        report = root / name
        result = subprocess.run([exe, "doctor", name], cwd=root, env=env,
                                capture_output=True, timeout=30, check=True)
        assert b"Doctor OK" in result.stdout and not result.stderr
        lines = result.stdout.decode().splitlines()
        assert lines[1] == "PTY · Git · Python · SQLite"
        assert len(lines) == 6 and all(len(line) <= 32 for line in lines)
        for n in range(1, 4):
            assert lines[n + 1].startswith(f"{n}/3 · salida 17 · ")
        assert report.stat().st_mode & 0o777 == 0o600
        raw = report.read_bytes()
        validate(raw, "quick", "linux", arch)
        assert b"private-sentinel" not in raw and os.fsencode(root) not in raw

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(check, [f"team-{i}.jsonl" for i in range(4)]))
    assert not list(tmp.iterdir()) and not (root / "trap").exists()
    assert db.read_text() == "private-sentinel" and (root / "check.py").read_text() == "private-sentinel"
    existing = root / "team-0.jsonl"
    raw = existing.read_bytes()
    (root / "alias.jsonl").symlink_to(root / "unwritten")
    for args in [["team-0.jsonl"], ["alias.jsonl"], ["tmp/path.jsonl"], ["--8h"], ["--1h", "a.jsonl"]]:
        result = subprocess.run([exe, "doctor", *args], env=env, cwd=root, capture_output=True, timeout=5)
        assert result.returncode != 0
    assert not (root / "unwritten").exists() and existing.read_bytes() == raw
    result = subprocess.run([exe, "doctor", "private.jsonl"], env=dict(env, NEBULA_PRIVATE="1"),
                            cwd=root, capture_output=True, timeout=5)
    assert result.returncode != 0 and not (root / "private.jsonl").exists()
    rejected(raw, "8h")
    rejected(raw.replace(b'"schema":1', b'"schema":1,"schema":1'))
    rejected(raw.replace(b'"round":2', b'"round":3'))
    rejected(raw[:-1])
    rejected(raw + raw)
    rejected(raw.replace(b'"complete":true', b'"complete":1'))
    rejected(raw.replace(b'"start_ms":0', b'"start_ms":20000', 1))
    # A real interruption must leave a partial report, never a passing one.
    report = root / "interrupted.jsonl"
    p = subprocess.Popen([exe, "doctor", "--8h", report.name], cwd=root, env=env, stdout=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 10
        while not report.exists() or report.read_bytes().count(b"\n") < 2:
            assert time.monotonic() < deadline and p.poll() is None
            time.sleep(.05)
    finally:
        p.terminate()
        p.wait(timeout=5)
    rejected(report.read_bytes(), "8h")
    assert not list(tmp.iterdir())
    print("Doctor OK: 4 concurrent clients, isolated tasks, private mode, interruption and report validation")


def test_schedule():
    header = dict(schema=1, mode="8h", os="android", arch="aarch64", rounds=481)
    samples = [dict(round=i+1, start_ms=60000*i, ms=120) for i in range(481)]
    def fixture():
        return b"".join(json.dumps(row).encode() + b"\n" for row in
                        [header, *samples, dict(complete=True, elapsed_ms=28800120)])
    assert validate(fixture(), "8h", "android", "aarch64")["rounds"] == 481
    for offset in [-1, 15001]:
        samples[60]["start_ms"] = 3600000 + offset
        try:
            validate(fixture(), "8h", "android", "aarch64")
        except ValueError:
            continue
        raise AssertionError("invalid schedule accepted")


if __name__ == "__main__":
    test_schedule()
    with tempfile.TemporaryDirectory(prefix="doctor prueba ") as name:
        test(Path(name))
