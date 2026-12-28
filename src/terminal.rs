//! Each tab has one worker. All PTY state belongs to that thread, so JNI never
//! hands the app a raw Rust pointer or touches another tab's child.
use crate::{commands::Commands, spawn_pty};
use nix::{
    errno::Errno,
    libc,
    pty::Winsize,
    sys::signal::SigSet,
    unistd::{read, write},
};
use std::{
    collections::VecDeque,
    io,
    num::NonZeroU16,
    os::{
        fd::{AsRawFd, OwnedFd},
        unix::process::ExitStatusExt,
    },
    path::Path,
    process::{Child, Command},
};

const BUFFER_LIMIT: usize = 128 * 1024;
mod history;
use history::{History, RECENT};

pub struct Terminal {
    master: OwnedFd,
    child: Option<Child>,
    parser: history::Parser,
    input: VecDeque<u8>,
    exit: Option<i32>,
    commands: Option<Commands>,
}

fn size(rows: i32, cols: i32) -> Winsize {
    Winsize {
        ws_row: rows.clamp(2, 160) as u16,
        ws_col: cols.clamp(8, 320) as u16,
        ws_xpixel: 0,
        ws_ypixel: 0,
    }
}

use crate::tools::tool_path;

impl Terminal {
    pub fn start(
        dir: &str,
        libraries: &str,
        cwd: &str,
        rows: i32,
        cols: i32,
        mode: i32,
    ) -> io::Result<Self> {
        Self::start_with(dir, libraries, cwd, rows, cols, mode, None)
    }

    pub fn start_with(
        dir: &str,
        libraries: &str,
        cwd: &str,
        rows: i32,
        cols: i32,
        mode: i32,
        project: Option<&crate::workspace::Pane>,
    ) -> io::Result<Self> {
        let home = Path::new(dir);
        if !home.is_absolute() {
            return Err(io::ErrorKind::InvalidInput.into());
        }
        // Restore directories as data only. Never send a command to the shell.
        let working = if let Some(pane) = project {
            crate::workspace::resolve(home, &pane.dir)?
        } else {
            Path::new(cwd)
                .canonicalize()
                .ok()
                .filter(|p| p.starts_with(home) && p.is_dir())
                .unwrap_or_else(|| home.to_owned())
        };
        let ws = size(rows, cols);
        let mut cmd = Command::new(if cfg!(target_os = "android") {
            "/system/bin/sh"
        } else {
            "/bin/sh"
        });
        if let Some(pane) = project
            && !pane.startup.is_empty()
        {
            cmd = crate::workspace::startup_shell(cmd.get_program(), &pane.startup);
        } else {
            cmd.arg("-i");
        }
        if project.is_some_and(|p| p.profile == crate::workspace::Profile::C) {
            cmd.env("LC_ALL", "C");
        }
        cmd.env_remove("NEBULA_PRIVATE");
        if mode == 2 {
            cmd.env("NEBULA_PRIVATE", "1");
        }
        cmd.current_dir(working)
            .env_remove("PWD")
            .env_remove("ENV")
            .env("HOME", home)
            .env("TERM", "xterm-256color")
            .env("COLORTERM", "truecolor")
            .env("HISTFILE", "/dev/null")
            .env("PS1", "nebula $ ");
        if cfg!(target_os = "android") {
            let temp = home.join(".tmp");
            std::fs::create_dir_all(&temp)?;
            let mut path = String::from("/system/bin:/system/xbin:/vendor/bin");
            // An optional tool failing to install must not block the system shell.
            if let Ok(bin) = tool_path(home, Path::new(libraries)) {
                path.push(':');
                path.push_str(&bin.to_string_lossy());
                cmd.env("GIT_TEMPLATE_DIR", "")
                    .env("GIT_EXEC_PATH", &bin)
                    .env("GIT_CONFIG_NOSYSTEM", "1")
                    .env("EDITOR", "neb edit");
            }
            cmd.env("NEBULA_PREVIEW_FD", "9")
                .env("ENV", "/dev/null")
                .env("TMPDIR", temp)
                .env("PATH", path)
                .env("SHELL", "/system/bin/sh");
        }
        let commands = if cfg!(target_os = "android") {
            Some(Commands::install(&mut cmd, mode == 1)?)
        } else {
            None
        };
        let (master, child) = spawn_pty(cmd, ws, None, SigSet::empty())?;
        let parser = vt100::Parser::new_with_callbacks(
            ws.ws_row.try_into().unwrap(),
            ws.ws_col.try_into().unwrap(),
            RECENT,
            History::new(mode != 2),
        );
        Ok(Self {
            master,
            child: Some(child),
            parser,
            input: VecDeque::new(),
            exit: None,
            commands,
        })
    }

