"""Black-box SSH acceptance on a disposable Actions emulator and a loopback-only OpenSSH fixture."""
import contextlib
import hashlib
import os
from pathlib import Path
import pwd
import re
import shlex
import socket
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET

package = "dev.nebula.terminal.debug"
evidence = Path("evidence")
report = evidence / "ssh.txt"


def record(line):
    print(line, flush=True)
    with report.open("a") as out:
        print(line, file=out)


def adb(*args):
    return subprocess.check_output(["adb", *args], timeout=30)


def nodes():
    adb("shell", "uiautomator dump /sdcard/neb-ssh.xml")
    data = adb("exec-out", "cat", "/sdcard/neb-ssh.xml")
    return list(ET.fromstring(data).iter("node"))


def wait(pattern, attr="text", attempts=6):
    for _ in range(attempts):
        tree = nodes()
        for node in tree:
            if re.search(pattern, node.get(attr, "")):
                return node
        time.sleep(.35)
    # Only report short labels. Never upload the authorized_keys entry.
    labels = [n.get("text", "") for n in tree if 0 < len(n.get("text", "")) < 100]
    raise AssertionError((pattern, labels[:40]))


def tap(label, attr="text"):
    node = wait("^" + re.escape(label) + "$", attr)
    x, y, xx, yy = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((x + xx)//2), str((y + yy)//2))


def fill(label, value):
    tap(label, "content-desc")
    adb("shell", "input keyevent KEYCODE_MOVE_END")
    if label == "Puerto":
        adb("shell", "input keyevent DEL DEL")
    adb("shell", "input text " + shlex.quote(value))


def screenshot(name):
    (evidence / (name + ".png")).write_bytes(adb("exec-out", "screencap", "-p"))


def open_profiles():
    tap("Opciones", "content-desc")
    tap("SSH y SFTP")


def profile():
    open_profiles()
    tap(wait(r"^Laboratorio +· +").get("text"))


def marker(path):
    for _ in range(60):
        if path.exists() and path.read_text().strip():
            return path.read_text().strip()
        time.sleep(.2)
    raise AssertionError("No remote PTY marker: " + path.name)


@contextlib.contextmanager
def server(root, user):
    for key in ("host", "replacement"):
        subprocess.run(["ssh-keygen", "-q", "-t", "ecdsa", "-b", "256", "-N", "", "-f", root / key], check=True)
    fp = subprocess.check_output(["ssh-keygen", "-lf", root/"host.pub"], text=True).split()[1]
    # This test account may only run a fixed PTY echo or the SFTP subsystem.
    (root / "data").mkdir()
    fixture = root / "echo.sh"
    fixture.write_text(f"""#!/bin/sh
set -eu
cd {shlex.quote(str(root / "data"))}
if [ -n "${{SSH_ORIGINAL_COMMAND:-}}" ]; then exec /usr/lib/openssh/sftp-server -d "$PWD"; fi
test -t 0
stty size > size
printf 'Nebula SSH ready\\r\\n'
while read -r command; do
    case "$command" in
        prueba) echo ok > input; printf 'OK\\r\\n' ;;
        nueva) echo ok > second; printf 'OK\\r\\n' ;;
        salir) exit 0 ;;
    esac
done
""")
    fixture.chmod(0o700)
    cfg = root / "sshd_config"
    cfg.write_text(f"""AuthorizedKeysFile {root}/authorized_keys
AllowUsers {user}
PermitRootLogin no
UsePAM no
KbdInteractiveAuthentication no
PasswordAuthentication no
AuthenticationMethods publickey
PermitUserEnvironment no
PermitUserRC no
DisableForwarding yes
ForceCommand {fixture}
LoginGraceTime 20
Subsystem sftp /usr/lib/openssh/sftp-server
""")
    state = {"key": "host", "peers": [], "servers": []}
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    listener.settimeout(.4)
    stop = threading.Event()

    def accept():
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except TimeoutError:
                continue
            state["peers"].append(conn)
            proc = subprocess.Popen(["/usr/sbin/sshd", "-i", "-f", cfg, "-h",root/state["key"]],
                                    stdin=conn, stdout=conn, cwd=root)
            state["servers"].append(proc)

    adb("reverse", "tcp:2222", f"tcp:{listener.getsockname()[1]}")
    thread = threading.Thread(target=accept, daemon=True)
    thread.start()
    try:
        yield state, fp
    finally:
        stop.set()
        thread.join(3)
        listener.close()
        for conn in state["peers"]:
            with contextlib.suppress(OSError):
                conn.shutdown(socket.SHUT_RDWR)
            conn.close()
        for p in state["servers"]:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=10)
        adb("reverse", "--remove", "tcp:2222")


