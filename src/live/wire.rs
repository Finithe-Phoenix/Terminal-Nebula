//! One command per private Unix sequenced-packet connection. Packet boundaries
//! separate data from controls without scanning terminal output for delimiters.
use nix::{
    errno::Errno,
    poll::{PollFd, PollFlags as P, poll},
    sys::socket::{
        self, AddressFamily, Backlog, MsgFlags, SockFlag, SockType, UnixAddr,
        sockopt::PeerCredentials,
    },
    unistd::Uid,
};
use std::{
    io,
    os::fd::{AsFd, AsRawFd, FromRawFd, OwnedFd},
    path::Path,
};

pub const MAX: usize = 8192;
pub const VERSION: &str = "NEB/1";
pub type Fd = OwnedFd;

fn socket_fd() -> io::Result<Fd> {
    Ok(socket::socket(
        AddressFamily::Unix,
        SockType::SeqPacket,
        SockFlag::SOCK_CLOEXEC | SockFlag::SOCK_NONBLOCK,
        None,
    )?)
}

fn verify(fd: Fd) -> io::Result<Fd> {
    let cred = socket::getsockopt(&fd, PeerCredentials)?;
    if cred.uid() != Uid::effective().as_raw() {
        return Err(io::ErrorKind::PermissionDenied.into());
    }
    Ok(fd)
}

pub fn listen(path: &Path) -> io::Result<Fd> {
    let fd = socket_fd()?;
    socket::bind(fd.as_raw_fd(), &UnixAddr::new(path)?)?;
    socket::listen(&fd, Backlog::new(16)?)?;
    Ok(fd)
}

pub fn accept(listener: &Fd) -> io::Result<Fd> {
    let raw = socket::accept4(
        listener.as_raw_fd(),
        SockFlag::SOCK_CLOEXEC | SockFlag::SOCK_NONBLOCK,
    )?;
    // SAFETY: successful accept4 transfers a fresh descriptor to the caller.
    verify(unsafe { OwnedFd::from_raw_fd(raw) })
}

pub fn connect(path: &Path) -> io::Result<Fd> {
    let fd = socket_fd()?;
    socket::connect(fd.as_raw_fd(), &UnixAddr::new(path)?)?;
    verify(fd)
}

pub fn send(fd: &Fd, bytes: &[u8]) -> io::Result<()> {
    if bytes.len() > MAX {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    match socket::send(fd.as_raw_fd(), bytes, MsgFlags::MSG_NOSIGNAL)? {
        n if n == bytes.len() => Ok(()),
        _ => Err(io::ErrorKind::WriteZero.into()),
    }
}

pub fn recv<'a>(fd: &Fd, buf: &'a mut [u8; MAX]) -> io::Result<&'a [u8]> {
    match socket::recv(fd.as_raw_fd(), buf, MsgFlags::MSG_TRUNC)? {
        0 => Err(io::ErrorKind::UnexpectedEof.into()),
        n if n <= buf.len() => Ok(&buf[..n]),
        _ => Err(io::ErrorKind::InvalidData.into()),
    }
}

pub fn wait(fd: &Fd, events: P, ms: u16) -> io::Result<()> {
    let mut fds = [PollFd::new(fd.as_fd(), events)];
    match poll(&mut fds, ms) {
        Ok(0) | Err(Errno::EINTR) => Err(io::ErrorKind::TimedOut.into()),
        Ok(_) => Ok(()),
        Err(e) => Err(e.into()),
    }
}

pub fn request(fd: &Fd, command: &str) -> io::Result<String> {
    send(fd, format!("{VERSION} {command}").as_bytes())?;
    wait(fd, P::POLLIN, 3000)?;
    let mut buf = [0; MAX];
    let reply = std::str::from_utf8(recv(fd, &mut buf)?).map_err(|_| io::ErrorKind::InvalidData)?;
    match reply.strip_prefix("OK ") {
        Some(msg) => Ok(msg.to_owned()),
        None => Err(io::Error::other(reply.to_owned())),
    }
}

pub fn dimensions(rows: u16, cols: u16) -> nix::pty::Winsize {
    nix::pty::Winsize {
        ws_row: if rows == 0 { 24 } else { rows.clamp(2, 160) },
        ws_col: if cols == 0 { 80 } else { cols.clamp(8, 320) },
        ws_xpixel: 0,
        ws_ypixel: 0,
    }
}
