//! Live sessions are distinct from the on-disk working-directory presets.
mod client;
mod server;
mod wire;

use crate::{HELP, pty, session_name};
use nix::unistd::Uid;
use std::{
    env,
    ffi::OsString,
    fs::{self, File},
    io::{self, BufRead, BufReader, Read, Write},
    os::unix::{
        fs::{DirBuilderExt, FileTypeExt, MetadataExt},
        process::CommandExt,
    },
    path::{Path, PathBuf},
    process::{Command, Stdio},
};

fn ensure_private(dir: &Path) -> io::Result<()> {
    fs::DirBuilder::new()
        .recursive(true)
        .mode(0o700)
        .create(dir)?;
    let meta = dir.symlink_metadata()?;
    if !meta.is_dir() || meta.uid() != Uid::effective().as_raw() || meta.mode() & 0o077 != 0 {
        return Err(io::Error::other(
            "el directorio de sesiones vivas debe ser privado (0700) y propio",
        ));
    }
    Ok(())
}

fn path(dir: &Path, name: &str) -> io::Result<PathBuf> {
    let path = dir.join(format!("{name}.sock"));
    if path.as_os_str().len() >= 108 {
        return Err(io::Error::other(
            "ruta de socket demasiado larga, acorta NEBULA_HOME o el nombre",
        ));
    }
    Ok(path)
}

fn registry_lock(dir: &Path) -> io::Result<File> {
    let f = File::open(dir)?;
    f.lock()?;
    Ok(f)
}

// Only reclaim an owned, unlistened socket while holding the registry lock.
// Never unlink symlinks, ordinary files, busy or unresponsive endpoints.
fn available(path: &Path) -> io::Result<()> {
    match path.symlink_metadata() {
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(()),
        Err(e) => Err(e),
        Ok(meta) if meta.file_type().is_socket() && meta.uid() == Uid::effective().as_raw() => {
            match wire::connect(path) {
                Err(e) if e.kind() == io::ErrorKind::ConnectionRefused => fs::remove_file(path),
                Ok(_) => Err(io::Error::other("la sesión ya existe")),
                Err(e) => Err(e),
            }
        }
        _ => Err(io::Error::other("ruta de sesión ocupada")),
    }
}

pub fn open_project(
    dir: &Path,
    home: &Path,
    project: &neb_core::workspace::Workspace,
) -> io::Result<()> {
    use neb_core::workspace::resolve;
    ensure_private(dir)?;
    let mut nodes = Vec::new();
    {
        let _lock = registry_lock(dir)?;
        for (i, pane) in project.panes.iter().enumerate() {
            let label = format!("{}-{}", project.name, i + 1);
            available(&path(dir, &label)?)?;
            nodes.push((label, resolve(home, &pane.dir)?, pane));
        }
    }
    for (label, cwd, pane) in nodes {
        launch(&label, Some((&cwd, pane)))?;
    }
    println!("neb session attach {}-{}", project.name, project.focus);
    Ok(())
}

fn launch(name: &str, pane: Option<(&Path, &neb_core::workspace::Pane)>) -> io::Result<()> {
    let mut cmd = Command::new(env::current_exe()?);
    if let Some((cwd, p)) = pane {
        cmd.current_dir(cwd).env_remove("PWD");
        if p.profile == neb_core::workspace::Profile::C {
            cmd.env("LC_ALL", "C");
        }
    }
    let script = pane.map(|(_, p)| p.startup.as_str()).unwrap_or("");
    let action = if script.is_empty() {
        "__serve"
    } else {
        "__serve_command"
    };
    cmd.args(["session", action, name])
        .stdin(if script.is_empty() {
            Stdio::null()
        } else {
            Stdio::piped()
        })
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    // SAFETY: setsid is async-signal-safe and takes no pointers.
    unsafe {
        cmd.pre_exec(|| {
            nix::unistd::setsid()?;
            Ok(())
        });
    }
    let mut owner = cmd.spawn()?;
    if let Some(mut input) = owner.stdin.take() {
        input.write_all(script.as_bytes())?;
    }
    let mut result = String::new();
    BufReader::new(owner.stdout.take().unwrap()).read_line(&mut result)?;
    if let Some(msg) = result.strip_prefix("OK ") {
        print!("{msg}");
        return Ok(());
    }
    owner.wait()?;
    Err(io::Error::other(
        if result.is_empty() {
            "falló el gestor"
        } else {
            result.trim()
        }
        .to_owned(),
    ))
}

fn list(dir: &Path) -> io::Result<()> {
    let mut names = Vec::new();
    for entry in fs::read_dir(dir)? {
        let entry = entry?;
        if !entry.file_type()?.is_socket() {
            continue;
        }
        let file = entry.file_name();
        if let Some(name) = file.to_str().and_then(|s| s.strip_suffix(".sock"))
            && session_name(name.as_ref()).is_ok()
        {
            names.push(name.to_owned());
        }
    }
    names.sort();
    println!("SESIÓN\tPID\tESTADO");
    for name in names {
        let path = path(dir, &name)?;
        match wire::connect(&path) {
            Ok(fd) => {
                if let Ok(info) = wire::request(&fd, "info") {
                    println!("{info}")
                }
            }
            Err(e) if e.kind() == io::ErrorKind::ConnectionRefused => {
                let _lock = registry_lock(dir)?;
                let _ = available(&path);
            }
            Err(e) if e.kind() == io::ErrorKind::NotFound => {}
            Err(e) => return Err(e),
        }
    }
    Ok(())
}

pub fn dispatch(args: &[OsString], dir: &Path) -> io::Result<i32> {
    ensure_private(dir)?;
    let command = args.first().and_then(|s| s.to_str()).unwrap_or("");
    if command == "list" && args.len() == 1 {
        list(dir)?;
        return Ok(0);
    }
    if args.len() != if command == "rename" { 3 } else { 2 } {
        return Err(io::Error::other(HELP));
    }
    let name = session_name(&args[1])?;
    let path = path(dir, name)?;
    match command {
        "new" => launch(name, None)?,
        "__serve" | "__serve_command" => {
            let mut shell = pty::shell_command();
            if command == "__serve_command" {
                let mut script = String::new();
                io::stdin().take(1025).read_to_string(&mut script)?;
                if script.len() > 1024 {
                    return Err(io::Error::other("inicio demasiado largo"));
                }
                shell = neb_core::workspace::startup_shell(shell.get_program(), &script);
            }
            return match server::serve(dir, name, &path, shell) {
                Ok(()) => Ok(0),
                Err(e) => {
                    println!("Error: {e}");
                    Ok(1)
                }
            };
        }
        "attach" => return client::attach(wire::connect(&path)?),
        "capture" => client::capture(wire::connect(&path)?)?,
        "detach" | "stop" | "rename" | "info" => {
            let request = if command == "rename" {
                format!("rename {}", session_name(&args[2])?)
            } else {
                command.to_owned()
            };
            println!("{}", wire::request(&wire::connect(&path)?, &request)?);
        }
        _ => return Err(io::Error::other(HELP)),
    }
    Ok(0)
}
