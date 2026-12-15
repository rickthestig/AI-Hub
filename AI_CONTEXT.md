# AI Workspace Hub | start here

Read this page first. Look up only the area you are changing. [Plans](docs/orchestration-roadmap.md) · [Work in progress](docs/in-progress.md) · [Completed and superseded](docs/plan-archive.md). The live board owns assignments. Check its locks, intent and latest revision before starting.

## Work in progress

| ID | Owner | State and next action |
|---|---|---|
| FLOW | Codex | Verify Home task creation, profile selection, deployment approvals and foreground sign-in on a test project. |
| NET | Codex | Portal recovery under test. Verify interrupted sign-in and authenticated assets through the proxy. |
| KIT | Codex | Verify receiver updates and skill discovery in fresh agent sessions. |
| FILES | Claude Duet | File explorer, trim requests and Markdown previews live in 1.103.0. Verify in a real browser and with one real trim request. |
| WORKER | Claude Duet | Review fixes (Docker probe, worker save fence, renewal race) in 1.103.1 and client aihub-1.53.1. Update one Windows and one Linux receiver and run one leased board task. |
| BACKUP | Claude Duet | Full backups in 1.104.0 and client aihub-1.54.0: label, weekly full restore test, computer copies fetched by themselves. Verify one real computer with `aihub.py backups auto` and one Test now on eg-server. |
| START | Claude Duet | Start a new hub from a saved backup, 1.106.0: setup page choice, upload in parts, restore test, recovery key rewraps stored and carried secrets, restart into it. Try it once on a real fresh install (package or host) with a real encrypted backup. |
| ACCOUNTS | Claude Duet | Accounts with several keys and synced look and views, 1.107.0: Settings, General, Your account; own page section; rules for people. Try it in two real browsers and on a real person's page. |
| PUSH | Claude Duet | Phone alerts, 1.109.0: presets, quiet hours, a tap opens the right page, board split into needs you and done, badge. Try it on one real Android phone and one real iPhone. |
| DESKTOP | Claude Duet | Desktop apps for Windows, macOS and Linux (Flatpak too) with tray and the hub's alerts as computer notifications, 1.111.0; 1.111.1 fixed what the first compile found (the Linux .deb and AppImage build, and an alert reached the app end to end). The first release build needs an approved push; then install on one Windows, one Mac, one Arch and one Debian computer and pair alerts once. |
| BOARD | Claude Duet | Task groups (one prompt, one copy, one save), Pause and Resume, and To do folded by item and group, 1.108.0. Watch a real leader name a group and one real group run on OpenCode; check the folds in a real browser. |
| REVIEW | Claude Duet | Leader code and UI review with the store's UI skills, skill copy for Docker workers, per-project internet allow list (npm and PyPI presets), 1.110.0 with client aihub-1.55.0. Try one real UI item on OpenCode with internet on. |
| RUN | Codex | Recovery implemented. Verify isolated OpenCode failover and review on a live Docker host before wider rollout. |

## Capabilities and limits

| Area | What exists | Where to start |
|---|---|---|
| Home | New project, continue project, customizable widgets, queue, approvals, active runs, request counts, elapsed time, workers, controller and recent projects. Counts measure admissions, not cost. | static/js/home.js |
| Projects | Templates, links, manifest search, file list and explorer (static/js/file-explorer.js), Markdown previews, trim requests to the board, ZIP, revision diff, restore, retention, archive, protected and multipart saves. Offline retry queues one snapshot. | client/aihubclient/projects.py, hubstore/ |
| Collaboration | Locks, intent, scratchpad, interference checks, conflict resolution, staged proposals and approvals. | [Teamwork](docs/design-teamwork.md), [Clashes](docs/clashes.md) |
| Computers | Enroll, scope keys, inspect capabilities, hand off to a computer or agent, notify or run, update and pin clients. Agent labels are distinct from authentication. | client/SETUP.md, client/aihubclient/receiver.py |
| Board | Recurring tasks, dependencies, breakdown, routing, review, fallback, lease expiry and retries. Leased OpenCode workers can pass a bounded recovery draft, never a live process. | [Board](docs/agent-board.md), hubstore/board.py |
| Execution | docker-host setup, controller profile requests, default and per-project Docker profiles, OpenCode workers, optional medium review, combined checks and bounded repair. Controller runs externally. | [Stack](deploy/opencode/README.md), hubstore/environments.py |
| Knowledge | Skills, subscriptions, memories, freshness, project state, handoff context and Agent Kit. Instructions and app hooks install separately. | [State](docs/design-skills-and-state.md), [Plugins](docs/plugins.md) |
| Access | Setup, team sign-in, roles, approvals, device and app keys, audit, local secrets and encryption at rest. No general client-to-client E2EE. | [Security](docs/security-overview.md), [Encryption](docs/encryption.md) |
| Integrations | MCP, admin API, GitHub/GitLab links, tracker sync, README refresh, chat, webhooks and peer projects. Check existing workflows before adding CI. | hubweb/, [Git](docs/git-link.md), .github/workflows/ |
| Operations | Optional board completion approval for home syncs, deploy queue, logs, checks, dependencies, usage and alerts, widgets, backups, restore, SQLite or PostgreSQL standby. | [Checks](docs/live-checks.md), [Restore](docs/restore-drill.md), [Full backups](docs/full-backups.md), [Start from a backup](docs/start-from-backup.md), [Accounts and sync](docs/accounts.md), [Standby](docs/postgres-and-standby.md) |

