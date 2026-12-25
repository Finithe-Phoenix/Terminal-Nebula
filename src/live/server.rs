use super::{
    available, path, registry_lock,
    wire::{self, Fd, MAX},
};
use crate::{pty, session_name};
use nix::{
    errno::Errno,
    libc,
    poll::{PollFd, PollFlags as P, PollTimeout, poll},
    sys::{signal::SigSet, signalfd::SignalFd},
    unistd::{read, write},
};
use std::{
    collections::VecDeque,
    fs,
    io::{self, Write},
    os::fd::{AsFd, AsRawFd},
    os::unix::fs::MetadataExt,
    path::{Path, PathBuf},
    process::Child,
    time::{Duration, Instant},
};

const QUEUE_LIMIT: usize = 65536;
const HISTORY: usize = 500;

struct Owner {
    name: String,
    endpoint: PathBuf,
    inode: u64,
    listener: Fd,
    master: Fd,
    child: Child,
    screen: vt100::Parser,
    client: Option<Fd>,
    output: VecDeque<u8>,
    input: VecDeque<u8>,
}

impl Drop for Owner {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
        // Keep the listening fd open until after unlinking, so an overlapping
        // launch cannot mistake this socket for a stale one and replace it.
        if self
            .endpoint
            .symlink_metadata()
            .is_ok_and(|meta| meta.ino() == self.inode)
        {
            let _ = fs::remove_file(&self.endpoint);
        }
    }
}

pub fn serve(
    dir: &Path,
    name: &str,
    endpoint: &Path,
    shell: std::process::Command,
) -> io::Result<()> {
    let (_mask, signals) = pty::signals()?;
    let lock = registry_lock(dir)?;
    available(endpoint)?;
    let listener = wire::listen(endpoint)?;
    let inode = endpoint.symlink_metadata()?.ino();
    let ws = wire::dimensions(24, 80);
    let (master, child) =
        neb_core::spawn_pty(shell, ws, None, SigSet::empty()).inspect_err(|_| {
            let _ = fs::remove_file(endpoint);
        })?;
    let mut owner = Owner {
        name: name.into(),
        endpoint: endpoint.into(),
        inode,
        listener,
        master,
        child,
        screen: vt100::Parser::new(
            ws.ws_row.try_into().unwrap(),
            ws.ws_col.try_into().unwrap(),
            HISTORY,
        ),
        client: None,
        input: VecDeque::new(),
        output: VecDeque::new(),
    };
    drop(lock);
    writeln!(io::stdout(), "OK {}", owner.info())?;
    let stop = owner.run(&signals)?;
    drop(owner);
    if let Some(fd) = stop {
        wire::send(&fd, b"OK detenida")?;
    }
    Ok(())
}

impl Owner {
    fn info(&self) -> String {
        let state = if self.client.is_some() {
            "attached"
        } else {
            "detached"
        };
        format!("{}\t{}\t{state}", self.name, self.child.id())
    }

    fn resize(&mut self, rows: u16, cols: u16) -> io::Result<()> {
        let ws = wire::dimensions(rows, cols);
        // SAFETY: ws has the layout expected by the PTY ioctl and is live.
        Errno::result(unsafe { libc::ioctl(self.master.as_raw_fd(), libc::TIOCSWINSZ, &ws) })?;
        self.screen
            .set_size(ws.ws_row.try_into().unwrap(), ws.ws_col.try_into().unwrap());
        Ok(())
    }

    fn detach(&mut self) {
        if let Some(fd) = self.client.take() {
            let _ = wire::send(&fd, b"D");
        }
        self.output.clear();
        // Input acknowledged before Ctrl+] must still reach the shell.
    }

