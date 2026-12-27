"""Pruebas con transporte simulado y muestras originales del emulador de CI."""
import json
from unittest.mock import patch
import medir as m
from revisar import BASE, DATA, read, review

if not __debug__:
    raise RuntimeError("Ejecuta sin -O")

# Never connect to ADB in these tests.
def reject(fn,*args):
    try:
        fn(*args)
    except (ValueError,KeyError,IndexError):
        return
    raise AssertionError("Aceptó un caso inválido")


def simulate(collect=True, *, api="35", abi="arm64-v8a", emulator="", other=False,
             running=False, modified=0, text=None):
    calls=[]
    def shell(*args,**options):
        calls.append(args)
        if args[0]=="getprop":
            return {"ro.build.version.sdk":api,"ro.product.cpu.abi":abi,"ro.kernel.qemu":emulator,
                    "ro.product.model":"private-model","ro.hardware":"test"}.get(args[1],"")
        if args[0:2]==("pm","path"):
            return "package:/data/app/" + ("probe" if args[2]==m.COMPANION else "target") + "/base.apk"
        if args[0]=="sha256sum":
            count=sum(cmd[0]=="sha256sum" for cmd in calls)
            correct=m.TEST if "probe" in args[1] else m.BENCH
            return ("a"*64 if count==modified else correct) + "  " + args[1]
        if args==("pm","list","instrumentation"):
            return f"instrumentation:{m.PROBE} (target={m.PACKAGE if not other else 'other'})"
        if args==("pidof",m.PACKAGE):
            return "123" if running else ""
        if args==m.COMMAND:
            return text if text is not None else (DATA/"latency/performance.txt").read_text()
        raise AssertionError(args)
    result=m.run(shell,"telefono",collect)
    assert calls.count(m.COMMAND)==int(collect)
    assert "private-model" not in json.dumps(result)
    return result

with patch.object(m,"adb",return_value="List of devices attached\nprivate-serial device usb:1 model:test transport_id:18\n") as adb:
    m.target()("getprop","ro.hardware")
    adb.assert_called_with("-t","18","shell","getprop","ro.hardware")
for bad in ["","1 offline transport_id:5","1 device transport_id:1\n2 device transport_id:2",
            "1 unauthorized transport_id:4","1 device model:unknown"]:
    with patch.object(m,"adb",return_value="List of devices attached\n"+bad):
        reject(m.target)

assert simulate(False)["status"]=="preflight"
assert simulate()["metrics"]["metrics"]==read(DATA/"latency/latency.json")["metrics"]
for kwargs in [dict(api="30"),dict(abi="x86_64"),dict(emulator="1"),dict(other=True),
               dict(running=True),*(dict(modified=i) for i in range(1,5)),
               dict(text="NEBULA_PERF_OK"),dict(text=(DATA/"debugperf/performance.txt").read_text()),
               dict(text=(DATA/"latency/performance.txt").read_text().replace("NEBULA_SCROLL_OK",""))]:
    reject(lambda:simulate(**kwargs))
data=review(records_only=True)
inline=(BASE/"Informe.html").read_text(encoding="utf-8").split("const data=",1)[1].split("\nconst el=",1)[0]
assert json.loads(inline)==data
assert data["benchmark"]["breakdown"]["echo_under_16"]==12
assert data["benchmark"]["breakdown"]["ready_under_16"]==32
assert data["launches"]==272 and not data["hardware"]
print("Pruebas locales correctas. Transporte simulado y registros de CI. Sin conexión a un teléfono o tableta.")
