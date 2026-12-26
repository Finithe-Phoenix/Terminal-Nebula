//! Fixed, trusted entry points for portable shell recipes. No PATH lookup or shell evaluation.
use nix::unistd::{AccessFlags, access};
use std::{
    collections::{BTreeMap, BTreeSet},
    env,
    ffi::OsString,
    io::{self, Write},
    os::unix::process::CommandExt,
    path::{Path, PathBuf},
    process::Command,
    sync::OnceLock,
};

pub const HELP: &str = "neb linux [--json] [--check COMANDO...]\nneb linux COMANDO [ARG...]";

const COMMANDS: &str = "
awk basename bash bunzip2 bzip2 cargo cat chmod cksum clang cmake cmp comm cp curl cut date df diff dirname du
echo env expand expr file find gcc git go grep gunzip gzip head id java javac join jq less ln ls make md5sum mkdir
mktemp mv nano nice ninja nl node npm nproc od openssl paste patch printf pwd python3 readlink realpath rev rm
rmdir rsync rustc scp sed seq sftp sh sha1sum sha256sum sha512sum sleep sort split sqlite3 ssh stat stty tail tar tee test
time timeout touch tr true truncate tty uname uniq unzip vi vim wc wget which whoami xargs xxd xz
zcat zip zsh";

fn executable(path: &Path) -> bool {
    path.is_file() && access(path, AccessFlags::X_OK).is_ok()
}

struct Registry<'a> {
    dirs: &'a [&'a str],
    toybox: Option<&'a Path>,
    applets: OnceLock<BTreeSet<String>>,
    packaged: bool,
    tools: OnceLock<[Option<PathBuf>; 2]>,
}

enum Source {
    System(PathBuf),
    App(PathBuf),
    Toybox(PathBuf),
}

impl Source {
    fn label(&self) -> &'static str {
        match self {
            Self::System(_) => "system",
            Self::App(_) => "apk",
            Self::Toybox(_) => "toybox",
        }
    }

    fn command(&self, name: &str) -> Command {
        match self {
            Self::System(path) => Command::new(path),
            Self::App(path) => {
                let mut cmd = Command::new(path);
                cmd.arg0(name);
                cmd
            }
            Self::Toybox(path) => {
                let mut cmd = Command::new(path);
                cmd.arg(name);
                cmd
            }
        }
    }
}

impl Registry<'_> {
    fn new() -> Self {
        Self {
            dirs: if cfg!(target_os = "android") {
                &["/system/bin"]
            } else {
                &["/usr/bin", "/bin"]
            },
            toybox: cfg!(target_os = "android").then_some(Path::new("/system/bin/toybox")),
            applets: OnceLock::new(),
            packaged: cfg!(target_os = "android") && option_env!("NEBULA_TOOL_DIGESTS").is_some(),
            tools: OnceLock::new(),
        }
    }

    fn resolve(&self, name: &str) -> Option<Source> {
        if self.packaged && matches!(name, "git" | "python3") {
            // Don't silently substitute a different binary when a package was disabled.
            let tools = self
                .tools
                .get_or_init(|| neb_core::tools::enabled_tools().unwrap_or_default());
            return tools[usize::from(name == "python3")]
                .as_ref()
                .filter(|path| executable(path))
                .cloned()
                .map(Source::App);
        }
        for dir in self.dirs {
            let path = Path::new(dir).join(name);
            if executable(&path) {
                return Some(Source::System(path));
            }
        }
        let path = self.toybox?;
        let applets = self.applets.get_or_init(|| {
            // Toybox prints its compiled-in names with no arguments. Do not read terminal input.
            Command::new(path)
                .env_clear()
                .output()
                .ok()
                .filter(|o| o.status.success())
                .map(|o| {
                    String::from_utf8_lossy(&o.stdout)
                        .split_ascii_whitespace()
                        .map(str::to_owned)
                        .collect()
                })
                .unwrap_or_default()
        });
        applets
            .contains(name)
            .then(|| Source::Toybox(path.to_owned()))
    }
}

fn known(arg: &OsString) -> Option<&str> {
    let name = arg.to_str()?;
    COMMANDS.split_ascii_whitespace().find(|s| *s == name)
}

pub fn run(args: &[OsString]) -> io::Result<i32> {
    let registry = Registry::new();
    let json = args.first().is_some_and(|s| s == "--json");
    let args = &args[usize::from(json)..];
    let mut rows = BTreeMap::new();
    let check = match args {
        [] => {
            rows.extend(COMMANDS.split_ascii_whitespace().map(|name| (name, None)));
            false
        }
        [op, rest @ ..] if op == "--check" && !rest.is_empty() => {
            for arg in rest {
                let Some(name) = known(arg) else {
                    eprintln!("Nombre fuera del catálogo. Consulta neb linux");
                    return Ok(2);
                };
                rows.insert(name, None);
            }
            true
        }
        [op] if !json && (op == "--help" || op == "-h") => {
            println!("{HELP}");
            return Ok(0);
        }
        [arg, rest @ ..] if !json => {
            let Some(name) = known(arg) else {
                eprintln!("{HELP}");
                return Ok(2);
            };
            let Some(source) = registry.resolve(name) else {
                eprintln!("neb linux · {name} no disponible");
                return Ok(127);
            };
            // exec preserves the caller's PTY, process group, descriptors and exit status.
            let error = source.command(name).args(rest).exec();
            eprintln!("neb linux · {name} · {}", error.kind());
            return Ok(126);
        }
        _ => {
            eprintln!("{HELP}");
            return Ok(2);
        }
    };
    for (name, value) in &mut rows {
        *value = registry.resolve(name).map(|s| s.label());
    }
    let missing = rows.values().any(Option::is_none);
    let mut out = io::stdout().lock();
    if json {
        let report = serde_json::json!({
            "schema": 1, "os": env::consts::OS, "arch": env::consts::ARCH, "commands": rows
        });
        writeln!(out, "{report}")?;
    } else {
        for (name, value) in rows {
            let label = match value {
                Some("system") => "sistema",
                Some("toybox") => "toybox",
                Some(_) => "APK",
                None => "falta",
            };
            writeln!(out, "{name:<12} {label}")?;
        }
    }
    Ok(i32::from(check && missing))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn applet_requires_a_whole_name_and_passes_one_literal_argument() {
        let r = Registry {
            dirs: &[],
            toybox: Some(Path::new("/system/bin/toybox")),
            applets: OnceLock::from(BTreeSet::from(["sort".into(), "zcat".into()])),
            ..Registry::new()
        };
        assert!(r.resolve("cat").is_none());
        let cmd = r.resolve("sort").unwrap().command("sort");
        assert_eq!(cmd.get_program(), "/system/bin/toybox");
        assert_eq!(cmd.get_args().collect::<Vec<_>>(), ["sort"]);
    }

    #[test]
    fn disabled_package_cannot_fall_through() {
        let r = Registry {
            packaged: true,
            tools: OnceLock::from([None, Some("/bin/sh".into())]),
            ..Registry::new()
        };
        assert!(r.resolve("git").is_none());
        assert_eq!(r.resolve("python3").unwrap().label(), "apk");
    }
}
