#[cfg(not(feature = "apk-tools"))]
mod live;
#[cfg(not(feature = "apk-tools"))]
mod pty;
use std::{
    env,
    fs::{self, File},
    io::{self, Write},
    os::unix::{
        ffi::{OsStrExt, OsStringExt},
        fs::OpenOptionsExt,
        process::ExitStatusExt,
    },
    path::{Path, PathBuf},
    process::{self, Command},
    time::Instant,
};

#[cfg(feature = "apk-tools")]
const HELP: &str = "neb new NOMBRE | list | cd NOMBRE RUTA | run NOMBRE PROGRAMA [ARG...]";

#[cfg(not(feature = "apk-tools"))]
const HELP: &str =
    "neb shell [NOMBRE] | new NOMBRE | list | cd NOMBRE RUTA | run NOMBRE PROGRAMA [ARG...]
neb session list
neb session new|info|attach|detach|stop|capture NOMBRE
neb session rename NOMBRE NUEVO
Ctrl+] desconecta el cliente y deja viva la shell.";

struct Session {
    dir: PathBuf,
    result: String,
}

impl Session {
    fn read(path: &Path) -> io::Result<Self> {
        let bytes = fs::read(path)?;
        let pos = bytes
            .iter()
            .position(|b| *b == b'\n')
            .ok_or_else(|| io::Error::other("estado dañado"))?;
        let (result, dir) = (&bytes[..pos], &bytes[pos + 1..]);
        let dir = PathBuf::from(std::ffi::OsString::from_vec(dir.to_vec()));
        if !dir.is_absolute() {
            return Err(io::Error::other("directorio inválido"));
        }
        Ok(Self {
            dir,
            result: String::from_utf8_lossy(result).into_owned(),
        })
    }
    fn save(&self, path: &Path) -> io::Result<()> {
        let tmp = path.with_extension("tmp");
        let mut f = File::options()
            .create(true)
            .truncate(true)
            .write(true)
            .mode(0o600)
            .open(&tmp)?;
        writeln!(f, "{}", self.result)?;
        f.write_all(self.dir.as_os_str().as_bytes())?;
        f.sync_all()?;
        fs::rename(tmp, path)?;
        File::open(path.parent().unwrap())?.sync_all()
    }
}

fn run() -> io::Result<i32> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let action = args.first().and_then(|s| s.to_str()).unwrap_or("");
    match (action, args.len()) {
        (_, 0) | ("--help" | "-h", _) => {
            println!("{HELP}");
            return Ok(0);
        }
        ("--version" | "-V", 1) => {
            println!("neb {} ({})", env!("CARGO_PKG_VERSION"), env::consts::ARCH);
            return Ok(0);
        }
        #[cfg(not(feature = "apk-tools"))]
        ("shell", 1) => return Ok(exit_code(pty::shell(&env::current_dir()?)?)),
        #[cfg(not(feature = "apk-tools"))]
        ("session", _) => return live::dispatch(&args[1..], &root()?.join("live")),
        #[cfg(not(feature = "apk-tools"))]
        ("shell", 2) => {}
        ("list", 1) | ("new", 2) | ("cd", 3) | ("run", 3..) => {}
        _ => return Err(io::Error::other(HELP)),
    }
    let root = root()?;
    let store = root.join("sessions");
    fs::create_dir_all(&store)?;
    if action == "list" {
        let mut files = fs::read_dir(store)?
            .map(|e| e.map(|entry| entry.path()))
            .collect::<io::Result<Vec<_>>>()?;
        files.sort();
        println!("SESIÓN\tSALIDA\tTIEMPO\tDIRECTORIO");
        for path in files {
            if path.extension().is_some_and(|x| x == "state") {
                let session = Session::read(&path)?;
                println!(
                    "{}\t{}\t{:?}",
                    path.file_stem().unwrap().to_string_lossy(),
                    session.result,
                    session.dir
                );
            }
        }
        return Ok(0);
    }
    let name = session_name(&args[1])?;
    let path = store.join(format!("{name}.state"));
    let lock = File::options()
        .write(true)
        .create(true)
        .truncate(false)
        .mode(0o600)
        .open(path.with_extension("lock"))?;
    lock.try_lock()
        .map_err(|e| io::Error::other(format!("no se pudo bloquear {name}: {e}")))?;
    if action == "new" {
        if path.try_exists()? {
            return Err(io::Error::other("la sesión ya existe"));
        }
        Session {
            dir: env::current_dir()?,
            result: "-\t-".into(),
        }
        .save(&path)?;
        return Ok(0);
    }
    let mut session = Session::read(&path)?;
    if action == "cd" {
        let dir = session.dir.join(&args[2]).canonicalize()?;
        if !dir.is_dir() {
            return Err(io::Error::other("se requiere un directorio"));
        }
        session.dir = dir;
        session.save(&path)?;
        return Ok(0);
    }
    let start = Instant::now();
    let status = match action {
        #[cfg(not(feature = "apk-tools"))]
        "shell" => pty::shell(&session.dir)?,
        _ => Command::new(&args[2])
            .args(&args[3..])
            .current_dir(&session.dir)
            .env_remove("PWD")
            .status()?,
    };
    let code = exit_code(status);
    session.result = format!("{code}\t{}ms", start.elapsed().as_millis());
    session.save(&path)?;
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
