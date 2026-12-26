"""Check the recorded gate, delivery counts and process identity."""
from pathlib import Path
import re
import sys

def require(valid, name):
    if not valid:
        raise ValueError(name)

def validate(folder):
    for api in (29,35):
        d=folder/f'history{api}'
        report=(d/'history.txt').read_text().splitlines()
        require('NEBULA_RAW_OK keys=9 cancel=true same_pid=true' in report, 'raw mode')
        require('NEBULA_LONG_HISTORY_OK' in report, 'history')
        require('scroll=500 reattached=true status_return=true same_pid=true' in report, 'pid')
        require((d/'api.txt').read_text().strip()==str(api), 'api')
        require((d/'abi.txt').read_text().strip()=='x86_64','abi')
        require(not (d/f'anr-{api}.txt').read_bytes() and not (d/'crash.log').read_bytes(), 'android errors')
        summary=[row for row in report if row.startswith('NEBULA_INPUT_PRESSURE_OK')]
        require(len(summary)==1,'marker')
        match=re.fullmatch(r'NEBULA_INPUT_PRESSURE_OK bytes=256000 batches=8 utf8=true exact=true queued_batches=([5-7]) rejected_before_and_after_reattach=true same_pid=true',summary[0])
        require(match is not None,'receipt')
        print('API',api, 'queue full after', match[1], 'batches, 256000 bytes received, same PID')
    rows=(folder/'stress/linux.txt').read_text().splitlines()
    require(len(rows)==5,'rounds')
    for i,line in enumerate(rows,1):
        require(re.fullmatch(fr'round={i} simultaneous_stalls=20 unique_payloads=20 exact_bytes=5120000 min_paused_at=128000 max_paused_at=128000 responsive=20 remaining_children=0 elapsed_ms=\d+',line), 'stress')
    print('Linux x86_64 JNI, 5 x 20 PTYs, 25600000 bytes, 100 responses')
if __name__=='__main__':
    validate(Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd())
