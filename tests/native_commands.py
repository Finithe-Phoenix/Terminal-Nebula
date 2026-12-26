"""Check command selection, streams, native signals, and team script on a Linux runner."""
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[1]
neb = repo / "target/release/neb"


def check(root):
    env = dict(os.environ, HOME=str(root), PATH=str(root), NEBULA_HOME=str(root/"state"))
    for name in ["cat", "grep", "sh", "git", "python3", "toybox"]:
        trap = root/name
        trap.write_text("#!/bin/sh\n> trap\nexit 40\n")
        trap.chmod(0o700)

    def run(*args, code=0, data=b""):
        proc = subprocess.run([neb, "linux", *args], env=env, cwd=root,
                              capture_output=True, input=data, timeout=8)
        assert proc.returncode == code, (args, proc.returncode, proc.stderr)
        return proc.stdout

    raw = run("--json")
    report = json.loads(raw)
    assert set(report) == {"schema", "os", "arch", "commands"}
    assert report["schema"] == 1 and report["os"] == "linux" and report["arch"] == platform.machine()
    commands = report["commands"]
    assert len(commands) >= 90 and set(commands.values()) <= {None, "system"}
    assert str(root).encode() not in raw
    for name in ["cat", "git", "python3", "grep", "sh"]:
        assert commands[name] == "system"
    missing = [name for name, origin in commands.items() if origin is None]
    if missing:
        assert not run(missing[0], code=127)
        rows = json.loads(run("--json", "--check", missing[0], "cat", code=1))["commands"]
        assert rows == {missing[0]: None, "cat": "system"}
    assert json.loads(run("--json", "--check", "cat", "cat", "sh"))["commands"] == {
        "cat": "system", "sh": "system"}
    for name in ["", "/bin/sh", "../git", "sh -c", b"bad\xff", "cat;echo x", "tool\x1b[31m"]:
        assert not run("--check", "cat", name, code=2)
        assert not run(name, code=2)
    for args in [("--check",), ("--json", "sh"), ("--json", "--check")]:
        assert not run(*args, code=2)
    data = bytes(range(256)) * 16384
    assert run("cat", data=data) == data
    literal = b"with space;$(touch trap)\xff"
    assert run("printf", "%s", literal) == literal
    assert not run("grep", "absent", data=b"abc\n", code=1)
    assert run("sh", "-c", "echo $$; exit 17", code=17).strip().isdigit()
    assert not run("sh", "-c", "kill -TERM $$", code=-signal.SIGTERM)
    assert not (root/"trap").exists() and not (root/"state").exists()
    env["PATH"] = str(neb.parent) + ":/usr/bin:/bin"
    cmd = ["/bin/sh", repo/"examples/linux.sh"]
    trial = subprocess.run(cmd, cwd=root, env=env, check=True, timeout=20, capture_output=True)
    assert trial.stdout.endswith(b"FAIL API\nFAIL UI\nNATIVE-OK grep=1\n"), trial.stdout
    path = root/"nebula-linux-0429"/"fallos"
    path.write_bytes(b"protected")
    assert subprocess.run(cmd, cwd=root, env=env, timeout=10, capture_output=True).returncode == 1
    assert path.read_bytes() == b"protected"
    print("Native commands OK: fixed entry points, literal argv, 4 MiB pipe, signals, Git, Python, tar and no overwrite")
    print("Native inventory", raw.decode().strip())


with tempfile.TemporaryDirectory() as temp:
    check(Path(temp))
