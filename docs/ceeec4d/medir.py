"""Mide la interfaz de las dos APK de ensayo en un Android ARM64 dedicado."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from revisar import BENCH, TEST, COMMIT, check_files, inspect_latency

PACKAGE = "dev.nebula.terminal.benchmark"
COMPANION = PACKAGE + ".test"
PROBE = COMPANION + "/dev.nebula.terminal.InputProbe"
COMMAND = ("am", "instrument", "-w", "-e", "performance", "true", PROBE)


class TestError(ValueError):
    """Only trusted, fixed messages from local preflight checks."""


def require(ok, message):
    if not ok:
        raise TestError(message)


def adb(*args, allow_missing=False):
    call = subprocess.run(["adb", *args], capture_output=True, timeout=240 if "instrument" in args else 25)
    if allow_missing and call.returncode == 1 and not call.stdout.strip() and not call.stderr.strip():
        return ""
    require(call.returncode == 0 and len(call.stdout)<262144,
            "ADB no pudo completar la operación. Comprueba la conexión y la autorización USB.")
    return call.stdout.decode("utf-8").strip()


def target():
    rows = [line for line in adb("devices", "-l").splitlines()
            if line.strip() and not line.startswith("List of devices attached")]
    require(len(rows)==1, "Conecta un solo equipo de pruebas.")
    match=re.fullmatch(r"\S+\s+device\s+.*\btransport_id:([1-9][0-9]*)\s*", rows[0])
    require(match, "Autoriza la conexión en Android y usa ADB actualizado.")
    number=match[1]
    return lambda *args,**opt: adb("-t",number,"shell",*args,**opt)


def preflight(shell, idle=True):
    def prop(key):
        return shell("getprop", key)
    require(prop("ro.product.cpu.abi")=="arm64-v8a", "Esta serie requiere Android ARM64.")
    require(prop("ro.kernel.qemu")!="1" and prop("ro.boot.qemu")!="1" and
            prop("ro.hardware") not in {"ranchu","goldfish","cuttlefish"} and
            not prop("ro.product.model").lower().startswith("sdk_"), "Se detectó un emulador.")
    api=int(prop("ro.build.version.sdk"))
    require(api>=31, "La medición de plazos de cuadros requiere Android 12 o posterior.")
    for package, expected in [(PACKAGE,BENCH),(COMPANION,TEST)]:
        path=shell("pm","path",package)
        require(re.fullmatch(r"package:/data/app/[A-Za-z0-9_~+=./-]+/base\.apk",path)
                and ".." not in path, "Falta una de las dos APK de ensayo o el formato es incompatible.")
        fields=shell("sha256sum",path[8:]).split()
        require(len(fields)==2 and fields[0]==expected and fields[1]==path[8:],
                "El archivo instalado difiere del aprobado.")
    instrumentation=shell("pm","list","instrumentation").splitlines()
    require(instrumentation.count(f"instrumentation:{PROBE} (target={PACKAGE})")==1,
            "La instrumentación no corresponde al paquete de ensayo.")
    if idle:
        require(not shell("pidof",PACKAGE,allow_missing=True),
                "La aplicación de ensayo sigue activa. Conserva tus datos y usa un perfil de prueba limpio.")
    return api


def run(shell, form, collect):
    api=preflight(shell)
    result=dict(schema="nebula-render-1", form_reported=form, api=api, abi_reported="arm64-v8a",
                commit=COMMIT, benchmark_sha256=BENCH, test_sha256=TEST,
                physical_verification_required=True, status="preflight")
    if not collect:
        return result
    result["started_utc"]=datetime.now(timezone.utc).isoformat(timespec="seconds")
    raw=shell(*COMMAND)
    require(preflight(shell,idle=False)==api, "Cambió el equipo o alguna APK durante el ensayo.")
    require("INSTRUMENTATION_FAILED" not in raw and "INSTRUMENTATION_ABORTED" not in raw,
            "El sistema interrumpió el ensayo.")
    measured=inspect_latency(raw,"benchmark")
    require(set(measured["scroll"]) >= {"history","screen"}, "Falta la serie de desplazamiento.")
    result.update(status="measured", metrics=measured,
                  report_sha256=hashlib.sha256(raw.encode()).hexdigest())
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--equipo", required=True, choices=("telefono","tableta"))
    parser.add_argument("--ejecutar-en-instalacion-de-prueba", action="store_true",
                        help="Inicia la instrumentación y ejecuta cargas sintéticas solo en la variante benchmark.")
    parser.add_argument("--salida", type=Path, help="Archivo JSON nuevo, sin datos personales.")
    args=parser.parse_args()
    collect=args.ejecutar_en_instalacion_de_prueba
    if collect != bool(args.salida):
        parser.error("Usa --salida con --ejecutar-en-instalacion-de-prueba.")
    try:
        if args.salida:
            require(not os.path.lexists(args.salida), "Elige una ruta nueva para el informe.")
        check_files()
        result=run(target(),args.equipo,collect)
        text=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)
        if args.salida:
            with args.salida.open("x",encoding="utf-8") as dest:
                dest.write(text+"\n")
        print(text)
    except TestError as exc:
        print(str(exc),file=sys.stderr)
        return 1
    except (KeyError,IndexError,ValueError,OSError,subprocess.SubprocessError) as exc:
        # Never include raw instrumentation output, paths, serials or ADB diagnostics.
        if isinstance(exc,ValueError) and type(exc) is ValueError:
            print("Ensayo incompleto. Comprueba APK, equipo y geometría de pantalla.",file=sys.stderr)
        else:
            print("Comprueba ADB, conexión, autorización y ruta de salida.",file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
