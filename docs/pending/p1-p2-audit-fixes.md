# P1 + P2 security and functional audit fixes - 2026-12-04 (audit swarm)

## Changed
- **Auth, Proxy, Server, Deploy** (`server.py`, `hubweb/login_creds.py`, `hubweb/oauth_web.py`, `hubweb/oauth_page.py`, `hubweb/sso_web.py`, `hubweb/recover.py`, `deploy/host/gateway_app.py`, `deploy/host/secrets_files.py`, `deploy/ai-hub.subfolder.conf.template`, `deploy/standalone/Caddyfile`, `compose.standalone.yaml`, `release/template/deploy/init.py`, `release/template/deploy/nginx.conf.template`):
  - Emit `Content-Security-Policy` (`frame-ancestors 'none'`, `object-src 'none'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` directly on portal/static/OAuth HTML routes and proxy templates.
  - Reject WebAuthn `counter <= row['counter']` including cloned-key reset to `0`; avoid burning TOTP step on wrong password.
  - Validate OAuth client metadata before consuming a registration-window slot; preserve `Authorization` on `/ai/oauth/token` in SWAG and Standalone Caddy for `client_secret_basic`.
  - Clear `sso_sessions`/`sso_requests`/`break_glass_sessions` (and `sso_owner` on `reset_factors=True`) in `recover.disable()`, and revoke portal sessions on `login_password_set`.
  - Atomic `0o700`/`0o600` secret files in `deploy/host/secrets_files.py` and `release/template/deploy/init.py`; removed unused `secrets:/secrets:ro` mount from Caddy in `compose.standalone.yaml`.
  - Preserve safe `next` redirect across multi-user SSO sign-in.
- **Backend, Storage, MCP** (`hubstore/access.py`, `hubstore/admins.py`, `hubstore/audit_trail.py`, `hubstore/guardrails.py`, `hubstore/handoffs.py`, `hubstore/patches.py`, `hubstore/prompt_handoffs.py`, `hubstore/revisions.py`, `hubstore/scratch.py`, `hubstore/search.py`, `hubstore/status.py`, `hubstore/tasks.py`, `hubstore/users.py`, `hubweb/mcp_tools.py`, `hubweb/clients.py`):
  - Added `home_claim`/`home_release` to `WRITES`; blocked hub-wide viewers from unproject-scoped blob uploads; added `approval_rule_set` & `legal_hold_place` to `admin_preflight`; added `portal_look` for narrower admins.
  - Blocked `prompt_handoff_reply` / MCP `handoff_reply` under `agents_stop(read_only)`; added `_inbox_allows` to `handoff_report`; exempted `/me` self-service key revocation from guardrails/stop-switch; added `client_latest` to `READ_OPS`.
  - Scoped `hub_status` for restricted/multi-user keys; enforced `MAX_FILE` on hash-referenced files in `checkpoint`/`patch_files`; added IP/DNS SSRF checks + IP-pinned TLS to `audit_trail.py`; guarded `scratch.py` against `line_opcodes() is None`; cleaned up orphaned rows on `project_delete`/`project_data_delete`; pushed `_readable` filtering before SQL `LIMIT` in `search_files`/`search_context`/`tasks_list`/`handoffs_list`.
  - Included `opencode-plugin.js` in `hubweb/clients.py:CLIENT_FILES`.
- **Client, ModelSwitch, OpenCode** (`client/aihub.py`, `client/modelswitch.py`, `client/aihubclient/*`, `client/opencode-plugin.js`, `client/aihub-update.sh`):
  - Strict validation of hub-supplied blob hashes (64-hex), skill names, task IDs, and project/handoff IDs; safe fixed prompt for Windows `.cmd` headless handoffs; `shlex.quote`/Windows quoting & `:` session IDs in `low_instruction()`; `not is_symlink()` check on `AI_CONTEXT.md`; atomic `0o600` `save()`; `--` + Pango escaping for desktop notifications.
  - OpenCode 2.x interactive/headless model flag split; `skills.py` edited-version & new-dir sync fixes; `delta.py` `IncompleteRead` fallback & <=64 MiB batch cap; deferred `restart_receiver()`; `mcp_bridge()` loop reset + SSE parsing; `projects.py` NUL-binary/dir-conflict/symlink handling; `agent_bin`, `SystemExit` reporting, Linux `flock`, empty-chain fallback, `parse_reset` timezones, `resets_at` tolerance, AppleScript/systemd/`aihub-update.sh` fixes; `agy` headless/resume/continue/install support; `opencode-plugin.js` status ID fallback & update delivery.
- **Web Portal** (`static/alerts.js`, `static/js/*`, `static/ui/command-palette.js`, `static/ui/glance.js`, `portal_tests/*`):
  - Safe same-origin `d.url` co-owner step-up in `alerts.js`/`base.js`; `#approvals` deep-link routing in `route.js`/`approvals.js`; narrower-admin RPC gating, Classic look support, Command Palette filtering, owner-only control hiding, non-JSON `r.json()` guard, empty `members[0]` guard, and `s.async=false` on dynamic scripts.
- **Tests**: added `hub_tests/p1_auth_cases.py` (11), `hub_tests/p1_store_cases.py` (11), `client/tests/test_p1_p2_client.py` (27), `portal_tests/frontend_fixes_test.js`, extended `portal_tests/route_test.js`, wired into `test_hub.py`.

## Verified
- `test_hub.py`: **967 tests** (966 OK, 1 skipped: Playwright layout check).
- `client/test_modelswitch.py` + `client/tests/`: **41 + 231 = 272 tests OK**.
- `deploy/test_git_mirror.py` + `deploy/test_home_deploy.py`: **21 tests OK**.
- `portal_tests`: `syntax_test.js`, `diff_view_test.js`, `route_test.js`, `frontend_fixes_test.js`, `palette_contrast.py` (1258 checks, 0 below target), `node --check` on all JS files, `bash -n client/aihub-update.sh`: **all OK**.
- Live Chromium CDP verification (`web_verify_admins_and_deeplink.py`, `web_verify_findings.py`): 0 console/page/CSP/layout/HTTP errors across all 5 roles.
- All remaining PoCs (`authsec_07..13`, `storemcp_*`, `client_*`): all confirmed FIXED.

## Remaining / Next
- Deploy verification on eg-server and owner operational items in `AI_CONTEXT.md`.
