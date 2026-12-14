# Agent Kit repair - 2026-12-14 (Codex)

The built-in kit installs the workflow skill for detected Codex and OpenCode clients. Existing unmanaged skills are preserved. Missing bundle files or changes in detected agents trigger reinstallation on the next kit update. Use update --kit-only --force-kit to refresh the bundle manually. Automatic receiver client upgrades also check the kit unless auto_update_kit is false. Windows still requires the portal or CLI update path.
