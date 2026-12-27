//! Versioned CLI state. No command text or output belongs in this database.
//! Per-name file locks outlive the SQL transaction while a task runs.
use crate::session_name;
use rusqlite::{Connection, OpenFlags, OptionalExtension, TransactionBehavior, params};
use std::{
    ffi::OsString,
    fs::{self, File, TryLockError},
    io::{self, Read, Write},
    os::unix::{
        ffi::{OsStrExt, OsStringExt},
        fs::OpenOptionsExt,
    },
    path::{Path, PathBuf},
    time::{Duration, Instant},
};

pub struct Store(Connection);

// The ordinary per-name writer lock also protects cd/new. Only the supervisor
// for a run or shell holds this second, close-on-exec lock. Alternate slots so
// starting the next run never makes a stale pending row look active again.
pub struct Attempt {
    number: i64,
    _guard: File,
}

fn guard(dir: &Path, name: &str, number: i64, create: bool) -> io::Result<File> {
    let file = File::options()
        .read(true)
        .write(create)
        .create(create)
        .truncate(false)
        .mode(0o600)
        .custom_flags(nix::libc::O_NOFOLLOW | nix::libc::O_NONBLOCK)
        .open(dir.join(format!("{name}.run{}", number % 2)))?;
    if !file.metadata()?.is_file() {
        return Err(invalid());
    }
    Ok(file)
}

fn supervised(dir: &Path, name: &str, number: i64) -> io::Result<bool> {
    let file = match guard(dir, name, number, false) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(false),
        other => other?,
    };
    match file.try_lock_shared() {
        Ok(()) => Ok(false),
        Err(TryLockError::WouldBlock) => Ok(true),
        Err(TryLockError::Error(e)) => Err(e),
    }
}

#[derive(serde::Serialize)]
struct Current {
    name: String,
    attempt: i64,
    state: &'static str,
    exit_code: Option<u8>,
    elapsed_ms: Option<i64>,
}

#[derive(serde::Serialize)]
struct TaskStatus<'a> {
    name: &'a str,
    cwd: Option<&'a str>,
    // Linux permits paths that cannot be represented by a JSON string.
    #[serde(skip_serializing_if = "Option::is_none")]
    cwd_bytes: Option<&'a [u8]>,
    exit_code: Option<u8>,
    elapsed_ms: Option<i64>,
}

fn sql(err: rusqlite::Error) -> io::Error {
    let kind = if err.sqlite_error_code() == Some(rusqlite::ErrorCode::DatabaseBusy) {
        io::ErrorKind::WouldBlock
    } else {
        io::ErrorKind::Other
    };
    io::Error::new(kind, format!("estado SQLite: {err}"))
}

fn invalid() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, "estado de tarea inválido")
}

fn directory(bytes: Vec<u8>) -> io::Result<PathBuf> {
    if bytes.len() > 4096 || bytes.contains(&0) || !bytes.starts_with(b"/") {
        return Err(invalid());
    }
    Ok(OsString::from_vec(bytes).into())
}

fn import(db: &Connection, path: &Path) -> io::Result<()> {
    let name = session_name(path.file_stem().ok_or_else(invalid)?)?;
    let mut bytes = Vec::new();
    let file = File::options()
        .read(true)
        .custom_flags(nix::libc::O_NOFOLLOW | nix::libc::O_NONBLOCK)
        .open(path)?;
    if !file.metadata()?.is_file() {
        return Err(invalid());
    }
    file.take(4161).read_to_end(&mut bytes)?;
    if bytes.len() > 4160 {
        return Err(invalid());
    }
    let mut parts = bytes.splitn(2, |b| *b == b'\n');
    let status = std::str::from_utf8(parts.next().unwrap_or_default()).map_err(|_| invalid())?;
    let path = directory(parts.next().ok_or_else(invalid)?.to_vec())?;
    let (code, ms) = if status == "-\t-" {
        (None, None)
    } else {
        let (code, time) = status.split_once('\t').ok_or_else(invalid)?;
        let ms: i64 = time
            .strip_suffix("ms")
            .ok_or_else(invalid)?
            .parse()
            .map_err(|_| invalid())?;
        (Some(code.parse::<u8>().map_err(|_| invalid())?), Some(ms))
    };
    db.execute(
        "INSERT INTO tasks VALUES (?1, ?2, ?3, ?4)",
        params![name, path.as_os_str().as_bytes(), code, ms],
    )
    .map_err(sql)?;
    Ok(())
}

