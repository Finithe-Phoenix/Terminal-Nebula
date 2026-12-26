"""Collect a new Android accessibility hierarchy without reusing a prior frame."""
import re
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


def confirm_detached(adb, foreground, package, output, *, attempts=12):
    """Wait for both activity destruction and client unbinding on a CI emulator."""
    lines = []
    for index in range(attempts):
        # Activity history can still name an already destroyed component.
        # Check live activity records and the actual service binding together.
        active = adb("shell", "dumpsys", "activity", "top").decode(errors="replace")
        records = re.findall(r"(?m)^[ \t]*ACTIVITY [^\n]+", active)
        has_app = any(package in row for row in records)
        service = foreground()
        bound = "hasBound=true" in service
        lines.append(f"probe={index+1} records={len(records)} activity={int(has_app)} bound={int(bound)}")
        output.write_text("\n".join(lines + records) + "\n")
        if records and not has_app and not bound:
            return
        if index + 1 < attempts:
            time.sleep(.4)
    raise RuntimeError("Android UI still present or service still bound. See " + output.name)