    // Capture uses parsed cells, not a replay of arbitrary OSC/DCS controls.
    fn capture(&mut self, fd: &Fd) -> io::Result<()> {
        let screen = self.screen.screen_mut();
        let (height, width) = screen.size();
        let mut offset = screen.scrollback_len();
        let mut text = String::new();
        while offset > 0 {
            screen.set_scrollback(offset);
            let n = offset.min(height.get() as usize);
            for row in screen.rows(0, width.get()).take(n) {
                text.push_str(&row);
                text.push('\n');
            }
            offset -= n;
        }
        screen.set_scrollback(0);
        text.push_str(&screen.contents());
        text.push('\n');
        wire::send(fd, format!("OK {}", text.len()).as_bytes())?;
        let deadline = Instant::now() + Duration::from_millis(500);
        for chunk in text.as_bytes().chunks(MAX) {
            if Instant::now() > deadline {
                return Err(io::ErrorKind::TimedOut.into());
            }
            wire::wait(fd, P::POLLOUT, 100)?;
            wire::send(fd, chunk)?;
        }
        Ok(())
    }

    fn control(&mut self, fd: Fd) -> io::Result<Option<Fd>> {
        wire::wait(&fd, P::POLLIN, 200)?;
        let mut buf = [0; MAX];
        let request = std::str::from_utf8(wire::recv(&fd, &mut buf)?)
            .map_err(|_| io::ErrorKind::InvalidData)?;
        let parts: Vec<_> = request.split_ascii_whitespace().collect();
        let result = (|| -> io::Result<String> {
            match parts.as_slice() {
                [wire::VERSION, "info"] => Ok(self.info()),
                [wire::VERSION, "detach"] => {
                    self.detach();
                    Ok(self.info())
                }
                [wire::VERSION, "rename", new] => {
                    let new = session_name(new.as_ref())?;
                    let dir = self.endpoint.parent().unwrap();
                    let dest = path(dir, new)?;
                    let _lock = registry_lock(dir)?;
                    available(&dest)?;
                    if self.endpoint.symlink_metadata()?.ino() != self.inode {
                        return Err(io::Error::other("el socket fue reemplazado"));
                    }
                    fs::rename(&self.endpoint, &dest)?;
                    self.endpoint = dest;
                    self.name = new.into();
                    Ok(self.info())
                }
                [wire::VERSION, "attach", rows, cols] => {
                    if self.client.is_some() {
                        return Err(io::Error::other("sesión ya conectada"));
                    }
                    let parse = |s: &str| s.parse().map_err(|_| io::ErrorKind::InvalidInput);
                    self.resize(parse(rows)?, parse(cols)?)?;
                    Ok(self.info())
                }
                [wire::VERSION, "stop" | "capture"] => Ok(String::new()),
                _ => Err(io::Error::other("protocolo no admitido")),
            }
        })();
        match result {
            Err(e) => wire::send(&fd, format!("ERR {e}").as_bytes())?,
            Ok(msg) => match parts[1] {
                "stop" => {
                    self.detach();
                    return Ok(Some(fd));
                }
                "capture" => self.capture(&fd)?,
                "attach" => {
                    wire::send(&fd, b"OK attached")?;
                    self.output = self.screen.screen().state_formatted().into_bytes().into();
                    self.client = Some(fd);
                }
                _ => wire::send(&fd, format!("OK {msg}").as_bytes())?,
            },
        }
        Ok(None)
    }

    fn client_input(&mut self) -> io::Result<()> {
        let mut buf = [0; MAX];
        match wire::recv(self.client.as_ref().unwrap(), &mut buf)? {
            [b'I', data @ ..] => self.input.extend(data),
            [b'R', r1, r2, c1, c2] => self.resize(
                u16::from_be_bytes([*r1, *r2]),
                u16::from_be_bytes([*c1, *c2]),
            )?,
            [b'D'] => self.detach(),
            _ => return Err(io::ErrorKind::InvalidData.into()),
        }
        Ok(())
    }

    fn flush(&mut self) -> io::Result<()> {
        let mut packet = [0; MAX];
        packet[0] = b'O';
        let bytes = self.output.as_slices().0;
        let n = bytes.len().min(MAX - 1);
        if n > 0 {
            packet[1..=n].copy_from_slice(&bytes[..n]);
            wire::send(self.client.as_ref().unwrap(), &packet[..=n])?;
            self.output.drain(..n);
        }
        Ok(())
    }

