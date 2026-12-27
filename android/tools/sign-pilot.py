"""Comprobar o firmar localmente dos compilaciones de Nebula Piloto."""
import argparse
import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import BadZipFile

release = run_path(str(Path(__file__).with_name("check-release.py")))
update, require, pilot = release["update"], release["require"], release["PILOT"]


def inspect_inputs(args, staged):
    # Freeze the reviewed bytes in a private directory before invoking SDK tools.
    require(not args.first.samefile(args.second), "Se necesitan dos archivos distintos")
    shutil.copyfile(args.first, staged)
    require(release["identical"](staged, args.second) == args.sha256, "SHA-256 sin aprobar")
    tools = args.sdk / "build-tools/35.0.0"
    raw = subprocess.check_output([tools / "aapt", "dump", "badging", staged], text=True, timeout=60)
    candidate = update["parse_package"](raw)
    release["compatibility"](candidate, pilot)
    if candidate["version_code"] >= release["stamp"]["FIRST_CODE"]:
        candidate["revision"] = release["stamp"]["revision"](staged)
    permissions = release["audit"](staged, args.sdk, pilot)
    result = dict(candidate=candidate, unsigned_sha256=args.sha256, permissions=permissions)
    if args.previous:
        previous = update["inspect"](args.previous, tools)
        release["validate"](previous, args.certificate, pilot)
        # The actual certificate is checked again after signing.
        update["compare"](previous, dict(**candidate, certificate_sha256=args.certificate))
        result["baseline"] = previous
    return result


def prepare(args):
    if args.output:
        require(args.output.suffix == ".apk" and not os.path.lexists(args.output),
                "Usa un destino .apk nuevo")
        require(args.keystore.is_file(), "Almacén no disponible")
    with TemporaryDirectory(dir=args.output.parent if args.output else None) as folder:
        unsigned, signed = (Path(folder).resolve() / name for name in ("input.apk", "signed.apk"))
        result = inspect_inputs(args, unsigned)
        if args.preflight:
            return dict(**result, status="preflight")
        # apksigner reads passwords directly. Never receive them as CLI options.
        signer = args.sdk / "build-tools/35.0.0/apksigner"
        subprocess.run([signer, "sign", "--ks", args.keystore.resolve(), "--ks-key-alias", args.alias,
                        "--v1-signing-enabled", "false", "--v4-signing-enabled", "false",
                        "--out", signed, unsigned], stdout=sys.stderr, check=True, timeout=300)
        new = release["verify"](unsigned, signed, args.sha256, args.certificate, args.sdk, pilot)
        if args.previous:
            update["compare"](result["baseline"], new)
        result.update(candidate=new, status="signed")
        # Same filesystem, atomic creation, never replace an existing file or symlink.
        signed.chmod(0o600)
        os.link(signed, args.output)
        return result


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--sha256", required=True, help="SHA-256 aprobado de la APK sin firmar")
    parser.add_argument("--certificate", help="SHA-256 del certificado público aprobado")
    previous = parser.add_mutually_exclusive_group(required=True)
    previous.add_argument("--initial", action="store_true", help="Primera instalación del canal")
    previous.add_argument("--previous", type=Path, help="APK firmada de la instalación anterior")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true", help="Solo comprobar sin firmar")
    mode.add_argument("--output", type=Path)
    parser.add_argument("--keystore", type=Path)
    parser.add_argument("--alias")
    sdk = os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT")
    parser.add_argument("--sdk", type=Path, default=sdk, required=not sdk)
    args = parser.parse_args()
    if args.output and not (args.keystore and args.alias):
        parser.error("Indica --keystore y --alias para firmar")
    if args.preflight and (args.keystore or args.alias):
        parser.error("La comprobación se hace sin almacén ni alias")
    if args.certificate or args.output or args.previous:
        if not re.fullmatch("[0-9a-f]{64}", args.certificate or ""):
            parser.error("Se requiere --certificate en hexadecimal minúsculo")
    return args


if __name__ == "__main__":
    try:
        print(json.dumps(prepare(arguments()), indent=2))
    except (ValueError, ET.ParseError, BadZipFile) as error:
        sys.exit(f"Piloto rechazado. {error}")
    except (OSError, subprocess.SubprocessError):
        sys.exit("No se pudo preparar el piloto. Revisa las rutas, el SDK, el almacén y la firma")
