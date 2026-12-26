"""Continue an offline Android journey through SFTP, clean restore and in-place update."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import secrets
import sys
import tempfile
import time
from types import SimpleNamespace

import journey

PACKAGE = "dev.nebula.terminal.debug"
TOOLS = Path(__file__).resolve().parent / "tools"
PRIOR = journey.APK.parents[1] / "prior"
SCRIPT = (journey.DRAFT + "\nassert sum([20,22]) == 42\n").encode()
FILES = ("repo/check.py", "repo/received.py", "repo/unit.py", "repo/once",
         "clock/once", "clock/stop", "clock/tasks.json", "clock/ticks")
STAGES = ("source", "restored", "updated")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError("Invalid delivery evidence: " + reason)


def tool(name):
    return SimpleNamespace(**runpy.run_path(str(TOOLS / (name + ".py"))))


def check_pair(pair, old_hash, new_hash):
    old, new = pair["baseline"], pair["candidate"]
    require(tool("check-update").compare(old, new) == pair and pair["same_signer"] is True,
            "update metadata")
    require(new["package"] == PACKAGE and new["debug"] is True and "x86_64" in new["abis"]
            and re.fullmatch("[0-9a-f]{64}", new["certificate_sha256"])
            and old["version_code"] == 13 and old_hash != new_hash
            and old["apk_sha256"] == old_hash and new["apk_sha256"] == new_hash, "update pair")


def verify(result, offline, pair, old_hash, new_hash, revision):
    check_pair(pair, old_hash, new_hash)
    local = json.loads(offline)
    journey.verify(local, new_hash, revision)
    require(result["protocol"] == "android-delivery-v1" and result["journey"] == sha(offline)
            and local["version"] == pair["candidate"]["version_name"], "local run")
    require(result["git_commits"] == 2 and result["network"] == "connected"
            and result["ssh"] == "matched" and result["transfer"] == [sha(SCRIPT)] * 3,
            "Git, host identity or SFTP")
    archive = result["archive"]
    require(type(archive["bytes"]) is int and archive["bytes"] > len(SCRIPT)
            and re.fullmatch("[0-9a-f]{64}", archive["sha256"])
            and archive["survived"] is True and result["clean_install"] is True, "external copy")
    require(result["installed"] == [new_hash, old_hash, new_hash]
            and result["uid_preserved"] is True, "installation sequence")
    snapshots = result["files"]
    require(set(snapshots) == set(STAGES) and set(snapshots["source"]) == set(FILES)
            and all(snapshots[stage] == snapshots["source"] for stage in STAGES), "file set")
    for name, digest in snapshots["source"].items():
        require(re.fullmatch("[0-9a-f]{64}", digest), "file digest")
        if name.endswith(".py"):
            require(digest == sha(SCRIPT), "committed Python source")
        if name.endswith("/once"):
            require(digest == sha(b"one\n"), "command replay")
    require(result["opened"] == [dict(stage=s, folders=["repo", "clock"], palette="GREEN",
                                      active_ssh=False, python_exit=0)
                                for s in STAGES[1:]], "workspace and preferences")


def transfer(ui, ssh):
    ui.adb("shell", "cmd connectivity airplane-mode disable")
    ui.adb("shell", "svc data enable")
    ui.adb("shell", "svc wifi enable")
    # Use the same portrait size as the backup test so all actions are visible.
    ui.adb("shell", "wm size 1100x1500")
    time.sleep(4)
    for _ in range(30):
        state = ui.adb("shell", "dumpsys connectivity")
        if re.search(rb"Active default network:\s*\d+\b", state):
            break
        time.sleep(1)
    else:
        raise RuntimeError("Android did not regain its default network")
    ui.wait_for_terminal_focus()
    user = pwd.getpwuid(os.getuid()).pw_name
    digest = sha(SCRIPT)
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
        root = Path(tmp)
        with ssh.server(root, user) as (server, fingerprint):
            ssh.enroll(root, server, fingerprint, user)
            ssh.tap("Enviar por SFTP")
            ssh.fill("Origen local", "repo/check.py")
            ssh.fill("Destino remoto", "committed.py")
            ssh.tap("Enviar archivo")
            ssh.wait(digest)
            remote = (root / "data/committed.py").read_bytes()
            require(remote == SCRIPT, "server content")
            ssh.screenshot("sent")
            ssh.tap("Volver al perfil")
            ssh.tap("Recibir por SFTP")
            ssh.fill("Destino local", "repo/received.py")
            ssh.fill("Origen remoto", "committed.py")
            ssh.tap("Recibir archivo")
            ssh.wait(digest)
            received = ui.adb("shell", "-T", "run-as", PACKAGE, "cat", "files/repo/received.py")
            require(received == remote, "downloaded bytes")
            ssh.screenshot("received")
            ssh.tap("Cerrar")
    ui.wait_for_terminal_focus()
    return [digest, sha(remote), sha(received)]


def snapshot(ui, prefix):
    if prefix:
        names = ui.adb("shell", "run-as", PACKAGE, "find", "files/" + prefix.rstrip("/"),
                       "-type", "f").decode().splitlines()
        require(sorted(names) == sorted("files/" + prefix + name for name in FILES), "restored paths")
    return {name: sha(ui.adb("shell", "-T", "run-as", PACKAGE, "cat", "files/" + prefix + name))
            for name in FILES}


def open_project(ui, backup, stage):
    # The SSH profile was deliberately excluded. Neither trust nor commands
    # from the first installation should be applied to the restored project.
    require(not backup.private("test -s shared_prefs/ssh-profiles-v1.xml && echo active || true").strip(),
            "active SSH profile")
    require(b"GREEN" in backup.private("cat shared_prefs/appearance.xml"), "palette")
    project = backup.private("cat files/.nebula/workspaces/Equipo.toml")
    require(project.count(b"[[panes]]") == 2 and b"startup" not in project
            and all(b"Copia-Equipo/" + d in project for d in (b"repo", b"clock")), "project metadata")
    backup.projects()
    backup.tap("Equipo")
    backup.tap("Abrir proyecto")
    folders = []
    for index, name in enumerate(["repo", "clock"], 1):
        ui.tap("Panel " + str(index))
        ui.wait_for_terminal_focus()
        ui.type_line("echo " + stage + "-${PWD#$HOME/}")
        view = ui.wait(stage + r"-Copia-Equipo/" + name + r"\b")
        require(view.get("focused") == "true", "pane focus")
        folders.append(name)
        if index == 1:
            ui.type_line("cmp check.py received.py && python3 received.py && echo " + stage + "-test-$?")
            ui.wait(stage + "-test-0")
    ui.save("project-" + stage)
    return dict(stage=stage, folders=folders, palette="GREEN", active_ssh=False, python_exit=0)


def disposable(ui):
    require(__debug__ and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("NEBULA_JOURNEY") == "true" and os.getuid() != 0
            and ui.package == PACKAGE and ui.adb("shell", "getprop ro.kernel.qemu").strip() == b"1"
            and ui.adb("shell", "getprop ro.build.version.sdk").strip() == b"35", "disposable API 35")


def run(ui):
    disposable(ui)
    offline = (ui.evidence / "journey.json").read_bytes()
    revision = os.environ["GITHUB_SHA"]
    candidate, base = journey.APK, PRIOR / "app-debug.apk"
    new_hash, old_hash = sha(candidate.read_bytes()), sha(base.read_bytes())
    pair = json.loads((PRIOR / "compatibility.json").read_bytes())
    check_pair(pair, old_hash, new_hash)
    journey.verify(json.loads(offline), new_hash, revision)
    upgrade, ssh, backup = [tool(name) for name in ("upgrade-test", "ssh-test", "backup-test")]
    source_uid = upgrade.verify_installed(pair["candidate"])
    result = dict(protocol="android-delivery-v1", journey=sha(offline), installed=[new_hash],
                  opened=[], files={})
    ui.type_line("echo 'assert sum([20,22]) == 42' >> check.py")
    ui.type_line("git -c user.name=CI -c user.email=ci@example.invalid commit -am second")
    ui.type_line("echo commits-$(git rev-list --count HEAD)")
    ui.wait(r"commits-2\b")
    ui.type_line("git show HEAD:check.py > unit.py && cmp check.py unit.py && python3 unit.py && echo rev-$?")
    ui.wait("rev-0")
    require(ui.adb("shell", "-T", "run-as", PACKAGE, "cat", "files/repo/unit.py") == SCRIPT,
            "second commit")
    ui.save("second-commit")
    result["git_commits"] = 2
    result["transfer"] = transfer(ui, ssh)
    result.update(network="connected", ssh="matched")
    ui.type_line("cd && neb workspace save Equipo repo clock")
    ui.wait("Guardado Equipo")
    ui.tap("Apariencia", "content-desc")
    ui.tap("Verde")
    ui.tap("Guardar")
    ui.wait_for_terminal_focus()
    result["files"]["source"] = snapshot(ui, "")
    backup.TRANSFER.mkdir(mode=0o700)
    backup.copies()
    backup.tap("Crear copia")
    backup.tap("Equipo")
    backup.wait(r"^8 archivos .*2 paneles")
    backup.wait("Apariencia · Verde")
    phrase = secrets.token_hex(16)
    external, encrypted = backup.export(phrase)
    require(SCRIPT not in encrypted and b"repo/check.py" not in encrypted, "plaintext in export")
    # Only remove this job's fresh debug install after a verified export.
    disposable(ui)
    require(source_uid.isdecimal() and source_uid == upgrade.verify_installed(pair["candidate"]),
            "original installation changed")
    backup.verify_transfer(external)
    require("Success" in upgrade.adb("uninstall", PACKAGE), "remove test fixture")
    require("Success" in upgrade.adb("install", base), "baseline install")
    uid = upgrade.verify_installed(pair["baseline"])
    result["installed"].append(old_hash)
    backup.verify_transfer(external)
    result["archive"] = dict(bytes=len(encrypted), sha256=sha(encrypted), survived=True)
    backup.private("test ! -e files/repo && test ! -e files/Copia-Equipo && test ! -e files/.nebula/workspaces/Equipo.toml")
    result["clean_install"] = True
    backup.launch()
    backup.copies()
    backup.open_copy(phrase)
    del phrase
    backup.wait("Revisar restauración")
    backup.wait(r"^8 archivos .*2 paneles")
    backup.tap("Aplicar la apariencia de la copia")
    backup.tap("Restaurar proyecto")
    backup.wait("^Proyecto restaurado$")
    backup.tap("Volver a la terminal")
    ui.wait_for_terminal_focus()
    for stage in STAGES[1:]:
        if stage == "updated":
            time.sleep(2)
            require("Success" in upgrade.adb("install", "-r", candidate), "in-place update")
            require(uid.isdecimal() and uid == upgrade.verify_installed(pair["candidate"]), "same UID")
            result["uid_preserved"] = True
            result["installed"].append(new_hash)
            ui.adb("shell", "am", "start", "-W", "-n", ui.component)
            backup.wait("Sesiones interrumpidas")
            backup.click(backup.wait("(?i)^desde cero$"))
            ui.wait_for_terminal_focus()
        result["opened"].append(open_project(ui, backup, stage))
        files = snapshot(ui, "Copia-Equipo/")
        require(files == result["files"]["source"], stage + " file mismatch")
        result["files"][stage] = files
        print(stage, "two panes, eight file hashes, Green, Python OK", flush=True)
    verify(result, offline, pair, old_hash, new_hash, revision)
    for name, value in [("delivery", result), ("compatibility", pair)]:
        (ui.evidence / (name + ".json")).write_text(json.dumps(value, indent=2) + "\n")
    print("NEBULA_DELIVERY_OK", flush=True)


if __name__ == "__main__":
    folder, current, previous, commit = sys.argv[1:]
    evidence = Path(folder)
    verify(json.loads((evidence / "delivery.json").read_bytes()), (evidence / "journey.json").read_bytes(),
           json.loads((evidence / "compatibility.json").read_bytes()), sha(Path(previous).read_bytes()),
           sha(Path(current).read_bytes()), commit)
    print("Local journey, SFTP, clean restore and update evidence OK")
