"""Recalcula sin ADB una medición de Nebula o un par de ensayos de consumo."""
import argparse
import json
import math
from pathlib import Path
import re
import runpy
import sys

metrics = runpy.run_path(str(Path(__file__).with_name("device-metrics.py")))
HEADER = {"protocol", "scenario", "commit_reported", "package", "version", "version_code",
          "apk_sha256", "abi", "emulator_reported", "form_reported", "refresh_hz_reported",
          "ticks_per_second", "android", "model", "soc", "samples", "summary"}
SAMPLE = {"seconds", "cpu_ticks", "pss_kib", "powered", "battery_c", "percent", "remaining_uah"}


def require(ok, reason="Informe incompleto o incompatible"):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def load(path):
    with path.open("rb") as f:
        raw = f.read(65537)
    require(len(raw) <= 65536)
    return json.loads(raw.decode(), object_pairs_hook=unique)


def positive(n):
    return type(n) is int and 0 < n < 2**63


def numeric(n):
    return type(n) in (int, float) and math.isfinite(n)


def validate(report, scenario, checksum, commit, channel):
    under_load = scenario == "energy-load"
    protocol = metrics["LOAD_PROTOCOL" if under_load else "PROTOCOL"]
    require(type(report) is dict and set(report) == HEADER and report["protocol"] == protocol)
    require(report["scenario"] == scenario and report["package"] == metrics["CHANNELS"][channel])
    require(re.fullmatch("[0-9a-f]{64}", checksum) and report["apk_sha256"] == checksum, "APK distinta")
    pattern = "[0-9a-f]{7,40}" if scenario == "smoke" else "[0-9a-f]{40}"
    require(re.fullmatch(pattern, commit) and report["commit_reported"] == commit, "Revisión distinta")
    for k in ("model", "android", "abi", "version", "soc"):
        value = report[k]
        if k == "soc" and value is None:
            continue
        require(type(value) is str and 0 < len(value) <= 160 and value.isprintable())
    require(positive(report["version_code"]) and positive(report["ticks_per_second"]))
    require(type(report["emulator_reported"]) is bool)
    form, refresh = report["form_reported"], report["refresh_hz_reported"]
    require(form in ("phone", "tablet") or (form is None and scenario == "smoke"))
    require((positive(refresh) and refresh <= 1000) or (refresh is None and scenario == "smoke"))
    if scenario != "smoke":
        require(report["abi"] == "arm64-v8a" and not report["emulator_reported"]
                and not report["model"].lower().startswith("sdk_"), "Se requiere Android ARM64 sin indicios de emulación")
    energy = scenario.startswith("energy-")
    samples = report["samples"]
    step = 5 if scenario == "smoke" else 30
    require(type(samples) is list and len(samples) == 1 + metrics["DURATIONS"][scenario] // step)
    fields = SAMPLE | {"before_boot_ms", "after_boot_ms"} if under_load else SAMPLE
    for i, row in enumerate(samples):
        require(type(row) is dict and set(row) == fields)
        if under_load:
            before, after = row["before_boot_ms"], row["after_boot_ms"]
            require(positive(before) and positive(after) and 0 <= after-before <= 10000)
            if i:
                require(samples[i-1]["after_boot_ms"] < before)
        t = row["seconds"]
        require(numeric(t) and i * step <= t <= i * step + (10 if i else 0), "Muestra fuera de plazo")
        if under_load:
            # The CPU sample lies between the two device timestamps. Allow
            # centisecond rounding and small clock drift between host/device.
            require(before - samples[0]["after_boot_ms"] - 1000 <= t*1000 <=
                    after - samples[0]["before_boot_ms"] + 1000, "Relojes incoherentes")
        require(positive(row["pss_kib"]) and type(row["cpu_ticks"]) is int and 0 <= row["cpu_ticks"] < 2**63)
        if i:
            require(row["cpu_ticks"] >= samples[i-1]["cpu_ticks"], "El contador de CPU retrocedió")
        pct, temp, charge = row["percent"], row["battery_c"], row["remaining_uah"]
        require(pct is None or (type(pct) is int and 0 <= pct <= 100))
        require(temp is None or (numeric(temp) and -50 <= temp <= 100))
        require(charge is None or (positive(charge) and charge < 2**31-1))
        require(row["powered"] is None or type(row["powered"]) is bool)
        if energy:
            require(row["powered"] is False and temp is not None and charge is not None,
                    "Batería conectada o sensores incompletos")
            if i:
                require(charge <= samples[i-1]["remaining_uah"], "El contador de carga subió")
    summary = metrics["summarize"](samples, report["ticks_per_second"])
    require(type(report["summary"]) is dict and report["summary"] == summary and
            all(type(report["summary"][k]) is type(v) for k, v in summary.items()), "Resumen incoherente")
    result = dict(scenario=scenario, samples=len(samples), **summary)
    if scenario == "idle":
        delta = samples[-1]["cpu_ticks"] - samples[0]["cpu_ticks"]
        result["below_idle_budget"] = (summary["process_peak_pss_kib"] < 60 * 1024 and
                                      100 * delta < report["ticks_per_second"] * samples[-1]["seconds"])
    if energy:
        require(summary["device_discharge_uah"] is not None, "Resolución de carga insuficiente")
        result.update(battery_start_c=samples[0]["battery_c"], battery_end_c=samples[-1]["battery_c"],
                      battery_peak_c=max(s["battery_c"] for s in samples))
    return result


def review(first, second, scenario, checksum, commit, channel, workload=None):
    require(scenario in ("idle", "smoke", "energy-idle"))
    paired = scenario == "energy-idle"
    require((second is not None) == paired and (workload is not None) == paired)
    result = validate(first, scenario, checksum, commit, channel)
    output = dict(package=first["package"], apk_sha256=checksum, commit_reported=commit,
                  emulator_reported=first["emulator_reported"], form_reported=first["form_reported"],
                  abi=first["abi"], measurements=[result])
    if second is not None:
        require(scenario == "energy-idle", "Orden esperado de las series de energía incorrecto")
        load_summary = validate(second, "energy-load", checksum, commit, channel)
        check = runpy.run_path(str(Path(__file__).with_name("check-load.py")))
        work = check["validate"](workload, 1920, "android", "aarch64")
        check["cover"](work, second["samples"][0]["before_boot_ms"], second["samples"][-1]["after_boot_ms"])
        output["workload"] = work
        require(all(first[k] == second[k] for k in HEADER - {"protocol", "scenario", "samples", "summary"}),
                "No coinciden los datos del dispositivo, versión o frecuencia")
        require(abs(result["battery_start_c"] - load_summary["battery_start_c"]) <= 2,
                "Diferencia inicial de batería superior a 2 °C")
        output["measurements"].append(load_summary)
        # Compare rates because the last sample can arrive slightly after 30 min.
        def rate(s):
            return 3600 * s["device_discharge_uah"] / s["elapsed_s"]
        output["device_load_minus_idle_uah_per_hour"] = round(rate(load_summary) - rate(result), 2)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["smoke", "idle", "energy"])
    parser.add_argument("report", type=Path)
    parser.add_argument("--load", type=Path)
    parser.add_argument("--workload", type=Path, help="Informe de neb doctor --load")
    parser.add_argument("--channel", choices=metrics["CHANNELS"], required=True)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    if (args.scenario == "energy") != bool(args.load) or bool(args.load) != bool(args.workload):
        parser.error("Para energy añade --load con la medición ADB y --workload con el informe de la terminal")
    raw = None
    try:
        if args.workload:
            with args.workload.open("rb") as f:
                raw = f.read(32769)
        first = load(args.report)
        if isinstance(first, dict) and positive(first.get("version_code")) and first["version_code"] >= metrics["stamp"]["FIRST_CODE"]:
            require(metrics["stamp"]["revision"](args.apk).startswith(args.commit))
        report = review(first, load(args.load) if args.load else None,
                        "energy-idle" if args.load else args.scenario,
                        metrics["digest"](args.apk), args.commit, args.channel, raw)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, RecursionError, OverflowError, TypeError):
        sys.exit("Revisión fallida. Comprueba APK, canal, revisión, muestras y condiciones de la prueba")
