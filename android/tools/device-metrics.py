"""Read-only ADB measurements. No process management, input or settings changes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from runpy import run_path
import subprocess
import sys
import time

stamp = run_path(str(Path(__file__).with_name("check-revision.py")))
BASE = "dev.nebula.terminal"
CHANNELS = {name: BASE + "." + name for name in ("debug", "pilot", "benchmark")}
CHANNELS["release"] = BASE
PACKAGE = CHANNELS["debug"]
DURATIONS = {"smoke": 5, "idle": 600, "energy-idle": 1800, "energy-load": 1800}
PROTOCOL = "nebula-android-metrics-v2"
LOAD_PROTOCOL = "nebula-android-load-v3"


def digest(apk):
    with apk.open("rb") as source:
        h = hashlib.sha256()
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()


def installed(package):
    path = read("pm", "path", package)
    if not re.fullmatch(r"package:/data/app/[A-Za-z0-9_~+=./-]+/base\.apk", path) or ".." in path:
        raise RuntimeError("Se requiere una APK de Nebula instalada en un único archivo")
    checksum = read("sha256sum", path.removeprefix("package:")).split()
    if not checksum or not re.fullmatch("[0-9a-f]{64}", checksum[0]):
        raise RuntimeError("No se pudo identificar la APK instalada")
    return checksum[0]


def process(package, pid):
    if read("pidof", "-s", package) != pid:
        raise RuntimeError("El proceso cambió durante la prueba")
    # ADB shell can read process accounting on stock Android. Do not use
    # run-as with non-debuggable packages or request extra app permissions.
    record = read("cat", f"/proc/{pid}/stat")
    if not record.startswith(pid + " (") or record.rsplit(")", 1)[-1].split()[0] in ("X", "Z"):
        raise RuntimeError("No hay un proceso activo")
    return counters(record)


def focused(package):
    activity = f"{package}/{BASE}.MainActivity"
    return any("mCurrentFocus=" in line and (activity in line or
               (package == BASE and BASE + "/.MainActivity" in line))
               for line in read("dumpsys", "window").splitlines())


def read(*args):
    result = subprocess.run(["adb", "shell", *args], capture_output=True, timeout=20, text=True)
    if result.returncode:
        raise RuntimeError(f"No se pudo consultar {args[0]} mediante ADB")
    return result.stdout.strip()


def match(pattern, text):
    found = re.search(pattern, text, re.M)
    return found.group(1) if found else None


def integer(pattern, text):
    value = match(pattern, text)
    return int(value) if value is not None else None


def counters(stat):
    # comm can contain spaces and parentheses. Remaining columns start at state (3).
    fields = stat.rsplit(")", 1)[1].split()
    return int(fields[19]), int(fields[11]) + int(fields[12])


def memory(text):
    pss = integer(r"TOTAL PSS:\s+(\d+)", text)
    if pss is None:
        pss = integer(r"^\s*TOTAL\s+(\d+)\s+", text)
    if not pss:
        raise ValueError("No hay PSS para el proceso")
    return pss


def battery(text):
    if "UPDATES STOPPED" in text.upper():
        raise ValueError("Android informa de una batería simulada")
    powered = re.findall(r"^\s*\w+ powered:\s*(true|false)", text, re.M)
    temp = integer(r"^\s*temperature:\s*(-?\d+)", text)
    charge = integer(r"^\s*Charge counter:\s*(\d+)", text)
    return {
        "powered": "true" in powered if powered else None,
        "battery_c": temp / 10 if temp is not None else None,
        "percent": integer(r"^\s*level:\s*(\d+)", text),
        "remaining_uah": charge if charge and charge < 2**31 - 1 else None,
    }


def summarize(samples, hz):
    a, b = samples[0], samples[-1]
    seconds = b["seconds"] - a["seconds"]
    delta = b["cpu_ticks"] - a["cpu_ticks"]
    if hz <= 0 or seconds <= 0 or delta < 0:
        raise ValueError("Contadores de tiempo inválidos")
    available = all(s["powered"] is False and s["remaining_uah"] is not None for s in samples)
    used = a["remaining_uah"] - b["remaining_uah"] if available else None
    return {
        "elapsed_s": round(seconds, 3),
        "process_cpu_percent_one_core": round(100 * delta / hz / seconds, 4),
        "process_peak_pss_kib": max(s["pss_kib"] for s in samples),
        "process_last_pss_kib": b["pss_kib"],
        "device_discharge_uah": used if used is not None and used > 0 else None,
    }


def uptime_ms():
    return round(float(read("cat", "/proc/uptime").split()[0]) * 1000)


def measure(scenario, refresh, commit, channel="debug", apk=None, form=None):
    package = CHANNELS[channel]
    duration = DURATIONS[scenario]
    abi = read("getprop", "ro.product.cpu.abi")
    emulator = any(read("getprop", prop) == "1" for prop in ("ro.kernel.qemu", "ro.boot.qemu"))
    model = read("getprop", "ro.product.model")
    hardware = read("getprop", "ro.hardware")
    emulator = emulator or hardware in ("ranchu", "goldfish", "cuttlefish") or model.lower().startswith("sdk_")
    if scenario != "smoke" and (emulator or abi != "arm64-v8a"):
        raise RuntimeError("Para probar el recolector en emulación usa smoke")
    if scenario != "smoke" and (not form or not apk or not refresh):
        raise ValueError("Para series largas indica dispositivo, APK y refresco")
    checksum = installed(package)
    if apk and digest(apk) != checksum:
        raise ValueError("El SHA-256 de la APK instalada difiere del archivo elegido")
    info = read("dumpsys", "package", package)
    version = match(r"^\s*versionName=([^\s]+)", info)
    code = integer(r"^\s*versionCode=(\d+)", info)
    if not version or not code:
        raise RuntimeError("No se encontró la versión instalada")
    if apk and code >= stamp["FIRST_CODE"]:
        if not stamp["revision"](apk).startswith(commit):
            raise ValueError("La revisión indicada difiere de la APK instalada")
    hz = int(read("getconf", "CLK_TCK"))
    pid = read("pidof", "-s", package)
    if not re.fullmatch("[1-9][0-9]*", pid):
        raise RuntimeError("Abre el canal elegido primero")
    result = {
        "protocol": PROTOCOL, "scenario": scenario, "commit_reported": commit,
        "package": package, "version": version, "version_code": code, "apk_sha256": checksum,
        "abi": abi, "emulator_reported": emulator, "form_reported": form,
        "refresh_hz_reported": refresh, "ticks_per_second": hz,
        "android": read("getprop", "ro.build.version.release"),
        "model": model, "soc": read("getprop", "ro.soc.model") or None,
        "samples": [],
    }
    if scenario == "energy-load":
        result["protocol"] = LOAD_PROTOCOL
    for target in range(0, duration + 1, 5 if scenario == "smoke" else 30):
        if target:
            time.sleep(max(0, start + target - time.monotonic()))
        if scenario == "energy-load":
            before = uptime_ms()
        if not focused(package):
            raise RuntimeError("Mantén la terminal del canal elegido visible y con el foco")
        identity, ticks = process(package, pid)
        now = time.monotonic()
        if not target:
            initial, start = identity, now
        if initial != identity:
            raise RuntimeError("El proceso cambió durante la prueba")
        if now - start > target + 10:
            raise RuntimeError("Muestra fuera de plazo")
        sample = {
            "seconds": round(now - start, 4), "cpu_ticks": ticks,
            "pss_kib": memory(read("dumpsys", "meminfo", pid)),
            **battery(read("dumpsys", "battery")),
        }
        if scenario == "energy-load":
            sample.update(before_boot_ms=before, after_boot_ms=uptime_ms())
            if not 0 <= sample["after_boot_ms"] - before <= 10_000:
                raise RuntimeError("La lectura de contadores tardó demasiado")
        if scenario.startswith("energy-") and (sample["powered"] is not False
                or sample["remaining_uah"] is None or sample["battery_c"] is None):
            raise RuntimeError("Se necesita contador de carga, temperatura y alimentación externa desconectada")
        result["samples"].append(sample)
        print(f"{target}/{duration} s", file=sys.stderr)
    if process(package, pid)[0] != initial or installed(package) != checksum:
        raise RuntimeError("El proceso o la APK cambió durante la prueba")
    result["summary"] = summarize(result["samples"], hz)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=DURATIONS)
    parser.add_argument("--hz", type=int)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--channel", choices=CHANNELS, default="debug")
    parser.add_argument("--apk", type=Path, help="Instalador firmado exacto, obligatorio para series largas")
    parser.add_argument("--form", choices=["phone", "tablet"])
    args = parser.parse_args()
    if args.scenario != "smoke" and not (args.hz and args.apk and args.form and len(args.commit) == 40):
        parser.error("Indica --hz, --apk, --form y el identificador completo de la revisión")
    if (args.hz is not None and not 1 <= args.hz <= 1000) or not re.fullmatch("[0-9a-f]{7,40}", args.commit):
        parser.error("Indica la frecuencia de pantalla y la revisión hexadecimal de la APK")
    try:
        data = measure(args.scenario, args.hz, args.commit, args.channel, args.apk, args.form)
        print(json.dumps(data, indent=2, allow_nan=False))
    except (ValueError, RuntimeError, IndexError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Medición incompleta. {error}")
