"""Synthetic ADB samples only. Never connect to a device in the host test."""
from pathlib import Path
import importlib.util
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "android/tools/device-metrics.py"
spec = importlib.util.spec_from_file_location("metrics", path)
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)


def stats(ticks, start=887):
    return "41 (test (terminal)) S " + "0 " * 10 + f"{ticks} 3 " + "0 " * 6 + str(start)


assert metrics.counters(stats(12)) == (887, 15)
assert metrics.memory("    TOTAL  40690 12 43 0") == 40690
assert metrics.memory(" TOTAL PSS:    62188 TOTAL RSS: 88868") == 62188
assert metrics.battery("temperature: -12")["battery_c"] == -1.2
assert metrics.battery("level: 70")["powered"] is None
assert metrics.battery("USB powered: true\nAC powered: false")["powered"] is True
assert metrics.battery("Charge counter: 0")["remaining_uah"] is None


try:
    metrics.battery("UPDATES STOPPED")
    raise AssertionError("Simulated battery")
except ValueError:
    pass


def fixture(second_start=887):
    answers = [
        "arm64-v8a", "0", "0", "versionName=0.4.5-render\nserialNumber=secret",
        "100", "41", "15", "Tablet", "SoC", stats(9), "41",
        " TOTAL PSS: 50333", "USB powered: false\nCharge counter: 1234\ntemperature: 299",
        stats(14, second_start), "41", " TOTAL PSS: 50100", "USB powered: false\nCharge counter: 1111", "41",
    ]
    with patch.object(metrics, "read", side_effect=answers), \
            patch.object(metrics.time, "sleep"), patch.object(metrics.time, "monotonic", side_effect=[0, 0, 0, 5, 5]):
        return metrics.measure("smoke", 60, "123abcd")


result = fixture()
assert "secret" not in str(result)
assert result["summary"] == dict(elapsed_s=5, process_cpu_percent_one_core=1,
    process_peak_pss_kib=50333, process_last_pss_kib=50100, device_discharge_uah=123)
result["samples"][0]["powered"] = True
assert metrics.summarize(result["samples"], 100)["device_discharge_uah"] is None
try:
    fixture(999)
    raise AssertionError("PID reuse must invalidate the measurement")
except RuntimeError as error:
    assert "proceso cambió" in str(error)
print("Synthetic Android metrics OK: CPU times, PID reuse, PSS, power, temperature and privacy")
