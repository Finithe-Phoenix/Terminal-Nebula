use std::{
    fs,
    path::PathBuf,
    process::{Command, Output},
};
struct Sandbox(PathBuf);
impl Sandbox {
    fn new(label: &str) -> Self {
        let dir = std::env::temp_dir().join(format!("neb-{}-{label}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        Self(dir.canonicalize().unwrap())
    }
    fn call(&self, args: &[&str], code: i32) -> Output {
        let result = Command::new(env!("CARGO_BIN_EXE_neb"))
            .env("NEBULA_HOME", &self.0)
            .current_dir(&self.0)
            .args(args)
            .output()
            .unwrap();
        assert_eq!(result.status.code(), Some(code), "{result:?}");
        result
    }
}
impl Drop for Sandbox {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.0).unwrap()
    }
}
#[test]
fn independent_sessions() {
    let s = Sandbox::new("dirs");
    fs::create_dir(s.0.join("my project")).unwrap();
    s.call(&["new", "api"], 0);
    s.call(&["new", "dev"], 0);
    s.call(&["cd", "api", "my project"], 0);
    s.call(&["cd", "api", "missing"], 1);
    for (name, dir) in [("api", s.0.join("my project")), ("dev", s.0.clone())] {
        assert_eq!(
            s.call(&["run", name, "pwd"], 0).stdout,
            format!("{}\n", dir.display()).as_bytes()
        );
    }
}
#[test]
fn status_survives_and_arguments_stay_private() {
    let s = Sandbox::new("status");
    s.call(&["new", "dev"], 0);
    s.call(&["run", "dev", "sh", "-c", "echo secret; exit 17"], 17);
    s.call(&["new", "dev"], 1);
    let list = String::from_utf8(s.call(&["list"], 0).stdout).unwrap();
    assert!(list.contains("dev\t17\t"));
    assert!(
        !fs::read(s.0.join("sessions/tasks.sqlite3"))
            .unwrap()
            .windows(6)
            .any(|w| w == b"secret")
    );
}
#[test]
fn rejects_invalid_names_and_unknown_sessions() {
    let s = Sandbox::new("invalid");
    for name in ["", "../evil", "a/b", "x\n"] {
        s.call(&["new", name], 1);
    }
    s.call(&["run", "unknown", "true"], 1);
}
#[test]
fn busy_session_rejects_updates() {
    let s = Sandbox::new("busy");
    s.call(&["new", "dev"], 0);
    let lock = fs::File::open(s.0.join("sessions/dev.lock")).unwrap();
    lock.lock().unwrap();
    s.call(&["run", "dev", "true"], 1);
    s.call(&["list"], 0);
}

#[cfg(feature = "apk-tools")]
#[test]
fn apk_leaves_live_sessions_to_the_service() {
    let s = Sandbox::new("mobile");
    s.call(&["session", "new", "server"], 1);
    s.call(&["shell"], 1);
    assert!(!s.0.join("live").exists());
    let version = s.call(&["--version"], 0);
    assert!(String::from_utf8_lossy(&version.stdout).contains(env!("CARGO_PKG_VERSION")));
}

#[test]
fn migration_is_atomic_and_never_overwrites_current_data() {
    let s = Sandbox::new("migration");
    let root = s.0.join("sessions");
    fs::create_dir(&root).unwrap();
    let legacy = format!("17\t345ms\n{}", s.0.display());
    fs::write(root.join("api.state"), &legacy).unwrap();
    fs::write(root.join("ui.state"), "invalid").unwrap();
    s.call(&["list"], 1);
    let open = || rusqlite::Connection::open(root.join("tasks.sqlite3")).unwrap();
    assert_eq!(
        open()
            .query_row("PRAGMA user_version", [], |r| r.get::<_, i32>(0))
            .unwrap(),
        0
    );
    fs::write(root.join("ui.state"), "-\t-\n/missing directory").unwrap();
    let list = String::from_utf8(s.call(&["list"], 0).stdout).unwrap();
    assert!(list.contains("api\t17\t345ms\t"));
    assert!(list.contains("ui\t-\t-\t"));
    s.call(&["run", "ui", "pwd"], 1);
    s.call(&["run", "api", "true"], 0);
    let last = String::from_utf8(s.call(&["list"], 0).stdout).unwrap();
    assert!(last.contains("api\t0\t"));
    assert_eq!(fs::read_to_string(root.join("api.state")).unwrap(), legacy);
    open().pragma_update(None, "user_version", 2).unwrap();
    s.call(&["new", "future"], 1);
    assert_eq!(
        open()
            .query_row("PRAGMA user_version", [], |r| r.get::<_, i32>(0))
            .unwrap(),
        2
    );
}

#[test]
fn interrupted_transaction_recovers_old_directory() {
    let s = Sandbox::new("crash");
    s.call(&["new", "stable"], 0);
    let before = s.call(&["list"], 0).stdout;
    let child = Command::new("python3")
        .arg("-c")
        .arg(
            r#"
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute('PRAGMA cache_size=1')
db.execute('BEGIN IMMEDIATE')
db.execute("UPDATE tasks SET cwd=?", (b"/partial",))
for n in range(64):
    db.execute("INSERT INTO tasks(name,cwd) VALUES (?,?)", (str(n),b"/" + b"x"*4000))
os._exit(42)
"#,
        )
        .arg(s.0.join("sessions/tasks.sqlite3"))
        .status()
        .unwrap();
    assert_eq!(child.code(), Some(42));
    assert_eq!(s.call(&["list"], 0).stdout, before);
}

#[test]
fn quota_failure_keeps_previous_rows() {
    let s = Sandbox::new("quota");
    s.call(&["new", "stable"], 0);
    let db = rusqlite::Connection::open(s.0.join("sessions/tasks.sqlite3")).unwrap();
    db.execute_batch(
        "WITH RECURSIVE n(i) AS (VALUES(1) UNION ALL SELECT i+1 FROM n WHERE i<1023)
        INSERT INTO tasks(name,cwd) SELECT CAST(i AS TEXT), X'2F' FROM n;",
    )
    .unwrap();
    let before = s.call(&["list"], 0).stdout;
    s.call(&["new", "overflow"], 1);
    assert_eq!(s.call(&["list"], 0).stdout, before);
}

#[test]
fn private_shell_creates_no_task_files() {
    let s = Sandbox::new("private");
    let result = Command::new(env!("CARGO_BIN_EXE_neb"))
        .env("NEBULA_HOME", &s.0)
        .env("NEBULA_PRIVATE", "1")
        .args(["new", "hidden"])
        .output()
        .unwrap();
    assert!(!result.status.success());
    assert_eq!(fs::read_dir(&s.0).unwrap().count(), 0);
}

#[test]
fn opening_a_busy_database_waits_without_replaying_the_command() {
    let s = Sandbox::new("busy-open");
    s.call(&["new", "worker"], 0);
    let db = rusqlite::Connection::open(s.0.join("sessions/tasks.sqlite3")).unwrap();
    db.execute_batch("BEGIN EXCLUSIVE").unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_neb"))
        .env("NEBULA_HOME", &s.0)
        .args(["run", "worker", "sh", "-c", "echo once >> tally"])
        .spawn()
        .unwrap();
    std::thread::sleep(std::time::Duration::from_millis(480));
    assert!(child.try_wait().unwrap().is_none());
    assert!(!s.0.join("tally").exists());
    db.execute_batch("COMMIT").unwrap();
    assert!(child.wait().unwrap().success());
    assert_eq!(fs::read(s.0.join("tally")).unwrap(), b"once\n");
}
