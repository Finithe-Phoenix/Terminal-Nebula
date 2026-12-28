"""Time neb tool verify on Linux using the APK's ARM64 libraries as inert data."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def tools(apk, dest):
    with ZipFile(apk) as package:
        for entry in package.infolist():
            match = re.fullmatch(r"lib/arm64-v8a/(lib[\w.+-]+\.so)", entry.filename)
            if not match or match[1] in {"libneb_core.so", "libneb_cli.so"}:
                continue
            with (dest / match[1]).open("xb") as out:
                out.write(package.read(entry))
    libraries = list(dest.glob("*.so"))
    if len(libraries) != 49:
        raise ValueError("Catálogo ARM64 incompleto o distinto del esperado")
    return sum(path.stat().st_size for path in libraries)


def build(source, dest, manifest, target):
    subprocess.run(["cargo", "build", "--release", "--locked", "--bin", "neb",
                    "--features", "apk-tools", "--target-dir", target],
                   cwd=source, check=True, env=dict(os.environ, NEBULA_TOOL_DIGESTS=manifest))
    shutil.copy2(target / "release/neb", dest)


def verify(exe, home, damaged=None):
    env = dict(os.environ, HOME=str(home), NEBULA_HOME=str(home))
    start = time.perf_counter_ns()
    proc = subprocess.run([exe, "tool", "verify"], cwd=home, env=env,
                          capture_output=True, timeout=10)
    ns = time.perf_counter_ns() - start
    if damaged is None:
        if proc.returncode or proc.stdout != b"git OK\npython OK\n" or proc.stderr:
            raise RuntimeError(proc)
    elif not proc.returncode or f"integridad incorrecta en {damaged}".encode() not in proc.stderr:
        raise RuntimeError(proc)
    return ns


def measure(apk, baseline, folder):
    home = folder / "home"
    home.mkdir()
    size = tools(apk, folder)
    manifest = subprocess.check_output(
        [sys.executable, ROOT / "android/tools/manifest.py", folder], text=True).rstrip()
    versions = {"baseline": baseline, "candidate": ROOT}
    samples = {key: [] for key in versions}
    for key, source in versions.items():
        # Both checkouts vendor vt100 at the same package version. Sharing
        # a target directory can link the candidate against baseline code.
        build(source, folder / key, manifest, folder / "build" / key)
    if (folder / "baseline").read_bytes() == (folder / "candidate").read_bytes():
        raise ValueError("Los dos ejecutables son idénticos")
    order = ["baseline", "candidate", "candidate", "baseline"]
    for block in range(16):
        for key in order:
            ns = verify(folder / key, home)
            if block:
                samples[key].append(ns)

    checks = ["libneb_git.so", "libneb_python.so", "libsqlite3_python.so"]
    for name in checks:
        with (folder / name).open("r+b") as stream:
            stream.seek(-1, os.SEEK_END)
            last = stream.read(1)
            stream.seek(-1, os.SEEK_END)
            stream.write(bytes([last[0] ^ 1]))
            stream.flush()
            for key in versions:
                verify(folder / key, home, name)
            stream.seek(-1, os.SEEK_END)
            stream.write(last)
    for key in versions:
        verify(folder / key, home)

    result = dict(os=platform.system(), arch=platform.machine(), apk_sha256=sha256(apk.read_bytes()).hexdigest(),
                  abi="arm64-v8a", files=len(manifest.splitlines()), bytes=size,
                  rejected_changes=checks, order=order, warmup_blocks=1)
    for key, values in samples.items():
        result[key] = dict(ns=values, median_ms=statistics.median(values) / 1e6,
                           p95_ms=sorted(values)[math.ceil(len(values) * .95) - 1] / 1e6)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        results = measure(args.apk, args.baseline.resolve(), Path(tmp))
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    for name in ("baseline", "candidate"):
        print(name, results[name]["median_ms"], "ms median,", results[name]["p95_ms"], "ms p95")
