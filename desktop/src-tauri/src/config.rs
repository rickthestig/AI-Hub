//! What the app keeps between runs (config.json in the app's own config folder, readable by this account only where the system allows
//! it): the hub's address, this install's id, the alert token the hub handed over when alerts were turned on in its Alerts page, and the
//! number of the last alert shown. The token only lets the app fetch its own alerts (hubstore/notify_desktop.py); the hub keeps its hash.

use serde::{Deserialize, Serialize};
use std::path::PathBuf;

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct Config {
    #[serde(default)]
    pub hub: String,
    #[serde(default)]
    pub install: String,
    #[serde(default)]
    pub token: String,
    #[serde(default)]
    pub after: Option<i64>,
}

impl Config {
    pub fn load(path: &PathBuf) -> Config {
        let mut c: Config = std::fs::read_to_string(path)
            .ok()
            .and_then(|t| serde_json::from_str(&t).ok())
            .unwrap_or_default();
        if !valid_install(&c.install) {
            c.install = uuid::Uuid::new_v4().simple().to_string();
            let _ = c.save(path);
        }
        if !valid_token(&c.token) {
            c.token.clear();
        }
        if normalize_hub(&c.hub).is_err() {
            c.hub.clear();
        }
        c
    }

    pub fn save(&self, path: &PathBuf) -> std::io::Result<()> {
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir)?;
        }
        let tmp = path.with_extension("json.new");
        let text = serde_json::to_string_pretty(self).unwrap_or_else(|_| "{}".into());
        write_private(&tmp, text.as_bytes())?;
        std::fs::rename(&tmp, path)
    }
}

#[cfg(unix)]
fn write_private(path: &PathBuf, data: &[u8]) -> std::io::Result<()> {
    use std::io::Write;
    use std::os::unix::fs::OpenOptionsExt;
    let mut f = std::fs::OpenOptions::new()
        .write(true)
        .create(true)
        .truncate(true)
        .mode(0o600)
        .open(path)?;
    f.write_all(data)
}

#[cfg(not(unix))]
fn write_private(path: &PathBuf, data: &[u8]) -> std::io::Result<()> {
    std::fs::write(path, data) // the account's own AppData folder
}

pub fn valid_install(s: &str) -> bool {
    (8..=64).contains(&s.len()) && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
}

pub fn valid_token(s: &str) -> bool {
    s.starts_with("aid_") && (24..=100).contains(&s.len()) && s[4..].chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
}

/// The hub's address as the person typed it, made into https://host[:port]/path with no slash at the end, no query and no fragment.
/// A missing scheme means https. Plain http is taken only for this computer itself (localhost, 127.0.0.1, ::1), since the window
/// signs in there and the token travels with every fetch.
pub fn normalize_hub(input: &str) -> Result<String, String> {
    let t = input.trim();
    if t.is_empty() {
        return Err("Enter your hub's address.".into());
    }
    let with_scheme = if t.contains("://") { t.to_string() } else { format!("https://{t}") };
    let mut u = tauri::Url::parse(&with_scheme).map_err(|_| "That is not a web address.".to_string())?;
    let host = u.host_str().unwrap_or("").to_ascii_lowercase();
    if host.is_empty() {
        return Err("That address has no host name.".into());
    }
    if !u.username().is_empty() || u.password().is_some() {
        return Err("Leave the user name and password out of the address; you sign in on the hub's own page.".into());
    }
    let local = host == "localhost" || host == "127.0.0.1" || host == "[::1]" || host == "::1";
    match u.scheme() {
        "https" => {}
        "http" if local => {}
        "http" => return Err("Use the hub's https:// address. Plain http is only taken for this computer itself.".into()),
        _ => return Err("The address must start with https://".into()),
    }
    u.set_query(None);
    u.set_fragment(None);
    let mut s = u.to_string();
    while s.ends_with('/') {
        s.pop();
    }
    Ok(s)
}

/// scheme://host[:port] of a normalized hub address: the only origin whose pages get window.aihubDesktop.
pub fn origin_of(hub: &str) -> String {
    tauri::Url::parse(hub).map(|u| u.origin().ascii_serialization()).unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hub_addresses() {
        assert_eq!(normalize_hub("example.com/ai/").unwrap(), "https://example.com/ai");
        assert_eq!(normalize_hub("https://example.com/ai#x?y").unwrap(), "https://example.com/ai");
        assert_eq!(normalize_hub("https://example.com").unwrap(), "https://example.com");
        assert_eq!(normalize_hub("http://localhost:8080/ai").unwrap(), "http://localhost:8080/ai");
        assert!(normalize_hub("http://example.com/ai").is_err());
        assert!(normalize_hub("ftp://example.com").is_err());
        assert!(normalize_hub("https://u:p@example.com").is_err());
        assert!(normalize_hub("").is_err());
        assert_eq!(origin_of("https://example.com:8443/ai"), "https://example.com:8443");
    }

    #[test]
    fn tokens_and_installs() {
        assert!(valid_token("aid_AbCdEfGhIjKlMnOpQrStUvWxYz012345678901234"));
        assert!(!valid_token("aid_short"));
        assert!(!valid_token("bad_AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"));
        assert!(!valid_token("aid_AbCdEfGhIjKlMnOpQrStUvWxYz0123456789<"));
        assert!(valid_install(&uuid::Uuid::new_v4().simple().to_string()));
        assert!(!valid_install("short"));
    }
}
