//! Android package manager owns every executable. Never copy code into HOME.
use sha2::{Digest, Sha256};
use std::{
    env,
    ffi::OsString,
    fs::{self, File},
    io::{self, Read},
    os::unix::fs::{OpenOptionsExt, symlink},
    path::{Path, PathBuf},
    sync::{
        OnceLock,
        atomic::{AtomicU64, Ordering},
    },
};

pub const HELP: &str = "neb tool list | search TEXTO | version NOMBRE | verify [NOMBRE]
neb tool install|remove|update git|python";
const DIGESTS: Option<&str> = option_env!("NEBULA_TOOL_DIGESTS");
struct Tool {
    name: &'static str,
    version: &'static str,
    exe: &'static str,
    commands: &'static [&'static str],
}
static TOOLS: [Tool; 2] = [
    Tool {
        name: "git",
        version: "2.56.1",
        exe: "libneb_git.so",
        commands: &["git"],
    },
    Tool {
        name: "python",
        version: "3.14.11",
        exe: "libneb_python.so",
        commands: &["python3", "python"],
    },
];
// The package directory is immutable during this process. Preflight and
// the first PTY share the same result even if both start simultaneously.
#[derive(Default)]
struct Verified(OnceLock<(PathBuf, [bool; TOOLS.len()])>);

impl Verified {
    fn check(&self, lib: &Path, manifest: &str) -> [bool; TOOLS.len()] {
        let (directory, results) = self.0.get_or_init(|| {
            (
                lib.to_owned(),
                std::array::from_fn(|i| TOOLS[i].verify(lib, manifest).is_ok()),
            )
        });
        if directory == lib {
            *results
        } else {
            [false; TOOLS.len()]
        }
    }
}

static VERIFIED: Verified = Verified(OnceLock::new());

pub(crate) fn preflight(lib: &Path) {
    if let Some(manifest) = DIGESTS {
        VERIFIED.check(lib, manifest);
    }
}

