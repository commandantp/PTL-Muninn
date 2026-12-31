//! Keep the computer from going to sleep while files are copied. The screen may turn off.
//! It lasts as long as the `Awake` is kept, and ends with the app, however the app ends.

#[cfg(windows)]
pub struct Awake {
    _open: std::sync::mpsc::Sender<()>,
}

#[cfg(windows)]
pub fn hold() -> Result<Awake, String> {
    use windows_sys::Win32::System::Power::{SetThreadExecutionState, ES_CONTINUOUS, ES_SYSTEM_REQUIRED};
    // Windows ties the request to the thread that made it: this one waits until it is let go.
    let (open, closed) = std::sync::mpsc::channel::<()>();
    let (tell, told) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let done = unsafe { SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED) } != 0;
        let _ = tell.send(done);
        let _ = closed.recv();
        unsafe { SetThreadExecutionState(ES_CONTINUOUS) };
    });
    match told.recv() {
        Ok(true) => Ok(Awake { _open: open }),
        _ => Err("Windows refused to stay awake".into()),
    }
}

#[cfg(target_os = "linux")]
pub struct Awake {
    helper: std::process::Child,
}

#[cfg(target_os = "linux")]
pub fn hold() -> Result<Awake, String> {
    use std::process::{Command, Stdio};
    // `cat` waits for our end of the pipe to close: if the app dies, the computer may sleep.
    let mut command = Command::new("systemd-inhibit");
    let helper = super::clean(&mut command)
        .args(["--what=sleep:idle", "--mode=block", "--who=PTL Muninn", "--why=Files are being copied", "cat"])
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("systemd-inhibit: {e}"))?;
    Ok(Awake { helper })
}

#[cfg(target_os = "linux")]
impl Drop for Awake {
    fn drop(&mut self) {
        drop(self.helper.stdin.take());
        let _ = self.helper.wait();
    }
}

#[cfg(not(any(windows, target_os = "linux")))]
pub struct Awake;

#[cfg(not(any(windows, target_os = "linux")))]
pub fn hold() -> Result<Awake, String> {
    Err("only on Windows and Linux".into())
}

#[cfg(all(test, any(windows, target_os = "linux")))]
mod tests {
    /// What the system says is keeping it awake. Windows only tells an administrator, and
    /// Linux only accepts it from a person at the computer, or from root.
    fn asked() -> Option<bool> {
        let (program, args, name): (_, &[&str], _) = if cfg!(windows) {
            ("powercfg", &["/requests"], "ptl_muninn")
        } else {
            ("systemd-inhibit", &["--list", "--no-pager"], "PTL Muninn")
        };
        let out = std::process::Command::new(program).args(args).output().ok()?;
        out.status.success().then(|| String::from_utf8_lossy(&out.stdout).contains(name))
    }

    #[test]
    fn the_computer_stays_awake_only_while_it_is_held() {
        let allowed = !cfg!(target_os = "linux")
            || std::process::Command::new("systemd-inhibit").args(["--what=sleep:idle", "true"])
                .output().is_ok_and(|o| o.status.success());
        if !allowed || asked() != Some(false) {
            return println!("awake: not checked, this computer does not allow it here");
        }
        let held = super::hold().unwrap();
        std::thread::sleep(std::time::Duration::from_secs(1));
        assert_eq!(asked(), Some(true));
        drop(held);
        std::thread::sleep(std::time::Duration::from_secs(1));
        assert_eq!(asked(), Some(false));
        println!("awake: checked with the system");
    }
}
