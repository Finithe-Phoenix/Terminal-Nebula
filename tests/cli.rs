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
        !fs::read_to_string(s.0.join("sessions/dev.state"))
            .unwrap()
            .contains("secret")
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
