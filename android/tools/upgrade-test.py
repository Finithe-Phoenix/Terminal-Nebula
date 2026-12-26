"""A real in-place update on a clean GitHub Actions emulator. Never uninstall."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

PKG = "dev.nebula.terminal.debug"
ROOT = Path("android/app/build/outputs/apk")


def adb(*args):
    return subprocess.check_output(["adb", *map(str, args)], text=True, timeout=180).strip()


def verify_installed(meta):
    path = adb("shell", "pm", "path", PKG).removeprefix("package:")
    if not path.startswith("/data/app/") or not path.endswith("/base.apk") or "\n" in path:
        raise RuntimeError("Expected a standalone APK")
    if adb("shell", "sha256sum", path).split()[0] != meta["apk_sha256"]:
        raise RuntimeError("Installed APK does not match the build")
    return adb("shell", "run-as", PKG, "id", "-u")


def probe(phase):
    output = adb("shell", "am", "instrument", "-w", "-e", "upgrade", phase,
                 PKG + ".test/dev.nebula.terminal.InputProbe")
    print(output, flush=True)
    if f"NEBULA_UPGRADE_OK {phase}" not in output:
        raise RuntimeError("Upgrade probe failed at " + phase)
    adb("shell", "am", "force-stop", PKG)


def main():
    if os.getenv("GITHUB_ACTIONS") != "true" or adb("shell", "getprop", "ro.kernel.qemu") != "1":
        raise SystemExit("Disposable CI emulator required")
    if adb("shell", "pm", "list", "packages", "-u", PKG):
        raise SystemExit("Refusing to change an existing installation")
    prior = ROOT / "prior"
    record = json.loads((prior / "compatibility.json").read_text())
    if not record["same_signer"] or record["candidate"]["package"] != PKG:
        raise ValueError("Unexpected build")
    old = prior / "app-debug.apk"
    new = ROOT / "debug/app-debug.apk"
    for key, path in [("baseline", old), ("candidate", new)]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != record[key]["apk_sha256"]:
            raise ValueError("Artifact changed since signature verification")
    api = int(adb("shell", "getprop", "ro.build.version.sdk"))
    print(f"API {api} ABI {adb('shell', 'getprop', 'ro.product.cpu.abi')}", flush=True)
    adb("install", old)
    uid = verify_installed(record["baseline"])
    if api >= 33:
        adb("shell", "pm", "grant", PKG, "android.permission.POST_NOTIFICATIONS")
    adb("install", "-t", ROOT / "androidTest/debug/app-debug-androidTest.apk")
    adb("shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "0")
    probe("seed")
    adb("install", "-r", new)
    if not uid.isdecimal() or verify_installed(record["candidate"]) != uid:
        raise RuntimeError("Application identity changed")
    print("Replacement installed. Same UID and both installed hashes verified.", flush=True)
    probe("restore")
    probe("unreadable")
    probe("reopen")
    Path("evidence/compatibility.json").write_text(json.dumps(record, indent=2) + "\n")
    print("NEBULA_UPDATE_COMPLETE")


if __name__ == "__main__":
    main()
