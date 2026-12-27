"""Exercise simultaneous migration, writers and readers using the real CLI."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading


def exercise(executable, root):
    sessions = root / "sessions"
    sessions.mkdir()
    (sessions / "import.state").write_text(f"23\t420ms\n{root}")
    start = threading.Barrier(10, timeout=15)

    def call(cwd, code, *args):
        result = subprocess.run(
            [executable, *args], cwd=cwd, capture_output=True, timeout=15,
            env=dict(os.environ, NEBULA_HOME=str(root))
        )
        assert result.returncode == code, (result.returncode, result.stderr)
        return result.stdout

    def worker(index):
        name = f"dev-{index}"
        directory = root / f"código área {index}"
        directory.mkdir()
        start.wait()
        call(directory, 0, "new", name)
        for step in range(50):
            code = (index + step) % 13
            out = call(root, code, "run", name, "sh", "-c", f"pwd; exit {code}")
            assert out.decode().strip() == str(directory)
            if step % 3 == 0:
                assert b"import\t23\t420ms" in call(root, 0, "list")
        return name, os.fsencode(directory), code

    with ThreadPoolExecutor(10) as pool:
        expected = list(pool.map(worker, range(10)))
    rows = json.loads(call(root, 0, "status", "--json"))["tasks"]
    assert [(r["name"], r["attempt"], r["state"], r["exit_code"]) for r in rows] == [
        (name, 50, "finished", code) for name, _, code in sorted(expected)
    ] + [("import", 0, "finished", 23)]
    path = sessions / "tasks.sqlite3"
    db = sqlite3.connect(path)
    try:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT count(*) FROM tasks").fetchone() == (11,)
        actual = db.execute("SELECT name,cwd,code FROM tasks WHERE name LIKE 'dev-%' ORDER BY name")
        assert sorted(expected) == actual.fetchall()
        assert path.stat().st_mode & 0o777 == 0o600
    finally:
        db.close()
    print("SQLite OK: migration, ten concurrent writers, 500 tasks, 170 reads, private file")


if __name__ == "__main__":
    tool = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve()
    with tempfile.TemporaryDirectory() as temp:
        exercise(tool, Path(temp).resolve())