fn bin_dir(home: &Path) -> io::Result<PathBuf> {
    let bin = home.join(".nebula-bin");
    fs::create_dir_all(&bin)?;
    if !bin.symlink_metadata()?.is_dir() {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    Ok(bin)
}
fn lock(bin: &Path) -> io::Result<File> {
    let file = File::options()
        .read(true)
        .custom_flags(nix::libc::O_DIRECTORY | nix::libc::O_NOFOLLOW)
        .open(bin)?;
    file.lock()?;
    Ok(file)
}

fn link(bin: &Path, command: &str, exe: &Path) -> io::Result<()> {
    static SERIAL: AtomicU64 = AtomicU64::new(0);
    if !exe.is_absolute() || !exe.is_file() {
        return Err(io::ErrorKind::NotFound.into());
    }
    let name = bin.join(command);
    match name.symlink_metadata() {
        Ok(meta) if !meta.is_symlink() => {
            return Err(io::Error::other(format!("{command} ya existe")));
        }
        Ok(_) if fs::read_link(&name)? == exe => return Ok(()),
        Ok(_) => (),
        Err(e) if e.kind() == io::ErrorKind::NotFound => (),
        Err(e) => return Err(e),
    }
    let tmp = bin.join(format!(
        ".neb-{}-{}",
        std::process::id(),
        SERIAL.fetch_add(1, Ordering::Relaxed)
    ));
    symlink(exe, &tmp)?;
    if let Err(e) = fs::rename(&tmp, name) {
        let _ = fs::remove_file(tmp);
        return Err(e);
    }
    Ok(())
}

impl Tool {
    fn verify(&self, lib: &Path, manifest: &str) -> io::Result<()> {
        let mut found = false;
        let mut buffer = vec![0; 65536];
        for entry in manifest.lines() {
            let (digest, name) = entry
                .split_once(' ')
                .ok_or_else(|| io::Error::other("catálogo incompleto"))?;
            if (name == "libneb_git.so") != (self.name == "git") {
                continue;
            }
            found |= name == self.exe;
            let mut f = File::options()
                .read(true)
                .custom_flags(nix::libc::O_NOFOLLOW | nix::libc::O_NONBLOCK)
                .open(lib.join(name))?;
            if !f.metadata()?.is_file() {
                return Err(io::ErrorKind::InvalidData.into());
            }
            let mut hasher = Sha256::new();
            loop {
                match f.read(&mut buffer) {
                    Ok(0) => break,
                    Ok(n) => hasher.update(&buffer[..n]),
                    Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
                    Err(e) => return Err(e),
                }
            }
            if crate::sha256_hex(hasher.finalize()) != digest {
                return Err(io::Error::other(format!("integridad incorrecta en {name}")));
            }
        }
        if !found {
            return Err(io::Error::other("falta ejecutable en catálogo"));
        }
        Ok(())
    }
    fn flag(&self, bin: &Path) -> PathBuf {
        bin.join(format!(".disabled-{}", self.name))
    }
    fn hide_links(&self, bin: &Path) -> io::Result<()> {
        for name in self.commands {
            let path = bin.join(name);
            if fs::read_link(&path).is_ok_and(|p| p.file_name().is_some_and(|n| n == self.exe)) {
                fs::remove_file(path)?;
            }
        }
        Ok(())
    }
    fn reconcile(&self, bin: &Path, lib: &Path) -> io::Result<()> {
        if self.flag(bin).try_exists()? {
            return self.hide_links(bin);
        }
        for cmd in self.commands {
            link(bin, cmd, &lib.join(self.exe))?;
        }
        Ok(())
    }
    fn change(&self, bin: &Path, lib: &Path, manifest: &str, op: &str) -> io::Result<()> {
        let flag = self.flag(bin);
        match op {
            "remove" => {
                if !flag.try_exists()? {
                    File::create_new(flag)?.sync_all()?;
                }
            }
            "install" | "update" => {
                self.verify(lib, manifest)?;
                if op == "install" && flag.try_exists()? {
                    fs::remove_file(flag)?;
                }
            }
            _ => return Err(io::Error::other(HELP)),
        }
        self.reconcile(bin, lib)
    }
}

// Reconcile on each shell start, including after a process died mid-activation.
// PackageManager binaries are immutable for the lifetime of the app process.
pub(crate) fn tool_path(home: &Path, lib: &Path) -> io::Result<PathBuf> {
    let bin = bin_dir(home)?;
    let _lock = lock(&bin)?;
    link(&bin, "neb", &lib.join("libneb_cli.so"))?;
    if let Some(manifest) = DIGESTS {
        for (t, valid) in TOOLS.iter().zip(VERIFIED.check(lib, manifest)) {
            if valid {
                let _ = t.reconcile(&bin, lib);
            } else {
                let _ = t.hide_links(&bin);
            }
        }
    }
    Ok(bin)
}

/// Resolve only enabled package tools. Never execute a PATH override during diagnostics.
pub fn enabled_tools() -> io::Result<[Option<PathBuf>; 2]> {
    let manifest = DIGESTS.ok_or_else(|| io::Error::other("se requiere la APK de Nebula"))?;
    let bin = env::home_dir()
        .ok_or_else(|| io::Error::other("falta HOME"))?
        .join(".nebula-bin");
    let lib = env::current_exe()?
        .parent()
        .ok_or_else(|| io::Error::other("falta APK"))?
        .to_owned();
    let valid = VERIFIED.check(&lib, manifest);
    Ok(std::array::from_fn(|i| {
        let tool = &TOOLS[i];
        let exe = lib.join(tool.exe);
        (valid[i]
            && matches!(tool.flag(&bin).try_exists(), Ok(false))
            && fs::read_link(bin.join(tool.commands[0])).as_ref().ok() == Some(&exe))
        .then_some(exe)
    }))
}

pub fn doctor_tools() -> io::Result<[PathBuf; 2]> {
    let [git, python] = enabled_tools()?;
    let require = |path: Option<PathBuf>, name: &str| {
        path.ok_or_else(|| {
            io::Error::other(format!(
                "comprueba neb tool verify y neb tool install {name}"
            ))
        })
    };
    Ok([require(git, "git")?, require(python, "python")?])
}

pub fn dispatch(args: &[OsString]) -> io::Result<i32> {
    let manifest =
        DIGESTS.ok_or_else(|| io::Error::other("el catálogo se distribuye en la APK"))?;
    let home = env::home_dir().ok_or_else(|| io::Error::other("falta HOME"))?;
    let bin = bin_dir(&home)?;
    let exe = env::current_exe()?;
    let lib = exe
        .parent()
        .ok_or_else(|| io::Error::other("ubicación de APK desconocida"))?;
    let _lock = lock(&bin)?;
    let op = args.first().and_then(|a| a.to_str()).unwrap_or("list");
    let name = args.get(1).and_then(|a| a.to_str()).unwrap_or("");
    if !matches!(
        (op, args.len()),
        ("list", 0 | 1)
            | ("verify", 1 | 2)
            | ("search" | "version" | "install" | "update" | "remove", 2)
    ) {
        return Err(io::Error::other(HELP));
    }
    let mut found = false;
    for t in &TOOLS {
        let selected = match op {
            "list" => true,
            "search" => t.name.contains(&name.to_ascii_lowercase()),
            "verify" if args.len() == 1 => true,
            _ => t.commands.contains(&name),
        };
        if !selected {
            continue;
        }
        found = true;
        match op {
            "verify" => {
                t.verify(lib, manifest)?;
                println!("{} OK", t.name);
                continue;
            }
            "install" | "update" | "remove" => t.change(&bin, lib, manifest, op)?,
            _ => (),
        }
        let state = if t.flag(&bin).try_exists()? {
            "retirado"
        } else if t
            .commands
            .iter()
            .all(|n| fs::read_link(bin.join(n)).ok() == Some(lib.join(t.exe)))
        {
            "activo"
        } else {
            "incompleto"
        };
        println!("{} {} · {state}", t.name, t.version);
    }
    if !found {
        return Err(io::Error::other("herramienta no encontrada"));
    }
    Ok(0)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn preflight_does_not_publish_links_or_trust_another_directory() {
        let dir = env::temp_dir().join(format!("neb-preflight-{}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        let cache = Verified::default();
        let digest = crate::sha256_hex(Sha256::digest(b"ok"));
        let manifest = format!("{digest} libneb_git.so\n{digest} libneb_python.so");
        fs::write(dir.join(TOOLS[0].exe), "ok").unwrap();
        fs::write(dir.join(TOOLS[1].exe), "corrupt").unwrap();
        std::thread::scope(|scope| {
            for _ in 0..20 {
                scope.spawn(|| assert_eq!(cache.check(&dir, &manifest), [true, false]));
            }
        });
        assert_eq!(cache.check(&dir.join("other"), &manifest), [false, false]);
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 2);
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn reject_corruption_recover_interrupted_change_preserve_user_files() {
        let dir = env::temp_dir().join(format!("neb-catalog-{}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        let bin = bin_dir(&dir).unwrap();
        let t = &TOOLS[1];
        let exe = dir.join(t.exe);
        fs::write(&exe, "ok").unwrap();
        let manifest = format!("{} {}", crate::sha256_hex(Sha256::digest(b"ok")), t.exe);
        t.change(&bin, &dir, &manifest, "install").unwrap();
        fs::remove_file(bin.join("python")).unwrap();
        t.reconcile(&bin, &dir).unwrap();
        assert!(bin.join("python").exists());
        File::create_new(t.flag(&bin)).unwrap();
        t.reconcile(&bin, &dir).unwrap();
        assert!(!bin.join("python").exists() && !bin.join("python3").exists());
        fs::write(&exe, "damaged").unwrap();
        assert!(t.change(&bin, &dir, &manifest, "install").is_err());
        assert!(t.flag(&bin).exists());
        fs::write(&exe, "ok").unwrap();
        t.change(&bin, &dir, &manifest, "install").unwrap();
        fs::remove_file(bin.join("python")).unwrap();
        fs::write(bin.join("python"), "keep").unwrap();
        t.change(&bin, &dir, &manifest, "remove").unwrap();
        assert_eq!(fs::read_to_string(bin.join("python")).unwrap(), "keep");
        fs::remove_dir_all(dir).unwrap();
    }
}