    fn drain(&mut self) -> io::Result<()> {
        let mut buf = [0; 16384];
        for _ in 0..8 {
            if self.output.len() >= QUEUE_LIMIT {
                break;
            }
            match read(&self.master, &mut buf) {
                Ok(0) | Err(Errno::EIO | Errno::EAGAIN) => break,
                Err(Errno::EINTR) => continue,
                Ok(n) => {
                    self.screen.process(&buf[..n]);
                    if self.client.is_some() {
                        self.output.extend(&buf[..n]);
                    }
                }
                Err(e) => return Err(e.into()),
            }
        }
        Ok(())
    }

    fn run(&mut self, signals: &SignalFd) -> io::Result<Option<Fd>> {
        let mut exited = None;
        loop {
            let mut master_flags = P::empty();
            if self.output.len() < QUEUE_LIMIT {
                master_flags |= P::POLLIN
            }
            if !self.input.is_empty() {
                master_flags |= P::POLLOUT
            }
            let mut fds = vec![
                PollFd::new(self.listener.as_fd(), P::POLLIN),
                PollFd::new(self.master.as_fd(), master_flags),
                PollFd::new(signals.as_fd(), P::POLLIN),
            ];
            if let Some(fd) = &self.client {
                let mut flags = P::empty();
                if self.input.len() < QUEUE_LIMIT {
                    flags |= P::POLLIN
                }
                if !self.output.is_empty() {
                    flags |= P::POLLOUT
                }
                fds.push(PollFd::new(fd.as_fd(), flags));
            }
            let timeout = if exited.is_some() {
                PollTimeout::ZERO
            } else {
                PollTimeout::NONE
            };
            match poll(&mut fds, timeout) {
                Err(Errno::EINTR) => continue,
                result => result?,
            };
            let flags = |i: usize| {
                fds.get(i)
                    .and_then(|fd| fd.revents())
                    .unwrap_or_else(P::empty)
            };
            let (listener, master, events, client) = (flags(0), flags(1), flags(2), flags(3));
            if events.contains(P::POLLIN) {
                while let Some(sig) = signals.read_signal()? {
                    match sig.ssi_signo as i32 {
                        libc::SIGCHLD => exited = self.child.try_wait()?.map(crate::exit_code),
                        libc::SIGWINCH => {}
                        _ => return Ok(None),
                    }
                }
            }
            if (client.contains(P::POLLIN) && self.client_input().is_err())
                || (!client.contains(P::POLLIN) && client.intersects(P::POLLHUP | P::POLLERR))
            {
                self.detach();
            }
            if client.contains(P::POLLOUT)
                && self.client.is_some()
                && let Err(e) = self.flush()
                && e.kind() != io::ErrorKind::WouldBlock
            {
                self.detach()
            }
            if master.contains(P::POLLOUT) && !self.input.is_empty() {
                match write(&self.master, self.input.as_slices().0) {
                    Ok(n) => {
                        self.input.drain(..n);
                    }
                    Err(Errno::EAGAIN | Errno::EINTR | Errno::EIO) => {}
                    Err(e) => return Err(e.into()),
                }
            }
            if master.intersects(P::POLLIN | P::POLLHUP | P::POLLERR) || exited.is_some() {
                self.drain()?;
            }
            if let Some(code) = exited {
                if let Some(fd) = self.client.as_ref() {
                    wire::wait(fd, P::POLLOUT, 1000)?;
                    if !self.output.is_empty() {
                        self.flush()?;
                        continue;
                    }
                    wire::send(fd, &[b'X', code as u8])?;
                }
                return Ok(None);
            }
            if listener.contains(P::POLLIN)
                && let Ok(fd) = wire::accept(&self.listener)
                && let Ok(Some(stop)) = self.control(fd)
            {
                return Ok(Some(stop));
            }
        }
    }
}
