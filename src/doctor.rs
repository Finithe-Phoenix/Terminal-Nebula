//! Synthetic local development workload. No user commands, projects or task database.
use serde_json::{Value, json};
use std::{
    env,
    ffi::OsString,
    fs::{self, File},
    io::{self, Read, Write},
    os::unix::fs::{DirBuilderExt, OpenOptionsExt},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};

pub const HELP: &str = "neb doctor [INFORME.jsonl] | neb doctor --10m INFORME.jsonl | neb doctor --8h INFORME.jsonl\nneb doctor --input PANEL INFORME.jsonl\nneb doctor --keys PANEL INFORME.jsonl\nneb doctor --load-1m INFORME.jsonl | neb doctor --load INFORME.jsonl";
const PERIOD: Duration = Duration::from_secs(60);
const MAX_DELAY: Duration = Duration::from_secs(15);

struct Scratch(Option<PathBuf>);
impl Drop for Scratch {
    fn drop(&mut self) {
        if let Some(path) = &self.0 {
            let _ = fs::remove_dir_all(path);
        }
    }
}

fn token() -> io::Result<String> {
    let mut bytes = [0; 16];
    File::open("/dev/urandom")?.read_exact(&mut bytes)?;
    Ok(format!("{:032x}", u128::from_ne_bytes(bytes)))
}

// These fixed programs emit at most a few lines. Never copy their stdout,
// stderr, environment, directory or the device identifier to the report.
fn execute(dir: &Path, exe: &Path, args: &[&str], expected: i32) -> io::Result<Vec<u8>> {
    let mut child = Command::new(exe)
        .args(args)
        .env_clear()
        .env("HOME", dir)
        .env("TMPDIR", dir)
        .env(
            "PATH",
            if cfg!(target_os = "android") {
                "/system/bin"
            } else {
                "/usr/bin:/bin"
            },
        )
        .env("NEBULA_HOME", dir.join("state"))
        .env("GIT_CONFIG_NOSYSTEM", "1")
        .env("GIT_TEMPLATE_DIR", "")
        .env("GIT_CEILING_DIRECTORIES", dir)
        .current_dir(dir)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()?;
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        match child.try_wait() {
            Ok(Some(status)) if status.code() == Some(expected) => {
                return Ok(child.wait_with_output()?.stdout);
            }
            Ok(Some(_)) => return Err(io::Error::other("salida inesperada")),
            Ok(None) if Instant::now() < deadline => thread::sleep(Duration::from_millis(5)),
            other => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(other
                    .err()
                    .unwrap_or_else(|| io::ErrorKind::TimedOut.into()));
            }
        }
    }
}

fn cycle(stage: &mut &'static str, round: u32) -> io::Result<()> {
    *stage = "tools";
    let [git, python] = if cfg!(target_os = "android") {
        neb_core::tools::doctor_tools()?
    } else {
        [
            PathBuf::from("/usr/bin/git"),
            PathBuf::from("/usr/bin/python3"),
        ]
    };
    let neb = env::current_exe()?;
    *stage = "scratch";
    let nonce = token()?;
    let path = env::temp_dir()
        .canonicalize()?
        .join(format!(".neb-doctor-{nonce}"));
    fs::DirBuilder::new().mode(0o700).create(&path)?;
    let mut scratch = Scratch(Some(path));
    let dir = scratch.0.as_deref().unwrap();
    *stage = "pty";
    neb_core::probe_pty(dir.to_str().ok_or(io::ErrorKind::InvalidData)?, &nonce)?;
    *stage = "git";
    let script = format!(
        "import sqlite3
with sqlite3.connect('check.db') as db:
    db.execute('create table t(n)')
    db.execute('insert into t values (?)', ({round},))
print(sqlite3.connect('check.db').execute('select n from t').fetchone()[0])
"
    );
    fs::write(dir.join("check.py"), &script)?;
    execute(dir, &git, &["init", "-q", "--template="], 0)?;
    execute(dir, &git, &["add", "check.py"], 0)?;
    if execute(dir, &git, &["show", ":check.py"], 0)? != script.as_bytes() {
        return Err(io::Error::other("contenido Git diferente"));
    }
    *stage = "python";
    if execute(dir, &python, &["-I", "-S", "check.py"], 0)? != format!("{round}\n").as_bytes() {
        return Err(io::Error::other("resultado SQLite diferente"));
    }
    *stage = "tasks";
    let shell = if cfg!(target_os = "android") {
        "/system/bin/sh"
    } else {
        "/bin/sh"
    };
    execute(dir, &neb, &["new", "demo"], 0)?;
    execute(dir, &neb, &["run", "demo", shell, "-c", "exit 17"], 17)?;
    let list = execute(dir, &neb, &["list"], 0)?;
    let row = std::str::from_utf8(&list)
        .ok()
        .and_then(|s| s.lines().nth(1));
    if !row
        .and_then(|v| v.strip_prefix("demo\t17\t"))
        .and_then(|s| s.split_once("ms\t"))
        .is_some_and(|(ms, cwd)| ms.parse::<u64>().is_ok() && cwd == format!("{dir:?}"))
    {
        return Err(io::Error::other("no se recuperó la tarea"));
    }
    *stage = "cleanup";
    fs::remove_dir_all(dir)?;
    scratch.0 = None;
    Ok(())
}

