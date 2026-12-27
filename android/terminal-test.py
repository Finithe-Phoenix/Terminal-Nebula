"""Black-box test: type into the visible app and inspect its accessibility tree.
No command receiver or test-only interface is exported by the APK.
"""
from pathlib import Path
import os
import re
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from screen_capture import capture, confirm_detached

evidence = Path("evidence")
package = "dev.nebula.terminal.debug"
component = f"{package}/dev.nebula.terminal.MainActivity"


def adb(*args):
    return subprocess.check_output(["adb", *args], timeout=25)


def dump():
    return capture(adb, evidence / "screen.xml")


def wait(pattern, field="content-desc"):
    for _ in range(5):
        for node in dump():
            if re.search(pattern, node.get(field, "")):
                return node
        time.sleep(.3)
    raise AssertionError(f"Missing {pattern} in " + (evidence / "screen.xml").read_text()[-8000:])


def tap(value, field="text"):
    node = wait("^" + re.escape(value) + "$", field)
    x, y, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((x + x2)//2), str((y + y2)//2))


def wait_for_terminal_focus():
    # The accessibility tree can contain the prompt before Android routes
    # input to our window. Never send the first command into another window.
    start = time.monotonic()
    with (evidence / "startup-focus.txt").open("w") as report:
        while time.monotonic() - start < 20:
            nodes = dump()
            prompt = any(
                node.get("package") == package and node.get("focused") == "true"
                and "nebula $" in node.get("content-desc", "") for node in nodes
            )
            state = adb("shell", "dumpsys", "window").decode(errors="replace")
            focused = [line for line in state.splitlines() if "mCurrentFocus=" in line]
            window = any(component in line for line in focused)
            elapsed = time.monotonic() - start
            print(f"probe_s={elapsed:.2f} prompt_focused={prompt} window_focused={window}",
                  file=report, flush=True)
            if prompt and window:
                return
            time.sleep(.25)
    raise AssertionError("No focused terminal at startup. See startup-focus.txt")


def type_line(command):
    print("Terminal input:", command, flush=True)
    adb("shell", "input text " + shlex.quote(command.replace(" ", "%s")))
    adb("shell", "input keyevent ENTER")
    time.sleep(.2)


def assert_two_tabs():
    tabs = [n.get("text") for n in dump() if re.fullmatch(r"sh  [0-9]+", n.get("text", ""))]
    assert tabs == ["sh  1", "sh  2"], tabs


def pid():
    type_line("echo PID-$$")
    value = wait(r"PID-\d+").get("content-desc")
    return re.findall(r"PID-(\d+)", value)[-1]


def foreground():
    services = adb("shell", "dumpsys", "activity", "services", package).decode()
    (evidence / "service.txt").write_text(services)
    assert "SessionService" in services and "isForeground=true" in services, services
    return services


def detached(label):
    confirm_detached(adb, foreground, package, evidence / (label + ".txt"))


def restore():
    button = wait("(?i)^restaurar$", "text")
    tap(button.get("text"))
    wait(r"nebula \$")


def reboot_emulator():
    # Only a dedicated ephemeral Actions runner may be rebooted.
    assert os.getenv("GITHUB_ACTIONS") == "true"
    assert adb("shell", "getprop ro.kernel.qemu").strip() == b"1"
    before = adb("shell", "cat /proc/sys/kernel/random/boot_id").strip()
    assert before
    adb("reboot")
    time.sleep(5)
    for _ in range(90):
        try:
            ready = adb("shell", "getprop sys.boot_completed").strip()
            after = adb("shell", "cat /proc/sys/kernel/random/boot_id").strip()
            if ready == b"1" and after and after != before:
                break
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
        time.sleep(2)
    else:
        raise AssertionError("Emulator did not reboot")
    adb("shell", "input keyevent KEYCODE_WAKEUP")
    adb("shell", "wm dismiss-keyguard")
    (evidence / "reboot.txt").write_text("Boot ID changed, Android ready.\n")


def save(label):
    (evidence / f"{label}.png").write_bytes(adb("exec-out", "screencap", "-p"))
    (evidence / f"{label}.xml").write_bytes((evidence / "screen.xml").read_bytes())


def files_ui(bundle):
    # Runs only inside offline_tools on the three ephemeral Actions emulators.
    wide = "--tablet" in sys.argv
    report = []

    def record(value):
        print(value, flush=True)
        report.append(value)
        (evidence / "files.txt").write_text("\n".join(report) + "\n")

    def text_wait(pattern):
        return wait(pattern, "text").get("text")

    def keyboard_down():
        if b"mInputShown=true" in adb("shell", "dumpsys input_method"):
            adb("shell", "input keyevent BACK")
            time.sleep(.6)

    def leave_detail():
        if not wide:
            tap("‹  Lista")

    def select_bundle():
        tap("Importar")
        entry = text_wait(r"(?i)^repo\.bundle(\.bin)?$")
        tap(entry)
        text_wait("Importar copia")
        tap(text_wait("(?i)^aceptar$"))

    def private(name):
        return adb("exec-out", "run-as", package, "cat", "files/offline/" + name)

    keyboard_down()
    if not wide:
        tap("Opciones", "content-desc")
    tap("Archivos")
    text_wait("^~/offline$")
    tap("check.py")
    text_wait(r'print\("neb"')
    save("files-preview")
    tap("Editar")
    wait("Editor de texto")
    adb("shell", "input text " + shlex.quote("#review"))
    keyboard_down()
    tap("Guardar")
    text_wait("Guardado · check.py")
    assert private("check.py") == b'print("neb" + "ula")\n#review'
    tap("Editar")
    wait("Editor de texto")
    adb("shell", "input text extra")
    keyboard_down()
    tap("Cancelar")
    tap(text_wait("(?i)^descartar$"))
    assert private("check.py") == b'print("neb" + "ula")\n#review'
    record("UTF-8 preview, saved a local edit and discarded a second edit")
    leave_detail()
    tap("repo.bundle")
    text_wait("Binario o texto no UTF-8")
    save("files-binary")
    tap("Exportar")
    button = text_wait("(?i)^(save|guardar)$")
    save("files-picker")
    tap(button)
    text_wait("Exportado ·")
    record("Android document picker exported the Git bundle")
    leave_detail()
    tap("Nuevo")
    tap("Carpeta")
    text_wait("Nueva carpeta")
    # Observe Android's actual EditText before committing the filesystem operation.
    field = wait(r"^android\.widget\.EditText$", "class")
    assert field.get("focused") == "true"
    adb("shell", "input text copia")
    field = wait("^copia$", "text")
    assert field.get("class") == "android.widget.EditText"
    save("files-name")
    tap(text_wait("(?i)^aceptar$"))
    tap("copia")
    text_wait("^~/offline/copia$")
    select_bundle()
    result = text_wait("Importado ·")
    name = result.split(" · ")[1]
    assert re.fullmatch(r"repo\.bundle(\.bin)?", name), name
    assert private("copia/" + name) == bundle
    save("files-import")
    record(f"Android picker imported {len(bundle)} bytes identical to original bundle")
    select_bundle()
    text_wait("Ya existe")
    assert private("copia/" + name) == bundle
    record("Duplicate import rejected, original unchanged")
    tap("Importar")
    text_wait(r"(?i)^repo\.bundle(\.bin)?$")
    adb("shell", "input keyevent BACK")
    text_wait("Selección cancelada")
    assert private("copia/" + name) == bundle
    record("Document selection cancelled, original unchanged")
    tap("‹  Terminal")
    wait(r"nebula \$")
    type_line("git bundle verify copia/" + name + " && echo copy-$?")
    wait("copy-0")
    record("Git in the original terminal verified the reimported bundle")
    # Exercise both SAF callbacks from the project-specific controller too.
    if wide:
        type_line("neb workspace save Muestra .")
        wait("Guardado Muestra")
        keyboard_down()
        tap("Proyectos")
        tap("Muestra")
        tap("Exportar TOML")
        tap(text_wait("(?i)^(save|guardar)$"))
        wait(r"nebula \$")
        time.sleep(1)
        type_line("mv ~/.nebula/workspaces/Muestra.toml original.toml && echo moved-$?")
        wait("moved-0")
        keyboard_down()
        tap("Proyectos")
        tap("Importar TOML")
        tap(text_wait(r"(?i)^Muestra\.toml$"))
        wait(r"nebula \$")
        time.sleep(1)
        restored = adb("exec-out", "run-as", package, "cat", "files/.nebula/workspaces/Muestra.toml")
        assert b'[[panes]]' in restored and restored == private("original.toml")
        record("Project menu exported and reimported the same TOML through Android DocumentsUI")


def offline_tools():
    # Never change the user's tool selection or create a repository on real hardware.
    if os.getenv("GITHUB_ACTIONS") != "true":
        return
    assert adb("shell", "getprop ro.kernel.qemu").strip() == b"1"
    import json
    import tempfile
    report = []

    def record(message):
        report.append(message)
        print(message, flush=True)
        (evidence / "offline.txt").write_text("\n".join(report) + "\n")

    def command(line, expected):
        type_line(line)
        wait(expected)
        record("OK " + line)

    def read_file(name):
        return adb("exec-out", "run-as", package, "cat", "files/offline/" + name)

    command("neb --version", "Git " + os.environ["GITHUB_SHA"][:12])
    record("NEBULA_REVISION_OK " + os.environ["GITHUB_SHA"])
    command("neb tool verify", "python OK")
    command("neb tool search py", r"python 3\.14\.11 · activo")
    command("neb tool version git", r"git 2\.56\.1 · activo")
    type_line("clear")
    command("neb tool remove git", "git 2.56.1 · retirado")
    command("neb linux --json --check git python3 > disabled.json; echo disabled-$?", "disabled-1")
    before = adb("exec-out", "run-as", package, "cat", "files/disabled.json")
    assert json.loads(before)["commands"] == {"git": None, "python3": "apk"}
    (evidence / "disabled.json").write_bytes(before)
    command("neb linux git --version; echo disabled-git-$?", "disabled-git-127")
    command("neb doctor disabled.jsonl", "tools ·")
    disabled = adb("exec-out", "run-as", package, "cat", "files/disabled.jsonl")
    assert b'"failed":"tools"' in disabled and b'"complete"' not in disabled
    (evidence / "doctor-disabled.jsonl").write_bytes(disabled)
    command("neb tool install git", "git 2.56.1 · activo")
    command("git --version", r"git version 2\.56\.1")
    command("python3 -V", r"Python 3\.14\.11")
    save("toolchain")
    type_line("clear")
    command("neb doctor ci.jsonl", "Doctor OK")
    report_path = evidence / "doctor.jsonl"
    report_path.write_bytes(adb("exec-out", "run-as", package, "cat", "files/ci.jsonl"))
    subprocess.run([sys.executable, "android/tools/check-doctor.py", str(report_path),
                    "--mode", "quick", "--arch", "x86_64"], check=True, timeout=10)
    save("doctor")
    # Load the reviewed fixture only on disposable emulators. Execute the
    # commands through the focused terminal, never through an exported Intent.
    command("neb linux --json > linux.json && echo catalog-$?", "catalog-0")
    inventory = adb("exec-out", "run-as", package, "cat", "files/linux.json")
    info = json.loads(inventory)
    assert set(info) == {"schema", "os", "arch", "commands"}
    assert info["schema"] == 1 and info["os"] == "android" and info["arch"] == "x86_64"
    assert info["commands"]["git"] == info["commands"]["python3"] == "apk"
    assert len(info["commands"]) >= 90 and set(info["commands"].values()) <= {"apk", "system", "toybox", None}
    (evidence / "linux.json").write_bytes(inventory)
    if info["commands"]["rev"]:
        command("echo nebula | neb linux rev", "aluben")
        record("NEBULA_REV_OK " + info["commands"]["rev"])
    script = Path("examples/linux.sh").read_bytes()
    subprocess.run(["adb", "shell", "-T", "run-as", package, "sh", "-c",
                    shlex.quote("set -C; cat > files/linux.sh")],
                   input=script, check=True, timeout=15)
    assert adb("exec-out", "run-as", package, "cat", "files/linux.sh") == script
    type_line("clear")
    command("sh linux.sh && echo native-$?", "native-0")
    wait("NATIVE-OK grep=1")
    save("native")
    assert adb("exec-out", "run-as", package, "cat", "files/nebula-linux-0429/destino/fallos") == b"FAIL API\nFAIL UI\n"
    record("NEBULA_NATIVE_OK grep=1 tar identical Git Python")
    script = Path("examples/equipo.sh").read_bytes()
    subprocess.run(["adb", "shell", "-T", "run-as", package, "sh", "-c",
                    shlex.quote("set -C; cat > files/equipo.sh")],
                   input=script, check=True, timeout=15)
    assert adb("exec-out", "run-as", package, "cat", "files/equipo.sh") == script
    command("sh equipo.sh preparar", "PREPARADO")
    script = Path("examples/estado.sh").read_bytes()
    subprocess.run(["adb", "shell", "-T", "run-as", package, "sh", "-c",
                    shlex.quote("set -C; cat > files/estado.sh")],
                   input=script, check=True, timeout=15)
    assert adb("exec-out", "run-as", package, "cat", "files/estado.sh") == script
    type_line("clear")
    command("sh estado.sh && echo state-$?", "state-0")
    for label, attempt, state, code in (
        ("lista", 0, "ready", None), ("previa", 1, "finished", 0),
        ("activa", 2, "running", None), ("final", 2, "finished", 17),
    ):
        raw = adb("exec-out", "run-as", package, "cat", f"files/nebula-estado-0430/{label}.json")
        report_state = json.loads(raw)
        duration = report_state["tasks"][0]["elapsed_ms"]
        assert duration is None if code is None else type(duration) is int and duration >= 0
        assert report_state == dict(schema=1, tasks=[dict(name="demo", attempt=attempt,
                                    state=state, exit_code=code, elapsed_ms=duration)])
        (evidence / f"status-{label}.json").write_bytes(raw)
    record("NEBULA_STATUS_OK ready finished=0 running finished=17")
    save("status")
    type_line("mkdir offline && cd offline")
    type_line("git init -b main")
    type_line("git config user.name Nebula")
    type_line("git config user.email test@example.invalid")
    type_line("neb edit check.py")
    wait("Esc men")
    type_line('print("neb" + "ula")')
    wait("print")
    save("editor")
    tap("Escape", "content-desc")
    wait("W guardar")
    adb("shell", "input text w")
    wait(r"nebula \$")
    assert read_file("check.py") == b'print("neb" + "ula")\n'
    record("Saved check.py using the Rust editor")
    command("python3 check.py | tr a-z A-Z", "NEBULA")
    command("python -c 'import sqlite3,json,math; print(math.factorial(8))'", "40320")
    command("python3 -c 'assert sum([1,2])==3' && echo unit-$?", "unit-0")
    command("git add check.py && git commit -m inicio", r"create mode 100644")
    command("git log --oneline -1", r"[0-9a-f]{7,} \(HEAD -> main\) inicio")
    command("echo back-$(git show HEAD:check.py | python3)", "back-nebula")
    save("git-local")
    type_line("git bundle create repo.bundle --all && echo export-$?")
    wait("export-0")
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp) / "repo.bundle"
        bundle.write_bytes(read_file("repo.bundle"))
        copy = Path(tmp) / "desktop"
        subprocess.run(["git", "clone", "-q", bundle, copy], check=True, timeout=20)
        subprocess.run(["git", "-C", copy, "fsck", "--full"], check=True, timeout=20)
        assert (copy / "check.py").read_bytes() == read_file("check.py")
        log = subprocess.check_output(["git", "-C", copy, "log", "-1", "--format=%H %s"]).decode().strip()
        assert re.fullmatch("[0-9a-f]{40} inicio", log)
        record("Android bundle cloned on Linux, fsck clean, script identical, commit " + log)
        files_ui(bundle.read_bytes())
    type_line("cd ..")
    type_line("clear")


