"""Pin JSch's Java 8 classes and keep every license with the APK."""
from pathlib import Path
import hashlib
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

version = "2.28.10"
digest = "df69bf8c042e9335fdd11542eab6f27413105f4b9789c56f0ffaf5c72a2abc38"
folder = Path(__file__).resolve().parent.parent / "build" / "downloads"
folder.mkdir(parents=True, exist_ok=True)
src = folder / f"jsch-{version}.jar"
if not src.exists() or hashlib.sha256(src.read_bytes()).hexdigest() != digest:
    url = f"https://repo.maven.apache.org/maven2/com/github/mwiede/jsch/{version}/{src.name}"
    subprocess.run(["curl", "--retry", "3", "--max-time", "120", "-fsS", url, "-o", src], check=True)
if hashlib.sha256(src.read_bytes()).hexdigest() != digest:
    raise SystemExit("Invalid JSch download")
# Android does not implement the alternative Java 9-24 multi-release classes.
with ZipFile(src) as jar, ZipFile(folder / "ssh-android.jar", "w", ZIP_DEFLATED) as output:
    for name in sorted(jar.namelist()):
        if name.startswith("com/") and name.endswith(".class"):
            output.writestr(name, jar.read(name))
    notices = f"JSch {version}\nhttps://github.com/mwiede/jsch\n"
    for name in sorted(jar.namelist()):
        if name.startswith("META-INF/LICENSE"):
            notices += "\n" + name + "\n" + jar.read(name).decode() + "\n"
    (folder.parents[1] / "app/src/main/assets/ssh-notices.txt").write_text(notices)
