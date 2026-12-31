//! Take a card out. Nothing is written on it: the system forgets it, and the reader lets go.

/// The drive mounted at `point` in the text of /proc/self/mountinfo, when it is one.
#[cfg(any(target_os = "linux", test))]
fn device_of(mountinfo: &str, point: &str) -> Option<String> {
    mountinfo.lines().rev().find_map(|line| {
        let (left, right) = line.split_once(" - ")?;
        let device = unescape(right.split(' ').nth(1)?);
        (unescape(left.split(' ').nth(4)?) == point && device.starts_with("/dev/")).then_some(device)
    })
}

/// /proc writes a space as \040.
#[cfg(any(target_os = "linux", test))]
fn unescape(text: &str) -> String {
    let (bytes, mut out, mut i) = (text.as_bytes(), Vec::new(), 0);
    while i < bytes.len() {
        let code = text.get(i + 1..i + 4).and_then(|c| u8::from_str_radix(c, 8).ok());
        match (bytes[i], code) {
            (b'\\', Some(byte)) => {
                out.push(byte);
                i += 4;
            }
            (byte, _) => {
                out.push(byte);
                i += 1;
            }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// The letter of a drive written as "E:\" or "E:".
#[cfg(any(windows, test))]
fn letter(root: &str) -> Option<char> {
    let mut chars = root.chars();
    let letter = chars.next().filter(char::is_ascii_alphabetic)?;
    (chars.next() == Some(':') && matches!(chars.as_str(), "" | "\\" | "/")).then_some(letter)
}

#[cfg(target_os = "linux")]
pub fn eject(root: &str) -> Result<(), String> {
    let mounts = std::fs::read_to_string("/proc/self/mountinfo").map_err(|e| e.to_string())?;
    let point = if root.len() > 1 { root.trim_end_matches('/') } else { root };
    if matches!(point, "/" | "/home" | "/boot" | "/usr" | "/var") {
        return Err("not a card".into());
    }
    let device = device_of(&mounts, point).ok_or_else(|| format!("{root} is not a drive"))?;
    let mut command = std::process::Command::new("udisksctl");
    let out = super::clean(&mut command)
        .args(["unmount", "--no-user-interaction", "-b", &device])
        .output()
        .map_err(|e| format!("udisksctl: {e}"))?;
    if out.status.success() {
        return Ok(());
    }
    Err(String::from_utf8_lossy(&out.stderr).trim().to_string())
}

#[cfg(windows)]
pub fn eject(root: &str) -> Result<(), String> {
    use std::ptr::{null, null_mut};
    use windows_sys::Win32::Foundation::{CloseHandle, GENERIC_READ, GENERIC_WRITE, HANDLE, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::Storage::FileSystem::{CreateFileW, GetDriveTypeW, FILE_SHARE_READ, FILE_SHARE_WRITE, OPEN_EXISTING};
    use windows_sys::Win32::System::Ioctl::{FSCTL_DISMOUNT_VOLUME, FSCTL_LOCK_VOLUME, IOCTL_STORAGE_EJECT_MEDIA};
    use windows_sys::Win32::System::IO::DeviceIoControl;
    const DRIVE_REMOVABLE: u32 = 2;

    let wide = |text: String| text.encode_utf16().chain([0]).collect::<Vec<u16>>();
    let letter = letter(root).ok_or_else(|| format!("{root} is not a drive"))?;
    if unsafe { GetDriveTypeW(wide(format!("{letter}:\\")).as_ptr()) } != DRIVE_REMOVABLE {
        return Err("not a card".into());
    }
    let ask = |drive: HANDLE, code: u32| unsafe {
        let mut got = 0u32;
        DeviceIoControl(drive, code, null(), 0, null_mut(), 0, &mut got, null_mut()) != 0
    };
    let drive = unsafe {
        CreateFileW(wide(format!("\\\\.\\{letter}:")).as_ptr(), GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE, null(), OPEN_EXISTING, 0, null_mut())
    };
    if drive == INVALID_HANDLE_VALUE {
        return Err(std::io::Error::last_os_error().to_string());
    }
    // Locked only when no program has a file of the card open: then nothing can be lost.
    let mut done = Err("the card is in use".to_string());
    for _ in 0..20 {
        if ask(drive, FSCTL_LOCK_VOLUME) {
            done = if ask(drive, FSCTL_DISMOUNT_VOLUME) && ask(drive, IOCTL_STORAGE_EJECT_MEDIA) {
                Ok(())
            } else {
                Err(std::io::Error::last_os_error().to_string())
            };
            break;
        }
        std::thread::sleep(std::time::Duration::from_millis(150));
    }
    unsafe { CloseHandle(drive) };
    done
}

#[cfg(not(any(windows, target_os = "linux")))]
pub fn eject(_root: &str) -> Result<(), String> {
    Err("only on Windows and Linux".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_drive_of_a_card() {
        let text = "28 1 8:2 / / rw shared:1 - ext4 /dev/sda2 rw\n\
                    90 28 8:17 / /media/me/EOS\\040DIGITAL rw,nosuid shared:5 - exfat /dev/sdb1 rw\n\
                    91 28 0:50 / /mnt/nas rw - nfs4 nas:/photos rw\n";
        assert_eq!(device_of(text, "/media/me/EOS DIGITAL").as_deref(), Some("/dev/sdb1"));
        assert_eq!(device_of(text, "/mnt/nas"), None);
        assert_eq!(device_of(text, "/media/me"), None);
    }

    #[test]
    fn only_a_whole_drive_has_a_letter() {
        assert_eq!(letter("E:\\"), Some('E'));
        assert_eq!(letter("e:"), Some('e'));
        assert_eq!(letter("E:\\DCIM"), None);
        assert_eq!(letter("\\\\nas\\photos"), None);
    }
}
