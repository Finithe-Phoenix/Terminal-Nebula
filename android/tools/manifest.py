"""Embed verified tool digests in both Rust clients before Gradle signs the APK."""
import hashlib
from pathlib import Path
import sys

lib = Path(sys.argv[1])
files = [p for p in sorted(lib.glob("*.so")) if p.name not in ("libneb_core.so", "libneb_cli.so")]
assert {"libneb_git.so", "libneb_python.so", "libpython3.14.so", "libsqlite3_python.so",
        "libnebpy_zlib.so"} <= {p.name for p in files}
for path in files:
    assert path.is_file() and not path.is_symlink()
    print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name)
