//! The window of PTL Muninn for Windows and Linux.
//!
//! It holds no import logic. It starts the engine, passes lines between the page and the
//! engine (docs/PROTOCOL.md), and does the few things only the system can do: open a
//! folder, choose one, take a card out, keep the computer awake during a copy.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod awake;
mod card;
mod report;
#[cfg(windows)]
mod updates;

use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{ChildStdin, Command, Stdio};
use std::sync::{Arc, Mutex};

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_dialog::DialogExt;

const COFFEE: &str = "https://go.pierretlambert.com/muninn-coffee";

#[derive(Default)]
struct Engine {
    inner: Mutex<Running>,
    /// Kept while files are copied.
    awake: Mutex<Option<awake::Awake>>,
}

#[derive(Default)]
struct Running {
    /// Goes up each time an engine starts: what an older one still says is not listened to.
    turn: u64,
    stdin: Option<ChildStdin>,
}

/// Windows writes some paths as \\?\C:\..., which Python and Perl do not all understand.
fn plain(path: PathBuf) -> PathBuf {
    match path.to_str().and_then(|p| p.strip_prefix(r"\\?\")) {
        Some(rest) if !rest.starts_with("UNC") => PathBuf::from(rest),
        _ => path,
    }
}

/// Where the engine, its Python and ExifTool are: inside the app, or, while working on it,
/// in the repository and on this computer.
struct Parts {
    engine: PathBuf,
    profiles: PathBuf,
    python: PathBuf,
    exiftool: Option<PathBuf>,
}

fn parts(app: &AppHandle) -> Result<Parts, String> {
    let inside = plain(app.path().resource_dir().map_err(|e| e.to_string())?);
    let python = inside.join("python").join(if cfg!(windows) { "python.exe" } else { "bin/python3" });
    if python.is_file() {
        return Ok(Parts {
            engine: inside.join("engine"),
            profiles: inside.join("profiles"),
            exiftool: Some(inside.join("exiftool")),
            python,
        });
    }
    if cfg!(debug_assertions) {
        let repository = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
        return Ok(Parts {
            engine: repository.join("engine"),
            profiles: repository.join("profiles"),
            exiftool: None,
            python: PathBuf::from("python3"),
        });
    }
    Err(format!("{} is missing", python.display()))
}

/// Another program must not be given the libraries an AppImage brings for this one.
fn clean(command: &mut Command) -> &mut Command {
    #[cfg(target_os = "linux")]
    if std::env::var_os("APPIMAGE").is_some() {
        for name in ["LD_LIBRARY_PATH", "LD_PRELOAD", "PYTHONHOME", "PERLLIB", "GTK_PATH", "GIO_MODULE_DIR",
                     "GTK_EXE_PREFIX", "GTK_DATA_PREFIX", "GDK_PIXBUF_MODULE_FILE", "GSETTINGS_SCHEMA_DIR"] {
            command.env_remove(name);
        }
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command
}

fn command(parts: &Parts) -> Command {
    let mut command = Command::new(&parts.python);
    clean(&mut command)
        .args(["-m", "muninn", "serve"])
        .env("PYTHONPATH", &parts.engine)
        .env("MUNINN_PROFILES", &parts.profiles)
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .env("PYTHONNOUSERSITE", "1")
        .env("PYTHONUTF8", "1")
        .env_remove("PYTHONHOME")
        .env_remove("PERL5LIB")
        .env_remove("PERL5OPT");
    if let Some(folder) = &parts.exiftool {
        let mut path = vec![folder.clone()];
        path.extend(std::env::var_os("PATH").iter().flat_map(std::env::split_paths));
        if let Ok(joined) = std::env::join_paths(path) {
            command.env("PATH", joined);
        }
    }
    command
}

fn unavailable(message: String) -> Value {
    json!({ "code": "no_python", "message": message, "details": {} })
}

#[tauri::command]
fn engine_start(app: AppHandle, engine: State<Engine>) -> Result<(), Value> {
    let mut running = engine.inner.lock().unwrap();
    *engine.awake.lock().unwrap() = None;
    running.stdin = None; // the engine of a page that was loaded before stops by itself
    let parts = parts(&app).map_err(unavailable)?;
    let mut child = command(&parts)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| unavailable(format!("{}: {e}", parts.python.display())))?;
    running.turn += 1;
    running.stdin = child.stdin.take();
    let turn = running.turn;
    let (stdout, mut stderr) = (child.stdout.take().unwrap(), child.stderr.take().unwrap());

    // The last lines the engine wrote for us: they say why it stopped, if it does.
    let said = Arc::new(Mutex::new(Vec::<u8>::new()));
    let heard = said.clone();
    let listener = std::thread::spawn(move || {
        let mut piece = [0u8; 4096];
        while let Ok(n @ 1..) = stderr.read(&mut piece) {
            let mut all = heard.lock().unwrap();
            all.extend_from_slice(&piece[..n]);
            let extra = all.len().saturating_sub(8000);
            all.drain(..extra);
        }
    });
    std::thread::spawn(move || {
        let current = |app: &AppHandle| app.state::<Engine>().inner.lock().unwrap().turn == turn;
        let mut lines = BufReader::new(stdout);
        let mut line = Vec::new();
        while matches!(lines.read_until(b'\n', &mut line), Ok(1..)) {
            if current(&app) {
                let _ = app.emit("engine-line", String::from_utf8_lossy(&line).trim_end());
            }
            line.clear();
        }
        let status = child.wait().map(|s| s.to_string()).unwrap_or_default();
        let _ = listener.join();
        if current(&app) {
            app.state::<Engine>().inner.lock().unwrap().stdin = None;
            *app.state::<Engine>().awake.lock().unwrap() = None;
            let last = String::from_utf8_lossy(&said.lock().unwrap()).trim().to_string();
            let _ = app.emit("engine-ended", json!({ "code": "engine_stopped",
                "message": format!("The engine stopped ({status})"), "details": { "stderr": last } }));
        }
    });
    Ok(())
}

#[tauri::command]
fn engine_send(line: String, engine: State<Engine>) -> Result<(), String> {
    if line.contains('\n') {
        return Err("one line at a time".into());
    }
    let mut running = engine.inner.lock().unwrap();
    let stdin = running.stdin.as_mut().ok_or("the engine is not running")?;
    stdin.write_all(format!("{line}\n").as_bytes()).and_then(|()| stdin.flush()).map_err(|e| e.to_string())
}

/// While files are copied, the computer does not go to sleep by itself.
#[tauri::command]
async fn keep_awake(on: bool, engine: State<'_, Engine>) -> Result<(), String> {
    let mut held = engine.awake.lock().unwrap();
    if !on {
        *held = None;
    } else if held.is_none() {
        *held = Some(awake::hold()?);
    }
    Ok(())
}

/// Open a folder in the file manager. Only a folder: a photo's name never starts a program.
#[tauri::command]
fn open_path(root: String, path: String) -> Result<(), String> {
    let mut folder = PathBuf::from(&root);
    folder.extend(path.split('/').filter(|part| !part.is_empty() && *part != ".."));
    while !folder.is_dir() {
        if !folder.pop() {
            return Err(format!("{root} is not connected"));
        }
    }
    if !folder.is_absolute() {
        return Err("not a full path".into());
    }
    show(folder.as_os_str())
}

#[tauri::command]
fn open_url(which: String) -> Result<(), String> {
    match which.as_str() {
        "coffee" => browse(COFFEE),
        "releases" => browse("https://github.com/commandantp/PTL-Muninn/releases"),
        _ => Err("unknown address".into()),
    }
}

#[tauri::command]
async fn report_problem(message: String) -> Result<(), String> {
    browse(&report::address(&message))
}

/// Open an address in the browser. Explorer does not take a long one with a question mark.
#[cfg(windows)]
fn browse(address: &str) -> Result<(), String> {
    let wide = |text: &str| text.encode_utf16().chain([0]).collect::<Vec<u16>>();
    let none = std::ptr::null();
    let done = unsafe {
        windows_sys::Win32::UI::Shell::ShellExecuteW(std::ptr::null_mut(), wide("open").as_ptr(),
            wide(address).as_ptr(), none, none, 1)
    };
    if done as usize > 32 { Ok(()) } else { Err(format!("the browser did not open ({})", done as usize)) }
}

#[cfg(not(windows))]
fn browse(address: &str) -> Result<(), String> {
    show(address.as_ref())
}

fn show(what: &std::ffi::OsStr) -> Result<(), String> {
    let program = if cfg!(windows) { "explorer.exe" } else if cfg!(target_os = "macos") { "open" } else { "xdg-open" };
    let mut child = clean(&mut Command::new(program)).arg(what).spawn().map_err(|e| e.to_string())?;
    std::thread::spawn(move || child.wait());
    Ok(())
}

#[tauri::command]
async fn choose_folder(app: AppHandle, start: String) -> Option<String> {
    let mut dialog = app.dialog().file();
    if Path::new(&start).is_dir() {
        dialog = dialog.set_directory(start);
    }
    let folder = dialog.blocking_pick_folder()?.into_path().ok()?;
    Some(plain(folder).to_string_lossy().into_owned())
}

#[tauri::command]
async fn eject(root: String) -> Result<(), String> {
    card::eject(&root)
}

/// The packaged helper accepts no paths or URLs from the page.
#[tauri::command]
async fn desktop_action(app: AppHandle, action: String) -> Result<Value, String> {
    if action == "info" {
        let config = app.config().plugins.0.get("updater");
        let signed = config.and_then(|c| c["pubkey"].as_str()).is_some_and(|s| !s.trim().is_empty());
        return Ok(json!({ "version": app.package_info().version.to_string(), "signed": signed }));
    }
    if !cfg!(windows) || !matches!(action.as_str(), "status" | "enable" | "disable" | "updates") {
        return Err("unsupported action".into());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let parts = parts(&app)?;
        let helper = parts.engine.with_file_name("windows.py");
        let output = clean(&mut Command::new(parts.python))
            .args(["-I", "-B"]).arg(helper).arg(action).arg(env!("CARGO_PKG_VERSION"))
            .output().map_err(|e| e.to_string())?;
        if !output.status.success() {
            return Err(String::from_utf8_lossy(&output.stderr).into_owned());
        }
        serde_json::from_slice(&output.stdout).map_err(|e| e.to_string())
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
async fn signed_update(app: AppHandle, version: Option<String>) -> Result<Option<String>, String> {
    #[cfg(windows)]
    return updates::check(app, version).await;
    #[cfg(not(windows))]
    {
        let _ = (app, version);
        Ok(None)
    }
}

fn main() {
    let builder = tauri::Builder::default();
    #[cfg(windows)]
    let builder = builder.plugin(tauri_plugin_updater::Builder::new().build());
    builder
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .manage(Engine::default())
        .invoke_handler(tauri::generate_handler![engine_start, engine_send, keep_awake, open_path, open_url,
            desktop_action, signed_update, report_problem, choose_folder, eject])
        .run(tauri::generate_context!())
        .expect("the window could not start");
}