def panels():
    # Use the emulator's hardware keyboard path while measuring the full grid.
    assert os.getenv("GITHUB_ACTIONS") == "true"
    assert adb("shell", "getprop ro.kernel.qemu").strip() == b"1"
    adb("shell", "settings put secure show_ime_with_hard_keyboard 0")
    time.sleep(1)
    if b"mInputShown=true" in adb("shell", "dumpsys input_method"):
        adb("shell", "input keyevent BACK")
    report = []

    def record(value):
        print(value, flush=True)
        report.append(value)
        (evidence / "panels.txt").write_text("\n".join(report) + "\n")

    def grid(n):
        for _ in range(5):
            nodes = [node for node in dump() if node.get("class") == "android.view.View"
                     and node.get("focusable") == "true" and node.get("package") == package]
            # Only the current pane accepts keyboard focus. The other terminal
            # surfaces are clickable for touch and accessibility.
            views = [node for node in ET.parse(evidence / "screen.xml").iter("node")
                     if node.get("class") == "android.view.View" and node.get("scrollable") == "true"
                     and node.get("package") == package]
            if len(views) == n and len(nodes) == 1 and sum(v.get("focused") == "true" for v in views) == 1:
                return views
        raise AssertionError(f"Expected {n} terminal views and exactly one focused pane")

    def box(v):
        return [int(i) for i in re.findall(r"\d+", v.get("bounds"))]

    def choose(action):
        tap("Paneles", "content-desc")
        tap(action)

    def rename(name):
        choose("Renombrar pestaña")
        wait("(?i)^guardar$", "text")
        adb("shell", "input text " + name)
        tap(wait("(?i)^guardar$", "text").get("text"))
        wait("^" + name + "$", "text")

    def focus(index):
        views = grid(4)
        x, y, end, bottom = box(views[index])
        adb("shell", f"input tap {(x+end)//2} {(y+bottom)//2}")
        assert grid(4)[index].get("focused") == "true"

    def read_pid(index):
        type_line(f"echo p{index}-$$")
        hit = wait(rf"p{index}-\d+")
        assert hit.get("focused") == "true"
        value = re.findall(rf"p{index}-(\d+)", hit.get("content-desc"))[-1]
        return value

    def drag(label, ax, ay):
        x, y, end, bottom = box(wait("^" + label + "$"))
        x, y = (x+end)//2, (y+bottom)//2
        adb("shell", f"input swipe {x} {y} {x+ax} {y+ay} 500")
        time.sleep(.5)

    rename("Backend")
    choose("Dos columnas")
    a, b = map(box, grid(2))
    assert a[2] < b[0] and a[1] == b[1]
    choose("Dos filas")
    a, b = map(box, grid(2))
    assert a[3] < b[1] and a[0] == b[0]
    choose("Cuadrícula 2 × 2")
    views = grid(4)
    names = ["Backend", "Pruebas", "Logs", "Docs"]
    lines = ["uname -sm", "echo test | tr a-z A-Z", "date -u", "pwd"]
    ids = []
    for i, (name, line) in enumerate(zip(names, lines)):
        focus(i)
        if i:
            rename(name)
        type_line("clear")
        type_line(line)
        ids.append(read_pid(i))
    assert len(set(ids)) == 4
    record(f"Four distinct PIDs in grid order: {ids}")
    views = grid(4)
    for i, view in enumerate(views):
        text = view.get("content-desc")
        assert f"p{i}-{ids[i]}" in text
        assert not any(f"p{k}-{ids[k]}" in text for k in range(4) if i != k)
    save("panels")
    # Four real PTYs wait concurrently. A wrong target consumes the wrong
    # sequence, and the expected process cannot produce its own response.
    for i in range(4):
        focus(i)
        type_line("python3 -c 'import sys,tty,termios;old=tty.setraw(0,termios.TCSANOW);"
                  f"print(77{i},sys.argv[1],flush=True);v=sys.stdin.buffer.read(3);"
                  "termios.tcsetattr(0,0,old);print(v.hex())' $$")
        wait(f"77{i} {ids[i]}")
    tap("Opciones", "content-desc")
    tap("Teclas de función")
    wait("^Enviar F4$", "content-desc")
    for i in (1, 3, 0, 2):
        focus(i)
        tap(f"Enviar F{i+1}", "content-desc")
        expected = f"1b4f5{i}"
        hit = wait(expected)
        assert hit.get("focused") == "true" and f"77{i} {ids[i]}" in hit.get("content-desc")
    for i, view in enumerate(grid(4)):
        assert re.findall("1b4f5[0-3]", view.get("content-desc")) == [f"1b4f5{i}"]
    save("function-keys")
    tap("Volver a teclas rápidas", "content-desc")
    record("Touch F1-F4 delivered 1b4f50, 1b4f51, 1b4f52, 1b4f53 to four distinct Python readers")
    drag("Ajustar columnas", 95, 0)
    drag("Ajustar filas", 0, 38)
    resized = grid(4)
    assert box(resized[0])[2] > box(views[0])[2] and box(resized[0])[3] > box(views[0])[3]
    dimensions = []
    for i in (0, 3):
        focus(i)
        type_line(f"echo size{i}-$(stty size)")
        output = wait(rf"size{i}-\d+ \d+").get("content-desc")
        dimensions.append(tuple(map(int, re.findall(rf"size{i}-(\d+) (\d+)", output)[-1])))
    assert all(a > b for a,b in zip(*dimensions))
    record(f"Independent PTY sizes after dragging, first and last: {dimensions}")
    save("resized")
    type_line("sleep 10; echo done-$$")
    choose("Ocultar panel")
    grid(3)
    time.sleep(10)
    wait("Docs, actividad nueva")
    save("hidden")
    choose("Añadir · Docs  #4")
    grid(4)
    wait("done-" + ids[3])
    assert read_pid(3) == ids[3]
    record("Hidden job completed with its original PID and activity badge")
    adb("shell", "settings put system accelerometer_rotation 0")
    adb("shell", "settings put system user_rotation 1")
    time.sleep(3)
    rotated = grid(4)
    assert box(rotated[1])[2] < box(resized[1])[2]
    for i in range(4):
        focus(i)
        assert read_pid(i) == ids[i]
    save("rotated-grid")
    record("All four PIDs and input targets retained after rotation")
    adb("shell", "settings put system user_rotation 0")
    time.sleep(2)
    tap("Opciones", "content-desc")
    tap("Desconectar")
    time.sleep(1)
    foreground()
    adb("shell", "am", "start", "-W", "-n", component)
    grid(4)
    assert read_pid(3) == ids[3]
    record("Live grid reattached")
    time.sleep(1)
    adb("shell", "am", "force-stop", package)
    adb("shell", "am", "start", "-W", "-n", component)
    restore()
    recovered = grid(4)
    assert box(recovered[0]) == box(resized[0])
    assert recovered[3].get("focused") == "true"
    for name in names:
        wait("^" + name + "$", "text")
    assert read_pid(3) not in ids
    save("restored-grid")
    record("Cold restore retained names, focus and divider positions in new shells")
    tap("Proyectos")
    tap("Guardar paneles actuales")
    wait("Guardar proyecto", "text")
    adb("shell", "input text Equipo")
    tap(wait("(?i)^guardar$", "text").get("text"))
    time.sleep(1)
    type_line("neb workspace list")
    wait("Equipo")
    type_line("neb workspace export Equipo equipo.toml")
    time.sleep(1)
    project = adb("shell", "run-as", package, "cat", "files/equipo.toml").decode()
    assert all(name in project for name in names) and project.count("[[panes]]") == 4
    assert 'dir = "backend"' in project and 'focus = 4' in project
    (evidence / "equipo.toml").write_text(project)
    tap("Proyectos")
    tap("Equipo")
    wait("Exportar TOML","text")
    save("project-preview")
    tap("Cancelar")
    record("UI save, CLI list and export of four named panes with focus, split ratios and folders")
    # Check Android's actual task mode, not only the emulator screen size.
    adb("shell", "settings put global enable_freeform_support 1")
    tap("Opciones", "content-desc")
    tap("Desconectar")
    time.sleep(2)
    result = adb("shell", "am", "start", "-W", "--windowingMode", "5", "-n", component)
    time.sleep(3)
    tasks = adb("shell", "dumpsys", "activity", "activities").decode()
    lines = [line for line in tasks.splitlines() if "Task{" in line and package in line]
    (evidence / "window.txt").write_text(result.decode() + "\n" + "\n".join(lines))
    if any("mode=freeform" in line for line in lines):
        windows = grid(4)
        assert all("nebula $" in v.get("content-desc") for v in windows), "Missing prompt in freeform"
        freeform = []
        for i in range(4):
            focus(i)
            freeform.append(read_pid(i))
        assert len(set(freeform)) == 4
        save("multiwindow")
        record(f"Android freeform task, four visible prompts and keyboard targets: {freeform}")
    else:
        raise AssertionError("Freeform task unavailable on this emulator")


