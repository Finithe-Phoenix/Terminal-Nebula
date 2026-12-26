//! Interactive PTY probe. Store only the expected step name and window sizes.
use crate::doctor::{new_report, record};
use nix::{
    errno::Errno,
    poll::{PollFd, PollFlags, poll},
    sys::termios::{self, SetArg, Termios},
    unistd::read,
};
use serde_json::json;
use std::{
    env,
    ffi::OsString,
    io::{self, IsTerminal, Write},
    os::fd::AsFd,
    time::{Duration, Instant},
};

struct Raw(Termios);
impl Drop for Raw {
    fn drop(&mut self) {
        let _ = io::stdout().write_all(b"\x1b[?2004l\r\n");
        let _ = termios::tcsetattr(io::stdin(), SetArg::TCSAFLUSH, &self.0);
    }
}

fn dimensions() -> io::Result<[u16; 2]> {
    let ws = crate::tty_size()?;
    if ws.ws_row == 0 || ws.ws_col == 0 {
        return Err(io::Error::other("terminal sin dimensiones"));
    }
    Ok([ws.ws_row, ws.ws_col])
}

fn expect(options: &[&[u8]]) -> io::Result<()> {
    let stdin = io::stdin();
    let mut input = [0u8; 64];
    let mut n = 0;
    let mut invalid = false;
    let deadline = Instant::now() + Duration::from_secs(180);
    while Instant::now() < deadline {
        let mut fd = [PollFd::new(stdin.as_fd(), PollFlags::POLLIN)];
        match poll(&mut fd, 500u16) {
            Ok(0) | Err(Errno::EINTR) => continue,
            Err(e) => return Err(e.into()),
            _ => {}
        }
        let count = read(&stdin, &mut input[n..])?;
        if count == 0 || input[n..n + count].contains(&3) {
            return Err(io::Error::other("prueba cancelada"));
        }
        // After a mismatch keep consuming typed or pasted bytes here.
        // Returning immediately would let a trailing line reach the shell.
        if invalid {
            continue;
        }
        n += count;
        if options.contains(&&input[..n]) {
            return Ok(());
        }
        if !options.iter().any(|s| s.starts_with(&input[..n])) {
            invalid = true;
            n = 0;
            io::stdout().write_all(b"Entrada incorrecta\r\nCtrl+C para salir\r\n")?;
        }
    }
    Err(io::Error::new(io::ErrorKind::TimedOut, "tiempo agotado"))
}

pub fn run(slot: u8, name: &OsString, keys: bool) -> io::Result<i32> {
    let stdin = io::stdin();
    if !stdin.is_terminal() || !io::stdout().is_terminal() {
        return Err(io::Error::other("se necesita una terminal interactiva"));
    }
    let old = termios::tcgetattr(&stdin)?;
    let mut raw = old.clone();
    termios::cfmakeraw(&mut raw);
    let mut file = Some(new_report(name)?);
    let mode = if keys { "keys" } else { "input" };
    record(
        &mut file,
        json!({"schema":1, "mode":mode, "slot":slot, "arch":env::consts::ARCH, "os":env::consts::OS}),
    )?;
    termios::tcsetattr(&stdin, SetArg::TCSAFLUSH, &raw)?;
    let guard = Raw(old);
    let mut out = io::stdout().lock();
    write!(out, "\x1b[?2004hPanel {slot} · Ctrl+C cancela\r\n")?;
    let text = format!("café{slot}");
    let combined = format!("cafe\u{301}{slot}");
    let mut step = |name: &str, prompt: &str, options: &[&[u8]]| -> io::Result<()> {
        write!(out, "{prompt}\r\n")?;
        out.flush()?;
        expect(options).map_err(|e| io::Error::other(format!("{name} · {e}")))?;
        record(&mut file, json!({"step":name}))
    };
    if keys {
        step("slot", &format!("Pulsa {slot}"), &[&[b'0' + slot]])?;
        step("f1", "Pulsa F1", &[b"\x1bOP"])?;
        step("shift_f5", "Mayús+F5", &[b"\x1b[15;2~"])?;
        step("ctrl_home", "Ctrl+Inicio", &[b"\x1b[1;5H"])?;
        step("insert", "Pulsa Insert", &[b"\x1b[2~"])?;
        step("alt_delete", "Alt+Supr", &[b"\x1b[3;3~"])?;
        step("ctrl_space", "Ctrl+Espacio", &[b"\0"])?;
        step("f12", "Pulsa F12", &[b"\x1b[24~"])?;
        step("touch_f11", "Toca F11", &[b"\x1b[23~"])?;
        drop(out);
        drop(guard);
        record(&mut file, json!({"complete":true}))?;
        println!("Teclas OK · {slot}");
        return Ok(0);
    }
    step(
        "utf8",
        &format!("{text} + Intro"),
        &[
            format!("{text}\r").as_bytes(),
            format!("{text}\n").as_bytes(),
            format!("{combined}\r").as_bytes(),
            format!("{combined}\n").as_bytes(),
        ],
    )?;
    step("tab", "Pulsa Tab", &[b"\t"])?;
    step("left", "Flecha izquierda", &[b"\x1b[D", b"\x1bOD"])?;
    step("ctrl", "Pulsa Ctrl+A", &[b"\x01"])?;
    step(
        "paste",
        "Pega dos líneas\r\n#1 y #2 sin Intro",
        &[b"\x1b[200~#1\r#2\x1b[201~", b"\x1b[200~#1\n#2\x1b[201~"],
    )?;
    let before = dimensions()?;
    write!(out, "Cambia tamaño\r\ny pulsa Intro\r\n")?;
    out.flush()?;
    expect(&[b"\r", b"\n"])?;
    let after = dimensions()?;
    if after == before {
        return Err(io::Error::other("el tamaño del PTY no cambió"));
    }
    drop(out);
    drop(guard);
    record(
        &mut file,
        json!({"step":"resize","before":before,"after":after}),
    )?;
    record(&mut file, json!({"complete":true}))?;
    println!("Entrada OK · {slot}");
    Ok(0)
}
