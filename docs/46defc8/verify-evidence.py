"""Revisar los cuatro informes de acceso de CI sin ADB ni claves de firma."""
import json
from pathlib import Path
import runpy

here = Path(__file__).resolve().parent
ev = here / 'evidencia'
repo = here.parents[1]
checks = runpy.run_path(str(repo/'android/tools/check-metrics.py'))


def get(filename):
    return checks["load"](ev/filename)


ci = get('ci.json')
sha = ci["commit"]
if len(ci["jobs"]) != 22 or any(j['conclusion'] != 'success' for j in ci["jobs"]):
    raise ValueError("Falta un trabajo de CI")
for channel in ('pilot','release','debug','benchmark'):
    if channel in ('debug','benchmark'):
        checksum = (ev/f'app-{channel}.apk.sha256').read_text().split()[0]
    else:
        name = ('pilot-' if channel == 'pilot' else '') + 'release-signatures.json'
        candidate = get(name)['candidate']
        checksum = candidate['apk_sha256']
        if candidate["debug"] or candidate['package'] != checks["metrics"]["CHANNELS"][channel]:
            raise ValueError("Canal inválido")
    record = get(channel+'-metrics.json')
    result = checks["review"](record, None, 'smoke', checksum, sha, channel)
    if result["emulator_reported"] is not True or result["abi"]!='x86_64':
        raise ValueError("Se esperaba una prueba de acceso en emulación")
    print(channel, result["measurements"][0]["samples"], 'muestras · emulación ·', checksum)
idle = runpy.run_path(str(repo/'android/tools/idle.py'))
for api in (29,35):
    record = get(f'{api}-idle.json')
    if (record['protocol']!=idle['protocol'] or record['api']!=api or record['abi']!='x86_64'
            or record['commit']!=sha or record['resumed'] is not True
            or record['apk_sha256']!=(ev/'app-debug.apk.sha256').read_text().split()[0]
            or idle['summary'](record['samples'],record['ticks_per_second'])!=record['summary']):
        raise ValueError("Reposo incoherente")
    print('API', api, record['summary'])