def check_team(destination):
    if os.getenv("GITHUB_ACTIONS") != "true":
        return
    assert adb("shell", "getprop ro.kernel.qemu").strip() == b"1"
    type_line('sh "$HOME/equipo.sh" revisar && echo equipo-$?')
    wait("EQUIPO OK")
    wait("equipo-0")
    assert adb("exec-out", "run-as", package, "cat",
               "files/nebula-lab-0423/salida/veces.txt") == b"una\n"
    type_line('NEBULA_HOME="$HOME/nebula-estado-0430/datos" neb status demo --json > "$HOME/review.json" && echo review-$?')
    wait("review-0")
    raw = adb("exec-out", "run-as", package, "cat", "files/review.json")
    assert raw == (evidence / "status-final.json").read_bytes()
    assert adb("exec-out", "run-as", package, "cat", "files/nebula-estado-0430/veces") == b"una\n"
    (evidence / f"status-{destination}.json").write_bytes(raw)
    with (evidence / "offline.txt").open("a") as report:
        print(f"NEBULA_STATUS_RESTORED {destination} attempt=2 exit=17 once", file=report)
        print(f"NEBULA_TEAM_OK {destination} JSON schema 1 Git SQLite 0 0 17", file=report)
    type_line("clear")


wait_for_terminal_focus()
if "--session-check" in sys.argv:
    import session_check
    session_check.run(sys.modules[__name__])
    sys.exit()
