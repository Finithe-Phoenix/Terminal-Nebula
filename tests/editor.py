"""Drive the actual terminal editor with a PTY. Only touch fresh test data."""
import os
import pty
import select
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

neb = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve()


def edit(path, action, code=0):
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (12, 30))
    original = termios.tcgetattr(slave)
    proc = subprocess.Popen([neb, "edit", path], stdin=slave, stdout=slave, stderr=slave)
    data = b""

    def expect(text):
        nonlocal data
        deadline = time.monotonic() + 5
        while text not in data:
            assert time.monotonic() < deadline and select.select([master], [], [], 4)[0], data[-500:]
            data += os.read(master, 16384)
        data = data.split(text, 1)[1]

    try:
        if action:
            expect(b"Esc men")
            action(lambda s: os.write(master, s.encode()), expect)
        assert proc.wait(timeout=4) == code
        assert termios.tcgetattr(slave) == original
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(slave)
        os.close(master)


def change(send, expect):
    send("print('café')\r\x1bs")
    expect(b"Guardado")
    send("\x1b[A\x1b[F\x7f)\x1bw")


def conflict(send, expect):
    target.write_text("preserve\n")
    send("x\x13")
    expect("cambió".encode())
    send("\x11")
    expect(b"descarta")
    send("\x11")


with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / "código.py"
    words = target.with_name("words")
    edit(words, lambda send, _: send("uno café_dos 三\x1b[1;5D\x1b[1;5D!\x1b[1;5C.\x1bw"))
    assert words.read_text() == "uno !café_dos. 三"
    edit(target, change)
    assert target.read_text() == "print('café')\n"
    assert subprocess.check_output([sys.executable, target]).decode() == "café\n"
    target.chmod(0o700)
    edit(target, lambda send, _: send("#\x1bw"))
    assert target.read_text() == "#print('café')\n" and target.stat().st_mode & 0o777 == 0o700
    edit(target, conflict, 1)
    link = target.with_name("alias")
    link.symlink_to(target)
    edit(link, None, 1)
    assert target.read_text() == "preserve\n"
    target.write_bytes(b"x" * (1024 * 1024 + 1))
    edit(target, None, 1)
    print("Editor OK: PTY, UTF-8, arrow keys, save, conflict, discard, symlink, size, permissions and termios")
