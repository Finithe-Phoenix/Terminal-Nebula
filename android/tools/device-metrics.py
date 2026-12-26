"""Read-only ADB measurements. No process management, input or settings changes."""
import argparse
import json
import re
import subprocess
import sys
import time

PACKAGE = "dev.nebula.terminal.debug"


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


def measure(scenario, refresh, commit):
    duration = {"smoke": 5, "idle": 600, "energy-idle": 1800, "energy-load": 1800}[scenario]
    abi = read("getprop", "ro.product.cpu.abi")
    emulator = read("getprop", "ro.kernel.qemu") == "1" or read("getprop", "ro.boot.qemu") == "1"
    if scenario != "smoke" and (emulator or abi != "arm64-v8a"):
        raise RuntimeError("Para probar el recolector en emulación usa smoke")
    info = read("dumpsys", "package", PACKAGE)
    version = match(r"^\s*versionName=([^\s]+)", info)
    if not version:
        raise RuntimeError("No se encontró el piloto instalado")
    hz = int(read("getconf", "CLK_TCK"))
    pid = read("pidof", "-s", PACKAGE)
    if not pid.isdecimal():
        raise RuntimeError("Abre el piloto primero")
    result = {
        "scenario": scenario, "commit_reported": commit, "version": version, "abi": abi,
        "emulator_reported": emulator, "refresh_hz_reported": refresh, "ticks_per_second": hz,
        "android": read("getprop", "ro.build.version.release"),
        "model": read("getprop", "ro.product.model"),
        "soc": read("getprop", "ro.soc.model") or None,
        "samples": [],
    }
    start = time.monotonic()
    for target in range(0, duration + 1, 5 if scenario == "smoke" else 30):
        time.sleep(max(0, start + target - time.monotonic()))
        identity, ticks = counters(read("run-as", PACKAGE, "cat", f"/proc/{pid}/stat"))
        elapsed = time.monotonic() - start
        if not target:
            initial = identity
        if initial != identity or read("pidof", "-s", PACKAGE) != pid:
            raise RuntimeError("El proceso cambió durante la prueba")
        sample = {
            "seconds": round(elapsed, 4), "cpu_ticks": ticks,
            "pss_kib": memory(read("dumpsys", "meminfo", pid)),
            **battery(read("dumpsys", "battery")),
        }
        if scenario.startswith("energy-") and (sample["powered"] is not False or sample["remaining_uah"] is None):
            raise RuntimeError("La comparación de batería requiere un contador de carga y alimentación externa desconectada")
        result["samples"].append(sample)
        print(f"{target}/{duration} s", file=sys.stderr)
    if read("pidof", "-s", PACKAGE) != pid:
        raise RuntimeError("El proceso terminó durante la última muestra")
    result["summary"] = summarize(result["samples"], hz)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["smoke", "idle", "energy-idle", "energy-load"])
    parser.add_argument("--hz", type=int)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    if args.scenario != "smoke" and args.hz is None:
        parser.error("Indica la frecuencia de pantalla con --hz")
    if (args.hz is not None and not 1 <= args.hz <= 1000) or not re.fullmatch("[0-9a-f]{7,40}", args.commit):
        parser.error("Indica la frecuencia de pantalla y la revisión hexadecimal de la APK")
    try:
        print(json.dumps(measure(args.scenario, args.hz, args.commit), indent=2))
    except (ValueError, RuntimeError, IndexError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Medición incompleta. {error}")
