"""Offline tests of Nebula APK metadata checks. No device, keys or APK required."""
from pathlib import Path
from runpy import run_path

tools = run_path(str(Path(__file__).resolve().parents[1] / "android/tools/check-update.py"))
parse, compare = tools["parse"], tools["compare"]
metadata = """package: name='dev.nebula.terminal.debug' versionCode='13' versionName='0.4.4-backup'
sdkVersion:'29'
application-debuggable
native-code: 'arm64-v8a' 'x86_64'
"""
signer = "Signer #1 certificate SHA-256 digest: " + "a" * 64
base = parse(metadata, signer)
new = parse(metadata.replace("'13'", "'23'"), signer)
assert compare(base, new)["same_signer"]
assert base["debug"] and base["abis"] == ["arm64-v8a", "x86_64"]


def reject(f, *args):
    try:
        f(*args)
    except ValueError:
        return
    raise AssertionError("Unexpectedly accepted update")


for change in [dict(package="dev.nebula.terminal"), dict(certificate_sha256="b" * 64), dict(debug=False),
               dict(min_sdk=30), dict(abis=["x86_64"]), dict(version_code=13), dict(version_code=12)]:
    reject(compare, base, dict(new, **change))
reject(parse, metadata, signer + "\n" + signer.replace("#1", "#2"))
reject(parse, metadata, "")
reject(parse, metadata.replace("nebula", "unknown"), signer)
reject(parse, metadata.replace("native-code", "bad"), signer)
print("Update OK: identity, one signer, version, architecture, SDK and debug mode")
