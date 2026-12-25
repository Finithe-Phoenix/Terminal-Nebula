//! The PTY carries terminal data only. A separate bounded pipe carries mksh
//! prompt events. These are advisory, never an authorization or execution path.
use nix::{
    errno::Errno,
    fcntl::{FcntlArg, OFlag, fcntl},
    libc,
    unistd::{pipe2, read},
};
use std::{
    collections::VecDeque,
    io,
    os::{
        fd::{AsRawFd, OwnedFd},
        unix::process::CommandExt,
    },
    process::Command,
    time::{Instant, SystemTime, UNIX_EPOCH},
};

// mksh substitutes ! with the next history number before expanding PS1.
// -1 would select the command *before* the one that just ran. Use the exact
// index, list only, and never expand the resulting text as shell code.
const STATUS: &str = r#"$(print -ru9 -- "$? !"; print -nu9 "\\0")nebula $ "#;
const HISTORY: &str = r#"$(print -ru9 -- "$? !"; if (( ! > 1 )); then builtin fc -l $((!-1)) $((!-1)) >&9 2>/dev/null; fi; print -nu9 "\\0")nebula $ "#;
const LIMIT: usize = 8192;
const QUEUE: usize = 32;

#[derive(Default)]
struct Parser {
    partial: Vec<u8>,
    overflow: bool,
    index: Option<u64>,
    pending: Option<(Instant, u128, String)>,
    ahead: VecDeque<(Instant, u128, String)>,
    events: VecDeque<String>,
    logging: bool,
}

impl Parser {
    fn push(&mut self, event: String) {
        if self.events.len() == QUEUE {
            self.events.pop_front();
        }
        self.events.push_back(event);
    }

    fn submit(&mut self, cwd: String) {
        let start = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_millis();
        let marker = (Instant::now(), start, cwd);
        if self.pending.is_some() {
            // The shell may accept more than one line before the first PS1.
            // Keep candidate timestamps only, never the bytes typed into a program.
            if self.ahead.len() < QUEUE {
                self.ahead.push_back(marker);
            }
            return;
        }
        // Earlier extra returns may have been continuations or program input.
        self.ahead.clear();
        self.pending = Some(marker);
        self.push(format!("{start}\0-1\0-1\0-1\0\0"));
    }

    fn finish(&mut self, code: i32, signal: i32, text: &str) {
        // Every prompt carries a result, even if no start time was measured.
        let (start, elapsed, cwd) = match self.pending.take().or_else(|| self.ahead.pop_front()) {
            Some((clock, time, dir)) => (time, clock.elapsed().as_millis() as i64, dir),
            None => (0, -2, String::new()),
        };
        self.push(format!(
            "{start}\0{elapsed}\0{code}\0{signal}\0{cwd}\0{text}"
        ));
    }

    fn receive(&mut self, bytes: &[u8]) {
        for byte in bytes {
            if *byte == 0 {
                let packet = std::mem::take(&mut self.partial);
                let overflow = std::mem::take(&mut self.overflow);
                if !overflow
                    && let Some(name) = packet
                        .strip_prefix(b"workspace ")
                        .and_then(|b| std::str::from_utf8(b).ok())
                        .filter(|s| crate::workspace::valid_name(s))
                {
                    self.push(format!("workspace\0{name}"));
                    continue;
                }
                if overflow || !self.prompt(&packet) {
                    self.index = None;
                    self.finish(-1, -1, "");
                }
            } else if self.partial.len() < LIMIT {
                self.partial.push(*byte);
            } else {
                self.overflow = true;
            }
        }
    }

    fn prompt(&mut self, packet: &[u8]) -> bool {
        let Some((header, body)) = std::str::from_utf8(packet)
            .ok()
            .and_then(|s| s.split_once('\n'))
        else {
            return false;
        };
        let Some((status, next)) = header.split_once(' ') else {
            return false;
        };
        let (Ok(code), Ok(index)) = (status.parse::<u8>(), next.parse::<u64>()) else {
            return false;
        };
        let previous = self.index.replace(index);
        if previous.is_none() && (self.pending.is_none() || index == 1) {
            return true;
        }
        if previous == Some(index) && self.pending.is_none() && self.ahead.is_empty() {
            return true;
        }
        let mut text = String::new();
        if self.logging
            && previous.and_then(|i| i.checked_add(1)) == Some(index)
            && let Some((number, command)) = body.split_once('\t')
            && number.trim().parse::<u64>().ok() == previous
            && let Some(command) = command.strip_suffix('\n')
            && !command
                .chars()
                .any(|c| c.is_control() && !matches!(c, '\n' | '\t'))
        {
            text = command.replace("\n\t", "\n");
        }
        // A shell status like 130 alone does not prove that a signal was delivered.
        self.finish(code.into(), -1, &text);
        true
    }
}

pub struct Commands {
    pipe: Option<OwnedFd>,
    parser: Parser,
}

impl Commands {
    pub fn install(cmd: &mut Command, logging: bool) -> io::Result<Self> {
        let (reader, writer) = pipe2(OFlag::O_CLOEXEC)?;
        fcntl(&reader, FcntlArg::F_SETFL(OFlag::O_NONBLOCK))?;
        cmd.env("PS1", if logging { HISTORY } else { STATUS });
        // SAFETY: only async-signal-safe fd syscalls between fork and exec.
        // The command owns the writer until spawn returns; drop the command
        // immediately afterwards so the reader gets EOF on shell exit.
        unsafe {
            cmd.pre_exec(move || {
                if writer.as_raw_fd() == 9 {
                    Errno::result(libc::fcntl(9, libc::F_SETFD, 0))?;
                } else {
                    Errno::result(libc::dup2(writer.as_raw_fd(), 9))?;
                }
                Ok(())
            });
        }
        Ok(Self {
            pipe: Some(reader),
            parser: Parser {
                logging,
                ..Default::default()
            },
        })
    }