if "--delivery" in sys.argv:
    import delivery
    delivery.run(sys.modules[__name__])
    sys.exit()
if "--journey" in sys.argv:
    import journey
    journey.run(sys.modules[__name__])
    sys.exit()
if "--idle" in sys.argv:
    import json
    import runpy
    if os.getenv("GITHUB_ACTIONS") != "true" or adb("shell", "getprop ro.kernel.qemu").strip() != b"1":
        raise RuntimeError("Only supported on disposable GitHub emulators")
    first = pid()
    foreground()
    idle = runpy.run_path("android/tools/idle.py")
    report = idle["measure"](first)
    wait_for_terminal_focus()
    type_line("echo AFTER-$$")
    wait(rf"AFTER-{first}\b")
    foreground()
    report["resumed"] = True
    (evidence / "idle.json").write_text(json.dumps(report, indent=2) + "\n")
    print("NEBULA_IDLE_OK", report["summary"])
    idle["output_load"](sys.modules[__name__], first, report)
    sys.exit()
offline_tools()
if "--tablet" in sys.argv:
    first = pid()
    tap("Apariencia", "content-desc")
    tap("Verde")
    tap("Noto Sans Mono")
    wait("Guardar", "text")
    save("appearance")
    tap("Guardar")
    wait("sh  1", "text")
    tap("Opciones", "content-desc")
    tap("Desconectar")
    time.sleep(1)
    foreground()
    adb("shell", "am", "start", "-W", "-n", component)
    wait("sh  1", "text")
    assert pid() == first
    tap("Apariencia", "content-desc")
    assert wait("^Verde$", "text").get("selected") == "true"
    assert wait("^Noto Sans Mono$", "text").get("checked") == "true"
    tap("Cancelar")
    tap("Nueva pestaña", "content-desc")
    wait("sh  2", "text")
    wait(r"nebula \$")
    check_team("tablet-tab-2")
    type_line("uname -sm")
    wait("Linux x86_64")
    type_line("mkdir -p backend && cd backend")
    type_line("neb new api")
    type_line("echo 'build ready' | tr a-z A-Z > status")
    type_line("neb run api cat status")
    wait("BUILD READY")
    type_line("neb list")
    wait("SESIÓN")
    if b"mInputShown=true" in adb("shell", "dumpsys input_method"):
        adb("shell", "input keyevent BACK")
        time.sleep(1)
        wait("BUILD READY")
    save("development")
    screen = wait("BUILD READY")
    x, y, end, bottom = map(int, re.findall(r"\d+", screen.get("bounds")))
    assert end - x > 1000 and bottom - y > 400
    adb("shell", "input", "tap", str(x+40), str(y+30))
    time.sleep(2)
    type_line("echo active-$(stty size)")
    wait(r"active-\d+ \d+")
    save("keyboard")
    panels()
    print("Tablet theme, scaled type, live PTY, retained settings and Linux tools OK")
    sys.exit(0)

