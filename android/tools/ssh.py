"""Pin JSch's Java 8 classes and keep every license with the APK."""
from pathlib import Path
import hashlib
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

version = "2.28.10"
digest = "df69bf8c042e9335fdd11542eab6f27413105f4b9789c56f0ffaf5c72a2abc38"
folder = Path(__file__).resolve().parent.parent / "build" / "downloads"
folder.mkdir(parents=True, exist_ok=True)
src = folder / f"jsch-{version}.jar"
if not src.exists() or hashlib.sha256(src.read_bytes()).hexdigest() != digest:
    # Google's Maven Central mirror serves the same signed-off input.
    # Only transport errors permit fallback. Never accept different bytes.
    with TemporaryDirectory(dir=folder) as tmp:
        part = Path(tmp) / src.name
        for base in ("https://repo.maven.apache.org/maven2",
                     "https://maven-central.storage-download.googleapis.com/maven2"):
            url = f"{base}/com/github/mwiede/jsch/{version}/{src.name}"
            result = subprocess.run(["curl", "--retry", "2", "--max-time", "120", "-fsS", url, "-o", part])
            if result.returncode:
                continue
            if hashlib.sha256(part.read_bytes()).hexdigest() != digest:
                raise SystemExit("Invalid JSch download")
            part.replace(src)
            break
        else:
            raise SystemExit("Unable to download JSch from Maven Central")
# Android does not implement the alternative Java 9-24 multi-release classes.
with ZipFile(src) as jar, ZipFile(folder / "ssh-android.jar", "w", ZIP_DEFLATED) as output:
    for name in sorted(jar.namelist()):
        if name.startswith("com/") and name.endswith(".class"):
            output.writestr(ZipInfo(name), jar.read(name), compress_type=ZIP_DEFLATED)
    notices = f"JSch {version}\nhttps://github.com/mwiede/jsch\n"
    for name in sorted(jar.namelist()):
        if name.startswith("META-INF/LICENSE"):
            notices += "\n" + name + "\n" + jar.read(name).decode() + "\n"
    (folder.parents[1] / "app/src/main/assets/ssh-notices.txt").write_text(notices)
