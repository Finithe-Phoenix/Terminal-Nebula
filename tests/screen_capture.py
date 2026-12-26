"""A missing or partial dump must not count as a successful UI observation."""
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / "android/screen_capture.py"))
capture = api["capture"]
new = b'<hierarchy><node text="new" /></hierarchy>'

with TemporaryDirectory() as path, patch("time.sleep"):
    target = Path(path) / "screen.xml"
    target.write_bytes(b'<hierarchy><node text="stale" /></hierarchy>')
    for failure in [b"", b"cat: no such file", b"<hierarchy/>", b"<hierarchy><node",
                    subprocess.CalledProcessError(1, "adb")]:
        adb = Mock(side_effect=[failure, failure, failure, new])
        try:
            capture(adb, target)
        except RuntimeError:
            assert adb.call_count == 3
        else:
            raise AssertionError("Empty or stale Android screen accepted")
    adb = Mock(side_effect=[b"", b"<hierarchy/>", new])
    assert [n.get("text") for n in capture(adb, target)] == ["new"]
    assert target.read_bytes() == new and adb.call_count == 3
    adb.assert_called_with("shell", "-T", api["CAPTURE"])
print("Android screen capture OK")

detached = api["confirm_detached"]
package = "dev.nebula.terminal.debug"
home = b"  ACTIVITY launcher/.Home 932 pid=503\n"
live = b"  ACTIVITY dev.nebula.terminal.debug/.MainActivity pid=101\n"
history = b"lastTransition=dev.nebula.terminal.debug/.MainActivity\n"
with TemporaryDirectory() as path, patch("time.sleep"):
    target = Path(path) / "detached.txt"
    adb = Mock(side_effect=[b"", home + live, home, home + history])
    service = Mock(side_effect=["", "", "hasBound=true", "hasBound=false"])
    detached(adb, service, package, target, attempts=4)
    assert adb.call_count == service.call_count == 4
    assert "probe=4 records=1 activity=0 bound=0" in target.read_text()
    assert "probe=3 records=1 activity=0 bound=1" in target.read_text()
    for result, state in [(live, ""), (home+live, ""), (home, "hasBound=true"), (history, ""), (b"", "")]:
        adb = Mock(return_value=result)
        try:
            detached(adb, Mock(return_value=state), package, target, attempts=2)
        except RuntimeError:
            assert adb.call_count == 2
        else:
            raise AssertionError("Bound client, missing evidence or live activity accepted")
    try:
        detached(Mock(return_value=home), Mock(side_effect=AssertionError("service lost")), package, target)
    except AssertionError as error:
        assert str(error) == "service lost"
    else:
        raise AssertionError("Missing foreground service accepted")
print("Disconnect OK: live records, service binding, delayed teardown and stale history")