type_line("neb --version")
wait(r"neb 0\.1\.0 \(x86_64\)")
type_line("echo neb0123456789abc | tr a-z A-Z")
wait("NEB0123456789ABC")
type_line("mkdir -p localdev && cd localdev")
type_line("echo task > input && neb new api")
type_line("cd ..")
type_line("neb run api tr a-z A-Z < localdev/input")
wait(r"TASK")
type_line("neb run api cat input | tr a-z A-Z > out")
type_line("cat out")
type_line("neb run api grep absent input")
try:
    wait(r"Código 1 · \d+ ms", "text")
except AssertionError:
    save("failed-status")
    type_line("echo observed-$?")
    dump()
    raise
type_line("echo code-$?")
wait("code-1")
type_line("neb list")
wait(r"SESIÓN")
type_line("echo result-$(cat out)")
wait("result-TASK")
wait(r"Código 0 · \d+ ms", "text")
save("tools")
if "--tools-only" in sys.argv:
    foreground()
    if os.getenv("GITHUB_ACTIONS") == "true":
        type_line("neb workspace save Equipo localdev . . .")
        wait("Guardado Equipo")
        type_line("cd localdev")
        type_line("echo once >> tally")
        time.sleep(2)
        reboot_emulator()
        adb("shell", "am", "start", "-W", "-n", component)
        wait("Sesiones interrumpidas", "text")
        wait("localdev", "text")
        save("restart")
        restore()
        type_line("cat input | tr a-z A-Z")
        wait("TASK")
        type_line("echo COUNT-$(wc -l < tally)")
        wait(r"COUNT- *1\b")
        save("reboot")
        check_team("phone-reboot")
    type_line("exit 17")
    wait("Salida 17", "text")
    if os.getenv("GITHUB_ACTIONS") == "true":
        if b"mInputShown=true" in adb("shell", "dumpsys input_method"):
            adb("shell", "input keyevent BACK")
            time.sleep(1)
        tap("Paneles", "content-desc")
        tap("Proyectos")
        tap("Equipo")
        tap("Abrir proyecto")
        wait(r"nebula \$")
        time.sleep(1)
        if b"mInputShown=true" in adb("shell", "dumpsys input_method"):
            adb("shell", "input keyevent BACK")
            time.sleep(1)
        nodes = dump()
        panes = [n for n in nodes if n.get("class") == "android.view.View" and n.get("scrollable") == "true"]
        assert len(panes) == 4 and sum(n.get("focused") == "true" for n in panes) == 1
        type_line("cat input")
        wait("task")
        save("project-reboot")
        print("Four-pane workspace opened from catalog after emulator reboot")
    print("Android 10 native tool, redirection, saved directory, exit and foreground OK")
    sys.exit(0)