    pub fn fd(&self) -> i32 {
        self.pipe.as_ref().map_or(-1, AsRawFd::as_raw_fd)
    }
    pub fn start(&mut self, dir: String, submissions: usize) {
        for _ in 0..submissions.min(QUEUE) {
            self.parser.submit(dir.clone());
        }
    }
    pub fn end(&mut self, code: i32, signal: Option<i32>) {
        self.parser.finish(code, signal.unwrap_or(-1), "");
    }
    pub fn event(&mut self) -> Option<String> {
        self.parser.events.pop_front()
    }
    pub fn drain(&mut self) {
        let Some(pipe) = &self.pipe else { return };
        let mut buf = [0; 4096];
        for _ in 0..8 {
            match read(pipe, &mut buf) {
                Err(Errno::EAGAIN | Errno::EINTR) => return,
                Ok(0) | Err(_) => {
                    self.pipe = None;
                    return;
                }
                Ok(n) => self.parser.receive(&buf[..n]),
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fragments_continuations_and_duplicate_history_numbers() {
        let mut parser = Parser {
            logging: true,
            ..Default::default()
        };
        parser.receive(b"0 1\n\0");
        parser.submit("/tmp".into());
        parser.receive(b"17 2\n1\tprintf 'one\n");
        parser.receive(b"\ttwo'\n\0");
        assert!(
            parser
                .events
                .back()
                .unwrap()
                .ends_with("\x0017\0-1\0/tmp\0printf 'one\ntwo'")
        );
        parser.submit("/".into());
        parser.receive(b"0 2\n1\tprevious secret\n\0");
        assert!(!parser.events.back().unwrap().contains("secret"));
        assert_eq!(parser.events.len(), 4);
    }

    #[test]
    fn normal_tab_reports_each_prompt_when_submissions_overlap() {
        let mut parser = Parser::default();
        parser.receive(b"0 1\n\0");
        parser.submit("/".into());
        parser.submit("/".into());
        parser.receive(b"0 2\n\0");
        parser.receive(b"1 3\n\0");
        assert_eq!(parser.events.len(), 3);
        let last = parser
            .events
            .back()
            .unwrap()
            .split('\0')
            .collect::<Vec<_>>();
        assert_eq!(last[2], "1");
        assert!(last[1].parse::<i64>().unwrap() >= 0);
        parser.receive(b"17 4\n\0");
        assert!(parser.events.back().unwrap().starts_with("0\0-2\x0017\0"));
    }

    #[test]
    fn disabled_history_unknown_events_and_bounds() {
        let mut parser = Parser::default();
        parser.receive(b"0 1\n\0");
        parser.submit("/".into());
        parser.receive(b"130 2\n1\tprivate\n\0");
        assert!(parser.events.back().unwrap().ends_with("\x00130\0-1\0/\0"));
        for _ in 0..100 {
            parser.submit("/".into());
            parser.receive(&[b'a'; LIMIT + 2]);
            parser.receive(&[0]);
        }
        assert_eq!(parser.events.len(), QUEUE);
        assert!(parser.events.back().unwrap().ends_with("\0-1\0-1\0/\0"));
    }
}

#[cfg(test)]
#[test]
#[ignore = "requires mksh in PATH"]
fn real_mksh_prompt_and_foreground_interrupt() {
    use nix::{pty::Winsize, sys::signal::SigSet, unistd::write};
    let mut cmd = Command::new("mksh");
    cmd.arg("-i")
        .env("ENV", "/dev/null")
        .env("HISTFILE", "/dev/null");
    let mut observer = Commands::install(&mut cmd, true).unwrap();
    let size = Winsize {
        ws_row: 24,
        ws_col: 80,
        ws_xpixel: 0,
        ws_ypixel: 0,
    };
    let (master, mut child) = crate::spawn_pty(cmd, size, None, SigSet::empty()).unwrap();
    let wait = |observer: &mut Commands, prompt: bool| {
        let deadline = Instant::now() + std::time::Duration::from_secs(3);
        loop {
            observer.drain();
            if prompt && observer.parser.index.is_some() {
                return String::new();
            }
            if let Some(line) = observer.event() {
                return line;
            }
            if Instant::now() > deadline {
                panic!("no prompt");
            }
            std::thread::sleep(std::time::Duration::from_millis(10));
        }
    };
    wait(&mut observer, true);
    for (line, status) in [
        ("false", 1),
        ("test $? = 1", 0),
        ("true | false", 1),
        ("echo 'a\nb'", 0),
        ("sleep 10", 130),
        ("sh -c 'exit 130'", 130),
    ] {
        observer.start("/test".into(), 1);
        assert!(observer.event().is_some());
        write(
            &master,
            format!("{}\r", line.replace('\n', "\r")).as_bytes(),
        )
        .unwrap();
        if line == "sleep 10" {
            std::thread::sleep(std::time::Duration::from_millis(150));
            write(&master, b"\x03").unwrap();
        }
        let result = wait(&mut observer, false);
        let fields: Vec<_> = result.split('\0').collect();
        assert_eq!(fields[2], status.to_string(), "{result:?}");
        assert_eq!(fields[3], "-1");
        assert_eq!(fields[5], line);
    }
    write(&master, b"exit 0\r").unwrap();
    assert!(child.wait().unwrap().success());
}