    /// SSH owns the network session. This socket carries only terminal bytes.
    pub fn remote(master: OwnedFd, rows: i32, cols: i32) -> io::Result<Self> {
        use nix::fcntl::{FcntlArg, OFlag, fcntl};
        fcntl(&master, FcntlArg::F_SETFL(OFlag::O_NONBLOCK))?;
        let ws = size(rows, cols);
        Ok(Self {
            master,
            child: None,
            commands: None,
            exit: None,
            input: VecDeque::new(),
            parser: vt100::Parser::new_with_callbacks(
                ws.ws_row.try_into().unwrap(),
                ws.ws_col.try_into().unwrap(),
                RECENT,
                History::new(false),
            ),
        })
    }

    pub fn event(&mut self) -> Option<String> {
        self.commands.as_mut()?.event()
    }

    pub fn directory(&self) -> Option<String> {
        if self.exit.is_some() {
            return None;
        }
        let path = std::fs::read_link(format!("/proc/{}/cwd", self.child.as_ref()?.id())).ok()?;
        path.into_os_string().into_string().ok()
    }

    // Only the owner of this terminal can enqueue bytes. The available
    // space cannot decrease between a query and that owner's next step.
    pub fn input_room(&self) -> usize {
        BUFFER_LIMIT - self.input.len()
    }

