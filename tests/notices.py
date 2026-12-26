"""Ensure license coverage isn't inferred from package names alone."""
from pathlib import Path
import runpy
import tempfile
from zipfile import ZipFile

notices = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/notices.py"))
packages = notices["dependencies"]()
render = notices["render"]
data = render(packages)
for token in (b"curve25519-dalek-derive 0.1.1", b"Copyright (c) 2017-2023 Geoffroy Couprie",
              b"COPYRIGHT-RUST.txt", b"tectonic_cfg_support is licensed", b"Shared license",
              b"Copyright (c) 2016 Jesse Luehrs"):
    assert token in data
for crate in packages:
    assert f"{crate['name']} {crate['version']} {crate['license']}\n".encode() in data
assert str(Path.home()).encode() not in data


def reject(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("accepted incomplete notice")


with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    missing = dict(name="new-crate", version="0.1.0", license="MIT",
                   repository=None, manifest_path=str(directory / "Cargo.toml"))
    reject(render, packages + [missing])
    reject(render, packages + [dict(missing, name="age", version="0.13.1", license="MIT OR Apache-2.0")])
    reject(render, packages + [packages[0]])
    reject(render, [dict(p, license="MIT") if p["name"] == "age" else p for p in packages])
    bad = directory / "wrong"
    bad.write_bytes(data)
    reject(notices["pinned"], bad, "0" * 64)
    for raw in [None, data[:-1], data]:
        apk = directory / "fixture.apk"
        with ZipFile(apk, "w") as z:
            if raw is not None:
                z.writestr(notices["ASSET"], raw)
        if raw == data:
            notices["verify"](apk, data)
        else:
            reject(notices["verify"], apk, data)
print(f"Notices OK · {len(packages)} Android dependencies, both ABIs, missing and truncated files rejected")
