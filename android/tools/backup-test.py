"""Exercise DocumentsUI, a clean reinstall and a second ephemeral Actions emulator."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

PKG = "dev.nebula.terminal.debug"
APK = "android/app/build/outputs/apk/debug/app-debug.apk"
BASE = Path("evidence")
if os.environ.get("GITHUB_ACTIONS") != "true" or not os.environ.get("RUNNER_TEMP"):
    raise SystemExit("Only for disposable GitHub Actions emulators")
TRANSFER = Path(os.environ["RUNNER_TEMP"]) / "nebula-transfer"


def adb(*args):
    return subprocess.check_output(["adb", *args], timeout=45)


if adb("shell", "getprop ro.kernel.qemu").strip() != b"1":
    raise SystemExit("Refusing to modify a physical device")
API = int(adb("shell", "getprop ro.build.version.sdk"))
if API not in (29, 35):
    raise SystemExit("Unexpected emulator version")


def record(s):
    print(s, flush=True)
    with (BASE / f"backup-{API}.txt").open("a") as f:
        print(s, file=f)


def nodes():
    try:
        adb("shell", "uiautomator dump /sdcard/nb.xml")
    except subprocess.CalledProcessError as failure:
        if failure.returncode != 137:
            raise
        # The emulator killed the read-only UI inspector. Retry the dump
        # once, never the operation (save, restore, install or uninstall).
        record("UI inspector killed (137), requesting one fresh tree.")
        time.sleep(1)
        adb("shell", "uiautomator dump /sdcard/nb.xml")
    return list(ET.fromstring(adb("exec-out", "cat", "/sdcard/nb.xml")).iter("node"))


def wait(pattern, attr="text", index=0):
    for _ in range(9):
        tree = nodes()
        matches = [n for n in tree if re.search(pattern, n.get(attr, ""))]
        if len(matches) > index:
            return matches[index]
        time.sleep(.4)
    labels = [n.get("text") for n in tree if n.get("text") and n.get("password") != "true"
              and n.get("class") != "android.widget.EditText"]
    raise AssertionError((pattern, labels[:24]))


def click(node):
    x, y, xx, yy = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((x + xx)//2), str((y + yy)//2))


def tap(label, attr="text"):
    click(wait("^" + re.escape(label) + "$", attr))


def password(value, index=0):
    click(wait(r"^android\.widget\.EditText$", "class", index))
    # The synthetic passphrase stays in the disposable runner's private directory.
    result = subprocess.run(["adb", "shell", "input", "text", value],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
    if result.returncode:
        raise RuntimeError("Unable to enter test passphrase")


def hide_ime():
    # Never send Back on API 29. Its input_method service can report an old
    # IME while the app window has already regained focus.
    if API >= 35 and b"mInputShown=true" in adb("shell", "dumpsys input_method"):
        adb("shell", "input keyevent BACK")
        time.sleep(.6)


def private(command):
    return adb("shell", f"run-as {PKG} sh -c " + shlex.quote(command))


def launch():
    if API >= 33:
        adb("shell", "pm grant " + PKG + " android.permission.POST_NOTIFICATIONS")
    adb("shell", "am start -W -n " + PKG + "/dev.nebula.terminal.MainActivity")
    wait(r"nebula \$", "content-desc")


def projects():
    tap("Paneles", "content-desc")
    tap("Proyectos")


def copies():
    projects()
    tap("Copias cifradas")


def choose():
    tap("Restaurar copia")
    pattern = r"^Nebula-Equipo\.age(?:\.bin)?$"
    time.sleep(1)
    tree = nodes()
    if not any(re.match(pattern, n.get("text", "")) for n in tree):
        click(wait("(?i)show roots|show navigation drawer|mostrar raíces|mostrar navegación", "content-desc"))
        click(wait("(?i)^(downloads|descargas)$"))
    click(wait(pattern))
    wait("^Abrir copia$")


def open_copy(phrase):
    choose()
    password(phrase)
    hide_ime()
    tap("Verificar copia")


def blob_digest(path):
    # Keep the private fixture on the device. A truncated exec-out stream
    # used to look like a failure of the restore operation.
    assert int(private("wc -c < " + shlex.quote(path))) == 1025 * 1024
    value = private("sha256sum " + shlex.quote(path)).decode().split()[0]
    assert re.fullmatch("[0-9a-f]{64}", value)
    return value


def verify_transfer(path):
    # adb pull checks the transfer protocol. Also compare the actual file on
    # each emulator to the single copy retained in the private runner folder.
    actual = adb("shell", "sha256sum", path).decode().split()[0]
    expected = hashlib.sha256((TRANSFER/"Nebula-Equipo.age").read_bytes()).hexdigest()
    assert actual == expected, "External document differs from the runner copy"


def create(phrase):
    TRANSFER.mkdir(mode=0o700)
    (TRANSFER/"pass").write_text(phrase)
    # No SSH key or trust decision is required for a synthetic endpoint.
    prefs = ET.Element("map")
    address = dict(name="Taller", host="example.invalid", user="equipo", port=22,
                   pin="SHA256:" + "A"*43)
    ET.SubElement(prefs, "string", name="10000000-0000-4000-8000-000000000001").text = json.dumps(address)
    private("mkdir -p shared_prefs files/demo/api files/demo/test files/demo/.ssh; "
            "echo ok > files/demo/api/status.txt; echo omitted > files/demo/.env; "
            "echo omitted > files/demo/api/token.txt; echo omitted > files/demo/.ssh/key; "
            "dd if=/dev/urandom of=files/demo/test/blob bs=1024 count=1025; "
            "printf %s " + shlex.quote(ET.tostring(prefs, encoding="unicode")) + " > shared_prefs/ssh-profiles-v1.xml; "
            "echo '<map><string name=\"palette\">GREEN</string></map>' > shared_prefs/appearance.xml")
    (TRANSFER/"hash").write_text(blob_digest("files/demo/test/blob"))
    record("Private fixture size and digest verified on the source emulator.")
    launch()
    adb("shell", "input text neb%sworkspace%ssave%sEquipo%sdemo%sdemo/api%sdemo/test")
    adb("shell", "input keyevent ENTER")
    wait("Guardado Equipo", "content-desc")
    copies()
    tap("Crear copia")
    tap("Incluir direcciones y usuarios SSH como borradores")
    tap("Equipo")
    wait("2 archivos")
    wait("3 paneles")
    wait("Apariencia · Verde")
    wait("SSH · Taller")
    tap("Ver lista de archivos")
    wait("demo/test/blob")
    tree = nodes()
    assert not any(re.search(r"\.ssh|\.env|token.txt", n.get("text", "")) for n in tree)
    click(wait("(?i)^cerrar$"))
    tap("Definir contraseña")
    password(phrase)
    password(phrase, 1)
    hide_ime()
    tap("Elegir destino")
    click(wait("(?i)^(save|guardar)$"))
    wait("Copia verificada")
    filenames = adb("shell", "ls -1 /sdcard/Download/").decode().splitlines()
    name = next(n for n in filenames if re.fullmatch(r"Nebula-Equipo\.age(?:\.bin)?", n))
    external = "/sdcard/Download/" + name
    adb("pull", external, str(TRANSFER/"Nebula-Equipo.age"))
    verify_transfer(external)
    archive = (TRANSFER/"Nebula-Equipo.age").read_bytes()
    assert archive.startswith(b"age-encryption.org/v1\n") and b"demo/test/blob" not in archive
    record(f"Export verified through Android DocumentsUI, encrypted archive {len(archive)} bytes.")
    record("Preview listed two files, three panes, Green theme, one SSH draft. Hidden files and token omitted.")
    # Uninstall only this run's freshly installed test APK on the disposable API 35 emulator.
    if os.environ.get("GITHUB_ACTIONS") != "true" or adb("shell", "getprop ro.kernel.qemu").strip() != b"1":
        raise RuntimeError("Not a disposable emulator")
    assert b"Success" in adb("uninstall", PKG)
    assert b"Success" in adb("install", APK)
    assert not private("test -e files/demo && echo exists || true").strip()
    verify_transfer(external)
    record("Uninstalled and reinstalled the debug APK. External document survived and private project was absent.")


def restore(phrase):
    launch()
    copies()
    if API == 35:
        open_copy("wrong-test-password")
        wait("Contraseña incorrecta")
        assert not private("test -e files/Copia-Equipo && echo exists || true").strip()
        record("Wrong passphrase rejected before restoration.")
        tap("Volver a copias")
    open_copy(phrase)
    wait("Revisar restauración")
    wait("2 archivos")
    wait("SSH · Taller")
    assert not private("test -e files/Copia-Equipo && echo exists || true").strip()
    tap("Aplicar la apariencia de la copia")
    tap("Añadir borradores SSH sin confianza ni claves")
    tap("Restaurar proyecto")
    wait("^Proyecto restaurado$")
    tap("Volver a la terminal")
    wait(r"nebula \$", "content-desc")
    sha = blob_digest("files/Copia-Equipo/demo/test/blob")
    assert sha == (TRANSFER/"hash").read_text()
    assert private("cat files/Copia-Equipo/demo/api/status.txt").strip() == b"ok"
    found = private("find files/Copia-Equipo -type f").decode().splitlines()
    assert len(found) == 2, found
    project = private("cat files/.nebula/workspaces/Equipo.toml")
    assert project.count(b"[[panes]]") == 3 and b"Copia-Equipo/demo/api" in project and b"startup" not in project
    assert b"GREEN" in private("cat shared_prefs/appearance.xml")
    assert b"Taller" in private("cat shared_prefs/ssh-drafts-v1.xml")
    assert not private("test -s shared_prefs/ssh-profiles-v1.xml && echo active || true").strip()
    record("Restored identical data SHA-256 " + sha + ", appearance and draft only, no active SSH credentials.")
    if API == 35:
        private("echo changed > files/Copia-Equipo/demo/api/status.txt")
        copies()
        open_copy(phrase)
        tap("Restaurar proyecto")
        wait("Ya existe ese proyecto")
        assert private("cat files/Copia-Equipo/demo/api/status.txt").strip() == b"changed"
        record("Duplicate destination rejected, later local edit preserved.")
        tap("Volver a copias")
        tap("Volver a la terminal")
    projects()
    tap("Equipo")
    wait("Abrir proyecto")
    (BASE/f"restored-{API}.png").write_bytes(adb("exec-out", "screencap", "-p"))
    tap("Abrir proyecto")
    wait("^Panel 1$")
    wait("^Panel 2$")
    wait("^Panel 3$")
    record("Opened all three restored panes. NEBULA_BACKUP_OK")


if __name__ == "__main__":
    adb("shell", "settings put secure show_ime_with_hard_keyboard 0")
    adb("shell", "wm density 160")
    adb("shell", "wm size 1100x1500")
    time.sleep(3)
    record(f"Android API {API}, {adb('shell','getprop ro.product.cpu.abi').decode().strip()}")
    if API == 35:
        create(secrets.token_hex(16))
    else:
        adb("push", str(TRANSFER/"Nebula-Equipo.age"), "/sdcard/Download/Nebula-Equipo.age")
        verify_transfer("/sdcard/Download/Nebula-Equipo.age")
        adb("shell", "am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Download/Nebula-Equipo.age")
        record("Imported the Android 15 encrypted document on a different Android 10 emulator.")
    restore((TRANSFER/"pass").read_text())
