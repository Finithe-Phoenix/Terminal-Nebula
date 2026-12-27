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
pilot = sys.argv[2:] == ["pilot"]
prefix = "pilot-" if pilot else ""
pkg = checks["PILOT" if pilot else "PACKAGE"]
component = pkg + "/" + checks["PACKAGE"] + ".MainActivity"
evidence = Path("evidence")


def exercise_pilot(first, second, sha, store, cert, password):
    cli = [sys.executable, "android/tools/sign-pilot.py", first, second, "--sha256", sha]
    before = json.loads(subprocess.check_output(cli + ["--initial", "--preflight"]))
    require(before["status"] == "preflight", "Initial inspection failed")
    previous = prefix + "prior.apk"
    command = cli + ["--previous", previous, "--certificate", cert, "--keystore", store,
                     "--alias", "fixture", "--output", prefix + "current.apk"]
    report = json.loads(subprocess.check_output(command, input=(password + "\n").encode(), timeout=180))
    require(report["status"] == "signed", "Pilot not signed")
    (evidence / "pilot-local.json").write_text(json.dumps(report, indent=2) + "\n")
    for path, expected in [(prefix + "other.apk", "Certificado distinto"),
                           (prefix + "current.apk", "versión superior")]:
        attempt = subprocess.run(cli + ["--previous", path, "--certificate", cert, "--preflight"],
                                 capture_output=True, text=True, timeout=120)
        require(attempt.returncode and expected in attempt.stderr, "Invalid upgrade accepted")


def exercise_devices(meta):
    require(meta["revision"] == os.environ["GITHUB_SHA"], "Wrong revision after signing")
    # Only the runner's disposable signing certificates are used. No device
    # data is synthesized for acceptance or published as physical evidence.
    with TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        root = Path(temp) / "devices"
        command = [sys.executable, "android/tools/check-devices.py", root,
                   "--channel", "pilot" if pilot else "release",
                   "--commit", os.environ["GITHUB_SHA"], "--certificate", meta["certificate_sha256"]]
        builds = Path(prefix + "inputs")
        pair = ["--builds", builds/"first", builds/"second", "--sha256", meta["unsigned_sha256"],
                "--previous", prefix + "prior.apk"]

        def run(name, prepare=False, *, strict=True, wrong_revision=False):
            args = command + ["--apk", prefix + name + ".apk"]
            if strict:
                args.extend(pair)
            if wrong_revision:
                index = args.index("--commit") + 1
                args[index] = ("1" if args[index][0] == "0" else "0") + args[index][1:]
            if prepare:
                args.append("--prepare")
            return subprocess.run(args, capture_output=True, timeout=150)
        require(run("other", True, strict=False).returncode == 2 and not root.exists(), "Different signer accepted")
        require(run("current", True, strict=False, wrong_revision=True).returncode == 2 and not root.exists(),
                "Mismatched commit accepted")
        result = run("current", True)
        require(result.returncode == 0 and json.loads(result.stdout)["status"] == "prepared",
                "Device template failed")
        require(run("current", True, strict=False).returncode == 2, "Existing folder accepted")
        for folder in ("telefono", "tableta"):
            worksheet = json.loads((root/folder/"base.json").read_bytes())
            require(worksheet["device"]["apk"] == meta["apk_sha256"]
                    and len(worksheet["tests"]) == 41
                    and all(row["state"] == "pending" for row in worksheet["tests"]), "Unexpected worksheet")
        reviewed = run("current")
        require(reviewed.returncode == 1, "Empty device folder accepted")
        report = json.loads(reviewed.stdout)
        require(report["build"]["revision_embedded"] and report["build"]["unsigned_sha256"] == meta["unsigned_sha256"]
                and report["build"]["previous_version_code"] == 13, "Build identity was not verified")
        require(report["status"] == "incomplete" and report["physical_verification_required"]
                and all("missing/jornada.jsonl" in r["issues"] for r in report["devices"].values()),
                "Missing day not detected")
        (evidence / (prefix + "device-review.json")).write_text(json.dumps({
            "scope": "CI temporary signature and empty directories only",
            "channel": report["build"]["channel"], "version_code": meta["version_code"],
            "build": report["build"], "different_revision_rejected": True,
            "different_signer_rejected": True, "existing_folder_preserved": True,
            "initial_status": report["status"], "pending_per_device": 41,
        }, indent=2) + "\n")


