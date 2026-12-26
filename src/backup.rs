//! A portable age stream. Only a validated manifest and the listed regular file
//! bytes are serialized. Nothing from the session database or the Keystore.
use crate::{
    files,
    workspace::{Catalog, Pane, Profile, Workspace, valid_name},
};
use age::{
    Decryptor, Encryptor, Identity, Recipient, scrypt,
    secrecy::{ExposeSecret, SecretString},
};
use nix::{
    dir::Dir,
    fcntl::{AtFlags, OFlag, openat},
    sys::stat::{Mode, SFlag, fstatat, mkdirat},
};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    cell::Cell,
    collections::{BTreeMap, HashSet},
    fs::{self, File},
    io::{self, Read, Seek, Write},
    os::{fd::AsRawFd, unix::fs::MetadataExt},
    path::{Path, PathBuf},
    sync::atomic::{AtomicU64, Ordering},
};

const LIMIT: u64 = 256 * 1024 * 1024;
const MAX_ITEMS: usize = 4096;
const MAX_HEADER: usize = 2 * 1024 * 1024;
const MAGIC: &[u8] = b"NEBULA-BACKUP\x01";
const INVALID: &str = "Contraseña incorrecta o copia dañada";
const CHANGED: &str = "El contenido cambió. Revisa la lista de nuevo";
const CONFLICT: &str = "Ya existe ese proyecto o carpeta. Elige otro nombre";
static SERIAL: AtomicU64 = AtomicU64::new(0);

