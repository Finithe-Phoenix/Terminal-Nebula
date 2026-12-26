"""Verifica la estructura, cadencia y finalización de un informe de neb doctor."""
import argparse
import json
from pathlib import Path
import sys


def require(ok):
    if not ok:
        raise ValueError("Informe incompleto o incoherente")


def fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def number(value):
    require(type(value) is int and 0 <= value <= 29_000_000)
    return value


ROUNDS = {"quick": 3, "10m": 11, "8h": 481}


def validate(raw, mode, os_name, arch):
    require(len(raw) <= 65536 and raw.endswith(b"\n"))
    rows = [json.loads(line.decode("utf-8"), object_pairs_hook=fields) for line in raw.splitlines()]
    require(mode in ROUNDS)
    count = ROUNDS[mode]
    require(len(rows) == count + 2)
    header = rows[0]
    require(header == dict(schema=1, mode=mode, os=os_name, arch=arch, rounds=count))
    number(header["schema"])
    number(header["rounds"])
    last = 0
    durations = []
    for i, row in enumerate(rows[1:-1]):
        require(type(row) is dict and set(row) == {"round", "start_ms", "ms"})
        require(number(row["round"]) == i + 1)
        target = i * 60000 if mode != "quick" else 0
        start = number(row["start_ms"])
        length = number(row["ms"])
        require(max(last, target) <= start and start + length <= target + 15000)
        last = start + length
        durations.append(length)
    end = rows[-1]
    require(type(end) is dict and set(end) == {"complete", "elapsed_ms"} and end["complete"] is True)
    elapsed = number(end["elapsed_ms"])
    require(last <= elapsed <= last + 15000)
    return dict(**header, elapsed_ms=elapsed, max_cycle_ms=max(durations))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("--mode", choices=ROUNDS, required=True)
    cli.add_argument("--os", choices=["linux", "android"], default="android")
    cli.add_argument("--arch", choices=["aarch64", "x86_64"], default="aarch64")
    args = cli.parse_args()
    try:
        with args.report.open("rb") as report:
            result = validate(report.read(65537), args.mode, args.os, args.arch)
        print(json.dumps(result))
    except (ValueError, RecursionError, OSError):
        sys.exit("Informe incompleto, ilegible o incompatible con la prueba solicitada")
