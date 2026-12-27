"""Check the latest attempt through real processes, including lost supervision."""
import ctypes
import json
import os
import pty
import termios
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import tempfile

binary = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve(strict=True)
repo = Path(__file__).resolve().parents[1]
# Reap the orphan from this test ourselves, including in containers without init.
assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0  # PR_SET_CHILD_SUBREAPER
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp).resolve()
    sessions = root / "sessions"
    sessions.mkdir()
    (root / "neb").symlink_to(binary)
    env = dict(os.environ, HOME=temp, NEBULA_HOME=temp, PATH=f"{root}:{os.environ['PATH']}")
    env.pop("NEBULA_PRIVATE", None)
    db_path = sessions / "tasks.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.executescript("""
            CREATE TABLE tasks(name TEXT PRIMARY KEY, cwd BLOB NOT NULL,
                               code INTEGER, ms INTEGER) STRICT;
            PRAGMA user_version=1;
        """)
        db.executemany("INSERT INTO tasks VALUES(?,?,?,?)", [
            ("api", os.fsencode(root), 0, 42), ("web", os.fsencode(root), None, None)
        ])
    db.close()

    def cli(*args, expected=0, private=False):
        proc = subprocess.run([binary, *args], cwd=root, capture_output=True, timeout=10,
                              env=dict(env, NEBULA_PRIVATE="1") if private else env)
        assert proc.returncode == expected, (proc.returncode, proc.stderr)
        return proc.stdout

    def check(attempt, state, code=None, name="api"):
        raw = cli("status", name, "--json")
        assert raw.count(b"\n") == 1 and b"secret" not in raw
        report = json.loads(raw)
        ms = report["tasks"][0]["elapsed_ms"]
        assert ms is None if code is None else type(ms) is int and ms >= 0
        assert report == dict(schema=1, tasks=[dict(name=name, attempt=attempt, state=state,
                                                     exit_code=code, elapsed_ms=ms)])
        return ms

    assert cli("status", "--json", private=True, expected=1) == b""
    assert check(0, "finished", 0) == 42
    check(0, "ready", name="web")
    assert cli("status", "unknown", "--json", expected=1) == b""
    assert cli("status", "../api", expected=1) == b""
    assert cli("status", "api", "--other", expected=1) == b""
    old = cli("list", "--json")
    cmd = 'echo una >> tally; echo $$; read secret; echo fin > done; exit 23'
    with subprocess.Popen([binary, "run", "api", "sh", "-c", cmd], cwd=root,
                          env=env, stdout=subprocess.PIPE, stdin=subprocess.PIPE) as owner:
        try:
            assert select.select([owner.stdout], [], [], 10)[0]
            child = int(owner.stdout.readline())
            check(1, "running")
            assert cli("list", "--json") == old
            cli("run", "api", "false", expected=1)
            check(1, "running")
            owner.kill()
            assert owner.wait(timeout=5) == -9
            assert os.waitpid(child, os.WNOHANG) == (0, 0)
            check(1, "unconfirmed")
            cli("cd", "api", str(root))
            assert b"Sin confirmar" in cli("status")
            assert cli("list", "--json") == old
        finally:
            owner.communicate(b"continue\n", timeout=10)
    assert os.waitpid(child, 0) == (child, 23 << 8)
    assert (root / "done").read_text() == "fin\n"
    check(1, "unconfirmed")
    assert (root / "tally").read_text() == "una\n"
    cli("run", "api", "sh", "-c", "exit 17", expected=17)
    check(2, "finished", 17)
    # stdout controls the layout even if stdin is redirected from /dev/null.
    master, slave = pty.openpty()
    try:
        for cols in (20, 32, 36, 48, 80, 120):
            termios.tcsetwinsize(slave, (25, cols))
            subprocess.run([binary, "status"], env=env, cwd=root, stdin=subprocess.DEVNULL,
                           stdout=slave, timeout=5, check=True)
            assert select.select([master], [], [], 5)[0]
            data = os.read(master, 4096)
            while select.select([master], [], [], .05)[0]:
                data += os.read(master, 4096)
            output = data.decode()
            assert all(len(line) <= cols for line in output.splitlines()), output
            assert "Terminada" in output and "Sin ejecutar" in output and "17" in output
            if cols < 48:
                assert "Salida 17" in output and "api  #2" in output and "SESIÓN" not in output
            else:
                assert "SESIÓN" in output and "TIEMPO" in output
    finally:
        os.close(slave)
        os.close(master)
    previous = cli("list", "--json")
    cli("run", "api", "./nonexistent", expected=1)
    check(3, "launch_failed")
    assert cli("list", "--json") == previous
    cli("run", "api", "sh", "-c", "kill -TERM $$", expected=143)
    check(4, "finished", 143)
    assert len(list(sessions.glob("api.run*"))) == 2
    # No following links for the attempt lock, no false attempt on failure.
    (sessions / "web.run1").symlink_to(sessions / "api.run1")
    cli("run", "web", "true", expected=1)
    check(0, "ready", name="web")
    with sqlite3.connect(db_path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        db.execute("UPDATE tasks SET phase='pending' WHERE name='web'")
    assert cli("status", "--json", expected=1) == b""
    subprocess.run(["sh", repo / "examples/estado.sh"], capture_output=True, cwd=root, env=env,
                   timeout=15, check=True)
    sample = root / "nebula-estado-0430"
    for label, number, state, code in [("lista", 0, "ready", None), ("previa", 1, "finished", 0),
                                       ("activa", 2, "running", None), ("final", 2, "finished", 17)]:
        row, = json.loads((sample / f"{label}.json").read_bytes())["tasks"]
        assert (row["attempt"], row["state"], row["exit_code"]) == (number, state, code)
print("Task status OK: SQLite v1 to v2, running, supervisor lost with live child, no replay, exit 17, launch failure, signal 143")
