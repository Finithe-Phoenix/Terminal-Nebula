"""Adversarial inputs to the APK installer, only on a disposable CI emulator.
An abandoned update and a damaged copy must leave the existing signed APK intact.
"""
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zipfile


def adb(*args, **kwargs):
    return subprocess.check_output(["adb", *args], timeout=90, **kwargs).strip()


package = "dev.nebula.terminal.debug"
apk = Path("android/app/build/outputs/apk/debug/app-debug.apk")
if os.environ.get("GITHUB_ACTIONS") != "true" or adb("shell", "getprop", "ro.kernel.qemu") != b"1":
    raise SystemExit("Disposable Actions emulator required")

digest = hashlib.sha256(apk.read_bytes()).hexdigest()


def verify():
    path = adb("shell", "pm", "path", package).decode().removeprefix("package:")
    assert path.startswith("/data/app/") and path.endswith("/base.apk"), path
    actual = adb("shell", "sha256sum", path).decode().split()[0]
    assert actual == digest, (actual, digest)


verify()
remote = "/data/local/tmp/nebula-candidate.apk"
adb("push", str(apk), remote)
try:
    result = adb("shell", "pm", "install-create", "-r", "-S", str(apk.stat().st_size))
    session = re.search(rb"\[(\d+)\]", result).group(1).decode()
    try:
        assert b"Success" in adb("shell", "pm", "install-write", session, "base.apk", remote)
    finally:
        assert b"Success" in adb("shell", "pm", "install-abandon", session)
finally:
    adb("shell", "rm", "-f", remote)
verify()
print("Abandoned PackageInstaller update. Installed SHA-256 unchanged.", flush=True)
with tempfile.TemporaryDirectory() as tmp:
    data = bytearray(apk.read_bytes())
    with zipfile.ZipFile(apk) as z:
        entry = z.getinfo("lib/x86_64/libneb_git.so")
        start = entry.header_offset
        name, extra = struct.unpack_from("<HH", data, start + 26)
        data[start + 30 + name + extra + entry.compress_size // 2] ^= 1
    damaged = Path(tmp) / "damaged.apk"
    damaged.write_bytes(data)
    result = subprocess.run(["adb", "install", "-r", str(damaged)], timeout=90,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert result.returncode != 0 and "INSTALL_" in result.stdout, result.stdout
    print("Damaged APK rejected", re.search(r"INSTALL_\w+", result.stdout).group())
verify()
print("Original package intact", digest)
