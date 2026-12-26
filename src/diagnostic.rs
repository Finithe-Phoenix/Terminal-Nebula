use jni::{
    JNIEnv,
    objects::{JObject, JString},
    sys::jstring,
};
use nix::{
    errno::Errno,
    poll::{PollFd, PollFlags, PollTimeout, poll},
    pty::Winsize,
    sys::signal::SigSet,
    unistd::{read, write},
};
use std::{
    io,
    os::fd::{AsFd, OwnedFd},
    path::Path,
    process::{Child, Command},
    time::{Duration, Instant},
};

#[cfg(target_os = "android")]
const SHELL: &str = "/system/bin/sh";
#[cfg(not(target_os = "android"))]
const SHELL: &str = "/bin/sh";

// Use only fixed shell source. A token travels as data through the PTY,
// never as shell code. The response cannot be satisfied by terminal echo.
const SCRIPT: &str = r#"
test -t 0 && test -t 1 && test -t 2 || exit 21
IFS= read -r nonce || exit 22
device=$(tty 2>/dev/null) || device=$(readlink /proc/self/fd/0) || exit 23
printf 'NEB:%s\n%s\n%s\n' "$nonce" "$device" "$PWD"
exit 17
"#;

fn exchange(master: &OwnedFd, child: &mut Child, token: &str, dir: &str) -> io::Result<String> {
    let request = format!("{token}\n");
    if write(master, request.as_bytes())? != request.len() {
        return Err(io::Error::other("incomplete PTY write"));
    }
    let deadline = Instant::now() + Duration::from_secs(4);
    let mut data = Vec::new();
    let mut buf = [0u8; 1024];
    loop {
        let remaining = deadline.saturating_duration_since(Instant::now());
        if remaining.is_zero() {
            return Err(io::Error::from(io::ErrorKind::TimedOut));
        }
        let mut fds = [PollFd::new(master.as_fd(), PollFlags::POLLIN)];
        match poll(
            &mut fds,
            PollTimeout::try_from(remaining).unwrap_or(PollTimeout::ZERO),
        ) {
            Ok(0) => return Err(io::Error::from(io::ErrorKind::TimedOut)),
            Err(Errno::EINTR) => continue,
            r => r?,
        };
        match read(master, &mut buf) {
            Ok(0) | Err(Errno::EIO) => break,
            Ok(n) => data.extend_from_slice(&buf[..n]),
            Err(Errno::EAGAIN | Errno::EINTR) => continue,
            Err(e) => return Err(e.into()),
        }
        if data.len() > 8192 {
            return Err(io::Error::other("unexpected PTY output size"));
        }
    }
    let status = loop {
        if let Some(status) = child.try_wait()? {
            break status;
        }
        if Instant::now() >= deadline {
            return Err(io::ErrorKind::TimedOut.into());
        }
        std::thread::sleep(Duration::from_millis(2));
    };
    let out = String::from_utf8_lossy(&data);
    let mut lines = out.lines();
    let expected = format!("NEB:{token}");
    if status.code() != Some(17) || !lines.any(|line| line == expected) {
        return Err(io::Error::other(format!(
            "shell {status}, invalid PTY response"
        )));
    }
    let tty = lines.next().unwrap_or_default();
    if !tty.starts_with("/dev/pts/") || lines.next() != Some(dir) {
        return Err(io::Error::other(format!("invalid tty or cwd ({tty})")));
    }
    Ok(format!("{tty} · exit 17"))
}

pub fn probe(dir: &str, token: &str) -> io::Result<String> {
    if !Path::new(dir).is_absolute()
        || token.len() != 32
        || !token.bytes().all(|x| x.is_ascii_hexdigit())
    {
        return Err(io::Error::other("invalid arguments"));
    }
    let mut cmd = Command::new(SHELL);
    cmd.args(["-c", SCRIPT]).current_dir(dir).env_clear().env(
        "PATH",
        if cfg!(target_os = "android") {
            "/system/bin"
        } else {
            "/usr/bin:/bin"
        },
    );
    let size = Winsize {
        ws_row: 24,
        ws_col: 80,
        ws_xpixel: 0,
        ws_ypixel: 0,
    };
    let (master, mut child) = crate::spawn_pty(cmd, size, None, SigSet::empty())?;
    let result = exchange(&master, &mut child, token, dir);
    if result.is_err() {
        let _ = child.kill();
        let _ = child.wait();
    }
    result
}

// SAFETY: this unique JNI symbol matches NativeBridge.probe(String,String).
// The JVM provides valid local references for the duration of the call.
#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_probe(
    mut env: JNIEnv,
    _this: JObject,
    dir: JString,
    token: JString,
) -> jstring {
    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(
        || -> Result<String, Box<dyn std::error::Error>> {
            let dir: String = env.get_string(&dir)?.into();
            let token: String = env.get_string(&token)?.into();
            Ok(probe(&dir, &token)?)
        },
    ));
    let response = match result {
        Ok(Ok(s)) => format!("OK {s}"),
        Ok(Err(e)) => format!("Error: {e}"),
        Err(_) => "Error: Rust panic".into(),
    };
    env.new_string(response)
        .map(|s| s.into_raw())
        .unwrap_or(std::ptr::null_mut())
}

#[test]
fn refuses_invalid_arguments() {
    assert!(probe("/", "bad\ninput").is_err());
    assert!(probe("relative", &"a".repeat(32)).is_err());
}
