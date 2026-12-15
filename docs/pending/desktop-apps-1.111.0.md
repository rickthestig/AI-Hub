# Desktop apps for Windows, macOS and Linux (hub 1.111.0), 2026-12-15

Claude Duet (session_01QAzhiyjm1N8Wj71M3YhEf2), on Erek's ask of Dec 9 for official desktop apps: a Windows exe, a Flatpak if it works on Arch and Debian, and a Mac app.

## Choice

One Tauri 2 app (desktop/) for all three systems, built on GitHub's runners: NSIS installer on Windows, a universal .dmg on macOS, .deb and AppImage on Linux, and a Flatpak that repackages the .deb on the GNOME runtime (runs on Arch, Debian, Fedora). Tauri uses the system's own web view, so the downloads are small; Electron would bundle a whole browser per app. The app opens the person's own hub (any address), keeps a tray menu, starts at login, updates itself when the release has an updater key, and shows the hub's alerts as system notifications.

What it adds over the installable portal: a real app with a tray icon and start at login, and alerts with no browser running. Phones need nothing new (docs/phone-alerts.md).

## What changed

- Hub side (alerts for the app, since a web view has no push service): hubstore/notify_desktop.py (new: inbox of kept alerts, 50 for 24 hours per app; tokens `aid_` handed once, hash kept as the endpoint; `desktop_alerts`, `notify_desktop_add`, `notify_mine_desktop_add`), hubweb/desktop_web.py (new: GET /api/desktop/alerts, the app's token only, 401 otherwise, no-store), server.py (route, Guard branch, VERSION 1.111.0), hubstore/notify.py, notify_send.py, notify_people.py, project_secrets.py (the new `desktop` destination kind treated like `push`), hubweb/operations.py, portal_login.py, sso_ops.py (ops and fresh sign-in), store.py (module list), static/alerts.js and static/js/me-alerts.js (inside the app: "Get alerts in this app", "This app", when the app last looked).
- The app: desktop/src-tauri (Rust: main.rs window, tray, signals, poller; config.rs; alerts.rs), desktop/ui (setup page), desktop/scripts (prepare.py, make_icon.py, collect.py), desktop/flatpak (manifest, .desktop, metainfo).
- Build: .github/workflows/desktop.yml and its copy in release/template (runs after Build and release publishes a version, adds the apps to the release; by hand with a tag). release/build_package.py ships desktop/ and the guide; .dockerignore leaves desktop/ out of the image.
- Tests: hub_tests/desktop_alerts_cases.py (4 classes, 14 cases), hub_tests/supply_chain_cases.py checks desktop.yml with the other workflows.
- Docs: docs/desktop-apps.md, docs/releases/1.111.0.md, docs/security-overview.md (the token, the release files), docs/phone-alerts.md (pointer), README and the shipped README.

## Checks

- Cloud copy: notify, person alerts and desktop cases (63), supply chain cases, the init script run in node (only the hub's origin gets the API; pair, unpair and outside links signal correctly), prepare.py and collect.py on a stand-in build, the icon drawn, rustfmt parses the Rust.
- Compile check (1.111.1, Dec 15, Erek said run it): in the cloud copy (Ubuntu 24.04 with webkit2gtk 4.1) the app built in debug, release and with `--features updater`; `cargo test` passed (4); `npx tauri build --bundles deb appimage` made the .deb (3 MB) and AppImage (78 MB). Run on Xvfb with a session bus: the setup page showed; with a token from a local hub (uvicorn, no proxy) the app polled, and an `asking` alert reached the desktop's notification service. Found and fixed: tokio needed its `macros` feature (`tokio::select!`); a MutexGuard temporary outlived `sh` in show_alerts (semicolon); a hub with no proxy answers /remote/desktop/alerts with 401, which the app took as "removed" and cleared its token (the app now tries the other path on a first 401 too, and the hub also serves /remote/desktop/alerts itself). Three dead-code warnings silenced. Windows, Mac and Flatpak builds were not tried here.
- eg-server's deploy check runs the whole suite and the layout check.

## Risks and limits

- Never built or started: Tauri API names (window navigation, downloads, tray) are written from the 2.x documentation and may need small fixes on the first build. A failed desktop build does not block the hub's release; the apps are just missing from it.
- No Cargo.lock or package-lock.json: the first build picks the newest Tauri 2.x; the workflow uploads the Cargo.lock it used as a run file, to keep if wanted.
- Unsigned unless the owner adds certificates: SmartScreen and Gatekeeper warn on first start (docs/desktop-apps.md says how to pass them).
- The Flatpak uses GNOME runtime 47 and Flathub's shared-modules at their newest commit (the tray library); a later runtime may be needed when 47 is retired from Flathub.
- Passkeys may not work in the Mac and Linux web views; proxy basic-auth prompts may not show; clicking a notification may not open the hub (the tray's Latest item does).
- The app polls every 20 seconds while it runs: one small request per app; the hub keeps at most 50 alerts per app for 24 hours.
