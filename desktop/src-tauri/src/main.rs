//! The AI Hub desktop app (hub 1.111.0; docs/desktop-apps.md). One window on the person's own hub, which they sign in to on the hub's own
//! page as in a browser; a tray icon with the pages they reach for most; start at login; and the hub's alerts as this computer's own
//! notifications, fetched with a token the hub's Alerts page hands over (hubstore/notify_desktop.py, hubweb/desktop_web.py).
//!
//! What the hub's pages may ask of the app is kept small on purpose. Only pages from the hub's own origin get window.aihubDesktop
//! (initialization script below): this install's id, the app's version and system, pair(token) and unpair(). Those calls reach the app as
//! a navigation to https://aihub-desktop.invalid/..., which the window cancels and handles (on_navigation), and each carries a secret made
//! fresh each run that only the hub's own pages are given. The app's commands answer only its own setup page (ui/), never a remote page.
//! Links to other sites open in the system's browser; sign-in redirects (single sign-on) stay in the window.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod alerts;
mod config;

use config::{normalize_hub, origin_of, valid_token, Config};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent, Wry};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt as _};
use tauri_plugin_notification::NotificationExt;
use tauri_plugin_opener::OpenerExt;

const VERSION: &str = env!("CARGO_PKG_VERSION");
const SIGNAL_HOST: &str = "aihub-desktop.invalid";
const MAX_POPUPS: usize = 3; // after a long sleep, the first few alerts pop up and one line says how many more came

struct TrayParts {
    status: MenuItem<Wry>,
    latest: MenuItem<Wry>,
    #[cfg_attr(not(feature = "updater"), allow(dead_code))] // relabelled only by the updater build
    update: MenuItem<Wry>,
}

struct Shared {
    cfg_path: PathBuf,
    cfg: Mutex<Config>,
    nonce: String,
    wake: tokio::sync::Notify,
    label: Mutex<String>,
    built: Mutex<String>, // what the current window was built for: "setup", or "hub " and the hub's address
    seq: AtomicU32,
    latest: Mutex<Option<(String, String)>>, // (title, portal page) of the newest alert
    tray: Mutex<Option<TrayParts>>,
    quitting: AtomicBool,
}

impl Shared {
    fn cfg(&self) -> Config {
        self.cfg.lock().unwrap().clone()
    }
    fn change(&self, f: impl FnOnce(&mut Config)) {
        let mut c = self.cfg.lock().unwrap();
        f(&mut c);
        if let Err(e) = c.save(&self.cfg_path) {
            eprintln!("AI Hub: could not save settings: {e}");
        }
    }
}

enum Target {
    Setup,
    Hub(String), // a portal page: "" (front page), "#board", "me#allow/...", "alerts.html"
}

fn platform() -> &'static str {
    if cfg!(target_os = "windows") {
        "windows"
    } else if cfg!(target_os = "macos") {
        "macos"
    } else {
        "linux"
    }
}

/// The app's version and system as the hub's Alerts page shows them ("the app last looked ... (1.111.0, Linux)").
fn app_info() -> String {
    let os = match platform() {
        "windows" => "Windows",
        "macos" => "macOS",
        _ if std::env::var_os("FLATPAK_ID").is_some() => "Linux Flatpak",
        _ => "Linux",
    };
    format!("{VERSION} ({os})")
}

fn js(s: &str) -> String {
    serde_json::to_string(s).unwrap_or_else(|_| "\"\"".into())
}

/// What runs in the window before each page's own scripts. It does nothing on any origin but the hub's.
fn init_script(hub_origin: &str, nonce: &str, install: &str) -> String {
    format!(
        r#"(function(){{
var HUB={hub},NONCE={nonce},SIGNAL='https://{signal}/';
if(location.origin!==HUB)return;
function send(kind,params){{var q='n='+encodeURIComponent(NONCE);for(var k in params)q+='&'+k+'='+encodeURIComponent(params[k]);location.assign(SIGNAL+kind+'?'+q)}}
var api=Object.freeze({{install:{install},version:{version},platform:{platform},
 pair:function(t){{if(typeof t==='string'&&/^aid_[A-Za-z0-9_-]{{20,96}}$/.test(t))send('pair',{{t:t}})}},
 unpair:function(){{send('unpair',{{}})}}}});
try{{Object.defineProperty(window,'aihubDesktop',{{value:api,writable:false,configurable:false}})}}catch(e){{}}
function outside(href){{try{{var u=new URL(href,location.href);if(u.protocol==='mailto:'||((u.protocol==='https:'||u.protocol==='http:')&&u.origin!==HUB)){{send('open',{{u:u.href}});return true}}}}catch(e){{}}return false}}
var own=window.open;
window.open=function(url,target,features){{if(url&&outside(String(url)))return null;if(url&&String(target||'_blank')==='_blank'){{location.assign(String(url));return null}}return own.apply(window,arguments)}};
document.addEventListener('click',function(e){{
 if(e.defaultPrevented||e.button!==0)return;
 var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;if(!a||a.hasAttribute('download'))return;
 if(outside(a.href)){{e.preventDefault();return}}
 if((a.getAttribute('target')||'').toLowerCase()==='_blank'){{e.preventDefault();location.assign(a.href)}}
}},true);
}})();"#,
        hub = js(hub_origin),
        nonce = js(nonce),
        signal = SIGNAL_HOST,
        install = js(install),
        version = js(VERSION),
        platform = js(platform()),
    )
}

