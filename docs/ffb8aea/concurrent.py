"""Ten-minute Linux acceptance test using 20 named projects and independent readers."""
import contextlib, ctypes, hashlib, json, os, select, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path

assert __debug__ and ctypes.CDLL(None).prctl(36,1,0,0,0) == 0
exe = Path(sys.argv[1]).resolve(strict=True)
binary = hashlib.sha256(exe.read_bytes()).hexdigest()
names = [f"api-{i:02d}" for i in range(20)]
with tempfile.TemporaryDirectory() as temp:
    home = Path(temp).resolve()
    env = dict(PATH="/usr/bin:/bin", HOME=temp, NEBULA_HOME=temp)
    def query(*args):
        return json.loads(subprocess.check_output([exe,*args,"--json"],env=env,cwd=temp,timeout=10))["tasks"]
    for name in names:
        (home/name).mkdir()
        subprocess.run([exe,"new",name],env=env,cwd=home/name,check=True,timeout=10)
    old = query("list")
    t0 = time.monotonic()
    for turn in range(21):
        time.sleep(max(0, t0+30*turn-time.monotonic()))
        start = time.monotonic()
        assert 0 <= start-t0-30*turn < 2
        with contextlib.ExitStack() as stack:
            jobs, pids = {}, {}
            for i, name in enumerate(names):
                cmd = 'echo "$1" >> tally; echo $$; read finish || exit 99; echo "$1" >> done; exit "$2"'
                jobs[name] = stack.enter_context(subprocess.Popen(
                    [exe,"run",name,exe,"linux","sh","-c",cmd,"trial",str(turn),str(17 if i%2 else 0)],
                    env=env, cwd=temp, stdin=subprocess.PIPE, stdout=subprocess.PIPE))
            for name, proc in jobs.items():
                assert select.select([proc.stdout],[],[],10)[0]
                pids[name] = int(proc.stdout.readline())
            assert len(set(pids.values())) == 20
            t = time.monotonic_ns()
            active = query("status")
            read_us = (time.monotonic_ns()-t)//1000
            assert active == [dict(name=n, attempt=turn+1, state="running", exit_code=None, elapsed_ms=None) for n in names]
            assert query("list") == old
            lost = {names[(turn+j)%20] for j in range(2)}
            for name in lost:
                p = jobs[name]
                p.kill()
                assert p.wait(timeout=5)==-9 and os.waitpid(pids[name],os.WNOHANG)==(0,0)
            for row in query("status"):
                assert row["state"] == ("unconfirmed" if row["name"] in lost else "running")
                assert row["exit_code"] is None and row["elapsed_ms"] is None
            for p in jobs.values():
                p.stdin.write(b"ok\n")
                p.stdin.flush()
            for i, (name, p) in enumerate(jobs.items()):
                code = 17 if i%2 else 0
                p.communicate(timeout=10)
                if name in lost:
                    assert os.waitpid(pids[name],0) == (pids[name],code<<8)
                else:
                    assert p.returncode == code
                for f in ["tally","done"]:
                    assert (home/name/f).read_text().splitlines()==list(map(str,range(turn+1)))
        final = query("status")
        after = query("list")
        assert len(final) == len(after) == 20
        for i, n in enumerate(names):
            result = final[i]
            assert n == result["name"] == after[i]["name"] and result["attempt"]==turn+1
            if n in lost:
                assert result["state"]=="unconfirmed" and result["exit_code"] is result["elapsed_ms"] is None
                assert after[i] == old[i]
            else:
                assert result["state"]=="finished"
                assert result["exit_code"] == after[i]["exit_code"] == (17 if i%2 else 0)
                assert result["elapsed_ms"] == after[i]["elapsed_ms"] >= 0
        old = after
        print(json.dumps(dict(turn=turn, start_ms=round((start-t0)*1000),
              round_ms=round((time.monotonic()-start)*1000), read_us=read_us,
              running=20,finished=18,unconfirmed=2,completed_once=20)),flush=True)
    with sqlite3.connect(f"file:{home}/sessions/tasks.sqlite3?mode=ro",uri=True) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
    assert hashlib.sha256(exe.read_bytes()).hexdigest()==binary
    print(json.dumps(dict(binary=binary,elapsed_ms=round((time.monotonic()-t0)*1000),tasks=420,db="ok")),flush=True)
