"""Collect a new Android accessibility hierarchy without reusing a prior frame."""
import subprocess
import time
import xml.etree.ElementTree as ET


# uiautomator can return success without writing XML if Android has no root
# node yet. Use a fresh, shell-private file for every request, even on retry.
CAPTURE = """
snapshot=$(mktemp /data/local/tmp/nebula.XXXXXXXX) || exit 1
trap 'rm -f "$snapshot"' EXIT
uiautomator dump "$snapshot" >/dev/null && cat "$snapshot"
"""


def capture(adb, output):
    for attempt in range(3):
        try:
            data = adb("shell", "-T", CAPTURE)
            root = ET.fromstring(data)
            nodes = list(root.iter("node"))
            if root.tag != "hierarchy" or not nodes:
                raise ValueError("Android returned an empty accessibility tree")
        except (ET.ParseError, ValueError, subprocess.CalledProcessError) as error:
            if attempt == 2:
                raise RuntimeError("Android accessibility tree unavailable after 3 attempts") from error
            print("Retrying Android screen capture:", type(error).__name__, flush=True)
            time.sleep(.4)
        else:
            if output is not None:
                output.write_bytes(data)
            return nodes
