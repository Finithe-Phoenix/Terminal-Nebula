"""Interact with the Rust PTY diagnostic one step at a time, across four terminals."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import platform
import pty
import runpy
import select
import subprocess
import sys
import tempfile
import termios
import threading
import time

validate = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/tools/check-input.py"))["validate"]
exe = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/neb").resolve()
arch = platform.machine()
group = threading.Barrier(4, timeout=8)


def probe(slot, fail="", mode="input"):
    name = f"p{slot}{fail}{'k' if mode == 'keys' else ''}.jsonl"
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (10, 40))
    original = termios.tcgetattr(slave)
    result = b""
    proc = subprocess.Popen([exe, "doctor", "--" + mode, str(slot), name], cwd=root,
                            stdin=slave, stdout=slave, stderr=slave)

    def expect(text):
        nonlocal result
        deadline = time.monotonic() + 5
        while text.encode() not in result:
            assert time.monotonic() < deadline and select.select([master], [], [], 4)[0], result[-200:]
            result += os.read(master, 4096)

    def send(data):
        os.write(master, data)

    try:
        if mode == "keys":
            expect(f"Pulsa {slot}")
            if fail == "misdirected":
                send(b"2")
            else:
                group.wait()
                send(str(slot).encode())
                for prompt, seq in (("Pulsa F1", b"\033OP"), ("Mayús+F5", b"\033[15;2~"),
                                    ("Ctrl+Inicio", b"\033[1;5H"), ("Pulsa Insert", b"\033[2~"),
                                    ("Alt+Supr", b"\033[3;3~"), ("Ctrl+Espacio", b"\0"),
                                    ("Pulsa F12", b"\033[24~"), ("Toca F11", b"\033[23~")):
                    expect(prompt)
                    send(seq)
        else:
            expect(f"café{slot} + Intro")
            if fail == "cancel":
                send(b"\x03")
            elif fail == "wrong":
                send(b"private-sentinel\r")
            elif fail == "misdirected":
                send("café2\r".encode())
            else:
                if not fail:
                    group.wait()
                for b in (("cafe\u0301" if slot == 2 else "café") + str(slot) + "\r").encode():
                    send(bytes([b]))
                    time.sleep(.003)
                expect("Pulsa Tab")
                send(b"\t")
                expect("Flecha izquierda")
                send(b"\033OD" if slot == 3 else b"\033[D")
                expect("Pulsa Ctrl+A")
                send(b"\x01")
                expect("Pega dos")
                if fail == "markers":
                    send(b"#1\r#2")
                else:
                    send(b"\033[200~#1")
                    send(b"\n#2\033[201~")
                    expect("Cambia tama")
                    if fail != "resize":
                        termios.tcsetwinsize(slave, (11 + slot, 40))
                    send(b"\r")
        if fail in ("wrong", "misdirected", "markers"):
            expect("Ctrl+C para salir")
            send(b"private-sentinel\r")
            send(b"\x03")
        expect("\033[?2004l")
        if not fail:
            expect(f"Entrada OK · {slot}" if mode == "input" else f"Teclas OK · {slot}")
        assert proc.wait(timeout=5) == int(bool(fail))
        assert original == termios.tcgetattr(slave)
        path = root / name
        assert path.stat().st_mode & 0o777 == 0o600
        raw = path.read_bytes()
        assert b"private-sentinel" not in result + raw and b"caf" not in raw
        return raw
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        os.close(slave)
        os.close(master)


def reject(*reports, mode="input"):
    try:
        validate(reports, "linux", arch, mode)
    except ValueError:
        return
    raise AssertionError("accepted a broken report")


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    with ThreadPoolExecutor(4) as pool:
        data = list(pool.map(probe, range(1, 5)))
    assert len(validate(data, "linux", arch)["panels"]) == 4
    with ThreadPoolExecutor(4) as pool:
        keys = list(pool.map(lambda slot: probe(slot, mode="keys"), range(1, 5)))
    assert len(validate(keys, "linux", arch, "keys")["panels"]) == 4
    reject(*keys)
    reject(*data, mode="keys")
    reject(*keys[1:], keys[1], mode="keys")
    reject(keys[0].replace(b'"f12"', b'"f1"'), mode="keys")
    reject(probe(1, "misdirected", "keys"), mode="keys")
    print("Keys OK: 4 PTYs, xterm, Ctrl+Space, slot, cancellation and report isolation")
    raw = data[0]
    assert validate([raw], "linux", arch)["panels"][1]["after"] == [12, 40]
    reject(*data[:3])
    reject(*data[1:], data[1])
    reject(raw[:-1])
    reject(raw.replace(b'"schema":1', b'"schema":1,"schema":1'))
    reject(raw.replace(b'"slot":1', b'"slot":true'))
    reject(raw.replace(b'"complete":true', b'"complete":1'))
    reject(raw.replace(b'"step":"left"', b'"step":"tab"'))
    reject(raw.replace(b'"step":"left"', b'"step":"left","extra":1'))
    reject(raw.replace(b'"linux"', b'"android"'))
    reject(raw.replace(b'[12,40]', b'[10,40]'))
    reject(raw.replace(b'[12,40]', b'[true,40]'))
    for case in ("cancel", "wrong", "misdirected", "markers", "resize"):
        reject(probe(1, case))
    for slot, name, private in [(1, "p1.jsonl", False), (0, "zero.jsonl", False),
                                 (5, "five.jsonl", False), (1, "pipe.jsonl", False),
                                 (1, "secret.jsonl", True)]:
        env = dict(os.environ, NEBULA_PRIVATE="1") if private else os.environ
        master, slave = pty.openpty()
        try:
            tty = subprocess.PIPE if name == "pipe.jsonl" else slave
            r = subprocess.run([exe, "doctor", "--input", str(slot), name], env=env, cwd=root,
                               stdin=tty, stdout=tty, stderr=slave, timeout=3)
            assert r.returncode and ((root / name).read_bytes() == raw if name == "p1.jsonl"
                                     else not (root / name).exists())
        finally:
            os.close(master)
            os.close(slave)
    print("Input OK: 4 PTYs, UTF-8, Tab, left, Ctrl+A, bracketed paste, resize, cancellation, privacy and termios")
