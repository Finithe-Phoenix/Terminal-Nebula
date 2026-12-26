//! A small UTF-8 terminal editor. No shell expansion or external editor process.
use nix::{
    libc,
    sys::termios::{self, SetArg, Termios},
};
use std::{
    ffi::OsStr,
    fs::{self, File},
    io::{self, IsTerminal, Read, Write},
    os::unix::fs::{MetadataExt, OpenOptionsExt, PermissionsExt},
    path::Path,
};
use unicode_width::UnicodeWidthChar;

const LIMIT: usize = 1024 * 1024;

fn read(path: &Path) -> io::Result<Option<String>> {
    let f = match File::options()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)
    {
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
        result => result?,
    };
    let info = f.metadata()?;
    if !info.is_file() || info.nlink() != 1 {
        return Err(io::Error::other(
            "se requiere un archivo normal sin enlaces",
        ));
    }
    let mut text = String::new();
    f.take(LIMIT as u64 + 1).read_to_string(&mut text)?;
    if text.len() > LIMIT || text.contains('\0') {
        return Err(io::Error::other("solo texto UTF-8 de hasta 1 MiB"));
    }
    Ok(Some(text))
}

fn save(path: &Path, original: Option<&str>, data: &str) -> io::Result<()> {
    let parent = path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    let dir = File::open(parent)?;
    dir.try_lock()
        .map_err(|_| io::Error::other("carpeta ocupada"))?;
    let check = || {
        if read(path)?.as_deref() != original {
            Err(io::Error::other("cambió en disco"))
        } else {
            Ok(())
        }
    };
    check()?;
    let create = |p: &Path| {
        File::options()
            .create_new(true)
            .write(true)
            .mode(0o600)
            .open(p)
    };
    if original.is_none() {
        let mut new = create(path)?;
        new.write_all(data.as_bytes())?;
        return new.sync_all();
    }
    let info = path.symlink_metadata()?;
    if info.mode() & 0o222 == 0 {
        return Err(io::ErrorKind::PermissionDenied.into());
    }
    let tmp = parent.join(format!(".neb-edit-{}.tmp", std::process::id()));
    let mut file = create(&tmp)?;
    let result = (|| {
        file.write_all(data.as_bytes())?;
        file.set_permissions(fs::Permissions::from_mode(info.mode() & 0o777))?;
        file.sync_all()?;
        check()?;
        fs::rename(&tmp, path)
    })();
    if result.is_err() {
        let _ = fs::remove_file(tmp);
    }
    result
}

struct Screen(Termios);
impl Drop for Screen {
    fn drop(&mut self) {
        let _ = termios::tcsetattr(io::stdin(), SetArg::TCSANOW, &self.0);
        let _ = io::stdout().write_all(b"\x1b[?2004l\x1b[0m\x1b[?25h\x1b[?1049l");
        let _ = io::stdout().flush();
    }
}

fn visible(c: char) -> char {
    if c.is_control() || matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}') {
        '�'
    } else {
        c
    }
}
fn width(c: char) -> usize {
    if c == '\t' {
        4
    } else {
        visible(c).width().unwrap_or(1)
    }
}
fn clip(text: &str, skip: usize, cols: usize) -> String {
    let mut s = String::new();
    let mut x = 0;
    for ch in text.chars() {
        let end = x + width(ch);
        if end > skip + cols {
            break;
        }
        if x >= skip && ch != '\t' {
            s.push(visible(ch))
        } else if end > skip {
            s.push_str(&" ".repeat(end - x.max(skip)))
        }
        x = end;
    }
    s
}
struct Buffer {
    text: String,
    at: usize,
}
impl Buffer {
    fn start(&self) -> usize {
        self.text[..self.at].rfind('\n').map_or(0, |i| i + 1)
    }
    fn end(&self) -> usize {
        self.text[self.at..]
            .find('\n')
            .map_or(self.text.len(), |i| i + self.at)
    }
    fn left(&mut self) {
        self.at = self.text[..self.at]
            .char_indices()
            .next_back()
            .map_or(0, |(i, _)| i)
    }
    fn word(&mut self, forward: bool) {
        // Walk Unicode scalar boundaries, skipping separators before a word.
        let mut found = false;
        while let Some(c) = if forward {
            self.text[self.at..].chars().next()
        } else {
            self.text[..self.at].chars().next_back()
        } {
            let word = c.is_alphanumeric() || c == '_';
            if found && !word {
                break;
            }
            found |= word;
            if forward {
                self.at += c.len_utf8();
            } else {
                self.at -= c.len_utf8();
            }
        }
    }
    fn vertical(&mut self, up: bool) {
        let count = self.text[self.start()..self.at].chars().count();
        if up {
            if self.start() == 0 {
                return;
            }
            self.at = self.start() - 1;
            self.at = self.start();
        } else {
            if self.end() == self.text.len() {
                return;
            }
            self.at = self.end() + 1;
        }
        self.at += self.text[self.at..self.end()]
            .chars()
            .take(count)
            .map(char::len_utf8)
            .sum::<usize>();
    }
    fn draw(&self, title: &str, dirty: bool, status: &str) -> io::Result<()> {
        let mut ws = libc::winsize {
            ws_row: 0,
            ws_col: 0,
            ws_xpixel: 0,
            ws_ypixel: 0,
        };
        // SAFETY: stdout is a terminal and ws is a writable winsize.
        unsafe {
            libc::ioctl(1, libc::TIOCGWINSZ, &mut ws);
        }
        let cols = (ws.ws_col as usize).max(2) - 1;
        let rows = (ws.ws_row as usize).saturating_sub(2).max(1);
        let line = self.text[..self.at].matches('\n').count();
        let x = self.text[self.start()..self.at]
            .chars()
            .map(width)
            .sum::<usize>();
        let first = line.saturating_sub(rows - 1);
        let skip = x.saturating_sub(cols - 1);
        let bar = format!(
            "{}{}  ·  {}",
            if dirty { "* " } else { "" },
            title,
            line + 1
        );
        let mut frame = format!(
            "\x1b[?25l\x1b[H\x1b[2J\x1b[30;46m{}\x1b[0m",
            clip(&bar, 0, cols)
        );
        for (i, s) in self.text.split('\n').skip(first).take(rows).enumerate() {
            frame.push_str(&format!("\x1b[{};1H{}", i + 2, clip(s, skip, cols)));
        }
        frame.push_str(&format!(
            "\x1b[{};1H\x1b[36m{}\x1b[0m\x1b[{};{}H\x1b[?25h",
            rows + 2,
            clip(status, 0, cols),
            line - first + 2,
            x - skip + 1
        ));
        let mut out = io::stdout().lock();
        out.write_all(frame.as_bytes())?;
        out.flush()
    }
}

