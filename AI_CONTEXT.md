# AI Workspace Hub: current state

What is true now, kept short so an agent can read it first. The story of each change is in docs/history.md; design details are in docs/design.md (skills and project state: docs/design-skills-and-state.md).

Keep it current and under 8 KB: fix a line when it stops being true, and put the story of a change in a note, docs/pending/<name>.md, starting `# Title - YYYY-MM-DD (who)`. The hub merges notes into docs/history.md and lists them under Recent changes.

## Versions and where it runs
- Hub 1.102.0, client aihub-1.40.1. Production is eg-server: Docker Compose container `ai-hub-hub-1` (/home/eg/server/ai-hub/compose.yaml) behind SWAG at https://phpwizard.cc/ai, started after boot by the user unit `aihub-compose.service`.
- Deploys: every save to this project queues a sync task for its home computer (eg-server). Its pinned deploy gate (/home/eg/server/ai-hub-home-deploy.py) tests, stages on a copy of the database and promotes with automatic rollback. Never edit the deploy checkout /home/eg/server/ai-hub-home; Compose, SWAG and live data change by hand only.
- Revision 320 is live on eg-server and passed /healthz on 2026-12-04. SWAG was validated and reloaded with static cache pass-through. The app served the versioned core bundle immutable and gzipped. SWAG kept no-store on portal and RPC sign-in responses. An authenticated bundle request through SWAG is still pending.
- The container has `mem_limit: 2g`, `cpus: 4`, `pids_limit: 256`, and `/tmp:size=512m` (SQLite `cache_size=-65536`, `temp_store=MEMORY`); the hub lets big request bodies in a few at a time, within a 96 MiB budget (`AI_BODY_BUDGET_BYTES`; deploy/load_check.py measures it).
- Other ways to run it: compose.standalone.yaml (Caddy), deploy/host/ (no Docker), `python setup.py`, and the package from release/build_package.py.

## Code layout
- `server.py`: app wiring, `/api/rpc`, `/mcp`, the Guard. `hubweb/`: MCP tools (mcp_tools.py), RPC op lists (operations.py), client files, uploads, archive, maintenance, and the sign-in modules (OAuth for connectors, portal sign-in, device sign-in, first-run setup).
- `store.py` is a facade over `hubstore/`, one module per area (map and import order in hubstore/__init__.py; tunables in hubstore/settings.py). Each feature keeps its own tables.
- Portal: static/index.html (Animated look, layers in static/ui/) and static/classic.html (/classic), sharing static/js/ (settings-page.js: the Settings page and view tabs); app.js loads last.
- Client: client/aihub.py and client/modelswitch.py (usage-limit switching) keep their command line, settings, connection and update code; the rest is in client/aihubclient/ (projects, delta, agents, token_usage, kit, receiver, tasks, skills, teamwork, switch_*), shipped together by `aihub.py update`. `aihub.py lock`, `unlock`, `locks` and `scratchpad` reach the teamwork tools from a terminal (client/SETUP.md). `aihub.py update --pin` holds a computer at its version.
- Tests: `python -m unittest discover -s . -p test_hub.py` (venv from requirements.txt; cases in hub_tests/; `AIHUB_SKIP_LAYOUT=1` skips the browser layout check). hubstore/__init__.py, hubweb/__init__.py and hub_tests/__init__.py must stay import-free, or tests open the real /data.

