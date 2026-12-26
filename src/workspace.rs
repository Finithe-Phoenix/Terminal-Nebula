//! Portable, data-only workspace format shared by the APK, JNI and CLI.
//! Trust is deliberately absent from the file and the persistent store.
use serde::{Deserialize, Serialize};
use std::{
    collections::HashSet,
    fs::{self, File},
    io::{self, Read, Write},
    os::unix::fs::{DirBuilderExt, OpenOptionsExt},
    path::{Path, PathBuf},
    sync::atomic::{AtomicU64, Ordering},
};

pub const LIMIT: usize = 65536;
static SERIAL: AtomicU64 = AtomicU64::new(0);

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Workspace {
    pub version: u8,
    pub name: String,
    pub columns: bool,
    pub split_x: u8,
    pub split_y: u8,
    pub focus: usize,
    pub panes: Vec<Pane>,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Pane {
    pub title: String,
    pub dir: String,
    #[serde(default)]
    pub profile: Profile,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub startup: String,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Profile {
    #[default]
    Shell,
    C,
}

fn invalid(message: &'static str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}

pub fn valid_name(name: &str) -> bool {
    (1..=40).contains(&name.len())
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

fn safe_text(s: &str) -> bool {
    !s.chars().any(|c| {
        c.is_control()
            || matches!(c,
        '\u{061c}' | '\u{200b}'..='\u{200f}' | '\u{2028}'..='\u{202e}' |
        '\u{2060}'..='\u{206f}' | '\u{feff}')
    })
}

pub fn resolve(home: &Path, relative: &str) -> io::Result<PathBuf> {
    if !home.is_absolute() || relative.len() > 1024 || !safe_text(relative) {
        return Err(invalid("ruta de panel no válida"));
    }
    let mut path = home.canonicalize()?;
    if relative != "." {
        for part in relative.split('/') {
            if matches!(part, "" | "." | "..") {
                return Err(invalid(
                    "usa rutas relativas a HOME sin componentes vacíos ni ..",
                ));
            }
            path.push(part);
            if !path.symlink_metadata().is_ok_and(|m| m.is_dir()) {
                return Err(invalid("falta una carpeta o la ruta contiene un enlace"));
            }
        }
    }
    fs::read_dir(&path)?;
    Ok(path)
}

impl Workspace {
    pub fn validate(&self, home: &Path) -> io::Result<()> {
        self.validate_dirs(|path| resolve(home, path).map(|_| ()))
    }

    pub(crate) fn validate_dirs(&self, check: impl Fn(&str) -> io::Result<()>) -> io::Result<()> {
        if self.version != 1 {
            return Err(invalid("versión de proyecto no compatible"));
        }
        if !valid_name(&self.name) {
            return Err(invalid(
                "nombre de proyecto de 1 a 40 letras ASCII, dígitos, guiones o guiones bajos",
            ));
        }
        if !(1..=4).contains(&self.panes.len())
            || !(1..=self.panes.len()).contains(&self.focus)
            || !(25..=75).contains(&self.split_x)
            || !(25..=75).contains(&self.split_y)
        {
            return Err(invalid("distribución, foco o número de paneles no válido"));
        }
        let mut names = HashSet::new();
        for pane in &self.panes {
            let title = &pane.title;
            if title.is_empty()
                || title.trim() != title
                || title.encode_utf16().count() > 24
                || !title
                    .chars()
                    .all(|c| c.is_alphanumeric() || " ._-".contains(c))
                || !names.insert(title.to_lowercase())
            {
                return Err(invalid("título de panel inválido o duplicado"));
            }
            if pane.startup.len() > 1024 || !safe_text(&pane.startup) {
                return Err(invalid(
                    "cada comando admite una línea de hasta 1024 bytes sin controles",
                ));
            }
            check(&pane.dir)?;
        }
        Ok(())
    }

    pub fn parse(source: &str, home: &Path) -> io::Result<Self> {
        if source.len() > LIMIT {
            return Err(invalid("proyecto mayor de 64 KiB"));
        }
        let data: Self = toml::from_str(source)
            .map_err(|_| invalid("TOML inválido, campo desconocido o perfil no admitido"))?;
        data.validate(home)?;
        Ok(data)
    }

    pub fn encode(&self, home: &Path) -> io::Result<String> {
        self.validate(home)?;
        toml::to_string(self).map_err(|_| invalid("no se pudo serializar el proyecto"))
    }
}

pub fn read_file(path: &Path) -> io::Result<String> {
    let file = File::options()
        .read(true)
        .custom_flags(nix::libc::O_NOFOLLOW | nix::libc::O_NONBLOCK)
        .open(path)?;
    if !file.metadata()?.is_file() {
        return Err(invalid("se requiere un archivo normal"));
    }
    let mut data = String::new();
    file.take((LIMIT + 1) as u64).read_to_string(&mut data)?;
    if data.len() > LIMIT {
        return Err(invalid("proyecto mayor de 64 KiB"));
    }
    Ok(data)
}

fn create(path: &Path) -> io::Result<File> {
    File::options()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(path)
}

// Export destinations can be outside the private catalog. Reserve the name
// exclusively even if another application creates a file at the same time.
pub fn export(path: &Path, data: &str) -> io::Result<()> {
    let mut file = create(path)?;
    file.write_all(data.as_bytes())?;
    file.sync_all()
}

// Android denies hard links to app_data_file. Serialize catalog writers on
// the directory across JNI and CLI processes. Readers see a complete TOML
// only after rename. Do not follow or replace existing symlinks.
fn publish(dir: &Path, path: &Path, data: &str) -> io::Result<()> {
    let folder = File::options()
        .read(true)
        .custom_flags(nix::libc::O_DIRECTORY | nix::libc::O_NOFOLLOW)
        .open(dir)?;
    folder.lock()?;
    match path.symlink_metadata() {
        Ok(_) => return Err(invalid("el proyecto ya existe")),
        Err(e) if e.kind() == io::ErrorKind::NotFound => (),
        Err(e) => return Err(e),
    }
    let (tmp, mut file) = loop {
        let tmp = dir.join(format!(
            ".nebula-{}-{}.tmp",
            std::process::id(),
            SERIAL.fetch_add(1, Ordering::Relaxed)
        ));
        match create(&tmp) {
            Ok(file) => break (tmp, file),
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
            Err(e) => return Err(e),
        }
    };
    let result = (|| {
        file.write_all(data.as_bytes())?;
        file.sync_all()?;
        fs::rename(&tmp, path)
    })();
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    result
}

pub struct Catalog {
    pub home: PathBuf,
    dir: PathBuf,
}

impl Catalog {
    pub fn new(home: &Path, root: &Path) -> io::Result<Self> {
        if !root.is_absolute() || !home.is_absolute() {
            return Err(invalid("se requiere HOME absoluto"));
        }
        let dir = root.join("workspaces");
        fs::DirBuilder::new()
            .recursive(true)
            .mode(0o700)
            .create(&dir)?;
        for path in [root, dir.as_path()] {
            if !path.symlink_metadata()?.is_dir() {
                return Err(invalid("almacén no válido"));
            }
        }
        Ok(Self {
            home: home.canonicalize()?,
            dir,
        })
    }

    fn path(&self, name: &str) -> io::Result<PathBuf> {
        if !valid_name(name) {
            return Err(invalid("nombre de proyecto no válido"));
        }
        Ok(self.dir.join(format!("{name}.toml")))
    }

    pub fn list(&self) -> io::Result<Vec<String>> {
        let mut names = vec![];
        for entry in fs::read_dir(&self.dir)? {
            let entry = entry?;
            if entry.file_type()?.is_file()
                && let Some(s) = entry
                    .file_name()
                    .to_str()
                    .and_then(|s| s.strip_suffix(".toml"))
                && valid_name(s)
            {
                names.push(s.to_owned());
            }
        }
        names.sort();
        Ok(names)
    }

    pub fn save(&self, data: &Workspace) -> io::Result<()> {
        let text = data.encode(&self.home)?;
        publish(&self.dir, &self.path(&data.name)?, &text)
    }

    pub fn load(&self, name: &str, reviewed: Option<&str>) -> io::Result<(Workspace, String)> {
        let text = read_file(&self.path(name)?)?;
        if reviewed.is_some_and(|old| old != text) {
            return Err(invalid("el archivo cambió, revisa el proyecto de nuevo"));
        }
        let data = Workspace::parse(&text, &self.home)?;
        if data.name != name {
            return Err(invalid("el nombre no coincide con el archivo"));
        }
        Ok((data, text))
    }
}

/// Run an explicitly reviewed line in a separate POSIX shell. Never inject
/// startup bytes into a PTY that might already be reading user input.
pub fn startup_shell(interactive: &std::ffi::OsStr, line: &str) -> std::process::Command {
    let sh = if cfg!(target_os = "android") {
        "/system/bin/sh"
    } else {
        "/bin/sh"
    };
    let mut command = std::process::Command::new(sh);
    command
        .args(["-c", r#""$1" -c "$2"; exec "$3" -i"#, "nebula", sh, line])
        .arg(interactive);
    command
}
