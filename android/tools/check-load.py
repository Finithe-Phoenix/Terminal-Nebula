"""Revisa el ritmo de escritura al PTY. No mide los cuadros que dibujó Android."""
import argparse
import json
from pathlib import Path
import sys


def require(ok):
    if not ok:
        raise ValueError("Carga incompleta, fuera de plazo o incompatible")


def unique(pairs):
    require(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def read(path):
    with path.open("rb") as f:
        return f.read(32769)


def validate(raw, seconds, system, arch):
    require(len(raw) <= 32768 and raw.endswith(b"\n") and seconds in (60, 1920))
    rows = raw.splitlines()
    require(len(rows) == 2)
    header, result = (json.loads(row.decode(), object_pairs_hook=unique) for row in rows)
    require(header == dict(schema=1, mode="lines-v1", seconds=seconds, lines_per_second=1000,
                           os=system, arch=arch))
    require(all(type(header[k]) is int for k in ("schema", "seconds", "lines_per_second")))
    require(type(result) is dict and set(result) == {"complete", "start_boot_ms", "elapsed_ms", "ends_ms"})
    start, elapsed, ends = result["start_boot_ms"], result["elapsed_ms"], result["ends_ms"]
    require(result["complete"] is True and type(start) is int and 0 < start < 2**63)
    require(type(elapsed) is int and seconds*1000 <= elapsed < (seconds+1)*1000)
    require(type(ends) is list and len(ends) == seconds)
    require(all(type(t) is int and i*1000 <= t < (i+1)*1000 for i, t in enumerate(ends)))
    return dict(protocol="lines-v1", seconds=seconds, lines=seconds*1000, start_boot_ms=start,
                elapsed_ms=elapsed, max_end_offset_ms=max(t-i*1000 for i,t in enumerate(ends)))


def cover(result, first_ms, last_ms):
    # /proc/uptime is truncated to centiseconds. Leave a one-second margin
    # on each side instead of counting the final sleep as extra output.
    start = result["start_boot_ms"]
    require(type(first_ms) is int and type(last_ms) is int)
    require(start+1000 <= first_ms < last_ms <= start + result["seconds"]*1000 - 1000)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--seconds", type=int, choices=(60, 1920), required=True)
    parser.add_argument("--os", choices=("linux", "android"), default="android")
    parser.add_argument("--arch", choices=("aarch64", "x86_64"), default="aarch64")
    args = parser.parse_args()
    try:
        print(json.dumps(validate(read(args.report), args.seconds, args.os, args.arch)))
    except (ValueError, OSError, RecursionError):
        sys.exit("Informe de carga inválido")