## Rules for changing this hub
- Never put GitHub upload or publishing instructions in any README; keep both built-in projects and LICENSE (the unchanged GNU AGPL v3 text; the hub is dual-licensed, AGPL-3.0-only or a paid commercial license), NOTICE.md and SECURITY.md in every build; never export keys, settings, logs or private history (release/README.md).
- Never upload web-token, KEY.txt, credential-bearing ZIPs, client configuration or live SQLite data.
- A save in several parts says "part N of M" in its summary; others wait for the last part before saving. Automatic note merges wait too.
- docs/security-overview.md says what the hub stores and how each secret is kept: fix it when a change touches keys, sign-in, storage or backups.
- Migrations stay backward compatible: new tables only, never new columns on `projects` or `checkpoints`, so a rollback still works.
- SQL must also run on PostgreSQL (hubstore/pgsql.py translates the hub's SQLite queries): after adding queries, run the suite with `AIHUB_TEST_POSTGRES` (docs/postgres-and-standby.md, Tests).
- A save through MCP is one request of at most 4 MiB (the MCP library's cap), so about 3 MiB of files: save bigger changes in parts.

## Reading project state (for "brief me" and other callers)
`brief_me(project_id, task)` is the one call most agents need: its `state` source pins the latest save and this page; its `living` source (hubstore/project_state.py) adds notes not merged yet, matching history, stale memories and the state page when a project keeps it elsewhere (`sources=['living']` alone).
`project_state(project_id)` gives it whole: this page, notes not merged yet, the archive, recent saves, stale memories and the settings (fields in docs/design-skills-and-state.md).
Read docs/history.md with `read_file` only when history matters.

## What the hub does (details in docs/design.md and docs/history.md)
- Projects: atomic saves with history, diff, restore, prune, retention, archive, ZIP download, search, 32 MiB file parts, limits, protection, sync merging.
- Computers: enrollment with computer signatures (`pc-` ids), device sign-in by code, key permissions and expiry, restricted keys, home computers that pull and deploy, update-all-computers (skips pinned clients).
- Handoffs: projects between computers, usage-limit switching (modelswitch.py), and quick tasks: a prompt alone to a computer or a connector, answered and sent back. Quick tasks sent to "auto" wait in the task inbox until the hub routes them by the owner's rules, tags, agents, usage left and load. Routines and saved prompts (Connect devices, Tasks) send ordinary quick tasks now or on a schedule; a new hub has none.
- Agent tools: `brief_me`, `memory_find`, `patch_files`, `upload_part`, `deploy_status`, `deploy_log`.
- Access settings (Settings, Security): which keys may change what, inbox rules. Settings, Approvals: what waits for a yes; the Projects front page shows the same list in an Approvals panel (static/js/approvals-widget.js).
- Skills: a shared store with versions and purpose tags; computers and apps follow skills by tag or name, optionally held at a version, and their clients install and update them (`aihub.py skills`, portal Skills, Who gets which); uses are counted.
- Widgets (docs/widgets.md): a section at the top of Projects, Status and a person's own page; each person arranges it, takes any of Right now's tiles off and builds widgets (charts, rows kept by a column's value) on what they may read; on multi-user hubs owners share, lock and set start layouts.
- Setup guide (docs/setup-guide.md, hubweb/setup_guide.py): a fresh hub offers it on Projects; it walks the owner through the choices a new hub starts with, with team steps on multi-user hubs; its buttons call the settings' own operations; a hub already in use (keys, people or non-builtin projects at first start) is never offered it.
- Checks before going live (docs/live-checks.md, hubstore/live_checks.py, static/js/live-checks.js): per project and hub-wide checks each revision must pass before a home computer deploys it; the hub runs file, size, text, syntax, secret and dependency checks itself, and a computer runs a named check its owner set up there (aihub.py checks, client receiver check_task) on a temporary copy; failures hold the deploy for a yes in Approvals (send anyway), alert once per revision, and a refuse check turns away a key's save. Off by default.
- Sharing a project with another hub (docs/peer-hubs.md, hubstore/peer_hubs.py, static/js/peer-hubs.js): the sharing hub makes a key limited to the project inside a share code shown once; the other hub links one of its projects with it and keeps both in step (three-way per file, merge3 for text, a clash pauses until the owner keeps a side). What it sends is a save by the share's key there; what it takes in is saved as the hub here, gated by the link's settings (review in Approvals kind peer, deploys held via tasks.GATES). Private paths never cross; tests use AI_PEER_LOOPBACK=1 or a fake _peer_http.
- Clash screen (docs/clashes.md, hubstore/clashes.py, static/clashes.html): a merge=true save refused because someone else changed the same lines is kept (its edits applied to its base, per file) for a person to settle side by side in the project's version vs the incoming one, region by region or whole file; landing commits under the saver's key and session with the approval contextvar set; Approvals lists it as kind clash, and maintainers settle from /me when approvals_by is maintainers. Agents see clashes_mine and clash_withdraw. Teamwork settings clashes (keep/off) and clash_days. An approved proposed change that no longer applies becomes a clash too.
- Encryption (docs/encryption.md, hubstore/atrest.py, hubweb/transport.py, static/js/encryption.js): one data key wrapped under the web token and under the recovery key (the off-disk copy key) encrypts the authenticator secret, the push sender key and the hub's copy of the recovery key; hubstore/sealed.py seals other services' secrets with the web token. Backups and deploy backups are encrypted with the recovery key once encryption is on and the owner ticked it written down; keys over plain HTTP are allowed, alerted on or turned away; opt-in HSTS; syslog over TLS. New hubs start with it on; `python -m hubstore.atrest unlock` after a web token change, `off` before going back to an older hub.
- Memories: per project and hub-wide; ones nobody touched for 90 days (the owner's setting) are flagged.
- Living project state: this page, docs/history.md and docs/pending/, merged by the hub (`project_notes_merge`).
- Sign-in: portal sign-in with passkey or password and authenticator code, OAuth 2.1 for connectors such as Claude Duet (`oc_` keys, /mcp only), first-run setup with no default login, SSO (OIDC) for people on a multi-user hub (page /me) or a one-person hub's own account (docs/team-sign-in.md); groups, offboarding and SCIM in docs/provisioning.md (SWAG needs /ai/scim/). Settings, Integrations: signed webhooks, Slack and Teams chat actions, daily digest (docs/chat-and-webhooks.md; SWAG needs /ai/chat/). Scoped admin API keys for scripts and a Prometheus/OpenTelemetry metrics endpoint (docs/admin-api.md; SWAG needs /ai/admin-api/). Jira and Linear issue tracker link: work starts from a labelled issue or a comment command and the result is posted back (hubstore/trackers.py, hubstore/tracker_remote.py, docs/trackers.md; SWAG needs /ai/trackers/).
- Storage: SQLite by default; PostgreSQL when `AI_DB_URL` is set (hubstore/pgwire.py, pgsql.py, pgdb.py; backups stay SQLite files), `python -m hubstore.pg_move` both ways, and standby hubs that take over (`AI_FAILOVER=1`, hubstore/ha.py); docs/postgres-and-standby.md.
- Updates: host update.py (UPDATING.md) follows GitHub releases or a branch, keeps local changes (clients too), stops on conflicts, rolls back; Settings, Updates or approvals decide (hubstore/updates.py).
- Releases: on GitHub every push to main is tested and built; a `VERSION` with no release yet is released with a signed ghcr.io image and SBOMs (.github/workflows/build-and-release.yml calling release.yml; keep release/template/.github/ the same). So a version bump that reaches GitHub through the Git link becomes a release. A minor version rise also puts a README refresh on the agent board, and the Git link's push waits for it (hubstore/readme_refresh.py, docs/readme-refresh.md). Since 1.88.0 the refresh makes minor edits (a full README run only for a big feature or when the owner asks), writes the push's commit message (the held revisions go as one commit with it) and docs/releases/<version>.md, which build-and-release.yml puts at the top of the release.
- Watching: backups, alerts, Status page (Agents now; Usage and cost: budgets, storage quotas), the audit trail (Settings, Security); retention, legal holds, export, delete and restore from a backup (Settings, Data). Portal looks: Animated or Classic.

## Recent changes
<!-- aihub:recent -->
- 2026-12-10: Plugins (widgets, agents, board jobs; Agent Kit bundled) (docs/plugins.md)
- 2026-12-07: Admin API and metrics endpoint (in docs/history.md)
- 2026-12-07: Git link push offers: ask before sending a passing revision (in docs/history.md)
- 2026-12-07: Agent board: task controller, worker agents and a supervisor, usage-aw… (in docs/history.md)
- 2026-12-07: Two-way Git link: saves become commits, commits come back, pull reques… (in docs/history.md)
- 2026-12-04: Event webhooks and chat actions (in docs/history.md)
- 2026-12-04: Restore one project or person from a backup (in docs/history.md)
- 2026-12-04: Retention, legal holds and data export (in docs/history.md)
- 2026-12-03: Portal keeps your place, sign-ins come back, quick tasks say why they… (in docs/history.md)
- 2026-12-03: Skill and memory review before sync (in docs/history.md)
- 2026-12-03: Key hygiene (in docs/history.md)
<!-- /aihub:recent -->

## Open items
- Security audit (2026-12-04): all P0 (rev 314) and P1+P2 findings are fixed and verified (`test_hub.py` 967 tests / 1 playwright skip, `client` 272 tests, `deploy` 21 tests, all `portal_tests` + `palette_contrast.py` 1258 checks + live Chromium CDP 5-role verification + all audit PoCs). Revision 317 passed deployment verification on eg-server. The owner operational items are below.
- Owner (security audit, docs/pending/security-audit-1.38.1.md): the deploy gate runs this project's portal_tests/layout_check.py with eg-server's own Python, so any key that can write here runs code on the host, and its saves auto-deploy and reach all clients via `aihub.py update`. Fix: run it in the test container or the pinned copy, protect this project, grant only deploying keys, set its deploys to approve.
- Backups share the database disk: off-disk copies (hub 1.26, Status, Off-disk copies) are off until the owner picks a place and saves the recovery key; set `AI_ALERT_WEBHOOK` if wanted; `proxy_request_buffering off;` for `/ai/remote/`; retention and a private git-mirror remote need owner decisions.
- Not yet confirmed in real use: unattended `claude -p` / `codex exec`, transfers over 1 GiB through Cloudflare, the webhook, overflow routing, the usage-limit switch back live, audit forwarding; on a real computer: device sign-in, skill sync, a routed task, a scheduled routine, a note merge on deploy, a pinned client, an update.py install.
- Gemini cannot connect over OAuth until its HTTPS Google callback is allowed (`AI_OAUTH_REDIRECTS`); that needs a configuration change on eg-server.
