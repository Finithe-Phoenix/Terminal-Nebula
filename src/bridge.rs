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
    let _ = env.throw_new("java/io/IOException", message);
    T::default()
}

// SAFETY: symbols and argument types match the NativeBridge methods. All
// references remain local to this invocation and no Rust pointers cross JNI.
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
