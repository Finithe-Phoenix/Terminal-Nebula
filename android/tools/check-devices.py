"""Revisión local de evidencias ARM64. Sin ADB, claves privadas ni publicación."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from runpy import run_path
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET
from zipfile import BadZipFile

HERE = Path(__file__).resolve().parent
release = run_path(str(HERE / "check-release.py"))
metrics = run_path(str(HERE / "check-metrics.py"))
doctor = run_path(str(HERE / "check-doctor.py"))["validate"]
inputs = run_path(str(HERE / "check-input.py"))["validate"]
FORMS = {"phone": ("telefono", "Teléfono"), "tablet": ("tableta", "Tableta")}
FIELD_LIMITS = {"model": 140, "android": 80, "keyboard": 140, "display": 140, "context": 500}
SCHEMA = "nebula-arm64-manual-v2"
STATES = ("pass", "pending", "fail", "blocked")
NATIVE = "cat cmp cut grep mkdir sed sha256sum sort tar tr uniq".split()
CHECKS = {"input": "p", "keys": "teclas"}
SCENARIOS = {"idle": "reposo.json", "energy-idle": "bateria-reposo.json",
             "energy-load": "bateria-carga.json"}
INVALID = (OSError, TypeError, ValueError, OverflowError, RecursionError, KeyError, IndexError)


def require(ok):
    if not ok:
        raise ValueError("Datos incompatibles")


def names():
    path = HERE.parents[1] / "docs" / "PRUEBA-ARM64.md"
    result = [s.split(" | ")[0][2:] for s in path.read_text(encoding="utf-8").splitlines()
              if s.startswith("| ") and s.endswith("Pendiente |")]
    require(len(set(result)) == len(result) == 41)
    return result


def build_pair(paths, expected, commit, channel):
    require(len(paths) == 2 and re.fullmatch("[a-f0-9]{64}", expected))
    filename = f"app-{channel}-unsigned.apk"
    first, second = (folder / filename for folder in paths)
    require(all(stat.S_ISREG(path.lstat().st_mode) for path in (first, second)))
    require(release["identical"](first, second) == expected)
    a, b = (read(folder/"toolchain.txt") for folder in paths)
    require(a == b and a.startswith(commit.encode("ascii") + b"\n"))
    release["stamp"]["revision"](first, commit)
    return first


def identify(apk, sdk, channel, commit, cert, builds=None, sha256=None, previous=None):
    require(re.fullmatch("[a-f0-9]{40}", commit) and re.fullmatch("[a-f0-9]{64}", cert))
    package = release["PILOT" if channel == "pilot" else "PACKAGE"]
    tools = sdk / "build-tools/35.0.0"
    require(bool(builds) == bool(sha256))
    if builds:
        first = build_pair(builds, sha256, commit, channel)
        meta = release["verify"](first, apk, sha256, cert, sdk, package)
    else:
        meta = release["update"]["inspect"](apk, tools)
        release["validate"](meta, cert, package)
    embedded = meta["version_code"] >= release["stamp"]["FIRST_CODE"]
    if embedded:
        release["stamp"]["revision"](apk, commit)
    result = dict(apk=meta["apk_sha256"], revision=commit, channel=channel,
                  version=meta["version_name"], version_code=meta["version_code"],
                  revision_embedded=embedded, unsigned_sha256=sha256)
    if previous:
        old = release["update"]["inspect"](previous, tools)
        release["validate"](old, cert, package)
        release["update"]["compare"](old, meta)
        result["previous_apk"] = old["apk_sha256"]
        result["previous_version_code"] = old["version_code"]
    return result


def base(identity, form):
    return dict(schema=SCHEMA, device=dict(form=FORMS[form][1],
                **{k: identity[k] for k in ("apk", "channel", "revision")},
                **{k: "" for k in FIELD_LIMITS}),
                tests=[dict(name=name, state="pending", note="") for name in names()])


def prepare(root, identity):
    docs = {folder: base(identity, form) for form, (folder, _) in FORMS.items()}
    root.mkdir(mode=0o700)
    for folder, doc in docs.items():
        directory = root / folder
        directory.mkdir(mode=0o700)
        with (directory / "base.json").open("x", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")


def read(path, limit=65536):
    require(stat.S_ISREG(path.lstat().st_mode))
    with path.open("rb") as f:
        data = f.read(limit + 1)
    require(len(data) <= limit)
    return data


def load(path, limit=65536):
    return json.loads(read(path, limit).decode("utf-8"), object_pairs_hook=metrics["unique"])


def text(value, size):
    return (type(value) is str and len(value.encode("utf-16-le")) <= 2*size
            and not any(c in value for c in "\r\n\0"))


def manual(doc, identity, form):
    expected = base(identity, form)
    require(type(doc) is dict and set(doc) == set(expected) and doc["schema"] == SCHEMA)
    device = doc["device"]
    require(type(device) is dict and set(device) == set(expected["device"]))
    for k, v in expected["device"].items():
        if k not in FIELD_LIMITS:
            require(device[k] == v)
    for key, size in FIELD_LIMITS.items():
        require(text(device[key], size))
    tests = doc["tests"]
    require(type(tests) is list and len(tests) == len(expected["tests"]))
    unresolved = {k: [] for k in STATES if k != "pass"}
    for index, (row, original) in enumerate(zip(tests, expected["tests"]), 1):
        require(type(row) is dict and set(row) == set(original) and row["name"] == original["name"]
                and row["state"] in STATES and text(row["note"], 400))
        if row["state"] != "pass":
            unresolved[row["state"]].append(index)
    return dict(unresolved=unresolved, missing_fields=[k for k in FIELD_LIMITS if not device[k].strip()])


def inventory(data):
    require(type(data) is dict and set(data) == {"schema", "arch", "os", "commands"}
            and type(data["schema"]) is int and data["schema"] == 1
            and data["os"] == "android" and data["arch"] == "aarch64")
    entries = data["commands"]
    require(type(entries) is dict and 1 <= len(entries) <= 512)
    require(all(re.fullmatch("[a-z0-9_-]{1,48}", k) and v in ("system", "apk", "toybox", None)
                for k, v in entries.items()))
    require(entries.get("git") == entries.get("python3") == "apk"
            and all(entries.get(k) in ("system", "toybox") for k in NATIVE))
    return sum(v is not None for v in entries.values())


def device(root, identity, form):
    folder = root / FORMS[form][0]
    errors = []
    data = {}
    day = None
    if folder.is_symlink() or not folder.is_dir():
        return dict(issues=["directory"]), day

    def attempt(label, fn):
        try:
            return fn()
        except FileNotFoundError:
            errors.append("missing/" + label)
        except INVALID:
            errors.append("invalid/" + label)
        return None

    worksheet = attempt("ficha.json", lambda: manual(load(folder/"ficha.json", 150000), identity, form))
    if worksheet is not None:
        data["manual"] = worksheet
        if any(worksheet["unresolved"].values()) or worksheet["missing_fields"]:
            errors.append("manual")
    data["native_count"] = attempt("linux.json", lambda: inventory(load(folder/"linux.json")))
    for mode, prefix in CHECKS.items():
        for slot in range(1, 5):
            name = f"{prefix}{slot}.jsonl"

            def validate_slot():
                report = inputs([read(folder/name, 1024)], "android", "aarch64", mode)
                require(slot in report["panels"])

            attempt(name, validate_slot)

    def journey():
        raw = read(folder/"jornada.jsonl")
        data["day"] = doctor(raw, "8h", "android", "aarch64")
        rows = [json.loads(line) for line in raw.splitlines()]
        return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).digest()

    day = attempt("jornada.jsonl", journey)
    reports = {}

    def measurement():
        value = load(folder/filename)
        result = metrics["validate"](value, scenario, identity["apk"], identity["revision"], identity["channel"])
        require(value["form_reported"] == form and value["version"] == identity["version"]
                and value["version_code"] == identity["version_code"])
        reports[scenario] = value
        return result

    for scenario, filename in SCENARIOS.items():
        data[scenario] = attempt(filename, measurement)
    if data["idle"] and not data["idle"]["below_idle_budget"]:
        errors.append("idle_budget")
    if len(reports) == len(SCENARIOS):
        keys = ("model", "android", "soc", "ticks_per_second", "refresh_hz_reported")
        if any(len({r[k] for r in reports.values()}) != 1 for k in keys):
            errors.append("device_mismatch")
    workload = attempt("carga.jsonl", lambda: read(folder/"carga.jsonl", 32768))
    if workload is not None and {"energy-idle", "energy-load"} <= reports.keys():
        def paired():
            result = metrics["review"](reports["energy-idle"], reports["energy-load"], "energy-idle",
                                       identity["apk"], identity["revision"], identity["channel"], workload)
            return result["device_load_minus_idle_uah_per_hour"]
        data["extra_uah_per_hour"] = attempt("energy_pair", paired)
    data["issues"] = errors
    return data, day


def review(root, identity):
    devices, days = {}, []
    for form in FORMS:
        devices[form], day = device(root, identity, form)
        if day is not None:
            days.append(day)
    if len(set(days)) < len(days):
        for result in devices.values():
            result["issues"].append("duplicate_day")
    status = "incomplete" if any(d["issues"] for d in devices.values()) else "consistent"
    return dict(schema="nebula-device-review-v1", status=status, build=identity, devices=devices,
                physical_verification_required=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--prepare", action="store_true", help="Crea dos fichas iniciales en una ruta nueva")
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--builds", nargs=2, type=Path, metavar=("PRIMERA", "SEGUNDA"),
                        help="Directorios de dos compilaciones sin firmar de la misma revisión")
    parser.add_argument("--sha256", help="Huella aprobada de la APK sin firmar")
    parser.add_argument("--previous", type=Path, help="APK firmada distribuida anteriormente")
    parser.add_argument("--certificate", required=True, help="SHA-256 del certificado público esperado")
    parser.add_argument("--channel", choices=("pilot", "release"), default="pilot")
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    parser.add_argument("--sdk", type=Path, default=sdk, required=not sdk)
    args = parser.parse_args()
    if (args.builds is None) != (args.sha256 is None):
        parser.error("Usa --builds y --sha256 juntos")
    try:
        identity = identify(args.apk, args.sdk, args.channel, args.commit, args.certificate,
                            args.builds, args.sha256, args.previous)
        if args.prepare:
            prepare(args.directory, identity)
            print(json.dumps(dict(status="prepared", build=identity)))
            return 0
        require(not args.directory.is_symlink() and args.directory.is_dir())
        result = review(args.directory, identity)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result["status"] == "consistent" else 1
    except FileExistsError:
        print("Elige una carpeta nueva para preparar las fichas.", file=sys.stderr)
    except (*INVALID, subprocess.SubprocessError, BadZipFile, ET.ParseError):
        print("Revisa la APK firmada, certificado, canal, revisión, compilaciones, versión anterior, SDK y carpeta de pruebas.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
