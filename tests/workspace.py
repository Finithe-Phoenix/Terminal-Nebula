"""Exercise actual Linux session owners, a real /dev/tty and project import."""
import ctypes
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import tempfile
import time

neb = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve()
assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0  # PR_SET_CHILD_SUBREAPER


def call(*args, success=True):
    result = subprocess.run([neb, *args], env=env, cwd=home, capture_output=True, timeout=6)
    assert (result.returncode == 0) == success, (args, result)
    return result.stdout.decode()


def confirm(reply, change=False):
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(home)
        os.execve(neb, [str(neb), "workspace", "open", "team", "--start"], env)
    try:
        output = b""
        while b"EJECUTAR team >" not in output:
            assert select.select([fd], [], [], 5)[0], output
            output += os.read(fd, 4096)
        assert b"echo once >> marker" in output
        if change:
            with saved.open("a") as f:
                f.write("\n# changed after review\n")
        os.write(fd, reply + b"\n")
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    finally:
        os.close(fd)


def stop_all():
    for name in names:
        if (root / "live" / (name + ".sock")).exists():
            call("session", "stop", name)
            _, status = os.waitpid(-1, 0)
            assert os.waitstatus_to_exitcode(status) == 0


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    root = home / ".nebula"
    env = dict(os.environ, HOME=tmp, NEBULA_HOME=str(root), SHELL="/bin/sh", PS1="ready> ")
    env.pop("ENV", None)
    dirs = ["backend", "código local", "logs", "docs"]
    for d in dirs:
        (home / d).mkdir()
    names = [f"team-{i+1}" for i in range(4)]
    call("workspace", "save", "paths", "backend/.", ".", "./logs", ".")
    assert call("workspace", "show", "paths").count('dir = "."') == 2
    call("workspace", "save", "base", *dirs)
    call("workspace", "save", "base", success=False)
    call("workspace", "export", "base", "team.toml")
    call("workspace", "export", "base", "team.toml", success=False)
    source = (home / "team.toml").read_text().replace('"base"', '"team"')
    source = source.replace('profile = "shell"', 'profile = "c"\nstartup = "echo once >> marker"')
    (home / "team.toml").write_text(source)
    call("workspace", "import", "team.toml")
    saved = root / "workspaces/team.toml"
    assert saved.stat().st_mode & 0o777 == 0o600
    assert call("workspace", "show", "team") == saved.read_text()
    assert call("workspace", "list").splitlines() == ["base", "paths", "team"]
    # Parallel saves through the directory lock publish a single complete file.
    writers = [subprocess.Popen([neb, "workspace", "save", "race", folder], cwd=home,
               env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for folder in dirs * 3]
    for writer in writers:
        writer.communicate(timeout=6)
    assert sum(writer.returncode == 0 for writer in writers) == 1
    assert sum(f'dir = "{d}"' in call("workspace","show","race") for d in dirs) == 1
    assert not list(saved.parent.glob("*.tmp"))
    dangling = saved.parent / "dangling.toml"
    dangling.symlink_to(home / "unowned")
    call("workspace", "save", "dangling", success=False)
    call("workspace", "export", "base", dangling, success=False)
    assert dangling.is_symlink() and not (home / "unowned").exists()
    for bad in ["../bad", "/tmp", "no-dir", "./../bad"]:
        call("workspace", "save", "bad", bad, success=False)
    (home / "alias").symlink_to(home / "backend")
    call("workspace", "save", "bad", "alias", success=False)
    cases = [
        source.replace("version = 1", "version = 99"),
        source.replace("Panel 2", "panel 1"),
        source.replace("focus = 1", "focus = 0"),
        source.replace("split_x = 50", "split_x = 90"),
        source.replace('profile = "c"', 'profile = "root"'),
        source.replace("once", "once\\n"),
        source.replace("once", "once\\u202E"),
        source.replace("backend", "alias"),
        source.replace("backend", "../"),
        source.replace("backend", "/"),
        source.replace("backend", "missing"),
        "trusted = true\n" + source,
        source + "\n#" + "A" * 65536,
    ]
    for data in cases:
        (home / "bad.toml").write_text(data.replace('"team"', '"bad"'))
        call("workspace", "import", "bad.toml", success=False)
        assert not (root / "workspaces/bad.toml").exists()
    assert not list(home.glob("*/marker"))
    try:
        call("workspace", "open", "team")
        call("workspace", "open", "team", success=False)
        pids = set()
        for name, folder in zip(names, dirs):
            pid = call("session", "info", name).split()[1]
            pids.add(pid)
            assert Path(f"/proc/{pid}/cwd").resolve() == home / folder
            assert b"LC_ALL=C" in Path(f"/proc/{pid}/environ").read_bytes()
        assert len(pids) == 4
        assert not list(home.glob("*/marker"))
        stop_all()
        assert confirm(b"cancel") != 0
        assert confirm(b"EJECUTAR team", change=True) != 0
        assert not list(home.glob("*/marker"))
        assert confirm(b"EJECUTAR team") == 0
        until = time.monotonic() + 4
        while time.monotonic() < until and not all((home / d / "marker").exists() for d in dirs):
            time.sleep(.03)
        assert [(home / d / "marker").read_text() for d in dirs] == ["once\n"] * 4
        stop_all()
        call("workspace", "open", "team")
        stop_all()
        assert [(home / d / "marker").read_text() for d in dirs] == ["once\n"] * 4
    finally:
        stop_all()
    print("Workspaces OK: TOML round trip, invalid imports, 4 PTYs, distinct cwd, profiles, one-shot consent, changed bytes and no replay")