fn current_window(app: &AppHandle) -> Option<WebviewWindow> {
    let sh = app.state::<Arc<Shared>>();
    let label = sh.label.lock().unwrap().clone();
    app.get_webview_window(&label)
}

/// Shows the window on `target`, building a new one when there is none or when the hub (and so the origin trusted with
/// window.aihubDesktop) or the kind of page changes. Call on the main thread.
fn open_window(app: &AppHandle, target: Target, show: bool) -> tauri::Result<()> {
    let sh = app.state::<Arc<Shared>>().inner().clone();
    let cfg = sh.cfg();
    let target = if cfg.hub.is_empty() { Target::Setup } else { target };
    let wanted = match &target {
        Target::Setup => WebviewUrl::App("index.html".into()),
        Target::Hub(page) => match Url::parse(&format!("{}/{}", cfg.hub, page)) {
            Ok(u) => WebviewUrl::External(u),
            Err(_) => WebviewUrl::App("index.html".into()),
        },
    };
    if let Some(w) = current_window(app) {
        let on_hub = w.url().map(|u| origin_of(u.as_str()) == origin_of(&cfg.hub)).unwrap_or(false);
        let built_for = sh.built.lock().unwrap().clone();
        let same_kind = match &target {
            Target::Setup => built_for == "setup",
            Target::Hub(_) => built_for == format!("hub {}", cfg.hub),
        };
        if same_kind && (matches!(target, Target::Setup) || on_hub) {
            if let (Target::Hub(page), WebviewUrl::External(u)) = (&target, &wanted) {
                if !page.is_empty() {
                    w.navigate(u.clone())?;
                }
            }
            if show {
                show_window(&w);
            }
            return Ok(());
        }
    }
    let n = sh.seq.fetch_add(1, Ordering::SeqCst);
    let label = format!("main-{n}");
    let (title, built) = match target {
        Target::Setup => ("AI Hub setup".to_string(), "setup".to_string()),
        Target::Hub(_) => ("AI Hub".to_string(), format!("hub {}", cfg.hub)),
    };
    let hub_origin = origin_of(&cfg.hub);
    let nav = app.clone();
    let downloads = app.path().download_dir().ok();
    let done = app.clone();
    let mut builder = WebviewWindowBuilder::new(app, &label, wanted)
        .title(&title)
        .inner_size(1280.0, 860.0)
        .min_inner_size(760.0, 520.0)
        .visible(show)
        .on_navigation(move |url| handle_navigation(&nav, url))
        .on_download(move |_webview, event| {
            match event {
                tauri::webview::DownloadEvent::Requested { destination, .. } => {
                    if let Some(dir) = &downloads {
                        let name = destination.file_name().map(|n| n.to_owned()).unwrap_or_else(|| "download".into());
                        *destination = free_name(dir, &PathBuf::from(name));
                    }
                }
                tauri::webview::DownloadEvent::Finished { path, success, .. } => {
                    let body = match (success, path) {
                        (true, Some(p)) => format!("Saved {}", p.display()),
                        (true, None) => "The download finished.".to_string(),
                        _ => "The download did not finish.".to_string(),
                    };
                    let _ = done.notification().builder().title("AI Hub").body(body).show();
                }
                _ => {}
            }
            true
        });
    if !hub_origin.is_empty() {
        builder = builder.initialization_script(&init_script(&hub_origin, &sh.nonce, &cfg.install));
    }
    let w = builder.build()?;
    let old = std::mem::replace(&mut *sh.label.lock().unwrap(), label);
    *sh.built.lock().unwrap() = built;
    if let Some(prev) = app.get_webview_window(&old) {
        let _ = prev.destroy();
    }
    if show {
        show_window(&w);
    }
    Ok(())
}

