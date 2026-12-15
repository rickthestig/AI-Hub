//! Fetching the hub's alerts. A webview has no push service, so the app asks the hub every so often (the hub says how often, 20 seconds
//! by default) for the alerts kept for it: GET <hub>/remote/desktop/alerts with its token (hubweb/desktop_web.py). /remote/ is the path
//! every proxy the hub ships already passes through without the portal's sign-in; a hub reached with no such proxy answers at /api/.
//! Each new alert becomes one of the system's own notifications, except in this computer's quiet hours, where it waits quietly in the tray
//! menu unless it is an admin alert (loud).

use serde::Deserialize;
use std::time::Duration;

#[derive(Clone, Debug, Default, Deserialize)]
pub struct Alert {
    #[serde(default)]
    pub title: String,
    #[serde(default)]
    pub body: String,
    #[serde(default)]
    pub event: String,
    #[serde(default)]
    pub allow: String,
    #[serde(default)]
    pub open: String,
    #[serde(default)]
    pub quiet: String,
    #[serde(default)]
    pub loud: bool,
    #[serde(default)]
    #[allow(dead_code)] // sent by the hub; the app pages by the reply's next instead
    pub seq: i64,
}

#[derive(Debug, Default, Deserialize)]
pub struct Answer {
    #[serde(default)]
    pub alerts: Vec<Alert>,
    #[serde(default)]
    pub next: i64,
    #[serde(default)]
    pub poll: u64,
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub paused: bool,
    #[serde(default)]
    pub on: bool,
    #[serde(default)]
    pub hub: String,
}

pub enum Fetch {
    Got(Answer),
    /// The hub no longer knows this token (alerts removed from the Alerts page, set up again elsewhere, or the account turned off).
    Refused,
    /// Could not reach the hub or it answered oddly; try again later.
    Failed(String),
}

pub fn client(version: &str) -> reqwest::Client {
    reqwest::Client::builder()
        .user_agent(format!("AIHubDesktop/{version}"))
        .timeout(Duration::from_secs(20))
        .redirect(reqwest::redirect::Policy::none()) // the token goes to the hub's own address and nowhere else
        .build()
        .expect("http client")
}

/// One look. `api` says whether the hub answers at /api/ rather than /remote/ (remembered after the first 404 or 401 at /remote/). A hub
/// with no proxy in front answers /remote/ with a 401 of its own, so a 401 only counts as refused once the other path refused it too.
pub async fn fetch(http: &reqwest::Client, hub: &str, token: &str, after: Option<i64>, app: &str, api: &mut bool) -> Fetch {
    let mut first_refused = false;
    for attempt in 0..2 {
        let path = if *api { "api" } else { "remote" };
        let mut url = match tauri::Url::parse(&format!("{hub}/{path}/desktop/alerts")) {
            Ok(u) => u,
            Err(_) => return Fetch::Failed("bad hub address".into()),
        };
        {
            let mut q = url.query_pairs_mut();
            if let Some(a) = after {
                q.append_pair("after", &a.to_string());
            }
            q.append_pair("app", app);
        }
        let res = match http.get(url).bearer_auth(token).send().await {
            Ok(r) => r,
            Err(e) => return Fetch::Failed(e.to_string()),
        };
        let status = res.status().as_u16();
        if attempt == 0 && (status == 404 || status == 401) {
            first_refused = status == 401;
            *api = !*api; // no /remote/ proxy in front of this hub (or an older proxy): try the other path once
            continue;
        }
        if status == 401 {
            return Fetch::Refused;
        }
        if status == 404 && first_refused {
            *api = !*api; // the first path was the hub's own, and it refused the token
            return Fetch::Refused;
        }
        if status != 200 {
            return Fetch::Failed(format!("the hub answered {status}"));
        }
        return match res.json::<Answer>().await {
            Ok(a) => Fetch::Got(a),
            Err(e) => Fetch::Failed(e.to_string()),
        };
    }
    Fetch::Failed("the hub has no desktop alerts here (is it older than 1.111.0?)".into())
}

/// Whether now falls in HH:MM-HH:MM (this computer's own time; the end not included; it may cross midnight), as static/sw.js checks it.
pub fn quiet_now(q: &str) -> bool {
    use chrono::Timelike;
    let now = chrono::Local::now();
    quiet_at(q, now.hour() * 60 + now.minute())
}

pub fn quiet_at(q: &str, t: u32) -> bool {
    let parse = |s: &str| -> Option<u32> {
        let (h, m) = s.split_once(':')?;
        if h.len() != 2 || m.len() != 2 {
            return None;
        }
        let (h, m): (u32, u32) = (h.parse().ok()?, m.parse().ok()?);
        (h < 24 && m < 60).then_some(h * 60 + m)
    };
    let Some((a, b)) = q.split_once('-') else { return false };
    let (Some(from), Some(to)) = (parse(a), parse(b)) else {
        return false;
    };
    if from < to {
        t >= from && t < to
    } else if from > to {
        t >= from || t < to
    } else {
        false
    }
}

/// The portal page an alert opens: its Allow page (#allow/<token>, me#allow/<token> on a person's own page) or its own page (#board,
/// #approvals, #project/<id>...), checked like static/sw.js checks them. Empty: the portal's front page.
pub fn page_of(a: &Alert) -> String {
    let allow_ok = |s: &str| {
        let rest = s.strip_prefix("me").unwrap_or(s);
        rest.strip_prefix("#allow/")
            .map(|t| (16..=64).contains(&t.len()) && t.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-'))
            .unwrap_or(false)
    };
    if allow_ok(&a.allow) {
        return a.allow.clone();
    }
    let open_ok = a.open.starts_with('#')
        && (2..=161).contains(&a.open.len())
        && !a.open.contains("..")
        && a.open[1..].chars().all(|c| c.is_ascii_alphanumeric() || "_./%-".contains(c));
    if open_ok {
        return a.open.clone();
    }
    if a.event == "approvals" || a.event == "removal_asked" {
        return "#approvals".into();
    }
    String::new()
}

pub fn clip(s: &str, n: usize) -> String {
    let t: String = s.chars().filter(|c| !c.is_control()).take(n).collect();
    t
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn quiet_hours() {
        assert!(quiet_at("22:00-07:00", 23 * 60));
        assert!(quiet_at("22:00-07:00", 6 * 60 + 59));
        assert!(!quiet_at("22:00-07:00", 7 * 60));
        assert!(quiet_at("09:00-17:00", 12 * 60));
        assert!(!quiet_at("09:00-09:00", 9 * 60));
        assert!(!quiet_at("", 0));
        assert!(!quiet_at("25:00-07:00", 0));
    }

    #[test]
    fn pages() {
        let mut a = Alert {
            allow: "me#allow/abcdefghijklmnop".into(),
            open: "#board".into(),
            ..Default::default()
        };
        assert_eq!(page_of(&a), "me#allow/abcdefghijklmnop");
        a.allow = "javascript:x".into();
        assert_eq!(page_of(&a), "#board");
        a.open = "#../x".into();
        assert_eq!(page_of(&a), "");
        a.open = "https://example.com".into();
        a.event = "approvals".into();
        assert_eq!(page_of(&a), "#approvals");
    }
}
