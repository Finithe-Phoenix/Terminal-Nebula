//! Interactive CLI relay. Signal masking assumes a single-threaded caller.
use nix::{
    errno::Errno,
    libc,
    poll::{PollFd, PollFlags, PollTimeout, poll},
    pty::Winsize,
    sys::{
        signal::{SigSet, Signal},
        signalfd::{SfdFlags, SignalFd},
        termios::{self, SetArg, Termios},
    },
    unistd::{read, write},
};
use std::{
    env,
    io::{self, IsTerminal, Write},
    os::fd::{AsFd, AsRawFd, OwnedFd},
    path::Path,
    process::{Child, Command, ExitStatus},
};

pub(crate) struct Terminal(Termios);
impl Drop for Terminal {
    fn drop(&mut self) {
        let _ = termios::tcsetattr(io::stdin(), SetArg::TCSANOW, &self.0);
    }
}

pub(crate) struct Mask(SigSet);
impl Drop for Mask {
    fn drop(&mut self) {
        let _ = self.0.thread_set_mask();
    }
}

pub(crate) fn size() -> io::Result<Winsize> {
    let mut ws = Winsize {
        ws_row: 0,
        ws_col: 0,
        ws_xpixel: 0,
        ws_ypixel: 0,
    };
    // SAFETY: TIOCGWINSZ writes into a live, correctly sized winsize.
    Errno::result(unsafe { libc::ioctl(0, libc::TIOCGWINSZ, &mut ws) })?;
    Ok(ws)
}

pub fn shell(dir: &Path) -> io::Result<ExitStatus> {
    if !io::stdin().is_terminal() || !io::stdout().is_terminal() {
        return Err(io::Error::other(
            "neb shell requiere una terminal interactiva",
        ));
    }
    let original = termios::tcgetattr(io::stdin())?;
    let ws = size()?;
    let (old, events) = signals()?;
    let mut cmd = shell_command();
    cmd.current_dir(dir);
    let terminal = raw_terminal(original)?;
    let (master, mut child) = neb_core::spawn_pty(cmd, ws, Some(&terminal.0), old.0)?;
    let result = relay(&master, &events, &mut child);
    drop(master);
    if result.is_err() {
        let _ = child.kill();
    }
    let status = child.wait()?;
    result?;
    Ok(status)
}

fn relay(master: &OwnedFd, events: &SignalFd, child: &mut Child) -> io::Result<()> {
    use PollFlags as P;
    let stdin = io::stdin();
    let mut out = io::stdout().lock();
    let mut input = [0; 8192];
    let mut pending = &input[..0];
    let mut output = [0; 16384];
    let mut exited = false;
    loop {
        // Bound queued input and keep draining output during large pastes.
        let mut fds = [
            PollFd::new(
                master.as_fd(),
                P::POLLIN
                    | if pending.is_empty() {
                        P::empty()
                    } else {
                        P::POLLOUT
                    },
            ),
            PollFd::new(
                stdin.as_fd(),
                if pending.is_empty() {
                    P::POLLIN
                } else {
                    P::empty()
                },
            ),
            PollFd::new(events.as_fd(), P::POLLIN),
        ];
        match poll(
            &mut fds,
            if exited {
                PollTimeout::ZERO
            } else {
                PollTimeout::NONE
            },
        ) {
            Err(Errno::EINTR) => continue,
            result => result?,
        };
        let [pty, keyboard, signal] = fds.map(|fd| fd.revents().unwrap_or_else(P::empty));
        if signal.contains(P::POLLIN) {
            while let Some(info) = events.read_signal()? {
                match info.ssi_signo as i32 {
                    libc::SIGWINCH => {
                        let ws = size()?;
                        // SAFETY: ws lives for the entire ioctl call.
                        Errno::result(unsafe {
                            libc::ioctl(master.as_raw_fd(), libc::TIOCSWINSZ, &ws)
                        })?;
                    }
                    libc::SIGCHLD => exited = child.try_wait()?.is_some(),
                    _ => return Err(io::Error::other("sesión interrumpida")),
                }
            }
        }
        if exited || pty.intersects(P::POLLIN | P::POLLHUP | P::POLLERR) {
            match read(master, &mut output) {
                Ok(0) | Err(Errno::EIO) => return Ok(()),
                Ok(n) => {
                    out.write_all(&output[..n])?;
                    out.flush()?;
                }
                Err(Errno::EAGAIN) if exited => return Ok(()),
                Err(Errno::EAGAIN | Errno::EINTR) => {}
                Err(e) => return Err(e.into()),
            }
            if exited {
                continue;
            }
        }
        if keyboard.intersects(P::POLLHUP | P::POLLERR) {
            return Err(io::Error::other("terminal desconectada"));
        }
        if keyboard.contains(P::POLLIN) {
            let n = read(&stdin, &mut input)?;
            if n == 0 {
                return Err(io::Error::other("entrada cerrada"));
            }
            pending = &input[..n];
        }
        if pty.contains(P::POLLOUT) {
            match write(master, pending) {
                Ok(n) => pending = &pending[n..],
                Err(Errno::EAGAIN | Errno::EINTR) => {}
                Err(e) => return Err(e.into()),
            }
        }
    }
}

pub(crate) fn signals() -> io::Result<(Mask, SignalFd)> {
    let mut signals = SigSet::empty();
    for sig in [
        Signal::SIGWINCH,
        Signal::SIGCHLD,
        Signal::SIGHUP,
        Signal::SIGTERM,
        Signal::SIGINT,
        Signal::SIGQUIT,
    ] {
        signals.add(sig);
    }
    let old = Mask(signals.thread_swap_mask(nix::sys::signal::SigmaskHow::SIG_BLOCK)?);
    let events = SignalFd::with_flags(&signals, SfdFlags::SFD_CLOEXEC | SfdFlags::SFD_NONBLOCK)?;
    Ok((old, events))
}

pub(crate) fn shell_command() -> Command {
    let default = if cfg!(target_os = "android") {
        "/system/bin/sh"
    } else {
        "/bin/sh"
    };
    let program = env::var_os("SHELL")
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| default.into());
    let mut cmd = Command::new(program);
    cmd.arg("-i");
    cmd
}

pub(crate) fn raw_terminal(original: Termios) -> io::Result<Terminal> {
    let mut raw = original.clone();
    termios::cfmakeraw(&mut raw);
    termios::tcsetattr(io::stdin(), SetArg::TCSANOW, &raw)?;
    Ok(Terminal(original))
}
