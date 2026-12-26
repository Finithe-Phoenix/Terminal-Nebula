"""Offline release checks with synthetic package metadata and inert ZIP fixtures."""
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
checks = run_path(str(root / "android/tools/check-release.py"))
manifest, validate = checks["manifest"], checks["validate"]
identical, payload = checks["identical"], checks["same_payload"]


def reject(f, *args):
    try:
        f(*args)
    except ValueError:
        return
    raise AssertionError("Se aceptó una entrega incompatible")


raw = (root / "android/app/src/main/AndroidManifest.xml").read_text().replace(
    "<manifest ", '<manifest package="dev.nebula.terminal" ')
assert len(manifest(raw)) == 4
for old, new in [
    ("dev.nebula.terminal", "dev.nebula.terminal.debug"),
    (".NebulaApplication", ".BenchmarkApplication"),
    ('allowBackup="false"', 'allowBackup="true"'),
    ("<application", '<application android:debuggable="true"'),
    ("<application", '<application android:testOnly="true"'),
    ("</application>", '<provider android:name=".Extra"/></application>'),
    ("</application>", '<profileable android:shell="true"/></application>'),
    ('exported="false"', 'exported="true"'),
    ("android.permission.INTERNET", "android.permission.READ_CONTACTS"),
    ("</manifest>", "<instrumentation/></manifest>"),
]:
    reject(manifest, raw.replace(old, new, 1))
meta = dict(certificate_sha256="a"*64, package="dev.nebula.terminal", debug=False,
            abis=["arm64-v8a", "x86_64"], min_sdk=29)
validate(meta, "a"*64)
reject(validate, meta, "b"*64)
reject(validate, dict(meta, debug=True), "a"*64)
reject(validate, dict(meta, abis=["x86_64"]), "a"*64)
with TemporaryDirectory() as folder:
    a, b = (Path(folder) / name for name in ("one.apk", "two.apk"))
    with ZipFile(a, "w") as z:
        z.writestr("AndroidManifest.xml", b"example")
        z.writestr("classes.dex", b"example")
    b.write_bytes(a.read_bytes())
    assert identical(a, b) == checks["digest"](a)
    assert payload(a, b) == 2
    reject(identical, a, a)
    with ZipFile(b, "w") as z:
        z.writestr("AndroidManifest.xml", b"example")
        z.writestr("classes.dex", b"changed")
    reject(identical, a, b)
    reject(payload, a, b)
    with ZipFile(b, "a") as z:
        z.writestr("extra.dex", b"changed")
    reject(payload, a, b)
print("Release checks OK: identity, permissions, private components, certificate, duplicate build and payload")

# Only the explicitly selected channel may pass. Kotlin class names keep their namespace.
from types import SimpleNamespace
from unittest.mock import patch
import os
import shutil
import subprocess

pilot = checks["PILOT"]
pilot_xml = raw.replace('package="dev.nebula.terminal"', f'package="{pilot}"').replace(
    'android:label="Nebula"', 'android:label="Nebula Piloto"').replace('android:name=".', 'android:name="dev.nebula.terminal.')
assert manifest(pilot_xml, pilot) == manifest(raw)
reject(manifest, pilot_xml)
reject(manifest, raw, pilot)
reject(manifest, pilot_xml.replace("Nebula Piloto", "Nebula"), pilot)
reject(manifest, pilot_xml.replace("terminal.MainActivity", "terminal.pilot.MainActivity"), pilot)
reject(validate, dict(meta, package=pilot), "a"*64)
reject(validate, meta, "a"*64, pilot)
cli = run_path(str(root / "android/tools/sign-pilot.py"))
prepare = cli["prepare"]
badging = f"""package: name='{pilot}' versionCode='28' versionName='test'
sdkVersion:'29'
native-code: 'arm64-v8a' 'x86_64'
"""
signer = "Signer #1 certificate SHA-256 digest: " + "a"*64
with TemporaryDirectory() as folder:
    home = Path(folder)
    a, b, old, target = [home / name for name in ("a", "b", "old", "new.apk")]
    with ZipFile(a, "w") as z:
        z.writestr("AndroidManifest.xml", b"pilot")
        z.writestr("classes.dex", b"test")
    b.write_bytes(a.read_bytes())
    old.write_bytes(b"prior")
    args = SimpleNamespace(first=a, second=b, sdk=home, sha256=checks["digest"](a), output=None,
                           keystore=old, alias="fixture", certificate="a"*64, previous=None, preflight=True)
    before = set(home.iterdir())

    def fake_output(command, **kwargs):
        if Path(command[0]).name == "apksigner":
            return signer
        if Path(command[0]).name == "apkanalyzer":
            return pilot_xml
        assert Path(command[0]).name == "aapt"
        return badging.replace("'28'", "'13'") if command[-1] == str(old) else badging

    def fake_run(command, **kwargs):
        if Path(command[0]).name == "apksigner":
            assert "--ks-pass" not in command and "--key-pass" not in command
            shutil.copyfile(command[-1], command[-2])
        else:
            assert Path(command[0]).name == "zipalign"

    with patch.object(subprocess, "check_output", fake_output), patch.object(subprocess, "run", fake_run):
        assert prepare(args)["status"] == "preflight"
        args.previous = old
        assert prepare(args)["baseline"]["version_code"] == 13
        args.output, args.preflight = target, False
        args.second = a
        reject(prepare, args)
        args.second = b
        args.sha256 = "0"*64
        reject(prepare, args)
        args.sha256 = checks["digest"](a)
        args.certificate = "b"*64
        reject(prepare, args)
        args.previous = None
        reject(prepare, args)
        args.certificate = "a"*64
        assert set(home.iterdir()) == before
        target.symlink_to(home / "missing")
        reject(prepare, args)
        target.unlink()
        with patch.object(os, "link", side_effect=FileExistsError):
            try:
                prepare(args)
            except FileExistsError:
                pass
            else:
                raise AssertionError("Collision ignored")
        assert set(home.iterdir()) == before
        assert prepare(args)["status"] == "signed"
        assert target.read_bytes() == a.read_bytes() and target.stat().st_mode & 0o777 == 0o600
        reject(prepare, args)
print("Pilot checks OK: isolated package, initial install, upgrade, wrong signer, digest and no overwrite")
