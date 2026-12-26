"""Bundle license texts shipped with locked Rust packages in the debug APK."""
import json
from pathlib import Path
import subprocess

metadata = json.loads(subprocess.check_output([
    "cargo", "metadata", "--locked", "--features", "backup", "--filter-platform", "aarch64-linux-android",
    "--format-version", "1",
]))
dest = Path("android/app/src/main/assets/rust-notices.txt")
dest.parent.mkdir(exist_ok=True)
with dest.open("w", encoding="utf-8") as out:
    for package in metadata["packages"]:
        if package["id"] == metadata["resolve"]["root"]:
            continue
        print(package["name"], package["version"], package["license"], file=out)
        print(package["repository"], file=out)
        for path in sorted(Path(package["manifest_path"]).parent.glob("LICENSE*")):
            if path.is_file():
                print(path.read_text(encoding="utf-8"), file=out)
        print(file=out)
