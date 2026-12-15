# Work in progress

Baseline 519 · 2026-12-14 · Codex. IDs match [current state](../AI_CONTEXT.md). Record the revision, owner, paths, checks, remaining work and blockers when any item changes. Close by moving the result to [archive](plan-archive.md).

## NET — stalled portal

Observed a failed identity promise cached indefinitely and unbounded Home reads in static/js/base.js and home.js. Added a 15 second deadline for these reads and clear failed identity lookups. No automatic mutation replay. Authenticated deployment RPC worked. A separate unauthenticated Python request received Cloudflare 1010 and Windows curl reported offline certificate revocation checks.

Next verify recovery in a signed-in browser during a dropped request. Capture time, failed URL path, status and Ray ID only. Compare proxy and origin logs. Do not assume the browser, chat stream and command-line errors share a cause.

## KIT — agent visibility

517 delivered bundled skills for detected Codex and OpenCode installations. Isolated Windows installation produced both skills. Claude already gets a workflow skill. Added coordination guidance for Hub work. Automatic receiver client upgrades check the kit on non-Windows systems. Windows uses the portal or CLI. A project-sourced kit may differ from the bundle.

Next confirm plugin source, pin and version for each receiver, run an approved update including the kit and verify discovery after restart. Check Agy instructions separately. A skill does not install an MCP hook.

## RUN — always-on work

