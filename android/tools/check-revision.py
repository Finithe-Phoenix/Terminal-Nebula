"""Compare the Git identifier packaged in Nebula with an independent full revision."""
import argparse
from pathlib import Path
import re
import sys
from zipfile import BadZipFile, ZipFile

ASSET = "assets/nebula-revision.txt"
FIRST_CODE = 40


def revision(apk, expected=None):
    try:
        with ZipFile(apk) as archive:
            matches = [info for info in archive.infolist() if info.filename == ASSET]
            if len(matches) != 1 or matches[0].file_size != 41:
                raise ValueError("Falta una revisión única de la APK")
            data = archive.read(matches[0])
    except (BadZipFile, RuntimeError, EOFError) as exc:
        raise ValueError("No se pudo leer la revisión de la APK") from exc
    if not re.fullmatch(rb"[0-9a-f]{40}\n", data):
        raise ValueError("Revisión de APK no válida")
    commit = data[:-1].decode("ascii")
    if expected is not None and expected != commit:
        raise ValueError("La revisión de la APK difiere de la esperada")
    return commit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--commit", help="Revisión completa de Git, aprobada por el equipo")
    args = parser.parse_args()
    try:
        print(revision(args.apk, args.commit))
    except (OSError, ValueError) as exc:
        sys.exit(f"No se verificó la revisión. {exc}")