fn free_name(dir: &PathBuf, name: &PathBuf) -> PathBuf {
    let first = dir.join(name);
    if !first.exists() {
        return first;
    }
    let stem = name
        .file_stem()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_else(|| "download".into());
    let ext = name.extension().map(|e| format!(".{}", e.to_string_lossy())).unwrap_or_default();
    (1..1000)
        .map(|i| dir.join(format!("{stem} ({i}){ext}")))
        .find(|p| !p.exists())
        .unwrap_or(first)
}

fn show_window(w: &WebviewWindow) {
    let _ = w.show();
    let _ = w.unminimize();
    let _ = w.set_focus();
}

fn open_on_main(app: &AppHandle, target: Target) {
    let a = app.clone();
    let _ = app.run_on_main_thread(move || {
        if let Err(e) = open_window(&a, target, true) {
            eprintln!("AI Hub: could not open the window: {e}");
        }
    });
}

/// Every navigation of the window passes here. Signals from the hub's own pages (with this run's secret) are handled and cancelled;
/// everything else goes ahead, which keeps single sign-on redirects working.
fn handle_navigation(app: &AppHandle, url: &Url) -> bool {
    if url.host_str() != Some(SIGNAL_HOST) {
        return true;
    }
    let sh = app.state::<Arc<Shared>>().inner().clone();
    let q: std::collections::HashMap<String, String> = url.query_pairs().into_owned().collect();
    if q.get("n").map(String::as_str) != Some(sh.nonce.as_str()) {
        return false; // not from the hub's own pages: ignored
    }
    match url.path() {
        "/pair" => {
            if let Some(t) = q.get("t").filter(|t| valid_token(t)) {
                let t = t.clone();
                sh.change(|c| {
                    c.token = t;
                    c.after = None; // start from now: nothing old pops up
                });
                set_status(app, "Alerts: starting");
                sh.wake.notify_one();
            }
        }
        "/unpair" => {
            sh.change(|c| {
                c.token.clear();
                c.after = None;
            });
            set_status(app, "Alerts: off (turn them on in the hub's Alerts page)");
            sh.wake.notify_one();
        }
        "/open" => {
            if let Some(Ok(u)) = q.get("u").map(|u| Url::parse(u)) {
                if matches!(u.scheme(), "https" | "http" | "mailto") {
                    let _ = app.opener().open_url(u.as_str(), None::<&str>);
                }
            }
        }
        _ => {}
    }
    false
}

fn set_status(app: &AppHandle, text: &str) {
    let sh = app.state::<Arc<Shared>>();
    if let Some(t) = sh.tray.lock().unwrap().as_ref() {
        let _ = t.status.set_text(text);
    }
    if let Some(tray) = app.tray_by_id("main") {
        let _ = tray.set_tooltip(Some(format!("AI Hub\n{text}")));
    }
}

fn notify(app: &AppHandle, title: &str, body: &str) {
    if let Err(e) = app.notification().builder().title(title).body(body).show() {
        eprintln!("AI Hub: could not show a notification: {e}");
    }
}

fn show_alerts(app: &AppHandle, list: &[alerts::Alert]) {
    let sh = app.state::<Arc<Shared>>().inner().clone();
    let mut shown = 0usize;
    let mut held = 0usize;
    for a in list {
        let title = alerts::clip(if a.title.is_empty() { "Alert" } else { &a.title }, 80);
        let body = alerts::clip(&a.body, 300);
        *sh.latest.lock().unwrap() = Some((title.clone(), alerts::page_of(a)));
        if !a.loud && alerts::quiet_now(&a.quiet) {
            continue; // quiet hours: it waits in the tray menu
        }
        if shown < MAX_POPUPS {
            notify(app, &title, &body);
            shown += 1;
        } else {
            held += 1;
        }
    }
    if held > 0 {
        notify(
            app,
            "AI Hub",
            &format!("{held} more alert{} on the hub.", if held == 1 { "" } else { "s" }),
        );
    }
    if let (Some(t), Some((title, _))) = (sh.tray.lock().unwrap().as_ref(), sh.latest.lock().unwrap().as_ref()) {
        let _ = t.latest.set_text(format!("Latest: {}", alerts::clip(title, 48)));
        let _ = t.latest.set_enabled(true);
    };
}

