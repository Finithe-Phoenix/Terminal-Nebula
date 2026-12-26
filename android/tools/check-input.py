"""Revisar uno o cuatro informes de entrada sin mostrar texto recibido."""
import argparse
import json
from pathlib import Path
import sys


def require(ok):
    if not ok:
        raise ValueError("Informe de entrada incompatible")


def unique(pairs):
    require(len(dict(pairs)) == len(pairs))
    return dict(pairs)


def size(pair):
    require(type(pair) is list and len(pair) == 2)
    require(all(type(n) is int and 1 <= n <= 65535 for n in pair))


def validate(reports, system, arch, mode="input"):
    require(mode in ("input", "keys"))
    require(len(reports) in (1, 4))
    slots = {}
    for raw in reports:
        require(len(raw) <= 1024 and raw.endswith(b"\n"))
        rows = [json.loads(line.decode(), object_pairs_hook=unique) for line in raw.splitlines()]
        require(len(rows) == (11 if mode == "keys" else 8) and all(type(row) is dict for row in rows))
        header, *steps, end = rows
        slot = header.get("slot")
        require(type(slot) is int and 1 <= slot <= 4 and slot not in slots)
        require(header == dict(schema=1, mode=mode, os=system, arch=arch, slot=slot))
        require(type(header["schema"]) is int)
        require(set(end) == {"complete"} and end["complete"] is True)
        if mode == "keys":
            names = ("slot", "f1", "shift_f5", "ctrl_home", "insert", "alt_delete",
                     "ctrl_space", "f12", "touch_f11")
            require(steps == [dict(step=s) for s in names])
            slots[slot] = dict(keys=len(names))
            continue
        change = steps.pop()
        require(steps == [dict(step=s) for s in ("utf8", "tab", "left", "ctrl", "paste")])
        require(set(change) == {"step", "before", "after"} and change["step"] == "resize")
        size(change["before"])
        size(change["after"])
        require(change["before"] != change["after"])
        slots[slot] = dict(before=change["before"], after=change["after"])
    return dict(os=system, arch=arch, panels=slots)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reports", type=Path, nargs="+")
    cli.add_argument("--mode", choices=["input", "keys"], default="input")
    cli.add_argument("--os", choices=["linux", "android"], default="android")
    cli.add_argument("--arch", choices=["aarch64", "x86_64"], default="aarch64")
    args = cli.parse_args()
    try:
        require(len(args.reports) in (1, 4))
        data = []
        for path in args.reports:
            with path.open("rb") as f:
                data.append(f.read(1025))
        print(json.dumps(validate(data, args.os, args.arch, args.mode), sort_keys=True))
    except (ValueError, RecursionError, OSError):
        sys.exit("Informe incompleto, repetido o incompatible con la prueba solicitada")
