"""Audit the final package after Gradle packaging and apksigner verification."""
import hashlib
import os
from runpy import run_path
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

stamp = run_path(str(Path(__file__).with_name("check-revision.py")))
commit = stamp["revision"](Path(sys.argv[1]), os.getenv("GITHUB_SHA"))
print("Git", commit)

with ZipFile(sys.argv[1]) as apk, tempfile.TemporaryDirectory() as tmp:
    assert apk.testzip() is None
    assert b"age 0.13.0 MIT OR Apache-2.0" in apk.read("assets/rust-notices.txt")
    rust = apk.read("assets/rust-notices.txt")
    assert b"vt100 0.18.1 MIT" in rust and b"Copyright (c) 2016 Jesse Luehrs" in rust
    notices = apk.read("assets/ssh-notices.txt")
    assert notices.startswith(b"JSch 2.28.10")
    for name in (b"LICENSE.txt", b"LICENSE.JZlib.txt", b"LICENSE.jBCrypt.txt"):
        assert b"META-INF/" + name in notices
    assert "assets/py314/encodings/__init__.py" in apk.namelist()
    src = apk.read("assets/tool-sources/git-2.56.1.tar.xz")
    assert hashlib.sha256(src).hexdigest() == "f0b0bf89264b9bd2e1c640363e7529643989da76281600473c50745cd34a607f"
    for abi, machine in [("arm64-v8a", "AArch64"), ("x86_64", "X86-64")]:
        prefix = f"lib/{abi}/"
        files = {p[len(prefix):]: apk.read(p) for p in apk.namelist()
                 if p.startswith(prefix) and p.endswith(".so")}
        assert {"libneb_git.so", "libneb_python.so", "libpython3.14.so",
                "libsqlite3_python.so", "libnebpy_zlib.so"} <= files.keys()
        clients = ["libneb_core.so", "libneb_cli.so"]
        if commit.encode("ascii") not in files["libneb_cli.so"]:
            raise ValueError(f"{abi}: la CLI no contiene la revisión de la APK")
        for name, data in files.items():
            if name not in clients:
                entry = f"{hashlib.sha256(data).hexdigest()} {name}".encode()
                assert all(entry in files[c] for c in clients), (abi, name)
            elf = Path(tmp) / name
            elf.write_bytes(data)
            headers = subprocess.check_output(["readelf", "-hlW", elf], text=True)
            assert machine in headers, name
            align = [int(row.split()[-1], 16) for row in headers.splitlines() if row.strip().startswith("LOAD ")]
            assert align and min(align) >= 16384, (abi, name, align)
            if name == "libneb_core.so":
                symbols = subprocess.check_output(["readelf", "--dyn-syms", "-W", elf], text=True)
                assert "Java_dev_nebula_terminal_NativeBridge_inputRoom" in symbols, abi
                assert "Java_dev_nebula_terminal_NativeBridge_compact" in symbols, abi
                assert "Java_dev_nebula_terminal_NativeBridge_backup" in symbols, abi
                assert "Java_dev_nebula_terminal_NativeBridge_preflight" in symbols, abi
            if name in ("libneb_cli.so", "libneb_python.so", "libneb_git.so"):
                assert "/system/bin/linker64" in headers, name
        print(f"{abi}: {len(files)} ELF files, 16 KiB aligned, {len(files)-2} matching tool hashes in both clients")
