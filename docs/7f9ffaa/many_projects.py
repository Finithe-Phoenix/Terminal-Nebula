"""Twenty project sessions. Every round uses fresh CLI processes and a new reader."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib, json, os, subprocess, sqlite3, sys, tempfile, time

exe=Path(sys.argv[1] if len(sys.argv)>1 else 'target/release/neb').resolve()
exe_hash=hashlib.sha256(exe.read_bytes()).hexdigest()
count=20
turns=21
period=30
def trial(home):
    env=dict(os.environ,HOME=str(home),NEBULA_HOME=str(home/'state'),PATH='/usr/bin:/bin')
    def call(*args,cwd=home,code=0,stdin=b''):
        result=subprocess.run([exe,*args],env=env,cwd=cwd,input=stdin,capture_output=True,timeout=12)
        assert result.returncode==code,(args,result.returncode,result.stderr)
        return result.stdout
    folders={f'service-{i:02d}':home/f'proyecto área {i:02d}' for i in range(count)}
    for i,(name,folder) in enumerate(folders.items()):
        folder.mkdir()
        (folder/'datos locales').write_bytes((f'{name} línea\n'*3000).encode())
        call('new',name,cwd=folder)
    start=time.monotonic()
    with ThreadPoolExecutor(count) as pool:
        for turn in range(turns):
            time.sleep(max(0,start+turn*period-time.monotonic()))
            t=time.monotonic()
            assert 0<=t-start-turn*period<2
            def work(pair):
                i,name=pair
                k=(turn+i)%5
                if k==0:
                    cmd=['grep',name,'datos locales']
                    out=(f'{name} línea\n'*3000).encode()
                elif k==1:
                    cmd=['grep','absent','datos locales']
                    out=b''
                elif k==2:
                    cmd=['python3','-I','-c','from pathlib import Path; print(Path.cwd().name)']
                    out=(folders[name].name+'\n').encode()
                elif k==3:
                    cmd=['sh','-c','printf "%s" "$1"; exit 17','sh',name]
                    out=name.encode()
                else:
                    cmd=['sort']
                    out=(f'a-{name}\nz-{name}\n').encode()
                wanted=[0,1,0,17,0][k]
                output=call('run',name,exe,'linux',*cmd,code=wanted,stdin=f'z-{name}\na-{name}\n'.encode() if k==4 else b'')
                assert output==out,(name,k,len(output),len(out))
                return name,wanted
            expected=dict(pool.map(work,enumerate(folders)))
            rows=json.loads(call('list','--json'))['tasks']
            assert len(rows)==count and {r['name']:r['exit_code'] for r in rows}==expected
            for row in rows:
                assert row['cwd']==str(folders[row['name']]) and type(row['elapsed_ms'])==int and row['elapsed_ms']>=0
            print(json.dumps(dict(turn=turn,start_ms=round((t-start)*1000),round_ms=round((time.monotonic()-t)*1000),
                                  tasks=count,ok=12,absent=4,exit17=4,max_task_ms=max(r['elapsed_ms'] for r in rows))),flush=True)
    with sqlite3.connect(f'file:{home}/state/sessions/tasks.sqlite3?mode=ro',uri=True) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
    assert hashlib.sha256(exe.read_bytes()).hexdigest()==exe_hash
    print(json.dumps(dict(binary=exe_hash,rounds=turns,tasks=turns*count,elapsed_ms=round((time.monotonic()-start)*1000),db='ok')),flush=True)
with tempfile.TemporaryDirectory() as t:
    trial(Path(t).resolve())
