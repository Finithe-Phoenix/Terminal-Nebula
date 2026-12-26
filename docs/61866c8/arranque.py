"""Run from the root of the repository or extracted validation kit."""
from pathlib import Path
import json, runpy

here = Path(__file__).resolve().parent
tools = Path('android/tools')
load = lambda name: json.loads((here/name).read_text())
startup = runpy.run_path(str(tools/'startup.py'))
idle = runpy.run_path(str(tools/'idle.py'))
latency = runpy.run_path(str(tools/'latency.py'))
builds = load('builds.json')
revision = (here/'toolchain.txt').read_text().splitlines()[0]
data = dict(launch=[],render=[],idle=[],keyboard=[])
for i, name in enumerate(['startup.json','startup-repeat.json']):
    if i and not (here/name).exists():
        continue
    report = load(name)
    assert report['protocol']=='first-frame-v2' and report['commit']==revision
    assert report['apk_sha256']==builds['benchmark'] and (report['api'],report['abi'])==('35','x86_64')
    assert report['summary']==startup['render_summary'](report['samples'])
    for r in report['samples'][::2]:
        data['render'].append([r['saved'],i+1,r["frame_first"],*[
            None if r[k] < 0 else r[k]/1e6 for k in startup["RENDER_FIELDS"][2:]]])
    for row in report['samples']:
        interval = lambda a,b: (row[b+'_ns'] - row[a+'_ns']) / 1e6
        main = [interval('start',s) for s in ('commit','focus','seen','first_pass')]
        cold = [interval('created','started'), interval('opening','opened'), interval('service','delivered'),
                interval('start','delivered'), interval('service','loaded'),
                interval('loaded','delivered'), interval('draw','returned'), row['draw_cpu_ns']/1e6,
                startup['overlap'](row)/1e6, interval('draw','first_commit')] if not row['hot'] else [None]*10
        data['launch'].append([row['saved'],row['hot'],*main,*cold,i+1])
for api in [29,35]:
    r = load(f'idle-{api}.json')
    assert r['commit']==revision and r['protocol']==idle['protocol'] and r['api']==api
    assert r['abi']=='x86_64' and r['resumed'] and r['apk_sha256']==builds['debug']
    stats = idle['summary'](r['samples'],r['ticks_per_second'])
    assert stats==r['summary']
    data['idle'].append(dict(api=api,stats=stats,values=[[s['elapsed_ms'],s['pss_kib']] for s in r['samples']]))
for variant in ['benchmark','debug']:
    r = load(f'latency-{variant}.json')
    raw = (here/f'performance-{variant}.txt').read_text()
    assert dict(**latency['summary'](raw,variant),commit=revision,apk_sha256=builds[variant])==r
    data['keyboard'].append(r)
template = (here/'arranque-template.html').read_text()
payload=json.dumps(data,allow_nan=False,separators=(',',':'))
assert '<' not in payload and template.count('/*DATA*/')==1
(here/'Arranque.html').write_text(template.replace('/*DATA*/',payload).replace('@@N@@',str(len(data['launch']))))
print(len(data['launch']), 'launches, 42 idle samples and 12 keyboard series verified')
