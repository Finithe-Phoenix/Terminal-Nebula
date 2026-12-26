use crate::terminal::Terminal;
use jni::{
    JNIEnv,
    objects::{JByteArray, JObject, JString},
    sys::jbyteArray,
};
use std::{
    cell::RefCell,
    io,
    panic::{AssertUnwindSafe, catch_unwind},
};
thread_local! { static TAB:RefCell<Option<Terminal>>=const {RefCell::new(None)}; }

fn checked<T: Default>(
    mut env: JNIEnv,
    f: impl FnOnce(&mut JNIEnv) -> Result<T, Box<dyn std::error::Error>>,
) -> T {
    let message = match catch_unwind(AssertUnwindSafe(|| f(&mut env))) {
        Ok(Ok(value)) => return value,
        Ok(Err(err)) => err.to_string(),
        Err(_) => "Error interno del terminal".into(),
    };
    // Preserve a pending Java exception (e.g. allocation or callback
    // failure). JNI forbids throwing a second one in that state.
    if matches!(env.exception_check(), Ok(false)) {
        let _ = env.throw_new("java/io/IOException", message);
    }
    T::default()
}

// SAFETY: symbols and argument types match the NativeBridge methods. All
// references remain local to this invocation and no Rust pointers cross JNI.
#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_preflight(
    env: JNIEnv,
    _obj: JObject,
    libraries: JString,
) {
    checked(env, |env| {
        let path: String = env.get_string(&libraries)?.into();
        crate::tools::preflight(std::path::Path::new(&path));
        Ok(())
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_open(
    env: JNIEnv,
    _obj: JObject,
    dir: JString,
    libraries: JString,
    cwd: JString,
    rows: i32,
    cols: i32,
    mode: i32,
) {
    checked(env, |env| {
        let path: String = env.get_string(&dir)?.into();
        let libraries: String = env.get_string(&libraries)?.into();
        let working: String = env.get_string(&cwd)?.into();
        TAB.set(Some(Terminal::start(
            &path, &libraries, &working, rows, cols, mode,
        )?));
        Ok(())
    })
}

fn input_room() -> io::Result<usize> {
    TAB.with_borrow(|slot| {
        slot.as_ref()
            .map(Terminal::input_room)
            .ok_or_else(|| io::Error::other("Sin terminal"))
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_inputRoom(
    env: JNIEnv,
    _obj: JObject,
) -> jni::sys::jint {
    checked(env, |_| Ok(input_room()? as i32))
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_step(
    env: JNIEnv,
    _obj: JObject,
    keys: JByteArray,
    rows: i32,
    cols: i32,
    scroll: i32,
    wake: i32,
) -> jbyteArray {
    checked(env, |env| {
        // Bound the allocation before copying, even for non-UI callers.
        if env.get_array_length(&keys)? as usize > input_room()? {
            return Err(
                io::Error::new(io::ErrorKind::WouldBlock, "Demasiada entrada pendiente").into(),
            );
        }
        let data = env.convert_byte_array(&keys)?;
        let frame = TAB.with_borrow_mut(|slot| {
            slot.as_mut()
                .ok_or_else(|| io::Error::other("Sin terminal"))?
                .step(&data, rows, cols, scroll, wake)
        })?;
        match frame {
            Some(bytes) => Ok(env.byte_array_from_slice(&bytes)?.into_raw()),
            None => Ok(std::ptr::null_mut()),
        }
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_compact(
    env: JNIEnv,
    _obj: JObject,
) -> jni::sys::jlong {
    checked(env, |_| {
        Ok(TAB.with_borrow_mut(|slot| slot.as_mut().map_or(0, Terminal::compact)) as i64)
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_search(
    env: JNIEnv,
    _obj: JObject,
    query: JString,
    older: jni::sys::jboolean,
) -> jbyteArray {
    checked(env, |env| {
        let query: String = env.get_string(&query)?.into();
        let frame = TAB.with_borrow_mut(|slot| slot.as_mut()?.search(&query, older != 0));
        match frame {
            Some(bytes) => Ok(env.byte_array_from_slice(&bytes)?.into_raw()),
            None => Ok(std::ptr::null_mut()),
        }
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_close(env: JNIEnv, _obj: JObject) {
    checked(env, |_| {
        TAB.set(None);
        Ok(())
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_directory(
    env: JNIEnv,
    _obj: JObject,
) -> jni::sys::jstring {
    checked(env, |env| {
        let cwd = TAB.with_borrow(|slot| slot.as_ref().and_then(Terminal::directory));
        match cwd {
            Some(path) => Ok(env.new_string(path)?.into_raw()),
            None => Ok(std::ptr::null_mut()),
        }
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_event(
    env: JNIEnv,
    _obj: JObject,
) -> jni::sys::jstring {
    checked(env, |env| {
        let next = TAB.with_borrow_mut(|slot| slot.as_mut().and_then(Terminal::event));
        match next {
            Some(event) => Ok(env.new_string(event)?.into_raw()),
            None => Ok(std::ptr::null_mut()),
        }
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_workspace(
    env: JNIEnv,
    _obj: JObject,
    dir: JString,
    action: JString,
    name: JString,
    data: JString,
) -> jni::sys::jstring {
    use crate::workspace::{Catalog, Workspace};
    checked(env, |env| {
        let dir: String = env.get_string(&dir)?.into();
        let home = std::path::Path::new(&dir);
        let catalog = Catalog::new(home, &home.join(".nebula"))?;
        let action: String = env.get_string(&action)?.into();
        let name: String = env.get_string(&name)?.into();
        let data: String = env.get_string(&data)?.into();
        let result = match action.as_str() {
            "list" => serde_json::to_string(&catalog.list()?)?,
            "save" | "import" => {
                let spec = if action == "save" {
                    serde_json::from_str(&data)?
                } else {
                    Workspace::parse(&data, home)?
                };
                catalog.save(&spec)?;
                spec.name
            }
            "preview" | "verify" => {
                let (spec, source) =
                    catalog.load(&name, (action == "verify").then_some(data.as_str()))?;
                serde_json::json!({"spec":spec, "source":source}).to_string()
            }
            _ => return Err(io::Error::other("operación de proyecto no válida").into()),
        };
        Ok(env.new_string(result)?.into_raw())
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_openPane(
    env: JNIEnv,
    _obj: JObject,
    dir: JString,
    libraries: JString,
    pane: JString,
    rows: i32,
    cols: i32,
) {
    checked(env, |env| {
        let home: String = env.get_string(&dir)?.into();
        let libraries: String = env.get_string(&libraries)?.into();
        let json: String = env.get_string(&pane)?.into();
        let pane = serde_json::from_str(&json)?;
        TAB.set(Some(Terminal::start_with(
            &home,
            &libraries,
            &home,
            rows,
            cols,
            0,
            Some(&pane),
        )?));
        Ok(())
    })
}

// SAFETY: the private Kotlin caller keeps the ParcelFileDescriptor alive for
// this synchronous call. Only the duplicate is owned by the Rust transfer.
#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_files(
    env: JNIEnv,
    _obj: JObject,
    root: JString,
    request: JString,
    fd: i32,
    callback: JObject,
) -> jni::sys::jstring {
    use jni::objects::JValue;
    use std::os::fd::BorrowedFd;
    checked(env, |env| {
        let root: String = env.get_string(&root)?.into();
        let input: String = env.get_string(&request)?.into();
        let request = serde_json::from_str(&input)?;
        let external = if fd >= 0 {
            // SAFETY: caller holds the descriptor across the call, as above.
            Some(std::fs::File::from(
                unsafe { BorrowedFd::borrow_raw(fd) }.try_clone_to_owned()?,
            ))
        } else {
            None
        };
        let value = crate::files::run(
            std::path::Path::new(&root),
            request,
            external,
            |total, done| {
                let ok = env
                    .call_method(
                        &callback,
                        "onBytes",
                        "(JZ)Z",
                        &[JValue::Long(total as i64), JValue::Bool(done as u8)],
                    )
                    .and_then(|v| v.z())
                    .map_err(io::Error::other)?;
                if ok {
                    Ok(())
                } else {
                    Err(io::Error::other("Copia cancelada o documento inaccesible"))
                }
            },
        )?;
        Ok(env.new_string(value.to_string())?.into_raw())
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_remote(
    env: JNIEnv,
    _obj: JObject,
    fd: i32,
    rows: i32,
    cols: i32,
) {
    use std::os::fd::BorrowedFd;
    checked(env, |_| {
        if fd < 0 {
            return Err(io::Error::from(io::ErrorKind::InvalidInput).into());
        }
        // SAFETY: the Android worker holds its socket open until this returns.
        let master = unsafe { BorrowedFd::borrow_raw(fd) }.try_clone_to_owned()?;
        TAB.set(Some(Terminal::remote(master, rows, cols)?));
        Ok(())
    })
}

// The password is never a JSON field, Java String, command argument or log entry.
#[cfg(feature = "backup")]
#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_nebula_terminal_NativeBridge_backup(
    env: JNIEnv,
    _obj: JObject,
    root: JString,
    request: JString,
    password: JByteArray,
    fd: i32,
) -> jni::sys::jstring {
    use std::os::fd::BorrowedFd;
    checked(env, |env| {
        let home: String = env.get_string(&root)?.into();
        let data: String = env.get_string(&request)?.into();
        let req = serde_json::from_str(&data)?;
        let doc = if fd >= 0 {
            // SAFETY: the Android caller holds the descriptor until this synchronous call returns.
            Some(std::fs::File::from(
                unsafe { BorrowedFd::borrow_raw(fd) }.try_clone_to_owned()?,
            ))
        } else {
            None
        };
        let secret = age::secrecy::SecretString::from(
            String::from_utf8(env.convert_byte_array(&password)?)
                .map_err(|_| io::Error::other("Contraseña no válida"))?,
        );
        let result = crate::backup::run(std::path::Path::new(&home), req, secret, doc)?;
        Ok(env.new_string(result.to_string())?.into_raw())
    })
}
