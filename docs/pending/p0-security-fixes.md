# P0 security audit fixes - 2026-12-04 (audit swarm)

## Changed
- **P0.1 OIDC step-up bypass** (`hubweb/oidc.py`, `hubstore/sso.py`, `hubweb/sso_web.py`, `hubweb/portal_login.py`): send `max_age=0` with `prompt=login` on `stepup`/`owner_stepup`, require present/non-future/recent (`<=300s`) `auth_time` on step-up, and bound `fresh_until` via `oidc.fresh_until(claims)` on plain SSO logins (multi-user and one-person owner linked OIDC). Updated `MockIdP.issue()` default in `hub_tests/sso_cases.py` to include `auth_time=now`.
- **P0.2 OAuth 2.1 single-use code rollback** (`hubweb/oauth_store.py`): `exchange_code()` commits deletion of `oauth_codes` and `oauth_person_codes` before raising `OAuthError` on failed PKCE, `client_id`, `redirect_uri`, `resource`, or disabled-person checks.
- **P0.3 Step-up enforcement gaps** (`hubweb/portal_login.py`): added 18 security-critical mutations to `STEPUP` (`deploy_rule_set`, `key_policy`, `device_restrict`, `access_grant`, `device_mode_set`, `project_protect`, `project_delete`, `audit_trail_settings_set`, `agents_resume`, `guardrails_default_set`, `guardrail_key_set`, `removal_guard_set`, `secret_check_settings_set`, `person_set`, `person_add`, `group_member_set`, `group_project_set`, `hub_mode_set`).
- **P0.4 Guard paused co-owner downloads & blob PUT** (`server.py`, `hubweb/archive.py`): enforced `person['refused']` on `DOWNLOADS` in `Guard`, allowed co-owner `PUT /api/blob/{h}` with CSRF validation, and aligned narrower-admin ZIP/blob downloads with `store.authorize`/`store.allowed_hashes`.
- **P0.5 Multi-user `staged_by` & per-device multipart isolation** (`hubstore/lookups.py`, `hubstore/blobs.py`, `hubstore/parts.py`, `hubstore/chunks.py`, `hubstore/blob_delta.py`, `server.py`): record `staged_by` via `_needs_staged()` for restricted and multi-user person keys (including `oc_` connectors); scope `big_blobs`/`big_parts` by `(device_id, hash)` with automatic idempotent SQLite migration; enforce `allowed_hashes` in `upload_part`/`blob_parts`/`blob_part_put`/`blob_finish` to eliminate blob existence/size oracle and restricted-key lockout.
- **P0.6 Maintainer self-approval bypass** (`hubstore/tasks.py`, `hubstore/approvals.py`): added automatic `ALTER TABLE tasks ADD COLUMN actors TEXT` migration recording explicit key and person IDs across new/folded `sync` and `run` tasks, and replaced fragile label matching in `_own()` with `_own_deploy()` (with pre-migration fallback).
- **P0.7 Host gateway `X-Real-IP` & unified IP resolution** (`deploy/host/gateway_app.py`, `hubweb/oauth_web.py`, `hubweb/audit_web.py`): `_with_real_ip()` preserves valid upstream `X-Real-IP`/`CF-Connecting-IP` only when the peer is loopback and drops spoofed headers from non-loopback peers; unified `oauth_web._ip()` and `audit_web.Call` on `store.key_request_ip()`.
- **P0.8 Untrusted client Agent Kit pinning** (`client/aihubclient/kit.py`, `client/aihub.py`): `update_kit()` resolves by `--kit-project`/pinned `kit_project`, already-enrolled kit folder, or unique `protected: True` project (never display name alone), pins the ID in `agent.json`, honors `pin_client` unless `--force-kit`, and rejects symlink `install_kit.py` escaping the kit folder.
- **Regression tests**: added `hub_tests/p0_auth_cases.py` (10 tests), `hub_tests/p0_store_cases.py` (10 tests), wired into `test_hub.py`, and `client/tests/test_kit_security.py` (10 tests).

## Verified
- `PYTHONNOUSERSITE=1 python3 -B -m unittest discover -s . -p test_hub.py -v`: 945 tests (944 OK, 1 skipped: Playwright layout check).
- `cd client && python3 -B -m unittest test_modelswitch && python3 -B -m unittest discover -s tests -v`: 41 + 204 = 245 tests OK.
- `python3 -B -m unittest deploy/test_git_mirror.py deploy/test_home_deploy.py`: 21 tests OK.
- `node --check` on `static/app.js`, `static/js/*.js`, `client/opencode-plugin.js`: all OK.
- Re-ran all P0 audit PoCs (`authsec_01..06`, `storemcp_multiuser_blobs`, `storemcp_authz_bypasses` 2A/2B, `client_path_validation` `check_kit_name_collision`): all confirmed fixed/blocked.

## Remaining / Next
- Review and prioritize remaining P1/P2 audit findings (client path validation, WebAuthn/TOTP/session revocation hardening, security headers, deploy secret permissions, portal/MCP medium/low items) and verify deployment on eg-server.
