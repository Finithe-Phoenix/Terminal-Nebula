"""Acceptance harness for neb session (run from repository root on Linux)."""
import ctypes
import os
from pathlib import Path
import pty
import re
import select
import signal
import socket
import subprocess
import tempfile
import termios
import time

NEB = Path("target/release/neb").resolve()


def ctl(*args, success=True):
    r = subprocess.run([NEB, "session", *args], env=env, capture_output=True, timeout=5)
    assert (r.returncode == 0) == success, (args, r)
    return r.stdout


class Client:
    def __init__(self, name):
        self.master, self.slave = pty.openpty()
        termios.tcsetwinsize(self.slave, (32, 95))
        self.attrs = termios.tcgetattr(self.slave)
        self.p = subprocess.Popen([NEB, "session", "attach", name], env=env,
                                  stdin=self.slave, stdout=self.slave, stderr=self.slave)
        self.pending = b""

    def send(self, command):
        os.write(self.master, command)

    def expect(self, pattern):
        deadline = time.monotonic() + 6
        while True:
            match = re.search(pattern, self.pending)
            if match:
                self.pending = self.pending[match.end():]
                return match
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([self.master], [], [], remaining)[0]:
                raise AssertionError((pattern, self.pending[-500:], self.p.poll()))
            self.pending += os.read(self.master, 65536)

    def finish(self, expected=0):
        try:
            code = self.p.wait(timeout=5)
            assert code == expected, (expected, code)
            if expected >= 0:
                assert termios.tcgetattr(self.slave) == self.attrs
        finally:
            if self.p.poll() is None:
                self.p.kill()
                self.p.wait()
            os.close(self.master)
            os.close(self.slave)


def capture_until(name, text):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        output = ctl("capture", name)
        if text in output:
            return output
        time.sleep(0.03)
    raise AssertionError((text, output[-200:]))


def scenario():
    ctl("new", "live")
    name = "live"
    try:
        ctl("new", name, success=False)
        a = Client(name)
        a.expect(b"neb-live> ")
        a.send(b"export NEB_TOKEN=remembered; echo START-$$; stty size\n")
        pid = a.expect(rb"START-([0-9]+)\r\n").group(1)
        a.expect(b"32 95")
        assert b"attached" in ctl("info", name)
        termios.tcsetwinsize(a.slave, (39, 101))
        a.p.send_signal(signal.SIGWINCH)
        a.send(b"stty size\n")
        a.expect(b"39 101")
        b = Client(name)
        b.finish(1)
        a.send(b"sleep 0.3; echo BETWEEN-$$\n")
        a.expect(rb"sleep 0\.3; echo BETWEEN-\$\$")
        ctl("detach", name)
        a.finish()
        assert b"detached" in ctl("info", name)
        capture_until(name, b"BETWEEN-" + pid)
        ctl("rename", name, "moved")
        name = "moved"
        assert name.encode() in ctl("list")
        assert pid in ctl("info", name)
        a = Client(name)
        a.expect(b"BETWEEN-" + pid)
        a.send(b'echo STATE-$$-$NEB_TOKEN\n')
        a.expect(b"STATE-" + pid + b"-remembered")
        a.send(b"sh -c 'echo GO-$$; exec sleep 30'\n")
        a.expect(rb"GO-[0-9]+\r\n")
        a.send(b"\x03")
        a.expect(rb"neb-live> ")
        a.p.kill()
        a.finish(-signal.SIGKILL)
        for cycle in range(100):
            a = Client(name)
            token = ("round%d" % cycle).encode()
            # Wait until the local TTY is raw before sending the first bytes.
            deadline = time.monotonic() + 3
            while termios.tcgetattr(a.slave)[3] & termios.ICANON:
                assert time.monotonic() < deadline, (cycle, a.p.poll())
                time.sleep(0.005)
            a.send(b"echo " + token + b"-$$\n")
            a.expect(token + b"-" + pid)
            a.send(b"\x1d")  # Ctrl+]
            a.finish()
        a = Client(name)
        a.expect(b"round99-" + pid)
        a.send(b"seq 1 15000; echo FIN-$$\n\x1d")
        a.finish()
        capture = capture_until(name, b"FIN-" + pid)
        assert b"14999\n15000\n" in capture
        assert len(capture.splitlines()) <= 532
        assert b"START-" not in capture
        assert b"\x1b" not in capture
    finally:
        ctl("stop", name)
    assert name.encode() not in ctl("list")
    print("Live shell reattached 100 times, same PID and state")


def recovery():
    runtime = Path(root) / "live"
    assert runtime.stat().st_mode & 0o777 == 0o700
    ctl("new", "../outside", success=False)
    protected = runtime / "reserved.sock"
    protected.write_text("keep")
    ctl("new", "reserved", success=False)
    stale = runtime / "reused.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as sock:
        sock.bind(str(stale))
    ctl("new", "reused")
    try:
        ctl("rename", "reused", "reserved", success=False)
        assert protected.read_text() == "keep"
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as sock:
            sock.connect(str(stale))
            sock.send(b"NEB/999 stop")
            assert sock.recv(256).startswith(b"ERR")
        client = Client("reused")
        client.expect(b"neb-live> ")
        client.send(b"echo final-$$; exit 17\n")
        client.expect(rb"final-[0-9]+")
        client.finish(17)
        deadline = time.monotonic() + 2
        while stale.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        if stale.exists():
            ctl("stop", "reused", success=False)
    assert not stale.exists()
    runtime.chmod(0o755)
    ctl("new", "unsafe", success=False)
    print("Recovery OK: stale endpoint, permissions, protocol, collision, final output and exit status")


with tempfile.TemporaryDirectory() as root:
    env = dict(os.environ, SHELL="/bin/sh", NEBULA_HOME=root, HOME=root, PS1="neb-live> ")
    env.pop("ENV", None)
    # Adopt orphaned managers as init would on a normal host, including when
    # this test runs in a container whose PID 1 does not reap processes.
    assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0  # PR_SET_CHILD_SUBREAPER
    for test in [scenario, recovery]:
        test()
        pid, status = os.waitpid(-1, 0)
        assert os.waitstatus_to_exitcode(status) == 0
    try:
        child = os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        pass
    else:
        raise AssertionError(("unexpected remaining process", child))
