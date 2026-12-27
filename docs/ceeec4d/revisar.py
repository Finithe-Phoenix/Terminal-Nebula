"""Recalcula los datos de GitHub Actions para la revisión ceeec4d sin conexión."""
from pathlib import Path
import hashlib
import json
import math
import re
import runpy
import statistics
import argparse

BASE = Path(__file__).resolve().parent
DATA = BASE/"datos"
SRC = BASE if (BASE/"android"/"tools").is_dir() else BASE.parents[1]
COMMIT = "ceeec4dab5564cbf43ed9e3051aaab0d50fe3b86"
BENCH = "938d421bf6c3daf11cd1db0ca690b936534ada6392d918ae2e1ad89ec6cce0ed"
TEST = "c19dbca1f3acb4f556c69ec3462aad0005e1fb39cce46429b7a80e4917f6f2e1"
DEBUG = "d08e33ef1d0e371020250af643ac04f358836718aae117c4a16fa0fbffad9bc7"
APP = BASE/"app-benchmark.apk"
PROBE = BASE/"app-benchmark-androidTest.apk"


def require(ok, message="Muestras incompletas o identidad incompatible"):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def load(name):
    return runpy.run_path(str(SRC/"android"/(name+".py")))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_files():
    require(digest(APP) == BENCH and digest(PROBE) == TEST, "APK distinta a la del ensayo")
    load("tools/check-revision")["revision"](APP, COMMIT)


def dist(values):
    return dict(n=len(values), median=statistics.median(values),
                p95=sorted(values)[math.ceil(len(values)*.95)-1])


def inspect_latency(text, variant):
    result = load("tools/latency")["summary"](text, variant)
    require(result["scroll"]["matching_images"] == 6)
    for item in ("history", "screen"):
        row = result["scroll"][item]
        require(row["merged"] >= 0 and row["lost_reports"] >= 0)
    def series(name):
        match, = re.findall("^echo_cached"+name+"_ns=([0-9,]+)$", text, re.M)
        return list(map(int, match.split(",")))
    raw = list(zip(*(series(s) for s in ("_ready","_received","_applied","_predraw","")), strict=True))
    require(len(raw)==32 and all(list(r)==sorted(r) for r in raw))
    # Paired offsets for a single keystroke. Do not subtract separate percentiles.
    return dict(**result, breakdown={
        "ready_to_commit_ms":dist([(r[-1]-r[0])/1e6 for r in raw]),
        "ready_under_16":sum(r[0]<16000000 for r in raw),
        "echo_under_16":sum(r[-1]<16000000 for r in raw),
        "pairs_ms":[[n/1e6 for n in r] for r in raw]
    })


def review(*, records_only=False):
    if not records_only:
        check_files()
    ci = read(DATA/"ci.json")
    require(ci["commit"]==COMMIT and ci["run"]==52062263387 and len(ci["jobs"])==25)
    require(all(j["conclusion"]=="success" for j in ci["jobs"]))
    origins=read(DATA/"origen.json")
    require(len({r["id"] for r in origins})==14 and all(r["workflow_run"]["id"]==ci["run"]
            and r["workflow_run"]["head_sha"]==COMMIT for r in origins))
    results=dict(commit=COMMIT,run=ci["run"],hardware=False,arch="x86_64",api={})
    path=DATA/"startup.json"
    start=read(path)
    require(start["abi"]=="x86_64" and int(start["api"])==35 and start["protocol"]=="key-shape-v2")
    require(start["apk_sha256"]==BENCH and start["commit"]==COMMIT)
    startup=load("tools/startup")
    if records_only:
        result=startup["confirmed_key_summary"](start["samples"])
        require(result == start["summary"])
    else:
        result=startup["review"](path,APP,COMMIT)
    results["launches"]=len(start["samples"])
    results["startup"]=result
    for folder,variant,checksum in (("latency","benchmark",BENCH),("debugperf","debug",DEBUG)):
        base=DATA/folder
        timing=inspect_latency((base/"performance.txt").read_text(), variant)
        related={k:v for k,v in timing.items() if k!="breakdown"}
        require(dict(**related,commit=COMMIT,apk_sha256=checksum)==read(base/"latency.json"))
        check=load("tools/check-metrics")["validate"]
        check(read(base/"collector-smoke.json"),"smoke",checksum,COMMIT,variant)
        results[variant]=timing
    idle=load("tools/idle")
    verify=load("session_check")["verify"]
    for api in (29,35):
        base=DATA/f"api{api}"
        record=read(base/"idle.json")
        require(record["commit"]==COMMIT and record["api"]==api and record["abi"]=="x86_64")
        require(record["apk_sha256"]==DEBUG and record["resumed"] is True and record["protocol"]==idle["protocol"])
        measured=idle["summary"](record["samples"],record["ticks_per_second"])
        require(record["summary"]==measured)
        output=idle["load_summary"](record,read(base/"load.json"),(base/"lines.jsonl").read_bytes())
        sessions=verify(read(base/"session.json"),(base/"session.jsonl").read_bytes(),DEBUG,COMMIT,api)
        capacity=(base/"twenty.txt").read_text()
        history=(base/"history.txt").read_text()
        restore=(base/"restore.txt").read_text()
        require("NEBULA_CAPACITY_OK" in capacity and "independent_ptys=20 unique_pids=20" in capacity
                and "same_pid_and_variable=20" in capacity and "independent_matches=20" in capacity)
        require("NEBULA_LONG_HISTORY_OK" in history and "scroll=500 reattached=true status_return=true same_pid=true" in history)
        require("NEBULA_RESTORE_20_OK" in restore and "restored_folders=20 fresh_shells=20" in restore
                and "replayed_commands=0" in restore)
        def num(text, name):
            value, = re.findall(r"\b"+name+r"=(\d+)\b",text)
            return int(value)
        results["api"][str(api)]=dict(idle=measured,load=output,sessions=sessions,restored=20,
            pss20_kib=num(capacity,"pss_20_kib"),history_offset=num(history,"initial_offset"))
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solo-datos", action="store_true",
                        help="Recalcula registros archivados sin comprobar instaladores locales.")
    args=parser.parse_args()
    result=review(records_only=args.solo_datos)
    result["apk_files_verified"]=not args.solo_datos
    print(json.dumps(result,indent=2,allow_nan=False))
