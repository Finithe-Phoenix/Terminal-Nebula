"""Exercise release signing and replacement on a disposable CI emulator only."""
import hashlib
import json
import os
from pathlib import Path
import re
from runpy import run_path
import secrets
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import xml.etree.ElementTree as ET

checks = run_path(str(Path(__file__).with_name("check-release.py")))
require, digest = checks["require"], checks["digest"]
pkg = checks["PACKAGE"]
component = pkg + "/" + pkg + ".MainActivity"
evidence = Path("evidence")


def prepare():
    sdk = Path(os.environ["ANDROID_HOME"])
    tools = sdk / "build-tools/35.0.0"
    old, first, second = [Path("inputs") / name / "app-release-unsigned.apk"
                          for name in ("baseline", "first", "second")]
    first_hash = checks["identical"](first, second)
    print("Independent builds identical:", first_hash, flush=True)
    (evidence / "reproducible.json").write_text(json.dumps({
        "revision": os.environ["GITHUB_SHA"], "sha256": first_hash, "bytes": first.stat().st_size,
        "identical": True, "signing": "unsigned",
    }, indent=2) + "\n")
    subprocess.run([sys.executable, "android/tools/verify-apk.py", first], check=True)
    # Produce disposable, deliberately incompatible signatures as a negative control.
    # The private keys and signed test packages are never included in evidence.
    with TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as folder:
        env = dict(os.environ, NEBULA_TEST_PASS=secrets.token_hex(24))
        for name in ("other", "current"):
            store = Path(folder) / (name + ".p12")
            subprocess.run(["keytool", "-genkeypair", "-noprompt", "-storetype", "PKCS12",
                            "-keystore", store, "-storepass:env", "NEBULA_TEST_PASS", "-alias", "fixture",
                            "-dname", "CN=Nebula Disposable Test", "-keyalg", "RSA", "-keysize", "2048",
                            "-validity", "7"], env=env, check=True)
            cert = subprocess.check_output(["keytool", "-exportcert", "-keystore", store, "-alias", "fixture",
                                            "-storepass:env", "NEBULA_TEST_PASS"], env=env)
            for source, output in ([(first, "other")] if name == "other" else [(old, "prior"), (first, "current")]):
                subprocess.run([tools / "apksigner", "sign", "--ks", store, "--ks-pass", "env:NEBULA_TEST_PASS",
                                "--ks-key-alias", "fixture", "--v1-signing-enabled", "false",
                                "--v4-signing-enabled", "false", "--out", output + ".apk", source], env=env,
                               timeout=120, check=True)
    new = checks["verify"](first, Path("current.apk"), first_hash, hashlib.sha256(cert).hexdigest(), sdk)
    prior = checks["update"]["inspect"](Path("prior.apk"), tools)
    wrong = checks["update"]["inspect"](Path("other.apk"), tools)
    require(wrong["certificate_sha256"] != new["certificate_sha256"], "Negative control failed")
    checks["same_payload"](old, Path("prior.apk"))
    checks["same_payload"](first, Path("other.apk"))
    record = checks["update"]["compare"](prior, new)
    record.update(scope="temporary CI certificates only", negative_control=wrong)
    (evidence / "release-signatures.json").write_text(json.dumps(record, indent=2) + "\n")
    print("Release checks OK:", new["unchanged_entries"], "unchanged signed entries")


def adb(*args):
    return subprocess.check_output(["adb", *args], timeout=120, text=True).strip()


def installed(expected):
    path = adb("shell", "pm", "path", pkg).removeprefix("package:")
    require(bool(re.fullmatch(r"/data/app/[a-zA-Z0-9./_~+=-]+/base\.apk", path)), "APK path")
    require(adb("shell", "sha256sum", path).split()[0] == expected["apk_sha256"], "Installed hash")
    uid = re.fullmatch(r"package:" + re.escape(pkg) + r"\s+uid:(\d+)",
                       adb("shell", "pm", "list", "packages", "-U", pkg))
    require(uid is not None, "UID unavailable")
    return uid[1]


