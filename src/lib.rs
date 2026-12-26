//! PTY primitives shared by the native CLI and the Android library.
use nix::{
    errno::Errno,
    fcntl::{FcntlArg, FdFlag, OFlag, fcntl},
    libc,
    pty::{Winsize, openpty},
    sys::{signal::SigSet, termios::Termios},
    unistd::setsid,
};
use std::{
    fs::File,
    io,
    os::{fd::OwnedFd, unix::process::CommandExt},
    process::{Child, Command},
};

#[cfg(feature = "backup")]
mod backup;
mod diagnostic;
pub use diagnostic::probe as probe_pty;
mod files;
pub mod tools;
pub mod workspace;

fn sha256_hex(hash: sha2::digest::Output<sha2::Sha256>) -> String {
    use std::fmt::Write;
    let mut hex = String::with_capacity(64);
    for byte in hash {
        write!(hex, "{byte:02x}").expect("writing to String");
    }
    hex
}

/// Caller owns and must reap the child. No process-wide signal handlers.
pub fn spawn_pty(
    mut cmd: Command,
    size: Winsize,
    attrs: Option<&Termios>,
    mask: SigSet,
) -> io::Result<(OwnedFd, Child)> {
    let pair = openpty(Some(&size), attrs)?;
    for fd in [&pair.master, &pair.slave] {
        fcntl(fd, FcntlArg::F_SETFD(FdFlag::FD_CLOEXEC))?;
    }
    fcntl(&pair.master, FcntlArg::F_SETFL(OFlag::O_NONBLOCK))?;
    let slave = File::from(pair.slave);
    cmd.stdin(slave.try_clone()?)
        .stdout(slave.try_clone()?)
        .stderr(slave);
    // SAFETY: use only signal/session syscalls between fork and exec.
    // Command has assigned the slave to fd 0. TIOCSCTTY takes an integer.
    unsafe {
        cmd.pre_exec(move || {
            mask.thread_set_mask()?;
            setsid()?;
            Errno::result(libc::ioctl(0, libc::TIOCSCTTY, 0))?;
            Ok(())
        });
    }
    let child = cmd.spawn()?;
    Ok((pair.master, child))
}
mod bridge;
mod commands;
mod terminal;