def prepare():
    sdk = Path(os.environ["ANDROID_HOME"])
    tools = sdk / "build-tools/35.0.0"
    old, first, second = [Path(prefix + "inputs") / name / ("app-pilot-unsigned.apk" if pilot else "app-release-unsigned.apk")
                          for name in ("baseline", "first", "second")]
    first_hash = checks["identical"](first, second)
    print("Independent builds identical:", first_hash, flush=True)
    (evidence / (prefix + "reproducible.json")).write_text(json.dumps({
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
                if pilot and output == "current":
                    exercise_pilot(first, second, first_hash, store, hashlib.sha256(cert).hexdigest(),
                                   env["NEBULA_TEST_PASS"])
                    continue
                subprocess.run([tools / "apksigner", "sign", "--ks", store, "--ks-pass", "env:NEBULA_TEST_PASS",
                                "--ks-key-alias", "fixture", "--v1-signing-enabled", "false",
                                "--v4-signing-enabled", "false", "--out", prefix + output + ".apk", source], env=env,
                               timeout=120, check=True)
    new = checks["verify"](first, Path(prefix + "current.apk"), first_hash, hashlib.sha256(cert).hexdigest(), sdk, pkg)
    prior = checks["update"]["inspect"](Path(prefix + "prior.apk"), tools)
    wrong = checks["update"]["inspect"](Path(prefix + "other.apk"), tools)
    require(wrong["certificate_sha256"] != new["certificate_sha256"], "Negative control failed")
    checks["same_payload"](old, Path(prefix + "prior.apk"))
    checks["same_payload"](first, Path(prefix + "other.apk"))
    exercise_devices(new)
    record = checks["update"]["compare"](prior, new)
    record.update(scope="temporary CI certificates only", negative_control=wrong)
    (evidence / (prefix + "release-signatures.json")).write_text(json.dumps(record, indent=2) + "\n")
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
    # Only synthetic projects are used on this disposable emulator.
    (evidence / (prefix + "timeout.png")).write_bytes(
        subprocess.check_output(["adb", "exec-out", "screencap", "-p"], timeout=30))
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
    record = json.loads((evidence / (prefix + "release-signatures.json")).read_text())
    for key, path in [("baseline", prefix + "prior.apk"), ("candidate", prefix + "current.apk"), ("negative_control", prefix + "other.apk")]:
        require(digest(Path(path)) == record[key]["apk_sha256"], "Package changed")
    adb("shell", "settings put secure show_ime_with_hard_keyboard 0")
    adb("install", prefix + "prior.apk")
    uid = installed(record["baseline"])
    adb("shell", "pm", "grant", pkg, "android.permission.POST_NOTIFICATIONS")
    adb("shell", "am start -W -n", component)
    if pilot:
        production = json.loads((evidence / "release-signatures.json").read_text())["candidate"]
        other_uid = adb("shell", "pm", "list", "packages", "-U", checks["PACKAGE"]).splitlines()
        require(any(re.fullmatch(r"package:dev\.nebula\.terminal\s+uid:\d+", line)
                    and line.split(":")[-1] != uid for line in other_uid), "Expected separate release UID")
        path = adb("shell", "pm", "path", checks["PACKAGE"]).removeprefix("package:")
        require(adb("shell", "sha256sum", path).split()[0] == production["apk_sha256"], "Release replaced")
        enter("test ! -e team && echo PRIVATE-$?", "PRIVATE-0")
        print("Pilot installed alongside release. Separate UID and clean project directory.", flush=True)
    enter("mkdir team && cd team && neb new api && echo DIR-$?", "DIR-0")
    enter("neb run api sh -c 'exit 17'; echo TASK-$?", "TASK-17")
    enter("echo demo >> count && echo WRITE-$?", "WRITE-0")
    time.sleep(2)
    print(pkg, "API 35 x86_64. Installed. Task exit 17 and file written.", flush=True)
    attempt = subprocess.run(["adb", "install", "-r", prefix + "other.apk"], timeout=120, capture_output=True, text=True)
    require(attempt.returncode != 0 and "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in attempt.stdout + attempt.stderr,
            "Android did not reject the unrelated signer as expected")
    require(installed(record["baseline"]) == uid, "Baseline identity changed")
    print("Different signer rejected. Previous UID and SHA-256 intact.", flush=True)
    adb("install", "-r", prefix + "current.apk")
    require(installed(record["candidate"]) == uid, "New installation instead of update")
    adb("shell", "am start -W -n", component)
    button = wait("(?i)^restaurar$", "text")
    x, y, xx, yy = map(int, re.findall(r"\d+", button.get("bounds")))
    adb("shell", "input", "tap", str((x + xx)//2), str((y + yy)//2))
    enter("test $PWD = $HOME/team && echo FOLDER-$?", "FOLDER-0")
    enter("echo LINES-$(wc -l < count)", r"LINES- *1\b")
    enter("neb list", r"api\s+17\s+\d+ms")
    print("Same signer accepted. UID, folder, single write and task result preserved.", flush=True)
    version = enter("neb --version", "Git " + os.environ["GITHUB_SHA"][:12])
    require("APK " + record["candidate"]["version_name"] in version, "Wrong packaged version")
    # Check the old task before executing any new command under that name.
    inspect = """neb status api --json | python3 -c 'import json,sys; t=json.load(sys.stdin)["tasks"][0]; print("CHECK",t["attempt"],t["state"],t["exit_code"])'"""
    enter(inspect, r"CHECK 0 finished 17")
    enter("neb run api sh -c 'exit 23'; echo AGAIN-$?", "AGAIN-23")
    enter(inspect, r"CHECK 1 finished 23")
    print("NEBULA_MIGRATION_OK imported=17 attempt=0 next=23 attempt=1", flush=True)
    enter("neb doctor", "Doctor OK")
    (evidence / (prefix + "release.png")).write_bytes(subprocess.check_output(["adb", "exec-out", "screencap", "-p"], timeout=30))
    channel = "pilot" if pilot else "release"
    report = evidence / (channel + "-metrics.json")
    flags = ["--channel", channel, "--apk", prefix + "current.apk", "--commit", os.environ["GITHUB_SHA"]]
    report.write_bytes(subprocess.check_output(
        [sys.executable, "android/tools/device-metrics.py", "smoke", *flags], timeout=120))
    result = json.loads(subprocess.check_output(
        [sys.executable, "android/tools/check-metrics.py", "smoke", report, *flags], timeout=30))
    require(result["emulator_reported"] and result["apk_sha256"] == record["candidate"]["apk_sha256"],
            "Unexpected metrics target")
    logs = adb("logcat", "-b", "events", "-d", "-s", "am_anr:I", "am_crash:I")
    require(pkg + "," not in logs, "Android reported a crash or ANR")
    print("NEBULA_RELEASE_OK")


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("Disposable CI runner only")
    evidence.mkdir(exist_ok=True)
    {"prepare": prepare, "device": device}[sys.argv[1]]()
