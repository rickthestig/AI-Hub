# The AI Hub desktop apps (hub 1.111.0)

The AI Hub desktop app opens your own hub in a window of its own on Windows, macOS and Linux. You sign in on the hub's own page, as in a
browser, and everything the portal does works the same. The app adds what a browser tab does not:

- **A tray icon** (the menu bar on a Mac) with the Board, Approvals and Alert settings a click away, the newest alert, and **Start at login**.
- **The hub's alerts as this computer's own notifications** while the app runs, also with its window closed (it keeps running in the tray).
- **Its own updates**, signed by the release that made them (when the release has an updater key; see below).
- **Any hub address**: the app asks for it the first time and keeps it; the tray's **Change hub address...** changes it.

The source is in [`desktop/`](../desktop/): a [Tauri 2](https://v2.tauri.app/) app (Rust, with the system's own web view: WebView2 on
Windows, WKWebView on macOS, WebKitGTK on Linux), so the installers are small and nothing like a whole browser is bundled.

## Do I need it?

Not for alerts on a phone: the portal installs as an app on Android and iPhone and gets push alerts there ([docs/phone-alerts.md](phone-alerts.md)).
On a computer the installed portal (Chrome or Edge's **Install app**) also gets push alerts while that browser runs. The desktop app is for
people who want the hub as a real app on their computer: its own window and icon, a tray menu, start at login, alerts without a browser
running, and one download per system.

## Downloads

Each GitHub release of the hub carries the apps once the **Desktop apps** workflow has built them (it runs after the release is published):

| System | File | Notes |
|---|---|---|
| Windows 10 and 11 | `AI-Hub-<version>-windows-x64-setup.exe` | Installs for your account only, no admin rights. It brings Microsoft's WebView2 if the computer lacks it. |
| macOS 10.15 or later | `AI-Hub-<version>-macos-universal.dmg` | One app for Intel and Apple chips. |
| Debian, Ubuntu and relatives | `AI-Hub-<version>-linux-x64.deb` | `sudo apt install ./AI-Hub-<version>-linux-x64.deb` |
| Any Linux (Arch, Fedora, Debian...) | `AI-Hub-<version>-linux-x64.flatpak` | `flatpak install --user AI-Hub-<version>-linux-x64.flatpak` (needs Flathub added, for the GNOME runtime it uses) |
| Any Linux, no install | `AI-Hub-<version>-linux-x64.AppImage` | `chmod +x` it and run it. The only Linux build that updates itself. |

`SHA256SUMS-desktop.txt` in the same release lists each file's SHA-256.

### First start on Windows and macOS

Unless the hub's owner adds code-signing certificates (below), the apps are not signed by a known publisher:

- **Windows** SmartScreen says "Windows protected your PC". Choose **More info**, then **Run anyway**.
- **macOS** says the app "cannot be opened because the developer cannot be verified" (or that it is damaged, for a download from a browser).
  Open **System Settings, Privacy & Security** and choose **Open Anyway** under the message, or run
  `xattr -dr com.apple.quarantine "/Applications/AI Hub.app"` once in Terminal.

## Set it up

1. Start the app and enter your hub's address: the one you open the portal at, such as `https://hub.example.com/ai`. It must be
   `https://`, except for a hub on the same computer (`http://localhost:8080/ai`).
2. Sign in on the hub's page as usual (password, authenticator code, single sign-on).
3. For alerts: open **Alerts** (Settings, Alerts and notifications), then **Get alerts in this app**, and press **Test**. The page marks
   this app **This app**, and shows when it last looked for alerts. Pick what it gets, and its quiet hours, there as for a phone.
   On a hub for several people, each person does the same on their own page (Your alerts).
4. Closing the window keeps the app in the tray, so alerts keep coming. **Quit AI Hub** in the tray menu stops it.

In quiet hours an alert does not pop up; it waits in the tray menu as **Latest: ...** (admin alerts still pop up). Picking it opens the page
the alert is about, as tapping a phone alert does.

## How alerts reach the app

A web view has no push service, so the app asks the hub for its alerts every 20 seconds (the hub sets the gap) at
`https://<your hub>/remote/desktop/alerts`, the same path computers already use, which every proxy the hub ships passes without the
portal's sign-in. (A hub reached with no such proxy answers at `/api/desktop/alerts`; the app tries that by itself.) It sends a token
the hub gave it once, through the portal page inside the app, when you chose **Get alerts in this app**: the page hands it straight to the
app and never shows it, and the hub keeps only its hash. That token opens this app's own kept alerts and nothing else: not the portal,
not a project, not the hub's tools. The hub keeps an app's alerts for 24 hours, at most 50; one that was closed overnight shows the first
three and a line saying how many more came.

Removing the app's row in Alerts ends its token; the app then says it no longer gets alerts. Choosing **Get alerts in this app** again
gives it a new token and keeps its name and choices.

## What the hub's pages may ask of the app

Only pages from the hub's own address get `window.aihubDesktop`: this install's id (the hub keeps only a fingerprint of it), the app's
version and system, and two calls, `pair(token)` and `unpair()`. Those reach the app with a secret made fresh each time it starts, which
only the hub's pages are given, so another site the window opens cannot pair the app with anything. The app's own commands answer only its
setup page. Links to other sites open in your normal browser; single sign-on stays in the window. The app has this one
window, so when a sign-in ends or a change needs a fresh one, the sign-in page opens in it and comes back to the same place (hub 1.231.0): copy text
you have not saved first.

## Known limits (untried on real computers when this was written)

- **Passkeys** may not work in the Mac and Linux web views. Use your password and authenticator code there (Windows' web view does passkeys).
- **A proxy's own password prompt** (HTTP basic sign-in in front of the hub) may not show in the app; the hub's own portal sign-in works.
- **Clicking a notification** does not open the hub on every system; the tray's **Latest: ...** always does.
- **Linux tray icon:** GNOME shows tray icons only with the AppIndicator extension (Ubuntu has it on). Without a tray the window
  minimizes instead of closing, and starting the app again brings it back. **Start at login** is not offered in the Flatpak; add the app in
  your desktop's own startup settings.
- **Downloads** (exports) go to your Downloads folder, with a notification when done.
- The hub's settings and the alert token are kept in the app's config folder (`config.json`): `%APPDATA%\org.aiworkspacehub.desktop` on
  Windows, `~/Library/Application Support/org.aiworkspacehub.desktop` on macOS, `~/.config/org.aiworkspacehub.desktop` on Linux.

## For the hub's owner: building and releasing

The [Desktop apps workflow](../.github/workflows/desktop.yml) builds all of it on GitHub's runners after **Build and release** publishes
a new version, then adds the files to that release. Run it by hand (Actions, Desktop apps, Run workflow) with a release's tag to build them
again for that release, or with no tag to get the files on the run only. Nothing is needed to start; these settings make the apps better:

**The app's own updates.** Without them the tray's **Check for updates** opens the releases page.

1. On any computer with Node.js: `npx @tauri-apps/cli signer generate -w aihub-updater.key` (choose a password, or none). Keep the
   key file and its password safe and private: whoever has them can sign an update every installed app accepts.
2. In the GitHub repository, **Settings, Secrets and variables, Actions**: a **variable** `AIHUB_UPDATER_PUBKEY` with the contents of
   `aihub-updater.key.pub`, and **secrets** `TAURI_SIGNING_PRIVATE_KEY` (the contents of `aihub-updater.key`) and
   `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` (if you set one).
3. The next release builds apps that check `releases/latest/download/latest.json` and install only what that key signed. On Linux only the
   AppImage replaces itself; the .deb and the Flatpak are updated by installing the new file.

Apps built before the key was added never update themselves; install one new build by hand once.

**Signing on macOS** (no Gatekeeper warning): an Apple Developer account (paid, yearly) and a "Developer ID Application" certificate. Add
the secrets `APPLE_CERTIFICATE` (the .p12, base64), `APPLE_CERTIFICATE_PASSWORD`, `APPLE_SIGNING_IDENTITY`, and for notarizing `APPLE_ID`,
`APPLE_PASSWORD` (an app-specific password) and `APPLE_TEAM_ID`. Tauri's guide: https://v2.tauri.app/distribute/sign/macos/

**Signing on Windows** (no SmartScreen warning): a code-signing certificate (or Azure Trusted Signing) is not wired into the workflow yet;
Tauri's guide is https://v2.tauri.app/distribute/sign/windows/

### Building it yourself

From `desktop/`, with Node.js 18 or later, Rust (rustup) and Python 3, plus on Linux the packages the workflow installs
(`libwebkit2gtk-4.1-dev libayatana-appindicator3-dev librsvg2-dev libxdo-dev libssl-dev patchelf`):

```
python3 scripts/prepare.py
python3 scripts/make_icon.py src-tauri/app-icon.png
npm install
npx tauri icon src-tauri/app-icon.png
npx tauri dev                      # run it
npx tauri build                    # installers in src-tauri/target/release/bundle/
```

The Flatpak repackages the .deb on the GNOME runtime (`desktop/flatpak/`): put the .deb there as `aihub-desktop.deb`, fetch
https://github.com/flathub/shared-modules at commit `34add58f536223b780a3c9f077980cdaa51fc81f` into `desktop/flatpak/shared-modules`
(the workflow does `git init`, `git fetch --depth 1 <url> <commit>` and `git checkout FETCH_HEAD`; the manifest uses its intltool module
and two patches from it), then
`flatpak-builder --user --install-deps-from=flathub --install build org.aiworkspacehub.desktop.yml`.

The app's identifier is `org.aiworkspacehub.desktop`. Publishing on Flathub, the Mac App Store or the Microsoft Store would each need an
account with that store (and, for Flathub, an identifier on a domain or code host the publisher owns); none is needed to use the apps.
