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


import hashlib
import json
import secrets


def clock():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME) // 1000000


def probe(services, turn, ids):
    clients = [Client(name) for name in services]
    try:
        for i, c in enumerate(clients):
            limit = clock() + 5000
            while termios.tcgetattr(c.slave)[3] & termios.ICANON:
                assert clock() < limit, c.p.poll()
                time.sleep(.005)
            # Guard against old frames with a different marker on every attachment.
            mark = secrets.token_hex(4)
            if not turn:
                c.send(f'mkdir "$HOME/s{i}" && cd "$HOME/s{i}" && export tag=dev{i}\n'.encode())
            c.send(f'echo {mark}-$$-$tag-${{PWD##*/}}\n'.encode())
            pid = c.expect(f"{mark}-([0-9]+)-dev{i}-s{i}\\r?\\n".encode()).group(1)
            assert ids.setdefault(i, pid) == pid
            if turn:
                c.send(f'echo saved-{mark}-$(cat result)\n'.encode())
                c.expect(f"saved-{mark}-{i}-{turn-1}\\r?\\n".encode())
            c.send(f'printf "{i}-{turn}" | "$PROBE" linux cat > result && echo completed-{mark}-$?\n'.encode())
            c.expect(f"completed-{mark}-0\\r?\\n".encode())
        assert len(set(ids.values()))==4
    finally:
        for c in reversed(clients):
            c.detach()
    assert ctl("list").count(b"detached")==4


assert __debug__
brief = len(sys.argv)==3 and sys.argv[2]=="--brief"
loops,period = (3,2000) if brief else (49,600000)
digest=hashlib.sha256(NEB.read_bytes()).hexdigest()
assert ctypes.CDLL(None).prctl(36,1,0,0,0)==0
with tempfile.TemporaryDirectory() as folder:
    env=dict(PROBE=str(NEB),SHELL="/bin/sh",NEBULA_HOME=folder,HOME=folder,PS1="neb-live> ",
             PATH="/usr/bin:/bin",LC_ALL="C")
    os.chdir(folder)
    sessions=[]
    ids={}
    try:
        for i in range(4):
            name=f"day{i}"
            ctl("new",name)
            sessions.append(name)
        start=clock()
        for turn in range(loops):
            due=start+turn*period
            while clock()<due:
                time.sleep(max(0,due-clock())/1000)
            before=clock()
            probe(sessions,turn,ids)
            after=clock()
            assert due<=before<=after<=due+15000
            print(json.dumps(dict(turn=turn,begin_ms=before-start,end_ms=after-start,
                        pids=[int(ids[i]) for i in range(4)],detached=4)), flush=True)
    finally:
        for name in sessions:
            ctl("stop",name)
        for _ in sessions:
            pid,status=os.waitpid(-1,0)
            assert os.waitstatus_to_exitcode(status)==0
        assert not ctl("list").count(b"detached")
    assert hashlib.sha256(NEB.read_bytes()).hexdigest()==digest
    print(json.dumps(dict(complete=True,sha256=digest,loops=loops,period_ms=period)),flush=True)