pub fn run(name: &OsStr) -> io::Result<i32> {
    if !io::stdin().is_terminal() || !io::stdout().is_terminal() {
        return Err(io::Error::other("se necesita una terminal interactiva"));
    }
    let path = Path::new(name);
    let mut original = read(path)?;
    let mut b = Buffer {
        text: original.clone().unwrap_or_default(),
        at: 0,
    };
    let title = path.file_name().unwrap_or(name).to_string_lossy();
    let old = termios::tcgetattr(io::stdin())?;
    let mut raw = old.clone();
    termios::cfmakeraw(&mut raw);
    termios::tcsetattr(io::stdin(), SetArg::TCSANOW, &raw)?;
    let _screen = Screen(old);
    print!("\x1b[?1049h\x1b[?2004h");
    const KEYS: &str = "Esc menú  ^S guardar  ^Q salir";
    let mut status = KEYS.to_owned();
    let mut bytes = [0u8; 4096];
    let mut utf8 = Vec::new();
    let mut menu = false;
    let mut discard = false;
    let mut csi = None::<String>;
    let mut paste = false;
    loop {
        let changed = b.text != original.as_deref().unwrap_or("");
        b.draw(&title, changed, &status)?;
        let n = io::stdin().read(&mut bytes)?;
        if n == 0 {
            return Ok(1);
        }
        for &c in &bytes[..n] {
            if let Some(seq) = &mut csi {
                if (0x40..=0x7e).contains(&c) || seq.len() > 24 {
                    if !paste {
                        match c {
                            b'A' => b.vertical(true),
                            b'B' => b.vertical(false),
                            b'C' | b'D' if seq == "1;5" => b.word(c == b'C'),
                            b'C' => b.at += b.text[b.at..].chars().next().map_or(0, char::len_utf8),
                            b'D' => b.left(),
                            b'H' => b.at = b.start(),
                            b'F' => b.at = b.end(),
                            b'~' if seq == "3" && b.at < b.text.len() => {
                                b.text.remove(b.at);
                            }
                            b'~' if seq == "200" => paste = true,
                            _ => (),
                        }
                    } else if c == b'~' && seq == "201" {
                        paste = false;
                    }
                    csi = None;
                    status = KEYS.to_owned();
                } else {
                    seq.push(c as char)
                }
                continue;
            }
            if menu && matches!(c, b'[' | b'O') {
                menu = false;
                csi = Some(String::new());
                continue;
            }
            if c == 27 {
                menu = true;
                status = "W guardar y salir · S guardar · Q salir".to_owned();
                continue;
            }
            let key = if paste {
                menu = false;
                if c < 32 && !matches!(c, 9 | 10 | 13) {
                    continue;
                }
                c
            } else if menu {
                menu = false;
                match c.to_ascii_lowercase() {
                    b's' => 19,
                    b'w' => 23,
                    b'q' => 17,
                    _ => {
                        status = KEYS.to_owned();
                        continue;
                    }
                }
            } else {
                c
            };
            status = KEYS.to_owned();
            if key == 17 {
                if discard || b.text == original.as_deref().unwrap_or("") {
                    return Ok(if discard { 1 } else { 0 });
                }
                discard = true;
                status = "^Q o Esc Q otra vez descarta".to_owned();
                continue;
            }
            discard = false;
            match key {
                19 | 23 => match save(path, original.as_deref(), &b.text) {
                    Ok(()) => {
                        if key == 23 {
                            return Ok(0);
                        }
                        original = Some(b.text.clone());
                        status = "Guardado · Esc menú".to_owned();
                    }
                    Err(e) => status = format!("Error: {e}"),
                },
                1 => b.at = b.start(),
                5 => b.at = b.end(),
                8 | 127 if b.at > 0 => {
                    b.left();
                    b.text.remove(b.at);
                }
                9 | 10 | 13 | 32..=126 | 128..=255 => {
                    utf8.push(if key == 13 { 10 } else { key });
                    match std::str::from_utf8(&utf8) {
                        Ok(s) => {
                            if b.text.len() + s.len() <= LIMIT {
                                b.text.insert_str(b.at, s);
                                b.at += s.len();
                            } else {
                                status = "Límite de 1 MiB".to_owned();
                            }
                            utf8.clear();
                        }
                        Err(e) if e.error_len().is_some() => utf8.clear(),
                        _ => (),
                    }
                }
                _ => (),
            }
        }
    }
}
