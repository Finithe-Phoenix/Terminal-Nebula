"""Compare two unsigned release builds and verify an externally signed copy. No private keys."""
import argparse
import filecmp
import hashlib
import json
import os
from pathlib import Path
import re
from runpy import run_path
import subprocess
import sys
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

update = run_path(str(Path(__file__).with_name("check-update.py")))
stamp = run_path(str(Path(__file__).with_name("check-revision.py")))
PACKAGE = "dev.nebula.terminal"
PILOT = PACKAGE + ".pilot"
ANDROID = "{http://schemas.android.com/apk/res/android}"
PERMISSIONS = {"android.permission." + name for name in (
    "INTERNET", "FOREGROUND_SERVICE", "FOREGROUND_SERVICE_SPECIAL_USE", "POST_NOTIFICATIONS")}
COMPONENTS = {
    ("activity", "MainActivity"): "true",
    ("activity", "BackupActivity"): "false",
    ("activity", "FilesActivity"): "false",
    ("activity", "DiagnosticActivity"): "false",
    ("service", "SessionService"): "false",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(xml, package=PACKAGE):
    require(package in (PACKAGE, PILOT), "Canal desconocido")
    root = ET.fromstring(xml)
    require(root.tag == "manifest" and root.get("package") == package, "Paquete inesperado")
    require(ANDROID + "sharedUserId" not in root.attrib, "UID compartido")
    require(len(root.findall("application")) == 1 and not root.findall("instrumentation"),
            "Aplicación ambigua o con instrumentación")
    app = root.find("application")
    if package == PILOT:
        require(app.get(ANDROID + "label") == "Nebula Piloto", "Etiqueta de piloto incorrecta")
        require(app.get(ANDROID + "name") == PACKAGE + ".NebulaApplication", "Aplicación de piloto incorrecta")
    require(app.get(ANDROID + "allowBackup") == "false", "Copia automática habilitada")
    for key in ("debuggable", "testOnly", "usesCleartextTraffic"):
        require(app.get(ANDROID + key, "false") == "false", "Atributo no admitido " + key)
    require(app.find("profileable") is None, "Medición externa habilitada")
    require(app.get(ANDROID + "name") in (".NebulaApplication", PACKAGE + ".NebulaApplication"),
            "Aplicación de pruebas o desconocida")
    permissions = [p.get(ANDROID + "name") for p in root if p.tag.startswith("uses-permission")]
    require(len(permissions) == len(PERMISSIONS) and set(permissions) == PERMISSIONS, "Permisos inesperados")
    seen = set()
    for item in app:
        if item.tag not in {"activity", "service", "provider", "receiver", "activity-alias"}:
            continue
        name = item.get(ANDROID + "name", "")
        if name.startswith("."):
            name = package + name
        require(name.startswith(PACKAGE + "."), "Componente externo")
        key = (item.tag, name.removeprefix(PACKAGE + "."))
        require(key in COMPONENTS and key not in seen and item.get(ANDROID + "exported") == COMPONENTS[key],
                "Componente inesperado o exposición incorrecta")
        seen.add(key)
    require(seen == set(COMPONENTS), "Faltan componentes")
    return sorted(permissions)


def identical(first, second):
    require(not first.samefile(second), "Se requieren dos compilaciones independientes")
    require(filecmp.cmp(first, second, shallow=False), "Las dos compilaciones difieren")
    return digest(first)


def same_payload(unsigned, signed):
    # v2/v3 signing changes the APK signing block, not the ZIP entry contents.
    with ZipFile(unsigned) as a, ZipFile(signed) as b:
        names = a.namelist()
        require(len(names) == len(set(names)) and names == b.namelist(), "Entradas distintas o repetidas")
        require("AndroidManifest.xml" in names and "classes.dex" in names, "APK incompleta")
        for name in names:
            left, right = a.getinfo(name), b.getinfo(name)
            require(left.file_size == right.file_size and left.compress_type == right.compress_type
                    and a.read(left) == b.read(right), "Contenido modificado al firmar")
        return len(names)


def compatibility(meta, package):
    require(package in (PACKAGE, PILOT) and meta["package"] == package and not meta["debug"],
            "Canal o depuración incorrectos")
    require(meta["abis"] == ["arm64-v8a", "x86_64"] and meta["min_sdk"] == 29, "Cambio de compatibilidad")


def validate(meta, certificate, package=PACKAGE):
    require(re.fullmatch("[0-9a-f]{64}", certificate) is not None
            and meta["certificate_sha256"] == certificate, "Certificado distinto al esperado")
    compatibility(meta, package)


def audit(path, sdk, package):
    tools = sdk / "build-tools/35.0.0"
    subprocess.run([tools / "zipalign", "-c", "-P", "16", "4", path.resolve()], check=True, timeout=60)
    analyzer = sdk / "cmdline-tools/latest/bin/apkanalyzer"
    if not analyzer.is_file():
        analyzer = next((sdk / "cmdline-tools").glob("*/bin/apkanalyzer"), analyzer)
    xml = subprocess.check_output([analyzer, "manifest", "print", path.resolve()], timeout=90)
    return manifest(xml, package)


def verify(unsigned, signed, expected, certificate, sdk, package=PACKAGE):
    require(digest(unsigned) == expected, "SHA-256 distinto de la compilación verificada")
    tools = sdk / "build-tools/35.0.0"
    meta = update["inspect"](signed, tools)
    validate(meta, certificate, package)
    if meta["version_code"] >= stamp["FIRST_CODE"]:
        meta["revision"] = stamp["revision"](signed)
    return dict(**meta, unsigned_sha256=expected, permissions=audit(signed, sdk, package),
                unchanged_entries=same_payload(unsigned, signed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unsigned", type=Path)
    parser.add_argument("signed", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--certificate", required=True, help="SHA-256 del certificado público en minúsculas")
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    parser.add_argument("--sdk", type=Path, default=sdk, required=not sdk)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.unsigned, args.signed, args.sha256, args.certificate, args.sdk), indent=2))
    except (OSError, ValueError, ET.ParseError, BadZipFile, subprocess.SubprocessError) as error:
        sys.exit(f"No se verificó la entrega. {error}")
