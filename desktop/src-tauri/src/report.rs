//! "Report a problem": the address of a new issue, already filled in. Nothing is sent: the
//! browser shows it, and the person reads it, adds to it, and posts it, or not.

/// Open an editable issue in the project repository.
const PAGE: &str = "https://github.com/commandantp/PTL-Muninn/issues/new";

/// Only letters, digits and -._~ stay as they are.
fn encoded(text: &str) -> String {
    text.bytes().map(|b| match b {
        b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => (b as char).to_string(),
        _ => format!("%{b:02X}"),
    }).collect()
}

pub fn address(message: &str) -> String {
    let message: String = message.chars().take(1500).collect();
    let body = format!("**What I did, and what happened**\n\n\n\n**The message**\n\n```text\n{}\n```\n\n\
        PTL Muninn {} for Windows and Linux, {}, {}\n\n\
        <!-- Please do not attach your ledger, your receipts or long lists of your files: they name your photos and folders. -->\n",
        message.replace("```", "'''"), env!("CARGO_PKG_VERSION"), system(), std::env::consts::ARCH);
    format!("{PAGE}?body={}", encoded(&body))
}

fn system() -> String {
    #[cfg(windows)]
    let found = super::clean(&mut std::process::Command::new("cmd")).args(["/c", "ver"]).output().ok()
        .map(|out| String::from_utf8_lossy(&out.stdout).trim().to_string());
    #[cfg(not(windows))]
    let found = std::fs::read_to_string("/etc/os-release").ok().and_then(|text| {
        text.lines().find_map(|l| l.strip_prefix("PRETTY_NAME=").map(|n| n.trim_matches('"').to_string()))
    });
    found.filter(|name| !name.is_empty()).unwrap_or_else(|| std::env::consts::OS.to_string())
}

#[cfg(test)]
mod tests {
    #[test]
    fn everything_in_the_address_is_encoded() {
        let url = super::address("Accès refusé & + = ```\n#1");
        let rest = url.strip_prefix(super::PAGE).unwrap().strip_prefix("?body=").unwrap();
        assert!(rest.bytes().all(|b| b.is_ascii_alphanumeric() || b"-._~%".contains(&b)));
        assert!(rest.contains("Acc%C3%A8s%20refus%C3%A9%20%26%20%2B%20%3D%20%27%27%27%0A%231"));
        println!("{}", super::system());
        assert!(super::address(&"é".repeat(9000)).len() < 12000);
    }
}
