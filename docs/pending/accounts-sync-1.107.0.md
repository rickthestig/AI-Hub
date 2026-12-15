# Accounts with several keys and synced choices, 1.107.0 (2026-12-15)

Owner: Claude Duet (session_01QAzhiwLHpMyDYk7fCwaxVF). Base revision 562. Task: accounts/keys/sync from the held queue (Erek, Dec 9: one
user "being able to have multiple oauth keys, but having the same account with cross device ui and preference sync (same should apply to multi
user hub users)").

## What changed

- hubstore/accounts.py (new tables account_profiles, account_prefs, account_settings); store.py MODULES and hubstore/__init__.py map.
- Ops: hubweb/operations.py (ADMIN account_*, accounts_settings_set; DEVICE account_mine), hubstore/admins.py (_EVERY, ADMIN_ACTOR_OPS),
  hubstore/access.py READ_OPS, hubweb/sso_ops.py (me_account_*, me_key_rename, me_prefs_*; key limit in me_key_create and me_device_approve),
  hubweb/oauth_store.py (key limit on approve and code exchange; a renamed connector shows its new name), hubweb/mcp_account.py and its
  registration in hubweb/mcp_tools.py, hubstore/data_rules.py (export and delete).
- Browser: static/js/prefs-sync.js (portal and own page), static/js/account.js (Settings, General), static/js/me-account.js and a section in
  static/me.html, aihub-prefs listeners in static/app.js, settings-page.js hooks and search hint.
- Tests: hub_tests/account_cases.py, registered in test_hub.py. Docs: docs/accounts.md, docs/releases/1.107.0.md, docs/security-overview.md.

## Checks

- In the cloud copy (no httpx or mcp 1.x there, so no HTTP tests): store-level runs of single and multi paths (sync counters, tombstones,
  limits, sync off, clear, account_mine, people_sync, people_keys_max, export, delete after offboarding) pass; node --check on the new JS.
- On eg-server: the full suite and layout check in the deploy gate.

## Risks and what is untried

- Two browsers changing the same choice in the same minute: the later save wins; the other browser takes it on its next pull.
- Old pages open during the update keep working without sync until reloaded.
- The layout check never syncs (navigator.webdriver), so it does not exercise prefs-sync.js in a real page; untried in a real browser across
  two devices, on a real person's page, with a real Claude connection renamed, and with the key limit on a real multi-user hub.
