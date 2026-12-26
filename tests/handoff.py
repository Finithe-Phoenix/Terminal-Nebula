"""Rehearse an offline developer handoff with two isolated Linux homes."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

neb = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve(strict=True)


def run(home, *args, cwd=None, ok=True):
    env = dict(HOME=str(home), NEBULA_HOME=str(home / ".nebula"), PATH=os.environ["PATH"],
               LANG="C.UTF-8", GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(args, cwd=cwd or home, env=env, capture_output=True, timeout=15)
    assert (result.returncode == 0) == ok, (args, result.stderr)
    return result.stdout


with tempfile.TemporaryDirectory() as tmp:
    author, receiver = (Path(tmp) / name for name in ("author", "receiver"))
    for home in (author, receiver):
        home.mkdir()
    repo = author / "equipo"
    run(author, "git", "init", "-q", "-b", "main", repo)
    dirs = ["api", "pruebas", "código local", "docs"]
    for name in dirs:
        (repo / name).mkdir()
        (repo / name / "README.md").write_text(name + "\n", encoding="utf-8")
    script = repo / "pruebas/check.py"
    script.write_text("assert 6 * 7 == 42\nprint('OK')\n")
    run(author, "git", "add", ".", cwd=repo)
    run(author, "git", "-c", "user.name=Nebula", "-c", "user.email=test@example.invalid",
        "commit", "-qm", "inicio", cwd=repo)
    # Neither the modified work tree nor an untracked note is part of the bundle.
    script.write_text("raise AssertionError('uncommitted change')\n")
    (repo / "local.txt").write_text("untracked\n")
    run(author, "git", "bundle", "create", "equipo.bundle", "--all", cwd=repo)
    run(author, "git", "bundle", "verify", "equipo.bundle", cwd=repo)
    run(author, neb, "workspace", "save", "Equipo", *("equipo/" + name for name in dirs))
    run(author, neb, "workspace", "export", "Equipo", "Equipo.toml")
    spec = (author / "Equipo.toml").read_bytes()
    assert spec.count(b"[[panes]]") == 4 and bytes(author) not in spec
    for artifact in (repo / "equipo.bundle", author / "Equipo.toml"):
        shutil.copyfile(artifact, receiver / artifact.name)

    run(receiver, neb, "workspace", "import", "Equipo.toml", ok=False)
    run(receiver, "git", "clone", "-q", "equipo.bundle", "equipo")
    checkout = receiver / "equipo"
    run(receiver, "git", "fsck", "--full", cwd=checkout)
    head = ("git", "rev-parse", "HEAD")
    assert run(receiver, *head, cwd=checkout) == run(author, *head, cwd=repo)
    assert not (checkout / "local.txt").exists()
    run(receiver, neb, "workspace", "import", "Equipo.toml")
    run(receiver, neb, "workspace", "import", "Equipo.toml", ok=False)
    assert run(receiver, neb, "workspace", "show", "Equipo") == spec
    assert run(receiver, sys.executable, "check.py", cwd=checkout / "pruebas") == b"OK\n"
    assert not run(receiver, "git", "status", "--porcelain", cwd=checkout)
    print("Offline handoff OK: same HEAD, fsck clean, four portable panes, Unicode, Python, duplicate rejected")
