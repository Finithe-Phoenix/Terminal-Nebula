"""Exercise the structured task interface against the actual CLI, without network."""
import json
import select
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

repo = Path(__file__).resolve().parents[1]
binary = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve()
with tempfile.TemporaryDirectory() as temp:
    home = Path(temp).resolve() / "equipo móvil"
    home.mkdir()
    (home / "neb").symlink_to(binary)
    state = home / "state"
    env = dict(os.environ, HOME=str(home), NEBULA_HOME=str(state),
               PATH=f"{home}:{os.environ['PATH']}")
    env.pop("NEBULA_PRIVATE", None)

    def run(*args, directory=home, status=0, private=False):
        result = subprocess.run([binary,*args], capture_output=True, timeout=10, cwd=directory,
                                env=dict(env, NEBULA_PRIVATE="1") if private else env)
        assert result.returncode == status, (result.returncode, result.stderr)
        return result.stdout

    def tasks():
        raw = run("list", "--json")
        assert raw.count(b"\n") == 1 and b"\x1b" not in raw and b"secret-token" not in raw
        report = json.loads(raw)
        assert set(report) == {"schema", "tasks"} and report["schema"] == 1
        return report["tasks"]

    assert tasks() == []
    special = home / 'línea\n"\t\x1b[0m'
    special.mkdir()
    run("new", "zeta", directory=special)
    assert tasks() == [dict(name="zeta", cwd=str(special), exit_code=None, elapsed_ms=None)]
    raw_name = os.fsdecode(b"byte-\xff")
    raw_dir = home / raw_name
    raw_dir.mkdir()
    run("new", "alpha", directory=raw_dir)
    run("run", "alpha", "sh", "-c", "echo secret-token; exit 17", status=17)
    run("run", "zeta", "true")
    first, second = tasks()
    assert first == dict(name="alpha", cwd=None, cwd_bytes=list(os.fsencode(raw_dir)),
                         exit_code=17, elapsed_ms=first["elapsed_ms"])
    assert second == dict(name="zeta", cwd=str(special), exit_code=0, elapsed_ms=second["elapsed_ms"])
    assert all(type(row["elapsed_ms"]) is int and row["elapsed_ms"] >= 0 for row in tasks())
    assert b"alpha\t17\t" in run("list")
    assert not run("list", "--json", private=True, status=1)
    assert not run("list", "--unknown", status=1)
    assert not run("list", "--json", "extra", status=1)
    # Verify state created in a separate shell survives and stays isolated.
    script = repo / "examples/equipo.sh"
    for stage, cwd, expected in [("preparar", home, "PREPARADO"), ("revisar", repo, "EQUIPO OK")]:
        output = subprocess.check_output(["sh", script, stage], env=env, cwd=cwd, timeout=20)
        assert expected in output.decode()
    assert tasks() == [first, second]
    assert subprocess.run(["sh",script,"preparar"], cwd=home, env=env, capture_output=True,
                          timeout=10).returncode != 0
    # Hold the reader still while another client commits. The JSON must
    # remain a consistent snapshot without keeping the read transaction open.
    with sqlite3.connect(state / "sessions/tasks.sqlite3") as db:
        db.executemany("INSERT INTO tasks(name,cwd) VALUES (?,?)",
                       ((f"job{i}", b"/"+b"p"*180) for i in range(1022)))
    with subprocess.Popen([binary,"list","--json"], env=env, cwd=home, stdout=subprocess.PIPE,
                          pipesize=4096) as reader:
        try:
            assert select.select([reader.stdout], [], [], 10)[0]
            assert reader.poll() is None
            run("run", "zeta", "sh", "-c", "exit 7", status=7)
            before = json.loads(reader.communicate(timeout=10)[0])["tasks"]
            assert reader.returncode == 0 and len(before)==1024 and before[-1]==second
            assert tasks()[-1]["exit_code"] == 7
        finally:
            if reader.poll() is None:
                reader.kill()
    # A corrupt row after a valid one must never publish a partial report.
    with sqlite3.connect(state / "sessions/tasks.sqlite3") as db:
        db.execute("UPDATE tasks SET cwd=? WHERE name='zeta'", (b"relative",))
    assert not run("list", "--json", status=1)
print("Task JSON OK: private mode, byte paths, failed exit, 1024 tasks, stalled pipe, no partial output and cross-shell project")