type_line("uname -s")
wait(r"\bLinux\b")
type_line("tty")
wait("/dev/pts/")
type_line("mkdir project && cd project")
type_line("echo android | tr a-z A-Z > result")
type_line("cat result")
wait(r"ANDROID")
type_line("pwd")
wait("/files/project")
type_line("stty size")
wait(r"\b\d+ \d+\b")
save("terminal")
type_line("sleep 60")
tap("^C")
wait(r"Código 130 · \d+ ms", "text")
save("interrupt-status")
type_line("echo $((6*7))")
wait(r"\b42\b")
tap("Nueva pestaña", "content-desc")
wait(r"[$#]")
type_line("echo $((7*9))")
wait(r"\b63\b")
second = pid()
check_team("phone-tab-2")
tap("sh  1")
type_line("cat result")
wait("ANDROID")
save("tabs")
adb("shell", "settings put system accelerometer_rotation 0")
adb("shell", "settings put system user_rotation 1")
time.sleep(2)
assert_two_tabs()
type_line("echo $((21*3+2))")
wait(r"\b65\b")
type_line("cat result")
wait("ANDROID")
assert_two_tabs()
save("landscape")
adb("shell", "settings put system user_rotation 0")
time.sleep(2)
first = pid()
assert first != second
adb("shell", "input keyevent HOME")
time.sleep(1)
foreground()
adb("shell", "am", "start", "-W", "-n", component)
wait(f"PID-{first}")
type_line("sleep 12; echo ALIVE-$$")
tap("Opciones", "content-desc")
tap("Desconectar")
detached("detached")
adb("shell", "input keyevent KEYCODE_SLEEP")
time.sleep(3)
power = adb("shell", "dumpsys", "power").decode()
wakefulness = [line.strip() for line in power.splitlines() if "mWakefulness=" in line]
(evidence / "power.txt").write_text("\n".join(wakefulness))
assert re.search("mWakefulness=(Asleep|Dozing)", power), wakefulness
adb("shell", "input keyevent KEYCODE_WAKEUP")
adb("shell", "wm dismiss-keyguard")
time.sleep(10)
foreground()
adb("shell", "am", "start", "-W", "-n", component)
wait(f"ALIVE-{first}")
assert_two_tabs()
type_line("echo BACK-$$")
wait(f"BACK-{first}")
type_line("cat result")
wait("ANDROID")
save("reattached")
tap("sh  2")
type_line("echo AGAIN-$$")
wait(f"AGAIN-{second}")
save("second")
(evidence / "lifecycle.txt").write_text(
    f"Foreground PTYs before and after HOME, detach, sleep, wake and relaunch: {first}, {second}\n")