def run(root, state, fp, user):
    adb("shell", "settings put secure show_ime_with_hard_keyboard 0")
    adb("shell", "wm density 160")
    adb("shell", "wm size 960x1220")
    api = int(adb("shell", "getprop ro.build.version.sdk"))
    record(f"Android API {api} · x86_64")
    if api >= 33:
        adb("shell", "pm grant " + package + " android.permission.POST_NOTIFICATIONS")
    # A booting launcher can be relaunched by the two display changes.
    # Require a responsive home screen before starting our first interaction.
    adb("shell", "input keyevent HOME")
    deadline = time.monotonic() + 60
    stable = 0
    while time.monotonic() < deadline:
        try:
            tree = nodes()
            ready = any("launcher" in n.get("package", "") for n in tree)
            stable = stable + 1 if ready else 0
            if stable == 2:
                break
        except (subprocess.SubprocessError, ET.ParseError):
            stable = 0
        time.sleep(1)
    else:
        raise AssertionError("Launcher not ready before SSH test")
    adb("shell", "am start -W -n " + package + "/dev.nebula.terminal.MainActivity")
    wait(r"nebula \$", "content-desc")
    open_profiles()
    tap("Nuevo perfil")
    fill("Nombre del perfil", "Laboratorio")
    fill("Servidor o IP", "127.0.0.1")
    fill("Usuario", user)
    fill("Puerto", "2222")
    tap("Ver huella")
    wait(re.escape(fp))
    assert len(state["peers"]) == 1
    screenshot("ssh-fingerprint")
    tap("Confirmar huella")
    tap("Clave pública")
    pub = wait(r"^ecdsa-sha2-nistp256 [A-Za-z0-9+/=]+$").get("text")
    (root/"authorized_keys").write_text(pub + "\n")
    root = root / "data"
    tap("Volver")
    wait("Abrir terminal SSH")
    screenshot("ssh-profile")
    record("Initial probe rejected unknown host before authentication. Fingerprint matches ssh-keygen.")
    # Recreate the entire process before using the private Keystore handle.
    adb("shell", "am force-stop " + package)
    adb("shell", "am start -W -n " + package + "/dev.nebula.terminal.MainActivity")
    reset = wait("(?i)^desde cero$")
    tap(reset.get("text"))
    wait(r"nebula \$", "content-desc")
    profile()
    adb("shell", f"run-as {package} mkdir -p files/repo")
    adb("shell", f"run-as {package} dd if=/dev/urandom of=files/repo/input.bin bs=1024 count=1025")
    source = adb("exec-out", "run-as", package, "cat", "files/repo/input.bin")
    assert len(source) == 1025 * 1024
    digest = hashlib.sha256(source).hexdigest()
    tap("Enviar por SFTP")
    fill("Origen local", "repo/input.bin")
    fill("Destino remoto", "remote.bin")
    tap("Enviar archivo")
    wait(digest)
    assert (root/"remote.bin").read_bytes() == source
    screenshot("ssh-sftp")
    record(f"Keystore profile reused after process restart. SFTP upload {len(source)} bytes, SHA-256 {digest}.")
    tap("Volver al perfil")
    tap("Recibir por SFTP")
    fill("Destino local", "repo/copy.bin")
    fill("Origen remoto", "remote.bin")
    tap("Recibir archivo")
    wait(digest)
    assert adb("exec-out", "run-as", package, "cat", "files/repo/copy.bin") == source
    tap("Volver al perfil")
    tap("Enviar por SFTP")
    fill("Origen local", "repo/input.bin")
    fill("Destino remoto", "remote.bin")
    tap("Enviar archivo")
    wait("Ya existe el destino remoto")
    assert (root/"remote.bin").read_bytes() == source
    record("Downloaded bytes identical. Remote duplicate rejected.")
    tap("Cerrar")
    profile()
    tap("Abrir terminal SSH")
    wait("^SSH · ")
    wait("^Terminal privada$", "content-desc")
    size = marker(root/"size")
    assert min(int(n) for n in size.split()) > 0
    adb("shell", "input text prueba; input keyevent ENTER")
    assert marker(root/"input") == "ok"
    state["peers"][-1].shutdown(socket.SHUT_RDWR)
    count = len(state["peers"])
    wait("SSH desconectado")
    time.sleep(2)
    assert len(state["peers"]) == count
    record("Private SSH PTY " + size + " accepted input. Network loss detected. No automatic login.")
    profile()
    tap("Abrir terminal SSH")
    wait("^SSH · ")
    adb("shell", "input text nueva; input keyevent ENTER")
    assert marker(root/"second") == "ok"
    adb("shell", "input text salir; input keyevent ENTER")
    wait("SSH desconectado")
    record("Explicit reconnection opened a fresh PTY. Remote logout detected.")
    (root/"size").unlink()
    state["key"] = "replacement"
    profile()
    tap("Abrir terminal SSH")
    wait("Bloqueado · la huella SSH cambió")
    assert not (root/"size").exists()
    record("Changed server identity rejected before opening a PTY.")
    profile()
    tap("Eliminar perfil")
    tap("Eliminar perfil y clave")
    wait("Nuevo perfil")
    assert not any(n.get("text", "").startswith("Laboratorio") for n in nodes())
    record("Profile and key deletion completed. NEBULA_SSH_OK")


if __name__ == "__main__":
    assert os.environ.get("GITHUB_ACTIONS") == "true" and adb("shell", "getprop ro.kernel.qemu").strip() == b"1"
    assert os.getuid() != 0
    user = pwd.getpwuid(os.getuid()).pw_name
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
        with server(Path(tmp), user) as (state, fp):
            run(Path(tmp), state, fp, user)
