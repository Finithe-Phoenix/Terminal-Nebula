"""Assemble a read-only CPython runtime from verified PSF Android packages."""
from pathlib import Path
import shutil
import subprocess
import sys

work, dest, assets, cc = map(Path, sys.argv[1:])
lib = work / "prefix/lib"
std = lib / "python3.14"
shutil.copyfile(std / "LICENSE.txt", assets / "tool-sources/Python-LICENSE.txt")
for src in std.rglob("*.py"):
    relative = src.relative_to(std)
    if set(relative.parts) & {"test", "tests", "tkinter", "idlelib", "turtledemo",
                              "ensurepip", "venv", "site-packages", "__pycache__"}:
        continue
    target = assets / "py314" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)

for soname in ("libpython3.14.so", "libsqlite3_python.so"):
    shutil.copyfile(lib / soname, dest / soname)
# Exclude test, GUI, external crypto, FFI and optional compression libraries.
modules = """_asyncio _bisect _blake2 _codecs_cn _codecs_hk _codecs_iso2022
_codecs_jp _codecs_kr _codecs_tw _csv _decimal _elementtree _heapq
_interpchannels _interpqueues _interpreters _json _lsprof _md5 _multibytecodec
_pickle _posixsubprocess _queue _random _sha1 _sha2 _sha3 _socket _sqlite3
_statistics _struct _zoneinfo array binascii cmath fcntl math mmap pyexpat
resource select syslog termios unicodedata zlib""".split()
with (work / "modules.h").open("w") as header:
    for name in modules:
        binary, = (std / "lib-dynload").glob(f"{name}.*.so")
        shutil.copyfile(binary, dest / f"libnebpy_{name}.so")
        print(f"MODULE({name})", file=header)
subprocess.run([cc, "-std=c11", "-O2", "-fPIE", "-pie", "-Wall", "-Werror",
                "-Wl,-z,max-page-size=16384", "-Wl,-rpath,$ORIGIN",
                "-I", work, "-I", work / "prefix/include/python3.14",
                Path(__file__).with_name("launcher.c"), "-L", dest,
                "-lpython3.14", "-ldl", "-o", dest / "libneb_python.so"], check=True)