    // A pipe wakes the blocking poll when the Activity sends keys, resizes,
    // scrolls or closes. The worker owns both pipe ends until this call returns.
    pub fn step(
        &mut self,
        keys: &[u8],
        rows: i32,
        cols: i32,
        scroll: i32,
        wake: i32,
    ) -> io::Result<Option<Vec<u8>>> {
        if keys.len() > self.input_room() {
            return Err(io::Error::new(
                io::ErrorKind::WouldBlock,
                "Demasiada entrada pendiente",
            ));
        }
        let ws = size(rows, cols);
        let dims = (
            NonZeroU16::new(ws.ws_row).unwrap(),
            NonZeroU16::new(ws.ws_col).unwrap(),
        );
        let mut changed = false;
        if self.parser.screen().size() != dims {
            if self.child.is_some() {
                // SAFETY: ws is an initialized winsize valid throughout ioctl.
                Errno::result(unsafe {
                    libc::ioctl(self.master.as_raw_fd(), libc::TIOCSWINSZ, &ws)
                })?;
            }
            History::resize(&mut self.parser, dims.0, dims.1);
            changed = true;
        }
        if !keys.is_empty() || scroll != 0 {
            changed |= History::scroll(&mut self.parser, keys.is_empty().then_some(scroll));
        }
        self.input.extend(keys);
        let mut fds = [
            libc::pollfd {
                fd: self.master.as_raw_fd(),
                events: libc::POLLIN
                    | if self.input.is_empty() {
                        0
                    } else {
                        libc::POLLOUT
                    },
                revents: 0,
            },
            libc::pollfd {
                fd: self.commands.as_ref().map_or(-1, Commands::fd),
                events: libc::POLLIN,
                revents: 0,
            },
            libc::pollfd {
                fd: wake,
                events: libc::POLLIN,
                revents: 0,
            },
        ];
        let timeout = if changed {
            0
        } else if wake < 0 {
            100
        } else {
            1000
        };
        // SAFETY: all pollfd entries are initialized and remain live. Negative
        // wake fds are ignored by poll (host tests have no Android UI pipe).
        let res = unsafe { libc::poll(fds.as_mut_ptr(), fds.len() as libc::nfds_t, timeout) };
        if res < 0 && Errno::last() != Errno::EINTR {
            return Err(io::Error::last_os_error());
        }
        if fds[1].revents != 0
            && let Some(commands) = self.commands.as_mut()
        {
            commands.drain();
        }
        let ready = fds[0].revents;
        if ready & libc::POLLOUT != 0 {
            let sending = self.input.as_slices().0;
            let enter = sending.iter().position(|c| matches!(c, b'\r' | b'\n'));
            let cwd = enter.and_then(|_| self.directory());
            match write(&self.master, sending) {
                Ok(n) => {
                    if enter.is_some_and(|i| i < n)
                        && let Some(commands) = self.commands.as_mut()
                    {
                        let submissions = sending[..n]
                            .iter()
                            .filter(|c| matches!(c, b'\r' | b'\n'))
                            .count();
                        commands.start(cwd.unwrap_or_default(), submissions);
                    }
                    self.input.drain(..n);
                }
                Err(Errno::EAGAIN | Errno::EINTR | Errno::EIO) => {}
                Err(e) => return Err(e.into()),
            }
        }
        let mut output = false;
        if ready & (libc::POLLIN | libc::POLLHUP | libc::POLLERR) != 0 {
            output = self.drain_output()?;
        }
        if let Some(child) = self.child.as_mut()
            && let Some(status) = child.try_wait()?
        {
            // The shell can print and exit between poll() and try_wait().
            // Collect its final bytes before publishing the exit status.
            output |= self.drain_output()?;
            self.exit = Some(
                status
                    .code()
                    .unwrap_or_else(|| 128 + status.signal().unwrap_or(0)),
            );
            if let Some(commands) = self.commands.as_mut() {
                commands.drain();
                commands.end(self.exit.unwrap_or(-1), status.signal());
            }
            changed = true;
        }
        Ok((changed || output).then(|| {
            let mut packet = self.packet();
            // Mode bit 3 distinguishes PTY output from resize/scroll redraws.
            packet[8] |= u8::from(output) << 3;
            packet
        }))
    }
    fn packet(&self) -> Vec<u8> {
        encode(self.parser.screen(), self.parser.callbacks(), self.exit)
    }

    pub fn compact(&mut self) -> usize {
        History::compact(&mut self.parser)
    }

    pub fn search(&mut self, query: &str, older: bool) -> Option<Vec<u8>> {
        History::find(&mut self.parser, query, older).then(|| self.packet())
    }

    fn drain_output(&mut self) -> io::Result<bool> {
        // Bound each turn so input is processed even under continuous output.
        let mut buf = [0; 16384];
        let mut changed = false;
        for _ in 0..8 {
            match read(&self.master, &mut buf) {
                Ok(0) if self.child.is_none() => {
                    // A transport disconnect has no local process exit code.
                    self.exit = Some(255);
                    changed = true;
                    break;
                }
                Ok(0) | Err(Errno::EIO | Errno::EAGAIN) => break,
                Err(Errno::EINTR) => continue,
                Ok(n) => {
                    History::process(&mut self.parser, &buf[..n]);
                    changed = true;
                }
                Err(e) => return Err(e.into()),
            }
        }
        Ok(changed)
    }
}

