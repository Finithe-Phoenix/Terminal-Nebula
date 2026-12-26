"""Check the offline-to-delivery evidence contract without launching Android."""
from copy import deepcopy
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "android"))
import delivery as d

offline = (root / "docs/ac233d0/journey.json").read_bytes()
local = json.loads(offline)
pair = json.loads((root / "docs/f2a92ef/compatibility.json").read_bytes())
pair["candidate"]["apk_sha256"] = local["apk"]
old = pair["baseline"]["apk_sha256"]
new = local["apk"]
script = d.sha(d.SCRIPT)
files = {path: d.sha(d.SCRIPT if path.endswith(".py") else b"one\n") for path in d.FILES}
result = dict(protocol="android-delivery-v1", journey=d.sha(offline), git_commits=2,
              network="connected", ssh="matched", transfer=[script]*3,
              archive=dict(bytes=999, sha256="9"*64, survived=True), clean_install=True,
              installed=[new, old, new], uid_preserved=True,
              files={s:files.copy() for s in d.STAGES},
              opened=[dict(stage=s, folders=["repo", "clock"], palette="GREEN",
                           active_ssh=False, python_exit=0) for s in ("restored", "updated")])
d.verify(result, offline, pair, old, new, local["commit"])


def reject(report=result, source=offline, meta=pair, previous=old, current=new):
    try:
        d.verify(report, source, meta, previous, current, local["commit"])
    except ValueError:
        return
    raise AssertionError("Contradictory delivery report accepted")


reject(source=offline+b" ")
reject(previous=new)
reject(current=old)
for path, value in [
    (("git_commits",), 1), (("network",), "offline"), (("ssh",), "unknown"),
    (("transfer", 1), "0"*64), (("transfer", 2), "1"*64), (("archive", "bytes"), 0),
    (("archive", "survived"), False), (("archive", "sha256"), "invalid"),
    (("clean_install",), False), (("uid_preserved",), False), (("installed", 2), old),
    (("files", "updated", "repo/check.py"), "b"*64),
    (("files", "restored", "clock/once"), "c"*64),
    (("files", "source", "repo/.git/config"), "f"*64),
    (("opened", 1, "palette"), "BLUE"), (("opened", 0, "active_ssh"), True),
    (("opened", 1, "python_exit"), 1), (("opened", 0, "folders"), ["repo"])
]:
    row = deepcopy(result)
    field = row
    for key in path[:-1]:
        field = field[key]
    field[path[-1]] = value
    reject(row)
for field, value in [("certificate_sha256", "0"*64), ("package", "dev.nebula.terminal"),
                     ("version_code", 13), ("version_name", "different")]:
    meta = deepcopy(pair)
    meta["candidate"][field] = value
    reject(meta=meta)
print("Delivery evidence OK: rejected 25 inconsistent reports")
