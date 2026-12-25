"""Exercise the release binary inside an outer PTY on Linux (Python 3.11+)."""
import os
import pty
import select
import signal
import subprocess
import tempfile
import termios
import time
from pathlib import Path

neb = Path("target/release/neb").resolve()


def interact(args, env, expected, exercise):
    master, slave = pty.openpty()
    try:
        original = termios.tcgetattr(slave)
        termios.tcsetwinsize(slave, (24, 80))
        proc = subprocess.Popen([neb, "shell", *args], env=env,
                                stdin=slave, stdout=slave, stderr=slave)
        buffer = b""

        def expect(token):
            nonlocal buffer
            deadline = time.monotonic() + 6
            while token not in buffer:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([master], [], [], remaining)[0]:
                    raise AssertionError((token, buffer, proc.poll()))
                buffer += os.read(master, 65536)
            buffer = buffer.split(token, 1)[1]

        try:
            exercise(lambda data: os.write(master, data), expect, proc, slave)
            assert proc.wait(timeout=5) == expected
            assert termios.tcgetattr(slave) == original
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    finally:
        os.close(master)
        os.close(slave)


def session(send, expect, proc, slave):
    expect(b"neb> ")
    send(b"pwd; tty; stty size\n")
    expect(os.fsencode(project))
    expect(b"/dev/pts/")
    expect(b"24 80")
    expect(b"neb> ")
    termios.tcsetwinsize(slave, (42, 121))
    proc.send_signal(signal.SIGWINCH)
    send(b"stty size\n")
    expect(b"42 121")
    expect(b"neb> ")
    send(b"sh -c 'echo READY-$$; exec sleep 30'\n")
    expect(b"\r\nREADY-")
    expect(b"\r\n")
    send(b"\x03")
    expect(b"neb> ")
    send(b"echo $?...; exit 17\n")
    expect(b"130...")


def eof(send, expect, proc, slave):
    expect(b"neb> ")
    send(b"\x04")


def terminate(send, expect, proc, slave):
    expect(b"neb> ")
    proc.terminate()


with tempfile.TemporaryDirectory() as root:
    project = Path(root) / "my project"
    project.mkdir()
    env = dict(os.environ, NEBULA_HOME=root, HOME=root, SHELL="/bin/sh", PS1="neb> ")
    env.pop("ENV", None)
    subprocess.run([neb, "new", "dev"], cwd=project, env=env, check=True)
    interact(["dev"], env, 17, session)
    assert b"dev\t17\t" in subprocess.check_output([neb, "list"], env=env)
    interact([], env, 0, eof)
    interact([], env, 1, terminate)
    interact([], dict(env, SHELL="/nonexistent/neb-shell"), 1, lambda *args: None)
    print("PTY OK: cwd, tty, resize, Ctrl+C/D, exit code, termination, restore")