async fn poll_loop(app: AppHandle) {
    let sh = app.state::<Arc<Shared>>().inner().clone();
    let http = alerts::client(VERSION);
    let info = app_info();
    let (mut api, mut hub_seen, mut failures) = (false, String::new(), 0u32);
    loop {
        let cfg = sh.cfg();
        if cfg.hub != hub_seen {
            api = false;
            hub_seen = cfg.hub.clone();
        }
        let wait: u64;
        if cfg.hub.is_empty() || cfg.token.is_empty() {
            set_status(&app, "Alerts: off (turn them on in the hub's Alerts page)");
            sh.wake.notified().await;
            continue;
        }
        match alerts::fetch(&http, &cfg.hub, &cfg.token, cfg.after, &info, &mut api).await {
            alerts::Fetch::Got(a) => {
                failures = 0;
                wait = a.poll.clamp(10, 300);
                let same = sh.cfg().token == cfg.token; // not set up again while this look was under way
                if same {
                    if !a.alerts.is_empty() {
                        let a2 = app.clone();
                        let list = a.alerts.clone();
                        let _ = app.run_on_main_thread(move || show_alerts(&a2, &list));
                    }
                    if cfg.after != Some(a.next) {
                        sh.change(|c| c.after = Some(a.next));
                    }
                }
                let where_ = if a.hub.is_empty() {
                    String::new()
                } else {
                    format!(" from {}", alerts::clip(&a.hub, 40))
                };
                set_status(
                    &app,
                    &if !a.on {
                        "Alerts: the hub's alerts are turned off".to_string()
                    } else if a.paused {
                        format!("Alerts: paused for \"{}\" in the hub", alerts::clip(&a.name, 40))
                    } else {
                        format!("Alerts: on{where_}")
                    },
                );
            }
            alerts::Fetch::Refused => {
                if sh.cfg().token == cfg.token {
                    sh.change(|c| {
                        c.token.clear();
                        c.after = None;
                    });
                    notify(
                        &app,
                        "AI Hub",
                        "This app no longer gets the hub's alerts. Turn them on again in the hub's Alerts page.",
                    );
                }
                continue;
            }
            alerts::Fetch::Failed(e) => {
                failures = failures.saturating_add(1);
                wait = (20u64 << failures.min(4)).min(300);
                set_status(&app, "Alerts: cannot reach the hub, trying again");
                eprintln!("AI Hub: alerts: {e}");
            }
        }
        tokio::select! {
            _ = tokio::time::sleep(Duration::from_secs(wait)) => {}
            _ = sh.wake.notified() => {}
        }
    }
}

/// Whether this Linux system can show a tray icon (the app indicator library Tauri loads when it builds one; without it the build
/// would stop the app). Elsewhere always true.
#[cfg(target_os = "linux")]
fn tray_supported() -> bool {
    let names = [
        "libayatana-appindicator3.so.1",
        "libappindicator3.so.1",
        "libayatana-appindicator3.so",
        "libappindicator3.so",
    ];
    let mut dirs: Vec<PathBuf> = std::env::var("LD_LIBRARY_PATH")
        .unwrap_or_default()
        .split(':')
        .filter(|d| !d.is_empty())
        .map(PathBuf::from)
        .collect();
    for d in [
        "/app/lib",
        "/usr/lib",
        "/usr/lib64",
        "/usr/local/lib",
        "/usr/lib/x86_64-linux-gnu",
        "/usr/lib/aarch64-linux-gnu",
        "/lib/x86_64-linux-gnu",
    ] {
        dirs.push(PathBuf::from(d));
    }
    dirs.iter().any(|d| names.iter().any(|n| d.join(n).exists()))
}

#[cfg(not(target_os = "linux"))]
fn tray_supported() -> bool {
    true
}

fn in_flatpak() -> bool {
    std::env::var_os("FLATPAK_ID").is_some()
}