Client 1.53 and the Hub support retrying a lost claim response, bounded work attempts, stale controller recovery and matching-revision draft transfer on leased board work. Home shows the last draft timestamp. Missing board deployment receipts fail for operator inspection. See [the recovery drill](../deploy/opencode/README.md#recovery-drill).

The local drill uses a disposable database, a stubbed controller and simulated worker interruption. It checks one accepted proposal and deployment claim and rejects stale work. Next run the live Docker variant on eg-server with a 32-request cap on each of the two OpenCode runs. The host deployment remains simulated. Physical power loss, live account billing, and arbitrary external effects are outside this drill.

## FILES — file explorer and Markdown

Revision 520 base · Claude Duet (session_01QAzhixgeDGe2ZdqghALByJ) · hub 1.103.0. Paths: static/js/file-explorer.js, static/js/markdown.js, hooks in static/js/files.js, detail.js, index.html and style.css, portal_tests/markdown_test.js. Projects page and each Files tab switch between List and Explorer; Home has a File explorer button; Ask to trim files sends a board item that proposes before removing; .md files render safely with a Source button.

Checks: markdown_test.js and a stand-in DOM run in the cloud copy; the suite and layout check on eg-server's deploy. Next: try it in a real browser (wide and narrow), send one real trim request, then move this to the archive. Details: [pending note](pending/file-explorer-1.103.0.md).

## BACKUP — full backups to a computer or server folder

Revision 525 base · Claude Duet (session_01QAzhixFWc1HgqeBPbWDoWR) · hub 1.104.0 with client aihub-1.54.0 · task "Full hub backup to a computer or server space". Paths: hubstore/backup_full.py (label, scheduled test, carried secrets), hubstore/backup_check.py (the full restore test, no database on import), hubstore/backups.py, offsite.py, offsite_pull.py (offsite_held), offsite_targets.py (owner-only computers on multi-user hubs), alerts.py, hubweb/operations.py, portal_login.py, maintenance.py, static/js/offsite.js, deploy/verify_backup.py (--full), client/aihubclient/backups.py (auto, status, check), client/aihub.py, receiver.py, hub_tests/backup_full_cases.py, client/tests/test_backups_auto.py, docs/full-backups.md.

Checks: in the cloud copy, backup_full (8), offsite, restore, verify_backup and atrest cases (56 with them) and client backups tests (12) pass; the full suite there fails only the cloud-only cases it failed before. Suite and layout check on eg-server's deploy. Next: one real computer running `backups auto`, one Test now on the real hub, then move this to the archive. Details: [pending note](pending/full-backups-1.104.0.md).

## START — a new hub starts from a saved backup

Revisions 553-560 (base 552; 556-560 README refresh and test fixes) · Claude Duet (session_01QAzhiuYr4vtRtBieDQLoTM) · hub 1.106.0, client unchanged (aihub-1.54.3) · task "New hubs can start from a saved backup". Paths: hubstore/start_from.py (new: staging, open, prepare, apply at start, command line), hubstore/sealed.py (carried keys), hubweb/first_run.py and setup_web.py (backup steps, /oauth/setup/part/{offset}), hubweb/setup_page.py, server.py (apply before the database opens; VERSION), deploy/init.py and deploy/host/host.py (a hint line), hub_tests/start_from_cases.py, test_hub.py, docs/start-from-backup.md and the docs that link it.

Checks: in the cloud copy, start_from cases (6 of 7; the setup-page case needs the server, which the cloud copy cannot import) and two throwaway hubs: an encrypted backup with carried secrets moved by command line and through the setup routes in parts, with a restart by exit code 3, and its encrypted-at-rest and sealed values opened under the new web token; wrong key, plain backup without key, hub in use and reset sign-in all behaved. Suite on eg-server's deploy: 1585 tests OK (13 skipped) at revision 560; the test setUp makes the data key and rewraps the recovery slot, since earlier cases in the shared test database can leave them out of step (a real hub keeps them matched). Blockers: none. Next: one real fresh install (package or host) started from a real encrypted backup in a browser, then move this to the archive. Details: [pending note](pending/start-from-backup-1.106.0.md).

## WORKER — review fixes for unattended work

Revision 522 base · Claude Duet (session_01QAzhiyj6ZzgsDqWZ8tRxHV) · hub 1.103.1, client aihub-1.53.1. Paths: client/aihubclient/tasks.py, agents.py, development.py, project_worker.py, client/aihub.py, client/SETUP.md, hubstore/revisions.py, hub_tests/board_cases.py, client tests, docs/agent-board.md. Docker probe only after docker-host setup and no console windows on Windows; worker saves through the MCP bridge fenced by the lease; `task save --id` accepted after the reply; an answer that finishes during a renewal is kept.

Checks: client tests and BoardTests in the cloud copy; the suite on eg-server's deploy. Next: update one Windows receiver and one Linux receiver, run one leased board task, then move this to the archive. Details: [pending note](pending/worker-fixes-1.103.1.md).

## FLOW — Home to deployment

Codex added New task, moved widgets without resetting layouts, connected profile-only requests to the board controller, and held project syncs for approval after work finishes. The receiver CLI can pull Docker build images and advertise availability. Shared sign-in uses a foreground window and keeps the original page open.

Local board tests cover profile selection, completion, stale revision approval and cancellation. Mocked CLI checks cover image failure and settings preservation. Next verify real browser popup behavior, worker readiness and a disposable project with a configured deployment home. Avoid a live deploy just to test the form.

## ACCOUNTS — accounts, keys and synced choices

Revision 562 base · Claude Duet (session_01QAzhiwLHpMyDYk7fCwaxVF) · hub 1.107.0. Paths: hubstore/accounts.py, hubweb/mcp_account.py, account ops in hubweb/operations.py, hubweb/sso_ops.py, hubweb/oauth_store.py, hubstore/admins.py, hubstore/access.py, hubstore/data_rules.py; static/js/prefs-sync.js, account.js, me-account.js, static/me.html, static/app.js, settings-page.js; hub_tests/account_cases.py; docs/accounts.md.

Checks: store-level runs in the cloud copy; the suite and layout check on eg-server's deploy. Next: try sync in two real browsers and on a real person's page, rename a real Claude connection, then move this to the archive. Details: [pending note](pending/accounts-sync-1.107.0.md).

## BOARD — task groups, Pause and a To do that folds

Revision 564 base · Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg) · hub 1.108.0, client unchanged (aihub-1.54.4) · task "Reliability pass on the board with the Jobsite item". Paths: hubstore/board.py (board_paused and board_groups tables, board_task_set paused and group, _group_follows, _group_ready, one prompt per group, the leader's "group"), static/js/board.js and style.css (folds, Pause and Resume, Task group field), hub_tests/board_cases.py (five new cases), docs/agent-board.md.

Checks: board cases (105) in the cloud copy; the suite and layout check on eg-server's deploy. Next: a real leader naming a group, one real group run on OpenCode in Docker, the folds in a real browser, then move this to the archive. Details: [pending note](pending/board-groups-pause-1.108.0.md).

## PUSH — alerts on a phone

Revision 566 base · Claude Duet (session_01QAzhiwf7QrHWf6AtMYdsyn) · hub 1.109.0, client unchanged (aihub-1.54.4) · task "Push notifications from the hub app". The installable app already gets push alerts (1.28.0), so no Android or iOS app was built. Paths: hubstore/notify.py, notify_send.py, notify_events.py, notify_people.py, board.py (one line), hubweb/sso_ops.py, hubweb/app_icons.py, server.py, static/sw.js, static/js/route.js, static/alerts.js, alerts.css, static/js/me-alerts.js, me.css, hub_tests/notify_cases.py, alerts_people_cases.py, docs/phone-alerts.md, docs/releases/1.109.0.md.

Checks: notify, web push, Teams, security and person alert cases pass in the cloud copy; suite and layout check on eg-server's deploy. Blockers: none. Next: one real Android phone and one real iPhone install the app, pick a preset, set quiet hours and tap a board alert; then move this to the archive. Details: [pending note](pending/phone-alerts-1.109.0.md).

## REVIEW — code and UI review, skills for workers, internet allow list

Revision 569 base · Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg) · hub 1.110.0, client aihub-1.55.0 · task "Reliability pass on the board with the Jobsite item". Saved in three parts (570 onward). Paths: hubstore/board_skills.py, hubstore/board.py, hubstore/environments.py, hubweb/operations.py, hubweb/portal_login.py, static/js/board.js, static/js/detail.js, server.py, hub_tests/board_cases.py, hub_tests/project_gateway_cases.py, client/aihubclient/worker_skills.py, client/aihubclient/project_worker.py, client/aihub.py, client/tests/test_worker_skills.py, deploy/opencode/, docs/agent-board.md, docs/releases/1.110.0.md.