def wait(pattern, field="content-desc", focused=False):
    end = time.monotonic() + 45
    while time.monotonic() < end:
        adb("shell", "uiautomator dump /sdcard/release.xml")
        tree = ET.fromstring(adb("exec-out", "cat", "/sdcard/release.xml"))
        for node in tree.iter("node"):
            if node.get("package") != pkg or not re.search(pattern, node.get(field, "")):
                continue
            if focused and node.get("focused") != "true":
                continue
            return node
        time.sleep(.3)
    raise RuntimeError("No matching release UI for " + pattern)


def enter(line, pattern):
    wait(r"nebula \$", focused=True)
    focus = adb("shell", "dumpsys window")
    require(any("mCurrentFocus=" in row and pkg + "/" in row for row in focus.splitlines()),
            "Release terminal lost focus")
    adb("shell", "input text " + shlex.quote(line.replace(" ", "%s")))
    adb("shell", "input keyevent ENTER")
    return wait(pattern).get("content-desc")


def device():
    require(adb("shell", "getprop", "ro.kernel.qemu") == "1" and
            adb("shell", "getprop", "ro.build.version.sdk") == "35", "Disposable API 35 emulator required")
    require(not adb("shell", "pm", "list", "packages", "-u", pkg), "Nonempty emulator")
    record = json.loads((evidence / "release-signatures.json").read_text())
    for key, path in [("baseline", "prior.apk"), ("candidate", "current.apk"), ("negative_control", "other.apk")]:
        require(digest(Path(path)) == record[key]["apk_sha256"], "Package changed")
    adb("shell", "settings put secure show_ime_with_hard_keyboard 0")
    adb("install", "prior.apk")
    uid = installed(record["baseline"])
    adb("shell", "pm", "grant", pkg, "android.permission.POST_NOTIFICATIONS")
    adb("shell", "am start -W -n", component)
    enter("mkdir team && cd team && neb new api && echo DIR-$?", "DIR-0")
    enter("neb run api sh -c 'exit 17'; echo TASK-$?", "TASK-17")
    enter("echo demo >> count && echo WRITE-$?", "WRITE-0")
    time.sleep(2)
    print("API 35 x86_64. Release installed. Task exit 17 and file written.", flush=True)
    attempt = subprocess.run(["adb", "install", "-r", "other.apk"], timeout=120, capture_output=True, text=True)
    require(attempt.returncode != 0 and "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in attempt.stdout + attempt.stderr,
            "Android did not reject the unrelated signer as expected")
    require(installed(record["baseline"]) == uid, "Baseline identity changed")
    print("Different signer rejected. Previous UID and SHA-256 intact.", flush=True)
    adb("install", "-r", "current.apk")
    require(installed(record["candidate"]) == uid, "New installation instead of update")
    adb("shell", "am start -W -n", component)
    button = wait("(?i)^restaurar$", "text")
    x, y, xx, yy = map(int, re.findall(r"\d+", button.get("bounds")))
    adb("shell", "input", "tap", str((x + xx)//2), str((y + yy)//2))
    enter("test $PWD = $HOME/team && echo FOLDER-$?", "FOLDER-0")
    enter("echo LINES-$(wc -l < count)", r"LINES- *1\b")
    enter("neb list", r"api\s+17\s+\d+ms")
    print("Same signer accepted. UID, folder, single write and task result preserved.", flush=True)
    enter("neb doctor", "Doctor OK")
    (evidence / "release.png").write_bytes(subprocess.check_output(["adb", "exec-out", "screencap", "-p"], timeout=30))
    logs = adb("logcat", "-b", "events", "-d", "-s", "am_anr:I", "am_crash:I")
    require(pkg + "," not in logs, "Android reported a crash or ANR")
    print("NEBULA_RELEASE_OK")


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("Disposable CI runner only")
    evidence.mkdir(exist_ok=True)
    {"prepare": prepare, "device": device}[sys.argv[1]]()
