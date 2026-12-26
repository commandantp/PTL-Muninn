//! Check the final release files together before publishing them.
#[cfg(windows)]
fn main() -> Result<(), Box<dyn std::error::Error>> {
    use base64::{engine::general_purpose::STANDARD, Engine};
    use minisign_verify::{PublicKey, Signature};
    use serde_json::Value;
    use std::{env, fs, path::PathBuf};

    let folder = PathBuf::from(env::args_os().nth(1).ok_or("missing release directory")?);
    let load = |name| -> Result<Value, Box<dyn std::error::Error>> {
        Ok(serde_json::from_slice(&fs::read(folder.join(name))?)?)
    };
    let config = load("signing.json")?;
    let manifest = load("windows.json")?;
    let version = manifest["version"].as_str().ok_or("missing version")?;
    let asset = &manifest["platforms"]["windows-x86_64"];
    let name = format!("PTL.Muninn_{version}_x64-setup.exe");
    let url =
        format!("https://github.com/commandantp/PTL-Muninn/releases/download/v{version}/{name}");
    if asset["url"] != url || version != env!("CARGO_PKG_VERSION") {
        return Err("wrong asset or build version".into());
    }
    let key = config["plugins"]["updater"]["pubkey"]
        .as_str()
        .ok_or("missing key")?;
    let public = PublicKey::decode(&String::from_utf8(STANDARD.decode(key)?)?)?;
    let encoded = fs::read_to_string(folder.join(format!("{name}.sig")))?;
    if asset["signature"] != encoded.trim() {
        return Err("different signature in manifest".into());
    }
    let signature = Signature::decode(&String::from_utf8(STANDARD.decode(encoded.trim())?)?)?;
    public.verify(&fs::read(folder.join(name))?, &signature, true)?;
    let expected = format!("version:{version}");
    if !signature
        .trusted_comment()
        .split('\t')
        .any(|field| field == expected)
    {
        return Err("version missing from the signed metadata".into());
    }
    println!("Verified installer and signed release version {version}");
    Ok(())
}

#[cfg(not(windows))]
fn main() {
    panic!("Run the release check on Windows");
}