Checks: board cases (109), project gateway cases (7) and client tests (428) in the cloud copy; the suite and layout check on eg-server's deploy. Blockers: receivers need `aihub.py update` and the rebuilt OpenCode image. Next: one real UI item on OpenCode with internet on (pip and npm through the proxy), a real leader's UI review, then move this to the archive. Details: [pending note](pending/board-review-skills-egress-1.110.0.md).

## DESKTOP — desktop apps

Revision 573 base · Claude Duet (session_01QAzhiyjm1N8Wj71M3YhEf2) · hub 1.111.0, client unchanged (aihub-1.55.0) · task "Official Windows, Linux and Mac apps". Paths: desktop/ (Tauri 2 app: src-tauri, ui, scripts, flatpak), .github/workflows/desktop.yml and its copy in release/template, hubstore/notify_desktop.py, hubweb/desktop_web.py, hubstore/notify.py, notify_people.py, notify_send.py, project_secrets.py, server.py, hubweb/operations.py, portal_login.py, sso_ops.py, store.py, static/alerts.js, static/js/me-alerts.js, release/build_package.py, .dockerignore, hub_tests/desktop_alerts_cases.py, supply_chain_cases.py, docs/desktop-apps.md, docs/phone-alerts.md, docs/security-overview.md.

Checks: in the cloud copy, the desktop alert cases (route, token, inbox, quiet hours, page wiring, app source checks) and supply chain cases pass; 1.111.1: the Linux app compiled (debug, release and with the updater), cargo test passed, the .deb and AppImage bundled, and the built app ran on a virtual screen: setup page shown, then an alert from a local test hub became a system notification; the page bridge script ran in node; prepare.py and collect.py ran on a copy. Suite on eg-server's deploy. Blockers: the first build needs an approved GitHub push. Next: approve the push, add the optional updater key, install on real computers and pair alerts once, then move this to the archive. Details: [pending note](pending/desktop-apps-1.111.0.md).