fn check(ok: bool, why: &str) -> io::Result<()> {
    if ok {
        Ok(())
    } else {
        Err(io::Error::other(why.to_owned()))
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Request {
    action: String,
    #[serde(default)]
    name: String,
    #[serde(default)]
    reviewed: String,
    #[serde(default)]
    settings: Option<Settings>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Host {
    name: String,
    host: String,
    user: String,
    port: u16,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Settings {
    palette: String,
    size: u8,
    spacing: u8,
    noto: bool,
    immersive: bool,
    keys: Vec<String>,
    hosts: Vec<Host>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Item {
    path: String,
    // A directory carries no digest or payload.
    hash: Option<String>,
    size: u64,
    executable: bool,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
    workspace: Workspace,
    settings: Settings,
    omitted: u64,
    items: Vec<Item>,
}

fn allowed(name: &str) -> bool {
    if !files::safe(name) || name.starts_with('.') {
        return false;
    }
    let n = name.to_lowercase();
    !matches!(
        n.as_str(),
        "target"
            | "node_modules"
            | "__pycache__"
            | "build"
            | "venv"
            | "authorized_keys"
            | "known_hosts"
            | "netrc"
            | "local.properties"
            | "gradle.properties"
            | "id_rsa"
            | "id_ecdsa"
            | "id_dsa"
            | "id_ed25519"
            | "env"
            | "key.properties"
    ) && ![
        "password",
        "credential",
        "secret",
        "token",
        "history",
        "private_key",
        "sqlite-wal",
        "sqlite-shm",
        ".db-wal",
        ".db-shm",
        "apikey",
        "api_key",
    ]
    .iter()
    .any(|s| n.contains(s))
        && ![
            ".pem",
            ".key",
            ".p12",
            ".pfx",
            ".jks",
            ".keystore",
            ".env",
            ".kdbx",
            ".age",
            ".db",
            ".sqlite",
            ".sqlite3",
            ".ppk",
            ".bundle",
        ]
        .iter()
        .any(|s| n.ends_with(s))
}

fn path_ok(path: &str) -> bool {
    path.len() <= 900 && path.split('/').count() <= 32 && path.split('/').all(allowed)
}

fn split(path: &str) -> (&str, &str) {
    path.rsplit_once('/').unwrap_or(("", path))
}

fn digest(data: &[u8]) -> String {
    crate::sha256_hex(Sha256::digest(data))
}

fn stream(input: &mut impl Read, out: &mut impl Write, size: u64) -> io::Result<String> {
    let mut hasher = Sha256::new();
    let mut buffer = vec![0; 65536];
    let mut left = size;
    while left != 0 {
        let n = left.min(buffer.len() as u64) as usize;
        input.read_exact(&mut buffer[..n])?;
        out.write_all(&buffer[..n])?;
        hasher.update(&buffer[..n]);
        left -= n as u64;
    }
    Ok(crate::sha256_hex(hasher.finalize()))
}

impl Manifest {
    fn encode(&self) -> io::Result<Vec<u8>> {
        let prefs = &self.settings;
        check(
            (10..=26).contains(&prefs.size)
                && (100..=160).contains(&prefs.spacing)
                && prefs.palette.len() <= 16
                && (1..=32).contains(&prefs.keys.len())
                && prefs.keys.iter().all(|k| k.len() <= 16)
                && prefs.hosts.len() <= 32
                && prefs.hosts.iter().all(|p| {
                    p.port != 0 && p.name.len() <= 128 && p.host.len() <= 253 && p.user.len() <= 64
                }),
            INVALID,
        )?;
        check(self.items.len() <= MAX_ITEMS, INVALID)?;
        let mut dirs = HashSet::from([""]);
        let mut names = HashSet::new();
        let mut total = 0;
        for item in &self.items {
            let path = item.path.as_str();
            check(
                path_ok(path) && names.insert(path) && dirs.contains(split(path).0),
                "Ruta o nombre de copia inválido",
            )?;
            match &item.hash {
                None => {
                    check(item.size == 0 && !item.executable, INVALID)?;
                    dirs.insert(path);
                }
                Some(hash) => {
                    check(
                        hash.len() == 64
                            && hash.bytes().all(|c| c.is_ascii_hexdigit())
                            && item.size <= LIMIT - total,
                        INVALID,
                    )?;
                    total += item.size;
                }
            }
        }
        check(
            self.workspace.panes.iter().all(|p| p.startup.is_empty()),
            "La copia contiene comandos",
        )?;
        self.workspace
            .validate_dirs(|path| check(path == "." || dirs.contains(path), INVALID))?;
        let encoded = serde_json::to_vec(self)?;
        check(encoded.len() <= MAX_HEADER, "Demasiados metadatos")?;
        Ok(encoded)
    }

    fn summary(&self) -> io::Result<Value> {
        let encoded = self.encode()?;
        Ok(
            json!({"name": self.workspace.name, "reviewed": digest(&encoded),
            "files": self.items.iter().filter(|i| i.hash.is_some()).count(),
            "bytes": self.items.iter().map(|i| i.size).sum::<u64>(),
            "paths": self.items.iter().map(|i| if i.hash.is_none() {format!("{}/",i.path)} else {i.path.clone()}).collect::<Vec<_>>(),
            "panes": self.workspace.panes, "settings": self.settings, "omitted": self.omitted}),
        )
    }
}

struct Scan<'a> {
    home: &'a Path,
    entries: BTreeMap<String, Item>,
    omitted: u64,
    total: u64,
}

impl Scan<'_> {
    fn add_dir(&mut self, path: &str) {
        self.entries.entry(path.into()).or_insert_with(|| Item {
            path: path.into(),
            hash: None,
            size: 0,
            executable: false,
        });
    }
    fn walk(&mut self, base: &str) -> io::Result<()> {
        let dir = files::folder(self.home, base)?;
        let mut reader = Dir::openat(
            &dir,
            ".",
            OFlag::O_DIRECTORY | OFlag::O_CLOEXEC,
            Mode::empty(),
        )?;
        for item in reader.iter() {
            let item = item?;
            let Ok(name) = item.file_name().to_str() else {
                self.omitted += 1;
                continue;
            };
            if matches!(name, "." | "..") {
                continue;
            }
            if !allowed(name) {
                self.omitted += 1;
                continue;
            }
            let path = if base.is_empty() {
                name.to_owned()
            } else {
                format!("{base}/{name}")
            };
            check(path_ok(&path), "Una ruta es demasiado profunda o larga")?;
            let info = fstatat(&dir, name, AtFlags::AT_SYMLINK_NOFOLLOW)?;
            let kind = SFlag::from_bits_truncate(info.st_mode);
            check(
                self.entries.len() < MAX_ITEMS,
                "Límite de 4096 archivos y carpetas",
            )?;
            if kind == SFlag::S_IFDIR {
                self.add_dir(&path);
                self.walk(&path)?;
            } else if kind == SFlag::S_IFREG && info.st_nlink == 1 {
                let mut file = files::open(&dir, name)?;
                let meta = file.metadata()?;
                let size = meta.len();
                check(size <= LIMIT - self.total, "La copia supera 256 MiB")?;
                let hash = Some(stream(&mut file, &mut io::sink(), size)?);
                check(file.read(&mut [0])? == 0, CHANGED)?;
                self.total += size;
                self.entries.insert(
                    path.clone(),
                    Item {
                        path,
                        hash,
                        size,
                        executable: meta.mode() & 0o100 != 0,
                    },
                );
            } else {
                self.omitted += 1;
            }
        }
        Ok(())
    }
}

fn collect(home: &Path, name: &str, settings: Settings) -> io::Result<Manifest> {
    let mut workspace = if name.is_empty() {
        Workspace {
            version: 1,
            name: "Personal".into(),
            columns: true,
            split_x: 50,
            split_y: 50,
            focus: 1,
            panes: vec![Pane {
                title: "Inicio".into(),
                dir: ".".into(),
                profile: Profile::Shell,
                startup: String::new(),
            }],
        }
    } else {
        Catalog::new(home, &home.join(".nebula"))?
            .load(name, None)?
            .0
    };
    let mut s = Scan {
        home,
        entries: BTreeMap::new(),
        omitted: 0,
        total: 0,
    };
    let mut roots = Vec::new();
    for pane in &mut workspace.panes {
        pane.startup.clear();
        let root = if pane.dir == "." { "" } else { &pane.dir };
        check(
            root.is_empty() || path_ok(root),
            "La carpeta de un panel está excluida",
        )?;
        roots.push(root);
    }
    roots.sort_unstable();
    let mut seen: Vec<&str> = Vec::new();
    for root in roots {
        if seen
            .iter()
            .any(|r| r.is_empty() || root == *r || root.starts_with(&format!("{r}/")))
        {
            continue;
        }
        let mut parent = root;
        while !parent.is_empty() {
            s.add_dir(parent);
            parent = split(parent).0;
        }
        s.walk(root)?;
        seen.push(root);
    }
    Ok(Manifest {
        workspace,
        settings,
        omitted: s.omitted,
        items: s.entries.into_values().collect(),
    })
}

fn seal(home: &Path, manifest: &Manifest, pass: SecretString, doc: &mut File) -> io::Result<()> {
    check(
        pass.expose_secret().chars().count() >= 12
            && !pass.expose_secret().trim().is_empty()
            && !pass.expose_secret().contains('\0'),
        "Usa una contraseña de al menos 12 caracteres",
    )?;
    let metadata = doc.metadata()?;
    check(
        metadata.is_file() && metadata.len() == 0,
        "Elige un documento nuevo y vacío en Descargas",
    )?;
    doc.rewind()?;
    let header = manifest.encode()?;
    let mut recipient = scrypt::Recipient::new(pass);
    recipient.set_work_factor(17);
    let enc = Encryptor::with_recipients(std::iter::once(&recipient as &dyn Recipient))
        .map_err(|_| io::Error::other("No se pudo cifrar"))?;
    let mut writer = enc.wrap_output(&mut *doc)?;
    writer.write_all(MAGIC)?;
    writer.write_all(&(header.len() as u32).to_be_bytes())?;
    writer.write_all(&header)?;
    for item in &manifest.items {
        if let Some(hash) = &item.hash {
            let (parent, name) = split(&item.path);
            let mut src = files::open(&files::folder(home, parent)?, name)?;
            check(
                src.metadata()?.len() == item.size
                    && stream(&mut src, &mut writer, item.size)? == *hash
                    && src.read(&mut [0])? == 0,
                CHANGED,
            )?;
        }
    }
    writer.finish()?;
    doc.sync_all()?;
    check(
        doc.metadata()?.len() == doc.stream_position()?,
        "No se pudo confirmar la copia",
    )
}

// Limit parsing of an untrusted age recipient header before any KDF work.
struct Bound<'a> {
    file: &'a mut File,
    limit: &'a Cell<u64>,
}
impl Read for Bound<'_> {
    fn read(&mut self, out: &mut [u8]) -> io::Result<usize> {
        let n = (self.limit.get() as usize).min(out.len());
        let got = self.file.read(&mut out[..n])?;
        self.limit.set(self.limit.get() - got as u64);
        Ok(got)
    }
}

struct Stage {
    path: PathBuf,
    id: String,
    published: bool,
}
impl Stage {
    fn new(home: &Path) -> io::Result<Self> {
        let dir = files::folder(home, "")?;
        let id = format!(
            ".neb-restore-{}-{}",
            std::process::id(),
            SERIAL.fetch_add(1, Ordering::Relaxed)
        );
        mkdirat(&dir, id.as_str(), Mode::from_bits_truncate(0o700))?;
        Ok(Self {
            path: home.join(&id),
            id,
            published: false,
        })
    }
    fn publish(&mut self, home: &Path, dest: &str) -> io::Result<()> {
        use std::ffi::CString;
        let root = files::folder(home, "")?;
        let from = CString::new(self.id.as_str())?;
        let to = CString::new(dest)?;
        // Android 10 has the Linux syscall but lacks the API 30 libc wrapper.
        // SAFETY: both names are single components owned until return and the
        // directory descriptor stays open. Fail closed on unsupported storage.
        let result = unsafe {
            nix::libc::syscall(
                nix::libc::SYS_renameat2,
                root.as_raw_fd(),
                from.as_ptr(),
                root.as_raw_fd(),
                to.as_ptr(),
                1u32, /* RENAME_NOREPLACE */
            )
        };
        if result != 0 {
            let e = io::Error::last_os_error();
            return Err(if e.kind() == io::ErrorKind::AlreadyExists {
                io::Error::other(CONFLICT)
            } else {
                e
            });
        }
        self.published = true;
        Ok(())
    }
}
impl Drop for Stage {
    fn drop(&mut self) {
        if !self.published {
            let _ = fs::remove_dir_all(&self.path);
        }
    }
}

fn unpack(reader: &mut impl Read, manifest: &Manifest, target: Option<&Path>) -> io::Result<()> {
    for item in &manifest.items {
        let (base, name) = split(&item.path);
        let mut out = match target {
            Some(path) => {
                let parent = files::folder(path, base)?;
                if item.hash.is_none() {
                    mkdirat(&parent, name, Mode::from_bits_truncate(0o700))?;
                    continue;
                }
                let mode = if item.executable { 0o700 } else { 0o600 };
                Some(File::from(openat(
                    &parent,
                    name,
                    OFlag::O_CREAT
                        | OFlag::O_EXCL
                        | OFlag::O_WRONLY
                        | OFlag::O_CLOEXEC
                        | OFlag::O_NOFOLLOW,
                    Mode::from_bits_truncate(mode),
                )?))
            }
            None => None,
        };
        if let Some(expected) = &item.hash {
            let actual = if let Some(file) = &mut out {
                let hash = stream(reader, file, item.size)?;
                file.sync_all()?;
                hash
            } else {
                stream(reader, &mut io::sink(), item.size)?
            };
            check(actual == *expected, INVALID)?;
        }
    }
    // Read through the authenticated final chunk, even for an empty project.
    check(reader.read(&mut [0])? == 0, INVALID)
}

fn read_copy(
    home: &Path,
    pass: SecretString,
    doc: &mut File,
    restore: Option<(&str, &str)>,
) -> io::Result<Value> {
    let limit = Cell::new(4096);
    let bad = || io::Error::other(INVALID);
    let decryptor = Decryptor::new(Bound {
        file: doc,
        limit: &limit,
    })
    .map_err(|_| bad())?;
    check(decryptor.is_scrypt(), INVALID)?;
    limit.set(LIMIT + 4 * 1024 * 1024);
    let mut identity = scrypt::Identity::new(pass);
    identity.set_max_work_factor(17);
    let mut reader = decryptor
        .decrypt(std::iter::once(&identity as &dyn Identity))
        .map_err(|_| bad())?;
    let mut magic = [0; MAGIC.len()];
    reader.read_exact(&mut magic).map_err(|_| bad())?;
    check(magic == MAGIC, "Formato o versión de copia no compatible")?;
    let mut n = [0; 4];
    reader.read_exact(&mut n).map_err(|_| bad())?;
    let len = u32::from_be_bytes(n) as usize;
    check(len <= MAX_HEADER, INVALID)?;
    let mut buf = vec![0; len];
    reader.read_exact(&mut buf).map_err(|_| bad())?;
    let mut manifest: Manifest = serde_json::from_slice(&buf).map_err(|_| bad())?;
    let info = manifest.summary()?;
    let Some((name, reviewed)) = restore else {
        unpack(&mut reader, &manifest, None).map_err(|_| bad())?;
        return Ok(info);
    };
    check(info["reviewed"] == reviewed, CHANGED)?;
    check(
        valid_name(name),
        "Usa 1 a 40 letras ASCII, números, guiones o guiones bajos",
    )?;
    let catalog = Catalog::new(home, &home.join(".nebula"))?;
    let dest = format!("Copia-{name}");
    check(
        !catalog.list()?.iter().any(|n| n == name)
            && home
                .join(&dest)
                .symlink_metadata()
                .is_err_and(|e| e.kind() == io::ErrorKind::NotFound),
        CONFLICT,
    )?;
    let mut stage = Stage::new(home)?;
    unpack(&mut reader, &manifest, Some(&stage.path))?;
    manifest.workspace.validate(&stage.path)?;
    manifest.workspace.name = name.to_owned();
    for pane in &mut manifest.workspace.panes {
        pane.dir = if pane.dir == "." {
            dest.clone()
        } else {
            format!("{dest}/{}", pane.dir)
        };
    }
    stage.publish(home, &dest)?;
    catalog.save(&manifest.workspace).map_err(|_| {
        io::Error::other(format!(
            "Archivos guardados en ~/{dest}. No se registraron los paneles. Conserva la copia."
        ))
    })?;
    Ok(json!({"directory":dest,"name":name}))
}

pub(crate) fn run(
    home: &Path,
    req: Request,
    secret: SecretString,
    mut document: Option<File>,
) -> io::Result<Value> {
    match req.action.as_str() {
        "scan" | "seal" => {
            let settings = req.settings.ok_or_else(|| io::Error::other(INVALID))?;
            let manifest = collect(home, &req.name, settings)?;
            let info = manifest.summary()?;
            if req.action == "seal" {
                check(info["reviewed"] == req.reviewed, CHANGED)?;
                let doc = document.as_mut().ok_or_else(|| io::Error::other(INVALID))?;
                seal(home, &manifest, secret, doc)?;
            }
            Ok(info)
        }
        "preview" | "restore" => {
            let doc = document.as_mut().ok_or_else(|| io::Error::other(INVALID))?;
            let install =
                (req.action == "restore").then_some((req.name.as_str(), req.reviewed.as_str()));
            read_copy(home, secret, doc, install)
        }
        _ => Err(io::Error::other(INVALID)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::symlink;

    struct Temp(PathBuf);
    impl Temp {
        fn new() -> Self {
            let root = std::env::temp_dir().join(format!(
                "neb-copy-{}-{}",
                std::process::id(),
                SERIAL.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&root).unwrap();
            Self(root)
        }
    }
    impl Drop for Temp {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }
    fn prefs() -> Settings {
        Settings {
            palette: "GREEN".into(),
            size: 16,
            spacing: 120,
            noto: false,
            immersive: false,
            keys: vec!["ESC".into()],
            hosts: vec![Host {
                name: "Example".into(),
                host: "example.invalid".into(),
                user: "dev".into(),
                port: 22,
            }],
        }
    }
    fn sample() -> SecretString {
        SecretString::from("synthetic fixture only · ñ".to_owned())
    }
    #[test]
    fn restore_new_install_and_reject_conflicts_and_modified_documents() -> io::Result<()> {
        let src = Temp::new();
        let dst = Temp::new();
        let store = Temp::new();
        let home = &src.0;
        let project = home.join("proyecto");
        fs::create_dir_all(project.join("api/vacío"))?;
        fs::create_dir_all(project.join(".ssh"))?;
        let data = b"Nebula test payload".repeat(90_000);
        let file = project.join("api/café 🦀");
        fs::write(&file, &data)?;
        for path in [
            ".ssh/key",
            ".env",
            "secret.toml",
            "history.log",
            "local.p12",
            "login-token.json",
            "id_rsa",
            "db.sqlite",
            "db.sqlite-wal",
        ] {
            fs::write(project.join(path), "sensitive")?;
        }
        fs::write(home.join("elsewhere.txt"), "out of scope")?;
        symlink(home.join("elsewhere.txt"), project.join("alias"))?;
        fs::hard_link(home.join("elsewhere.txt"), project.join("hardlink"))?;
        let mut spec = Workspace {
            version: 1,
            name: "Equipo".into(),
            columns: false,
            split_x: 45,
            split_y: 55,
            focus: 2,
            panes: vec![],
        };
        for dir in ["proyecto", "proyecto/api"] {
            spec.panes.push(Pane {
                title: format!("Panel {}", spec.panes.len() + 1),
                dir: dir.into(),
                profile: Profile::C,
                startup: "echo sensitive".into(),
            });
        }
        Catalog::new(home, &home.join(".nebula"))?.save(&spec)?;
        let backup = collect(home, "Equipo", prefs())?;
        let summary = backup.summary()?;
        assert_eq!(summary["files"], 1);
        assert_eq!(summary["omitted"], 11);
        assert!(!summary.to_string().contains("sensitive"));
        let path = store.0.join("demo.age");
        let mut doc = File::create_new(&path)?;
        for invalid in ["", "short", "            ", "\0\0\0\0\0\0\0\0\0\0\0\0"] {
            assert!(
                seal(
                    home,
                    &backup,
                    SecretString::from(invalid.to_owned()),
                    &mut doc
                )
                .is_err()
            );
            assert_eq!(doc.metadata()?.len(), 0);
        }
        seal(home, &backup, sample(), &mut doc)?;
        assert!(seal(home, &backup, sample(), &mut doc).is_err());
        let bytes = fs::read(&path)?;
        assert!(!bytes.windows(8).any(|p| p == b"proyecto"));
        fs::write(&file, "new")?;
        let reviewed = summary["reviewed"].as_str().unwrap();
        assert!(
            run(
                home,
                Request {
                    action: "seal".into(),
                    name: "Equipo".into(),
                    reviewed: reviewed.into(),
                    settings: Some(prefs())
                },
                sample(),
                Some(File::create_new(store.0.join("out"))?)
            )
            .is_err()
        );
        drop(src);
        let dest = &dst.0;
        let install = |name: &str, hash: &str| {
            read_copy(dest, sample(), &mut File::open(&path)?, Some((name, hash)))
        };
        assert_eq!(
            read_copy(dest, sample(), &mut File::open(&path)?, None)?,
            summary
        );
        assert_eq!(fs::read_dir(dest)?.count(), 0);
        assert!(
            read_copy(
                dest,
                SecretString::from("wrong".to_owned()),
                &mut File::open(&path)?,
                None
            )
            .is_err()
        );
        assert!(install("Equipo", "unreviewed").is_err());
        assert!(install("../escape", reviewed).is_err());
        install("Equipo", reviewed)?;
        let copy = dest.join("Copia-Equipo/proyecto/api/café 🦀");
        assert_eq!(fs::read(&copy)?, data);
        assert!(dest.join("Copia-Equipo/proyecto/api/vacío").is_dir());
        let saved = Catalog::new(dest, &dest.join(".nebula"))?
            .load("Equipo", None)?
            .0;
        assert_eq!(saved.panes[1].dir, "Copia-Equipo/proyecto/api");
        assert_eq!(saved.focus, 2);
        assert_eq!(saved.split_x, 45);
        assert!(
            saved
                .panes
                .iter()
                .all(|p| p.startup.is_empty() && p.profile == Profile::C)
        );
        fs::write(&copy, "keep this")?;
        assert!(install("Equipo", reviewed).is_err());
        assert_eq!(fs::read_to_string(&copy)?, "keep this");
        symlink(&store.0, dest.join("Copia-Link"))?;
        assert!(install("Link", reviewed).is_err());
        let mut altered = bytes.clone();
        altered[bytes.len() / 2] ^= 1;
        for broken in [&altered[..], &bytes[..bytes.len() - 1]] {
            fs::write(&path, broken)?;
            assert!(install("Bad", reviewed).is_err());
            assert!(!dest.join("Copia-Bad").exists());
            assert!(!dest.join(".nebula/workspaces/Bad.toml").exists());
            assert!(!fs::read_dir(dest)?.any(|e| {
                e.unwrap()
                    .file_name()
                    .to_string_lossy()
                    .starts_with(".neb-restore")
            }));
        }
        Ok(())
    }

    #[test]
    fn manifest_rejects_traversal_duplicates_startup_and_quota() {
        let src = Temp::new();
        let mut data = collect(&src.0, "", prefs()).unwrap();
        for bad in [
            "../file",
            "/absolute",
            "nested//child",
            "bad/../../file",
            "a\\b",
            "..",
            ".git",
            "key.pem",
            "a\u{202e}b",
            "absent/path",
        ] {
            data.items = vec![Item {
                path: bad.into(),
                hash: None,
                size: 0,
                executable: false,
            }];
            assert!(data.encode().is_err(), "{bad}");
        }
        data.items = (0..2)
            .map(|_| Item {
                path: "x".into(),
                hash: None,
                size: 0,
                executable: false,
            })
            .collect();
        assert!(data.encode().is_err());
        data.items = vec![Item {
            path: "file".into(),
            hash: Some(digest(b"")),
            size: LIMIT + 1,
            executable: false,
        }];
        assert!(data.encode().is_err());
        data.items.clear();
        data.workspace.panes[0].startup = "run something".into();
        assert!(data.encode().is_err());
        assert!(
            serde_json::from_value::<Host>(
                json!({"name":"a","host":"x","user":"u","port":22,"key":"unexpected"})
            )
            .is_err()
        );
    }
}