impl Store {
    pub fn open(dir: &Path) -> io::Result<Self> {
        // SQLite can skip the busy handler to avoid a lock upgrade deadlock.
        // Drop the entire connection (and any incomplete migration) between
        // attempts. The schema version is checked again under BEGIN IMMEDIATE.
        // Never retry a command, a task result, or a non-contention error.
        let deadline = Instant::now() + Duration::from_secs(3);
        let mut delay = Duration::from_millis(2 + u64::from(std::process::id() % 7));
        loop {
            match Self::open_once(dir) {
                Err(err)
                    if err.kind() == io::ErrorKind::WouldBlock && Instant::now() < deadline =>
                {
                    std::thread::sleep(delay);
                    delay = (delay * 2).min(Duration::from_millis(60));
                }
                result => return result,
            }
        }
    }

    fn open_once(dir: &Path) -> io::Result<Self> {
        let path = dir.join("tasks.sqlite3");
        let file = File::options()
            .read(true)
            .write(true)
            .create(true)
            .truncate(false)
            .custom_flags(nix::libc::O_NOFOLLOW | nix::libc::O_NONBLOCK)
            .mode(0o600)
            .open(&path)?;
        if !file.metadata()?.is_file() {
            return Err(invalid());
        }
        drop(file);
        let mut db = Connection::open_with_flags(
            path,
            OpenFlags::SQLITE_OPEN_READ_WRITE | OpenFlags::SQLITE_OPEN_NOFOLLOW,
        )
        .map_err(sql)?;
        db.busy_timeout(Duration::from_millis(150)).map_err(sql)?;
        db.execute_batch(
            "PRAGMA trusted_schema=OFF; PRAGMA synchronous=FULL;
                          PRAGMA max_page_count=2048;",
        )
        .map_err(sql)?;
        let version = |db: &Connection| {
            db.query_row("PRAGMA user_version", [], |r| r.get::<_, i32>(0))
                .map_err(sql)
        };
        match version(&db)? {
            0 | 1 => {
                let tx = db
                    .transaction_with_behavior(TransactionBehavior::Immediate)
                    .map_err(sql)?;
                // A second client may have completed the migration while we waited.
                match version(&tx)? {
                    0 => {
                        tx.execute_batch(
                            "CREATE TABLE tasks(
                            name TEXT PRIMARY KEY CHECK(length(name) BETWEEN 1 AND 48),
                            cwd BLOB NOT NULL CHECK(length(cwd) BETWEEN 1 AND 4096),
                            code INTEGER CHECK(code BETWEEN 0 AND 255),
                            ms INTEGER CHECK(ms >= 0),
                            CHECK((code IS NULL) = (ms IS NULL))
                        ) STRICT;
                        CREATE TRIGGER task_limit BEFORE INSERT ON tasks
                        WHEN (SELECT COUNT(*) FROM tasks) >= 1024
                        BEGIN SELECT RAISE(ABORT, 'límite de 1024 tareas'); END;",
                        )
                        .map_err(sql)?;
                        for item in fs::read_dir(dir)? {
                            let path = item?.path();
                            if path.extension().is_some_and(|s| s == "state") {
                                import(&tx, &path).map_err(|e| {
                                    io::Error::other(format!("no se pudo importar {path:?}: {e}"))
                                })?;
                            }
                        }
                    }
                    1 | 2 => (),
                    _ => return Err(invalid()),
                }
                if version(&tx)? != 2 {
                    tx.execute_batch(
                        "ALTER TABLE tasks ADD COLUMN attempt INTEGER NOT NULL DEFAULT 0 CHECK(attempt >= 0);
                         ALTER TABLE tasks ADD COLUMN phase TEXT NOT NULL DEFAULT 'saved'
                         CHECK(phase IN ('saved','pending','launch_failed'));"
                    ).map_err(sql)?;
                    tx.pragma_update(None, "user_version", 2).map_err(sql)?;
                }
                tx.commit().map_err(sql)?;
            }
            2 => (),
            _ => return Err(io::Error::other("versión de tareas no compatible")),
        }
        db.busy_timeout(Duration::from_secs(3)).map_err(sql)?;
        Ok(Self(db))
    }

    pub fn list(&self, json: bool) -> io::Result<()> {
        // Finish the SQLite read before writing to a potentially slow pipe.
        // A failed validation must not leave a plausible partial report.
        let snapshot = self.snapshot(json)?;
        io::stdout().lock().write_all(&snapshot)
    }

    fn snapshot(&self, json: bool) -> io::Result<Vec<u8>> {
        let mut out = Vec::new();
        let mut stmt = self
            .0
            .prepare("SELECT name,cwd,code,ms FROM tasks ORDER BY name")
            .map_err(sql)?;
        let mut rows = stmt.query([]).map_err(sql)?;
        if json {
            out.extend_from_slice(br#"{"schema":1,"tasks":["#);
        } else {
            writeln!(out, "SESIÓN\tSALIDA\tTIEMPO\tDIRECTORIO")?;
        }
        let mut count = 0;
        while let Some(row) = rows.next().map_err(sql)? {
            let name: String = row.get(0).map_err(sql)?;
            session_name(name.as_ref())?;
            let dir = directory(row.get(1).map_err(sql)?)?;
            let code: Option<u8> = row.get(2).map_err(sql)?;
            let ms: Option<i64> = row.get(3).map_err(sql)?;
            if count >= 1024 || code.is_some() != ms.is_some() || ms.is_some_and(|n| n < 0) {
                return Err(invalid());
            }
            if json {
                if count > 0 {
                    out.push(b',');
                }
                let cwd = dir.to_str();
                serde_json::to_writer(
                    &mut out,
                    &TaskStatus {
                        name: &name,
                        cwd,
                        cwd_bytes: cwd.is_none().then_some(dir.as_os_str().as_bytes()),
                        exit_code: code,
                        elapsed_ms: ms,
                    },
                )?;
            } else if let (Some(code), Some(ms)) = (code, ms) {
                writeln!(out, "{name}\t{code}\t{ms}ms\t{dir:?}")?;
            } else {
                writeln!(out, "{name}\t-\t-\t{dir:?}")?;
            }
            count += 1;
        }
        if json {
            out.extend_from_slice(b"]}\n");
        }
        Ok(out)
    }

    pub fn read(&self, name: &str) -> io::Result<PathBuf> {
        let bytes = self
            .0
            .query_row("SELECT cwd FROM tasks WHERE name=?1", [name], |r| r.get(0))
            .optional()
            .map_err(sql)?
            .ok_or_else(|| io::Error::other("la sesión no existe"))?;
        directory(bytes)
    }

    pub fn create(&self, name: &str, dir: &Path) -> io::Result<()> {
        let n = self
            .0
            .execute(
                "INSERT INTO tasks(name,cwd) VALUES (?1,?2) ON CONFLICT(name) DO NOTHING",
                params![name, dir.as_os_str().as_bytes()],
            )
            .map_err(sql)?;
        if n == 0 {
            return Err(io::Error::other("la sesión ya existe"));
        }
        Ok(())
    }

    pub fn change_dir(&self, name: &str, dir: &Path) -> io::Result<()> {
        self.0
            .execute(
                "UPDATE tasks SET cwd=?2 WHERE name=?1",
                params![name, dir.as_os_str().as_bytes()],
            )
            .map_err(sql)?;
        Ok(())
    }

    // Called under the per-name writer lock, before spawning the command.
    pub fn begin_attempt(&self, dir: &Path, name: &str) -> io::Result<Attempt> {
        let previous: i64 = self
            .0
            .query_row("SELECT attempt FROM tasks WHERE name=?1", [name], |r| {
                r.get(0)
            })
            .map_err(sql)?;
        let number = previous
            .checked_add(1)
            .filter(|n| *n > 0)
            .ok_or_else(invalid)?;
        let lock = guard(dir, name, number, true)?;
        lock.try_lock().map_err(io::Error::from)?;
        let n = self
            .0
            .execute(
                "UPDATE tasks SET phase='pending', attempt=?2 WHERE name=?1 AND attempt=?3",
                params![name, number, previous],
            )
            .map_err(sql)?;
        if n != 1 {
            return Err(invalid());
        }
        Ok(Attempt {
            number,
            _guard: lock,
        })
    }

    pub fn launch_failed(&self, name: &str, attempt: &Attempt) -> io::Result<()> {
        let n = self.0.execute(
            "UPDATE tasks SET phase='launch_failed' WHERE name=?1 AND attempt=?2 AND phase='pending'",
            params![name, attempt.number],
        ).map_err(sql)?;
        if n != 1 {
            return Err(invalid());
        }
        Ok(())
    }

    pub fn finish(&self, name: &str, attempt: &Attempt, code: i32, ms: i64) -> io::Result<()> {
        let n = self
            .0
            .execute(
                "UPDATE tasks SET code=?2, ms=?3, phase='saved'
             WHERE name=?1 AND attempt=?4 AND phase='pending'",
                params![name, code, ms, attempt.number],
            )
            .map_err(sql)?;
        if n != 1 {
            return Err(invalid());
        }
        Ok(())
    }

    pub fn status(&self, dir: &Path, filter: Option<&str>, json: bool) -> io::Result<()> {
        // Probe locks while this read snapshot is live. Release it before
        // writing anything to stdout, including a potentially blocked pipe.
        let mut result = Vec::new();
        {
            let mut stmt = self
                .0
                .prepare(
                    "SELECT name,attempt,phase,code,ms FROM tasks
                 WHERE ?1 IS NULL OR name=?1 ORDER BY name",
                )
                .map_err(sql)?;
            let mut rows = stmt.query([filter]).map_err(sql)?;
            while let Some(row) = rows.next().map_err(sql)? {
                let name: String = row.get(0).map_err(sql)?;
                session_name(name.as_ref())?;
                let attempt: i64 = row.get(1).map_err(sql)?;
                let phase: String = row.get(2).map_err(sql)?;
                let code: Option<u8> = row.get(3).map_err(sql)?;
                let ms: Option<i64> = row.get(4).map_err(sql)?;
                if result.len() >= 1024
                    || attempt < 0
                    || code.is_some() != ms.is_some()
                    || ms.is_some_and(|n| n < 0)
                {
                    return Err(invalid());
                }
                let state = match phase.as_str() {
                    "saved" if code.is_some() => "finished",
                    "saved" if attempt == 0 => "ready",
                    "launch_failed" if attempt > 0 => "launch_failed",
                    "pending" if attempt > 0 => {
                        if supervised(dir, &name, attempt)? {
                            "running"
                        } else {
                            "unconfirmed"
                        }
                    }
                    _ => return Err(invalid()),
                };
                result.push(Current {
                    name,
                    attempt,
                    state,
                    exit_code: code.filter(|_| state == "finished"),
                    elapsed_ms: ms.filter(|_| state == "finished"),
                });
            }
        }
        if filter.is_some() && result.is_empty() {
            return Err(io::Error::other("la sesión no existe"));
        }
        let mut out = io::stdout().lock();
        if json {
            writeln!(out, "{}", serde_json::json!({"schema":1,"tasks":result}))?;
        } else {
            let width = crate::tty_size_for(nix::libc::STDOUT_FILENO)
                .map(|s| usize::from(s.ws_col))
                .ok()
                .filter(|w| *w > 0)
                .unwrap_or(80);
            render_status(&mut out, &result, width)?;
        }
        Ok(())
    }
}

