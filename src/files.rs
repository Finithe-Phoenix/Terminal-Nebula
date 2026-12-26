//! All paths in the document browser are relative to a pinned HOME descriptor.
//! A document provider supplies bytes, never a local destination path.
use nix::{
    dir::Dir,
    errno::Errno,
    fcntl::{AtFlags, OFlag, openat, renameat},
    sys::stat::{Mode, SFlag, fstatat, mkdirat},
    unistd::{UnlinkatFlags, unlinkat},
};
use serde::Deserialize;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    fs::{File, Metadata},
    io::{self, Read, Seek, Write},
    os::unix::fs::{MetadataExt, OpenOptionsExt, PermissionsExt},
    path::Path,
    sync::atomic::{AtomicU64, Ordering},
};

const PREVIEW: usize = 64 * 1024;
const MAX_COPY: u64 = 512 * 1024 * 1024;
const MAX_ENTRIES: usize = 2048;
static SERIAL: AtomicU64 = AtomicU64::new(0);
fn error(message: &str) -> io::Error {
    io::Error::other(message.to_owned())
}
pub(crate) fn safe(s: &str) -> bool {
    !matches!(s,""|"."|".."|".git"|".ssh"|".nebula"|".nebula-bin"|".tmp")
        && !s.starts_with(".neb-") && s.len()<=255 && !s.chars().any(|c|c.is_control()||
        matches!(c,'/'|'\\'|'\u{061c}'|'\u{200b}'..='\u{200f}'|'\u{2028}'..='\u{202e}'|'\u{2060}'..='\u{206f}'|'\u{feff}'))
}
fn validate(s: &str) -> io::Result<()> {
    if safe(s) {
        Ok(())
    } else {
        Err(error("Nombre no permitido"))
    }
}
pub(crate) fn folder(home: &Path, relative: &str) -> io::Result<File> {
    if !home.is_absolute() || relative.len() > 4096 {
        return Err(error("Ruta no válida"));
    }
    let flags = OFlag::O_DIRECTORY | OFlag::O_NOFOLLOW | OFlag::O_CLOEXEC;
    let mut dir = File::options()
        .read(true)
        .custom_flags(flags.bits())
        .open(home)?;
    if !relative.is_empty() {
        for segment in relative.split('/') {
            validate(segment)?;
            dir = openat(&dir, segment, flags, Mode::empty())?.into();
        }
    }
    Ok(dir)
}