pub(super) fn record(file: &mut Option<File>, value: Value) -> io::Result<()> {
    if let Some(f) = file {
        writeln!(f, "{value}")?;
        f.sync_data()?;
    }
    Ok(())
}

pub(super) fn new_report(name: &OsString) -> io::Result<File> {
    let s = name.to_str().unwrap_or_default();
    if !s.ends_with(".jsonl")
        || s.starts_with(['.', '-'])
        || s.len() > 80
        || !s
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"-_.".contains(&b))
    {
        return Err(io::Error::other(HELP));
    }
    File::options()
        .create_new(true)
        .write(true)
        .mode(0o600)
        .open(name)
}

// Includes time in suspend. Missing an interval invalidates the run even
// if Android suspended every user-space process during the missing minute.
fn boot_time() -> io::Result<Duration> {
    Ok(nix::time::ClockId::CLOCK_BOOTTIME.now()?.into())
}

// A relative sleep based on CLOCK_MONOTONIC would keep waiting for the
// suspended interval after resume. BOOTTIME is not an alarm and never wakes
// the device. Interrupted waits must keep the original absolute deadline.
fn wait_until(deadline: Duration) -> io::Result<()> {
    use nix::time::{ClockId, ClockNanosleepFlags, clock_nanosleep};
    let target = nix::sys::time::TimeSpec::from_duration(deadline);
    loop {
        match clock_nanosleep(
            ClockId::CLOCK_BOOTTIME,
            ClockNanosleepFlags::TIMER_ABSTIME,
            &target,
        ) {
            Ok(_) => return Ok(()),
            Err(nix::errno::Errno::EINTR) => continue,
            Err(err) => return Err(err.into()),
        }
    }
}

// Reproducible terminal output, independent of Toybox, shell loops or
// external processes. Keep timings in memory so sampling does not measure
// one filesystem sync per burst. The header alone never proves completion.
fn output_load(name: &OsString, seconds: u32) -> io::Result<i32> {
    use std::io::IsTerminal;
    if !io::stdout().is_terminal() {
        return Err(io::Error::other("se necesita una terminal de salida"));
    }
    let mut file = Some(new_report(name)?);
    let mut block = Vec::with_capacity(4096);
    for line in 1..=1000 {
        writeln!(block, "{line}")?;
    }
    record(
        &mut file,
        json!({"schema":1, "mode":"lines-v1", "seconds":seconds,
        "lines_per_second":1000, "arch":env::consts::ARCH, "os":env::consts::OS}),
    )?;
    let mut out = io::stdout().lock();
    let mut ends = Vec::with_capacity(seconds as usize);
    let start = boot_time()?;
    for tick in 0..seconds {
        let due = start + Duration::from_secs(tick.into());
        wait_until(due)?;
        let limit = due + Duration::from_secs(1);
        if boot_time()? < limit {
            out.write_all(&block)?;
            out.flush()?;
            let now = boot_time()?;
            if now < limit {
                ends.push((now - start).as_millis() as u64);
                continue;
            }
        }
        record(&mut file, json!({"failed":"schedule", "second":tick}))?;
        return Err(io::Error::other("carga interrumpida o fuera de plazo"));
    }
    wait_until(start + Duration::from_secs(seconds.into()))?;
    let elapsed = (boot_time()? - start).as_millis() as u64;
    if elapsed >= (seconds as u64 + 1) * 1000 {
        record(&mut file, json!({"failed":"schedule", "second":seconds}))?;
        return Err(io::Error::other("fin de la carga fuera de plazo"));
    }
    record(
        &mut file,
        json!({"complete":true, "start_boot_ms":start.as_millis() as u64,
        "elapsed_ms":elapsed, "ends_ms":ends}),
    )?;
    writeln!(out, "Carga OK · {} líneas", seconds * 1000)?;
    Ok(0)
}

