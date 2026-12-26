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
