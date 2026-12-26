"""Build the union of Cargo's Android dependency notices and verify packaged copies."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ASSET = "assets/rust-notices.txt"
DEST = HERE / "app/src/main" / ASSET
# These crates declare Apache-2.0 as an option but ship no full LICENSE file.
# Pin the exceptions so an update requires reviewing the new package.
SHARED = {
    ("age", "0.13.0"), ("age-core", "0.13.0"), ("cesu8", "1.1.0"),
    ("fluent-langneg", "0.13.1"), ("intl_pluralrules", "7.0.2"),
    ("io_tee", "0.1.1"), ("jni-sys-macros", "0.4.1"),
}
COOKIE = ("cookie-factory", "0.3.3")


def dependencies():
    packages = {}
    for abi in ["aarch64", "x86_64"]:
        metadata = json.loads(subprocess.check_output([
            "cargo", "metadata", "--locked", "--features", "backup,apk-tools",
            "--filter-platform", f"{abi}-linux-android", "--format-version", "1",
        ], cwd=HERE.parent))
        for package in metadata["packages"]:
            if package["id"] != metadata["resolve"]["root"]:
                packages[package["id"]] = package
    return sorted(packages.values(), key=lambda p: (p["name"], p["version"], p["id"]))


def pinned(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected license bytes in {path.name}")
    return data.decode()


def render(packages):
    directories = {(p["name"], p["version"]): Path(p["manifest_path"]).parent for p in packages}
    if len(directories) != len(packages):
        raise ValueError("Review duplicate Rust package versions from different sources")
    apache = pinned(directories["jni-sys", "0.4.1"] / "LICENSE-APACHE",
                    "c6596eb7be8581c18be736c846fb9173b69eccf6ef94c5135893ec56bd92ba08")
    lines = ["Nebula · Cargo dependencies for Android (including build tools)", ""]
    for p in packages:
        key = p["name"], p["version"]
        license_id = p["license"]
        if not license_id:
            raise ValueError(f"Review license for {key}")
        lines.extend([f"{key[0]} {key[1]} {license_id}", p["repository"] or ""])
        files = sorted(path for path in directories[key].iterdir() if path.is_file()
                       and path.name.upper().startswith(("LICENSE", "NOTICE", "COPYRIGHT", "COPYING")))
        if key == COOKIE and license_id == "MIT":
            lines.extend(["https://github.com/rust-bakery/cookie-factory/blob/"
                          "d36b805dbd7dd65f2df947235c5bcc573afe2c76/LICENSES/MIT.txt",
                          pinned(HERE / "licenses/cookie-factory-0.3.3-MIT.txt",
                                 "d09216dc1ea5f273997667935a8d6514d80f00b89fb6954ecc3a43e0a6e360de")])
        elif key in SHARED and license_id in ("MIT OR Apache-2.0", "Apache-2.0/MIT", "Apache-2.0 OR MIT"):
            lines.append("Apache-2.0 · see the shared license text at the end of this file.")
        elif not any(f.name.upper().startswith("LICENSE") and f.stat().st_size for f in files):
            raise ValueError(f"Review missing license text for {key}")
        for path in files:
            lines.extend([path.name, path.read_text(encoding="utf-8")])
        lines.append("")
    lines.extend(["Shared license · Apache-2.0", apache])
    return "\n".join(lines).encode()


def verify(apk, expected):
    with ZipFile(apk) as archive:
        if archive.namelist().count(ASSET) != 1 or archive.read(ASSET) != expected:
            raise ValueError(f"Rust notices mismatch in {apk}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", nargs="+", type=Path, metavar="APK")
    args = cli.parse_args()
    crates = dependencies()
    data = render(crates)
    if args.verify:
        for apk in args.verify:
            verify(apk, data)
    else:
        DEST.parent.mkdir(parents=True, exist_ok=True)
        DEST.write_bytes(data)
    print(f"Rust notices · {len(crates)} dependencies · SHA256 {sha256(data).hexdigest()}")
