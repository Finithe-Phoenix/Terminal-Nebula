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

evidence = Path("evidence")
package = "dev.nebula.terminal.debug"
component = f"{package}/dev.nebula.terminal.MainActivity"


def adb(*args):
    return subprocess.check_output(["adb", *args], timeout=25)


def dump():
    adb("shell", "uiautomator dump /sdcard/nebula.xml")
    data = adb("exec-out", "cat", "/sdcard/nebula.xml")
    (evidence / "screen.xml").write_bytes(data)
    return list(ET.fromstring(data).iter("node"))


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


def restore():
    button = wait("(?i)^restaurar$", "text")
    tap(button.get("text"))
    wait(r"nebula \$")


def reboot_emulator():
    # Only the dedicated ephemeral API 29 Actions runner may be rebooted.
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


wait(r"[$#]")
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
    type_line("exit 17")
    wait("Salida 17", "text")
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
time.sleep(1)
service = foreground()
assert "hasBound=true" not in service, service
# dumpsys activity activities also prints historical transitions. Only inspect
# actual activity instances listed in the task stacks.
active = adb("shell", "dumpsys", "activity", "top").decode()
records = re.findall(r"(?m)^\s*ACTIVITY [^\n]+", active)
(evidence / "detached.txt").write_text("\n".join(records))
assert records and not any(package in row for row in records), records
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
tap("Detener sesiones")
button = wait("(?i)^detener$", "text")
tap(button.get("text"))
time.sleep(2)
assert "SessionService" not in adb("shell", "dumpsys", "activity", "services", package).decode()
print("Android terminal: PTYs, rotation, foreground reconnect, interruption, files and stop OK")