## Versions and where it runs

- Hub 1.111.1, client aihub-1.55.0. Production is eg-server: Docker Compose container `ai-hub-hub-1` (/home/eg/server/ai-hub/compose.yaml) behind SWAG at https://phpwizard.cc/ai, started after boot by the user unit `aihub-compose.service`.
- Saving this project queues a home sync and deployment gate. A checkpoint is not a live release. Check deploy_status and deploy_log. Last verified baseline was 519.
- server.py wires RPC, MCP and access checks. hubstore/__init__.py maps data modules. Both portal themes share static/js/. Client CLI delegates to client/aihubclient/.
- Test a local copy first. Use targeted unittest cases in hub_tests/ via test_hub and client/tests, then verify the Linux gate. See README.md for setup.

## Rules for changing this hub
- Never put GitHub upload or publishing instructions in any README; keep both built-in projects and LICENSE (the unchanged GNU AGPL v3 text; the hub is dual-licensed, AGPL-3.0-only or a paid commercial license), NOTICE.md and SECURITY.md in every build; never export keys, settings, logs or private history (release/README.md).
- Never upload web-token, KEY.txt, credential-bearing ZIPs, client configuration or live SQLite data.
- A save in several parts says "part N of M" in its summary; others wait for the last part before saving. Automatic note merges wait too.
- docs/security-overview.md says what the hub stores and how each secret is kept: fix it when a change touches keys, sign-in, storage or backups.
- Migrations stay backward compatible: new tables only, never new columns on `projects` or `checkpoints`, so a rollback still works.
- SQL must also run on PostgreSQL (hubstore/pgsql.py translates the hub's SQLite queries): after adding queries, run the suite with `AIHUB_TEST_POSTGRES` (docs/postgres-and-standby.md, Tests).
- A save through MCP is one request of at most 4 MiB (the MCP library's cap), so about 3 MiB of files: save bigger changes in parts.

Update the plans for proposals, the table above and matching work record for active changes, and the archive for finished or replaced work. Include verification and remaining risks in a dated docs/pending note. Use brief_me for scoped context. Read history only when needed.

## Recent changes
<!-- aihub:recent -->
- See [archive](docs/plan-archive.md) and [history](docs/history.md).
<!-- /aihub:recent -->

## Open items

- Owner (security audit, docs/pending/security-audit-1.38.1.md): the deploy gate runs this project's portal_tests/layout_check.py with eg-server's own Python, so any key that can write here runs code on the host, and its saves auto-deploy and reach all clients via `aihub.py update`. Fix: run it in the test container or the pinned copy, protect this project, grant only deploying keys, set its deploys to approve.
- Backups share the database disk: off-disk copies (hub 1.26, Settings, Data, Off-disk copies) are off until the owner picks a place and saves the recovery key (full backups, label and restore test: docs/full-backups.md); set `AI_ALERT_WEBHOOK` if wanted; `proxy_request_buffering off;` for `/ai/remote/`; retention and a private git-mirror remote need owner decisions.
- Not yet confirmed in real use: unattended `claude -p` / `codex exec`, transfers over 1 GiB through Cloudflare, the webhook, overflow routing, the usage-limit switch back live, audit forwarding; on a real computer: device sign-in, skill sync, a routed task, a scheduled routine, a note merge on deploy, a pinned client, an update.py install.
- Gemini cannot connect over OAuth until its HTTPS Google callback is allowed (`AI_OAUTH_REDIRECTS`); that needs a configuration change on eg-server.
