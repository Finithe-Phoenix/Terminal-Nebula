"""Acceptance harness for neb session (run from repository root on Linux)."""
import ctypes
import os
from pathlib import Path
import platform
import pty
import re
import runpy
import select
import signal
import socket
import subprocess
import sys
import tempfile
import termios
import time

NEB = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve(strict=True)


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

    def detach(self):
        self.send(b"\x1d")
        self.finish()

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


def input_reconnect():
    """Detach each PTY at the paste prompt. Restore them in reverse order."""
    check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/tools/check-input.py"))["validate"]
    slots = [3, 1, 4, 2]
    owners = {}
    opened = []
    try:
        for i in slots:
            ctl("new", f"dev{i}")
            opened.append(i)
        for trial in range(1, 11):
            group = {i: Client(f"dev{i}") for i in slots}
            for i, client in group.items():
                client.expect(b"neb-live>")
                # Discard replayed messages from prior rounds before expecting a new prompt.
                client.send((f"cd \"$HOME\" && printf '\\033[2J\\033[H'; echo test-{trial}-$$; "
                             f"\"$PROBE\" doctor --input {i} s{trial}-p{i}.jsonl; echo done-$?-$$\n").encode())
                pid = client.expect(fr"test-{trial}-(\d+)\r?\n".encode()).group(1)
                assert owners.setdefault(i, pid) == pid
                client.expect(f"café{i}".encode())
            assert len(set(owners.values())) == 4
            for key, prompt in [("café{}\r", b"Pulsa Tab"), ("\t", b"Flecha izquierda"),
                                ("\x1b[D", rb"Pulsa Ctrl\+A"), ("\x01", b"Pega dos")]:
                for i in reversed(slots):
                    group[i].send(key.format(i).encode())
                    group[i].expect(prompt)
            for client in group.values():
                client.detach()
            assert ctl("list").count(b"detached") == 4
            group = {i: Client(f"dev{i}") for i in reversed(slots)}
            for i, client in group.items():
                client.expect(b"Pega dos")
                client.expect(re.escape(b"\x1b[?2004h"))
                client.send(b"\x1b[200~#1\r#2\x1b[201~")
                client.expect(b"y pulsa Intro")
                size = (32 + i, 95 + trial)
                termios.tcsetwinsize(client.slave, size)
                client.p.send_signal(signal.SIGWINCH)
                # Observe the kernel window size before submitting the final key.
                with open(f"/proc/{int(owners[i])}/fd/0", "rb", buffering=0) as tty:
                    deadline = time.monotonic() + 4
                    while termios.tcgetwinsize(tty) != size:
                        assert time.monotonic() < deadline
                        time.sleep(.01)
                client.send(b"\r")
                client.expect(f"Entrada OK · {i}".encode())
                client.expect(b"done-0-" + owners[i])
                client.detach()
            reports = [(Path(root) / f"s{trial}-p{i}.jsonl").read_bytes() for i in slots]
            panels = check(reports, "linux", platform.machine())["panels"]
            assert all(panels[i] == dict(before=[32, 95], after=[32+i, 95+trial]) for i in slots)
    finally:
        for i in opened:
            ctl("stop", f"dev{i}")
    print("Live input OK: 4 shells, 40 probes reattached mid-command, paste mode, resized PTYs and original PIDs")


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
    env = dict(os.environ, PROBE=str(NEB), SHELL="/bin/sh", NEBULA_HOME=root, HOME=root, PS1="neb-live> ")
    env.pop("ENV", None)
    # Adopt orphaned managers as init would on a normal host, including when
    # this test runs in a container whose PID 1 does not reap processes.
    assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0  # PR_SET_CHILD_SUBREAPER
    for test, count in [(scenario, 1), (input_reconnect, 4), (recovery, 1)]:
        test()
        for _ in range(count):
            pid, status = os.waitpid(-1, 0)
            assert os.waitstatus_to_exitcode(status) == 0
    try:
        child = os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        pass
    else:
        raise AssertionError(("unexpected remaining process", child))
