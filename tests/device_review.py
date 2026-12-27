"""Synthetic reports for a phone/tablet pair. Never a physical-device test."""
import json
from pathlib import Path
import re
from runpy import run_path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
check = run_path(str(root / "android/tools/check-devices.py"))
metrics = run_path(str(root / "tests/device_metrics.py"))
identity = dict(apk=metrics["checksum"], revision=metrics["commit"], channel="pilot",
                version="0.4.19", version_code=28)
review = check["review"]
html = (root / "docs/Ficha-ARM64.html").read_text()
assert check["names"]() == json.loads(re.search(r"^const names=(.*)$", html, re.M)[1])
assert check["names"]() == re.findall("<h3>(.*?)</h3>", html)
assert "const schema='" + check["SCHEMA"] + "'" in html
assert 'max="41"' in html


def lines(rows):
    return b"".join(json.dumps(row).encode()+b"\n" for row in rows)


def keys(slot, mode):
    names = ("slot", "f1", "shift_f5", "ctrl_home", "insert", "alt_delete", "ctrl_space", "f12", "touch_f11")
    steps = [dict(step=name) for name in names]
    if mode == "input":
        steps = [dict(step=name) for name in ["utf8", "tab", "left", "ctrl", "paste"]]
        steps.append(dict(step="resize", before=[30, 120], after=[28, 90]))
    return lines([dict(schema=1, mode=mode, os="android", arch="aarch64", slot=slot), *steps,
                  dict(complete=True)])


def day(ms):
    return lines([dict(schema=1, mode="8h", os="android", arch="aarch64", rounds=481),
                  *(dict(round=i+1, start_ms=i*60000, ms=ms) for i in range(481)),
                  dict(complete=True, elapsed_ms=28800000+ms)])


def populate(folder, form):
    base = json.loads((folder/"base.json").read_bytes())
    for k in check["FIELD_LIMITS"]:
        base["device"][k] = "private-sentinel"
    for row in base["tests"]:
        row.update(state="pass", note="private-sentinel")
    (folder/"ficha.json").write_text(json.dumps(base))
    (folder/"linux.json").write_text(json.dumps(dict(schema=1, arch="aarch64", os="android",
        commands=dict(git="apk", python3="apk", **dict.fromkeys(check["NATIVE"], "system")))))
    for mode, prefix in check["CHECKS"].items():
        for i in range(1,5):
            (folder/f"{prefix}{i}.jsonl").write_bytes(keys(i, mode))
    (folder/"jornada.jsonl").write_bytes(day(150 if form == "phone" else 175))
    for scenario, name in check["SCENARIOS"].items():
        value = metrics["fixture"](scenario)
        value.update(form_reported=form, model="private-sentinel")
        (folder/name).write_text(json.dumps(value))
    (folder/"carga.jsonl").write_bytes(metrics["workload"]())


with TemporaryDirectory() as temp:
    directory = Path(temp)/"pair"
    check["prepare"](directory, identity)
    phone, tablet = directory/"telefono", directory/"tableta"
    try:
        check["prepare"](directory, identity)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Existing directory reused")
    initial = review(directory, identity)
    assert initial["status"] == "incomplete" and "missing/jornada.jsonl" in initial["devices"]["phone"]["issues"]
    populate(phone, "phone")
    populate(tablet, "tablet")
    result = review(directory, identity)
    assert result["status"] == "consistent" and result["physical_verification_required"] is True, result
    assert "private-sentinel" not in json.dumps(result)
    assert result["devices"]["tablet"]["extra_uah_per_hour"] == 1800

    def reject(name, data, reason=None):
        path = phone/name
        previous = path.read_bytes()
        try:
            path.write_bytes(data if type(data) is bytes else json.dumps(data).encode())
            out = review(directory, identity)
            assert out["status"] == "incomplete" and "private-sentinel" not in json.dumps(out)
            assert (reason or "invalid/"+name) in out["devices"]["phone"]["issues"], out
        finally:
            path.write_bytes(previous)

    sheet = json.loads((phone/"ficha.json").read_bytes())
    for change in [dict(form="Tableta"), dict(apk="b"*64), dict(revision="e"*40),
                   dict(channel="release"), dict(extra=True), dict(context="a"*501)]:
        reject("ficha.json", dict(sheet, device=dict(sheet["device"], **change)))
    reject("ficha.json", dict(sheet, tests=sheet["tests"][::-1]))
    reject("ficha.json", dict(sheet, device=dict(sheet["device"], model=" ")), "manual")
    for status in ["pending", "fail", "blocked"]:
        sheet["tests"][3]["state"] = status
        reject("ficha.json", sheet, "manual")
    reject("linux.json", b'{"schema":1,"schema":2}')
    reject("linux.json", b" " * 65537)
    reject("linux.json", (phone/"linux.json").read_bytes().replace(b'"apk"', b'null'))
    reject("p1.jsonl", keys(2, "input"))
    reject("teclas4.jsonl", keys(4, "input"))
    reject("teclas2.jsonl", keys(2, "keys")[:-2])
    reject("jornada.jsonl", day(151)[:-100])
    reject("jornada.jsonl", day(175).replace(b'": ', b'":'), "duplicate_day")
    reject("carga.jsonl", metrics["workload"](start=1060000), "invalid/energy_pair")
    reject("bateria-reposo.json", (tablet/"bateria-reposo.json").read_bytes())
    idle = json.loads((phone/"reposo.json").read_bytes())
    for change in [dict(emulator_reported=True), dict(abi="x86_64"), dict(version_code=29), dict(version="wrong")]:
        reject("reposo.json", dict(idle, **change))
    reject("reposo.json", dict(idle, model="other"), "device_mismatch")
    idle["samples"][0]["pss_kib"] = 62000
    idle["summary"]["process_peak_pss_kib"] = 62000
    reject("reposo.json", idle, "idle_budget")
    (phone/"jornada.jsonl").rename(phone/"original")
    (phone/"jornada.jsonl").symlink_to(phone/"original")
    assert "invalid/jornada.jsonl" in review(directory, identity)["devices"]["phone"]["issues"]
