//! A release build gets its public key from Tauri's build-time configuration.
//! Only the version the person accepted comes from the page. A changed offer
//! requires another check, and only the updater can supply verified bytes.
use std::time::Duration;
use tauri::{AppHandle, Manager, Url};
use tauri_plugin_updater::UpdaterExt;

fn installer(url: &Url, version: &str) -> bool {
    let path = format!("/commandantp/PTL-Muninn/releases/download/v{version}/");
    url.scheme() == "https"
        && url.host_str() == Some("github.com")
        && url.port().is_none()
        && url
            .path()
            .strip_prefix(&path)
            .is_some_and(|file| !file.contains('/') && file.ends_with("_x64-setup.exe"))
}

pub async fn check(app: AppHandle, accepted: Option<String>) -> Result<Option<String>, String> {
    let config = &app.config().plugins.0["updater"];
    if config["pubkey"].as_str().unwrap_or("").trim().is_empty() {
        return if accepted.is_none() {
            Ok(None)
        } else {
            Err("unsigned preview".into())
        };
    }
    if config["requireSignedVersion"] != true {
        return Err("missing signed version requirement".into());
    }
    let updater = app
        .updater_builder()
        .timeout(Duration::from_secs(30))
        .build()
        .map_err(|e| e.to_string())?;
    let Some(mut update) = updater.check().await.map_err(|e| e.to_string())? else {
        return if accepted.is_none() {
            Ok(Some(String::new()))
        } else {
            Err("offer expired".into())
        };
    };
    if !installer(&update.download_url, &update.version) {
        return Err("unexpected installer".into());
    }
    if let Some(version) = accepted {
        if version != update.version || app.state::<super::Engine>().awake.lock().unwrap().is_some()
        {
            return Err("offer changed or engine busy".into());
        }
        update.timeout = Some(Duration::from_secs(600));
        let bytes = update
            .download(|_, _| {}, || {})
            .await
            .map_err(|e| e.to_string())?;
        if app.state::<super::Engine>().awake.lock().unwrap().is_some() {
            return Err("engine busy".into());
        }
        update.install(bytes).map_err(|e| e.to_string())?;
    }
    Ok(Some(update.version))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_windows_installer_for_the_announced_release() {
        let url = "https://github.com/commandantp/PTL-Muninn/releases/download/v1.1.0/PTL.Muninn_1.1.0_x64-setup.exe";
        let accepts = |address: &str| installer(&Url::parse(address).unwrap(), "1.1.0");
        assert!(accepts(url));
        for (from, to) in [
            ("https", "http"),
            ("github.com", "example.org"),
            ("commandantp", "other"),
            ("v1.1.0", "v1.0.0"),
            ("exe", "zip"),
        ] {
            assert!(!accepts(&url.replace(from, to)));
        }
    }
}
