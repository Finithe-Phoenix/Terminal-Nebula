"""Exercise both versions of the backup JNI interface with synthetic data on Linux."""
from pathlib import Path
import json
import secrets
import subprocess
import sys
import tempfile

settings = dict(palette="GREEN", size=16, spacing=120, noto=False, immersive=False,
                keys=["ESC"], hosts=[])
secret = secrets.token_hex(32).encode()


def run(lib, home, action, doc=None, **options):
    fd = doc.fileno() if doc else -1
    request = json.dumps(dict(action=action, **options))
    cmd = ["java", "-Xcheck:jni", f"-Djava.library.path={lib}", "-cp", str(classes),
           "dev.nebula.terminal.NativeBridge", str(home), request, str(fd)]
    result = subprocess.run(cmd, input=secret, check=True, capture_output=True, timeout=45,
                            pass_fds=(fd,) if doc else ())
    return json.loads(result.stdout)


def exchange(writer, reader, root):
    src, dst, blob = root / "src", root / "dst", root / "test.age"
    src.mkdir()
    dst.mkdir()
    (src / "vacío").mkdir()
    (src / ".env").write_text("excluded")
    lengths = [0, 1, 65535, 65536, 65537, 1000003]
    for size in lengths:
        (src / f"café-{size}.txt").write_bytes(bytes(n % 251 for n in range(size)))
    summary = run(writer, src, "scan", settings=settings)
    assert summary["files"] == len(lengths) and summary["bytes"] == sum(lengths)
    assert summary["omitted"] == 1 and summary["settings"] == settings
    assert run(reader, src, "scan", settings=settings) == summary
    with blob.open("xb") as out:
        assert run(writer, src, "seal", out, reviewed=summary["reviewed"], settings=settings) == summary
    with blob.open("rb") as inp:
        assert run(reader, dst, "preview", inp) == summary
        assert not list(dst.iterdir())
    with blob.open("rb") as inp:
        result = run(reader, dst, "restore", inp, name="Equipo", reviewed=summary["reviewed"])
    assert result == dict(directory="Copia-Equipo", name="Equipo")
    recovered = dst / result["directory"]
    assert (recovered / "vacío").is_dir() and not (recovered / ".env").exists()
    for size in lengths:
        name = f"café-{size}.txt"
        assert (src / name).read_bytes() == (recovered / name).read_bytes()
    print(writer.name, "->", reader.name, "OK", summary["files"], "files", summary["bytes"],
          "bytes", summary["reviewed"])


with tempfile.TemporaryDirectory() as tmp:
    classes = Path(tmp)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-d", classes,
                    Path(__file__).with_name("NativeBridge.java")], check=True)
    old, new = (Path(arg).resolve() for arg in sys.argv[1:])
    for pair in [(old, new), (new, old)]:
        with tempfile.TemporaryDirectory() as home:
            exchange(*pair, Path(home))