tap("sh  1")
type_line("exit 17")
wait("Salida 17", "text")
tap("Nueva pestaña", "content-desc")
wait(r"nebula \$")
type_line("cd project")
third = pid()
tap("sh  2")
type_line("cd localdev")
type_line("echo once >> tally")
time.sleep(2)
tap("Opciones", "content-desc")
tap("Diagnóstico PTY")
wait("20/20 · PTY OK", "text")
wait("/dev/pts/", "text")
save("diagnostic")
adb("shell", "am", "force-stop", package)
adb("shell", "am", "start", "-W", "-n", component)
wait("Sesiones interrumpidas", "text")
save("interrupted")
for marker in ("Salida 17", "project", "localdev"):
    wait(marker, "text")
restore()
tabs = [n.get("text") for n in dump() if re.fullmatch(r"(sh|Fin)  [0-9]+", n.get("text", ""))]
assert tabs == ["sh  2", "sh  3"], tabs
assert pid() not in (first, second, third)
type_line("cat input | tr a-z A-Z")
wait("TASK")
type_line("echo COUNT-$(wc -l < tally)")
wait(r"COUNT- *1\b")
save("recovered")
tap("sh  3")
type_line("cat result")
wait("ANDROID")
type_line("neb run api cat input | tr a-z A-Z")
wait("TASK")
save("restored-third")
type_line("mkdir empty && cd empty")
time.sleep(2)
adb("shell", "am", "force-stop", package)
adb("shell", "run-as", package, "rmdir", "files/project/empty")
adb("shell", "am", "start", "-W", "-n", component)
wait("empty", "text")
restore()
type_line("test $PWD = $HOME && echo HOME-$((7*8))")
wait("HOME-56")
save("missing")
tap("Opciones", "content-desc")
wait("^Detener sesiones$", "text")
save("session-controls")
tap("Detener sesiones")
button = wait("(?i)^detener$", "text")
tap(button.get("text"))
time.sleep(2)
assert "SessionService" not in adb("shell", "dumpsys", "activity", "services", package).decode()
print("Android terminal: PTYs, rotation, foreground reconnect, interruption, files and stop OK")