fn render_status(out: &mut impl Write, tasks: &[Current], width: usize) -> io::Result<()> {
    if tasks.is_empty() {
        return writeln!(out, "Sin tareas");
    }
    // Names are ASCII. All labels and numbers use single-cell characters.
    let names = tasks.iter().map(|t| t.name.len()).max().unwrap_or(0).max(6);
    let attempts = tasks
        .iter()
        .map(|t| t.attempt.to_string().len())
        .max()
        .unwrap_or(0)
        .max(7);
    let times = tasks
        .iter()
        .filter_map(|t| t.elapsed_ms)
        .max()
        .unwrap_or(0)
        .to_string()
        .len();
    let table = names + attempts + 13 + 6 + (times + 3).max(6) + 8 <= width;
    if table {
        writeln!(
            out,
            "{:<names$}  {:>attempts$}  {:<13}  {:>6}  TIEMPO",
            "SESIÓN", "INTENTO", "ESTADO", "SALIDA"
        )?;
    }
    for task in tasks {
        let label = match task.state {
            "ready" => "Sin ejecutar",
            "running" => "En curso",
            "finished" => "Terminada",
            "launch_failed" => "No arrancó",
            _ => "Sin confirmar",
        };
        if table {
            write!(
                out,
                "{:<names$}  {:>attempts$}  {label:<13}  ",
                task.name, task.attempt
            )?;
            if let (Some(code), Some(ms)) = (task.exit_code, task.elapsed_ms) {
                writeln!(out, "{code:>6}  {ms} ms")?;
            } else {
                writeln!(out, "{:>6}  -", "-")?;
            }
        } else {
            let title = format!("{}  #{}  {label}", task.name, task.attempt);
            if title.chars().count() <= width {
                writeln!(out, "{title}")?;
            } else {
                writeln!(out, "{}  #{}\n  {label}", task.name, task.attempt)?;
            }
            if let (Some(code), Some(ms)) = (task.exit_code, task.elapsed_ms) {
                let details = format!("  Salida {code}  {ms} ms");
                if details.len() <= width {
                    writeln!(out, "{details}")?;
                } else {
                    writeln!(out, "  Salida {code}\n  {ms} ms")?;
                }
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn full_disk_rolls_back_the_entire_transaction() {
        let db = Connection::open_in_memory().unwrap();
        db.execute_batch(
            "CREATE TABLE original(v BLOB); INSERT INTO original VALUES (X'31');
            PRAGMA max_page_count=3; BEGIN; DELETE FROM original;",
        )
        .unwrap();
        let err = db
            .execute("INSERT INTO original VALUES (zeroblob(65536))", [])
            .unwrap_err();
        assert_eq!(err.sqlite_error_code(), Some(rusqlite::ErrorCode::DiskFull));
        assert_eq!(
            db.query_row("SELECT v FROM original", [], |r| r.get::<_, Vec<u8>>(0))
                .unwrap(),
            b"1"
        );
    }
}