fn list(dir: &File, hidden: bool) -> io::Result<Value> {
    let mut iter = Dir::openat(
        dir,
        ".",
        OFlag::O_DIRECTORY | OFlag::O_CLOEXEC,
        Mode::empty(),
    )?;
    let mut entries = Vec::new();
    for result in iter.iter() {
        let entry = result?;
        let Ok(name) = entry.file_name().to_str() else {
            continue;
        };
        if !safe(name) || (!hidden && name.starts_with('.')) {
            continue;
        }
        let Ok(meta) = fstatat(dir, name, AtFlags::AT_SYMLINK_NOFOLLOW) else {
            continue;
        };
        let kind = SFlag::from_bits_truncate(meta.st_mode);
        let directory = kind == SFlag::S_IFDIR;
        if !directory && (kind != SFlag::S_IFREG || meta.st_nlink != 1) {
            continue;
        }
        entries.push((!directory, name.to_owned(), meta.st_size));
        if entries.len() > MAX_ENTRIES {
            break;
        }
    }
    entries.sort_unstable();
    let truncated = entries.len() > MAX_ENTRIES;
    let items: Vec<_> = entries
        .into_iter()
        .take(MAX_ENTRIES)
        .map(|(file, name, size)| json!({"name":name,"folder":!file,"size":size}))
        .collect();
    Ok(json!({"items":items,"truncated":truncated}))
}
pub(crate) fn open(dir: &File, name: &str) -> io::Result<File> {
    validate(name)?;
    let file: File = openat(
        dir,
        name,
        OFlag::O_CLOEXEC | OFlag::O_NOFOLLOW | OFlag::O_NONBLOCK,
        Mode::empty(),
    )?
    .into();
    let m = file.metadata()?;
    if !m.is_file() || m.nlink() != 1 {
        return Err(error("Se requiere un archivo normal sin enlaces"));
    }
    Ok(file)
}
fn revision(m: &Metadata, bytes: &[u8]) -> String {
    format!(
        "{}-{}-{}-{}-{}-{}-{}-{}",
        m.dev(),
        m.ino(),
        m.len(),
        m.mtime(),
        m.mtime_nsec(),
        m.ctime(),
        m.ctime_nsec(),
        crate::sha256_hex(Sha256::digest(bytes))
    )
}
fn inspect(file: &mut File) -> io::Result<(Metadata, Vec<u8>, String)> {
    let start = file.metadata()?;
    let mut bytes = Vec::new();
    file.take(PREVIEW as u64).read_to_end(&mut bytes)?;
    let stamp = revision(&start, &bytes);
    if revision(&file.metadata()?, &bytes) != stamp {
        return Err(error("Archivo modificado. Vuelve a abrirlo"));
    }
    Ok((start, bytes, stamp))
}
fn text(bytes: &[u8], truncated: bool) -> Option<&str> {
    let s = match std::str::from_utf8(bytes) {
        Ok(s) => s,
        Err(e) if truncated && e.error_len().is_none() => {
            std::str::from_utf8(&bytes[..e.valid_up_to()]).ok()?
        }
        _ => return None,
    };
    (!s.chars()
        .any(|c| c.is_control() && !matches!(c, '\r' | '\n' | '\t')))
    .then_some(s)
}
fn preview(dir: &File, name: &str) -> io::Result<Value> {
    let (meta, bytes, version) = inspect(&mut open(dir, name)?)?;
    let truncated = meta.len() > PREVIEW as u64;
    let content = text(&bytes, truncated);
    Ok(
        json!({"size":meta.len(),"version":version,"text":content,"partial":truncated,
        "editable":content.is_some()&&!truncated&&meta.mode()&0o222!=0}),
    )
}
fn absent(dir: &File, name: &str) -> io::Result<()> {
    validate(name)?;
    match fstatat(dir, name, AtFlags::AT_SYMLINK_NOFOLLOW) {
        Err(Errno::ENOENT) => Ok(()),
        Err(e) => Err(e.into()),
        Ok(_) => Err(error("Ya existe. Elige otro nombre")),
    }
}
fn check_edit(dir: &File, name: &str, version: &str) -> io::Result<u32> {
    if version.is_empty() {
        absent(dir, name)?;
        return Ok(0o600);
    }
    let (m, bytes, now) = inspect(&mut open(dir, name)?)?;
    if now != version {
        return Err(error("Cambió en disco. Guarda una copia"));
    }
    if m.len() > PREVIEW as u64 || text(&bytes, false).is_none() || m.mode() & 0o222 == 0 {
        return Err(error("No se puede editar este archivo"));
    }
    Ok(m.mode() & 0o777)
}

// Readers never see partial imports. The lock is shared with neb edit.
// Validate at publication too, since a provider may take a long time.
fn publish(
    dir: &File,
    name: &str,
    version: &str,
    write: impl FnOnce(&mut File) -> io::Result<u64>,
) -> io::Result<u64> {
    let mode = check_edit(dir, name, version)?;
    let tmp = format!(
        ".neb-transfer-{}-{}",
        std::process::id(),
        SERIAL.fetch_add(1, Ordering::Relaxed)
    );
    let mut file: File = openat(
        dir,
        tmp.as_str(),
        OFlag::O_WRONLY | OFlag::O_CREAT | OFlag::O_EXCL | OFlag::O_CLOEXEC,
        Mode::from_bits_truncate(0o600),
    )?
    .into();
    let result = (|| {
        let n = write(&mut file)?;
        file.set_permissions(std::fs::Permissions::from_mode(mode))?;
        file.sync_all()?;
        dir.try_lock().map_err(|_| error("Carpeta ocupada"))?;
        let result = (|| {
            check_edit(dir, name, version)?;
            let m = file.metadata()?;
            let staged = fstatat(dir, tmp.as_str(), AtFlags::AT_SYMLINK_NOFOLLOW)?;
            if m.ino() != staged.st_ino || m.nlink() != 1 {
                return Err(error("Copia temporal modificada"));
            }
            renameat(dir, tmp.as_str(), dir, name)?;
            Ok(n)
        })();
        let _ = dir.unlock();
        result
    })();
    if result.is_err() {
        let _ = unlinkat(dir, tmp.as_str(), UnlinkatFlags::NoRemoveDir);
    }
    result
}