impl Drop for Terminal {
    fn drop(&mut self) {
        if self.exit.is_none()
            && let Some(child) = self.child.as_mut()
        {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

// Big-endian frame: exit, cursor row/col, mode flags, scroll offset, then
// positioned runs [row, col, width, foreground, background, flags, utf8 size, bytes].
#[cfg(test)]
fn frame(screen: &vt100::Screen, exit: Option<i32>) -> Vec<u8> {
    encode(screen, &History::default(), exit)
}

fn encode(screen: &vt100::Screen, history: &History, exit: Option<i32>) -> Vec<u8> {
    use unicode_width::UnicodeWidthChar;
    let offset = history.offset(screen);
    let highlight = history.highlight();
    let mut out = Vec::with_capacity(4096);
    let (r, c) = screen.cursor_position();
    out.extend(exit.unwrap_or(-1).to_be_bytes());
    out.extend(highlight.unwrap_or(r).to_be_bytes());
    out.extend(c.to_be_bytes());
    out.push(
        u8::from(screen.hide_cursor() || highlight.is_some() || offset > 0 || exit.is_some())
            | u8::from(screen.application_cursor()) << 1
            | u8::from(screen.bracketed_paste()) << 2
            | (((offset >> 16) as u8) << 4)
            | u8::from(highlight.is_some()) << 5,
    );
    out.extend((offset as u16).to_be_bytes());
    let (rows, cols) = screen.size();
    let mut prefix = 0u16;
    for text in history.prefix(rows.get()) {
        let mut width = 0u16;
        let mut end = 0;
        for ch in text.chars() {
            let next = width + ch.width().unwrap_or(0) as u16;
            if next > cols.get() {
                break;
            }
            width = next;
            end += ch.len_utf8();
        }
        if width > 0 {
            out.extend(prefix.to_be_bytes());
            out.extend([0; 2]);
            out.extend(width.to_be_bytes());
            out.extend(0xe2e7f5u32.to_be_bytes());
            out.extend(0x0b0e1cu32.to_be_bytes());
            out.push(0x30);
            out.extend((end as u16).to_be_bytes());
            out.extend(&text.as_bytes()[..end]);
        }
        prefix += 1;
    }
    for row in prefix..rows.get() {
        let mut run = None;
        for (col, cell) in screen.cells_in_row(row - prefix) {
            if let Some((first, _)) = run
                && let Some(byte) = cell.ascii_like(first)
            {
                out.push(byte);
                continue;
            }
            if let Some((_, start)) = run.take() {
                finish_ascii(&mut out, start);
            }
            if cell.is_wide_continuation() {
                continue;
            }
            // Mark default colors explicitly. The UI may theme them, but a
            // program requesting that same RGB value keeps the exact color.
            let default_fg = cell.fgcolor() == vt100::Color::Default;
            let default_bg = cell.bgcolor() == vt100::Color::Default;
            if !cell.has_contents() && default_bg && !cell.inverse() && !cell.underline() {
                continue;
            }
            let fg = color(cell.fgcolor(), 0xe2e7f5);
            let bg = color(cell.bgcolor(), 0x0b0e1c);
            let (fg, bg) = if cell.inverse() { (bg, fg) } else { (fg, bg) };
            let flags = u8::from(cell.bold())
                | u8::from(cell.underline()) << 1
                | u8::from(cell.italic()) << 2
                | u8::from(cell.dim()) << 3
                | u8::from(default_fg) << 4
                | u8::from(default_bg) << 5
                | u8::from(cell.inverse()) << 6;
            let text = if cell.has_contents() {
                cell.contents()
            } else {
                " "
            };
            let start = out.len();
            out.extend(row.to_be_bytes());
            out.extend(col.to_be_bytes());
            out.extend((1 + u16::from(cell.is_wide())).to_be_bytes());
            out.extend(fg.to_be_bytes());
            out.extend(bg.to_be_bytes());
            out.push(flags);
            out.extend((text.len() as u16).to_be_bytes());
            out.extend(text.as_bytes());
            if text.is_ascii() {
                run = Some((cell, start));
            }
        }
        if let Some((_, start)) = run {
            finish_ascii(&mut out, start);
        }
    }
    out
}

// Only single-column ASCII cells share a run. Patch its width and byte
// count once, even when the final cell lands at the right margin.
fn finish_ascii(out: &mut [u8], start: usize) {
    let len = ((out.len() - start - 17) as u16).to_be_bytes();
    out[start + 4..start + 6].copy_from_slice(&len);
    out[start + 15..start + 17].copy_from_slice(&len);
}

fn color(value: vt100::Color, default: u32) -> u32 {
    const PALETTE: [u32; 16] = [
        0x25283b, 0xff758f, 0x50e4c6, 0xffcf75, 0x80aaff, 0xb49aff, 0x62d6ff, 0xd7dcf0, 0x7884a1,
        0xff98ac, 0x86ffd8, 0xffdf99, 0x9fc4ff, 0xd9baff, 0x94eeff, 0xffffff,
    ];
    match value {
        vt100::Color::Default => default,
        vt100::Color::Rgb(r, g, b) => u32::from_be_bytes([0, r, g, b]),
        vt100::Color::Idx(i @ 0..=15) => PALETTE[i as usize],
        vt100::Color::Idx(i @ 16..=231) => {
            let v = i - 16;
            let level = |n: u8| if n == 0 { 0 } else { 55 + n * 40 };
            u32::from_be_bytes([0, level(v / 36), level(v / 6 % 6), level(v % 6)])
        }
        vt100::Color::Idx(i) => u32::from(8 + (i - 232) * 10) * 0x010101,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn parser() -> vt100::Parser {
        vt100::Parser::new(4.try_into().unwrap(), 20.try_into().unwrap(), 12)
    }
    #[cfg(target_os = "linux")]
    #[test]
    fn idle_pty_wakes_on_android_input_pipe() {
        use std::os::fd::AsRawFd;
        let mut terminal = super::Terminal::start("/tmp", "", "/tmp", 24, 80, 0).unwrap();
        // Drain the startup prompt before timing the idle case. Without the
        // wake descriptor in poll, each step waits for the full 1 s timeout.
        for _ in 0..10 {
            if terminal.step(&[], 24, 80, 0, -1).unwrap().is_none() {
                break;
            }
        }
        let (reader, writer) = nix::unistd::pipe().unwrap();
        nix::unistd::write(&writer, &[1]).unwrap();
        let start = std::time::Instant::now();
        for _ in 0..3 {
            terminal.step(&[], 24, 80, 0, reader.as_raw_fd()).unwrap();
        }
        assert!(
            start.elapsed() < std::time::Duration::from_millis(500),
            "idle wake took {:?}",
            start.elapsed()
        );
        // Kotlin owns the wake byte. Rust must leave it for the queue drain.
        let mut byte = [0];
        drop(writer);
        assert_eq!(nix::unistd::read(&reader, &mut byte).unwrap(), 1);
    }

    #[test]
    fn run_boundaries_keep_gaps_unicode_backgrounds_and_right_margin() {
        let mut p = parser();
        p.process("AB\x1b[2Ccd界e\u{301}fg\x1b[44mXYZ\x1b[K".as_bytes());
        let packet = frame(p.screen(), None);
        let mut body = &packet[11..];
        let mut runs = Vec::new();
        while !body.is_empty() {
            let word = |at| u16::from_be_bytes([body[at], body[at + 1]]);
            let end = 17 + usize::from(word(15));
            runs.push((
                word(2),
                word(4),
                std::str::from_utf8(&body[17..end]).unwrap(),
            ));
            body = &body[end..];
        }
        assert_eq!(
            runs,
            [
                (0, 2, "AB"),
                (4, 2, "cd"),
                (6, 2, "界"),
                (8, 1, "e\u{301}"),
                (9, 2, "fg"),
                (11, 9, "XYZ      ")
            ]
        );
    }

    #[test]
    fn recycled_rows_match_plain_capture_and_start_empty() {
        #[derive(Default)]
        struct Compare(usize);
        impl vt100::Callbacks for Compare {
            fn on_scroll(&mut self, row: vt100::capture::RowContents<'_>, _: bool) {
                let mut styled = String::new();
                row.write_formatted_basic(&mut styled, &mut Default::default())
                    .unwrap();
                let mut plain = String::from("prefix|");
                row.append_plain(&mut plain);
                assert_eq!(
                    &plain[7..],
                    vt100::capture::basic_formatted_to_plain(&styled).collect::<String>()
                );
                self.0 += 1;
            }
        }
        let mut p = vt100::Parser::new_with_callbacks(
            2.try_into().unwrap(),
            20.try_into().unwrap(),
            1,
            Compare::default(),
        );
        for line in [
            "abc",
            "",
            "x\x1b[3C界",
            "\x1b[31me\u{301}fg\x1b[0m",
            "01234567890123456789",
            "x\x1b[44m\x1b[K\x1b[0m",
            "",
            "",
            "",
        ] {
            p.process(line.as_bytes());
            p.process(b"\r\n");
            assert!(
                p.screen()
                    .cells_in_row(1)
                    .all(|(_, cell)| !cell.has_contents()
                        && cell.bgcolor() == vt100::Color::Default
                        && !cell.is_wide_continuation())
            );
        }
        assert_eq!(p.callbacks().0, 7);
    }

    #[test]
    fn explicit_rgb_does_not_inherit_the_theme() {
        for (line, flags) in [
            ("X", 0x30),
            ("\x1b[7mX", 0x70),
            ("\x1b[38;2;226;231;245mX", 0x20),
            ("\x1b[48;2;11;14;28m ", 0x10),
            ("\x1b[7;38;2;1;2;3mX", 0x60),
        ] {
            let mut p = parser();
            p.process(line.as_bytes());
            let packet = frame(p.screen(), None);
            assert_eq!(packet[11 + 14], flags, "{line:?}");
        }
    }

    #[test]
    fn screen_modes_and_unicode() {
        let mut p = parser();
        for b in "界e\u{301}\x1b[38;2;10;20;30mX".as_bytes() {
            p.process(&[*b]);
        }
        let s = p.screen();
        assert!(s.cell(0, 0).unwrap().is_wide());
        assert_eq!(s.cell(0, 2).unwrap().contents(), "e\u{301}");
        assert_eq!(
            s.cell(0, 3).unwrap().fgcolor(),
            vt100::Color::Rgb(10, 20, 30)
        );
        let original = s.contents();
        p.process(b"\x1b[?1049h\x1b[?25l\x1b[?2004h");
        assert!(p.screen().alternate_screen());
        assert_eq!(frame(p.screen(), None)[8] & 5, 5);
        p.process(b"\x1b[?1049l\x1b]52;c;YWJj\x07");
        assert_eq!(p.screen().contents(), original);
    }
    #[test]
    fn redraw_selection_and_cursor_after_resize() {
        let mut p = parser();
        p.process(b"stale line\r\x1b[2Kready\r\n\x1b[1;4mRust\x1b[0m");
        let screen = p.screen();
        assert_eq!(screen.contents(), "ready\nRust");
        assert_eq!(screen.contents_between(0, 2, 1, 2), "ady\nRu");
        assert_eq!(screen.cursor_position(), (1, 4));
        let cell = screen.cell(1, 0).unwrap();
        assert!(cell.bold() && cell.underline());
        p.set_size(6.try_into().unwrap(), 32.try_into().unwrap());
        p.process(b"\x1b[3;4H\x1b[48;2;10;20;30mX");
        let mut replay = vt100::Parser::new(6.try_into().unwrap(), 32.try_into().unwrap(), 0);
        replay.process(p.screen().state_formatted().as_bytes());
        assert_eq!(replay.screen().contents(), p.screen().contents());
        assert_eq!(replay.screen().cursor_position(), (2, 4));
        assert_eq!(
            replay.screen().cell(2, 3).unwrap().bgcolor(),
            vt100::Color::Rgb(10, 20, 30)
        );
    }

    #[test]
    fn long_osc_never_reaches_ui_or_replay() {
        let mut p = parser();
        p.process(b"before\x1b]52;c;");
        for _ in 0..128 {
            p.process(&[b'Q'; 8192]);
        }
        p.process(b"\x1b\\after");
        let s = p.screen();
        assert_eq!(s.contents(), "beforeafter");
        assert!(!s.state_formatted().contains("52;c;"));
        assert!(!frame(s, None).windows(4).any(|w| w == b"QQQQ"));
    }

    #[test]
    fn scrollback_limit() {
        let mut p = parser();
        for i in 0..50 {
            p.process(format!("{i}\r\n").as_bytes())
        }
        p.screen_mut().set_scrollback(999);
        assert_eq!(p.screen().scrollback(), 12);
        assert!(p.screen().contents().contains("35"));
        assert_eq!(frame(p.screen(), None)[8] & 1, 1);
    }
}

#[test]
fn packaged_command_tracks_updates_without_overwriting_user_files() {
    use std::{fs, os::unix::fs::symlink};
    let home = std::env::temp_dir().join(format!("neb-tools-{}", std::process::id()));
    fs::create_dir(&home).unwrap();
    for version in ["alpha", "beta"] {
        let lib = home.join(version);
        fs::create_dir(&lib).unwrap();
        fs::write(lib.join("libneb_cli.so"), version).unwrap();
        let bin = tool_path(&home, &lib).unwrap();
        assert_eq!(fs::read_to_string(bin.join("neb")).unwrap(), version);
        assert_eq!(tool_path(&home, &lib).unwrap(), bin);
    }
    let bin = home.join(".nebula-bin");
    let lib = home.join("beta");
    fs::remove_file(bin.join("neb")).unwrap();
    fs::write(bin.join("neb"), "keep").unwrap();
    assert!(tool_path(&home, &lib).is_err());
    assert_eq!(fs::read_to_string(bin.join("neb")).unwrap(), "keep");
    fs::remove_dir_all(&bin).unwrap();
    symlink(&lib, &bin).unwrap();
    assert!(tool_path(&home, &lib).is_err());
    assert!(!lib.join("neb").exists());
    fs::remove_dir_all(home).unwrap();
}

#[cfg(test)]
mod remote_tests {
    use super::*;
    use std::io::{Read, Write};
    use std::os::unix::net::UnixStream;

    #[test]
    fn socket_frames_keys_resize_and_disconnect() {
        let (local, mut peer) = UnixStream::pair().unwrap();
        let mut t = Terminal::remote(local.into(), 24, 80).unwrap();
        assert!(t.directory().is_none() && t.event().is_none());
        peer.write_all(b"hello").unwrap();
        let frame = t.step(b"pwd\r", 32, 120, 0, -1).unwrap().unwrap();
        assert!(frame.windows(5).any(|v| v == b"hello"));
        assert_eq!(t.parser.screen().size().1.get(), 120);
        let mut input = [0; 4];
        peer.read_exact(&mut input).unwrap();
        assert_eq!(&input, b"pwd\r");
        peer.write_all(b" done").unwrap();
        drop(peer);
        // The last bytes and EOF may arrive in different poll turns. For
        // example a concurrent fork may hold the peer open until exec.
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(2);
        loop {
            assert!(std::time::Instant::now() < deadline, "missing remote EOF");
            if let Some(packet) = t.step(b"", 32, 120, 0, -1).unwrap() {
                assert!(packet.windows(4).any(|v| v == b"done"));
                if packet[..4] == 255i32.to_be_bytes() {
                    break;
                }
                assert_eq!(&packet[..4], &(-1i32).to_be_bytes());
            }
        }
    }

    #[test]
    fn remote_stall_preserves_pending_input_and_serves_output() {
        let (local, mut peer) = UnixStream::pair().unwrap();
        local.set_nonblocking(true).unwrap();
        let mut t = Terminal::remote(local.into(), 24, 80).unwrap();
        let mut filler = 0;
        loop {
            match write(&t.master, &[0; 8192]) {
                Ok(n) if n > 0 => filler += n,
                Err(Errno::EAGAIN) => break,
                other => panic!("unexpected write: {other:?}"),
            }
        }
        let bytes: Vec<u8> = (0..BUFFER_LIMIT).map(|i| (i % 251) as u8).collect();
        peer.write_all(b"still live").unwrap();
        let packet = t.step(&bytes, 24, 80, 0, -1).unwrap().unwrap();
        assert!(packet.windows(10).any(|part| part == b"still live"));
        assert_eq!(t.input_room(), 0);
        assert_eq!(
            t.step(b"extra", 40, 132, 0, -1).unwrap_err().kind(),
            io::ErrorKind::WouldBlock
        );
        assert_eq!(t.parser.screen().size().1.get(), 80);
        assert!(t.step(b"", 40, 132, 0, -1).unwrap().is_some());
        assert_eq!(t.parser.screen().size().1.get(), 132);
        peer.read_exact(&mut vec![0; filler]).unwrap();
        let reader = std::thread::spawn(move || {
            peer.set_read_timeout(Some(std::time::Duration::from_secs(4)))
                .unwrap();
            let mut actual = vec![0; BUFFER_LIMIT + 1];
            peer.read_exact(&mut actual).unwrap();
            actual
        });
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(4);
        while t.input_room() < BUFFER_LIMIT {
            assert!(std::time::Instant::now() < deadline);
            t.step(b"", 40, 132, 0, -1).unwrap();
        }
        t.step(b"!", 40, 132, 0, -1).unwrap();
        let actual = reader.join().unwrap();
        assert_eq!(&actual[..BUFFER_LIMIT], &bytes);
        assert_eq!(actual[BUFFER_LIMIT], b'!');
        assert_eq!(t.input_room(), BUFFER_LIMIT);
    }

    #[test]
    fn remote_keeps_last_output_when_eof_follows_later() {
        let (local, mut peer) = UnixStream::pair().unwrap();
        let mut t = Terminal::remote(local.into(), 24, 80).unwrap();
        let writer = peer.try_clone().unwrap();
        peer.write_all(b"tail").unwrap();
        drop(peer);
        let live = t.step(b"", 24, 80, 0, -1).unwrap().unwrap();
        assert_eq!(&live[..4], &(-1i32).to_be_bytes());
        assert!(live.windows(4).any(|v| v == b"tail"));
        writer.shutdown(std::net::Shutdown::Write).unwrap();
        let final_frame = t.step(b"", 24, 80, 0, -1).unwrap().unwrap();
        assert_eq!(&final_frame[..4], &255i32.to_be_bytes());
        assert!(final_frame.windows(4).any(|v| v == b"tail"));
    }
}

#[cfg(test)]
#[test]
#[ignore = "microbenchmark, run with --release --ignored --nocapture"]
fn viewport_cost() {
    for (rows, cols, text) in [
        (46u16, 52u16, "0123456789ab ".repeat(4)),
        (48, 140, "0123456789abcdef ".repeat(8)),
        (46, 52, "\x1b[32musuario\x1b[0m $ cargo test 🦀".to_owned()),
        (46, 52, "abc".to_owned()),
    ] {
        let mut p = vt100::Parser::new(rows.try_into().unwrap(), cols.try_into().unwrap(), 0);
        p.process(format!("{text}\r\n").repeat(usize::from(rows)).as_bytes());
        let mut samples = Vec::new();
        for _ in 0..13 {
            let start = std::time::Instant::now();
            for _ in 0..500 {
                std::hint::black_box(frame(std::hint::black_box(p.screen()), None));
            }
            samples.push(start.elapsed().as_nanos() / 500);
        }
        samples.sort_unstable();
        println!(
            "{rows}x{cols} input_bytes={} median_ns={} bytes={}",
            text.len(),
            samples[6],
            frame(p.screen(), None).len()
        );
    }
}