print("Synthetic device review OK: two worksheets, 82 rows, 16 PTY reports, 2 days, identity, energy and privacy")

# Inert APK-shaped ZIPs. Validate the actual embedded revision and the pair of
# unsigned builds independently from the mocked SDK boundary.
from unittest.mock import patch
import warnings
from zipfile import ZipFile


def reject_build(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("Se aceptó una compilación incompatible")


release = check["release"]
stamp = release["stamp"]
revision = stamp["revision"]
commit = identity["revision"]
different = "f"*40
payload = (commit + "\n").encode()
with TemporaryDirectory() as folder:
    work = Path(folder)
    builds = [work/"one", work/"two"]
    for path in builds:
        path.mkdir()
        (path/"toolchain.txt").write_bytes(payload + b"toolchain\n")
    first, second = (folder/"app-pilot-unsigned.apk" for folder in builds)
    signed = work/"candidate.apk"
    previous = work/"previous.apk"

    def sample(path, entries, body=b"program"):
        with warnings.catch_warnings(), ZipFile(path, "w") as archive:
            warnings.simplefilter("ignore", UserWarning)
            archive.writestr("AndroidManifest.xml", b"manifest")
            archive.writestr("classes.dex", body)
            for entry in entries:
                archive.writestr(stamp["ASSET"], entry)

    for items in ([], [payload, payload], [payload[:-1]], [b"local\n"], [payload.upper()],
                  [b"g"*40+b"\n"], [payload+b"\n"], [payload*4096]):
        sample(first, items)
        reject_build(revision, first)
    first.write_bytes(b"not a zip")
    reject_build(revision, first)
    sample(first, [payload])
    assert revision(first, commit) == commit
    reject_build(revision, first, different)
    second.write_bytes(first.read_bytes())
    signed.write_bytes(first.read_bytes())
    previous.write_bytes(b"previous")
    checksum = release["digest"](first)
    pair = check["build_pair"]
    assert pair(builds, checksum, commit, "pilot") == first
    reject_build(pair, [builds[0]]*2, checksum, commit, "pilot")
    reject_build(pair, builds, "0"*64, commit, "pilot")
    reject_build(pair, builds, checksum, different, "pilot")
    toolchain = builds[1]/"toolchain.txt"
    toolchain.write_bytes(payload+b"changed\n")
    reject_build(pair, builds, checksum, commit, "pilot")
    toolchain.write_bytes(payload+b"toolchain\n")
    sample(second, [payload], b"other")
    reject_build(pair, builds, checksum, commit, "pilot")
    second.write_bytes(first.read_bytes())
    cert = "a"*64

    def inspect(path, tools):
        return dict(package=release["PILOT"], certificate_sha256=cert, min_sdk=29,
                    version_code=39 if path == previous else 40, version_name="fixture",
                    apk_sha256=release["digest"](path), abis=["arm64-v8a", "x86_64"], debug=False)

    identify = check["identify"]
    args = [signed, work, "pilot", commit, cert]
    with patch.dict(release["update"], inspect=inspect), patch.object(release["subprocess"], "run"), \
            patch.object(release["subprocess"], "check_output", return_value=b"ignored"), \
            patch.dict(release["audit"].__globals__, manifest=lambda *_: []):
        result = identify(*args, builds, checksum, previous)
        assert result["revision_embedded"] and result["previous_version_code"] == 39
        assert result["unsigned_sha256"] == checksum and result["revision"] == commit
        assert not identify(previous, *args[1:])["revision_embedded"]
        reject_build(identify, signed, work, "pilot", different, cert)
        reject_build(identify, *args, builds, checksum, signed)
        reject_build(identify, *args, builds)
        reject_build(identify, *args, None, checksum)
        sample(signed, [payload], b"other")
        reject_build(identify, *args, builds, checksum, previous)
        sample(signed, [])
        reject_build(identify, *args)
print("Build identity OK: embedded revision, distinct unsigned files, payload, previous APK and legacy fallback")