fn transfer(
    src: &File,
    mut dst: impl Write,
    limit: u64,
    progress: &mut impl FnMut(u64, bool) -> io::Result<()>,
) -> io::Result<u64> {
    use nix::poll::{PollFd, PollFlags, poll};
    use std::os::fd::AsFd;
    let mut ready = [PollFd::new(src.as_fd(), PollFlags::POLLIN)];
    let mut input = src;
    let mut buf = vec![0; 64 * 1024];
    let mut total = 0;
    loop {
        progress(total, false)?;
        // Some Android document providers return a pipe. Poll before reads
        // so cancellation is observable even when the producer goes quiet.
        match poll(&mut ready, 200u16) {
            Ok(0) | Err(Errno::EINTR) => continue,
            Err(e) => return Err(e.into()),
            _ => (),
        }
        let n = input.read(&mut buf)?;
        if n == 0 {
            break;
        }
        total += n as u64;
        if total > limit {
            return Err(error("Límite de transferencia de 512 MiB"));
        }
        dst.write_all(&buf[..n])?;
    }
    dst.flush()?;
    progress(total, true)?;
    Ok(total)
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct Request {
    action: String,
    folder: String,
    #[serde(default)]
    name: String,
    #[serde(default)]
    version: String,
    #[serde(default)]
    content: String,
    #[serde(default)]
    hidden: bool,
}
pub(crate) fn run(
    home: &Path,
    r: Request,
    external: Option<File>,
    mut progress: impl FnMut(u64, bool) -> io::Result<()>,
) -> io::Result<Value> {
    let dir = folder(home, &r.folder)?;
    let name = r.name.as_str();
    let document = || external.ok_or_else(|| error("Falta el documento"));
    let n = match r.action.as_str() {
        "list" => return list(&dir, r.hidden),
        "preview" => return preview(&dir, name),
        "mkdir" => {
            absent(&dir, name)?;
            mkdirat(&dir, name, Mode::from_bits_truncate(0o700))?;
            0
        }
        "save" => {
            let content = r.content.as_bytes();
            if content.len() > PREVIEW || text(content, false).is_none() {
                return Err(error("Usa texto UTF-8 de hasta 64 KiB"));
            }
            publish(&dir, name, &r.version, |file| {
                file.write_all(content)?;
                Ok(content.len() as u64)
            })?;
            return preview(&dir, name);
        }
        "import" => {
            let source = document()?;
            let meta = source.metadata()?;
            if meta.len() > MAX_COPY {
                return Err(error("Límite de transferencia de 512 MiB"));
            }
            publish(&dir, name, "", |dst| {
                let n = transfer(&source, dst, MAX_COPY, &mut progress)?;
                if meta.is_file()
                    && (meta.len() != n || source.metadata()?.modified()? != meta.modified()?)
                {
                    return Err(error("El documento cambió durante la copia"));
                }
                Ok(n)
            })?
        }
        "export" => {
            let mut file = open(&dir, name)?;
            let (info, bytes, version) = inspect(&mut file)?;
            if version != r.version {
                return Err(error("Cambió en disco. Vuelve a abrirlo"));
            }
            if info.len() > MAX_COPY {
                return Err(error("Límite de transferencia de 512 MiB"));
            }
            file.rewind()?;
            let mut dest = document()?;
            let target = dest.metadata()?;
            if !target.is_file()
                || target.len() != 0
                || target.ino() == info.ino() && target.dev() == info.dev()
            {
                return Err(error("Elige un documento nuevo y vacío"));
            }
            dest.rewind()?;
            let n = transfer(&file, &mut dest, MAX_COPY, &mut progress)?;
            dest.sync_all()?;
            if n != info.len()
                || revision(&file.metadata()?, &bytes) != version
                || dest.metadata()?.len() != n
            {
                return Err(error("No se pudo confirmar la copia completa"));
            }
            n
        }
        _ => return Err(error("Operación no válida")),
    };
    Ok(json!({"size":n}))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{fs, os::unix::fs::symlink};
    struct Temp(std::path::PathBuf);
    impl Temp {
        fn new() -> Self {
            let path = std::env::temp_dir().join(format!(
                "neb-files-{}-{}",
                std::process::id(),
                SERIAL.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&path).unwrap();
            Self(path)
        }
        fn request(&self, args: Value, document: Option<File>) -> io::Result<Value> {
            run(&self.0, serde_json::from_value(args)?, document, |_, _| {
                Ok(())
            })
        }
    }
    impl Drop for Temp {
        fn drop(&mut self) {
            fs::remove_dir_all(&self.0).unwrap()
        }
    }
    #[test]
    fn unicode_conflicts_and_restricted_paths() {
        let tmp = Temp::new();
        let home = &tmp.0;
        tmp.request(
            json!({"action":"mkdir","folder":"","name":"código 日本"}),
            None,
        )
        .unwrap();
        let root = home.join("código 日本");
        let name = "prueba 🦀.py";
        let file = root.join(name);
        let mut edit =
            json!({"action":"save","folder":"código 日本","name":name,"content":"café\n🍐"});
        let saved = tmp.request(edit.clone(), None).unwrap();
        assert_eq!(saved["text"], "café\n🍐");
        assert!(tmp.request(edit.clone(), None).is_err());
        edit["version"] = saved["version"].clone();
        fs::write(&file, "other process").unwrap();
        assert!(tmp.request(edit.clone(), None).is_err());
        assert_eq!(fs::read_to_string(&file).unwrap(), "other process");
        fs::set_permissions(&file, fs::Permissions::from_mode(0o700)).unwrap();
        edit["version"] = preview(&File::open(&root).unwrap(), name).unwrap()["version"].clone();
        tmp.request(edit, None).unwrap();
        assert_eq!(file.metadata().unwrap().mode() & 0o777, 0o700);
        symlink(&root, home.join("alias")).unwrap();
        symlink(&file, home.join("sym")).unwrap();
        fs::hard_link(&file, home.join("hard")).unwrap();
        for path in [
            "..",
            "/etc",
            "alias",
            "código 日本/..",
            "./",
            "código 日本//",
            ".nebula",
            ".ssh",
        ] {
            assert!(folder(home, path).is_err(), "{path}");
        }
        let dir = File::open(home).unwrap();
        for name in [
            "sym",
            "hard",
            "alias",
            "../etc",
            "a/b",
            "bad\u{202e}txt",
            "a\\file",
            "..",
            ".",
            "",
            ".nebula-bin",
        ] {
            assert!(preview(&dir, name).is_err());
            assert!(publish(&dir, name, "", |_| Ok(0)).is_err());
        }
        let result = list(&dir, true).unwrap();
        assert_eq!(result["items"].as_array().unwrap().len(), 1);
        assert_eq!(result["items"][0]["name"], "código 日本");
        // Even replacing an ancestor with a symlink cannot redirect the open directory.
        let pinned = folder(home, "código 日本").unwrap();
        fs::rename(&root, home.join("kept")).unwrap();
        symlink(home, &root).unwrap();
        publish(&pinned, "safe", "", |_| Ok(0)).unwrap();
        assert!(!home.join("safe").exists() && home.join("kept/safe").exists());
    }
    #[test]
    fn streaming_round_trip_bounded_preview_and_external_conflict() {
        let tmp = Temp::new();
        let home = &tmp.0;
        let source = home.join("source");
        let copy = home.join("copia");
        let out = home.join("out");
        let bytes: Vec<_> = (0..(9 * 1024 * 1024 + 123))
            .map(|n| (n % 256) as u8)
            .collect();
        fs::write(&source, &bytes).unwrap();
        let import = json!({"action":"import","folder":"","name":"copia"});
        tmp.request(import.clone(), Some(File::open(&source).unwrap()))
            .unwrap();
        assert!(
            tmp.request(import.clone(), Some(File::open(&source).unwrap()))
                .is_err()
        );
        assert_eq!(fs::read(&copy).unwrap(), bytes);
        let view = tmp
            .request(json!({"action":"preview","folder":"","name":"copia"}), None)
            .unwrap();
        assert_eq!(view["editable"], false);
        assert_eq!(view["text"], Value::Null);
        let export =
            json!({"action":"export","folder":"","name":"copia","version":view["version"]});
        tmp.request(export.clone(), Some(File::create_new(&out).unwrap()))
            .unwrap();
        assert_eq!(fs::read(&out).unwrap(), bytes);
        fs::write(&out, "keep me").unwrap();
        let existing = File::options().read(true).write(true).open(&out).unwrap();
        assert!(tmp.request(export, Some(existing)).is_err());
        assert_eq!(fs::read_to_string(out).unwrap(), "keep me");
        fs::write(&source, format!("{}é", "X".repeat(PREVIEW - 1))).unwrap();
        let view = preview(&File::open(home).unwrap(), "source").unwrap();
        assert_eq!(view["text"].as_str().unwrap().len(), PREVIEW - 1);
        assert_eq!(view["editable"], false);
        assert_eq!(view["partial"], true);
        File::create(&source)
            .unwrap()
            .set_len(MAX_COPY + 1)
            .unwrap();
        fs::remove_file(&copy).unwrap();
        assert!(
            tmp.request(import, Some(File::open(source).unwrap()))
                .is_err()
        );
        assert!(!copy.exists());
    }
    #[test]
    fn cancel_revocation_and_competing_create_do_not_publish_partial_files() {
        let tmp = Temp::new();
        let dir = File::open(&tmp.0).unwrap();
        let (reader, _writer) = nix::unistd::pipe().unwrap();
        let mut ticks = 0;
        let wait = transfer(&File::from(reader), io::sink(), MAX_COPY, &mut |_, _| {
            ticks += 1;
            if ticks == 2 {
                Err(io::ErrorKind::Interrupted.into())
            } else {
                Ok(())
            }
        });
        assert_eq!(wait.unwrap_err().kind(), io::ErrorKind::Interrupted);
        let src = tmp.0.join("document");
        fs::write(&src, vec![42; PREVIEW * 4]).unwrap();
        for failure in [io::ErrorKind::PermissionDenied, io::ErrorKind::Interrupted] {
            let result = publish(&dir, "output", "", |dst| {
                transfer(&File::open(&src)?, dst, MAX_COPY, &mut |n, _| {
                    if n >= PREVIEW as u64 {
                        Err(failure.into())
                    } else {
                        Ok(())
                    }
                })
            });
            assert_eq!(result.unwrap_err().kind(), failure);
            assert_eq!(fs::read_dir(&tmp.0).unwrap().count(), 1);
        }
        fs::remove_file(src).unwrap();
        let target = tmp.0.join("output");
        assert!(
            publish(&dir, "output", "", |f| {
                f.write_all(b"lost")?;
                fs::write(&target, "first")?;
                Ok(4)
            })
            .is_err()
        );
        assert_eq!(fs::read_to_string(&target).unwrap(), "first");
        assert_eq!(fs::read_dir(&tmp.0).unwrap().count(), 1);
    }
}