#[derive(Clone, Copy)]
enum Mode {
    Quick,
    TenMinutes,
    EightHours,
}

impl Mode {
    fn settings(self) -> (&'static str, u32, Duration) {
        match self {
            Self::Quick => ("quick", 3, Duration::ZERO),
            Self::TenMinutes => ("10m", 11, PERIOD),
            Self::EightHours => ("8h", 481, PERIOD),
        }
    }
}

pub fn run(args: &[OsString]) -> io::Result<i32> {
    if env::var_os("NEBULA_PRIVATE").is_some() {
        return Err(io::Error::other(
            "abre una pestaña normal para el diagnóstico",
        ));
    }
    let (test, mut report) = match args {
        [flag, panel, name] if flag == "--input" || flag == "--keys" => {
            let Some(slot @ ("1" | "2" | "3" | "4")) = panel.to_str() else {
                return Err(io::Error::other(HELP));
            };
            return crate::input::run(slot.as_bytes()[0] - b'0', name, flag == "--keys");
        }
        [flag, name] if flag == "--load-1m" => return output_load(name, 60),
        // Leave two minutes of margin around the 30-minute ADB series.
        [flag, name] if flag == "--load" => return output_load(name, 1920),
        [] => (Mode::Quick, None),
        [name] => (Mode::Quick, Some(new_report(name)?)),
        [flag, name] if flag == "--10m" => (Mode::TenMinutes, Some(new_report(name)?)),
        [flag, name] if flag == "--8h" => (Mode::EightHours, Some(new_report(name)?)),
        _ => return Err(io::Error::other(HELP)),
    };
    let (mode, rounds, period) = test.settings();
    let arch = env::consts::ARCH;
    let os = env::consts::OS;
    record(
        &mut report,
        json!({"schema":1,"mode":mode,"arch":arch,"os":os,"rounds":rounds}),
    )?;
    println!("Nebula · {os} {arch}");
    println!("PTY · Git · Python · SQLite");
    let start = boot_time()?;
    let since_start = || -> io::Result<Duration> { Ok(boot_time()?.saturating_sub(start)) };
    for round in 0..rounds {
        let target = period * round;
        let wait = if target.is_zero() {
            Ok(())
        } else {
            wait_until(start + target)
        };
        let before = since_start()?;
        let mut stage = "schedule";
        let mut result = if let Err(error) = wait {
            Err(error)
        } else if before > target + MAX_DELAY {
            Err(io::Error::other("retraso superior a 15 s"))
        } else {
            cycle(&mut stage, round)
        };
        let elapsed = since_start()?;
        if result.is_ok() && elapsed > target + MAX_DELAY {
            stage = "schedule";
            result = Err(io::Error::other("ciclo fuera de plazo"));
        }
        let ms = elapsed.as_millis() - before.as_millis();
        let n = round + 1;
        if let Err(error) = result {
            record(
                &mut report,
                json!({"failed":stage,"round":n,"elapsed_ms":elapsed.as_millis()}),
            )?;
            return Err(io::Error::other(format!("ciclo {n} · {stage} · {error}")));
        }
        record(
            &mut report,
            json!({"round":n,"start_ms":before.as_millis(),"ms":ms}),
        )?;
        println!("{n}/{rounds} · salida 17 · {ms} ms");
    }
    record(
        &mut report,
        json!({"complete":true,"elapsed_ms":since_start()?.as_millis()}),
    )?;
    println!("Doctor OK · {mode}");
    Ok(0)
}

#[test]
fn timed_runs_share_a_cadence_but_never_a_completion_time() {
    for (test, seconds) in [
        (Mode::Quick, 0),
        (Mode::TenMinutes, 600),
        (Mode::EightHours, 28800),
    ] {
        let (_, count, period) = test.settings();
        assert_eq!(period * (count - 1), Duration::from_secs(seconds));
    }
}

#[test]
fn waits_until_the_boot_time_deadline() {
    let deadline = boot_time().unwrap() + Duration::from_millis(20);
    wait_until(deadline).unwrap();
    assert!(boot_time().unwrap() >= deadline);
    wait_until(deadline).unwrap();
}
