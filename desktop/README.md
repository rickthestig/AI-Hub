# AI Hub desktop app

The Windows, macOS and Linux app for an AI Hub (hub 1.111.0): your own hub in its own window, a tray menu, start at login, and the hub's
alerts as this computer's notifications. Built with Tauri 2.

Downloads, setup, how alerts reach the app, the owner's build settings and building it yourself: [docs/desktop-apps.md](../docs/desktop-apps.md).

- `src-tauri/`: the app (Rust): `src/main.rs` (window, tray, what the hub's pages may ask), `src/alerts.rs` (fetching alerts), `src/config.rs` (settings kept between runs).
- `ui/`: the setup page that asks for the hub's address.
- `scripts/`: `prepare.py` (version and updater), `make_icon.py` (the icon, drawn from the hub's own design), `collect.py` (release files).
- `flatpak/`: the Flatpak recipe, built from the .deb.
- The build: `.github/workflows/desktop.yml`.
