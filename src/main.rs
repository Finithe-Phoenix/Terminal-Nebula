mod doctor;
mod editor;
mod input;
mod linux;
#[cfg(not(feature = "apk-tools"))]
mod live;
mod project_cli;
#[cfg(not(feature = "apk-tools"))]
mod pty;
mod tasks;
use std::{
    env,
    fs::{self, File},
    io,
    os::unix::{fs::OpenOptionsExt, process::ExitStatusExt},
    path::PathBuf,
    process::{self, Command},
    time::Instant,
};

#[cfg(feature = "apk-tools")]
const HELP: &str = "neb new NOMBRE | list [--json] | cd NOMBRE RUTA | run NOMBRE PROGRAMA [ARG...]";

#[cfg(not(feature = "apk-tools"))]
const HELP: &str =
    "neb shell [NOMBRE] | new NOMBRE | list [--json] | cd NOMBRE RUTA | run NOMBRE PROGRAMA [ARG...]
neb session list
neb session new|info|attach|detach|stop|capture NOMBRE
neb session rename NOMBRE NUEVO
Ctrl+] desconecta el cliente y deja viva la shell.";

pub(crate) fn tty_size() -> io::Result<nix::pty::Winsize> {
    tty_size_for(nix::libc::STDIN_FILENO)
}

fn tty_size_for(fd: std::os::fd::RawFd) -> io::Result<nix::pty::Winsize> {
    use nix::{errno::Errno, libc, pty::Winsize};
    let mut ws = Winsize {
        ws_row: 0,
        ws_col: 0,
        ws_xpixel: 0,
        ws_ypixel: 0,
    };
    // SAFETY: TIOCGWINSZ writes into a live, correctly sized winsize.
    Errno::result(unsafe { libc::ioctl(fd, libc::TIOCGWINSZ, &mut ws) })?;
    Ok(ws)
}

fn run() -> io::Result<i32> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let action = args.first().and_then(|s| s.to_str()).unwrap_or("");
    match (action, args.len()) {
        (_, 0) | ("--help" | "-h", _) => {
            println!(
                "{HELP}\nneb status [NOMBRE] [--json]\n{}\nneb edit ARCHIVO\n{}\n{}",
                project_cli::HELP,
                doctor::HELP,
                linux::HELP
            );
            if option_env!("NEBULA_TOOL_DIGESTS").is_some() {
                println!("{}", neb_core::tools::HELP);
            }
            return Ok(0);
        }
        ("linux", _) => return linux::run(&args[1..]),
        ("doctor", _) => return doctor::run(&args[1..]),
        ("tool", _) => return neb_core::tools::dispatch(&args[1..]),
        ("edit", 2) => return editor::run(&args[1]),
        ("workspace", _) => return project_cli::dispatch(&args[1..]),
        ("--version" | "-V", 1) => {
            println!("neb {} ({})", env!("CARGO_PKG_VERSION"), env::consts::ARCH);
            #[cfg(feature = "apk-tools")]
            if let Some(revision) = option_env!("NEBULA_APK_REVISION") {
                if let Some(version) = option_env!("NEBULA_APK_VERSION") {
                    println!("APK {version}");
                }
                println!("Git {revision}");
            }
            return Ok(0);
        }
        #[cfg(not(feature = "apk-tools"))]
        ("shell", 1) => return Ok(exit_code(pty::shell(&env::current_dir()?)?)),
        #[cfg(not(feature = "apk-tools"))]
        ("session", _) => return live::dispatch(&args[1..], &root()?.join("live")),
        #[cfg(not(feature = "apk-tools"))]
        ("shell", 2) => {}
        ("status", 1 | 2) => {}
        ("status", 3) if args[2] == "--json" => {}
        ("list", 2) if args[1] == "--json" => {}
        ("list", 1) | ("new", 2) | ("cd", 3) | ("run", 3..) => {}
        _ => return Err(io::Error::other(HELP)),
    }
    if env::var_os("NEBULA_PRIVATE").is_some() {
        return Err(io::Error::other(
            "las tareas guardadas no están disponibles en pestañas privadas",
        ));
    }
    let root = root()?;
    let store = root.join("sessions");
    fs::create_dir_all(&store)?;
    let db = tasks::Store::open(&store)?;
    if action == "list" {
        db.list(args.len() == 2)?;
        return Ok(0);
    }
    if action == "status" {
        let json = args.last().is_some_and(|arg| arg == "--json");
        let name = if args.len() == 1 + usize::from(json) {
            None
        } else {
            Some(session_name(&args[1])?)
        };
        return db.status(&store, name, json).map(|_| 0);
    }
    let name = session_name(&args[1])?;

    let lock = File::options()
        .write(true)
        .create(true)
        .truncate(false)
        .mode(0o600)
        .custom_flags(nix::libc::O_NOFOLLOW)
        .open(store.join(format!("{name}.lock")))?;
    lock.try_lock()
        .map_err(|e| io::Error::other(format!("no se pudo bloquear {name}: {e}")))?;
    if action == "new" {
        db.create(name, &env::current_dir()?)?;
        return Ok(0);
    }
    let working = db.read(name)?;
    if action == "cd" {
        let dir = working.join(&args[2]).canonicalize()?;
        if !dir.is_dir() {
            return Err(io::Error::other("se requiere un directorio"));
        }
        db.change_dir(name, &dir)?;
        return Ok(0);
    }
    let attempt = db.begin_attempt(&store, name)?;
    let start = Instant::now();
    let status = match action {
        #[cfg(not(feature = "apk-tools"))]
        "shell" => pty::shell(&working)?,
        _ => match Command::new(&args[2])
            .args(&args[3..])
            .current_dir(&working)
            .env_remove("PWD")
            .spawn()
        {
            Ok(mut child) => child.wait()?,
            Err(error) => {
                db.launch_failed(name, &attempt)?;
                return Err(error);
            }
        },
    };
    let code = exit_code(status);
    db.finish(name, &attempt, code, start.elapsed().as_millis() as i64)?;
    Ok(code)
}

fn main() {
    process::exit(run().unwrap_or_else(|e| {
        eprintln!("neb: {e}");
        1
    }))
}

fn exit_code(status: process::ExitStatus) -> i32 {
    status
        .code()
        .unwrap_or_else(|| 128 + status.signal().unwrap_or(0))
}

fn session_name(value: &std::ffi::OsStr) -> io::Result<&str> {
    let name = value.to_str().unwrap_or("");
    if !(1..=48).contains(&name.len())
        || !name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
    {
        return Err(io::Error::other(
            "usa 1 a 48 caracteres ASCII alfanuméricos, - o _",
        ));
    }
    Ok(name)
}

fn root() -> io::Result<PathBuf> {
    env::var_os("NEBULA_HOME")
        .map(PathBuf::from)
        .or_else(|| env::home_dir().map(|p| p.join(".nebula")))
        .filter(|p| p.is_absolute())
        .ok_or_else(|| io::Error::other("define NEBULA_HOME con una ruta absoluta"))
}
