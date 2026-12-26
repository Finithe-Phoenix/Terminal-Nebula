"""Run the actual Rust workload under a Linux PTY, checking all output bytes."""
import argparse
import json
import os
from pathlib import Path
import platform
import pty
import select
import signal
import subprocess
import tempfile
import time


def exercise(exe, root, seconds, late=False):
    flag = "--load" if seconds == 1920 else "--load-1m"
    name = "late.jsonl" if late else "lines.jsonl"
    block = b"".join(f"{n}\r\n".encode() for n in range(1, 1001))
    start = time.monotonic()
    master, slave = pty.openpty()
    child = subprocess.Popen([exe, "doctor", flag, name], cwd=root,
                             stdin=slave, stdout=slave, stderr=subprocess.PIPE)
    try:
        actual = bytearray()
        for tick in range(1 if late else seconds):
            while len(actual) < len(block):
                assert select.select([master], [], [], 5)[0], (tick, child.poll())
                actual.extend(os.read(master, 8192))
            assert actual[:len(block)] == block, tick
            del actual[:len(block)]
        if late:
            child.send_signal(signal.SIGSTOP)
            time.sleep(2.3)
            child.send_signal(signal.SIGCONT)
        assert child.wait(timeout=6) == int(late)
        while select.select([master], [], [], 0)[0]:
            actual.extend(os.read(master, 8192))
        elapsed = time.monotonic() - start
        path = root / name
        assert path.stat().st_mode & 0o777 == 0o600
        header, result = map(json.loads, path.read_bytes().splitlines())
        assert header == dict(schema=1, os="linux", arch=platform.machine(), mode="lines-v1",
                              seconds=seconds, lines_per_second=1000)
        if late:
            assert result == {"failed": "schedule", "second": 1} and not actual
            print("Rejected late second with no catch-up output", flush=True)
        else:
            assert actual == f"Carga OK · {seconds*1000} líneas\r\n".encode()
            assert result["complete"] is True and len(result["ends_ms"]) == seconds
            assert seconds <= elapsed < seconds+2
            print(f"Linux {platform.machine()} PTY: {seconds} bursts, {seconds*1000} lines, "
                  f"{len(block)*seconds} bytes with CRLF, exact output, {elapsed:.3f} seconds", flush=True)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        child.stderr.close()
        os.close(master)
        os.close(slave)


def run(exe, root, long):
    master, slave = pty.openpty()
    try:
        for name in ["redirect.jsonl", "private.jsonl", "existing.jsonl", "../invalid.jsonl"]:
            dst = root / name
            if name == "existing.jsonl":
                with dst.open("xb") as f:
                    f.write(b"sentinel")
            env = dict(os.environ)
            if name == "private.jsonl":
                env["NEBULA_PRIVATE"] = "1"
            output = subprocess.PIPE if name == "redirect.jsonl" else slave
            proc = subprocess.run([exe, "doctor", "--load", name], cwd=root, env=env, timeout=4,
                                  stdout=output, stderr=subprocess.PIPE, stdin=slave)
            assert proc.returncode != 0
            if name == "existing.jsonl":
                assert dst.read_bytes() == b"sentinel"
            else:
                assert not dst.exists()
    finally:
        os.close(master)
        os.close(slave)
    exercise(exe, root, 60, True)
    exercise(exe, root, 1920 if long else 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--long", action="store_true")
    parser.add_argument("--save", type=Path)
    opts = parser.parse_args()
    exe = Path("target/release/neb").resolve()
    if opts.save:
        opts.save.mkdir(mode=0o700)
        run(exe, opts.save, opts.long)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(exe, Path(tmp), opts.long)
