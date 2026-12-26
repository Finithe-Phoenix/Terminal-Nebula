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
