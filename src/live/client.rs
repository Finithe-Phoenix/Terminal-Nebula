use super::wire::{self, Fd, MAX};
use crate::pty;
use nix::{
    errno::Errno,
    libc,
    poll::{PollFd, PollFlags as P, PollTimeout, poll},
    sys::termios::tcgetattr,
    unistd::read,
};
use std::{
    io::{self, IsTerminal, Write},
    os::fd::AsFd,
};

const DETACH: u8 = 0x1d; // Ctrl+]

pub fn capture(fd: Fd) -> io::Result<()> {
    let mut remaining: usize = wire::request(&fd, "capture")?
        .parse()
        .map_err(|_| io::ErrorKind::InvalidData)?;
    let mut output = io::stdout().lock();
    let mut buf = [0; MAX];
    while remaining > 0 {
        wire::wait(&fd, P::POLLIN, 3000)?;
        let bytes = wire::recv(&fd, &mut buf)?;
        remaining = remaining
            .checked_sub(bytes.len())
            .ok_or(io::ErrorKind::InvalidData)?;
        output.write_all(bytes)?;
    }
    output.flush()
}

struct RestoreScreen;
impl Drop for RestoreScreen {
    fn drop(&mut self) {
        let mut out = io::stdout().lock();
        let _ = out.write_all(
            b"\x1b[0m\x1b[?25h\x1b[?1l\x1b[?2004l\
              \x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l\x1b[?1049l",
        );
        let _ = out.flush();
    }
}

pub fn attach(fd: Fd) -> io::Result<i32> {
    let stdin = io::stdin();
    if !stdin.is_terminal() || !io::stdout().is_terminal() {
        return Err(io::Error::other("attach necesita una terminal interactiva"));
    }
    let original = tcgetattr(&stdin)?;
    let (_mask, events) = pty::signals()?;
    let ws = pty::size()?;
    wire::request(&fd, &format!("attach {} {}", ws.ws_row, ws.ws_col))?;
    let _terminal = pty::raw_terminal(original)?;
    let _screen = RestoreScreen;
    let mut out = io::stdout().lock();
    out.write_all(b"\x1b[?1049h")?;
    out.flush()?;
    let mut buf = [0; MAX];
    let mut input = [0; MAX];
    input[0] = b'I';
    let mut pending = 0;
    let mut detach = false;
    loop {
        let mut fds = [
            PollFd::new(
                fd.as_fd(),
                P::POLLIN
                    | if pending > 0 || detach {
                        P::POLLOUT
                    } else {
                        P::empty()
                    },
            ),
            PollFd::new(
                stdin.as_fd(),
                if pending == 0 && !detach {
                    P::POLLIN
                } else {
                    P::empty()
                },
            ),
            PollFd::new(events.as_fd(), P::POLLIN),
        ];
        match poll(&mut fds, PollTimeout::NONE) {
            Err(Errno::EINTR) => continue,
            result => result?,
        };
        let [socket, keyboard, signal] = fds.map(|fd| fd.revents().unwrap_or_else(P::empty));
        if socket.intersects(P::POLLIN | P::POLLHUP | P::POLLERR) {
            match wire::recv(&fd, &mut buf) {
                Ok([b'O', data @ ..]) => {
                    out.write_all(data)?;
                    out.flush()?;
                }
                Ok([b'X', code]) => return Ok(*code as i32),
                Ok([b'D']) => return Ok(0),
                Ok(_) => return Err(io::ErrorKind::InvalidData.into()),
                Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => {
                    return Err(io::Error::other("se perdió la conexión con el gestor"));
                }
                Err(e) => return Err(e),
            }
        }
        if signal.contains(P::POLLIN) {
            while let Some(sig) = events.read_signal()? {
                if sig.ssi_signo as i32 != libc::SIGWINCH {
                    return Ok(0);
                }
                let ws = pty::size()?;
                let [a, b] = ws.ws_row.to_be_bytes();
                let [c, d] = ws.ws_col.to_be_bytes();
                wire::send(&fd, &[b'R', a, b, c, d])?;
            }
        }
        if keyboard.intersects(P::POLLHUP | P::POLLERR) {
            return Ok(0);
        }
        if keyboard.contains(P::POLLIN) {
            let n = read(&stdin, &mut input[1..])?;
            if n == 0 {
                return Ok(0);
            }
            pending = input[1..=n].iter().position(|b| *b == DETACH).unwrap_or(n);
            detach = pending < n;
        }
        if socket.contains(P::POLLOUT) {
            if pending > 0 {
                wire::send(&fd, &input[..=pending])?;
                pending = 0;
            } else if detach {
                wire::send(&fd, b"D")?;
                detach = false;
            }
        }
    }
}
