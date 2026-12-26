"""Offline compatibility check for two standalone Nebula APKs. Never invoke ADB."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def parse_package(badging):
    def field(pattern, text=badging):
        values = re.findall(pattern, text, re.M)
        if len(values) != 1:
            raise ValueError("Metadatos ambiguos o ausentes en la APK")
        return values[0]

    package, code, name = field(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'")
    if package not in {"dev.nebula.terminal", "dev.nebula.terminal.pilot",
                       "dev.nebula.terminal.debug", "dev.nebula.terminal.benchmark"}:
        raise ValueError("Se esperaba una APK de Nebula")
    abis = sorted(set(re.findall(r"'([^']+)'", field(r"^native-code:\s*(.+)$"))))
    if not abis:
        raise ValueError("Sin arquitecturas nativas")
    return dict(package=package, version_code=int(code), version_name=name,
                min_sdk=int(field(r"^sdkVersion:'(\d+)'")), abis=abis, debug="application-debuggable" in badging.splitlines())


def parse(badging, certificates):
    signers = re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]{64})$", certificates, re.M)
    if len(signers) != 1:
        raise ValueError("Se esperaba un único firmante")
    return dict(**parse_package(badging), certificate_sha256=signers[0].lower())


def inspect(path, tools):
    def run(tool, *args):
        binary = str(tools / tool) if tools else tool
        return subprocess.check_output([binary, *args, str(path.resolve())], text=True, timeout=120)

    cert = run("apksigner", "verify", "--print-certs")
    data = parse(run("aapt", "dump", "badging"), cert)
    data["apk_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return data


def compare(old, new):
    if old["package"] != new["package"] or old["debug"] != new["debug"]:
        raise ValueError("Paquete o modo de depuración diferente")
    if old["certificate_sha256"] != new["certificate_sha256"]:
        raise ValueError("Firmante distinto. Esta comprobación solo admite el mismo certificado")
    if new["version_code"] <= old["version_code"]:
        raise ValueError("Se esperaba un código de versión superior")
    if new["min_sdk"] > old["min_sdk"] or not set(old["abis"]).issubset(new["abis"]):
        raise ValueError("La nueva APK reduce la compatibilidad de dispositivos")
    return {"baseline": old, "candidate": new, "same_signer": True}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("baseline", type=Path)
    cli.add_argument("candidate", type=Path)
    sdk = os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT")
    cli.add_argument("--build-tools", type=Path, default=Path(sdk) / "build-tools/35.0.0" if sdk else None)
    args = cli.parse_args()
    try:
        print(json.dumps(compare(inspect(args.baseline, args.build_tools),
                                 inspect(args.candidate, args.build_tools)), indent=2))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"No se confirmó la compatibilidad. {error}", file=sys.stderr)
        sys.exit(1)
