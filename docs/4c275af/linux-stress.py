"""Linux only, synthetic repositories. python3 linux-stress.py /path/to/neb-linux-x86_64"""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import hashlib
import os
from pathlib import Path
import pty
import re
import select
import sqlite3
import subprocess
import sys
import tempfile
import termios
import time

binary = Path(sys.argv[1]).resolve(strict=True)
count = 20
cycles = 21
period = 30
assert __debug__ and sys.platform == "linux"
assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0  # Reap orphaned managers on Linux


def ctl(path, *args):
    return subprocess.run([binary, *args], cwd=path, env=env, check=True,
                          capture_output=True, timeout=15).stdout


def run_client(i, n):
    name = f"dev{i}"
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (28, 140))
    attrs = termios.tcgetattr(slave)
    client = subprocess.Popen([binary, "session", "attach", name], cwd=home, env=env,
                              stdin=slave, stdout=slave, stderr=slave)
    try:
        deadline = time.monotonic() + 15
        while termios.tcgetattr(slave)[3] & termios.ICANON:
            assert client.poll() is None and time.monotonic() < deadline
            time.sleep(.005)
        prefix = f"export TEAM={name}; " if not n else ""
        cmd = (prefix + f"git diff --cached --quiet && neb run {name} python3 task.py {n}; "
               + f"echo DONE-{n}-$$-$TEAM-$?-$(basename \"$PWD\")\n").encode()
        assert os.write(master, cmd) == len(cmd)
        data = b""
        pattern = re.compile(fr"DONE-{n}-(\d+)-{name}-{(n+i)%19}-{name}\r?\n".encode())
        while not (match := pattern.search(data)):
            left = deadline - time.monotonic()
            assert left > 0 and select.select([master], [], [], left)[0], (i, n, data[-240:])
            data += os.read(master, 65536)
        assert f"TASK-{name}-{n}".encode() in data
        os.write(master, b"\x1d")
        assert client.wait(timeout=8) == 0
        assert attrs == termios.tcgetattr(slave)
        return int(match[1])
    finally:
        if client.poll() is None:
            client.kill()
            client.wait()
        os.close(master)
        os.close(slave)


with tempfile.TemporaryDirectory() as temp:
    home = Path(temp).resolve()
    (home / "bin").mkdir()
    (home / "bin/neb").symlink_to(binary)
    env = dict(HOME=str(home), NEBULA_HOME=str(home), PATH=f"{home}/bin:/usr/bin:/bin",
               SHELL="/bin/sh", PS1="neb-stress> ", LANG="C.UTF-8", GIT_CONFIG_NOSYSTEM="1")
    opened = []
    print("linux", os.uname().machine, "binary_sha256", hashlib.sha256(binary.read_bytes()).hexdigest())
    try:
        for i in range(count):
            name = f"dev{i}"
            path = home / name
            path.mkdir()
            (path / "task.py").write_text("""import os, sys
from pathlib import Path
n = int(sys.argv[1])
team = os.environ["TEAM"]
assert Path.cwd().name == team
with open("calls", "a") as log:
    print(n, file=log)
print(f"TASK-{team}-{n}")
sys.exit((n+int(team[3:]))%19)
""")
            for args in [["init", "-q", "--template="], ["add", "task.py"], ["-c", "user.name=Test",
                         "-c", "user.email=test@example.invalid", "commit", "-qm", "test"]]:
                subprocess.run(["git", *args], cwd=path, env=env, check=True)
            ctl(path, "new", name)
            ctl(path, "session", "new", name)
            opened.append(name)
        start = time.monotonic()
        with ThreadPoolExecutor(count) as pool:
            for n in range(cycles):
                time.sleep(max(0, start + period*n - time.monotonic()))
                pids = list(pool.map(lambda i: run_client(i, n), range(count)))
                if not n:
                    original = pids
                assert len(set(pids)) == count and pids == original
                assert ctl(home, "session", "list").count(b"detached") == count
                with sqlite3.connect(home / "sessions/tasks.sqlite3") as db:
                    assert db.execute("pragma integrity_check").fetchone() == ("ok",)
                    rows = dict(db.execute("select name,code from tasks"))
                db.close()
                assert rows == {name: (n+i)%19 for i, name in enumerate(opened)}
                for name in opened:
                    assert (home / name / "calls").read_text().splitlines() == list(map(str, range(n+1)))
                print(f"elapsed_s={time.monotonic()-start:.3f} cycle={n+1} pids={len(pids)} "
                      f"tasks={(n+1)*count} integrity=ok duplicates=0", flush=True)
    finally:
        for name in opened:
            ctl(home, "session", "stop", name)
        for _ in opened:
            pid, status = os.waitpid(-1, 0)
            assert os.waitstatus_to_exitcode(status) == 0
        assert not list((home / "live").glob("*.sock"))
    print("Managers reaped and endpoints removed")