fn build_tray(app: &AppHandle) -> tauri::Result<()> {
    let status = MenuItem::with_id(app, "status", "Alerts: starting", false, None::<&str>)?;
    let latest = MenuItem::with_id(app, "latest", "No alerts yet", false, None::<&str>)?;
    let open = MenuItem::with_id(app, "open", "Open AI Hub", true, None::<&str>)?;
    let board = MenuItem::with_id(app, "board", "Board", true, None::<&str>)?;
    let approvals = MenuItem::with_id(app, "approvals", "Approvals", true, None::<&str>)?;
    let alerts_page = MenuItem::with_id(app, "alerts", "Alert settings", true, None::<&str>)?;
    let change = MenuItem::with_id(app, "change", "Change hub address...", true, None::<&str>)?;
    let (login_text, login_ok) = if in_flatpak() {
        ("Start at login (set it in your system's settings)", false)
    } else {
        ("Start at login", true)
    };
    let login_on = login_ok && app.autolaunch().is_enabled().unwrap_or(false);
    let login = CheckMenuItem::with_id(app, "login", login_text, login_ok, login_on, None::<&str>)?;
    let update_text = if cfg!(feature = "updater") || option_env!("AIHUB_RELEASES").is_some() {
        "Check for updates"
    } else {
        "No update check in this build"
    };
    let update = MenuItem::with_id(
        app,
        "update",
        update_text,
        cfg!(feature = "updater") || option_env!("AIHUB_RELEASES").is_some(),
        None::<&str>,
    )?;
    let quit = MenuItem::with_id(app, "quit", "Quit AI Hub", true, None::<&str>)?;
    let sep1 = PredefinedMenuItem::separator(app)?;
    let sep2 = PredefinedMenuItem::separator(app)?;
    let sep3 = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(
        app,
        &[
            &status,
            &latest,
            &sep1,
            &open,
            &board,
            &approvals,
            &alerts_page,
            &sep2,
            &change,
            &login,
            &update,
            &sep3,
            &quit,
        ],
    )?;
    let login_item = login.clone();
    let mut tray = TrayIconBuilder::with_id("main")
        .tooltip("AI Hub")
        .menu(&menu)
        .on_menu_event(move |app, event| match event.id().as_ref() {
            "open" => open_on_main(app, Target::Hub(String::new())),
            "board" => open_on_main(app, Target::Hub("#board".into())),
            "approvals" => open_on_main(app, Target::Hub("#approvals".into())),
            "alerts" => open_on_main(app, Target::Hub("alerts.html".into())),
            "latest" => {
                let page = app
                    .state::<Arc<Shared>>()
                    .latest
                    .lock()
                    .unwrap()
                    .as_ref()
                    .map(|l| l.1.clone())
                    .unwrap_or_default();
                open_on_main(app, Target::Hub(page));
            }
            "change" => open_on_main(app, Target::Setup),
            "login" => {
                let auto = app.autolaunch();
                let on = auto.is_enabled().unwrap_or(false);
                let _ = if on { auto.disable() } else { auto.enable() };
                let _ = login_item.set_checked(auto.is_enabled().unwrap_or(!on));
            }
            "update" => check_updates(app.clone(), true),
            "quit" => {
                app.state::<Arc<Shared>>().quitting.store(true, Ordering::SeqCst);
                app.exit(0);
            }
            _ => {}
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;
    *app.state::<Arc<Shared>>().tray.lock().unwrap() = Some(TrayParts { status, latest, update });
    Ok(())
}

/// Built with the updater: look for a newer release (signed with the release's updater key) and, when asked, install it and start again.
/// Without it: open the releases page when asked.
#[cfg(feature = "updater")]
fn check_updates(app: AppHandle, asked: bool) {
    use tauri_plugin_updater::UpdaterExt;
    if cfg!(target_os = "linux") && std::env::var_os("APPIMAGE").is_none() {
        return open_releases(&app, asked); // only the AppImage can replace itself; a .deb or Flatpak is updated by installing the new one
    }
    tauri::async_runtime::spawn(async move {
        let found = match app.updater() {
            Ok(u) => u.check().await,
            Err(e) => Err(e),
        };
        match found {
            Ok(Some(update)) if asked => {
                notify(
                    &app,
                    "AI Hub",
                    &format!("Installing AI Hub {}. The app starts again when it is done.", update.version),
                );
                match update.download_and_install(|_, _| {}, || {}).await {
                    Ok(()) => app.restart(),
                    Err(e) => notify(&app, "AI Hub", &format!("The update did not install: {e}")),
                }
            }
            Ok(Some(update)) => {
                if let Some(t) = app.state::<Arc<Shared>>().tray.lock().unwrap().as_ref() {
                    let _ = t.update.set_text(format!("Install update {}", update.version));
                }
            }
            Ok(None) if asked => notify(&app, "AI Hub", &format!("AI Hub {VERSION} is the latest version.")),
            Err(e) if asked => notify(&app, "AI Hub", &format!("Could not check for updates: {e}")),
            _ => {}
        }
    });
}

#[cfg(not(feature = "updater"))]
fn check_updates(app: AppHandle, asked: bool) {
    open_releases(&app, asked)
}

/// The releases page in the system's browser, when the person asked and the build knows where its releases are.
fn open_releases(app: &AppHandle, asked: bool) {
    if let (true, Some(page)) = (asked, option_env!("AIHUB_RELEASES")) {
        let _ = app.opener().open_url(page, None::<&str>);
    }
}

#[tauri::command]
fn setup_info(webview: tauri::Webview, state: tauri::State<'_, Arc<Shared>>) -> Result<serde_json::Value, String> {
    local_only(&webview)?;
    let c = state.cfg();
    Ok(serde_json::json!({"hub": c.hub, "version": VERSION, "platform": platform()}))
}

#[tauri::command]
fn set_hub(app: AppHandle, webview: tauri::Webview, state: tauri::State<'_, Arc<Shared>>, hub: String) -> Result<String, String> {
    local_only(&webview)?;
    let hub = normalize_hub(&hub)?;
    state.change(|c| {
        if c.hub != hub {
            c.token.clear(); // the token belongs to the hub that handed it over
            c.after = None;
        }
        c.hub = hub.clone();
    });
    state.wake.notify_one();
    open_on_main(&app, Target::Hub(String::new()));
    Ok(hub)
}

#[tauri::command]
fn back_to_hub(app: AppHandle, webview: tauri::Webview) -> Result<(), String> {
    local_only(&webview)?;
    open_on_main(&app, Target::Hub(String::new()));
    Ok(())
}

/// The commands answer the app's own setup page only, whatever the window has opened since.
fn local_only(webview: &tauri::Webview) -> Result<(), String> {
    let url = webview.url().map_err(|e| e.to_string())?;
    let local = url.scheme() == "tauri" || (matches!(url.scheme(), "http" | "https") && url.host_str() == Some("tauri.localhost"));
    if local {
        Ok(())
    } else {
        Err("Not available on this page.".into())
    }
}

fn main() {
    let hidden = std::env::args().any(|a| a == "--hidden");
    let tray_ok = tray_supported();
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            open_on_main(app, Target::Hub(String::new()))
        }))
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec!["--hidden"])))
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![setup_info, set_hub, back_to_hub])
        .setup(move |app| {
            #[cfg(feature = "updater")]
            app.handle().plugin(tauri_plugin_updater::Builder::new().build())?;
            let cfg_path = app.path().app_config_dir()?.join("config.json");
            let cfg = Config::load(&cfg_path);
            let shared = Arc::new(Shared {
                cfg_path,
                cfg: Mutex::new(cfg.clone()),
                nonce: uuid::Uuid::new_v4().simple().to_string(),
                wake: tokio::sync::Notify::new(),
                label: Mutex::new(String::new()),
                built: Mutex::new(String::new()),
                seq: AtomicU32::new(0),
                latest: Mutex::new(None),
                tray: Mutex::new(None),
                quitting: AtomicBool::new(false),
            });
            app.manage(shared);
            let handle = app.handle().clone();
            if tray_ok {
                if let Err(e) = build_tray(&handle) {
                    eprintln!("AI Hub: no tray icon: {e}");
                }
            }
            open_window(&handle, Target::Hub(String::new()), !hidden || cfg.hub.is_empty() || !tray_ok)?;
            tauri::async_runtime::spawn(poll_loop(handle.clone()));
            check_updates(handle, false);
            Ok(())
        })
        .on_window_event(move |window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                let app = window.app_handle();
                if app.state::<Arc<Shared>>().quitting.load(Ordering::SeqCst) {
                    return;
                }
                api.prevent_close();
                if app.tray_by_id("main").is_some() {
                    let _ = window.hide(); // keeps running in the tray, so alerts keep coming
                } else {
                    let _ = window.minimize();
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("AI Hub could not start");
    app.run(|app, event| match event {
        RunEvent::ExitRequested { api, code, .. } => {
            if code.is_none() && !app.state::<Arc<Shared>>().quitting.load(Ordering::SeqCst) {
                api.prevent_exit(); // a window was swapped for another; the app keeps running
            }
        }
        #[cfg(target_os = "macos")]
        RunEvent::Reopen { .. } => open_on_main(app, Target::Hub(String::new())),
        _ => {}
    });
}
